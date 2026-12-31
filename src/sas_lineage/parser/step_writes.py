"""What a DI-generated step writes, checked against the hops it gave.

The extractors return the hops they are sure of. This reads the same block
again and says what they left: the columns the step writes with no hop, the
ones it makes from nothing, and whether it may write more than it names. It
sees a table from the step's tokens alone, so a step no extractor reads
still counts. `gap_finder` turns what is left into Gaps.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from functools import partial
from typing import Any, NamedTuple

from sas_lineage.flag_refs import StepRef, parse_ref
from sas_lineage.macro_words import is_sas_own
from sas_lineage.models import (
    Column,
    FlagReason,
    GapReason,
    Span,
    StatementLocation,
    Table,
)
from sas_lineage.parser import patterns, sql_passthrough
from sas_lineage.parser.blocks import (
    Block,
    _mask_strings,
    _split_into_blocks,
)
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.extractors import sql_options
from sas_lineage.parser.extractors._factory import new_column
from sas_lineage.parser.extractors.data_step import (
    ADDS_ROWS,
    _ds_tokens,
    _Origin,
    _outputs,
    _parse_sources,
    ds_options,
    hash_lookups,
    hash_outputs,
    modify_adds_rows,
    modify_keys,
    modify_master,
    modify_renames,
    never_read,
)
from sas_lineage.parser.extractors.data_step_body import StepBody, _flat
from sas_lineage.parser.extractors.data_step_statements import Kind, split
from sas_lineage.parser.extractors.file_reader import (
    AUTOMATIC,
    _fields,
    variables,
)
from sas_lineage.parser.extractors.proc_sql import (
    _DB_WORDS,
    _SEQUENCE,
    ProcSqlExtractor,
    _bare_refs,
    _item_parts,
    _split_select_from,
    _table_named,
)
from sas_lineage.parser.extractors.rsubmit import _extract_inner
from sas_lineage.parser.extractors.skg import keyed_pass
from sas_lineage.parser.extractors.var_lists import (
    expand_ranges,
    has_prefix,
)
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.report_tables import read_reports
from sas_lineage.parser.sql_tokeniser import (
    blank_comments,
    scan_tokens,
    split_set_operations,
    split_top_level,
)
from sas_lineage.parser.sql_writes import (
    Assignment,
    Write,
    parse_write,
)
from sas_lineage.parser.stub_trace import (
    data_options,
    dataset_lists,
    list_words,
    writes_column,
)
from sas_lineage.parser.unnamed_tables import null_output
from sas_lineage.translator.macros import Expander
from sas_lineage.translator.refused import Refused
from sas_lineage.translator.stand_in import mask, spelled, unknown_call
from sas_lineage.translator.statements import split_statements
from sas_lineage.translator.tables import read_first, scan

# Whether we were given a macro of this name (lower case).
Supplied = Callable[[str], bool]
_STRING = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"")
_STOP = re.compile(r"(?:^|;)\s*stop\s*;", re.I)
_KEEP = re.compile(r"(?:^|;)\s*keep\s+(?![^;]*\b_all_\b)([^;]+);", re.I)
_DROP = re.compile(r"(?:^|;)\s*drop\s+([^;]+);", re.I)
_FROM_FILE = re.compile(r"\binfile\s+(?!datalines|cards|lines)", re.I)
# A table read by other means than SET: a hash object, or the OPEN function.
_READ_BY_CODE = re.compile(
    r"\b(?:declare|dcl)\s+hash\b|\bopen\s*\(", re.IGNORECASE
)

_LOOP_WORDS = {"to", "by", "while", "until", "d", "dt", "t"}
# `out=lib.name(` and its like, where a procedure names a data set it writes;
# CREATE TABLE is left to the reader of the query
_WRITTEN_WITH_OPTIONS = re.compile(
    r"\b\w*out\w*\s*=\s*(?:(\w+)\.)?(\w+)\s*(?=\()", re.I
)
# OUT= is BASE= to APPEND, whose options leave the variables of that table
_APPENDS = re.compile(r"\s*(?:proc\s+)?append\b", re.I)
_ROWS = re.compile(
    r"\s*(?:create\s+(?:table|view)\s+[\w&.]+\s+as|insert\s+into\s+[\w&.]+)"
    r"\s*(?:\((?P<names>[\w\s,]*)\))?[\s(]*"
    r"select\s+(?:distinct\s+)?(?P<query>.*)",
    re.I | re.S,
)
_VALUES = re.compile(r"\s*insert\s+into\s+[\w&.]+", re.I)
_UPDATE = re.compile(
    r"\s*update\s+[\w&.]+(?:\s+(?:as\s+)?\w+)?\s+set\s+(?P<items>.*?)"
    r"(?:\bwhere\b.*)?;?\s*$",
    re.I | re.S,
)
# A PROC COPY statement, or the COPY statement of PROC DATASETS.
_COPY = re.compile(
    r"(?:\bproc\s+copy\b|\bproc\s+datasets\b.*?;\s*copy\b)[^;]*;",
    re.IGNORECASE | re.DOTALL,
)
_COPY_LIBRARY = re.compile(
    r"\b(in|out)\s*=\s*(\w+|'[^']*'|\"[^\"]*\")", re.IGNORECASE
)
# LIBRARY= of PROC DATASETS, by any of its names, up to the value.
LIBRARY_OPTION = r"\b(?:lib(?:rary)?|dd(?:name)?)\s*=\s*"
_PROCEDURE_LIBRARY = re.compile(LIBRARY_OPTION + r"(\w+)", re.I)
_DATASETS = re.compile(r"\bproc\s+datasets\b[^;]*;", re.I)
# A RUN statement does not end PROC DATASETS; these do.
_DATASETS_END = re.compile(
    r"(?:(?<=;)|\A)\s*(?:quit\s*;|(?:data|proc)\s+\w)", re.I
)
_APPEND_STATEMENT = re.compile(
    r"(?:(?<=;)|(?<=%then)|(?<=%else)|\A)\s*append\b[^;]*;", re.I
)
# The libref, then a name literal or a plain name.
_APPEND_SIDE = re.compile(
    r"\b(base|out|data|new)\s*=\s*(?:(\w+)\.)?"
    r"(?:(['\"])(.*?)\3n\b|(\w+)(?![\w.&]))",
    re.I,
)
_DATASETS_LIBRARY = re.compile(LIBRARY_OPTION + r"([\w&.]+)", re.I)


def datasets_appends(
    text: str, masked: str, head: re.Match
) -> Iterator[tuple[re.Match, dict[str, tuple[str, str]]]]:
    """The APPEND statements of one PROC DATASETS.

    Args:
        text: The code, with comments blanked.
        masked: `text` with its strings masked.
        head: The PROC DATASETS statement in `masked`.

    Yields:
        Each statement, and `(library, name)` of its `base` and `data`
        side. A side whose library or name is not settled is left out.
    """
    own = _DATASETS_LIBRARY.search(text, head.start(), head.end())
    end = _DATASETS_END.search(masked, head.end())
    stop = end.start() if end else len(masked)
    for statement in _APPEND_STATEMENT.finditer(masked, head.end(), stop):
        options = _outside_parentheses(
            text[slice(*statement.span())], statement[0]
        )
        sides = {}
        for found in _APPEND_SIDE.finditer(options):
            option, library, quote, literal, plain = found.groups()
            if quote == '"' and re.search(r"&+[A-Za-z_]", literal):
                continue
            side = "data" if option.lower() in ("data", "new") else "base"
            library = library or (own[1] if own else "WORK")
            if "&" not in library:
                sides[side] = library, literal or plain
        yield statement, sides


_CATALOGS_ONLY = re.compile(
    r"\b(?:memtype|mt)\s*=\s*(?:\(\s*(?:cat|catalog)\s*\)|(?:cat|catalog)\b)",
    re.I,
)
_COPY_LIST = re.compile(r"\b(select|exclude)\b([^;/]*)", re.IGNORECASE)
_CALCULATED = re.compile(r"\bcalculated\s+(\w+)", re.I)
# A value read by a function: nothing says which column is behind it.
_READS_OUT_OF_SIGHT = re.compile(
    r"\b(symget[nc]?|getvar[nc]|attr[nc]|fetch(?:obs)?|resolve|dosubl)"
    r"\s*\(\s*(?:'([^']*)')?",
    re.I,
)
_OPENED = re.compile(r"\bopen\s*\(\s*['\"]([A-Za-z_]\w*(?:\.\w+)?)", re.I)
# each `drop` list, as a statement or an option
_DROPS = re.compile(r"\bdrop\b\s*=?([^;()=]*)", re.I)
_PERCENT = re.compile(r"%([A-Za-z_]\w*)")
_STEP_END = re.compile(
    r"\b(?:datalines|cards)4?\s*;|;\s*lines4?\s*;|\brun\s*;", re.I
)
_SQL_END = re.compile(r"\bquit\s*;", re.I)
_AS = re.compile(r"\bas\s+(\w+)\s*$", re.I)
_NOT_LISTED = "it copies every column of its input, and they are not listed"
_NOT_PROVEN = "not every column it writes is listed"
_NO_SOURCE = "the step writes it, and no input column was found behind it"
# Why a table may lack columns, where nothing else about it is in doubt
MAY_LACK_COLUMNS = (_NOT_PROVEN, _NOT_LISTED)


@dataclass
class StepWrite:
    """One table a step writes, and its `lost` columns with their reasons.

    `lost` maps each column known to have no hop to why and the tables it may
    come from. `more` says why the step may write columns it does not name.
    `made` columns read nothing. With `makes_all`, every column does.
    """

    job_id: str
    step_name: str
    table_id: str
    sources: list[str] = field(default_factory=list)
    traced: set[str] = field(default_factory=set)
    made: set[str] = field(default_factory=set)
    kept: set[str] = field(default_factory=set)
    lost: dict[str, tuple[GapReason, str, list[str]]] = field(
        default_factory=dict
    )
    more: str = ""
    # Why the table may have columns that are not listed, and so gets a
    # Gap of its own. A reading empties it only where it shows that every
    # column is listed, so a form no reader thought of never looks complete.
    unlisted: str = _NOT_PROVEN
    # columns with a Gap even though they have a hop: what they hold may
    # come from elsewhere too
    broken: dict[str, str] = field(default_factory=dict)
    reason: GapReason = GapReason.NO_SOURCE_FOUND
    makes_all: bool = False
    macro: str | None = None
    location: StatementLocation | None = None
    wrapped: bool = False
    stub: bool = False

    def modify_key(
        self, column: str, adds_rows: bool, sources: list[str] | None = None
    ) -> None:
        """A MODIFY master's BY variable, kept unless rows are added.

        Without OUTPUT the column keeps the value it holds, so it counts as
        made. An OUTPUT that adds rows loses it instead.

        Args:
            column: the id of the BY column.
            adds_rows: whether the step's OUTPUT adds rows.
            sources: the tables the column reads from, if known.
        """
        if adds_rows:
            self.lose(column, ADDS_ROWS, sources)
        else:
            self.made.add(column)

    def lose(
        self,
        column: str,
        why: str,
        sources: list[str] | None = None,
        reason: GapReason | None = None,
    ) -> None:
        """Records a column as lost, with the reason and sources.

        A missing reason falls back to the writer's own reason, and missing
        sources to the writer's own tables.

        Args:
            column: the id of the column that is lost.
            why: why the column cannot be traced.
            sources: the tables it reads from; the writer's own when None.
            reason: the gap reason; the writer's own when None.
        """
        self.lost[column] = (
            reason or self.reason,
            why,
            self.sources if sources is None else sources,
        )


Placed = tuple[StepWrite, Span]


@dataclass
class Hidden:
    """What a step writing `table_id` reads that its text does not show.

    It is a macro call or `%include`, or else (`why`, with no `name`) a value
    read by a function or a name no input could be given. `columns` are the
    ones it feeds, or None when it may change any column of the table.
    `written` is the call as written, or the path an `%include` names.
    """

    job_id: str
    step_name: str
    table_id: str
    name: str
    columns: set[str] | None
    sources: list[str]
    written: str = ""
    location: StatementLocation | None = None
    why: str = ""
    # the name `why` says could not be placed in an input
    unplaced: str = ""
    # no hop can say what was read: a function took it at run time
    out_of_sight: bool = False
    # where the call stands: in the step, then in the program's code
    at: int = 0
    # the block of the program that holds the step
    block: Block | None = None
    # what the Gap of an `%include` says beyond that it was not read
    said: str = ""


class _Unshown(NamedTuple):
    """What a step writes that its readers do not show, as `Hidden` fields.

    These are the fields of a `Hidden`, with names for columns and `at` from
    the step's start.
    """

    table: str
    call: str
    columns: set[str] | None
    sources: list[str]
    written: str = ""
    why: str = ""
    at: int = 0
    unplaced: str = ""
    out_of_sight: bool = False


@dataclass
class Unseen:
    """What `hidden_code` finds in one block.

    `made` are the columns its steps make from nothing, by table.
    """

    hidden: list[tuple[Hidden, Span]] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    columns: list[Column] = field(default_factory=list)
    made: dict[str, set[str]] = field(default_factory=dict)


def hidden_code(
    block: str, resolver: LogResolver, step: StepRef, step_name: str
) -> Unseen:
    """What the block's steps read that no reader sees.

    Reads whose table name is unknown are left out.

    Args:
        block: one block of SAS code.
        resolver: resolves macro references in the code.
        step: the step the block belongs to.
        step_name: the name of that step within the job.

    Returns:
        the reads found, with the tables and columns they name, and the names
        made.
    """
    reading = _Reading(ExtractResult(), resolver, step)
    found = list(reading.hidden(mask(block), step_name))
    lost = reading.unknown_names()
    found = [(h, span) for h, span in found if h.table_id not in lost]
    for h, _ in found:
        h.sources = [t for t in h.sources if t not in lost]
        h.columns = None if h.columns is None else h.columns - lost.keys()
        h.why, h.written = spelled(h.why), spelled(h.written)
    used = {t for h, _ in found for t in (h.table_id, *h.sources)}
    named = {c for h, _ in found if h.why for c in h.columns or ()}
    return Unseen(
        found,
        [t for t in reading.tables if t.id in used],
        [c for c in reading.columns if c.id in named],
        reading.made,
    )


def di_writes(
    block: str,
    found: ExtractResult,
    resolver: LogResolver,
    step: StepRef,
    step_name: str,
    earlier: Iterable[Table] = (),
    later: str = "",
) -> tuple[list[Placed], list[Table], list[Column]]:
    """The writes of one DI block, placed in its code.

    The tables and columns named by the writes are returned with them.

    Args:
        block: one block of SAS code.
        found: everything the extractors found in the program.
        resolver: resolves macro references in the code.
        step: the step the block belongs to.
        step_name: the name of that step within the job.
        earlier: the tables the job wrote before this block.
        later: the code after this block.

    Returns:
        each write with its span in the block, and the tables and columns they
        name.
    """
    reading = _Reading(found, resolver, step)
    reading.earlier = tuple(earlier)
    reading.later = later
    masked = mask(block, resolver.supplied)
    placed = list(reading.block(masked, step_name))
    if masked != block:
        placed = reading.named_writes(placed, masked)
    used = {t for w, _ in placed for t in (w.table_id, *w.sources)}
    named = {c for w, _ in placed for c in (*w.lost, *w.made)}
    return (
        placed,
        [t for t in reading.tables if t.id in used],
        [c for c in reading.columns if c.id in named],
    )


def _outside_parentheses(text: str, masked: str) -> str:
    """Blank out data set options, preserving length.

    Args:
        text: The statement.
        masked: The statement with its string contents blanked.

    Returns:
        `text` with everything in parentheses blanked.
    """
    depth, kept = 0, []
    for char, code in zip(text, masked):
        depth += (code == "(") - (code == ")")
        kept.append(" " if depth else char)
    return "".join(kept)


class _Reading:
    """Tracks the writes and columns of one block of SAS code."""

    def __init__(
        self, found: ExtractResult, resolver: LogResolver, step: StepRef
    ) -> None:
        """Starts a step writer from what the extractor found.

        Args:
            found: the extraction result for the job's code.
            resolver: resolves macro variables and reads the run log.
            step: the step whose writes are tracked, with its job id.
        """
        self.found = found
        self.resolver = resolver
        self.step = step
        self.doubted, self.unsure = found.doubted, found.unsure
        self.traced = {e.mart_column_id for e in found.lineage}
        self.made: dict[str, set[str]] = {}
        self.columns: list[Column] = []
        self.tables: list[Table] = []
        # the columns of each table a query or a list has made, in order
        self.order: dict[str, list[str]] = {}
        # the program's code after this block
        self.later = ""
        self.earlier: tuple[Table, ...] = ()
        # What the loader's own map view makes, among the tables last read.
        self.computed: set[str] = set()
        self.words: frozenset[str] = frozenset()
        # Whether those were all scratch of DI's hand-written SCD2 loader:
        # its hops are drawn from its input to its target, past them.
        self.staged = False
        self.unresolved = {
            parse_ref(f.ref_id).id: f
            for f in found.flags
            if f.ref_id.startswith("column:")
            and f.reason
            in (FlagReason.DYNAMIC_COLUMN_NAME, FlagReason.MACRO_UNRESOLVED)
            and "&" in _STRING.sub(" ", f.snippet)
        }

    def block(self, block: str, name: str, at: int = 0) -> Iterator[Placed]:
        """Yields each write a code block makes, with its span.

        Recurses into rsubmit blocks and skips macro and globals blocks. A DATA
        step, PROC SQL or other PROC is read in its own way.

        Args:
            block: the text of the code block.
            name: the dotted name of the block, which tells its kind.
            at: the offset of the block in the whole program.

        Yields:
            each write, with the span of code it sits in.
        """
        kind = name.rpartition(".")[2]
        if kind.startswith(("globals_", "macro_")):
            return
        if kind.startswith("rsubmit_"):
            inner, start = _extract_inner(block)
            for b in _split_into_blocks(inner):
                yield from self.block(
                    b.text, f"{name}.{b.name}", at + start + b.start
                )
            return
        if patterns.DATA_STMT.search(block):
            writes = self._data(block, name)
        elif patterns.PROC_SQL.match(block.lstrip()):
            yield from self._sql(block, name, at)
            return
        else:
            writes = [
                *self._proc(block, name),
                *self._datasets_appends(block, name),
            ]
        start = at + len(block) - len(block.lstrip())
        span = Span(start, at + len(block.rstrip()))
        for write in writes:
            yield self._settled(write), span

    # -- names that a macro function makes

    def unknown_names(self) -> dict[str, str]:
        """Maps each table and column with an unknown name to why.

        Returns:
            the id of each table or column whose name a function makes, with
            the reason it is not known.
        """
        return {
            item.id: why
            for item in (*self.tables, *self.columns)
            if (why := unknown_call(item.name))
        }

    def named_writes(self, placed: list[Placed], block: str) -> list[Placed]:
        """Drops unknown-named writes and flags those that had one.

        A write with an unknown name may have written more, so it is marked as
        a step that was not read.

        Args:
            placed: the writes with their spans.
            block: the code the writes came from.

        Returns:
            the writes that name no unknown table, with their spans.
        """
        lost = self.unknown_names()
        dropped = next(
            filter(None, map(unknown_call, _DROPS.findall(block))), ""
        )
        for write, span in placed:
            named = {*write.lost, *write.made, *write.kept, *write.broken}
            written = unknown_call(block[span.start : span.end])
            unread = [lost[c] for c in named if c in lost]
            if why := written or next(iter(unread), ""):
                write.more = write.unlisted = why
                write.reason = GapReason.STEP_NOT_READ
            write.sources = [t for t in write.sources if t not in lost]
            write.lost = {
                c: (reason, spelled(why), [t for t in tables if t not in lost])
                for c, (reason, why, tables) in write.lost.items()
                if c not in lost
            }
            write.made -= lost.keys()
            write.kept -= lost.keys()
            write.traced -= lost.keys()
            write.broken = {
                c: spelled(why)
                for c, why in write.broken.items()
                if c not in lost
            }
            if dropped:
                why = f"a column may be left out: {dropped}"
                write.broken.update({c: why for c in write.traced})
            write.more = spelled(write.more)
        return [(w, span) for w, span in placed if w.table_id not in lost]

    # -- code inside a step that is not in its text

    def hidden(
        self, block: str, name: str, at: int = 0
    ) -> Iterator[tuple[Hidden, Span]]:
        """Yields the writes that are hidden, with their spans.

        Skips macro and globals blocks and DATA _NULL_ steps. rsubmit blocks
        are walked inside.

        Args:
            block: the text of the code block.
            name: the dotted name of the block, which tells its kind.
            at: the offset of the block in the whole program.

        Yields:
            each hidden write, with the span of the step it sits in.
        """
        kind = name.rpartition(".")[2]
        if kind.startswith(("globals_", "macro_")):
            return
        if kind.startswith("rsubmit_"):
            inner, start = _extract_inner(block)
            for b in _split_into_blocks(inner):
                yield from self.hidden(
                    b.text, f"{name}.{b.name}", at + start + b.start
                )
            return
        shown = blank_comments(
            block, statement_start=True, macro_call_ends_statement=True
        )
        clean = _STRING.sub(
            lambda m: " " * len(m[0]) if m[0][0] == "'" else m[0], shown
        )
        data = patterns.DATA_STMT.search(clean)
        sql = None if data else re.search(r"\bproc\s+sql\b", clean, re.I)
        head = data or sql
        if head is None or (data and patterns.DATA_NULL.search(block)):
            return
        end = (_STEP_END if data else _SQL_END).search(clean, head.end())
        stop = end.end() if end else len(clean)
        step = slice(head.start(), stop)
        span = Span(at + step.start, at + step.stop)
        if data:
            found = self._hidden_data(shown[step], clean[step])
        else:
            found = self._hidden_sql(shown[step], name)
        for item in found:
            yield (
                Hidden(
                    self.step.job_id,
                    name,
                    item.table,
                    item.call,
                    None
                    if item.columns is None
                    else {self._column(item.table, c) for c in item.columns},
                    [s for s in item.sources if s != item.table],
                    item.written,
                    why=item.why,
                    unplaced=item.unplaced,
                    out_of_sight=item.out_of_sight,
                    at=step.start + item.at,
                ),
                span,
            )

    def _hidden_data(self, shown: str, clean: str) -> Iterator[_Unshown]:
        """Yields hidden writes made by a DATA step.

        Covers calls that write tables and variables the step makes or loses.

        Args:
            shown: the step's code with comments blanked.
            clean: the same code with single-quoted strings blanked, for
                finding calls.

        Yields:
            each unshown write, with the table and what is hidden.
        """
        writes, reads = self._tables(shown)
        if self.staged or not writes:
            return
        supplied = self.resolver.supplied
        calls = _calls_in(clean, supplied)
        if calls:
            fed: set[str] = set()
            inside = 0
            for statement in _flat(split(clean)):
                if statement.kind not in (Kind.ASSIGN, Kind.SUM):
                    continue
                held = _calls_in(statement.logic, supplied)
                read = _bare_refs(statement.logic)
                if held or {r.upper() for r in read} & fed:
                    fed.add(statement.target.upper())
                inside += len(held)
            columns = fed if inside == len(calls) else None
            for call, at in calls:
                for table in writes:
                    written = _written(shown, call, at)
                    yield _Unshown(table, call, columns, reads, written, at=at)
        inputs = [
            (self._mint(lib or "WORK", dsn), keep, renamed)
            for lib, dsn, keep, renamed, _ in _parse_sources(
                shown, self.resolver, [], self.step
            )
        ]
        unplaced = self._unplaced(shown, inputs)
        blind = self._blind(shown)
        lost = {
            **{
                column: (_not_placed(ref), tables)
                for column, (ref, tables) in unplaced.items()
            },
            **blind,
        }
        for table in writes:
            if not _READ_BY_CODE.search(shown):
                self.made[table] = {
                    self._column(table, c)
                    for c in _made_variables(shown, False, supplied)
                    - lost.keys()
                }
            for column, (why, tables) in lost.items():
                if _kept_out(shown, column, self.resolver):
                    continue
                name = "" if column in blind else unplaced[column][0]
                yield _Unshown(
                    table,
                    "",
                    {column},
                    tables,
                    why=why,
                    unplaced=name.upper(),
                    out_of_sight=column in blind,
                )

    def _hidden_sql(self, shown: str, name: str) -> Iterator[_Unshown]:
        """Yields hidden writes made by PROC SQL statements.

        Args:
            shown: the PROC SQL code with comments blanked.
            name: the dotted name of the block the code comes from.

        Yields:
            each unshown write found in the statements.
        """
        written: dict[str, list[str]] = {}
        # What the extractor cannot place, read apart from the real run.
        apart = LogResolver(None)
        apart.mint = self.resolver.mint
        ProcSqlExtractor().extract(shown, apart, self.step, name)
        end = 0
        for statement in split_statements("", shown):
            text = statement.text
            start = shown.index(text, end)
            end = start + len(text)
            writes, reads = self._tables(text)
            if self.staged:
                writes = []
            for table in writes:
                written.setdefault(table, []).extend(reads)
                yield from self._hidden_items(text, table, apart, name)
                for column, why in self._blind_items(text, table).items():
                    yield _Unshown(
                        table,
                        "",
                        None if column is None else {column} - {""},
                        [],
                        why=why,
                        out_of_sight=True,
                    )
            blank = _STRING.sub(
                lambda m: " " * len(m[0]) if m[0][0] == "'" else m[0], text
            )
            supplied = self.resolver.supplied
            calls = _calls_in(blank, supplied)
            if not calls:
                continue
            # A statement of its own may change any table made before it.
            alone = not writes
            columns = None if alone else _fed_items(blank, supplied)
            for table in list(written) if alone else writes:
                for call, at in calls:
                    as_written = _written(text, call, at)
                    sources = written.get(table, reads)
                    where = start + at
                    yield _Unshown(
                        table, call, columns, sources, as_written, at=where
                    )

    def _hidden_items(
        self, text: str, table: str, apart: LogResolver, name: str
    ) -> Iterator[_Unshown]:
        """Yields columns the SQL made but could not place.

        Each such column is dropped from what the table is made of, so it is
        not shown as made.

        Args:
            text: one SQL statement.
            table: the table the statement writes.
            apart: a resolver holding what the extractor could not place.
            name: the dotted name of the block.

        Yields:
            each column that could not be placed, with the tables it reads.
        """
        write = self._sql_write(text, table, [], name)
        if write is None:
            return
        self.made.setdefault(table, set()).update(write.made)
        made = [c.id for c in self.columns if c.id in write.made]
        for column in [*made, *write.lost]:
            placed = apart.unplaced.get((self.step.job_id, column))
            if placed:
                refs, tables = placed
                label = next(c.name for c in self.columns if c.id == column)
                self.made[table].discard(column)
                yield _Unshown(
                    table,
                    "",
                    {label},
                    [self._mint(*t) for t in tables],
                    why=_not_placed(refs),
                )

    def _settled(self, write: StepWrite) -> StepWrite:
        """Applies what the extractors found to a table's write.

        Also records a value they saw but could not name, such as a column read
        through an unset macro variable, which hides which column is read.

        Args:
            write: the write to settle.

        Returns:
            the same write, updated with what the extractors found.
        """
        mine = dict.fromkeys(
            c.id for c in self.found.columns if c.table_id == write.table_id
        )
        write.traced = (mine.keys() & self.traced) - self.unresolved.keys()
        write.broken.update(
            {c: self.doubted[c] for c in mine if c in self.doubted}
        )
        if why := self.unsure.get(write.table_id):
            write.more = f"{write.more}; {why}" if write.more else why
            write.unlisted = write.more
        for ident in (i for i in mine if i in self.unresolved):
            flag = self.unresolved[ident]
            write.made.discard(ident)
            write.lose(
                ident,
                "the column it reads is named by a macro variable that is "
                f"not known: {flag.snippet}",
                reason=GapReason.DYNAMIC_COLUMN_NAME,
            )
        for ident in write.traced:
            write.lost.pop(ident, None)
        return write

    def _write(
        self,
        table_id: str,
        sources: Iterable[str],
        name: str,
        **kw: Any,  # noqa: ANN401 -- StepWrite's own fields
    ) -> StepWrite:
        """Builds a StepWrite for a table this step writes.

        Sources are de-duplicated, and the written table is left out of them.

        Args:
            table_id: the id of the table written.
            sources: the tables the write reads from.
            name: the dotted name of the block that makes the write.
            **kw: further fields of the write, passed on to StepWrite.

        Returns:
            the StepWrite for the table, with its sources de-duplicated.
        """
        return StepWrite(
            self.step.job_id,
            name,
            table_id,
            [s for s in dict.fromkeys(sources) if s != table_id],
            **kw,
        )

    def _column(self, table_id: str, name: str) -> str:
        """Records a column of a table and returns its id.

        Args:
            table_id: the id of the table the column is in.
            name: the column's name.

        Returns:
            the id of the new column.
        """
        column = new_column(table_id, name)
        self.columns.append(column)
        return column.id

    # -- which tables

    def _mint(self, library: str, name: str) -> str:
        """Gets the id of a table and records it.

        Names are upper-cased before the table is minted, so one table gets one
        id.

        Args:
            library: the library name.
            name: the table name.

        Returns:
            the id of the table.
        """
        table = self.resolver.mint.table(library.upper(), name.upper())
        self.tables.append(table)
        return table.id

    def _tables(self, text: str) -> tuple[list[str], list[str]]:
        """Lists the tables a text writes and reads, minus scratch.

        Macro variables already known are filled in before the names are read.
        Also updates the staged and computed state the rest of the step depends
        on.

        Args:
            text: the code to read.

        Returns:
            the ids of the tables written, and the ids of the tables read.
        """
        seen = scan(tuple(split_statements("", text)))
        sides = []
        for known, unknown in (
            (seen.writes, seen.unknown_writes),
            (seen.reads, seen.unknown_reads),
        ):
            names = [(library, name) for library, name, _ in known]
            for item in unknown:
                value, resolved = self.resolver.resolve(item.text)
                library, _, name = value.strip().rpartition(".")
                if resolved and re.fullmatch(r"\w+", name):
                    names.append((library or "work", name))
            sides.append(names)
        self.staged = bool(sides[1]) and all(
            self.resolver.is_scd2_scratch(lib, name) for lib, name in sides[1]
        )
        relays = [
            self.resolver.relay_map((lib.upper(), name.upper()))
            for lib, name in sides[1]
        ]
        self.computed = {
            column
            for relay in relays
            if relay
            for column, read in relay[1].items()
            if not read
        }
        writes = [
            t
            for t in sides[0]
            if not (
                self._scratch(*t) or null_output(*t, self.resolver, [text])
            )
        ]
        return (
            [self._mint(*t) for t in dict.fromkeys(writes)],
            [self._mint(*t) for t in dict.fromkeys(sides[1])],
        )

    def _scratch(self, library: str, name: str) -> bool:
        """Whether a table is a job's own scratch table.

        The check covers SCD2 scratch tables, relay tables and keyed lookups.

        Args:
            library: the libref of the table.
            name: the name of the table.

        Returns:
            True when the table is scratch made by the job.
        """
        key = (library.upper(), name.upper())
        return (
            self.resolver.is_scd2_scratch(*key)
            or self.resolver.relay_map(key) is not None
            or self.resolver.keyed(key) is not None
        )

    # -- a DATA step

    def _data(self, block: str, name: str) -> Iterator[StepWrite]:
        """Yields the writes a DATA step makes to its output tables.

        Args:
            block: the code of the DATA step.
            name: the dotted name of the block that makes the writes.

        Yields:
            each write the step makes, with its sources and any gap.
        """
        if keyed_pass(block, self.resolver):
            return
        for one in hash_outputs(block, self.resolver):
            if one.table is None:  # the extractor flags it
                continue
            write = self._write(
                self._mint(one.table[0] or "WORK", one.table[1]),
                [self._mint(one.source[0] or "WORK", one.source[1])]
                if one.source
                else [],
                name,
            )
            write.unlisted = one.why or ""
            if one.why:
                write.more = one.why
                write.reason = GapReason.STEP_NOT_READ
            yield write
        if patterns.DATA_NULL.search(block):
            return
        writes, _ = self._tables(block)
        if self.staged:
            return
        targets = [t.id for t in self.found.outputs] or writes
        inputs = [
            (self._mint(lib or "WORK", dsn), keep, renamed)
            for lib, dsn, keep, renamed, _ in _parse_sources(
                block, self.resolver, [], self.step
            )
        ]
        sources = [t for t, *_ in inputs]
        looked, unknown = hash_lookups(block, self.resolver)
        sources += [
            self._mint(lib or "WORK", dsn) for (lib, dsn), _ in looked.values()
        ]
        infile = patterns.DATA_INFILE.search(block)
        if infile:
            path, resolved = self.resolver.resolve(infile.group(1))
            if resolved:
                self.tables.append(self.resolver.mint.file(path))
                sources.append(self.tables[-1].id)
        supplied = self.resolver.supplied
        if not sources and reads_nothing(block, supplied):
            if not _STOP.search(block):  # else only the table's shape
                for table in targets:
                    yield self._write(
                        table, [], name, makes_all=True, unlisted=""
                    )
            return
        hidden = _hidden(block, supplied)
        listed = bool(inputs) and all(keep for _, keep, _ in inputs)
        made = (
            _made_variables(block, listed, supplied)
            - self._blind(block).keys()
        )
        keeps = [keep for *_, keep in _outputs(block, self.resolver)]
        statement = _KEEP.search(block)
        master = modify_master(block, self.resolver)
        dropped = {
            c
            for names in _DROP.findall(block)
            for c in expand_ranges(names).upper().split()
        }
        for n, table in enumerate(dict.fromkeys(targets)):
            keep = keeps[n] if n < len(keeps) else None
            if keep is None and statement:
                keep = expand_ranges(statement.group(1)).upper().split()
            write = self._write(table, sources, name)
            columns = {
                c.id: c.name.upper()
                for c in self.found.columns
                if c.table_id == table
            }
            givers: dict[str, list[str]] = {}
            for source, names, _ in inputs:
                for column in names or ():
                    givers.setdefault(column, []).append(source)
            named = list(givers) if keep is None else keep
            if master and self._mint(*master) == table:
                named = []  # MODIFY gives the master no column
                # but each BY variable is one it already has, kept as it is
                matched = {k.upper() for k in modify_keys(block)}
                for ident, column in columns.items():
                    if column not in matched:
                        continue
                    adds = modify_adds_rows(block, self.resolver)
                    write.modify_key(ident, adds)
                columns = {
                    i: c for i, c in columns.items() if c not in matched
                }
            if infile and keep is None:
                named = [c for c in _assigned(block) if c not in dropped]
            held = {n.upper() for n in held_variables(block, self.resolver)}
            named = [*named, *sorted(held - {n.upper() for n in named})]
            for column in named:
                columns[self._column(table, column)] = column
            for ident, column in columns.items():
                if column in made:
                    write.made.add(ident)
                    continue
                # `keep=` names it, and the table it comes from is not known
                unread = column in held and column not in givers
                write.lose(
                    ident,
                    _NO_SOURCE,
                    givers.get(column),
                    GapReason.STEP_NOT_READ if unread else None,
                )
            closed = True
            if hidden:
                write.reason = GapReason.STEP_NOT_READ
                write.more = f"the macro %{hidden[0]} writes part of the step"
                closed = keep is not None or listed
            elif unknown:
                write.reason = GapReason.STEP_NOT_READ
                write.more, closed = unknown[0], False
            elif unnamed := _unnamed_input(block, self.resolver):
                write.reason = GapReason.STEP_NOT_READ
                write.more = (
                    f"the columns of the table {unnamed} are not known"
                )
                closed = False
            elif keep is None and not listed and not self._file_read(infile):
                write.more = _NOT_LISTED
                closed = all(
                    self._shape_known(lib or "WORK", dsn)
                    for lib, dsn, *_ in _parse_sources(
                        block, self.resolver, [], self.step
                    )
                )
            if closed:
                write.unlisted = ""
            elif write.more:
                write.unlisted = write.more
            yield write

    def _shape_known(self, library: str, name: str) -> bool:
        """Whether the columns of a table are known for certain.

        Args:
            library: the libref of the table.
            name: the name of the table.

        Returns:
            True when the table's columns are listed and not inferred.
        """
        key = (library.upper(), name.upper())
        return bool(self.resolver.columns_of(key)) and not (
            self.resolver.columns_inferred(key)
        )

    def _blind(self, block: str) -> dict[str, tuple[str, list[str]]]:
        """Variables read from out of sight by a function call.

        Each variable comes with why it is blind and the tables its read comes
        from.

        Args:
            block: the code of the step.

        Returns:
            each blind variable, upper-cased, mapped to why and the tables it
            is read from.
        """
        opened = [
            self._mint(*_two_level(name)) for name in _OPENED.findall(block)
        ]
        found: dict[str, tuple[str, list[str]]] = {}
        for a in StepBody(block).assignments:
            call = self._run_time_read(a.logic)
            read = _bare_refs(_STRING.sub(" ", a.logic))
            earlier = [found[r.lower()] for r in read if r.lower() in found]
            if call:
                tables = [] if "symget" in call[1].lower() else opened
                why = f"the value is read by {call[1].upper()}()"
                found[a.target.lower()] = (why, tables)
            elif earlier:
                found[a.target.lower()] = earlier[0]
        return {a.upper(): found[a] for a in found}

    def _run_time_read(self, logic: str) -> re.Match | None:
        """Finds a call in logic that reads out of sight.

        A SYMGET of a macro variable whose value is already known does not
        count.

        Args:
            logic: the logic text of one assignment, to search.

        Returns:
            the match of the call, or None when there is none or it is a known
            SYMGET.
        """
        call = _READS_OUT_OF_SIGHT.search(logic)
        if call and call[1].lower().startswith("symget") and call[2]:
            if self.resolver.resolve(f"&{call[2]}")[1]:
                return None
        return call

    def _blind_items(self, text: str, table: str) -> dict[str | None, str]:
        """Blind columns one SQL statement writes to a table.

        A column is the one at its place in the target, or in the first query.
        An empty name means one SAS names itself; None means the code does not
        place it.

        Args:
            text: the SQL statement.
            table: the id of the table the statement writes.

        Returns:
            each blind column mapped to why it is blind, keyed by its name,
            with '' for a SAS-named column and None for an unplaced one.
        """
        rows = _ROWS.match(text)
        if rows is None:
            return self._blind_values(text, table)
        listed = [n.strip().upper() for n in (rows["names"] or "").split(",")]
        listed = listed if any(listed) else []
        names, blind = self._blind_query(rows["query"])
        inserted = text.lstrip().lower().startswith("insert")
        if not inserted:
            self._order(table, listed or names)
        target = listed or (self.order.get(table) if inserted else None)
        found: dict[str | None, str] = {}
        for position, name, why in blind:
            if inserted or listed:
                placed = None not in (target, position)
                name = None
                if placed and position < len(target):
                    name = target[position]
            found[name] = why
        return found

    def _order(self, table: str, names: list[str] | None) -> None:
        """Records or clears the column order of a table.

        The order places the values of a statement that gives no column names.

        Args:
            table: the id of the table.
            names: its column names in order, or None to forget the order.
        """
        if names is None:
            self.order.pop(table, None)
        else:
            self.order[table] = names

    def _blind_values(self, text: str, table: str) -> dict[str | None, str]:
        """Blind columns of a statement that reads no query.

        Args:
            text: the SQL statement.
            table: the id of the table the statement writes.

        Returns:
            each blind column mapped to why it is blind, keyed by its name,
            with '' for a SAS-named column and None for an unplaced one.
        """
        parsed = _parsed(text)
        if parsed is None:
            return {}
        if parsed.kind in ("define", "like"):
            self._order(table, list(parsed.columns) or None)
        order = self.order.get(table, [])
        found: dict[str | None, str] = {}
        for a in parsed.assignments:
            why = self._blind_expr(a.expr, {}, found)
            if not why:
                continue
            column = a.column and a.column.upper()
            if column is None and a.position < len(order):
                column = order[a.position]
            found[column] = why
        return found

    def _blind_query(
        self, query: str
    ) -> tuple[list[str] | None, list[tuple[int | None, str | None, str]]]:
        """Column names of a query and its blind values.

        Names are None where a * hides them. Each blind value gives its place,
        the name the first branch gives that place, and why.

        Args:
            query: the query text, possibly with set operations.

        Returns:
            the column names, or None, and a list of (place, name, why) for
            each blind value.
        """
        names: list[str] | None = None
        found = []
        for nth, branch in enumerate(split_set_operations(query)):
            branch = re.sub(r"^[\s(]*select\b", "", branch, flags=re.I)
            select, source = _split_select_from(branch)
            inner = self._blind_subqueries(source)
            these: list[str] = []
            calculated: dict[str, str] = {}
            ordered = True
            for item in split_top_level(select):
                column, expr = _item_parts(item)
                if item == "*" or item.endswith(".*"):
                    ordered = False
                    found += [(None, n, why) for n, why in inner.items()]
                    continue
                column = column if re.fullmatch(r"\w+", column) else ""
                why = self._blind_expr(expr, inner, calculated)
                if why:
                    position = len(these) if ordered else None
                    name = column
                    if nth:
                        placed = None not in (names, position)
                        name = None
                        if placed and position < len(names):
                            name = names[position]
                    found.append((position, name, why))
                    calculated[column] = why
                these.append(column)
            if not nth and ordered:
                names = these
        return names, found

    def _blind_expr(
        self, expr: str, inner: dict[str, str], calculated: dict
    ) -> str:
        """Why an expression holds a value read out of sight.

        Args:
            expr: the SQL expression to check.
            inner: the blind columns of its subqueries, by name.
            calculated: the blind columns of its own SELECT, by name.

        Returns:
            why the expression is blind, or an empty string.
        """
        if call := self._run_time_read(expr):
            return f"the value is read by {call[1].upper()}()"
        for name in _CALCULATED.findall(expr):
            if why := calculated.get(name.upper()):
                return why
        if not inner:
            return ""
        bare = _STRING.sub(" ", expr)
        refs = [c for _, c in patterns.SQL_QUALIFIED_COL.findall(bare)]
        refs += _bare_refs(patterns.SQL_QUALIFIED_COL.sub(" ", bare))
        return next((inner[r.upper()] for r in refs if r.upper() in inner), "")

    def _blind_subqueries(self, source: str) -> dict[str, str]:
        """Blind columns of the subqueries in a FROM clause.

        A subquery in a condition feeds no column, so it is left out.

        Args:
            source: the FROM clause text.

        Returns:
            the blind columns of those subqueries, by name, with why.
        """
        end = next(
            (
                t.start
                for t in scan_tokens(source)
                if t.depth == 0
                and t.kind == "ident"
                and t.value in ("where", "group", "having", "order")
            ),
            len(source),
        )
        shown = _STRING.sub(lambda m: " " * len(m[0]), source[:end])
        found: dict[str, str] = {}
        done = 0
        for head in re.finditer(r"\(\s*select\b", shown, re.I):
            if head.start() < done:
                continue
            done = Expander.paren_end(shown, head.start())
            done = done if done > 0 else len(shown)
            _, blind = self._blind_query(source[head.end() : done])
            found.update({name: why for _, name, why in blind if name})
        return found

    def _unplaced(
        self,
        block: str,
        inputs: list[tuple[str, list[str] | None, dict[str, str]]],
    ) -> dict[str, tuple[str, list]]:
        """Variables read from a name several inputs may hold.

        None of the inputs is known to hold the name, so the origin is not
        placed.

        Args:
            block: the code of the step.
            inputs: the inputs the step reads, each with its kept names and its
                renames.

        Returns:
            each such variable, upper-cased, with the name it reads and the
            unlisted inputs.
        """
        silent = never_read(block, self.resolver)
        inputs = [read for read in inputs if read[0] not in silent]
        if len(inputs) < 2:
            return {}
        lookups = {c: [("", c)] for c in hash_lookups(block, self.resolver)[0]}
        master = modify_master(block, self.resolver)
        origin = _Origin(
            [(t, keep, renamed) for t, keep, renamed in inputs],
            lookups,
            master=master and self._mint(*master),
        )
        renamed = {
            new.upper(): old.upper()
            for new, old in modify_renames(block, self.resolver).items()
        }
        body = StepBody(block)
        created = body.created(origin)
        unlisted = [t for t, keep, _ in inputs if not keep]
        # Every other input lists its names, so one it does not list is
        # the only unlisted input's, unless that one's own lists drop it.
        only = len(unlisted) == 1 and not _INPUT_DROP.search(block)
        found = {}
        for a in body.assignments:
            for name in body.sources(a, created):
                if name.startswith("_") or name.endswith(":"):
                    continue
                if not origin.of(name) and unlisted:
                    if only and not _kept_out(block, name, self.resolver):
                        continue
                    column = a.target.upper()
                    found[renamed.get(column, column)] = (name, unlisted)
        return found

    def _file_read(self, infile: re.Match | None) -> bool:
        """Whether a File Reader's INPUT names every column.

        Args:
            infile: the match of the infile statement, or None.

        Returns:
            True when there is an infile and the step's lineage was found.
        """
        return bool(infile) and bool(self.found.lineage)

    # -- PROC SQL, a statement at a time

    def _sql(self, block: str, name: str, at: int) -> Iterator[Placed]:
        """Yields the writes a SQL block makes to its tables.

        Pass-through database SQL is split off first, and its statements are
        read apart from the rest.

        Args:
            block: the code of the SQL step.
            name: the dotted name of the block.
            at: the offset of the block in the source.

        Yields:
            each write with the span of the statement that makes it.
        """
        mint = self.resolver.mint
        native, passed = sql_passthrough.split(
            block,
            mint.database_librefs,
            mint.database_of,
            lambda text: self.resolver.resolve(text)[0],
        )
        for text, start, end in self._statements(native):
            yield from self._sql_writes(text, name, Span(at + start, at + end))
        for statement in passed:
            start, end = statement.span
            span = Span(at + start, at + end)
            if statement.sql is None:
                yield from self._unread(statement, name, span)
                continue
            # The database's own words read nothing.
            self.words = _DB_WORDS | _SEQUENCE
            yield from self._sql_writes(statement.sql, name, span)
            self.words = frozenset()

    def _statements(self, block: str) -> Iterator[tuple[str, int, int]]:
        """Yields each SQL statement in a block with its offsets.

        Args:
            block: the SQL code.

        Yields:
            each statement's text, then its start and end offsets in the block.
        """
        starts = [0]
        for line in block.splitlines(keepends=True):
            starts.append(starts[-1] + len(line))
        after = 0
        for statement in split_statements("", block):
            start = block.index(
                statement.text, max(after, starts[statement.line - 1])
            )
            after = start + len(statement.text)
            yield statement.text, start, after

    def _sql_writes(
        self, text: str, name: str, span: Span
    ) -> Iterator[Placed]:
        """Yields the placed writes a statement makes to its tables.

        A MERGE INTO is found from the parsed statement, since the scanner does
        not know it.

        Args:
            text: the SQL statement.
            name: the dotted name of the block.
            span: the offsets of the statement in the source.

        Yields:
            each write with the span of its statement.
        """
        writes, reads = self._tables(text)
        parsed = _parsed(text)
        # `scan` knows no MERGE INTO.
        if not writes and parsed and parsed.kind == "merge":
            target = _table_named(parsed.target, self.resolver)
            writes = [self._mint(*target)] if target else []
        for table in () if self.staged else writes:
            write = self._sql_write(text, table, reads, name)
            if write:
                yield self._settled(write), span

    def _unread(
        self, passed: sql_passthrough.Passed, name: str, span: Span
    ) -> Iterator[Placed]:
        """A SAS table made by database SQL that cannot be read.

        An execute that cannot be read names no table of ours, so it yields
        nothing.

        Args:
            passed: the pass-through statement that cannot be read.
            name: the dotted name of the block.
            span: the offsets of the statement in the source.

        Yields:
            one write with its span, if the SQL makes a SAS table.
        """
        made = patterns.SQL_CREATE_TABLE.match(passed.text)
        if made:
            table = self._mint(made[1] or "WORK", made[2])
            more = f"pass-through SQL is not traced: {passed.why}"
            yield (
                self._write(
                    table,
                    [],
                    name,
                    more=more,
                    reason=GapReason.STEP_NOT_READ,
                ),
                span,
            )

    def _sql_write(
        self, text: str, table: str, reads: list[str], name: str
    ) -> StepWrite | None:
        """The write one SQL statement makes to a table, if any.

        Args:
            text: the SQL statement.
            table: the id of the table the statement writes.
            reads: the tables the statement reads.
            name: the dotted name of the block.

        Returns:
            the write, or None when the statement writes no value.
        """
        write = self._write(table, reads, name)
        try:
            text, options = sql_options.lift(text, self.resolver.resolve)
        except Refused as why:
            write.more = write.unlisted = str(why)
            write.reason = GapReason.STEP_NOT_READ
            return write
        parsed = _parsed(text)
        if parsed and parsed.kind in ("update", "merge"):
            write.sources = write.sources or [table]
            own = {parsed.alias, parsed.target.rpartition(".")[2]}
            own = {n.upper() for n in own if n}
            for item in parsed.assignments:
                # One with no name is by position: `_the_rest` has it.
                if item.column is None:
                    continue
                if _keeps_own(item, parsed.kind, own):
                    ident = self._column(write.table_id, item.column)
                    write.kept.add(ident)
                else:
                    self._item(write, item.column, item.expr, {})
            write.unlisted = ""  # it adds no column to its table
            # One branch with no source is a break, whatever the others do.
            write.made -= write.lost.keys()
            if parsed.unread:
                write.more = f"part of the {parsed.kind} is not read"
                write.unlisted = write.more
            return write
        rows = _ROWS.match(text)
        if rows is None:
            if _VALUES.match(text):
                write.makes_all, write.unlisted = True, ""
                return write
            return None  # a shape, a DELETE or a DROP: it writes no value
        first, *_later = split_set_operations(rows.group("query"))
        select, _ = _split_select_from(first)
        names = [n.strip() for n in (rows.group("names") or "").split(",")]
        made: dict[str, bool] = {}
        every = True  # each item of the SELECT is a column listed
        for n, item in enumerate(split_top_level(select)):
            if item == "*" or item.endswith(".*"):
                write.more, every = _NOT_LISTED, False
                continue
            column, expr = _item_parts(item)
            if any(names):
                if n >= len(names):
                    break
                column = names[n]
            # the alias of `&al..code` hides the name from `_item_parts`
            every &= (
                re.fullmatch(r"\w+", column.rpartition(".")[2]) is not None
            )
            column = sql_options.called(options.made, column)
            if column is None:
                continue
            made[column.upper()] = self._item(write, column, expr, made)
        if _VALUES.match(text) and not any(names):
            write.more = "the INSERT does not name the columns it fills"
            every = False
        if every:
            write.unlisted = ""
        elif write.more:
            write.unlisted = write.more
        return write

    def _item(
        self, write: StepWrite, column: str, expr: str, made: dict[str, bool]
    ) -> bool:
        """Files one column as made or lost in a write.

        The caller drops a column that is traced.

        Args:
            write: the write the column belongs to.
            column: the name of the column.
            expr: the expression that gives its value.
            made: the columns already made in this SELECT, mapped to whether
                each is made.

        Returns:
            True when the column is made and not yet traced.
        """
        if not re.fullmatch(r"\w+", column):
            return False
        ident = self._column(write.table_id, column)
        if self._reads_nothing(expr, made):
            write.made.add(ident)
            return ident not in self.traced
        write.lose(ident, _NO_SOURCE)
        return False

    def _reads_nothing(self, expr: str, made: dict[str, bool]) -> bool:
        """Tells whether an expression reads no column of the job.

        An expression built only from literals, macros the job supplies, or
        columns it already made reads nothing, so its value has no source to
        trace.

        Args:
            expr: The SAS expression whose references are checked.
            made: The computed columns the job has made so far, keyed by
                upper-case name.

        Returns:
            True when the expression reads nothing from the job's data. False
            when it may read a column or cannot be resolved.
        """
        value, resolved = self.resolver.resolve(expr)
        if not resolved or re.search(r"\bselect\b", value, re.I):
            return False
        bare = patterns.without_literals(value)
        if any(
            not is_sas_own(m, self.resolver.supplied)
            for m in re.findall(r"%([A-Za-z_]\w*)", bare)
        ):
            return False
        for name in re.findall(r"\bcalculated\s+(\w+)", bare, re.I):
            if not made.get(name.upper()):
                return False
        refs = [
            *_bare_refs(re.sub(r"%\w+|\$?\w+\.(?!\w)", " ", bare)),
            *(c for _, c in patterns.SQL_QUALIFIED_COL.findall(bare)),
        ]
        return {r.upper() for r in refs} <= self.computed | self.words

    # -- any other PROC

    def _copied(self, block: str) -> list[str] | None:
        """Lists the tables a PROC COPY or DATASETS may write.

        A copy that lists no table may replace any the job wrote in either
        library, or any it reads from the out= library later on.

        Args:
            block: The SAS text of one PROC COPY or PROC DATASETS block.

        Returns:
            The tables the copy may write, [] when it copies no table, or None
            when the block copies none.
        """
        head = _COPY.search(block)
        if not head:
            return None
        libraries = dict(_COPY_LIBRARY.findall(head[0]))
        libraries = {k.lower(): v.upper() for k, v in libraries.items()}
        out = libraries.get("out")
        if not out:
            return None
        if _CATALOGS_ONLY.search(head[0]):
            return []  # no table is copied
        if "in" not in libraries and "datasets" in head[0].lower():
            own = _PROCEDURE_LIBRARY.search(head[0])
            libraries["in"] = own[1].upper() if own else "WORK"
        lists = {"select": [], "exclude": []}
        for word, body in _COPY_LIST.findall(block, head.end()):
            lists[word.lower()] += body.upper().split()
        names = lists["select"]
        if not names or not all(re.fullmatch(r"\w+", n) for n in names):
            source = libraries.get("in", "")
            # WORK holds only what the job wrote
            sides = {source} if source == "WORK" else {out, source}
            names = [
                t.name.upper()
                for t in self.earlier
                if t.libref.upper() in sides
                and t.name.upper() not in lists["exclude"]
            ]
            if source != "WORK":
                later = split_statements("", self.later)
                names += [
                    n.upper()
                    for n in read_first(later, out.lower())
                    if n.upper() not in lists["exclude"]
                ]
        return [self._mint(out, n) for n in dict.fromkeys(names)]

    def _datasets_appends(self, block: str, name: str) -> Iterator[StepWrite]:
        """Writes of PROC DATASETS APPEND; none is read for its columns.

        They are the writes of the APPEND statements of PROC DATASETS.

        Args:
            block: The step, which may be PROC DATASETS.
            name: The step's name.

        Yields:
            A write on each base table, with a Gap's reason.
        """
        head = _DATASETS.search(block)
        if not head:
            return
        text = self.resolver.resolve(blank_comments(block + self.later))[0]
        masked = _mask_strings(text)
        start = _DATASETS.search(masked)
        if not start:
            return
        for _, sides in datasets_appends(text, masked, start):
            tables = {k: self._mint(*v) for k, v in sides.items()}
            if "base" not in tables:
                continue
            write = self._write(
                tables["base"],
                [tables["data"]] if "data" in tables else [],
                name,
            )
            write.reason = GapReason.STEP_NOT_READ
            write.more = "PROC DATASETS APPEND is not read for its columns"
            yield write

    def _proc(self, block: str, name: str) -> Iterator[StepWrite]:
        """Yields the table writes of a PROC step with their columns.

        Args:
            block: The SAS text of one PROC step.
            name: The name to use when the block gives no PROC statement.

        Yields:
            One write for each table the PROC step may write, with the columns
            it makes or loses.
        """
        head = patterns.PROC_STMT.search(block)
        proc = head.group(1).upper() if head else name
        # `_datasets_appends` reads APPEND, whose OUT= is BASE=
        text = block
        if _DATASETS.search(block):
            text = _APPEND_STATEMENT.sub(" ", block)
        writes, reads = self._tables(text)
        writes += [self._mint(*t) for t in report_outputs(block)]
        if (copied := self._copied(block)) is not None:
            writes = copied
        reports = {
            self._mint(*name): report
            for name, report in read_reports(
                self.resolver.resolve(block)[0], shape=self.resolver.shape_of
            ).items()
        }
        kept = {
            self._mint(*found): columns
            for found, columns in kept_lists(block, self.resolver).items()
        }
        for table in () if self.staged else dict.fromkeys(writes):
            write = self._write(table, reads, name)
            if proc == "SORT":
                if table in reads:
                    continue  # sorted in place: the same columns
                if self._listed_sort(block):
                    write.unlisted = ""
                else:
                    write.more = write.unlisted = _NOT_LISTED
            elif proc == "APPEND":
                found = patterns.PROC_APPEND.search(block)
                if self._append(write, found):
                    write.unlisted = ""
                else:
                    write.more = write.unlisted = _NOT_LISTED
            else:
                write.reason = GapReason.STEP_NOT_READ
                write.more = f"PROC {proc} is not read for its columns"
                if self.found.lineage:
                    # An extractor that reads the PROC names what the PROC
                    # itself counts, and gives it no hop.
                    write.made = {
                        c.id for c in self.found.columns if c.table_id == table
                    } - self.traced
            if proc in ("MEANS", "SUMMARY") and (
                names := summary_names(block)
            ):
                for column in sorted(names):
                    ident = self._column(write.table_id, column)
                    if column in ("_TYPE_", "_FREQ_"):  # they read nothing
                        write.made.add(ident)
                    else:
                        write.lose(ident, write.more or _NO_SOURCE)
                write.unlisted = ""
            if report := reports.get(table):
                for column in report.columns:
                    ident = self._column(table, column)
                    if not report.columns[column]:
                        write.made.add(ident)
                write.more = write.unlisted = report.more
            if write.unlisted and (names := kept.get(table)):
                close_by_keep(write, names, partial(self._column, table))
            yield write

    def _listed_sort(self, block: str) -> bool:
        """Tells whether a PROC SORT's DATA= table has a known shape.

        Args:
            block: The SAS text of one PROC SORT step.

        Returns:
            True when the DATA= table's columns are known and not inferred, so
            the sort's output columns are listed.
        """
        data = patterns.PROC_SORT_DATA.search(block)
        if data is None:
            return False
        text, _ = self.resolver.resolve(data.group(1))
        library, _, name = text.upper().rpartition(".")
        key = (library or "WORK", name)
        return bool(
            self.resolver.columns_of(key)
        ) and not self.resolver.columns_inferred(key)

    def _append(self, write: StepWrite, found: re.Match | None) -> bool:
        """Tells whether the columns a PROC APPEND adds are known.

        The added columns are known when they come from a relay, or from a
        keep= list.

        Args:
            write: The write for the appended table, which takes its sources
                and columns.
            found: The PROC APPEND match whose DATA= and KEEP= options are
                read, or None.

        Returns:
            True when the columns the step adds are known, from a relay or a
            keep= list.
        """
        data, _ = self.resolver.resolve(found.group(2)) if found else ("", 0)
        library, _, name = data.upper().rpartition(".")
        relay = self.resolver.relay_map((library or "WORK", name))
        kept = ds_options(found[3], self.resolver)[0] if found else None
        if found and kept is None and relay:
            write.sources = [self._mint(*relay[0])]
            for column, reads in relay[1].items():
                ident = self._column(write.table_id, column)
                if reads:
                    write.lose(ident, _NO_SOURCE)
                else:
                    write.made.add(ident)
            return True
        return kept is not None


# Output options that name a table, on the procedures the translator's scan
# does not know. It is what `sas-dbt` declares too, so it is left as it is.
_REPORT_OUT = re.compile(
    r"\b(?:out|outp|outs|outk|outh|outsscp|outhistogram|outkernel|outtree|"
    r"outroc|outcross|outd|outlimits|outhistory|cntlout|outpls|outhist|"
    r"outem|outiter|outsurv|outpost)\s*=\s*"
    r"(?:([A-Za-z_]\w*)\.|(?!_null_\b))([A-Za-z_]\w*)(?![\w.&%])",
    re.I,
)
# their `out=` names a library or a transport file
_NO_TABLE_OUT = re.compile(
    r"\s*proc\s+(?:sql|copy|datasets|c?port|cimport)\b", re.I
)


_EXPRESSION = re.compile(r"\s*(?:(?:where|if|else)\b|[A-Za-z_]\w*\s*=)", re.I)


def report_outputs(block: str) -> list[tuple[str, str]]:
    """The tables a PROC step names as its output.

    Args:
        block: one block of SAS code.

    Returns:
        each output table as a (library, name) pair, in order and without
        repeats, with WORK when no library is named.
    """
    text = _STRING.sub(" ", blank_comments(block, statement_start=True))
    if not re.match(r"\s*proc\b", text, re.I) or _NO_TABLE_OUT.match(text):
        return []
    found = (
        (m[1] or "work", m[2])
        for statement in text.split(";")
        for m in _REPORT_OUT.finditer(_options(statement))
    )
    return list(dict.fromkeys(found))


def _options(statement: str) -> str:
    """The part of a PROC statement where an output table is named.

    A condition or an assignment names no table, so it yields nothing.

    Args:
        statement: one statement of a PROC step.

    Returns:
        the statement without parenthesised text, or empty for a condition or
        an assignment.
    """
    if _EXPRESSION.match(statement):
        return ""
    inner = 1
    while inner:
        statement, inner = re.subn(r"\([^()]*\)", " ", statement)
    return statement


def summary_names(block: str) -> set[str] | None:
    """Columns that a PROC MEANS or SUMMARY step writes.

    Returns None unless one OUTPUT statement names each statistic. _TYPE_ and
    _FREQ_ are included unless that OUTPUT drops them.

    Args:
        block: one block of SAS code.

    Returns:
        the column names in upper case, or None when the code does not show all
        of them.
    """
    text = blank_comments(block, statement_start=True)
    statements = [s.strip() for s in text.split(";") if s.strip()]
    keys: set[str] = set()
    outputs = []
    for statement in statements:
        word, _, rest = statement.partition(" ")
        if word.lower() in ("class", "by"):
            keys |= set(rest.partition("/")[0].upper().split())
        elif word.lower() == "output":
            outputs.append(rest)
        elif word.lower() == "id":
            return None
    if len(outputs) != 1:
        return None
    found = re.fullmatch(
        r"\s*out\s*=\s*[&\w.]+\s*(?:\(\s*drop\s*=([^()=]*)\))?"
        r"((?:\s*\w+(?:\s*\(\s*\w+\s*\))?\s*=\s*\w+)+)\s*",
        outputs[0],
        re.I,
    )
    if not found:
        return None
    own = {"_TYPE_", "_FREQ_"} - set((found[1] or "").upper().split())
    return keys | own | {n.upper() for n in re.findall(r"=\s*(\w+)", found[2])}


def kept_lists(
    block: str, resolver: LogResolver
) -> dict[tuple[str, str], list[str]]:
    """Columns that each output data set of a procedure keeps.

    Args:
        block: one block of SAS code.
        resolver: resolves macro references in the code.

    Returns:
        the columns of each output data set whose KEEP= is written out, under
        RENAME= names, keyed by upper-case (LIBRARY, NAME).
    """
    text = resolver.resolve(blank_comments(block))[0]
    masked = _mask_strings(text)
    found = {}
    for data_set in _WRITTEN_WITH_OPTIONS.finditer(masked):
        statement = masked.rfind(";", 0, data_set.start()) + 1
        if _APPENDS.match(masked, statement):
            continue
        depth = 0
        for end in range(data_set.end(), len(masked)):
            depth += (masked[end] == "(") - (masked[end] == ")")
            if not depth:
                break
        keep, renamed, drop = ds_options(
            text[data_set.end() : end + 1], resolver
        )
        if keep and not has_prefix(keep):
            new = {old: name for name, old in renamed.items()}
            library, name = data_set[1] or "WORK", data_set[2]
            found[library.upper(), name.upper()] = [
                new.get(column, column)
                for column in keep
                if column not in drop
            ]
    return found


def close_by_keep(
    write: StepWrite, names: list[str], column: Callable[[str], str]
) -> None:
    """Records Gaps for untraced columns of a write's table.

    A column that nothing traced is a Gap, and so is a traced column where the
    step holds something not read.

    Args:
        write: the write whose table is being closed.
        names: the columns the table has, and no others.
        column: maps a column name to its identifier.
    """
    for name in names:
        ident = column(name)
        if ident not in write.traced | write.made | write.kept:
            write.lose(ident, write.more or _NO_SOURCE)
        elif write.more and ident in write.traced:
            write.broken[ident] = write.more
    write.unlisted = ""


def _parsed(text: str) -> Write | None:
    """Parses the text of one write statement into a Write.

    Args:
        text: the text of one write statement.

    Returns:
        the parsed write, or None when the text is not one.
    """
    statement = blank_comments(text, statement_start=True)
    return parse_write(statement.rstrip().removesuffix(";").rstrip())


def _keeps_own(item: Assignment, kind: str, own: set[str]) -> bool:
    """Whether a value is made from only the column it replaces.

    An inserted value is never its own column. In a MERGE, a bare name may come
    from the source.

    Args:
        item: the assignment to a column.
        kind: the kind of step the assignment is in, such as merge.
        own: the qualifiers that refer to the table being written.

    Returns:
        True when the only reference is to the column itself.
    """
    if item.inserted:
        return False
    text = patterns.without_literals(item.expr)
    qualified = patterns.SQL_QUALIFIED_COL.findall(text)
    bare = _bare_refs(patterns.SQL_QUALIFIED_COL.sub(" ", text))
    # A bare name in a MERGE may be the source's.
    if kind == "merge" and bare:
        return False
    refs = {c.upper() for _, c in qualified} | set(bare)
    return refs == {item.column.upper()} and all(
        q.upper() in own for q, _ in qualified
    )


def _kept_out(block: str, column: str, resolver: LogResolver) -> bool:
    """Whether a step's KEEP and DROP lists surely omit a column.

    Args:
        block: one block of SAS code.
        column: the name of the column.
        resolver: resolves macro references in the code.

    Returns:
        True only when the lists surely leave the column off.
    """
    return _written_by_lists(block, column, resolver) is False


def _surely_kept(block: str, column: str, resolver: LogResolver) -> bool:
    """Whether a step's KEEP and DROP lists surely write a column.

    Args:
        block: one block of SAS code.
        column: the name of the column.
        resolver: resolves macro references in the code.

    Returns:
        True only when the lists surely write the column.
    """
    return _written_by_lists(block, column, resolver) is True


def _written_by_lists(
    block: str, column: str, resolver: LogResolver
) -> bool | None:
    """Whether the KEEP and DROP lists of a step write a column.

    Args:
        block: one block of SAS code.
        column: the name of the column.
        resolver: resolves macro references in the code.

    Returns:
        whether the lists write the column, or None when they do not say.
    """
    filled = resolver.resolve(block)[0]
    head, *rest = [s.strip() for s in filled.split(";")]
    named = data_options(head)
    options, renames, _ = dataset_lists(named or "")
    name = column.lower()
    return writes_column(
        name,
        name,
        list_words(rest, "keep"),
        list_words(rest, "drop"),
        {} if renames else options,
    )


# A `drop=` may take the name off the only unlisted input.
_INPUT_DROP = re.compile(r"\bdrop\s*=", re.I)


def _not_placed(ref: str) -> str:
    """The reason a column reference could not be placed.

    Args:
        ref: the column reference that could not be placed.

    Returns:
        a message that the column could not be placed in one of the inputs.
    """
    return f"the column {ref} could not be placed in one of the inputs"


def _two_level(name: str) -> tuple[str, str]:
    """Splits a dotted table name into library and table.

    Args:
        name: a table name, optionally with a library.

    Returns:
        the library and table, with WORK when no library is named.
    """
    library, _, table = name.rpartition(".")
    return library or "WORK", table


def _calls_in(text: str, supplied: Supplied) -> list[tuple[str, int]]:
    """User macro calls and %include in the text, with offsets.

    SAS's own macro functions are left out.

    Args:
        text: the text to search.
        supplied: the macros the program defines itself.

    Returns:
        each call's lower-case name with its offset in the text.
    """
    return [
        (name, m.start())
        for m in _PERCENT.finditer(text)
        if (name := m[1].lower()) in ("include", "inc")
        or not is_sas_own(name, supplied)
    ]


def _written(text: str, call: str, at: int) -> str:
    """The text of a macro call, or the path an %include names.

    Arguments in parentheses are included when the call has them.

    Args:
        text: the text the call is in.
        call: the macro name, without the percent sign.
        at: the offset of the call in the text.

    Returns:
        the call with its arguments; for %include, the quoted path it names, or
        empty if none.
    """
    if call not in ("include", "inc"):
        end = at + 1 + len(call)
        probe = end + len(text[end:]) - len(text[end:].lstrip())
        if text.startswith("(", probe):
            close = Expander.paren_end(text, probe)
            end = close + 1 if close > 0 else len(text)
        return text[at:end]
    path = re.match(r"%\w+\s+(['\"])([^'\"&%\n]+)\1", text[at:])
    return path[2] if path else ""


def _fed_items(statement: str, supplied: Supplied) -> set[str] | None:
    """Columns of a SELECT or UPDATE that a macro call feeds.

    None when a call stands outside those expressions, since it may name any
    column.

    Args:
        statement: one SQL statement.
        supplied: the macros the program defines itself.

    Returns:
        the upper-case names of the columns a call feeds, or None when a call
        stands elsewhere or the statement is not a SELECT or UPDATE.
    """
    update = _UPDATE.match(statement)
    rows = update or _ROWS.match(statement)
    if rows is None:
        return None
    if update:
        items = [
            (c.split(".")[-1].strip(), e)
            for c, _, e in (
                i.partition("=")
                for i in split_top_level(update.group("items"))
            )
        ]
    else:
        select, _ = _split_select_from(
            split_set_operations(rows.group("query"))[0]
        )
        items = []
        for item in split_top_level(select):
            alias = _AS.search(item)
            if alias:
                items.append((alias[1], item[: alias.start()]))
    fed: set[str] = set()
    inside = 0
    for column, expr in items:
        calls = _calls_in(expr, supplied)
        calculated = re.findall(r"\bcalculated\s+(\w+)", expr, re.I)
        if calls or {c.upper() for c in calculated} & fed:
            fed.add(column.upper())
        inside += len(calls)
    every = len(_calls_in(statement, supplied))
    return fed if inside == every else None


def _hidden(block: str, supplied: Supplied) -> list[str]:
    """Macros a step calls that may write part of it.

    Args:
        block: one block of SAS code.
        supplied: the macros the program defines itself.

    Returns:
        the names of the calls that are not SAS's own, plus %include.
    """
    return [
        m
        for m in patterns.MACRO_CALL.findall(block)
        if not is_sas_own(m, supplied) or m.lower() in ("include", "inc")
    ]


def reads_nothing(block: str, supplied: Supplied) -> bool:
    """Whether a DATA step reads no table or file at all.

    Its rows are typed in or made by its own code.

    Args:
        block: one block of SAS code.
        supplied: the macros the program defines itself.

    Returns:
        True when the step has no input table or file.
    """
    return not (
        patterns.SET_STMT.search(block)
        or _READ_BY_CODE.search(block)
        or patterns.DATA_INFILE.search(block)
        or _FROM_FILE.search(block)
        or _hidden(block, supplied)
    )


def _made_variables(block: str, listed: bool, supplied: Supplied) -> set[str]:
    """Variables a DATA step sets without reading input.

    Only variables whose every assignment takes no input column, literal or
    macro-free value count as made.

    Args:
        block: the code of the DATA step to examine.
        listed: whether the input columns are all listed, so none is hidden.
        supplied: the known macro variables, used to recognise SAS's own.

    Returns:
        the names the step sets with no input column behind them.
    """

    class Inputs:
        """Describes what is known of a step's input columns."""

        def holds(self, column: str) -> bool:
            """Tells whether an input is known to hold a column.

            This default answers False, so no column is known to be held.

            Args:
                column: The name of the column to check.

            Returns:
                True when the input is known to hold the column. This default
                answers False.
            """
            return False

        def lists_every_input(self) -> bool:
            """Tells whether every input of the step is listed.

            Returns:
                True when every input of the step is listed in full, so none is
                missing.
            """
            return listed

    body = StepBody(block)
    created = body.created(Inputs())
    made: dict[str, bool] = {}
    for a in body.assignments:
        plain = _STRING.sub(" ", a.logic)
        nothing = (
            not body.sources(a, created)
            and not a.unsettled
            and not a.unread
            and "&" not in plain
            and all(is_sas_own(m, supplied) for m in _PERCENT.findall(plain))
        )
        made[a.target] = made.get(a.target, True) and nothing
    for statement in _flat(split(block)):
        if statement.kind == Kind.LOOP and statement.target:
            bounds = {r.lower() for r in _bare_refs(statement.expr)}
            known = _LOOP_WORDS | {n.lower() for n, ok in made.items() if ok}
            made.setdefault(statement.target, bounds <= known)
    return {name for name, nothing in made.items() if nothing}


