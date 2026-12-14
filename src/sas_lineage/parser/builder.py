"""
ProvenanceBuilder: orchestrates Walker + extractors → Provenance.

Usage:
    builder = ProvenanceBuilder(code_dir, log_dir, estate="acme-sales")
    provenance = builder.build()
    provenance.to_json()
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from sas_lineage import __version__
from sas_lineage.flag_refs import StepRef, job_ref, step_ref, table_ref
from sas_lineage.ids import (
    column_id as make_column_id,
)
from sas_lineage.ids import (
    flow_id as make_flow_id,
)
from sas_lineage.ids import (
    job_id as make_job_id,
)
from sas_lineage.ids import (
    statement_id,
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
    Frequency,
    Job,
    Layer,
    LineageChain,
    MetadataRunMeta,
    NoStatementReason,
    Provenance,
    ProvenanceMeta,
    QualityRule,
    ReconciliationResult,
    Statement,
    StatementDraft,
    StatementLocation,
    StepType,
    Table,
    TableLineage,
)
from sas_lineage.parser import freshness, patterns
from sas_lineage.parser.di_headers import (
    harvest_di_headers,
    io_query_aliases,
)
from sas_lineage.parser.edge_merge import (
    CustomUse,
    fold_flags,
    merge_log_edges,
    merge_metadata_edges,
    reconcile_declared_edges,
    resolve_temporary_tables,
    stitch_chains,
)
from sas_lineage.parser.extractor import StepExtractor
from sas_lineage.parser.extractors.libname import LibnameExtractor
from sas_lineage.parser.flow_inventory import FlowInventory, load_inventory
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.metadata_run import (
    ExistingJob,
    JobTables,
    MetadataRun,
    MetaJob,
    load_run,
    two_flow_flags,
)
from sas_lineage.parser.metadata_steps import (
    MetaColumn,
    MetaStep,
    MetaTable,
    read_steps,
    read_table_columns,
)
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.parser.table_identity import (
    LibrefScope,
    TableMint,
    find_libref_aliases,
)
from sas_lineage.parser.walker import JobPair, duplicate_jobs, walk_pairs

_STEP_TYPES = {
    "Sort": StepType.PROC_SORT,
    "SCD Type 2 Loader": StepType.SCD2,
}


# WORK is session scratch; code names a flat file by path, an inventory
# by object name. Neither is flagged or diffed.
_NOT_COMPARED = frozenset({"WORK", "FILE"})

_Shapes = dict[tuple[str, str], tuple[list[str], bool]]


@dataclass
class _Source:
    """A job's original code and its path relative to the code dir."""

    code: str
    path: str


