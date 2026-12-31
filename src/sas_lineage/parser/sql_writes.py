"""What a PROC SQL statement other than a query writes.

INSERT with VALUES or SET, UPDATE, MERGE, and CREATE TABLE with no query
each parse to a ``Write``: the table written and, per column, every
expression that can fill it. Where the values come from is for the
extractor to resolve. Conditions (WHERE, ON, WHEN) decide which rows
change, not what a value is, so they are not kept.

Text is one statement with comments blanked and no closing ``;``.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from sas_lineage.parser.sql_tokeniser import (
    closing_paren,
    scan_tokens,
    split_top_level,
)


class Assignment(NamedTuple):
    """``column`` is None where only position says which column it is.

    ``inserted``: a MERGE value for a new row, which has no old one.
    """

    column: str | None
    position: int
    expr: str
    inserted: bool = False


class Using(NamedTuple):
    """A MERGE's source: a table as written, or a query."""

    alias: str
    table: str | None = None
    query: str | None = None


class Write(NamedTuple):
    """One parsed write: its kind, target and parts.

    Parts that could not be read are kept in unread rather than dropped.
    """

    kind: str  # insert | update | merge | define | like
    target: str  # as written, so a macro reference stays one
    alias: str | None = None
    assignments: tuple[Assignment, ...] = ()
    using: Using | None = None
    columns: tuple[str, ...] = ()  # define
    like: str | None = None
    unread: tuple[str, ...] = ()  # parts that could not be read


_NAME = r"(?:[\w&.]+)"
_INSERT = re.compile(rf"insert\s+into\s+({_NAME})\s*", re.I)
_UPDATE = re.compile(rf"update\s+({_NAME})\s*", re.I)
_MERGE = re.compile(rf"merge\s+into\s+({_NAME})\s*", re.I)
_CREATE = re.compile(rf"create\s+table\s+({_NAME})\s*", re.I)
_ALIAS = re.compile(r"(?:as\s+)?(?!(?:set|using|on)\b)([A-Za-z_]\w*)\s*", re.I)
_CONSTRAINT = ("constraint", "primary", "unique", "foreign", "check")


def _words(text: str, *words: str) -> list:
    """Finds top-level identifiers matching the given words.

    Args:
        text: SAS text to search.
        *words: The words to match.

    Returns:
        Tokens outside any parentheses whose value is one of the words.
    """
    return [
        t
        for t in scan_tokens(text)
        if t.depth == 0 and t.kind == "ident" and t.value in words
    ]


def _options_end(text: str, at: int) -> int:
    """Skips a data set options group at a position, if present.

    Returns the position unchanged when no such group starts there.

    Args:
        text: SAS text being parsed.
        at: Position where a data set options group may start.

    Returns:
        The position after the group and any spaces that follow it, or at.
    """
    if re.match(r"\(\s*\w+\s*=", text[at:]):
        close = closing_paren(text, at)
        if close is not None:
            return (
                close
                + 1
                + len(text[close + 1 :])
                - len(text[close + 1 :].lstrip())
            )
    return at


def _group(text: str, at: int) -> tuple[str, int] | None:
    """Reads a parenthesised group and the position after it.

    Args:
        text: SAS text being parsed.
        at: Position of the opening parenthesis.

    Returns:
        The text inside the parentheses and the position after them, or None if
        no closed group opens there.
    """
    if not text[at:].startswith("("):
        return None
    close = closing_paren(text, at)
    if close is None:
        return None
    rest = close + 1
    rest += len(text[rest:]) - len(text[rest:].lstrip())
    return text[at + 1 : close], rest


def _set_items(body: str) -> tuple[list[Assignment], list[str]]:
    """Splits a SET list into assignments and unreadable items.

    Args:
        body: Text of a SET list, without the SET keyword.

    Returns:
        The assignments found, and the items that are not assignments.
    """
    found: list[Assignment] = []
    unread: list[str] = []
    for n, item in enumerate(split_top_level(body)):
        column = re.match(r"(?:\w+\.)*(\w+)\s*=", item)
        if column:
            found.append(
                Assignment(column[1].upper(), n, item[column.end() :].strip())
            )
        else:
            unread.append(item)
    return found, unread


def parse_write(text: str) -> Write | None:
    """Parses one SQL write statement, or returns None.

    Args:
        text: Statement text to parse.

    Returns:
        The parsed write, or None when the text is not a write.
    """
    for head, parse in (
        (_INSERT, _insert),
        (_UPDATE, _update),
        (_MERGE, _merge),
        (_CREATE, _create),
    ):
        found = head.match(text)
        if found:
            at = _options_end(text, found.end())
            return parse(text, found[1], at)
    return None


def _insert(text: str, target: str, at: int) -> Write | None:
    """Reads the VALUES or SET form of an INSERT.

    An INSERT of a query is not read here; it is left to be read as a query.

    Args:
        text: Statement text being parsed.
        target: The target table as written.
        at: Position just after the target and any data set options.

    Returns:
        The parsed insert, or None when neither form follows.
    """
    columns: list[str] = []
    group = _group(text, at)
    if group:
        columns = [c.upper() for c in split_top_level(group[0])]
        at = group[1]
    rest = text[at:]
    if re.match(r"values\b", rest, re.I):
        found: list[Assignment] = []
        for word in _words(rest, "values"):
            start = word.end + len(rest[word.end :])
            start -= len(rest[word.end :].lstrip())
            row = _group(rest, start)
            if row:
                found += _values(columns, row[0])
        return Write("insert", target, assignments=tuple(found))
    if re.match(r"set\b", rest, re.I):
        found, unread = [], []
        words = _words(rest, "set")
        ends = [w.start for w in words[1:]] + [len(rest)]
        for word, end in zip(words, ends):
            items, bad = _set_items(rest[word.end : end])
            found += items
            unread += bad
        return Write(
            "insert", target, assignments=tuple(found), unread=tuple(unread)
        )
    return None


