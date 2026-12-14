"""
Surrogate Key Generator extractor.

DI's generator joins the incoming table to the key table in PROC SQL
(``create table work.etls_keyed``, see ``ProcSqlExtractor``) and then
copies it through a DATA step that mints the missing keys. The step's real
lineage is the collapse of the two: every incoming column passes through,
and the key column comes from the key table (the dimension it maintains).
"""

from __future__ import annotations

import re

from sas_lineage.flag_refs import StepRef
from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.models import (
    Column,
    Evidence,
    LineageChain,
    StepType,
)
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.extractors._factory import new_column, whole_block
from sas_lineage.parser.log_resolver import LogResolver

_SKG_DATA = re.compile(
    r"^\s*data\s+(?:(\w+)\.)?(\w+)\s*;\s*set\s+(?:(\w+)\.)?(\w+)\s*;",
    re.IGNORECASE,
)


def keyed_pass(code_block: str, resolver: LogResolver):
    """``(output, key-join table)`` for a generator's DATA step, else None."""
    m = _SKG_DATA.match(code_block)
    if not m:
        return None
    keyed = ((m.group(3) or "WORK").upper(), m.group(4).upper())
    if resolver.keyed(keyed) is None:
        return None
    return ((m.group(1) or "WORK").upper(), m.group(2).upper()), keyed


class SurrogateKeyExtractor:
    def can_extract(self, code_block: str) -> bool:
        return _SKG_DATA.match(code_block) is not None

    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        found = keyed_pass(code_block, resolver)
        if found is None:
            return ExtractResult()
        out, keyed = found
        source, keys = resolver.keyed(keyed)
        out_table = resolver.mint.table(*out)
        tables = [out_table]
        columns: list[Column] = []
        lineage: list[LineageChain] = []
        origins = {n: source for n in resolver.columns_of(source)}
        origins.update(keys)
        for name, origin in origins.items():
            src_table = resolver.mint.table(*origin)
            tables.append(src_table)
            out_col = new_column(out_table.id, name)
            src_col = new_column(src_table.id, name)
            columns += [out_col, src_col]
            lineage.append(
                LineageChain(
                    id=make_hop_id(step.job_id, out_col.id, src_col.id),
                    mart_column_id=out_col.id,
                    source_column_id=src_col.id,
                    chain_order=1,
                    job_id=step.job_id,
                    step_name=step_name,
                    step_type=StepType.DATA,
                    transformation_logic=name,
                    evidence=Evidence.PARSED_SQL,
                )
            )
        return whole_block(
            code_block, tables, columns, lineage, [], [out_table]
        )
