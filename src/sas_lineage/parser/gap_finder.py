"""Where a trail breaks: every Gap of a run.

A Gap is a hop missing from the trail. It comes from a macro that is not
supplied and names a table, from a step that writes a column and gives it no
hop, from a hop with no Statement, and from a job whose code is not there.
A column nothing read goes into is not a Gap: it is marked as made in the
job, and the trail ends at it.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field, replace

from sas_lineage.ids import gap_id
from sas_lineage.invariants import SCD2_COLUMNS
from sas_lineage.macro_words import is_sas_own
from sas_lineage.models import (
    Evidence,
    Gap,
    GapReason,
    Job,
    NoStatementReason,
    StatementLocation,
    Table,
)
from sas_lineage.parser import log_counts
from sas_lineage.parser.assembly import Assembly
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.parser.step_writes import (
    MAY_LACK_COLUMNS,
    Hidden,
    StepWrite,
)
from sas_lineage.parser.stub_trace import CARRIED
from sas_lineage.parser.unsettled_names import UnsettledWrite
from sas_lineage.parser.user_library import _outside_brackets
from sas_lineage.parser.user_lineage import copies_all
from sas_lineage.secrets import KnownPasswords
from sas_lineage.translator import macros
from sas_lineage.translator.shared import DEFINITION, Library
from sas_lineage.translator.statements import split_statements
from sas_lineage.translator.tables import scan

_CALL = re.compile(r"%([A-Za-z_]\w*)")
_ARGUMENT = re.compile(r"\s*(?:(\w+)\s*=)?(.*)", re.S)
_TWO_LEVEL = re.compile(r"(?<![\w.&/\\])([A-Za-z_]\w{0,31})\.(\w+)(?![\w.])")
_ONE_LEVEL = re.compile(r"\s*['\"]?([A-Za-z_]\w*)['\"]?\s*")
_READ = frozenset(
    "in inds indata indsn input intable source source_table src from".split()
)
_WRITTEN = frozenset(
    "out outds outdata outdsn output outtable target tgt to dest dim "
    "dim_table".split()
)
# Parameters that hold a table, whether or not its libref is defined.
_TABLE_NAMES = frozenset("memname tbl table_name tablename".split())
_TABLE_PARAMETERS = (
    _READ | _WRITTEN | frozenset("table data ds dsn dataset base".split())
)
_WHY = {
    NoStatementReason.NO_CODE: "only metadata states this hop; no code was "
    "found for it",
    NoStatementReason.MACRO_UNRESOLVED: "the hop is inside a macro "
    "definition, so its code cannot be shown",
    NoStatementReason.LOG_ORIGIN: "only the log shows this hop, and no code "
    "could be taken from it",
}


@dataclass
class MacroCall:
    """A macro call whose code was not read, so its tables are not known.

    The call is not supplied, or it is supplied but its code was not worked
    out (`why`). `reads` are tables it only reads.
    """

    name: str
    supplied: bool
    why: str
    location: StatementLocation
    tables: list[str] = field(default_factory=list)
    reads: list[str] = field(default_factory=list)
    run_as_text: str = ""
    """`call execute` or `dosubl`, when the code was run from a string."""
    not_run: str = ""
    """Why a `%do` loop that writes the table was not run."""


@dataclass
class _Found:
    """A macro call left standing in the code, with where it is and why.

    `arguments` are the (keyword, value) pairs the call gives, the keyword
    empty for a positional one.
    """

    name: str
    arguments: list[tuple[str, str]]
    line: int
    supplied: bool
    why: str
    writes: list[str] = field(default_factory=list)


def _written_by(body: str) -> list[str]:
    """Find the tables that a macro's text names as written.

    A name made with a macro variable is not one, so it is left out.

    Args:
        body: The text of the macro definition.

    Returns:
        The table names the text writes, in the order they are named.
    """
    text = blank_comments(body, statement_start=True)
    found = [m[1] for m in _CREATED.finditer(text)]
    for statement in _DATA.finditer(text):
        found += _OPTIONS.sub(" ", statement[1]).split()
    for statement in _PROCEDURE.finditer(text):
        found += _OUT.findall(statement[0])
    return [
        name
        for name in found
        if _TABLE_NAME.fullmatch(name) and name.lower() != "_null_"
    ]


_DATA = re.compile(r"(?:^|;)\s*data\s+([^;]*)(?=;)", re.I)
_CREATED = re.compile(
    r"\b(?:create\s+(?:table|view)|insert\s+into)\s+([\w.&]+)", re.I
)
_PROCEDURE = re.compile(r"(?:^|;)\s*(?:proc|output)\b[^;]*(?=;)", re.I)
_OUT = re.compile(r"\b(?:out|base)\s*=\s*([\w.&]+)", re.I)
_OPTIONS = re.compile(r"\([^()]*\)")
_TABLE_NAME = re.compile(r"(?:[a-z_]\w*\.)?[a-z_]\w*", re.I)


class _Calls(macros.Expander):
    """Collect the macro calls left standing once the code is worked out.

    Each call is kept with the values its arguments have at that place.
    """

    def __init__(
        self,
        source: str,
        library: Library,
        resolve: Callable[[str], tuple[str, bool]],
    ) -> None:
        """Set up the expansion of the code of one job.

        Args:
            source: The code to expand.
            library: The macro folders of the run.
            resolve: Replaces the macro references left in a value that the
                run has resolved.
        """
        known: dict = {}
        if macros.INTO.search(source) or macros.SYMPUT.search(source):
            source, known = macros.data_values(source)
        super().__init__(source, set(), known)
        self.library = library
        self.follows_goto = True
        self.resolve = resolve
        self.found: list[_Found] = []
        # the text of each `%do` loop left standing, with its line and why
        self.loops: list[tuple[str, int, str]] = []
        self.site: list[int] = []
        # macros a call of which cannot be bound, by name
        self.unbound: dict[str, macros.Macro] = {}

    def bind(
        self,
        name: str,
        macro: macros.Macro,
        args: list[str],
        line: int,
        carried: dict[str, str | None] | None = None,
    ) -> object:
        """Bind the arguments of a call, and note the macros it cannot bind.

        When the binding is refused, the macro is kept in `unbound`, so the
        tables it writes can still be found.

        Args:
            name: The name of the macro called.
            macro: The definition of the macro.
            args: The arguments of the call, as written.
            line: The line of the call.
            carried: The values carried into the call, if any.

        Returns:
            What the base class binds the call to.

        Raises:
            macros.Unsupported: The call cannot be bound, and so the
                expansion stops here.
        """
        try:
            return super().bind(name, macro, args, line, carried)
        except macros.Unsupported:
            # the user reader works out more: what it binds, it reads
            self.for_columns = True
            try:
                super().bind(name, macro, args, line)
            except macros.Unsupported:
                self.unbound[name] = macro
            finally:
                self.for_columns = False
            raise

    def call(
        self, name: str, text: str, i: int, after: int, line0: int
    ) -> int:
        """Expand a macro call, keeping the line it sits on as its site.

        Args:
            name: The name of the macro called.
            text: The code the call is in.
            i: The offset of the call in `text`.
            after: The offset just after the call's name.
            line0: The line the code starts on.

        Returns:
            The offset in `text` where expansion goes on after the call.
        """
        self.site.append(line0 + text.count("\n", 0, i))
        try:
            return super().call(name, text, i, after, line0)
        finally:
            self.site.pop()

    def raw(
        self,
        text: str,
        start: int,
        end: int,
        line0: int,
        why: str,
        branch: str = "",
    ) -> int:
        """Keep a construct as written, noting its calls and any loop in it.

        A `%do` loop or a `%goto` is kept in `loops`, with its line, so the
        Gap for it can be shown.

        Args:
            text: The code the construct is in.
            start: The offset where the construct starts.
            end: The offset where the construct ends.
            line0: The line the code starts on.
            why: Why the construct is not worked out.
            branch: The `%if` the construct is in, if it is a branch.

        Returns:
            The offset where expansion goes on, which is `end`.
        """
        self.collect(text, start, end, line0, why)
        if why.startswith("%goto") or _LOOP.search(text, start, end):
            line = line0 + text.count("\n", 0, start)
            line = self.site[0] if self.site else line
            self.loops.append((text[start:end], line, why))
        return super().raw(text, start, end, line0, why, branch)

    def collect(
        self, text: str, start: int, end: int, line0: int, why: str
    ) -> None:
        """Record each macro call in a span of code that is kept as written.

        Calls that are built in are not recorded. A call whose macro is
        unbound takes the tables that its definition writes.

        Args:
            text: The code the span is in.
            start: The offset where the span starts.
            end: The offset where the span ends.
            line0: The line the code starts on.
            why: Why the span is not worked out.
        """
        shown = blank_comments(
            text[start:end],
            statement_start=True,
            macro_call_ends_statement=True,
        )
        for m in _CALL.finditer(shown):
            name = m.group(1).lower()
            if is_sas_own(name, self.supplied):
                continue
            arguments = []
            if shown.startswith("(", m.end()):
                close = self.paren_end(shown, m.end())
                inside = shown[m.end() + 1 : close if close > 0 else None]
                for part in self.split_commas(inside):
                    key, value = _ARGUMENT.match(part).groups()
                    arguments.append(
                        ((key or "").lower(), self.filled(value.strip()))
                    )
            line = line0 + text.count("\n", 0, start + m.start())
            self.found.append(
                _Found(
                    name,
                    arguments,
                    self.site[0] if self.site else line,
                    self.supplied(name),
                    why,
                )
            )
            if name in self.unbound:
                # none of its steps are read: what it writes has the Gap
                body = self.unbound[name].body
                self.found[-1].writes = _written_by(body)

    def supplied(self, name: str) -> bool:
        """Check whether the macro is defined in the run or its libraries.

        Args:
            name: The name of the macro.

        Returns:
            True when the macro has a definition the run can read.
        """
        return (
            name in self.macros
            or self.library.macro_file(name, True) is not None
        )

    def filled(self, value: str) -> str:
        """Replace the macro variables in a value with the ones that are known.

        Args:
            value: The value, which may hold macro references.

        Returns:
            The value with the known references replaced, as far as they
            can be resolved.
        """

        def known(m: re.Match[str]) -> str:
            """Give the known value of a macro reference, or keep it.

            Args:
                m: The match of the reference.

            Returns:
                The value held for the reference, or the reference as written.
            """
            held = self.find(m.group(1).lower())
            return held.text if held is not None else m.group(0)

        for _ in range(5):
            value = macros.ONE_REF.sub(known, value)
        return self.resolve(value)[0]


def _side(key: str) -> str:
    """Tell which side of a job a parameter name is on.

    Args:
        key: The parameter name, in lower case.

    Returns:
        "r" for an input, "w" for an output, or "" when neither.
    """
    if key.startswith(("in", "src", "source", "from")):
        return "r"
    return (
        "w" if key.startswith(("out", "tgt", "target", "to", "dest")) else ""
    )


def _named(
    arguments: list[tuple[str, str]],
    is_libref: Callable[[str], bool],
) -> Iterator[tuple[str, list[tuple[str, str, bool]]]]:
    """Find the tables that each argument of a macro call names.

    A libref in one parameter and a table's name in another are one table
    when they are on the same side (`inlib` and `inds`), or when the libref
    is the only one.

    Args:
        arguments: The (keyword, value) pairs of the call. The keyword is
            empty for a positional argument.
        is_libref: Tells whether a name is a libref of the run.

    Yields:
        For each argument, its keyword and the (libref, name, paired) tables
        it names. The paired flag is True when the libref and name are one
        table.
    """
    alone = [_ONE_LEVEL.fullmatch(v) for _, v in arguments]
    librefs = {
        n: (key, m.group(1))
        for n, ((key, _), m) in enumerate(zip(arguments, alone))
        if m
        and key not in _TABLE_PARAMETERS
        and ("lib" in key or is_libref(m.group(1)))
    }
    tables: dict[int, str] = {}
    for n, ((key, _), m) in enumerate(zip(arguments, alone)):
        if not m or n in librefs:
            continue
        if not key:
            before = librefs.get(n - 1)
            if before and not before[0]:
                tables[n] = before[1]
        elif key in _TABLE_PARAMETERS or key in _TABLE_NAMES:
            same = [v for k, v in librefs.values() if _side(k) == _side(key)]
            pool = same or [v for _, v in librefs.values()]
            if len(set(pool)) == 1:
                tables[n] = pool[0]
    paired = {v.upper() for v in tables.values()}
    for n, ((key, value), m) in enumerate(zip(arguments, alone)):
        names = [(lib, name, False) for lib, name in _TWO_LEVEL.findall(value)]
        if n in tables:
            names.append((tables[n], m.group(1), True))
        elif m and not (n in librefs and m.group(1).upper() in paired):
            names.append(("WORK", m.group(1), False))
        yield key, names


_LOOP = re.compile(r"%do\s+(?:[&\w]+\s*=|%while\b|%until\b)", re.I)
# where a statement names the table it writes
_TARGET = re.compile(
    r"(?:\A|%then|%else)\s*data\b(?!\s*=)([^/]*)"
    r"|\b(?:create\s+(?:table|view)|insert\s+into)\s+(\S+)"
    r"|\b(?:base|out)\s*=\s*(\S+)",
    re.I,
)


def _loop_writes(
    loops: list[tuple[str, int, str]],
    table_of: Callable[..., str],
    place: Callable[[int], StatementLocation],
) -> tuple[list[MacroCall], list[tuple[str, str]]]:
    """Find what the loops left standing write.

    A table named outright is a call's write. For a name that the macro code
    makes, the statement is kept as written, since it cannot be known.

    Args:
        loops: The (text, line, why) of each loop left standing.
        table_of: Gives the table for a libref and name, as
            (libref, name, is_work) does.
        place: Gives the location for a line of the code.

    Returns:
        The calls that write the tables the loops name, and the (what, text)
        of each statement that makes a name it cannot see.
    """
    calls: list[MacroCall] = []
    unseen: list[tuple[str, str]] = []
    for text, line, why in dict.fromkeys(loops):
        shown = blank_comments(text, statement_start=True)
        # a label would hide the step that follows it
        shown = re.sub(r"(?<![^;\s])%\w+\s*:", "", shown)
        outright = []
        for statement in split_statements("", shown):
            words = " ".join(statement.text.split()).rstrip(";")
            flat = _outside_brackets(words)
            made = any(
                set("&%") & set("".join(filter(None, m.groups())))
                for m in _TARGET.finditer(flat)
            )
            if made:
                unseen.append(
                    (
                        "a %do loop was not run, so what this makes is not "
                        f"in the lineage: {words}",
                        words,
                    )
                )
            else:
                outright.append(statement)
        seen = scan(tuple(outright))
        reads = [
            table_of(lib, name, True)
            for lib, name, _ in seen.reads
            if not set("&%") & set(lib + name)
        ]
        for table in dict.fromkeys(
            table_of(lib, name, True) for lib, name, _ in seen.writes
        ):
            calls.append(
                MacroCall(
                    "do",
                    True,
                    why,
                    place(line),
                    [table],
                    [t for t in dict.fromkeys(reads) if t != table],
                    not_run=(
                        f"code after a %goto may not run: {why}"
                        if why.startswith("%goto")
                        else "a %do loop that writes this table was not run: "
                        + why
                    ),
                )
            )
    return calls, unseen


_RUN = re.compile(r"\b(call\s+execute|dosubl)\s*(?=\()", re.I)
_LITERALS = re.compile(
    r"\s*(?:(?:'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\")\s*(?:\|\||!!)?\s*)+"
)
_LITERAL = re.compile(r"'((?:[^']|'')*)'|\"((?:[^\"]|\"\")*)\"")


def run_text(
    code: str,
    library: Library,
    resolve: Callable[[str], tuple[str, bool]],
    table_of: Callable[..., str],
    place: Callable[[int], StatementLocation],
    is_libref: Callable[[str], bool],
) -> tuple[list[MacroCall], list[tuple[str, str]]]:
    """Find the tables that code a job runs from a string writes and reads.

    A constant string is read for the tables it names, as a macro call's text
    is. Any other string cannot be seen, so it is returned as unseen.

    Args:
        code: The code of the job that holds the run call.
        library: The macro folders of the run.
        resolve: Replaces the macro references left in a value.
        table_of: Gives the table for a libref and name, as
            (libref, name, is_work) does.
        place: Gives the location for a line of the code.
        is_libref: Tells whether a name is a libref of the run.

    Returns:
        The calls the run makes, and the (what, text) of each run that
        cannot be seen.
    """
    shown = blank_comments(code, statement_start=True)
    calls = _Calls(code, library, resolve)
    found: list[MacroCall] = []
    unseen: list[tuple[str, str]] = []
    traced = macros.run_time_calls(code, library).settled
    defined = {n.lower() for n in DEFINITION.findall(code)}
    for m in _RUN.finditer(shown):
        close = calls.paren_end(shown, m.end())
        inside = shown[m.end() + 1 : close if close > 0 else None]
        how = " ".join(m.group(1).lower().split())
        parts = calls.split_commas(inside)
        argument = parts[0] if parts else ""
        if any(lo <= m.start() < hi for lo, hi in traced):
            continue
        text = ""
        if _LITERALS.fullmatch(argument):
            for single, double in _LITERAL.findall(argument):
                text += single.replace("''", "'") or resolve(double)[0]
        if not text or "&" in text:
            call = f"{how}({argument.strip()})"
            unseen.append(
                (f"code made at run time cannot be seen: {call}", call)
            )
            continue
        seen = scan(tuple(split_statements("", text)))
        writes = [table_of(lib, name, True) for lib, name, _ in seen.writes]
        reads = [table_of(lib, name, True) for lib, name, _ in seen.reads]
        inner_calls, inner_unseen = unread_calls(
            text, library, resolve, table_of, place, is_libref
        )
        unseen += inner_unseen
        line = shown.count("\n", 0, m.start()) + 1
        for inner in inner_calls:
            if inner.supplied or inner.name in defined:
                writes += inner.tables
            else:
                # told as the same call is in open code
                writes = [t for t in writes if t not in inner.tables]
                found.append(replace(inner, location=place(line)))
        found.append(
            MacroCall(
                how,
                True,
                "",
                place(line),
                list(dict.fromkeys(writes)),
                list(dict.fromkeys(reads)),
                how,
            )
        )
    return found, unseen


def unread_calls(
    code: str,
    library: Library,
    resolve: Callable[[str], tuple[str, bool]],
    table_of: Callable[..., str],
    place: Callable[[int], StatementLocation],
    is_libref: Callable[[str], bool],
) -> tuple[list[MacroCall], list[tuple[str, str]]]:
    """Find the macro calls of a code whose macro was not read.

    Each call is kept with the tables its arguments name. A loop that was not
    run also writes its tables (see `_loop_writes`), so those are included.

    Args:
        code: The code to search.
        library: The macro folders of the run.
        resolve: Replaces the macro references left in a value.
        table_of: Gives the id of the table a name may mean, told whether the
            parameter is one that holds a table.
        place: Gives the location for a line of the code.
        is_libref: Tells whether a name is a libref of the run.

    Returns:
        The calls found, and the (what, text) of each statement that cannot
        be seen.
    """
    calls = _Calls(code, library, resolve)
    try:
        calls.run()
    except Exception as error:  # as `macros.expand`: never raises
        why = f"macro code could not be worked out ({type(error).__name__})"
        calls.found.clear()
        calls.collect(code, 0, len(code), 1, why)
    out = []
    for call in calls.found:
        roles: dict[str, list[str]] = {}
        for key, names in _named(call.arguments, is_libref):
            role = (key in _READ and "r") or (key in _WRITTEN and "w") or ""
            for library_name, name, paired in names:
                holds = paired or key in _TABLE_PARAMETERS
                ident = table_of(library_name, name, holds)
                roles.setdefault(role, []).append(ident)
        # `in=` and `out=` together say which way the data goes; one of
        # them alone does not say the macro leaves its table as it was.
        reads = roles.get("r", []) if roles.get("w") else []
        for written in call.writes:
            libref, _, name = written.upper().rpartition(".")
            libref = libref or "WORK"
            roles.setdefault("w", []).append(
                table_of(libref, name, True, True)
            )
        named = [
            t
            for role in ("w", "", "r")
            for t in roles.get(role, [])
            if t not in reads
        ]
        out.append(
            MacroCall(
                call.name,
                call.supplied,
                call.why,
                place(call.line),
                list(dict.fromkeys(named)),
                list(dict.fromkeys(reads)),
            )
        )
    looped, unseen = _loop_writes(calls.loops, table_of, place)
    return out + looped, unseen


def placed_names(
    target: str,
    inputs: list[tuple[str, list[str] | None]],
    read: set[str],
) -> set[tuple[str, str, str]]:
    """Place each name a step reads on the input that holds it.

    A name goes to the one known input that lists it, or else to the only
    input whose columns are not known. With two unknown inputs, a name that
    no known input lists stays unplaced.

    Args:
        target: The table the step writes.
        inputs: Each input table with its columns, or None when not known.
        read: The names the step reads.

    Returns:
        The (target, input, name) of each placed name.
    """
    held = [
        {n.upper() for n in names} for _, names in inputs if names is not None
    ]
    known = [table for table, names in inputs if names is not None]
    sole = len(inputs) - len(known) == 1 and bool(known)
    placed = set()
    for name in {n.upper() for n in read}:
        holders = sum(name in names for names in held)
        if holders == 1:
            tables = known
        elif not holders and sole:
            tables = [table for table, _ in inputs]
        else:
            continue
        placed |= {(target, table, name) for table in tables}
    return placed


@dataclass
class JobTrail:
    """Hold what one job's run left for the Gaps.

    Each field records one kind of fact that a Gap is made from.
    """

    # tables whose every column the generated code states
    whole: set[str] = field(default_factory=set)
    writes: list[StepWrite] = field(default_factory=list)
    calls: list[MacroCall] = field(default_factory=list)
    unread: list[StepWrite] = field(default_factory=list)
    """Writes made after an `%include` that was not read, for the Gaps:
    one a table for each such statement, `more` saying why."""
    named: list[Table] = field(default_factory=list)
    """Tables the arguments of `calls` name, real as far as is known."""
    scd2_targets: set[str] = field(default_factory=set)
    scd2_unsourced: set[str] = field(default_factory=set)
    ran: set[tuple[str, int]] = field(default_factory=set)
    """`macros.Expansion.ran` as the user reader read the job."""
    partly: set[int] = field(default_factory=set)
    """Lines of the steps the user reader could not put into SQL."""
    copied: set[tuple[str, frozenset[str]]] = field(default_factory=set)
    """(library, tables left out) of each copy of tables not listed."""
    hashed: set[tuple[str, str]] = field(default_factory=set)
    """(library, table) read after a hash object wrote a table whose name
    is made at run time, which may be this one."""
    hidden: list[Hidden] = field(default_factory=list)
    supplied: set[str] = field(default_factory=set)
    """Macros of `hidden` we have and could not work out."""
    made: dict[str, set[str]] = field(default_factory=dict)
    """Table -> columns a step's own text makes from nothing."""
    dropped: set[str] = field(default_factory=set)
    """Columns the job writes and then takes away from the table again."""

    placed: set[tuple[str, str, str]] = field(default_factory=set)
    """(table written, input, name) where a later reading of the step
    found the one input that holds the name, or takes every input to."""
    # (table, columns, appended) for each count the job's log states
    counts: list[tuple[str, int, bool]] = field(default_factory=list)
    log_fits: bool = False
    """Whether the log may be taken to be of this program."""
    unnamed: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    """(step, table written) -> tables the Statement from the log reads
    and the metadata draws no hop from."""

    def forget(self, columns: set[str]) -> None:
        """Drop the columns from every write, as if the job never named them.

        Args:
            columns: The columns to drop.
        """
        for write in self.writes:
            for held in (write.traced, write.made, write.kept):
                held -= columns
            for column in columns:
                write.lost.pop(column, None)
                write.broken.pop(column, None)


