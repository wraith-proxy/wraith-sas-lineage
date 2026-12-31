"""ProvenanceBuilder: orchestrates Walker + extractors into a Provenance.

Walks the code and logs, runs the extractors over each job, and folds the
results into one Provenance. Keeping that in one place means every reader
sees the same Statement chains.

Usage:
    builder = ProvenanceBuilder(code_dir, log_dir, estate="acme-sales")
    provenance = builder.build()
    provenance.to_json()
"""

from __future__ import annotations

import datetime
import re
from collections import Counter
from collections.abc import (
    Collection,
    Iterator,
    Mapping,
    Sequence,
    Set,
)
from contextlib import contextmanager
from pathlib import Path

from sas_lineage import __version__
from sas_lineage.flag_refs import (
    edge_ref,
    job_ref,
    table_ref,
)
from sas_lineage.ids import (
    column_id as make_column_id,
)
from sas_lineage.ids import (
    job_id as make_job_id,
)
from sas_lineage.ids import (
    table_id as make_table_id,
)
from sas_lineage.models import (
    Column,
    Evidence,
    Flag,
    FlagReason,
    Flow,
    Job,
    LineageChain,
    MetadataRunMeta,
    Provenance,
    ProvenanceMeta,
    QualityRule,
    ReconciliationResult,
    Statement,
    Table,
    TableLineage,
)
from sas_lineage.parser import (
    columns_export,
    constraints,
    descriptions,
    family_members,
    gap_answers,
    given_answers,
    grain,
    inheritance,
)
from sas_lineage.parser import flow_inventory as inventories
from sas_lineage.parser.assembly import (
    Assembly,
    ProgramText,
)
from sas_lineage.parser.blocks import (
    _split_into_blocks,
)
from sas_lineage.parser.column_types import Source, saw, settle
from sas_lineage.parser.edge_merge import (
    fold_flags,
    reconcile_declared_edges,
    resolve_temporary_tables,
    stitch_chains,
)
from sas_lineage.parser.exports import exported_tables
from sas_lineage.parser.extractor import (
    StepExtractor,
)
from sas_lineage.parser.extractors.libname import LibnameExtractor
from sas_lineage.parser.failed_program import (
    Failures,
)
from sas_lineage.parser.flow_inventory import load_inventory
from sas_lineage.parser.gap_finder import (
    GapFinder,
    JobTrail,
)
from sas_lineage.parser.job_reading import (
    Answered,
    JobReader,
    JobRun,
    JobYield,
    Shapes,
    user_unread,
)
from sas_lineage.parser.known_shape import Table as KnownTable
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.metadata_jobs import (
    JobReading,
    JobsSoFar,
    MetadataJobs,
)
from sas_lineage.parser.metadata_run import (
    MetaJob,
    load_run,
)
from sas_lineage.parser.metadata_steps import (
    MetaFacts,
    MetaStep,
    read_steps,
    read_table_columns,
    read_table_descriptions,
)
from sas_lineage.parser.ownership import Ownership
from sas_lineage.parser.stand_in_gate import spelled_gaps, without_stand_ins
from sas_lineage.parser.table_identity import (
    LibrefScope,
    TableMint,
    find_libref_aliases,
)
from sas_lineage.parser.unsettled_names import (
    UnsettledWrite,
)
from sas_lineage.parser.walker import (
    JobPair,
    duplicate_jobs,
    relative_path,
    walk_pairs,
)
from sas_lineage.secrets import (
    KnownPasswords,
)
from sas_lineage.temporary import is_temporary
from sas_lineage.translator.shared import Library