def _values(
    columns: list[str], row: str, inserted: bool = False
) -> list[Assignment]:
    """Pairs the values of one row with their column names.

    Args:
        columns: Column names in order; may be empty.
        row: Text inside the row's parentheses.
        inserted: Whether the row is the insert clause of a MERGE.

    Returns:
        One assignment per value; a value past the known columns has no column
        name.
    """
    return [
        Assignment(
            columns[n] if n < len(columns) else None, n, value, inserted
        )
        for n, value in enumerate(split_top_level(row))
    ]


def _update(text: str, target: str, at: int) -> Write:
    """Reads an UPDATE's SET list, skipping alias and WHERE.

    Args:
        text: Statement text being parsed.
        target: The target table as written.
        at: Position just after the target and any data set options.

    Returns:
        The parsed update; the whole text is unread when there is no SET list.
    """
    alias = _ALIAS.match(text, at)
    if alias:
        at = alias.end()
    rest = text[at:]
    if not re.match(r"set\b", rest, re.I):
        return Write("update", target, unread=(text,))
    body = rest[3:]
    where = _words(body, "where")
    found, unread = _set_items(body[: where[0].start] if where else body)
    return Write(
        "update",
        target,
        alias=alias[1] if alias else None,
        assignments=tuple(found),
        unread=tuple(unread),
    )


def _merge(text: str, target: str, at: int) -> Write:
    """Reads a MERGE's source and its matched clauses.

    A MERGE with no USING source or no WHEN clause keeps its whole text as
    unread.

    Args:
        text: Statement text being parsed.
        target: The target table as written.
        at: Position just after the target and any data set options.

    Returns:
        The parsed merge, with unread holding whatever could not be read.
    """
    alias = _ALIAS.match(text, at)
    if alias:
        at = alias.end()
    name = alias[1] if alias else None
    using = re.compile(r"using\s*", re.I).match(text, at)
    if not using:
        return Write("merge", target, unread=(text,))
    at = using.end()
    table = query = None
    group = _group(text, at)
    if group:
        query, at = group
    else:
        found = re.compile(rf"({_NAME})\s*").match(text, at)
        if not found:
            return Write("merge", target, unread=(text,))
        table, at = found[1], found.end()
        at = _options_end(text, at)
    source = re.compile(r"(?:as\s+)?(?!on\b)([A-Za-z_]\w*)\s*", re.I).match(
        text, at
    )
    source_name = source[1] if source else (table or "").rsplit(".", 1)[-1]
    rest = text[at:]
    clauses = [
        w
        for w in _words(rest, "when")
        if re.match(r"when\s+(?:not\s+)?matched\b", rest[w.start :], re.I)
    ]
    ends = [w.start for w in clauses[1:]] + [len(rest)]
    assignments: list[Assignment] = []
    unread: list[str] = []
    for word, end in zip(clauses, ends):
        found, bad = _clause(rest[word.start : end].strip())
        assignments += found
        unread += bad
    if not clauses:
        unread.append(text)
    return Write(
        "merge",
        target,
        alias=name,
        assignments=tuple(assignments),
        using=Using(source_name or "_USING", table, query),
        unread=tuple(unread),
    )


def _clause(clause: str) -> tuple[list[Assignment], list[str]]:
    """Reads the action of one WHEN MATCHED clause.

    A DELETE gives no assignments; an action that is not understood is kept as
    unread.

    Args:
        clause: One WHEN clause, from WHEN up to the next clause.

    Returns:
        The assignments the clause makes, and the clause itself if it is not
        understood.
    """
    for then in _words(clause, "then"):
        action = clause[then.end :].lstrip()
        if re.match(r"delete\b", action, re.I):
            return [], []
        if re.match(r"update\s+set\b", action, re.I):
            body = re.sub(r"^update\s+set", "", action, flags=re.I)
            cut = _words(body, "where", "delete")
            return _set_items(body[: cut[0].start] if cut else body)
        insert = re.match(r"insert\b\s*", action, re.I)
        if insert:
            at, columns = insert.end(), []
            group = _group(action, at)
            if group:
                columns = [
                    c.rsplit(".", 1)[-1].upper()
                    for c in split_top_level(group[0])
                ]
                at = group[1]
            values = re.compile(r"values\s*", re.I).match(action, at)
            row = values and _group(action, values.end())
            if row:
                return _values(columns, row[0], inserted=True), []
    return [], [clause]


def _create(text: str, target: str, at: int) -> Write | None:
    """Reads a CREATE TABLE's column definitions or LIKE.

    Column definitions or LIKE give a shape and no rows. A table made from a
    query is not read here.

    Args:
        text: Statement text being parsed.
        target: The table name as written.
        at: Position just after the table name and any data set options.

    Returns:
        The define or like write, or None when neither form matches.
    """
    like = re.compile(r"like\s+([\w&.]+)\s*$", re.I).match(text, at)
    if like:
        return Write("like", target, like=like[1])
    group = _group(text, at)
    if not group or group[1] != len(text):
        return None
    if re.match(r"\s*select\b", group[0], re.I):
        return None
    names = [
        item.split()[0].split("(")[0].upper()
        for item in split_top_level(group[0])
    ]
    return Write(
        "define",
        target,
        columns=tuple(n for n in names if n.lower() not in _CONSTRAINT),
    )
