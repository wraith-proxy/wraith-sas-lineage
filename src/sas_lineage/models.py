"""Canonical data model: mirrors provenance.json and the Turso schema."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import StrEnum


class Layer(StrEnum):
    """Data layer classification for SAS tables."""

    RAW = "RAW"
    ODS = "ODS"
    STG = "STG"
    MART = "MART"


class StepType(StrEnum):
    """SAS step type that produced a lineage hop."""

    DATA = "DATA"
    PROC_SQL = "PROC_SQL"
    PROC_FORMAT = "PROC_FORMAT"
    PROC_SORT = "PROC_SORT"
    SCD2 = "SCD2"
    RSUBMIT = "RSUBMIT"
    OTHER = "OTHER"


class UnmappableReason(StrEnum):
    """Reason a column or step could not be fully resolved."""

    MACRO_UNRESOLVED = "macro_unresolved"
    DYNAMIC_COLUMN_NAME = "dynamic_column_name"
    HAND_WRITTEN_CODE = "hand_written_code"
    REMOTE_EXECUTION = "remote_execution"
    STEP_COUNT_MISMATCH = "step_count_mismatch"
    MULTI_SOURCE = "multi_source"


class NoStatementReason(StrEnum):
    """Why a hop has no Statement; not an UnmappableReason, which drops it
    from OpenLineage. These hops are still emitted."""

    LOG_ORIGIN = "log_origin"
    MACRO_UNRESOLVED = "macro_unresolved"
    NO_CODE = "no_code"


class FlagReason(StrEnum):
    """Every reason a Flag can carry: UnmappableReason plus metadata ones."""

    MACRO_UNRESOLVED = "macro_unresolved"
    DYNAMIC_COLUMN_NAME = "dynamic_column_name"
    HAND_WRITTEN_CODE = "hand_written_code"
    REMOTE_EXECUTION = "remote_execution"
    STEP_COUNT_MISMATCH = "step_count_mismatch"
    MULTI_SOURCE = "multi_source"
    CUSTOM_TRANSFORM_UNMAPPED = "custom_transform_unmapped"
    SOURCE_STALE = "source_stale"
    MEMBERSHIP_MISMATCH = "membership_mismatch"
    JOB_IN_TWO_FLOWS = "job_in_two_flows"
    JOB_NOT_RETURNED = "job_not_returned"
    STEP_DISAGREEMENT = "step_disagreement"
    LIBREF_ALIAS = "libref_alias"
    META_ID_CONFLICT = "meta_id_conflict"
    UNRESOLVED_LIBREF = "unresolved_libref"
    JOB_NAME_MISMATCH = "job_name_mismatch"
    LIBREF_CONFLICT = "libref_conflict"
    UNSTITCHED_HOP = "unstitched_hop"
    INVARIANT_VIOLATED = "invariant_violated"
    QUERY_ALIAS_REBOUND = "query_alias_rebound"
    MULTI_WRITER_TEMP_COLUMN = "multi_writer_temp_column"
    LITERAL_ONLY_TEMP_TABLE = "literal_only_temp_table"
    UNREACHED_TEMP_TABLE = "unreached_temp_table"
    CODE_SOURCE_MISMATCH = "code_source_mismatch"
    LOG_ONLY_PROVENANCE = "log_only_provenance"
    DUPLICATE_JOB_STEM = "duplicate_job_stem"
    INVENTORY_ROW_SKIPPED = "inventory_row_skipped"


class Evidence(StrEnum):
    """Where a lineage edge was derived from."""

    METADATA_MACRO = "metadata_macro"
    METADATA_QUERY = "metadata_query"
    PARSED_SQL = "parsed_sql"
    LOG_CONFIRMED = "log_confirmed"


class Frequency(StrEnum):
    """Inferred run cadence for a SAS job."""

    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"


@dataclass
class Table:
    """A SAS dataset (libref.name) discovered during parsing."""

    id: str
    name: str
    libref: str
    engine: str
    path: str
    layer: Layer
    is_remote: bool
    meta_id: str | None = None
    is_intermediate: bool = False
    path_resolved: str = ""


@dataclass
class LibrefAlias:
    """Two local tables behind different librefs on one resolved path."""

    table_id_a: str
    table_id_b: str
    path: str


@dataclass
class Column:
    """A column within a discovered SAS table."""

    id: str
    table_id: str
    name: str
    layer: Layer
    data_type: str
    nullable: bool
    ordinal: int | None = None
    """1-based metadata column order; None when unknown."""


@dataclass
class Flow:
    """A DI flow named by the metadata run's existing output."""

    id: str
    name: str
    meta_id: str | None = None


@dataclass
class Trigger:
    """What starts a job: type is time, file or dependency; raw text kept."""

    type: str
    raw_text: str


