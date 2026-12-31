"""Shared Column factory and macro flagging for extractors.

Tables are minted by `resolver.mint` (see `parser.table_identity`).
"""

from __future__ import annotations

import functools
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from sas_lineage.flag_refs import StepRef, step_ref
from sas_lineage.ids import column_id as make_col_id
from sas_lineage.models import (
    Column,
    Flag,
    FlagReason,
    Layer,
    LineageChain,
    Span,
    StatementDraft,
    Table,
)
from sas_lineage.parser import patterns
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.macro_text import substitute
from sas_lineage.parser.unnamed_tables import null_output
from sas_lineage.secrets import cut
from sas_lineage.translator.sas_sql_text import SPECIAL_LISTS
from sas_lineage.translator.stand_in import mask, spelled, unknown_call

if TYPE_CHECKING:
    from sas_lineage.parser.extractor import StepExtractor


def names_from_calls(
    extract: Callable[..., ExtractResult],
) -> Callable[..., ExtractResult]:
    """Wrap an extractor's `extract` so that unknown names are not taken.

    A name that a built-in macro function makes is not known, and nothing is
    said of it. Nor is a list by type, such as `_numeric_`, ever taken for a
    column.

    Args:
        extract: The `extract` method of an extractor.

    Returns:
        The same method, with the names from calls left out of its result.
    """

    @functools.wraps(extract)
    def read(
        self: StepExtractor,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        """Read the block with its macro calls masked, then drop the unknown.

        Args:
            self: The extractor whose `extract` is wrapped.
            code_block: The raw text of one step.
            resolver: The log resolver of the job.
            step: The step being read.
            step_name: Its name.

        Returns:
            The result with the unknown names removed and a Flag for each.
        """
        masked = mask(code_block, resolver.supplied)
        found = extract(self, masked, resolver, step, step_name)
        by_type = any(c.name.lower() in SPECIAL_LISTS for c in found.columns)
        null = {
            t.id
            for t in found.tables
            if null_output(t.libref, t.name, resolver, [masked])
        }
        if masked == code_block and not by_type and not null:
            return found
        # a table or column with no name can carry no Gap, so a Flag says it
        unnamed = {
            why
            for item in (*found.tables, *found.columns)
            if (why := unknown_call(item.name))
        }
        found = _known(found, null)

        def as_written(text: str) -> str:
            """The text as the code wrote it, where the mask left it.

            Args:
                text: A piece of the masked code.

            Returns:
                The same piece of the original code, or the spelled text.
            """
            at = masked.find(text)  # a marker is as long as its call
            return spelled(text) if at < 0 else code_block[at : at + len(text)]

        found.flags = [
            replace(
                f,
                context=spelled(f.context),
                snippet=as_written(f.snippet),
            )
            for f in found.flags
        ]
        found.flags += [
            Flag(step_ref(step), FlagReason.HAND_WRITTEN_CODE, why, "")
            for why in sorted(unnamed)
        ]
        return found

    return read


def _known(found: ExtractResult, null: set[str]) -> ExtractResult:
    """Remove what has no known name from a result.

    The tables and columns with no known name go, and so do the `null`
    tables, which SAS does not write.

    Args:
        found: The result to clean.
        null: The ids of the tables that SAS does not write.

    Returns:
        The same result object, cleaned in place.
    """
    tables = [
        t for t in found.tables if not (unknown_call(t.name) or t.id in null)
    ]
    lost = {t.id for t in found.tables} - {t.id for t in tables}
    columns = [
        c
        for c in found.columns
        if c.table_id not in lost
        and c.name.lower() not in SPECIAL_LISTS
        and not unknown_call(c.name)
    ]
    gone = lost | ({c.id for c in found.columns} - {c.id for c in columns})

    def known(edges: list[LineageChain]) -> list[LineageChain]:
        """The edges that touch no gone column, with their logic spelled.

        Args:
            edges: The lineage hops to check.

        Returns:
            The hops that remain.
        """
        # a Statement is stamped on these very objects: change them in place
        kept = [
            e
            for e in edges
            if not {e.mart_column_id, e.source_column_id} & gone
        ]
        for e in kept:
            e.transformation_logic = spelled(e.transformation_logic)
        return kept

    found.tables, found.columns = tables, columns
    found.lineage = known(found.lineage)
    for draft in found.statements:
        draft.edges = known(draft.edges)
        draft.query_aliases = {
            a: t for a, t in draft.query_aliases.items() if t not in lost
        }
    found.statements = [d for d in found.statements if d.edges]
    found.outputs = [t for t in found.outputs if t.id not in lost]
    found.flags = [
        replace(f, context=spelled(f.context))
        for f in found.flags
        if f.ref_id.partition(":")[2] not in gone
    ]
    return found


def flag_macro(
    text: str,
    resolver: LogResolver,
    ref_id: str,
    flags: list[Flag],
    unknown: list[str] | None = None,
) -> None:
    """Flag an unresolved macro, distinguishing DI autogen column names.

    Resolves first (log, then code %LET fallback); a name resolved there
    raises no flag. DI autogen column macros (&input_N_col_name) get the
    DYNAMIC_COLUMN_NAME reason; anything else MACRO_UNRESOLVED. A value
    that may not be the one in force is read, and flagged too.

    Args:
        text: The code that holds the macro.
        resolver: The log resolver of the job.
        ref_id: The id of the step the Flag belongs to.
        flags: The list the Flags are added to, in place.
        unknown: The names the macro left unknown, if any.
    """
    flags.extend(
        Flag(
            ref_id=ref_id,
            reason=FlagReason.MACRO_UNRESOLVED,
            context=doubt,
            snippet=cut(text, 200),
        )
        for doubt in resolver.doubted(text)
    )
    if not unknown and (
        resolver.resolve(text)[1]
        or "&" not in substitute(text, resolver.value_here)
    ):
        return
    if patterns.DI_AUTOGEN_COL.search(text):
        reason = FlagReason.DYNAMIC_COLUMN_NAME
        context = "DI autogen column macro unresolved"
    else:
        reason = FlagReason.MACRO_UNRESOLVED
        context = "unresolved macro in expression"
    if unknown:
        context += f": {', '.join(dict.fromkeys(unknown))}"
    flags.append(
        Flag(
            ref_id=ref_id,
            reason=reason,
            context=context,
            snippet=cut(text, 200),
        )
    )


def new_column(table_id: str, name: str) -> Column:
    """A raw Column of a table, with its type not known yet.

    Args:
        table_id: The id of the table the column is in.
        name: The name of the column.

    Returns:
        The Column, nullable, with the id made from the table and name.
    """
    return Column(
        id=make_col_id(table_id, name),
        table_id=table_id,
        name=name,
        layer=Layer.RAW,
        data_type="UNKNOWN",
        nullable=True,
    )


def whole_block(
    code_block: str,
    tables: list[Table],
    columns: list[Column],
    lineage: list[LineageChain],
    flags: list[Flag],
    outputs: list[Table] | None = None,
) -> ExtractResult:
    """A result whose hops all take the whole block as their Statement.

    Args:
        code_block: The raw text of the step.
        tables: The tables found.
        columns: The columns found.
        lineage: The hops found; they share one Statement.
        flags: The flags raised.
        outputs: The tables the step writes, if any.

    Returns:
        The result, with one Statement spanning the block when there are
        hops.
    """
    span = Span(
        len(code_block) - len(code_block.lstrip()),
        len(code_block.rstrip()),
    )
    drafts = [StatementDraft(span, lineage)] if lineage else []
    return ExtractResult(
        tables, columns, lineage, flags, drafts, outputs or []
    )


def forget_columns(resolver: LogResolver, table: tuple[str, str]) -> None:
    """Drop the full column list an earlier write gave a table.

    A later write that cannot say its columns leaves them not known.

    Args:
        resolver: The log resolver of the job, which holds the columns.
        table: The (library, name) of the table written again.
    """
    key = resolver.table_key(table)
    known = resolver.declared_columns().get(key)
    if known and not known[1]:
        resolver.note_columns(table, [])
