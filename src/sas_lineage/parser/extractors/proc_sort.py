"""
PROC SORT extractor: a pure reorder/dedupe, so every column passes through.

Columns are those earlier steps of the job wrote to the input table. If
none are known the step is flagged, not guessed.
"""

from __future__ import annotations

from sas_lineage.flag_refs import StepRef, step_ref
from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.models import (
    Column,
    Evidence,
    Flag,
    FlagReason,
    LineageChain,
    StepType,
    Table,
)
from sas_lineage.parser import patterns
from sas_lineage.parser.extractors._factory import flag_macro, new_column
from sas_lineage.parser.log_resolver import LogResolver


class ProcSortExtractor:
    """Same-name column edges from PROC SORT's data= to its out= table."""

    def can_extract(self, code_block: str) -> bool:
        m = patterns.PROC_STMT.search(code_block)
        return bool(m) and m.group(1).lower() == "sort"

    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> tuple[list[Table], list[Column], list[LineageChain], list[Flag]]:
        data = patterns.PROC_SORT_DATA.search(code_block)
        out = patterns.PROC_OUT_ARG.search(code_block)
        if data is None or out is None:
            return [], [], [], []
        ref_id = step_ref(step)
        flags: list[Flag] = []
        text, resolved = resolver.resolve(data.group(1))
        if not resolved:
            flag_macro(text, resolver, ref_id, flags)
            return [], [], [], flags
        lib, _, name = text.upper().rpartition(".")
        source = resolver.mint.table(lib or "WORK", name)
        target = resolver.mint.table(
            (out.group(1) or "WORK").upper(), out.group(2).upper()
        )
        names = resolver.columns_of((source.libref, source.name))
        if not names:
            flags.append(
                Flag(
                    ref_id=ref_id,
                    reason=FlagReason.HAND_WRITTEN_CODE,
                    context=f"PROC SORT input {name} has no known columns",
                    snippet=code_block[:200],
                )
            )
        columns: list[Column] = []
        lineage: list[LineageChain] = []
        for col in names:
            out_col = new_column(target.id, col)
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
                    transformation_logic=col,
                    evidence=Evidence.PARSED_SQL,
                )
            )
        resolver.note_columns((target.libref, target.name), names)
        return [source, target], columns, lineage, flags
