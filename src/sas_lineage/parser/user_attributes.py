"""How a hand-written step sets a table's type, length, format and label.

It acts on the table the step writes, its stored attributes. It states them in
`length`, `format`, `label` and `attrib` statements in a DATA step, in column
definitions or SELECT items in PROC SQL, and in PROC DATASETS `modify`. It
keeps, moves or drops what was said before. Where that cannot be told, nothing
is said. A PROC's `format` or `label` statement, DATASETS apart, only shapes
what it prints.
"""

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

from sas_lineage.parser.stored_attributes import (
    Stored,
    created,
    read_stored,
)
from sas_lineage.translator.dataset_options import PAIR, split_options
from sas_lineage.translator.refused import Refused
from sas_lineage.translator.steps import Statement, Step, Stub, TableRef

Facts = dict[str, Stored]
WorkedOut = Callable[[Statement], str]

_DECLARING = ("length", "format", "label", "attrib")
# `_all_`, `a1-a3`, `pre:`: names that cannot be listed.
_NAME_LIST = re.compile(
    r"\b_(?:all|numeric|character|char)_\b|\w\s*--?\s*[a-z_]|\w:", re.I
)
_QUOTED = re.compile(r"""'(?:[^']|'')*'|"(?:[^"]|"")*\"""")
_MODIFIER = re.compile(
    r"\b(?:format|informat|label|length|transcode)\s*=\s*[^\s,]+", re.I
)
_PLAIN_ITEM = re.compile(
    r"\s*(?:distinct\s+)?(?:\w+\.)?(\*|\w+)(?:\s+(?:as\s+)?(\w+))?\s*",
    re.I,
)


@dataclass(frozen=True)
class Modified:
    """One PROC DATASETS `modify` statement, and the table it changes.

    It belongs to a `modify` group.
    """

    output: TableRef
    statement: Statement

    @property
    def first_line(self) -> int:
        """Gives the line where the statement starts.

        Returns:
            The line number of the statement in the source.
        """
        return self.statement.line


_OF_MODIFY = ("format", "informat", "label", "rename", "attrib")


def modified(
    statements: Iterable[Statement], worked_out: WorkedOut
) -> Iterator[Modified]:
    """Yields each modify statement under a PROC DATASETS step.

    Args:
        statements: The statements of the code, in code order.
        worked_out: Gives a statement's text with the macro variables it can
            fill in.

    Yields:
        Each statement that modifies a table under a PROC DATASETS step, with
        that table.
    """
    library, table = None, None
    for statement in statements:
        word = statement.keyword
        if word in ("proc", "data", "quit"):
            text = worked_out(statement)
            library, table = None, None
            if re.match(r"\s*proc\s+datasets\b", text, re.I):
                option = re.search(
                    r"\b(?:lib|library)\s*=\s*(\w+)", text, re.I
                )
                library = option.group(1) if option else "work"
        elif library and word == "modify":
            name = re.match(r"\s*modify\s+(\w+)", worked_out(statement), re.I)
            table = name and TableRef(
                library.lower(), name.group(1).lower(), name.group(1)
            )
        elif table and word in _OF_MODIFY:
            yield Modified(table, statement)
        else:
            table = None


class _Untold(Exception):
    """What the names are cannot be told."""


def step_facts(
    step: Step | Stub, before: Facts, worked_out: WorkedOut
) -> Facts:
    """Gives the facts a step leaves in the table it writes.

    If the step only appends or changes rows, the facts stay as before. If the
    code cannot be read with certainty, none are given.

    Args:
        step: The step or stub that writes the table.
        before: The facts of the table before the step ran.
        worked_out: Gives a statement's text with the macro variables it can
            fill in.

    Returns:
        The facts of the table after the step, or none when they are not known.
    """
    keywords = {s.keyword for s in step.statements}
    if (
        getattr(step, "appends", False)
        # A Stub does not say that it appends.
        or any(_proc(s) == "append" for s in step.statements)
        or getattr(step, "existing", "")
        or keywords & {"insert", "update", "delete"}
        and "data" not in keywords
    ):
        return before
    try:
        if "data" in keywords:
            return _data_step(step, before, worked_out)
        if "create" in keywords:
            return _created_table(step, before, worked_out)
        # Only a sort is known to leave the columns of its input as they are.
        sort = any(_proc(s) == "sort" for s in step.statements)
        if not (sort and _reads_itself(step)):
            return {}
        return _with_options(
            _with_options(before, step, worked_out, output=False),
            step,
            worked_out,
            output=True,
        )
    except (_Untold, Refused):
        return {}


def _proc(statement: Statement) -> str:
    """Gives the PROC name of a statement, or an empty string.

    Args:
        statement: A statement of the step's code.

    Returns:
        The lower-case PROC name, such as sort, or an empty string when the
        statement is not a PROC.
    """
    words = statement.text.lower().rstrip(";").split()
    return words[1] if words[:1] == ["proc"] and len(words) > 1 else ""


