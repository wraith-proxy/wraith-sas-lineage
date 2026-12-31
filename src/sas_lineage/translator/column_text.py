"""The text of a step that is read only for its columns.

Lineage asks which columns an expression reads, not what it computes
(`refused.for_columns`). `to_sql` then runs the passes of `RULES`: those of
`sas_sql_text`, with a looser one in place of each that refuses for what an
expression computes. Every call is named `CALL` + its SAS name, so that
`sqlglot` never takes it for one of its own, and each select item carries its
SAS text (`written`). In any other reading `to_sql` is `sas_sql_text.to_sql`.
"""

from __future__ import annotations

import re
from dataclasses import replace
from itertools import zip_longest

from sqlglot import Parser, Tokenizer, exp

from sas_lineage.secrets import cut
from sas_lineage.translator import sas_functions, sas_sql_text, table_options
from sas_lineage.translator.refused import Refused, only_columns
from sas_lineage.translator.sas_sql_text import (
    LITERALS_READ,
    NAMES,
    NOT_COMPARISON,
    NOT_SQL,
    NUMBERS,
    OPERATOR_WORDS,
    RESERVED,
    ROW_FUNCTIONS,
    SPECIAL_LISTS,
    SQL_WORDS,
    Pass,
    _calculated,
    _column_words,
    _double_quoted,
    _ends_value,
    _formats,
    _is_missing,
    _is_word,
    _last,
    _modified,
    _name_literals,
    _next,
    _not_comparisons,
    _qualifier_dot,
    _quoted,
    _select_items,
    _sql_string,
    _tok,
    name_range,
)
from sas_lineage.translator.tokens import Tok, lex

CALL = "sas_call__"
UNSETTLED = "sas_unsettled__"
BY_ROW = "sas_by_row__"
WRITTEN = "sas_written__"
# why a variable handed to an unknown call routine is not settled: the reader
# of a user program makes a Gap of it
UNKNOWN_CALL = "may read or write this variable: what it does is not known"

LOOSE_FORMAT = re.compile(
    r"(\?\??\s*)?\$?(?:[A-Za-z_]\w*)?\d*\.\d*(\s*-\s*[lrc])?", re.IGNORECASE
)
LOOSE_OPERATORS = (
    dict.fromkeys(NOT_SQL, " = ")
    | SQL_WORDS
    | {"KW_CONTAINS": " like ", "QUESTION": " like ", "STAR2": " * "}
)
COMPARING = {"ASSIGN", "KW_IN", "NE", "LT", "LE", "GT", "GE"} | {
    kind for kind in OPERATOR_WORDS if kind != "KW_CONTAINS"
}


def unsettled(
    reason: str, *read: exp.Expression, by_row: bool = False
) -> exp.Expression:
    """Makes a value that the code does not settle.

    The value reads `read`, and may read more or less than that. `reason` says
    why the code does not settle it. With `by_row`, `read` is all it reads and
    only the order of the rows is open.

    Args:
        reason: Why the code does not settle the value.
        *read: The expressions the value reads.
        by_row: Whether only the order of the rows is open.

    Returns:
        An expression marking the value as unsettled.
    """
    return exp.Anonymous(
        this=BY_ROW if by_row else UNSETTLED,
        expressions=[exp.Literal.string(reason), *read],
    )


# a column that only groups rows or picks them: lineage does not read it
NOT_READ = "not_read"


def only_orders(column: exp.Expression) -> bool:
    """Whether a column only sets row order in a window.

    `first.k` counts as `k`, whatever else orders or groups the rows.

    Args:
        column: The column expression to check.

    Returns:
        True when the column is in a window's ORDER BY or is a leading
        partition key.
    """
    window = column.find_ancestor(exp.Window)
    if window is None:
        return False
    if column.find_ancestor(exp.Order):
        return True
    groups = window.args.get("partition_by") or []
    return any(column is g for g in groups[:-1])


def by_row_order(node: exp.Expression) -> bool:
    """Whether a node is a by-row unsettled value.

    Args:
        node: The expression to check.

    Returns:
        True when the node is a by-row unsettled value.
    """
    return isinstance(node, exp.Anonymous) and node.name == BY_ROW


