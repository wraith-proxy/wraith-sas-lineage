"""SAS's words and literals in a query, written as plain SQL text.

This runs before `sqlglot` sees the query, because for these `sqlglot` gives
a wrong query and no error: `'x'n` becomes the text `x` under the name `n`,
`calculated c` becomes `calculated AS c`, `"abc"` becomes a column, `?` is
passed through. Each rule is one entry of `RULES`, in the order they run.

What SAS does with the rows is not decided here; see `sas_rows`.

Where only the columns of a step are asked for, `column_text` runs passes of
its own through the same `to_sql`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import replace
from datetime import date, datetime

from sqlglot import Dialect

from sas_lineage.translator import sas_functions
from sas_lineage.translator.refused import Refused, only_columns
from sas_lineage.translator.tokens import Tok, lex

CALCULATED = "sas_calculated__"
ROW_FUNCTIONS = {
    "sum": "sas_rowsum",
    "min": "sas_rowmin",
    "max": "sas_rowmax",
    "mean": "sas_rowmean",
    "n": "sas_rown",
    "nmiss": "sas_rownmiss",
}
ONE_COLUMN = {"mean": "avg", "n": "count"}
ACROSS_COLUMNS = {
    "avg",
    "std",
    "stderr",
    "var",
    "range",
    "median",
    "css",
    "uss",
    "cv",
}
NAMES = {"IDENTIFIER", "QUOTED_NAME"}
RESERVED = frozenset(
    word.lower()
    for dialect in ("duckdb", "bigquery")
    for word in Dialect.get_or_raise(dialect).generator_class.RESERVED_KEYWORDS
)
NUMBERS = {
    "INTEGER_LITERAL",
    "FLOAT_LITERAL",
    "FLOAT_EXPONENT_LITERAL",
}
SQL_WORDS = {
    "KW_EQ": "=",
    "KW_NE": "<>",
    "NE": "<>",
    "LTGT": "<>",
    "KW_LT": "<",
    "KW_LE": "<=",
    "KW_GT": ">",
    "KW_GE": ">=",
    "EXCL2": "||",
    "BPIPE2": "||",
    "NOT": " not ",
    "AMP": " and ",
    "PIPE": " or ",
    "EXCL": " or ",
    "BPIPE": " or ",
}
NOT_SQL = {
    "SOUNDS_LIKE": "=* (sounds like)",
    "GTLT": ">< (lower of two)",
    "KW_EQT": "eqt",
    "KW_NET": "net",
    "KW_LTT": "ltt",
    "KW_LET": "let",
    "KW_GTT": "gtt",
    "KW_GET": "get",
}
OPERATOR_WORDS = {
    "KW_EQ",
    "KW_NE",
    "KW_LT",
    "KW_LE",
    "KW_GT",
    "KW_GE",
    "KW_CONTAINS",
    "KW_EQT",
    "KW_NET",
    "KW_LTT",
    "KW_LET",
    "KW_GTT",
    "KW_GET",
}
ENDS_OPERAND = (
    NAMES
    | NUMBERS
    | {
        "STRING_LITERAL",
        "NAME_LITERAL",
        "DATE_LITERAL",
        "DATE_TIME_LITERAL",
        "TIME_LITERAL",
        "RPAREN",
    }
)
LITERALS_READ = NUMBERS | {
    "STRING_LITERAL",
    "NAME_LITERAL",
    "DATE_LITERAL",
    "DATE_TIME_LITERAL",
    "TIME_LITERAL",
}
MONTHS = [
    "JAN",
    "FEB",
    "MAR",
    "APR",
    "MAY",
    "JUN",
    "JUL",
    "AUG",
    "SEP",
    "OCT",
    "NOV",
    "DEC",
]
DATE_TEXT = re.compile(r"(\d{1,2})([A-Za-z]{3})(\d{4}|\d{2})", re.ASCII)
TIME_TEXT = re.compile(r"(\d{1,2}):(\d{2})(?::(\d{2})(\.\d+)?)?", re.ASCII)
Pass = Callable[[list[Tok]], list[Tok]]


def to_sql(text: str, rules: Iterable[Pass] | None = None) -> str:
    """Converts SAS query text to plain SQL, or refuses it.

    SAS with no certain SQL form is refused, and the error names it. The rules
    given run in place of RULES.

    Args:
        text: The SAS query text to convert.
        rules: Rules to run in place of RULES, in order, or None to use RULES.

    Returns:
        The query as plain SQL text.

    Raises:
        Refused: The text could not be read, or it holds SAS with no certain
            SQL form.
    """
    pieces = lex(text)
    if text.strip() and not pieces:
        raise Refused("the text could not be read")
    pieces = _guard(pieces)
    for rule in RULES.values() if rules is None else rules:
        pieces = rule(pieces)
    text = ""
    for piece in pieces:
        # `5--3` is a sum in SAS, and `--` starts a comment in SQL
        apart = text.endswith("-") and piece.text.startswith("-")
        text += f" {piece.text}" if apart else piece.text
    return text


def _tok(kind: str, text: str) -> Tok:
    """Builds a token of the given kind and text.

    The token has no source position and is not hidden, since it is made here
    rather than read from the text.

    Args:
        kind: The token kind, such as WS or SQL.
        text: The text the token holds.

    Returns:
        The token, with no source position.
    """
    return Tok(kind, text, 0, 0, 0, 0, False)


def _guard(pieces: list[Tok]) -> list[Tok]:
    """Refuses pieces SQL cannot carry, and blanks out comments.

    Comments become a space. Macro code, and the quoting that the lexer hides,
    is not worked out here, so it is refused rather than dropped, and the
    reason names it. So does a pass-through to another database.

    Args:
        pieces: The lexed tokens of the query, in order.

    Returns:
        The tokens to keep, with comments turned into spaces.

    Raises:
        Refused: The query has macro code, hidden text, a literal with no SQL
            form, a pass-through query, or a UNION that lines columns up by
            name.
    """
    kept = []
    for i, piece in enumerate(pieces):
        if piece.kind == "MACRO_VAR_RESOLVE":
            name = pieces[i + 1].text if i + 1 < len(pieces) else ""
            raise Refused(f"the macro variable &{name} is not worked out")
        if piece.kind.startswith(("MACRO_", "KWM_", "MAC_")):
            raise Refused(
                f"the macro code {piece.text.strip()} is not worked out"
            )
        if piece.hidden and piece.kind != "WS":
            if "COMMENT" not in piece.kind:
                raise Refused(
                    f"the macro text {piece.text.strip()} is not worked out"
                )
            piece = _tok("WS", " ")
        if (
            piece.kind.endswith("_LITERAL")
            and piece.kind not in LITERALS_READ
            and not only_columns()
        ):
            raise Refused(f"the literal {piece.text} has no SQL form")
        kept.append(piece)
    words = [p.text.lower() for p in kept if p.kind != "WS"]
    for first, second in zip(words, words[1:]):
        if first == "connection" and second == "to":
            raise Refused("a pass-through query to another database")
        if (first, second) == ("outer", "union") or (
            first == "union" and second in {"corr", "corresponding"}
        ):
            raise Refused(f"`{first} {second}` lines columns up by name")
    _guard_clauses(kept)
    return kept


def _guard_clauses(pieces: list[Tok]) -> None:
    """Refuses INTO : and data set options that SQL misreads.

    SQL reads these as something else: `into :name` puts a value in a macro
    variable, and options after a table name are SAS's keep=, where= and the
    like.

    Args:
        pieces: The lexed tokens of the query, in order.

    Raises:
        Refused: The query has `into :` or data set options after a table name.
    """
    for i, piece in enumerate(pieces):
        after = _next(pieces, i)
        if piece.kind == "KW_INTO" and after is not None:
            if pieces[after].kind == "COLON":
                raise Refused("`into :` puts a value in a macro variable")
        if piece.kind in {"KW_FROM", "KW_JOIN"} and after is not None:
            end = after
            while (
                end + 2 < len(pieces)
                and pieces[end + 1].kind == "DOT"
                and _is_word(pieces[end + 2])
            ):
                end += 2
            if end + 1 < len(pieces) and pieces[end + 1].kind == "LPAREN":
                name = "".join(p.text for p in pieces[after : end + 1])
                raise Refused(f"data set options after the table {name}")


def _next(pieces: list[Tok], i: int) -> int | None:
    """Finds the index of the next token that is not a space.

    Args:
        pieces: The lexed tokens to search.
        i: The index to search after.

    Returns:
        The index of the next non-space token, or None if there is none.
    """
    for j in range(i + 1, len(pieces)):
        if pieces[j].kind != "WS":
            return j
    return None


def _previous(pieces: list[Tok], i: int) -> int | None:
    """Finds the index of the previous token that is not a space.

    Args:
        pieces: The lexed tokens to search.
        i: The index to search before.

    Returns:
        The index of the previous non-space token, or None if there is none.
    """
    for j in range(i - 1, -1, -1):
        if pieces[j].kind != "WS":
            return j
    return None


def _is_column_word(pieces: list[Tok], i: int) -> bool:
    """Tells whether the token at i is a column name.

    A word the lexer gives a keyword kind, such as `id` or `label`, that SQL
    does not reserve is a column, as is any word after a `.` that qualifies it.

    Args:
        pieces: The lexed tokens of the query.
        i: The index of the token to check.

    Returns:
        True if the token is a column name, otherwise False.
    """
    piece = pieces[i]
    if not _is_word(piece):
        return False
    before = _previous(pieces, i)
    if before is not None and pieces[before].kind == "DOT":
        return _qualifier_dot(pieces, before)
    return piece.kind.startswith("KW_") and piece.text.lower() not in RESERVED


def _column_words(pieces: list[Tok]) -> list[Tok]:
    """Turns operator words that name a column back into names.

    `ne`, `eq`, `lt`, `contains` and the like are operators only between two
    values. Anywhere else, such as after `select`, `where`, a comma or a `.`,
    they are column names. `not` is left as it was, as in `a not contains 'x'`.
    A column with a keyword kind ends a value, so `ne` after `y.id` is an
    operator.

    Args:
        pieces: The lexed tokens of the query, in order.

    Returns:
        The tokens, with operator words that name a column changed to
        identifiers.
    """
    out = []
    ends_operand = False
    for i, piece in enumerate(pieces):
        if piece.kind == "WS":
            out.append(piece)
            continue
        if piece.kind in OPERATOR_WORDS:
            if ends_operand:
                ends_operand = False
            else:
                piece = replace(piece, kind="IDENTIFIER")
                ends_operand = True
        elif piece.kind == "DOT":
            ends_operand = not _qualifier_dot(pieces, i)
        elif piece.kind == "KW_NOT":
            pass
        else:
            ends_operand = piece.kind in ENDS_OPERAND or _is_column_word(
                pieces, i
            )
        out.append(piece)
    return out


def _calculated(pieces: list[Tok]) -> list[Tok]:
    """Replaces `calculated c` with a quoted column name.

    PROC SQL reads `calculated c` as a column it swaps for the expression that
    `c` stands for, so the name is kept under a marked prefix.

    Args:
        pieces: The lexed tokens of the query, in order.

    Returns:
        The tokens, with each `calculated` name replaced by a quoted name.

    Raises:
        Refused: `calculated` is not followed by a column name.
    """
    out = []
    i = 0
    while i < len(pieces):
        piece = pieces[i]
        j = _next(pieces, i)
        if piece.kind == "KW_CALCULATED" and j is not None:
            name = pieces[j]
            if name.kind == "IDENTIFIER":
                out.append(_quoted(CALCULATED + name.text))
            elif name.kind == "NAME_LITERAL":
                out.append(_quoted(CALCULATED + _name_of(name.text)))
            else:
                raise Refused("`calculated` without a column name")
            i = j + 1
            continue
        out.append(piece)
        i += 1
    return out


def _quoted(name: str) -> Tok:
    """Makes a quoted SQL name token from a name.

    Args:
        name: The name, which may hold double quotes.

    Returns:
        A token of kind QUOTED_NAME, with any double quotes inside doubled.
    """
    return _tok("QUOTED_NAME", '"' + name.replace('"', '""') + '"')


def _name_of(literal: str) -> str:
    """Gets the name inside a SAS name literal.

    The quotes are removed and doubled quotes are made single, as in `'Driver
    Name'n`.

    Args:
        literal: A name literal, such as 'Driver Name'n.

    Returns:
        The name it holds, without quotes.
    """
    quote = literal[0]
    return literal[1:-2].replace(quote * 2, quote)


def _name_literals(pieces: list[Tok]) -> list[Tok]:
    """Turns name literals into quoted SQL names.

    `'Driver Name'n` becomes the quoted name `"Driver Name"`.

    Args:
        pieces: The lexed tokens of the query, in order.

    Returns:
        The tokens, with each name literal made a quoted name.
    """
    return [
        _quoted(_name_of(p.text)) if p.kind == "NAME_LITERAL" else p
        for p in pieces
    ]


def _sql_string(content: str) -> str:
    """Wraps text as an SQL string literal.

    Single quotes in the text are doubled, as SQL needs.

    Args:
        content: The text to quote.

    Returns:
        The text in single quotes, with its single quotes doubled.
    """
    return "'" + content.replace("'", "''") + "'"


def _double_quoted(pieces: list[Tok]) -> list[Tok]:
    """Turns SAS double-quoted text into SQL string literals.

    In SAS a double-quoted value is text, but in SQL double quotes name a
    column, so these become single-quoted strings.

    Args:
        pieces: The lexed tokens of the query, in order.

    Returns:
        The tokens, with double-quoted text made SQL string literals.
    """
    out = []
    for p in pieces:
        if p.kind == "STRING_LITERAL" and p.text.startswith('"'):
            p = _tok(
                "STRING_LITERAL", _sql_string(p.text[1:-1].replace('""', '"'))
            )
        out.append(p)
    return out


def _literal_parts(literal: str, suffix: int) -> str:
    """Gets the text between a literal's quotes and suffix.

    Args:
        literal: A SAS literal, such as '01JAN2026'd.
        suffix: The number of letters after the closing quote.

    Returns:
        The text between the opening and closing quotes.
    """
    return literal[1 : -(suffix + 1)]


def _date(text: str, literal: str) -> date:
    """Reads DDMONYYYY text as a date.

    Args:
        text: The text inside a date literal, such as 01JAN2026.
        literal: The whole literal, for error messages.

    Returns:
        The date the text names.

    Raises:
        Refused: The text is not DDMONYYYY, or the year or day is not valid.
    """
    found = DATE_TEXT.fullmatch(text)
    if not found or found.group(2).upper() not in MONTHS:
        raise Refused(f"the date literal {literal} is not DDMONYYYY")
    try:
        year = sas_functions.full_year(int(found.group(3)))
    except Refused as why:
        raise Refused(f"the date literal {literal}: {why}")
    try:
        return date(
            year,
            MONTHS.index(found.group(2).upper()) + 1,
            int(found.group(1)),
        )
    except ValueError:
        raise Refused(f"the date literal {literal} is not a date")


def _clock(text: str, literal: str) -> tuple[int, int, int, str]:
    """Reads an hh:mm:ss time from text as its parts.

    Args:
        text: The clock text, such as 10:30:00.
        literal: The whole literal, for error messages.

    Returns:
        The hour, minute, second and any fraction text.

    Raises:
        Refused: The text is not hh:mm:ss, or a field is out of range.
    """
    found = TIME_TEXT.fullmatch(text)
    if not found:
        raise Refused(f"the time literal {literal} is not hh:mm:ss")
    hour, minute = int(found.group(1)), int(found.group(2))
    second = int(found.group(3) or 0)
    if hour > 23 or minute > 59 or second > 59:
        raise Refused(f"the time literal {literal} is not a time")
    return hour, minute, second, found.group(4) or ""


def _time_literals(pieces: list[Tok]) -> list[Tok]:
    """Turns SAS date and time literals into SQL values.

    A SAS date literal becomes a date, a datetime literal becomes a timestamp,
    and a time literal becomes the seconds since midnight, as SAS keeps them.

    Args:
        pieces: The lexed tokens of the query, in order.

    Returns:
        The tokens, with date and time literals turned into SQL values.
    """
    out = []
    for p in pieces:
        if p.kind == "DATE_LITERAL":
            day = _date(_literal_parts(p.text, 1), p.text)
            p = _tok("SQL", f"date '{day.isoformat()}'")
        elif p.kind == "DATE_TIME_LITERAL":
            inner = _literal_parts(p.text, 2)
            day_text, _, clock = inner.partition(":")
            day = _date(day_text, p.text)
            hour, minute, second, fraction = _clock(clock, p.text)
            stamp = datetime(
                day.year, day.month, day.day, hour, minute, second
            )
            p = _tok("SQL", f"timestamp '{stamp.isoformat(' ')}{fraction}'")
        elif p.kind == "TIME_LITERAL":
            hour, minute, second, fraction = _clock(
                _literal_parts(p.text, 1), p.text
            )
            p = _tok("SQL", f"{hour * 3600 + minute * 60 + second}{fraction}")
        out.append(p)
    return out


NOT_COMPARISON = {
    "ASSIGN": "<>",
    "LT": ">=",
    "GT": "<=",
    "LE": ">",
    "GE": "<",
}


def _not_comparisons(pieces: list[Tok]) -> list[Tok]:
    """Joins `not` with a comparison into one SQL operator.

    `a not = b`, `a not < b` and `a ^> b` become the one symbol that means not
    equal, not less or not greater. `!=` is one piece, so its `!` is not taken
    for `or`.

    Args:
        pieces: The lexed tokens of the query, in order.

    Returns:
        The tokens, with each negated comparison as one symbol.
    """
    out: list[Tok] = []
    skip = -1
    for i, piece in enumerate(pieces):
        if i <= skip:
            continue
        j = _next(pieces, i)
        if piece.kind == "EXCL" and j == i + 1 and pieces[j].kind == "ASSIGN":
            out.append(_tok("ASSIGN", "!="))
            skip = j
            continue
        if (
            piece.kind in {"KW_NOT", "NOT"}
            and j is not None
            and pieces[j].kind in NOT_COMPARISON
            and out
            and any(p.kind != "WS" for p in out)
        ):
            out.append(_tok("SQL", NOT_COMPARISON[pieces[j].kind]))
            skip = j
            continue
        out.append(piece)
    return out


def _operators(pieces: list[Tok]) -> list[Tok]:
    """Turns SAS operator words and symbols into SQL ones.

    `ne`, `^=`, `~=`, `¬=` and `<>` are not equal; `lt le gt ge eq` are the
    symbols; `!!` and `¦¦` join text; `^` and `&` are not and and; `|`, `!` and
    `¦` are or.

    Args:
        pieces: The lexed tokens of the query, in order.

    Returns:
        The tokens, with SAS operators replaced by SQL ones.

    Raises:
        Refused: The query uses an operator that has no SQL form.
    """
    out = []
    for p in _not_comparisons(pieces):
        if p.kind in NOT_SQL:
            raise Refused(f"the operator {NOT_SQL[p.kind]} has no SQL form")
        if p.kind in SQL_WORDS:
            p = _tok("SQL", SQL_WORDS[p.kind])
        out.append(p)
    return out


def _qualifier_dot(pieces: list[Tok], i: int) -> bool:
    """Tells whether a dot joins a table name to a column.

    Args:
        pieces: The tokens of the statement being rewritten.
        i: Index of the dot token to check.

    Returns:
        True when the dot sits between a name and a name or star.
    """
    before = pieces[i - 1] if i else None
    after = pieces[i + 1] if i + 1 < len(pieces) else None
    return bool(
        before
        and after
        and _is_word(before)
        and (_is_word(after) or after.kind == "STAR")
    )


def _is_word(piece: Tok) -> bool:
    """Tells whether a token is a name, even a reserved one.

    A name, or a word SAS reserves that is still a column's name, such as
    `label`.

    Args:
        piece: The token to check.

    Returns:
        True when the token is a name or a word made of letters, digits and
        underscores.
    """
    return piece.kind in NAMES or bool(
        re.fullmatch(r"[A-Za-z_]\w*", piece.text)
    )


def _missing_dot(pieces: list[Tok]) -> list[Tok]:
    """Replaces a lone dot with a typed missing number.

    A lone `.` is a missing number: `cast(null as double)`, so that the column
    it is compared with is known to be a number. `.a` to `.z` and `._` are
    kinds of missing that SQL cannot tell apart, so they are refused.

    Args:
        pieces: The tokens of the statement being rewritten.

    Returns:
        The tokens with each lone dot replaced by a null cast to double.

    Raises:
        Refused: When a dot follows a format or names a special missing value
            such as .a.
    """
    out = []
    i = 0
    while i < len(pieces):
        piece = pieces[i]
        if piece.kind == "DOT" and not _qualifier_dot(pieces, i):
            if i and _is_word(pieces[i - 1]):
                raise Refused(
                    f"the format or informat `{pieces[i - 1].text}.` of "
                    "put or input"
                )
            after = pieces[i + 1] if i + 1 < len(pieces) else None
            if (
                after
                and after.kind == "IDENTIFIER"
                and re.fullmatch(r"[A-Za-z_]", after.text)
            ):
                raise Refused(f"the special missing value .{after.text}")
            out.append(_tok("SQL", "cast(null as double)"))
        else:
            out.append(piece)
        i += 1
    return out


def _is_missing(pieces: list[Tok]) -> list[Tok]:
    """Rewrites `is missing` as `is null` for sqlglot.

    `is missing` is `is null`; `sqlglot` reads `missing` as a column.

    Args:
        pieces: The tokens of the statement being rewritten.

    Returns:
        The tokens with `missing` after `is` or `is not` replaced by null.
    """
    out = []
    for p in pieces:
        if p.kind == "KW_MISSING":
            before = out[_last(out)] if _last(out) is not None else None
            earlier = _last(out, _last(out))
            if before is not None and (
                before.kind == "KW_IS"
                or (
                    before.kind == "KW_NOT"
                    and earlier is not None
                    and out[earlier].kind == "KW_IS"
                )
            ):
                p = _tok("SQL", "null")
        out.append(p)
    return out


def _last(pieces: list[Tok], before: int | None = None) -> int | None:
    """Finds the last non-space token before a position.

    Args:
        pieces: The tokens to search.
        before: Index to search before, or None to search from the end.

    Returns:
        Index of the last token that is not a space, or None if there is none.
    """
    end = len(pieces) if before is None else before
    for j in range(end - 1, -1, -1):
        if pieces[j].kind != "WS":
            return j
    return None


def _contains(pieces: list[Tok]) -> list[Tok]:
    """Rewrites `contains` and `?` text tests as LIKE.

    `a contains 'x'` and `a ? 'x'` are `a like '%x%'`, with the `%` and `_` of
    the text escaped. A column on the right is refused.

    Args:
        pieces: The tokens of the statement being rewritten.

    Returns:
        The tokens with each contains test rewritten as a LIKE with an escape.

    Raises:
        Refused: When the right side of contains is not a text literal.
    """
    out = []
    i = 0
    while i < len(pieces):
        piece = pieces[i]
        if piece.kind in {"KW_CONTAINS", "QUESTION"}:
            j = _next(pieces, i)
            if j is None or pieces[j].kind != "STRING_LITERAL":
                raise Refused("`contains` with something other than a text")
            quote = pieces[j].text[0]
            content = pieces[j].text[1:-1].replace(quote * 2, quote)
            escaped = re.sub(r"([!%_])", r"!\1", content)
            out.append(
                _tok(
                    "SQL",
                    f"like {_sql_string('%' + escaped + '%')} escape '!'",
                )
            )
            i = j + 1
            continue
        out.append(piece)
        i += 1
    return out


def _matching(pieces: list[Tok], opening: int) -> int:
    """Finds the bracket that closes the one at an index.

    Args:
        pieces: The tokens to search.
        opening: Index of the opening bracket.

    Returns:
        Index of the bracket that closes the one at opening.

    Raises:
        Refused: When the bracket never closes.
    """
    depth = 0
    for j in range(opening, len(pieces)):
        if pieces[j].kind == "LPAREN":
            depth += 1
        elif pieces[j].kind == "RPAREN":
            depth -= 1
            if depth == 0:
                return j
    raise Refused("a bracket that never closes")


def _opening(pieces: list[Tok], closing: int) -> int:
    """Finds the bracket that opens the one at an index.

    Args:
        pieces: The tokens to search.
        closing: Index of the closing bracket.

    Returns:
        Index of the bracket that opens the one at closing.

    Raises:
        Refused: When the bracket never opens.
    """
    depth = 0
    for j in range(closing, -1, -1):
        if pieces[j].kind == "RPAREN":
            depth += 1
        elif pieces[j].kind == "LPAREN":
            depth -= 1
            if depth == 0:
                return j
    raise Refused("a bracket that never opens")


def _arguments(pieces: list[Tok], opening: int) -> int:
    """Counts the arguments of a call.

    How many arguments the call that opens at `opening` has.

    Args:
        pieces: The tokens of the statement being read.
        opening: Index of the opening bracket of the call.

    Returns:
        The number of arguments, counting one for a call with no commas.

    Raises:
        Refused: When the call's bracket never closes.
    """
    closing = _matching(pieces, opening)
    depth = 0
    count = 1
    for p in pieces[opening + 1 : closing]:
        if p.kind == "LPAREN":
            depth += 1
        elif p.kind == "RPAREN":
            depth -= 1
        elif p.kind == "COMMA" and depth == 0:
            count += 1
    return count


def _row_functions(pieces: list[Tok]) -> list[Tok]:
    """Maps row and one-column SAS functions to their meanings.

    `sum(a, b)`, `min(a, b)`, `max(a, b)`, `mean`, `n` and `nmiss` work across
    columns and skip missing values; with one argument `sum`, `min` and `max`
    are the aggregates, and `mean` and `n` are `avg` and `count`. Any other
    function over several columns is refused.

    Args:
        pieces: The tokens of the statement being rewritten.

    Returns:
        The tokens with function names replaced by their SQL meanings.

    Raises:
        Refused: When a function that cannot work across columns is called with
            several arguments.
    """
    out = []
    for i, piece in enumerate(pieces):
        j = _next(pieces, i)
        name = piece.text.lower()
        if (
            piece.kind == "IDENTIFIER"
            and j is not None
            and pieces[j].kind == "LPAREN"
            and not _after_dot(pieces, i)
        ):
            many = _arguments(pieces, j) > 1
            if many and name in ROW_FUNCTIONS:
                piece = _tok("IDENTIFIER", ROW_FUNCTIONS[name])
            elif many and name in ACROSS_COLUMNS:
                raise Refused(f"`{name}` across columns")
            elif not many and name in ONE_COLUMN:
                piece = _tok("IDENTIFIER", ONE_COLUMN[name])
        out.append(piece)
    return out


def _after_dot(pieces: list[Tok], i: int) -> bool:
    """Tells whether a token follows a dot.

    Args:
        pieces: The tokens of the statement being read.
        i: Index of the token to check.

    Returns:
        True when the nearest token before index i is a dot.
    """
    before = _previous(pieces, i)
    return before is not None and pieces[before].kind == "DOT"


def _sas_functions(pieces: list[Tok]) -> list[Tok]:
    """Renames known SAS functions to sas_ names for sqlglot.

    A SAS function is named `sas_<name>`, so that `sqlglot` reads it as a plain
    call of that name and never as one of its own with another meaning or other
    arguments.

    Args:
        pieces: The tokens of the statement being rewritten.

    Returns:
        The tokens with known SAS function names prefixed with sas_.
    """
    out = []
    for i, piece in enumerate(pieces):
        j = _next(pieces, i)
        if (
            piece.kind != "WS"
            and _is_word(piece)
            and j is not None
            and pieces[j].kind == "LPAREN"
            and not _after_dot(pieces, i)
            and not piece.text.lower().startswith("sas_")
            and piece.text.lower() not in TYPED_BY_SQLGLOT
            and sas_functions.known(piece.text)
        ):
            piece = _tok("IDENTIFIER", f"sas_{piece.text.lower()}")
        out.append(piece)
    return out


# `sqlglot` reads these as its own Trim and Coalesce, which the rules of
# `sas_rows` (`not_null`, the text proof, the trailing-blank rule) know by
# type; renamed to `sas_trim` they would be plain calls those rules cannot
# see. SAS and SQL give the same for them, so nothing is lost.
TYPED_BY_SQLGLOT = {"trim", "coalesce"}
FORMAT_CALLS = {"input", "put"}
FORMAT_TEXT = re.compile(r"\$?[A-Za-z_]*\d*\.\d*")


def _formats(
    pieces: list[Tok], shape: re.Pattern[str] = FORMAT_TEXT
) -> list[Tok]:
    """Turns the format of put and input into a text literal.

    The format or informat, the last argument of `put` and `input`
    (`yymmdd10.`, `8.`), as a text for the function to read.

    Args:
        pieces: The tokens of the statement being rewritten.
        shape: Pattern that a format text must match to be kept.

    Returns:
        The tokens with each matching format argument replaced by one text
        literal.
    """
    cut: dict[int, Tok | None] = {}
    for i, piece in enumerate(pieces):
        j = _next(pieces, i)
        if not (
            piece.text.lower() in FORMAT_CALLS
            and _is_word(piece)
            and j is not None
            and pieces[j].kind == "LPAREN"
            and not _after_dot(pieces, i)
        ):
            continue
        closing = _matching(pieces, j)
        depth, last = 0, None
        for k in range(j + 1, closing):
            if pieces[k].kind == "LPAREN":
                depth += 1
            elif pieces[k].kind == "RPAREN":
                depth -= 1
            elif pieces[k].kind == "COMMA" and depth == 0:
                last = k
        if last is None:
            continue
        text = "".join(p.text for p in pieces[last + 1 : closing]).strip()
        if shape.fullmatch(text):
            cut[last + 1] = _tok("STRING_LITERAL", _sql_string(text))
            cut.update({k: None for k in range(last + 2, closing)})
    return [cut.get(k, p) for k, p in enumerate(pieces) if cut.get(k, p)]


MODIFIERS = {"format", "informat", "label", "transcode", "length"}
SELECT_ENDS = {"from", "into", "union", "except", "intersect", "outer"}


def _select_items(pieces: list[Tok]) -> list[tuple[int, int]]:
    """Finds the span of each item in a select list.

    The `[start, end)` of every select-list item, in a query, a bracketed
    subquery or an inline view.

    Args:
        pieces: The tokens of the statement being read.

    Returns:
        A list of (start, end) index pairs, one for each select-list item.
    """
    items: list[tuple[int, int]] = []
    frames: list[int | None] = [None]
    for i, piece in enumerate(pieces):
        start = frames[-1]
        if piece.kind == "LPAREN":
            frames.append(None)
        elif piece.kind == "RPAREN":
            if start is not None:
                items.append((start, i))
            if len(frames) > 1:
                frames.pop()
        elif piece.kind == "KW_SELECT":
            frames[-1] = i + 1
        elif start is not None and (
            piece.kind == "COMMA" or piece.text.lower() in SELECT_ENDS
        ):
            items.append((start, i))
            frames[-1] = i + 1 if piece.kind == "COMMA" else None
    if frames[0] is not None:
        items.append((frames[0], len(pieces)))
    return items


def _ends_value(piece: Tok) -> bool:
    """Tells whether a token can end a value, not an operator.

    Args:
        piece: The token to check.

    Returns:
        True when the token can be the last token of a value.
    """
    return piece.kind not in OPERATOR_WORDS and (
        piece.kind in ENDS_OPERAND
        or piece.kind == "KW_END"
        or (
            piece.kind.startswith("KW_")
            and _is_word(piece)
            and piece.text.lower() not in RESERVED
        )
    )


# A format named with no `format=`: it ends in its dot and width.
_FORMAT_NAME = re.compile(r"\$?\w*\.\d*")


def _column_modifiers(pieces: list[Tok]) -> list[Tok]:
    """Strips display-only modifiers from select-list items.

    `format=`, `informat=`, `label=` and `transcode=` after a select item, and
    a quoted label or a format with no `=`, change how a column is shown and
    never its rows, so they are taken out. `length=n` is kept as a call of
    `sas_cutlength`, which `sas_rows` works out once the types are known. Only
    the select list is read: a `label` in a `where` or a call is a column.

    Args:
        pieces: The tokens of the statement being rewritten.

    Returns:
        The tokens with display-only modifiers removed from the select list.
    """
    cut: dict[int, list[Tok]] = {}
    for start, end in _select_items(pieces):
        cut[start] = _modified(pieces[start:end])
        cut.update({k: [] for k in range(start + 1, end)})
    return [t for k, p in enumerate(pieces) for t in cut.get(k, [p])]


def _modified(item: list[Tok], sized: bool = True) -> list[Tok]:
    """Strips modifiers from one select item, sizing if asked.

    Args:
        item: The tokens of one select-list item.
        sized: Whether to rewrite a length modifier as sas_cutlength.

    Returns:
        The tokens of the item with its modifiers removed.
    """
    out: list[Tok] = []
    size: str | None = None
    depth, j = 0, 0
    while j < len(item):
        piece = item[j]
        depth += piece.kind == "LPAREN"
        depth -= piece.kind == "RPAREN"
        last = _last(out)
        if depth == 0 and last is not None and _ends_value(out[last]):
            end = _modifier_end(item, j)
            if end is not None:
                if piece.text.lower() == "length":
                    size = item[end - 1].text
                j = end
                continue
            if piece.kind == "STRING_LITERAL":
                j += 1
                continue
        out.append(piece)
        j += 1
    return _cut_text(out, size) if sized and size is not None else out


def _modifier_end(item: list[Tok], j: int) -> int | None:
    """Finds where a select modifier ends, or None.

    Where the modifier that starts at `j` ends, or None where it is not one.

    Args:
        item: The tokens of one select-list item.
        j: Index of the token that may start a modifier.

    Returns:
        Index just past the modifier, or None when no modifier starts at j.
    """
    piece = item[j]
    word = piece.text.lower()
    if word not in MODIFIERS or not _is_word(piece):
        return None
    eq = _next(item, j)
    if eq is None:
        return None
    bare = item[eq].kind != "ASSIGN"
    if bare and word != "format":
        return None
    first = eq if bare else _next(item, eq)
    if first is None:
        return None
    if word == "length":
        return first + 1 if item[first].kind == "INTEGER_LITERAL" else None
    if word == "label":
        return first + 1 if item[first].kind == "STRING_LITERAL" else None
    if word == "transcode":
        return first + 1 if _is_word(item[first]) else None
    end = first
    while end < len(item) and item[end].kind not in {"WS", "COMMA", "RPAREN"}:
        end += 1
    if bare and not _FORMAT_NAME.fullmatch(
        "".join(t.text for t in item[first:end])
    ):
        return None
    return end


def _cut_text(item: list[Tok], size: str) -> list[Tok]:
    """Wraps a select item's value in sas_cutlength.

    `value [as name]` as `sas_cutlength(value, size) as name`. A bare column
    keeps its name.

    Args:
        item: The tokens of one select-list item.
        size: The length text from length=, such as 20.

    Returns:
        The tokens of the item with its value wrapped in sas_cutlength.

    Raises:
        Refused: When a bare expression has no name to keep.
    """
    depth, alias = 0, None
    for k, piece in enumerate(item):
        depth += piece.kind == "LPAREN"
        depth -= piece.kind == "RPAREN"
        if depth == 0 and piece.kind == "KW_AS":
            alias = k
    value, tail = (item, []) if alias is None else (item[:alias], item[alias:])
    text = "".join(p.text for p in value).strip()
    if alias is None:
        names = [p for p in value if p.kind != "WS"]
        if not names or any(p.kind not in NAMES | {"DOT"} for p in names):
            raise Refused(
                f"`length={size}` on `{text}`, which has no name to keep; "
                "SAS names it itself, so give it an `as` name"
            )
        tail = [_tok("SQL", f"as {names[-1].text} ")]
    lead = " " if item and item[0].kind == "WS" else ""
    return [_tok("SQL", f"{lead}sas_cutlength({text}, {size}) "), *tail]


def _atom_end(pieces: list[Tok], start: int) -> int:
    """Finds where the operand starting at an index ends.

    Args:
        pieces: The tokens of the statement being read.
        start: Index of the first token of the operand.

    Returns:
        Index of the last token of the operand.

    Raises:
        Refused: When the operand is not a name, number or bracket.
    """
    piece = pieces[start]
    if piece.kind in NUMBERS | {"ATOM", "SQL"}:
        return start
    if piece.kind == "LPAREN":
        return _matching(pieces, start)
    if piece.kind in NAMES:
        end = start
        while (
            end + 2 < len(pieces)
            and pieces[end + 1].kind == "DOT"
            and pieces[end + 2].kind in NAMES
        ):
            end += 2
        after = _next(pieces, end)
        if after is not None and pieces[after].kind == "LPAREN":
            return _matching(pieces, after)
        return end
    raise Refused("`**` with an operand that is not a name, number or bracket")


def _atom_start(pieces: list[Tok], end: int) -> int:
    """Finds where the operand ending at end begins.

    A bracketed operand starts at its opening bracket, together with any name
    just before the bracket. A dotted name starts at its first part.

    Args:
        pieces: The tokens of the expression being rewritten.
        end: Index of the last token of the operand.

    Returns:
        Index of the first token of the operand.

    Raises:
        Refused: The operand is not a name, a number or a bracketed expression.
    """
    piece = pieces[end]
    if piece.kind in NUMBERS | {"ATOM", "SQL"}:
        return end
    if piece.kind == "RPAREN":
        start = _opening(pieces, end)
        before = _previous(pieces, start)
        if before is not None and pieces[before].kind in NAMES:
            return before
        return start
    if piece.kind in NAMES:
        start = end
        while (
            start >= 2
            and pieces[start - 1].kind == "DOT"
            and pieces[start - 2].kind in NAMES
        ):
            start -= 2
        return start
    raise Refused("`**` with an operand that is not a name, number or bracket")


def _power(pieces: list[Tok]) -> list[Tok]:
    """Rewrites each ** power operator as a power() call.

    Groups from the right, so the last operator is rewritten first. Prefix
    signs stay outside the call: `-a ** 2` is `-(a ** 2)`.

    Args:
        pieces: The tokens of an expression that may contain ** operators.

    Returns:
        The tokens with each power operator replaced by one token that calls
        power().

    Raises:
        Refused: A ** operator has no operand on one side, or its sign has no
            operand.
    """
    pieces = list(pieces)
    while True:
        stars = [i for i, p in enumerate(pieces) if p.kind == "STAR2"]
        if not stars:
            return pieces
        i = stars[-1]
        before, after = _previous(pieces, i), _next(pieces, i)
        if before is None or after is None:
            raise Refused("`**` with a missing operand")
        first = after
        if pieces[first].kind in {"MINUS", "PLUS"}:
            nxt = _next(pieces, first)
            if nxt is None:
                raise Refused("`**` with a missing operand")
            sign, first = pieces[first].text, nxt
        else:
            sign = ""
        end = _atom_end(pieces, first)
        start = _atom_start(pieces, before)
        left = "".join(p.text for p in pieces[start : before + 1]).strip()
        right = sign + "".join(p.text for p in pieces[first : end + 1]).strip()
        pieces[start : end + 1] = [_tok("ATOM", f"power({left}, {right})")]


RULES: dict[str, Pass] = {
    "column words": _column_words,
    # before a rule that folds an item into one piece and hides its strings
    "double-quoted text": _double_quoted,
    "column modifiers": _column_modifiers,
    "calculated": _calculated,
    "name literal": _name_literals,
    "date, time and datetime literals": _time_literals,
    "operator words": _operators,
    "formats": _formats,
    "missing value": _missing_dot,
    "is missing": _is_missing,
    "contains": _contains,
    "power": _power,
    "functions across columns": _row_functions,
    "SAS functions": _sas_functions,
}


VARIABLE_RANGE = re.compile(r"([A-Za-z_]\w*?)(\d+)")


# the most a range is written out as, tables and names of any kind: a
# mistyped end would ask for millions
MOST_TABLES = 10_000
MOST_NAMES = 1_000_000

# a data set's options, brackets nested two deep
_OPTION_LIST = r"\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)"
# options are matched first, so nothing inside them is taken for a range;
# those written after a range hold for every table of it
_OPTIONS_OR_RANGE = re.compile(
    rf"{_OPTION_LIST}|(?<![\w.&-])(?:([a-z_]\w*)\.)?([a-z_]\w*)\s*-\s*"
    r"(?:([a-z_]\w*)\.)?([a-z_]\w*)(?![\w.&-])"
    rf"(\s*{_OPTION_LIST})?",
    re.I,
)


def _too_many(first: str, last: str) -> bool:
    """Tells whether a numbered name range is too long.

    Only ranges where both names end in numbers are checked, against the
    largest span SAS allows.

    Args:
        first: The first name of the range, such as `q1`.
        last: The last name of the range, such as `q9`.

    Returns:
        True when both names are numbered and their numbers are at least the
        limit apart. False otherwise.
    """
    ends = [VARIABLE_RANGE.fullmatch(name) for name in (first, last)]
    if not all(ends):
        return False
    low, high = (int(end.group(2)) for end in ends)
    return abs(high - low) >= MOST_TABLES


def expand_table_ranges(text: str, backwards: bool = True) -> str:
    """Writes each numbered data set range out in full.

    A range that SAS would refuse stays as written.

    Args:
        text: A data set list that may contain numbered ranges.
        backwards: Whether a range written from last to first is also expanded.

    Returns:
        The data set list with each expandable range written out as its names.
    """

    def fill(found: re.Match) -> str:
        """Expands one range match or returns it unchanged.

        Returns the match as found when the range is not a plain numbered range
        or SAS would refuse it.

        Args:
            found: A match of the pattern for an options list or a numbered
                range.

        Returns:
            The expanded names joined by spaces, or the matched text as found.
        """
        library, first, other, last, options = found.groups()
        same = not other or other.lower() == (library or "").lower()
        if first is None or not same or _too_many(first, last):
            return found.group()
        ways = ((first, last, 1), (last, first, -1))
        for low, high, step in ways if backwards else ways[:1]:
            try:
                names = name_range(low, high)[::step]
            except Refused:
                continue
            # `q01-q03` pads its numbers, which `name_range` follows
            if (names[0].lower(), names[-1].lower()) != (
                first.lower(),
                last.lower(),
            ):
                break
            prefix = f"{library}." if library else ""
            return " ".join(f"{prefix}{n}{options or ''}" for n in names)
        return found.group()

    return _OPTIONS_OR_RANGE.sub(fill, text)


# the names SAS takes for a list of variables, not for one of its own
SPECIAL_LISTS = frozenset(("_all_", "_numeric_", "_character_", "_char_"))


def name_range(first: str, last: str) -> list[str]:
    """Lists the names in a numbered variable range.

    The zero padding of the first name is kept, so `x08-x10` gives `x08`, `x09`
    and `x10`.

    Args:
        first: The first name in the range, such as `x1`.
        last: The last name in the range, such as `x3`.

    Returns:
        The names from first to last, in order, with the same stem as the
        range.

    Raises:
        Refused: The names do not share a stem and number, or the range is too
            long.
    """
    a = VARIABLE_RANGE.fullmatch(first)
    b = VARIABLE_RANGE.fullmatch(last)
    if not a or not b or a.group(1) != b.group(1):
        raise Refused(f"the variable range {first}-{last}")
    low, high = int(a.group(2)), int(b.group(2))
    if not 0 <= high - low < MOST_NAMES:
        raise Refused(f"the variable range {first}-{last}")
    # `x08-x10` counts in as many digits as it is written with
    width = len(a.group(2)) if a.group(2).startswith("0") else 0
    return [f"{a.group(1)}{k:0{width}}" for k in range(low, high + 1)]