def _data_step(
    step: Step | Stub, before: Facts, worked_out: WorkedOut
) -> Facts:
    """Gives the facts of a DATA step's output table.

    When the step's first input is its own output, the facts start from what
    that table had before. Declaring statements are applied in order, then
    keep, drop and rename, then the options on the output table.

    Args:
        step: The DATA step to read.
        before: The facts of the output table before the step ran.
        worked_out: Gives a statement's text with the macro variables it can
            fill in.

    Returns:
        The facts of the output table after the step.
    """
    facts: Facts = {}
    # A column takes its attributes from the first table that has it.
    if step.inputs and _same(step.inputs[0], step.output):
        facts = _with_options(before, step, worked_out, output=False)
    keep: set[str] | None = None
    drop: set[str] = set()
    rename: list[tuple[str, str]] = []
    for statement in step.statements:
        word = statement.keyword
        if word in _DECLARING:
            facts = stated(facts, worked_out(statement))
        elif word in ("keep", "drop", "rename"):
            body = worked_out(statement).strip().rstrip(";")[len(word) :]
            if word == "rename":
                rename += _pairs(body)
            elif word == "keep":
                keep = (keep or set()) | _names(body)
            else:
                drop |= _names(body)
    facts = _reshaped(facts, keep, drop, rename)
    return _with_options(facts, step, worked_out, output=True)


def _created_table(
    step: Step | Stub, before: Facts, worked_out: WorkedOut
) -> Facts:
    """Gives the facts of a CREATE TABLE step's new table.

    Columns from a table other than the output are not taken, since which
    column an item names is not known with a second table.

    Args:
        step: The step that creates the table.
        before: The facts of the output table before the step ran.
        worked_out: Gives a statement's text with the macro variables it can
            fill in.

    Returns:
        The facts of the created table after the step.
    """
    facts: Facts = {}
    # With a second table, whose column an item names is not known.
    if step.inputs and all(_same(i, step.output) for i in step.inputs):
        before = _with_options(before, step, worked_out, output=False)
    else:
        before = {}
    for statement in step.statements:
        if statement.keyword != "create":
            continue
        parts = created(worked_out(statement))
        for part in parts:
            text = _MODIFIER.sub(" ", _QUOTED.sub("''", part))
            if item := _PLAIN_ITEM.fullmatch(text):
                source, new = (w and w.lower() for w in item.groups())
                if source == "*":
                    facts.update(before)
                elif source in before:
                    facts[new or source] = before[source]
        for part in parts:
            facts = _merged(facts, read_stored(part))
    return _with_options(facts, step, worked_out, output=True)


def stated(facts: Facts, text: str) -> Facts:
    """Gives the facts after one declaring or rename statement.

    A format or attrib that may touch any column first clears the format of
    every column, since it may set or remove it.

    Args:
        facts: The facts before the statement.
        text: The statement's text, with the macro variables it can fill in
            filled in.

    Returns:
        The facts after the statement, or none when a rename cannot be read.
    """
    words = text.strip().rstrip(";").split(None, 1)
    if len(words) < 2:
        return facts
    word, body = words[0].lower(), words[1]
    if word == "rename":
        try:
            return _reshaped(facts, None, set(), _pairs(body))
        except _Untold:
            return {}
    if word not in _DECLARING:
        return facts
    if word in ("format", "attrib") and _NAME_LIST.search(
        _QUOTED.sub("''", body)
    ):
        # It may set or remove the format of any column.
        facts = {n: s._replace(format=None) for n, s in facts.items()}
    return _merged(facts, read_stored(text))


def reshown(step: Step, worked_out: WorkedOut) -> Callable[[str], Stored]:
    """Tells which formats and labels a step's output loses.

    A field set to empty means the step's own format or label statements change
    it, so the input's value is not the output's.

    Args:
        step: The step whose format, label and attrib statements are read.
        worked_out: Gives a statement's text with the macro variables it can
            fill in.

    Returns:
        A function that takes a lower-case column name and returns its Stored
        marks.
    """
    named: Facts = {}
    every = False
    for statement in step.statements:
        if statement.keyword not in ("format", "label", "attrib"):
            continue
        text = worked_out(statement)
        every = every or bool(_NAME_LIST.search(_QUOTED.sub("''", text)))
        named = _merged(named, read_stored(text))

    def of(column: str) -> Stored:
        """Gives the format and label marks of one column.

        Args:
            column: A lower-case column name of the input.

        Returns:
            The Stored marks of the column, where a field is empty if the
            output's value does not carry over.
        """
        said = named.get(column, Stored())
        return Stored(
            format="" if every or said.format == "" else None,
            label="" if said.label == "" else None,
        )

    return of


def _merged(facts: Facts, said: Facts) -> Facts:
    """Merges two sets of facts, letting the later one win.

    Each fact is laid over the one before it, so unset fields keep their old
    values.

    Args:
        facts: The facts before the statements.
        said: The facts that the later statements give.

    Returns:
        The facts with the new ones laid over the old.
    """
    found = dict(facts)
    for name, new in said.items():
        found[name] = new.over(found.get(name, Stored()))
    return found


