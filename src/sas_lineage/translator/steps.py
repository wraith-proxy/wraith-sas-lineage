"""What the readers make and everything after them uses.

Plain data. Nothing here knows dbt.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from sqlglot import exp

from sas_lineage.temporary import TEMPORARY_LIBRARIES

# Not a mart: a temporary library, or a staging one.
WORKING_LIBRARIES = {w.lower() for w in TEMPORARY_LIBRARIES} | {
    "stg",
    "staging",
}
_TYPES_ROWS = re.compile(r"\s*(?:datalines|cards|lines)4?\s*(?:;|$)", re.I)


_WORK_ALIASES: ContextVar[frozenset[str]] = ContextVar(
    "work_aliases", default=frozenset()
)


@contextmanager
def read_as_work(librefs: set[str]) -> Iterator[None]:
    """Reads the given librefs as WORK inside the block.

    Two spellings of one table then link as one name, so lineage is not split
    across them.

    Args:
        librefs: The librefs to read as WORK, in any letter case.

    Yields:
        Nothing; the caller's block runs while the librefs are read as WORK.
    """
    token = _WORK_ALIASES.set(frozenset(n.lower() for n in librefs))
    try:
        yield
    finally:
        _WORK_ALIASES.reset(token)


def library_of(written: str) -> str:
    """Returns the library a table name belongs to.

    A name with no library, or one read as WORK, is placed in WORK, the one
    place that is said.

    Args:
        written: The libref part of a table name as written, or an empty string
            when there is none.

    Returns:
        The lowercase libref, or work when there is none or it is read as WORK.
    """
    name = written.lower()
    return "work" if not name or name in _WORK_ALIASES.get() else name


@dataclass(frozen=True)
class Statement:
    """One SAS statement, from its first word to its semicolon.

    `comment` is the SAS comment written just above it, on one line.
    """

    file: str
    index: int
    line: int
    end_line: int
    text: str
    comment: str = ""
    doubted: tuple[tuple[int, str], ...] = ()
    """(offset in `text`, why) of each doubtful macro value filled in."""
    listed: tuple[tuple[int, str], ...] = ()
    """The same for each list read from a table: no doubt on the code, but
    a column chosen by it has a Gap."""
    import_place: int = 0
    """Of a PROC IMPORT that macro code wrote, `macros.Expansion.imports`."""

    @property
    def keyword(self) -> str:
        """The leading SAS keyword of the statement, lowercased.

        Returns:
            The first word of the text in lowercase, without a trailing
            semicolon, or an empty string when the text is blank.
        """
        words = self.text.split(None, 1)
        return words[0].lower().rstrip(";") if words else ""

    @property
    def types_rows(self) -> bool:
        """The last statement of its step, which types the rows in.

        `lines = 3;` only sets a variable.
        """
        return bool(_TYPES_ROWS.match(self.text))


@dataclass(frozen=True)
class Flag:
    """Something a person should look at, with the reason."""

    code: str
    message: str


@dataclass(frozen=True)
class TableRef:
    """A table, with `library` and `name` lower-cased for matching.

    `written` is the name as the code spells it. On a read, `writer` is the
    step that last wrote it, or None for a table that comes from outside.
    """

    library: str
    name: str
    written: str = ""
    writer: Step | Stub | None = None
    columns: tuple[str, ...] | None = None
    text_columns: frozenset[str] = frozenset()

    @property
    def working(self) -> bool:
        """Tells whether the table sits in a working library.

        Returns:
            True when the library is one of the working libraries.
        """
        return self.library in WORKING_LIBRARIES

    @property
    def label(self) -> str:
        """Library-qualified name that identifies the table.

        Uses the name as written when there is one, otherwise the resolved
        name.

        Returns:
            The library and the name joined with a dot, such as work.orders.
        """
        name = self.written or self.name
        return f"{self.library}.{name}"


class Located:
    """Where in the source a step or Stub sits."""

    statements: tuple[Statement, ...]

    @property
    def file(self) -> str:
        """The source file the table's code comes from.

        Returns:
            The file that holds the first statement.
        """
        return self.statements[0].file

    @property
    def first_line(self) -> int:
        """The earliest line any statement starts on.

        Returns:
            The smallest start line among the statements.
        """
        return min(s.line for s in self.statements)

    @property
    def last_line(self) -> int:
        """The last line any statement ends on.

        Returns:
            The largest end line among the statements.
        """
        return max(s.end_line for s in self.statements)

    @property
    def place(self) -> str:
        """Human-readable source location for messages.

        Returns:
            The file and one line number, or the file and a line range when the
            statements span several lines.
        """
        if self.first_line == self.last_line:
            return f"{self.file}, line {self.first_line}"
        return f"{self.file}, lines {self.first_line} to {self.last_line}"


@dataclass(frozen=True)
class History:
    """A table of versions: a changed row closes one and adds another.

    A changed row closes its current version and adds a new one. `key` finds a
    row's versions. `flag` is the column that says which is current, as
    `current`. `changed` is a condition over `final` (the incoming row) and
    `held` (the current version). `closed` sets columns of a version it closes.
    `new` sets the columns of a version it adds that the source does not give.
    New versions take `surrogate` from the highest one held plus one, in
    `order`, as `(column, descending)`.
    """

    key: str
    surrogate: str
    flag: str
    current: exp.Expression
    columns: tuple[str, ...]
    changed: exp.Expression
    closed: tuple[tuple[str, exp.Expression], ...]
    new: tuple[tuple[str, exp.Expression], ...]
    order: tuple[tuple[str, bool], ...]


@dataclass(eq=False)
class Step(Located):
    """One table made from others by one `SELECT`.

    `appends` is true when the step only adds its rows to what the table
    already holds: `tree` is then just the rows it adds. `key` names the
    columns a step matches rows on (an update or merge by key). Two
    programs writing one table are added together only when every one
    appends and none has a key. `existing` says how the rows meet the ones
    the table already holds: `append` adds them, `merge` replaces the rows
    with the same key and adds the others, `history` closes the versions
    that changed and adds new ones (`history` says how).
    """

    output: TableRef
    inputs: tuple[TableRef, ...]
    tree: exp.Select
    statements: tuple[Statement, ...]
    flags: tuple[Flag, ...] = ()
    appends: bool = False
    key: tuple[str, ...] = ()
    unique_in: tuple[tuple[TableRef, tuple[str, ...]], ...] = ()
    # a table and columns it must not have, or a second table and the only
    # columns the two may share
    apart_in: tuple[
        tuple[TableRef, TableRef | None, tuple[str, ...]], ...
    ] = ()
    existing: str = ""
    history: History | None = None
    # the working table that holds what the next step's INPUT reads
    holds_input: bool = False


@dataclass(frozen=True)
class Unknown:
    """A table whose name holds a macro variable, with `text` and `macro`.

    `text` is the name as written. `macro` is the first variable in it.
    """

    text: str
    macro: str


@dataclass(eq=False)
class Stub(Located):
    """A table SAS writes that could not be translated, from tokens alone.

    It has no tree, and it fails when built. `siblings` are the other tables
    the same statements write.
    """

    output: TableRef
    inputs: tuple[TableRef, ...]
    reason: str
    statements: tuple[Statement, ...]
    siblings: tuple[TableRef, ...] = ()
    flags: tuple[Flag, ...] = ()
    unknown_reads: tuple[Unknown, ...] = ()


@dataclass(frozen=True)
class Untranslated:
    """Statements no reader turned into a step."""

    statements: tuple[Statement, ...]
    reason: str


@dataclass
class Result:
    """What a reader hands back for one block."""

    steps: list[Step | Stub] = field(default_factory=list)
    untranslated: list[Untranslated] = field(default_factory=list)


@dataclass
class Program:
    """One SAS file: each statement is a step, a Stub or untranslated.

    `failure` says why the whole file could not be read; its Stubs then come
    from a plain scan of the text. `unclosed` says where the text ends inside a
    comment or quote that never closes, so everything after it was not read.
    """

    file: str
    statements: tuple[Statement, ...]
    steps: list[Step | Stub]
    untranslated: list[Untranslated]
    failure: str = ""
    unclosed: str = ""
    variables: tuple = ()
    log_flags: tuple[Flag, ...] = ()
    dbt_macros: tuple[tuple[str, str], ...] = ()
    ran: frozenset[tuple[str, int]] = frozenset()
    """`macros.Expansion.ran` of the file."""
    copied: frozenset[tuple[str, frozenset[str]]] = frozenset()
    """`context.Context.copied` of the file."""
    hashed: frozenset[tuple[str, str]] = frozenset()
    """`run_time_names.may_be_hashed` of the file."""
