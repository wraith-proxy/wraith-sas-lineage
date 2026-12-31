"""Canonical data model: mirrors provenance.json and the Turso schema."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum, StrEnum, auto
from pathlib import Path

from sas_lineage.secrets import blank_all


class Layer(StrEnum):
    """Data layer classification for SAS tables.

    Each value names the layer a table sits in, from raw data to the mart.
    """

    RAW = "RAW"
    ODS = "ODS"
    STG = "STG"
    MART = "MART"


class StepType(StrEnum):
    """SAS step type that produced a lineage hop.

    Each value names one kind of SAS step, or OTHER for any other step.
    """

    DATA = "DATA"
    PROC_SQL = "PROC_SQL"
    PROC_FORMAT = "PROC_FORMAT"
    PROC_SORT = "PROC_SORT"
    SCD2 = "SCD2"
    RSUBMIT = "RSUBMIT"
    OTHER = "OTHER"


class UnmappableReason(StrEnum):
    """Reason a column or step could not be fully resolved.

    Each value says what is unsure about the column or step.
    """

    MACRO_UNRESOLVED = "macro_unresolved"
    DYNAMIC_COLUMN_NAME = "dynamic_column_name"
    HAND_WRITTEN_CODE = "hand_written_code"
    REMOTE_EXECUTION = "remote_execution"
    STEP_COUNT_MISMATCH = "step_count_mismatch"
    MULTI_SOURCE = "multi_source"


class Taking(Enum):
    """How a step takes a value unchanged: a row of `inheritance.RULES`.

    No file holds it, so it is no StrEnum.
    """

    COPY = auto()
    LATER = auto()
    APPEND = auto()
    ASSIGNMENT = auto()
    SUMMARY = auto()
    UNTOLD = auto()
    UNFORMATTED = auto()
    GONE = auto()  # by a table that its job makes again before it is read


class NoStatementReason(StrEnum):
    """Why a hop has no Statement.

    Not an UnmappableReason, which says what is unsure about the hop itself.
    """

    LOG_ORIGIN = "log_origin"
    MACRO_UNRESOLVED = "macro_unresolved"
    NO_CODE = "no_code"


class FlagReason(StrEnum):
    """Every reason a Flag can carry: UnmappableReason plus metadata ones.

    Each value names one thing a person should review.
    """

    MACRO_UNRESOLVED = "macro_unresolved"
    DYNAMIC_COLUMN_NAME = "dynamic_column_name"
    HAND_WRITTEN_CODE = "hand_written_code"
    REMOTE_EXECUTION = "remote_execution"
    INCLUDE_BY_NAME = "include_by_name"
    STEP_COUNT_MISMATCH = "step_count_mismatch"
    MULTI_SOURCE = "multi_source"
    CUSTOM_TRANSFORM_UNMAPPED = "custom_transform_unmapped"
    SOURCE_STALE = "source_stale"
    MEMBERSHIP_MISMATCH = "membership_mismatch"
    JOB_IN_TWO_FLOWS = "job_in_two_flows"
    JOB_NOT_RETURNED = "job_not_returned"
    STEP_DISAGREEMENT = "step_disagreement"
    COLUMNS_EXPORT_DISAGREEMENT = "columns_export_disagreement"
    LIBREF_ALIAS = "libref_alias"
    META_ID_CONFLICT = "meta_id_conflict"
    UNRESOLVED_LIBREF = "unresolved_libref"
    JOB_NAME_MISMATCH = "job_name_mismatch"
    LIBREF_CONFLICT = "libref_conflict"
    UNSTITCHED_HOP = "unstitched_hop"
    INVARIANT_VIOLATED = "invariant_violated"
    QUERY_ALIAS_REBOUND = "query_alias_rebound"
    MULTI_WRITER_TEMP_COLUMN = "multi_writer_temp_column"
    WRITE_ORDER_UNKNOWN = "write_order_unknown"
    LITERAL_ONLY_TEMP_TABLE = "literal_only_temp_table"
    UNREACHED_TEMP_TABLE = "unreached_temp_table"
    CODE_SOURCE_MISMATCH = "code_source_mismatch"
    LOG_ONLY_PROVENANCE = "log_only_provenance"
    DUPLICATE_JOB_STEM = "duplicate_job_stem"
    INVENTORY_ROW_SKIPPED = "inventory_row_skipped"
    KIND_CONFLICT = "kind_conflict"
    CODE_LOG_DISAGREEMENT = "code_log_disagreement"


class GapReason(StrEnum):
    """Why a trail breaks at a Gap.

    Each value names the reason the trail cannot go on past the Gap.
    """

    MACRO_NOT_SUPPLIED = "macro_not_supplied"
    STEP_NOT_READ = "step_not_read"
    DYNAMIC_COLUMN_NAME = "dynamic_column_name"
    NO_SOURCE_FOUND = "no_source_found"
    NO_STATEMENT = "no_statement"
    JOB_NOT_SUPPLIED = "job_not_supplied"


class Evidence(StrEnum):
    """Where a lineage edge was derived from.

    Each value names one source of evidence for the edge.
    """

    METADATA_MACRO = "metadata_macro"
    METADATA_QUERY = "metadata_query"
    PARSED_SQL = "parsed_sql"
    LOG_CONFIRMED = "log_confirmed"
    PERSON_CONFIRMED = "person_confirmed"
    COLUMNS_EXPORT = "columns_export"


class Frequency(StrEnum):
    """Inferred run cadence for a SAS job.

    Each value names one how often the job runs.
    """

    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUAL = "annual"


@dataclass
class Table:
    """A SAS dataset (libref.name) discovered during parsing.

    Each table is one dataset, with its path and what is known about it.
    """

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
    description: str | None = None
    """What the table is, and in ``description_evidence`` who says so."""
    description_evidence: str | None = None
    grain: list[str] | None = None
    """The columns whose values no two rows share."""
    grain_evidence: str | None = None
    grain_doubt: str | None = None
    """Why a data product has no grain."""
    is_exported: bool = False
    """A step writes it out to a file."""


@dataclass
class LibrefAlias:
    """Two local tables behind different librefs on one resolved path.

    The two tables are the same data, reached by two names.
    """

    table_id_a: str
    table_id_b: str
    path: str


class Kind(StrEnum):
    """What a column means; `data_type` is what SAS stores.

    Each value names one kind of content a column holds.
    """

    TEXT = "text"
    NUMBER = "number"
    DATE = "date"
    DATETIME = "datetime"
    TIME = "time"


@dataclass
class Column:
    """A column within a discovered SAS table.

    Each column carries its name, type and the facts known about it.
    """

    id: str
    table_id: str
    name: str
    layer: Layer
    data_type: str
    nullable: bool
    """False where a `not null` or primary key constraint says so."""
    ordinal: int | None = None
    """1-based metadata column order; None when unknown."""
    generated_in: list[str] = field(default_factory=list)
    """Jobs that make the column from nothing they read: a literal, a
    counter, a generated key or the clock. The trail ends there."""
    # A Column family: its `naming` columns, `prefix` and `suffix`. In a
    # file only for a family.
    family: dict | None = None
    # A name a Column family stands for. In a file only where True.
    member: bool = False
    format: str | None = None
    """The SAS format as written, such as ``DATE9.``."""
    format_evidence: str | None = None
    """Where the format was seen, such as ``metadata_run``."""
    length: int | None = None
    """Bytes SAS stores."""
    length_evidence: str | None = None
    label: str | None = None
    """The SAS label, without its quotes."""
    label_evidence: str | None = None
    primary_key_position: int | None = None
    """1-based place in the table's primary key; None outside it."""
    kind: Kind | None = None
    kind_evidence: str | None = None
    """Where the fact the kind rests on was seen: the type for CHAR, the
    format otherwise."""
    stated_by_job: list[dict] = field(default_factory=list)
    """``job_id``, ``fact`` and ``value`` of each job, for a fact that jobs
    state differently and none is chosen."""
    seen: dict = field(default_factory=dict, repr=False, compare=False)
    """What readers saw, for `column_types`; never written."""
    person_confirmed_in: list[str] = field(default_factory=list)
    """Jobs of `generated_in` that a person's answer put there."""


