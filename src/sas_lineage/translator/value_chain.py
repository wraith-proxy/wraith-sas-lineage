"""The SAS statements a value of a DATA step rests on, carried on its tree.

A stamped node says it for all below it: the statements that make the value,
and the ones that only decide whether it is set.
"""

from collections.abc import Iterable
from typing import NamedTuple

from sqlglot import exp

from sas_lineage.translator.steps import Statement

CHAIN = "sas_chain"


class Chain(NamedTuple):
    """The statements of a tree, shared by every copy of it, not copied.

    A copy of the statements at each use would cost more than the tree.

    Attributes:
        making: The statements that make the value.
        deciding: The statements that only decide whether it is set.
    """

    making: frozenset[Statement]
    deciding: frozenset[Statement]

    def __deepcopy__(self, memo: dict) -> "Chain":
        """Returns this chain itself, since chains are never copied.

        Chains are treated as immutable, so a deep copy can safely share the
        original.

        Args:
            memo: The memo dict of objects already copied; unused, since no
                copy is made.

        Returns:
            This chain, not a copy.
        """
        return self


def chain_of(tree: exp.Expression) -> Chain:
    """Reads the chain of a value.

    Args:
        tree: The tree of the value.

    Returns:
        The statements of everything `tree` reads.
    """
    making: set[Statement] = set()
    deciding: set[Statement] = set()
    stack = [tree]
    while stack:
        node = stack.pop()
        found = node.meta.get(CHAIN)
        if found is None:
            stack.extend(node.iter_expressions())
        else:
            making |= found.making
            deciding |= found.deciding
    return Chain(frozenset(making), frozenset(deciding))


def stamp(
    node: exp.Expression,
    making: Iterable[Statement | None] = (),
    deciding: Iterable[Statement | None] = (),
) -> None:
    """Sets the chain of a value, in place of what stands below `node`.

    Args:
        node: The tree of the value.
        making: The statements that make it; None is left out.
        deciding: The statements that only decide it; None is left out.
    """
    node.meta[CHAIN] = Chain(
        frozenset(making) - {None}, frozenset(deciding) - {None}
    )


def add(
    node: exp.Expression,
    making: Iterable[Statement | None] = (),
    deciding: Iterable[Statement | None] = (),
    only_decides: bool = False,
) -> None:
    """Adds statements to the chain a value already has.

    Args:
        node: The tree of the value.
        making: Statements that make it too.
        deciding: Statements that only decide it too.
        only_decides: Whether what made `node` now only decides, as in the
            condition of an `if`.
    """
    chain = chain_of(node)
    if only_decides:
        chain = Chain(frozenset(), chain.making | chain.deciding)
    stamp(node, chain.making.union(making), chain.deciding.union(deciding))
