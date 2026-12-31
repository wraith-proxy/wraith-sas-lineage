"""Formats written with PROC FORMAT, and `put` through one of them.

A program's own `value` statements are read once, before its blocks. A
format it defines becomes a `CASE`. One it never defines is looked up in the
shared catalogue, the seed `sas_formats` in the layout `proc format
cntlout=` exports; one built with `cntlin=` is looked up in that table. The
two lookups are the same query over a table: only which table differs.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sas_lineage.translator.statements import Statement

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from sqlglot import exp

from sas_lineage.secrets import cut
from sas_lineage.translator.refused import Refused
from sas_lineage.translator.statements import split_blocks
from sas_lineage.translator.steps import library_of
from sas_lineage.translator.tokens import lex

MACRO = "format_lookup"
LOW, HIGH, OTHER, MISSING = "low", "high", "other", "missing"
TOKEN = re.compile(
    r"""\s*(?:
      (?P<str>'(?:[^']|'')*'|"(?:[^"]|"")*")
      |(?P<num>\d+\.?\d*|\.\d+)
      |(?P<word>\$?[A-Za-z_]\w*)
      |(?P<dot>\.)
      |(?P<sym>[-<=,()])
    )""",
    re.VERBOSE,
)
CNTLIN = re.compile(r"\bcntlin\s*=\s*([^\s;]+)", re.IGNORECASE)
BUILT_IN = {
    "best", "comma", "commax", "dollar", "dollarx", "percent", "percentn",
    "z", "hex", "octal", "binary", "roman", "worddate", "worddatx",
    "weekdate", "weekdatx", "wordf", "words", "monname", "downame",
    "date", "datetime", "time", "timeampm", "mmddyy", "ddmmyy", "yymmdd",
    "monyy", "mmyy", "yymm", "year", "qtr", "yyq", "julian", "weekv",
    "e8601da", "e8601dt", "nldate", "char", "upcase", "varying", "quote",
    "ascii", "ebcdic", "f", "e", "pvalue", "negparen", "numx", "ndate",
}  # fmt: skip


@dataclass(frozen=True)
class Item:
    """One range of a `value` statement, from `lo` to `hi`.

    Each of `lo` and `hi` is a number or text typed in, or one of `low`,
    `high`, `other` or `missing`.
    """

    lo: object
    hi: object
    lo_excl: bool
    hi_excl: bool
    label: str


@dataclass(frozen=True)
class Format:
    """A format's name, whether it is for text, and its ranges."""

    name: str
    char: bool
    items: tuple[Item, ...]


@dataclass
class Catalogue:
    """What the program defines: a Format, or why one cannot be read.

    A name is defined with both its sorts of kind under `(NAME, char)`.
    """

    defined: dict[tuple[str, bool], Format | str] = field(default_factory=dict)
    cntlin: set[tuple[str, str]] = field(default_factory=set)
    cntlin_columns: dict[tuple[str, str], tuple[str, ...] | None] = field(
        default_factory=dict
    )
    unread: str = ""


_catalogue: ContextVar[Catalogue] = ContextVar(
    "format_catalogue", default=Catalogue()
)


def current() -> Catalogue:
    """Gives the formats of the program being read.

    Returns:
        The catalogue of the innermost program_formats block.
    """
    return _catalogue.get()


@contextmanager
def program_formats(statements: Iterable[Statement]) -> Iterator[Catalogue]:
    """Holds a program's formats while the program is read.

    The formats are those its proc format blocks define, wherever in the
    program they sit.

    Args:
        statements: The program's statements, in order.

    Yields:
        The catalogue of the formats the program defines.
    """
    found = read_catalogue(statements)
    token = _catalogue.set(found)
    try:
        yield found
    finally:
        _catalogue.reset(token)


