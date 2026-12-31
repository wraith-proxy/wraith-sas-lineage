"""PROC APPEND extractor: the DI Table Loader's load statement.

``proc append base=LIB.T data=&etls_lastTable (keep=A B C) force;`` copies
the kept columns of the loader's input, same names, into the target. With
no KEEP= list the columns are unknown here: the step is flagged, not
guessed.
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
from sas_lineage.parser.extractors.data_step import ds_options
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.secrets import cut


class ProcAppendExtractor:
    """Column edges for PROC APPEND, from its KEEP= list.

    A load with no KEEP= list is flagged, unless the data= table is a Table
    Loader map view, whose map then gives the columns.
    """

    def can_extract(self, code_block: str) -> bool:
        """Tells whether the code block holds a PROC APPEND.

        Args:
            code_block: The SAS code of one step.

        Returns:
            True when the pattern for PROC APPEND matches.
        """
        return bool(patterns.PROC_APPEND.search(code_block))

    @names_from_calls
    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        """Traces each kept column of the data= table into the base= table.

        Args:
            code_block: The SAS code of one step.
            resolver: The log resolver, which replaces macro variables and
                knows the columns of each table.
            step: The reference of the step the code belongs to.
            step_name: The name of the step the code belongs to.

        Returns:
            The tables, hops and flags of the append, or nothing when the
            code is not a PROC APPEND.
        """
        m = patterns.PROC_APPEND.search(code_block)
        if m is None:
            return ExtractResult()
        ref_id = step_ref(step)
        flags: list[Flag] = []
        base, resolved = resolver.resolve(m.group(1))
        if not resolved:
            flag_macro(m.group(1), resolver, ref_id, flags)
            return ExtractResult(flags=flags)
        lib, _, name = base.upper().rpartition(".")
        target = resolver.mint.table(lib or "WORK", name)
        tables = [target]

        data, resolved = resolver.resolve(m.group(2))
        if not resolved:
            flag_macro(m.group(2), resolver, ref_id, flags)
            return ExtractResult(tables, [], [], flags, outputs=[target])
        lib, _, name = data.upper().rpartition(".")
        source = resolver.mint.table(lib or "WORK", name)
        tables.append(source)

        keep, renamed, _ = ds_options(m.group(3), resolver)
        if keep is None:
            relay = resolver.relay_map((lib or "WORK", name))
            if relay is not None:
                return self._through_relay(
                    code_block,
                    relay,
                    resolver,
                    target,
                    tables,
                    step,
                    step_name,
                )
            flags.append(
                Flag(
                    ref_id=ref_id,
                    reason=FlagReason.HAND_WRITTEN_CODE,
                    context="PROC APPEND without KEEP= not column-traced",
                    snippet=cut(code_block, 200),
                )
            )
            return ExtractResult(tables, [], [], flags, outputs=[target])

        columns: list[Column] = []
        lineage: list[LineageChain] = []
        appended = {old: new for new, old in renamed.items()}
        for col in keep:
            out_col = new_column(target.id, appended.get(col, col))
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
                    step_type=StepType.OTHER,
                    transformation_logic=col,
                    evidence=Evidence.PARSED_SQL,
                    how=Taking.APPEND,
                )
            )
        return whole_block(
            code_block, tables, columns, lineage, flags, [target]
        )

    def _through_relay(
        self,
        code_block: str,
        relay: tuple[tuple[str, str], dict[str, list[str]]],
        resolver: LogResolver,
        target: Table,
        tables: list[Table],
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        """Traces an append from a Table Loader map view through its map.

        Appending a Table Loader map view: its map is the column map.

        Args:
            code_block: The SAS code of one step.
            relay: The view's table as (library, name), and its map from
                each output column to the columns it reads.
            resolver: The log resolver, which mints the view's table.
            target: The table the append writes to.
            tables: The tables of the step so far. The view is added to it.
            step: The reference of the step the code belongs to.
            step_name: The name of the step the code belongs to.

        Returns:
            The tables, columns and one hop for each column the map reads.
        """
        (lib, name), mapping = relay
        source = resolver.mint.table(lib, name)
        tables.append(source)
        columns: list[Column] = []
        lineage: list[LineageChain] = []
        for out_name, reads in mapping.items():
            out_col = new_column(target.id, out_name)
            columns.append(out_col)
            for read in dict.fromkeys(reads):
                src_col = new_column(source.id, read.upper())
                columns.append(src_col)
                lineage.append(
                    LineageChain(
                        id=make_hop_id(step.job_id, out_col.id, src_col.id),
                        mart_column_id=out_col.id,
                        source_column_id=src_col.id,
                        chain_order=1,
                        job_id=step.job_id,
                        step_name=step_name,
                        step_type=StepType.OTHER,
                        transformation_logic=out_name,
                        evidence=Evidence.PARSED_SQL,
                    )
                )
        return whole_block(code_block, tables, columns, lineage, [], [target])
