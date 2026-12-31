"""Resolves macro variables from verbose execution logs.

Strategy: logs emitted with MPRINT/SYMBOLGEN/MLOGIC options contain
fully-resolved macro variable values. A value the code settles at a
place wins there; the log fills what the code cannot say (ADR 0003). A
log value is one flat value for the whole run, so where no %LET is
replayed it is the fallback, and a value from the code that the log
never states is Flagged.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path

from sas_lineage.flag_refs import job_ref
from sas_lineage.macro_words import nothing_supplied
from sas_lineage.models import Flag, FlagReason
from sas_lineage.parser import macro_text, patterns
from sas_lineage.parser.known_shape import KnownShapes, Shape
from sas_lineage.parser.log_counts import ColumnNote, column_notes
from sas_lineage.parser.log_listing import Listings, read_listings
from sas_lineage.parser.table_identity import TableMint
from sas_lineage.secrets import in_force, secret_name
from sas_lineage.temporary import is_temporary
from sas_lineage.translator import macros
from sas_lineage.translator.log_check import numbered_lines, read_log

# The names DI's generated code assigns again at each step.
_STEP_SCOPED = re.compile(r"SYSLAST$|_(?:IN|OUT)PUT")


class LogResolver:
    """Extracts macro variable resolutions from a SAS log file.

    The values the log states are kept beside the ones the code sets, so
    that each place in the program is read with the value it had in the
    run. The executed statements, row counts, column notes and listings
    the log shows are kept too.
    """

    def __init__(self, log_path: Path | None) -> None:
        """Reads the log at `log_path` when one is given and exists.

        Args:
            log_path: The SAS log to read, or None for no log.
        """
        # Ids of the loader's own columns that a staging step sets from a
        # source that is not known.
        self.scd2_unsourced: set[str] = set()
        self._resolved: dict[str, str] = {}
        self._in_scope: dict[str, str] = {}
        # The log's values alone, the names the code %LETs, and the values
        # at the place being read.
        self._logged: dict[str, str] = {}
        self._let_names: set[str] = set()
        # Every value the log states of a name, in lower case, and each
        # (name, value) used here from the code that is none of them.
        self._stated: dict[str, dict[str, str]] = {}
        self._differs: dict[tuple[str, str], None] = {}
        self.shared = macro_text.Shared()
        self._written: dict[tuple[str, str], None] = {}
        self._here: dict[str, str | None] = {}
        self._before = ""
        self._within = ""
        self._doubts: dict[str, str] = {}
        # The macro reading of the program, kept from one place to the next.
        self.reading = macro_text.Replay()
        self._relays: dict[str, tuple[tuple[str, str], set[str]]] = {}
        self._relay_maps: dict[str, dict[str, list[str]]] = {}
        self.shapes = KnownShapes(self.table_key)
        # the SCD2 loader targets written, each with its table id
        self.staged: dict[tuple[str, str], str] = {}
        # What sorts in place did to names: (table, new, old) of each
        # hop given, and the columns whose hops no longer say what they
        # hold, so that a later step's read of them is not traced.
        self.renamed_in_place: set[tuple[tuple[str, str], str, str]] = set()
        self.stale_columns: set[tuple[tuple[str, str], str]] = set()
        self._keyed: dict[str, tuple[tuple[str, str], dict]] = {}
        self._timestamps: list[datetime] = []
        self._mprint: list[str] = []
        self._mprint_lines: list[int] = []
        self._mprint_macros: dict[int, str] = {}
        self._wrapped: list[int] = []
        self._parameters: list[tuple[str, str]] = []
        self.listings = Listings()
        self._step_notes = 0
        self._row_counts: dict[str, int] = {}
        self.column_notes: list[ColumnNote] = []
        self.mint = TableMint()
        # Whether the job was given a macro of this name (lower case).
        self.supplied: Callable[[str], bool] = nothing_supplied
        self.answered: dict[str, str] = {}
        # For each PROC IMPORT of a table the names read from it (None: it
        # renames some).
        self.imports: dict[tuple[str, str], list[set[str] | None]] = {}
        # (job, column) -> the names beside its hops that no input could be
        # given, and the tables they may be of.
        self.unplaced: dict[tuple[str, str], tuple] = {}
        if log_path and log_path.exists():
            self._parse(log_path.read_text(errors="replace"))
            self._logged = dict(self._resolved)
            for name, value in self._parameters:
                self._log_states(name, value)

    def _log_states(self, name: str, value: str) -> None:
        """Records one value that the log states for a name.

        Args:
            name: The macro variable name, upper case.
            value: The value the log states for it.
        """
        self._stated.setdefault(name, {})[value.casefold()] = value

    def _used(self, name: str, value: str | None) -> str | None:
        """Returns `value`, noting it where the log states only other values.

        The log states other values of `name`, so the value is noted as a
        disagreement. A name DI sets at each step differs by nature (ADR
        0003), so it is not noted.

        Args:
            name: The macro variable name, upper case.
            value: The value the code gives it at this place, or None.

        Returns:
            `value`, unchanged.
        """
        said = self._stated.get(name)
        if (
            said
            and value
            and value.casefold() not in said
            and not re.search("[&%]", value)
            and not _STEP_SCOPED.match(name)
        ):
            self._differs[name, value] = None
        return value

    def disagreements(self, job_id: str) -> list[Flag]:
        """Flags where the code and the log give a value differently.

        A value the code sets that the log does not state is flagged, and
        so is a column list that differs from the COLUMNS export. A
        password, or a name that is secret, is not shown in the flag.

        Args:
            job_id: The id of the job the flags are for.

        Returns:
            One flag for each disagreement found.
        """
        flags = []
        for name, value in self._differs:
            logged = ", ".join(sorted(self._stated[name].values()))
            said = f"the code sets &{name} to {value}, the log says {logged}"
            hidden = in_force().blank_value(said) != said
            if hidden or secret_name(name):
                said = f"the code and the log give &{name} different values"
            flags.append(
                Flag(
                    job_ref(job_id),
                    FlagReason.CODE_LOG_DISAGREEMENT,
                    said,
                    "",
                )
            )
        flags += [
            Flag(
                job_ref(job_id),
                FlagReason.COLUMNS_EXPORT_DISAGREEMENT,
                said,
                "",
            )
            for said in self.shapes.report().differences.values()
        ]
        return flags

    def _parse(self, log_text: str) -> None:
        """Reads the log text into the values, statements and notes it holds.

        Each line is matched against the log patterns in turn, and the
        first pattern that matches takes it. A cut MPRINT line has its open
        string emptied.

        Args:
            log_text: The full text of the log.
        """
        wrapped = read_log(log_text).wrapped
        self.listings = read_listings(log_text)
        self.column_notes = column_notes(log_text)
        for number, line in numbered_lines(log_text):
            m = patterns.LOG_SYMBOLGEN.search(line)
            if m:
                self._resolved[m.group(1).upper()] = m.group(2).strip()
                self._log_states(m.group(1).upper(), m.group(2).strip())
                continue
            m = patterns.LOG_MLOGIC_VAR.search(line)
            if m:
                self._resolved[m.group(2).upper()] = m.group(3).strip()
                self._log_states(m.group(2).upper(), m.group(3).strip())
                continue
            m = patterns.LOG_MLOGIC_PARAMETER.search(line)
            if m:
                self._parameters.append(
                    (m.group(1).upper(), m.group(2).strip())
                )
                continue
            m = patterns.LOG_MPRINT.match(line)
            if m:
                text = m.group(2).strip()
                if number in wrapped:
                    self._wrapped.append(len(self._mprint))
                    text = _close_quote(text)
                self._mprint.append(text)
                self._mprint_lines.append(number)
                self._mprint_macros[number] = m.group(1).lower()
                continue
            if patterns.LOG_DATA_NOTE.search(
                line
            ) or patterns.LOG_PROC_NOTE.search(line):
                self._step_notes += 1
                continue
            m = patterns.LOG_TABLE_CREATED.search(
                line
            ) or patterns.LOG_DATASET_OBS.search(line)
            if m:
                self._row_counts[m.group(1).upper()] = int(m.group(2))
                continue
            ts = patterns.LOG_TIMESTAMP.search(line)
            if ts:
                stamp = f"{ts.group(1)} {ts.group(2)}"
                fmt = (
                    "%Y-%m-%d %H:%M:%S"
                    if len(ts.group(2)) == 8
                    else "%Y-%m-%d %H:%M"
                )
                self._timestamps.append(datetime.strptime(stamp, fmt))

    def load_code_macros(self, code: str) -> None:
        """Seed %LET / %SYSLPUT literals from code as a fallback.

        Only fills names the log did not already resolve: what a %LET
        settles at a place is replayed there, and wins.

        Args:
            code: The code whose %LET and %SYSLPUT literals are seeded.
        """
        self._let_names.update(name for name, _ in macro_text.lets(code))
        self._note_written(code)
        for name, written in macro_text.lets_run(
            code, lambda n: self._resolved.get(n.upper())
        ):
            if written and name != "?":
                self._resolved.setdefault(name, unquote_macro(written))
        for m in patterns.MACRO_SYSLPUT.finditer(code):
            self._resolved.setdefault(m.group(1).upper(), m.group(2).strip())

    def _note_written(self, code: str) -> None:
        """Notes every %let that the code writes, whether it runs or not.

        A password is blanked wherever it stands, so every `%let` counts.

        Args:
            code: The code whose %let statements are noted.
        """
        for m in patterns.MACRO_LET.finditer(code):
            written = unquote_macro(m.group(2).strip())
            self._written[m.group(1).upper(), written] = None

    def apply_lets(self, code: str) -> None:
        """Replays the %LETs in a block, in order, into the current scope.

        Args:
            code: The block whose %LET statements are replayed.
        """
        self._note_written(code)
        for name, written in macro_text.lets_run(
            code, lambda n: self._in_scope.get(n.upper())
        ):
            if name == "?":
                continue
            if written is None:
                self._in_scope.pop(name, None)
                continue
            if not written:
                continue
            value, resolved = self.resolve(unquote_macro(written))
            if (not resolved or "%" in value) and name in self._resolved:
                # A reference or macro function (%sysfunc) the parser
                # cannot evaluate: the log holds the value it really had.
                continue
            self._in_scope[name] = value

    def define_relay(
        self,
        view: tuple[str, str],
        source: tuple[str, str],
        computed: set[str],
        mapping: dict[str, list[str]],
    ) -> None:
        """Record that ``view`` relays ``source``, bar its computed columns.

        ``mapping`` is each view column -> the source columns it reads.

        Args:
            view: The libref and name of the relay view.
            source: The libref and name of the table the view relays.
            computed: The view's columns that are not relayed from source.
            mapping: Each view column and the source columns it reads.
        """
        key = ".".join(self.table_key(view))
        self._relays[key] = (source, computed)
        self._relay_maps[key] = mapping

    def relay_map(
        self, view: tuple[str, str]
    ) -> tuple[tuple[str, str], dict[str, list[str]]] | None:
        """Gives a relay view's source table and column map, if it is one.

        Args:
            view: The libref and name of the table to look up.

        Returns:
            The source table and the column map, or None where the table
            is not a relay view.
        """
        key = ".".join(self.table_key(view))
        if key not in self._relays:
            return None
        return self._relays[key][0], self._relay_maps[key]

    def through_relay(
        self, table: tuple[str, str], column: str
    ) -> tuple[str, str] | None:
        """Finds where a read of ``table.column`` really comes from.

        ``table`` itself unless it is a relay view; a relay's own computed
        column has no source table (None).

        Args:
            table: The libref and name of the table that is read.
            column: The column that is read.

        Returns:
            The table the column is read from, or None for a computed
            column of a relay.
        """
        relay = self._relays.get(".".join(self.table_key(table)))
        if relay is None:
            return table
        source, computed = relay
        return None if column.upper() in computed else source

    def scd2_target(self) -> tuple[str, str] | None:
        """Gives the loader target while inside a hand-written SCD2 step.

        The target is read from the output macro variable, and is settled
        only when that value holds no macro reference.

        Returns:
            The libref and name of the loader target in upper case, or
            None outside an SCD2 step or where the target is not known.
        """
        if self.get("etls_scdBusKey") is None:
            return None
        target, _ = self.resolve("&_OUTPUT")
        lib, _, name = target.upper().partition(".")
        return (lib, name) if name and "&" not in target else None

    def is_scd2_scratch(self, libref: str, name: str) -> bool:
        """Tells whether a table is one the SCD2 loader stages through.

        Such a table is an etls_* table in a temporary library, and only
        counts while the job is inside an SCD2 step.

        Args:
            libref: The libref of the table.
            name: The name of the table.

        Returns:
            True when the table is one the SCD2 loader stages through.
        """
        return (
            self.scd2_target() is not None
            and is_temporary(libref)
            and name.upper().startswith("ETLS_")
        )

    def note_columns(
        self,
        table: tuple[str, str],
        names: list[str],
        *,
        inferred: bool = False,
        staging: bool = False,
    ) -> None:
        """Record the columns a step gave ``table``, in order.

        ``inferred`` marks a partial view, an INSERT's column list, and
        ``staging`` a step that only stages the SCD2 loader's target.

        Args:
            table: The libref and name of the table.
            names: The columns the step gave the table, in order.
            inferred: Whether the columns come from a partial view or an
                INSERT's column list.
            staging: Whether the step only stages the SCD2 loader's target.
        """
        self.shapes.wrote(table, names, partial=inferred, staging=staging)

    def note_staged(self, target: tuple[str, str]) -> None:
        """Record that the SCD2 loader stages columns into ``target``.

        The ones noted for it may not be all it has.

        Args:
            target: The libref and name of the loader target.
        """
        self.staged[self.table_key(target)] = self.mint.table(*target).id

    def note_set_by_loader(
        self, target: tuple[str, str], names: list[str]
    ) -> None:
        """Record columns the SCD2 loader sets on ``target`` itself.

        Args:
            target: The libref and name of the loader target.
            names: The columns the loader sets.
        """
        self.shapes.set_by_loader(target, names)

    def table_key(self, table: tuple[str, str]) -> tuple[str, str]:
        """Gives the key a table is stored under.

        The libref is taken as the mint resolves it, and both parts are
        upper case.

        Args:
            table: The libref and name of the table.

        Returns:
            The upper-case libref and name used as the table's key.
        """
        return _table_key((self.mint.real(table[0]), table[1]))

    def drop_assumed(self, table: tuple[str, str]) -> None:
        """Stop borrowing other jobs' columns for ``table``.

        Afterwards, reads of the table use only the columns this job notes
        for it.

        Args:
            table: The libref and name of the table.
        """
        self.shapes.wrote(table)

    def full_write(self, table: tuple[str, str]) -> Shape | None:
        """The very shape the last full write of ``table`` left.

        Args:
            table: The libref and name of the table.

        Returns:
            The shape of the table after its last full write, or None.
        """
        return self.shapes.full_write(table)

    def columns_of(self, table: tuple[str, str]) -> list[str]:
        """The columns this job noted for ``table``, else other jobs'.

        Other jobs' columns are used only where this job noted none.

        Args:
            table: The libref and name of the table.

        Returns:
            The column names of the table.
        """
        return list(self.shapes.read(table).names)

    def shape_of(self, table: tuple[str, str]) -> list[str] | None:
        """Every column of a table, None where they are not all known.

        A table whose columns are only partly known gives None.

        Args:
            table: The libref and name of the table.

        Returns:
            Every column name of the table, or None where they are not all
            known.
        """
        return self.shapes.read(table).certain

    def columns_listed(self, table: tuple[str, str]) -> tuple[str, ...] | None:
        """Every column of an exported table before this job's writes end.

        Args:
            table: The libref and name of the table.

        Returns:
            The column names, or None where none are known.
        """
        return self.shapes.listed(table).names or None

    def columns_after_write(
        self, table: tuple[str, str], sure: list[str]
    ) -> list[str]:
        """Some columns of a table whose write here cannot list them.

        Args:
            table: The libref and name of the table.
            sure: The columns already known to be in the table.

        Returns:
            The column names of the table that are known.
        """
        return list(self.shapes.read_unlisted(table, sure).names)

    def columns_partly(self, table: tuple[str, str]) -> list[str]:
        """Some columns of a table another step or job writes.

        Args:
            table: The libref and name of the table.

        Returns:
            The column names that are known for the table.
        """
        return list(self.shapes.widening(table).names)

    def columns_inferred(self, table: tuple[str, str]) -> bool:
        """Tells whether ``columns_of(table)`` rests only on INSERT lists.

        Args:
            table: The libref and name of the table.

        Returns:
            True when the columns come only from INSERT column lists.
        """
        return self.shapes.read(table).partial

    def declared_columns(
        self,
    ) -> dict[tuple[str, str], tuple[list[str], bool]]:
        """Each table's columns as this job wrote them; inferred or not.

        Returns:
            For each table, its column names and whether they are inferred.
        """
        return {
            key: (list(shape.names), shape.partial)
            for key, shape in self.shapes.report().declared.items()
        }

    def unknown_tables(self) -> set[tuple[str, str]]:
        """Tables read before any step of this job noted their columns.

        Returns:
            The libref and name of each such table.
        """
        return self.shapes.report().unknown

    def define_keyed(
        self,
        table: tuple[str, str],
        source: tuple[str, str],
        keys: dict[str, tuple[str, str]],
    ) -> None:
        """Record a Surrogate Key Generator's key-join work table.

        ``table`` carries every column of ``source`` plus the ``keys``
        (column -> table it was read from); the generator's DATA step
        collapses it into the step's output.

        Args:
            table: The libref and name of the key-join work table.
            source: The libref and name of the table it carries columns of.
            keys: Each key column and the table it was read from.
        """
        self._keyed[".".join(self.table_key(table))] = (source, keys)

    def keyed(
        self, table: tuple[str, str]
    ) -> tuple[tuple[str, str], dict[str, tuple[str, str]]] | None:
        """Gives the source and key map that ``define_keyed`` recorded.

        Args:
            table: The libref and name of the key-join work table.

        Returns:
            The source table and the key map, or None where the table was
            not recorded as a key-join work table.
        """
        return self._keyed.get(".".join(self.table_key(table)))

    def run_timestamps(self) -> list[datetime]:
        """Return run timestamps found in the log (for cadence inference).

        Returns:
            The timestamps in the order the log gives them.
        """
        return self._timestamps

    def log_step_count(self) -> int:
        """Number of DATA/PROC step-completion NOTEs seen in the log.

        Returns:
            The count of step-completion NOTEs.
        """
        return self._step_notes

    def mprint_statements(self) -> list[str]:
        """Return fully-resolved statement text captured from MPRINT lines.

        Returns:
            The statement text of each MPRINT line, in log order.
        """
        return self._mprint

    def executed_code(self) -> str:
        """Reassemble MPRINT fragments into a parseable code stream.

        MPRINT lines are post-macro-expansion executed statements; joined
        one per line they feed straight back through the block splitter.

        Returns:
            The executed statements, one per line.
        """
        return "\n".join(self._mprint)

    def executed_line_numbers(self) -> list[int]:
        """The log line of each line of `executed_code`.

        Returns:
            The log line number of each line of `executed_code`.
        """
        return self._mprint_lines

    def executed_macros(self) -> dict[int, str]:
        """The macro each MPRINT line names, by log line.

        `outer.inner` names one that another macro called.

        Returns:
            The macro name of each MPRINT line, keyed by its log line.
        """
        return self._mprint_macros

    def wrapped_lines(self) -> list[int]:
        """Indexes of the lines of `executed_code` that the log cut off.

        Returns:
            The index of each cut line in `executed_code`.
        """
        return self._wrapped

    def row_counts(self) -> dict[str, int]:
        """Table name (upper) → last observed row count from log NOTEs.

        Returns:
            The last row count seen in the log for each table.
        """
        return self._row_counts

    def datatype(self, column_name: str) -> str | None:
        """Return the logged SAS datatype (CHAR/NUM) for a column, if known.

        Args:
            column_name: The name of the column.

        Returns:
            The SAS datatype of the column, or None where the log does not
            say.
        """
        return self.listings.type_by_name(column_name)

    def resolve(self, value: str) -> tuple[str, bool]:
        """Replace &macvar references in value using log-resolved table.

        fully_resolved is False if any &macvar remains after substitution.

        Args:
            value: The text whose &macvar references are replaced.

        Returns:
            (resolved_value, fully_resolved): the text with its references
            replaced, and whether no &macvar remains in it.
        """

        def found(name: str) -> str | None:
            """Gives the value a reference to ``name`` takes at this place.

            Args:
                name: The macro variable name, in any case.

            Returns:
                The value, or None where an old value was replaced by
                something not followed here.
            """
            key = name.upper()
            now = self._here.get(key)
            if now is not None and not re.search("[&%]", now):
                return self._used(key, now)
            held = self._in_scope.get(key, self._resolved.get(key))
            # An old value that something not followed here replaced. Macro
            # code written as the value is no old value.
            lost = key in self._here and self._here[key] is None
            if lost and "%" not in (held or ""):
                return None
            return self._used(key, held)

        result = macro_text.substitute(value, found)
        fully_resolved = "&" not in result
        return result, fully_resolved

    def enter(self, before: str, block: str = "") -> None:
        """Sets what is read next to ``block``, which runs after ``before``.

        A name the block itself sets has its new value only if that is set
        before the block first reads it.

        Args:
            before: The code that runs before the block.
            block: The code that is read next.
        """
        self._before = before
        self.place()
        if not block:
            return
        start = dict(self._here)
        references = [m.start() for m in re.finditer(r"&\w", block)]
        if references and "%" in block:
            self._doubts = {}
            self._replay(before + block[: references[-1]], self._doubts)
        end = self._replay(before + block)
        for name, value in end.items():
            if name in start and start[name] == value:
                continue
            reads = [
                m.start()
                for m in re.finditer(rf"&{name}\b", block, re.IGNORECASE)
            ]
            if not reads:
                continue
            # A %let in the step runs as the step is compiled, so a read
            # above it has the value from before it.
            early, late = (
                self._replay(before + block[:at])
                for at in (reads[0], reads[-1])
            )
            same = name in early and early[name] == late.get(name)
            self._here[name] = early[name] if same else self._logged.get(name)

    def place(self, within: str = "") -> None:
        """Reads what follows with the values the %LETs run so far leave.

        Those are the values before the block, then those of ``within``.

        Args:
            within: The code of the block that runs before what follows.
        """
        self._doubts = {}
        self._within = within
        self._here = self._replay(self._before + within, self._doubts)

    def in_macro(self) -> bool:
        """Tells whether what is read now stands in the text of a macro.

        A macro parameter there may hold another value than the variable
        has outside.

        Returns:
            True when the last macro marker read is a %macro.
        """
        marks = re.findall(
            r"%(macro|mend)\b", self._before + self._within, re.IGNORECASE
        )
        return bool(marks) and marks[-1].lower() == "macro"

    def two_part(self, code: str) -> str:
        """Puts values into the references in ``code`` that are read wrongly.

        Covers `&&t&i`, `c.&col`, a macro alias, and a SELECT item that is
        only a reference, whose value may list several columns. One that is
        not certain stays as written, for its Gap.

        Args:
            code: The SAS code whose references are given values.

        Returns:
            The code, with the certain references given their values.
        """
        aliases = "".join(
            rf"|&{name}\b\.?"
            for name in re.findall(r"\bas\s+&(\w+)", code, re.IGNORECASE)
        )

        def put(found: re.Match[str]) -> str:
            """Gives one matched reference its value, where that is certain.

            Args:
                found: The match of a reference in the code.

            Returns:
                The value for the reference, or the text as written where
                the value is not certain or not a list of names.
            """
            written = found.group("word")
            if written is None:
                return found.group()
            names = {n.upper() for n in re.findall(r"&(\w+)", written)}
            value, ok = self.resolve(written)
            if not ok or names & self._doubts.keys() or secret_name(written):
                return written
            return (
                value
                if re.fullmatch(r"[\w.]+(?:\s*,\s*[\w.]+)*", value)
                else written
            )

        return re.sub(
            r"'(?:[^']|'')*'"
            rf"|(?P<word>&&[&\w.]*|(?<=[A-Za-z_]\.)&\w+\.?{aliases}"
            r"|(?<![\w&.%])&\w+\.?(?=\s*(?:,|\bfrom\b)))",
            put,
            code,
            flags=re.IGNORECASE,
        )

    def held(self, code: str = "", starts: Iterable[int] = ()) -> macros.Held:
        """Gives what the hand reader needs to follow values by the same rule.

        It holds what ``code`` leaves at each of ``starts``.

        Args:
            code: The code whose values are followed.
            starts: The offsets in ``code`` at which the values are read.

        Returns:
            The values to follow, at each start, by the same rule as the
            log-based reading.
        """
        at = []
        for start in sorted(starts):
            doubts: dict[str, str] = {}
            values = self._replay(code[:start], doubts)
            at.append((code.count("\n", 0, start) + 1, values, doubts))
        ran = frozenset(
            name.split(".")[-1].lower()
            for name in self._mprint_macros.values()
        )
        return macros.Held(
            self._logged, self.supplied, tuple(at), ran, self.answered
        )

    def doubted(self, text: str) -> list[str]:
        """Lists what is not certain about the values ``text`` reads here.

        This is `macro_text.doubted` at this place.

        Args:
            text: The text whose values are read.

        Returns:
            A message for each value that is not certain.
        """
        return macro_text.doubted(text, self._doubts)

    def rests_on_log(self, name: str) -> bool:
        """Tells whether only the log says what the code before here leaves.

        That is so when the code sets ``name`` to what cannot be worked out,
        or calls a macro that is not supplied after setting it. That code
        may have changed since the run the log is of.

        Args:
            name: The macro variable name.

        Returns:
            True when only the log says what ``name`` holds at this place.
        """
        key = name.upper()
        doubts: dict[str, str] = {}
        values = macro_text.replay(
            self._before,
            self._outside_lets,
            {},
            {*self._let_names, key},
            self.shared._replace(supplied=self.supplied),
            doubts,
        )
        if key in values and values[key] is None:
            return True
        return key in self._let_names and key in doubts

    def _replay(
        self, code: str, doubts: dict[str, str] | None = None
    ) -> dict[str, str | None]:
        """Replays the %LETs in ``code`` over the values the log gives.

        Args:
            code: The code whose %LETs are replayed.
            doubts: Receives the names whose values are not certain, when
                given.

        Returns:
            The value of each name after the replay, or None where unknown.
        """
        values, found = self.reading(
            code,
            self._outside_lets,
            self._logged,
            self._let_names,
            self.shared._replace(supplied=self.supplied),
        )
        if doubts is not None:
            doubts.update(found)
        return values

    def value_here(self, name: str) -> str | None:
        """Gives the value of a name at this place, noted as used.

        It is the value read at this place, or else the value that no %LET
        above gives.

        Args:
            name: The macro variable name, in any case.

        Returns:
            The value, or None where it is not known.
        """
        key = name.upper()
        if key in self._here:
            return self._used(key, self._here[key])
        return self._used(key, self._outside_lets(key))

    def _outside_lets(self, name: str) -> str | None:
        """Gives a value that no %LET above gives.

        A name the code only sets further down is not set yet.

        Args:
            name: The macro variable name, in any case.

        Returns:
            The value, or None where no %LET above gives one.
        """
        key = name.upper()
        if key in self._let_names and key not in self._logged:
            return None
        return self._in_scope.get(key, self._resolved.get(key))

    def read_text(self, text: str) -> tuple[str, list[str]]:
        """Reads ``text`` as `macro_text.read_text` does, at this place.

        A password is never read as a name.

        Args:
            text: The text to read.

        Returns:
            The text as read, and the list `macro_text.read_text` returns
            beside it.
        """

        def named(name: str) -> str | None:
            """Gives the value of a name for the reader, hiding a password.

            Args:
                name: The macro variable name.

            Returns:
                The value, the password placeholder for a password, or None
                where the value is not known.
            """
            value = self.value_here(name)
            if value is None:
                return None
            password = in_force().blank_value(value) != value
            if password or secret_name(name):
                return macro_text.PASSWORD
            return value

        return macro_text.read_text(text, named, self.supplied)

    def macro_values(self) -> list[tuple[str, str]]:
        """Lists every (name, value) known, from the log or the code.

        Each macro parameter the log gives is included too. Parameters are
        local to their call, so `resolve` does not use them.

        Returns:
            Every known (name, value) pair.
        """
        return [
            *self._resolved.items(),
            *self._in_scope.items(),
            *self._written,
            *self._parameters,
        ]

    def get(self, name: str) -> str | None:
        """Gives the value of a name in scope, else the value the log states.

        Args:
            name: The macro variable name, in any case.

        Returns:
            The value, or None where it is not known.
        """
        key = name.upper()
        return self._in_scope.get(key, self._resolved.get(key))


_QUOTING = re.compile(
    r"^%(?:nr|b)?(?:quote|str|bquote)\((.*)\)$", re.IGNORECASE | re.DOTALL
)


_STRING = re.compile(r"""'(?:[^']|'')*'|"(?:[^"]|"")*\"""")


def _close_quote(text: str) -> str:
    """Empties the open string of a cut line.

    The string would take in the code after it, and may hold the start of
    a password.

    Args:
        text: The cut line.

    Returns:
        The line up to its open string, with that string emptied, or the
        line as it is where it has no open string.
    """
    masked = _STRING.sub(lambda m: " " * len(m.group()), text)
    opened = re.search(r"""['"]""", masked)
    return text[: opened.start()] + '""' if opened else text


def _table_key(table: tuple[str, str]) -> tuple[str, str]:
    """Upper-cases both parts of a table name.

    Args:
        table: The libref and name of the table.

    Returns:
        The upper-case libref and name.
    """
    return (table[0].upper(), table[1].upper())


def unquote_macro(value: str) -> str:
    """Drops macro quoting functions, so %nrquote(X) is X to the parser.

    Quoting functions may be nested, so they are removed until none is
    left.

    Args:
        value: The text that may be wrapped in quoting functions.

    Returns:
        The text inside the quoting functions.
    """
    while m := _QUOTING.match(value):
        value = m.group(1).strip()
    return value