def read_catalogue(statements: Iterable[Statement]) -> Catalogue:
    """Reads the formats a program's proc format blocks define.

    A CNTLIN= option names a lookup table; one with data set options is marked
    as unread.

    Args:
        statements: The program's statements, in order.

    Returns:
        The formats, lookup tables and any unread CNTLIN source found.
    """
    found = Catalogue()
    for block in split_blocks(list(statements)):
        if block.kind != "proc format":
            continue
        header, *rest = block.statements
        for hit in CNTLIN.finditer(_clean(header.text)):
            where = hit.group(1)
            if "(" in where:
                found.unread = f"cntlin={where}, which has data set options"
                continue
            library, _, name = where.rpartition(".")
            found.cntlin.add((library_of(library), name.lower()))
        for statement in rest:
            _define(found, statement.text)
    return found


def _define(found: Catalogue, text: str) -> None:
    """Records the format one value or picture statement defines.

    Args:
        found: The catalogue the format is recorded in.
        text: The text of one statement of a proc format block.
    """
    words = _clean(text).split(None, 2)
    if len(words) < 2 or words[0].lower() not in {
        "value",
        "invalue",
        "picture",
    }:
        return
    kind = words[0].lower()
    name = words[1].split("(")[0].rstrip(";")
    char = name.startswith("$") if kind != "invalue" else False
    key = (name.lstrip("$").upper(), char)
    if kind == "invalue":
        return
    if kind == "picture":
        found.defined[key] = f"the picture format {name}"
        return
    try:
        made: Format | str = parse_value(_clean(text))
    except Refused as why:
        made = str(why)
    before = found.defined.get(key)
    if before is not None and before != made:
        found.defined[key] = (
            f"the format {name}, which the program defines more than once, "
            "differently"
        )
    else:
        found.defined[key] = made


def _clean(text: str) -> str:
    """Returns text with comments and extra spacing removed.

    Args:
        text: The SAS text to clean.

    Returns:
        The text with hidden tokens replaced by spaces, then stripped.
    """
    return "".join(
        " " if t.hidden and t.kind != "WS" else t.text for t in lex(text)
    ).strip()


def tokens(text: str) -> list[tuple[str, str]]:
    """Splits a value statement into typed tokens.

    A trailing semicolon is dropped before splitting.

    Args:
        text: The text of one value statement.

    Returns:
        The (kind, text) pairs of the tokens, in order.

    Raises:
        Refused: A part of the text that is not part of a value statement.
    """
    out, pos = [], 0
    body = text.rstrip().rstrip(";")
    while pos < len(body) and body[pos:].strip():
        found = TOKEN.match(body, pos)
        if not found:
            raise Refused(
                f"`{cut(body[pos:].strip(), 20)}` in a value statement"
            )
        out.append((found.lastgroup, found.group(found.lastgroup)))
        pos = found.end()
    return out


