"""Data set options on the tables of one PROC SQL statement.

Code SAS DI generated: read by `table_options`, as in hand-written code, and
applied to the columns the extractor and `step_writes` draw.
"""

import re
from collections.abc import Callable
from typing import NamedTuple

from sas_lineage.translator import table_options
from sas_lineage.translator.dataset_options import DataSet
from sas_lineage.translator.refused import Refused, lineage_reading

_HIDDEN = re.compile(r"""'[^']*'|"[^"]*"|/\*.*?\*/""", re.DOTALL)
# the table the statement writes
_MADE = re.compile(r"\b(?:create\s+(?:table|view)|insert\s+into)\s+", re.I)
_FROM = re.compile(r"\b(?:from|join)\s+", re.I)
_NAME = re.compile(r"([\w&][\w&.]*)(\s*\()?")
_ALIAS = re.compile(
    r"\s*(?:as\s+)?(?!(?:where|group|order|having|on|left|right|full|inner"
    r"|cross|natural|outer|join|union|except|intersect)\b)([A-Za-z_]\w*)",
    re.I,
)
_COMMA = re.compile(r"\s*,\s*")
_OPTION = re.compile(r"\s*\w+\s*=")
# macro references that stand where options do, left unfilled
_UNFILLED = re.compile(r"\s*(?:[&%]+\w+\.?\s*)+(?:$|\w+\s*=)")
# `resolve` of a LogResolver
Resolve = Callable[[str], tuple[str, bool]]


class Options(NamedTuple):
    """The data set options of the tables one PROC SQL statement uses.

    The options say which columns a table renames, keeps or drops, so the
    extractor can follow a column through the table it is read from.
    """

    # of the table the statement writes
    made: DataSet | None
    # of each table it reads, by (name as written, alias), lower case
    read: dict[tuple[str, str], DataSet]


NONE = Options(None, {})


def unquoted(text: str) -> str:
    """Blanks the strings and comments of a text, keeping its places.

    Each string or comment becomes underscores of the same length, so every
    place in the text stays where it was.

    Args:
        text: The SQL text.

    Returns:
        The text with each string and comment made of underscores.
    """
    return _HIDDEN.sub(lambda m: "_" * len(m.group()), text)


def lift(statement: str, resolve: Resolve) -> tuple[str, Options]:
    """Blanks the options that tell of columns, and reads what they say.

    Every place in the statement stays where it was, and the options that
    tell of columns are blanked out of it. `resolve` fills in the macro
    variables that options are held in.

    Args:
        statement: The PROC SQL statement.
        resolve: Fills in the macro variables that options are held in.

    Returns:
        The statement with its options blanked, and the options found.

    Raises:
        Refused: When an option is not known, or a table is read with two
            sets of options.
    """
    bare = unquoted(statement)
    blanks: list[tuple[int, int]] = []
    made = None
    seen: dict[tuple[str, str], DataSet | None] = {}
    if found := _MADE.search(bare):
        name, made, _ = _table(
            statement, bare, found.end(), resolve, blanks, always=True
        )
        if made and made.rename and found[0].lower().startswith("insert"):
            raise Refused(f"RENAME= on {name}, filled by INSERT, is not read")
    for found in _FROM.finditer(bare):
        at = found.end()
        while True:
            name, data_set, at = _table(statement, bare, at, resolve, blanks)
            alias = _ALIAS.match(bare, at)
            if name is not None:
                key = name.lower(), alias[1].lower() if alias else ""
                if seen.setdefault(key, data_set) != data_set:
                    raise Refused(f"{name} is read with two sets of options")
            comma = _COMMA.match(bare, alias.end() if alias else at)
            if not comma:
                break
            at = comma.end()
    for start, end in blanks:
        blank = re.sub(r"[^\n]", " ", statement[start:end])
        statement = statement[:start] + blank + statement[end:]
    return statement, Options(
        made, {k: d for k, d in seen.items() if d is not None}
    )


def _table(
    statement: str,
    bare: str,
    at: int,
    resolve: Resolve,
    blanks: list[tuple[int, int]],
    always: bool = False,
) -> tuple[str | None, DataSet | None, int]:
    """Reads the table named at a place, and what its options say.

    Its options are blanked where they tell of columns, or always when
    `always` is set, so that a list of columns may follow the name.

    Args:
        statement: The PROC SQL statement, with its options as written.
        bare: The statement with strings and comments blanked.
        at: The place in the statement where the table name starts.
        resolve: Fills in the macro variables that options are held in.
        blanks: The spans of options to blank, added to in place.
        always: Whether to blank the options whatever they say.

    Returns:
        The table name (None for an inline view or no name), its options (None
        where they name no column), and the place where the name and its
        options end.

    Raises:
        Refused: When the options of the table hold a macro reference that
            is not known.
    """
    found = _NAME.match(bare, at)
    if not found:
        # an inline view: its own FROM is found, the list goes on after it
        if bare.startswith("(", at):
            closed = table_options.closing(bare, at)
            return None, None, at if closed is None else closed + 1
        return None, None, at
    name = found[1]
    if not found[2]:
        return name, None, found.end()
    opened = found.end() - 1
    closed = table_options.closing(bare, opened)
    if closed is None:
        return name, None, found.end()
    options = statement[opened + 1 : closed]
    held = "&" in bare[opened:closed] or "%" in bare[opened:closed]
    if held:
        options = resolve(options)[0]
        # only the table written may have a list of columns or definitions
        after = bare[closed + 1 :]
        listed = always and not re.match(r"\s*(?:as\b|\()", after, re.I)
        if not listed and _UNFILLED.match(unquoted(options)):
            raise Refused(f"the data set options of {name} are not known")
    # column definitions and lists name no option
    empty = held and not options.strip()
    if not empty and not _OPTION.match(unquoted(options)):
        return name, None, found.end()
    data_set = None
    if not empty:
        with lineage_reading(True):
            data_set = table_options.column_options(
                "t" if "&" in name else name, options
            )
    # a reference left in the statement would be read as a column
    if always or held or data_set is not None:
        blanks.append((opened, closed + 1))
    return name, data_set, closed + 1


def read_as(data_set: DataSet, column: str) -> str | None:
    """Finds the table's own name for a column the statement calls by another.

    Args:
        data_set: The options of the table.
        column: The column as the statement calls it.

    Returns:
        The name the table gives the column, in upper case, or None when the
        options leave no such column.
    """
    olds = {new.lower(): old for old, new in data_set.rename}
    old = olds.get(column.lower(), column)
    seen = data_set.columns_after((old,))
    return old.upper() if seen and seen[0].lower() == column.lower() else None


def called(data_set: DataSet | None, column: str) -> str | None:
    """Finds what a table calls a column, as the query that makes it does.

    Args:
        data_set: The options of the table, or None where it has none.
        column: The column as the query names it.

    Returns:
        The column as given where there are no options, otherwise the name
        the table gives it in upper case, or None when the table does not
        hold it.
    """
    if data_set is None:
        return column
    seen = data_set.columns_after((column,))
    return seen[0].upper() if seen else None
