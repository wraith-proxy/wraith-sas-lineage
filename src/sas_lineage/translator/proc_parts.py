"""What the readers of `proc sort`, `means`, `freq` and `append` share.

A PROC block is split into its header options and statements. There is also an
answer for a PROC that only prints.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, fields

from sqlglot import exp

from sas_lineage.parser.extractors.var_lists import expand_ranges
from sas_lineage.secrets import cut
from sas_lineage.translator import dataset_options
from sas_lineage.translator.refused import Refused, for_lineage, only_columns
from sas_lineage.translator.sas_sql_text import SPECIAL_LISTS
from sas_lineage.translator.statements import Block, is_global
from sas_lineage.translator.steps import (
    Result,
    Statement,
    Step,
    TableRef,
    Untranslated,
)
from sas_lineage.translator.tokens import lex

PRINTS = "report layout, no dbt equivalent"
NAMES = re.compile(r"[A-Za-z_]\w*")
QUIET = {"run", "quit", "title", "footnote", "options"}


@dataclass(frozen=True)
class Part:
    """One PROC statement: its first word, its rest, and the statement.

    The rest is given without comments and the closing semicolon.
    """

    word: str
    body: str
    statement: Statement


@dataclass(frozen=True)
class Proc:
    """`options` are the header's, in order, as `(name, value or None)`."""

    block: Block
    options: tuple[tuple[str, str | None], ...]
    parts: tuple[Part, ...]

    def option(self, name: str) -> str | None:
        """Returns the value of a named option, or None.

        Args:
            name: The option name to look up.

        Returns:
            The value of the first option with that name, or None if absent.
        """
        for key, value in self.options:
            if key == name:
                return value
        return None

    def has(self, name: str) -> bool:
        """Tells whether an option is present.

        Args:
            name: The option name to look for.

        Returns:
            True if an option with that name is set, as a flag or with a value.
        """
        return any(key == name for key, _ in self.options)

    def all(self, word: str) -> list[Part]:
        """Returns every part of the PROC with the given word.

        Args:
            word: The statement word to match, in lowercase.

        Returns:
            The matching parts in order, possibly empty.
        """
        return [p for p in self.parts if p.word == word]


def without_comments(text: str) -> str:
    """Returns the text with comments blanked out, layout kept.

    Args:
        text: The SAS source to strip of comments.

    Returns:
        The text, with each comment turned into one space.
    """
    return "".join(
        " " if t.hidden and t.kind != "WS" else t.text for t in lex(text)
    )


def parse_proc(block: Block) -> Proc:
    """Reads a PROC block into its header and statement parts.

    Statements that do nothing, and global statements when tracing lineage, are
    skipped.

    Args:
        block: The block that starts with a PROC statement.

    Returns:
        The PROC header and its parts, with quiet statements left out.
    """
    header, *rest = block.statements
    text = without_comments(header.text).strip().rstrip(";")
    after = re.sub(r"(?is)^\s*proc\s+\w+", "", text)
    parts = []
    for statement in rest:
        body = without_comments(statement.text).strip().rstrip(";")
        word, _, tail = body.partition(" ")
        word = word.lower()
        # `;;` says nothing
        if word in QUIET or (for_lineage() and (not body or is_global(body))):
            continue
        parts.append(Part(word, tail.strip(), statement))
    return Proc(block, _header(after), tuple(parts))


def options_of(text: str) -> tuple[tuple[str, str | None], ...]:
    """Returns the options of a PROC-style statement.

    Works for statements written like a PROC, such as the APPEND statement of
    PROC DATASETS.

    Args:
        text: The statement text that follows its leading keyword.

    Returns:
        The options as (name, value) pairs, with value None for a flag.
    """
    return _header(text)