class _Reader:
    """Reads the tokens of a value statement from left to right.

    It keeps its position and whether the format labels text, and refuses what
    it cannot read with certainty.
    """

    def __init__(self, toks: list[tuple[str, str]], char: bool) -> None:
        """Sets up a reader over the tokens of one value statement.

        Args:
            toks: Tokens of one value statement, as (kind, text) pairs in
                source order.
            char: True when the format is a character format, False when it is
                numeric.
        """
        self.toks, self.pos, self.char = toks, 0, char

    def peek(self, text: str | None = None) -> bool:
        """Tells whether the next token exists and matches text.

        Args:
            text: Token text to match, or None to test only for a next token.

        Returns:
            True if a token remains and, when text is given, its text equals
            text.
        """
        if self.pos >= len(self.toks):
            return False
        return text is None or self.toks[self.pos][1] == text

    def take(self) -> tuple[str, str]:
        """Consumes and returns the next token.

        Returns:
            The next token as a (kind, text) pair.

        Raises:
            Refused: if the value statement has no tokens left.
        """
        if self.pos >= len(self.toks):
            raise Refused("a value statement that ends too soon")
        self.pos += 1
        return self.toks[self.pos - 1]

    def expect(self, text: str) -> None:
        """Consumes the next token, which must be text.

        Args:
            text: Token text that must come next in the statement.

        Raises:
            Refused: if the next token does not match text.
        """
        if not self.peek(text):
            raise Refused("a value statement that is not `range = label`")
        self.pos += 1

    def bound(self) -> object:
        """Reads one range bound and returns its value.

        Words LOW, HIGH and OTHER stand for the open and catch-all ends of a
        format, so they are returned as keywords rather than values.

        Returns:
            The bound as unescaped text for a character format, a float for a
            number, MISSING for a dot, or the lowercase keyword LOW, HIGH or
            OTHER.

        Raises:
            Refused: if the bound's type does not fit the format, a minus sign
                is not followed by a number, or the word is not a known
                keyword.
        """
        kind, text = self.take()
        if kind == "str":
            if not self.char:
                raise Refused("a text in the ranges of a number format")
            return text[1:-1].replace(text[0] * 2, text[0])
        if kind == "dot":
            return MISSING
        if kind == "num" or text == "-":
            if self.char:
                raise Refused("a number in the ranges of a text format")
            if text == "-":
                kind, digits = self.take()
                if kind != "num":
                    raise Refused("a range that is not a number")
                return -float(digits)
            return float(text)
        if kind == "word" and text.lower() in {LOW, HIGH, OTHER}:
            return text.lower()
        raise Refused(f"`{text}` in the ranges of a value statement")

    def range(self) -> tuple:
        """Reads one range, a single bound or a low-high pair.

        A `<` before a bound excludes that end of the range. A single value
        gives the same low and high bound with neither end excluded.

        Returns:
            A tuple (lo, hi, lo_excl, hi_excl) of the two bounds and whether
            each end is excluded.

        Raises:
            Refused: if a bound sits at an end it cannot take, such as HIGH as
                a low bound, or MISSING or OTHER at either end.
        """
        lo = self.bound()
        lo_excl = hi_excl = False
        if self.peek("<"):
            self.pos += 1
            lo_excl = True
            self.expect("-")
        elif self.peek("-"):
            self.pos += 1
        else:
            return lo, lo, False, False
        if self.peek("<"):
            self.pos += 1
            hi_excl = True
        hi = self.bound()
        if lo in (HIGH, OTHER, MISSING) or hi in (LOW, OTHER, MISSING):
            raise Refused("a range that is not low to high")
        return lo, hi, lo_excl, hi_excl


def parse_value(text: str) -> Format:
    """Parses a value statement into a format.

    Options other than notsorted are refused, since they may change the labels
    or their length.

    Args:
        text: The text of one value statement.

    Returns:
        The format the statement defines.

    Raises:
        Refused: The statement is not one the translator reads with certainty.
    """
    toks = tokens(text)
    name = toks[1][1]
    char = name.startswith("$")
    reader = _Reader(toks, char)
    reader.pos = 2
    if reader.peek("("):
        reader.pos += 1
        while not reader.peek(")"):
            _, word = reader.take()
            if word.lower() != "notsorted":
                raise Refused(
                    f"the option {word} of the value statement of {name}, "
                    "which may change the labels or their length"
                )
        reader.pos += 1
    items: list[Item] = []
    while reader.pos < len(toks):
        ranges = [reader.range()]
        while reader.peek(","):
            reader.pos += 1
            ranges.append(reader.range())
        reader.expect("=")
        kind, label = reader.take()
        if kind != "str":
            raise Refused(f"a label of {name} that is not a text typed in")
        label = label[1:-1].replace(label[0] * 2, label[0])
        items += [Item(*r, label) for r in ranges]
    if not items:
        raise Refused(f"the format {name} has no ranges")
    made = Format(name.lstrip("$").upper(), char, tuple(items))
    _check_overlap(made)
    return made


def _key(bound: object) -> tuple:
    """Orders a range bound: low, then values, then high.

    Args:
        bound: A range bound: LOW, HIGH, or a value.

    Returns:
        A tuple that sorts LOW first, HIGH last, and values between.
    """
    if bound == LOW:
        return (0,)
    if bound == HIGH:
        return (2,)
    return (1, bound)