def why_unsettled(node: exp.Expression) -> str | None:
    """The reason an expression is unsettled, if it is.

    Args:
        node: The expression to check.

    Returns:
        The reason the value is unsettled, or None if it is settled.
    """
    if isinstance(node, exp.Anonymous) and node.name in (UNSETTLED, BY_ROW):
        return node.expressions[0].name
    return None


def called(node: exp.Expression) -> str:
    """The name of a call as SAS spells it.

    The name is returned in lower case.

    Args:
        node: The call expression.

    Returns:
        The lower-case SAS name of the call, without its marker.
    """
    return node.name.lower().removeprefix(CALL)


def written(value: exp.Expression, text: str) -> exp.Expression:
    """Records the SAS text a value was written as.

    Args:
        value: The expression to annotate.
        text: The SAS text the value was written as.

    Returns:
        The same value, now carrying its SAS text.
    """
    value.meta[WRITTEN] = text.strip()
    return value


def keep_text(new: exp.Expression, old: exp.Expression) -> exp.Expression:
    """Gives a replacement the SAS text of the value it replaces.

    Args:
        new: The expression that takes the place of old.
        old: The expression being replaced.

    Returns:
        new, with the SAS text of old if old has any.
    """
    if WRITTEN in old.meta:
        new.meta[WRITTEN] = old.meta[WRITTEN]
    return new


def shown(value: exp.Expression) -> str:
    """Text of a value for a person to read.

    A column shows its name. Other values show the SAS text of each part that
    has one, and SQL for the rest.

    Args:
        value: The expression to show.

    Returns:
        A string a person can read.
    """
    if isinstance(value, exp.Column) and WRITTEN not in value.meta:
        return value.name
    holder = exp.Paren(this=value.copy())
    loose = False
    for node in list(holder.walk(prune=lambda n: WRITTEN in n.meta)):
        if WRITTEN in node.meta:
            loose = True
            node.replace(exp.Var(this=node.meta[WRITTEN]))
        elif isinstance(node, exp.Anonymous) and node.name.startswith(CALL):
            loose = True
            node.set("this", node.name.removeprefix(CALL))
    if not loose:
        return value.sql(dialect="duckdb")
    return holder.this.sql(dialect="duckdb", normalize_functions=False)


def unwrap(tree: exp.Expression) -> exp.Expression:
    """Keeps each select item's SAS text on its value.

    Refuses a call where a table should be, since options after its name cannot
    be read.

    Args:
        tree: The parsed tree to rewrite.

    Returns:
        The tree, with the SAS text of each select item kept on its value.

    Raises:
        Refused: When a call stands where a table should, with options after
            it, or a written value is not one expression.
    """
    if not only_columns():
        return tree
    for table in tree.find_all(exp.Table):
        if isinstance(table.this, exp.Func):
            name = called(table.this)
            raise Refused(f"data set options after the table {name}")
    for node in reversed(list(tree.find_all(exp.Anonymous))):
        if node.name == WRITTEN:
            text, *values = node.expressions
            if len(values) != 1:
                raise Refused(f"`{cut(text.name, 50)}` is not one expression")
            node.replace(written(values[0], text.name))
    return tree


BEFORE_THE_LIST = {"all", "distinct", "unique"}
BEFORE_A_VALUE = OPERATOR_WORDS | set(
    "KW_SELECT KW_WHERE KW_HAVING KW_ON KW_BY KW_SET KW_CASE KW_WHEN KW_THEN "
    "KW_ELSE KW_AND KW_OR KW_BETWEEN KW_LIKE AMP PIPE PIPE2 EXCL "
    "EXCL2 BPIPE BPIPE2 COMMA LPAREN LBRACK LCURLY PLUS MINUS FSLASH STAR2 "
    "ASSIGN NE LTGT GTLT LT LE GT GE COLON QUESTION SOUNDS_LIKE".split()
)
AFTER_A_VALUE = (BEFORE_A_VALUE - {"PLUS", "MINUS"}) | set(
    "RPAREN KW_AS KW_FROM KW_END KW_IS KW_IN".split()
)
SQL_ONLY = {name.lower() for name in Tokenizer.KEYWORDS} | RESERVED


