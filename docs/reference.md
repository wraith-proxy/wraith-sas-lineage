# 👻 Technical Reference

## provenance.json schema

Full JSON Schema at `schema/provenance.schema.json` (draft/2020-12).

### Top-level structure

```json
{
  "meta": { ... },
  "tables": [ ... ],
  "columns": [ ... ],
  "jobs": [ ... ],
  "flows": [ ... ],
  "libref_aliases": [ ... ],
  "statements": [ ... ],
  "lineage_chain": [ ... ],
  "table_lineage": [ ... ],
  "quality_rules": [ ... ],
  "flags": [ ... ],
  "reconciliation": { ... }
}
```

### `meta`

| Field | Type | Description |
|---|---|---|
| `generated_at` | ISO 8601 string | UTC timestamp of the parse run |
| `parser_version` | string | `wraith-sas-lineage` version |
| `estate` | string | Estate identifier (e.g. `acme-sales`) |
| `job_count` | integer | Number of jobs parsed |
| `flow_count` | integer | Number of flows |
| `metadata_run` | object or null | `run_id`, `extracted_at`, `existing_output_modified_at` |

### `tables[]`

| Field | Type | Description |
|---|---|---|
| `id` | `tbl_<12hex>` | Content-hashed stable ID |
| `name` | string | Dataset name (uppercased) |
| `libref` | string | SAS library reference |
| `engine` | string | `BASE`, `DB2`, `ORACLE`, etc. |
| `path` | string | Filesystem path (if LIBNAME BASE) |
| `layer` | enum | `RAW`, `ODS`, `STG`, `MART` |
| `is_remote` | bool | `true` for SLIBREF / RSUBMIT tables |
| `meta_id` | string or null | SAS metadata object id |
| `is_intermediate` | bool | Temporary table |
| `path_resolved` | string | `path` with macros resolved |

### `columns[]`

| Field | Type | Description |
|---|---|---|
| `id` | `col_<12hex>` | Content-hashed stable ID |
| `table_id` | `tbl_<12hex>` | Parent table |
| `name` | string | Column name (uppercased) |
| `data_type` | string | `NUM`, `CHAR`, or BigQuery type |
| `nullable` | bool | |
| `layer` | enum | Inherited from parent table |
| `ordinal` | integer or null | Column order from metadata, from 1 |

### `jobs[]`

| Field | Type | Description |
|---|---|---|
| `id` | `job_<12hex>` | Content-hashed stable ID |
| `name` | string | Job name (SAS file stem) |
| `flow_id` | string or null | Flow scheduler flow ID |
| `frequency` | enum or null | `daily`, `weekly`, `monthly`, `quarterly`, `annual` |
| `frequency_evidence` | string[] | Evidence tokens (e.g. `name_token:daily`) |
| `owner` | string or null | Job owner (to be populated post-parse) |
| `domain` | string or null | Business domain |
| `meta_id`, `folder_path` | string or null | From metadata |
| `flow_names` | string[] | Every flow the job belongs to |
| `triggers` | object[] | `type` (`time`, `file`, `dependency`) and `raw_text` |
| `inputs`, `outputs` | string[] | Table ids named by metadata or the flow inventory |

### `flows[]`, `libref_aliases[]`, `table_lineage[]`

| Entry | Fields |
|---|---|
| `flows[]` | `id`, `name`, `meta_id` |
| `libref_aliases[]` | `table_id_a`, `table_id_b`, `path`: two tables on one path |
| `table_lineage[]` | `id`, `source_table_id`, `target_table_id`, `job_id`, `step_name`, `transform_type`, `evidence` |

### `statements[]`

The whole DATA step or SQL statement behind a hop, verbatim.

| Field | Type | Description |
|---|---|---|
| `id`, `job_id` | string | Identity |
| `text` | string | The code, macro references unexpanded |
| `location` | object | `kind`, `start_line`, `end_line`, and `path` or `metadata_object_id` |
| `query_aliases` | object[] | Each alias and the tables it resolves to |

### `lineage_chain[]`

