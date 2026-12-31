"""The one way a translation step says "not with certainty".

Lineage asks less than dbt: which columns an expression reads, not what it
computes. `for_columns` marks a second reading of a step that was refused,
made only to learn that. In it the readers keep going where a reason
concerns the value or the rows and not the columns: such a reason is given
with `refuse`, and a reason that leaves the columns unknown with
`raise Refused`. The tree of such a reading is never SQL to run.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_only_columns: ContextVar[bool] = ContextVar("only_columns", default=False)


_lineage: ContextVar[bool] = ContextVar("lineage_reading", default=False)


@contextmanager
def lineage_reading(on: bool) -> Iterator[None]:
    """Sets whether a program is read for its columns only.

    Args:
        on: True where a program is read for its columns and never for its SQL.

    Yields:
        None, while the block runs with lineage reading set as given.
    """
    token = _lineage.set(on)
    try:
        yield
    finally:
        _lineage.reset(token)


def for_lineage() -> bool:
    """Reports whether lineage reading is on.

    Returns:
        True where the program is read for its columns, not its SQL.
    """
    return _lineage.get()


class Refused(Exception):
    """SAS text that has no certain SQL form.

    The message is the reason a Stub carries. It names what was met, such as a
    function.
    """


class UnknownOption(Refused):
    """An option the reader does not know, on a step that writes tables.

    It may name one more table. The reason says so.
    """

    def __str__(self) -> str:
        """Appends a warning that the listed tables may be incomplete.

        Returns:
            The base message followed by a note that the tables may be
            incomplete.
        """
        return f"{super().__str__()}; the tables listed may be incomplete"


@contextmanager
def for_columns() -> Iterator[None]:
    """Marks a block as asking for columns only.

    Yields:
        None, while the block runs with only columns asked for.
    """
    token = _only_columns.set(True)
    try:
        yield
    finally:
        _only_columns.reset(token)


def only_columns() -> bool:
    """Reports whether only the columns are asked for.

    Returns:
        True inside a for_columns block.
    """
    return _only_columns.get()


def refuse(reason: str) -> None:
    """Raises Refused unless only the columns are asked for.

    Args:
        reason: Why the request cannot be met.

    Raises:
        Refused: When only the columns are not asked for.
    """
    if not only_columns():
        raise Refused(reason)
