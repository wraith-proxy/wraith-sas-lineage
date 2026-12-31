"""PROC SORT extractor: a pure reorder/dedupe, so every column passes through.

The KEEP=, DROP= and RENAME= options of data= and out= apply, in place too.
Columns are those earlier steps of the job wrote to the input table, or
failing that those other jobs declared for it. If none are known, or
they rest only on INSERT column lists, the step is flagged.
"""

from __future__ import annotations

import re

from sas_lineage.flag_refs import StepRef, step_ref
from sas_lineage.ids import column_id
from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.models import (
    Column,
    Evidence,
    Flag,
    FlagReason,
    LineageChain,
    StepType,
    Table,
    Taking,
)
from sas_lineage.parser import patterns
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.extractors._factory import (
    flag_macro,
    forget_columns,
    names_from_calls,
    new_column,
    whole_block,
)
from sas_lineage.parser.extractors.data_step import ds_options
from sas_lineage.parser.extractors.var_lists import covers
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.sql_tokeniser import closing_paren
from sas_lineage.secrets import cut

_OUT = re.compile(r"\bout\s*=\s*([&\w.]+)", re.IGNORECASE)


class ProcSortExtractor:
    """Same-name column edges from PROC SORT's data= to its out= table.

    A sort with no out= writes its input back in place, which is handled
    by a separate path, so only the options of the table change.
    """

    def can_extract(self, code_block: str) -> bool:
        """Tells whether the code block is a PROC SORT.

        Args:
            code_block: The SAS code of one step.

        Returns:
            True when the first PROC statement is SORT.
        """
        m = patterns.PROC_STMT.search(code_block)
        return bool(m) and m.group(1).lower() == "sort"

    @names_from_calls
    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        """Traces each column of the data= table to the out= table.

        Args:
            code_block: The SAS code of one step.
            resolver: The log resolver, which replaces macro variables and
                knows the columns of each table.
            step: The reference of the step the code belongs to.
            step_name: The name of the step the code belongs to.

        Returns:
            The hops and flags of the sort, or nothing when the step has
            no data= option.
        """
        data = patterns.PROC_SORT_DATA.search(code_block)
        out = _OUT.search(code_block)
        if data is None:
            return ExtractResult()
        if out is None:
            return _in_place(code_block, data, resolver, step, step_name)
        ref_id = step_ref(step)
        flags: list[Flag] = []
        text, resolved = resolver.resolve(data.group(1))
        if not resolved:
            flag_macro(text, resolver, ref_id, flags)
            return ExtractResult(flags=flags)
        lib, _, name = text.upper().rpartition(".")
        source = resolver.mint.table(lib or "WORK", name)
        written, resolved = resolver.resolve(out.group(1))
        if not resolved:
            flag_macro(out.group(1), resolver, ref_id, flags)
            return ExtractResult(flags=flags)
        library, _, table = written.upper().rpartition(".")
        target = resolver.mint.table(library or "WORK", table)
        names = resolver.columns_of((source.libref, source.name))
        inferred = resolver.columns_inferred((source.libref, source.name))
        pairs = [(c, c) for c in names]
        listed = False
        for found in (data, out):
            options = _options(code_block, found.end())
            keep, renamed, drop = ds_options(options, resolver)
            if drop is None:
                flags.append(
                    Flag(
                        ref_id=ref_id,
                        reason=FlagReason.HAND_WRITTEN_CODE,
                        context=(
                            f"PROC SORT of {name}: a variable list cannot "
                            "be written out; its columns are not traced"
                        ),
                        snippet=cut(code_block, 200),
                    )
                )
                pairs, listed = [], True
                continue
            if keep is not None:
                held = {o.upper() for o, _ in pairs}
                pairs = [p for p in pairs if covers(keep, p[0].upper())]
                # A KEEP list names its columns whatever the input's shape.
                if not listed and (not names or inferred):
                    pairs += [
                        (k, k)
                        for k in keep
                        if not k.endswith(":") and k not in held
                    ]
                if not any(k.endswith(":") for k in keep):
                    listed = True
            new = {old: n for n, old in renamed.items()}
            pairs = [
                (new.get(o.upper(), o), source_name)
                for o, source_name in pairs
                if not covers(drop, o.upper())
            ]
        if not listed and (not names or inferred):
            known = (
                "columns inferred from INSERT lists"
                if names
                else "has no known columns"
            )
            flags.append(
                Flag(
                    ref_id=ref_id,
                    reason=FlagReason.HAND_WRITTEN_CODE,
                    context=f"PROC SORT input {name} {known}",
                    snippet=cut(code_block, 200),
                )
            )
        # A `format`, `label` or `attrib` statement may change either.
        shown = re.search(r";\s*(?:format|label|attrib)\b", code_block, re.I)
        how = Taking.UNTOLD if shown else Taking.COPY
        columns, lineage = _copies(source, target, pairs, how, step, step_name)
        if inferred and not listed:
            forget_columns(resolver, (target.libref, target.name))
        resolver.note_columns(
            (target.libref, target.name),
            [o for o, _ in pairs],
            inferred=inferred and not listed,
        )
        return whole_block(
            code_block, [source, target], columns, lineage, flags, [target]
        )