def _header(text: str) -> tuple[tuple[str, str | None], ...]:
    """Parses the options after a PROC name into name-value pairs.

    Dataset options are read as dataset options; other options take one value.

    Args:
        text: The options text to read.

    Returns:
        The options in order as (name, value) pairs, with value None for a
        flag.

    Raises:
        Refused: The text has a part that is not an option name.
    """
    items: list[tuple[str, str | None]] = []
    pos = 0
    pattern = re.compile(r"\s*([A-Za-z_]\w*)\s*(=)?")
    while pos < len(text) and text[pos:].strip():
        found = pattern.match(text, pos)
        if not found:
            raise Refused(
                f"the PROC statement `{cut(text.strip(), 50)}` is not read"
            )
        name = found.group(1).lower()
        pos = found.end()
        if not found.group(2):
            items.append((name, None))
            continue
        if name in {"data", "out", "base", "dupout", "outfreq"}:
            value, pos = dataset_options.take_dataset(text, pos)
        else:
            value, pos = _single(text, pos)
        items.append((name, value))
    return tuple(items)


def _single(text: str, pos: int) -> tuple[str, int]:
    """Reads one option value from text at pos.

    Args:
        text: The text holding the option value.
        pos: Where in the text the value starts.

    Returns:
        The value, with its brackets or quotes kept, and the position after it.
        An empty value if none is found.
    """
    found = re.compile(r"\s*(\([^)]*\)|'[^']*'|\"[^\"]*\"|[^\s]+)").match(
        text, pos
    )
    if not found:
        return "", pos
    return found.group(1), found.end()


def names(text: str, what: str) -> list[str]:
    """Returns the plain variable names in a text.

    A range or special list such as _numeric_ is refused. Only the columns of a
    numbered range are expanded when only columns are asked for.

    Args:
        text: The list of variable names to read.
        what: What the list is, for the error message.

    Returns:
        The variable names in order.

    Raises:
        Refused: A word is not a plain variable name, or is a special list.
    """
    words = (expand_ranges(text) if only_columns() else text).split()
    if not all(NAMES.fullmatch(w) for w in words) or any(
        w.lower() in SPECIAL_LISTS for w in words
    ):
        raise Refused(
            f"{what} `{cut(' '.join(text.split()), 50)}` is not a plain list "
            "of variables"
        )
    return words


def only_prints(block: Block) -> Result:
    """Lists a printing PROC that writes no table as untranslated.

    Args:
        block: The block of the printing PROC.

    Returns:
        A Result listing the block's statements as untranslated, marked with
        the printing reason.
    """
    return Result(untranslated=[Untranslated(block.statements, PRINTS)])


def unhandled(proc: Proc, handled: set[str], what: str) -> None:
    """Refuses the first PROC statement that is not handled.

    Args:
        proc: The PROC whose statements are checked.
        handled: The statement words the caller translates.
        what: What the PROC is, for the error message.

    Raises:
        Refused: A statement of the PROC is neither handled nor quiet.
    """
    for part in proc.parts:
        if part.word not in handled:
            raise Refused(
                f"the {part.word} statement of {what} is not translated"
            )


def where_of(proc: Proc) -> exp.Expression | None:
    """Returns the condition of a PROC's where statement.

    Args:
        proc: The PROC to read the where statement from.

    Returns:
        The condition of the one where statement, or None if there is none.

    Raises:
        Refused: The PROC has more than one where statement.
    """
    parts = proc.all("where")
    if len(parts) > 1:
        raise Refused("more than one where statement")
    return dataset_options.condition(parts[0].body) if parts else None


@dataclass(frozen=True)
class _ModelTable(TableRef):
    """A working table kept as a model, since outside steps need its rows.

    A report prints its rows, or a test checks them. It is still `work.<name>`
    for every label and read.
    """

    @property
    def working(self) -> bool:
        """Says whether the table is a working table.

        Returns:
            False, the value this class gives.
        """
        return False


def keep_as_model(step: Step) -> None:
    """Makes a working output table a named model table.

    A table that is not working is already a model, so it is left as it is.

    Args:
        step: The step whose output may be working.
    """
    output = step.output
    if output.working:
        step.output = _ModelTable(
            **{f.name: getattr(output, f.name) for f in fields(output)}
        )
