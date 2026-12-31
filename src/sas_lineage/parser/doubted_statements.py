"""Which columns of a step a doubtful macro value reaches.

The question is asked of the statements the value was filled into
(`Statement.doubted`), so the reader can tell which columns a doubt may
touch and which only choose rows.
"""

import re
from collections.abc import Collection, Iterator
from typing import NamedTuple

from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.translator.steps import Statement
from sas_lineage.translator.sysfunc_text import BESIDE_HOPS

_QUOTED = re.compile(r"""'[^']*'|"[^"]*\"""")
# `x = ...` or `x + ...`, perhaps behind `if ... then`, `else` or `when`
_ASSIGNS = re.compile(
    r"\s*(?:(?:if\b.*?\bthen|else|when\s*\([^)]*\)|otherwise)\s+)*"
    r"(?!(?:if|do|end)\b)([A-Za-z_]\w*)\s*(?:=|\+)",
    re.I | re.S,
)
_UNDER_IF = re.compile(r"\s*(?:(else)\b)?\s*", re.I)
_IF_THEN = re.compile(r"if\b(.*?)\bthen\b\s*", re.I | re.S)
_OPENS = re.compile(r"(?:do|select)\b(?!\s*=)", re.I)
_END = re.compile(r"end\b(?!\s*=)", re.I)
_ELEMENT = re.compile(r"[A-Za-z_]\w*\s*(?:\{[^}]*\}|\[[^]]*\])\s*=")
# `select (x);` and `select;` open a block of a DATA step
_QUERY = re.compile(
    r"\s*(?:create|insert|update|delete|select(?!\s*(?:;|\([^;]*\)\s*;)))\b",
    re.I,
)
_SELECT = re.compile(r"\bselect\b(?:\s+distinct\b)?", re.I)
_MODIFIERS = re.compile(r"(?:\s+(?:format|informat|length|label)\s*=\s*\S+)+$")
_LABEL_OPTION = r"\blabel\s*=\s*_+"
_WHERE_OPTION = r"\bwhere\s*=\s*(?=\()"
# A column may be called `on` or `where`: outside a query the words count
# only at the start of a statement.
_SQL_FILTER = re.compile(
    rf"{_WHERE_OPTION}|(?<!\.)(?<!\bas )\b(?:where|having|on)\b(?!\s*=)",
    re.I,
)
_STEP_FILTER = re.compile(
    rf"{_WHERE_OPTION}|^\s*where\b(?!\s*[=+])"
    r"|^\s*(?:else\s+)?if\b(?!.*\bthen\b)"
    r"|^\s*(?:else\s+)?if\b(?=.*\bthen\s+(?:delete|output(?:\s+[\w.]+)*)\s*;?\s*$)",
    re.I | re.S,
)
# No value of a row comes from these; BY orders or matches rows.
_SAYS = re.compile(
    r"\s*(?:by|label|format|informat|attrib|put|title\d*|footnote\d*)\b(?!\s*[=+])",
    re.I,
)
_FILTER_ENDS = re.compile(
    r"\b(?:group|order|having|union|except|intersect|outer"
    r"|(?:(?:left|right|full|inner|cross|natural)\s+)*join)\b|;",
    re.I,
)
# What stands before and after a text that is a condition of its own, not a
# value compared with one. A bracket behind a name holds arguments or a list.
_CONDITION_NEXT = re.compile(
    r"(?:^|\b(?:and|or|not|where|having|on|if|where\s*=)|(?<!\|)\||[&^~])"
    r"[\s(]*$",
    re.I,
)
_BETWEEN = re.compile(r"\bbetween\b(?:(?!\band\b).)*\band[\s(]*$", re.I | re.S)
_CONDITION_OVER = re.compile(
    r"_+(?:\s*(?:$|[);&]|\|(?!\|)|(?:and|or|where|then)\b)|\s+__)", re.I
)
_ALIAS = re.compile(r"(?:\bas\s+|^(?:\w+\.)?|\s)([A-Za-z_]\w*)$", re.I)