def _reserved_names(pieces: list[Tok], in_sql: bool) -> list[Tok]:
    """Quotes reserved words that stand as column names.

    A word SQL keeps for itself, such as `all` or `from`, is put in quotes
    where a value has to stand, since there it is the name of a column.

    Args:
        pieces: The tokens of the code.
        in_sql: Whether the code is PROC SQL rather than a DATA step.

    Returns:
        The tokens, with reserved words that stand as values quoted as names.
    """
    out: list[Tok] = []
    value_next, before = False, ""
    for i, piece in enumerate(pieces):
        if piece.kind == "WS":
            out.append(piece)
            continue
        after = _next(pieces, i)
        if (
            (
                value_next
                or (
                    in_sql
                    and before == "DOT"
                    and _qualifier_dot(pieces, i - 1)
                )
            )
            and piece.text.lower() in SQL_ONLY
            and _is_word(piece)
            and not _is_of_the_query(pieces, i, before, after, in_sql)
        ):
            piece = _quoted(piece.text)
            value_next = False
        elif piece.kind in OPERATOR_WORDS | {"STAR"} and value_next:
            value_next = False  # a column named `ne`, or every column
        elif piece.kind == "STAR":
            value_next = before != "DOT"
        elif piece.kind not in {"KW_NOT", "NOT"}:
            value_next = (
                piece.kind in BEFORE_A_VALUE
                or piece.text.lower() in BEFORE_THE_LIST
            )
        before = piece.kind
        out.append(piece)
    return out


def _is_of_the_query(
    pieces: list[Tok], i: int, before: str, after: int | None, in_sql: bool
) -> bool:
    """Whether a word keeps its SAS meaning where a value stands.

    In PROC SQL such a word has more meanings than in a DATA step.

    Args:
        pieces: The tokens of the code.
        i: Index of the word to check.
        before: The kind of the token before the word.
        after: Index of the next token that is not whitespace, or None.
        in_sql: Whether the code is PROC SQL.

    Returns:
        True when the word keeps its SAS meaning where a value could stand.
    """
    word = pieces[i].text.lower()
    if after is not None and pieces[after].kind == "LPAREN":
        return True
    if word in {"select", "not"}:
        return True
    if word == "of":
        return after is not None and _is_word(pieces[after])
    if not in_sql:
        return False
    if word in BEFORE_THE_LIST:
        return (
            before in {"KW_SELECT", "LPAREN"}
            and after is not None
            and pieces[after].kind not in AFTER_A_VALUE
        )
    if word == "case":
        return any(p.kind == "KW_WHEN" for p in pieces[i:])
    return word in {"from", "as", "null"} or (
        word == "when" and before == "KW_CASE"
    )


def _raw(pieces: list[Tok]) -> str:
    """The text of tokens as the SAS has it.

    A word that `_reserved_names` put in quotes is returned without them.

    Args:
        pieces: The tokens to join.

    Returns:
        The joined SAS text of the tokens, without surrounding whitespace.
    """
    return "".join(
        p.text.strip('"') if p.kind == "QUOTED_NAME" else p.text
        for p in pieces
    ).strip()


