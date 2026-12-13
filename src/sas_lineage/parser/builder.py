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
from pathlib import Path

from sas_lineage import __version__
from sas_lineage.flag_refs import StepRef, job_ref, table_ref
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
    Provenance,
    ProvenanceMeta,
    QualityRule,
    ReconciliationResult,
    StepType,
    Table,
    TableLineage,
)
from sas_lineage.parser import freshness, patterns
from sas_lineage.parser.di_headers import harvest_di_headers
from sas_lineage.parser.edge_merge import (
    CustomUse,
    merge_log_edges,
    merge_metadata_edges,
    reconcile_declared_edges,
    stitch_chains,
)
from sas_lineage.parser.extractor import StepExtractor
from sas_lineage.parser.extractors.libname import LibnameExtractor
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.metadata_run import (
    ExistingJob,
    MetadataRun,
    MetaJob,
    load_run,
)
from sas_lineage.parser.metadata_steps import (
    MetaColumn,
    MetaStep,
    MetaTable,
    read_steps,
)
from sas_lineage.parser.table_identity import (
    LibrefScope,
    TableMint,
    find_aliases,
)
from sas_lineage.parser.walker import JobPair, walk_pairs

_STEP_TYPES = {
    "Sort": StepType.PROC_SORT,
    "SCD Type 2 Loader": StepType.SCD2,
}


class ProvenanceBuilder:
    """Orchestrate extractors over a SAS code dir into a Provenance."""

    def __init__(
        self,
        code_dir: Path | None,
        log_dir: Path | None,
        estate: str,
        scope: LibrefScope | None = None,
        metadata_run: Path | None = None,
    ) -> None:
        self.code_dir = code_dir
        self.log_dir = log_dir
        self.metadata_run = metadata_run
        self.estate = estate
        self._extractors: list[StepExtractor] = []
        self._scope = scope or LibrefScope()

        self._tables: dict[str, Table] = {}
        self._resolvers: dict[str, LogResolver] = {}
        self._columns: dict[str, Column] = {}
        self._jobs: dict[str, Job] = {}
        self._edges: list[LineageChain] = []
        self._table_edges: list[TableLineage] = []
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
            code_dir, log_dir, estate=estate, metadata_run=metadata_run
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
        for lib in run.libraries if run else []:
            self._scope.add_metadata_library(lib)
        self._scope_phase(pairs)

        for pair in pairs:
            code = pair.code_path.read_text(errors="replace")
            resolver = LogResolver(pair.log_path)
            resolver.load_code_macros(code)
            job = self._build_job(pair.name, code, resolver)
            self._resolvers[job.id] = resolver
            resolver.mint = self._scope.mint_for(job.id)
            self._jobs[job.id] = job
            self._harvest_headers(code, job.id, resolver.mint)
            self._extract_from_job(code, resolver, job.id)
            self.row_counts.update(resolver.row_counts())
            self._check_step_count(job.id, code, resolver)

        if run:
            self._add_metadata_jobs(run)

        self._flag_scope_problems()
        aliases, alias_flags = find_aliases(self._tables.values())
        self._flags.extend(alias_flags)
        self._apply_table_layers()
        self._classify_intermediates()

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
            columns=list(self._columns.values()),
            jobs=list(self._jobs.values()),
            flows=self._flows,
            table_aliases=aliases,
            lineage_chain=self._stitched_chains(),
            table_lineage=self._table_edges,
            quality_rules=self._quality_rules,
            flags=self._flags,
            reconciliation=ReconciliationResult(),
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
        return chains

    def _scope_phase(self, pairs: list[JobPair]) -> None:
        """Collect every job's LIBNAME definitions before minting tables."""
        reader = LibnameExtractor()
        for pair in pairs:
            code = pair.code_path.read_text(errors="replace")
            resolver = LogResolver(pair.log_path)
            resolver.load_code_macros(code)
            job_id = make_job_id(pair.name)
            for step_name, block in _split_into_blocks(code):
                if step_name.startswith("globals_"):
                    resolver.apply_lets(block)
                if reader.can_extract(block):
                    for lib in reader.libraries(block, resolver):
                        self._scope.add_job_library(job_id, lib)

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

    def _existing_table_id(
        self, libref: str, name: str, files: dict[str, str], job_id: str
    ) -> str:
        named = make_table_id(libref, name)
        return files.get(named) or self._table_row(libref, name, job_id).id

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
        return edges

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

    def _table_row(self, libref: str, name: str, job_id: str) -> Table:
        """The Table row for a metadata table, minted like any other.

        A libref the scope cannot resolve is the normal case for a
        metadata-only run, so it is not flagged as unresolved.
        """
        if libref and self._scope.lookup(libref, job_id) is not None:
            table = self._scope.mint_for(job_id).table(libref, name)
        else:
            table = Table(
                id=make_table_id(libref, name),
                name=name,
                libref=libref,
                engine="BASE",
                path="",
                layer=Layer.RAW,
                is_remote=False,
            )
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
        self._extract_blocks(code, resolver, job_id, edges, False)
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
        self, job_id: str, code: str, resolver: LogResolver
    ) -> None:
        """Flag code-split steps that disagree with DATA/PROC log NOTEs."""
        log_steps = resolver.log_step_count()
        if not log_steps:
            return
        code_steps = sum(
            1
            for step_name, _ in _split_into_blocks(code)
            if not step_name.startswith("globals")
        )
        if code_steps != log_steps:
            self._flags.append(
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
        self, code: str, job_id: str, mint: TableMint
    ) -> None:
        """DI boxed-header pre-pass on RAW code (headers are comments)."""
        harvest = harvest_di_headers(code, job_id, mint)
        for t in harvest.tables:
            existing = self._tables.setdefault(t.id, t)
            if existing.meta_id is None:
                existing.meta_id = t.meta_id
        for c in harvest.columns:
            self._columns.setdefault(c.id, c)
        self._table_edges.extend(harvest.table_edges)
        self._edges.extend(harvest.column_edges)
        self._flags.extend(harvest.flags)

    def _extract_from_job(
        self, code: str, resolver: LogResolver, job_id: str
    ) -> None:
        self._extract_blocks(code, resolver, job_id, self._edges, True)

        executed = resolver.executed_code()
        if executed:
            log_edges: list[LineageChain] = []
            self._extract_blocks(executed, resolver, job_id, log_edges, False)
            self._edges, flags = merge_log_edges(self._edges, log_edges)
            self._flags.extend(flags)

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
        keep_flags: bool,
    ) -> None:
        blocks = _split_into_blocks(code)
        for position, (step_name, block) in enumerate(blocks, start=1):
            step = StepRef(job_id, position=position)
            if step_name.startswith("globals_"):
                resolver.apply_lets(block)
            for extractor in self._extractors:
                if extractor.can_extract(block):
                    tables, columns, lineage, flags = extractor.extract(
                        block, resolver, step, step_name
                    )
                    for t in tables:
                        self._tables.setdefault(t.id, t)
                    for c in columns:
                        if c.data_type == "UNKNOWN":
                            logged = resolver.datatype(c.name)
                            if logged:
                                c.data_type = logged
                        self._columns.setdefault(c.id, c)
                    edge_sink.extend(
                        e
                        for e in lineage
                        if not self._touches_scd2_scratch(e, resolver)
                    )
                    if keep_flags:
                        self._flags.extend(flags)


