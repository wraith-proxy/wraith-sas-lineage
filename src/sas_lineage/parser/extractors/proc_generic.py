"""Generic PROC extractor: everything that is not PROC SQL.

PROC MEANS/SUMMARY/TRANSPOSE are column-traced by `proc_reshape` where
their statements name the columns. Anything else must not be silently
dropped (flag-never-drop): capture the input (data=) and output (out=)
datasets at table level and flag the column gap for any PROC other than
SORT (a pure reorder that preserves columns unchanged).
"""

from __future__ import annotations

import re

from sas_lineage.flag_refs import (
    StepRef,
    step_ref,
)
from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.models import (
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
    names_from_calls,
    new_column,
    whole_block,
)
from sas_lineage.parser.extractors.proc_reshape import trace_reshape
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.report_tables import hops, read_reports
from sas_lineage.secrets import cut

_LIBRARY = re.compile(r"\blib(?:rary)?\s*=\s*([\w&.]+)", re.IGNORECASE)
_CHANGE = re.compile(r";\s*change\b([^;/]*)", re.IGNORECASE)
_PAIR = re.compile(r"([\w&.]+)\s*=\s*([\w&.]+)")


def _renamed_tables(
    code_block: str, resolver: LogResolver, step: StepRef, step_name: str
) -> ExtractResult:
    """Traces a PROC DATASETS CHANGE statement, which renames a table.

    `change old=new` in PROC DATASETS: every column goes with it.

    Args:
        code_block: The SAS code of one step.
        resolver: The log resolver, which replaces macro variables and
            knows the columns of each table.
        step: The reference of the step the code belongs to.
        step_name: The name of the step the code belongs to.

    Returns:
        The tables, columns and hops of each renamed table, with flags for
        a name that is unknown or still holds a macro.
    """
    found = ExtractResult()
    option = _LIBRARY.search(code_block.partition(";")[0])
    for change in _CHANGE.finditer(code_block):
        for pair in _PAIR.findall(change[1]):
            written = (option[1] if option else "WORK", *pair)
            library, old, new = (resolver.resolve(w)[0] for w in written)
            if "&" in library + old + new:
                flag_macro(change[1], resolver, step_ref(step), found.flags)
                continue
            source, target = (
                resolver.mint.table(library.upper(), name.upper())
                for name in (old, new)
            )
            found.tables += [source, target]
            found.outputs.append(target)
            key = (source.libref, source.name)
            names = resolver.columns_of(key)
            if not names or resolver.columns_inferred(key):
                found.flags.append(
                    Flag(
                        ref_id=step_ref(step),
                        reason=FlagReason.HAND_WRITTEN_CODE,
                        context=f"PROC DATASETS gives {old} the name {new}, "
                        "and not all its columns are known",
                        snippet=cut(code_block, 200),
                    )
                )
            for name in names:
                made = new_column(target.id, name)
                read = new_column(source.id, name)
                found.columns += [made, read]
                found.lineage.append(
                    LineageChain(
                        id=make_hop_id(step.job_id, made.id, read.id),
                        mart_column_id=made.id,
                        source_column_id=read.id,
                        chain_order=1,
                        job_id=step.job_id,
                        step_name=step_name,
                        step_type=StepType.OTHER,
                        transformation_logic=name,
                        evidence=Evidence.PARSED_SQL,
                        how=Taking.COPY,
                    )
                )
            resolver.note_columns(
                (target.libref, target.name),
                names,
                inferred=resolver.columns_inferred(key),
            )
    if not found.lineage:
        return found
    return whole_block(
        code_block,
        found.tables,
        found.columns,
        found.lineage,
        found.flags,
        found.outputs,
    )


