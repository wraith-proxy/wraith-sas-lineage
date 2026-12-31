"""One job pair, read into one JobRun.

Its code, log, blocks, User code and Statements make up the run.

`JobReader` changes nothing the builder holds of earlier jobs; the builder
merges what a run yields.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import (
    Collection,
    Iterator,
    Mapping,
)
from dataclasses import dataclass, field, replace
from pathlib import Path

from sas_lineage.flag_refs import (
    StepRef,
    by_name_flags,
    job_ref,
    mark_multi_source,
    step_ref,
    table_ref,
)
from sas_lineage.ids import (
    job_id as make_job_id,
)
from sas_lineage.ids import (
    table_lineage_id,
)
from sas_lineage.models import (
    ChainStatement,
    Column,
    Evidence,
    Flag,
    FlagReason,
    Frequency,
    GapReason,
    Job,
    LineageChain,
    NoStatementReason,
    Span,
    StatementDraft,
    StatementLocation,
    Table,
    TableLineage,
)
from sas_lineage.parser import (
    constraints,
    endsas,
    freshness,
    gap_answers,
    given_answers,
    macro_text,
)
from sas_lineage.parser.as_written import Edits, edited
from sas_lineage.parser.assembly import (
    NOT_COMPARED,
    Assembly,
    Earlier,
    JobRows,
    ProgramText,
)
from sas_lineage.parser.blocks import (
    Block,
    _is_user_macro,
    _split_into_blocks,
    _strip_comments,
)
from sas_lineage.parser.column_types import Source, saw
from sas_lineage.parser.di_headers import (
    harvest_di_headers,
    stated_whole,
)
from sas_lineage.parser.doubted_names import flag_doubted_names
from sas_lineage.parser.edge_merge import (
    merge_log_edges,
)
from sas_lineage.parser.extractor import (
    ExtractResult,
    StepExtractor,
    read_or_flag,
    unread_flag,
)
from sas_lineage.parser.extractors.data_step import (
    hash_outputs,
)
from sas_lineage.parser.extractors.rsubmit import (
    _extract_inner,
)
from sas_lineage.parser.failed_program import (
    Failures,
    lost_writes,
    stubbed_writes,
)
from sas_lineage.parser.gap_finder import (
    JobTrail,
    blank_trail,
)
from sas_lineage.parser.gap_notes import (
    add_log_writes,
    find_unread_calls,
    macro_call_steps,
    missing_includes,
    note_hidden,
    note_writes,
    readable_dropped,
)
from sas_lineage.parser.known_shape import KnownShapes
from sas_lineage.parser.known_shape import Table as KnownTable
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.ownership import Ownership
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.parser.step_writes import (
    StepWrite,
    report_outputs,
)
from sas_lineage.parser.stub_reader import StubJob, StubReader
from sas_lineage.parser.table_identity import (
    LibrefScope,
    TableMint,
)
from sas_lineage.parser.unmade_tables import without_unmade
from sas_lineage.parser.unnamed_tables import unnamed_table_edits
from sas_lineage.parser.unread import (
    unclosed_macro_flags,
    unknown_target_flags,
)
from sas_lineage.parser.unsettled_names import (
    UnsettledWrite,
    settled_names,
    unread_writes,
    unsettled_writes,
)
from sas_lineage.parser.user_library import qualifications, qualify
from sas_lineage.parser.user_reader import (
    read_user_code,
)
from sas_lineage.parser.walker import JobPair, relative_path
from sas_lineage.parser.work_alias import work_librefs
from sas_lineage.secrets import (
    KnownPasswords,
    cut,
    passwords_in_force,
)
from sas_lineage.temporary import is_temporary
from sas_lineage.translator.macros import Unsupported
from sas_lineage.translator.run_time_names import may_be_hashed
from sas_lineage.translator.shared import INCLUDED, Ambiguous, Library
from sas_lineage.translator.statements import split_statements
from sas_lineage.translator.steps import read_as_work
from sas_lineage.translator.tables import scan

_USER_UNREAD = (
    "the program sets the user library, and not every one-level name after "
    "that could be read as in it"
)

Shapes = dict[tuple[str, str], tuple[list[str], bool]]

# What may write no table: a query that is shown or put in macro variables,
# a `data _null_` and a report procedure.
_WRITES_NONE = re.compile(
    r"(?:(?<=;)|\A)\s*select\b[^;]*;"
    r"|\bselect\b[^;]*?\binto\s*:[^;]*;"
    r"|(?:(?<=;)|\A)\s*(?:data\s+_null_|proc\s+(?!(?:sql|sort|append"
    r"|datasets|delete)\b)\w+)\b.*?;(?=\s*(?:run|quit|data|proc)\b|\s*\Z)",
    re.I | re.S,
)

# A `set` that never runs still opens its data sets, for their columns and
# the number of their rows.
_NEVER_SET = re.compile(r"\bif\s+0\s+then\s+(?:do\s*;\s*)?(set\b[^;]*;)", re.I)

# The data set a hash object is filled from: looked for with strings blanked,
# its value then read at the same place in the text as written.
_HASH_DATASET = re.compile(
    r"(?:\bdeclare\s+hash|\b_new_\s+_?hash)\b[^;]*?\bdataset\s*:", re.I
)

# A literal that is the whole of the argument, not a part of an expression.
_WHOLE_LITERAL = re.compile(
    r"""\s*(?:'((?:[^']|'')*)'|"((?:[^"]|"")*)")\s*[,)]"""
)

_STRING = re.compile(r"'[^']*'|\"[^\"]*\"")

_SQL_UPDATE = re.compile(r"\bupdate\s+[\w&.]+[^;]*?\bset\b", re.I)


def _unmade_flags(said: list[str], job: str, seen: list[Flag]) -> list[Flag]:
    """A flag for each `ods output` that writes nothing.

    It is raised once, though the code and its log both show it.

    Args:
        said: What each such statement says.
        job: The job.
        seen: The Flags already raised.

    Returns:
        The Flags not yet among `seen`.
    """
    flags = [
        Flag(job_ref(job), FlagReason.HAND_WRITTEN_CODE, context, "")
        for context in said
    ]
    return [f for f in flags if f not in seen]


def user_unread(job: str) -> Flag:
    """The Flag for a job whose one-level names could not all be read.

    Args:
        job: The job.

    Returns:
        The Flag.
    """
    return Flag(
        ref_id=f"job:{job}",
        reason=FlagReason.HAND_WRITTEN_CODE,
        context=_USER_UNREAD,
        snippet="",
    )


@dataclass
class JobYield:
    """What one reading of a job adds to what the estate's parse holds.

    Attributes:
        rows: Its tables, columns and Statements, over those before it.
        regions: The code of each DI region, by job and region.
        declared: The constraints it declares.
        unsettled: Its writes that only a given answer can settle.
        if_loaded: Flags that stand only if the job loads the column.
        followed: The hand-written DATA steps followed.
        left: The DATA steps not followed, counted by reason.
        code: The job's code as read, to read it again for the Gaps.
        user_code: The job's code, where it sets the user library.
        failed: The program failed, so no earlier code of it stands.
    """

    rows: JobRows
    regions: dict[tuple[str, str], str] = field(default_factory=dict)
    declared: list[constraints.Declared] = field(default_factory=list)
    unsettled: list[UnsettledWrite] = field(default_factory=list)
    if_loaded: list[tuple[str, Flag]] = field(default_factory=list)
    followed: int = 0
    left: Counter[str] = field(default_factory=Counter)
    code: gap_answers.JobCode | None = None
    user_code: str | None = None
    failed: bool = False


