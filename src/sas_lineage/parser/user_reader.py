"""The reader of hand-written code: User programs and User-written steps.

It reads the text with the translator, so the lineage comes from the same
steps as the dbt, and turns each step into Tables, Columns and hops. A step
that has no SQL form is read again for its columns alone. A Stub is a table
for which that failed too: it still gives its tables, and is handed back so
its plain column copies can be found, flagged.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from contextlib import AbstractContextManager

    from sas_lineage.translator.program import Program
    from sas_lineage.translator.shared import Library

import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from itertools import groupby
from pathlib import Path

from sqlglot import exp

from sas_lineage.flag_refs import StepRef, column_ref, job_ref, step_ref
from sas_lineage.ids import column_id as make_column_id
from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.ids import table_lineage_id
from sas_lineage.models import (
    ChainStatement,
    Column,
    Evidence,
    Flag,
    FlagReason,
    GapReason,
    LineageChain,
    Span,
    StatementDraft,
    StatementLocation,
    StepType,
    Table,
    TableLineage,
    Taking,
)
from sas_lineage.parser import model_reads, patterns, write_order
from sas_lineage.parser.column_types import Source, saw
from sas_lineage.parser.constraints import (
    ConstraintReader,
    Declared,
    may_constrain,
)
from sas_lineage.parser.doubted_statements import doubts_of
from sas_lineage.parser.extractors._factory import (
    forget_columns,
    new_column,
)
from sas_lineage.parser.extractors.data_step import modify_keys
from sas_lineage.parser.extractors.rsubmit import step_type_at
from sas_lineage.parser.gap_finder import placed_names
from sas_lineage.parser.inheritance import step_copies
from sas_lineage.parser.log_resolver import LogResolver, unquote_macro
from sas_lineage.parser.pdv_step import (
    FILE_INPUT,
    UNKNOWN_FILE,
    Followed,
    Follower,
)
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.parser.step_writes import Placed, StepWrite
from sas_lineage.parser.stored_attributes import Stored
from sas_lineage.parser.stub_trace import never_written
from sas_lineage.parser.unnamed_tables import null_output
from sas_lineage.parser.unread_feeds import may_feed
from sas_lineage.parser.user_attributes import (
    Facts,
    Modified,
    modified,
    reshown,
    stated,
    step_facts,
)
from sas_lineage.parser.user_lineage import (
    AMBIGUOUS,
    MAY_ALSO,
    ONE_IMPORT,
    Col,
    Frame,
    Walker,
)
from sas_lineage.secrets import cut, in_force, secret_name
from sas_lineage.translator import one_value
from sas_lineage.translator.column_text import UNKNOWN_CALL
from sas_lineage.translator.macros import written_tables
from sas_lineage.translator.program import REPORT_PROCS, read_program
from sas_lineage.translator.sas_sql_text import SPECIAL_LISTS
from sas_lineage.translator.stand_in import unknown_call
from sas_lineage.translator.statements import split_statements
from sas_lineage.translator.steps import (
    Statement,
    Step,
    Stub,
    TableRef,
    Untranslated,
    library_of,
)
from sas_lineage.translator.sysfunc_text import BESIDE_HOPS

KEPT_FLAGS = (
    "empty-table-read",
    "user-library",
    "append-force",
    "table-options",
)
SQL_WORDS = {"create", "insert", "select", "update", "delete"}


# SAS works out no macro variable between single quotes.
_QUOTED_OR_NOT = re.compile(r"""'[^']*'|"[^"]*"|[^'"]+|['"]""")
# The statements that make a table, or say which one is worked on.
_MAKES = frozenset("data create proc run quit modify change".split())
_SILENT = re.compile(
    r"(?:(?:run|quit|libname|filename|options|title\d*|footnote\d*)\b"
    r"[^;]*)?;?",
    re.I,
)
_SHOWS_ONLY = re.compile(
    rf"proc\s+(?:contents|{'|'.join(set(REPORT_PROCS) - {'export'})})\b",
    re.I,
)


def writes_no_table(statements: Sequence[Statement]) -> bool:
    """Tells whether a step's statements write no table.

    A step whose first statement only shows something is judged by the tables
    its text writes. Any other step writes none when every statement is silent.

    Args:
        statements: The statements of one step, in order.

    Returns:
        True when the step leaves no table behind.
    """
    texts = [
        blank_comments(s.text, statement_start=True).strip()
        for s in statements
    ]
    if _SHOWS_ONLY.match(texts[0]):
        return not written_tables(" ".join(texts))
    return all(_SILENT.fullmatch(t) for t in texts)


_COMMENTS = re.compile(r"/\*.*?\*/|(?<![^;\s])%?\*[^;'\"]*;", re.DOTALL)
# a DATA step or a procedure other than the SQL the step may sit in
_OPENS_STEP = re.compile(r";\s*(data\b(?!\s*=)|proc\s+(?!sql\b))", re.I)


def _own_range(
    lines: str, statements: tuple[Statement, ...]
) -> tuple[int, int]:
    """Finds the lines a step owns within its own source text.

    Text a macro made is not found in the lines, so the step keeps all of them.

    Args:
        lines: The source text the step's statements were read from.
        statements: The statements of the step, in order.

    Returns:
        The start and stop offsets of the step in lines. This is the whole span
        when the step shares its lines with another step or its text is not
        found.
    """
    start = stop = lines.find(statements[0].text)
    if start < 0:
        return 0, len(lines)
    for statement in statements:
        at = lines.find(statement.text, stop)
        if at < 0:
            return 0, len(lines)
        stop = at + len(statement.text)
    around = _COMMENTS.sub(" ", f"{lines[:start]};{lines[stop:]}")
    if _OPENS_STEP.search(around):
        return start, stop
    return 0, len(lines)


@dataclass
class StubRead:
    """A Stub and the block its statements sit in."""

    stub: Stub
    step_name: str
    position: int | None
    span: Span
    # its statements as the macro reader ran them; "" if one holds a password
    filled: str = ""


@dataclass
class UserRead:
    """Result of reading user code: lineage, columns and flags."""

    tables: list[Table] = field(default_factory=list)
    columns: list[Column] = field(default_factory=list)
    edges: list[LineageChain] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)
    drafts: list[StatementDraft] = field(default_factory=list)
    table_edges: list[TableLineage] = field(default_factory=list)
    outputs: list[Table] = field(default_factory=list)
    stubs: list[StubRead] = field(default_factory=list)
    stopped: set[str] = field(default_factory=set)
    """The tables of steps SAS stops."""
    writes: list[Placed] = field(default_factory=list)
    # column id -> what the code states of it, the last step to say winning
    stored: dict[str, Stored] = field(default_factory=dict)
    declared: list[Declared] = field(default_factory=list)
    dropped: set[str] = field(default_factory=set)
    # see `placed_names`
    placed: set[tuple[str, str, str]] = field(default_factory=set)
    # `Program.ran`, and the lines of the Stubs and untranslated steps
    ran: frozenset[tuple[str, int]] = frozenset()
    partly: set[int] = field(default_factory=set)
    # `Program.copied`
    copied: frozenset[tuple[str, frozenset[str]]] = frozenset()
    # `Program.hashed`
    hashed: frozenset[tuple[str, str]] = frozenset()
    # DATA steps followed, and why each of the others was not
    followed: int = 0
    left: Counter[str] = field(default_factory=Counter)


Locate = Callable[[int], tuple[str, int | None]]
# Reads what it can of a Stub; the columns of its table, None if not known.
ReadStub = Callable[[StubRead], list[str] | None]


@contextmanager
def flag_failure(
    flags: list[Flag] | None, ref_id: str, label: str
) -> Iterator[None]:
    """Turns a failure in one step's tracing into a flag on it.

    The run goes on after the failure, so one step that fails does not stop the
    others.

    Args:
        flags: The list to add the flag to, or None to add none.
        ref_id: The id of the step the flag is about.
        label: The name of the step as it reads in the flag.

    Yields:
        Nothing. The tracing of the step runs inside the block.
    """
    try:
        yield
    except Exception as error:
        if flags is not None:
            flags.append(
                Flag(
                    ref_id,
                    FlagReason.HAND_WRITTEN_CODE,
                    f"{label} is not traced, or only in part; reader "
                    f"failed: {type(error).__name__}",
                    "",
                )
            )


def read_user_code(
    text: str,
    file: str,
    original: str,
    library: Library | None,
    resolver: LogResolver,
    job_id: str,
    locate: Locate,
    regions: tuple[int, ...] = (),
    read_stub: ReadStub = lambda _: None,
    stops: Callable[[Stub], str] = lambda _: "",
) -> UserRead:
    """Reads a user's code into lineage, columns and flags.

    text is what the reader owns. original is the file it was cut from, and
    both share offsets.

    Args:
        text: The code the user reader owns, which may be only part of the
            file.
        file: The path of the file the code is read from.
        original: The whole file the text was cut from, with the same offsets.
        library: The default libref for tables the code names without one.
        resolver: Resolves the logs and column lists the reading relies on.
        job_id: The id of the job the code belongs to.
        locate: Names the block that holds a given line.
        regions: Regions of the original file the resolver is asked about.
        read_stub: Reads one Stub into a record, or returns None to leave it
            out.
        stops: Gives the reason a Stub stops SAS, or an empty string.

    Returns:
        The lineage, columns and flags found in the code.
    """
    program = read_program(
        file,
        text,
        library,
        for_lineage=True,
        held=resolver.held(original, regions),
        partial=text != original,
        outside=lambda lib, name: resolver.columns_listed((lib, name)),
    )
    program.steps[:] = _written_steps(program.steps, resolver)
    return _Reading(
        program, original, resolver, job_id, locate, read_stub, stops
    ).run()


def _written_steps(
    steps: list[Step | Stub], resolver: LogResolver
) -> list[Step | Stub]:
    """Drops steps whose output a procedure names _NULL_.

    A Stub that loses some of its siblings is replaced with the rest, so its
    other tables still count.

    Args:
        steps: The steps read from a program, Stubs included.
        resolver: Resolves the columns and tables the nulls are checked
            against.

    Returns:
        The steps without the tables a procedure names _NULL_.
    """

    def written(step: Step | Stub, ref: TableRef) -> bool:
        """Whether the step writes the table, not to a null output.

        Args:
            step: The step whose statements are checked.
            ref: The table the step is taken to write.

        Returns:
            True unless the step's statements write nothing to the table.
        """
        name = ref.written or ref.name
        texts = (s.text for s in step.statements)
        return not null_output(ref.library, name, resolver, texts)

    kept = [s for s in steps if written(s, s.output)]
    for at, step in enumerate(kept):
        if isinstance(step, Stub):
            siblings = tuple(r for r in step.siblings if written(step, r))
            # a step that loses nothing is known by identity
            if siblings != step.siblings:
                kept[at] = replace(step, siblings=siblings)
    return kept


def _altered_away(step: Step) -> list[str]:
    """Lists the columns a step's ALTER TABLE DROP removes.

    Args:
        step: The step whose statements are read.

    Returns:
        The lower-cased names of the columns the step drops.
    """
    return [
        name
        for s in step.statements
        if (found := _ALTER_DROP.match(s.text))
        for name in re.findall(r"\w+", found[1].lower())
    ]


_ALTER_DROP = re.compile(r"(?is)alter\s+table\b.*?\bdrop\b(.*)")


def _holds_password(text: str) -> bool:
    """Tells whether text holds a password the run would blank.

    Args:
        text: The text to check.

    Returns:
        True when blanking the password in text changes it.
    """
    return cut(text, None, in_force().blank_value) != text


def _shown(statements: Sequence[Statement]) -> Sequence[Statement]:
    """Picks the statements to show, without a query's procedure.

    Args:
        statements: The statements of one step.

    Returns:
        The statements to show: a query's without its procedure, otherwise all
        of them.
    """
    if any(s.keyword in SQL_WORDS for s in statements):
        inner = [s for s in statements if s.keyword not in ("proc", "quit")]
        return tuple(inner) or statements
    return statements


def _pasted(step: Step | Stub) -> tuple[Path, int, int] | None:
    """Finds the included file that holds all of a step's code.

    Args:
        step: The step to find the included file of.

    Returns:
        The file path, and the first and last of its lines. This is None when
        the code is not all in one included file.
    """
    shown = _shown(step.statements)
    lines = [line for s in shown for line in (s.line, s.end_line)]
    files = {getattr(line, "path", None) for line in lines}
    if len(files) > 1 or None in files:
        return None
    own = [line.own for line in lines]
    return files.pop(), min(own), max(own)


_IMPORT = re.compile(r"\s*proc\s+import\b", re.IGNORECASE)
_RENAMES = re.compile(r"\brename\s*=", re.IGNORECASE)


def _imports(step: Step | Stub) -> bool:
    """Tells whether a step opens with an import statement.

    Args:
        step: The step to check.

    Returns:
        True when the step's first statement is an import.
    """
    return bool(_IMPORT.match(step.statements[0].text))


def _key(ref: TableRef) -> tuple[str, str]:
    """Keys a table reference by its upper-cased library and name.

    Args:
        ref: The table reference to key.

    Returns:
        The upper-cased library and table name, as a pair.
    """
    return ref.library.upper(), ref.name.upper()


def _outside(
    resolver: LogResolver, inferred: set[str]
) -> Callable[[TableRef], list[str] | None]:
    """Makes the column lookup for tables outside the code.

    The lookup gives None for a table whose columns are only partly known, so
    the reading does not rely on them.

    Args:
        resolver: Resolves the column names listed for each table.
        inferred: The set that gets the label of each table whose columns are
            inferred.

    Returns:
        A lookup giving a table's column names. It gives None when they are
        only partly known or not listed.
    """

    def known(ref: TableRef) -> list[str] | None:
        """Column names of a table if fully known, else None.

        A table whose columns the resolver only inferred is recorded as
        inferred.

        Args:
            ref: The table to look up.

        Returns:
            The column names, or None when they are partly known or there are
            none.
        """
        key = (ref.library.upper(), ref.name.upper())
        if resolver.columns_partly(key):
            return None
        names = resolver.columns_of(key)
        if names and resolver.columns_inferred(key):
            inferred.add(ref.label)
        return names or None

    return known


def _partly(
    resolver: LogResolver,
) -> Callable[[TableRef, list[str]], list[str]]:
    """Makes the lookup for columns a table has only in part.

    A table with no writer in the code uses the columns partly known. One that
    is written uses the columns after that write.

    Args:
        resolver: Resolves the columns each table is known to have.

    Returns:
        A lookup giving a table's columns, given the columns sure to be in it.
    """

    def known(ref: TableRef, sure: list[str]) -> list[str]:
        """Columns a table holds at a read, after its last write.

        A table with no writer keeps what the resolver knows of it. Otherwise
        the columns come from the write, given the columns the step is sure to
        write.

        Args:
            ref: The table being read.
            sure: Column names the step is certain to write.

        Returns:
            The column names the table is known to hold at this read.
        """
        key = _key(ref)
        if ref.writer is None:
            return resolver.columns_partly(key)
        return resolver.columns_after_write(key, sure)

    return known


def _lacked(resolver: LogResolver) -> Callable[[TableRef, str], None]:
    """Makes the note of a column a table is found to lack.

    Args:
        resolver: Keeps the record of columns found missing.

    Returns:
        A function that records one column name a table lacks.
    """

    def note(ref: TableRef, name: str) -> None:
        """Records that a table lacks a column the code reads.

        Args:
            ref: The table that was read.
            name: The column the read asked for and the table did not have.
        """
        resolver.shapes.lacked(_key(ref), name)

    return note


def _made_again(steps: Iterable[Step | Stub]) -> set[int]:
    """Finds steps whose table a later step makes again unread.

    Once a later step makes the table again, nothing the earlier step carried
    is left.

    Args:
        steps: The steps in program order.

    Returns:
        The ids of those steps.
    """
    gone: set[int] = set()
    unread: dict[tuple[str, str], list[int]] = {}
    for step in steps:
        for ref in step.inputs:
            unread.pop((ref.library, ref.name), None)
        table = (step.output.library, step.output.name)
        if isinstance(step, Stub):
            unread.pop(table, None)
        elif step.appends or step.existing:
            unread.setdefault(table, []).append(id(step))
        else:
            gone.update(unread.pop(table, []))
            unread[table] = [id(step)]
    return gone


class _Reading:
    """Walks a user program's steps, collecting what they show.

    Built once for each program. run walks its steps in order and gives the
    result.
    """

    def __init__(
        self,
        program: Program,
        original: str,
        resolver: LogResolver,
        job_id: str,
        locate: Callable[[int], tuple[str, int | None]],
        read_stub: ReadStub,
        stops: Callable[[Stub], str],
    ) -> None:
        """Sets up the reader for one job's translated program.

        It keeps the job's steps, the resolver, and the callbacks that find
        where a statement sits and read stub names. It also starts the walker
        and follower over them.

        Args:
            program: The program read from the job's source.
            original: The job's source text, as written.
            resolver: The resolver that holds what is known of tables and
                columns.
            job_id: The identifier of the job being read.
            locate: Gives the file name and step position for a line.
            read_stub: Reads the names a stub's code gives for its output, if
                any.
            stops: Says why a step stops SAS, or gives None if it does not.
        """
        self.read_stub = read_stub
        self.stops = stops
        self.unmade: set[int] = set()  # the steps SAS stops
        self.program = program
        self.resolver = resolver
        self.job_id = job_id
        self.locate = locate
        self.inferred: set[str] = set()
        self.walker = Walker(
            _outside(resolver, self.inferred),
            _partly(resolver),
            _lacked(resolver),
        )
        starts = [0]
        for line in original.splitlines(keepends=True):
            starts.append(starts[-1] + len(line))
        self.starts = starts
        self.original = original
        # by file, then by (line, keyword): the texts as written there
        self._texts_at: dict[str, dict[tuple[int, str], list[str]]] = {}
        self._links: dict[tuple[str, int], ChainStatement] = {}
        self.done = UserRead(
            ran=program.ran,
            copied=program.copied,
            hashed=program.hashed,
            partly={
                statement.line
                for part in [*program.steps, *program.untranslated]
                if not isinstance(part, Step)
                for statement in part.statements
            },
        )
        self.gone = _made_again(program.steps)
        # id of each traced step -> what it wrote
        self.written_by: dict[int, write_order.Written] = {}
        self.follower = Follower(self.walker, program)

    def run(self) -> UserRead:
        """Reads the job's program and returns what it found.

        Each step is followed in program order so the columns of each table
        reach the steps after it. The steps are then traced backwards to their
        sources.

        Returns:
            What was read of the job: its tables, columns, flags and
            declarations.
        """
        program = self.program
        if program.failure:
            self._flag_job(f"the program could not be read: {program.failure}")
        if program.unclosed:
            self._flag_job(f"{program.unclosed}; the rest was not read")
        frames = {}
        followed: dict[int, Followed] = {}
        # In program order: each step, translated or not, gives the
        # columns of its table to the steps after it.
        for step in program.steps:
            if isinstance(step, Step) and _imports(step):
                self._answer_import(step)
            found = self.follower.answer(step)
            if isinstance(step, Stub) and not found:
                if why := self.stops(step):
                    # no table is made, and an older one stays
                    self._flag_step(step, self._where(step)[1], why)
                    self.unmade.add(id(step))
                    # not `_mint`, which would list the table
                    self.done.stopped.add(
                        self.resolver.mint.table(
                            step.output.library.upper(),
                            (step.output.written or step.output.name).upper(),
                        ).id
                    )
                elif read := self._stub(step):
                    names = self.read_stub(read)
                    given = self._imported(step)
                    if given:
                        self.walker.stubbed[id(step)] = given
                    elif names:
                        self.walker.note_stub(step, names)
                continue
            known_as = found.step if found else step
            with self._flag_failure(known_as):
                frame = (
                    self.walker.read(step)
                    if isinstance(step, Step)
                    else Frame()
                )
                if found:
                    followed[id(step)] = found
                    frame = self.follower.apply(found, frame)
                    self.walker.frames[id(step)] = frame
                    if isinstance(step, Stub):
                        self.walker.note_tested(step)
                        if (names := frame.names()) is not None:
                            self.walker.stubbed[id(step)] = names
                frames[id(step)] = frame
                self._note(known_as, frame)
            self._table_edges(known_as)
        self.done.followed = self.follower.count
        self.done.left = self.follower.left
        self._declare()
        self._constrain()
        for entry in program.untranslated:
            self._not_read(entry)
        model_reads.ask(program, self.unmade, self.walker, writes_no_table)
        for step in reversed(program.steps):
            if id(step) in frames:
                found = followed.get(id(step))
                known_as = found.step if found else step
                with self._flag_failure(known_as):
                    self._step(known_as, frames[id(step)], found)
        # The tables one step makes share its statements.
        write_order.record(
            [
                [w for s in tables if (w := self.written_by.get(id(s)))]
                for _, tables in groupby(
                    program.steps, key=lambda s: id(s.statements)
                )
            ]
        )
        self._dropped(frames)
        for step in filter(_imports, program.steps):
            read = self.walker.names_in(replace(step.output, writer=step))
            renames = isinstance(step, Step) and _RENAMES.search(
                step.statements[0].text
            )
            seen = self.resolver.imports.setdefault(_key(step.output), [])
            seen.append(None if renames else read)
        return self.done

    def _imported(self, step: Step | Stub) -> list[str]:
        """Write the columns a person gave the table of a PROC IMPORT.

        Args:
            step: A step of the program.

        Returns:
            The columns, empty where the step is no import or has no
            answer.
        """
        if not _imports(step):
            return []
        key = _key(step.output)
        return list(self.resolver.shapes.wrote(key, imported=True).names)

    def _answer_import(self, step: Step) -> None:
        """Make a traced PROC IMPORT select the columns a person gave.

        Args:
            step: The step of the import.
        """
        if names := self._imported(step):
            step.tree.set("expressions", [exp.column(n) for n in names])
            step.tree.meta.pop("unlisted", None)

    def _note(self, step: Step | Stub, frame: Frame) -> None:
        """Tells later Stubs what a step's table holds.

        A step that adds rows does not change a shape already declared. An
        answered import keeps the answer's columns.

        Args:
            step: The step that writes the table.
            frame: What the step's code is known to produce.
        """
        if unknown_call(step.output.label):
            return
        target = self._mint(step.output)
        key = (target.libref, target.name)
        # A step that adds rows does not change the shape already known.
        if step.appends or step.existing:
            if key in self.resolver.declared_columns():
                return
        # An answered import stays the answer's write, not the code's.
        if _imports(step) and self._imported(step):
            return
        names = frame.names()
        if names is None:
            forget_columns(self.resolver, key)
        else:
            self.resolver.note_columns(
                key, [n for n in names if not unknown_call(n)]
            )

    def _dropped(self, frames: dict[int, Frame]) -> None:
        """Marks the columns a table loses again by its last step.

        A sort in place with drop= takes away a column that the last step reads
        and does not write. ALTER TABLE DROP takes away a column that an
        earlier version had, which stays listed, as does one of a version that
        was made anew.

        Args:
            frames: The frame each traced step produced, keyed by the id of the
                step.
        """
        steps = [s for s in self.program.steps if id(s) not in self.unmade]
        last: dict[str, Step | Stub] = {}
        replaced: dict[str, list[Frame]] = {}
        for s in steps:
            table = self._mint(s.output).id
            before = frames.get(id(last.get(table)))
            anew = isinstance(s, Stub) or not (s.appends or s.existing)
            if before and anew and not self._reads_itself(s):
                replaced.setdefault(table, []).append(before)
            last[table] = s
        altered = {
            (self._mint(s.output).id, name)
            for s in steps
            for name in _altered_away(s)
        }
        for column in self.done.columns:
            step = last.get(column.table_id)
            if isinstance(step, Stub) or id(step) not in frames:
                continue
            if step.appends or step.existing:
                continue
            name = column.name.lower()
            if (column.table_id, name) in altered or any(
                old.has(name) for old in replaced.get(column.table_id, [])
            ):
                continue
            itself = self._reads_itself(step)
            if itself and frames[id(step)].has(name) is False:
                self.done.dropped.add(column.id)

    def _reads_itself(self, step: Step | Stub) -> bool:
        """Whether a step reads the table it writes.

        Args:
            step: The step to check.

        Returns:
            True when one of the step's inputs is its own output table.
        """
        table = self._mint(step.output).id
        return any(self._mint(ref).id == table for ref in step.inputs)

    def _not_read(self, entry: Untranslated) -> None:
        """Flags hand-written code that no step traces.

        No hand-written code is dropped with nothing said. Code that writes no
        table is left unflagged.

        Args:
            entry: The untranslated code that was not read.
        """
        if writes_no_table(entry.statements):
            return
        first = entry.statements[0]
        _, position = self.locate(first.line)
        macro = "depends on" in entry.reason or "macro var" in entry.reason
        self.done.flags.append(
            Flag(
                self._ref(position),
                FlagReason.MACRO_UNRESOLVED
                if macro
                else FlagReason.HAND_WRITTEN_CODE,
                f"the statement at line {first.line} is not traced "
                f"({entry.reason})",
                "",
            )
        )

    def _flag_failure(self, step: Step | Stub) -> AbstractContextManager[None]:
        """Context that flags a step if the code inside fails.

        Args:
            step: The step being traced, whose failure is flagged.

        Returns:
            A context manager; any failure inside its block is recorded as a
            flag.
        """
        _, position = self.locate(step.first_line)
        return flag_failure(
            self.done.flags, self._ref(position), step.output.label
        )

    def _mint(self, ref: TableRef | tuple[str, str]) -> Table:
        """Resolves a table or file reference to its Table.

        The table is recorded in the job's tables unless its name is an unknown
        call.

        Args:
            ref: A table reference, or a library and name pair for one.

        Returns:
            The Table for the reference, file-backed when the library is a file
            input.
        """
        library, name = (
            (ref.library, ref.written or ref.name)
            if isinstance(ref, TableRef)
            else ref
        )
        if library == FILE_INPUT:
            table = self.resolver.mint.file(name)
        else:
            table = self.resolver.mint.table(library.upper(), name.upper())
        if not unknown_call(f"{library}.{name}"):
            self.done.tables.append(table)
        return table

    def _where(self, located: Step | Stub) -> tuple[str, int | None, Span]:
        """Finds where a located step sits in the source text.

        The span is trimmed of surrounding whitespace.

        Args:
            located: The step or stub whose statements are placed.

        Returns:
            The file name, the step position or None, and the span of its text
            in the original.
        """
        name, position = self.locate(located.first_line)
        statements = _shown(located.statements)
        first_line = min(s.line for s in statements)
        last_line = max(s.end_line for s in statements)
        first = self.starts[min(first_line, len(self.starts)) - 1]
        end = self.starts[min(last_line, len(self.starts) - 1)]
        start, stop = _own_range(self.original[first:end], statements)
        text = self.original[first + start : first + stop]
        return (
            name,
            position,
            Span(
                first + start + len(text) - len(text.lstrip()),
                first + start + len(text.rstrip()),
            ),
        )

    def _ref(self, position: int | None) -> str:
        """Builds the flag reference for a step position.

        Without a position, the reference is for the whole job.

        Args:
            position: The step's position in the job, or None for the whole
                job.

        Returns:
            A reference to the job, or to the step at that position.
        """
        if position is None:
            return job_ref(self.job_id)
        return step_ref(StepRef(self.job_id, position=position))

    def _flag_job(self, context: str) -> None:
        """Flags the whole job for code that could not be read.

        Args:
            context: What stopped the job's code from being read.
        """
        self.done.flags.append(
            Flag(
                job_ref(self.job_id),
                FlagReason.HAND_WRITTEN_CODE,
                context,
                "",
            )
        )

    def _declare(self) -> None:
        """What steps and PROC DATASETS `modify` leave said of each table.

        They run in the order they are written.
        """
        events: list[tuple[int, Step | Stub | Modified]] = [
            (min(s.index for s in step.statements), step)
            for step in self.program.steps
            # A `modify` that renames is also a Stub: read once, below.
            if step.statements and step.statements[0].keyword != "modify"
        ]
        events += [
            (m.statement.index, m)
            for m in modified(self.program.statements, self._worked_out)
        ]
        said: dict[tuple[str, str], tuple[TableRef, Facts]] = {}
        for _, event in sorted(events, key=lambda e: e[0]):
            table = event.output
            key = (table.library.upper(), table.name.upper())
            before = said.get(key, (table, {}))[1]
            _, position = self.locate(event.first_line)
            with flag_failure(
                self.done.flags, self._ref(position), table.label
            ):
                if isinstance(event, Modified):
                    after = stated(before, self._worked_out(event.statement))
                else:
                    after = step_facts(event, before, self._worked_out)
                said[key] = table, after
        for table, facts in said.values():
            if not facts:
                continue
            ident = self.resolver.mint.id_of(
                table.library.upper(),
                (table.written or table.name).upper(),
            )
            for name, stored in facts.items():
                self.done.stored[make_column_id(ident, name)] = stored

    def _constrain(self) -> None:
        """Records the constraints the job's statements declare.

        A statement with a macro reference is filled in first, which costs a
        read of the program, so only those are. Where no statement can
        constrain a table, only the removal of constraints from tables made
        again is kept.
        """
        statements = self.program.statements
        reader = ConstraintReader()
        if not any(may_constrain(s.text) for s in statements):
            # It still takes away what another program declared on a table
            # it makes again.
            for statement in statements:
                if statement.keyword in _MAKES:
                    reader.read(statement.text, self._table_id)
            self.done.declared += reader.declared()
            return
        for statement in statements:
            text = statement.text
            if "&" in text:  # filling in costs a read of the program
                text = self._worked_out(statement)
            reader.read(text, self._table_id)
        self.done.declared += reader.declared()

    def _table_id(self, ref: str) -> str | None:
        """Gives the metadata id of a table named in a statement.

        A reference that still holds a macro variable is not known yet, so it
        gives None.

        Args:
            ref: The table name as written, library-qualified when it has one.

        Returns:
            The id of the table, or None when the name holds a macro variable.
        """
        if "&" in ref:
            return None
        library, _, name = ref.rpartition(".")
        return self.resolver.mint.id_of(
            (library or "work").upper(), name.upper()
        )

    def _worked_out(self, statement: Statement) -> str:
        """Fills in the macro variables of a statement it knows.

        Each variable takes the last %let above the statement, else what the
        log or the file gives. A value that holds a password is not filled in,
        so the text stays as written.

        Args:
            statement: The statement whose macro variables are filled in.

        Returns:
            The statement text with known macro variables filled in, else as
            written.
        """
        above = self.starts[min(statement.line, len(self.starts)) - 1]
        lets = {
            m.group(1).upper(): unquote_macro(m.group(2).strip())
            for m in patterns.MACRO_LET.finditer(self.original[:above])
        }

        def filled(found: re.Match, value: str | None) -> str:
            """Gives the replacement text, keeping secrets and passwords.

            Args:
                found: The regex match whose text is replaced.
                value: The replacement value, or None to keep the match.

            Returns:
                The text to put in place of the match.
            """
            if value is None or secret_name(found.group(1)):
                return found.group()
            return found.group() if _holds_password(value) else value

        text = statement.text
        if _holds_password(text):
            # The program reader has filled it in already.
            text = self._as_written(statement)
        for value_of in (
            lambda name: lets.get(name.upper()),
            self.resolver.get,
        ):
            text = _QUOTED_OR_NOT.sub(
                lambda part: (
                    part.group()
                    if part.group().startswith("'")
                    else patterns.MACRO_VAR_REF.sub(
                        lambda m: filled(m, value_of(m.group(1))),
                        part.group(),
                    )
                ),
                text,
            )
        return text

    def _chain(
        self, col: Col, statements: tuple[Statement, ...]
    ) -> list[ChainStatement]:
        """The Statement chain of a column a step writes.

        A column passed on by a later step carries its writer's statements,
        which are not part of this step's chain.

        Args:
            col: The column, with the statements its value rests on.
            statements: The statements of the step that writes it.

        Returns:
            The statements of `col.chain` that are of this step, in code
            order, with the program's lines or an included file's own. One
            object per SAS statement, shared by every chain it is in.
        """
        own = {(s.file, s.index) for s in statements}
        chain = []
        for s in col.chain:
            at = (s.file, s.index)
            if at not in own:
                continue
            if at not in self._links:
                path = getattr(s.line, "path", None)
                first = getattr(s.line, "own", s.line)
                last = first + s.end_line - s.line
                self._links[at] = ChainStatement(
                    StatementLocation("file", first, last, path),
                    (not path and self._as_written(s)) or s.text,
                )
            chain.append(self._links[at])
        return chain

    def _as_written(self, statement: Statement) -> str:
        """Gives a statement's text as the source has it written.

        Empty when the same keyword and line occur more than once, so it cannot
        be told which text is this one. Also empty when the text holds a
        password.

        Args:
            statement: The statement to find in the original source.

        Returns:
            The statement's own source text, or an empty string when it is
            unclear or holds a password.
        """
        # Split once: a long step asks for each statement of each chain.
        texts = self._texts_at.get(statement.file)
        if texts is None:
            texts = self._texts_at[statement.file] = {}
            for s in split_statements(statement.file, self.original):
                texts.setdefault((s.line, s.keyword), []).append(s.text)
        same = texts.get((statement.line, statement.keyword), [])
        written = same[0] if len(same) == 1 else ""
        return "" if _holds_password(written) else written

    def _table_edges(self, step: Step | Stub) -> None:
        """Adds a table edge from each input to the output.

        Args:
            step: The step whose inputs feed its output table.
        """
        name, _, _ = self._where(step)
        target = self._mint(step.output)
        for ref in step.inputs:
            source = self._mint(ref)
            if source.id != target.id:
                self._table_edge(source, target, name)

    def _table_edge(self, source: Table, target: Table, name: str) -> None:
        """Records one table edge unless an endpoint is unknown.

        Edges touching a table of unknown name are dropped.

        Args:
            source: The table the edge is read from.
            target: The table the edge writes to.
            name: The name of the step the edge comes from.
        """
        if any(unknown_call(f"{t.libref}.{t.name}") for t in (source, target)):
            return
        self.done.table_edges.append(
            TableLineage(
                id=table_lineage_id(source.id, target.id, name),
                source_table_id=source.id,
                target_table_id=target.id,
                job_id=self.job_id,
                step_name=name,
                transform_type="",
                evidence=Evidence.PARSED_SQL,
            )
        )

    def _flag_one_values(
        self, step: Step | Stub, position: int | None
    ) -> None:
        """Flags unknown macro values that are taken as one value.

        Name each macro value of the step that is not known and is taken as one
        value: in a condition it reaches no column.

        Args:
            step: The step whose statements may hold unknown macro values.
            position: The position of the step in the source.
        """
        for why in dict.fromkeys(
            why
            for statement in step.statements
            for _, why in statement.doubted
            if why.startswith(one_value.UNKNOWN)
        ):
            self.done.flags.append(
                Flag(
                    self._ref(position),
                    FlagReason.MACRO_UNRESOLVED,
                    f"{why}; it is taken as one value",
                    "",
                )
            )

    @staticmethod
    def _unsettled(step: Step | Stub) -> str:
        """Returns the BESIDE_HOPS reason the step rests on, if any.

        The one of `BESIDE_HOPS` that the step rests on.

        Args:
            step: The step or stub whose statements are checked.

        Returns:
            The matching reason, or an empty string when none applies.
        """
        for statement in step.statements:
            for _, why in statement.doubted:
                if why in BESIDE_HOPS:
                    return why
        return ""

    def _stub(self, stub: Stub) -> StubRead | None:
        """Traces a stub's plain copies and records it as a flag.

        Args:
            stub: The stub to trace and record.

        Returns:
            The stub read, or None when the stub's output is unknown.
        """
        name, position, span = self._where(stub)
        self._flag_one_values(stub, position)
        if said := self._unsettled(stub):
            self._flag_step(stub, position, said)
        if why := unknown_call(stub.output.label):
            self._flag_step(stub, position, why)
            return None
        for why in filter(None, {unknown_call(r.label) for r in stub.inputs}):
            self._flag_step(stub, position, why)
        stub = replace(
            stub,
            inputs=tuple(r for r in stub.inputs if not unknown_call(r.label)),
        )
        target = self._mint(stub.output)
        self.done.outputs.append(target)
        self.done.drafts.append(
            StatementDraft(
                span,
                [],
                pasted=_pasted(stub),
                writes=(self.job_id, target.id),
            )
        )
        for ref in stub.inputs:
            self._table_edge(self._mint(ref), target, name)
        macro = "macro variable" in stub.reason
        self.done.flags.append(
            Flag(
                self._ref(position),
                FlagReason.MACRO_UNRESOLVED
                if macro
                else FlagReason.HAND_WRITTEN_CODE,
                f"{stub.output.label} could not be translated "
                f"({stub.reason}); only its plain column copies are traced",
                "",
            )
        )
        if macro and stub.inputs:
            self.done.flags.append(
                Flag(
                    self._ref(position),
                    FlagReason.MULTI_SOURCE,
                    "unresolved macro source alongside resolved sources; "
                    "column attribution is partial",
                    "",
                )
            )
        filled = " ".join(s.text for s in stub.statements)
        if _holds_password(filled):
            filled = ""
        read = StubRead(stub, name, position, span, filled)
        self.done.stubs.append(read)
        return read

    def _step(
        self, step: Step | Stub, frame: Frame, found: Followed | None
    ) -> None:
        """Traces one step's column hops, flags and output.

        Args:
            step: The step to trace.
            frame: The walker frame the step runs in.
            found: The earlier step this one follows, or None; its original
                stands in for the step.
        """
        original = found.original if found else step
        name, position, span = self._where(step)
        # Beside RSUBMIT, the name says a DATA step or PROC SQL ran there.
        if name.startswith("rsubmit_") and "." not in name:
            sql = _step_type(step) == StepType.PROC_SQL
            name += ".SQL" if sql else ".data"
        if why := unknown_call(step.output.label):
            self._flag_step(step, position, why)
            return
        target = self._mint(step.output)
        self.done.outputs.append(target)
        cols = (
            self.follower.columns(found)
            if found
            else self.walker.columns(step, frame)
        )
        edges: list[LineageChain] = []
        write = self._write(name, target, step.inputs, span)
        doubts = doubts_of(step.statements, {c.name.lower() for c in cols})
        self._flag_one_values(step, position)
        if doubts.everywhere and not cols:
            why = "; ".join(dict.fromkeys(doubts.everywhere))
            self._flag_step(step, position, why)
        said = self._unsettled(step)
        if said and not cols:
            self._flag_step(step, position, said)
        unread = next(
            filter(None, (unknown_call(r.label) for r in step.inputs)), None
        )
        feeds = may_feed(step, _step_type(step) == StepType.PROC_SQL)
        fed = False
        changed = reshown(step, self._worked_out)
        held = {
            name.lower()
            for read in step.inputs
            for name in self.walker.known(read) or ()
        }
        copies_of = step_copies(step, held)
        filled, declared = set(), set()
        wrote: dict[str, bool] = {}
        own = (step.output.library, step.output.name)
        reads_itself = any((r.library, r.name) == own for r in step.inputs)
        # Rows that find no match keep the old value, which no hop shows.
        matches_rows = step.statements[0].keyword == "data" and any(
            s.keyword in {"merge", "update", "modify"} for s in step.statements
        )
        renames = any(
            re.search(r"\brename\b", s.text, re.IGNORECASE)
            for s in step.statements
        )
        # a followed step lists what it writes, and no more
        if step.statements[0].keyword == "data" and not found:
            filled, declared = never_written([s.text for s in step.statements])
        # a later step that reads the column says that the table has it
        asked = self.walker.demand.get(id(original), set())
        loose = [
            name
            for name in self.follower.only_retained.get(
                (id(step.statements), *own), ()
            )
            if name.lower() not in asked
        ]
        filled |= {name.lower() for name in loose}
        # a MODIFY BY variable counts as made, as in `step_writes.modify_key`
        by_keys = set()
        if any(s.keyword == "modify" for s in step.statements):
            code = "".join(f"{s.text.rstrip(';')};\n" for s in step.statements)
            by_keys = {name.lower() for name in modify_keys(code)}
        for col in cols:
            if col.name.lower() in filled or (
                col.name.lower() in declared and not col.origins
            ):
                continue
            if why := unknown_call(col.name):
                write.more = why
                write.reason = GapReason.STEP_NOT_READ
                self._flag_step(step, position, why)
                continue
            if col.name.lower() in SPECIAL_LISTS:  # no column's name
                continue
            out = new_column(target.id, col.name)
            family = step.tree.meta.get("family")
            if family and col.name.lower() == family[0]:
                out.family = family[1]
            shown = changed(col.name.lower())
            saw(out, Source.COPY, format=shown.format, label=shown.label)
            self.done.columns.append(out)
            itself = (
                step.output.library,
                step.output.name,
                col.name.lower(),
            )
            wrote[out.id] = itself in col.origins or (
                not found
                and reads_itself
                and bool(
                    col.doubt
                    or unread
                    or frame.doubt
                    or matches_rows
                    and not write_order.is_replaced(
                        col.name, col.formula, col.origins, renames, col.reads
                    )
                )
            )
            if col.doubt:
                write.lose(out.id, col.doubt.removeprefix(AMBIGUOUS))
            elif not col.origins or col.name.lower() in by_keys:
                write.made.add(out.id)
            else:  # with no hop below, it only reads its own table
                write.kept.add(out.id)
            chain = self._chain(col, step.statements)
            # A table of no known name may come first and give its own.
            copies = {} if unread else copies_of(col.name)
            for library, table, column in sorted(col.origins):
                if unknown_call(f"{library}.{table}") or (
                    column in SPECIAL_LISTS
                ):
                    continue  # no name to draw a hop from
                if why := unknown_call(column):
                    write.broken[out.id] = why
                    self.done.flags.append(self._doubt(out, why))
                    continue
                if (library, table) == (
                    step.output.library,
                    step.output.name,
                ):
                    if column != col.name.lower():
                        self.done.flags.append(
                            self._doubt(
                                out,
                                "the step reads the table it writes, so the "
                                "column feeds from its earlier state",
                            )
                        )
                    elif write_order.is_same_value(col.formula, column):
                        continue
                if library == UNKNOWN_FILE:
                    why = f"the source file is not known: the infile {table}"
                    write.broken[out.id] = why
                    self.done.flags.append(self._doubt(out, why))
                    continue
                source = (
                    self.resolver.mint.file(table)
                    if library == FILE_INPUT
                    else self.resolver.mint.table(
                        library.upper(), self._written(step, library, table)
                    )
                )
                self.done.tables.append(source)
                how, place = copies.get(
                    (library.lower(), table.lower(), column.lower()),
                    (None, 0),
                )
                if how and id(original) in self.gone:
                    how = Taking.GONE
                src = new_column(
                    source.id, self.walker.written.get(column, column)
                )
                self.done.columns.append(src)
                edges.append(
                    LineageChain(
                        id=make_hop_id(self.job_id, out.id, src.id),
                        mart_column_id=out.id,
                        source_column_id=src.id,
                        chain_order=1,
                        job_id=self.job_id,
                        step_name=name,
                        step_type=step_type_at(name, _step_type(step)),
                        transformation_logic=col.logic or col.name,
                        statement_chain=chain,
                        plain_copy=col.logic != col.formula
                        and write_order.is_copy_of(col.formula, column),
                        evidence=Evidence.PARSED_SQL,
                        how=how,
                        place=place,
                        choosing=(library, table, column) in col.choosing
                        or bool(out.family)
                        and column.lower() in out.family["naming"],
                    )
                )
            if unread and feeds(col.name):
                fed = True
                write.lost.pop(out.id, None)  # the function says more
                write.broken[out.id] = unread
                self.done.flags.append(self._doubt(out, unread))
            # some of a column's sources may be known, and not all
            partly = col.origins and (
                found or MAY_ALSO in col.doubt or ONE_IMPORT in col.doubt
            )
            if UNKNOWN_CALL in col.doubt or (col.doubt and partly):
                write.broken[out.id] = col.doubt.removeprefix(AMBIGUOUS)
            mine = doubts.columns.get(col.name.lower(), [])
            if unsure := "; ".join(dict.fromkeys(doubts.everywhere + mine)):
                write.broken[out.id] = unsure
                self.done.flags.append(self._doubt(out, unsure))
            if said:
                before = write.broken.get(out.id)
                write.broken[out.id] = "; ".join(filter(None, (before, said)))
                self.done.flags.append(self._doubt(out, said))
            if why := "; ".join(filter(None, (col.doubt, col.by_row))):
                self.done.flags.append(self._doubt(out, why))
        if found and found.rows:  # no step is said to write them
            table = self._mint(found.rows)
            held = self._write(name, table, (), span)
            held.unlisted = ""
            rows = {c.id for c in self.done.columns if c.table_id == table.id}
            held.made |= rows
        if unread:
            if (frame.opens or not cols) and feeds(None):
                fed, write.more = True, write.more or unread
            if not fed:  # it chooses rows, and nothing else says it
                self._flag_step(step, position, unread)
        self.done.placed |= placed_names(
            target.id,
            [
                (self._mint(read).id, self.walker.known(read))
                for read in step.inputs
            ],
            {column for col in cols for _, _, column in col.origins},
        )
        self.done.placed |= {
            (target.id, self._mint(read).id, column.upper())
            for col in cols
            if ONE_IMPORT in col.doubt  # its own Gap says it better
            for _, _, column in col.origins
            for read in step.inputs
        }
        names = frame.names()
        for item in frame.opens:
            if item.names() is None and item.tables():
                self.done.flags.append(
                    Flag(
                        self._ref(position),
                        FlagReason.HAND_WRITTEN_CODE,
                        f"{step.output.label} copies every column of "
                        f"{', '.join(dict.fromkeys(item.tables()))}, whose "
                        "columns are not known; only the columns this or a "
                        "later step names are traced",
                        "",
                    )
                )
        if frame.doubt:
            self._flag_step(step, position, frame.doubt)
        if names is None or frame.doubt:
            write.more = (
                frame.doubt
                or write.more
                or frame.unlisted
                or "it copies every column of its input, and they are not "
                "listed"
            )
        for ref in step.inputs:
            if ref.label in self.inferred:
                write.more = write.more or (
                    f"the columns of {ref.label} are known only from INSERT "
                    "column lists"
                )
                self._flag_step(
                    step,
                    position,
                    f"the columns of {ref.label} are known only from "
                    "INSERT column lists, so it may have more",
                )
        write.unlisted = write.more or frame.unlisted
        if loose:
            why = (
                f"{', '.join(loose)}: only RETAIN writes the name, so it is "
                "a column of the table only if an input has it"
            )
            # `more` is what the Gap says wherever it is set
            if write.more:
                write.more = write.unlisted = f"{write.more}; {why}"
            else:
                write.unlisted = "; ".join(filter(None, (write.unlisted, why)))
        for flag in step.flags:
            if flag.code in KEPT_FLAGS:
                self._flag_step(step, position, flag.message)
        self.done.edges.extend(edges)
        self.written_by[id(original)] = write_order.Written(
            target.id, step.appends or bool(step.existing), wrote, edges
        )
        write.traced = {e.mart_column_id for e in edges}
        write.kept -= write.traced
        write.lost = {
            c: v for c, v in write.lost.items() if c not in write.traced
        }
        aliases, rebound = _aliases(step, self._mint)
        for alias in rebound:
            self.done.flags.append(
                Flag(
                    self._ref(position),
                    FlagReason.QUERY_ALIAS_REBOUND,
                    f"Query alias {alias} names two tables in one "
                    "statement; its columns are ambiguous",
                    "",
                )
            )
        self.done.drafts.append(
            StatementDraft(
                span,
                edges,
                aliases,
                _pasted(step),
                (self.job_id, target.id),
                [
                    self._mint(r).id
                    for r in step.inputs
                    if not unknown_call(r.label)
                ],
            )
        )

    def _write(
        self,
        name: str,
        target: Table,
        inputs: Iterable[TableRef],
        span: Span,
    ) -> StepWrite:
        """Files a step's write record for the gap finder.

        The record `gap_finder` reads, filed with the rest.

        Args:
            name: The name of the step that writes the table.
            target: The table the step writes.
            inputs: The references the step reads.
            span: The span of the step in the source.

        Returns:
            The StepWrite that was filed.
        """
        write = StepWrite(
            self.job_id,
            name,
            target.id,
            [
                t.id
                for r in inputs
                if (t := self._mint(r)).id != target.id
                and not unknown_call(r.label)
            ],
        )
        self.done.writes.append((write, span))
        return write

    def _written(self, step: Step, library: str, table: str) -> str:
        """Gives the name a step's input was written under.

        Args:
            step: The step whose inputs are searched.
            library: The library of the input table.
            table: The name of the input table.

        Returns:
            The written name of the matching input, else the table name given.
        """
        for ref in step.inputs:
            if (ref.library, ref.name) == (library, table):
                return ref.written or ref.name
        return table

    def _flag_step(
        self, step: Step | Stub, position: int | None, context: str
    ) -> None:
        """Adds a hand-written-code flag for a step.

        Args:
            step: The step the flag is about.
            position: The position of the step in the source.
            context: The reason the step needs a flag.
        """
        self.done.flags.append(
            Flag(
                self._ref(position),
                FlagReason.HAND_WRITTEN_CODE,
                f"{step.output.label}: {context}",
                "",
            )
        )

    @staticmethod
    def _doubt(column: Column, doubt: str) -> Flag:
        """Builds the flag for a doubt on one column.

        Args:
            column: The column the doubt is about.
            doubt: The doubt text; a leading AMBIGUOUS marker makes it
                multi-source.

        Returns:
            The flag for the column, multi-source when the doubt is marked
            ambiguous.
        """
        multi = doubt.startswith(AMBIGUOUS)
        return Flag(
            column_ref(column.id),
            FlagReason.MULTI_SOURCE if multi else FlagReason.HAND_WRITTEN_CODE,
            doubt.removeprefix(AMBIGUOUS),
            "",
        )


def _step_type(step: Step) -> StepType:
    """Classifies a step by the word it opens with.

    DATA steps, SQL statements, and the sort and format procedures each have
    their own type. Anything else is OTHER.

    Args:
        step: The step to classify.

    Returns:
        The type of the step.
    """
    first = step.statements[0].text.split(None, 2)
    word = first[0].lower().rstrip(";") if first else ""
    if word == "data":
        return StepType.DATA
    if word in SQL_WORDS:
        return StepType.PROC_SQL
    if word == "proc" and len(first) > 1:
        return {
            "sql": StepType.PROC_SQL,
            "sort": StepType.PROC_SORT,
            "format": StepType.PROC_FORMAT,
        }.get(first[1].lower().rstrip(";"), StepType.OTHER)
    return StepType.OTHER


def _aliases(
    step: Step, mint: Callable[[TableRef], Table]
) -> tuple[dict[str, str], list[str]]:
    """Maps each query alias in a statement to the table it names.

    Aliases are read outermost first. An alias that names two tables keeps the
    first, and is listed in the rebound result.

    Args:
        step: The step whose statements give the aliases.
        mint: Makes the table object that carries a reference's id.

    Returns:
        The table id each alias names, and the aliases that name two tables.
    """
    found: dict[str, str] = {}
    rebound: list[str] = []
    seen: dict[str, list] = {}
    tables = sorted(
        (t for t in step.tree.find_all(exp.Table) if t.name and t.alias),
        key=lambda t: sum(1 for _ in _selects_above(t)),
    )
    for table in tables:
        ref = next(
            (
                r
                for r in step.inputs
                if not unknown_call(r.label)
                and (r.library, r.name)
                == (library_of(table.db), table.name.lower())
            ),
            None,
        )
        if ref is None:
            continue
        table_id = mint(ref).id
        held = found.setdefault(table.alias, table_id)
        if (
            held != table_id
            and table.alias not in rebound
            and _nested(table, seen.get(table.alias, ()))
        ):
            rebound.append(table.alias)
        seen.setdefault(table.alias, []).append(table)
    return found, rebound


def _selects_above(node: exp.Expression) -> Iterator[exp.Select]:
    """Yields each SELECT that encloses a node, nearest first.

    Args:
        node: The node whose enclosing selects are wanted.

    Yields:
        Each enclosing SELECT, nearest first.
    """
    parent = node.parent
    while parent is not None:
        if isinstance(parent, exp.Select):
            yield parent
        parent = parent.parent


def _nested(table: exp.Table, others: Iterable[exp.Table]) -> bool:
    """Whether a table shares a SELECT scope with any of others.

    It is true when the table sits in the same SELECT as one of the others, or
    in a query nested in it or around it. Sibling branches of a UNION are
    separate scopes.

    Args:
        table: The table reference to place in its SELECT scope.
        others: The table references to compare it with.

    Returns:
        True when the table shares a scope with one of the others, else False.
    """
    mine = list(_selects_above(table))
    for other in others:
        theirs = list(_selects_above(other))
        if mine and theirs and (mine[0] in theirs or theirs[0] in mine):
            return True
    return False
