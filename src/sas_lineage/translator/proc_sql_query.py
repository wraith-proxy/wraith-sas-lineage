"""What only PROC SQL does to a `select`: `calculated`, and remerging.

Rules that hold for any SAS expression are in `sas_rows`.
"""

from __future__ import annotations

from collections.abc import Iterator

from sqlglot import exp

from sas_lineage.translator.refused import Refused, only_columns
from sas_lineage.translator.sas_rows import note
from sas_lineage.translator.sas_sql_text import CALCULATED

DEPTH = 20
NO_SUMMARY = "SAS: a group by with no summary only sorts the rows"


def settle(tree: exp.Select) -> exp.Select:
    """Rewrites a select as SAS evaluates it, or refuses it.

    Applies the calculated names, the ungrouping of a group by without summary,
    and the remerge written as windows. Where only the columns are asked, which
    rows come out does not matter, so the row-changing steps are skipped.

    Args:
        tree: The query tree to rewrite.

    Returns:
        The rewritten tree.

    Raises:
        Refused: What it cannot place with certainty.
    """
    for select in list(tree.find_all(exp.Select)):
        _calculated(select)
    if only_columns():
        return tree
    for select in list(tree.find_all(exp.Select)):
        _ungroup(select, sorted_too=select is tree)
    for select in list(tree.find_all(exp.Select)):
        _remerge(select)
    return tree


def _calculated(select: exp.Select) -> None:
    """Puts the expression behind each calculated name in place.

    Each expression is bracketed where it is put, so that `calculated a * 2`
    keeps its meaning.

    Args:
        select: The select whose `calculated` names are replaced.

    Raises:
        Refused: A name the select does not give, or names that refer to each
            other without end.
    """
    marked = [
        c
        for c in select.find_all(exp.Column)
        if c.name.startswith(CALCULATED)
        and c.find_ancestor(exp.Select) is select
    ]
    if not marked:
        return
    named = {
        item.alias.lower(): item.this
        for item in select.expressions
        if isinstance(item, exp.Alias)
    }
    for _ in range(DEPTH):
        marked = [
            c
            for c in select.find_all(exp.Column)
            if c.name.startswith(CALCULATED)
            and c.find_ancestor(exp.Select) is select
        ]
        if not marked:
            return
        for column in marked:
            name = column.name.removeprefix(CALCULATED)
            if name.lower() not in named:
                raise Refused(
                    f"`calculated {name}` names no column of the select"
                )
            column.replace(_as_operand(named[name.lower()]))
    raise Refused("`calculated` names itself")


def _as_operand(value: exp.Expression) -> exp.Expression:
    """Copies a value so it can stand in for a name.

    The copy is bracketed unless it is already a single operand, so that the
    meaning of the surrounding expression holds.

    Args:
        value: The expression that will replace a name.

    Returns:
        A copy of the value, bracketed unless it is a single operand.
    """
    value = value.copy()
    if isinstance(value, (exp.Column, exp.Literal, exp.Func, exp.Paren)):
        return value
    return exp.Paren(this=value)


def _name_aliases(select: exp.Select, having: exp.Having) -> None:
    """Replaces having aliases with their expressions.

    BigQuery refuses an alias in a where, so a having that becomes one uses the
    alias's expression, as calculated does. In a where or an on, SAS refuses an
    alias, so there the name stays.

    Args:
        select: The select that owns the aliases.
        having: The having whose alias names are replaced.

    Raises:
        Refused: An alias is also a column its own expression reads, unless
            that expression is a bare column, because SAS's choice is not
            certain.
    """
    named = {
        item.alias.lower(): item.this
        for item in select.expressions
        if isinstance(item, exp.Alias)
    }
    for column in list(having.find_all(exp.Column)):
        name = column.name.lower()
        if (
            column.table
            or name not in named
            or column.find_ancestor(exp.Select) is not select
        ):
            continue
        value = named[name]
        reads = {c.name.lower() for c in value.find_all(exp.Column)}
        if name in reads:
            if isinstance(value, exp.Column):
                continue
            raise Refused(
                f"`{column.name}` in a having is an alias and also a column "
                "its own expression reads; SAS's choice is not certain"
            )
        column.replace(_as_operand(value))


def _has_summary(select: exp.Select) -> bool:
    """Tells whether a select has a summary function of its own.

    A summary in a subquery belongs to that subquery, and sum(a, b) is already
    a row function, so neither counts.

    Args:
        select: The select to check.

    Returns:
        True where the select or its having has a summary function of its own.
    """
    clauses = [*select.expressions, select.args.get("having")]
    return any(
        agg.find_ancestor(exp.Select) is select
        and not agg.find_ancestor(exp.Window)
        for clause in clauses
        if clause is not None
        for agg in clause.find_all(exp.AggFunc)
    )