def _check_overlap(fmt: Format) -> None:
    """Refuses a format where one value would get several labels.

    SAS itself refuses overlapping ranges unless the format is multilabel.

    Args:
        fmt: The format to check.

    Raises:
        Refused: Two ranges overlap, or OTHER or MISSING has more than one
            label.
    """
    seen = [i for i in fmt.items if i.lo not in (OTHER, MISSING)]
    for others in (OTHER, MISSING):
        if sum(i.lo == others for i in fmt.items) > 1:
            raise Refused(
                f"the format {fmt.name} gives {others} more than one label"
            )
    for n, a in enumerate(seen):
        for b in seen[n + 1 :]:
            lo = max((_key(a.lo), not a.lo_excl), (_key(b.lo), not b.lo_excl))
            lo_in = all(
                inc
                for key, inc in (
                    (_key(a.lo), not a.lo_excl),
                    (_key(b.lo), not b.lo_excl),
                )
                if key == lo[0]
            )
            hi = min((_key(a.hi), a.hi_excl), (_key(b.hi), b.hi_excl))
            hi_in = all(
                not exc
                for key, exc in (
                    (_key(a.hi), a.hi_excl),
                    (_key(b.hi), b.hi_excl),
                )
                if key == hi[0]
            )
            if lo[0] < hi[0] or (lo[0] == hi[0] and lo_in and hi_in):
                raise Refused(
                    f"the format {fmt.name} gives one value several labels"
                )


def is_user_format(shown: str) -> bool:
    """Tells a user-defined format from a built-in one.

    Matches name. or $name. with no width. A name ending in a number is a SAS
    format with a width.

    Args:
        shown: The format as written, such as name. or $name.

    Returns:
        True when shown has the shape of a user format and is not built in.
    """
    found = re.fullmatch(r"\$?([a-z_][a-z_]*)\.", shown, re.IGNORECASE)
    return bool(found) and found.group(1).lower() not in BUILT_IN


def width_of(shown: str) -> str | None:
    """Gives the name of a user format written with a width.

    For name8. this gives name.

    Args:
        shown: The format as written, such as name8.

    Returns:
        The format name without its width, or None when it is not a user format
        given a width.
    """
    found = re.fullmatch(r"\$?([a-z_][a-z_]*)(\d+)\.\d*", shown, re.I)
    if found and found.group(1).lower() not in BUILT_IN:
        return found.group(1)
    return None


@dataclass(frozen=True)
class Lookup:
    """A format found in a table: the catalogue seed or a `cntlin=` table.

    It holds the columns it is known to have. `table` is None for the catalogue
    seed.
    """

    name: str
    char: bool
    table: tuple[str, str] | None
    columns: tuple[str, ...] | None


def resolve(shown: str) -> Format | Lookup:
    """Finds what put reads its labels from.

    Labels come from a format the program defines, or from the one lookup table
    the program builds, if any.

    Args:
        shown: The format as written in the put call.

    Returns:
        The format the program defines, or a lookup on the one table it reads.

    Raises:
        Refused: The format is defined in a way not translated, or the program
            builds lookups from more than one table or has unread CNTLIN
            sources.
    """
    char = shown.startswith("$")
    name = shown.rstrip(".").lstrip("$").upper()
    found = current()
    fmt = found.defined.get((name, char))
    if isinstance(fmt, str):
        raise Refused(f"put with {fmt}, which is not translated")
    if isinstance(fmt, Format):
        return fmt
    if found.unread:
        raise Refused(f"put with {shown}, and the program has {found.unread}")
    if len(found.cntlin) > 1:
        raise Refused(
            f"put with {shown}, and the program builds formats from "
            "more than one table"
        )
    for key in found.cntlin:
        return Lookup(name, char, key, found.cntlin_columns.get(key))
    return Lookup(name, char, None, None)