def named_variables(
    block: str, resolver: LogResolver
) -> tuple[list[str], bool]:
    """Variables a DATA step that reads no table writes.

    Also says whether that list is complete, which it is not when the step uses
    a BY-position range.

    Args:
        block: the code of the DATA step.
        resolver: resolves macro variables and reads the run log for the step.

    Returns:
        the variable names, and whether they are all of them.
    """
    read = _fields(block)
    every = variables(block, read, ("keep", "drop"), loops=True)
    names = every
    if names is None:
        made = _made_variables(block, False, resolver.supplied)
        names = list(dict.fromkeys([*read, *sorted(made)]))
    names = [
        n
        for n in names
        if n not in AUTOMATIC and not _kept_out(block, n, resolver)
    ]
    if _BY_POSITION.search(_STRING.sub(" ", block)):
        # what stands between the ends of the range may be left off
        return [n for n in names if _surely_kept(block, n, resolver)], False
    return names, every is not None


# `keep x--y`, or the same in a data set option
_BY_POSITION = re.compile(r"\b(?:keep|drop)\b[^;]*?-\s*-", re.I)


_RENAME = re.compile(r"(?:^|;)\s*rename\s", re.I)
_PLAIN_NAME = re.compile(r"[A-Za-z_]\w*")


def held_variables(block: str, resolver: LogResolver) -> list[str]:
    """Variables kept by a keep= on a macro-named table.

    The step's table has them whichever table the macro names, unless the step
    drops them. A step that renames gives none, as the names may not be the
    ones written.

    Args:
        block: the code of the step.
        resolver: resolves the macro variables that name the tables.

    Returns:
        the variables the step's table holds, or an empty list when the step
        renames columns.
    """
    head = data_options(resolver.resolve(block)[0].split(";")[0].strip())
    if dataset_lists(head or "")[1] or _RENAME.search(block):
        return []
    names = (
        renamed_to.get(name.lower(), name)
        for found in patterns.SET_STMT.finditer(block)
        if found[1].upper() != "MODIFY" and "&" in found[2]
        if "%" not in found[2]  # macro code may choose what is read
        for *_, keep, renamed, drop in _ds_tokens(found[2], resolver)
        if drop is not None
        for renamed_to in [{old.lower(): new for new, old in renamed.items()}]
        for name in keep or ()
        if name.lower() not in {d.lower() for d in drop}
    )
    return [
        n
        for n in dict.fromkeys(names)
        if _PLAIN_NAME.fullmatch(n) and not _kept_out(block, n, resolver)
    ]


def _unnamed_input(block: str, resolver: LogResolver) -> str:
    """Table read whole under an unknown name, or empty.

    Nothing lists what such a table brings, so the columns it supplies cannot
    be known.

    Args:
        block: the code of the step.
        resolver: resolves macro variables in table names.

    Returns:
        the unresolved table reference, or an empty string when there is none.
    """
    for found in patterns.SET_STMT.finditer(block):
        if found[1].upper() == "MODIFY":
            continue
        for library, name, keep, *_ in _ds_tokens(found[2], resolver):
            ref = f"{library}.{name}" if library else name
            if keep is None and "&" in ref and not resolver.resolve(ref)[1]:
                return ref
    return ""


def _assigned(block: str) -> list[str]:
    """Targets of the assignments in a DATA step, once each.

    Args:
        block: the code of the DATA step.

    Returns:
        the assigned variable names, in first-seen order without repeats.
    """
    targets = (a.target for a in StepBody(block).assignments)
    return list(dict.fromkeys(targets))
