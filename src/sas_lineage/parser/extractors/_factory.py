"""
Shared Column factory and macro flagging for extractors.

Tables are minted by `resolver.mint` (see `parser.table_identity`).
"""

from __future__ import annotations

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


def flag_macro(
    text: str,
    resolver: LogResolver,
    ref_id: str,
    flags: list[Flag],
) -> None:
    """Flag an unresolved macro, distinguishing DI autogen column names.

    Resolves first (log, then code %LET fallback); a name resolved there
    raises no flag. DI autogen column macros (&input_N_col_name) get the
    DYNAMIC_COLUMN_NAME reason; anything else MACRO_UNRESOLVED.
    """
    _, ok = resolver.resolve(text)
    if ok:
        return
    if patterns.DI_AUTOGEN_COL.search(text):
        reason = FlagReason.DYNAMIC_COLUMN_NAME
        context = "DI autogen column macro unresolved"
    else:
        reason = FlagReason.MACRO_UNRESOLVED
        context = "unresolved macro in expression"
    flags.append(
        Flag(
            ref_id=ref_id,
            reason=reason,
            context=context,
            snippet=text[:200],
        )
    )


def new_column(table_id: str, name: str) -> Column:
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
    """A result whose hops all take the whole block as their Statement."""
    span = Span(
        len(code_block) - len(code_block.lstrip()),
        len(code_block.rstrip()),
    )
    drafts = [StatementDraft(span, lineage)] if lineage else []
    return ExtractResult(
        tables, columns, lineage, flags, drafts, outputs or []
    )
