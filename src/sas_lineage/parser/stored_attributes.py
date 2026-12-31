"""The stored type, length, format and label that SAS text states per column.

`read_stored` takes one statement (`length`, `format`, `label`, `attrib`,
a PROC SQL `create table` with column definitions) or one SELECT item. It knows
nothing of jobs or of where the answer goes. A list of names it cannot
work out (`a1-a3`, `a--c`, `pre:`, `_numeric_`) gets nothing.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from sas_lineage.parser.sql_tokeniser import (
    blank_comments,
    scan_tokens,
    split_top_level,
)
from sas_lineage.translator.sas_sql_text import SPECIAL_LISTS


class Unworked(str):
    """A label in double quotes with a macro variable in it, as written."""


class Stored(NamedTuple):
    """None where the text says nothing, else the format and label.

    ``format`` is as written, ``label`` without its quotes; "" where the text
    takes one away.
    """

    data_type: str | None = None  # CHAR or NUM
    length: int | None = None
    format: str | None = None
    label: str | None = None

    def over(self, before: Stored) -> Stored:
        """Layers this set of facts over an earlier set.

        Args:
            before: The facts said earlier about the same column.

        Returns:
            The earlier facts, with each fact set here taking the place of the
            earlier one.
        """
        return before._replace(
            **{f: v for f, v in self._asdict().items() if v is not None}
        )


_LEXEME = re.compile(
    r"'(?:[^']|'')*'[a-z]*|\"(?:[^\"]|\"\")*\"[a-z]*|[\w$&%.]+|\S", re.I
)
_NAME = re.compile(r"(?:[A-Za-z_]\w*\.)?([A-Za-z_]\w*)")
_FORMAT = re.compile(r"\$?(?:[A-Za-z_&][\w&.]*|\d+)?\.\d*|\$")
_NUMBER = re.compile(r"(\d+)\.?")
_LITERAL = re.compile(r"""(['"])(.*)\1[a-z]*""", re.I | re.S)
_MACRO_VAR = re.compile(r"&+[A-Za-z_]")
_MODIFIERS = frozenset(("format", "informat", "label", "length", "transcode"))
_TYPES = {
    **dict.fromkeys(("char", "character", "varchar"), "CHAR"),
    **dict.fromkeys(
        ("num", "numeric", "int", "integer", "smallint", "dec"), "NUM"
    ),
    **dict.fromkeys(("decimal", "float", "real", "double", "date"), "NUM"),
}
# Words that may sit before a modifier without naming the column.
_NOT_NAMES = frozenset(("end", "null", "missing", "as", "if", "then"))
_OPERATORS = frozenset(
    "eq ne gt lt ge le and or not in like contains between is".split()
)


def read_stored(text: str) -> dict[str, Stored]:
    """What a SAS statement says of each column it names.

    Handles LENGTH, FORMAT, LABEL, ATTRIB, CREATE TABLE and SELECT forms. Keys
    are lower-cased column names.

    Args:
        text: A SAS statement, which may carry comments and a closing
            semicolon.

    Returns:
        Lower-cased column name to what the statement states of it.
    """
    text = blank_comments(text, statement_start=True).rstrip().rstrip(";")
    words = _LEXEME.findall(text)
    if not words:
        return {}
    found: dict[str, Stored] = {}
    first = words[0].lower()
    if first == "length":
        _length(words[1:], found)
    elif first == "format":
        _format(words[1:], found)
    elif first == "label":
        _labels(text, found)
    elif first == "attrib":
        _attrib(words[1:], found)
    elif [w.lower() for w in words[:2]] == ["create", "table"]:
        _create_table(words[2:], found)
    else:
        _select_item(words, found)
    return found


def clears_formats(statement: str) -> bool:
    """Whether a statement clears every column's format.

    Args:
        statement: The SAS statement to test, with string literals blanked
            first.

    Returns:
        True if the statement is `format _all_;`, which clears all formats.
    """
    return bool(_CLEARS_FORMATS.search(_STRING.sub("''", statement)))


_STRING = re.compile(r"""'[^']*'|"[^"]*\"""")
_CLEARS_FORMATS = re.compile(r"\bformat\s+_all_\s*(?:;|$)", re.I)


def created(statement: str) -> list[str]:
    """The SELECT items a create statement makes, else its text.

    The counterpart of read_stored for a create table statement.

    Args:
        statement: A create table statement, which may carry comments and a
            closing semicolon.

    Returns:
        The top-level SELECT items when the statement has a SELECT, otherwise
        the cleaned statement text as one item.
    """
    text = blank_comments(statement, statement_start=True)
    text = text.rstrip().rstrip(";")
    words = [t for t in scan_tokens(text) if t.kind == "ident" and not t.depth]
    select = next((t for t in words if t.value == "select"), None)
    if select is None:
        return [text]
    end = next(
        (t.start for t in words if t.start > select.end and t.value == "from"),
        len(text),
    )
    return split_top_level(text[select.end : end])


def _say(found: dict[str, Stored], name: str, said: Stored) -> None:
    """Records what is said of one column, over earlier facts.

    Names that are not plain columns, and names on the special lists, are
    ignored, as are empty facts.

    Args:
        found: Mapping of lower-cased column names to facts so far, updated in
            place.
        name: The column name as written, which may be quoted.
        said: The facts a statement states of the column.
    """
    column = _NAME.fullmatch(name)
    if not column or said == Stored():
        return
    key = column.group(1).lower()
    if key in SPECIAL_LISTS:
        return
    found[key] = said.over(found.get(key, Stored()))


def _plain(words: list[str]) -> list[str]:
    """Drops range and prefix end names from a list of names.

    Args:
        words: Tokens of a column list, which may hold ranges such as a-b or
            prefixes such as a:.

    Returns:
        The words that name columns themselves, in their original order.
    """
    return [
        w
        for i, w in enumerate(words)
        if w not in "-:"
        and words[i + 1 : i + 2] not in (["-"], [":"])
        and words[max(i - 1, 0) : i] != ["-"]
    ]


def _spec(words: list[str], i: int) -> tuple[str, int | None, int] | None:
    """Reads a length spec at index i: type, length, next index.

    Args:
        words: Tokens of a statement, from which the spec is read.
        i: Index in words where the length spec starts.

    Returns:
        A tuple of type, length or None, and the index past the spec; None if
        there is no spec.
    """
    word = words[i] if i < len(words) else ""
    if word.startswith("$"):
        data_type, rest = "CHAR", word[1:]
        if not rest:
            i += 1
            rest = words[i] if i < len(words) else ""
    elif _NUMBER.fullmatch(word):
        data_type, rest = "NUM", word
    else:
        return None
    number = _NUMBER.fullmatch(rest)
    return data_type, int(number.group(1)) if number else None, i + 1


def _length(words: list[str], found: dict[str, Stored]) -> None:
    """Records the lengths a LENGTH statement sets on columns.

    Names wait until a length spec gives them one. A default=n option is
    skipped.

    Args:
        words: Tokens after the LENGTH keyword.
        found: Mapping of column names to facts, updated in place.
    """
    names: list[str] = []
    i = 0
    while i < len(words):
        if words[i + 1 : i + 2] == ["="]:  # default=n
            i += 3
        elif spec := _spec(words, i):
            data_type, length, i = spec
            for name in _plain(names):
                _say(found, name, Stored(data_type, length))
            names = []
        else:
            names.append(words[i])
            i += 1


def _format(words: list[str], found: dict[str, Stored]) -> None:
    """Records the formats a FORMAT statement sets on columns.

    Of two formats in a row, the first is a macro variable naming columns, so
    it is not applied. A name holding a macro reference is left alone, since it
    may hold a format.

    Args:
        words: Tokens after the FORMAT keyword.
        found: Mapping of column names to facts, updated in place.
    """
    names: list[str] = []
    for i, word in enumerate(words):
        if not _FORMAT.fullmatch(word):
            names.append(word)
            continue
        # Of two formats in a row the first is a macro variable of names.
        if i + 1 < len(words) and _FORMAT.fullmatch(words[i + 1]):
            names = []
            continue
        for name in _plain(names):
            _say(found, name, Stored(format=word))
        names = []
    if any(name.startswith("&") for name in names):
        return  # it may hold the format
    for name in _plain(names):
        _say(found, name, Stored(format=""))


def quoted_text(word: str) -> str | None:
    """The text inside a quoted label, or None if unquoted.

    Args:
        word: One token that may be a quoted label.

    Returns:
        The label text with doubled quotes undone, marked unworked when a
        double-quoted label holds a macro variable; None if the word is not
        quoted.
    """
    if not (quoted := _LITERAL.fullmatch(word)):
        return None
    quote, text = quoted.groups()
    text = text.replace(quote * 2, quote).strip()
    return _worked(text) if quote == '"' else text


def _worked(text: str) -> str:
    """Marks a label that holds macro references as unworked.

    Args:
        text: Label text that may hold a macro variable.

    Returns:
        The text unchanged, or an Unworked value when it holds a macro
        variable.
    """
    return Unworked(text) if _MACRO_VAR.search(text) else text


def _labels(text: str, found: dict[str, Stored]) -> None:
    """Records the labels a LABEL statement gives columns.

    A label with no quotes runs on to the next `name=`, and an empty one takes
    the label away.

    Args:
        text: The whole LABEL statement, keyword included.
        found: Mapping of column names to facts, updated in place.
    """
    words = list(_LEXEME.finditer(text))
    names = [i - 1 for i, word in enumerate(words) if word[0] == "="]
    for at, after in zip(names, [*names[1:], len(words)], strict=True):
        label: str | None = ""
        if at + 2 < after:
            label = quoted_text(words[at + 2][0])
            if label is None:
                said = text[words[at + 2].start() : words[after - 1].end()]
                label = _worked(" ".join(said.split()))
        _say(found, words[at][0], Stored(label=label))


def _modifiers(words: list[str], i: int) -> tuple[Stored, int]:
    """Reads the key = value run of modifiers at an index.

    Args:
        words: Tokens of the statement.
        i: Index of the first key in the run.

    Returns:
        The facts the run states, and the index just past it.
    """
    said = Stored()
    start = i
    while i < len(words):
        if i > start and (label := quoted_text(words[i])) is not None:
            # PROC SQL takes a label with no `label=`
            said, i = said._replace(label=label), i + 1
            continue
        if words[i + 1 : i + 2] != ["="] or words[i].lower() not in _MODIFIERS:
            break
        key, i = words[i].lower(), i + 2
        if key == "length" and (spec := _spec(words, i)):
            data_type, length, i = spec
            said = said._replace(data_type=data_type, length=length)
            continue
        if key == "format" and i < len(words):
            if _FORMAT.fullmatch(words[i]):
                said = said._replace(format=words[i])
        if key == "label" and i < len(words):
            said = said._replace(label=quoted_text(words[i]))
        i += 1
    return said, i


def _attrib(words: list[str], found: dict[str, Stored]) -> None:
    """Records the facts an ATTRIB statement gives columns.

    Args:
        words: Tokens after the ATTRIB keyword.
        found: Mapping of column names to facts, updated in place.
    """
    names: list[str] = []
    i = 0
    while i < len(words):
        said, past = _modifiers(words, i)
        if past == i:
            names.append(words[i])
            i += 1
            continue
        for name in _plain(names):
            _say(found, name, said)
        names, i = [], past


def _depths(words: list[str]) -> list[int]:
    """A parenthesis depth for each word in a token list.

    A closing parenthesis is counted before the depth of its own word is taken.

    Args:
        words: Tokens of a statement, with parentheses as their own words.

    Returns:
        One depth per word, in the same order as the words.
    """
    depth, depths = 0, []
    for word in words:
        depth -= word == ")"
        depths.append(depth)
        depth += word == "("
    return depths


def _named_labels(words: list[str]) -> list[str]:
    """Inserts label= where a quoted name follows an alias.

    A quoted name after AS, DISTINCT or UNIQUE, following a column name, is a
    label, so the explicit label= is put in front of it.

    Args:
        words: Tokens of a SELECT item list.

    Returns:
        The words with label = inserted before the first unlabelled quoted
        name, or the words unchanged if there is none.
    """
    for i in range(1, len(words)):
        before = words[i - 2].lower() if i > 1 else "as"
        if (
            words[i][-1] in "'\""
            and _NAME.fullmatch(words[i - 1])
            and words[i - 1].lower() not in _NOT_NAMES | _OPERATORS
            and before in ("as", "distinct", "unique")
        ):
            return [*words[:i], "label", "=", *words[i:]]
    return words


def _select_item(words: list[str], found: dict[str, Stored]) -> None:
    """Records the facts a SELECT item states for its column.

    A length or format modifier counts only when it ends the item and the name
    is not a keyword. A length on a named item keeps its length but not its
    type, since PROC SQL writes numbers for text too.

    Args:
        words: Tokens of one SELECT item.
        found: Mapping of column names to facts, updated in place.
    """
    words = _named_labels(words)
    depths = _depths(words)
    for i in range(1, len(words) - 1):
        if (
            depths[i]
            or words[i].lower() not in _MODIFIERS
            or words[i + 1] != "="
        ):
            continue
        name = words[i - 1]
        before = words[i - 2].lower() if i > 1 else "as"
        named = before not in _OPERATORS and (
            before in (")", "as") or before[-1] in "_'\"" or before.isalnum()
        )
        said, past = _modifiers(words, i)
        if named and past >= len(words) and name.lower() not in _NOT_NAMES:
            # A length here is the column's, but its type is the
            # expression's: PROC SQL writes a number for text too.
            _say(found, name, said._replace(data_type=None))
        return


def _create_table(words: list[str], found: dict[str, Stored]) -> None:
    """Records the column definitions of a CREATE TABLE statement.

    Args:
        words: Tokens after CREATE TABLE, starting with the table name.
        found: Mapping of column names to facts, updated in place.
    """
    if words[1:2] != ["("]:
        return
    depths = _depths(words)
    start = 2
    for i in range(2, len(words)):
        if depths[i] == 0 or (depths[i] == 1 and words[i] == ","):
            _definition(words[start:i], found)
            start = i + 1
        if depths[i] == 0:
            return


def _definition(words: list[str], found: dict[str, Stored]) -> None:
    """Records one column definition from a CREATE TABLE statement.

    The type comes from the type keyword and the length from its parentheses.
    Modifiers that follow add to it.

    Args:
        words: Tokens of one column definition, with the column name first.
        found: Mapping of column names to facts, updated in place.
    """
    if len(words) < 2 or not (data_type := _TYPES.get(words[1].lower())):
        return
    length, i = None, 2
    if words[2:3] == ["("]:
        i = words.index(")", 2) + 1 if ")" in words else len(words)
        if data_type == "CHAR" and words[3].isdigit():
            length = int(words[3])
    while i < len(words) and words[i].lower() not in _MODIFIERS:
        i += 1
    said, _ = _modifiers(words, i)
    _say(found, words[0], said.over(Stored(data_type, length)))