@dataclass
class Flow:
    """A DI flow named by the metadata run's existing output.

    Each flow groups the jobs that run together.
    """

    id: str
    name: str
    meta_id: str | None = None


@dataclass
class Trigger:
    """What starts a job: type is time, file or dependency; raw text kept.

    The raw text is kept as written, so the trigger can be shown as it was.
    """

    type: str
    raw_text: str


@dataclass
class Job:
    """A SAS program (file stem) processed by the parser.

    Each job reads and writes the tables named in its inputs and outputs.
    """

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
    """Where a Statement sits: a file, with its line span.

    A location with no path is a place in the job's own code.
    """

    kind: str
    start_line: int
    end_line: int
    path: str | None = None
    metadata_object_id: str | None = None


@dataclass
class Statement:
    """The whole DATA step or SQL statement that produced a hop.

    Kept verbatim, but for blanked passwords.
    """

    id: str
    job_id: str
    text: str
    location: StatementLocation
    query_aliases: list = field(default_factory=list)
    # {name, value} of each macro variable in `text` whose value is known.
    macro_values: list = field(default_factory=list)
    # The tables the step writes. A Statement no hop points at is kept for
    # these: its step only filters or removes rows.
    writes: list[str] = field(default_factory=list)


@dataclass
class ChainStatement:
    """One SAS statement of a hop's Statement chain.

    Each link keeps the statement's text and where it sits in the code.
    """

    location: StatementLocation
    text: str


