"""SAS variable lists as the code writes them: `a b x1-x3 y:`."""

import re
from collections.abc import Iterable
from functools import lru_cache

from sas_lineage.translator.refused import Refused
from sas_lineage.translator.sas_sql_text import SPECIAL_LISTS, name_range

_RANGE = re.compile(r"(?<![\w-])([a-z_]\w*)\s*-\s*([a-z_]\w*)(?![\w-])", re.I)


def _numbered(found: re.Match[str]) -> str:
    """Writes out one numbered range, such as `x1-x3`, as its names.

    A range that counts down is written out too. A range the code cannot
    write out, such as one with padded numbers, is kept as written.

    Args:
        found: The match of a numbered range.

    Returns:
        The names separated by spaces, or the match as written.
    """
    first, last = found.groups()
    try:
        names = name_range(first, last)
    except Refused:
        # `x3-x1` counts down
        try:
            names = name_range(last, first)[::-1]
        except Refused:
            return found.group()
    ends = (names[0].lower(), names[-1].lower())
    # `x01-x03` pads its numbers, which the range routine does not.
    if ends != (first.lower(), last.lower()):
        return found.group()
    return " ".join(names)


def expand_ranges(text: str) -> str:
    """Writes out each numbered range of a text.

    Args:
        text: The text of a variable list.

    Returns:
        The text with each numbered range written out.
    """
    return _RANGE.sub(_numbered, text)


def written_out(text: str) -> list[str] | None:
    """Lists the names that a variable list names, prefixes kept as written.

    A prefix (`x:`) is kept as written. Returns None where the code alone
    does not say which names they are (`x1--x9`, `_numeric_`, a macro).

    Args:
        text: The text of a variable list.

    Returns:
        The words of the list, or None where the code does not say which
        names they are.
    """
    words = expand_ranges(re.sub(r"/\*.*?\*/", " ", text, flags=re.S)).split()
    for word in words:
        plain = re.fullmatch(r"[A-Za-z_]\w*:?", word)
        if not plain or word.lower() in SPECIAL_LISTS:
            return None
    return words


def has_prefix(names: list[str] | None) -> bool:
    """Tells whether a list of names holds a prefix, such as `x:`.

    Args:
        names: The names of a list, or None where the list is not known.

    Returns:
        True when one of the names ends with a colon.
    """
    return any(n.endswith(":") for n in names or ())


def covers(names: list[str] | set[str], name: str) -> bool:
    """Tells whether a list names a column, itself or by a prefix.

    Args:
        names: The names and prefixes of the list.
        name: The column name.

    Returns:
        True when the list names the column, itself or by a prefix.
    """
    return any(
        name.startswith(n[:-1]) if n.endswith(":") else name == n
        for n in names
    )


class Covered:
    """Answers `covers` for a list that is asked about many names.

    The names are read once, so each question is a set lookup.
    """

    def __init__(self, names: Iterable[str] | None) -> None:
        """Reads the names and prefixes of a list once.

        Args:
            names: The names and prefixes, or None where the list is not
                known.
        """
        self.known = names is not None
        self.plain = frozenset(names or ())
        self.starts = tuple(n[:-1] for n in self.plain if n.endswith(":"))

    def __contains__(self, name: str) -> bool:
        """Tells whether the list names a column, itself or by a prefix.

        Args:
            name: The column name.

        Returns:
            True when the list names the column.
        """
        return name in self.plain or name.startswith(self.starts)


@lru_cache(maxsize=1024)
def _split(text: str) -> tuple[frozenset[str], tuple[str, ...]]:
    """Splits a list into the words that are one column's name, and the rest.

    Args:
        text: The text of a variable list.

    Returns:
        The words that are a column's name, as a set, and the other words.
    """
    text = re.sub(r"\s*-\s*", "-", re.sub(r"\s+:", ":", text))
    words = expand_ranges(text).split()
    plain = {
        w
        for w in words
        if w not in SPECIAL_LISTS and re.fullmatch(r"[a-z_]\w*", w)
    }
    return frozenset(plain), tuple(w for w in words if w not in plain)


def listed(text: str, name: str) -> bool | None:
    """Tells whether a variable list holds a column.

    Both are in lower case. ``_all_`` holds every column. None where the code
    alone does not say: a list by type or by position, a macro.

    Args:
        text: The text of a variable list.
        name: The column name, in lower case.

    Returns:
        True or False where the code says, otherwise None.
    """
    plain, others = _split(text)
    answer: bool | None = name in plain
    for word in () if answer else others:
        if word == "_all_" or covers([word], name):
            answer = True
            break
        padded = re.fullmatch(r"([a-z_]\w*?)\d+-\1\d+", word)
        if padded and not re.fullmatch(padded[1] + r"\d+", name):
            continue
        if name in word.split("-"):
            answer = True
            break
        if word in SPECIAL_LISTS or not re.fullmatch(r"[a-z_]\w*:?", word):
            answer = None
    # a macro call or a quoted name may hold words that are not columns
    return None if answer and re.search("[%'\"]", text) else answer