def _items_as_written(pieces: list[Tok]) -> list[Tok]:
    """Wraps select items and update values with their SAS text.

    Each select item, and each value and the condition of an update, is placed
    inside a call that carries its text. What only shows a column, such as
    `format=`, is taken out.

    Args:
        pieces: The tokens of the code.

    Returns:
        The tokens, with each such item wrapped and its shown-only parts
        removed.
    """
    before: dict[int, list[Tok]] = {}
    after: dict[int, list[Tok]] = {}
    cut: set[int] = set()
    for start, end in [*_select_items(pieces), *_update_values(pieces)]:
        shown = _shown_only(pieces, start, end)
        cut |= shown
        kept = [
            k
            for k in range(start, end)
            if k not in shown and pieces[k].kind != "WS"
        ]
        while kept and pieces[kept[0]].text.lower() in BEFORE_THE_LIST:
            cut.add(kept.pop(0))
        value = _without_alias(pieces, kept)
        if all(pieces[k].kind in PLAIN_ITEM for k in value):
            continue
        text = _raw(pieces[value[0] : value[-1] + 1])
        before.setdefault(value[0], []).append(
            _tok("SQL", f"{WRITTEN}({_sql_string(text)}, ")
        )
        after.setdefault(value[-1], []).append(_tok("RPAREN", ")"))
    out = []
    for k, piece in enumerate(pieces):
        out += before.get(k, [])
        if k not in cut:
            out.append(piece)
        out += after.get(k, [])
    return out


PLAIN_ITEM = NAMES | {"NAME_LITERAL", "DOT", "STAR", "KW_CALCULATED"}


def _shown_only(pieces: list[Tok], start: int, end: int) -> set[int]:
    """Finds the parts of an item that only show a column.

    Such a part is `format=`, `label=` and the like.

    Args:
        pieces: The tokens of the code.
        start: Index of the item's first token.
        end: Index just past the item's last token.

    Returns:
        Indexes into pieces of the tokens that only show a column.
    """
    item = pieces[start:end]
    kept = {id(p) for p in _modified(item, sized=False)}
    return {start + k for k, p in enumerate(item) if id(p) not in kept}


def _without_alias(pieces: list[Tok], places: list[int]) -> list[int]:
    """Gives the places of an item's value without its alias.

    Args:
        pieces: The tokens of the code.
        places: Indexes into pieces of the item, in order.

    Returns:
        Indexes into pieces of the value only, without `as name` or a bare name
        after it.
    """
    depth = 0
    for at, k in enumerate(places):
        depth += pieces[k].kind == "LPAREN"
        depth -= pieces[k].kind == "RPAREN"
        if depth == 0 and pieces[k].kind == "KW_AS":
            return places[:at]
    if len(places) > 1 and depth == 0:
        value, last = pieces[places[-2]], pieces[places[-1]]
        if (
            last.kind in NAMES | {"NAME_LITERAL"}
            and _ends_value(value)
            and value.kind != "KW_CALCULATED"
        ):
            return places[:-1]
    return places


def _update_values(pieces: list[Tok]) -> list[tuple[int, int]]:
    """Finds spans of values an update sets, and its condition.

    Args:
        pieces: The tokens of the code.

    Returns:
        A list of [start, end) pairs, one for each value and one for the
        condition.
    """
    first = _next(pieces, -1)
    if first is None or pieces[first].kind != "KW_UPDATE":
        return []
    found: list[tuple[int, int]] = []
    depth, start = 0, None
    for i, piece in enumerate(pieces):
        depth += piece.kind == "LPAREN"
        depth -= piece.kind == "RPAREN"
        if depth:
            continue
        if piece.kind in {"KW_SET", "COMMA"}:
            if start is not None:
                found.append((start, i))
            start = None
            eq = _next(pieces, _next(pieces, i) or i)
            if eq is not None and pieces[eq].kind == "ASSIGN":
                start = eq + 1
        elif piece.kind == "KW_WHERE":
            if start is not None:
                found.append((start, i))
            return [*found, (i + 1, len(pieces))]
    return found if start is None else [*found, (start, len(pieces))]


def _no_dates(pieces: list[Tok]) -> list[Tok]:
    """Replaces date, time and hex literals with null.

    A date, time or hexadecimal literal names no column.

    Args:
        pieces: The tokens of the code.

    Returns:
        The tokens, with each date, time or hexadecimal literal replaced by
        null.
    """
    return [
        _tok("SQL", "null")
        if p.kind.endswith("_LITERAL")
        and p.kind not in NUMBERS | {"STRING_LITERAL", "NAME_LITERAL"}
        else p
        for p in pieces
    ]


