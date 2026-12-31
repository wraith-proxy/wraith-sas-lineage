"""Values a program types into a table that no later step changes.

Only typing makes the values, as in `data t; input a $ b; datalines;` or list
input. Anything else is None, so nothing is guessed.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import NamedTuple

from sas_lineage.parser.sql_tokeniser import blank_comments

# the procedures that only read the table `data=` names
_READER = re.compile(
    r"proc\s+(?:freq|means|summary|univariate|corr|print|contents|tabulate"
    r"|report|plot|chart|sgplot|sgscatter|gplot|gchart|transpose|export)\b",
    re.I,
)
_SORT = re.compile(r"proc\s+sort\b", re.I)
# a statement that takes rows from a table and leaves the table as it is
_TAKES = re.compile(
    r"(?:set|merge)\b|(?:create\s+(?:table|view)|select)\b.*\bfrom\b",
    re.I | re.S,
)
# options that leave rows out of every step
ROWS_LEFT_OUT = re.compile(
    r"\boptions\b[^;]*\b(?:obs\s*=\s*(?!max\b)|firstobs\s*=\s*(?!1\b))\w",
    re.I,
)
_NUMBER = re.compile(r"-?(?:\d+(?:\.\d*)?|\.\d+)(?:e-?\d+)?|\.", re.I)
# `%let` and `%put` of plain text: they run no macro and touch no table
_PLAIN_MACRO = re.compile(r"""%(?:let\s+\w+\s*=|put\b)[^%&;'"]*;""", re.I)
_MACRO = re.compile(r"%[A-Za-z_*]")


def only_read(statements: Iterable[str], name: str) -> bool:
    """Whether each statement only reads a WORK table.

    A statement is taken as a reader only when it does not write to the table,
    so none can change its rows or how they are described. Each statement has
    no comment and no semicolon.

    Args:
        statements: Statements to check, each with no comment and no semicolon.
        name: Name of the WORK table, with or without the work. prefix.

    Returns:
        True if no statement that names the table changes it, else False.
    """
    table = rf"(?:work\.)?{re.escape(name)}\b"
    reading = re.compile(rf"\bdata\s*=\s*{table}", re.I)
    making = re.compile(rf"create\s+(?:table|view)\s+{table}", re.I)
    named = re.compile(rf"\b{re.escape(name)}\b", re.I)
    for statement in statements:
        statement = statement.strip()
        out = re.search(r"\bout\s*=", statement, re.I)
        # PROC SORT without OUT= rewrites its input, the last table made
        # where it names none
        sorts = _SORT.match(statement)
        data = re.search(r"\bdata\s*=", statement, re.I)
        if sorts and not out and (reading.search(statement) or not data):
            return False
        if not named.search(statement):
            continue
        if _TAKES.match(statement) and not making.match(statement):
            continue
        rest = reading.sub("", statement, 1)
        if named.search(rest) or not (
            rest != statement and (_READER.match(statement) or sorts and out)
        ):
            return False
    return True


def _no_macro_runs(code: str) -> str | None:
    """Code with macro-free text, or None if macros may act.

    Plain macro code is set aside first. A macro reference that remains, or a
    macro variable a removed %let may have set, means macros may still change a
    table, so None is returned.

    Args:
        code: SAS code to check for macro activity.

    Returns:
        The code without plain macro code, or None if a macro may make or
        change a table.
    """
    left, taken = _PLAIN_MACRO.subn("", code)
    # `&name` may then stand for the text a `%let` gave
    if _MACRO.search(left) or taken and "&" in left:
        return None
    return left


class Typed(NamedTuple):
    """A WORK table's rows and labels as its program types them.

    Rows holds each typed value, with a missing value as None and text cut to 8
    characters, as list input does. Labelled holds the label and attrib
    statements of the step that types them.
    """

    rows: list[dict[str, float | str | None]]
    """A missing value is None; text is cut to 8 characters, as list input
    does."""
    labelled: str
    """The `label` and `attrib` statements of the step that types them."""


def typed_table(program: str, name: str) -> Typed | None:
    """A WORK table's rows as its program leaves them.

    Returns None when the table's values are not certain from the code: macros
    may act, rows may be left out, a later step may change the table, or the
    data lines do not type cleanly.

    Args:
        program: SAS program text that may define the table.
        name: Name of the WORK table, with or without the work. prefix.

    Returns:
        The rows and labels of the table, or None if they are not certain.
    """
    code = _no_macro_runs(blank_comments(program, statement_start=True))
    if code is None or ROWS_LEFT_OUT.search(code):
        return None
    table = rf"(?:work\.)?{re.escape(name)}\b"
    labels = r"((?:\s*(?:label|attrib)\b[^;]*;)*)"
    steps = list(
        re.finditer(
            rf"\bdata\s+{table}\s*;{labels}\s*input\s+([^;]*);{labels}"
            r"\s*(?:datalines|cards|lines)\s*;([^;]*);",
            code,
            re.I,
        )
    )
    if not steps or not only_read(code[steps[-1].end() :].split(";"), name):
        return None
    before, names, after, lines = steps[-1].groups()
    held = "@@" in names
    words = names.replace("@@", " ").replace("$", " $ ").upper().split()
    columns = [w for w in words if w != "$"]
    text = {words[i - 1] for i, w in enumerate(words) if w == "$" and i}
    if (
        not columns
        or words[0] == "$"
        or not all(re.fullmatch(r"[A-Z_]\w*", c) for c in columns)
        # these may widen a text variable
        or text
        and re.search(r"\b(?:length|informat)\b", before + after, re.I)
    ):
        return None
    records = [line.split() for line in lines.splitlines() if line.strip()]
    if held:
        values = [v for record in records for v in record]
        if len(values) % len(columns):
            return None
        records = [
            values[i : i + len(columns)]
            for i in range(0, len(values), len(columns))
        ]
    if not all(
        len(record) == len(columns)
        and all(
            c in text or _NUMBER.fullmatch(v) for c, v in zip(columns, record)
        )
        for record in records
    ):
        return None
    rows = [
        {
            c: None if v == "." else v[:8] if c in text else float(v)
            for c, v in zip(columns, record)
        }
        for record in records
    ]
    return Typed(rows, before + after)