def _copies(
    source: Table,
    target: Table,
    pairs: list[tuple[str, str]],
    how: Taking,
    step: StepRef,
    step_name: str,
) -> tuple[list[Column], list[LineageChain]]:
    """Builds one lineage hop for each column a sort passes through.

    Args:
        source: The table the sort reads.
        target: The table the sort writes.
        pairs: The (target name, source name) of each column that stays.
        how: Whether the value is copied, or its logic is untold because a
            format, label or attrib statement may change it.
        step: The reference of the step the code belongs to.
        step_name: The name of the step the code belongs to.

    Returns:
        The columns of both tables and one lineage hop for each pair.
    """
    columns: list[Column] = []
    lineage: list[LineageChain] = []
    for out_name, col in pairs:
        out_col = new_column(target.id, out_name)
        src_col = new_column(source.id, col)
        columns += [out_col, src_col]
        lineage.append(
            LineageChain(
                id=make_hop_id(step.job_id, out_col.id, src_col.id),
                mart_column_id=out_col.id,
                source_column_id=src_col.id,
                chain_order=1,
                job_id=step.job_id,
                step_name=step_name,
                step_type=StepType.PROC_SORT,
                how=how,
                transformation_logic=col,
                evidence=Evidence.PARSED_SQL,
            )
        )
    return columns, lineage


def _options(code_block: str, at: int) -> str | None:
    """Reads the bracketed options right after a data set's name.

    Args:
        code_block: The SAS code of one step.
        at: The offset just past the data set's name.

    Returns:
        The options with their brackets, or None when there are none or
        the brackets do not close.
    """
    opened = re.compile(r"\s*\(").match(code_block, at)
    if not opened:
        return None
    start = opened.end() - 1
    end = closing_paren(code_block, start)
    return None if end is None else code_block[start : end + 1]


