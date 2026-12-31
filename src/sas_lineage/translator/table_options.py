"""Data set options after a PROC SQL table, for lineage.

Example: `from t(keep=a where=(b))`.

`to_sql` cannot read them, so each table that has them is taken out of the
SAS text first and put back into the SQL as what a DATA step would read.
"""

from __future__ import annotations

import re

from sas_lineage.translator import dataset_options
from sas_lineage.translator.refused import Refused

# say which rows are read, never where a value comes from
_ROWS = frozenset({"where", "obs", "firstobs"})
# say which columns the query sees, and what it calls them
_COLUMNS = frozenset({"keep", "drop", "rename"})
_HIDDEN = re.compile(r"""'[^']*'|"[^"]*"|/\*.*?\*/""", re.DOTALL)
_TABLE = re.compile(
    r"\b(?:from|join)\s+((?:[A-Za-z_]\w*\.)?[A-Za-z_]\w*)\s*\(", re.I
)
_ALIAS = re.compile(
    r"\s*(?:as\s+[A-Za-z_]|(?!(?:where|group|order|having|on|left|right|full"
    r"|inner|cross|natural|outer|join|union|except|intersect)\b)[A-Za-z_])",
    re.I,
)


def lift(text: str) -> tuple[str, dict[str, str]]:
    """Swaps tables with read options for stand-in names.

    Tables whose options are not read stay as they were, to be refused.

    Args:
        text: The SQL text to rewrite.

    Returns:
        The text with each readable table replaced by a stand-in name, and a
        map from each stand-in name to the SQL it stands for.
    """
    bare = _HIDDEN.sub(lambda m: "_" * len(m.group()), text)
    out, done, relations = "", 0, {}
    for found in _TABLE.finditer(bare):
        if found.start() < done:
            continue
        end = closing(bare, found.end() - 1)
        if end is None:
            continue
        table = found[1]
        relation = _relation(table, text[found.end() : end])
        if relation is None:
            continue
        stand = f"zzoptions{len(relations)}"
        relations[stand] = relation
        alias = "" if _ALIAS.match(bare, end + 1) else table.split(".")[-1]
        out += text[done : found.start(1)] + stand
        out += f" as {alias}" if alias else ""
        done = end + 1
    return out + text[done:], relations


def put(sql: str, relations: dict[str, str]) -> str:
    """Puts back the SQL each stand-in name stands for.

    Args:
        sql: The SQL text holding stand-in names.
        relations: Map from each stand-in name to the SQL it stands for.

    Returns:
        The SQL with each stand-in name replaced by the SQL it stands for.
    """
    for stand, relation in relations.items():
        sql = re.sub(rf"\b{stand}\b", lambda m: relation, sql)
    return sql


def closing(bare: str, opened: int) -> int | None:
    """Finds the index of the parenthesis closing one.

    Args:
        bare: The SQL text with hidden spans already blanked out.
        opened: Index in bare of the opening parenthesis.

    Returns:
        Index of the matching closing parenthesis, or None if it never closes.
    """
    depth = 0
    for at in range(opened, len(bare)):
        depth += {"(": 1, ")": -1}.get(bare[at], 0)
        if not depth:
            return at
    return None


def column_options(table: str, options: str) -> dataset_options.DataSet | None:
    """Data set for a table's options that change its columns.

    Args:
        table: Name of the table the options apply to.
        options: Text of the data set options inside the parentheses.

    Returns:
        The data set for table with only the options that change its columns,
        or None when no option changes them.

    Raises:
        Refused: Raised when the options cannot be split or an option is not
            read.
    """
    if not dataset_options.split_options(options):
        raise Refused(f"the data set options of {table} are not read")
    items = dataset_options.telling_options(options)
    for name, value in items:
        if name.lower() not in _ROWS | _COLUMNS or not value:
            raise Refused(f"the data set option {name}= is not read")
    kept = " ".join(
        f"{name}={value}" for name, value in items if name.lower() in _COLUMNS
    )
    return dataset_options.parse(f"{table}({kept})") if kept else None


def _relation(table: str, options: str) -> str | None:
    """SQL that reads a table in place of its options.

    Args:
        table: Name of the table being read.
        options: Text of the data set options after the table name.

    Returns:
        SQL that reads the table in its place, or None if its options are
        refused.
    """
    try:
        data_set = column_options(table, options)
        if data_set is None:
            return table
        read = data_set.relation()
    except Refused:
        return None
    read.set("alias", None)
    return read.sql()