def _same(a: TableRef, b: TableRef) -> bool:
    """Tells whether two tables are the same, ignoring case.

    Args:
        a: A table reference.
        b: The table reference to compare with a.

    Returns:
        True when the libraries and names match, ignoring case.
    """
    return (a.library.lower(), a.name.lower()) == (
        b.library.lower(),
        b.name.lower(),
    )


def _reads_itself(step: Step | Stub) -> bool:
    """Tells whether a step has inputs and reads only its output.

    Args:
        step: The step to check.

    Returns:
        True when the step has inputs and all of them are its output table.
    """
    return bool(step.inputs) and all(
        _same(i, step.output) for i in step.inputs
    )


def _names(text: str) -> set[str]:
    """Gives the set of column names in a keep or drop list.

    A list the code cannot read as plain names is not guessed at.

    Args:
        text: The text inside a keep or drop statement, or a keep= or drop=
            option.

    Returns:
        The lower-case names in the text.

    Raises:
        _Untold: When the text is not a plain list of column names.
    """
    words = text.lower().split()
    if not all(re.fullmatch(r"[a-z_]\w*", w) for w in words):
        raise _Untold
    if _NAME_LIST.search(text):
        raise _Untold
    return set(words)


def _pairs(text: str) -> list[tuple[str, str]]:
    """Gives the old and new names of a rename list, lower-cased.

    Args:
        text: The pairs written in a rename list.

    Returns:
        Each (old, new) pair, lower-cased, in order.

    Raises:
        _Untold: When the text holds anything other than name pairs.
    """
    if PAIR.sub("", text).strip():
        raise _Untold
    return [(o.lower(), n.lower()) for o, n in PAIR.findall(text)]


def _reshaped(
    facts: Facts,
    keep: set[str] | None,
    drop: set[str],
    rename: Iterable[tuple[str, str]],
) -> Facts:
    """Applies keep, drop and then rename to a set of facts.

    A renamed column replaces any column that already has its new name.

    Args:
        facts: The facts to reshape.
        keep: The names to keep, or None to keep all.
        drop: The names to drop.
        rename: The (old, new) pairs to rename.

    Returns:
        The facts after keeping, dropping and renaming.
    """
    facts = {
        n: s
        for n, s in facts.items()
        if (keep is None or n in keep) and n not in drop
    }
    moved = {new: facts[old] for old, new in rename if old in facts}
    gone = {name for pair in rename for name in pair}
    return {n: s for n, s in facts.items() if n not in gone} | moved


def _with_options(
    facts: Facts, step: Step | Stub, worked_out: WorkedOut, *, output: bool
) -> Facts:
    """Applies keep, drop and rename options on a step's table.

    Only the options written where the table is read, or where it is written,
    are applied, as the output flag selects.

    Args:
        facts: The facts to reshape.
        step: The step whose statements hold the options.
        worked_out: Gives a statement's text with the macro variables it can
            fill in.
        output: True to apply the options where the table is written, False
            where it is read.

    Returns:
        The facts after the options are applied.
    """
    for statement in step.statements:
        for options in _options(statement, worked_out, step.output, output):
            keep, drop, rename = None, set(), []
            for name, value in split_options(options):
                name, value = name.lower(), value.strip()
                if name == "keep":
                    keep = _names(value)
                elif name == "drop":
                    drop = _names(value)
                elif name == "rename":
                    rename = _pairs(value.removeprefix("(").removesuffix(")"))
            facts = _reshaped(facts, keep, drop, rename)
    return facts


def _options(
    statement: Statement,
    worked_out: WorkedOut,
    table: TableRef,
    output: bool,
) -> list[str]:
    """Gives the text in brackets after each mention of a table.

    Only brackets that hold name= options are kept, since a CREATE TABLE column
    list is not a list of options.

    Args:
        statement: The statement to search.
        worked_out: Gives a statement's text with the macro variables it can
            fill in.
        table: The table whose mentions are searched for.
        output: True to find mentions where the table is written, False where
            it is read.

    Returns:
        The text inside each bracket that holds options, in code order.
    """
    text = worked_out(statement)
    masked = _QUOTED.sub(lambda m: "_" * len(m.group()), text)
    library = re.escape(table.library)
    if table.library.lower() == "work":
        library = rf"(?:{library}\.)?"
    else:
        library += r"\."
    mention = rf"(?<![\w.&]){library}{re.escape(table.name)}\s*\("
    found = []
    for at in re.finditer(mention, masked, re.I):
        written = statement.keyword == "data" or bool(
            re.search(
                r"(?:create\s+table|\bout\s*=)\s*$", masked[: at.start()], re.I
            )
        )
        if written != output:
            continue
        depth, end = 1, at.end()
        while end < len(masked) and depth:
            depth += (masked[end] == "(") - (masked[end] == ")")
            end += 1
        inside = text[at.end() : end - 1]
        # A column list of `create table` is not a list of options.
        if re.match(r"\s*\w+\s*=", inside):
            found.append(inside)
    return found