def _in_place(
    code_block: str,
    data: re.Match[str],
    resolver: LogResolver,
    step: StepRef,
    step_name: str,
) -> ExtractResult:
    """Traces a PROC SORT that writes its input back over itself.

    A sort in place moves no value, but `keep=` and `drop=` leave the
    table fewer columns and `rename=` gives one a new name: the later steps
    must be given what is left, and a new name takes its hop from the old
    one.

    Args:
        code_block: The SAS code of one step.
        data: The match of the data= table name in the code.
        resolver: The log resolver, which replaces macro variables and
            knows the columns of each table.
        step: The reference of the step the code belongs to.
        step_name: The name of the step the code belongs to.

    Returns:
        The hops, flags and dropped columns of the sort, or nothing when
        the code cannot be read.
    """
    text, resolved = resolver.resolve(data.group(1))
    options = _options(code_block, data.end())
    if not resolved or not options:
        return ExtractResult()
    keep, renamed, drop = ds_options(options, resolver)
    lib, _, name = text.upper().rpartition(".")
    key = (lib or "WORK", name)
    if drop is None:
        forget_columns(resolver, key)
        why = "its options cannot be read; its columns are not traced"
        return ExtractResult(flags=[_flag(step, name, why, code_block)])

    def stays(name: str) -> bool:
        """Tells whether a column is still in the table after the sort.

        Args:
            name: The column name, as the step writes it.

        Returns:
            True when the KEEP= list covers the name and the DROP= list
            does not.
        """
        return (keep is None or covers(keep, name.upper())) and not covers(
            drop, name.upper()
        )

    renamed = {new: old for new, old in renamed.items() if stays(old)}
    if keep is None and not drop and not renamed:
        return ExtractResult()
    known = listed = resolver.columns_of(key)
    if resolver.columns_inferred(key) or not known:
        known = [k for k in keep or [] if not k.endswith(":")]
    new_names = {old: new for new, old in renamed.items()}
    left = [new_names.get(c.upper(), c) for c in known if stays(c)]
    if known:
        resolver.note_columns(key, left)
    table = resolver.mint.table(*key)
    after = {column_id(table.id, c) for c in left}
    after |= {column_id(table.id, new) for new in renamed}
    dropped = {column_id(table.id, c) for c in listed} - after
    if not renamed:
        return ExtractResult(dropped=dropped)
    pairs = _traceable(renamed, key, resolver)
    flags = []
    if len(pairs) < len(renamed):
        why = "columns trade names; they are not traced"
        flags.append(_flag(step, name, why, code_block))
    columns, lineage = _copies(
        table, table, pairs, Taking.COPY, step, step_name
    )
    result = whole_block(code_block, [table], columns, lineage, flags, [table])
    result.dropped = dropped
    return result


def _traceable(
    renamed: dict[str, str], key: tuple[str, str], resolver: LogResolver
) -> list[tuple[str, str]]:
    """Picks the renames a sort in place can give a hop.

    A column is one name, so a name handed from one column to another
    cannot say which of the two it means: a later read of it is not traced.
    Renaming a column back gets no hop either, which would run in a circle.

    Args:
        renamed: The new name of each column, keyed by its old name.
        key: The library and name of the table.
        resolver: The log resolver, which keeps the renames seen so far.

    Returns:
        The (new, old) pairs that get a hop. A name that cannot be traced
        is left out.
    """
    pairs = []
    stale = set(resolver.stale_columns)
    for new, old in renamed.items():
        if new in renamed.values() or (key, old) in stale:
            resolver.stale_columns.add((key, new))
        elif not _came_from(old, new, key, resolver):
            pairs.append((new, old))
            resolver.renamed_in_place.add((key, new, old))
    return pairs


def _came_from(
    column: str, other: str, key: tuple[str, str], resolver: LogResolver
) -> bool:
    """Tells whether a column got its name, however long ago, from another.

    Args:
        column: The column name to trace back.
        other: The name it may have come from.
        key: The library and name of the table.
        resolver: The log resolver, which keeps the renames seen so far.

    Returns:
        True when a chain of earlier renames leads from other to column.
    """
    before = {column}
    while before:
        if other in before:
            return True
        before = {
            old
            for table, new, old in resolver.renamed_in_place
            if table == key and new in before
        }
    return False


def _flag(step: StepRef, name: str, why: str, code_block: str) -> Flag:
    """Flags a PROC SORT in place whose columns are not fully traced.

    Args:
        step: The reference of the step the code belongs to.
        name: The name of the table the sort works on.
        why: The reason the columns are not traced.
        code_block: The SAS code of one step, cut for the snippet.

    Returns:
        A hand-written-code flag for the step.
    """
    return Flag(
        ref_id=step_ref(step),
        reason=FlagReason.HAND_WRITTEN_CODE,
        context=f"PROC SORT of {name} in place: {why}",
        snippet=cut(code_block, 200),
    )
