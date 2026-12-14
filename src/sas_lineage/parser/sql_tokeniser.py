"""
Stdlib PROC SQL tokeniser.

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
from typing import NamedTuple

# Dotted so a qualified ref (LIB.TBL, a.col) is one token, not three.
_IDENT = re.compile(r"[A-Za-z_][\w.]*")
_MACRO = re.compile(r"&\w+")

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
    kind: str  # ident | open | close | comma | semi
    value: str  # lowercased for idents/macros; literal for punctuation
    start: int
    end: int
    depth: int


def _skip_string(buf: str, i: int, quote: str) -> int:
    """Return the index just past the closing quote, treating doubled
    quotes ('' / "") as an escaped quote, not a terminator."""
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


def _blank_run(text: str) -> str:
    return re.sub(r"[^\n]", " ", text)


def blank_comments(
    text: str,
    *,
    statement_start: bool = False,
    macro_call_ends_statement: bool = False,
) -> str:
    """Same-length copy of ``text`` with every SAS comment blanked.

    The one comment rule. ``/* */`` comments are recognised anywhere outside
    a string (an unterminated one runs to the end); ``* ...;`` and
    ``%* ...;`` comments only where a statement starts: after a ``;``, and
    at the start of ``text`` when ``statement_start`` (the caller holds
    whole statements). ``%*`` is also a comment at the start of a line.
    Comments keep their newlines, so offsets and line numbers are unchanged.

    The default treats ``text`` as a fragment, where a leading ``*`` is
    ``select *`` or multiplication. ``macro_call_ends_statement`` also
    starts a statement after a statement that is only a macro call (no
    ``;`` needed), not after one inside an open statement; only whole SAS
    source (the builder) may assume that.
    """
    out: list[str] = []
    i, n = 0, len(text)
    at_start = statement_start
    line_start = 0  # index in ``out`` of the current line
    stmt_start = 0  # index in ``out`` just past the last ``;``
    while i < n:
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
    """Single L→R scan: skip strings and comments (see ``blank_comments``),
    track paren depth, emit tokens."""
    buffer = blank_comments(buffer, statement_start=statement_start)
    tokens: list[Token] = []
    i, n, depth = 0, len(buffer), 0
    while i < n:
        c = buffer[i]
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
    return tokens


def statement_end(text: str) -> int:
    """Offset of the depth-0 ``;`` that ends the statement, else the length.

    ``text`` begins inside the statement. A ``;`` in a string or a
    parenthesis does not end it.
    """
    for t in scan_tokens(text, statement_start=False):
        if t.depth == 0 and t.kind == "semi":
            return t.start
    return len(text)


def _parse_slice(chunk: str) -> TableRef | None:
    """Parse a harvested ``[libref.]table [as alias]`` slice into a TableRef.

    A slice that starts with ``(`` is a derived table. Skip it; its inner
    tables were already harvested by their own FROM context (F2).
    """
    chunk = blank_comments(chunk, statement_start=False).strip()
    if not chunk or chunk.startswith("("):
        return None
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
    """Map lowercase column name → qualifier aliases seen as ``alias.col``.

    FROM-clause ``lib.table`` refs also land here (they are dotted idents
    too); callers only consult specific column names, so the collision is
    harmless unless a column shares its name with a table.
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
    """Does the paren token at ``i`` open a ``(select`` subquery?"""
    return (
        i + 1 < len(tokens)
        and tokens[i + 1].kind == "ident"
        and tokens[i + 1].value == "select"
    )


def subquery_spans(text: str) -> list[tuple[int, int]]:
    """Outermost ``(select ...)`` spans of ``text``, as the offsets of the
    text between the parentheses."""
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
    """Each ``(select ...) [as] alias`` the outermost FROM list of
    ``text`` names, as (start, end, alias) with the offsets of the query
    between the parentheses.

    A subquery elsewhere (a WHERE ``in (select ...)``) is not a view.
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
    """The SELECT branches of ``query``, split at depth-0 UNION,
    INTERSECT and EXCEPT (with their ALL / CORRESPONDING modifiers)."""
    branches: list[str] = []
    last = 0
    tokens = scan_tokens(query)
    for i, t in enumerate(tokens):
        if t.kind == "ident" and t.depth == 0 and t.value in _SET_OPS:
            branches.append(query[last : t.start])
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
    """The text inside a parenthesised join group, else None.

    A group opens a table list with ``(`` that no ``select`` follows; what
    trails its closing paren (``as x``) is dropped.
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
    """Harvest every FROM/JOIN table ref: comma-joins and nested included."""
    return [ref for ref, _ in extract_scoped_tables(buffer)]


def extract_scoped_tables(
    buffer: str, *, group: bool = False, outer: bool = True
) -> list[tuple[TableRef, bool]]:
    """Each FROM/JOIN table ref, flagged True when the outermost query
    (not a parenthesised subquery) names it.

    ``group``: ``buffer`` is the inside of a join group, one table list;
    only its own refs are returned, as its subqueries are harvested by
    the enclosing scan.
    """
    buffer = blank_comments(buffer, statement_start=False)
    if group:
        buffer = "from " + buffer
    refs: list[tuple[TableRef, bool]] = []
    stack: list[dict] = []  # each: {kind, depth, list_start, commas}

    def close_top(end_idx: int) -> None:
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