@dataclass
class JobRun:
    """One job's extraction, held until every job has run.

    Attributes:
        pair: The job's code and log files.
        given: The columns it was given for tables it reads.
        job: The job.
        resolver: The resolver of its log and macros.
        yields: What it adds to the estate's parse.
        edges: Its hops.
        table_edges: Its table lineage.
        flags: Its Flags.
        trail: Its trail for the Gaps.
        passwords: The passwords read from its code.
        stated: The columns DI code states.
    """

    pair: JobPair
    given: Shapes
    job: Job
    resolver: LogResolver
    yields: JobYield
    edges: list[LineageChain] = field(default_factory=list)
    table_edges: list[TableLineage] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)
    trail: JobTrail = field(default_factory=JobTrail)
    passwords: KnownPasswords = field(
        default_factory=lambda: KnownPasswords("")
    )
    stated: list[Column] = field(default_factory=list)  # DI code's facts


def _keep_column_counts(job_run: JobRun) -> None:
    """The log's column counts for the Gaps.

    A count clears a doubt only where the log has the steps of the code and
    runs no other code.

    Args:
        job_run: The job's run; its trail takes the counts.
    """
    resolver, trail = job_run.resolver, job_run.trail
    for note in resolver.column_notes:
        library, _, name = note.table.rpartition(".")
        table = resolver.mint.table(library or "WORK", name)
        trail.counts.append((table.id, note.columns, note.appended))
    misfits = (FlagReason.STEP_COUNT_MISMATCH, FlagReason.STEP_DISAGREEMENT)
    trail.log_fits = bool(resolver.log_step_count()) and not any(
        f.reason in misfits for f in job_run.flags
    )


def _may_be_stored(written: str) -> bool:
    """Whether a table name with an unknown macro variable may be stored.

    One level holds a libref only if it is all a macro.

    Args:
        written: The name as written.

    Returns:
        Whether it may be a stored table's.
    """
    library, dot, _ = written.strip().rpartition(".")
    if not dot or not library.strip("."):
        return written.startswith("&")
    return "&" in library or library.upper() not in NOT_COMPARED


def _written_after(
    writes: list[StepWrite], path: str, line: int, why: str
) -> list[StepWrite]:
    """The first write to each table from `line` of the program `path` on.

    A write placed elsewhere, or in a macro, may run after it, so it counts.

    Args:
        writes: The writes of the job's trail.
        path: The program.
        line: The line to count from.
        why: What to say of each write.

    Returns:
        One write a table, saying `why`.
    """
    found: dict[str, StepWrite] = {}
    for write in writes:
        place = write.location
        if (
            not place
            or place.path != path
            or place.end_line >= line
            or "macro_" in write.step_name
        ):
            found.setdefault(write.table_id, replace(write, more=why))
    return list(found.values())


def _named_spans(block: Block, name: str) -> Iterator[Block]:
    """The block under `name`.

    Before it come the steps an `rsubmit` block runs, as `rsubmit_1.data_1`, so
    a line finds the step first.

    Args:
        block: The block.
        name: The name to give it.

    Yields:
        Each step, then the block.
    """
    if name.startswith("rsubmit_"):
        inner, start = _extract_inner(block.text)
        for step in _split_into_blocks(inner):
            if not step.name.startswith("globals_"):
                yield Block(
                    f"{name}.{step.name}",
                    step.text,
                    block.start + start + step.start,
                )
    yield Block(name, block.text, block.start)


def _blanked(text: str) -> str:
    """`text` as blanks, its lines kept.

    Args:
        text: The text.

    Returns:
        The blanks.
    """
    return re.sub(r"[^\n]", " ", text)


def _unnamed_outputs(
    mine: list[tuple[Block, int, str]], resolver: LogResolver, job_id: str
) -> list[Flag]:
    """A table a hash writes under a name that is not known.

    The user reader has no table to stub, so the step says so.

    Args:
        mine: The blocks the user reader owns, each with its position and name.
        resolver: The job's log resolver.
        job_id: The job.

    Returns:
        A Flag for each such table.
    """
    return [
        Flag(
            ref_id=step_ref(StepRef(job_id, position=position)),
            reason=FlagReason.HAND_WRITTEN_CODE,
            context=f"DATA step: {one.why}",
            snippet="",
        )
        for block, position, name in mine
        for _, text, _ in _named_spans(block, name)
        for one in hash_outputs(text, resolver)
        if one.table is None
    ]


@dataclass
class Answered:
    """What a person's answers put into the reading of jobs.

    Attributes:
        given: The values and columns given.
        answers: The answers as loaded.
        person_tables: Each table a person gave columns for, by job name.
        value_report: Written by reading: what became of each loop's count,
            by job.
        supplied: Written by reading: the writes a given count settles, the
            names written only because of it and what the answers say, by
            job.
    """

    given: given_answers.Given
    answers: list[dict]
    person_tables: set[tuple[str, tuple[str, str]]]
    value_report: dict[str, list[dict]]
    supplied: dict[str, tuple[list, set[str], str]]


