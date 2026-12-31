"""A kept value that only the last row of a group, or of the table, shows.

`total = total + x`, `if x > top then top = x` (or `<`), `top = max(top, x)`
(or `min`) and, with `end=`, a sum statement become one aggregate over the
whole group. That is right on
the last row only, so every row the step writes has to be that one. It does
not depend on how rows that tie are ordered.

Nor does a sum statement, where every row written is the last of a by group.

Anything else is left to the caller, which refuses it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlglot import exp

from sas_lineage.translator import data_step_order, value_chain
from sas_lineage.translator import data_step_parse as p
from sas_lineage.translator.refused import Refused

if TYPE_CHECKING:
    from sas_lineage.translator import data_step_sql

# the SAS function -> whether it picks the lowest
_PICKS = {"sas_rowmax": False, "sas_rowmin": True}


class Totals:
    """Tracks the totals and held values of one DATA step.

    Records which helper columns restart at which BY variable, and whether the
    step's output depends on which row is last.
    """

    def __init__(self) -> None:
        """Starts with no end=, gate or claim recorded."""
        self.end: str | None = None
        # helper column -> the by variable its group starts again at
        self.columns: dict[str, str | None] = {}
        self.variables: set[str] = set()
        # the claim that no two rows tie, and whether there is no order
        self.claim: tuple | None = None
        self.unordered = False
        # whether all that is written is the same whichever row is last
        self.settled = True
        self.gate = ""
        self.keys: list[str] = []

    def holds(self, key: str) -> bool:
        """Whether key is a variable this step totals or holds.

        Args:
            key: the lowercased variable name

        Returns:
            True when key is totalled or held by this step.
        """
        return key in self.variables

    def check(self, snapshots: list, by: list[str]) -> None:
        """Every row written is the last one of what was totalled.

        Chooses the gate that each output must filter on, and refuses when an
        output does not carry it.

        Args:
            snapshots: the outputs written from the step, each with its filters
            by: the BY variables of the step, in order

        Raises:
            Refused: when a total or held value is written off the last row of
                its group, or end= is used for anything but a total on the last
                row
        """
        if not (self.columns or self.end):
            self._gate_on_a_last_row(snapshots, by)
            return
        groups = set(self.columns.values())
        group = next(iter(groups), None)
        if self.end:
            self.gate = "sas_last_row"
            fits = groups == {None}
            reason = (
                "the set option end=, other than to write out a total on "
                "the last row"
            )
        else:
            self.gate = f"sas_last_{group}"
            self.keys = by[: by.index(group) + 1]
            fits = len(groups) == 1
            reason = (
                "a total or a held value is written on other than the last "
                "row of its group"
            )
        chosen = _flag_is_set(self.gate)
        if not fits or any(chosen not in s.filters for s in snapshots):
            raise Refused(reason)

    def _gate_on_a_last_row(self, snapshots: list, by: list[str]) -> None:
        """With nothing held, notes the last. flag choosing every row.

        Args:
            snapshots: the outputs written from the step, each with its filters
            by: the BY variables of the step, in order
        """
        for key in by:
            chosen = _flag_is_set(f"sas_last_{key}")
            if snapshots and all(chosen in s.filters for s in snapshots):
                self.gate = f"sas_last_{key}"
                self.keys = by[: by.index(key) + 1]
                return

    def look_at(self, query: exp.Select) -> None:
        """Marks the step unsettled if an output reads other columns.

        The query is one output: its rows are chosen by WHERE and its columns
        are listed. Running-order columns are allowed.

        Args:
            query: one SELECT written for an output
        """
        allowed = {*self.columns, *self.keys, self.gate}
        where = query.args.get("where")
        for part in [*query.expressions, *([where] if where else [])]:
            # a running total takes in every row that ties with this one
            if isinstance(part, exp.Star) or any(
                c.name.lower() not in allowed
                and not c.name.startswith(data_step_order.RUNNING)
                for c in part.find_all(exp.Column)
            ):
                self.settled = False

    def drop_unneeded_test(self, unique: list) -> None:
        """Drops the no-ties claim when the gate settles the output.

        If the output is not settled by a gate, and the row order is not
        settled, the step cannot be translated.

        Args:
            unique: the claims still to be proven, changed in place

        Raises:
            Refused: when the row order is not settled and more than a total is
                written from the last row
        """
        if not (self.gate and self.settled):
            if self.unordered:
                raise Refused(
                    "the order of the rows is not settled: with end=, more "
                    "than a total is written from the last row"
                )
        elif self.claim in unique:
            unique.remove(self.claim)


def _flag_is_set(column: str) -> exp.Expression:
    """The test that a last. or end= flag is set, as SQL.

    It is what Run.condition makes of `if last.k` or `if <end variable>`.

    Args:
        column: the name of the flag column

    Returns:
        a NEQ of COALESCE(column, 0) and 0, true when the flag is set.
    """
    value = exp.Coalesce(
        this=exp.column(column), expressions=[exp.Literal.number(0)]
    )
    return exp.NEQ(this=value, expression=exp.Literal.number(0))


def last_row(run: data_step_sql.Run, name: str) -> None:
    """Sets end=name to 1 on the last row, outside the output.

    The variable is not a column of the output.

    Args:
        run: the step being translated
        name: the end= variable name
    """
    key = run.temporary(name, "num")
    run.totals.end = name
    column = run.ordered_rows().last_row(name)
    run.helper(column)
    run.values[key] = column


def added(run: data_step_sql.Run, item: p.Assign) -> bool:
    """Turns `total = total + x` into a running sum.

    The total is missing from the first missing x on, as SAS does.

    Args:
        run: the step being translated
        item: the sum assignment statement

    Returns:
        True when the statement was taken as a sum, else False.
    """
    key = item.name.lower()
    if not _may_hold(run, key) or not isinstance(item.value, exp.Add):
        return False
    sides = item.value.this, item.value.expression
    others = [s for s in sides if not _is_variable(s, key)]
    if len(others) != 1:
        return False
    group, start = run.resets.get(key, (None, run.kept[key]))
    if (group is None and not run.totals.end) or not _is_number(start):
        return False
    value = _value(run, others[0])
    column = run.ordered_rows().group_sum(
        value, start.copy(), group, key, skips=False
    )
    _keep(run, item.name, group, column)
    return True


def held(run: data_step_sql.Run, item: p.If) -> bool:
    """Turns a held max or min test into a group extreme.

    Handles `if x > top then top = x`, or `<`, where `top` starts from the `x`
    of the group's first row.

    Args:
        run: the step being translated
        item: the IF statement

    Returns:
        True when the statement was taken as a group extreme, else False.
    """
    if item.other or len(item.then) != 1:
        return False
    then = item.then[0]
    cond = item.cond.unnest()
    if not isinstance(then, p.Assign) or not isinstance(
        cond, (exp.GT, exp.LT)
    ):
        return False
    key = then.name.lower()
    if not _may_hold(run, key) or key not in run.resets:
        return False
    left, right = cond.this, cond.expression
    if _is_variable(right, key) and left == then.value:
        lowest = isinstance(cond, exp.LT)
    elif _is_variable(left, key) and right == then.value:
        lowest = isinstance(cond, exp.GT)
    else:
        return False
    group, start = run.resets[key]
    value = _value(run, then.value)
    if start != value:
        return False
    column = run.ordered_rows().group_extreme(value, group, key, lowest)
    _keep(run, then.name, group, column)
    return True


def picked(run: data_step_sql.Run, item: p.Assign) -> bool:
    """Turns top = max(top, x), or min, into a running extreme.

    Both max and min skip a missing value.

    Args:
        run: the step being translated
        item: the assignment statement

    Returns:
        True when the statement was taken as an extreme, else False.
    """
    key = item.name.lower()
    call = item.value
    if not _may_hold(run, key) or not isinstance(call, exp.Anonymous):
        return False
    function = call.this.lower()
    others = [a for a in call.expressions if not _is_variable(a, key)]
    if function not in _PICKS or len(call.expressions) != 2:
        return False
    if len(others) != 1:
        return False
    group, start = run.resets.get(key, (None, run.kept[key]))
    if group is None and not run.totals.end:
        return False
    value = _value(run, others[0])
    if start == value or _is_missing(start):
        start = None
    elif not _is_number(start):
        return False
    column = run.ordered_rows().group_extreme(
        value, group, key, _PICKS[function], skips=True, start=start
    )
    _keep(run, item.name, group, column)
    return True


def summed(
    run: data_step_sql.Run,
    name: str,
    value: exp.Expression,
    start: exp.Expression,
    group: str | None,
) -> None:
    """Adds a sum statement's value to a column in an end= step.

    Args:
        run: the step being translated
        name: the variable being summed
        value: the expression added on each row
        start: the value the sum starts from
        group: the BY variable the sum restarts at, or None
    """
    column = run.ordered_rows().group_sum(
        run.over_rows(value), start.copy(), group, name.lower(), skips=True
    )
    value_chain.add(column, *value_chain.chain_of(start))
    _keep(run, name, group, column)


def _may_hold(run: data_step_sql.Run, key: str) -> bool:
    """Whether key is a retained variable updated on every row.

    It is not summed, not in lineage mode, not under a guard or loop, and not
    totalled.

    Args:
        run: the step being translated
        key: the lowercased variable name

    Returns:
        True when key may be held across the step's rows.
    """
    return (
        key in run.kept
        and key not in run.summed
        and not (run.ctx.for_lineage or run.guards or run.loops)
        and not run.totals.holds(key)
    )


def _is_variable(node: exp.Expression, key: str) -> bool:
    """Whether node is the unqualified variable named key.

    Args:
        node: the expression to test
        key: the lowercased variable name

    Returns:
        True when node is a column named key with no table prefix.
    """
    return (
        isinstance(node, exp.Column)
        and not node.table
        and node.name.lower() == key
    )


def _is_missing(node: exp.Expression | None) -> bool:
    """Whether node is missing: None, NULL, or a cast of one.

    Args:
        node: the expression to test, or None

    Returns:
        True when node is None, a NULL, or a cast of one.
    """
    if isinstance(node, exp.Cast):
        node = node.this
    return node is None or isinstance(node, exp.Null)


def _is_number(node: exp.Expression | None) -> bool:
    """Whether node is a numeric literal, with an optional minus.

    Args:
        node: the expression to test, or None

    Returns:
        True when node is a non-string literal, possibly negated.
    """
    if isinstance(node, exp.Neg):
        node = node.this
    return isinstance(node, exp.Literal) and not node.is_string


def _value(run: data_step_sql.Run, tree: exp.Expression) -> exp.Expression:
    """Prepares an expression for use across the step's rows.

    Text cannot be added up or held, so a text value is refused.

    Args:
        run: the step being translated
        tree: the expression from the SAS statement

    Returns:
        the expression, with macros substituted and applied across the rows.

    Raises:
        Refused: when the expression is text
    """
    value = run.substitute(tree.copy())
    run.check(value)
    if run.kind_of(value) == "text":
        raise Refused("a text added up or compared to be held")
    return run.over_rows(value)


def _keep(
    run: data_step_sql.Run, name: str, group: str | None, column: exp.Column
) -> None:
    """Makes column the variable's value, in place of its start.

    The value the group started with must not have been read by anything.

    Args:
        run: the step being translated
        name: the variable name
        group: the BY variable the group restarts at, or None
        column: the helper column that now holds the variable's value

    Raises:
        Refused: when the start value was already read, by another value, a
            filter or a snapshot
    """
    key = name.lower()
    run.totals.variables.add(key)
    run.totals.columns[column.name] = group
    run.helper(column)
    before = run.values.get(key)
    if before is None:
        run.keep_value(name, column)
        return
    read = [v for k, v in run.values.items() if k != key] + run.filters
    for snapshot in run.snapshots:
        read += [*snapshot.values.values(), *snapshot.filters]
    if any(
        c.name == before.name for v in read for c in v.find_all(exp.Column)
    ):
        raise Refused(f"{name} is read before this row updates it")
    del run.rows.columns[before.name]
    run.drop.remove(before.name)
    run.values[key] = column
