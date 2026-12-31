"""Reads the columns a model procedure takes from its input.

The names in a model PROC's MODEL, FREQ, WEIGHT and WHERE statements are
columns of the table it reads, whether or not it writes a table, so that
table and the ones it was copied from have them.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import TYPE_CHECKING

from sqlglot import exp

from sas_lineage.parser.extractors.var_lists import has_prefix, written_out
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.translator import dataset_options
from sas_lineage.translator.sas_sql_text import Refused
from sas_lineage.translator.steps import Program, Stub

if TYPE_CHECKING:
    from sas_lineage.parser.user_lineage import Walker
    from sas_lineage.translator.steps import Statement, Untranslated

_PROC = re.compile(r"proc\s+(?:logistic|reg|genmod|glm|phreg)\b([^;]*)", re.I)
_QUOTED = r"""'[^']*'|"[^"]*\""""
# what may stand before the target of a programming statement
_LEAD = re.compile(r"(?:(?:if\b.*?\bthen|else|effect|do)\b\s*)+", re.I | re.S)
_TARGET = re.compile(r"(\w+)\s*(?:=|\+)")
_ARRAY = re.compile(
    r"array\s+(\w+)\s*(?:[\[{(][^\]})]*[\]})])?(.*)", re.I | re.S
)
# response options, or the values that mark a censored row
_NOT_NAMES = re.compile(
    rf"\((?:[^()'\"]|{_QUOTED})*?(?:=|{_QUOTED})(?:[^()'\"]|{_QUOTED})*\)"
    r"|\([\s\d.,-]*\)"
)


def ask(
    program: Program,
    unmade: set[int],
    walker: Walker,
    writes_no_table: Callable[[tuple[Statement, ...]], bool],
) -> None:
    """Gives each model procedure's names to the step that wrote its input.

    The step is the last one before the procedure that wrote the table it
    reads, unless code that was not read may have written it again since.
    Call before the columns are written.

    Args:
        program: The program whose steps and untranslated code are asked.
        unmade: The ids of steps whose output was not made.
        walker: The walker that records the names each step must write.
        writes_no_table: Tells whether statements write no table.
    """
    at = {id(s): i for i, s in enumerate(program.statements)}
    # a step that writes several tables is there once for each
    entries = {
        id(e.statements[0]): e for e in (*program.steps, *program.untranslated)
    }
    for entry in entries.values():
        first = entry.statements[0]
        proc = _PROC.match(blank_comments(first.text).strip())
        if not proc or id(first) not in at:
            continue
        try:
            table, asked = _input(proc[1])
        except Refused:
            continue
        here = at[id(first)]
        writer, since = None, -1
        for step in program.steps:
            i = at.get(id(step.statements[0]), here)
            output = step.output.library, step.output.name
            if (
                since <= i < here
                and id(step) not in unmade
                and output[1] != "_null_"
                and table in (None, output)
            ):
                writer, since = step, i
        if writer is None or isinstance(writer, Stub):
            continue
        if table is None and writer.appends:
            continue
        between = (
            other
            for other in program.untranslated
            if since < at.get(id(other.statements[0]), -1) < here
        )
        if any(_may_make(o, table, writes_no_table) for o in between):
            continue
        rest = [blank_comments(s.text).strip() for s in entry.statements[1:]]
        for statement in rest:
            asked += _names(statement)
        own = _made_here(rest)
        walker.demand[id(writer)].update(
            name
            for name in (n.lower() for n in asked)
            if name not in own and walker.wrote(writer, name) is not False
        )


def _may_make(
    entry: Untranslated,
    table: tuple[str, str] | None,
    writes_no_table: Callable[[tuple[Statement, ...]], bool],
) -> bool:
    """Whether code that was not read may have made the input again.

    Args:
        entry: The untranslated code that may write the input.
        table: The library and member of the input, or None for the last
            table made.
        writes_no_table: Tells whether statements write no table.

    Returns:
        True when the code may write the input, False when it writes no
        table or does not name the input.
    """
    if writes_no_table(entry.statements):
        return False
    text = " ".join(s.text for s in entry.statements)
    return table is None or bool(re.search(rf"\b{table[1]}\b", text, re.I))


