"""Which columns a `SELECT` needs of each table, and which are text.

Staging lists exactly these.
"""

from __future__ import annotations

from sqlglot import exp

TEXT_FUNCTIONS = (exp.Upper, exp.Lower, exp.Trim, exp.Substring, exp.DPipe)
COMPARISONS = (exp.EQ, exp.NEQ, exp.Like, exp.ILike)


def source_tables(tree: exp.Select) -> list[exp.Table]:
    """Lists the stored tables a query reads, skipping CTE names.

    A CTE name used as a bare table reference is a read of that CTE, not of a
    stored table, so it is dropped.

    Args:
        tree: Parsed query whose table reads are wanted.

    Returns:
        Table nodes for each read in the query that is not a bare CTE
        reference.
    """
    ctes = {cte.alias_or_name for cte in tree.find_all(exp.CTE)}
    return [
        table
        for table in tree.find_all(exp.Table)
        if not (table.name in ctes and not table.db)
    ]


def needed(tree: exp.Select, table: exp.Table, count: int) -> tuple:
    """Columns a query reads from one table, and which are text.

    The column list is None when every column is needed or the code does not
    show which ones are.

    Args:
        tree: Parsed query that reads the table.
        table: Table whose columns are wanted, matched by alias or name.
        count: Number of tables the query reads, used to judge unqualified
            columns.

    Returns:
        A tuple of the column names read, or None for all, and a frozenset of
        the names proven to hold text.
    """
    names = {table.alias_or_name.lower(), table.name.lower()}
    computed = {
        alias.alias.lower()
        for alias in tree.find_all(exp.Alias)
        if not isinstance(alias.this, exp.Column)
    }
    columns: dict[str, None] = {}
    text: set[str] = set()
    for star in tree.find_all(exp.Star):
        if isinstance(star.parent, exp.Select):
            return None, frozenset()
        if isinstance(star.parent, exp.Column) and (
            star.parent.table.lower() in names
        ):
            return None, frozenset()
    for column in tree.find_all(exp.Column):
        if isinstance(column.this, exp.Star):
            continue
        qualifier = column.table.lower()
        if qualifier and qualifier not in names:
            continue
        if not qualifier:
            if count != 1:
                return None, frozenset()
            if column.name.lower() in computed and column.find_ancestor(
                exp.Group, exp.Order, exp.Having
            ):
                continue
        name = column.name.lower()
        columns.setdefault(name)
        if proves_text(column):
            text.add(name)
    return tuple(columns), frozenset(text)


def proves_text(column: exp.Column) -> bool:
    """Tells whether a column is proven to hold text.

    The column is text when the query compares it to a string literal, tests it
    against string literals, or passes it to a text function.

    Args:
        column: Column reference to check, with its surrounding expression as
            parent.

    Returns:
        True when the surrounding expression shows the column holds text,
        otherwise False.
    """
    parent = column.parent
    if isinstance(parent, COMPARISONS):
        other = parent.right if parent.left is column else parent.left
        return isinstance(other, exp.Literal) and other.is_string
    if isinstance(parent, exp.In):
        return bool(parent.expressions) and all(
            isinstance(e, exp.Literal) and e.is_string
            for e in parent.expressions
        )
    if isinstance(parent, exp.Coalesce):
        return any(
            isinstance(e, exp.Literal) and e.is_string
            for e in (parent.this, *parent.expressions)
        )
    return isinstance(parent, TEXT_FUNCTIONS)