class _Blocks:
    """Track the IF conditions each statement of a DATA step stands under.

    The statements are read one at a time, in order, so the blocks open at
    each one are known.
    """

    def __init__(self) -> None:
        """Start with no open block and no ELSE to come.

        The first statement of a step is read with nothing before it.
        """
        self.open: list[tuple[set[str], set[str]]] = []
        """Per open block: the words over it, and those its ELSE is under."""
        self.chain: set[str] = set()
        """The words an ELSE coming next is under."""

    def read(self, bare: str) -> tuple[set[str], str]:
        """Read the IF and ELSE words of one statement and update the blocks.

        The words of the enclosing blocks count too, since a statement
        inside an IF is under that IF as well. Blocks are tracked so that
        an ELSE after a DO block is read against the right IF.

        Args:
            bare: The statement text, with comments and quoted text masked.

        Returns:
            The words of every condition the statement stands under, and
            the statement with its IF and ELSE removed.
        """
        if not bare.strip():
            return set(), ""
        head = _UNDER_IF.match(bare)
        own = set(self.chain) if head.group(1) else set()
        at = head.end()
        while found := _IF_THEN.match(bare, at):
            own |= set(re.findall(r"\w+", found.group(1).lower()))
            at = found.end()
        body = bare[at:]
        over = own | (self.open[-1][0] if self.open else set())
        self.chain = own
        if _OPENS.match(body):
            self.open.append((over, own))
            self.chain = set()
        elif _END.match(body):
            self.chain = self.open.pop()[1] if self.open else set()
        return over, body


class Doubts(NamedTuple):
    """The doubts of a step, sorted by the columns they may reach.

    Attributes:
        everywhere: Doubts that may reach any column of the step.
        columns: Doubts by the column they reach, in lower case.
    """

    everywhere: list[str]
    """For every column of the step."""
    columns: dict[str, list[str]]
    """By column name in lower case."""


def doubts_of(
    statements: tuple[Statement, ...], names: Collection[str]
) -> Doubts:
    """Sort the doubts of the statements by the columns they may reach.

    A doubt reaches a column when the statement assigns that column, or
    when a temporary it is read into is read by a later column. Doubts that
    only choose rows, or reach a column nothing writes, are left out.

    Args:
        statements: The statements of the step, in order.
        names: The columns the step writes, in lower case.

    Returns:
        The doubts that may reach any column, and those by column.
    """
    found = Doubts([], {})
    blocks = _Blocks()
    items = [item for s in statements for item in _items(s, blocks)]
    tainted: dict[str, list[str]] = {}
    for at, (target, words, whys, temporary) in enumerate(items):
        whys = whys + [w for n in words for w in tainted.get(n, ())]
        if target is None:
            found.everywhere.extend(whys)
            continue
        if not whys:
            continue
        tainted.setdefault(target, []).extend(whys)
        if target in names:
            found.columns.setdefault(target, []).extend(whys)
        elif temporary and not any(
            target in later for _, later, *_ in items[at + 1 :]
        ):
            found.everywhere.extend(whys)
    return found


def _items(
    statement: Statement, blocks: _Blocks
) -> Iterator[tuple[str | None, set[str], list[str], bool]]:
    """Read one statement into the columns it assigns and its doubts.

    A temporary nothing reads by name may still reach any column, so the
    last flag says the target may be one.

    Args:
        statement: The statement to read.
        blocks: The IF blocks open before this statement.

    Yields:
        `(target, words read, doubts, may be a temporary)` for each column
        the statement assigns. The target is None for doubts that may reach
        any column.
    """
    text = blank_comments(statement.text, statement_start=True)
    # the same length, so `doubted` offsets still point into it
    bare = _QUOTED.sub(lambda m: "_" * len(m.group()), text)
    if _SAYS.match(bare):
        return
    filters = list(_filters(bare))
    doubted = [
        (at, why)
        for at, why in statement.doubted
        # said of the whole step by the reader, filters too
        if why not in BESIDE_HOPS
        and (
            _is_condition(bare, at, filters)
            or not any(start <= at < end for start, end in filters)
        )
    ]
    if not _QUERY.match(bare):
        # a query is traced into the table the list is read from
        doubted += [
            (at, why)
            for at, why in statement.listed
            if not any(start <= at < end for start, end in filters)
        ]
    if _QUERY.match(bare):
        yield from _selected(bare, doubted)
        return
    over, body = blocks.read(bare)
    found = _ASSIGNS.match(bare)
    whys = [why for _, why in doubted]
    if not found:
        # an element may be any column, so the condition over it may too
        yield None, over if _ELEMENT.match(body) else set(), whys, False
        return
    target = found.group(1).lower()
    words = set(re.findall(r"\w+", bare[found.end() :].lower()))
    yield target, words | over, whys, True