def _strip_comments(code: str) -> str:
    """Remove every SAS comment form before block splitting.

    /* ... */ (balanced and unterminated), %* ...; macro comments, and
    * ...; statement comments. Stripping these keeps starters/terminators
    from matching commented-out code.
    """
    clean = patterns.C_COMMENT_FULL.sub("", code)

    open_m = patterns.C_COMMENT_OPEN.search(clean)
    if open_m and not patterns.C_COMMENT_CLOSE.search(clean, open_m.end()):
        clean = clean[: open_m.start()]

    kept = [
        line
        for line in clean.splitlines(keepends=True)
        if not patterns.MACRO_COMMENT.match(line)
        and not patterns.STMT_COMMENT.match(line)
    ]
    return "".join(kept)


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


def _split_into_blocks(code: str) -> list[tuple[str, str]]:
    """
    Split SAS source into (step_name, block) pairs.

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

    blocks: list[tuple[str, str]] = []
    pos = 0
    global_start = 0
    step_num = 0
    n = len(clean)

    while pos < n:
        m_start = _STARTERS.search(masked, pos)
        if m_start is None:
            tail = clean[pos:].strip()
            if tail:
                blocks.append((f"globals_{step_num}", clean[pos:]))
            break

        start_pos = m_start.start()
        globals_text = clean[global_start:start_pos].strip()
        if globals_text:
            blocks.append(
                (f"globals_{step_num}", clean[global_start:start_pos])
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
            blocks.append((step_name, clean[start_pos:end_pos]))
            pos = end_pos
            global_start = end_pos
            step_num += 1
        elif m_end is None:
            blocks.append((step_name, clean[start_pos:]))
            pos = n
            global_start = n
        else:
            end_pos = m_end.end()
            blocks.append((step_name, clean[start_pos:end_pos]))
            pos = end_pos
            global_start = end_pos
            step_num += 1

    return blocks or [("step_1", code)]
