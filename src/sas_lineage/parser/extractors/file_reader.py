"""
File Reader extractor: a DATA step that reads a flat file with INFILE.

The file is the source dataset (libref FILE, name = the resolved path, so
the dynamic ``&RUN_DATE`` is the day the log ran); each INPUT column maps
to the same-named column of the file. An unresolved path is flagged and
no column edge is drawn.
"""

from __future__ import annotations

from sas_lineage.flag_refs import StepRef, step_ref
from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.models import (
    Column,
    Evidence,
    Flag,
    LineageChain,
    StepType,
)
from sas_lineage.parser import patterns
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.extractors._factory import (
    flag_macro,
    new_column,
    whole_block,
)
from sas_lineage.parser.extractors.data_step import _parse_data_target
from sas_lineage.parser.log_resolver import LogResolver


class FileReaderExtractor:
    """Column edges from a flat file to the DATA step's output table."""

    def can_extract(self, code_block: str) -> bool:
        return bool(
            patterns.DATA_STMT.search(code_block)
            and patterns.DATA_INFILE.search(code_block)
        )

    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        infile = patterns.DATA_INFILE.search(code_block)
        flags: list[Flag] = []
        lib, name = _parse_data_target(code_block, resolver, flags, step)
        if infile is None or not name or "&" in name:
            return ExtractResult(flags=flags)
        out = resolver.mint.table((lib or "WORK").upper(), name.upper())
        path, resolved = resolver.resolve(infile.group(1))
        if not resolved:
            flag_macro(infile.group(1), resolver, step_ref(step), flags)
            return ExtractResult([out], [], [], flags, outputs=[out])

        source = resolver.mint.file(path)
        columns: list[Column] = []
        lineage: list[LineageChain] = []
        inputs = patterns.DATA_INPUT.search(code_block)
        for col in (inputs.group(1) if inputs else "").upper().split():
            out_col = new_column(out.id, col)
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
                    step_type=StepType.DATA,
                    transformation_logic=col,
                    evidence=Evidence.PARSED_SQL,
                )
            )
        resolver.note_columns(
            (out.libref, out.name), [c.name for c in columns[::2]]
        )
        return whole_block(
            code_block, [out, source], columns, lineage, flags, [out]
        )