def _is_condition(bare: str, at: int, filters: list[tuple[int, int]]) -> bool:
    """Whether a doubt is a whole condition of a filter.

    Such a condition may name any column, so its doubt must not be dropped
    as a row choice.

    Args:
        bare: The statement text, with comments and quoted text masked.
        at: The offset of the doubt, a masked literal, in `bare`.
        filters: The spans of the filter conditions in `bare`.

    Returns:
        True if the doubt is a whole condition of one of the filters.
    """
    return any(
        start <= at < end
        and _CONDITION_NEXT.search(bare[start:at])
        and not _BETWEEN.search(bare[start:at])
        and _CONDITION_OVER.match(bare[at:end])
        for start, end in filters
    )


def _filters(bare: str) -> Iterator[tuple[int, int]]:
    """Find the spans of conditions that only choose rows.

    A doubt inside such a span does not change which column a value comes
    from.

    Args:
        bare: The statement text, with comments and quoted text masked.

    Yields:
        `(start, end)` offsets in `bare` of each row-choosing condition.
    """
    for found in re.finditer(_LABEL_OPTION, bare, re.I):
        yield found.span()
    pattern = _SQL_FILTER if _QUERY.match(bare) else _STEP_FILTER
    for found in pattern.finditer(bare):
        depth = 0
        for at in range(found.end(), len(bare)):
            if bare[at] == "(":
                depth += 1
            elif bare[at] == ")":
                depth -= 1
                if depth < 0 or (not depth and "=" in found.group()):
                    break
            elif not depth and _FILTER_ENDS.match(bare, at):
                break
        else:
            at = len(bare)
        yield found.start(), at


def _selected(
    bare: str, doubted: list[tuple[int, str]]
) -> Iterator[tuple[str | None, set[str], list[str], bool]]:
    """Read a query into the columns its select list names.

    Each column of the select list takes the doubts inside its own text.
    Doubts behind a column with no alias may be any column, so they are
    left for the step as a whole.

    Args:
        bare: The query text, with comments and quoted text masked.
        doubted: `(offset, why)` of each doubt the query may reach.

    Yields:
        `(column, words read, doubts, may be a temporary)` for each column
        of the select list with an alias, then the doubts left over with a
        target of None.
    """
    head = _SELECT.search(bare)
    spans = []
    if head:
        depth, start = 0, head.end()
        for at in re.finditer(r"[(),;]|\bfrom\b", bare[start:], re.I):
            token, here = at.group().lower(), head.end() + at.start()
            if token == "(":
                depth += 1
            elif token == ")":
                depth -= 1
            elif not depth:
                spans.append((start, here))
                start = here + 1
                if token != ",":
                    break
    left = dict(enumerate(doubted))
    for start, end in spans:
        item = _MODIFIERS.sub("", bare[start:end].strip())
        alias = _ALIAS.search(item)
        if not alias:
            continue
        # an unknown text behind the column is no alias: it may be anything
        last = start + bare[start:end].index(item) + alias.start(1)
        if any(at == last for at, _ in left.values()):
            continue
        inside = [i for i, (at, _) in left.items() if start <= at < end]
        whys = [left.pop(i)[1] for i in inside]
        words = set(re.findall(r"\bcalculated\s+(\w+)", item.lower()))
        yield alias.group(1).lower(), words, whys, False
    yield None, set(), [why for _, why in left.values()], False
