"""How SAS names become dbt names, and which names need quoting."""

import re
from collections.abc import Iterable

from sqlglot import Dialect

NOT_PLAIN = re.compile(r"[^A-Za-z0-9_]+")
PLAIN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

RESERVED = frozenset(
    word.lower()
    for dialect in ("duckdb", "bigquery")
    for word in Dialect.get_or_raise(dialect).generator_class.RESERVED_KEYWORDS
)


def plain(name: str) -> str:
    """Make a name that dbt and a CTE accept.

    Every run of other characters becomes `_`, and a leading digit gets one
    in front.

    Args:
        name: The SAS name.

    Returns:
        The name, spelled with plain characters only.
    """
    text = NOT_PLAIN.sub("_", name)
    return f"_{text}" if text[:1].isdigit() else text


def needs_quotes(name: str) -> bool:
    """Say whether a name must be quoted in SQL.

    It must when it is not a plain name, or when it is a reserved word.

    Args:
        name: The name to check.

    Returns:
        True when the name needs quotes.
    """
    return not PLAIN.fullmatch(name) or name.lower() in RESERVED


class Claims:
    """Hands out names without repeating one, ignoring case.

    Each name is taken once, so two steps never write the same name.
    """

    def __init__(self, taken: Iterable[str] = ()) -> None:
        """Start with the names already in use.

        Args:
            taken: The names no claim may take, ignoring case.
        """
        self._taken = {name.lower() for name in taken}
        self._given: list[str] = []

    def claim(self, *candidates: str) -> str:
        """Hand out the first candidate not yet given out.

        If all of them are taken, the last one gets `_2`, `_3` ... after it.

        Args:
            *candidates: The names to try, plainest first.

        Returns:
            The name handed out.
        """
        name = next(
            (c for c in candidates if c.lower() not in self._taken), None
        )
        if name is None:
            base, n = candidates[-1], 2
            while f"{base}_{n}".lower() in self._taken:
                n += 1
            name = f"{base}_{n}"
        self._taken.add(name.lower())
        self._given.append(name.lower())
        return name

    def mark(self) -> int:
        """Note a point to hand back to `undo`.

        Returns:
            The number of names given out so far.
        """
        return len(self._given)

    def undo(self, mark: int) -> None:
        """Give back every name claimed since a mark.

        Args:
            mark: A point noted by `mark`.
        """
        while len(self._given) > mark:
            self._taken.discard(self._given.pop())


def jinja_str(text: str) -> str:
    """`text` as a single-quoted Jinja string.

    Args:
        text: The text to quote.

    Returns:
        The text in single quotes, with backslashes and quotes escaped.
    """
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'") + "'"