def _text(value: str) -> exp.Expression:
    """Makes a SQL text literal, or NULL when it is blank.

    Args:
        value: The text to make a literal of.

    Returns:
        A string literal, or NULL when the text is blank.
    """
    if not value.strip():
        return exp.Null()
    return exp.Literal.string(value)


def _number(value: float) -> exp.Expression:
    """Makes a SQL number literal from a float.

    Args:
        value: The number to write.

    Returns:
        A numeric literal, whole when the number is whole.
    """
    text = repr(int(value)) if value == int(value) else repr(value)
    return exp.Literal.number(text)


def case_of(
    fmt: Format, value: exp.Expression, note: Callable[[str], None]
) -> exp.Expression:
    """Builds a CASE that labels a value by a format's ranges.

    The first range that holds the value gives the label. With no OTHER range,
    a text format returns the value itself, and a number format returns its
    text form and adds a note about how SAS writes it.

    Args:
        fmt: The format whose ranges are used.
        value: The expression being labelled.
        note: Callable that records a note about the translation.

    Returns:
        A CASE expression giving the label of the value.
    """
    case = exp.Case()
    other = None
    for item in fmt.items:
        if item.lo == OTHER:
            other = _text(item.label)
            continue
        case = case.when(_condition(item, value, fmt.char), _text(item.label))
    if other is not None:
        return case.else_(other)
    if fmt.char:
        return case.else_(value.copy())
    note(
        f"SAS: a number no range of {fmt.name} holds is written by BEST12., "
        "right-aligned in at most 12 characters; here a whole number below "
        "1e12 is written whole and any other number as its shortest "
        "round-trip text, which SAS may shorten or write otherwise"
    )
    return case.else_(unmatched_number(value))


def unmatched_number(value: exp.Expression) -> exp.Expression:
    """Writes a number as text, dropping the point when it is whole.

    Whole numbers below 1e12 are written without a decimal point; others in
    full.

    Args:
        value: The number expression to write.

    Returns:
        A text expression of the number.
    """
    value = value.copy()
    whole = exp.and_(
        exp.EQ(this=value.copy(), expression=exp.Floor(this=value.copy())),
        exp.LT(
            this=exp.Abs(this=value.copy()),
            expression=exp.Literal.number("1000000000000"),
        ),
    )
    return (
        exp.Case()
        .when(whole, exp.cast(exp.cast(value.copy(), "bigint"), "text"))
        .else_(exp.cast(value.copy(), "text"))
    )


def _condition(
    item: Item, value: exp.Expression, char: bool
) -> exp.Expression:
    """Builds the test that a value falls in one range.

    Args:
        item: The range to test.
        value: The expression being tested.
        char: True when the format labels text rather than numbers.

    Returns:
        A boolean expression that holds when the value is in the range.
    """
    value = value.copy()
    if item.lo == MISSING:
        return exp.Is(this=value, expression=exp.Null())
    if item.lo == item.hi and not item.lo_excl and not item.hi_excl:
        return exp.EQ(this=value, expression=_literal(item.lo, char))
    parts = []
    if item.lo == LOW:
        if not char:
            parts.append(
                exp.Not(this=exp.Is(this=value.copy(), expression=exp.Null()))
            )
    else:
        compare = exp.GT if item.lo_excl else exp.GTE
        parts.append(
            compare(this=value.copy(), expression=_literal(item.lo, char))
        )
    if item.hi != HIGH:
        compare = exp.LT if item.hi_excl else exp.LTE
        parts.append(
            compare(this=value.copy(), expression=_literal(item.hi, char))
        )
    if not parts:
        parts.append(
            exp.Not(this=exp.Is(this=value.copy(), expression=exp.Null()))
        )
    return exp.and_(*parts)


def _literal(bound: object, char: bool) -> exp.Expression:
    """Makes a text or number literal for a range bound.

    Args:
        bound: The range bound, a text or a number.
        char: True when the format labels text rather than numbers.

    Returns:
        A string literal for text, or a number literal otherwise.
    """
    return exp.Literal.string(bound) if char else _number(bound)
