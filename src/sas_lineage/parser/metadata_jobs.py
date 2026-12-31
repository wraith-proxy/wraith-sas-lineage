"""The jobs of a metadata run: their tables, hops, Flows and Flags.

They come from FeatureMaps, stored code, and the Statements a log shows.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from sas_lineage.flag_refs import StepRef, job_ref, step_ref
from sas_lineage.ids import column_id as make_column_id
from sas_lineage.ids import flow_id as make_flow_id
from sas_lineage.ids import statement_id
from sas_lineage.ids import table_id as make_table_id
from sas_lineage.models import (
    Column,
    Evidence,
    Flag,
    FlagReason,
    Flow,
    Frequency,
    Job,
    LineageChain,
    MetadataRunMeta,
    Statement,
    StatementLocation,
    StepType,
    Table,
    Taking,
)
from sas_lineage.parser import freshness
from sas_lineage.parser.assembly import Assembly, ProgramText, alias_rows
from sas_lineage.parser.blocks import _split_into_blocks
from sas_lineage.parser.di_headers import io_query_aliases
from sas_lineage.parser.edge_merge import CustomUse, merge_metadata_edges
from sas_lineage.parser.failed_program import Failures
from sas_lineage.parser.gap_finder import JobTrail, blank_trail
from sas_lineage.parser.log_listing import echoed_source
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.metadata_run import ExistingJob, MetadataRun, MetaJob
from sas_lineage.parser.metadata_steps import (
    MetaColumn,
    MetaStep,
    MetaTable,
)
from sas_lineage.parser.ownership import Ownership
from sas_lineage.parser.table_identity import LibrefScope, TableMint
from sas_lineage.parser.user_reader import read_user_code
from sas_lineage.parser.walker import find_log
from sas_lineage.secrets import KnownPasswords, passwords_in_force
from sas_lineage.temporary import is_temporary
from sas_lineage.translator.shared import Library

_STEP_TYPES = {
    "Sort": StepType.PROC_SORT,
    "SCD Type 2 Loader": StepType.SCD2,
}


class BlockExtractor(Protocol):
    """Job reading's run over the blocks of one stretch of code.

    The metadata run hands its blocks to this, so that the user blocks and
    the DI blocks are read by the same rules as in job reading.
    """

    def __call__(
        self,
        code: str,
        resolver: LogResolver,
        job_id: str,
        edge_sink: list[LineageChain],
        flag_sink: list[Flag] | None,
        source: ProgramText | None = None,
        *,
        owner: Ownership,
        trail: JobTrail,
    ) -> None:
        """Read the blocks of `code`.

        Args:
            code: The code to read.
            resolver: The log resolver of the job.
            job_id: The job the code belongs to.
            edge_sink: The hops found, added to.
            flag_sink: The Flags found, added to; None where none are kept.
            source: The text its Statements are cut from; None for none.
            owner: Which blocks the user reader takes.
            trail: What the run leaves for the Gaps, added to.
        """


@dataclass(frozen=True)
class JobReading:
    """What the metadata run's jobs need from job reading.

    Attributes:
        extract_blocks: Reads the blocks of code.
        check_step_count: Flags steps that disagree with the log's notes,
            given the job id, code, log resolver and Flags to add to.
        lose_writes: Gives each table a failed program writes a Gap, given
            the job, its trail, its texts and its table mint.
    """

    extract_blocks: BlockExtractor
    check_step_count: Callable[[str, str, LogResolver, list[Flag]], None]
    lose_writes: Callable[[Job, JobTrail, list[str], TableMint], None]


@dataclass(frozen=True)
class JobsSoFar:
    """What is known of the jobs when the metadata run is added.

    Attributes:
        jobs: The jobs by id; added to and filled in.
        trails: Each job's trail for the Gaps; added to.
        failures: The programs that failed; added to.
        passwords: The passwords of each job read from code.
        meta_texts: Each job's texts in the metadata.
        regions: The `.sas` region of a job's step, by id or name.
    """

    jobs: dict[str, Job]
    trails: dict[str, JobTrail]
    failures: Failures
    passwords: Mapping[str, KnownPasswords]
    meta_texts: Mapping[str, list[str]]
    regions: Mapping[tuple[str, str], str]


class MetadataJobs:
    """Adds the jobs of the metadata run to what job reading found.

    Each job is taken as it is known so far, then its tables, hops and
    Flags are added from the metadata, and its Gaps are noted.
    """

    def __init__(
        self,
        assembly: Assembly,
        seen: JobsSoFar,
        reading: JobReading,
        scope: LibrefScope,
        shared: Library,
        log_dir: Path | None,
    ) -> None:
        """Take what the run's jobs are added to and read with.

        Args:
            assembly: Where tables, columns, Statements, hops and Flags go.
            seen: What is known of the jobs.
            reading: What is needed from job reading.
            scope: Mints each job's tables.
            shared: The code all jobs may reach.
            log_dir: The folder of the logs; None for none.
        """
        self._assembly = assembly
        self._seen = seen
        self._reading = reading
        self._scope = scope
        self._shared = shared
        self._log_dir = log_dir

    def add(
        self, run: MetadataRun, steps: dict[str, list[MetaStep]]
    ) -> tuple[list[Flow], MetadataRunMeta]:
        """Add each job of the run, then merge its hops with those held.

        Args:
            run: The metadata run.
            steps: The transform steps of each job, by its metadata id.

        Returns:
            The run's Flows, and what is told of the run itself.
        """
        meta_edges: list[LineageChain] = []
        custom_uses: list[CustomUse] = []
        for mj in run.jobs:
            job = self._seen.jobs.get(mj.id)
            has_code = job is not None
            if job is None:
                label, evidence = freshness.infer_from_name(mj.name)
                job = Job(
                    id=mj.id,
                    name=mj.name,
                    flow_id=None,
                    frequency=Frequency(label) if label else None,
                    frequency_evidence=evidence,
                )
                self._seen.jobs[job.id] = job
            job.meta_id = mj.meta_id
            job.folder_path = mj.folder_path
            existing = run.existing.get(mj.id)
            if existing:
                job.flow_names = list(existing.flow_names)
                job.flow_id = make_flow_id(existing.flow_names[0])
                job.triggers = existing.triggers
                files = self._job_files(mj, steps.get(mj.meta_id, []))
                job.inputs |= {
                    self._existing_table_id(lib, name, files, mj.id)
                    for lib, name in existing.inputs
                }
                job.outputs = {
                    self._existing_table_id(lib, name, files, mj.id)
                    for lib, name in existing.outputs
                }
            mine = steps.get(mj.meta_id, [])
            first = mj.id not in self._seen.failures
            with self._seen.failures.guard(mj.id, mj.name):
                known = self._seen.passwords.get(
                    mj.id
                ) or KnownPasswords.learn(self._seen.meta_texts.get(mj.id, []))
                meta_edges.extend(
                    self._metadata_edges(
                        mj.id, mine, existing, has_code, custom_uses, known
                    )
                )
            if first and mj.id in self._seen.failures:
                self._reading.lose_writes(
                    job,
                    self._seen.trails.setdefault(mj.id, JobTrail()),
                    [step.code for step in mine],
                    self._scope.mint_for(mj.id),
                )
        work = frozenset(
            c.id
            for c in self._assembly.columns.values()
            if is_temporary(self._assembly.tables[c.table_id].libref)
        )
        merged, flags = merge_metadata_edges(
            list(self._assembly.hops), meta_edges, custom_uses, work
        )
        self._assembly.replace_hops(merged)
        self._assembly.add_flags(flags)
        self._assembly.add_flags(run.flags)
        flows = [Flow(make_flow_id(n), n) for n in run.flow_names]
        return flows, MetadataRunMeta(
            run_id=run.run_id,
            extracted_at=run.extracted_at,
            existing_output_modified_at=run.existing_output_modified_at,
        )

    def _job_files(self, mj: MetaJob, steps: list[MetaStep]) -> dict[str, str]:
        """Existing-output file ids (by object name) -> path table ids.

        Args:
            mj: The job.
            steps: The job's transform steps.

        Returns:
            The id of each file's table, by the id its name alone gives.
        """
        files = {}
        for step in steps:
            for meta in [*step.sources, *step.targets]:
                if meta.is_file:
                    named = make_table_id("FILE", meta.name)
                    files[named] = self._assembly.file_row(meta, mj.id).id
        return files

    def _existing_table_id(
        self, libref: str, name: str, files: dict[str, str], job_id: str
    ) -> str:
        """The id of a table the existing output names.

        Args:
            libref: The libref as named.
            name: The table name.
            files: Path table ids of the job's flat files, by named id.
            job_id: The job that names the table.

        Returns:
            The file's path table id, else that of the table's row.
        """
        named = make_table_id(libref, name, job_id)
        return (
            files.get(named)
            or self._assembly.table_row(libref, name, job_id).id
        )

    def _metadata_edges(
        self,
        job_id: str,
        steps: list[MetaStep],
        existing: ExistingJob | None,
        has_code: bool,
        custom_uses: list[CustomUse],
        passwords: KnownPasswords,
    ) -> list[LineageChain]:
        """FeatureMaps as column edges; custom code only without a file.

        Args:
            job_id: The job the steps belong to.
            steps: The job's transform steps.
            existing: What the existing output says of the job; None for
                nothing.
            has_code: Whether the job has a code file.
            custom_uses: Added to, one for each Custom transform.
            passwords: The passwords to blank in what is kept.

        Returns:
            The hops of the job.
        """
        existing = existing or ExistingJob()
        edges: list[LineageChain] = []
        for step in steps:
            custom_targets: set[str] = set()
            first = len(edges)
            kind = _STEP_TYPES.get(step.transform_type, StepType.OTHER)
            if _is_proc_format(step.code):
                kind = StepType.PROC_FORMAT
            for fmap in step.maps:
                target = self._metadata_column(
                    fmap.target, job_id, existing.output_librefs, existing
                )
                if target is None:
                    continue
                custom_targets.add(target.id)
                for src in fmap.sources:
                    source = self._metadata_column(
                        src, job_id, existing.input_librefs, existing
                    )
                    if source is None:
                        continue
                    edges.append(
                        LineageChain(
                            id="",
                            mart_column_id=target.id,
                            source_column_id=source.id,
                            chain_order=1,
                            job_id=job_id,
                            step_name=step.name,
                            step_type=kind,
                            # Blanked before it is compared with the
                            # code, which is blanked already.
                            transformation_logic=passwords.blank(
                                fmap.expression
                            )
                            or fmap.target.name,
                            evidence=Evidence.METADATA_QUERY,
                            transform_type=step.transform_type or None,
                            how=None if fmap.expression else Taking.UNTOLD,
                        )
                    )
            if step.is_custom:
                custom_uses.append(
                    CustomUse(
                        job_id,
                        StepRef(job_id, meta_id=step.meta_id),
                        custom_targets,
                    )
                )
                if step.code and not has_code:
                    edges.extend(
                        self._custom_code_edges(
                            job_id, step, existing, passwords
                        )
                    )
                    self._mint_stored_code(
                        job_id, step, existing, edges[first:], passwords
                    )
                elif step.code:
                    self._check_code_source(job_id, step)
        if not has_code:
            self._adopt_log_statements(job_id, edges)
        return edges

    def _adopt_log_statements(
        self, job_id: str, edges: list[LineageChain]
    ) -> None:
        """Gives a job with no code file the Statements its log shows.

        A job with no deployed file still has the source its log shows: a
        hop the metadata states, and no stored code shows, takes the
        Statement of that source. The log adds no hop of its own.

        Args:
            job_id: The job with no code file.
            edges: The job's hops; those with no Statement may take one.
        """
        bare = [e for e in edges if e.statement_id is None]
        if not bare or self._log_dir is None:
            return
        name = self._seen.jobs[job_id].name
        folders = [self._log_dir, *sorted(self._log_dir.rglob("*/"))]
        found = [p for d in folders if (p := find_log(d / f"{name}.log"))]
        if len(found) > 1:
            # No job file says which folder is the job's.
            named = ", ".join(
                p.relative_to(self._log_dir).as_posix() for p in found
            )
            self._assembly.add_flag(
                Flag(
                    ref_id=job_ref(job_id),
                    reason=FlagReason.DUPLICATE_JOB_STEM,
                    context=f"logs for one job, none taken: {named}",
                    snippet="",
                )
            )
        if len(found) != 1:
            return
        path = found[0]
        resolver = LogResolver(path)
        echo = echoed_source(path.read_text(errors="replace"))
        code = echo.code
        if not echo.shown:
            return
        resolver.load_code_macros(code)
        resolver.mint = self._scope.mint_for(job_id)
        resolver.supplied = self._shared.supplied([code])
        passwords = KnownPasswords.learn(
            [echo.shown, *self._seen.meta_texts.get(job_id, [])],
            resolver.macro_values(),
        )
        source = ProgramText(
            code,
            path.relative_to(self._log_dir).as_posix(),
            passwords,
            echo.numbers,
            macros=resolver,
        )
        tables, columns = (
            set(self._assembly.tables),
            set(self._assembly.columns),
        )
        statements = set(self._assembly.statements)
        logged: list[LineageChain] = []
        with passwords_in_force(passwords):
            counted: list[Flag] = []
            self._reading.check_step_count(
                job_id, echo.shown, resolver, counted
            )
            self._assembly.add_flags(counted)
            self._reading.extract_blocks(
                code,
                resolver,
                job_id,
                logged,
                None,
                source,
                owner=Ownership(code),
                trail=JobTrail(),
            )
        by_pair = {
            (e.source_column_id, e.mart_column_id): e.statement_id
            for e in logged
            if e.statement_id is not None
        }
        for edge in bare:
            if ran := by_pair.get(
                (edge.source_column_id, edge.mart_column_id)
            ):
                edge.statement_id = ran
                edge.no_statement_reason = None
                statement = self._assembly.statements[ran]
                if statement.location.start_line not in echo.unrun:
                    edge.confirmed_by.add(Evidence.LOG_CONFIRMED)
        self._note_unnamed(job_id, bare, edges, logged)
        # Read for its Statements only: nothing else it names is kept.
        self._assembly.discard(
            statements=[
                ident
                for ident in set(self._assembly.statements) - statements
                if not any(e.statement_id == ident for e in bare)
            ],
            columns=set(self._assembly.columns) - columns,
            tables=set(self._assembly.tables) - tables,
        )

    def _note_unnamed(
        self,
        job_id: str,
        bare: list[LineageChain],
        edges: list[LineageChain],
        logged: list[LineageChain],
    ) -> None:
        """Notes Gaps for tables that a log Statement reads but no hop draws.

        Each table that a Statement taken from the log reads, and that its
        step draws no hop from, is kept on the job's trail for the Gaps.

        Args:
            job_id: The job.
            bare: The hops that had no Statement before the log was read.
            edges: All the job's hops from the metadata.
            logged: The hops of the log, not kept.
        """
        tables, columns = self._assembly.tables, self._assembly.columns

        def table_of(column_id: str) -> str:
            """The id of the table a column belongs to.

            Args:
                column_id: The id of the column.

            Returns:
                The id of its table.
            """
            return columns[column_id].table_id

        feeds: dict[str, set[str]] = {}
        for hop in logged:
            feeds.setdefault(table_of(hop.mart_column_id), set()).add(
                table_of(hop.source_column_id)
            )

        def covered(ident: str, drawn: set[str], seen: set[str]) -> bool:
            """Whether a table is drawn from, or is fed only by drawn tables.

            Only WORK tables are followed back through the tables that feed
            them. A table is seen once, so a loop of feeds ends.

            Args:
                ident: The id of the table.
                drawn: The ids of the tables the step draws hops from.
                seen: The WORK tables followed already; added to.

            Returns:
                True when the table is covered.
            """
            if ident in drawn:
                return True
            if tables[ident].libref.upper() != "WORK" or ident in seen:
                return False
            seen.add(ident)
            return bool(feeds.get(ident)) and all(
                covered(s, drawn, seen) for s in feeds[ident]
            )

        for edge in bare:
            if edge.statement_id is None:
                continue
            target = table_of(edge.mart_column_id)
            drawn = {
                table_of(e.source_column_id)
                for e in edges
                if e.step_name == edge.step_name
                and table_of(e.mart_column_id) == target
            }
            unnamed = {
                f"{tables[t].libref}.{tables[t].name}"
                for t in self._assembly.reads_of(edge.statement_id)
                if t != target and not covered(t, drawn, set())
            }
            if unnamed:
                self._seen.trails.setdefault(job_id, JobTrail()).unnamed[
                    (edge.step_name, target)
                ] = sorted(unnamed)

    def _check_code_source(self, job_id: str, step: MetaStep) -> None:
        """Flag a step whose stored code is not the `.sas` file's region.

        Args:
            job_id: The job the step belongs to.
            step: A Custom transform with stored code.
        """
        region = self._seen.regions.get(
            (job_id, step.meta_id)
        ) or self._seen.regions.get((job_id, step.name))
        if region is not None and _squash(region) != _squash(step.code):
            self._assembly.add_flag(
                Flag(
                    ref_id=step_ref(StepRef(job_id, meta_id=step.meta_id)),
                    reason=FlagReason.CODE_SOURCE_MISMATCH,
                    context=(
                        f"step {step.name}: the .sas file and the stored "
                        "metadata code differ; the .sas text is used"
                    ),
                    snippet="",
                )
            )

    def _mint_stored_code(
        self,
        job_id: str,
        step: MetaStep,
        existing: ExistingJob,
        edges: list[LineageChain],
        passwords: KnownPasswords,
    ) -> None:
        """The step's stored code is the Statement of all its hops.

        Lines count within the stored text itself: the `_INPUT`/`_OUTPUT`
        assignments the code run prepends are Query aliases, not text.

        Args:
            job_id: The job the step belongs to.
            step: A Custom transform with stored code.
            existing: What the existing output says of the job.
            edges: The step's hops.
            passwords: The passwords to blank in the text.
        """
        text = passwords.blank(step.code.strip())
        # Counted in the code as written: blanking can change its first word.
        lead = len(step.code) - len(step.code.lstrip())
        start_line = step.code.count("\n", 0, lead) + 1
        sid = statement_id(job_id, step.meta_id, start_line, text)
        tables = {
            side: [
                t
                for m in metas
                if (t := self._metadata_table(m, job_id, librefs, existing))
            ]
            for side, metas, librefs in (
                ("in", step.sources, existing.input_librefs),
                ("out", step.targets, existing.output_librefs),
            )
        }
        self._assembly.add_statement(
            Statement(
                id=sid,
                job_id=job_id,
                text=text,
                location=StatementLocation(
                    kind="metadata",
                    metadata_object_id=step.meta_id,
                    start_line=start_line,
                    end_line=start_line + text.count("\n"),
                ),
                query_aliases=alias_rows(
                    io_query_aliases(tables["in"], tables["out"])
                ),
            ),
        )
        for edge in edges:
            edge.statement_id = sid

    def _metadata_column(
        self,
        col: MetaColumn,
        job_id: str,
        librefs: dict[str, str],
        existing: ExistingJob,
    ) -> Column | None:
        """The column a metadata column stands for, added if new.

        Args:
            col: The column as metadata has it.
            job_id: The job that names it.
            librefs: The libref of each table name on this side of the job.
            existing: What the existing output says of the job.

        Returns:
            The column held; None where its table has no libref.
        """
        table = self._metadata_table(col.table, job_id, librefs, existing)
        if table is None:
            return None
        column = Column(
            id=make_column_id(table.id, col.name),
            table_id=table.id,
            name=col.name,
            layer=table.layer,
            data_type="UNKNOWN",
            nullable=True,
        )
        return self._assembly.keep_column(column)

    def _metadata_table(
        self,
        meta: MetaTable | None,
        job_id: str,
        librefs: dict[str, str],
        existing: ExistingJob,
    ) -> Table | None:
        """The table a metadata table stands for, added if new.

        Args:
            meta: The table as metadata has it; None for none.
            job_id: The job that names it.
            librefs: The libref of each table name on this side of the job.
            existing: What the existing output says of the job.

        Returns:
            The table; None, with a Flag, when its libref cannot be found.
        """
        if meta is None:
            return None
        if meta.is_work:
            libref = "WORK"
        elif meta.is_file:
            return self._assembly.file_row(meta, job_id)
        else:
            other = (
                existing.input_librefs
                if librefs is existing.output_librefs
                else existing.output_librefs
            )
            name = meta.name.upper()
            libref = librefs.get(name) or other.get(name, "")
            if not libref:
                self._assembly.add_flag(
                    Flag(
                        ref_id=job_ref(job_id),
                        reason=FlagReason.UNRESOLVED_LIBREF,
                        context=(
                            f"no libref for metadata table {meta.name}; "
                            "its column edges are skipped"
                        ),
                        snippet="",
                    )
                )
                return None
        table = self._assembly.table_row(libref, meta.name, job_id)
        if table.meta_id is None:
            table.meta_id = meta.meta_id
        return table

    def _custom_code_edges(
        self,
        job_id: str,
        step: MetaStep,
        existing: ExistingJob,
        passwords: KnownPasswords,
    ) -> list[LineageChain]:
        """Run a custom transform's StoredText as that step's code.

        Args:
            job_id: The job the step belongs to.
            step: A Custom transform with stored code.
            existing: What the existing output says of the job.
            passwords: The passwords to blank in what is kept.

        Returns:
            The hops of the code; none where a side has no table.
        """
        src = self._metadata_table(
            step.sources[0] if step.sources else None,
            job_id,
            existing.input_librefs,
            existing,
        )
        tgt = self._metadata_table(
            step.targets[0] if step.targets else None,
            job_id,
            existing.output_librefs,
            existing,
        )
        if src is None or tgt is None:
            return []
        code = (
            f"%let _INPUT = {src.libref}.{src.name};\n"
            f"%let _OUTPUT = {tgt.libref}.{tgt.name};\n{step.code}"
        )
        resolver = LogResolver(None)
        resolver.mint = self._scope.mint_for(job_id)
        resolver.supplied = self._shared.supplied([code])
        edges: list[LineageChain] = []
        trail = JobTrail()
        with passwords_in_force(passwords):
            self._reading.extract_blocks(
                code,
                resolver,
                job_id,
                edges,
                None,
                owner=Ownership.nothing(),
                trail=trail,
            )
            self._assembly.state_stored(
                read_user_code(
                    code,
                    step.name,
                    code,
                    None,
                    resolver,
                    job_id,
                    lambda _: (step.name, None),
                ).stored,
                job_id,
            )
        blank_trail(trail, passwords)
        for write in trail.writes:
            write.step_name = step.name
            write.location = StatementLocation(
                "metadata",
                1,
                step.code.count("\n") + 1,
                metadata_object_id=step.meta_id,
            )
        self._seen.trails.setdefault(job_id, JobTrail()).writes += trail.writes
        for e in edges:
            inside = e.step_name.partition(".")[2]
            remote = e.step_type == StepType.RSUBMIT and inside
            e.step_name = f"{step.name}.{inside}" if remote else step.name
            e.transform_type = step.transform_type
            e.transformation_logic = passwords.blank(e.transformation_logic)
        return edges


def _is_proc_format(code: str) -> bool:
    """Whether PROC FORMAT is the only step the code runs.

    Args:
        code: The stored code of a step.

    Returns:
        True when every step of the code is a PROC FORMAT.
    """
    kinds = {
        step.name.rsplit("_", 1)[0]
        for step in _split_into_blocks(code)
        if not step.name.startswith("globals_")
    }
    return kinds == {"FORMAT"}


def _squash(text: str) -> str:
    """The text with each run of whitespace made one space.

    Args:
        text: The text to squash.

    Returns:
        The text, with no leading or trailing whitespace.
    """
    return " ".join(text.split())
