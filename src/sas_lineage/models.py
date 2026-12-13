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
    TABLE_ALIAS = "table_alias"
    META_ID_CONFLICT = "meta_id_conflict"
    UNRESOLVED_LIBREF = "unresolved_libref"
    JOB_NAME_MISMATCH = "job_name_mismatch"
    LIBREF_CONFLICT = "libref_conflict"
    UNSTITCHED_HOP = "unstitched_hop"
    INVARIANT_VIOLATED = "invariant_violated"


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
class TableAlias:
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
    triggers: list[Trigger] = field(default_factory=list)
    inputs: set[str] = field(default_factory=set)
    outputs: set[str] = field(default_factory=set)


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
    mismatches: list[str] = field(default_factory=list)
    parser_only: list[str] = field(default_factory=list)
    excel_only: list[str] = field(default_factory=list)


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
    table_aliases: list[TableAlias] = field(default_factory=list)
    lineage_chain: list[LineageChain] = field(default_factory=list)
    table_lineage: list[TableLineage] = field(default_factory=list)
    quality_rules: list[QualityRule] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)
    reconciliation: ReconciliationResult = field(
        default_factory=ReconciliationResult
    )

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, default=sorted)
