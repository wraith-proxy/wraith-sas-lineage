"""Flag the doubtful macro values of a DI step.

A Gap stands beside each column hop that one leads to, by the rule of
`doubted_statements.py`.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from typing import TYPE_CHECKING

from sas_lineage.flag_refs import column_ref
from sas_lineage.models import Flag, FlagReason
from sas_lineage.parser.doubted_statements import doubts_of
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.secrets import cut
from sas_lineage.translator.macros import ONE_REF
from sas_lineage.translator.steps import Statement

if TYPE_CHECKING:
    from sas_lineage.models import Column, Table

_STATEMENT = re.compile(r"""(?:"[^"\n]*"|'[^'\n]*'|[^;'"]|['"])+""", re.DOTALL)
_WRITES = re.compile(
    r"\s*(?:create\s+(?:table|view)|insert\s+into|update)\s+([\w.&]+)", re.I
)


def _carried(
    block: str,
    resolver: LogResolver,
    found: ExtractResult,
    tables: Mapping[str, Table],
    columns: Mapping[str, Column],
) -> Iterator[Flag]:
    """Yield a Flag on each column that a doubtful value reaches.

    A statement that names the table it writes reaches only that table's
    columns. Any other statement reaches every target column of the block.

    Args:
        block: The code of the block.
        resolver: Resolves the macro values and table names of the block.
        found: What the extractor found in the block.
        tables: Table id to its table.
        columns: Column id to its column.

    Yields:
        A Flag for each doubtful value that reaches a column.
    """
    statements = []
    in_step = False
    # the statement each doubt is in: its `&` is what makes a Gap
    source: dict[str, str] = {}
    for index, statement in enumerate(_STATEMENT.finditer(block)):
        text = statement.group()
        word = blank_comments(text, statement_start=True).split(None, 1)
        word = word[0].rstrip(";").lower() if word else ""
        # macro statements and global ones are no part of a step
        # a DI block may start inside a PROC SQL, without its first line
        in_step = in_step or word in ("data", "proc", "create", "insert")
        ours = in_step and not word.startswith("%")
        in_step = in_step and word not in ("run", "quit")
        doubted = ()
        if ours and "&" in text:
            resolver.place(block[: statement.start()])
            # where each is filled in, to tell one SELECT item from another
            doubted = tuple(
                (found.start(), why)
                for found in ONE_REF.finditer(text)
                for why in resolver.doubted(found.group())
            )
            source.update((why, text) for _, why in doubted)
        if ours:
            statements.append(
                Statement("", index, 0, 0, text, doubted=doubted)
            )
    if not any(s.doubted for s in statements):
        return
    targets: dict[str, dict[str, str]] = {}
    for hop in found.lineage:
        column = columns[hop.mart_column_id]
        table = tables[column.table_id].name.upper()
        targets.setdefault(table, {})[hop.mart_column_id] = column.name.lower()
    for written, part in _parts(statements, resolver):
        named = targets.get(written)
        ours = [named] if named else targets.values()
        reached = {c: name for group in ours for c, name in group.items()}
        doubts = doubts_of(part, set(reached.values()))
        for column, name in reached.items():
            for why in dict.fromkeys(
                doubts.everywhere + doubts.columns.get(name, [])
            ):
                yield Flag(
                    ref_id=column_ref(column),
                    reason=FlagReason.MACRO_UNRESOLVED,
                    context=why,
                    snippet=cut(source[why], 200),
                )


def _parts(
    statements: list[Statement], resolver: LogResolver
) -> Iterator[tuple[str, tuple[Statement, ...]]]:
    """Group the statements of a block by the table each one writes.

    Each query is yielded with the name of the table it writes, then the
    others together with no name: a PROC SQL may hold several queries.

    Args:
        statements: The statements of the block.
        resolver: Resolves the names of the tables that are written.

    Yields:
        The upper case name of a written table, or an empty string, with the
        statements for it.
    """
    others = []
    for statement in statements:
        written = _WRITES.match(
            blank_comments(statement.text, statement_start=True)
        )
        if written:
            name = resolver.resolve(written.group(1))[0].upper().rstrip(".")
            yield name.rpartition(".")[2], (statement,)
        else:
            others.append(statement)
    yield "", tuple(others)


def flag_doubted_names(
    block: str,
    resolver: LogResolver,
    found: ExtractResult,
    tables: Mapping[str, Table],
    columns: Mapping[str, Column],
) -> None:
    """Add a Flag to found on each column that a doubtful name leads to.

    A flag that found already holds is not added again.

    Args:
        block: The code of the block.
        resolver: Resolves the macro values and table names of the block.
        found: What the extractor found in the block; changed in place.
        tables: Table id to its table.
        columns: Column id to its column.
    """
    if "&" not in block:
        return
    raised = {(f.ref_id, f.context) for f in found.flags}
    for flag in _carried(block, resolver, found, tables, columns):
        if (flag.ref_id, flag.context) not in raised:
            raised.add((flag.ref_id, flag.context))
            found.flags.append(flag)