def _loose_formats(pieces: list[Tok]) -> list[Tok]:
    """Rewrites tokens using the loose SAS format pattern.

    Args:
        pieces: The tokens of the code.

    Returns:
        The tokens, with formats rewritten under the loose format pattern.
    """
    return _formats(pieces, LOOSE_FORMAT)


def _variable_lists(pieces: list[Tok]) -> list[Tok]:
    """Expands SAS variable lists such as x1-x3 into names.

    `of x1-x3 y a{*}` becomes `x1, x2, x3, y, a`. A list that does not name its
    variables, such as `_numeric_` or `a--b`, is not settled.

    Args:
        pieces: The tokens of the code.

    Returns:
        The tokens, with each variable list written as its names or as an
        unsettled marker.
    """
    out: list[Tok] = []
    i = 0
    while i < len(pieces):
        after = _next(pieces, i)
        before = _last(out)
        if not (
            pieces[i].text.lower() == "of"
            and pieces[i].kind == "IDENTIFIER"
            and before is not None
            and out[before].kind in {"LPAREN", "COMMA"}
            and after is not None
            and _is_word(pieces[after])
        ):
            out.append(pieces[i])
            i += 1
            continue
        end, depth = after, 0
        while end < len(pieces) and (
            depth or pieces[end].kind not in {"COMMA", "RPAREN"}
        ):
            depth += pieces[end].kind in {"LPAREN", "LBRACK"}
            depth -= pieces[end].kind in {"RPAREN", "RBRACK"}
            end += 1
        out.append(_tok("SQL", _listed(_raw(pieces[after:end]))))
        i = end
    return out


LISTED = re.compile(
    r"([A-Za-z_]\w*)(?:\s*-\s*([A-Za-z_]\w*)|\s*[\[(]\s*\*\s*[\])])?\s*"
)


def _listed(text: str) -> str:
    """Gives a variable list as names, or marks it unsettled.

    Args:
        text: The variable list as written.

    Returns:
        The names joined as SQL, or an unsettled marker when the list does not
        name its variables.
    """
    names = list_names(text)
    if names is None:
        reason = f"the variable list {text} does not name its variables"
        return f"{UNSETTLED}({_sql_string(reason)})"
    return ", ".join(f'"{name}"' for name in names)


def list_names(text: str) -> list[str] | None:
    """Names the variables of a SAS list, or None when it cannot.

    Ranges such as `x1-x3` expand to each name in them. Special lists such as
    `_ALL_` give None, since their names are not in the text.

    Args:
        text: The SAS variable list to read, such as `x1-x3 y a{*}`.

    Returns:
        The variable names in order, or None where the text is not a plain list
        of names.
    """
    names: list[str] = []
    at = 0
    while at < len(text):
        found = LISTED.match(text, at)
        if (
            not found
            or found.group(1).lower() in SPECIAL_LISTS
            or not re.match(r"[A-Za-z_]|$", text[found.end() :])
        ):
            return None
        first, last = found.groups()
        names += name_range(first, last) if last else [first]
        at = found.end()
    return names


def _loose_operators(pieces: list[Tok]) -> list[Tok]:
    """Rewrites operators so sqlglot reads each with two sides.

    Args:
        pieces: The tokens of the SQL text, in order.

    Returns:
        The tokens, with each operator in a form sqlglot reads as binary and
        the `:` of `=:` and `in:` removed.
    """
    out: list[Tok] = []
    for p in _not_comparisons(pieces):
        before = _last(out)
        if p.kind in LOOSE_OPERATORS:
            text = LOOSE_OPERATORS[p.kind]
            p = _tok("ASSIGN" if p.kind in COMPARING else "SQL", text)
        elif (
            p.kind == "COLON"
            and before is not None
            and (
                out[before].kind in COMPARING
                or out[before].text in NOT_COMPARISON.values()
            )
        ):
            continue
        out.append(p)
    return out


ARITHMETIC = {"PLUS", "MINUS", "STAR", "STAR2", "SLASH"}