class JobReader:
    """Reads one job pair into one JobRun.

    It sees the jobs before only through the `Earlier` view it is handed.
    What it writes outside the run: the job's WORK librefs, table ids and
    notes in the LibrefScope, the failures, the Library's per-job records
    and caches, and the two reports of `Answered`.
    """

    def __init__(
        self,
        *,
        scope: LibrefScope,
        shared: Library,
        extractors: list[StepExtractor],
        resolvers: Mapping[str, LogResolver],
        failures: Failures,
        meta_texts: Mapping[str, list[str]],
        code_dir: Path | None,
        log_dir: Path | None,
        export: dict[KnownTable, list[str]],
        staged: Collection[tuple[str, str]],
        answered: Answered,
    ) -> None:
        """Take what every job's reading needs.

        Args:
            scope: Decides which Table a libref and a name stand for.
            shared: The macro folders and `%include` files.
            extractors: The step extractors, in dispatch order.
            resolvers: The log resolver of each job read, filled by the
                caller.
            failures: The programs that failed.
            meta_texts: Each job's texts in the metadata.
            code_dir: The folder of the code; None where there is none.
            log_dir: The folder of the logs; None where there is none.
            export: The columns of the columns export, by table.
            staged: The keys of SCD2 loader targets, filled by the caller.
            answered: What a person's answers put into the reading.
        """
        self.code_dir = code_dir
        self.log_dir = log_dir
        self.given = answered.given
        self.failures = failures
        self._scope = scope
        self._shared = shared
        self._extractors = extractors
        self._resolvers = resolvers
        self._meta_texts = meta_texts
        self._export = export
        self._staged = staged
        self._answers = answered.answers
        self._person_tables = answered.person_tables
        self._value_report = answered.value_report
        self._supplied = answered.supplied

    def new_yield(self, earlier: Earlier) -> JobYield:
        """An empty yield, for a job that sees `earlier`.

        Args:
            earlier: What the job sees of the jobs before it.

        Returns:
            The yield.
        """
        return JobYield(JobRows(self._scope, self._resolvers, earlier))

    def read(
        self,
        pair: JobPair,
        given: Shapes,
        rewritten: Collection[tuple[str, str]],
        earlier: Earlier,
    ) -> JobRun:
        """Read one job. Its tables, columns and counts go in its run.

        Args:
            pair: The job's code and log files.
            given: The columns given for tables it reads.
            rewritten: The tables whose columns it declared itself.
            earlier: What it sees of the jobs before it.

        Returns:
            The job's run.
        """
        job_id = make_job_id(pair.name)
        # outside the guard: what a reading added before it failed stays
        yields = self.new_yield(earlier)
        if job_id not in self.failures:
            with self.failures.guard(
                job_id, relative_path(pair.code_path, self.code_dir)
            ):
                return self._read_job(pair, given, rewritten, yields)
        return self._failed_job(pair, yields)

    def _failed_job(self, pair: JobPair, yields: JobYield) -> JobRun:
        """A job of which only the tables it writes are known.

        Args:
            pair: The job's code and log files.
            yields: Takes what this reading adds.

        Returns:
            The job's run, with no hops.
        """
        job_id = make_job_id(pair.name)
        label, evidence = freshness.infer_from_name(pair.name)
        job = Job(
            id=job_id,
            name=pair.name,
            flow_id=None,
            frequency=Frequency(label) if label else None,
            frequency_evidence=evidence,
        )
        resolver = LogResolver(None)
        resolver.mint = self._scope.mint_for(job_id)
        # what an earlier reading of it left
        yields.failed, yields.code, yields.user_code = True, None, None
        job_run = JobRun(pair, {}, job, resolver, yields)
        text = ""
        with self.failures.guard(
            job_id, relative_path(pair.code_path, self.code_dir)
        ):
            text = pair.code_path.read_text(errors="replace")
            text = qualify(text)[0]
        self.lose_writes(
            job, job_run.trail, [text], resolver.mint, yields.rows
        )
        return job_run

    def lose_writes(
        self,
        job: Job,
        trail: JobTrail,
        texts: list[str],
        mint: TableMint,
        rows: Assembly,
    ) -> None:
        """Each table a failed program writes gets a Gap.

        Args:
            job: The job, which gains its outputs.
            trail: Takes the writes that were lost.
            texts: The failed program's code.
            mint: Mints the job's tables.
            rows: Takes the tables.
        """
        # the program is told as failed already, whatever this meets
        with self.failures.guard(job.id, job.name):
            tables, writes = lost_writes(
                self.failures[job.id], texts, mint, job.outputs
            )
            for table in tables:
                rows.add_table(table)
                if not is_temporary(table.libref):
                    job.outputs.add(table.id)
            trail.writes += writes

    def _lose_includes(self, job_run: JobRun, path: str) -> None:
        """A Gap for each `%include` that was not read.

        It covers the tables the files that fit it write, and, since what a
        file sets may steer the steps after it, the other tables written from
        there on. What such a file may write under a name that does not settle
        joins the job's unsettled writes.

        Args:
            job_run: The job's run; its trail takes the writes, its yields the
                unsettled ones.
            path: The job's program.

        Raises:
            OSError: A file that fits an `%include` cannot be read.
        """
        job, trail = job_run.job, job_run.trail
        unread = {
            (line, str(error)): (written, error)
            for (line, written), error in self._shared.not_read.items()
        }
        steps = list(trail.writes)
        for (line, why), (written, error) in unread.items():
            texts = error.code()
            call = written if written[:1] == "%" else f"%include {written}"
            job_run.yields.unsettled += unread_writes(
                job.id, line, call, texts
            )
            tables, writes = stubbed_writes(
                job.id, "program", texts, job_run.resolver.mint, set(), why
            )
            for table in tables:
                job_run.yields.rows.add_table(table)
                if not is_temporary(table.libref):
                    job.outputs.add(table.id)
            place = StatementLocation("file", line, line, path)
            trail.writes += [replace(w, location=place) for w in writes]
            in_step = any(
                h.said == why
                and h.location
                and h.location.start_line <= line <= h.location.end_line
                for h in trail.hidden
            )
            if not in_step:
                own = {w.table_id for w in writes}
                after = _written_after(steps, path, line, why)
                trail.unread += [w for w in after if w.table_id not in own]
        # one Gap a table, however often the statement stands
        trail.unread = list(
            {(w.table_id, w.more): w for w in trail.unread}.values()
        )

    def _read_job(
        self,
        pair: JobPair,
        given: Shapes,
        rewritten: Collection[tuple[str, str]],
        yields: JobYield,
    ) -> JobRun:
        """Read one job whose program did not fail to open.

        Args:
            pair: The job's code and log files.
            given: The columns given for tables it reads.
            rewritten: The tables whose columns it declared itself.
            yields: Takes what this reading adds.

        Returns:
            The job's run.

        Raises:
            OSError: The program cannot be read.
        """
        given_code = pair.code_path.read_text(errors="replace")
        qualifying, unsure = qualifications(given_code)
        code = edited(given_code, qualifying)
        others = self._shared.texts_used(code, pair.code_path.parent)
        aliases = work_librefs(code, others)
        self._scope.work_librefs[make_job_id(pair.name)] = aliases
        with read_as_work(aliases):
            return self._read_code(
                pair,
                given,
                given_code,
                code,
                qualifying,
                unsure,
                rewritten,
                yields,
            )

    def _read_code(
        self,
        pair: JobPair,
        given: Shapes,
        given_code: str,
        code: str,
        qualifying: Edits,
        unsure: bool,
        rewritten: Collection[tuple[str, str]],
        yields: JobYield,
    ) -> JobRun:
        """Read a job's code into its run.

        Args:
            pair: The job's code and log files.
            given: The columns given for tables it reads.
            given_code: The code as written.
            code: The code with its names qualified.
            qualifying: The edits that qualified it.
            unsure: Whether a qualification is in doubt.
            rewritten: The tables whose columns it declared itself.
            yields: Takes what this reading adds.

        Returns:
            The job's run.

        Raises:
            OSError: An included file cannot be read.
        """
        resolver = LogResolver(pair.log_path)
        resolver.load_code_macros(code)
        self._shared.by_name.clear()
        self._shared.not_read.clear()
        resolver.shared = self._code_reached(pair.code_path.parent)
        job = self._build_job(pair.name, code, resolver)
        resolver.mint = self._scope.mint_for(job.id)
        # after the mint, whose librefs name the tables
        resolver.shapes = KnownShapes(
            resolver.table_key,
            self.given.columns.get(job.id, {}),
            given,
            self._export,
            rewritten,
            [
                t
                for name, t in self._person_tables
                if name == pair.name.upper()
            ],
            self._staged,
        )
        job_run = JobRun(pair, given, job, resolver, yields)
        if unsure:
            job_run.flags.append(user_unread(job.id))
        elif code != given_code:
            yields.user_code = code
        naming = unnamed_table_edits(code)
        code = edited(code, naming)
        shared = self._shared.texts_used(code, pair.code_path.parent)
        resolver.supplied = self._shared.supplied([code, *shared])
        stating = [code, resolver.executed_code(), *shared]
        stating += self._shared.stated_by_name([code, *shared])
        stating += self._meta_texts.get(job.id, [])
        job_run.passwords = KnownPasswords.learn(
            stating, resolver.macro_values()
        )
        program = self._shared.unread().for_program(
            relative_path(pair.code_path, self.code_dir)
        )
        code, doubted_after = endsas.apply(code, program)
        source = ProgramText(
            code,
            relative_path(pair.code_path, self.code_dir),
            job_run.passwords,
            macros=resolver,
            written=given_code,
            edits=(qualifying, naming),
        )
        with passwords_in_force(source.passwords):
            self._harvest_headers(source, job.id, resolver.mint, job_run)
            self._supply(job.id, job.name, code, source.path, resolver)
            log = self._log_source(pair, source, resolver)
            self._extract_from_job(source, log, job_run, shared)
            if doubted_after is not None:
                endsas.doubt(
                    job_run.trail.writes, source.path, code, doubted_after
                )
            self.check_step_count(job.id, code, resolver, job_run.flags)
            _keep_column_counts(job_run)
            written = {e.target_table_id for e in job_run.table_edges}
            written |= {
                yields.rows.columns[e.mart_column_id].table_id
                for e in job_run.edges
            }
            # A job often reads its own target's highest key, or prints it.
            for text in (code, *shared):
                read, unread = self._read_only(
                    text, resolver, job.id, yields.rows
                )
                job.inputs |= read - written
                job_run.flags += [f for f in unread if f not in job_run.flags]
        for edge in job_run.edges:
            edge.transformation_logic = source.passwords.blank(
                edge.transformation_logic
            )
        self._lose_includes(job_run, source.path)
        job_run.flags += by_name_flags(
            job_run.edges, self._shared.by_name, yields.rows.statements
        )
        for flag in job_run.flags:
            flag.context = source.passwords.blank(flag.context)
            flag.snippet = source.passwords.blank(flag.snippet)
        blank_trail(job_run.trail, source.passwords)
        yields.code = gap_answers.JobCode(
            source, resolver, shared, pair.code_path
        )
        # The resolver lives to the end of the run; its places need not.
        resolver.reading = macro_text.Replay()
        return job_run

    def _code_reached(self, here: Path) -> macro_text.Shared:
        """The text of the files a program in `here` includes or calls.

        Those are the files it includes, and the macro-folder files it calls,
        with their comments blanked.

        Args:
            here: The program's folder.

        Returns:
            How to reach that text.
        """

        def read(path: Path | None) -> str | None:
            """The text of a file, comments blanked.

            Args:
                path: The file; None for none.

            Returns:
                The text; None where there is no file to read.
            """
            if path is None:
                return None
            try:
                return _strip_comments(path.read_text(errors="replace"))
            except OSError:
                return None

        def included(written: str) -> str | None:
            """The text of an `%include`d file.

            Args:
                written: The file as the statement writes it.

            Returns:
                The text; None where it cannot be read.
            """
            try:
                return read(self._shared.include_file(written, here))
            except (Unsupported, OSError):
                return None

        return macro_text.Shared(
            included,
            lambda name: read(self._shared.macro_file(name, True)),
        )

    def _supply(
        self,
        job_id: str,
        job: str,
        code: str,
        path: str,
        resolver: LogResolver,
    ) -> None:
        """Put the macro values a person gave for `job` into its run.

        Args:
            job_id: The job.
            job: The job's name.
            code: The job's code.
            path: The program's path as the Provenance states it.
            resolver: The job's log resolver, which takes the values.
        """
        resolver.answered = given = dict(self.given.values.get(job_id, {}))
        if not any("macro_variable" in a for a in self._answers):
            return
        library = self._shared.unread().for_program(path)
        writes = unsettled_writes(
            job_id, code, library, resolver.resolve, given
        )
        loops = [w for w in writes if w.counts]
        values, told = gap_answers.supply(self._answers, job, loops)
        self._value_report[job_id] = told
        if not values:
            return
        sources = [
            given_answers.said(self._answers[t["answer"] - 1])
            for t in told
            if t["state"] == "applied"
        ]
        values = {**given, **values}
        resolve = resolver.resolve
        left = {
            w.line
            for w in unsettled_writes(job_id, code, library, resolve, values)
        }
        before = settled_names(code, library, resolve, given)
        after = settled_names(code, library, resolve, values)
        # an answer counts only for what it lets the run draw
        drawn = [w for w in writes if w.line in after and w.line not in left]
        used = {name for w in drawn for name in w.counts}
        for each in told:
            name = each["macro_variable"]
            if each["state"] == "applied" and name not in used:
                each["state"] = "refused"
                each["why"] = "with it no table of the loop can be named"
        if not used:
            return
        resolver.answered = values
        self._supplied[job_id] = (
            drawn,
            set().union(*after.values()) - set().union(*before.values()),
            "; ".join(sources),
        )

    def _build_job(self, name: str, code: str, resolver: LogResolver) -> Job:
        """The Job of a program, its frequency from its name or its log.

        Args:
            name: The job's name.
            code: The job's code.
            resolver: The job's log resolver.

        Returns:
            The Job.
        """
        label, evidence = freshness.infer_from_name(name)
        log_label, log_evidence = freshness.infer_from_log_timestamps(
            resolver.run_timestamps()
        )
        evidence = evidence + log_evidence
        label = label or log_label

        return Job(
            id=make_job_id(name),
            name=name,
            flow_id=None,
            frequency=Frequency(label) if label else None,
            frequency_evidence=evidence,
        )

    def _read_only(
        self, code: str, resolver: LogResolver, job_id: str, rows: JobRows
    ) -> tuple[set[str], list[Flag]]:
        """The stored tables read by what writes none.

        Such as a report or a `select ... into :`, so no hop or table edge says
        the job reads them; and a flag for each it reads and cannot name.

        Args:
            code: The job's code.
            resolver: The job's log resolver.
            job_id: The job.
            rows: The job's rows.

        Returns:
            The ids of the tables read, and the Flags.
        """
        shown = blank_comments(code, statement_start=True)
        # A `;` in a string ends no statement.
        bare = _STRING.sub(lambda m: " " * len(m.group()), shown)
        found = set()
        flags: list[Flag] = []
        reading = []  # (where it starts, the code to take the tables of)
        for step in _WRITES_NONE.finditer(bare):
            text = shown[slice(*step.span())]
            words = step.group().lower().split(None, 2)
            if words[0] == "select":
                text = "proc sql; " + text
            elif words[0] == "data":
                for hashed in _HASH_DATASET.finditer(bare, *step.span()):
                    value = _WHOLE_LITERAL.match(shown, hashed.end())
                    literal = value and (value[1] or value[2] or "")
                    name = (literal or "").split("(")[0].strip()
                    if re.fullmatch(r"[\w&.]+", name):
                        one = f"data _null_; set {name};"
                        reading.append((step.start(), one))
                    else:
                        flags.append(
                            Flag(
                                ref_id=job_ref(job_id),
                                reason=FlagReason.HAND_WRITTEN_CODE,
                                context=(
                                    "a hash dataset: is not a literal table "
                                    "name; its table is not listed"
                                ),
                                snippet=cut(text, 200),
                            )
                        )
            # PROC COMPARE's `out=` changes neither table it compares.
            compares = words[:2] == ["proc", "compare"]
            reading.append((step.start(), text, compares))
        reading += [
            (step.start(), "data _null_; " + shown[slice(*step.span(1))])
            for step in _NEVER_SET.finditer(bare)
        ]
        for start, text, *compares in reading:
            seen = scan(tuple(split_statements("", text)))
            if (seen.writes or seen.unknown_writes) and not any(compares):
                continue
            if seen.unknown_reads:
                resolver.enter(shown[:start], text)
            names = [(library, name) for library, name, _ in seen.reads]
            for unknown in seen.unknown_reads:
                value, resolved = resolver.resolve(unknown.text)
                library, _, name = value.strip().rpartition(".")
                if resolved and re.fullmatch(r"\w+", name):
                    names.append((library, name))
                elif _may_be_stored(unknown.text):
                    flags.append(
                        Flag(
                            ref_id=job_ref(job_id),
                            reason=FlagReason.MACRO_UNRESOLVED,
                            context=f"input not listed: {unknown.text}",
                            snippet=cut(unknown.text, 200),
                        )
                    )
            for library, name in names:
                if (library or "WORK").upper() in NOT_COMPARED:
                    continue
                table = resolver.mint.table(library.upper(), name.upper())
                rows.add_table(table)
                found.add(table.id)
        return found, flags

    def check_step_count(
        self,
        job_id: str,
        code: str,
        resolver: LogResolver,
        flags: list[Flag],
    ) -> None:
        """Flag code-split steps that disagree with DATA/PROC log NOTEs.

        Args:
            job_id: The job.
            code: The job's code.
            resolver: The job's log resolver.
            flags: Takes the Flag.
        """
        log_steps = resolver.log_step_count()
        if not log_steps:
            return
        code_steps = sum(
            1
            for step_name, *_ in _split_into_blocks(code)
            if not step_name.startswith("globals")
        )
        if code_steps != log_steps:
            flags.append(
                Flag(
                    ref_id=job_ref(job_id),
                    reason=FlagReason.STEP_COUNT_MISMATCH,
                    context=(
                        f"parser split {code_steps} steps; "
                        f"log shows {log_steps}"
                    ),
                    snippet="",
                )
            )

    def _harvest_headers(
        self,
        source: ProgramText,
        job_id: str,
        mint: TableMint,
        job_run: JobRun,
    ) -> None:
        """DI boxed-header pre-pass on RAW code (headers are comments).

        Args:
            source: The program.
            job_id: The job.
            mint: Mints the job's tables.
            job_run: Takes what the headers state.
        """
        harvest = harvest_di_headers(source.code, job_id, mint)
        rows = job_run.yields.rows
        for region in harvest.regions:
            rows.mint_statements([region.draft], 0, source)
            span = region.draft.span
            job_run.yields.regions[
                (job_id, region.meta_id or region.step_name)
            ] = source.code[span.start : span.end]
        for t in harvest.tables:
            rows.note_meta_id(rows.add_table(t).id, t.meta_id)
        for c in harvest.columns:
            rows.keep_column(c)
        job_run.stated.extend(harvest.stated)
        job_run.trail.whole |= {
            mint.table(*key).id for key in stated_whole(source.code)
        }
        job_run.yields.declared += [
            replace(d, job=job_run.job.id) for d in harvest.declared
        ]
        job_run.table_edges.extend(harvest.table_edges)
        job_run.edges.extend(harvest.column_edges)
        job_run.flags.extend(harvest.flags)

    def _log_source(
        self, pair: JobPair, source: ProgramText, resolver: LogResolver
    ) -> ProgramText | None:
        """The code the log shows as run.

        Args:
            pair: The job's code and log files.
            source: The program.
            resolver: The job's log resolver.

        Returns:
            The executed code; None where the log shows none.
        """
        executed = resolver.executed_code()
        if not executed:
            return None
        qualifying, _ = qualifications(executed)
        return ProgramText(
            edited(executed, qualifying),
            pair.log_path.relative_to(self.log_dir).as_posix(),
            source.passwords,
            resolver.executed_line_numbers(),
            written=executed,
            edits=(qualifying,),
        )

    def _extract_from_job(
        self,
        source: ProgramText,
        log: ProgramText | None,
        job_run: JobRun,
        shared: list[str],
    ) -> None:
        """Read the program's blocks, then those its log shows as run.

        Args:
            source: The program.
            log: The executed code; None where there is none.
            job_run: Takes what is read.
            shared: The macro-folder and `%include` files the program uses.

        Raises:
            OSError: An included file cannot be read.
        """
        resolver, job_id = job_run.resolver, job_run.job.id
        yields = job_run.yields
        owner = Ownership(source.code)
        self.extract_blocks(
            source.code,
            resolver,
            job_id,
            job_run.edges,
            job_run.flags,
            source,
            owner=owner,
            table_sink=job_run.table_edges,
            trail=job_run.trail,
            yields=yields,
        )
        # the whole text, so that code a tool generated counts too; the
        # user reader adds what the macros it runs show
        job_run.trail.hashed |= may_be_hashed(
            tuple(split_statements(source.path, source.code))
        )
        if not owner.whole:
            mine, given = macro_call_steps(
                source.code,
                owner,
                {e.step_name for e in job_run.edges},
                self._shared,
                shared,
            )
            if mine:
                self._read_user_blocks(
                    source.code,
                    mine,
                    given,
                    resolver,
                    job_id,
                    job_run.edges,
                    job_run.flags,
                    source,
                    job_run.table_edges,
                    None,
                    job_run.trail,
                    yields,
                )
        library = self._shared.unread().for_program(source.path)
        yields.unsettled += unsettled_writes(
            job_id,
            source.code,
            library,
            resolver.resolve,
            self.given.values.get(job_id),
        )
        unseen = find_unread_calls(
            source.code,
            source.path,
            library,
            resolver,
            lambda libref: (
                self._scope.lookup(libref, job_id) is not None
                or libref.upper()
                in {t.libref.upper() for t in yields.rows.tables.values()}
            ),
            job_run.trail,
        )
        job_run.flags.extend(
            Flag(
                ref_id=f"job:{job_id}",
                reason=FlagReason.HAND_WRITTEN_CODE,
                context=context,
                snippet=snippet,
            )
            for context, snippet in unseen
        )
        if not owner.whole:
            job_run.flags.extend(
                Flag(
                    ref_id=f"job:{job_id}",
                    reason=FlagReason.HAND_WRITTEN_CODE,
                    context=context,
                    snippet="",
                )
                for context in missing_includes(
                    source.code,
                    owner.user_text(source.code),
                    job_run.pair.code_path.parent,
                    library,
                    resolver.resolve,
                )
            )
        readable_dropped(
            [source.code, *shared],
            job_run.pair.code_path.parent,
            library,
            job_run.trail,
        )

        if log:
            log = self._set_aside_wrapped(log, owner, job_run)
            log_edges: list[LineageChain] = []
            ran = JobTrail()
            self.extract_blocks(
                log.code,
                resolver,
                job_id,
                log_edges,
                None,
                owner=owner.for_executed(),
                log=log,
                trail=ran,
                yields=yields,
            )
            add_log_writes(
                ran,
                job_run.trail,
                resolver.executed_macros(),
                [source.code, *shared],
            )
            job_run.edges, flags = merge_log_edges(job_run.edges, log_edges)
            job_run.flags.extend(flags)
            self._drop_unused_log_statements(
                job_id, job_run.edges, yields.rows
            )

        # A constant UPDATE leaves a trail showing only the loaded value.
        loaded = {e.mart_column_id for e in job_run.edges}
        job_run.flags.extend(f for c, f in yields.if_loaded if c in loaded)
        yields.if_loaded.clear()

    def _set_aside_wrapped(
        self, log: ProgramText, owner: Ownership, job_run: JobRun
    ) -> ProgramText:
        """`log` without the steps a wrapped line broke.

        Such a step gives no Statement and no column hop, only its table
        lineage and a Flag: what is left of its text may read one column as
        another.

        Args:
            log: The executed code.
            owner: Which blocks the user reader owns.
            job_run: Takes the table lineage, the writes and the Flags.

        Returns:
            The executed code, those steps blanked.
        """
        resolver, job_id = job_run.resolver, job_run.job.id
        rows = job_run.yields.rows
        cut = resolver.wrapped_lines()
        clean = log.code
        for block in _split_into_blocks(log.code):
            start = block.start + len(block.text) - len(block.text.lstrip())
            end = block.start + len(block.text.rstrip())
            first = log.code.count("\n", 0, start)
            last = log.code.count("\n", 0, end)
            here = [i for i in cut if first <= i <= last]
            if not here or block.name.startswith("globals_"):
                continue
            clean = clean[:start] + _blanked(clean[start:end]) + clean[end:]
            # Read for its tables only: what it says of columns, to this
            # job or a later one, is not to be believed.
            scratch = LogResolver(None)
            scratch.mint = resolver.mint
            scratch.supplied = resolver.supplied
            known = set(rows.columns)
            edges: list[LineageChain] = []
            broken = JobTrail()
            self.extract_blocks(
                _blanked(log.code[:start]) + log.code[start:end],
                scratch,
                job_id,
                edges,
                None,
                owner=owner.for_executed(),
                trail=broken,
                yields=job_run.yields,
            )
            job_run.trail.writes += [
                StepWrite(
                    job_id,
                    block.name,
                    write.table_id,
                    write.sources,
                    more=f"the log {log.path} is wrapped at line "
                    f"{log.log_lines[here[0]]}, so the step was not read",
                    reason=GapReason.STEP_NOT_READ,
                    location=log.location(start, end),
                    wrapped=True,
                )
                for write in broken.writes
            ]
            targets = self._add_table_edges(edges, block.name, job_run)
            rows.discard(columns=set(rows.columns) - known)
            job_run.flags.append(
                Flag(
                    ref_id=table_ref(targets[0].id)
                    if targets
                    else job_ref(job_id),
                    reason=FlagReason.LOG_ONLY_PROVENANCE,
                    context=(
                        f"step {block.name} writing "
                        + (
                            ", ".join(f"{t.libref}.{t.name}" for t in targets)
                            or "an unread table"
                        )
                        + f": the log {log.path} is wrapped at line "
                        f"{log.log_lines[here[0]]}, so the step has no "
                        "Statement and the column hops only the log states "
                        "are not claimed; run with options linesize=max"
                    ),
                    snippet="",
                )
            )
        return replace(log, code=clean)

    def _add_table_edges(
        self,
        hops: list[LineageChain],
        step_name: str,
        job_run: JobRun,
    ) -> list[Table]:
        """The table lineage of `hops`.

        Args:
            hops: The hops.
            step_name: The step they are from.
            job_run: Takes the table lineage.

        Returns:
            The tables the hops write.
        """
        rows = job_run.yields.rows
        have = {
            (e.source_table_id, e.target_table_id) for e in job_run.table_edges
        }
        targets: dict[str, Table] = {}
        for hop in hops:
            source = rows.columns[hop.source_column_id].table_id
            target = rows.columns[hop.mart_column_id].table_id
            targets[target] = rows.tables[target]
            if (source, target) not in have:
                have.add((source, target))
                job_run.table_edges.append(
                    TableLineage(
                        id=table_lineage_id(source, target, step_name),
                        source_table_id=source,
                        target_table_id=target,
                        job_id=job_run.job.id,
                        step_name=step_name,
                        transform_type="",
                        evidence=Evidence.LOG_CONFIRMED,
                    )
                )
        return list(targets.values())

    def _drop_unused_log_statements(
        self, job_id: str, edges: list[LineageChain], rows: JobRows
    ) -> None:
        """Code won these hops: the log's copy must not raise alias Flags.

        Args:
            job_id: The job.
            edges: The hops that stand.
            rows: The job's rows.
        """
        used = {e.statement_id for e in edges}
        rows.discard(
            statements=[
                s.id
                for s in rows.statements.values()
                if s.job_id == job_id
                and s.location.kind == "log"
                and s.id not in used
            ]
        )

    def _included_steps(
        self,
        code: str,
        source: ProgramText,
        within: frozenset[Path],
        first_line: int,
        site: tuple[str, int] | None = None,
    ) -> Iterator[tuple[Path, ProgramText]]:
        """Each file `code` includes that holds steps of its own.

        Such a file is part of the program that includes it. One that only
        includes others gives those.

        Args:
            code: The code that includes.
            source: The program.
            within: The files being read.
            first_line: The program's line `code` starts at.
            site: The path and line of the outermost `%include`; None at the
                top.

        Yields:
            Each file's path and its code.
        """
        here = (self.code_dir / source.path).parent if self.code_dir else None
        for found in INCLUDED.finditer(code):
            written = found[2]
            # in the program's lines, whichever file includes this one
            at = site or (
                source.path,
                first_line + code.count("\n", 0, found.start()),
            )
            try:
                path = self._shared.include_file(written, here, at)
            except Ambiguous as error:
                self._shared.not_read[at[1], written] = error
                continue
            except Unsupported:
                continue
            try:
                text = path and path.read_text(errors="replace")
            except (Unsupported, OSError):
                continue
            if not text or path in within:
                continue
            included = replace(
                source, code=text, path=self._shown(path), edits=()
            )
            if any(
                not block.name.startswith(("globals_", "macro_"))
                for block in _split_into_blocks(text)
            ):
                yield path, included
            else:
                yield from self._included_steps(
                    _strip_comments(text), included, within | {path}, 1, at
                )

    def _drop_stale_reads(
        self,
        found: ExtractResult,
        stale: set[tuple[tuple[str, str], str]],
        step: StepRef,
        block: str,
        rows: JobRows,
    ) -> None:
        """Takes out the hops reading a column a sort in place handed on.

        The name was handed on before this step, and the step says so.

        Args:
            found: What was read from the step; changed in place.
            stale: Table key and column name of each name handed on.
            step: The step.
            block: The step's code.
            rows: The job's rows.
        """
        tables, columns = rows.overlaid(found.tables, found.columns)

        def read_stale(edge: LineageChain) -> bool:
            """Whether a hop reads a name that was handed on.

            Args:
                edge: The hop.

            Returns:
                Whether its source is such a name.
            """
            column = columns[edge.source_column_id]
            table = tables[column.table_id]
            key = (table.libref.upper(), table.name.upper())
            return (key, column.name.upper()) in stale

        gone = [e for e in found.lineage if read_stale(e)]
        if not gone:
            return
        for edges in (found.lineage, *(d.edges for d in found.statements)):
            edges[:] = [e for e in edges if e not in gone]
        names = {columns[e.source_column_id].name for e in gone}
        found.flags.append(
            Flag(
                ref_id=step_ref(step),
                reason=FlagReason.HAND_WRITTEN_CODE,
                context=(
                    "columns that traded names in place are not traced: "
                    f"{', '.join(sorted(names))}"
                ),
                snippet=cut(block, 200),
            )
        )

    def _place_chains(
        self, drafts: list[StatementDraft], source: ProgramText
    ) -> None:
        """Turns each hop's program lines into the file's or the log's.

        The passwords of the chain are blanked too.

        Each SAS statement is placed once, as a new object: the reader's keeps
        the program's lines.

        Args:
            drafts: The Statements of one program, with their hops.
            source: The program, its passwords and its log's lines.
        """

        def place(link: ChainStatement) -> ChainStatement:
            """One link, placed in the file or the log.

            Args:
                link: The link, at the program's lines.

            Returns:
                The link, placed and its passwords blanked.
            """
            at = link.location
            if at.path:
                at = replace(at, path=self._shown(at.path))
            elif source.log_lines is not None:
                at = replace(
                    at,
                    kind="log",
                    path=source.path,
                    start_line=source.log_lines[at.start_line - 1],
                    end_line=source.log_lines[at.end_line - 1],
                )
            else:
                at = replace(at, path=source.path)
            return ChainStatement(at, source.passwords.blank(link.text))

        edges = [e for draft in drafts for e in draft.edges]
        links = {id(k): k for e in edges for k in e.statement_chain}
        placed = {key: place(link) for key, link in links.items()}
        for edge in edges:
            edge.statement_chain = [
                placed[id(link)] for link in edge.statement_chain
            ]

    def _mint_pasted(
        self, draft: StatementDraft, source: ProgramText, rows: JobRows
    ) -> None:
        """The Statement of a step whose code is in an `%include`d file.

        Args:
            draft: The step's Statement draft.
            source: The program that includes the file.
            rows: The job's rows.

        Raises:
            OSError: The included file cannot be read.
        """
        path, first, last = draft.pasted
        lines = path.read_text(errors="replace").splitlines(keepends=True)
        start = sum(map(len, lines[: first - 1]))
        text = "".join(lines[first - 1 : last])
        span = Span(
            start + len(text) - len(text.lstrip()),
            start + len(text.rstrip()),
        )
        rows.mint_statements(
            [replace(draft, span=span)],
            0,
            replace(
                source, code="".join(lines), path=self._shown(path), edits=()
            ),
        )

    def _shown(self, path: Path) -> str:
        """An included file's path as the Provenance states it.

        Args:
            path: The file.

        Returns:
            The path below the code folder, else the file's name.
        """
        if self.code_dir and path.is_relative_to(self.code_dir):
            return path.relative_to(self.code_dir).as_posix()
        return path.name

    def extract_blocks(
        self,
        code: str,
        resolver: LogResolver,
        job_id: str,
        edge_sink: list[LineageChain],
        flag_sink: list[Flag] | None,
        source: ProgramText | None = None,
        *,
        owner: Ownership,
        table_sink: list[TableLineage] | None = None,
        log: ProgramText | None = None,
        trail: JobTrail,
        within: frozenset[Path] = frozenset(),
        yields: JobYield,
    ) -> None:
        """Read each block of a program or of its executed log code.

        Hops of a user %macro block carry none: macro handling is deferred.

        Args:
            code: The code to read.
            resolver: The job's log resolver.
            job_id: The job.
            edge_sink: Takes the hops.
            flag_sink: Takes the Flags; None to drop them.
            source: The file the code is from; None for executed log code,
                whose Statements are cut from `log`.
            owner: Which blocks the user reader owns.
            table_sink: Takes the table lineage; None to drop it.
            log: The executed log code; None where there is none.
            trail: Takes the trail for the Gaps.
            within: The `%include`d files being read.
            yields: Takes what this reading adds.

        Raises:
            OSError: An included file cannot be read.
        """
        rows = yields.rows
        stated = source or log
        # snippets are still cut from the program as written
        code, unmade = without_unmade(code)
        if flag_sink is not None:
            flag_sink.extend(_unmade_flags(unmade, job_id, flag_sink))
        blocks = _split_into_blocks(code)
        # Executed log code has no macro references left to read.
        runs = _strip_comments(code) if source is not None else ""
        mine: list[tuple[Block, int, str]] = []
        if flag_sink is not None:
            flag_sink.extend(unclosed_macro_flags(runs, job_id))
        for position, blk in enumerate(blocks, start=1):
            step_name, block = blk.name, blk.text
            step = StepRef(job_id, position=position)
            in_macro = _is_user_macro(step_name, block)
            if step_name.startswith("globals_"):
                resolver.apply_lets(block)
            owned = (
                owner.owns(block, blk.start)
                if source is not None
                else owner.owns_executed(block)
            )
            if owned:
                if runs:  # `&_OUTPUT` is this step's, not the last one's
                    resolver.enter(runs[: blk.start], block)
                note_hidden(
                    blk,
                    resolver,
                    step,
                    trail,
                    stated and stated.location,
                    rows,
                )
                mine.append(
                    (
                        blk,
                        position,
                        owner.region(block, blk.start) or step_name,
                    )
                )
                continue
            if source is not None and not in_macro:
                for path, included in self._included_steps(
                    runs[blk.start : blk.start + len(block)],
                    source,
                    within,
                    runs.count("\n", 0, blk.start) + 1,
                ):
                    self.extract_blocks(
                        included.code,
                        resolver,
                        job_id,
                        edge_sink,
                        flag_sink,
                        included,
                        owner=Ownership(included.code),
                        table_sink=table_sink,
                        trail=trail,
                        within=within | {path},
                        yields=yields,
                    )
            if runs and flag_sink is not None:
                resolver.enter(runs[: blk.start], block)
                flag_sink.extend(
                    unknown_target_flags(
                        runs[blk.start : blk.start + len(block)],
                        resolver,
                        step,
                    )
                )
            whole = ExtractResult()
            for extractor in self._extractors:
                if extractor.can_extract(block):
                    resolver.enter(runs[: blk.start], block)
                    stale = set(resolver.stale_columns)
                    found = read_or_flag(
                        extractor, block, resolver, step, step_name
                    )
                    if stale:
                        self._drop_stale_reads(found, stale, step, block, rows)
                    flag_doubted_names(
                        block,
                        resolver,
                        found,
                        *rows.overlaid(found.tables, found.columns),
                    )
                    whole.columns += found.columns
                    whole.outputs += found.outputs
                    whole.flags += found.flags
                    whole.doubted.update(found.doubted)
                    whole.unsure.update(found.unsure)
                    tables, columns, lineage, flags = found
                    mark_multi_source(lineage, flags)
                    rows.mark_written(t.id for t in found.outputs)
                    trail.dropped -= {c.id for c in columns}
                    trail.dropped |= found.dropped
                    if stated is not None and not in_macro:
                        written = {t.id for t in found.outputs}
                        rows.mint_statements(
                            found.statements,
                            blk.start,
                            stated,
                            [t.id for t in tables if t.id not in written],
                        )
                    for t in tables:
                        rows.add_table(t)
                    for c in columns:
                        saw(
                            c,
                            Source.LOG_BY_NAME,
                            resolver.datatype(c.name),
                            job=job_id,
                        )
                        rows.keep_column(c)
                    if in_macro:
                        for e in lineage:
                            e.no_statement_reason = (
                                NoStatementReason.MACRO_UNRESOLVED
                            )
                    kept = [
                        e
                        for e in lineage
                        if not rows.touches_scd2_scratch(e, resolver)
                    ]
                    edge_sink.extend(kept)
                    whole.lineage += kept
                    for e in lineage:
                        written = rows.tables[
                            rows.columns[e.mart_column_id].table_id
                        ]
                        resolver.drop_assumed((written.libref, written.name))
                    if flag_sink is not None:
                        flag_sink.extend(flags)
                    yields.if_loaded.extend(found.if_loaded)
            try:
                note_hidden(
                    blk,
                    resolver,
                    step,
                    trail,
                    stated and stated.location,
                    rows,
                )
            except Exception as error:
                if flag_sink is not None:
                    flag_sink.append(unread_flag(step, step_name, error))
            try:
                note_writes(
                    blk,
                    whole,
                    resolver,
                    step,
                    trail,
                    stated and stated.location,
                    rows,
                    code,
                )
            except Exception as error:
                if flag_sink is not None:
                    flag_sink.append(unread_flag(step, step_name, error))
        if mine:
            self._read_user_blocks(
                code,
                mine,
                owner,
                resolver,
                job_id,
                edge_sink,
                flag_sink,
                source,
                table_sink,
                log,
                trail,
                yields,
            )

    def _report_outputs(
        self,
        mine: list[tuple[Block, int, str]],
        resolver: LogResolver,
        job_id: str,
        source: ProgramText | None,
        trail: JobTrail,
        stopped: set[str],
        rows: JobRows,
    ) -> None:
        """A table that a PROC writes and no reading above saw.

        It is listed, and none of its columns are.

        Args:
            mine: The blocks the user reader owns, each with its position and
                name.
            resolver: The job's log resolver.
            job_id: The job.
            source: The file the code is from; for executed log code, the log.
            trail: Takes the trail for the Gaps.
            stopped: Ids of tables that need no listing.
            rows: The job's rows.
        """
        seen = stopped | {write.table_id for write in trail.writes}
        for b, _, block_name in mine:
            for name, text, start in _named_spans(b, block_name):
                for library, table in report_outputs(text):
                    target = resolver.mint.table(
                        library.upper(), table.upper()
                    )
                    if target.id in seen:
                        continue
                    rows.add_table(target)
                    rows.mark_written([target.id])
                    write = StepWrite(
                        job_id,
                        name,
                        target.id,
                        more="the procedure is not read for its columns",
                        reason=GapReason.STEP_NOT_READ,
                        location=source
                        and source.location(start, start + len(text.rstrip())),
                    )
                    trail.writes.append(write)

    def _read_user_blocks(
        self,
        code: str,
        mine: list[tuple[Block, int, str]],
        owner: Ownership,
        resolver: LogResolver,
        job_id: str,
        edge_sink: list[LineageChain],
        flag_sink: list[Flag] | None,
        source: ProgramText | None,
        table_sink: list[TableLineage] | None,
        log: ProgramText | None,
        trail: JobTrail,
        yields: JobYield,
    ) -> None:
        """The user reader's one pass over the blocks it owns.

        Args:
            code: The code the blocks are from.
            mine: The blocks the user reader owns, each with its position and
                name.
            owner: Which blocks the user reader owns.
            resolver: The job's log resolver.
            job_id: The job.
            edge_sink: Takes the hops.
            flag_sink: Takes the Flags; None to drop them.
            source: The file the code is from; None for executed log code.
            table_sink: Takes the table lineage; None to drop it.
            log: The executed log code; None where there is none.
            trail: Takes the trail for the Gaps.
            yields: Takes what this reading adds.

        Raises:
            OSError: An included file cannot be read.
        """
        rows = yields.rows
        spans = [
            (
                code.count("\n", 0, start) + 1,
                code.count("\n", 0, start + len(text)) + 1,
                name,
                position,
            )
            for b, position, block_name in mine
            for name, text, start in _named_spans(b, block_name)
        ]

        def locate(line: int) -> tuple[str, int | None]:
            """The step a line of the code is in.

            Args:
                line: The line.

            Returns:
                The step's name and position; `user` and None where it is in
                none.
            """
            for first, last, name, position in spans:
                if first <= line <= last:
                    return name, position
            return "user", None

        file = source.path if source else f"{job_id}.sas"
        library = self._shared.unread() if source else None
        if library:
            library.reads = file
        text = owner.user_text(code) if source else code
        stated = source or log
        stubs = StubReader(
            StubJob(resolver, job_id, stated, edge_sink, flag_sink, trail),
            code,
            rows,
            self._extractors,
        )
        found = read_user_code(
            text,
            file,
            code,
            library,
            resolver,
            job_id,
            locate,
            tuple(span.start for span, _ in owner.spans) if source else (),
            stops=stubs.stops,
            read_stub=stubs.read,
        )
        if flag_sink is not None:
            flag_sink.extend(_unnamed_outputs(mine, resolver, job_id))
        rows.mark_written(t.id for t in found.outputs)
        stubs.close_unfollowed(found.stubs)
        trail.placed |= found.placed
        trail.ran |= found.ran
        trail.partly |= found.partly
        trail.copied |= found.copied
        trail.hashed |= found.hashed
        yields.followed += found.followed
        yields.left += found.left
        for write, span in found.writes:
            if stated is not None:
                write.location = stated.location(span.start, span.end)
            trail.writes.append(write)
        self._report_outputs(
            mine, resolver, job_id, stated, trail, found.stopped, rows
        )
        for t in found.tables:
            rows.add_table(t)
        for c in found.columns:
            saw(
                c,
                Source.LOG_BY_NAME,
                resolver.datatype(c.name),
                job=job_id,
            )
            rows.keep_column(c)
        # The user reader comes last whatever the order of the steps, so a
        # column that both readers have to do with stays.
        trail.dropped -= {c.id for c in found.columns}
        trail.dropped |= found.dropped - {e.mart_column_id for e in edge_sink}
        rows.state_stored(found.stored, job_id)
        yields.declared += [replace(d, job=job_id) for d in found.declared]
        self._note_constant_updates(mine, resolver, job_id, yields)
        if stated is not None:
            self._place_chains(found.drafts, stated)
            rows.mint_statements(
                [d for d in found.drafts if d.pasted is None], 0, stated
            )
            for draft in found.drafts:
                if draft.pasted is not None:
                    self._mint_pasted(draft, stated, rows)
        mark_multi_source(found.edges, found.flags)
        edge_sink.extend(
            e
            for e in found.edges
            if not rows.touches_scd2_scratch(e, resolver)
        )
        for e in found.edges:
            written = rows.tables[rows.columns[e.mart_column_id].table_id]
            resolver.drop_assumed((written.libref, written.name))
        if table_sink is not None:
            table_sink.extend(found.table_edges)
        if flag_sink is not None:
            flag_sink.extend(found.flags)
            flag_sink.extend(
                Flag(
                    ref_id=step_ref(StepRef(job_id, position=position)),
                    reason=FlagReason.REMOTE_EXECUTION,
                    context="RSUBMIT: the code runs on a remote server",
                    snippet=cut(blk.text.strip(), 200),
                )
                for blk, position, _ in mine
                if blk.name.startswith("rsubmit_")
            )

    def _note_constant_updates(
        self,
        mine: list[tuple[Block, int, str]],
        resolver: LogResolver,
        job_id: str,
        yields: JobYield,
    ) -> None:
        """An UPDATE that sets a value with no source draws no hop.

        So the reader of User code says nothing of it: take the flag DI's SQL
        reader writes.

        Args:
            mine: The blocks the user reader owns, each with its position and
                name.
            resolver: The job's log resolver.
            job_id: The job.
            yields: Takes what this reading adds.
        """
        for blk, position, name in mine:
            if not _SQL_UPDATE.search(blk.text):
                continue
            step = StepRef(job_id, position=position)
            for extractor in self._extractors:
                if extractor.can_extract(blk.text):
                    found = read_or_flag(
                        extractor, blk.text, resolver, step, name
                    )
                    yields.if_loaded.extend(found.if_loaded)