def _input(header: str) -> tuple[tuple[str, str] | None, list[str]]:
    """Reads the DATA= table and the names its options read.

    The table is taken from the DATA= option, and is None when the
    procedure reads the last table made. Refuses where the names the
    options read would not be the procedure's own, as after a RENAME.

    Args:
        header: The text of the procedure after its name.

    Returns:
        The library and member of the table, or None for the last table
        made, and the names that the KEEP and WHERE options read.

    Raises:
        Refused: When a RENAME option means the names the procedure reads
            are not the table's.
    """
    found = re.search(r"\bdata\s*=", header, re.I)
    if not found:
        return None, []
    written, _ = dataset_options.take_dataset(header, found.end())
    name, _, options = written.partition("(")
    library, _, member = name.strip().lower().rpartition(".")
    asked: list[str] = []
    if options:
        for key, value in dataset_options.split_options(options[:-1]):
            key, value = key.lower(), value.strip()
            if key == "rename":
                raise Refused("the names are new ones")
            if value.startswith("("):
                value = value[1:-1]
            if key == "keep":
                asked += _listed(value)
            elif key == "where":
                asked += _tested(value)
    return (library or "work", member), asked


def _listed(text: str) -> list[str]:
    """Lists the names of a variable list the code alone settles.

    Args:
        text: The text of a variable list.

    Returns:
        The names, or an empty list where the names are not known or a
        prefix such as `x:` makes them unknown.
    """
    names = written_out(text)
    return [] if names is None or has_prefix(names) else names


def _tested(condition: str) -> list[str]:
    """Lists the columns that a WHERE condition names.

    Args:
        condition: The text of a SAS WHERE condition.

    Returns:
        The names of the columns, or an empty list where the condition has
        no certain SQL form.
    """
    try:
        tree = dataset_options.condition(condition)
    except Refused:
        return []
    return [c.name for c in tree.find_all(exp.Column)]


def _made_here(statements: list[str]) -> set[str]:
    """Collects the names the procedure makes itself.

    These are the names made in an EFFECT statement or in programming
    statements, which the procedure reads back rather than takes from its
    input.

    Args:
        statements: The text of the statements that follow the procedure.

    Returns:
        The lower-case names that the statements make.
    """
    made: set[str] = set()
    for statement in statements:
        text = _LEAD.sub("", statement)
        if array := _ARRAY.match(text):
            made.add(array[1].lower())
            # an element may be set by its place in the array
            made.update(re.findall(r"[a-z_]\w*", array[2].lower()))
        elif target := _TARGET.match(text):
            made.add(target[1].lower())
    return made


def _names(statement: str) -> list[str]:
    """Lists the variables a MODEL, FREQ, WEIGHT or WHERE statement names.

    Args:
        statement: The text of one statement of the procedure.

    Returns:
        The names the statement reads, or an empty list for any other
        statement or where the names are not known.
    """
    text = statement.strip().rstrip(";").strip()
    text = re.sub(r"^\w+\s*:\s*", "", text)
    word, rest = [*text.split(None, 1), "", ""][:2]
    if word.lower() == "where":
        return _tested(rest)
    if word.lower() in ("freq", "weight"):
        return _listed(rest.partition("/")[0])
    if word.lower() != "model":
        return []
    left, equals, right = _NOT_NAMES.sub(" ", rest).partition("=")
    if not equals:
        return []
    # `y(descending)`: brackets behind a response hold its options
    left = re.sub(r"(?<=\w)\s*\([^()]*\)", " ", left)
    effects, _, options = right.partition("/")
    offset = re.search(r"\boffset\s*=\s*([A-Za-z_]\w*)", options, re.I)
    return [
        *_listed(re.sub(r"[*/(),]", " ", left)),
        *_listed(re.sub(r"[*|!()]|@\s*\d+", " ", effects)),
        *([offset[1]] if offset else []),
    ]
