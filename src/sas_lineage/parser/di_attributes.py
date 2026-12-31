"""The stored attributes a DI step's generated code states per table.

A statement's facts go to the table its step or query makes. Column
macros and the code are one source (`Source.DI_MACRO`); where the two
differ the code is taken, since it is what writes the table. What a
person wrote between DI's markers is not read here, and in such a step
the macros stand below it (`Source.DI_DESCRIBES`).
"""

from __future__ import annotations

import re

from sas_lineage.parser.constraints import ConstraintReader
from sas_lineage.parser.sql_tokeniser import (
    blank_comments,
    scan_tokens,
    statement_spans,
)
from sas_lineage.parser.stored_attributes import (
    Stored,
    clears_formats,
    created,
    read_stored,
)
from sas_lineage.parser.table_identity import TableMint

_STATEMENTS = frozenset(("length", "format", "label", "attrib"))
_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
_PARENTHESISED = re.compile(r"\([^()]*\)")


def constraints_in_code(
    code: str,
    aliases: dict[str, str],
    mint: TableMint,
    reader: ConstraintReader,
) -> None:
    """Give the constraint reader each statement of a DI step's code.

    What a person wrote between DI's markers is included, so the reader
    sees every statement that a program runs.

    Args:
        code: The code of the step.
        aliases: Maps the upper case name of a macro variable, such as
            `_OUTPUT`, to the id of the table it names.
        mint: Gives the id of a table from its libref and name.
        reader: Takes each statement.
    """

    def table(ref: str) -> str | None:
        """Find the id of a table as the code writes it.

        Args:
            ref: A macro variable such as `&_OUTPUT.`, or a libref and name.

        Returns:
            The table id, or None where a macro variable names no table.
        """
        if ref.startswith("&"):
            return aliases.get(ref[1:].rstrip(".").upper())
        libref, _, name = ref.rpartition(".")
        return mint.id_of(libref or "WORK", name)

    code = blank_comments(
        code, statement_start=True, macro_call_ends_statement=True
    )
    for start, end in statement_spans(code):
        reader.read(code[start:end], table)


def stated_in_code(
    code: str, aliases: dict[str, str], mint: TableMint
) -> list[tuple[str, str, Stored]]:
    """Find the stored attributes that a DI step's code states per column.

    Args:
        code: The code of the step.
        aliases: Maps the upper case name of a macro variable, such as
            `_OUTPUT`, to the id of the table it names.
        mint: Gives the table of a libref and name.

    Returns:
        (table id, column name, what is stated) for each statement, in the
        order of the code.
    """
    code = blank_comments(
        code, statement_start=True, macro_call_ends_statement=True
    )
    found: list[tuple[str, str, Stored]] = []
    made: list[str] = []  # by the open DATA step
    in_sql = False

    def table(ref: str) -> str | None:
        """Find the id of a table as the code writes it.

        Args:
            ref: A macro variable such as `&_OUTPUT.`, or a libref and name.

        Returns:
            The table id, or None where a macro variable names no table.
        """
        if ref.startswith("&"):
            return aliases.get(ref[1:].rstrip(".").upper())
        libref, _, name = ref.rpartition(".")
        return mint.table(libref or "WORK", name).id

    def say(table_id: str | None, text: str) -> None:
        """Add what a statement states of the columns of a table.

        Args:
            table_id: Id of the table; nothing is added where it is None.
            text: The statement's text.
        """
        if table_id:
            found.extend(
                (table_id, name, said)
                for name, said in read_stored(text).items()
            )

    for start, end in statement_spans(code):
        statement = code[start:end]
        tokens = scan_tokens(statement)
        words = [t.value for t in tokens if t.kind == "ident"]
        if not words:
            continue
        first = words[0]
        if first in ("proc", "data", "run", "quit"):
            made, in_sql = [], words[:2] == ["proc", "sql"]
            if first == "data":
                names = _QUOTED.sub(" ", statement)
                while names != (names := _PARENTHESISED.sub(" ", names)):
                    pass
                made = [
                    table_id
                    for ref in names.split("/")[0].rstrip("; \r\n").split()[1:]
                    if ref.lower() != "_null_" and (table_id := table(ref))
                ]
        elif first == "format" and clears_formats(statement):
            named = dict.fromkeys((t, n) for t, n, _ in found if t in made)
            found += [(t, n, Stored(format="")) for t, n in named]
        elif first in _STATEMENTS:
            for table_id in made:
                say(table_id, statement)
        elif in_sql and words[:2] in (["create", "table"], ["create", "view"]):
            made_by = re.match(r"\s*create\s+\w+\s+([\w&.]+)", statement, re.I)
            if not made_by:
                continue
            target = table(made_by.group(1))
            for part in created(statement):
                say(target, part)
    return found
