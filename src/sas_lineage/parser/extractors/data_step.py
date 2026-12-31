"""DATA step extractor.

Identifies output dataset, source datasets (SET/MERGE/MODIFY/UPDATE),
and captures assignment/CASE expressions as transformation logic.

Hard cases flagged (not dropped):
  - Unresolved macros in dataset names -> macro_unresolved
  - Dynamic column names (&var-based output) -> dynamic_column_name
  - Hand-written logic with no clear attribution -> hand_written_code
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

from sas_lineage.flag_refs import (
    StepRef,
    column_ref,
    step_ref,
)
from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.invariants import SCD2_COLUMNS
from sas_lineage.models import (
    Column,
    Evidence,
    Flag,
    FlagReason,
    LineageChain,
    Span,
    StatementDraft,
    StepType,
    Table,
    Taking,
)
from sas_lineage.parser import patterns
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.extractors._factory import (
    flag_macro,
    names_from_calls,
    new_column,
)
from sas_lineage.parser.extractors.data_step_body import StepBody
from sas_lineage.parser.extractors.data_step_statements import (
    _mask,
    split,
)
from sas_lineage.parser.extractors.skg import keyed_pass
from sas_lineage.parser.extractors.var_lists import (
    Covered,
    covers,
    has_prefix,
    listed,
    written_out,
)
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.stored_attributes import clears_formats
from sas_lineage.secrets import cut
from sas_lineage.translator import hash_objects
from sas_lineage.translator.refused import Refused
from sas_lineage.translator.sas_sql_text import expand_table_ranges

# SET/MERGE clause parsing (F9): drop dataset options, then read each
# whitespace-separated `[libref.]dataset` token so all sources are captured.
# One-level nesting supports where=(x>0) style dataset options.
_DS_OPTION = re.compile(patterns.BRACKETS)
# libref capped at 8 chars (SAS limit); dataset name unbounded (&macro ok).
_DS_REF = re.compile(r"(?:([A-Za-z]\w{0,7})\.)?(&?\w+)")
# One dataset on a DATA/SET/MERGE statement with its option list; a
# statement option (`end = eof`, `/ unique`) is matched first so it is
# skipped, and so is `src.a:`, which names every table with that prefix.
_DS_TOKEN = re.compile(
    r"(?:\b\w+\s*=\s*[\w&.]+|/(?![^()]*\))[\s\S]*"
    rf"|[\w&.]+:\s*(?:{patterns.BRACKETS})?)(?P<skip>)"
    r"|(?P<ref>(?:[A-Za-z]\w{0,7}\.)?&?\w+)\s*"
    rf"(?P<opt>{patterns.BRACKETS})?"
)
_KEEP_OPT = re.compile(r"\bkeep\s*=\s*([^=]*?)(?=\s+\w+\s*=|$)", re.I)
_DROP_OPT = re.compile(r"\bdrop\s*=\s*([^=]*?)(?=\s+\w+\s*=|$)", re.I)
_DROP_STMT = re.compile(r"(?:^|;)\s*drop\s+([^;=]+);", re.I | re.M)
_RENAME_STMT = re.compile(r"(?:^|;)\s*rename\s+([^;]+);", re.I | re.M)
# the pairs in brackets, or one pair with no brackets of its own
_RENAME_OPT = re.compile(
    r"\brename\s*=\s*(?:\(([^()]*)\)|([^\s=()]+\s*=\s*[^\s=()]+))", re.I
)
_RENAME_PAIR = re.compile(r"(\w+(?:\s*-\s*\w+)?)\s*=\s*(\w+(?:\s*-\s*\w+)?)")
_KEEP_STMT = re.compile(
    r"(?:^|;)\s*keep\s+(?![^;]*\b_all_\b)([^;]+);", re.I | re.M
)
_OUTPUT_STMT = re.compile(r"\boutput\b\s*([\w.&]*)\s*;", re.I)
_FIND = re.compile(r"\.find\s*\(", re.I)


class DataStepExtractor:
    """Extracts column-level lineage from a DATA step block.

    See can_extract for the blocks accepted and extract for the lineage
    each one yields.
    """

    def can_extract(self, code_block: str) -> bool:
        """Whether the block is a DATA step that reads no external file.

        Args:
            code_block: The SAS code of one block.

        Returns:
            True when the block has a DATA statement and no INFILE.
        """
        return bool(
            patterns.DATA_STMT.search(code_block)
            and not patterns.DATA_INFILE.search(code_block)
        )

    @names_from_calls
    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        """Column lineage of one DATA step: its targets, inputs and hops.

        Hash lookups, MODIFY, MERGE and the hand-written SCD2 loader are
        handled here too. What cannot be traced becomes a flag or a Gap
        rather than a hop.

        Args:
            code_block: The SAS code of the DATA step.
            resolver: Resolves macro variables and known table columns.
            step: The step the block belongs to.
            step_name: The name the step is shown under.

        Returns:
            The tables, columns, hops, flags and statement drafts found.
        """
        tables: list[Table] = []
        columns: list[Column] = []
        lineage: list[LineageChain] = []
        flags: list[Flag] = []

        if keyed_pass(code_block, resolver):
            return ExtractResult(tables, columns, lineage, flags)

        _hash_outputs(
            code_block,
            resolver,
            step,
            step_name,
            tables,
            columns,
            lineage,
            flags,
        )

        # DATA _null_ produces no dataset: nothing to attribute.
        if patterns.DATA_NULL.search(code_block):
            return ExtractResult(
                tables, columns, lineage, flags, _drafts(code_block, lineage)
            )

        output_libref, output_dsn = _parse_data_target(
            code_block, resolver, flags, step
        )
        if not output_dsn:
            return ExtractResult(tables, columns, lineage, flags)

        out_table = resolver.mint.table(output_libref or "WORK", output_dsn)
        outputs = _outputs(code_block, resolver)
        sources = _parse_sources(code_block, resolver, flags, step)
        source_tables = [
            resolver.mint.table(lib or "WORK", dsn) for lib, dsn, *_ in sources
        ]
        tables.append(out_table)
        tables.extend(source_tables)
        listed = len(sources) > 1 and any(
            keep is not None or renamed or drop
            for _, _, keep, renamed, drop in sources
        )
        listed = listed or any(s[4] or s[3] for s in sources)
        # A kept prefix picks from the inputs' shapes.
        stmt_keep = _KEEP_STMT.search(code_block)
        stmt_names = (
            _listed(stmt_keep.group(1), resolver) or [] if stmt_keep else []
        )
        listed = listed or any(
            has_prefix(k) for k in [stmt_names, *(o[2] for o in outputs)]
        )
        # An input with no KEEP gives the columns its table is known to have.
        gives = [
            _gives(table, keep, renamed, drop, resolver)
            if listed or (keep is None and drop is not None)
            else keep
            for table, (_, _, keep, renamed, drop) in zip(
                source_tables, sources
            )
        ]
        listed = listed or any(g is not None for g in gives)

        staged_into = None
        scd_target = resolver.scd2_target()
        if scd_target and resolver.is_scd2_scratch(
            out_table.libref, out_table.name
        ):
            resolver.note_staged(scd_target)
            # DI's hand-written SCD2 loader stages work through scratch
            # tables; the key draws one hop, source -> loader target.
            if any(
                resolver.is_scd2_scratch(t.libref, t.name)
                for t in source_tables
            ):
                target = resolver.mint.table(*scd_target)
                staged = _staged(
                    code_block,
                    resolver,
                    step,
                    step_name,
                    out_table,
                    target,
                    list(zip(source_tables, gives, sources)),
                )
                if staged.columns:
                    staged.tables.append(target)
                    resolver.note_set_by_loader(
                        scd_target, [c.name for c in staged.columns]
                    )
                staged.tables.extend(tables)
                staged.flags.extend(flags)
                return staged
            out_table = resolver.mint.table(*scd_target)
            tables.append(out_table)
            outputs = [(scd_target[0], scd_target[1], None)]
            staged_into = out_table.id

        targets = [(out_table, outputs[0][2] if outputs else None)]
        for lib, dsn, keep in outputs[1:]:
            extra = resolver.mint.table(lib or "WORK", dsn)
            tables.append(extra)
            targets.append((extra, keep))
        if stmt_keep:
            targets = [(t, keep or stmt_names) for t, keep in targets]
        unlisted = {
            t.id
            for t, _ in targets
            if _output_options(code_block, resolver, t) is None
        }
        if unlisted:
            flags.append(
                _list_flag(step, code_block, f"DATA step {output_dsn}")
            )
            targets = [(t, k) for t, k in targets if t.id not in unlisted]

        if not sources:
            flags.append(
                Flag(
                    ref_id=step_ref(step),
                    reason=FlagReason.HAND_WRITTEN_CODE,
                    context=(
                        f"DATA step {output_dsn} has no SET/MERGE/MODIFY"
                    ),
                    snippet=cut(code_block, 200),
                )
            )
        elif len(source_tables) > 1 and not any(gives):
            n = len(source_tables)
            flags.append(
                Flag(
                    ref_id=step_ref(step),
                    reason=FlagReason.MULTI_SOURCE,
                    context=(
                        f"DATA step {output_dsn} MERGEs {n} sources; "
                        "per-column upstream unresolved"
                    ),
                    snippet=cut(code_block, 200),
                )
            )

        looked, unknown = hash_lookups(code_block, resolver)
        lookups = {}
        for col, ((lib, dsn), read) in looked.items():
            lookup = resolver.mint.table(lib or "WORK", dsn)
            tables.append(lookup)
            lookups[col] = [(lookup.id, read)]
            # find() may fail: a column the input holds keeps its value.
            for table, given, source in zip(source_tables, gives, sources):
                has = given
                if has is None:
                    has = _shape(resolver)((table.libref, table.name))
                if has is None and _FIND.search(code_block):
                    held_by = f"{table.libref or 'WORK'}.{table.name}".upper()
                    unknown.append(
                        f"find() may fail, and whether {held_by} holds {col} "
                        "is not known"
                    )
                has = has or ()
                if col in (c.upper() for c in has):
                    lookups[col].append((table.id, source[3].get(col, col)))
        for why in unknown:
            flags.append(
                Flag(
                    ref_id=step_ref(step),
                    reason=FlagReason.HAND_WRITTEN_CODE,
                    context=f"DATA step: {why}",
                    snippet=cut(code_block, 200),
                )
            )
        master = modify_master(code_block, resolver)
        changed = next(
            (
                t
                for t in source_tables
                if (t.libref.upper(), t.name.upper()) == master
            ),
            None,
        )
        held, noted = None, set()
        if changed:
            noted = {c.upper() for c in resolver.columns_of(master)}
            if not resolver.columns_inferred(master):
                held = noted or None
        origin = _Origin(
            [
                (t.id, given, source[3])
                for t, given, source in zip(source_tables, gives, sources)
            ],
            lookups,
            listed,
            {
                t.id
                for t, source in zip(source_tables, sources)
                if source[4] is None
            },
            changed and changed.id,
            held,
            noted,
            _appended(code_block, resolver, source_tables),
            never_read(code_block, resolver),
            staged_into,
        )
        if (
            listed
            and None in gives
            and any(k is None or has_prefix(k) for _, k in targets)
        ):
            flags.append(
                Flag(
                    ref_id=step_ref(step),
                    reason=FlagReason.HAND_WRITTEN_CODE,
                    context=(
                        f"DATA step {output_dsn}: the columns of its inputs "
                        "are not all known; only the known ones pass through"
                    ),
                    snippet=cut(code_block, 200),
                )
            )
        doubted: dict[str, str] = {}
        unsure: dict[str, str] = {}
        _extract_columns(
            code_block,
            targets,
            origin,
            resolver,
            step,
            step_name,
            columns,
            lineage,
            flags,
            doubted,
            unsure,
        )
        # The master of a MODIFY has each BY variable already.
        if changed:
            listed_ids = {c.id for c in columns}
            columns += [
                column
                for k in modify_keys(code_block)
                if (column := new_column(changed.id, k)).id not in listed_ids
            ]
        # What an earlier write said of an unread target no longer holds.
        for t in tables:
            if t.id in unlisted:
                resolver.note_columns((t.libref, t.name), [])

        if _SORTS_VALUES.search(code_block):
            # which variable each value ends up in depends on the data
            sorted_ids = {t.id for t, _ in targets}
            doubted.update(
                (c.id, _SORTED) for c in columns if c.table_id in sorted_ids
            )

        drafts = _drafts(code_block, lineage)
        return ExtractResult(
            tables,
            columns,
            lineage,
            flags,
            drafts,
            [t for t, _ in targets],
            doubted=doubted,
            unsure=unsure,
        )


class _Origin:
    """Which input table a column read in the step comes from.

    Its name there is given by RENAME=, which gives the step a new name for
    an input column.

    Holds the step's inputs, the hash lookups and the MODIFY master, and
    answers where each column of the step is read from.
    """

    def __init__(
        self,
        sources: list[tuple[str, list[str] | None, dict[str, str]]],
        lookups: dict[str, list[tuple[str, str]]],
        listed: bool = False,
        unlisted: set[str] | None = None,
        master: str | None = None,
        held: set[str] | None = None,
        noted: set[str] | None = None,
        appended: list[tuple[str, str, str]] | None = None,
        silent: set[str] | None = None,
        staged_into: str | None = None,
    ) -> None:
        """Record the step's inputs and what is known of each.

        Args:
            sources: Per input: table id, the names it gives (or None),
                and its RENAME= pairs as {new: old}.
            lookups: Column -> hash lookup hops that supply it.
            listed: Whether any input or target lists its columns.
            unlisted: Table ids whose KEEP, DROP or RENAME cannot be
                written out.
            master: Table id of the MODIFY master, if any.
            held: Columns the master is known to hold, or None.
            noted: Columns the master is seen to hold, all of it or not.
            appended: Per BY variable of rows OUTPUT adds to the master:
                (variable, table id, name there).
            silent: Table ids that only ``if 0 then set`` names.
            staged_into: Table id of the loader target this step stages.
        """
        # The loader target this step only stages.
        self.staged_into = staged_into
        self._sources = sources
        # Inputs that only `if 0 then set` names: columns, and no value.
        self._silent = silent or set()
        # BY variable, table and name there, for the rows MODIFY adds.
        self.appended = appended or []
        self._lookups = lookups
        self._listed = listed
        # Inputs whose KEEP, DROP or RENAME list cannot be written out.
        self.unlisted = unlisted or set()
        # The table MODIFY changes, and its columns where they are known.
        self.master = master
        self._held = held
        # What the master is seen to hold, all of it or not.
        self.noted = noted or set()

    def whole_master(self) -> bool:
        """Whether every column of the MODIFY master is known.

        Returns:
            True when the master's columns are all known.
        """
        return self._held is not None

    def writes(self, table_id: str, column: str) -> bool | None:
        """Whether the step can write ``column`` to the table.

        None when MODIFY leaves that to columns the master is not known to
        have.

        Args:
            table_id: The table the column would be written to.
            column: The column name as the step sees it.

        Returns:
            True or False when known, None when MODIFY leaves it open.
        """
        if table_id != self.master:
            return True
        if self._held is not None:
            return column in self._held
        other = any(
            column in renamed or column in (keep or ())
            for t, keep, renamed in self._sources
            if t != self.master
        )
        return None if other else True

    def only(self, name: str) -> list[tuple[str, str]]:
        """Where `name` is read from, if the step has one input.

        Args:
            name: The column name as the step sees it.

        Returns:
            The (table id, name there) pairs, or an empty list.
        """
        if len(self._sources) != 1:
            return []
        return [f for f in self.of(name) if self.gives(*f)]

    def of(self, column: str) -> list[tuple[str, str]]:
        """The (table id, name there) pairs a column of the step is read from.

        Args:
            column: The column name as the step sees it, upper-cased.

        Returns:
            Every input or lookup that supplies the column, with its name
            in that input; empty when none is known.
        """
        if column in self._lookups:
            return self._lookups[column]
        holders = [
            (t, renamed.get(column, column))
            for t, keep, renamed in self._sources
            if keep and column in keep
        ]
        if self._silent:
            giving = [s for s in self._sources if s[0] not in self._silent]
            holders = [h for h in holders if h[0] not in self._silent]
            # A name no listed input has is one of the only other input.
            if not holders and len(giving) == 1 and not giving[0][1]:
                silent = [k for t, k, _ in self._sources if t in self._silent]
                if all(k and column not in k for k in silent):
                    return [(giving[0][0], giving[0][2].get(column, column))]
            return holders
        if holders:
            return holders
        if len(self._sources) == 1:
            t, _, renamed = self._sources[0]
            return [(t, renamed.get(column, column))]
        # A name no other input has is the master's own.
        if self.master and all(
            keep for t, keep, _ in self._sources if t != self.master
        ):
            return [(self.master, column)]
        return []

    def has_unlisted_but(self, table_id: str) -> bool:
        """Whether an input other than ``table_id`` has no listed columns.

        Args:
            table_id: The input to leave out of the check.

        Returns:
            True when some other input's columns are not listed.
        """
        return any(
            keep is None and t != table_id for t, keep, _ in self._sources
        )

    def looked_up(self) -> list[str]:
        """The columns that a hash lookup supplies.

        Returns:
            The lookup column names, in the order they were found.
        """
        return list(self._lookups)

    def holds(self, column: str) -> bool:
        """Whether a KEEP or RENAME list, or a lookup, names the column.

        Args:
            column: The column name as the step sees it.

        Returns:
            True when an input supplies the column.
        """
        return column in self._lookups or any(
            column in renamed or (keep and column in keep)
            for _, keep, renamed in self._sources
        )

    def lists_every_input(self) -> bool:
        """Whether every input has its columns listed and none is unlisted.

        Returns:
            True when there is at least one input and all are listed.
        """
        return (
            bool(self._sources)
            and not self.unlisted
            and all(k for _, k, _ in self._sources)
        )

    def gives(self, table_id: str, column: str) -> bool:
        """Whether this input is known to pass ``column`` on.

        Any column of a listed input passes; of another input only the
        named ones do.

        Args:
            table_id: The input to check.
            column: The column name as the step sees it.

        Returns:
            True when the input is known to pass the column on.
        """
        return table_id not in self.unlisted or any(
            t == table_id and column in (keep or ())
            for t, keep, _ in self._sources
        )

    def passthrough(self) -> list[str]:
        """Columns a target without its own KEEP takes from its sources.

        Returns:
            The column names in order, or an empty list when none are known.
        """
        if self._listed:
            return list(
                dict.fromkeys(c for _, k, _ in self._sources for c in k or ())
            )
        if len(self._sources) == 1 and self._sources[0][1]:
            return self._sources[0][1]
        return []


def _gives(
    table: Table,
    keep: list[str] | None,
    renamed: dict[str, str],
    drop: list[str],
    resolver: LogResolver,
) -> list[str] | None:
    """The names an input gives the step, after its options.

    KEEP, DROP and RENAME are applied; None when they cannot be listed.

    Args:
        table: The input table.
        keep: The input's KEEP list, or None.
        renamed: The input's RENAME= pairs as {old: new}.
        drop: The input's DROP list.
        resolver: Supplies the known columns of the table.

    Returns:
        The column names the step sees from the input, or None.
    """
    if keep is not None:
        return [k for k in keep if not covers(drop or [], renamed.get(k, k))]
    key = (table.libref, table.name)
    known = resolver.columns_of(key)
    if not known or resolver.columns_inferred(key):
        return None
    new = {old: name for name, old in renamed.items()}
    return [
        new.get(c.upper(), c.upper())
        for c in known
        if not covers(drop, c.upper())
    ]


def _listed(text: str, resolver: LogResolver) -> list[str] | None:
    """A variable list written out, upper-cased; None when it cannot be.

    Args:
        text: The variable list as written in the code.
        resolver: Resolves any macro variable in the list.

    Returns:
        The upper-cased names, or None when the list cannot be written out.
    """
    if "&" in text:
        text, resolved = resolver.resolve(text)
        if not resolved:
            return None
    names = written_out(text)
    return None if names is None else [n.upper() for n in names]


def _kept(
    names: list[str], table: tuple[str, str], resolver: LogResolver
) -> list[str] | None:
    """A KEEP list with its prefixes matched against ``table``'s columns.

    None when those are not known.

    Args:
        names: The KEEP list, which may hold prefixes ending in ``:``.
        table: The (libref, name) of the table.
        resolver: Supplies the known columns of the table.

    Returns:
        The matched columns followed by the plain names, or None.
    """
    shape = resolver.columns_of(table)
    if not shape or resolver.columns_inferred(table):
        return None
    matched = [c.upper() for c in shape if covers(names, c.upper())]
    plain = [n for n in names if not n.endswith(":") and n not in matched]
    return matched + plain


def _list_flag(step: StepRef, code: str, where: str) -> Flag:
    """The flag for a variable list that cannot be written out.

    Args:
        step: The step the list belongs to.
        code: The SAS code of the step, for the snippet.
        where: What the list belongs to, shown in the message.

    Returns:
        A hand-written-code flag on the step.
    """
    return Flag(
        ref_id=step_ref(step),
        reason=FlagReason.HAND_WRITTEN_CODE,
        context=(
            f"{where}: a variable list cannot be written out; the columns "
            "it covers are not traced"
        ),
        snippet=cut(code, 200),
    )


@dataclass
class _Output:
    """What one target makes of the step's names.

    SAS applies the KEEP, DROP and RENAME statements first, then the
    target's own options, which so name the columns as the statements
    leave them.
    """

    stmt_keep: list[str] | None
    stmt_drop: set[str]
    stmt_renamed: dict[str, str]
    keep: list[str] | None
    drop: set[str]
    renamed: dict[str, str]

    # built at the first name asked: `_output_options` fills the lists later
    @cached_property
    def _by_statement(self) -> tuple[Covered, Covered]:
        """The KEEP and DROP statements as coverage checks.

        Returns:
            The coverage check for KEEP, then the one for DROP.
        """
        return Covered(self.stmt_keep), Covered(self.stmt_drop)

    @cached_property
    def _by_option(self) -> tuple[Covered, Covered]:
        """The target's own KEEP and DROP options as coverage checks.

        Returns:
            The coverage check for KEEP, then the one for DROP.
        """
        return Covered(self.keep), Covered(self.drop)

    def name(self, held: str) -> str | None:
        """The output column the step's `held` becomes; None if left out.

        Args:
            held: The name the step holds the value under.

        Returns:
            The name the target gives the column, or None when the target
            does not keep it.
        """
        keep, drop = self._by_statement
        if held in drop or (keep.known and held not in keep):
            return None
        new = self.stmt_renamed.get(held, held)
        keep, drop = self._by_option
        if new in drop or (keep.known and new not in keep):
            return None
        return self.renamed.get(new, new)

    def listed(self) -> list[str]:
        """The step's names for the columns a KEEP writes out.

        Returns:
            The names the KEEP lists, with RENAME= applied back, and
            without prefixes.
        """
        if self.keep is None:
            names, back = self.stmt_keep, {}
        else:
            names = self.keep
            back = {new: old for old, new in self.stmt_renamed.items()}
        return [back.get(n, n) for n in names or () if not n.endswith(":")]


_MACRO_REF = re.compile(r"&+\w+\.?")


def _staged(
    code: str,
    resolver: LogResolver,
    step: StepRef,
    step_name: str,
    scratch: Table,
    target: Table,
    inputs: list[tuple],
) -> ExtractResult:
    """The new versions are staged here.

    What the step sets of the loader's own columns, the target has. A value
    that reads no variable has no source; one that reads known columns of
    the inputs has a hop from each;
    any other has a source that is not known. A hop from a scratch table is
    never kept, so those give no known column.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables and known table columns.
        step: The step the code belongs to.
        step_name: The name the step is shown under.
        scratch: The scratch table the step writes.
        target: The loader's SCD2 target table.
        inputs: Per input: (table, names given, source) as in `extract`.

    Returns:
        The loader's columns and the hops into them, with no tables.
    """
    columns: list[Column] = []
    lineage: list[LineageChain] = []
    options = _output_options(code, resolver, scratch)

    def as_read(text: str) -> str:
        """The text with macro variable references blanked out.

        Args:
            text: The code text to read.

        Returns:
            The text as read, with each macro reference replaced by a space.
        """
        # What a macro variable stands for is no column of the step.
        return _MACRO_REF.sub(" ", resolver.read_text(text)[0])

    body = StepBody(code, as_read)
    # A counter or a helper the step makes itself is no column of an input.
    created = body.created(
        _Origin([(t.id, given, source[3]) for t, given, source in inputs], {})
    )
    seen: set[tuple[str, str]] = set()
    for write in body.assignments:
        name = options.name(write.target.upper()) if options else write.target
        if not (name and SCD2_COLUMNS.fullmatch(name.upper())):
            continue
        column = new_column(target.id, name)
        columns.append(column)
        reads = body.sources(write, created)
        found = []
        for read in reads:
            found += [
                (table.id, held)
                for table, given, source in inputs
                for held in [source[3].get(read, read)]
                if not resolver.is_scd2_scratch(table.libref, table.name)
                and held.upper()
                in {
                    c.upper()
                    for c in given
                    or resolver.columns_of((table.libref, table.name))
                }
            ][-1:]
        if write.unsettled or len(found) < len(reads):
            resolver.scd2_unsourced.add(column.id)
            continue
        for table_id, held in found:
            _edge(
                column,
                table_id,
                held,
                write.logic,
                step,
                step_name,
                columns,
                lineage,
                seen,
            )
    return ExtractResult([], columns, lineage, [], _drafts(code, lineage))


def _left_out(code: str, name: str) -> bool:
    """Whether a DROP= or RENAME= may keep the input's `name` from the step.

    One on an output counts too: that only loses a column.

    Args:
        code: The SAS code of the DATA step.
        name: The input column name, in lower case.

    Returns:
        True when a DROP= or RENAME= may drop the column.
    """
    code = code.lower()
    dropped = " ".join(re.findall(r"\bdrop\s*=([^=)]*)", code))
    pairs = [
        pair
        for text in re.findall(r"\brename\s*=\s*\(([^)]*)\)", code)
        for pair in re.findall(r"(\w+)\s*=\s*(\w+)", text)
    ]
    renamed = name in {old for old, _ in pairs} - {new for _, new in pairs}
    return renamed or listed(dropped, name) is not False


def _output_options(
    code: str, resolver: LogResolver, target: Table
) -> _Output | None:
    """The target's output, or None when a list cannot be written out.

    One of the target's KEEP, DROP or RENAME lists is the cause.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables in the lists.
        target: The output table whose options are wanted.

    Returns:
        The target's options as the statements and its own list leave
        them, or None when one of the lists cannot be written out.
    """
    found = _Output(None, set(), {}, None, set(), {})
    for text in _KEEP_STMT.findall(code):
        names = _listed(text, resolver)
        if names is None:
            return None
        found.stmt_keep = (found.stmt_keep or []) + names
    for text in _DROP_STMT.findall(code):
        names = _listed(text, resolver)
        if names is None:
            return None
        found.stmt_drop.update(names)
    for text in _RENAME_STMT.findall(code):
        pairs = _rename_pairs(text, resolver)
        if pairs is None:
            return None
        found.stmt_renamed.update(pairs)
    if modify_master(code, resolver) == (
        target.libref.upper(),
        target.name.upper(),
    ):
        renamed = modify_renames(code, resolver)
        found.stmt_renamed.update(renamed)
        # the old name is then a new variable, which MODIFY does not write
        found.stmt_drop.update(set(renamed.values()) - set(renamed))
    for lib, dsn, keep, new, drop in _data_tokens(code, resolver):
        if ((lib or "WORK").upper(), dsn) == (
            target.libref.upper(),
            target.name.upper(),
        ):
            if drop is None:
                return None
            found.keep = keep
            found.drop.update(drop)
            found.renamed.update({old: name for name, old in new.items()})
    return found


def _parse_data_target(
    code: str,
    resolver: LogResolver,
    flags: list[Flag],
    step: StepRef,
) -> tuple[str | None, str | None]:
    """The libref and name of the DATA statement's first output.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables in the dataset name.
        flags: Receives a flag when the name keeps an unresolved macro.
        step: The step the code belongs to.

    Returns:
        The (libref, name) of the first output, or (None, None) when the
        DATA statement names none.
    """
    outputs = _outputs(code, resolver)
    if not outputs:
        return None, None
    libref, dsn, _ = outputs[0]
    if "&" in dsn:
        written = f"&{dsn.partition('&')[2].lower()}"
        flags.append(
            Flag(
                ref_id=step_ref(step),
                reason=FlagReason.MACRO_UNRESOLVED,
                context=f"DATA target has unresolved macro: {written}",
                snippet=written,
            )
        )
    return libref, dsn


def _data_tokens(code: str, resolver: LogResolver) -> list[tuple]:
    """Every dataset on the DATA statement as the macros name it.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables in the statement.

    Returns:
        One tuple per dataset: its libref, name, KEEP list, RENAME pairs
        and DROP list.
    """
    m = re.match(r"\s*data\s+([^;]*);", code, re.IGNORECASE)
    if not m:
        return []
    text = m.group(1)
    if "&" in text:
        text, _ = resolver.resolve(text)
    return [
        (*_split_resolved(lib, dsn.upper()), *options)
        for lib, dsn, *options in _ds_tokens(text, resolver)
    ]


def _outputs(
    code: str, resolver: LogResolver
) -> list[tuple[str | None, str, list[str] | None]]:
    """Every dataset on the DATA statement, with its KEEP list if any.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables in the statement.

    Returns:
        Per dataset: its libref, name and KEEP list.
    """
    return [t[:3] for t in _data_tokens(code, resolver)]


def _rename_pairs(
    text: str, resolver: LogResolver
) -> list[tuple[str, str]] | None:
    """The (old, new) pairs of a RENAME list, numbered ranges written out.

    None when the list cannot be written out.

    Args:
        text: The RENAME list as written in the code.
        resolver: Resolves macro variables in the list.

    Returns:
        The (old, new) pairs, or None when the list cannot be read.
    """
    text = resolver.resolve(text)[0]
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S).upper()
    # A name literal (`'my col'n`) is not read.
    if "'" in text or '"' in text:
        return None
    if re.search(r"[-:&]", _RENAME_PAIR.sub(" ", text)):
        return None
    pairs: list[tuple[str, str]] = []
    for old, new in _RENAME_PAIR.findall(text):
        olds, news = written_out(old), written_out(new)
        if olds is None or news is None or len(olds) != len(news):
            return None
        pairs += zip(olds, news)
    return pairs


# A name written with a reference, outside any options.
_NAME_REF = re.compile(rf"({patterns.BRACKETS})|[\w.]*&[\w&.]*")


def _names_filled(text: str, resolver: LogResolver) -> str:
    """The data set list `text` with macro-referencing names resolved.

    Each name that a macro variable is part of is written as SAS reads it,
    libref and all.

    Args:
        text: The data set list as written in the code.
        resolver: Resolves the macro variables in each name.

    Returns:
        The list with each macro-referencing name resolved where possible.
    """

    def fill(found: re.Match[str]) -> str:
        """The name with its macro variable resolved, if it resolves.

        Args:
            found: A match of one name in the list.

        Returns:
            The resolved name, or the name as written when it does not
            resolve or is an option list.
        """
        if found.group(1):
            return found.group()
        value, ok = resolver.resolve(found.group())
        return value if ok else found.group()

    return _NAME_REF.sub(fill, text)


def _ds_tokens(text: str, resolver: LogResolver) -> list[tuple]:
    """Each data set in the list with its options read out.

    Its KEEP list, RENAME pairs (new -> old) and DROP list are given; the
    DROP list is None when it cannot be written out.

    Args:
        text: The data set list as written in the code.
        resolver: Resolves macro variables and two-part names.

    Returns:
        One tuple per data set: its libref, name, KEEP list, RENAME pairs
        and DROP list.
    """
    tokens = []
    text = _names_filled(resolver.two_part(text), resolver)
    text = expand_table_ranges(text)
    for m in _DS_TOKEN.finditer(text):
        if m.group("ref") is None:
            continue
        ref = _DS_REF.fullmatch(m.group("ref"))
        if not ref:
            continue
        options = ds_options(m.group("opt"), resolver)
        tokens.append((ref.group(1), ref.group(2), *options))
    return tokens


def ds_options(
    opt: str | None, resolver: LogResolver
) -> tuple[list[str] | None, dict[str, str], list[str] | None]:
    """The KEEP list, RENAME pairs and DROP list of a data set's options.

    RENAME pairs are (new -> old); DROP is None when it cannot be written
    out.

    Args:
        opt: The bracketed option text, brackets included, or None.
        resolver: Resolves macro variables in the lists.

    Returns:
        The KEEP list, the RENAME pairs and the DROP list.
    """
    keep = None
    renamed: dict[str, str] = {}
    drop: list[str] | None = []
    if opt:
        inner = _DS_OPTION.sub(" ", opt[1:-1])
        kept = _KEEP_OPT.search(inner)
        if kept:
            keep = _listed(kept.group(1), resolver)
        dropped = _DROP_OPT.search(inner)
        if dropped:
            drop = _listed(dropped.group(1), resolver)
        pairs = [
            _rename_pairs(body or bare, resolver)
            for body, bare in _RENAME_OPT.findall(opt)
        ]
        for old, new in (pair for p in pairs for pair in p or ()):
            renamed[new] = old
        if (kept and keep is None) or drop is None or None in pairs:
            keep, renamed, drop = None, {}, None
    return keep, renamed, drop


_SORTS_VALUES = re.compile(r"\bcall\s+sort[cn]\b", re.I)
_SORTED = (
    "call sortn or sortc moves values between the variables it names, "
    "and which one each value ends up in is not known"
)
# the table a `set` reads by index
_SET_KEY = re.compile(
    r"\bset\s+([\w.&]+)\s*(?:\((?:[^()]|\([^()]*\))*\))?[^;]*\bkey\s*=",
    re.I,
)
_KEY = re.compile(r"\bKEY\s*=\s*(\w+)")
_NEVER_READ = re.compile(
    r"\bif\s+\(?\s*0\s*\)?\s+then\s+(?:do\s*;\s*)?(set\b[^;]*;)", re.I
)
# On a masked statement: any labels, then OUTPUT and what it names.
_OUTPUT_NAMES = re.compile(r"\s*(?:\w+\s*:\s*)*output\b([\w.&\s]*)$", re.I)
_MODIFY = re.compile(r"(?:^|;)\s*modify\s+([^;]+);", re.I)


_BY_STATEMENT = re.compile(r"(?:^|;)\s*by\s+([^;]+);", re.I)
_BY_OPTIONS = {"DESCENDING", "NOTSORTED", "GROUPFORMAT"}


def modify_keys(code: str) -> list[str]:
    """The BY variables of a MODIFY step that it never assigns.

    Its master has each one, and keeps what it holds.

    Args:
        code: The SAS code of the DATA step.

    Returns:
        The BY variable names that the step does not assign.
    """
    assigned = {a.target.upper() for a in StepBody(code).assignments}
    return [
        name
        for names in _BY_STATEMENT.findall(_mask(code))
        for name in re.findall(r"[A-Za-z_]\w*", names)
        if name.upper() not in _BY_OPTIONS | assigned
    ]


ADDS_ROWS = (
    "OUTPUT adds rows that take this BY variable from the transaction, "
    "and no hop shows it"
)


def modify_adds_rows(code: str, resolver: LogResolver) -> bool:
    """Whether an OUTPUT can write a row to the master.

    Such an OUTPUT names nothing, the master, or a table not known.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables in the OUTPUT names.

    Returns:
        True when some OUTPUT may write a row to the MODIFY master.
    """
    master = modify_master(code, resolver)
    for names in _output_statements(code):
        for name in names:
            resolved = resolver.resolve(name)[0].upper()
            library, dsn = _split_resolved(None, resolved)
            if "&" in resolved or (library or "WORK", dsn) == master:
                return True
        if not names:
            return True
    return False


def _output_statements(code: str) -> Iterator[list[str]]:
    """What each OUTPUT statement of the step names.

    Args:
        code: The SAS code of the DATA step.

    Yields:
        For each OUTPUT statement, the dataset names it lists; an empty
        list when it names none.
    """
    for statement in split(_mask(code)):
        while statement:
            if found := _OUTPUT_NAMES.match(statement.text):
                yield found[1].split()
            statement = statement.then


def _appended(
    code: str, resolver: LogResolver, tables: list[Table]
) -> list[tuple[str, str, str]]:
    """The BY variables that rows OUTPUT adds to a MODIFY master take.

    Those rows are rows of the transaction, so each BY variable comes from
    there: (variable, table id, name).

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables in the step.
        tables: The tables the step reads, to find the master among them.

    Returns:
        Per BY variable: (variable, table id of the master, name there).
    """
    found = _MODIFY.search(code)
    tokens = found and _ds_tokens(found[1], resolver)
    if not tokens or len(tokens) < 2 or not modify_adds_rows(code, resolver):
        return []
    library, dsn, _, renamed, _ = tokens[1]
    library, dsn = _split_resolved(library, resolver.resolve(dsn)[0].upper())
    old = {new.upper(): name for new, name in renamed.items()}
    return [
        (key, table.id, old.get(key.upper(), key))
        for table in tables
        if (table.libref.upper(), table.name.upper())
        == ((library or "WORK").upper(), dsn.upper())
        for key in modify_keys(code)
    ]


def modify_takes_unnamed(
    code: str, resolver: LogResolver, step: StepRef
) -> bool:
    """A MODIFY whose transaction may bring columns the code names nowhere.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables and known table columns.
        step: The step the code belongs to.

    Returns:
        True when an input other than the master may bring such columns.
    """
    master = modify_master(code, resolver)
    if not master:
        return False
    for lib, dsn, keep, *_ in _parse_sources(code, resolver, [], step):
        key = ((lib or "WORK").upper(), dsn.upper())
        if key != master and not (keep or resolver.columns_of(key)):
            return True
    return False


def modify_renames(code: str, resolver: LogResolver) -> dict[str, str]:
    """{new: old} of the RENAME= on the master of a MODIFY.

    The step knows the column by the new name, and the table keeps the old
    one.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables in the MODIFY statement.

    Returns:
        The RENAME= pairs on the master, as {new: old}; empty if none.
    """
    found = _MODIFY.search(code)
    tokens = found and _ds_tokens(found[1], resolver)
    if not tokens:
        return {}
    return dict(tokens[0][3])


def modify_master(code: str, resolver: LogResolver) -> tuple[str, str] | None:
    """The table a MODIFY statement changes in place.

    It gets no new column.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables in the MODIFY statement.

    Returns:
        The upper-cased (libref, name) of the master, or None when there
        is no MODIFY statement.
    """
    found = _MODIFY.search(code)
    tokens = found and _ds_tokens(found[1], resolver)
    if not tokens:
        return None
    dsn = resolver.resolve(tokens[0][1])[0]
    library, name = _split_resolved(tokens[0][0], dsn.upper())
    return (library or "WORK").upper(), name.upper()


def _drafts(code: str, lineage: list[LineageChain]) -> list[StatementDraft]:
    """The step as the statement behind each of its hops.

    Args:
        code: The SAS code of the DATA step.
        lineage: The hops found for the step.

    Returns:
        One draft spanning the trimmed code when there are hops, else none.
    """
    span = Span(len(code) - len(code.lstrip()), len(code.rstrip()))
    return [StatementDraft(span, lineage)] if lineage else []


def _hash_outputs(
    code: str,
    resolver: LogResolver,
    step: StepRef,
    step_name: str,
    tables: list[Table],
    columns: list[Column],
    lineage: list[LineageChain],
    flags: list[Flag],
) -> None:
    """The hops into what `h.output(dataset:)` writes.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables and table names.
        step: The step the code belongs to.
        step_name: The name the step is shown under.
        tables: Receives the output and source tables found.
        columns: Receives the output and source columns found.
        lineage: Receives the hops found.
        flags: Receives a flag for each hash output that cannot be traced.
    """
    seen: set[tuple[str, str]] = set()
    for one in hash_outputs(code, resolver):
        if one.why:
            flags.append(
                Flag(
                    ref_id=step_ref(step),
                    reason=FlagReason.HAND_WRITTEN_CODE,
                    context=f"DATA step: {one.why}",
                    snippet=cut(code, 200),
                )
            )
            continue
        table, source = (
            resolver.mint.table(lib or "WORK", name)
            for lib, name in (one.table, one.source)
        )
        tables += [table, source]
        for name, read in one.columns:
            out = new_column(table.id, name.upper())
            columns.append(out)
            _edge(
                out,
                source.id,
                read.upper(),
                name.upper(),
                step,
                step_name,
                columns,
                lineage,
                seen,
            )


def hash_outputs(
    code: str, resolver: LogResolver
) -> list[hash_objects.HashOutput]:
    """The outputs of the hash objects the step declares.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables in the table names.

    Returns:
        The hash output descriptions found in the code.
    """
    return hash_objects.outputs(
        code, lambda t: resolver.resolve(t)[0], _shape(resolver)
    )


def _shape(resolver: LogResolver) -> hash_objects.ColumnsOf:
    """The columns of a table, when they are all known.

    Args:
        resolver: Supplies the known columns of each table.

    Returns:
        A function from a table name to its columns, or None when they
        are not all known.
    """

    def of(table: hash_objects.TableName) -> list[str] | None:
        """The columns of one table, or None when they are not all known.

        Args:
            table: The (libref, name) of the table.

        Returns:
            The column names, or None when they are not all known.
        """
        key = ((table[0] or "WORK").upper(), table[1].upper())
        columns = resolver.columns_of(key)
        return None if resolver.columns_inferred(key) else columns or None

    return of


def hash_lookups(
    code: str, resolver: LogResolver
) -> tuple[dict[str, tuple[hash_objects.TableName, str]], list[str]]:
    """Columns a hash lookup supplies, and why a `.find()` supplies others.

    Each column maps to the table the hash is built from and its column
    there. A `.find()` may supply columns not known; that is the second item.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables and known table columns.

    Returns:
        The lookup columns, each mapped to its source table and column,
        and the reasons some columns cannot be known.
    """
    hashes = hash_objects.read(code).values()
    found = [h for h in hashes if h.found]
    columns, unknown = {}, []
    for one in found or hashes:
        try:
            (lib, dsn), pairs = one.pairs(
                one.data, lambda t: resolver.resolve(t)[0], _shape(resolver)
            )
        except Refused as why:
            if one.found:
                unknown.append(f"the columns {one.name}.find() writes: {why}")
            continue
        for name, read in pairs:
            table = (lib and lib.upper(), dsn.upper())
            columns[name.upper()] = (table, read.upper())
    return columns, unknown


def _split_resolved(libref: str | None, dsn: str) -> tuple[str | None, str]:
    """A macro can resolve to a two-level name: &SYSLAST -> STG.ORDERS.

    Args:
        libref: The libref written in the code, or None.
        dsn: The dataset name, possibly two-level after resolution.

    Returns:
        The (libref, name) pair.
    """
    if libref is None and "." in dsn:
        lib, name = dsn.split(".", 1)
        return lib, name
    return libref, dsn


def never_read(code: str, resolver: LogResolver) -> set[str]:
    """The tables that only `if 0 then set` names.

    They are never read, so they give the step columns and no value.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables and table names.

    Returns:
        The ids of the tables named only in never-run SET statements.
    """

    def named(text: str) -> set[str]:
        """The ids of the tables the SET statements in ``text`` read.

        Args:
            text: SAS code holding SET statements.

        Returns:
            The table ids of those inputs.
        """
        return {
            resolver.mint.table(lib or "WORK", dsn).id
            for lib, dsn, *_ in _parse_sources(
                text, resolver, [], StepRef("", 0)
            )
        }

    never = " ".join(m[1] for m in _NEVER_READ.finditer(code))
    if not never:
        return set()
    return named(never) - named(_NEVER_READ.sub(";", code))


def _parse_sources(
    code: str,
    resolver: LogResolver,
    flags: list[Flag],
    step: StepRef,
) -> list[tuple[str | None, str, list[str] | None, dict[str, str], list[str]]]:
    """Each input with the names the step sees.

    KEEP names the input's columns, RENAME= then gives some of them new
    names. DROP keeps the input's names.

    Args:
        code: The SAS code of the DATA step.
        resolver: Resolves macro variables and known table columns.
        flags: Receives a flag for each input that cannot be read.
        step: The step the code belongs to.

    Returns:
        Per input: (libref, name, KEEP names, RENAME pairs, DROP names).
    """
    sources = []
    for m in patterns.SET_STMT.finditer(code):
        for libref, dsn, keep, renamed, drop in _ds_tokens(
            m.group(2), resolver
        ):
            if "&" in dsn:
                resolved, ok = resolver.resolve(dsn)
                if not ok:
                    flags.append(
                        Flag(
                            ref_id=step_ref(step),
                            reason=FlagReason.MACRO_UNRESOLVED,
                            context=f"SET source unresolved: {dsn}",
                            snippet=dsn,
                        )
                    )
                    continue
                dsn = resolved
            if keep:
                back = {old: new for new, old in renamed.items()}
                keep = [back.get(k, k) for k in keep]
            if drop is not None and has_prefix(keep):
                key = _split_resolved(libref, dsn.upper())
                matched = _kept(
                    keep, ((key[0] or "WORK").upper(), key[1]), resolver
                )
                if matched is None:
                    # The names written outright are still certain.
                    keep = [k for k in keep if not k.endswith(":")]
                    drop = None
                else:
                    keep = matched
            if drop is None:
                flags.append(_list_flag(step, code, f"SET input {dsn}"))
                keep = keep or []
            sources.append(
                (*_split_resolved(libref, dsn.upper()), keep, renamed, drop)
            )
    return sources


def _extract_columns(
    code: str,
    targets: list[tuple[Table, list[str] | None]],
    origin: _Origin,
    resolver: LogResolver,
    step: StepRef,
    step_name: str,
    columns: list[Column],
    lineage: list[LineageChain],
    flags: list[Flag],
    doubted: dict[str, str],
    unsure: dict[str, str],
) -> None:
    """Edges into each target: its assignments, then its other kept columns.

    An assignment lands on a target only if the target keeps that column and
    the assignment runs before one of the target's OUTPUT statements.

    Args:
        code: The SAS code of the DATA step.
        targets: Per output table: its table and the names it keeps.
        origin: Which input each column of the step is read from.
        resolver: Resolves macro variables and known table columns.
        step: The step the code belongs to.
        step_name: The name the step is shown under.
        columns: Receives the target and source columns found.
        lineage: Receives the hops found.
        flags: Receives the flags for what cannot be traced.
        doubted: Receives, per column, why its source is doubtful.
        unsure: Receives, per table, why its columns are not all known.
    """
    outputs = _output_positions(code, targets, resolver)
    unread: dict[str, None] = {}

    def as_read(text: str) -> str:
        """The text as the resolver reads it, noting unknown macros.

        Args:
            text: SAS code with macro variables.

        Returns:
            The text with macro variables resolved where possible.
        """
        read, unknown = resolver.read_text(text)
        unread.update(dict.fromkeys(unknown))
        return read

    body = StepBody(code, as_read)
    created = body.created(origin)
    for text in body.unclassified:
        flags.append(
            Flag(
                ref_id=step_ref(step),
                reason=FlagReason.HAND_WRITTEN_CODE,
                context="DATA step statement of no known type",
                snippet=cut(text, 200),
            )
        )
    for arrays, text in body.unsettled:
        flags.append(
            Flag(
                ref_id=step_ref(step),
                reason=FlagReason.HAND_WRITTEN_CODE,
                context=(
                    f"which element of the array {arrays} is meant is not "
                    "settled by the code; no column is traced through it"
                ),
                snippet=cut(text, 200),
            )
        )
    if body.cut_after_run:
        flags.append(
            Flag(
                ref_id=step_ref(step),
                reason=FlagReason.HAND_WRITTEN_CODE,
                context=(
                    "DATA step run; inside %do: later statements not read"
                ),
                snippet=cut(code, 200),
            )
        )
    # One an assignment reads is flagged on its column, further down.
    for a in body.assignments:
        for name in resolver.read_text(a.logic)[1]:
            unread.pop(name, None)
    if unread:
        flags.append(
            Flag(
                ref_id=step_ref(step),
                reason=FlagReason.MACRO_UNRESOLVED,
                context=(
                    f"unresolved macro in a condition: {', '.join(unread)}"
                ),
                snippet=cut(code, 200),
            )
        )
    copied = Taking.UNFORMATTED if clears_formats(code) else Taking.COPY
    modify = _MODIFY.search(code)
    keys = set(_KEY.findall(modify[1].upper())) if modify else set()
    keyed = set()
    for found in _SET_KEY.finditer(code):
        lib, dsn = _split_resolved(None, resolver.read_text(found[1])[0])
        keyed.add(resolver.mint.table(lib or "WORK", dsn).id)
    # MODIFY adds no variable. Where the master's columns are not all
    # known, one set from no input column may be there or not.
    unproven: set[str] = set()
    if origin.master and not origin.whole_master():
        traced = {
            a.target
            for a in body.assignments
            if a.unsettled or a.unread or body.sources(a, created)
        }
        unproven = {a.target for a in body.assignments} - traced
        unproven -= {*body.by, *keys}
    # No hop comes of these, yet a copy of the one input must carry them.
    own = created | {a.target for a in body.assignments}
    for name in sorted(body.chose_rows - own):
        if _left_out(code, name.lower()):
            continue
        columns += [new_column(*found) for found in origin.only(name)]
    for table, _ in targets:
        doubtful: dict[str, None] = {}
        if body.unnamed:
            unsure[table.id] = (
                f"an element of the array {', '.join(body.unnamed)} is "
                "written, and which column it is is not known"
            )
        seen: set[tuple[str, str]] = set()
        assigned: set[str] = set()
        output = _output_options(code, resolver, table)
        assert output is not None
        drawn: list[tuple] = []
        for a in body.assignments:
            out_name = output.name(a.target)
            if out_name is None or origin.writes(table.id, a.target) is False:
                continue
            if not _runs_before_output(a.at, outputs[table.id]):
                continue
            if body.overwritten(a, outputs[table.id]):
                continue
            # Set by the step, listed or not: never a copy of an input.
            assigned.add(a.target)
            if (
                table.id == origin.master
                and a.target in unproven
                and out_name.upper() not in origin.noted
            ):
                doubtful[a.target] = None
                continue
            out_col = new_column(table.id, out_name)
            columns.append(out_col)
            arrays = [a.unsettled] if a.unsettled else []
            if arrays := [*arrays, *a.unread]:
                doubted[out_col.id] = (
                    f"an element of the array {', '.join(arrays)} is not "
                    "settled by the code"
                )
            if body.is_row_count(a, created):
                flags.append(_counted_flag(out_col.id, out_name))
            if "&" in a.logic or "%" in a.logic:
                flag_macro(
                    a.logic,
                    resolver,
                    column_ref(out_col.id),
                    flags,
                    resolver.read_text(a.logic)[1],
                )
            drawn.append((out_col, a))
        # Two branches can give one hop. It shows the one that reads a
        # column, not a constant the condition chose instead.
        for out_col, a in sorted(drawn, key=lambda d: not d[1].reads):
            for src in body.sources(a, created):
                if src.endswith(":"):
                    doubted[out_col.id] = (
                        f"which columns the prefix list {src.lower()} names "
                        "is not known"
                    )
                    continue
                for src_tid, src_name in origin.of(src):
                    _edge(
                        out_col,
                        src_tid,
                        src_name,
                        a.logic,
                        step,
                        step_name,
                        columns,
                        lineage,
                        seen,
                        Taking.ASSIGNMENT
                        if a.logic.strip().upper() == src_name.upper()
                        else None,
                    )
        names = [*output.listed(), *origin.passthrough()]
        # An input column replaced on some paths only keeps its own value
        # on the others; its hop shows the replacement.
        itself = {table.name.upper(), f"{table.libref}.{table.name}".upper()}
        listed = set(output.listed())
        replaced = {
            a.target: a.logic
            for a in body.assignments
            if a.target in assigned
            and body.may_keep(a.target, itself)
            and (
                origin.holds(a.target)
                # A listed name written before it is set was read.
                or a.target in listed
                and not origin.lists_every_input()
                and body.output_before_set(a.target, itself)
                # A value the step holds over rows is one it makes.
                and not body.carries(a.target)
            )
        }
        operands = {
            read.upper()
            for a in body.assignments
            for read in a.reads
            if read.upper() != a.target.upper() and not read.endswith(":")
        }
        # A look-up writes what the hash holds, listed by a keep or not.
        looked = origin.looked_up() if _FIND.search(code) else []
        for name in dict.fromkeys([*names, *replaced, *looked]):
            written = origin.writes(table.id, name)
            if written is None and name in operands and name not in assigned:
                flags.append(
                    Flag(
                        ref_id=step_ref(step),
                        reason=FlagReason.HAND_WRITTEN_CODE,
                        context=(
                            f"MODIFY adds no column: {name} is read to work "
                            "out another one, and no hop is drawn into a "
                            f"column {name} of the master, whose columns "
                            "are not known"
                        ),
                        snippet=cut(code, 200),
                    )
                )
                continue
            if written is None:
                # MODIFY matches on BY and KEY, and writes neither.
                matched = name in body.by or name in keys
            else:
                # A BY variable is in the master, or SAS matches no rows.
                matched = not written and name not in body.by
            if matched and name not in assigned:
                continue
            out_name = output.name(name)
            if out_name is None or (name in assigned and name not in replaced):
                continue
            out_col = new_column(table.id, out_name)
            columns.append(out_col)
            if written is None:
                flags.append(_unknown_master_flag(out_col.id, out_name))
                if name in assigned:
                    doubtful[name] = None
            # RETAIN'd and in no input: the step's own, with no source.
            if (
                body.retains(name)
                and not origin.holds(name)
                and origin.lists_every_input()
            ):
                continue
            sources = origin.of(name)
            # Which columns make up the index of `key=` the code does not
            # say: one of them holds what an input read before it gave.
            if (
                len(sources) == 1
                and sources[0][0] in keyed
                and origin.has_unlisted_but(sources[0][0])
            ):
                doubted[out_col.id] = (
                    f"{name} may be a key of set ... key=, whose value comes "
                    "from an input whose columns are not listed"
                )
            # With BY, a missing value leaves the master's own.
            replaced_by = body.by and table.id == origin.master
            if replaced_by and name not in assigned:
                sources = [*sources, (table.id, name)]
            for src_tid, src_name in dict.fromkeys(sources):
                if not origin.gives(src_tid, name):
                    continue
                _edge(
                    out_col,
                    src_tid,
                    src_name,
                    replaced.get(name, name),
                    step,
                    step_name,
                    columns,
                    lineage,
                    seen,
                    None if name in replaced else copied,
                )
        if doubtful:
            why = (
                "MODIFY adds no variable: whether the table has "
                f"{', '.join(doubtful)}, which the step sets, is not known"
            )
            unsure[table.id] = "; ".join(
                filter(None, (unsure.get(table.id), why))
            )
        for key, src_tid, src_name in origin.appended:
            if table.id != origin.master:
                break
            out_col = new_column(table.id, key)
            columns.append(out_col)
            _edge(
                out_col,
                src_tid,
                src_name,
                key,
                step,
                step_name,
                columns,
                lineage,
                seen,
                copied,
            )
        # MODIFY leaves the master's columns as they were.
        if table.id != origin.master:
            _note_shape(table, output, origin, assigned, resolver)


def _note_shape(
    table: Table,
    output: _Output,
    origin: _Origin,
    assigned: set[str],
    resolver: LogResolver,
) -> None:
    """Tell later steps the target's columns, when all of them are known.

    Args:
        table: The output table.
        output: What the target makes of the step's names.
        origin: Which input each column of the step is read from.
        assigned: The names the step sets.
        resolver: Receives the columns the target is known to have.
    """
    kept = output.keep if output.keep is not None else output.stmt_keep
    if kept is not None and not has_prefix(kept):
        held = output.listed()
    elif origin.lists_every_input():
        held = [*origin.passthrough(), *sorted(assigned)]
    else:
        held = []
    # An empty list is "not known": it replaces what an earlier write said.
    names = [n for n in map(output.name, held) if n is not None]
    resolver.note_columns(
        (table.libref, table.name),
        list(dict.fromkeys(names)),
        staging=table.id == origin.staged_into,
    )


def _unknown_master_flag(column_id: str, name: str) -> Flag:
    """The flag for a column the MODIFY master may or may not have.

    Args:
        column_id: The id of the column the hop lands on.
        name: The column name in the target.

    Returns:
        A hand-written-code flag on the column.
    """
    return Flag(
        ref_id=column_ref(column_id),
        reason=FlagReason.HAND_WRITTEN_CODE,
        context=(
            "MODIFY adds no column, and the master's columns are not "
            f"known: the hop into {name} holds only if it has one"
        ),
        snippet="",
    )


def _counted_flag(column_id: str, name: str) -> Flag:
    """The flag for a column the step makes by counting rows.

    Args:
        column_id: The id of the column the value lands on.
        name: The column name in the target.

    Returns:
        A hand-written-code flag on the column.
    """
    return Flag(
        ref_id=column_ref(column_id),
        reason=FlagReason.HAND_WRITTEN_CODE,
        context=(
            f"{name} is a value the step makes by counting rows; a new "
            "value has no source column"
        ),
        snippet="",
    )


def _edge(
    out_col: Column,
    src_tid: str,
    src_name: str,
    logic: str,
    step: StepRef,
    step_name: str,
    columns: list[Column],
    lineage: list[LineageChain],
    seen: set[tuple[str, str]],
    how: Taking | None = None,
) -> None:
    """Add one hop from a source column into an output column.

    Args:
        out_col: The output column the hop lands on.
        src_tid: The id of the source column's table.
        src_name: The source column's name.
        logic: The transformation logic of the hop.
        step: The step the hop belongs to.
        step_name: The name the step is shown under.
        columns: Receives the source column when it is new.
        lineage: Receives the hop, unless it is already seen.
        seen: The (output, source) column id pairs already added.
        how: How the value is taken, or None when it is not stated.
    """
    src_col = new_column(src_tid, src_name)
    if (out_col.id, src_col.id) in seen:
        return
    seen.add((out_col.id, src_col.id))
    columns.append(src_col)
    lineage.append(
        LineageChain(
            id=make_hop_id(step.job_id, out_col.id, src_col.id),
            mart_column_id=out_col.id,
            source_column_id=src_col.id,
            chain_order=1,
            job_id=step.job_id,
            step_name=step_name,
            step_type=StepType.DATA,
            transformation_logic=logic,
            evidence=Evidence.PARSED_SQL,
            how=how,
        )
    )


def _output_positions(
    code: str,
    targets: list[tuple[Table, list[str] | None]],
    resolver: LogResolver,
) -> dict[str, list[int]]:
    """Per target table id, where the step OUTPUTs to it.

    A step with no OUTPUT statement outputs every target at its end; an
    OUTPUT naming nothing outputs them all.

    Args:
        code: The SAS code of the DATA step.
        targets: Per output table: its table and the names it keeps.
        resolver: Resolves macro variables in the OUTPUT names.

    Returns:
        Per target table id, the code positions where it is written.
    """
    by_name = {f"{t.libref}.{t.name}".upper(): t.id for t, _ in targets}
    positions: dict[str, list[int]] = {t.id: [] for t, _ in targets}
    explicit = False
    for m in _OUTPUT_STMT.finditer(code):
        explicit = True
        name = m.group(1)
        if not name:
            for tid in positions:
                positions[tid].append(m.start())
            continue
        resolved, _ = resolver.resolve(name)
        lib, dsn = _split_resolved(None, resolved.upper())
        tid = by_name.get(f"{lib or 'WORK'}.{dsn}")
        if tid:
            positions[tid].append(m.start())
            continue
        # Which table that is is not known, so any may be written here.
        for places in positions.values():
            places += [m.start(), len(code)]
    if not explicit:
        return {tid: [len(code)] for tid in positions}
    return {tid: pos or [len(code)] for tid, pos in positions.items()}


def _runs_before_output(at: int, positions: list[int]) -> bool:
    """Whether a code position comes before one of the OUTPUT positions.

    Args:
        at: The code position of the assignment.
        positions: The code positions where the table is written.

    Returns:
        True when some output position is after ``at``.
    """
    return any(p > at for p in positions)
