"""What a variable holds, and how two ways of a step are joined."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, NamedTuple

if TYPE_CHECKING:
    from sas_lineage.translator.steps import Statement


class Value(NamedTuple):
    """What a variable holds at one point of a step.

    The fields say where the value comes from, which statements make it,
    whether it is a copy, and why it depends on the rows.
    """

    sources: frozenset = frozenset()  # (library, table, column)
    statements: frozenset = frozenset()
    copy: bool | None = None  # None: nothing was ever written
    # the sources that give the value, not only choose it
    direct: frozenset = frozenset()
    # why the value depends on the rows: KEPT, or the tables that may give it
    rows: frozenset = frozenset()
    # statements that only decide whether it is set: in no logic
    deciding: frozenset = frozenset()


EMPTY = Value()


def join(a: Value, b: Value) -> Value:
    """Join two values, so that the result holds what either one holds.

    A copy stays a copy only where both values are copies, and a value
    that was never written does not decide it.

    Args:
        a: One value.
        b: The other value.

    Returns:
        The joined value.
    """
    if a is b:
        return a
    if a.copy is None:
        copy = b.copy
    elif b.copy is None:
        copy = a.copy
    else:
        copy = a.copy and b.copy
    return Value(
        a.sources | b.sources,
        a.statements | b.statements,
        copy,
        a.direct | b.direct,
        a.rows | b.rows,
        a.deciding | b.deciding,
    )


def union(values: Iterable[Value], copy: bool | None = False) -> Value:
    """Join any number of values into one.

    Args:
        values: The values to join.
        copy: Whether the result is a copy.

    Returns:
        The joined value, marked as a copy or not as ``copy`` says.
    """
    found = EMPTY
    for value in values:
        found = join(found, value)
    return found._replace(copy=copy)


def join_states(
    a: dict[str, Value] | None, b: dict[str, Value] | None
) -> dict[str, Value] | None:
    """Join two states of the variables of a step.

    None is a way that no row takes.

    Args:
        a: The variables of one way, or None.
        b: The variables of the other way, or None.

    Returns:
        The joined variables; None only where both ways are None.
    """
    if a is None or b is None:
        return b if a is None else a
    found = dict(a)
    for name, value in b.items():
        found[name] = join(found.get(name, EMPTY), value)
    return found


def read_of(source: tuple[str, ...]) -> Value:
    """A value taken as it is from a table.

    Args:
        source: The library, table and column read, as far as they are known.

    Returns:
        A value that comes from ``source`` and is a copy.
    """
    found = frozenset({source})
    return Value(found, frozenset(), True, found)


def by(value: Value, statement: Statement) -> Value:
    """Add a statement to the statements that make a value.

    Args:
        value: The value the statement makes or changes.
        statement: The statement that makes it.

    Returns:
        The value with the statement added to its statements.
    """
    return value._replace(statements=value.statements | {statement})