@dataclass
class Job:
    """A SAS program (file stem) processed by the parser."""

    id: str
    name: str
    flow_id: str | None
    frequency: Frequency | None
    frequency_evidence: list[str] = field(default_factory=list)
    owner: str | None = None
    domain: str | None = None
    meta_id: str | None = None
    folder_path: str | None = None
    flow_names: list[str] = field(default_factory=list)
    triggers: list[Trigger] = field(default_factory=list)
    inputs: set[str] = field(default_factory=set)
    outputs: set[str] = field(default_factory=set)


@dataclass
class Span:
    """A character range of a step's code block: where a Statement sits.

    Offsets are relative to the block the extractor was given.
    """

    start: int
    end: int


@dataclass
class StatementLocation:
    """Where a Statement sits: a file, with its line span."""

    kind: str
    start_line: int
    end_line: int
    path: str | None = None
    metadata_object_id: str | None = None


@dataclass
class Statement:
    """The whole DATA step or SQL statement that produced a hop, verbatim."""

    id: str
    job_id: str
    text: str
    location: StatementLocation
    query_aliases: list = field(default_factory=list)


@dataclass
class LineageChain:
    """One hop in the column-level lineage chain from source to MART."""

    id: str
    mart_column_id: str
    source_column_id: str
    chain_order: int
    job_id: str
    step_name: str
    step_type: StepType
    transformation_logic: str
    data_type_at_step: str | None = None
    nullable_at_step: bool | None = None
    unmappable_reason: UnmappableReason | None = None
    evidence: Evidence | None = None
    hop_id: str = ""
    transform_type: str | None = None
    confirmed_by: set[Evidence] = field(default_factory=set)
    statement_id: str | None = None
    no_statement_reason: NoStatementReason | None = None


@dataclass
class StatementDraft:
    """A Statement an extractor found, before the builder gives it an id.

    It owns the edges it produced: the builder mints the Statement from
    `span` and stamps its id on each of them.
    """

    span: Span
    edges: list[LineageChain]
    query_aliases: dict[str, str] = field(default_factory=dict)


@dataclass
class TableLineage:
    """A table-level edge (source table → target table) within one step.

    Carries DI-header and SYSLAST derived flow so user-written steps with
    no column mapping still contribute lineage.
    """

    id: str
    source_table_id: str
    target_table_id: str
    job_id: str
    step_name: str
    transform_type: str
    evidence: Evidence | None = None


@dataclass
class QualityRule:
    """A data quality check extracted from a SAS job."""

    id: str
    job_id: str
    rule_name: str
    rule_definition: str
    applies_to_column_id: str | None = None


@dataclass
class Flag:
    """An item that could not be fully parsed and needs human review."""

    ref_id: str
    reason: FlagReason
    context: str
    snippet: str


@dataclass
class ReconciliationResult:
    """Summary of parser output vs Excel mapping reconciliation."""

    excel_supplied: bool = False
    matches: int = 0
    mismatches: list[dict] = field(default_factory=list)
    parser_only: list[dict] = field(default_factory=list)
    excel_only: list[dict] = field(default_factory=list)
    workbooks: list[dict] = field(default_factory=list)
    unmatched_workbooks: list[dict] = field(default_factory=list)
    workbook_conflicts: list[dict] = field(default_factory=list)
    inventory_tables: dict | None = None


@dataclass
class MetadataRunMeta:
    """The metadata run behind this output; null when there was none."""

    run_id: str
    extracted_at: str | None
    existing_output_modified_at: str | None


@dataclass
class ProvenanceMeta:
    """Metadata header written into every provenance.json output."""

    generated_at: str
    parser_version: str
    estate: str
    job_count: int
    flow_count: int
    metadata_run: MetadataRunMeta | None = None


@dataclass
class Provenance:
    """Root container for all lineage data emitted by the parser."""

    meta: ProvenanceMeta
    tables: list[Table] = field(default_factory=list)
    columns: list[Column] = field(default_factory=list)
    jobs: list[Job] = field(default_factory=list)
    flows: list[Flow] = field(default_factory=list)
    libref_aliases: list[LibrefAlias] = field(default_factory=list)
    statements: list[Statement] = field(default_factory=list)
    lineage_chain: list[LineageChain] = field(default_factory=list)
    table_lineage: list[TableLineage] = field(default_factory=list)
    quality_rules: list[QualityRule] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)
    reconciliation: ReconciliationResult = field(
        default_factory=ReconciliationResult
    )

    def to_dict(self) -> dict:
        doc = asdict(self)
        if doc["reconciliation"]["inventory_tables"] is None:
            del doc["reconciliation"]["inventory_tables"]
        for statement in doc["statements"]:
            location = statement["location"]
            statement["location"] = {
                k: v for k, v in location.items() if v is not None
            }
        return doc

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, default=sorted)