def _listed_in_a_sum(pieces: list[Tok]) -> list[Tok]:
    """Turns an in-list followed by arithmetic into a call.

    SQL has no sum after an in list, so the same names are read as a function
    call.

    Args:
        pieces: The tokens of the SQL text, in order.

    Returns:
        The tokens, with each such in-list rewritten as a coalesce call.
    """
    out = list(pieces)
    for i, piece in enumerate(pieces):
        if piece.kind != "KW_IN":
            continue
        depth, k = 0, i + 1
        while k < len(pieces):
            depth += (pieces[k].kind == "LPAREN") - (
                pieces[k].kind == "RPAREN"
            )
            if pieces[k].kind != "WS" and depth == 0:
                break
            k += 1
        after = next((p for p in pieces[k + 1 :] if p.kind != "WS"), None)
        if after is None or after.kind not in ARITHMETIC:
            continue
        out[i] = _tok("SQL", " = coalesce")
        before = _last(out[:i])
        if before is not None and out[before].text.strip().lower() == "not":
            out[before] = _tok("WS", " ")
    return out


def _value_lists(pieces: list[Tok]) -> list[Tok]:
    """Puts commas between the values of an in-list.

    Args:
        pieces: The tokens of the SQL text, in order.

    Returns:
        The tokens, with a comma between the values of each in-list.
    """
    out: list[Tok] = []
    opened: list[bool] = []
    for i, piece in enumerate(pieces):
        before = _last(out)
        if piece.kind == "LPAREN":
            opened.append(before is not None and out[before].kind == "KW_IN")
        elif piece.kind == "RPAREN" and opened:
            opened.pop()
        elif opened and opened[-1]:
            if piece.kind == "COLON":
                piece = _tok("COMMA", ",")
            elif (
                before is not None
                and piece.kind in LITERALS_READ
                and out[before].kind in LITERALS_READ
            ):
                out.append(_tok("COMMA", ","))
        out.append(piece)
    return out


def _missing_values(pieces: list[Tok]) -> list[Tok]:
    """Turns SAS missing-value dots into nulls, not columns.

    Args:
        pieces: The tokens of the SQL text, in order.

    Returns:
        The tokens, with each missing-value dot read as null.

    Raises:
        Refused: A format such as `best12.` appears outside put or input, which
            this reading cannot follow.
    """
    out: list[Tok] = []
    skip = -1
    for i, piece in enumerate(pieces):
        if i == skip:
            continue
        if piece.kind == "DOT" and not _qualifier_dot(pieces, i):
            if i and _is_word(pieces[i - 1]):
                raise Refused(
                    f"the format `{pieces[i - 1].text}.` outside put or input"
                )
            if i + 1 < len(pieces) and re.fullmatch(
                r"[A-Za-z_]", pieces[i + 1].text
            ):
                skip = i + 1
            piece = _tok("SQL", "null")
        out.append(piece)
    return out


NAMES_ITS_VARIABLE = "vvaluex names the variable it reads in a text"


def _calls(pieces: list[Tok]) -> list[Tok]:
    """Marks each function call so sqlglot reads it as a call.

    Known functions and unknown names followed by a parenthesis become call
    identifiers. The `vvaluex` call is replaced with an unsettled marker, since
    it names a variable SQL cannot see.

    Args:
        pieces: The tokens of the SQL text, in order.

    Returns:
        The tokens, with each function call marked as a call.

    Raises:
        Refused: A method called on an object, such as `x.f(...)`, which SAS
            can run and this reading cannot follow.
    """
    out: list[Tok] = []
    skip = -1
    for i, piece in enumerate(pieces):
        if i <= skip:
            continue
        j = _next(pieces, i)
        name = piece.text.lower()
        if (
            piece.kind != "WS"
            and _is_word(piece)
            and j is not None
            and pieces[j].kind == "LPAREN"
            and (piece.kind == "IDENTIFIER" or _is_function_word(name))
        ):
            before = _last(out)
            if before is not None and out[before].kind == "DOT":
                raise Refused(f"the method {name} of an object")
            piece = _tok("IDENTIFIER", CALL + piece.text)
            if name == "vvaluex":
                reason = _sql_string(NAMES_ITS_VARIABLE)
                piece = _tok("SQL", f"{UNSETTLED}({reason}, ")
                skip = j
        out.append(piece)
    return out


