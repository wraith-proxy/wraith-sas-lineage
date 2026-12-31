"""Stdlib PROC SQL tokeniser.

A flat regex cannot see paren depth, string literals, or comma-joins, so the
FROM/JOIN table list, subquery boundaries and select-list commas were all
mis-split (F2/F3/F5). This does a single left-to-right scan that skips string
literals and tracks paren depth, then walks the tokens with a depth-keyed
context stack to harvest table references. Comma-joins and tables nested
inside subqueries are included (each FROM at any depth opens its own context,
so nested FROMs are harvested without explicit recursion).

Ported idiomatically from DATALineage/R/proc_sql.R.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import NamedTuple

# Dotted so a qualified ref (LIB.TBL, a.col) is one token, not three.
_IDENT = re.compile(r"[A-Za-z_][\w.]*")
_MACRO = re.compile(r"&\w+")
# Where a token or a string can begin.
_MAY_BEGIN = re.compile(r"""['"(),;&A-Za-z_]""")

# Keywords that end a FROM table list.
# Clause-starters (where/group/order/…) terminate the whole list; JOIN
# modifiers (inner/left/right/full/outer/natural/cross) and the bare `join`
# keyword close the preceding context so each join gets its own slice; `on`
# closes the join's own slice before the ON condition.
_TABLE_LIST_END = frozenset(
    {
        "where",
        "group",
        "order",
        "having",
        "union",
        "except",
        "intersect",
        "qualify",
        "window",
        "select",
        "inner",
        "left",
        "right",
        "full",
        "outer",
        "natural",
        "cross",
        "join",
        "on",
    }
)

# (libref|None, table, alias|None). table keeps a leading & for macro refs.
TableRef = tuple[str | None, str, str | None]


class Token(NamedTuple):
    """A SAS token with its kind, text, offsets and paren depth.

    Kind is ident, open, close, comma or semi. Value is lowercased for idents
    and macros, and literal for punctuation. Start and end are offsets into the
    scanned text.
    """

    kind: str  # ident | open | close | comma | semi
    value: str  # lowercased for idents/macros; literal for punctuation
    start: int
    end: int
    depth: int


def _skip_string(buf: str, i: int, quote: str) -> int:
    """Find where a quoted SAS string ends.

    Doubled quotes of either style are an escape, not a terminator, so they
    stay inside the string.

    Args:
        buf: The text being scanned.
        i: Index of the opening quote.
        quote: The quote character that opens the string.

    Returns:
        Index just past the closing quote, or the end of buf if the string is
        unterminated.
    """
    i += 1  # skip opening quote
    n = len(buf)
    while i < n:
        if buf[i] == quote:
            # doubled quote = escape; single quote = end
            if i + 1 < n and buf[i + 1] == quote:
                i += 2
            else:
                i += 1
                break
        else:
            i += 1
    return i


# A statement that is only a macro call, which needs no `;`.
_LONE_MACRO_CALL = re.compile(r"%\w+\s*(?:\((?:[^()]|\([^()]*\))*\))?")


_EMPTY_STATEMENTS = re.compile(r"(?:[ \t]*;)*")


# Where a string, a comment, a line or a statement can begin or end.
_MAY_TURN = re.compile(r"""['"*\n;]|/(?=\*)|%(?=\*)""")


def _blank_run(text: str) -> str:
    """Replace text with spaces, keeping its newlines.

    Keeps line numbers and offsets stable for callers that compare positions in
    the original text.

    Args:
        text: The text to blank.

    Returns:
        Text of the same length, with every character except newlines replaced
        by a space.
    """
    return re.sub(r"[^\n]", " ", text)


# A job's text is blanked again by each of the passes that read it.
@lru_cache(maxsize=1024)
def blank_comments(
    text: str,
    *,
    statement_start: bool = False,
    macro_call_ends_statement: bool = False,
) -> str:
    """Blank out SAS comments while keeping text the same length.

    The one comment rule. Block comments are recognised anywhere outside a
    string; an unterminated one runs to the end. Line comments that start with
    an asterisk, and percent-asterisk comments, count only where a statement
    starts: after a semicolon, and at the start of text when statement_start is
    set, since the caller then holds whole statements. A percent-asterisk
    comment also counts at the start of a line. Comments keep their newlines,
    so offsets and line numbers are unchanged. The default treats text as a
    fragment, where a leading asterisk is select * or multiplication.
    macro_call_ends_statement also starts a statement after a statement that is
    only a macro call, with no semicolon needed, but not after one inside an
    open statement. Only whole SAS source may assume that.

    Args:
        text: The SAS text to clean.
        statement_start: True when text holds whole statements, so a comment
            may open at its start.
        macro_call_ends_statement: True when text is whole SAS source, so a
            lone macro call ends a statement without a semicolon.

    Returns:
        The text with every comment blanked, at the same length.
    """
    out: list[str] = []
    i, n = 0, len(text)
    at_start = statement_start
    line_start = 0  # index in ``out`` of the current line
    stmt_start = 0  # index in ``out`` just past the last ``;``
    while i < n:
        turn = _MAY_TURN.search(text, i)
        plain = text[i : turn.start() if turn else n]
        if plain:
            out.append(plain)
            i += len(plain)
            if not plain.isspace():
                at_start = False
            continue
        c = text[i]
        if c in "'\"":
            end = _skip_string(text, i, c)
            out.append(text[i:end])
            i = end
            at_start = False
            continue
        if c == "/" and text.startswith("/*", i):
            close = text.find("*/", i + 2)
            end = n if close < 0 else close + 2
            out.append(_blank_run(text[i:end]))
            i = end
            continue
        if (c == "*" and at_start) or (
            c == "%"
            and text.startswith("%*", i)
            and (at_start or not "".join(out[line_start:]).strip())
        ):
            semi = text.find(";", i)
            end = n if semi < 0 else semi + 1
            # Empty statements (`; ;`) trailing a comment carry nothing.
            end = _EMPTY_STATEMENTS.match(text, end).end()
            out.append(_blank_run(text[i:end]))
            i = end
            at_start = True
            continue
        out.append(c)
        i += 1
        if c == "\n":
            line = "".join(out[line_start:-1])
            if macro_call_ends_statement and line.strip():
                stmt = "".join(out[stmt_start:-1]).strip()
                if stmt:
                    at_start = bool(_LONE_MACRO_CALL.fullmatch(stmt))
                    if at_start:
                        stmt_start = len(out)
            line_start = len(out)
        elif c == ";":
            at_start = True
            stmt_start = len(out)
        elif not c.isspace():
            at_start = False
    return "".join(out)


def scan_tokens(buffer: str, *, statement_start: bool = False) -> list[Token]:
    """Split SAS code into tokens with their paren depth.

    Comments and string contents produce no tokens.

    Args:
        buffer: The SAS code to tokenize.
        statement_start: True when buffer begins at a statement start.

    Returns:
        The tokens of buffer, in order of appearance.
    """
    return list(_scanned(buffer, statement_start))


@lru_cache(maxsize=1024)
def _scanned(buffer: str, statement_start: bool) -> tuple[Token, ...]:
    """Scan SAS code once into a cached tuple of tokens.

    Single left-to-right pass that skips strings and comments (see
    blank_comments), tracks paren depth and emits tokens.

    Args:
        buffer: The SAS code to scan.
        statement_start: True when buffer begins at a statement start.

    Returns:
        The tokens in order of appearance, as a tuple.
    """
    buffer = blank_comments(buffer, statement_start=statement_start)
    tokens: list[Token] = []
    i, depth = 0, 0
    while found := _MAY_BEGIN.search(buffer, i):
        i = found.start()
        c = found[0]
        if c in "'\"":
            i = _skip_string(buffer, i, c)
            continue
        if c == "(":
            depth += 1
            tokens.append(Token("open", "(", i, i + 1, depth))
            i += 1
            continue
        if c == ")":
            depth -= 1
            tokens.append(Token("close", ")", i, i + 1, depth))
            i += 1
            continue
        if c == ",":
            tokens.append(Token("comma", ",", i, i + 1, depth))
            i += 1
            continue
        if c == ";":
            tokens.append(Token("semi", ";", i, i + 1, depth))
            i += 1
            continue
        if c == "&":
            m = _MACRO.match(buffer, i)
            if m:
                tokens.append(
                    Token("ident", m.group(0).lower(), i, m.end(), depth)
                )
                i = m.end()
                continue
            i += 1
            continue
        m = _IDENT.match(buffer, i)
        if m:
            tokens.append(
                Token("ident", m.group(0).lower(), i, m.end(), depth)
            )
            i = m.end()
            continue
        i += 1
    return tuple(tokens)


def statement_end(text: str) -> int:
    """Find where the statement that text starts in ends.

    The text begins inside the statement. A semicolon inside a string or a
    parenthesis does not end it.

    Args:
        text: SAS code starting inside a statement.

    Returns:
        Offset of the depth-0 semicolon that ends the statement, or the length
        of text if there is none.
    """
    for t in scan_tokens(text, statement_start=False):
        if t.depth == 0 and t.kind == "semi":
            return t.start
    return len(text)


def split_top_level(text: str) -> list[str]:
    """Split a SAS list on its top-level commas.

    Commas inside parentheses or strings stay within their item.

    Args:
        text: A comma-separated SAS list.

    Returns:
        The non-empty items, each stripped of surrounding whitespace.
    """
    items: list[str] = []
    last = 0
    for t in scan_tokens(text):
        if t.kind == "comma" and t.depth == 0:
            items.append(text[last : t.start])
            last = t.end
    items.append(text[last:])
    return [i.strip() for i in items if i.strip()]


def statement_spans(text: str) -> list[tuple[int, int]]:
    """Locate each SAS statement in text by start and end offset.

    Comments are not words, so they never start a statement. Statements holding
    nothing but whitespace or semicolons are left out.

    Args:
        text: SAS code made of whole statements.

    Returns:
        A (start, end) pair for each non-empty statement, from its first word
        to just past its ending semicolon.
    """
    code = blank_comments(text, statement_start=True)
    spans: list[tuple[int, int]] = []
    last = 0
    for t in scan_tokens(code):
        if t.kind == "semi" and t.depth <= 0:
            spans.append((last, t.end))
            last = t.end
    spans.append((last, len(code)))
    return [
        (start + len(code[start:end]) - len(code[start:end].lstrip()), end)
        for start, end in spans
        if code[start:end].strip(" \t\r\n;")
    ]


def closing_paren(text: str, open_at: int) -> int | None:
    """Find the closing parenthesis for the one at a given offset.

    Args:
        text: The SAS code holding the parenthesis.
        open_at: Offset of the opening parenthesis to match.

    Returns:
        Offset of the matching closing parenthesis, or None if the opening one
        is never closed.
    """
    depth = 0
    for t in scan_tokens(text[open_at:]):
        depth += (t.kind == "open") - (t.kind == "close")
        if not depth:
            return open_at + t.start
    return None


def _parse_slice(chunk: str) -> TableRef | None:
    """Read one harvested FROM slice as a table reference.

    Data set options pick rows or columns, and only RENAME changes a name, so a
    slice with a RENAME option is flagged rather than guessed. A three-part
    name is also flagged as unparseable. A slice that starts with a parenthesis
    is a derived table and is skipped, since its inner tables were already
    harvested by their own FROM context (F2).

    Args:
        chunk: One harvested [libref.]table [as alias] slice.

    Returns:
        The table reference, None for a derived table, or an unparseable marker
        when the name cannot be read safely.
    """
    chunk = blank_comments(chunk, statement_start=False).strip()
    if not chunk or chunk.startswith("("):
        return None
    named = re.match(r"[^\s(]+(?=\s*\()", chunk)
    if named:
        # Data set options pick rows or columns; only RENAME changes a name.
        close = closing_paren(chunk, chunk.index("(", named.end()))
        if close is None or re.search(
            r"\brename\s*=", chunk[named.end() : close], re.IGNORECASE
        ):
            return ("__UNPARSEABLE__", named.group(), None)
        chunk = f"{named.group()} {chunk[close + 1 :]}"
    parts = chunk.split()
    ref = parts[0]
    alias = None
    if len(parts) >= 3 and parts[1].lower() == "as":
        alias = parts[2]
    elif len(parts) >= 2 and parts[1].lower() != "as":
        alias = parts[1]
    if ref.startswith("&"):
        return (None, ref, alias)
    libref, _, table = ref.partition(".")
    if table:
        # A.B.C → table still contains a dot; three-part ref is unparseable.
        # Use sentinel so _build_sources can emit a Flag (flag-never-drop).
        if "." in table:
            return ("__UNPARSEABLE__", ref, alias)
        return (libref, table, alias)
    return (None, ref, alias)


def qualified_column_refs(buffer: str) -> dict[str, set[str]]:
    """Map each column name to the aliases that qualify it.

    Keys are lowercase. FROM-clause lib.table refs also land here, since they
    are dotted too. Callers only read specific column names, so this collision
    is harmless unless a column shares its name with a table.

    Args:
        buffer: The SAS code to search.

    Returns:
        Map of lowercase column name to the set of qualifier aliases seen with
        it.
    """
    refs: dict[str, set[str]] = {}
    for kind, value, *_ in scan_tokens(buffer):
        if (
            kind == "ident"
            and value.count(".") == 1
            and not value.startswith("&")
        ):
            qual, col = value.split(".")
            refs.setdefault(col, set()).add(qual)
    return refs


def _opens_subquery(tokens: list[Token], i: int) -> bool:
    """Tell whether a parenthesis opens a select subquery.

    Args:
        tokens: Tokens from scan_tokens.
        i: Index of the paren token to check.

    Returns:
        True when the token after it is the word select.
    """
    return (
        i + 1 < len(tokens)
        and tokens[i + 1].kind == "ident"
        and tokens[i + 1].value == "select"
    )


def subquery_spans(text: str) -> list[tuple[int, int]]:
    """Find the outermost (select ...) spans in text.

    Args:
        text: The SAS code to search.

    Returns:
        List of (start, end) offsets of the text between each outermost
        subquery's parentheses.
    """
    tokens = scan_tokens(text)
    spans: list[tuple[int, int]] = []
    open_at: int | None = None
    for i, t in enumerate(tokens):
        if t.kind == "open" and open_at is None and _opens_subquery(tokens, i):
            open_at = t.depth
            start = t.end
        elif t.kind == "close" and open_at is not None and t.depth < open_at:
            spans.append((start, t.start))
            open_at = None
    return spans


def inline_views(text: str) -> list[tuple[int, int, str]]:
    """Find the subqueries the outermost FROM list names as views.

    A subquery elsewhere, such as a WHERE clause with in (select ...), is not a
    view and is left out. A word that is a FROM-clause keyword does not count
    as an alias.

    Args:
        text: The SAS code to search.

    Returns:
        List of (start, end, alias) for each view: the offsets of its query
        between the parentheses, and its alias.
    """
    tokens = scan_tokens(text)
    views: list[tuple[int, int, str]] = []
    for i, t in enumerate(tokens):
        if t.kind != "open" or t.depth != 1 or not _opens_subquery(tokens, i):
            continue
        prev = tokens[i - 1] if i else None
        if prev is None or not (
            (prev.kind == "ident" and prev.value in ("from", "join"))
            or (prev.kind == "comma" and prev.depth == 0)
        ):
            continue
        close = next(
            (c for c in tokens[i + 1 :] if c.kind == "close" and c.depth == 0),
            None,
        )
        if close is None:
            continue
        tail = text[close.end :]
        m = _VIEW_ALIAS.match(tail)
        if m and m.group(1).lower() not in _FROM_KEYWORDS:
            views.append((t.end, close.start, m.group(1)))
    return views


_VIEW_ALIAS = re.compile(r"\s*(?:as\s+)?(\w+)", re.IGNORECASE)
_FROM_KEYWORDS = frozenset(
    "where group having order on inner left right full cross natural "
    "join union intersect except outer".split()
)


def split_set_operations(query: str) -> list[str]:
    """Split a query into its SELECT branches at set operators.

    An OUTER before UNION stays with that operator. Modifiers after an
    operator, such as ALL or CORRESPONDING, stay with it too.

    Args:
        query: The SQL query text.

    Returns:
        Each branch, stripped of surrounding whitespace, in order.
    """
    branches: list[str] = []
    last = 0
    tokens = scan_tokens(query)
    for i, t in enumerate(tokens):
        if t.kind == "ident" and t.depth == 0 and t.value in _SET_OPS:
            # OUTER comes before its UNION, every other modifier after.
            outer = i > 0 and tokens[i - 1].value == "outer"
            branches.append(query[last : tokens[i - outer].start])
            j = i + 1
            while (
                j < len(tokens)
                and tokens[j].kind == "ident"
                and tokens[j].value in _SET_MODIFIERS
            ):
                j += 1
            last = tokens[j - 1].end
    branches.append(query[last:])
    return [b.strip() for b in branches]


_SET_OPS = frozenset(("union", "intersect", "except"))
_SET_MODIFIERS = frozenset(
    ("all", "distinct", "corr", "corresponding", "outer")
)


def _group_inner(chunk: str) -> str | None:
    """Return the inside of a parenthesised join group, or None.

    A group is a parenthesis that opens a table list with no select after it.
    What trails its closing parenthesis, such as as x, is dropped.

    Args:
        chunk: One comma-separated slice of a FROM list.

    Returns:
        The text between the group's parentheses, or None when the chunk is not
        a join group.
    """
    chunk = blank_comments(chunk, statement_start=False)
    tokens = scan_tokens(chunk, statement_start=False)
    if not tokens or tokens[0].start != 0 or tokens[0].kind != "open":
        return None
    if _opens_subquery(tokens, 0):
        return None
    for tok in tokens:
        if tok.kind == "close" and tok.depth == 0:
            return chunk[1 : tok.start]
    return chunk[1:]


def extract_sql_tables(buffer: str) -> list[TableRef]:
    """List every table read by FROM or JOIN clauses.

    Comma-joins and nested queries are included.

    Args:
        buffer: The SQL or SAS code to scan.

    Returns:
        All table references found, nested ones included.
    """
    return [ref for ref, _ in extract_scoped_tables(buffer)]


def extract_scoped_tables(
    buffer: str, *, group: bool = False, outer: bool = True
) -> list[tuple[TableRef, bool]]:
    """List FROM and JOIN table refs, flagged by outermost query.

    Refs from a parenthesised subquery are flagged False, so callers can tell
    the outer query's tables apart from nested ones.

    Args:
        buffer: The SQL or SAS code to scan.
        group: True when buffer is the inside of a join group, one table list.
            Only its own refs are returned, since the enclosing scan harvests
            its subqueries.
        outer: Whether buffer is in the outermost query; False inside a
            subquery.

    Returns:
        Pairs of (table ref, True when the outermost query names it).
    """
    buffer = blank_comments(buffer, statement_start=False)
    if group:
        buffer = "from " + buffer
    refs: list[tuple[TableRef, bool]] = []
    stack: list[dict] = []  # each: {kind, depth, list_start, commas}

    def close_top(end_idx: int) -> None:
        """Close the innermost FROM context and record its tables.

        Nothing is recorded when the context has no table list, or when it is
        nested inside a join group being scanned on its own. Each
        comma-separated item becomes a table ref, or is expanded when it is a
        join group.

        Args:
            end_idx: Offset where the context's table list ends.
        """
        ctx = stack.pop()
        if ctx["list_start"] is None or (group and ctx["depth"] > 0):
            return
        bounds = [ctx["list_start"], *ctx["commas"], end_idx]
        for idx in range(len(bounds) - 1):
            lo = bounds[idx] + (1 if idx > 0 else 0)
            chunk = buffer[lo : bounds[idx + 1]].strip()
            inner = _group_inner(chunk)
            if inner is not None:
                refs.extend(
                    extract_scoped_tables(
                        inner, group=True, outer=ctx["outer"]
                    )
                )
                continue
            ref = _parse_slice(chunk)
            if ref is not None:
                refs.append((ref, ctx["outer"]))

    tokens = scan_tokens(buffer, statement_start=False)
    opens: list[bool] = []  # per open paren: does a subquery start there
    for idx, (kind, value, start, end, depth) in enumerate(tokens):
        if kind == "open":
            opens.append(_opens_subquery(tokens, idx))
        elif kind == "close" and opens:
            opens.pop()
        if kind == "ident":
            if value in ("from", "join") and opens and not opens[-1]:
                pass  # inside a join group: its own scan reads this list
            elif value in ("from", "join"):
                # A JOIN ends the preceding table list before starting its own;
                # its own table+alias are harvested when its terminator (on /
                # where / next join / ;) closes it, so the alias is kept.
                if value == "join" and stack and stack[-1]["depth"] == depth:
                    close_top(start)
                stack.append(
                    {
                        "kind": value,
                        "depth": depth,
                        "outer": outer and not any(opens),
                        "list_start": None,
                        "commas": [],
                    }
                )
            elif value in _TABLE_LIST_END and stack:
                if stack[-1]["depth"] == depth:
                    close_top(start)
            elif stack:
                top = stack[-1]
                if top["depth"] == depth and top["list_start"] is None:
                    top["list_start"] = start
        elif kind == "open":
            if stack:
                top = stack[-1]
                if top["depth"] == depth - 1 and top["list_start"] is None:
                    top["list_start"] = start
        elif kind == "close":
            while stack and stack[-1]["depth"] > depth:
                close_top(start)
        elif kind == "comma":
            if stack:
                top = stack[-1]
                if top["kind"] == "from" and top["depth"] == depth:
                    top["commas"].append(start)
        elif kind == "semi":
            while stack:
                close_top(start)

    while stack:
        close_top(len(buffer))
    return refs
