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
  "gaps": [ ... ],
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
| `description` | string | What the table is. Absent when the SAS does not say |
| `description_evidence` | enum | `proc_contents`, `code_statement`, `metadata_run` or `job_header` |
| `grain` | array of strings | Columns whose values no two rows share. See [Grain](#grain). `tables` in `lineage.db` holds it as JSON text |
| `grain_evidence` | enum | `primary_key`, `business_key`, `nodupkey`, `group_by` or `select_distinct` |
| `grain_doubt` | string | Why a persistent table has no `grain` |

#### Description

The first of these that says something: the data set label (a PROC CONTENTS
listing in a log, then `label=` on `data`, `create table` or PROC DATASETS
`modify`), the description in the metadata run, the comment at the top of a
job that writes the table (of a DI Studio header only its `Description`;
elsewhere a `Description:` or `Purpose:` line, else a comment at the top that
is not just above a step and is no licence or banner). A
label that only repeats the table's name says nothing. A job that writes the
table wins over one that only reads it, and where the writers differ no
description is given.

#### Grain

| Evidence | What shows it |
|---|---|
| `primary_key` | A primary key constraint |
| `business_key` | A DI Studio loader that updates and inserts by key, or an SCD Type 1 Loader |
| `nodupkey` | `proc sort nodupkey`, its `by` columns |
| `group_by` | `group by` with a summary function, every other column grouped or summed |
| `select_distinct` | `select distinct`, all its columns |

It holds for the table as last written. A step gives or keeps a grain only
when all of its text is read: a statement, word or data set option outside
the forms read (a macro call, `%include`, a name list such as `a:`, an
unknown option) ends it, and so does a step that is not sure to run. A
`length=` on a column of the grain ends it unless the column read is known
to be no longer. A primary key counts only where its statement is sure to
run: in open code or in a macro called there. A plain copy or a filter keeps it,
through WORK tables too, and renamed columns are named as the table has
them. No grain is given when a later step can add rows (PROC APPEND to a
table that is not empty, `insert into`, a join, a set operator, a `set` of
several tables, `output` in a loop), when the table does not keep a column of
it, when a step that writes the table is not read or runs under `%if`, `%do`
or a macro, or when two writers or two pieces of evidence differ. The
table is then in `tables_without_grain` of the gaps report with the reason.

### `columns[]`

| Field | Type | Description |
|---|---|---|
| `id` | `col_<12hex>` | Content-hashed stable ID |
| `table_id` | `tbl_<12hex>` | Parent table |
| `name` | string | Column name (uppercased) |
| `data_type` | string | `CHAR`, `NUM` or `UNKNOWN` |
| `nullable` | bool | `false` where a `not null` or primary key constraint says the column may not be missing, else `true`, also when nothing is stated. See [Constraints](#constraints) |
| `primary_key_position` | integer | Place in the table's primary key, from 1. Left out outside it |
| `layer` | enum | Inherited from parent table |
| `ordinal` | integer or null | Column order from metadata, from 1 |
| `format` | string | The SAS format as written, such as `DATE9.`. A SAS date stays `NUM`, with a date format on it |
| `format_evidence` | enum | Where the format was seen. Today `proc_contents`, `di_macro` (deployed DI job code), `code_statement`, `columns_export` or `metadata_run`. The full list, the surest first: `proc_contents`, `di_macro`, `code_statement`, `columns_export`, `log_by_name`, `metadata_run`, `copy` |
| `length` | integer | Bytes SAS stores |
| `length_evidence` | enum | As `format_evidence` |
| `label` | string | The SAS label, without its quotes. Read from the metadata run (the column's `Desc`), DI job code, hand-written code and PROC CONTENTS. A label that only repeats the column's name, whatever its case, blanks and underscores, is not written |
| `label_evidence` | enum | As `format_evidence` |
| `kind` | enum | What the column means: `text`, `number`, `date`, `datetime` or `time`. See [Kinds](#kinds) |
| `kind_evidence` | enum | As `format_evidence`: where the fact the kind rests on was seen, the type for `CHAR` and the format otherwise |
| `generated_in` | string[] | Jobs that make the column from nothing they read: a literal, a counter, a generated key, the clock. Its trail ends there and nothing is missing |
| `person_confirmed_in` | string[] | Jobs of `generated_in` that a person's answer to a Gap put there |
| `stated_by_job` | object[] | `job_id`, `fact` and `value`, for a fact that jobs state differently. See [Where jobs differ](#where-jobs-differ) |

`copy` marks a value that no source states for the column itself: it was
taken from the column it is a plain copy of, over any number of steps, WORK
tables included. Any stated value replaces it. These are working rules from
general knowledge of SAS, not proven in SAS:

| Step | Type, format, length, label |
|---|---|
| PROC SORT, SET, MERGE, UPDATE, a rename | carried; with several inputs, from the first that states one, but the length from the first that has the column, or none where that one's is not known |
| PROC APPEND | those of the appended table, only where the step creates the base |
| `y = x` in a DATA step | type and length only; nothing where `y` is also read |
| `select x as y` in PROC SQL | carried |
| UNION and the other set operators | from the first query, but the longest length, or none where one is not known |
| CASE, `coalesce`, arithmetic, functions, `max(x)` in PROC SQL | nothing |
| PROC MEANS or SUMMARY `max=`, `min=`, `mean=`, `sum=` | the format, which gives no kind |
| PROC TRANSPOSE and anything else | nothing |
| A plain mapping in DI metadata that names no step | type and length only |

`format _all_;` in a DATA step stops the format. A table that its job makes
again keeps nothing of the first copy, unless a step read it in between.
Where copies into one column differ, the column gets nothing and no Flag.

A column with no stated format or length has none of those keys, and a
column with no kind has neither kind key.

#### Constraints

`sas-parse` reads `not null` and primary key constraints from hand-written
code and DI job code:

- PROC SQL: on a column of `create table` (`x num not null`, `primary key`,
  with or without `constraint name`), as a table constraint (`primary key
  (a, b)`, `not null (a)`), and in `alter table` `add`, `modify`, `drop
  constraint` and `drop primary key`.
- PROC DATASETS: `ic create` of `not null` or `primary key`, and `ic delete`,
  under `modify`. `change a=b` gives them to the new name.

A primary key column is also not null. Within a program a later statement
wins, and a table made again (`create table ... as`, a DATA step, `out=`) has
lost its constraints. `ic delete` of a name SAS made, such as `_NM0001_`,
removes every unnamed constraint of that sort.

Where several jobs make a table, a `not null` or a key holds only if each of
them states it, because which one ran last is not known; one stated by a job
that does not make the table holds as it is. Where two jobs state different primary keys
for one table, none is stated. A key that names a column the output does not
have gets no positions; the columns it does have stay not null. A unique
constraint or an index is not a primary key and is not read. A name made from
a macro variable that cannot be worked out is not read.

#### Where jobs differ

Each job's statement is kept. Within the surest source that states a fact:

1. Where the jobs state two kinds, no kind is given, no format or type is
   chosen between them, and a `kind_conflict` Flag names both kinds and the
   jobs.
2. Where only the format, length, type or label differs, a job that writes
   the table wins over jobs that only read it.
3. Where several writers differ, or none of the jobs writes the table,
   nothing is chosen.

A fact that is not chosen is left out, and `stated_by_job` on the column
lists what each job states. A file's name never changes the answer.

#### Kinds

The kind is worked out from the type and the format. `data_type` still says
what SAS stores, so a date is a `NUM` of kind `date`. Format names are
matched without width or decimals, in any case. The list follows general
knowledge of SAS and is not proven in SAS.

| What the SAS states | Kind |
|---|---|
| `CHAR`, whatever its format | `text` |
| `DATE`, `YYMMDD`, `DDMMYY`, `MMDDYY`, `MONYY`, `E8601DA`, `DOWNAME`, `YYMMD`, `YYMMDDN` | `date` |
| `DATETIME`, `E8601DT`, `DTDATE` | `datetime` |
| `TIME`, `HHMM` | `time` |
| `w.d` (such as `8.` and `8.2`), `COMMA`, `DOLLAR`, `PERCENT`, `Z` | `number` |
| No format, `BEST`, `TOD`, a user-defined format, any format not above | none |

In a User Written step the code a person wrote is what writes the table, so
there `code_statement` stands above `di_macro`. The evidence names the one
shown.

`proc_contents` is a PROC CONTENTS listing in a log. Its type, length and
format go only to the table its `Data Set Name` line names. A listing with no
such line says nothing of any table: its type is then used by column name,
where every such listing in that log agrees. A listing that names its table
gives nothing to another table by column name. Two logs that list one column of a
table differently are two jobs that differ (see below). A blank cell under `Format` says the column
has no format, so no format from a weaker source is shown. A listing no longer counts where the same log
shows its table made again afterwards (`The data set L.M has`, `Table L.M
created`), except by PROC APPEND.

`code_statement` is a `length`, `format` or `attrib` statement in a
hand-written DATA step, a column definition or SELECT item in PROC SQL, or a
`format`, `attrib` or `rename` under `modify` in PROC DATASETS, in a User
program or a User-written step. A `format` statement in another PROC only
shapes what it prints, so it is not read. A later step replaces only what it
states. `format x;` takes the format away, `rename` and `drop` move or remove
what was said, and a table made again without reading itself starts from
nothing. Where this cannot be told, nothing is said. When two programs state
different facts for one table, the first one read is shown. A column the tool
does not trace gets nothing. A format held in a macro variable is worked out
where the value is known and holds no password. Where it is not, you see it as
written (`&fmt..`), and any known format, even from a weaker source, is shown
instead.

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
| `inputs`, `outputs` | string[] | Table ids named by metadata or the flow inventory. `inputs` also has the tables that the code only reads: a report (`proc print`), a `proc compare`, a `data _null_` (the data set a hash object is filled from included), an `if 0 then set`, a query that is shown or put in macro variables. A name the code only reads that cannot be read (a macro variable not known, a `dataset:` that is no literal) is flagged and not listed |

### `flows[]`, `libref_aliases[]`, `table_lineage[]`

| Entry | Fields |
|---|---|
| `flows[]` | `id`, `name`, `meta_id` |
| `libref_aliases[]` | `table_id_a`, `table_id_b`, `path`: two tables on one path |
| `table_lineage[]` | `id`, `source_table_id`, `target_table_id`, `job_id`, `step_name`, `transform_type`, `evidence` |

### `statements[]`

The whole DATA step or SQL statement behind a hop, verbatim but for
blanked passwords. A hop that only the run log shows has the statement as
the log's `MPRINT` lines show it ran. A statement from code always wins.
A hop the code states without a Statement takes the one of the log that
confirms it.

| Field | Type | Description |
|---|---|---|
| `id`, `job_id` | string | Identity |
| `text` | string | The code, macro references unexpanded; expanded when from a log |
| `location` | object | `kind`, `start_line`, `end_line`, and `path` or `metadata_object_id` |
| `query_aliases` | object[] | Each alias and the tables it resolves to |
| `macro_values` | object[] | `name` and `value` of each macro variable in the text whose value is known where it runs; long values are cut, passwords blanked. A `%let` in a macro nothing calls, or under a false `%if`, sets no value; where it cannot be told whether one runs, the value is not known |

`location.kind` says where the text comes from:

| `kind` | Source | Lines |
|---|---|---|
| `file` | The job's `.sas` file at `path`, under the code directory | Lines of that file |
| `metadata` | Stored code of `metadata_object_id` | Lines within that text |
| `log` | The job's log at `path`, under the log directory | The log lines of the first and last `MPRINT` line. Other log lines may sit between them |

### `lineage_chain[]`

| Field | Type | Description |
|---|---|---|
| `id` | `lc_<12hex>` | Content-hashed stable ID |
| `mart_column_id` | `col_<12hex>` | The column the trail ends at: a permanent one, or the last state of a temporary column that reaches no permanent one (its table has `is_intermediate`) |
| `source_column_id` | `col_<12hex>` | Source column at this hop |
| `chain_order` | integer | Distance from the end column by the longest way (1 = a hop that writes it) |
| `job_id` | `job_<12hex>` | Job that performs this transformation |
| `step_name` | string | Step identifier within the job (e.g. `step_1`, `SQL_01`) |
| `step_type` | enum | `DATA`, `PROC_SQL`, `PROC_FORMAT`, `PROC_SORT`, `SCD2`, `RSUBMIT`, `OTHER`. `RSUBMIT` is code run remotely; `step_name` then ends in the step that ran, as `rsubmit_1.data_1` (DATA step) or `rsubmit_1.SQL_2` (PROC SQL). `PROC_FORMAT` is a hop metadata declares for a step whose only code is PROC FORMAT |
| `transformation_logic` | string | Verbatim transformation, but for blanked passwords: CASE expression, assignment, SELECT-list item, etc. |
| `unmappable_reason` | enum or null | What is unsure about the hop. `multi_source`: its column could come from more than one table. `step_count_mismatch`: code and metadata disagree on how many steps write its column. The hop is still in OpenLineage with either |
| `evidence` | enum or null | `metadata_macro`, `metadata_query`, `parsed_sql`, `log_confirmed`, `person_confirmed` (an accepted answer to a Gap), `columns_export` (the source table's columns are listed only by the `--columns` export) |
| `confirmed_by` | string[] | Other evidence agreeing on the hop |
| `answer_source` | string | Present only where the hop rests on a macro value or a column list a person gave: what was given, and its source. `sas-map` does not load this field |
| `hop_id` | string | Id of the single step hop. Each run of a step that writes a column has its own, as with a macro called three times |
| `fed_by` | string[] | `hop_id` of the writes of the source column in force where this step reads it. A trail goes from a hop to these. For a kept source that the job has written by then, the writes in force, though the job's chain still stops at that source unless the hop rewrites it. Empty where the job has not written the source, or has only added rows to it |
| `fed_by_no_column` | boolean | Present, and true, where the last write of the source column before this step's read took no column, a constant for one. `fed_by` is then empty, and a trail reads no other write of the column. `sas-map` does not load this field |
| `transform_type` | string or null | Transform that made the hop |
| `statement_id` | string or null | Entry in `statements[]` |
| `statement_chain` | object[] | The SAS statements the value rests on, in program order: `location` and `text` of each, passwords blanked. Present on hops of a DATA step that was followed. `sas-map` does not load this field |
| `plain_copy` | boolean | Present, and true, where the value is the source column's own though `transformation_logic` is the text of the statements that copy it. OpenLineage gives such a hop the subtype `IDENTITY` |
| `no_statement_reason` | enum or null | `log_origin` (only the log shows the hop and no Statement could be taken from it), `macro_unresolved`, `no_code` |

### `gaps[]`

One entry for each hop missing from a trail. A Gap is never a row of
`lineage_chain[]`. What the reasons mean is in [Gaps](usage.md#gaps).

| Field | Type | Description |
|---|---|---|
| `id` | `gap_<12hex>` | Stable: made from the job, the reason, the macro or kind of step, and the target, with no line number |
| `job_id`, `step_name` | string | Where the trail breaks |
| `table_id` | `tbl_<12hex>` | The table whose column has no hop |
| `column_id` | `col_<12hex>` or null | The column; null when no column of the table is known |
| `reason` | enum | `macro_not_supplied`, `step_not_read`, `dynamic_column_name`, `no_source_found`, `no_statement`, `job_not_supplied` |
| `context` | string | The reason in words |
| `macro` | string or null | The macro behind the Gap |
| `location` | object or null | The place in the code or the log, as in `statements[]` |
| `source_table_ids` | string[] | The tables the trail goes on to. Empty: its end is unknown |

`sas_lineage.trace.Tracer` walks the trail of a column over this file, past
a Gap by table.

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

[Questions and SQL](questions.md) has checked queries over these tables.

`sas-map` applies `src/sas_lineage/schema_mapper/turso.sql`. Loads are `INSERT OR REPLACE`, so a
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
    tables ||--o{ gaps : "trail breaks at"
    columns ||--o{ gaps : "trail breaks at"
    jobs ||--o{ gaps : has
    flags {
        TEXT id PK
        TEXT ref_id
        TEXT reason
    }
```

The columns of each table mirror the `provenance.json` fields above. A list
or an object, such as `source_table_ids` or `location`, is JSON text. In
`columns`, `format`, `format_evidence`, `length`, `length_evidence`, `label`,
`label_evidence`, `kind`, `kind_evidence` and `primary_key_position` are
`NULL` when nothing is stated.

---

## ODCS contracts

`sas-map` writes one ODCS v3.2.0 contract per persistent table. A field with
nothing to say is left out. The table is the one object in `schema`.

| Fact | Where it sits |
|---|---|
| Table id, as in `lineage.db` | `id` |
| Table name | `name` in `schema` |
| `LIBREF.TABLE` | `name`, and `physicalName` in `schema` |
| Owner | `team.name` |
| Domain | `domain` |
| Column name | `name` in `properties` |
| What the table is | `description` in `schema` |
| Where that was said | `descriptionEvidence` on the table |
| What one row stands for | `dataGranularityDescription` in `schema`, and `grainColumns` and `grainEvidence` on the table |
| SAS label | `description` on the column |
| Where the label was seen | `labelEvidence` on the column |
| Column may not be missing | `required: true` on the column, else no key |
| Column is part of the primary key | `primaryKey: true` and `primaryKeyPosition`, from 1, else no key |
| Kind of the column | `logicalType`: `text` is `string`, `number` is `number`, `date` is `date`, `datetime` is `timestamp`, `time` is `time`. Never `integer` |
| Where the library lives | `servers`, one entry, only when [`--servers`](usage.md#where-each-library-lives) gives the library one |
| Warehouse type of the column | `physicalType`, only on a column with a kind in a contract that has `servers` |
| Length of a `text` column | `logicalTypeOptions.maxLength`. SAS counts bytes, so it is an upper bound on characters |
| SAS type, `CHAR` or `NUM` | `sasType` on the column |
| SAS format as written | `sasFormat` on the column |
| Where the kind was seen | `kindEvidence` on the column |
| Column with no kind | No `logicalType`, and `unknownType` on the column |
| Layer and SAS engine | `layer` and `sasEngine` on the table |
| Inferred frequency and its evidence | `inferredFrequency` on the table |
| Flags | `lineageFlags`, on the column they are about, else on the table |
| Quality rules | `quality`, on the column or the table, as `type: text` |

`descriptionEvidence`, `grainColumns`, `grainEvidence`,
`sasType`, `sasFormat`, `kindEvidence`, `labelEvidence`, `unknownType`, `layer`, `sasEngine`, `inferredFrequency` and
`lineageFlags` are entries in `customProperties`, each written once with its
value. `version` is always `0.0.1` and `status` is `draft`.

`{{`, `{%` and `{#` are written with a space between the two characters, so
SAS such as `amt{%eval(&i+1)}` reads `amt{ %eval(&i+1)}`. A reader that feeds
dbt refuses a contract that holds them.

An invented example:

```yaml
apiVersion: v3.2.0
kind: DataContract
id: tbl_0123456789ab
name: MART.DIM_DEPOT
version: 0.0.1
status: draft
domain: network
team:
  name: Network Team
schema:
- name: DIM_DEPOT
  physicalName: MART.DIM_DEPOT
  physicalType: table
  properties:
  - name: DEPOT_CODE
    logicalType: string
    logicalTypeOptions:
      maxLength: 8
    quality:
    - name: DEPOT_KNOWN
      type: text
      description: DEPOT_CODE is filled
    customProperties:
    - property: sasType
      value: CHAR
    - property: kindEvidence
      value: metadata_run
  - name: OPENED_ON
    logicalType: date
    customProperties:
    - property: sasType
      value: NUM
    - property: sasFormat
      value: DATE9.
    - property: kindEvidence
      value: metadata_run
  - name: OPENED_CODE
    customProperties:
    - property: sasType
      value: NUM
    - property: unknownType
      value: numeric in SAS, may be a number, date or datetime
  quality:
  - name: ONE_PER_DEPOT
    type: text
    description: one row per depot
  customProperties:
  - property: layer
    value: MART
  - property: sasEngine
    value: BASE
  - property: inferredFrequency
    value:
      frequency: daily
      evidence:
      - name_token:daily
```

---

## sas-dbt

How to use it is in [Usage](usage.md#sas-dbt). This section lists everything
it takes and writes.

### Options

| Option | Required | Default | Description |
|---|---|---|---|
| `--code-dir` | yes | | Folder of SAS programs. Every `.sas` file under it, at any depth and in any case of suffix, is read. The path of a program relative to this folder is its name in the report |
| `--output` | yes | | Folder the dbt project is written to. Its name, lower-cased, with each run of other characters as `_`, is the project name; a name that starts with a digit or is empty gets `sas_` in front |
| `--macro-dir` | no | none | Folder of shared macros. Repeatable. Searched in the order given, first match wins. Also an allowed place for `%include` files |
| `--log-dir` | no | none | Folder of SAS logs with the same layout as `--code-dir`. A program's log is `JOB.log`, else the newest `JOB_YYYY.MM.DD_HH.MM.SS.log` beside it |
| `--metadata-run` | no | none | A promoted metadata run folder. An unreadable one stops the run with a message |
| `--time-limit` | no | `60` | Seconds one program may take to read. Above zero. Past it, the program becomes a Stub for each table it writes |

`sas-parse` also takes `--macro-dir`, with the same meaning.

One program that fails, passes the limit or kills its reading process does
not stop the run. Its tables become Stubs and `report.md` says why.

### What the project holds

| Path | Content |
|---|---|
| `dbt_project.yml`, `profiles.yml` | Project and profiles. `dev` is DuckDB in `dev.duckdb`. `bigquery` uses OAuth, the project from `GCP_PROJECT`, the dataset from `BQ_DATASET` (default `sas_mi`) and 4 threads. Macro variables set by hand are under `vars` |
| `README.md` | How to run it, load sources and run the SAS check |
| `report.md` | What was built and what is left to do. See below |
| `sas_dbt_record.json` | The hash of every file `sas-dbt` wrote. Commit it |
| `models/staging/<library>/` | `_<library>__sources.yml`, and for each table a translated model reads, `stg_<library>__<table>s.sql` and an entry in `_<library>__models.yml`. Staging trims the right of text columns and writes blank text as NULL |
| `models/marts/` | One model per target table, `<name>.sql`, and `_marts__models.yml` with each model's description, its `alias` (the SAS name) and its `matches_sas` test |
| `models/stubs/` | `<name>.sql` and `<name>.yml` for each Stub. The model is tagged `stub` |
| `macros/` | The macros below |
| `seeds/` | `sas_formats.csv` (headers only) and its yml, when a program uses a format it never defines. `<name>.csv` for rows typed into a program and read by more than one model |
| `.sqlfluff`, `.sqlfluffignore`, `.gitignore` | Style settings. The `.gitignore` leaves out `sas_check/`, `target/`, `logs/` and `dev.duckdb*` |

Every model is formatted by SQLFluff at the end of the run, with the
project's own `.sqlfluff`. A model that could not be formatted is listed in
the report.

### Tests

| Test | Where | Fails when |
|---|---|---|
| `matches_sas` | Every mart, DuckDB only | The table differs from `sas_check/expected/<name>.csv`. See [the rules](usage.md#checking-against-sas) |
| `unique_by` | The model a step reads | Rows repeat on columns the SAS relied on being unique, such as the key of a merge, a hash look-up or a `proc transpose` |
| `no_missing_key` | The same | A key the SAS relied on has a missing value |
| `shares_no_column` | The model a merge reads | Two merged tables share a column the code did not name |
| `sas_formats_no_overlap`, `sas_formats_known` | The seed `sas_formats` | Formats overlap, or the project uses a format the seed lacks |

### Macros written into the project

| File | Macro | Does |
|---|---|---|
| `macros/matches_sas.sql` | `matches_sas` (a test) | Compares a model with the SAS output |
| `macros/run_date.sql` | `run_date` | The SAS run clock as the dbt variables `run_date` and `run_datetime`, both defaulting to now. Handles `intnx` steps and date formats |
| `macros/quote_name.sql` | `quote_name` | A name in the warehouse's own quotes, for names with spaces or SQL words |
| `macros/trim_text_columns.sql`, `trim_if_text.sql` | `trim_text_columns`, `trim_if_text` | Staging: trim text, blank is NULL |
| `macros/sas_functions.sql` | `sas_dateadd`, `sas_date_trunc`, `sas_datediff`, `sas_last_day`, `sas_now`, `sas_weekday`, `sas_week`, `sas_mdy`, `sas_parse_date`, `sas_format_date`, `sas_round`, `sas_to_number`, `sas_scan`, `sas_float`, `sas_string`, `sas_int`, `sas_timestamp`, `sas_exclude`, `sas_rename`, `sas_by_name_side` | SAS functions and types written once for both warehouses |
| `macros/sas_formats.sql` | `sas_format_lookup` and helpers | `put(value, format.)` through the seed `sas_formats` or a `cntlin=` table |
| `macros/sas_macro_<name>.sql` | `sas_macro_<name>` | A shared macro from a `--macro-dir` kept as a dbt macro |
| `macros/unique_by.sql`, `no_missing_key.sql`, `shares_no_column.sql` | tests above | Only when a model needs them |
| `macros/on_duckdb.sql`, `macros/load_before.sql` | `on_duckdb`, `load_before` | Only when a model carries on from rows its table already holds. `load_before` is an operation: `dbt run-operation load_before` |

### report.md

Counts come first: programs, statements (translated, in Stubs, not
translated), models, Stubs, steps skipped, flags and sources to load. The
same counts are printed when the command ends. A section is written only
when it has something to say.

| Section | Lists |
|---|---|
| Targets | Each model, the program and lines it came from, and the Stubs it waits for |
| Targets and the metadata run | Where the code and a `--metadata-run` disagree about a job's targets |
| DI scaffolding skipped | By kind, per job |
| DI jobs skipped | Jobs with no User-written step, or with unbalanced User Written markers |
| Stubs | Each Stub, its reason, where it is from and what needs it |
| Tables with several writers, and loops between programs | How several programs writing one table were settled |
| Programs that could not be read | Why |
| Programs that end inside a comment or quote | Where; the rest was not read |
| Programs with no target and no report | Programs that write nothing |
| Flags | Every flag, by table and place |
| Programs whose log disagrees, with no step | Log flags of a program that has no step to carry them |
| Steps skipped | A step left out of every model, with the reason |
| Working tables nothing reads | Left out of every model |
| Sources to load | Each source, its known columns, and `needs loading` for files read as the source `manual` |
| Seeds | Typed-in rows several models read |
| Source columns treated as dates | Columns a step uses as dates. The warehouse type is not changed; check it is one |
| Not translated | Statements no reader turned into a step, by reason |
| Models changed by password blanking | A model whose SQL has a value that looks like a password |
| Files that could not be written, replaced by a failing model | |
| Models not formatted | |
| Earlier-run sections | Files you edited and left alone, SAS changed behind them, files already there, files no longer needed, models not written because yours has the same name, paths left alone, an unusable record, and a report written elsewhere |

### The record

`sas_dbt_record.json` holds `version`, `files` (path to the SHA-256 of the
file as `sas-dbt` wrote it, line endings ignored), `folders` it made, and
`pending` while a run is writing. A file is replaced or removed only while it
still matches. A record that is unreadable or of a later version is kept as
`sas_dbt_record.old.json`, and every file that differs from what `sas-dbt`
would write is treated as yours.

`sas-dbt` never touches `sas_check`, `target`, `logs` or `dbt_packages`, a
symbolic link, or a path outside the project.

### sas-dbt flags

A flag is something a person should look at. It is shown in `report.md`
under Flags as `code: message`. A flag on a Stub or a step does not stop the
build.

| Code | Meaning |
|---|---|
| `all-columns` | The step reads every column of a table. Staging trims the text ones at build time |
| `append-no-period` | Rows are added on every run and no column of them is set from the run date, so a rerun adds them again |
| `append-to-outside` | `proc append` to a table the program does not make: the model holds only the rows added here |
| `column-order` | The input's columns are not all named, so the order follows the `keep` list; or a `retain` before `set` moves a column in SAS |
| `date-and-datetime` | A date (days) is compared with a datetime (seconds) as two plain numbers, as SAS does |
| `empty-table-read` | A macro variable is filled from a table. SAS leaves it unset if the table has no rows; the query gives null |
| `format` | A `format` statement is not carried: SQL columns have no display formats |
| `full-refresh` | The model carries on from rows its table held before; it is `full_refresh=false` |
| `hash-code` | A hash look-up's return code is 1 here when it fails. SAS gives another number that is not 0 |
| `history-digest` | A change digest kept in a history table is built as upper-case hex MD5; its text may differ from SAS's |
| `ignored` | A statement or option was left out because it has no effect on the rows; the message says which |
| `import-types` | `proc import` guessed types from the first rows of a file; the loader of `manual.<name>` decides them here |
| `lineage-differs` | The translator reads a DI step's sources differently from `sas-parse`, or `sas-parse` could not read the job |
| `log-differs` | The log and the worked-out code differ: a statement, a macro statement that never ran, or a variable value |
| `log-unreadable` | The log has lines of a documented form that do not fit it |
| `merge-columns` | The columns of a merged table are not all named; a test fails if the tables share one the code did not name |
| `needs-loading` | A file is read as the source `manual.<table>`; load it there |
| `negative-weight` | A negative weight makes SAS leave PERCENT missing |
| `nodupkey-tie` | `nodupkey` keeps the first row of a key, and the code does not settle which that is |
| `padded-text` | `||` joins text SAS may pad with blanks to its column length; use `trim()` to be sure |
| `personal-data` | A typed-in column sounds personal (name, mail, phone, birth, address, postcode and similar): real values are now in a model or a seed |
| `rank-name` | The table's columns are not known; if it already has the rank column, SAS keeps that one |
| `read-of-appended` | A step reads a table that only holds the rows added by a model |
| `renamed-table` | `proc datasets` renamed a table; the model of the old name is still built |
| `replaced-load` | A table is deleted and loaded again with an insert that lists only some columns |
| `same-name` | Two tables become the same dbt name; the message says how they are named |
| `set-types`, `set-widths` | The code does not show whether the sides of a set operator have matching types or widths; SAS refuses a mix |
| `stack-lengths` | Stacked tables have columns the code does not name; a longer text from a later table is not cut here |
| `text-length` | A text column has the length it has in its table or its first value; SAS may cut a longer value |
| `transpose-name-column`, `transpose-unseen` | What `proc transpose` adds that the code does not show: a `_NAME_` column, a `_LABEL_` column, text conversion |
| `user-library` | The program sets the `user` library, so a name with no library may not be in WORK |
| `view` | A view is read when the view is made; SAS reads the tables when the view is read |
| `warehouses` | Text that prints differently on DuckDB and BigQuery and has no macro to hide it (written for DuckDB, BigQuery may refuse it), or a run-date column BigQuery cannot overwrite by a day number |
| `where-ignored` | A `where` statement is ignored where SAS uses the `where=` option |

### Stub reasons

A Stub's reason is a sentence. It is on the first line of the Stub, in the
report and in the model's description. The reasons fall into these classes.

| Class | Reason starts with or says |
|---|---|
| No reader | `no reader for <block>`, or `no reader for the <word> statement` |
| No dbt equivalent | `email, no dbt equivalent`; `operating system command, no dbt equivalent`; `file delete, no dbt equivalent`; `report layout, no dbt equivalent` |
| A reader's own refusal | It names the statement, option or function it will not translate with certainty. A function with no sure SQL form, a DATA step statement or option that is not read, and a `proc datasets` `copy` or `modify` of columns are of this class |
| A PROC with its own table | `proc report with out= writes a table of its own`; `cntlout= writes the formats of a catalogue, which are not read here` |
| A destructive statement | A delete of every row of a table the program never makes, with nothing in the step loading it again |
| Macro code not worked out | `macro code could not be worked out (<error>)`; `&reference failed on <error>`; `%<word>: ...`; `%<word> is not worked out: &<name> is not known` (and the same with why the value of `&<name>` is not known), for a macro function of SAS; `&<name> is read from a table when the program runs, so it can only be used as a value, not to decide a condition, a loop or a name`; a macro that cannot be found is named |
| The reader stopped | `reader failed: <error>`; `left out by its reader` |
| The whole program | `program passed the time limit of <n>s`; `program reading failed: ...`; `program the reading process stopped unexpectedly` |
| Several programs | `<n> programs write <table>, and their rows are not just added together: <why>`; `reads <table> when its program has not made it, and <places> also write it; the code does not say which version it reads`; `a loop, so every table in it is a Stub` |
| A DI loader | A loader the cleaner could not turn into one `create table` is a Stub with the reason |

A Stub's header also names what it needs and what needs it. A Stub in the
lineage keeps its tables and plain column copies, flagged.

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