SAME_IN_SAS = {"avg", "count", "lag", "lower", "upper", *ROW_FUNCTIONS}
SQL_NAMES = {
    name.lower()
    for name in (
        *Tokenizer.KEYWORDS,
        *Parser.FUNCTIONS,
        *Parser.FUNCTION_PARSERS,
    )
} - SAME_IN_SAS


SQL_VALUES = {"true", "false"} | {
    kind.name.lower() for kind in Parser.NO_PAREN_FUNCTIONS
}


def uses_an_sql_name(text: str) -> bool:
    """Tells whether SAS names something that SQL also names.

    Such a name, such as a user's `convert` or a column `current_date`, makes
    sqlglot read the SQL function or column instead. The columns read are then
    not the SAS's.

    Args:
        text: The SAS code to check.

    Returns:
        True if a SAS function or column in the text has an SQL word as its
        name.
    """
    pieces = [p for p in lex(text) if p.kind != "WS" and not p.hidden]
    return any(
        piece.kind == "IDENTIFIER"
        and (
            piece.text.lower() in SQL_NAMES
            and not sas_functions.known(piece.text)
            if after is not None and after.kind == "LPAREN"
            else piece.text.lower() in SQL_VALUES
        )
        for piece, after in zip_longest(pieces, pieces[1:])
    )


def _is_function_word(name: str) -> bool:
    """Tells whether a name is a function with a keyword kind.

    A function whose name the lexer gives a keyword kind.

    Args:
        name: The name to check, in lower case.

    Returns:
        True for `var` or for a function the SAS functions table knows.
    """
    return name == "var" or sas_functions.known(name)


def _column_words_after_elements(pieces: list[Tok]) -> list[Tok]:
    """Reads a word after va[i] as an operator, not a column.

    The `]` of `va[i]` or `va{i}` ends a value as a `)` does, so the `ne` after
    it is an operator.

    Args:
        pieces: The tokens of the SQL text, in order.

    Returns:
        The tokens, with the column words after element references read as
        operators.
    """
    closed = [
        replace(p, kind="RPAREN") if p.kind in {"RBRACK", "RCURLY"} else p
        for p in pieces
    ]
    return [
        old if new.kind == "RPAREN" else new
        for old, new in zip(pieces, _column_words(closed), strict=True)
    ]


RULES: dict[str, Pass] = {
    "column words": _column_words_after_elements,
    "items as written": _items_as_written,
    "calculated": _calculated,
    "name literal": _name_literals,
    "double-quoted text": _double_quoted,
    "date, time and other literals": _no_dates,
    "formats": _loose_formats,
    "variable lists": _variable_lists,
    "operator words": _loose_operators,
    "value lists": _value_lists,
    "summed lists": _listed_in_a_sum,
    "missing value": _missing_values,
    "is missing": _is_missing,
    "functions": _calls,
}


def to_sql(text: str, in_sql: bool = True) -> str:
    """Returns the SQL text of a SAS query for one reading.

    Table options are lifted out before translation when reading a query, and
    put back after, so they do not disturb the SQL.

    Args:
        text: The SAS query text to translate.
        in_sql: False for an expression of a DATA step, put after a select;
            true for a query.

    Returns:
        The SQL text for the reading under way.
    """
    if not only_columns():
        return sas_sql_text.to_sql(text)

    def names(pieces: list[Tok]) -> list[Tok]:
        """Applies the reserved-name rules to tokens for one reading.

        Closes over in_sql so the SQL translator takes a function of the tokens
        alone.

        Args:
            pieces: The tokens of the SQL text, in order.

        Returns:
            The tokens, with reserved names read as `_reserved_names` reads
            them for this reading.
        """
        return _reserved_names(pieces, in_sql)

    text, relations = table_options.lift(text) if in_sql else (text, {})
    sql = sas_sql_text.to_sql(text, [names, *RULES.values()])
    return table_options.put(sql, relations)