def blank_trail(trail: JobTrail, passwords: KnownPasswords) -> None:
    """Blank the passwords in the words a trail holds.

    Args:
        trail: A job's trail; changed in place.
        passwords: The passwords to blank.
    """
    for write in [*trail.writes, *trail.unread]:
        write.more = passwords.blank(write.more)
        for column, (reason, why, tables) in write.lost.items():
            write.lost[column] = (reason, passwords.blank(why), tables)
    for call in trail.calls:
        call.why = passwords.blank(call.why)


def _counted(
    lost: dict[str | None, tuple[GapReason, str, list[str]]],
    write: StepWrite,
    counted: list[log_counts.Differs],
) -> dict[str | None, tuple[GapReason, str, list[str]]]:
    """Add to the lost columns the Gap that states each count that differs.

    Args:
        lost: The lost columns of the table, with their Gaps.
        write: The table the counts are for.
        counted: The counts from the log that differ from the table's.

    Returns:
        The lost columns, with the differing counts added to the Gap of the
        table under the None key.
    """
    for found in counted:
        reason, why, sources = lost.get(None) or (
            GapReason.NO_SOURCE_FOUND,
            "",
            write.sources,
        )
        lost[None] = (
            reason,
            "; ".join(filter(None, [why, str(found)])),
            sources,
        )
    return lost