| Field | Type | Description |
|---|---|---|
| `id` | `lc_<12hex>` | Content-hashed stable ID |
| `mart_column_id` | `col_<12hex>` | Terminal MART column |
| `source_column_id` | `col_<12hex>` | Source column at this hop |
| `chain_order` | integer | Position in the chain (0 = direct source) |
| `job_id` | `job_<12hex>` | Job that performs this transformation |
| `step_name` | string | Step identifier within the job (e.g. `step_1`, `SQL_01`) |
| `step_type` | enum | `DATA`, `PROC_SQL`, `PROC_FORMAT`, `PROC_SORT`, `SCD2`, `RSUBMIT`, `OTHER` |
| `transformation_logic` | string | Verbatim transformation: CASE expression, assignment, SELECT-list item, etc. |
| `data_type_at_step` | string or null | Column data type as inferred at this step (from PROC CONTENTS logs) |
| `nullable_at_step` | boolean or null | Whether column is nullable at this step |
| `unmappable_reason` | enum or null | If non-null, reason the chain hop could not be fully resolved |
| `evidence` | enum or null | `metadata_macro`, `metadata_query`, `parsed_sql`, `log_confirmed` |
| `confirmed_by` | string[] | Other evidence agreeing on the hop |
| `hop_id` | string | Id of the single step hop |
| `transform_type` | string or null | Transform that made the hop |
| `statement_id` | string or null | Entry in `statements[]` |
| `no_statement_reason` | enum or null | `log_origin`, `macro_unresolved`, `no_code` |

### `flags[]`

| Field | Type | Description |
|---|---|---|
| `ref_id` | string | ID of the referencing entity |
| `reason` | enum | See [Flags](usage.md#flags) |
| `context` | string | Human-readable explanation |
| `snippet` | string | Relevant code or log excerpt |

### `reconciliation`

Populated by `reconcile()` if an Excel mapping file is supplied.

| Field | Type | Description |
|---|---|---|
| `excel_supplied` | bool | Whether any workbook was read |
| `matches` | integer | Column pairs present in both parser output and a workbook, summed over workbooks |
| `mismatches` | object[] | One per (job, target) both sides know but disagree on: `job`, `target`, `parser` sources, and `workbooks` (each `workbook`, `sheet`, `kind`, `sources`) |
| `parser_only` | object[] | One per (job, target) the parser builds that a covering workbook has no row for: `job`, `target`, `parser`, `workbooks` (`workbook`, `sheet`) |
| `excel_only` | object[] | One per (job, target) a workbook lists that the parser did not build: `job`, `target`, `workbooks` (`workbook`, `sheet`, `sources`) |
| `workbooks` | object[] | Each reconciled workbook: `workbook`, `sheet` (the first sheet with source, target and job headers), `sheets` (every such sheet), `jobs`, `unknown_jobs`, `matches` |
| `unmatched_workbooks` | object[] | Workbooks left out: `reason` is `no_matching_sheet`, `no_known_job` or `unreadable` |
| `workbook_conflicts` | object[] | (job, target) pairs two workbooks give different sources: `job`, `target`, `workbooks` (`workbook`, `sheet`, `sources`) |
| `inventory_tables` | object | Only with `--flow-inventory`: `matches`, `inventory_only` and `parser_only` job tables (WORK and FILE left out on both sides) |

A workbook belongs to the jobs named in its job column that the parser or the flow inventory knows, not to its file name. No workbook outranks another.

---

## SQLite schema

`sas-map` applies `schema/turso.sql`. Loads are `INSERT OR REPLACE`, so a
rerun updates in place.

```mermaid
erDiagram
    tables ||--o{ columns : has
    tables ||--o{ libref_aliases : "same path"
    tables ||--o{ table_lineage : "source and target"
    jobs ||--o{ lineage_chain : performs
    jobs ||--o{ table_lineage : performs
    jobs ||--o{ quality_rules : has
    columns ||--o{ lineage_chain : "source and mart"
    columns ||--o{ quality_rules : "applies to"
    flags {
        TEXT id PK
        TEXT ref_id
        TEXT reason
    }
```

The columns of each table mirror the `provenance.json` fields above.

---

## Adding an extractor

Implement `StepExtractor` from `parser/extractor.py`:

```python
class StepExtractor(Protocol):
    def can_extract(self, code_block: str) -> bool: ...

    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult: ...
```

Register it in `ProvenanceBuilder.with_default_extractors`. Every extractor
that accepts a block runs on it. Return a `Flag` rather than raising.

The regexes are in `parser/patterns.py`.
