"""
Generic PROC extractor: everything that is not PROC SQL.

PROC SORT/FORMAT/TRANSPOSE/SUMMARY etc. are not column-traced, but they must
not be silently dropped (flag-never-drop). Captures the input (data=) and
output (out=) datasets at table level; flags the column gap for any PROC other
than SORT (a pure reorder that preserves columns unchanged).
"""

from __future__ import annotations

from sas_lineage.flag_refs import (
    StepRef,
    step_ref,
)
from sas_lineage.models import (
    Flag,
    FlagReason,
    Table,
)
from sas_lineage.parser import patterns
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.log_resolver import LogResolver


class GenericProcExtractor:
    """Captures non-SQL PROC steps at table level; flags untraced columns."""

    def can_extract(self, code_block: str) -> bool:
        m = patterns.PROC_STMT.search(code_block)
        return bool(m) and m.group(1).lower() not in (
            "sql",
            "append",
            "sort",
        )

    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        m = patterns.PROC_STMT.search(code_block)
        if m is None:
            return ExtractResult()
        ptype = m.group(1).upper()

        tables: list[Table] = []
        outputs: list[Table] = []
        for pat in (patterns.PROC_DATA_ARG, patterns.PROC_OUT_ARG):
            m = pat.search(code_block)
            if m:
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
                    snippet=code_block[:200],
                )
            )

        return ExtractResult(tables, [], [], flags, outputs=outputs)