@dataclass
class LineageChain:
    """One hop in the column-level lineage chain from source to MART.

    Each hop links a mart column to the source column it is taken from.
    """

    id: str
    mart_column_id: str
    source_column_id: str
    chain_order: int
    job_id: str
    step_name: str
    step_type: StepType
    transformation_logic: str
    unmappable_reason: UnmappableReason | None = None
    evidence: Evidence | None = None
    hop_id: str = ""
    transform_type: str | None = None
    confirmed_by: set[Evidence] = field(default_factory=set)
    statement_id: str | None = None
    no_statement_reason: NoStatementReason | None = None
    # Left out of files: how the value is taken (None: not a plain copy),
    # and the place of the source among the inputs of its step.
    how: Taking | None = None
    place: int = 0
    # The source only chooses the value, as the column a condition reads
    # does. In a file only where true.
    choosing: bool = False
    # What a person's answer gave, and its source, where the hop rests on
    # that. In a file only where there is one.
    answer_source: str = ""
    # The SAS statements the value rests on. In a file only where there
    # are some.
    statement_chain: list[ChainStatement] = field(default_factory=list)
    # The value is the source's own, though `transformation_logic` is the
    # text of the statements that copy it. In a file only where true.
    plain_copy: bool = False
    # The hops that write the source and are in force where this hop's
    # step reads it.
    fed_by: list[str] = field(default_factory=list)
    # The write in force there took no column, so `fed_by` names none. In a
    # file only where true.
    fed_by_no_column: bool = False
    # Left out of files: which run of a step wrote this, and the runs in
    # force at its source (None: not known). See `parser.write_order`.
    run: tuple[int, int] | None = None
    fed: frozenset[tuple[int, int]] | None = None


@dataclass
class StatementDraft:
    """A Statement an extractor found, before the builder gives it an id.

    It owns the edges it produced: the builder mints the Statement from
    `span` and stamps its id on each of them.
    """

    span: Span
    edges: list[LineageChain]
    query_aliases: dict[str, str] = field(default_factory=dict)
    # the `%include`d file the code is in, with its first and last line
    pasted: tuple[Path, int, int] | None = None
    # (job id, table id) of a step to keep the Statement of even if it
    # feeds no hop.
    writes: tuple[str, str] | None = None
    # ids of the tables this one statement reads; None where the reader
    # does not tell one statement of a step from another
    reads: list[str] | None = None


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
class Gap:
    """A hop missing from the trail.

    It says where the trail breaks, why, and the tables the trail goes on to.
    No `source_table_ids` means its end is unknown.

    `column_id` is None when no column of the table is known.
    """

    id: str
    job_id: str
    step_name: str
    table_id: str
    column_id: str | None
    reason: GapReason
    context: str
    macro: str | None = None
    location: StatementLocation | None = None
    source_table_ids: list[str] = field(default_factory=list)


