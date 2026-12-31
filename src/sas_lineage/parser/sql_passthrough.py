"""SQL passed through to a database, made readable as PROC SQL.

``split`` takes a PROC SQL block apart: its own statements, and each
statement that sends SQL over a connection (``execute (...) by`` and
``from connection to``) rewritten so that the database's ``schema.table``
reads as ``libref.table``. A table is renamed only when exactly one of the
job's librefs is that schema of the connected database. Where one cannot
be tied, or the database SQL holds something the reader would misread,
the statement is not rewritten and says why.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import NamedTuple

from sas_lineage.parser.sql_tokeniser import (
    blank_comments,
    closing_paren,
    extract_sql_tables,
    split_top_level,
    statement_spans,
)

# (dbms, location options, schema), as a LIBNAME statement gives them.
Database = tuple[str, frozenset, str]
# The job's librefs for a database.
Librefs = Callable[[Database], list[str]]
# What a connection reaches: (dbms, location options).
Reach = tuple[str, frozenset]

_LOCATION = re.compile(
    r"\b(path|dsn|datasrc|server|database|db)\s*=\s*"
    r"(\"[^\"]*\"|'[^']*'|[^\s)\"';]+)",
    re.I,
)


def location(options: str) -> frozenset:
    """Gets the options naming a CONNECT's or LIBNAME's database.

    Args:
        options: The option text of a CONNECT or LIBNAME statement.

    Returns:
        A frozen set of (key, value) pairs, with keys lower-cased and values
        unquoted and casefolded.
    """
    return frozenset(
        (key.lower(), value.strip("\"'").casefold())
        for key, value in _LOCATION.findall(options)
    )


class Passed(NamedTuple):
    """One statement holding database SQL; ``sql`` is read in its place.

    ``sql`` is what to read in its place, or None when ``why`` says it cannot
    be read. ``inner`` is the database SQL as written.
    """

    span: tuple[int, int]
    sql: str | None
    why: str
    text: str
    inner: str


_CONNECT = re.compile(
    r"connect\s+(?:to\s+(\w+)(?:\s+as\s+(\w+))?"
    r"|using\s+(\w+)(?:\s+as\s+(\w+))?)",
    re.I,
)
_EXECUTE = re.compile(r"execute\s*\(", re.I)
_CONNECTION = re.compile(r"\bconnection\s+to\s+(\w+)\s*\(", re.I)
_QUOTED = re.compile(r"('(?:[^']|'')*')|\"([A-Za-z_]\w*)\"")
_DB_COMMENT = re.compile(
    r"('(?:[^']|'')*'|\"[^\"]*\"|/\*.*?\*/)|--[^\n]*", re.S
)
# Constructs whose words would be read as columns, or that reach a table
# the statement does not show.
_UNREAD = re.compile(
    r"\b(cast|extract|over|interval|pivot|unpivot|returning|connect\s+by)\b"
    r"|::|@|^\s*with\b",
    re.I,
)
_TYPED_LITERAL = re.compile(r"\b(?:date|timestamp)\s+(?=')", re.I)
_FROM_DUAL = re.compile(r"\bfrom\s+(?:sys\.)?dual\b", re.I)
_NAMED = re.compile(
    r"\b(?:insert\s+into|merge\s+into|update|delete\s+from|using|"
    r"create\s+table)\s+([\w.]+)",
    re.I,
)


class _Untied(Exception):
    """Signals a pass-through statement that cannot be tied.

    Raised by _tied when a statement cannot be tied to a libref of the job, and
    caught by its callers.
    """

    pass


def split(
    block: str,
    librefs: Librefs,
    libref_database: Callable[[str], Database | None],
    resolve: Callable[[str], str],
) -> tuple[str, list[Passed]]:
    """Blanks pass-through statements in a block and lists them.

    Each pass-through statement is blanked to spaces, with its newlines kept,
    so the rest of the block can be read as SAS.

    Args:
        block: The SAS code to scan for pass-through statements.
        librefs: Resolves a database reach and schema to the job's librefs.
        libref_database: Gives the database that a libref of the job connects
            to, or None.
        resolve: Resolves macro references in the text of a CONNECT statement.

    Returns:
        The block with pass-through statements blanked, and the pass-through
        statements found.
    """
    if not re.search(r"\b(execute|connection\s+to)\b", block, re.I):
        return block, []
    # A `--` comment is the database's; SAS would read its quotes.
    code = _DB_COMMENT.sub(
        lambda m: m[1] or " " * len(m[0]),
        block,
    )
    native = list(block)
    connections: dict[str, Reach] = {}
    found: list[Passed] = []
    for start, end in statement_spans(code):
        text = blank_comments(code[start:end], statement_start=True)
        text = text.rstrip().removesuffix(";").rstrip()
        connect = _CONNECT.match(text)
        if connect:
            _note(connections, connect, text, libref_database, resolve)
            continue
        passed = None
        if _EXECUTE.match(text):
            passed = _execute(text, connections, librefs)
        elif _CONNECTION.search(text):
            passed = _from_connection(text, connections, librefs)
        if passed:
            found.append(Passed((start, end), *passed))
            native[start:end] = [
                c if c == "\n" else " " for c in block[start:end]
            ]
    return "".join(native), found


def _note(
    connections: dict[str, Reach],
    connect: re.Match[str],
    text: str,
    libref_database: Callable[[str], Database | None],
    resolve: Callable[[str], str],
) -> None:
    """Records a CONNECT statement's database under its name.

    A CONNECT through a libref is looked up among the job's librefs; a libref
    with no database is dropped from the connections.

    Args:
        connections: Known connections keyed by name, updated in place.
        connect: The match of a CONNECT statement.
        text: The statement's text, from which its options are read.
        libref_database: Gives the database that a libref of the job connects
            to, or None.
        resolve: Resolves macro references in the text of a CONNECT statement.
    """
    dbms, alias, libref, libref_alias = connect.groups()
    if libref:
        database = libref_database(libref.upper())
        name = (libref_alias or libref).lower()
        if database:
            connections[name] = database[:2]
        else:
            connections.pop(name, None)
        return
    name = (alias or dbms).lower()
    connections[name] = (dbms.lower(), location(resolve(text)))


def _execute(
    text: str, connections: dict[str, Reach], librefs: Librefs
) -> tuple[str | None, str, str, str]:
    """Turns an EXECUTE statement into the query it passes.

    Args:
        text: The text of an EXECUTE statement.
        connections: Known connections keyed by name.
        librefs: Resolves a database reach and schema to the job's librefs.

    Returns:
        The tied query or None, then the reason it is None, the statement text
        and its inner text.
    """
    open_at = text.index("(")
    close = closing_paren(text, open_at)
    by = close and re.match(r"\)\s*by\s+(\w+)", text[close:], re.I)
    if not by:
        return None, "the statement is not closed", text, ""
    inner = text[open_at + 1 : close].strip()
    try:
        sql = _tied(inner, by[1], connections, librefs)
    except _Untied as why:
        return None, str(why), text, inner
    return sql, "", text, inner


def _from_connection(
    text: str, connections: dict[str, Reach], librefs: Librefs
) -> tuple[str | None, str, str, str]:
    """Turns CONNECTION TO clauses into inline views of queries.

    Each CONNECTION TO clause becomes an inline view of its tied query; a
    clause with no alias is given a generated one.

    Args:
        text: The text of a statement holding CONNECTION TO clauses.
        connections: Known connections keyed by name.
        librefs: Resolves a database reach and schema to the job's librefs.

    Returns:
        The rewritten statement or None, then the reason it is None, the
        statement text and the last inner query.
    """
    out, at, inner = [], 0, ""
    for n, found in enumerate(_CONNECTION.finditer(text)):
        if found.start() < at:
            continue
        open_at = found.end() - 1
        close = closing_paren(text, open_at)
        if close is None:
            return None, "the statement is not closed", text, inner
        inner = text[open_at + 1 : close].strip()
        try:
            query = _tied(inner, found[1], connections, librefs)
        except _Untied as why:
            return None, str(why), text, inner
        tail = text[close + 1 :]
        named = re.match(
            r"\s*(?:as\s+)?(?!(?:where|group|order|having|on|inner|left|"
            r"right|full|cross|natural|join|union|except|intersect)\b)"
            r"([A-Za-z_]\w*)",
            tail,
            re.I,
        )
        out += [text[at : found.start()], f"({query})"]
        out.append("" if named else f" _db{n}")
        at = close + 1
    return _star_named("".join(out) + text[at:]), "", text, inner


def _star_named(sql: str) -> str:
    """Expands SELECT * over a query with its own column names.

    The star is replaced only when the query names every column; otherwise the
    SQL is left as written.

    Args:
        sql: The SQL text holding a SELECT * over a parenthesised query.

    Returns:
        The SQL with the star replaced by the query's column names, or
        unchanged.
    """
    star = re.search(r"\bselect\s+(\*)\s+from\s*\(", sql, re.I)
    if not star:
        return sql
    open_at = star.end() - 1
    close = closing_paren(sql, open_at)
    if close is None or not re.fullmatch(
        r"\)\s*(?:as\s+)?\w+\s*(?:where\b.*)?", sql[close:], re.I | re.S
    ):
        return sql
    query = sql[open_at + 1 : close]
    listed = re.match(
        r"\s*select\s+(?:distinct\s+)?(.*?)\bfrom\b", query, re.I | re.S
    )
    if not listed:
        return sql
    names = []
    for item in split_top_level(listed[1]):
        name = re.search(r"(?:\bas\s+|^(?:\w+\.)*)(\w+)$", item, re.I)
        if not name:
            return sql
        names.append(name[1])
    return sql[: star.start(1)] + ", ".join(names) + sql[star.end(1) :]


def _tied(
    sql: str, name: str, connections: dict[str, Reach], librefs: Librefs
) -> str:
    """Renames each schema.table in a query to its job libref.

    Raises _Untied when a name cannot be tied, such as a quoted name that is
    not a SAS name, or a table with no single libref of the job.

    Args:
        sql: The query text to rename, from a pass-through statement.
        name: The name of the connection the query is sent to.
        connections: Known connections keyed by name.
        librefs: Resolves a database reach and schema to the job's librefs.

    Returns:
        The query with each schema.table renamed to the job's libref.table.

    Raises:
        _Untied: A table names no schema, has no single libref of the job, or
            the query uses a name SAS cannot read.
    """
    connection = connections.get(name.lower())
    if connection is None:
        raise _Untied(f"no connection named {name}")
    sql = blank_comments(sql, statement_start=True)
    sql = _QUOTED.sub(lambda m: m[1] or m[2], sql)
    sql = _FROM_DUAL.sub("", _TYPED_LITERAL.sub("", sql))
    bare = re.sub(r"'(?:[^']|'')*'", "''", sql)
    if '"' in bare:
        raise _Untied("a quoted name that is not a SAS name")
    unread = _UNREAD.search(bare)
    if unread:
        raise _Untied(f"`{unread[0].strip()}` is not read")
    refs = {m[1] for m in _NAMED.finditer(bare) if m[1].lower() != "set"}
    for libref, table, _ in extract_sql_tables(sql):
        if libref == "__UNPARSEABLE__":
            raise _Untied(f"table {table} has too many parts")
        refs.add(f"{libref}.{table}" if libref else table)
    renamed: dict[str, str] = {}
    for ref in refs:
        schema, _, table = ref.partition(".")
        if not table or "." in table:
            raise _Untied(f"table {ref} names no schema")
        found = librefs((*connection, schema.upper())) if connection[1] else []
        if len(found) != 1:
            raise _Untied(f"no one libref of the job is table {ref}'s")
        renamed[ref.upper()] = f"{found[0]}.{table}"
    for old, new in renamed.items():
        sql = re.sub(
            rf"('(?:[^']|'')*')|(?<![\w.]){re.escape(old)}(?!\w)",
            lambda m, new=new: m[1] or new,
            sql,
            flags=re.I,
        )
    return sql
