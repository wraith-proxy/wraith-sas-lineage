"""Tokens to statements, and statements to blocks."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sas_lineage.translator.tokens import Token

import re
from dataclasses import dataclass
from itertools import islice

from sas_lineage.translator.refused import for_lineage
from sas_lineage.translator.steps import Statement
from sas_lineage.translator.tokens import lex

CLOSERS = {"run", "quit"}
OPENERS = {"proc", "data"}


@dataclass(frozen=True)
class Block:
    """Statements that belong together.

    A PROC or DATA step from its opener to its `run`/`quit`, or one statement
    of open code.

    `kind` is `"proc sql"`, `"proc sort"`, `"data"` or `"open"`.
    """

    kind: str
    statements: tuple[Statement, ...]


# statements that only PROC DATASETS takes on after a `run;`
_RUN_GROUP = frozenset(
    "age append audit change contents copy delete exchange ic index modify "
    "rebuild rename repair save".split()
)
# the most runs of a loop that are followed
MAX_LOOP = 1000


def split_statements(file: str, source: str) -> list[Statement]:
    """Splits source into its statements, in order.

    A last statement missing its semicolon still counts.

    Args:
        file: Name of the file the statements come from.
        source: SAS source text to split.

    Returns:
        Statements of source, in source order.
    """
    statements: list[Statement] = []
    first = last = None
    notes: list[str] = []
    ended = 0
    for tok in lex(source):
        if tok.hidden:
            if first is None and "COMMENT" in tok.kind and tok.line > ended:
                notes.append(_comment_text(tok.text))
            continue
        if first is None:
            first = tok
        last = tok
        if tok.is_semicolon:
            statements.append(
                _make(file, len(statements), source, first, last, notes)
            )
            first, notes, ended = None, [], tok.end_line
    if first is not None and last is not None:
        statements.append(
            _make(file, len(statements), source, first, last, notes)
        )
    return statements


def _comment_text(text: str) -> str:
    """Gives a comment's words on one line.

    Args:
        text: Comment text, including its markers.

    Returns:
        Words of the comment joined by single spaces, without its markers.
    """
    text = text.strip()
    if text.startswith("/*"):
        text = text.removeprefix("/*").removesuffix("*/")
    else:
        text = text.removeprefix("*").removesuffix(";")
    return " ".join(text.split())


def _make(
    file: str,
    index: int,
    source: str,
    first: Token,
    last: Token,
    notes: list[str],
) -> Statement:
    """Builds a Statement from its first and last tokens.

    Args:
        file: Name of the file the statement comes from.
        index: Position of the statement among its file's statements.
        source: Full source text the token positions refer to.
        first: First token of the statement.
        last: Last token of the statement.
        notes: Comment texts that came before the statement.

    Returns:
        Statement spanning first to last, with its comment text joined.
    """
    return Statement(
        file=file,
        index=index,
        line=first.line,
        end_line=last.end_line,
        text=source[first.start : last.stop],
        comment=" ".join(n for n in notes if n),
    )


def split_blocks(statements: list[Statement]) -> list[Block]:
    """Groups statements into the blocks they form.

    A RUN statement after rows stays with the step it ends. Statements outside
    any step stand alone as open blocks.

    Args:
        statements: Statements of one file, in order.

    Returns:
        Blocks covering the statements, in order.
    """
    blocks: list[Block] = []
    current: list[Statement] = []
    kind = ""

    def close() -> None:
        """Closes the current group into a block.

        Adds the current statements as a block of the current kind, then starts
        an empty group.
        """
        nonlocal current
        if current:
            blocks.append(Block(kind, tuple(current)))
        current = []

    for i, statement in enumerate(statements):
        word = statement.keyword
        # a `run;` after the rows stays with the step it ends
        if current and current[-1].types_rows and word != "run":
            close()
        if word in OPENERS:
            close()
            kind = _kind(statement)
            current = [statement]
        elif current:
            current.append(statement)
            if word in CLOSERS and not (
                word == "run" and _goes_on(kind, statements, i)
            ):
                close()
        else:
            blocks.append(Block("open", (statement,)))
    close()
    return blocks


def _goes_on(kind: str, statements: list[Statement], at: int) -> bool:
    """Whether a run statement only ends a RUN group.

    Applies only to PROC DATASETS when lineage reading is on. Global and null
    statements may stand between two groups; QUIT, RUN CANCEL, PROC and DATA
    end the step.

    Args:
        kind: Kind of the block the run statement sits in.
        statements: All statements of the file.
        at: Index of the run statement in statements.

    Returns:
        True if another RUN group follows before the step ends.
    """
    if kind != "proc datasets" or not for_lineage():
        return False
    if "cancel" in without_comments(statements[at].text).lower():
        return False
    for after in islice(statements, at + 1, None):
        word = after.keyword
        if word in OPENERS or word == "quit":
            return False
        if word in _RUN_GROUP:
            return True
    return False


def _kind(statement: Statement) -> str:
    """Gives the kind of a block from its first words.

    Args:
        statement: Statement that opens a block.

    Returns:
        Lowercase first word, with the PROC name after proc.
    """
    words = statement.text.rstrip(";").lower().split()
    if words[0] == "proc" and len(words) > 1:
        return f"proc {words[1]}"
    return words[0]


def paren_end(text: str, start: int) -> int:
    """Finds the parenthesis that closes an opening one.

    Quoted strings and block comments are skipped.

    Args:
        text: SAS code to search.
        start: Index of the opening parenthesis.

    Returns:
        Index of the matching closing parenthesis, or -1 if there is none.
    """
    depth = 0
    i = start
    while i < len(text):
        c = text[i]
        if c in "'\"":
            j = text.find(c, i + 1)
            if j < 0:
                return -1
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            if j < 0:
                return -1
            i = j + 1
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


_STRING_OR_COMMENT = re.compile(r"""('[^']*'|"[^"]*")|/\*.*?\*/""", re.S)