@dataclass
class _JobRun:
    """One job's extraction, held until every job has run."""

    pair: JobPair
    given: _Shapes
    job: Job
    resolver: LogResolver
    edges: list[LineageChain] = field(default_factory=list)
    table_edges: list[TableLineage] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)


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
    ) -> None:
        self.code_dir = code_dir
        self.log_dir = log_dir
        self.metadata_run = metadata_run
        self.flow_inventory = flow_inventory
        self.inventory_report: dict | None = None
        self.estate = estate
        self._extractors: list[StepExtractor] = []
        self._scope = scope or LibrefScope()

        self._tables: dict[str, Table] = {}
        self._resolvers: dict[str, LogResolver] = {}
        self._columns: dict[str, Column] = {}
        self._jobs: dict[str, Job] = {}
        self._statements: dict[str, Statement] = {}
        self._regions: dict[tuple[str, str], str] = {}
        self._edges: list[LineageChain] = []
        self._table_edges: list[TableLineage] = []
        self._inventory_tables: dict[str, JobTables] = {}
        self._written: set[str] = set()
        self._quality_rules: list[QualityRule] = []
        self._flags: list[Flag] = []
        self.row_counts: dict[str, int] = {}

    @classmethod
    def with_default_extractors(
        cls,
        code_dir: Path | None,
        log_dir: Path | None,
        estate: str,
        metadata_run: Path | None = None,
        flow_inventory: Path | None = None,
    ) -> ProvenanceBuilder:
        """A builder with every shipped extractor, in dispatch order."""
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
        self._extractors.append(extractor)

    @property
    def step_edges(self) -> list[LineageChain]:
        """Column hops as extracted, one per step, before stitching."""
        return self._edges

    def build(self) -> Provenance:
        self._flows: list[Flow] = []
        self._run_meta: MetadataRunMeta | None = None
        pairs = (
            list(walk_pairs(self.code_dir, self.log_dir))
            if self.code_dir
            else []
        )
        run = load_run(self.metadata_run) if self.metadata_run else None
        inventory = (
            load_inventory(self.flow_inventory)
            if self.flow_inventory
            else None
        )
        self._flag_duplicate_jobs(pairs)
        for lib in run.libraries if run else []:
            self._scope.add_metadata_library(lib)
        self._scope_phase(pairs)

        for job_run in self._run_jobs(pairs):
            self._jobs[job_run.job.id] = job_run.job
            self._resolvers[job_run.job.id] = job_run.resolver
            self._table_edges.extend(job_run.table_edges)
            self._edges.extend(job_run.edges)
            self._flags.extend(job_run.flags)
            self.row_counts.update(job_run.resolver.row_counts())

        if run:
            self._add_metadata_jobs(run)
        if inventory:
            self._add_inventory_flows(inventory, pairs)
            self._add_inventory_tables(inventory, pairs)

        self._flag_scope_problems()
        aliases, alias_flags = find_libref_aliases(self._tables.values())
        self._flags.extend(alias_flags)
        self._apply_table_layers()
        self._classify_intermediates()
        chains = self._stitched_chains()
        used = {c.statement_id for c in chains}
        if run:
            self._describe_columns(read_table_columns(self.metadata_run))

        return Provenance(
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
            table_lineage=self._table_edges,
            quality_rules=self._quality_rules,
            flags=fold_flags(self._flags),
            reconciliation=ReconciliationResult(
                inventory_tables=self._diff_inventory_tables()
                if inventory
                else None
            ),
        )

    def _stitched_chains(self) -> list[LineageChain]:
        self._edges, flags = reconcile_declared_edges(self._edges)
        self._flags.extend(flags)
        intermediate = {
            c.id
            for c in self._columns.values()
            if c.table_id in self._tables
            and self._tables[c.table_id].is_intermediate
        }
        chains, flags = stitch_chains(self._edges, intermediate)
        self._flags.extend(flags)
        self._resolve_query_aliases(intermediate)
        return chains

    def _resolve_query_aliases(self, intermediate: set[str]) -> None:
        """Fill `resolves_to` of every Query alias naming a WORK table."""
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
        self._flags.extend(flags)
        for a in aliases:
            a["resolves_to"] = resolved.get(a["table_id"], [])

    def _run_jobs(self, pairs: list[JobPair]) -> list[_JobRun]:
        """Extract every job in walk order; lineage ignores that order.

        A job that read a persistent table its own steps had not yet
        written runs again, given the columns every job declared for it.
        Its answers can teach a later reader in turn, so this repeats
        until no job's given columns change: at most once per job, as
        the longest chain of readers is no longer than the job list.
        """
        runs = [self._run_job(pair, {}) for pair in pairs]
        for _ in runs:
            declared = _declared_shapes(runs)
            settled = True
            for i, job_run in enumerate(runs):
                given = {
                    table: declared[table]
                    for table in sorted(job_run.resolver.unknown_tables())
                    if table in declared
                }
                if given != job_run.given:
                    runs[i] = self._run_job(job_run.pair, given)
                    settled = False
            if settled:
                break
        return runs

    def _run_job(self, pair: JobPair, given: _Shapes) -> _JobRun:
        code = pair.code_path.read_text(errors="replace")
        resolver = LogResolver(pair.log_path)
        resolver.load_code_macros(code)
        job = self._build_job(pair.name, code, resolver)
        resolver.mint = self._scope.mint_for(job.id)
        job_run = _JobRun(pair, given, job, resolver)
        self._harvest_headers(
            _Source(code, self._relative(pair.code_path)),
            job.id,
            resolver.mint,
            job_run,
        )
        for table, (names, inferred) in given.items():
            resolver.assume_columns(table, names, inferred=inferred)
        self._extract_from_job(code, job_run)
        self._check_step_count(job.id, code, resolver, job_run.flags)
        return job_run

    def _scope_phase(self, pairs: list[JobPair]) -> None:
        """Collect every job's LIBNAME definitions before minting tables."""
        reader = LibnameExtractor()
        for pair in pairs:
            code = pair.code_path.read_text(errors="replace")
            resolver = LogResolver(pair.log_path)
            resolver.load_code_macros(code)
            job_id = make_job_id(pair.name)
            for step_name, block, _ in _split_into_blocks(code):
                if step_name.startswith("globals_"):
                    resolver.apply_lets(block)
                if reader.can_extract(block):
                    for lib in reader.libraries(block, resolver):
                        self._scope.add_job_library(job_id, lib)

    def _flag_duplicate_jobs(self, pairs: list[JobPair]) -> None:
        for ident, paths in duplicate_jobs(pairs).items():
            files = ", ".join(self._relative(p) for p in paths)
            self._flags.append(
                Flag(
                    ref_id=job_ref(ident),
                    reason=FlagReason.DUPLICATE_JOB_STEM,
                    context=f"code files for one job: {files}",
                    snippet="",
                )
            )

    def _add_inventory_flows(
        self, inventory: FlowInventory, pairs: list[JobPair]
    ) -> None:
        """Merge the inventory's flow membership into each job."""
        joined: dict[str, list[str]] = {}
        for ident, flows in inventory.flows_by_job.items():
            job = self._jobs.get(ident)
            if job is None:
                label, evidence = freshness.infer_from_name(
                    inventory.job_names[ident]
                )
                job = Job(
                    id=ident,
                    name=inventory.job_names[ident],
                    flow_id=None,
                    frequency=Frequency(label) if label else None,
                    frequency_evidence=evidence,
                )
                self._jobs[ident] = job
            job.flow_names = sorted({*job.flow_names, *flows})
            job.flow_id = make_flow_id(job.flow_names[0])
            joined[ident] = job.flow_names
        known = {f.name for f in self._flows}
        self._flows.extend(
            Flow(make_flow_id(n), n)
            for n in sorted(inventory.flow_names)
            if n not in known
        )
        self._flags.extend(two_flow_flags(joined))

        with_code = {make_job_id(p.name) for p in pairs}
        no_code = [i for i in inventory.flows_by_job if i not in with_code]
        self.inventory_report = {
            "flows": {
                name: {
                    "jobs": len(members),
                    "with_code": len(members & with_code),
                }
                for name in sorted(inventory.flow_names)
                for members in [
                    {
                        i
                        for i, flows in inventory.flows_by_job.items()
                        if name in flows
                    }
                ]
            },
            "jobs_without_code": [inventory.job_names[i] for i in no_code],
            "code_files_in_no_flow": sorted(
                self._relative(p.code_path)
                for p in pairs
                if make_job_id(p.name) not in inventory.flows_by_job
            ),
        }

    def _add_inventory_tables(
        self, inventory: FlowInventory, pairs: list[JobPair]
    ) -> None:
        """Fill jobs that have no code from the inventory's table rows."""
        with_code = {make_job_id(p.name) for p in pairs}
        for ident, rows in inventory.skipped_rows.items():
            for table, why in rows:
                self._flags.append(
                    Flag(
                        ref_id=job_ref(ident),
                        reason=FlagReason.INVENTORY_ROW_SKIPPED,
                        context=f"inventory row {table!r} skipped: {why}",
                        snippet="",
                    )
                )
        for ident in inventory.flows_by_job:
            if ident in with_code:
                self._inventory_tables[ident] = inventory.tables_by_job.get(
                    ident, JobTables()
                )
        for ident, tables in inventory.tables_by_job.items():
            if ident in with_code:
                continue
            job = self._jobs[ident]
            job.inputs |= {
                self._existing_table_id(lib, name, {}, ident, True)
                for lib, name in tables.inputs
            }
            job.outputs |= {
                self._existing_table_id(lib, name, {}, ident, True)
                for lib, name in tables.outputs
            }

    def _parsed_tables(self) -> dict[str, JobTables]:
        """Each code job's tables, from its table edges and column hops.

        A parsed job does not set `job.inputs`/`job.outputs`, so they are
        read off what its statements produced. WORK tables are session
        scratch, and flat files are named by path in code but by object
        name in an inventory, so neither is compared.
        """
        found: dict[str, JobTables] = {}

        def add(job_id: str, direction: str, table_id: str) -> None:
            table = self._tables.get(table_id)
            if table is None or table.libref.upper() in _NOT_COMPARED:
                return
            found.setdefault(job_id, JobTables()).add(
                direction, table.libref.upper(), table.name.upper()
            )

        for edge in self._table_edges:
            add(edge.job_id, "input", edge.source_table_id)
            add(edge.job_id, "output", edge.target_table_id)
        for hop in self._edges:
            for direction, column_id in (
                ("input", hop.source_column_id),
                ("output", hop.mart_column_id),
            ):
                column = self._columns.get(column_id)
                if column is not None:
                    add(hop.job_id, direction, column.table_id)
        return found

    def _diff_inventory_tables(self) -> dict:
        """Inventory rows against parsed tables, for jobs with code."""
        parsed = self._parsed_tables()
        diff: dict = {"matches": 0, "inventory_only": [], "parser_only": []}

        def keys(tables: JobTables | None) -> set[tuple[str, str, str]]:
            if tables is None:
                return set()
            return {
                (d, *t)
                for d, side in (
                    ("input", tables.inputs),
                    ("output", tables.outputs),
                )
                for t in side
                if t[0] not in _NOT_COMPARED
            }

        for ident in sorted(self._inventory_tables):
            listed = keys(self._inventory_tables[ident])
            seen = keys(parsed.get(ident))
            diff["matches"] += len(listed & seen)
            for side, only in (
                ("inventory_only", listed - seen),
                ("parser_only", seen - listed),
            ):
                diff[side].extend(
                    f"{self._jobs[ident].name}: {d} {lib}.{name}"
                    for d, lib, name in sorted(only)
                )
        return diff

    def _add_metadata_jobs(self, run: MetadataRun) -> None:
        steps = read_steps(self.metadata_run)
        meta_edges: list[LineageChain] = []
        custom_uses: list[CustomUse] = []
        for mj in run.jobs:
            job = self._jobs.get(mj.id)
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
                self._jobs[job.id] = job
            job.meta_id = mj.meta_id
            job.folder_path = mj.folder_path
            existing = run.existing.get(mj.id)
            if existing:
                job.flow_names = list(existing.flow_names)
                job.flow_id = make_flow_id(existing.flow_names[0])
                job.triggers = existing.triggers
                files = self._job_files(mj, steps.get(mj.meta_id, []))
                job.inputs = {
                    self._existing_table_id(lib, name, files, mj.id)
                    for lib, name in existing.inputs
                }
                job.outputs = {
                    self._existing_table_id(lib, name, files, mj.id)
                    for lib, name in existing.outputs
                }
            meta_edges.extend(
                self._metadata_edges(
                    mj.id,
                    steps.get(mj.meta_id, []),
                    existing,
                    has_code,
                    custom_uses,
                )
            )
        self._edges, flags = merge_metadata_edges(
            self._edges, meta_edges, custom_uses
        )
        self._flags.extend(flags)
        self._flows = [Flow(make_flow_id(n), n) for n in run.flow_names]
        self._run_meta = MetadataRunMeta(
            run_id=run.run_id,
            extracted_at=run.extracted_at,
            existing_output_modified_at=run.existing_output_modified_at,
        )
        self._flags.extend(run.flags)

    def _describe_columns(
        self,
        described: dict[tuple[str, str], dict[str, tuple[int, str | None]]],
    ) -> None:
        for column in self._columns.values():
            table = self._tables.get(column.table_id)
            if table is None:
                continue
            key = (table.libref.upper(), table.name.upper())
            found = described.get(key, {}).get(column.name.upper())
            if found:
                column.ordinal = found[0]
                if column.data_type == "UNKNOWN" and found[1]:
                    column.data_type = found[1]

    def _existing_table_id(
        self,
        libref: str,
        name: str,
        files: dict[str, str],
        job_id: str,
        flag_unresolved: bool = False,
    ) -> str:
        named = make_table_id(libref, name, job_id)
        return (
            files.get(named)
            or self._table_row(libref, name, job_id, flag_unresolved).id
        )

    def _metadata_edges(
        self,
        job_id: str,
        steps: list[MetaStep],
        existing: ExistingJob | None,
        has_code: bool,
        custom_uses: list[CustomUse],
    ) -> list[LineageChain]:
        """FeatureMaps as column edges; custom code only without a file."""
        existing = existing or ExistingJob()
        edges: list[LineageChain] = []
        for step in steps:
            custom_targets: set[str] = set()
            first = len(edges)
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
                            step_type=_STEP_TYPES.get(
                                step.transform_type, StepType.OTHER
                            ),
                            transformation_logic=fmap.expression
                            or fmap.target.name,
                            evidence=Evidence.METADATA_QUERY,
                            transform_type=step.transform_type or None,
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
                        self._custom_code_edges(job_id, step, existing)
                    )
                    self._mint_stored_code(
                        job_id, step, existing, edges[first:]
                    )
                elif step.code:
                    self._check_code_source(job_id, step)
        return edges

    def _check_code_source(self, job_id: str, step: MetaStep) -> None:
        """Flag a step whose stored code is not the `.sas` file's region."""
        region = self._regions.get(
            (job_id, step.meta_id)
        ) or self._regions.get((job_id, step.name))
        if region is not None and _squash(region) != _squash(step.code):
            self._flags.append(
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
    ) -> None:
        """The step's stored code is the Statement of all its hops.

        Lines count within the stored text itself: the `_INPUT`/`_OUTPUT`
        assignments the code run prepends are Query aliases, not text.
        """
        text = step.code.strip()
        start_line = step.code[: step.code.index(text[:1])].count("\n") + 1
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
        self._statements.setdefault(
            sid,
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
                query_aliases=_alias_rows(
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
        return self._columns.setdefault(column.id, column)

    def _metadata_table(
        self,
        meta: MetaTable | None,
        job_id: str,
        librefs: dict[str, str],
        existing: ExistingJob,
    ) -> Table | None:
        """None, with a flag, when the table's libref cannot be found."""
        if meta is None:
            return None
        if meta.is_work:
            libref = "WORK"
        elif meta.is_file:
            return self._file_row(meta, job_id)
        else:
            other = (
                existing.input_librefs
                if librefs is existing.output_librefs
                else existing.output_librefs
            )
            name = meta.name.upper()
            libref = librefs.get(name) or other.get(name, "")
            if not libref:
                self._flags.append(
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
        table = self._table_row(libref, meta.name, job_id)
        if table.meta_id is None:
            table.meta_id = meta.meta_id
        return table

    def _job_files(self, mj: MetaJob, steps: list[MetaStep]) -> dict[str, str]:
        """Existing-output file ids (by object name) -> path table ids."""
        files = {}
        for step in steps:
            for meta in [*step.sources, *step.targets]:
                if meta.is_file:
                    named = make_table_id("FILE", meta.name)
                    files[named] = self._file_row(meta, mj.id).id
        return files

    def _file_row(self, meta: MetaTable, job_id: str) -> Table:
        """A flat file, named by its path as the job's log resolves it.

        Code names the file by its resolved path, metadata by an object
        name; keying both on the path keeps them one table.
        """
        resolver = self._resolvers.get(job_id)
        path, resolved = (
            resolver.resolve(meta.file_name) if resolver else ("", False)
        )
        if not (resolved and path):
            return self._table_row("FILE", meta.name, job_id)
        table = self._scope.mint_for(job_id).file(path)
        table = self._tables.setdefault(table.id, table)
        table.meta_id = table.meta_id or meta.meta_id
        return table

    def _table_row(
        self,
        libref: str,
        name: str,
        job_id: str,
        flag_unresolved: bool = False,
    ) -> Table:
        """The Table row for a metadata table, minted like any other.

        A libref the scope cannot resolve is the normal case for a
        metadata-only run, so it is not flagged as unresolved; an
        inventory row names the libref itself, so there it is.
        """
        if libref and self._scope.lookup(libref, job_id) is not None:
            table = self._scope.mint_for(job_id).table(libref, name)
        else:
            table = Table(
                id=make_table_id(libref, name, job_id),
                name=name,
                libref=libref,
                engine="BASE",
                path="",
                layer=Layer.RAW,
                is_remote=False,
            )
            if flag_unresolved and libref.upper() not in _NOT_COMPARED:
                self._scope.unresolved.setdefault(table.id, libref.upper())
        return self._tables.setdefault(table.id, table)

    def _custom_code_edges(
        self, job_id: str, step: MetaStep, existing: ExistingJob
    ) -> list[LineageChain]:
        """Run a custom transform's StoredText as that step's code."""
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
        edges: list[LineageChain] = []
        self._extract_blocks(code, resolver, job_id, edges, None)
        for e in edges:
            e.step_name = step.name
            e.transform_type = step.transform_type
        return edges

    def _flag_scope_problems(self) -> None:
        for c in self._scope.conflicts:
            self._flags.append(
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
        self._flags.extend(self._scope.meta_ids.flags)
        for tid, libref in self._scope.unresolved.items():
            if tid in self._tables:
                self._flags.append(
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
        """Columns inherit their table's layer."""
        table_layer = {t.id: t.layer for t in self._tables.values()}
        for c in self._columns.values():
            if c.table_id in table_layer:
                c.layer = table_layer[c.table_id]

    def _classify_intermediates(self) -> None:
        """WORK is deleted when the session ends: nothing in it persists."""
        for t in self._tables.values():
            if t.libref.upper() == "WORK":
                t.is_intermediate = True

    def _build_job(self, name: str, code: str, resolver: LogResolver) -> Job:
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

    def _check_step_count(
        self,
        job_id: str,
        code: str,
        resolver: LogResolver,
        flags: list[Flag],
    ) -> None:
        """Flag code-split steps that disagree with DATA/PROC log NOTEs."""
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
        source: _Source,
        job_id: str,
        mint: TableMint,
        job_run: _JobRun,
    ) -> None:
        """DI boxed-header pre-pass on RAW code (headers are comments)."""
        harvest = harvest_di_headers(source.code, job_id, mint)
        for region in harvest.regions:
            self._mint_statements([region.draft], 0, source)
            span = region.draft.span
            self._regions[(job_id, region.meta_id or region.step_name)] = (
                source.code[span.start : span.end]
            )
        for t in harvest.tables:
            existing = self._tables.setdefault(t.id, t)
            if existing.meta_id is None:
                existing.meta_id = t.meta_id
        for c in harvest.columns:
            self._columns.setdefault(c.id, c)
        job_run.table_edges.extend(harvest.table_edges)
        job_run.edges.extend(harvest.column_edges)
        job_run.flags.extend(harvest.flags)

    def _extract_from_job(self, code: str, job_run: _JobRun) -> None:
        resolver, job_id = job_run.resolver, job_run.job.id
        self._extract_blocks(
            code,
            resolver,
            job_id,
            job_run.edges,
            job_run.flags,
            _Source(code, self._relative(job_run.pair.code_path)),
        )

        executed = resolver.executed_code()
        if executed:
            log_edges: list[LineageChain] = []
            self._extract_blocks(executed, resolver, job_id, log_edges, None)
            job_run.edges, flags = merge_log_edges(job_run.edges, log_edges)
            job_run.flags.extend(flags)

    def _relative(self, path: Path) -> str:
        return (
            path.relative_to(self.code_dir).as_posix()
            if self.code_dir
            else path.name
        )

    def _mint_statements(
        self, drafts: list[StatementDraft], base: int, source: _Source
    ) -> None:
        """Mint each draft's Statement and link its hops to it.

        Draft spans are relative to `base`, where its block starts in the
        source. The block holds blanked comments but keeps the original's
        offsets, so the Statement text is sliced from the untouched source.
        """
        for draft in drafts:
            start = base + draft.span.start
            end = base + draft.span.end
            text = source.code[start:end]
            start_line = source.code.count("\n", 0, start) + 1
            for edge in draft.edges:
                sid = statement_id(edge.job_id, source.path, start_line, text)
                self._statements.setdefault(
                    sid,
                    Statement(
                        id=sid,
                        job_id=edge.job_id,
                        text=text,
                        location=StatementLocation(
                            kind="file",
                            path=source.path,
                            start_line=start_line,
                            end_line=source.code.count("\n", 0, end - 1) + 1,
                        ),
                        query_aliases=_alias_rows(draft.query_aliases),
                    ),
                )
                edge.statement_id = sid

    def _touches_scd2_scratch(
        self, edge: LineageChain, resolver: LogResolver
    ) -> bool:
        for col_id in (edge.mart_column_id, edge.source_column_id):
            table = self._tables[self._columns[col_id].table_id]
            if resolver.is_scd2_scratch(table.libref, table.name):
                return True
        return False

    def _extract_blocks(
        self,
        code: str,
        resolver: LogResolver,
        job_id: str,
        edge_sink: list[LineageChain],
        flag_sink: list[Flag] | None,
        source: _Source | None = None,
    ) -> None:
        """`source` is the original file; absent for executed log code,
        whose text is macro-expanded and so is never a Statement. Hops of
        a user %macro block carry none either: macro handling is deferred."""
        blocks = _split_into_blocks(code)
        for position, blk in enumerate(blocks, start=1):
            step_name, block = blk.name, blk.text
            step = StepRef(job_id, position=position)
            in_macro = _is_user_macro(step_name, block)
            if step_name.startswith("globals_"):
                resolver.apply_lets(block)
            for extractor in self._extractors:
                if extractor.can_extract(block):
                    found = extractor.extract(block, resolver, step, step_name)
                    tables, columns, lineage, flags = found
                    self._written.update(t.id for t in found.outputs)
                    if source is not None and not in_macro:
                        self._mint_statements(
                            found.statements, blk.start, source
                        )
                    for t in tables:
                        self._tables.setdefault(t.id, t)
                    for c in columns:
                        if c.data_type == "UNKNOWN":
                            logged = resolver.datatype(c.name)
                            if logged:
                                c.data_type = logged
                        self._columns.setdefault(c.id, c)
                    if in_macro:
                        for e in lineage:
                            e.no_statement_reason = (
                                NoStatementReason.MACRO_UNRESOLVED
                            )
                    edge_sink.extend(
                        e
                        for e in lineage
                        if not self._touches_scd2_scratch(e, resolver)
                    )
                    for e in lineage:
                        written = self._tables[
                            self._columns[e.mart_column_id].table_id
                        ]
                        resolver.drop_assumed((written.libref, written.name))
                    if flag_sink is not None:
                        flag_sink.extend(flags)


def _declared_shapes(runs: list[_JobRun]) -> _Shapes:
    """Every persistent table's columns, as all its writers declared them.

    A full write (CREATE TABLE AS, a sort's output) outranks INSERT
    column lists, which only infer a table's shape.
    """
    full: dict[tuple[str, str], list[str]] = {}
    partial: dict[tuple[str, str], list[str]] = {}
    for job_run in runs:
        for table, (
            names,
            inferred,
        ) in job_run.resolver.declared_columns().items():
            if table[0] == "WORK" or not names:
                continue
            known = (partial if inferred else full).setdefault(table, [])
            known += [n for n in names if n not in known]
    shapes = {table: (names, True) for table, names in partial.items()}
    shapes.update({table: (names, False) for table, names in full.items()})
    return shapes


def _alias_rows(aliases: dict[str, str]) -> list[dict]:
    return [
        {"alias": alias, "table_id": table_id, "resolves_to": []}
        for alias, table_id in aliases.items()
    ]


def _is_user_macro(name: str, block: str) -> bool:
    """A user's %macro definition; DI's own etls_ plumbing macros are
    not, and keep their Statements."""
    if not name.startswith("macro_"):
        return False
    head = patterns.MACRO_DEF.search(block)
    return head is not None and not head.group(1).lower().startswith("etls_")


def _squash(text: str) -> str:
    return " ".join(text.split())


def _blank(text: str) -> str:
    """Spaces in place of every character except newlines."""
    return re.sub(r"[^\n]", " ", text)


def _strip_comments(code: str) -> str:
    """Blank every SAS comment form before block splitting, by the one
    rule the SQL scanner enforces (string-aware, statement-position aware).
    Offsets and line numbers are unchanged."""
    return blank_comments(
        code, statement_start=True, macro_call_ends_statement=True
    )


def _mask_strings(code: str) -> str:
    """Blank out string-literal contents, preserving length and newlines.

    Offsets in the masked text align 1:1 with the input, so matches found
    on the mask can slice the original. Doubled quotes ('' / "") are the
    SAS escape and stay inside the literal.
    """
    out = list(code)
    i, n = 0, len(code)
    while i < n:
        quote = code[i]
        if quote in "'\"":
            i += 1
            while i < n:
                if code[i] == quote:
                    if i + 1 < n and code[i + 1] == quote:
                        out[i] = out[i + 1] = "x"
                        i += 2
                        continue
                    break
                if code[i] not in "\r\n":
                    out[i] = "x"
                i += 1
        i += 1
    return "".join(out)


_DATALINES_STMT = re.compile(
    r"^\s*(datalines4|cards4|datalines|cards)\s*;\s*$",
    re.IGNORECASE,
)


def _mask_datalines(code: str) -> str:
    """Blank out datalines/cards bodies, preserving length and newlines.

    A *4 block ends at the ';;;;' line; the others end at the first line
    containing a semicolon (SAS's own rule — a missing terminator means
    the next 'run;' line closes the block). Terminator lines stay
    unmasked so block-terminator regexes still see them.
    """
    lines = code.splitlines(keepends=True)
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        m = _DATALINES_STMT.match(line)
        if m:
            four = m.group(1).lower().endswith("4")
            i += 1
            while i < len(lines):
                body = lines[i]
                if (four and body.lstrip().startswith(";;;;")) or (
                    not four and ";" in body
                ):
                    out.append(body)
                    break
                out.append("".join(c if c in "\r\n" else " " for c in body))
                i += 1
        i += 1
    return "".join(out)


class Block(NamedTuple):
    """One step's code, and where it starts in the source it was cut from.

    `text` has comments blanked, so `source[start : start + len(text)]` is
    the same span in the original, comments intact.
    """

    name: str
    text: str
    start: int


def _split_into_blocks(code: str) -> list[Block]:
    """
    Split SAS source into Blocks (step name, text, start offset).

    DATA/PROC terminate at RUN/QUIT. RSUBMIT terminates at ENDRSUBMIT.
    %MACRO terminates at %MEND. Global statements (LIBNAME, %LET, OPTIONS)
    are collected into globals_N blocks so extractors still see them.

    Starters/terminators are matched on a masked copy (string literals and
    datalines bodies blanked) so quoted 'run;' or SAS keywords inside data
    rows cannot open or close a block; slices come from the clean text.
    """
    import re as _re

    clean = _strip_comments(code)
    masked = _mask_datalines(_mask_strings(clean))

    # (?<=;) lets a statement open/close mid-line after a semicolon; safe
    # only because strings and datalines are masked. `data\s+(?!=)` keeps
    # assignments to a variable named `data` from opening a step.
    _STARTERS = _re.compile(
        r"(?:^|(?<=;))\s*"
        r"(?:data\s+(?!=)\S|\bproc\s+\w+|\brsubmit\b|%macro\s+\w+)",
        _re.IGNORECASE | _re.MULTILINE,
    )
    _TERM_RUNQUIT = _re.compile(
        r"(?:^|(?<=;))\s*(?:run|quit)\s*;",
        _re.IGNORECASE | _re.MULTILINE,
    )
    _TERM_ENDRSUBMIT = _re.compile(
        r"^\s*endrsubmit\s*;", _re.IGNORECASE | _re.MULTILINE
    )
    _TERM_MEND = _re.compile(
        r"^\s*%mend\b[^;]*;", _re.IGNORECASE | _re.MULTILINE
    )

    blocks: list[Block] = []
    pos = 0
    global_start = 0
    step_num = 0
    n = len(clean)

    while pos < n:
        m_start = _STARTERS.search(masked, pos)
        if m_start is None:
            tail = clean[pos:].strip()
            if tail:
                blocks.append(Block(f"globals_{step_num}", clean[pos:], pos))
            break

        start_pos = m_start.start()
        globals_text = clean[global_start:start_pos].strip()
        if globals_text:
            blocks.append(
                Block(
                    f"globals_{step_num}",
                    clean[global_start:start_pos],
                    global_start,
                )
            )
            step_num += 1

        raw = m_start.group(0).strip().lower()
        # DATA/PROC also end implicitly at the next step boundary;
        # RSUBMIT/%MACRO have explicit end tokens and legally nest steps.
        implicit_end = True
        if raw.startswith("data"):
            step_name = f"data_{step_num}"
            terminator = _TERM_RUNQUIT
        elif raw.startswith("rsubmit"):
            step_name = f"rsubmit_{step_num}"
            terminator = _TERM_ENDRSUBMIT
            implicit_end = False
        elif raw.startswith("%macro"):
            m_mac = patterns.MACRO_DEF.match(raw)
            mac = m_mac.group(1) if m_mac else "anon"
            step_name = f"macro_{mac}_{step_num}"
            terminator = _TERM_MEND
            implicit_end = False
        else:
            m_proc = _re.match(r"proc\s+(\w+)", raw, _re.IGNORECASE)
            ptype = m_proc.group(1).upper() if m_proc else "UNKNOWN"
            step_name = f"{ptype}_{step_num}"
            # PROC SQL ends with QUIT; other PROCs end with RUN; accept both
            terminator = _TERM_RUNQUIT

        m_end = terminator.search(masked, start_pos)
        m_next = (
            _STARTERS.search(masked, m_start.end()) if implicit_end else None
        )
        if m_next is not None and (
            m_end is None or m_next.start() < m_end.start()
        ):
            end_pos = m_next.start()
            blocks.append(
                Block(step_name, clean[start_pos:end_pos], start_pos)
            )
            pos = end_pos
            global_start = end_pos
            step_num += 1
        elif m_end is None:
            blocks.append(Block(step_name, clean[start_pos:], start_pos))
            pos = n
            global_start = n
        else:
            end_pos = m_end.end()
            blocks.append(
                Block(step_name, clean[start_pos:end_pos], start_pos)
            )
            pos = end_pos
            global_start = end_pos
            step_num += 1

    return blocks or [Block("step_1", code, 0)]