def _reports(
    code_block: str, resolver: LogResolver, step: StepRef, step_name: str
) -> ExtractResult | None:
    """Traces the output tables of a procedure that reports on its input.

    Args:
        code_block: The SAS code of one step.
        resolver: The log resolver, which replaces macro variables and
            knows the shape of each table.
        step: The reference of the step the code belongs to.
        step_name: The name of the step the code belongs to.

    Returns:
        The tables, columns and hops of each report, or None when the
        code names no report.
    """
    found = ExtractResult()
    reports = read_reports(
        resolver.resolve(code_block)[0], shape=resolver.shape_of
    )
    for name, report in reports.items():
        target = resolver.mint.table(*name)
        sources, columns, lineage = hops(
            report, target, resolver.mint.table, step.job_id, step_name
        )
        found.tables += [*sources, target]
        found.columns += columns
        found.lineage += lineage
        found.outputs.append(target)
        # a list that may lack columns is not taken as the whole
        resolver.note_columns(name, [] if report.more else [*report.columns])
    if not reports:
        return None
    return whole_block(
        code_block,
        found.tables,
        found.columns,
        found.lineage,
        [],
        found.outputs,
    )


def _both(
    first: ExtractResult | None, second: ExtractResult | None
) -> ExtractResult | None:
    """Joins the results of two extractors that both read one step.

    A PROC MEANS with `ods output` writes tables by both.

    Args:
        first: The result of one extractor, or None when it found nothing.
        second: The result of the other extractor, or None when it found
            nothing.

    Returns:
        The one result that is present, the two results joined, or None
        when neither has a result.
    """
    if first is None or second is None:
        return first or second
    return ExtractResult(
        first.tables + second.tables,
        first.columns + second.columns,
        first.lineage + second.lineage,
        first.flags + second.flags,
        first.statements + second.statements,
        first.outputs + second.outputs,
    )


class GenericProcExtractor:
    """Captures non-SQL PROC steps at table level; flags untraced columns.

    A PROC that names its columns is traced by the reshape path. Any other
    PROC keeps its input and output tables, and is flagged for review
    unless it is a SORT.
    """

    def can_extract(self, code_block: str) -> bool:
        """Tells whether the first PROC is not SQL, APPEND or SORT.

        Args:
            code_block: The SAS code of one step.

        Returns:
            True when the first PROC statement is not one of those three.
        """
        m = patterns.PROC_STMT.search(code_block)
        return bool(m) and m.group(1).lower() not in (
            "sql",
            "append",
            "sort",
        )

    @names_from_calls
    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        """Captures a PROC step's tables and traces the columns it can.

        Args:
            code_block: The SAS code of one step.
            resolver: The log resolver, which replaces macro variables and
                knows the columns of each table.
            step: The reference of the step the code belongs to.
            step_name: The name of the step the code belongs to.

        Returns:
            The tables, outputs, hops and flags of the step.
        """
        m = patterns.PROC_STMT.search(code_block)
        if m is None:
            return ExtractResult()
        ptype = m.group(1).upper()
        if ptype == "DATASETS":
            return _renamed_tables(code_block, resolver, step, step_name)
        traced = _both(
            _reports(code_block, resolver, step, step_name),
            trace_reshape(ptype, code_block, resolver, step, step_name),
        )
        if traced is not None:
            return traced

        tables: list[Table] = []
        outputs: list[Table] = []
        for pat in (patterns.PROC_DATA_ARG, patterns.PROC_OUT_ARG):
            m = pat.search(code_block)
            # the `out=` of PROC COPY names a library, not a table
            if m and (ptype, pat) != ("COPY", patterns.PROC_OUT_ARG):
                table = resolver.mint.table(
                    (m.group(1) or "WORK").upper(), m.group(2).upper()
                )
                tables.append(table)
                if pat is patterns.PROC_OUT_ARG:
                    outputs.append(table)

        flags: list[Flag] = []
        out = patterns.PROC_OUT_ARG.search(code_block)
        if out and ptype != "SORT":
            dsn = out.group(2).upper()
            flags.append(
                Flag(
                    ref_id=step_ref(step),
                    reason=FlagReason.HAND_WRITTEN_CODE,
                    context=f"PROC {ptype} output {dsn} not column-traced",
                    snippet=cut(code_block, 200),
                )
            )

        return ExtractResult(tables, [], [], flags, outputs=outputs)