class ProvenanceBuilder:
    """Orchestrate extractors over a SAS code dir into a Provenance."""

    def __init__(
        self,
        code_dir: Path | None,
        log_dir: Path | None,
        estate: str,
        scope: LibrefScope | None = None,
        metadata_run: Path | None = None,
        flow_inventory: Path | None = None,
        macro_dirs: tuple[Path, ...] = (),
        columns_file: Path | None = None,
    ) -> None:
        """Set up an empty builder for one estate.

        The extractors are added later with register, so a builder starts
        with none and only the ones registered are run.

        Args:
            code_dir: Folder of SAS code, or None when there is none.
            log_dir: Folder of SAS logs, or None when there is none.
            estate: Name of the estate the output describes.
            scope: Libref scope for the tables, or None for an empty one.
            metadata_run: Metadata run export, or None.
            flow_inventory: Flow inventory file, or None.
            macro_dirs: Folders holding macro definitions.
            columns_file: Columns export file, or None.
        """
        self.gap_answers: Path | None = None
        self.answer_report: list[dict] = []
        self._answers: list[dict] = []
        self.given = given_answers.Given()
        self._person_tables: set[tuple[str, tuple[str, str]]] = set()
        # by job, as a job may be read more than once
        self._value_report: dict[str, list[dict]] = {}
        # job -> the writes a given count settles, the names written only
        # because of it, and what the answers say
        self._supplied: dict[str, tuple[list, set[str], str]] = {}
        self.gaps_found: list = []
        self.failures = Failures()
        self._job_code: dict[str, gap_answers.JobCode] = {}
        self.code_dir = code_dir
        self.macro_dirs = tuple(macro_dirs)
        # One for all jobs, so the macro folders are indexed once.
        self._shared = Library(self.code_dir, self.macro_dirs)
        self.log_dir = log_dir
        self.metadata_run = metadata_run
        self.columns_file = columns_file
        self._export: dict[KnownTable, list[str]] = {}
        self._staged: dict[tuple[str, str], str] = {}
        self._export_columns: dict[
            KnownTable, dict[str, columns_export.ExportedColumn]
        ] = {}
        self.flow_inventory = flow_inventory
        self.inventory_report: dict | None = None
        # hand-written DATA steps: followed, and why the others were not
        self.followed_steps = 0
        self.left_steps: Counter[str] = Counter()
        self.estate = estate
        self._extractors: list[StepExtractor] = []
        self._scope = scope or LibrefScope()

        self._user_library_jobs: dict[str, str] = {}
        self._resolvers: dict[str, LogResolver] = {}
        self._jobs: dict[str, Job] = {}
        self._regions: dict[tuple[str, str], str] = {}
        self._quality_rules: list[QualityRule] = []
        self._trails: dict[str, JobTrail] = {}
        self._assembly = Assembly(self._scope, self._resolvers)
        self.row_counts: dict[str, int] = {}
        self._unsettled: list[UnsettledWrite] = []
        self.unread_writes: list[UnsettledWrite] = []

    @classmethod
    def with_default_extractors(
        cls,
        code_dir: Path | None,
        log_dir: Path | None,
        estate: str,
        metadata_run: Path | None = None,
        flow_inventory: Path | None = None,
        macro_dirs: tuple[Path, ...] = (),
        columns_file: Path | None = None,
    ) -> ProvenanceBuilder:
        """A builder with every shipped extractor, in dispatch order.

        Dispatch order matters: an earlier extractor claims a step before a
        later one can see it, so the order is fixed here and not left to
        the caller.

        Args:
            code_dir: Folder of SAS code, or None when there is none.
            log_dir: Folder of SAS logs, or None when there is none.
            estate: Name of the estate the output describes.
            metadata_run: Metadata run export, or None.
            flow_inventory: Flow inventory file, or None.
            macro_dirs: Folders holding macro definitions.
            columns_file: Columns export file, or None.

        Returns:
            A builder with all the shipped extractors registered.
        """
        from sas_lineage.parser.extractors.data_step import DataStepExtractor
        from sas_lineage.parser.extractors.file_reader import (
            FileReaderExtractor,
        )
        from sas_lineage.parser.extractors.macro_call import MacroCallExtractor
        from sas_lineage.parser.extractors.proc_append import (
            ProcAppendExtractor,
        )
        from sas_lineage.parser.extractors.proc_generic import (
            GenericProcExtractor,
        )
        from sas_lineage.parser.extractors.proc_sort import ProcSortExtractor
        from sas_lineage.parser.extractors.proc_sql import ProcSqlExtractor
        from sas_lineage.parser.extractors.rsubmit import RsubmitExtractor
        from sas_lineage.parser.extractors.scd2 import Scd2Extractor
        from sas_lineage.parser.extractors.skg import SurrogateKeyExtractor

        builder = cls(
            code_dir,
            log_dir,
            estate=estate,
            metadata_run=metadata_run,
            flow_inventory=flow_inventory,
            macro_dirs=macro_dirs,
            columns_file=columns_file,
        )
        for extractor in (
            FileReaderExtractor(),
            SurrogateKeyExtractor(),
            DataStepExtractor(),
            ProcSqlExtractor(),
            ProcAppendExtractor(),
            ProcSortExtractor(),
            GenericProcExtractor(),
            RsubmitExtractor(),
            Scd2Extractor(),
            MacroCallExtractor(),
        ):
            builder.register(extractor)
        return builder

    def register(self, extractor: StepExtractor) -> None:
        """Add an extractor to the end of the dispatch order.

        Args:
            extractor: The extractor to run on each step after the ones
                already registered.
        """
        self._extractors.append(extractor)

    @property
    def _tables(self) -> Mapping[str, Table]:
        """Read-only: the tables of the Assembly.

        Returns:
            What `Assembly.tables` gives.
        """
        return self._assembly.tables

    @property
    def _columns(self) -> Mapping[str, Column]:
        """Read-only: the columns of the Assembly.

        Returns:
            What `Assembly.columns` gives.
        """
        return self._assembly.columns

    @property
    def _statements(self) -> Mapping[str, Statement]:
        """Read-only: the Statements of the Assembly.

        Returns:
            What `Assembly.statements` gives.
        """
        return self._assembly.statements

    @property
    def _edges(self) -> Sequence[LineageChain]:
        """Read-only: the hops of the Assembly.

        Returns:
            What `Assembly.hops` gives.
        """
        return self._assembly.hops

    @property
    def _table_edges(self) -> Sequence[TableLineage]:
        """Read-only: the table lineage of the Assembly.

        Returns:
            What `Assembly.table_lineage` gives.
        """
        return self._assembly.table_lineage

    @property
    def _written(self) -> Set[str]:
        """Read-only: the written tables of the Assembly.

        Returns:
            What `Assembly.written` gives.
        """
        return self._assembly.written

    @property
    def _flags(self) -> Sequence[Flag]:
        """Read-only: the Flags of the Assembly.

        Returns:
            What `Assembly.flags` gives.
        """
        return self._assembly.flags

    @property
    def step_edges(self) -> Sequence[LineageChain]:
        """Column hops as extracted, one per step, before stitching.

        Returns:
            The hops as the extractors gave them.
        """
        return self._edges

    @property
    def assembly(self) -> Assembly:
        """The Provenance under construction.

        Returns:
            The Assembly of this run.
        """
        return self._assembly

    @property
    def run_code(self) -> gap_answers.RunCode:
        """The jobs of this run and the code behind them.

        Returns:
            A view of them, not to be changed by the reader.
        """
        return gap_answers.RunCode(
            self._jobs,
            self._job_code,
            self._resolvers,
            self.code_dir,
            self.macro_dirs,
        )

    def build(self) -> Provenance:
        """Run every job and return the Provenance of the estate.

        Jobs are read first, then the metadata, flows and gap answers are
        folded in. Gaps are found after the hops are stitched, so they see
        the final chains.

        Returns:
            The Provenance of this run.
        """
        self._flows: list[Flow] = []
        self._declared: list[constraints.Declared] = []
        self._run_meta: MetadataRunMeta | None = None
        pairs = (
            list(walk_pairs(self.code_dir, self.log_dir))
            if self.code_dir
            else []
        )
        run = load_run(self.metadata_run) if self.metadata_run else None
        steps = read_steps(self.metadata_run) if run else {}
        self._meta_texts = self._job_texts(run.jobs, steps) if run else {}
        self._passwords: dict[str, KnownPasswords] = {}
        if self.columns_file:
            self._export, self._export_columns = columns_export.load(
                self.columns_file
            )
        inventory = (
            load_inventory(self.flow_inventory)
            if self.flow_inventory
            else None
        )
        self._flag_duplicate_jobs(pairs)
        for lib in run.libraries if run else []:
            self._scope.add_metadata_library(lib)
        self._scope_phase(pairs)

        if self.gap_answers:
            self._answers = gap_answers.load(self.gap_answers)
            self._person_tables = given_answers.columns_for(self._answers)
            self.given = given_answers.give(self._answers, self._reading)

        self._reader = JobReader(
            scope=self._scope,
            shared=self._shared,
            extractors=self._extractors,
            resolvers=self._resolvers,
            failures=self.failures,
            meta_texts=self._meta_texts,
            code_dir=self.code_dir,
            log_dir=self.log_dir,
            export=self._export,
            staged=self._staged,
            answered=Answered(
                self.given,
                self._answers,
                self._person_tables,
                self._value_report,
                self._supplied,
            ),
        )

        stated: list[Column] = []
        for job_run in self._run_jobs(pairs):
            stated.extend(job_run.stated)
            self._jobs[job_run.job.id] = job_run.job
            self._resolvers[job_run.job.id] = job_run.resolver
            self._assembly.add_table_lineage(job_run.table_edges)
            self._assembly.add_hops(job_run.edges)
            self._assembly.add_flags(job_run.flags)
            self._assembly.add_flags(
                job_run.resolver.disagreements(job_run.job.id)
            )
            self._trails[job_run.job.id] = job_run.trail
            self._passwords[job_run.job.id] = job_run.passwords
            self.row_counts.update(job_run.resolver.row_counts())
        self._forget_dropped()

        if run:
            self._flows, self._run_meta = MetadataJobs(
                self._assembly,
                JobsSoFar(
                    self._jobs,
                    self._trails,
                    self.failures,
                    self._passwords,
                    self._meta_texts,
                    self._regions,
                ),
                JobReading(
                    self._extract_apart,
                    self._reader.check_step_count,
                    self._lose_writes_apart,
                ),
                self._scope,
                self._shared,
                self.log_dir,
            ).add(run, steps)
        if inventory:
            self.inventory_report = inventories.add_flows(
                inventory,
                self._assembly,
                self._jobs,
                self._flows,
                pairs,
                self.code_dir,
            )
            listed = inventories.add_tables(
                inventory, self._assembly, self._jobs, pairs
            )

        given_answers.mark_supplied(self._assembly, self._supplied)
        self._flag_scope_problems()
        aliases, alias_flags = find_libref_aliases(self._tables.values())
        self._assembly.add_flags(alias_flags)
        self._mark_exports()
        self._add_named_tables()
        unsettled = [
            write
            for write in self._unsettled
            if write not in self._supplied.get(write.job, ([], set(), ""))[0]
        ]
        targets = self._target_rows(unsettled)
        self._apply_table_layers()
        self._classify_intermediates()
        self._flag_unread_user_names()
        family_members.join(self._assembly, self._listed_names(), self._trails)
        self._mark_exported()
        given_answers.mark_given(self._assembly, self.given)
        mark = self._assembly.mark()
        chains = self._stitched_chains()
        finder = GapFinder(
            self._assembly,
            self._jobs,
            self._trails,
            {make_job_id(p.name) for p in pairs},
            self._staged_unlisted(),
        )
        finder.find(
            {
                c.hop_id
                for c in chains
                if not self._is_working(c.mart_column_id)
            }
        )
        self.unread_writes = finder.unsettled(
            [(write, self._input_ids(write)) for write in unsettled], targets
        )
        gaps = finder.gaps
        self.gaps_found = gaps
        made_statements: set[str] = set()
        if self.gap_answers:
            settled = gap_answers.apply(
                self._assembly, self.run_code, self._answers, gaps
            )
            gaps = settled.gaps
            self.answer_report = sorted(
                settled.report
                + given_answers.value_told(self._value_report, self._answers)
                + self.given.report,
                key=lambda told: told["answer"],
            )
            made_statements = settled.made_statements
            if settled.edges or settled.dropped:
                # Stitched again, so a hop through a WORK table is followed.
                self._assembly.rollback(mark, settled.dropped)
                self._assembly.add_hops(settled.edges)
                chains = self._stitched_chains()
                known = {e.id for e in self._table_edges}
                self._assembly.add_table_lineage(
                    e for e in settled.table_edges if e.id not in known
                )
        if run:
            self._describe_columns(read_table_columns(self.metadata_run))
        self._describe_exported()
        self._describe_listed()
        for column in stated:
            if column.id in self._columns:
                self._assembly.keep_column(column)
        constraints.apply(self._assembly, self._declared)
        writers = self._writers()
        shown = inheritance.carry(self._edges, self._columns, writers)
        self._assembly.add_flags(
            settle(
                self._columns.values(),
                writers,
                {j.id: j.name for j in self._jobs.values()},
                {t.id: f"{t.libref}.{t.name}" for t in self._tables.values()},
                shown,
            )
        )

        descriptions.describe_tables(
            self._assembly,
            writers,
            read_table_descriptions(self.metadata_run) if run else {},
            self._job_code,
            self.failures,
            self.code_dir,
        )

        grain.grain_tables(
            self._assembly,
            writers,
            aliases,
            self._job_code,
            self.failures,
            self.code_dir,
        )

        self._assembly.add_flags(f.flag() for f in self.failures.values())
        used = {c.statement_id for c in chains} | made_statements
        used |= {s.id for s in self._statements.values() if s.writes}
        self._tie_statements()
        built = Provenance(
            meta=ProvenanceMeta(
                generated_at=datetime.datetime.now(
                    tz=datetime.UTC
                ).isoformat(),
                parser_version=__version__,
                estate=self.estate,
                job_count=len(self._jobs),
                flow_count=len(self._flows),
                metadata_run=self._run_meta,
            ),
            tables=list(self._tables.values()),
            statements=[s for s in self._statements.values() if s.id in used],
            columns=list(self._columns.values()),
            jobs=list(self._jobs.values()),
            flows=self._flows,
            libref_aliases=aliases,
            lineage_chain=chains,
            table_lineage=list(self._table_edges),
            gaps=gaps,
            quality_rules=self._quality_rules,
            flags=fold_flags(self._flags),
            reconciliation=ReconciliationResult(
                inventory_tables=inventories.diff_tables(
                    self._assembly, self._jobs, listed
                )
                if inventory
                else None
            ),
        )
        # a table left out below takes its Gaps with it
        self.gaps_found = spelled_gaps(self.gaps_found, set())
        return without_stand_ins(built)

    def _tie_statements(self) -> None:
        """Each Statement names the tables its step writes."""
        written = {s.id: set(s.writes) for s in self._statements.values()}
        for hop in self._edges:
            if hop.statement_id in written:
                column = self._columns[hop.mart_column_id]
                written[hop.statement_id].add(column.table_id)
        for statement in self._statements.values():
            statement.writes = sorted(
                written[statement.id] & self._tables.keys()
            )

    def _add_named_tables(self) -> None:
        """The tables only a call to an unread macro names."""
        for trail in self._trails.values():
            for table in trail.named:
                self._assembly.add_table(table)

    def _writers(self) -> set[tuple[str, str]]:
        """(job id, table id) of every table that a job writes.

        A table counts as written by a job however the job wrote it: a table
        edge, a column hop, a trail or a generated column. Each source is
        checked so that no write is missed.

        Returns:
            The (job id, table id) pairs of every write in the run.
        """
        writers = {(e.job_id, e.target_table_id) for e in self._table_edges}
        for hop in self._edges:
            if column := self._columns.get(hop.mart_column_id):
                writers.add((hop.job_id, column.table_id))
        for job_id, trail in self._trails.items():
            writers |= {(job_id, w.table_id) for w in trail.writes}
        for column in self._columns.values():
            writers |= {(j, column.table_id) for j in column.generated_in}
        return writers

    def _is_working(self, column_id: str) -> bool:
        """Whether a column sits in a WORK table.

        Args:
            column_id: The id of the column to check.

        Returns:
            True when the column's table is an intermediate one.
        """
        table = self._tables.get(self._columns[column_id].table_id)
        return table is not None and table.is_intermediate

    def _stitched_chains(self) -> list[LineageChain]:
        """Join the hops of each column into whole Statement chains.

        Hops through a WORK table are joined here, so a chain runs from the
        ultimate source to the mart column.

        Returns:
            The stitched chains.
        """
        reconciled, flags = reconcile_declared_edges(list(self._edges))
        self._assembly.replace_hops(reconciled)
        self._assembly.add_flags(flags)
        intermediate = {
            c.id
            for c in self._columns.values()
            if c.table_id in self._tables
            and self._tables[c.table_id].is_intermediate
        }
        chains, flags = stitch_chains(self._edges, intermediate)
        self._assembly.add_flags(flags)
        self._resolve_query_aliases(intermediate)
        return chains

    def _resolve_query_aliases(self, intermediate: set[str]) -> None:
        """Fill `resolves_to` of every Query alias naming a WORK table.

        Args:
            intermediate: The ids of the columns in WORK tables.
        """
        aliases = [
            a for s in self._statements.values() for a in s.query_aliases
        ]
        wanted = {
            a["table_id"]
            for a in aliases
            if self._tables[a["table_id"]].is_intermediate
        }
        resolved, flags = resolve_temporary_tables(
            self._edges,
            intermediate,
            {c.id: c.table_id for c in self._columns.values()},
            wanted,
            self._written,
        )
        self._assembly.add_flags(flags)
        for a in aliases:
            a["resolves_to"] = resolved.get(a["table_id"], [])

    def _mark_exported(self) -> None:
        """Mark the hops that rest on the columns export.

        A hop from or into a table the export answered is marked, unless the
        same inputs give it without the export. A hop only the export gives
        is flagged when it reads a name the export does not list.

        No reader of a column list has to say where each name came from,
        and no Statement's text is guessed from.
        """
        if not self._export:
            return
        answered = {
            job_id: resolver.shapes.exported
            for job_id, resolver in self._resolvers.items()
        }

        def read(hop: LineageChain) -> tuple[str, ...]:
            """The ids that tell two readings of a hop apart.

            Args:
                hop: The hop to name.

            Returns:
                The job, columns, step and Statement ids of the hop.
            """
            return (
                hop.job_id,
                hop.mart_column_id,
                hop.source_column_id,
                hop.step_name,
                hop.statement_id or "",
            )

        without = self._read_with(self.given, columns_file=None)
        unaided = {read(hop) for hop in without.step_edges}
        self._flag_lost_to_export(without)
        for hop in self._edges:
            if hop.evidence != Evidence.PARSED_SQL or read(hop) in unaided:
                continue
            ends = (hop.source_column_id, hop.mart_column_id)
            tables = [self._tables[self._columns[c].table_id] for c in ends]
            resolver = self._resolvers[hop.job_id]
            used = answered[hop.job_id] & {
                resolver.table_key((t.libref, t.name)) for t in tables
            }
            if not used:
                continue
            hop.evidence = Evidence.COLUMNS_EXPORT
            own = sorted(
                {lib for lib, _ in used if resolver.mint.assigns(lib)}
            )
            if own:
                self._assembly.add_flag(
                    Flag(
                        edge_ref(hop.hop_id or hop.id),
                        FlagReason.COLUMNS_EXPORT_DISAGREEMENT,
                        f"the job's own LIBNAME assigns {', '.join(own)}; "
                        "the columns export may list another library",
                        "",
                    )
                )

    def _flag_lost_to_export(self, without: ProvenanceBuilder) -> None:
        """Flag the hops a step loses by reading a name the export lacks.

        A step that reads a name the export does not list may be refused,
        and its hops go with it. Those hops are flagged so the loss shows.

        Args:
            without: The same inputs read without the columns export.
        """

        def ends(hop: LineageChain) -> tuple[str, str, str]:
            """The job, target column and source column of a hop.

            Args:
                hop: The hop to take the ends of.

            Returns:
                The three ids that name the hop's ends.
            """
            return hop.job_id, hop.mart_column_id, hop.source_column_id

        kept = {ends(hop) for hop in self._edges}
        # (job, target column) -> the names its hops come from
        into: dict[tuple[str, str], set[str]] = {}
        for hop in self._edges:
            name = self._columns[hop.source_column_id].name.upper()
            into.setdefault((hop.job_id, hop.mart_column_id), set()).add(name)
        lost: dict[tuple[str, KnownTable], set[str]] = {}
        for hop in without.step_edges:
            if ends(hop) in kept:
                continue
            source = without._columns[hop.source_column_id]
            name = source.name.upper()
            target = without._columns[hop.mart_column_id]
            others = into.get((hop.job_id, hop.mart_column_id), set())
            # an accumulator or a conditional assignment: the step still
            # makes the name from other columns, as a new one
            if (
                hop.source_column_id != hop.mart_column_id
                and name == target.name.upper()
                and others
                and name not in others
            ):
                continue
            table = without._tables[source.table_id]
            resolver = self._resolvers[hop.job_id]
            key = resolver.table_key((table.libref, table.name))
            if resolver.shapes.export_lacks(key, name):
                lost.setdefault((hop.job_id, key), set()).add(name)
        self._assembly.add_flags(
            Flag(
                job_ref(job_id),
                FlagReason.COLUMNS_EXPORT_DISAGREEMENT,
                f"{'.'.join(table)}: the code reads "
                f"{', '.join(sorted(names))}, which the columns export does "
                "not list",
                "",
            )
            for (job_id, table), names in sorted(lost.items())
        )

    def _read_with(
        self, given: given_answers.Given, **changed: Path | None
    ) -> ProvenanceBuilder:
        """Read the same inputs again, with what a person gave.

        The answers that are about a loop count are left out, since they are
        given with the job and are no answer to `give`.

        Args:
            given: What the answers put into the run.
            **changed: Inputs to read otherwise than this builder reads them.

        Returns:
            The builder that read the estate.
        """
        other = type(self)(
            self.code_dir,
            self.log_dir,
            self.estate,
            metadata_run=self.metadata_run,
            flow_inventory=self.flow_inventory,
            macro_dirs=self.macro_dirs,
            **{"columns_file": self.columns_file} | changed,
        )
        other._extractors = self._extractors
        # A loop's count goes in with the job, so it is no answer to `give`.
        other._answers = [
            {} if given_answers.given_before(a) else a for a in self._answers
        ]
        other.given = given
        other._person_tables = self._person_tables
        other.build()
        return other

    def _reading(self, given: given_answers.Given) -> given_answers.Reading:
        """Read the estate again with what a person gave.

        Args:
            given: What the answers put into the run.

        Returns:
            The finished read.
        """
        run = self._read_with(given)
        return given_answers.Reading(
            run.assembly, run.run_code, run.gaps_found
        )

    def _staged_unlisted(self) -> set[str]:
        """The ids of the SCD2 loader targets whose columns no export lists.

        A loader target is unlisted when the columns export does not name
        every column the run gives it, so its columns cannot be trusted.

        Returns:
            The table ids of the loader targets that are unlisted.
        """
        listed = {
            (lib.upper(), name.upper()): {c.upper() for c in columns}
            for (lib, name), columns in self._export.items()
        }
        stated: dict[str, set[str]] = {i: set() for i in self._staged.values()}
        for column in self._columns.values():
            if column.table_id in stated:
                stated[column.table_id].add(column.name.upper())
        return {
            ident
            for key, ident in self._staged.items()
            if key not in listed or not stated[ident] <= listed[key]
        }

    def _run_jobs(self, pairs: list[JobPair]) -> list[JobRun]:
        """Extract every job in walk order; lineage ignores that order.

        A job that read a persistent table its own steps had not yet
        written runs again, given the columns every job declared for it.
        Its answers can teach a later reader in turn, so this repeats
        until no job's given columns change: at most once per job, as
        the longest chain of readers is no longer than the job list.

        Args:
            pairs: The jobs' code and log files.

        Returns:
            Each job's last run, in walk order.
        """
        runs = [self._read_and_merge(pair, {}) for pair in pairs]
        for _ in runs:
            for job_run in runs:
                self._staged.update(job_run.resolver.staged)
            declared = _declared_shapes(runs, bool(self._export))
            settled = True
            for i, job_run in enumerate(runs):
                given = {
                    table: declared[table]
                    for table in sorted(job_run.resolver.unknown_tables())
                    if table in declared
                }
                if given != job_run.given:
                    runs[i] = self._read_and_merge(
                        job_run.pair,
                        given,
                        set(job_run.resolver.declared_columns()),
                    )
                    settled = False
            if settled:
                break
        return runs

    def _read_and_merge(
        self,
        pair: JobPair,
        given: Shapes,
        rewritten: Collection[tuple[str, str]] = (),
    ) -> JobRun:
        """Read one job over what is held, then merge what it yields.

        A reading that a later one replaces is merged too: its rows stay.

        Args:
            pair: The job's code and log files.
            given: The columns given for tables it reads.
            rewritten: The tables whose columns it declared itself.

        Returns:
            The job's run.
        """
        earlier = self._assembly.earlier()
        job_run = self._reader.read(pair, given, rewritten, earlier)
        self._merge(job_run.yields)
        self._merge_job_code(job_run.job.id, job_run.yields)
        return job_run

    def _merge(self, yields: JobYield) -> None:
        """Take in what one reading of a job yields.

        Args:
            yields: What it yields.
        """
        self._assembly.merge(yields.rows)
        self._regions.update(yields.regions)
        self._declared += yields.declared
        self._unsettled += yields.unsettled
        self.followed_steps += yields.followed
        self.left_steps += yields.left

    def _merge_job_code(self, job_id: str, yields: JobYield) -> None:
        """Keep the code a job was read from, for the phases after the jobs.

        Args:
            job_id: The job.
            yields: What one reading of it yields.
        """
        if yields.failed:
            self._job_code.pop(job_id, None)
            self._user_library_jobs.pop(job_id, None)
        if yields.user_code is not None:
            self._user_library_jobs[job_id] = yields.user_code
        if yields.code is not None:
            self._job_code[job_id] = yields.code

    @contextmanager
    def _apart(self) -> Iterator[JobYield]:
        """A yield for reading outside the job runs, merged on the way out.

        Yields:
            The yield.
        """
        yields = self._reader.new_yield(self._assembly.earlier())
        try:
            yield yields
        finally:
            self._merge(yields)

    def _extract_apart(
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
        """`JobReader.extract_blocks` for the metadata run's jobs.

        Args:
            code: The code to read.
            resolver: The job's log resolver.
            job_id: The job.
            edge_sink: Takes the hops.
            flag_sink: Takes the Flags; None to drop them.
            source: The file the code is from; None for none.
            owner: Which blocks the user reader owns.
            trail: Takes the trail for the Gaps.
        """
        with self._apart() as yields:
            self._reader.extract_blocks(
                code,
                resolver,
                job_id,
                edge_sink,
                flag_sink,
                source,
                owner=owner,
                trail=trail,
                yields=yields,
            )

    def _lose_writes_apart(
        self, job: Job, trail: JobTrail, texts: list[str], mint: TableMint
    ) -> None:
        """`JobReader.lose_writes` for the metadata run's jobs.

        Args:
            job: The job whose program failed.
            trail: Its trail for the Gaps.
            texts: Its texts.
            mint: Its table mint.
        """
        with self._apart() as yields:
            self._reader.lose_writes(job, trail, texts, mint, yields.rows)

    def _scope_phase(self, pairs: list[JobPair]) -> None:
        """Collect every job's LIBNAME definitions before minting tables.

        The scope has to know every job's libraries before any table is
        minted, so the LIBNAME lines are read for all jobs first.

        Args:
            pairs: The jobs' code and log files.
        """
        reader = LibnameExtractor()
        for pair in pairs:
            job_id = make_job_id(pair.name)
            with self.failures.guard(
                job_id, relative_path(pair.code_path, self.code_dir)
            ):
                code = pair.code_path.read_text(errors="replace")
                resolver = LogResolver(pair.log_path)
                resolver.load_code_macros(code)
                for step_name, block, _ in _split_into_blocks(code):
                    if step_name.startswith("globals_"):
                        resolver.apply_lets(block)
                    if reader.can_extract(block):
                        for lib in reader.libraries(block, resolver):
                            self._scope.add_job_library(job_id, lib)

    def _flag_duplicate_jobs(self, pairs: list[JobPair]) -> None:
        """Flag each job whose name is shared by more than one code file.

        Args:
            pairs: The jobs' code and log files.
        """
        for ident, paths in duplicate_jobs(pairs).items():
            files = ", ".join(relative_path(p, self.code_dir) for p in paths)
            self._assembly.add_flag(
                Flag(
                    ref_id=job_ref(ident),
                    reason=FlagReason.DUPLICATE_JOB_STEM,
                    context=f"code files for one job: {files}",
                    snippet="",
                )
            )

    def _forget_dropped(self) -> None:
        """Take out each column that a job writes and drops again.

        A column stays when a step reads it in between or another job writes
        it. A WORK column with a hop stays too: an earlier step did fill it
        (#455).
        """
        read = {
            e.source_column_id
            for e in self._edges
            if e.source_column_id != e.mart_column_id
        }
        writers: dict[str, set[str]] = {}
        for edge in self._edges:
            writers.setdefault(edge.mart_column_id, set()).add(edge.job_id)
        filled = {
            c
            for c in writers
            if (column := self._columns.get(c))
            and (table := self._tables.get(column.table_id))
            and table.libref.upper() == "WORK"
        }
        for job_id, trail in self._trails.items():
            for write in trail.writes:
                for column in (*write.made, *write.kept, *write.lost):
                    writers.setdefault(column, set()).add(job_id)
        for job_id, trail in self._trails.items():
            gone = {
                c
                for c in trail.dropped
                if c not in read | filled and writers.get(c) == {job_id}
            }
            if not gone:
                continue
            trail.forget(gone)
            self._assembly.drop_columns(gone)

    def _listed_names(self) -> set[tuple[str, str]]:
        """(table id, name) for each column a job's log lists.

        Returns:
            The (table id, column name) pairs of every listed column.
        """
        return {
            (resolver.mint.id_of(*key[:-1]), key[-1])
            for resolver in self._resolvers.values()
            for key in resolver.listings.tables
        }

    def _describe_listed(self) -> None:
        """Record what each job's log lists of a table on that table's columns.

        Each listing gives the type, format, length and label of a column as
        the job's log shows them.
        """
        for job_id, resolver in self._resolvers.items():
            for key, facts in resolver.listings.tables.items():
                *table, name = key
                ident = make_column_id(resolver.mint.id_of(*table), name)
                if column := self._columns.get(ident):
                    data_type, length, said, label = facts
                    saw(
                        column,
                        Source.PROC_CONTENTS,
                        data_type,
                        format=said,
                        length=length,
                        label=label,
                        job=job_id,
                    )

    def _describe_exported(self) -> None:
        """Record the columns export's type and format on each column.

        Columns in temporary libraries are skipped.
        """
        for column in self._columns.values():
            table = self._tables.get(column.table_id)
            if table is None or is_temporary(table.libref):
                continue
            key = (table.libref.upper(), table.name.upper())
            found = self._export_columns.get(key, {}).get(column.name.upper())
            if found:
                saw(
                    column,
                    Source.COLUMNS_EXPORT,
                    found.data_type,
                    format=found.format,
                    length=found.length,
                    label=found.label,
                )

    def _describe_columns(
        self,
        described: dict[tuple[str, str], dict[str, MetaFacts]],
    ) -> None:
        """Record the metadata run's description of each column.

        Each column also takes its position in the table from the run.

        Args:
            described: The metadata facts, by library and table name, then
                by column name.
        """
        for column in self._columns.values():
            table = self._tables.get(column.table_id)
            if table is None:
                continue
            key = (table.libref.upper(), table.name.upper())
            found = described.get(key, {}).get(column.name.upper())
            if found:
                column.ordinal = found.ordinal
                saw(
                    column,
                    Source.METADATA_RUN,
                    found.data_type,
                    format=found.format,
                    length=found.length,
                    label=found.label,
                )

    def _job_texts(
        self, jobs: list[MetaJob], steps: dict[str, list[MetaStep]]
    ) -> dict[str, list[str]]:
        """Collect each job's texts in the metadata.

        The texts are the stored code, the shared files that code uses, and
        the mapping expressions, all of which the job's reading can use.

        Args:
            jobs: The jobs of the metadata run.
            steps: The steps of each job, by metadata id.

        Returns:
            The texts of each job, by job id.
        """
        texts: dict[str, list[str]] = {}
        for job in jobs:
            found = texts.setdefault(job.id, [])
            for step in steps.get(job.meta_id, []):
                found += filter(None, (m.expression for m in step.maps))
                if step.code:
                    used = self._shared.texts_used(step.code, self.code_dir)
                    found += [step.code, *used]
        return texts

    def _target_rows(
        self, writes: list[UnsettledWrite]
    ) -> dict[UnsettledWrite, str]:
        """Name a row by pattern for each table under an unsettled write.

        A name with no known part, outside a stated permanent library, gets
        no row: the report alone lists it.

        Args:
            writes: The writes whose table names are not settled.

        Returns:
            The row id of each write that gets one.
        """
        # a name literal may hold a `*`: that real table takes no Gap
        real = set(self._tables)
        rows = {}
        for write in writes:
            library, _, name = write.name.upper().partition(".")
            if name == "*" and library in ("WORK", "*"):
                continue
            table = self._assembly.table_row(library, name, write.job)
            if table.id not in real:
                rows[write] = table.id
        return rows

    def _input_ids(self, write: UnsettledWrite) -> list[str]:
        """The ids of the tables an unsettled write reads, which are real ones.

        Args:
            write: The unsettled write to read the inputs of.

        Returns:
            The table id of each input the write reads.
        """
        return [
            self._assembly.table_row(*name.split(".", 1), write.job).id
            for name in write.inputs
        ]

    def _flag_scope_problems(self) -> None:
        """Flag each libref that two jobs define differently.

        The first definition is used estate-wide, so the other job is flagged
        for the reader to check.
        """
        for c in self._scope.conflicts:
            self._assembly.add_flag(
                Flag(
                    ref_id=job_ref(c.other_job_id),
                    reason=FlagReason.LIBREF_CONFLICT,
                    context=(
                        f"libref {c.libref} defined differently in two "
                        "jobs; the first definition is used estate-wide"
                    ),
                    snippet="",
                )
            )
        self._assembly.add_flags(self._scope.meta_ids.flags)
        for tid, libref in self._scope.unresolved.items():
            if tid in self._tables:
                self._assembly.add_flag(
                    Flag(
                        ref_id=table_ref(tid),
                        reason=FlagReason.UNRESOLVED_LIBREF,
                        context=(
                            f"libref {libref} has no LIBNAME in scope; "
                            "id is provisional"
                        ),
                        snippet="",
                    )
                )

    def _apply_table_layers(self) -> None:
        """Give each column the layer of its table.

        A column has no layer of its own, so it takes its table's layer.
        """
        table_layer = {t.id: t.layer for t in self._tables.values()}
        for c in self._columns.values():
            if c.table_id in table_layer:
                c.layer = table_layer[c.table_id]

    def _flag_unread_user_names(self) -> None:
        """Flag a USER library name that the code never writes to WORK.

        Such a name stands in a place `qualify` does not know, so the reader
        is told about it.
        """
        for job, code in self._user_library_jobs.items():
            stated = {
                m.upper() for m in re.findall(r"\bwork\.(\w+)", code, re.I)
            }
            if any(
                t.id == make_table_id("WORK", t.name, job)
                and t.name.upper() not in stated
                for t in self._tables.values()
            ):
                self._assembly.add_flag(user_unread(job))

    def _mark_exports(self) -> None:
        """Mark each table that a job's code exports as exported.

        The tables are found from each job's code and marked on the Assembly.
        """
        for job_id, (source, resolver, *_) in self._job_code.items():
            scope = self._scope.mint_for(job_id)
            found = exported_tables(source.code, resolver.resolve)
            for library, name in sorted(found):
                table = scope.table(library, name)
                self._assembly.add_table(table).is_exported = True

    def _classify_intermediates(self) -> None:
        """Mark each table in a temporary library as an intermediate.

        A temporary library is deleted when the session ends, so nothing in it
        persists.
        """
        for t in self._tables.values():
            if is_temporary(t.libref):
                t.is_intermediate = True


def _declared_shapes(runs: list[JobRun], unlisted: bool) -> Shapes:
    """Every persistent table's columns, as all its writers declared them.

    A full write (CREATE TABLE AS, a sort's output) outranks INSERT
    column lists, which only infer a table's shape. With `unlisted`, a
    table written with no column listed is there too: a columns export
    then does not hold all of it.

    Args:
        runs: The jobs' runs.
        unlisted: Whether to add tables written with no column listed.

    Returns:
        Each persistent table's declared columns.
    """
    full: dict[tuple[str, str], list[str]] = {}
    partial: dict[tuple[str, str], list[str]] = {}
    written: set[tuple[str, str]] = set()
    for job_run in runs:
        for table, (
            names,
            inferred,
        ) in job_run.resolver.declared_columns().items():
            if unlisted and not is_temporary(table[0]):
                written.add(table)
            if is_temporary(table[0]) or not names:
                continue
            known = (partial if inferred else full).setdefault(table, [])
            known += [n for n in names if n not in known]
    shapes: Shapes = {table: ([], False) for table in written}
    shapes.update({table: (names, True) for table, names in partial.items()})
    shapes.update({table: (names, False) for table, names in full.items()})
    return shapes