def without_comments(text: str) -> str:
    """Replaces each block comment outside a string with a space.

    Args:
        text: SAS code that may hold comments.

    Returns:
        Text with each such comment replaced by one space.
    """
    return _STRING_OR_COMMENT.sub(lambda m: m[1] or " ", text)


def without_strings(text: str) -> str:
    """Replaces strings and block comments with spaces.

    Args:
        text: SAS code that may hold strings and comments.

    Returns:
        Text with each string and block comment replaced by one space.
    """
    return _STRING_OR_COMMENT.sub(" ", text)


# SAS takes a global statement as it compiles, so none is part of the step it
# stands in. LIBNAME and FILENAME are left out: they change what a name of the
# step means. So is ENDSAS, after which no later step runs, and `ods output`,
# which makes a table. A variable of the same name is assigned to or summed.
_GLOBAL_STATEMENT = re.compile(
    r"(?:catname|checkpoint|dm|footnote\d*|goptions|lock|ods(?!\s+output\b)"
    r"|options|page|sasfile|skip|sysecho|title\d*|x)(?![\w.])"
    r"(?!\s*(?:[=+\[{:]|\([^;]*\)\s*[=+]))",
    re.I,
)


def is_global(text: str) -> bool:
    """Whether text is a global statement.

    Args:
        text: Text of one SAS statement.

    Returns:
        True if the statement is global, so it changes no table of the step.
    """
    return bool(_GLOBAL_STATEMENT.match(without_comments(text).strip()))


def split_commas(text: str) -> list[str]:
    """Splits text at top-level commas outside quotes.

    Commas inside parentheses or quotes do not split.

    Args:
        text: Text to split, such as a list of columns.

    Returns:
        Parts between top-level commas, in order.
    """
    parts, depth, current, quote = [], 0, [], ""
    for c in text:
        if quote:
            quote = "" if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        elif c == "," and depth == 0:
            parts.append("".join(current))
            current = []
            continue
        current.append(c)
    parts.append("".join(current))
    return parts