def _ungroup(select: exp.Select, *, sorted_too: bool) -> None:
    """Turns a group by without summary into a sort and where.

    With no summary in the select or its having, SAS keeps every row, sorts
    them by the group by, and filters with the having, as its log says. The
    sort is written only for the query itself, not over an order by the user
    wrote.

    Args:
        select: The select to rewrite in place.
        sorted_too: Whether to write the sort; only the top query takes it.

    Raises:
        Refused: A summary only in the order by, which hides whether SAS
            groups.
    """
    group, having = select.args.get("group"), select.args.get("having")
    if _has_summary(select):
        return
    order = select.args.get("order")
    if order is not None and any(
        agg.find_ancestor(exp.Select) is select
        for agg in order.find_all(exp.AggFunc)
    ):
        raise Refused(
            "a summary only in the order by: the code does not show whether "
            "SAS groups"
        )
    if group is None and having is None:
        return
    if having is not None:
        where = select.args.get("where")
        _name_aliases(select, having)
        condition = having.this
        if where is not None:
            condition = exp.And(
                this=_bracketed(where.this), expression=_bracketed(condition)
            )
        select.set("where", exp.Where(this=condition))
        select.set("having", None)
    if group is not None:
        if sorted_too and not select.args.get("order"):
            select.set(
                "order",
                exp.Order(
                    expressions=[
                        exp.Ordered(this=key.copy())
                        for key in group.expressions
                    ]
                ),
            )
        select.set("group", None)
        note(select, NO_SUMMARY)


def _bracketed(condition: exp.Expression) -> exp.Expression:
    """Brackets an OR condition before it is joined with AND.

    Args:
        condition: The condition to join with AND.

    Returns:
        The condition, in brackets when it is an OR.
    """
    return (
        exp.Paren(this=condition) if type(condition) is exp.Or else condition
    )


def _aggregates(select: exp.Select) -> list[exp.Expression]:
    """Lists the summary functions a select itself computes.

    Args:
        select: The select whose summary functions are listed.

    Returns:
        The summary functions in the select's own items, outside any window.
    """
    return [
        agg
        for item in select.expressions
        for agg in item.find_all(exp.AggFunc)
        if agg.find_ancestor(exp.Select) is select
        and not agg.find_ancestor(exp.Window)
    ]


def _outside_aggregates(
    item: exp.Expression, select: exp.Select
) -> Iterator[exp.Column]:
    """Yields the columns of a select outside any summary.

    Args:
        item: The expression to search.
        select: The select whose columns count.

    Yields:
        Each column of the select inside the item that is not within a summary
        function.
    """
    for column in item.find_all(exp.Column):
        if column.find_ancestor(exp.Select) is not select:
            continue
        if column.find_ancestor(exp.AggFunc) is not None:
            continue
        yield column


def _group_keys(select: exp.Select) -> list[exp.Expression]:
    """Gives each group by key as the expression it names.

    A position counts the select item at that place, and an alias is replaced
    by the expression behind it, so the keys can be compared with the summary
    items.

    Args:
        select: The select whose group by keys are resolved.

    Returns:
        The keys, with positions and aliases replaced by their expressions.
    """
    group = select.args.get("group")
    if not group:
        return []
    keys = []
    for key in group.expressions:
        if isinstance(key, exp.Literal) and not key.is_string:
            position = int(key.name) - 1
            if 0 <= position < len(select.expressions):
                item = select.expressions[position]
                key = item.this if isinstance(item, exp.Alias) else item
        keys.append(key.unnest())
    aliases = {
        item.alias.lower(): item.this
        for item in select.expressions
        if isinstance(item, exp.Alias)
    }
    return [
        aliases[k.name.lower()].unnest()
        if isinstance(k, exp.Column)
        and not k.table
        and k.name.lower() in aliases
        else k
        for k in keys
    ]


def _remerge(select: exp.Select) -> None:
    """Turns a loose column beside a summary into windows.

    SAS gives every row of the table with the summary merged back on. The
    aggregates are written as windows over the group, with no group by. The
    column and the aggregate may be in the select or in the having.

    Args:
        select: The select to rewrite in place.

    Raises:
        Refused: A remerged summary with a having or with distinct, which is
            not written.
    """
    having = select.args.get("having")
    aggregates = _aggregates(select)
    if not _has_summary(select):
        return
    keys = _group_keys(select)
    key_names = {k.name.lower() for k in keys if isinstance(k, exp.Column)}
    aliases = {
        item.alias.lower()
        for item in select.expressions
        if isinstance(item, exp.Alias)
    }
    loose = False
    for item in select.expressions:
        body = (item.this if isinstance(item, exp.Alias) else item).unnest()
        if any(body == key for key in keys):
            continue
        for column in _outside_aggregates(body, select):
            if column.name.lower() not in key_names:
                loose = True
    if having is not None:
        for column in _outside_aggregates(having, select):
            name = column.name.lower()
            if name not in key_names and name not in aliases:
                loose = True
    if not loose:
        return
    if select.args.get("having"):
        raise Refused("a remerged summary with `having`")
    if select.args.get("distinct"):
        raise Refused("a remerged summary with `distinct`")
    for agg in aggregates:
        window = exp.Window(
            this=agg.copy(),
            partition_by=[k.copy() for k in keys] or None,
        )
        agg.replace(window)
    select.set("group", None)
    note(
        select, "SAS: a column beside a summary gets the summary on every row"
    )
