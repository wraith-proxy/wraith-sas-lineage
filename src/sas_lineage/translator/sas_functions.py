"""SAS functions as SQL that runs the same on DuckDB and BigQuery.

`FUNCTIONS` at the bottom is the map: one line per SAS function, with how it
is written and what it gives for a missing argument. To add a function, write
its builder (or a one-line lambda) and add a line. A call that has no certain
SQL form raises Refused, naming it, and becomes a Stub.

What a SAS function gives is settled by SAS's own documentation, the page
"SAS Functions and CALL Routines: Reference" for each name, and the choice
that follows is written next to the builder. Text is missing as NULL here, so
a blank result is turned into NULL. Where DuckDB and BigQuery spell a thing
differently the builder makes a macro call, which the printer writes as a
call of a macro in the project; those macros are in
`templates/static/macros/sas_functions.sql`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Protocol

from sqlglot import exp

from sas_lineage.translator import formats
from sas_lineage.translator.refused import Refused

TEXT, NUMBER, DATE, TIMESTAMP = "text", "number", "date", "timestamp"
KIND = "sas_type"
BUILT = "sas_built"
MACRO = "sas_macro"
IS_DATE = "sas_date"
DELIMITERS = " !$%&()*+,./;<^|-"
SAFE_DELIMITERS = re.compile(r"[ !$%&()*+,./:;<=>^|@#~_?-]+")
INTERVAL_MONTHS = {"month": 1, "qtr": 3, "year": 12}
TRUNCATE = {"month": "month", "qtr": "quarter", "year": "year"}
DATE_FORMATS = {
    "yymmdd10.": ("%Y-%m-%d", 10, False),
    "e8601da.": ("%Y-%m-%d", 10, False),
    "yymmddn8.": ("%Y%m%d", 8, False),
    "ddmmyy10.": ("%d/%m/%Y", 10, False),
    "mmddyy10.": ("%m/%d/%Y", 10, False),
    "date9.": ("%d%b%Y", 9, True),
    "monyy7.": ("%b%Y", 7, True),
    "year4.": ("%Y", 4, False),
    "yymmn6.": ("%Y%m", 6, False),
}
DATE_INFORMATS = {
    "yymmdd10.": "%Y-%m-%d",
    "e8601da.": "%Y-%m-%d",
    "ddmmyy10.": "%d/%m/%Y",
    "mmddyy10.": "%m/%d/%Y",
    "date9.": "%d%b%Y",
}
NUMBER_INFORMAT = re.compile(r"(best|z)?\d+\.", re.I)
DATE_FAMILY = re.compile(r"(yymmdd|ddmmyy|mmddyy|date)(\d+)\.", re.I)
# the width that has room for a four-digit year, and how a text of the
# family reads: the order of year, month and day
FAMILIES = {
    "yymmdd": (10, "ymd"),
    "ddmmyy": (10, "dmy"),
    "mmddyy": (10, "mdy"),
    "date": (9, "dMy"),
}
PARTS = {
    "ymd": r"(\d{4}|\d{2})[-/.:]?(\d{2})[-/.:]?(\d{2})",
    "dmy": r"(\d{2})[-/.:]?(\d{2})[-/.:]?(\d{4}|\d{2})",
    "mdy": r"(\d{2})[-/.:]?(\d{2})[-/.:]?(\d{4}|\d{2})",
    "dMy": r"(\d{1,2})[-/.: ]?([A-Za-z]{3})[-/.: ]?(\d{4}|\d{2})",
}
YEARCUTOFF = re.compile(r"^\s*options\b[^;]*\byearcutoff\s*=", re.I | re.S)
# Where YEARCUTOFF= starts the 100-year window that reads a two-digit year,
# by release: 1920 in SAS 9.3 and earlier and 1926 in 9.4 (SAS Note 46368;
# https://blogs.sas.com/content/sgf/2020/01/10/yearcutoff-date/), and 1940 in
# the current manual: "The shipped default is 1940", "the 100-year span
# begins with 1940 and ends with 2039", on
# https://documentation.sas.com/doc/en/lesysoptsref/9.4/n0yt2tjgsd5dpzn16wk1m3thcd3c.htm
# The release is not known here, so none is assumed.
DEFAULT_CUTOFFS = (1920, 1926, 1940)
_sets_yearcutoff: ContextVar[bool] = ContextVar(
    "sets_yearcutoff", default=False
)

if TYPE_CHECKING:
    from sas_lineage.translator.statements import Statement


@contextmanager
def program_options(statements: list[Statement]) -> Iterator[None]:
    """Tracks whether a program's options set yearcutoff=.

    Holds while the program is read. Only the program's own options statement
    is seen; an autoexec or the command line, which may set it too, is not.
    Also applies the program's formats.

    Args:
        statements: the statements of the program, scanned for a yearcutoff=
            option.

    Yields:
        Nothing; the program's formats and the yearcutoff flag apply while it
        is open.
    """
    token = _sets_yearcutoff.set(
        any(YEARCUTOFF.match(s.text) for s in statements)
    )
    try:
        with formats.program_formats(statements):
            yield
    finally:
        _sets_yearcutoff.reset(token)


def full_year(year: int) -> int:
    """The year a typed two-digit year means, or Refused.

    The one place where a typed two-digit year (mdy, a date or datetime
    literal, an informat) is read. SAS reads it in the 100-year window that
    starts at YEARCUTOFF=, and the window depends on the release (see
    DEFAULT_CUTOFFS). Where every default window gives the same year that year
    is written, which assumes SAS's default is in force: 40 to 99 are 19yy and
    00 to 19 are 20yy. The years in between differ by release, so they are not
    guessed. A program that sets yearcutoff= itself gets no year at all.

    Args:
        year: the year as typed; a value of 100 or more is already a full year
            and is returned as is.

    Returns:
        The full four-digit year.

    Raises:
        Refused: when the program sets yearcutoff=, or when the default windows
            disagree on the year.
    """
    if year >= 100:
        return year
    if _sets_yearcutoff.get():
        raise Refused(
            f"the two-digit year {year:02d} in a program that sets "
            "yearcutoff=, which moves the window SAS reads it in"
        )
    years = {
        start - start % 100 + year + (100 if year < start % 100 else 0)
        for start in DEFAULT_CUTOFFS
    }
    if len(years) > 1:
        raise Refused(
            f"the two-digit year {year:02d}, which SAS reads as "
            + " or ".join(str(y) for y in sorted(years))
            + ", as its YEARCUTOFF= default is 1920 (SAS 9.3 and earlier), "
            "1926 (9.4) or 1940 (the current manual)"
        )
    return years.pop()


class Know(Protocol):
    """What a builder may ask of the query it works in."""

    def is_number(self, node: exp.Expression) -> bool:
        """Tells whether an expression is known to be a number.

        Args:
            node: The expression to check.

        Returns:
            True when the expression is known to be a number.
        """
        ...

    def is_text(self, node: exp.Expression) -> bool:
        """Tells whether an expression is known to be text.

        Args:
            node: The expression to check.

        Returns:
            True when the expression is known to be text.
        """
        ...

    def is_date(self, node: exp.Expression) -> bool:
        """Tells whether an expression is known to be a date.

        Args:
            node: The expression to check.

        Returns:
            True when the expression is known to be a date.
        """
        ...

    def not_null(self, node: exp.Expression) -> bool:
        """Tells whether an expression is known never to be null.

        Args:
            node: The expression to check.

        Returns:
            True when the expression is known never to be null.
        """
        ...

    def note(self, text: str) -> None:
        """Records a note about the translation.

        Args:
            text: The note text.
        """
        ...


Build = Callable[[list[exp.Expression], Know], exp.Expression]


@dataclass(frozen=True)
class Function:
    """`build` writes the call; `kind` is what it gives.

    `missing` is what it gives where the argument `sample` names (`s` text, `t`
    text, `n` number, `m` number, `d` date) is missing. It gives None for a
    missing value, or NO_ARGUMENT.
    """

    build: Build
    missing: object
    sample: str
    kind: str = ""
    arity: tuple[int, int] = (1, 1)


def translate(
    name: str, args: list[exp.Expression], know: Know
) -> exp.Expression:
    """SQL for the SAS call name(args), or Refused.

    Args:
        name: the SAS function name, with or without a sas_ prefix.
        args: the SQL expressions passed to the function, in order.
        know: what is known of the columns the call reads.

    Returns:
        The SQL expression that the SAS call translates to.

    Raises:
        Refused: when the function has no certain SQL form yet, or is called
            with an argument count it does not take.
    """
    function = FUNCTIONS.get(name.lower().removeprefix("sas_"))
    if function is None:
        raise Refused(
            f"the function {name.lower().removeprefix('sas_')} has no "
            "certain SQL form yet"
        )
    low, high = function.arity
    if not low <= len(args) <= high:
        raise Refused(
            f"the function {name.lower().removeprefix('sas_')} with "
            f"{len(args)} arguments"
        )
    node = function.build([a.copy() for a in args], know)
    if function.kind:
        node.meta[KIND] = function.kind
    return node


def known(name: str) -> bool:
    """Whether a SAS function has a known SQL form.

    Args:
        name: the SAS function name, with or without a sas_ prefix.

    Returns:
        True when the function has a known SQL form, otherwise False.
    """
    return name.lower().removeprefix("sas_") in FUNCTIONS


def _call(name: str, *args: exp.Expression) -> exp.Anonymous:
    """Builds an anonymous SQL call marked as built here.

    Args:
        name: the name of the function to call.
        *args: the SQL expressions passed to the call.

    Returns:
        The call node, flagged as built by this module.
    """
    node = exp.Anonymous(this=name, expressions=list(args))
    node.meta[BUILT] = True
    return node


def _macro(name: str, *args: exp.Expression) -> exp.Anonymous:
    """Builds a call to a SAS macro function in SQL.

    The name is given the sas_ prefix, and the node is flagged as a macro call.

    Args:
        name: the macro function name, without the sas_ prefix.
        *args: the SQL expressions passed to the macro call.

    Returns:
        The call node, flagged as a macro call.
    """
    node = _call(f"sas_{name}", *args)
    node.meta[MACRO] = True
    return node


def _text(value: str) -> exp.Literal:
    """A SQL string literal holding the given text.

    Args:
        value: the text the literal holds.

    Returns:
        The string literal.
    """
    return exp.Literal.string(value)


def _number(value: int | float) -> exp.Literal:
    """A SQL numeric literal holding the given number.

    Args:
        value: the number the literal holds.

    Returns:
        The numeric literal.
    """
    return exp.Literal.number(value)


def _word(value: str) -> exp.Var:
    """A bare SQL word, written without quotes.

    Args:
        value: the word, such as a keyword or a column name.

    Returns:
        The bare word as a SQL variable.
    """
    return exp.var(value)


def _unwrap(node: exp.Expression) -> exp.Expression:
    """The node with any enclosing parentheses removed.

    Args:
        node: the expression that may be wrapped in parentheses.

    Returns:
        The innermost expression under any parentheses.
    """
    while isinstance(node, exp.Paren):
        node = node.this
    return node


def _literal_text(node: exp.Expression) -> str | None:
    """The text of a string literal, or None.

    Args:
        node: the expression to read, after removing any parentheses.

    Returns:
        The text of the string literal, or None when the expression is not one.
    """
    node = _unwrap(node)
    if isinstance(node, exp.Literal) and node.is_string:
        return node.name
    return None


def _literal_int(node: exp.Expression) -> int | None:
    """The integer of a plain numeric literal, or None.

    A leading minus sign is taken into account. A literal that is not a whole
    number gives None.

    Args:
        node: the expression to read, after removing any parentheses.

    Returns:
        The integer value, or None when the expression is not a whole-number
        literal.
    """
    node = _unwrap(node)
    sign = 1
    if isinstance(node, exp.Neg):
        sign, node = -1, _unwrap(node.this)
    if isinstance(node, exp.Literal) and not node.is_string:
        try:
            return sign * int(node.name)
        except ValueError:
            return None
    return None


def _blank_to_null(node: exp.Expression) -> exp.Expression:
    """Turns an empty string into NULL in SQL.

    Args:
        node: the expression whose empty-string values become NULL.

    Returns:
        A NULLIF expression that returns NULL when the node is an empty string.
    """
    return exp.Nullif(this=node, expression=_text(""))


def _a_text(node: exp.Expression, know: Know, name: str) -> exp.Expression:
    """Refuses a number where SAS expects text.

    Args:
        node: the expression that the code passes as text.
        know: what is known of the expression's kind, used to spot numbers.
        name: the SAS function name, used in the refusal message.

    Returns:
        The node unchanged when it is not a number.

    Raises:
        Refused: when the node is a number, which SAS writes as text.
    """
    if know.is_number(node):
        raise Refused(f"{name} of a number, which SAS writes as text")
    return node


def _date(node: exp.Expression) -> exp.Expression:
    """Marks an expression as a date for the report.

    The report lists the columns that are dates. The node is changed in place.

    Args:
        node: the expression the code treats as a date.

    Returns:
        The same node, now marked as a date.
    """
    node.meta[IS_DATE] = True
    return node


def _as_date(node: exp.Expression) -> exp.Expression:
    """Casts an expression to a SQL date.

    Args:
        node: the expression to cast.

    Returns:
        A CAST expression that converts the node to a date.
    """
    return exp.cast(node, "date")


def _upper(args: list, know: Know) -> exp.Expression:
    """The SQL UPPER of the first argument.

    Only the first argument is used.

    Args:
        args: the SQL expressions passed to the function; the first is
            converted.
        know: what is known of the columns; not used here.

    Returns:
        An UPPER expression over the first argument.
    """
    return exp.Upper(this=args[0])


def _lower(args: list, know: Know) -> exp.Expression:
    """The SQL LOWER of the first argument.

    Only the first argument is used.

    Args:
        args: the SQL expressions passed to the function; the first is
            converted.
        know: what is known of the columns; not used here.

    Returns:
        A LOWER expression over the first argument.
    """
    return exp.Lower(this=args[0])


def _rtrim(args: list, know: Know) -> exp.Expression:
    """Trims trailing spaces from the first argument.

    Only the first argument is used.

    Args:
        args: the SQL expressions passed to the function; the first is trimmed.
        know: what is known of the columns; not used here.

    Returns:
        A TRIM expression that removes trailing spaces from the first argument.
    """
    return exp.Trim(this=args[0], position="TRAILING")


def _strip(args: list, know: Know) -> exp.Expression:
    """Trims spaces from both ends of the first argument.

    Only the first argument is used.

    Args:
        args: the SQL expressions passed to the function; the first is trimmed.
        know: what is known of the columns; not used here.

    Returns:
        A TRIM expression that removes spaces from both ends of the first
        argument.
    """
    return exp.Trim(this=args[0])


def _left(args: list, know: Know) -> exp.Expression:
    """Trims leading blanks, as SAS LEFT does.

    SAS moves leading blanks to the end, which a trailing blank does not count,
    so trimming them gives the same value.

    Args:
        args: The one argument: the text to trim.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The text with leading blanks trimmed.
    """
    return exp.Trim(this=args[0], position="LEADING")


def _substr(args: list, know: Know) -> exp.Expression:
    """Translates substr only with a start typed in from 1.

    A start below 1 or past the end is an invalid argument in SAS, which gives
    a blank with a note, where SQL counts from the end; so only a start typed
    in, from 1, is translated. A longer length gives the rest.

    Args:
        args: The text, the start and an optional length.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The SQL substring, with a blank result as missing.

    Raises:
        Refused: when the start is not a number typed in from 1, or the length
            is not a number typed in from 0.
    """
    text, start = args[0], _literal_int(args[1])
    if start is None or start < 1:
        raise Refused(
            "substr with a start that is not a number typed in, from 1"
        )
    if len(args) == 2:
        return _blank_to_null(_call("substr", text, args[1]))
    length = _literal_int(args[2])
    if length is None or length < 0:
        raise Refused("substr with a length that is not typed in, from 0")
    return _blank_to_null(_call("substr", text, args[1], args[2]))


def _from_one(args: list, know: Know, name: str) -> list:
    """Refuses a search for text that is not typed in or blank.

    Args:
        args: The source text and the wanted text.
        know: Facts the translator holds about the columns, such as type and
            nulls.
        name: Name of the SAS function, for the refusal message.

    Returns:
        The source and the wanted text, as a list.

    Raises:
        Refused: when the wanted text is not typed in, or is blank.
    """
    wanted = _literal_text(args[1])
    if not wanted or not wanted.strip():
        raise Refused(f"{name} of a text that is not typed in, or blank")
    return [args[0], args[1]]


def _index(args: list, know: Know) -> exp.Expression:
    """Gives the place of a text, 0 where it is not found.

    A missing source also gives 0.

    Args:
        args: The source text and the wanted text.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The place of the wanted text in the source, from 1, or 0.
    """
    source, wanted = _from_one(args, know, "index")
    return exp.Coalesce(
        this=_call("strpos", source, wanted), expressions=[_number(0)]
    )


def _find(args: list, know: Know) -> exp.Expression:
    """Gives a text's place like index, with the i modifier.

    Only the modifier i, which ignores case, is read.

    Args:
        args: The source text, the wanted text and an optional modifier.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The place of the wanted text from 1, or 0 where it is not found.

    Raises:
        Refused: when given a modifier other than i, or a start position.
    """
    source, wanted = _from_one(args[:2], know, "find")
    if len(args) == 3:
        if (_literal_text(args[2]) or "").lower() != "i":
            raise Refused("find with a modifier or a start position")
        source, wanted = exp.Lower(this=source), exp.Lower(this=wanted)
    elif len(args) > 3:
        raise Refused("find with a modifier or a start position")
    return exp.Coalesce(
        this=_call("strpos", source, wanted), expressions=[_number(0)]
    )


def _tranwrd(args: list, know: Know) -> exp.Expression:
    """Translates tranwrd for typed-in texts with no edge blanks.

    SAS may trim blanks at the ends of the new text, so such text is refused.

    Args:
        args: The source text, the old text and the new text.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The source text with each old text replaced by the new, with a blank
        result as missing.

    Raises:
        Refused: when the old text is not typed in or has a blank at either
            end, or the new text is not typed in, is blank, or has a blank at
            either end.
    """
    old, new = _literal_text(args[1]), _literal_text(args[2])
    if not old or old != old.strip():
        raise Refused(
            "tranwrd of a text that is not typed in, or has a blank at "
            "either end"
        )
    if new is None or not new.strip() or new != new.strip():
        raise Refused(
            "tranwrd to a text that is not typed in, or is blank or has a "
            "blank at either end, which SAS may trim"
        )
    return _blank_to_null(_call("replace", args[0], args[1], args[2]))


def _compress(args: list, know: Know) -> exp.Expression:
    """Takes out blanks, or only the characters given.

    Args:
        args: The source text, and optionally the characters to take out.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The source text without the characters, with a blank result as missing.

    Raises:
        Refused: when modifiers are given, or the characters are not typed in.
    """
    if len(args) == 3:
        raise Refused("compress with modifiers")
    chars = " " if len(args) == 1 else _literal_text(args[1])
    if not chars:
        raise Refused("compress of characters that are not typed in")
    node = args[0]
    for char in dict.fromkeys(chars):
        node = _call("replace", node, _text(char), _text(""))
    return _blank_to_null(node)


def _scan(args: list, know: Know) -> exp.Expression:
    """Gives the n-th word of a text, as SAS SCAN does.

    The n-th word, counted from the right where n is negative; leading and
    repeated delimiters count once, and a word that is not there is missing.
    The default delimiters are SAS's, for ASCII.

    Args:
        args: The text, the word number and optional delimiters.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The word, missing where it is not there.

    Raises:
        Refused: when the word number is not typed in or is 0, the delimiters
            are not typed in, or modifiers are given.
    """
    place = _literal_int(args[1])
    if not place:
        raise Refused("scan of a word number that is not typed in, or is 0")
    chars = DELIMITERS
    if len(args) >= 3:
        chars = _literal_text(args[2]) or ""
        if not SAFE_DELIMITERS.fullmatch(chars):
            raise Refused("scan with delimiters that are not typed in")
        # a '-' inside [^...] is a range unless it comes last
        chars = "".join(sorted(chars, key=lambda c: c == "-"))
    if len(args) == 4:
        raise Refused("scan with modifiers")
    words = _text(f"[^{chars}]+")
    return _macro("scan", args[0], _number(place), words)


def _join(args: list, know: Know, *, name: str, strip: str) -> list:
    """Prepares concatenation parts, trimming blanks as SAS does.

    A number is refused, since SAS writes it as text.

    Args:
        args: The values to join, in order.
        know: Facts the translator holds about the columns, such as type and
            nulls.
        name: Name of the SAS function, for the refusal message.
        strip: Which blanks to trim: end, both, or neither.

    Returns:
        The parts to join, with literal texts already trimmed.

    Raises:
        Refused: when one of the values is a number.
    """
    parts = []
    for arg in args:
        if know.is_number(arg):
            raise Refused(f"{name} of a number, which SAS writes as text")
        piece = arg
        literal = _literal_text(arg)
        if literal is not None:
            if strip == "end":
                literal = literal.rstrip(" ")
            elif strip == "both":
                literal = literal.strip(" ")
            parts.append(_text(literal))
            continue
        if strip == "both":
            piece = exp.Trim(this=piece)
        elif strip == "end":
            piece = exp.Trim(this=piece, position="TRAILING")
        parts.append(piece)
    return parts


def _cat(args: list, know: Know) -> exp.Expression:
    """Refuses cat, which joins at column lengths not in the code.

    Args:
        args: The values to join.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Raises:
        Refused: always, since cat joins each value at its column's length,
            which the code does not give; cats, catt and catx do not.
    """
    raise Refused(
        "cat joins each value at the length of its column, which the code "
        "does not give; cats, catt and catx do not"
    )


def _cats(args: list, know: Know, strip: str = "both") -> exp.Expression:
    """Joins texts, where a missing value joins as nothing.

    All missing is missing.

    Args:
        args: The values to join.
        know: Facts the translator holds about the columns, such as type and
            nulls.
        strip: Which blanks to trim: both by default, or end.

    Returns:
        The joined text, missing where all values are missing.
    """
    parts = [
        p
        if isinstance(_unwrap(p), exp.Literal) or know.not_null(p)
        else exp.Coalesce(this=p, expressions=[_text("")])
        for p in _join(args, know, name="cats", strip=strip)
    ]
    return _blank_to_null(_call("concat", *parts))


def _catt(args: list, know: Know) -> exp.Expression:
    """Joins texts, trimming only trailing blanks, as cats does.

    Args:
        args: The values to join.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The joined text, with each value's trailing blanks trimmed.
    """
    return _cats(args, know, "end")


def _catx(args: list, know: Know) -> exp.Expression:
    """Joins the non-blank values, with a separator between.

    Args:
        args: The separator, then the values to join.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The joined text, missing where every value is blank.

    Raises:
        Refused: when the separator is not typed in.
    """
    separator = _literal_text(args[0])
    if separator is None:
        raise Refused("catx with a separator that is not typed in")
    parts = [
        _blank_to_null(p)
        for p in _join(args[1:], know, name="catx", strip="both")
    ]
    joined = _call(
        "array_to_string", exp.Array(expressions=parts), _text(separator)
    )
    return _blank_to_null(joined)


def _length(args: list, know: Know) -> exp.Expression:
    """Gives a text's length without trailing blanks.

    A blank or missing text gives 1.

    Args:
        args: The text whose length is taken.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The length without trailing blanks, or 1 for a blank or missing text.
    """
    text = _a_text(args[0], know, "length")
    cut = _call("length", exp.Trim(this=text, position="TRAILING"))
    return exp.Coalesce(
        this=exp.Nullif(this=cut, expression=_number(0)),
        expressions=[_number(1)],
    )


def _lengthn(args: list, know: Know) -> exp.Expression:
    """Gives a text's length without trailing blanks, 0 if none.

    Args:
        args: The text whose length is taken.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The length without trailing blanks, or 0 where the text is missing.
    """
    cut = _call(
        "length",
        exp.Trim(this=_a_text(args[0], know, "lengthn"), position="TRAILING"),
    )
    return exp.Coalesce(this=cut, expressions=[_number(0)])


def _round(args: list, know: Know) -> exp.Expression:
    """Rounds to the nearest unit as SAS ROUND does.

    Gives the nearest multiple of the unit, halves away from zero, for a unit
    typed in above zero (lrdict 64316, a000245942). SQL's own round(x, places)
    reads 2.675 as 2.67, where SAS gives 2.68.

    Args:
        args: The value to round, then optionally the unit.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The value rounded to the unit, with halves away from zero.

    Raises:
        Refused: when the unit is not typed in, or is not above zero.
    """
    if len(args) == 1:
        return _macro("round", args[0], _number(1))
    unit = _unwrap(args[1])
    if not (isinstance(unit, exp.Literal) and not unit.is_string):
        raise Refused("round with a unit that is not typed in")
    if float(unit.name) <= 0:
        raise Refused("round with a unit that is not above zero")
    return _macro("round", args[0], unit.copy())


def cut_length(args: list, know: Know) -> exp.Expression:
    """Cuts text to length=n, leaving numbers and unknown types.

    A number is stored whole whatever its length above two bytes, so it is
    left; a value whose type the code does not prove is left and flagged.

    Args:
        args: The value and the length n, in that order.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The value cut to n characters if it is text, otherwise the value
        unchanged.
    """
    value, size = args
    if know.is_number(value):
        return value
    if know.is_text(value):
        return _call("substr", value, _number(1), size)
    know.note(
        "SAS: length= cuts a text longer than it, and the type of this "
        "column is not known, so it is not cut"
    )
    return value


def _int(args: list, know: Know) -> exp.Expression:
    """Gives the integer part of a number, truncating toward zero.

    Args:
        args: The one argument: the number.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The integer part of the number.
    """
    return _call("trunc", args[0])


def _mod(args: list, know: Know) -> exp.Expression:
    """Gives the remainder of a division.

    The sign follows the first number, as in both databases; dividing by zero
    is missing.

    Args:
        args: The dividend and the divisor.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The remainder, missing where the divisor is zero.
    """
    return _call(
        "mod", args[0], exp.Nullif(this=args[1], expression=_number(0))
    )


def _sqrt(args: list, know: Know) -> exp.Expression:
    """Takes the square root, missing for a negative number.

    Of a negative number, SAS gives a missing value, where a warehouse may
    raise.

    Args:
        args: The one argument: the number to take the root of.
        know: Facts the translator holds about the columns, such as type and
            nulls.

    Returns:
        The square root, missing where the number is negative.
    """
    safe = exp.Case(
        ifs=[
            exp.If(
                this=exp.GTE(this=args[0].copy(), expression=_number(0)),
                true=args[0],
            )
        ]
    )
    return exp.Sqrt(this=safe)


def _log(args: list, know: Know, name: str = "ln") -> exp.Expression:
    """Natural log; a value of zero or less becomes missing.

    SAS gives a missing value for zero or less, which the CASE keeps.

    Args:
        args: The SAS arguments; only the first, the value, is used.
        know: Notes and known facts about the code being translated.
        name: The SQL function to call, such as ln.

    Returns:
        A log call on a CASE that gives NULL for zero or less.
    """
    positive = exp.Case(
        ifs=[
            exp.If(
                this=exp.GT(this=args[0].copy(), expression=_number(0)),
                true=args[0],
            )
        ]
    )
    return _call(name, positive)


def _log10(args: list, know: Know) -> exp.Expression:
    """Base-10 logarithm, with the same missing rule as log.

    Args:
        args: The SAS arguments; only the first, the value, is used.
        know: Notes and known facts about the code being translated.

    Returns:
        The base-10 logarithm expression, built as the natural log is.
    """
    return _log(args, know, "log10")


def _sum_of(args: list) -> exp.Expression:
    """Adds the values, skipping any that are missing.

    Args:
        args: The expressions to add, in order.

    Returns:
        The sum expression, which keeps a value that is not missing.
    """
    total = args[0]
    for arg in args[1:]:
        total = exp.Coalesce(
            this=exp.Add(this=total.copy(), expression=arg.copy()),
            expressions=[total.copy(), arg.copy()],
        )
    return total


def _row_sum(args: list, know: Know) -> exp.Expression:
    """Sums the arguments, skipping missing ones, as SAS does.

    Args:
        args: The SAS arguments to add.
        know: Notes and known facts about the code being translated.

    Returns:
        The sum expression of the arguments.
    """
    know.note("SAS: sum(a, b) skips a missing value")
    return _sum_of(args)


def _row_pick(name: str) -> Build:
    """Builds the row max or min, skipping missing values.

    Args:
        name: Either max or min, the SAS function to translate.

    Returns:
        A builder giving the greatest or least of the arguments.
    """
    pick = "greatest" if name == "max" else "least"

    def build(args: list, know: Know) -> exp.Expression:
        """Builds a call that skips missing arguments, as SAS does.

        Each argument not known to be non-null is filled from the others, so a
        missing value does not decide the result.

        Args:
            args: The SAS arguments, as SQL expressions, to combine.
            know: What the tool knows about the inputs, used to test for
                non-null values and to record a note.

        Returns:
            The SQL call over the arguments, with missing values filled in.
        """
        know.note(f"SAS: {name}(a, b) skips a missing value")
        filled = [
            arg
            if know.not_null(arg)
            else exp.Coalesce(
                this=arg.copy(),
                expressions=[o.copy() for o in args if o is not arg],
            )
            for arg in args
        ]
        return _call(pick, *filled)

    return build


def _counted(args: list, *, present: bool) -> exp.Expression:
    """Counts present or missing arguments, as an expression.

    Args:
        args: The expressions to count.
        present: True to count present values, false to count missing ones.

    Returns:
        The parenthesised count expression.
    """
    total: exp.Expression | None = None
    for arg in args:
        test = exp.Is(this=arg.copy(), expression=exp.Null())
        one = exp.Case(
            ifs=[exp.If(this=test, true=_number(0 if present else 1))],
            default=_number(1 if present else 0),
        )
        total = one if total is None else exp.Add(this=total, expression=one)
    return exp.Paren(this=total)


def _row_n(args: list, know: Know) -> exp.Expression:
    """Counts the non-missing arguments, as SAS n does.

    Args:
        args: The SAS arguments to count.
        know: Notes and known facts about the code being translated.

    Returns:
        The count of non-missing arguments.
    """
    return _counted(args, present=True)


def _row_nmiss(args: list, know: Know) -> exp.Expression:
    """Counts the missing arguments, as SAS nmiss does.

    Args:
        args: The SAS arguments to count.
        know: Notes and known facts about the code being translated.

    Returns:
        The count of missing arguments.
    """
    return _counted(args, present=False)


def _row_mean(args: list, know: Know) -> exp.Expression:
    """Averages the arguments, skipping missing ones.

    The sum of the values that are there over how many there are.

    Args:
        args: The SAS arguments to average.
        know: Notes and known facts about the code being translated.

    Returns:
        The sum of the present values divided by their count.
    """
    know.note("SAS: mean(a, b) skips a missing value")
    total = _sum_of([a.copy() for a in args])
    return exp.Div(
        this=exp.Paren(this=total),
        expression=_counted(args, present=True),
    )


def _coalesce(args: list, know: Know) -> exp.Expression:
    """Gives the first argument that is not missing.

    Args:
        args: The SAS arguments, in order of preference.
        know: Notes and known facts about the code being translated.

    Returns:
        A coalesce of the arguments, where the first non-missing one wins.
    """
    return exp.Coalesce(this=args[0], expressions=args[1:])


def _missing(args: list, know: Know) -> exp.Expression:
    """Tests whether a value is missing.

    Args:
        args: The arguments; the first is the value tested.
        know: Notes and known facts about the code being translated.

    Returns:
        A predicate that is true where the value is NULL.
    """
    return exp.Is(this=args[0], expression=exp.Null())


def _chosen(args: list, know: Know, name: str) -> exp.Expression:
    """Picks a value by a condition, as SAS ifn and ifc do.

    ifn(c, a, b, m): a where c is true, b where it is 0, m where it is missing,
    which is missing without a fourth argument.

    Args:
        args: The condition, the yes and no values, and an optional missing
            value.
        know: Notes and known facts about the code being translated.
        name: The SAS function name, used in a refusal message.

    Returns:
        A CASE expression choosing among the values.

    Raises:
        Refused: The condition is text, which has no true or false value.
    """
    condition, yes, no = args[0], args[1], args[2]
    other = args[3] if len(args) == 4 else exp.Null()
    if isinstance(
        _unwrap(condition),
        (exp.Connector, exp.Not, exp.Predicate, exp.Boolean),
    ):
        return exp.Case(ifs=[exp.If(this=condition, true=yes)], default=no)
    if know.is_text(condition):
        raise Refused(f"{name} with a text as its condition")
    return exp.Case(
        ifs=[
            exp.If(
                this=exp.Is(this=condition.copy(), expression=exp.Null()),
                true=other,
            ),
            exp.If(
                this=exp.NEQ(this=condition, expression=_number(0)),
                true=yes,
            ),
        ],
        default=no,
    )


def _ifn(args: list, know: Know) -> exp.Expression:
    """Translates SAS ifn, a numeric conditional choice.

    Args:
        args: The SAS arguments: condition, yes, no and optional missing value.
        know: Notes and known facts about the code being translated.

    Returns:
        The conditional expression for ifn.
    """
    return _chosen(args, know, "ifn")


def _ifc(args: list, know: Know) -> exp.Expression:
    """Translates SAS ifc, a character conditional choice.

    Args:
        args: The SAS arguments: condition, yes, no and optional missing value.
        know: Notes and known facts about the code being translated.

    Returns:
        The conditional expression for ifc.
    """
    return _chosen(args, know, "ifc")


def _part(unit: str) -> Build:
    """Builds an extractor for one part of a date.

    Args:
        unit: The date part to extract, such as year or month.

    Returns:
        A builder giving an EXTRACT of that part of the date.
    """

    def build(args: list, know: Know) -> exp.Expression:
        """Builds an EXTRACT of a date part from a SAS date.

        Args:
            args: The SAS arguments; the first is the date to take the part
                from.
            know: What the tool knows about the inputs; not used by this build.

        Returns:
            The EXTRACT expression for the date part.
        """
        return exp.Extract(this=_word(unit), expression=_date(args[0]))

    return build


def _weekday(args: list, know: Know) -> exp.Expression:
    """Translates SAS weekday, the day of the week.

    Args:
        args: The SAS arguments; the first is the date.
        know: Notes and known facts about the code being translated.

    Returns:
        A weekday call on the date argument.
    """
    return _macro("weekday", _date(args[0]))


def _week(args: list, know: Know) -> exp.Expression:
    """Translates SAS week, numbered from the first Sunday.

    The week of the year, Sunday first, days before the first Sunday in week 0:
    SAS's default, u.

    Args:
        args: The date and an optional descriptor, which must be u if given.
        know: Notes and known facts about the code being translated.

    Returns:
        A week call on the date argument.

    Raises:
        Refused: The descriptor is given and is not u.
    """
    if len(args) == 2 and (_literal_text(args[1]) or "").lower() != "u":
        raise Refused("week with a descriptor other than u")
    return _macro("week", _date(args[0]))


def _today(args: list, know: Know) -> exp.Expression:
    """Translates SAS today, giving the current date.

    Args:
        args: The SAS arguments, which are unused.
        know: Notes and known facts about the code being translated.

    Returns:
        The current date expression.
    """
    return exp.CurrentDate()


def _datetime(args: list, know: Know) -> exp.Expression:
    """Translates SAS datetime, giving the current timestamp.

    Args:
        args: The SAS arguments, which are unused.
        know: Notes and known facts about the code being translated.

    Returns:
        A call giving the current timestamp.
    """
    return _macro("now")


def _datepart(args: list, know: Know) -> exp.Expression:
    """Translates SAS datepart, taking the date of a value.

    Args:
        args: The SAS arguments; the first is the datetime value.
        know: Notes and known facts about the code being translated.

    Returns:
        The date expression of the first argument.
    """
    return _as_date(args[0])


def _timepart(args: list, know: Know) -> exp.Expression:
    """Refuses timepart, since seconds have no SQL type here.

    Args:
        args: The SAS arguments of the call.
        know: Translation knowledge for this call, unused here.

    Raises:
        Refused: Always, because timepart gives seconds, which has no SQL type
            here.
    """
    raise Refused("timepart gives seconds, which has no SQL type here")


def _mdy(args: list, know: Know) -> exp.Expression:
    """Builds mdy() as a date, missing when it does not exist.

    A date that does not exist is missing. A typed year below 100 is read by
    `full_year`; a year that is a column is not, so a two-digit one comes out
    as the year 0026 where SAS gives the year its window does.

    Args:
        args: The month, day and year arguments of the call.
        know: Translation knowledge, used to note a two-digit year that is not
            handled.

    Returns:
        A date expression, a missing date, or a mdy macro call when a part is
        not known.
    """
    month, day, year = (_literal_int(a) for a in args)
    if year is not None:
        year = full_year(year)
        args = [*args[:2], _number(year)]
    if None not in (month, day, year):
        try:
            found = date(year, month, day)
        except ValueError:
            return exp.cast(exp.Null(), "date")
        return _as_date(_text(found.isoformat()))
    if year is None:
        know.note(
            "SAS: mdy() reads a two-digit year in the window of "
            "YEARCUTOFF=; a two-digit year is not handled here"
        )
    return _macro("mdy", *args)


def _dhms(args: list, know: Know) -> exp.Expression:
    """Builds dhms() as a timestamp, adding the time to the day.

    Args:
        args: The day, hour, minute and second arguments of the call.
        know: Translation knowledge for this call, unused here.

    Returns:
        A timestamp expression made by adding the time to the day.
    """
    day, hour, minute, second = args
    seconds = exp.Add(
        this=exp.Add(
            this=exp.Mul(this=exp.Paren(this=hour), expression=_number(3600)),
            expression=exp.Mul(
                this=exp.Paren(this=minute), expression=_number(60)
            ),
        ),
        expression=exp.Paren(this=second),
    )
    return _macro(
        "dateadd",
        _word("second"),
        seconds,
        exp.cast(_date(day), "timestamp"),
    )


def _interval(args: list, name: str) -> str:
    """Reads the interval name of a call, in lowercase.

    Args:
        args: The arguments of the call, whose first is the interval name.
        name: The SAS function name, used in the refusal message.

    Returns:
        The interval name in lowercase.

    Raises:
        Refused: When the interval is not typed as text.
    """
    text = _literal_text(args[0])
    if text is None:
        raise Refused(f"{name} with an interval that is not a text")
    return text.lower()


def _count(node: exp.Expression, name: str) -> exp.Expression:
    """Checks that a count is whole, returning it unchanged.

    Args:
        node: The count expression.
        name: The SAS function name, used in the refusal message.

    Returns:
        The count expression, unchanged.

    Raises:
        Refused: When the count is a literal with a fraction part.
    """
    unwrapped = _unwrap(node)
    if isinstance(unwrapped, exp.Literal) and "." in unwrapped.name:
        raise Refused(f"{name} with a count that is not whole")
    return node


def _times(count: exp.Expression, factor: int) -> exp.Expression:
    """Multiplies a count by a factor, bracketing when needed.

    `count` times `factor`, as it reads best. Brackets are added only when the
    count is not a plain literal or column.

    Args:
        count: The count expression.
        factor: The whole number to multiply the count by.

    Returns:
        The product expression, or count itself when the factor is 1.
    """
    if factor == 1:
        return count
    if not isinstance(_unwrap(count), (exp.Literal, exp.Column)):
        count = exp.Paren(this=count)
    return exp.Mul(this=count, expression=_number(factor))


def _intnx(args: list, know: Know) -> exp.Expression:
    """Builds intnx() as a date at the start, end or same day.

    The start (`b`, the default), end (`e`) or same day (`s`) of the interval,
    a count of intervals on. Week starts on Sunday.

    Args:
        args: The arguments of the call: interval, start date, count and
            optional alignment.
        know: Translation knowledge for this call, unused here.

    Returns:
        A date expression for the moved date.

    Raises:
        Refused: When the argument count, alignment, interval or count is not
            one this can translate.
    """
    if len(args) not in (3, 4):
        raise Refused("the function intnx with other than 3 or 4 arguments")
    word = _interval(args, "intnx")
    align = "b"
    if len(args) == 4:
        text = _literal_text(args[3])
        if text is None:
            raise Refused("intnx with an alignment that is not a text")
        align = {
            "beginning": "b",
            "end": "e",
            "sameday": "s",
            "same": "s",
        }.get(text.lower(), text.lower())
    if align not in ("b", "e", "s"):
        raise Refused(f"intnx with the alignment '{align}'")
    start, count = _date(args[1]), _count(args[2], "intnx")
    if word.startswith("dt"):
        return _intnx_datetime(word[2:], start, count, align)
    unit = _word("day")
    if word == "day":
        return _as_date(_macro("dateadd", unit, count, start))
    if word == "week":
        days = _times(count, 7)
        if align != "s":
            back = exp.Sub(
                this=_number(1), expression=_macro("weekday", start.copy())
            )
            days = exp.Add(this=days, expression=back)
            if align == "e":
                days = exp.Add(this=days, expression=_number(6))
        return _as_date(_macro("dateadd", unit, days, start))
    if word not in INTERVAL_MONTHS:
        raise Refused(f"intnx('{word}', ...) has no certain SQL form yet")
    months = _times(count, INTERVAL_MONTHS[word])
    month = _word("month")
    if align == "s":
        return _as_date(_macro("dateadd", month, months, start))
    if align == "e":
        moved = _macro("dateadd", month, months, start)
        return _as_date(
            _macro("last_day", exp.cast(moved, "date"), _word(TRUNCATE[word]))
        )
    moved = _macro(
        "dateadd",
        month,
        months,
        exp.cast(_macro("date_trunc", _word(TRUNCATE[word]), start), "date"),
    )
    return _as_date(moved)


def _intnx_datetime(
    word: str, start: exp.Expression, count: exp.Expression, align: str
) -> exp.Expression:
    """Builds intnx() for a datetime interval as a timestamp.

    `(unit added, how many of it per interval, unit cut to)`.

    Args:
        word: The interval name without its dt prefix.
        start: The start date expression.
        count: The count of intervals.
        align: The alignment: b for the start, or s for the same day.

    Returns:
        A timestamp expression for the moved time.

    Raises:
        Refused: For an interval with no certain SQL form, or for the end
            alignment.
    """
    found = {
        "day": ("day", 1, "day"),
        "month": ("month", 1, "month"),
        "qtr": ("month", 3, "quarter"),
        "year": ("year", 1, "year"),
    }.get(word)
    if found is None:
        raise Refused(f"intnx('dt{word}', ...) has no certain SQL form yet")
    if align == "e":
        raise Refused(f"intnx('dt{word}', ...) with the alignment e")
    add, each, cut = found
    if align == "b":
        start = exp.cast(_macro("date_trunc", _word(cut), start), "timestamp")
    number = _times(count, each)
    return exp.cast(_macro("dateadd", _word(add), number, start), "timestamp")


def days_between(
    earlier: exp.Expression, later: exp.Expression
) -> exp.Expression:
    """Gives the whole days from one date to a later one.

    `later - earlier` for two dates, in whole days on both databases.

    Args:
        earlier: The earlier date expression.
        later: The later date expression.

    Returns:
        A datediff expression for the days between, typed as a number.
    """
    node = _macro("datediff", _word("day"), earlier, later)
    node.meta[KIND] = NUMBER
    return node


def _intck(args: list, know: Know) -> exp.Expression:
    """Counts interval starts between two dates, as SAS does.

    How many interval starts lie between the two dates, as SAS counts.

    Args:
        args: The interval, start date, end date and optional method arguments.
        know: Translation knowledge for this call, unused here.

    Returns:
        A datediff expression counting the interval starts.

    Raises:
        Refused: For a method other than discrete, a wrong argument count, or
            an interval with no certain SQL form.
    """
    if len(args) == 4 and (_literal_text(args[3]) or "").lower() not in (
        "d",
        "discrete",
    ):
        raise Refused("intck with a method other than discrete")
    if len(args) not in (3, 4):
        raise Refused("the function intck with other than 3 arguments")
    word = _interval(args, "intck")
    unit = {"day": "day", "month": "month", "qtr": "quarter", "year": "year"}
    if word not in unit:
        raise Refused(f"intck('{word}', ...) has no certain SQL form yet")
    return _macro(
        "datediff", _word(unit[word]), _date(args[1]), _date(args[2])
    )


def _input(args: list, know: Know) -> exp.Expression:
    """Builds input() as a date or number from text.

    Text read as a date or a number by an informat; text that does not fit is
    missing.

    Args:
        args: The value and informat arguments of the call.
        know: Translation knowledge, used to check the value's kind and to add
            notes.

    Returns:
        A date or number expression, typed with its kind.

    Raises:
        Refused: When the informat or value cannot be translated with
            certainty.
    """
    shown = _literal_text(args[1])
    if shown is None:
        raise Refused("input with an informat that is not typed in")
    informat = shown.lower()
    if know.is_number(args[0]):
        raise Refused("input of a number, which SAS reads as text")
    if know.is_date(args[0]):
        raise Refused(
            f"input of a date with {shown}: a date is a number of days in "
            "SAS, not the text an informat reads"
        )
    family = DATE_FAMILY.fullmatch(informat)
    if family:
        text = _literal_text(args[0])
        width = int(family.group(2))
        if text is not None:
            return _typed_date(text.strip(), informat, width, family.group(1))
        if width < FAMILIES[family.group(1).lower()][0]:
            raise Refused(
                f"input of a column with {shown}, which reads a two-digit "
                "year in the window of YEARCUTOFF="
            )
    if informat in DATE_INFORMATS:
        if informat != "e8601da.":
            know.note(
                f"SAS: {shown} also reads other separators between the "
                "parts, and a two-digit year; this reads only the form it "
                "shows"
            )
        node = _macro("parse_date", args[0], _text(DATE_INFORMATS[informat]))
        node.meta[KIND] = DATE
        return node
    if NUMBER_INFORMAT.fullmatch(informat) and not informat.endswith(".0"):
        node = _macro("to_number", args[0])
        node.meta[KIND] = NUMBER
        return node
    raise Refused(f"the informat {shown} of input")


def _typed_date(
    text: str, informat: str, width: int, name: str
) -> exp.Expression:
    """Reads a typed text as a date, missing if it is not one.

    A date informat read of a text typed in, where a two-digit year is read by
    `full_year`. Text that is not a date is missing.

    Args:
        text: The text typed in.
        informat: The informat name, used in the refusal message.
        width: The width of the informat, in characters.
        name: The informat family name, which gives the part order and year
            window.

    Returns:
        A date expression, or a missing date when the text is not a date.

    Raises:
        Refused: When the text is longer than the width of the informat.
    """
    if len(text) > width:
        raise Refused(f"input of a text longer than the width of {informat}")
    order = FAMILIES[name.lower()][1]
    found = re.fullmatch(PARTS[order], text, re.ASCII)
    node: exp.Expression = exp.cast(exp.Null(), "date")
    if found:
        parts = dict(zip(order.lower(), found.groups()))
        year = full_year(int(parts["y"]))
        month = parts["m"]
        try:
            if order == "dMy":
                month = MONTHS.get(month.upper(), 0)
            node = _as_date(
                _text(date(year, int(month), int(parts["d"])).isoformat())
            )
        except ValueError:
            pass
    node.meta[KIND] = DATE
    return node


def _put(args: list, know: Know) -> exp.Expression:
    """Formats a date as text, or a period when missing.

    A date as text; a missing date is the period, as wide as the format.

    Args:
        args: The value and format arguments of the call.
        know: Translation knowledge, passed on to label formats.

    Returns:
        The formatted text expression.

    Raises:
        Refused: When the format is not typed in.
    """
    shown = _literal_text(args[1])
    if shown is None:
        raise Refused("put with a format that is not typed in")
    found = DATE_FORMATS.get(shown.lower())
    if found is None:
        return _put_label(args[0], shown, know)
    pattern, width, upper = found
    text: exp.Expression = _macro(
        "format_date", _date(args[0]), _text(pattern)
    )
    if upper:
        text = exp.Upper(this=text)
    return exp.Coalesce(
        this=text,
        expressions=[_call("lpad", _text("."), _number(width), _text(" "))],
    )


def _put_label(
    value: exp.Expression, shown: str, know: Know
) -> exp.Expression:
    """Applies a program or catalogue format to a value as text.

    A value through a format of the program or of a shared catalogue.

    Args:
        value: The value expression to format.
        shown: The format name as typed, with its $ prefix if any.
        know: Translation knowledge, used to check the value's kind and to add
            notes.

    Returns:
        The text expression of the formatted value.

    Raises:
        Refused: When the format is given a width, is not known, or does not
            suit the value's kind.
    """
    if formats.width_of(shown):
        raise Refused(
            f"put with {shown}, a format given a width, which may cut or "
            "pad its labels"
        )
    if not formats.is_user_format(shown):
        raise Refused(f"the format {shown} of put")
    if shown.startswith("$") and know.is_number(value):
        raise Refused(f"put of a number with the text format {shown}")
    if not shown.startswith("$") and know.is_text(value):
        raise Refused(f"put of a text with the number format {shown}")
    found = formats.resolve(shown)
    if isinstance(found, formats.Format):
        return formats.case_of(found, value, know.note)
    args = [value, _text(found.name), _text("C" if found.char else "N")]
    if found.table is not None:
        library, name = found.table
        source = exp.select(exp.Star()).from_(
            exp.Table(
                this=exp.to_identifier(name), db=exp.to_identifier(library)
            )
        )
        columns = ",".join(found.columns or ())
        args += [exp.Subquery(this=source), _text(columns)]
    return _macro(formats.MACRO, *args)


def _refused(reason: str) -> Build:
    """Makes a translator that always refuses with a reason.

    Args:
        reason: The reason given in the refusal.

    Returns:
        A builder that raises Refused with the reason when called.
    """

    def build(args: list, know: Know) -> exp.Expression:
        """Refuses this SAS function, which cannot be translated.

        Args:
            args: The SAS arguments; not used, since the call is refused.
            know: What the tool knows about the inputs; not used, since the
                call is refused.

        Raises:
            Refused: Always, carrying the reason the function cannot be
                translated.
        """
        raise Refused(reason)

    return build


MONTHS = {
    m: i
    for i, m in enumerate(
        "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(), 1
    )
}
S, T, N, M, D = "s", "t", "n", "m", "d"
MANY = (2, 99)
NO_ARGUMENT = "has no argument"

FUNCTIONS: dict[str, Function] = {
    # text
    "upcase": Function(_upper, None, "upcase(s)", TEXT),
    "lowcase": Function(_lower, None, "lowcase(s)", TEXT),
    "propcase": Function(
        _refused("propcase has no SQL function on both databases"),
        None,
        "propcase(s)",
    ),
    "trim": Function(_rtrim, None, "trim(s)", TEXT),
    "strip": Function(_strip, None, "strip(s)", TEXT),
    "left": Function(_left, None, "left(s)", TEXT),
    "right": Function(
        _refused("right moves blanks to the front of the column's length"),
        None,
        "right(s)",
    ),
    "compress": Function(_compress, None, "compress(s)", TEXT, (1, 3)),
    "scan": Function(_scan, None, "scan(s, 1)", TEXT, (2, 4)),
    "substr": Function(_substr, None, "substr(s, 1, 2)", TEXT, (2, 3)),
    "index": Function(_index, 0, "index(s, 'a')", NUMBER, (2, 2)),
    "find": Function(_find, 0, "find(s, 'a')", NUMBER, (2, 4)),
    "tranwrd": Function(_tranwrd, None, "tranwrd(s, 'a', 'b')", TEXT, (3, 3)),
    "cat": Function(_cat, None, "cat(s, t)", TEXT, MANY),
    "cats": Function(_cats, None, "cats(s, t)", TEXT, MANY),
    "catt": Function(_catt, None, "catt(s, t)", TEXT, MANY),
    "catx": Function(_catx, None, "catx('-', s, t)", TEXT, (3, 99)),
    "length": Function(_length, 1, "length(s)", NUMBER),
    "lengthn": Function(_lengthn, 0, "lengthn(s)", NUMBER),
    # numbers
    "round": Function(_round, None, "round(n, 0.01)", NUMBER, (1, 2)),
    "int": Function(_int, None, "int(n)", NUMBER),
    "ceil": Function(
        lambda a, k: _call("ceil", a[0]), None, "ceil(n)", NUMBER
    ),
    "floor": Function(
        lambda a, k: _call("floor", a[0]), None, "floor(n)", NUMBER
    ),
    "abs": Function(lambda a, k: exp.Abs(this=a[0]), None, "abs(n)", NUMBER),
    "sqrt": Function(_sqrt, None, "sqrt(n)", NUMBER),
    "mod": Function(_mod, None, "mod(n, m)", NUMBER, (2, 2)),
    "log": Function(_log, None, "log(n)", NUMBER),
    "log10": Function(_log10, None, "log10(n)", NUMBER),
    "exp": Function(lambda a, k: _call("exp", a[0]), None, "exp(n)", NUMBER),
    "coalesce": Function(_coalesce, None, "coalesce(n, m)", "", MANY),
    "coalescec": Function(_coalesce, None, "coalescec(s, t)", TEXT, MANY),
    "rowsum": Function(_row_sum, None, "sum(n, m)", NUMBER, MANY),
    "rowmax": Function(_row_pick("max"), None, "max(n, m)", NUMBER, MANY),
    "rowmin": Function(_row_pick("min"), None, "min(n, m)", NUMBER, MANY),
    "rowmean": Function(_row_mean, None, "mean(n, m)", NUMBER, MANY),
    "rown": Function(_row_n, 0, "n(n, m)", NUMBER, MANY),
    "rownmiss": Function(_row_nmiss, 2, "nmiss(n, m)", NUMBER, MANY),
    "missing": Function(_missing, 1, "missing(n)", NUMBER),
    "ifn": Function(_ifn, 3, "ifn(n, 1, 2, 3)", NUMBER, (3, 4)),
    "ifc": Function(_ifc, "c", "ifc(n, 'a', 'b', 'c')", TEXT, (3, 4)),
    # dates
    "today": Function(_today, NO_ARGUMENT, "today()", DATE, (0, 0)),
    "date": Function(_today, NO_ARGUMENT, "date()", DATE, (0, 0)),
    "datetime": Function(
        _datetime, NO_ARGUMENT, "datetime()", TIMESTAMP, (0, 0)
    ),
    "datepart": Function(_datepart, None, "datepart(d)", DATE),
    "timepart": Function(_timepart, None, "timepart(d)"),
    "year": Function(_part("YEAR"), None, "year(d)", NUMBER),
    "month": Function(_part("MONTH"), None, "month(d)", NUMBER),
    "day": Function(_part("DAY"), None, "day(d)", NUMBER),
    "qtr": Function(_part("QUARTER"), None, "qtr(d)", NUMBER),
    "week": Function(_week, None, "week(d)", NUMBER, (1, 2)),
    "weekday": Function(_weekday, None, "weekday(d)", NUMBER),
    "mdy": Function(_mdy, None, "mdy(n, 1, 2026)", DATE, (3, 3)),
    "dhms": Function(_dhms, None, "dhms(d, 1, 2, 3)", TIMESTAMP, (4, 4)),
    "intnx": Function(_intnx, None, "intnx('month', d, 1)", DATE, (3, 4)),
    "intck": Function(_intck, None, "intck('month', d, d)", NUMBER, (3, 4)),
    "input": Function(_input, None, "input(s, yymmdd10.)", "", (2, 2)),
    "put": Function(_put, "         .", "put(d, yymmdd10.)", TEXT, (2, 2)),
}