@dataclass
class QualityRule:
    """A data quality check extracted from a SAS job.

    The rule keeps its name and definition as the job states them.
    """

    id: str
    job_id: str
    rule_name: str
    rule_definition: str
    applies_to_column_id: str | None = None


@dataclass
class Flag:
    """An item that could not be fully parsed and needs human review.

    The flag names the ref it is on, why, and a snippet of the code.
    """

    ref_id: str
    reason: FlagReason
    context: str
    snippet: str


@dataclass
class ReconciliationResult:
    """Summary of parser output vs Excel mapping reconciliation.

    It counts the matches and lists each mismatch between the two sources.
    """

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
    """The metadata run behind this output; null when there was none.

    It records when the run was extracted and when the output was last
    modified.
    """

    run_id: str
    extracted_at: str | None
    existing_output_modified_at: str | None


@dataclass
class ProvenanceMeta:
    """Metadata header written into every provenance.json output.

    It says when the output was made, by which parser, and for which estate.
    """

    generated_at: str
    parser_version: str
    estate: str
    job_count: int
    flow_count: int
    metadata_run: MetadataRunMeta | None = None


@dataclass
class Provenance:
    """Root container for all lineage data emitted by the parser.

    Each list holds one kind of record; the meta header describes them all.
    """

    meta: ProvenanceMeta
    tables: list[Table] = field(default_factory=list)
    columns: list[Column] = field(default_factory=list)
    jobs: list[Job] = field(default_factory=list)
    flows: list[Flow] = field(default_factory=list)
    libref_aliases: list[LibrefAlias] = field(default_factory=list)
    statements: list[Statement] = field(default_factory=list)
    lineage_chain: list[LineageChain] = field(default_factory=list)
    table_lineage: list[TableLineage] = field(default_factory=list)
    gaps: list[Gap] = field(default_factory=list)
    quality_rules: list[QualityRule] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)
    reconciliation: ReconciliationResult = field(
        default_factory=ReconciliationResult
    )

    def to_dict(self) -> dict:
        """The document every output is built from, passwords blanked.

        Returns:
            The provenance as a dict, with the fields that are empty or only
            used in memory left out.
        """
        doc = blank_all(asdict(self))
        for hop in doc["lineage_chain"]:
            del hop["how"], hop["place"], hop["run"], hop["fed"]
            for name in (
                "fed_by_no_column",
                "choosing",
                "answer_source",
                "plain_copy",
            ):
                if not hop[name]:
                    del hop[name]
            if not hop["statement_chain"]:
                del hop["statement_chain"]
            for link in hop.get("statement_chain", []):
                link["location"] = {
                    k: v for k, v in link["location"].items() if v is not None
                }
        for column in doc["columns"]:
            if not column["family"]:
                del column["family"]
            if not column["member"]:
                del column["member"]
        for table in doc["tables"]:
            for name in (
                "description",
                "description_evidence",
                "grain",
                "grain_evidence",
                "grain_doubt",
            ):
                if table[name] is None:
                    del table[name]
        for column in doc["columns"]:
            del column["seen"]
            if not column["stated_by_job"]:
                del column["stated_by_job"]
            for name in (
                "format",
                "format_evidence",
                "length",
                "length_evidence",
                "label",
                "label_evidence",
                "kind",
                "kind_evidence",
                "primary_key_position",
            ):
                if column[name] is None:
                    del column[name]
        if doc["reconciliation"]["inventory_tables"] is None:
            del doc["reconciliation"]["inventory_tables"]
        for placed in (*doc["statements"], *doc["gaps"]):
            if location := placed["location"]:
                placed["location"] = {
                    k: v for k, v in location.items() if v is not None
                }
        return doc

    def to_json(self, indent: int = 2) -> str:
        """Serialise the provenance to JSON text.

        Args:
            indent: The number of spaces each level of nesting is indented by.

        Returns:
            The JSON text of the provenance from to_dict.
        """
        return json.dumps(self.to_dict(), indent=indent, default=sorted)