def _in_run_order(writes: list[StepWrite]) -> list[StepWrite]:
    """Sort the writes by the line each step starts on.

    The readers do not add writes in the order of the program. Where the
    lines are not all of one file, the order they were added in is kept.

    Args:
        writes: The writes to sort.

    Returns:
        The writes in the order the program runs them, or in the order given
        when their lines cannot be compared.
    """
    places = [w.location for w in writes]
    if any(p is None for p in places) or (
        len({(p.kind, p.path) for p in places}) > 1
    ):
        return writes
    return sorted(writes, key=lambda w: w.location.start_line)


class GapFinder:
    """Work out the Gap that each missing or unsure part of the lineage has.

    Built from the Provenance as it stands, then asked for every Gap with
    `find`.
    """

    def __init__(
        self,
        assembly: Assembly,
        jobs: dict[str, Job],
        trails: dict[str, JobTrail],
        coded: set[str],
        staged: set[str],
    ) -> None:
        """Index the Provenance as it stands.

        Args:
            assembly: The Provenance under construction; `find` sets
                `generated_in` on its columns.
            jobs: Each job by id.
            trails: The trail of each job.
            coded: Ids of the jobs that have code.
            staged: Ids of the SCD2 loader targets whose columns are not
                all known.
        """
        columns = assembly.columns
        edges = assembly.hops
        self.statements = assembly.statements
        self.staged = staged
        self.tables = assembly.tables
        self.columns = columns
        self.jobs = jobs
        self.edges = edges
        # (job, step, table) -> the columns that have a hop there
        self.hops: dict[tuple[str, str, str], set[str]] = {}
        for e in edges:
            table = columns[e.mart_column_id].table_id
            key = (e.job_id, e.step_name, table)
            self.hops.setdefault(key, set()).add(e.mart_column_id)
        self.table_edges = assembly.table_lineage
        self.trails = trails
        self.coded = coded
        self.known: dict[str, list[str]] = {}
        for column in columns.values():
            self.known.setdefault(column.table_id, []).append(column.id)
        self.gaps: list[Gap] = []
        self.made: dict[str, dict[str, None]] = {}
        self.kept: set[str] = set()
        self.nth: Counter = Counter()
        # Where hidden code already gave the Gap: (job, column or table).
        self.covered: set[tuple[str, str]] = set()

    def find(self, stitched: set[str]) -> list[Gap]:
        """Find every Gap, and set `generated_in` on the columns.

        Args:
            stitched: The hop ids that are on a trail.

        Returns:
            Every Gap of the lineage.
        """
        for job_id, trail in self.trails.items():
            self._hidden(job_id, trail)
            self._calls(job_id, trail)
            self._writes(job_id, trail)
            self._unread(job_id, trail)
            self._unnamed(job_id, trail)
        self._no_statement(stitched)
        self._no_job_code()
        self._part_copied()
        self._copied()
        self._hashed()
        self._the_rest()
        self._families()
        for ident, jobs in self.made.items():
            self.columns[ident].generated_in = sorted(jobs)
        return self.gaps

    def _unnamed(self, job_id: str, trail: JobTrail) -> None:
        """Add a Gap to each table whose log Statement reads unnamed tables.

        Args:
            job_id: The job the trail belongs to.
            trail: The trail of the job.
        """
        for (step_name, table), names in trail.unnamed.items():
            self._add(
                job_id,
                step_name,
                table,
                None,
                GapReason.NO_SOURCE_FOUND,
                f"the Statement the log shows reads {', '.join(names)}, "
                "which the metadata does not name as a source of this step, "
                "so no hop comes from there",
                [],
            )

    def _part_copied(self) -> None:
        """Add a Gap to each table that copies all columns of a staged table.

        A staged table is an SCD2 loader target whose columns are only partly
        known, so the copy may hold columns that are not known.
        """
        # (job, step, target, source) -> the column hops between the two
        reads: dict[tuple[str, str, str, str], list] = {}
        for table_edge in self.table_edges:
            if table_edge.source_table_id in self.staged:
                key = (
                    table_edge.job_id,
                    table_edge.step_name,
                    table_edge.target_table_id,
                    table_edge.source_table_id,
                )
                reads.setdefault(key, [])
        for edge in self.edges:
            source = self.columns[edge.source_column_id].table_id
            if source in self.staged:
                target = self.columns[edge.mart_column_id].table_id
                key = (edge.job_id, edge.step_name, target, source)
                reads.setdefault(key, []).append(edge)
        for (job_id, step_name, target, source), edges in reads.items():
            if target == source:
                continue
            table = self.tables[source]
            label = f"{table.libref}.{table.name}"
            made = self.tables[target]
            names = {self.columns[e.source_column_id].name for e in edges}
            ids = {e.statement_id for e in edges if e.statement_id}
            # a step that drops every known column has no hop to point at it
            statements = [self.statements[i] for i in ids] or [
                s
                for s in self.statements.values()
                if s.job_id == job_id and target in s.writes
            ]
            if any(
                copies_all(s, label, f"{made.libref}.{made.name}", names)
                for s in statements
            ):
                self._add(
                    job_id,
                    step_name,
                    target,
                    None,
                    GapReason.NO_SOURCE_FOUND,
                    f"it copies every column of {label}, of which only the "
                    "columns its SCD2 loader stages are known, so it may "
                    "have more",
                    [source],
                )

    def _families(self) -> None:
        """Add the table Gap that stays beside each Column family.

        A copy of a family under its own name is also treated as part of the
        family.
        """
        into = {e.mart_column_id: e for e in self.edges}
        # a copy of a family under its own name is that family still
        copied = True
        while copied:
            copied = False
            for e in self.edges:
                source = self.columns[e.source_column_id]
                target = self.columns[e.mart_column_id]
                if source.family and not target.family:
                    if target.name.lower() == source.name.lower():
                        target.family, copied = source.family, True
        for ident, column in self.columns.items():
            if column.family and (edge := into.get(ident)):
                self._add(
                    edge.job_id,
                    edge.step_name,
                    column.table_id,
                    None,
                    GapReason.DYNAMIC_COLUMN_NAME,
                    f"the rows decide the names {column.name} stands for",
                    [
                        self.columns[e.source_column_id].table_id
                        for e in self.edges
                        if e.mart_column_id == ident
                    ],
                )

    def unsettled(
        self,
        writes: list[tuple[UnsettledWrite, list[str]]],
        targets: dict[UnsettledWrite, str],
    ) -> list[UnsettledWrite]:
        """Add a Gap to each column read of a table an unsettled write may be.

        Run after `find`. A WORK table is looked for in its own job, a
        permanent one in every job. A table that no step is shown to write
        is the one an unsettled write may be.

        Args:
            writes: Each unsettled write, with the sources it may read.
            targets: The table each unsettled write is the row of, if any.

        Returns:
            The unsettled writes that no read took up.
        """
        written = {(e.job_id, e.target_table_id) for e in self.table_edges}
        written |= {
            (job, w.table_id)
            for job, trail in self.trails.items()
            for w in trail.writes
        }
        anywhere = {table for _, table in written}
        reads = dict.fromkeys(
            (e.job_id, e.source_table_id) for e in self.table_edges
        )
        columns: dict[tuple[str, str], dict[str, str]] = {}
        for e in self.edges:
            read = self.columns[e.source_column_id].table_id
            of = columns.setdefault((e.job_id, read), {})
            of[e.source_column_id] = e.step_name
        taken: set[UnsettledWrite] = set()
        for job, ident in reads:
            table = self.tables[ident]
            own = table.libref.upper() == "WORK"
            if ((job, ident) in written) if own else (ident in anywhere):
                continue
            here = [
                (write, sources)
                for write, sources in writes
                if (write.job == job or not own)
                and write.may_be(table.libref, table.name)
            ]
            if not here:
                continue
            taken.update(write for write, _ in here)
            sources = [s for _, found in here for s in found]
            write = here[0][0]
            context = (
                f"the step at line {write.line} of job {write.job} writes "
                f"{write.name}, which may be this table: {write.missing} "
                "is not known"
            )
            read_columns = columns.get((job, ident), {None: ""})
            for column, step in read_columns.items():
                self._add_or_source(job, step, ident, column, context, sources)
        for write, sources in writes:
            self._add_uncounted(write, sources)
        # after the reads are matched, so no read's Gap moves to these rows
        self._add_targets(writes, targets)
        return [write for write, _ in writes if write not in taken]

    def _add_targets(
        self,
        writes: list[tuple[UnsettledWrite, list[str]]],
        targets: dict[UnsettledWrite, str],
    ) -> None:
        """Add a Gap, for each job, on the row of a table written unsettled.

        Args:
            writes: Each unsettled write, with the sources it may read.
            targets: The table each unsettled write is the row of.
        """
        rows: dict[tuple[str, str], list] = {}
        for write, sources in writes:
            if write in targets:
                key = (write.job, targets[write])
                rows.setdefault(key, []).append((write, sources))
        for (job, ident), here in rows.items():
            lines = sorted({w.line for w, _ in here})
            missing = "; ".join(dict.fromkeys(w.missing for w, _ in here))
            refs = [
                ref
                for ref in dict.fromkeys(
                    f"&{n}" for w, _ in here for n in w.rests_on + w.counts
                )
                if not re.search(rf"{ref}\b", missing, re.I)
            ]
            rests = f"; it also rests on {', '.join(refs)}" if refs else ""
            step = "step at line" if len(lines) == 1 else "steps at lines"
            self._add(
                job,
                "",
                ident,
                None,
                GapReason.NO_SOURCE_FOUND,
                f"the {step} {', '.join(map(str, lines))} of job "
                f"{self.jobs[job].name} "
                f"{'writes' if len(lines) == 1 else 'write'} "
                f"{here[0][0].name}, and no columns are listed, as the name "
                f"does not settle: {missing}{rests}",
                [s for _, found in here for s in found],
            )

    def _add_uncounted(
        self, write: UnsettledWrite, sources: list[str]
    ) -> None:
        """Add a Gap for a loop that writes tables an unknown number of times.

        The Gap is put on the table the loop reads, since none of the tables
        it writes can be named.

        Args:
            write: The unsettled write made by the loop.
            sources: The tables the loop may read.
        """
        read = [s for s in sources if s in self.tables]
        if not write.counts or not read:
            return
        names = ", ".join(f"&{n}" for n in write.counts)
        self._add(
            write.job,
            "%do",
            read[0],
            None,
            GapReason.NO_SOURCE_FOUND,
            f"the %do loop at line {write.line} of job "
            f"{self.jobs[write.job].name} writes {write.name}, as often as "
            f"{names} says, which is not known. The answers file may give "
            f"each value: macro_variable {', '.join(write.counts)}, "
            f"fingerprint {write.loop}",
            sources,
        )

    def _add_or_source(
        self,
        job_id: str,
        step_name: str,
        table_id: str,
        column: str | None,
        context: str,
        sources: list[str],
    ) -> None:
        """Add the sources to a Gap already there, or else add one.

        Args:
            job_id: The job the Gap is for.
            step_name: The step the Gap is on.
            table_id: The table the Gap is on.
            column: The column the Gap is on, or None for the table.
            context: What the Gap says of the unknown.
            sources: The tables the Gap may come from.
        """
        there = [
            g
            for g in self.gaps
            if (g.job_id, g.table_id, g.column_id)
            == (job_id, table_id, column)
        ]
        for gap in there:
            gap.source_table_ids = list(
                dict.fromkeys([*gap.source_table_ids, *sources])
            )
        if not there:
            self._add(
                job_id,
                step_name,
                table_id,
                column,
                GapReason.NO_SOURCE_FOUND,
                context,
                sources,
            )

    def _add(
        self,
        job_id: str,
        step_name: str,
        table_id: str,
        column: str | None,
        reason: GapReason,
        context: str,
        sources: Iterable[str],
        macro: str | None = None,
        location: StatementLocation | None = None,
    ) -> None:
        """Record a Gap, with a new id, for a missing or unsure hop.

        Args:
            job_id: The job the Gap is for.
            step_name: The step the Gap is on.
            table_id: The table the Gap is on.
            column: The column the Gap is on, or None for the table.
            reason: Why the lineage is missing.
            context: What the Gap says of the unknown.
            sources: The tables the Gap may come from.
            macro: The macro that makes the step, if any.
            location: Where the step is in the code, if known.
        """
        maker = macro or re.sub(r"_\d+(?=\.|$)", "", step_name)
        key = (job_id, reason, maker, column or table_id)
        self.gaps.append(
            Gap(
                id=gap_id(*key, self.nth[key]),
                job_id=job_id,
                step_name=step_name,
                table_id=table_id,
                column_id=column,
                reason=reason,
                context=context,
                macro=macro,
                location=location,
                source_table_ids=[
                    t
                    for t in dict.fromkeys(sources)
                    if t != table_id and t in self.tables
                ],
            )
        )
        self.nth[key] += 1

    # -- code inside a step

    def _hidden(self, job_id: str, trail: JobTrail) -> None:
        """Add a Gap for each hidden code of a job that the lineage misses.

        Code hidden in a step, such as an include or a macro that was not read,
        gives a Gap on the columns it may change. A column is not listed when
        a hop already comes from another input for it.

        Args:
            job_id: The job the trail belongs to.
            trail: The trail of the job.
        """
        told = self._told(job_id)
        for hidden in trail.hidden:
            table = hidden.table_id
            if hidden.unplaced and all(
                (table, source, hidden.unplaced) in trail.placed
                for source in hidden.sources
            ):
                continue
            columns = self.known.get(table, [])
            if hidden.columns is not None:
                columns = [c for c in columns if c in hidden.columns]
            if hidden.why and not hidden.out_of_sight:
                columns = [c for c in columns if c not in told]
            # no columns at all: one SAS names itself
            elif hidden.columns == set() or not self.known.get(table):
                columns = [None]
            include = hidden.name in ("include", "inc")
            macro = None if include else hidden.name
            if hidden.why:
                macro = None
                reason = GapReason.NO_SOURCE_FOUND
                context = hidden.why
            elif include:
                reason = GapReason.STEP_NOT_READ
                context = (
                    hidden.said or "a file the step includes was not read"
                )
            elif macro in trail.supplied:
                reason = GapReason.STEP_NOT_READ
                context = f"the code of %{macro} was not read in the step"
            else:
                reason = GapReason.MACRO_NOT_SUPPLIED
                context = (
                    f"the code of %{macro} was not supplied, and it is part "
                    "of the step"
                )
            for column in columns:
                if (job_id, column or table) in self.covered:
                    continue
                self.covered.add((job_id, column or table))
                self._add(
                    job_id,
                    hidden.step_name,
                    table,
                    column,
                    reason,
                    context,
                    hidden.sources,
                    macro,
                    hidden.location,
                )

    # -- macros

    def _calls(self, job_id: str, trail: JobTrail) -> None:
        """Add a Gap for each macro call of a job whose code is not known.

        Args:
            job_id: The job the trail belongs to.
            trail: The trail of the job.
        """
        for call in trail.calls:
            for table in call.tables:
                if table not in self.tables:
                    continue
                sources = [t for t in call.tables if t != table] + call.reads
                sources += [
                    s
                    for w in trail.writes
                    if w.wrapped and w.table_id == table
                    for s in w.sources
                ]
                columns = self.known.get(table, [None])
                if call.run_as_text:
                    reason = GapReason.STEP_NOT_READ
                    context = (
                        f"the code run by {call.run_as_text} was not read"
                    )
                elif call.not_run:
                    reason = GapReason.STEP_NOT_READ
                    context = call.not_run
                elif call.supplied:
                    reason = GapReason.STEP_NOT_READ
                    context = (
                        f"the code of %{call.name} was not read: {call.why}"
                    )
                    hopped = self._targets(job_id)
                    columns = [c for c in columns if c not in hopped]
                else:
                    reason = GapReason.MACRO_NOT_SUPPLIED
                    context = (
                        f"the code of %{call.name} was not supplied, so what "
                        "it does to this table is not known"
                    )
                for column in columns:
                    if (job_id, column or table) in self.covered:
                        continue
                    self._add(
                        job_id,
                        "run_text"
                        if call.run_as_text
                        else "do_loop"
                        if call.not_run
                        else f"macro_{call.name}",
                        table,
                        column,
                        reason,
                        context,
                        sources,
                        None
                        if call.run_as_text or call.not_run
                        else call.name,
                        call.location,
                    )

    def _targets(self, job_id: str) -> set[str]:
        """Find the mart columns of a job that have a hop.

        Args:
            job_id: The job to look at.

        Returns:
            The ids of the mart columns that a hop of the job reaches.
        """
        return {e.mart_column_id for e in self.edges if e.job_id == job_id}

    # -- steps

    def _told(self, job_id: str) -> set[str]:
        """Find the columns of a job whose hop came from another input.

        Such a hop is one the code does not show: the log or the metadata may
        say what the code hides. A columns export says what a source holds,
        not what the code does with it, so its hops are not counted.

        Args:
            job_id: The job to look at.

        Returns:
            The ids of the mart columns of the job that have such a hop.
        """
        return {
            e.mart_column_id
            for e in self.edges
            if e.job_id == job_id
            and e.evidence
            not in (Evidence.PARSED_SQL, Evidence.COLUMNS_EXPORT)
        }

    def _writes(self, job_id: str, trail: JobTrail) -> None:
        """Add a Gap for each table a step writes that its columns miss.

        The counts of the log are checked against the writes, and a count
        that differs is stated on the Gap of its table.

        Args:
            job_id: The job the trail belongs to.
            trail: The trail of the job.
        """
        named = {(c.name, t) for c in trail.calls for t in c.tables}
        by_call = {t for _, t in named}
        told = self._told(job_id)
        writes = _in_run_order(trail.writes)
        differs, same = log_counts.check(
            trail.counts,
            [w.table_id for w in writes],
            lambda i: len(self._listed(job_id, writes[i])),
            lambda t: len(self.known.get(t, [])),
            {self.columns[c].table_id for c in self._targets(job_id)},
        )
        wrong: dict[int, list[log_counts.Differs]] = {}
        for found in differs:
            if found.write is None:
                if (job_id, found.table_id) not in self.covered:
                    self._add(
                        job_id,
                        "",
                        found.table_id,
                        None,
                        GapReason.NO_SOURCE_FOUND,
                        str(found),
                        [],
                    )
            else:
                wrong.setdefault(found.write, []).append(found)
        for position, write in enumerate(writes):
            known = self.known.get(write.table_id, [])
            self.kept |= write.kept
            by_text = trail.made.get(write.table_id, set())
            made = write.made | (
                by_text.intersection(known) if write.stub else set()
            )
            for column in known if write.makes_all else made:
                if (
                    column not in write.traced
                    and (job_id, column) not in self.covered
                ):
                    self.made.setdefault(column, {})[job_id] = None
            whole = (
                write.reason,
                write.more or write.unlisted,
                write.sources,
            )
            counted = wrong.get(position, [])
            # a count that agrees settles only whether columns are missing
            complete = (
                trail.log_fits
                and position in same
                and write.reason == GapReason.NO_SOURCE_FOUND
                and write.unlisted in MAY_LACK_COLUMNS
            )
            if write.makes_all:
                table = (
                    {None: whole} if write.unlisted and not complete else {}
                )
                self._add_lost(job_id, write, _counted(table, write, counted))
                continue
            if (write.macro, write.table_id) in named or (
                write.wrapped and write.table_id in by_call
            ):
                self._add_lost(job_id, write, _counted({}, write, counted))
                continue
            settled = write.traced | made | write.kept | told
            if write.table_id in trail.scd2_targets:
                settled |= {
                    c
                    for c in known
                    if SCD2_COLUMNS.fullmatch(self.columns[c].name)
                }
            # A mapping's hop does not say which column a name made at
            # run time picks, so that Gap stands beside it.
            sure = write.traced | made | write.kept
            lost = {
                c: v
                for c, v in write.lost.items()
                if c not in settled
                or (v[0] == GapReason.DYNAMIC_COLUMN_NAME and c not in sure)
            }
            # another input than the code may give the sources in full
            for column, why in write.broken.items():
                if column not in told or why != CARRIED:
                    lost[column] = (
                        GapReason.STEP_NOT_READ,
                        why,
                        write.sources,
                    )
            if write.more:
                for column in known:
                    if column not in settled:
                        lost.setdefault(column, whole)
            unlisted = write.unlisted and write.table_id not in trail.whole
            if (unlisted and not complete) or (write.more and not known):
                lost[None] = whole
            self._add_lost(job_id, write, _counted(lost, write, counted))

    def _unread(self, job_id: str, trail: JobTrail) -> None:
        """Add a Gap for each write made after an include that was not read.

        Args:
            job_id: The job the trail belongs to.
            trail: The trail of the job.
        """
        for write in trail.unread:
            self._add(
                job_id,
                write.step_name,
                write.table_id,
                None,
                GapReason.STEP_NOT_READ,
                write.more,
                write.sources,
                location=write.location,
            )

    def _listed(self, job_id: str, write: StepWrite) -> set[str]:
        """Find the columns that are listed for one write of a step.

        Args:
            job_id: The job the write is in.
            write: The write to look at.

        Returns:
            The names of the columns the write makes, reads or has a hop for.
        """
        found = write.traced | write.made | write.kept | write.lost.keys()
        found |= self.hops.get(
            (job_id, write.step_name, write.table_id), set()
        )
        if write.more or (write.makes_all and not found):
            found |= set(self.known.get(write.table_id, []))
        return found

    def _add_lost(
        self,
        job_id: str,
        write: StepWrite,
        lost: dict[str | None, tuple[GapReason, str, list[str]]],
    ) -> None:
        """Add a Gap for each lost column of a write that has no Gap yet.

        Args:
            job_id: The job the write is in.
            write: The write whose columns are lost.
            lost: The lost columns, each with its reason, context and
                sources. The None key stands for the table itself.
        """
        for column, (reason, context, sources) in lost.items():
            if (job_id, column or write.table_id) not in self.covered:
                self._add(
                    job_id,
                    write.step_name,
                    write.table_id,
                    column,
                    reason,
                    context,
                    sources,
                    write.macro,
                    write.location,
                )

    # -- hops, jobs, and what nothing above explains

    def _no_statement(self, stitched: set[str]) -> None:
        """Add a Gap for each hop on a trail that has no Statement.

        Args:
            stitched: The hop ids that are on a trail.
        """
        for edge in self.edges:
            if edge.statement_id or edge.hop_id not in stitched:
                continue
            target = self.columns[edge.mart_column_id]
            source = self.columns[edge.source_column_id]
            self._add(
                edge.job_id,
                edge.step_name,
                target.table_id,
                target.id,
                GapReason.NO_STATEMENT,
                _WHY[edge.no_statement_reason or NoStatementReason.NO_CODE],
                [source.table_id],
            )

    def _no_job_code(self) -> None:
        """Add a Gap for each output column of a job with no code supplied.

        A column that a hop or a Gap already covers is left out.
        """
        for job in self.jobs.values():
            if job.id in self.coded:
                continue
            hopped = self._targets(job.id) | {
                c for c, jobs in self.made.items() if job.id in jobs
            }
            hopped |= {g.column_id for g in self.gaps if g.job_id == job.id}
            for table in sorted(job.outputs):
                for column in self.known.get(table, []):
                    if column in hopped:
                        continue
                    self._add(
                        job.id,
                        "",
                        table,
                        column,
                        GapReason.JOB_NOT_SUPPLIED,
                        self._not_supplied(job.id),
                        sorted(job.inputs),
                    )

    def _not_supplied(self, job_id: str) -> str:
        """Say that the code of a job was not supplied.

        Args:
            job_id: The job whose code was not supplied.

        Returns:
            The text of the Gap context.
        """
        return f"the code of job {self.jobs[job_id].name} was not supplied"

    def _copied(self) -> None:
        """Add a Gap to each table that a copy of a library may have written.

        A table is read here and no step is seen to write it, in a library
        that a job copies into without naming the tables. Otherwise the trail
        would end there as if it were a source.
        """
        copied = set().union(*(t.copied for t in self.trails.values()))
        if not copied:
            return
        written = {e.target_table_id for e in self.table_edges}
        written |= {
            self.columns[e.mart_column_id].table_id for e in self.edges
        }
        written |= {w.table_id for t in self.trails.values() for w in t.writes}
        for e in self.edges:
            column = self.columns[e.source_column_id]
            table = self.tables[column.table_id]
            if table.id not in written and any(
                library == table.libref.lower()
                and table.name.lower() not in left_out
                for library, left_out in copied
            ):
                self._add(
                    e.job_id,
                    e.step_name,
                    table.id,
                    column.id,
                    GapReason.STEP_NOT_READ,
                    "a copy of a library that does not name its tables "
                    "may write this one",
                    [],
                )

    def _hashed(self) -> None:
        """Add a Gap to each table a hash object may have written.

        The table has a name made at run time, and no step of the job is shown
        to write it.
        """
        for job_id, trail in self.trails.items():
            if not trail.hashed:
                continue
            written = {w.table_id for w in trail.writes}
            written |= {
                e.target_table_id
                for e in self.table_edges
                if e.job_id == job_id
            }
            mine = [e for e in self.edges if e.job_id == job_id]
            written |= {self.columns[e.mart_column_id].table_id for e in mine}
            # each column read, and each table of which none is known
            reads = {
                self.columns[e.source_column_id].id: (
                    self.columns[e.source_column_id].table_id,
                    e.step_name,
                )
                for e in mine
            }
            listed = {table for table, _ in reads.values()}
            unlisted = {
                e.source_table_id: (e.source_table_id, e.step_name)
                for e in self.table_edges
                if e.job_id == job_id and e.source_table_id not in listed
            }
            for ident, (table_id, step_name) in (reads | unlisted).items():
                table = self.tables[table_id]
                key = table.libref.lower(), table.name.lower()
                if key in trail.hashed and table_id not in written:
                    self._add(
                        job_id,
                        step_name,
                        table_id,
                        None if ident == table_id else ident,
                        GapReason.STEP_NOT_READ,
                        "a hash object writes a table whose name is made at "
                        "run time, which may be this one",
                        [],
                    )

    def _the_rest(self) -> None:
        """Add a Gap to each column that no hop, Gap or reason settles.

        This is the last look, so that nothing is lost in silence. A column of
        a table that some step writes gets a Gap from that step. A column of
        an intermediate table gets one from the job that reads it.
        """
        # A staged column may get no write on its loader target at all.
        for job_id, trail in self.trails.items():
            for ident in sorted(trail.scd2_unsourced & self.columns.keys()):
                self._add(
                    job_id,
                    "",
                    self.columns[ident].table_id,
                    ident,
                    GapReason.NO_SOURCE_FOUND,
                    "a staging step sets it from a source that is not known",
                    [],
                )
        settled = {e.mart_column_id for e in self.edges}
        settled |= self.made.keys() | self.kept
        settled |= {g.column_id for g in self.gaps if g.column_id}
        writers: dict[str, dict[str, tuple[str, list[str]]]] = {}

        def note(table: str, job: str, step: str, sources: list[str]) -> None:
            """Record that a job's step writes a table from the sources.

            Args:
                table: The id of the table written.
                job: The id of the job that holds the step.
                step: The name of the step.
                sources: The ids of the tables the step reads.
            """
            held = writers.setdefault(table, {}).setdefault(job, (step, []))
            held[1].extend(sources)

        for job_id, trail in self.trails.items():
            for w in trail.writes:
                note(w.table_id, job_id, w.step_name, w.sources)
        for edge in self.table_edges:
            note(
                edge.target_table_id,
                edge.job_id,
                edge.step_name,
                [edge.source_table_id],
            )
        for e in self.edges:
            note(
                self.columns[e.mart_column_id].table_id,
                e.job_id,
                e.step_name,
                [self.columns[e.source_column_id].table_id],
            )
        readers = {}
        for e in self.edges:
            readers.setdefault(e.source_column_id, e)
        for column in self.columns.values():
            if column.id in settled:
                continue
            table = self.tables[column.table_id]
            if table.id in writers:
                for job_id, (step, sources) in writers[table.id].items():
                    trail = self.trails.get(job_id)
                    if (
                        trail
                        and table.id in trail.scd2_targets
                        and SCD2_COLUMNS.fullmatch(column.name)
                    ):
                        self.made.setdefault(column.id, {})[job_id] = None
                        continue
                    if job_id in self.coded:
                        reason = GapReason.NO_SOURCE_FOUND
                        context = (
                            "a step writes the table, and nothing says "
                            "where this column comes from"
                        )
                    else:
                        reason = GapReason.JOB_NOT_SUPPLIED
                        context = self._not_supplied(job_id)
                    self._add(
                        job_id,
                        step,
                        table.id,
                        column.id,
                        reason,
                        context,
                        sources,
                    )
            elif table.is_intermediate and column.id in readers:
                reader = readers[column.id]
                coded = reader.job_id in self.coded
                self._add(
                    reader.job_id,
                    reader.step_name,
                    table.id,
                    column.id,
                    GapReason.NO_SOURCE_FOUND
                    if coded
                    else GapReason.JOB_NOT_SUPPLIED,
                    "the job reads this temporary table, and no step of it "
                    "that was read writes the table"
                    if coded
                    else self._not_supplied(reader.job_id),
                    [],
                )
