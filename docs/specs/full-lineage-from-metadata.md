# Spec: Full lineage from SAS DI metadata

Status: decided, pending the pilot. Map:
[Wayfinder: Full lineage from SAS DI metadata](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/7).
Every decision below links to the ticket that holds its reasoning. Items
marked **pilot** are working assumptions checked by hand in
[Prove the new query on a small, well-known sample](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/14);
the spec changes only if the pilot contradicts one.

## Goal

Give wraith **Full lineage** (flow → job → table → column, with triggers)
from a new SAS DI metadata input, merged with the existing code and log
parsing, in `provenance.json`, with a decided OpenLineage mapping (the
emitter is a later build). Any combination of inputs
(metadata, DI code, hand-written code, logs, Excel) builds one graph.
Terms are in `GLOSSARY.md`; identity follows ADR 0001.

## 1. The metadata extract (SAS side)

[Shape of the new metadata query](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/13),
[Full or incremental extract runs](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/25).

One plain SAS program, run by hand with `sas -sysin`, ad hoc, off-hours,
under a metadata-read account. It is not deployed into the scheduler and is not a
stored process. The existing scheduled flow → job → table query is left
untouched. Each **Extract run** reads every job; there is no incremental
path.

Order of work:

1. Generate the run ID: one UUIDv7 (UUID4 if SAS cannot make v7).
2. Copy the existing output to CSV, adding `run_id`, `extracted_at`,
   `source_path`, `source_modified_at` (the source's own generation time
   if it records one, else its mtime read before the copy). **pilot**
3. Membership read: DeployedFlow → DeployedJob → `AssociatedJob` → Job
   IDs only, no triggers. **pilot** (inferred hop)
4. Job list = jobs in the copy ∪ jobs from the membership read. If the
   copy's `job_meta_id` holds JFJob IDs, resolve them through
   `AssociatedJob`. **pilot**
5. PROC METADATA `GetMetadataObjects` with a nested `OMI_TEMPLATE`,
   one-sided expansion, named attributes only, 25–100 jobs per request,
   run in sequence on one connection.

Template, per job:

| Object | Pull |
|---|---|
| Job | Id, Name, folder path (`Trees`) |
| Job → `JobActivities` → TransformationActivity → `Steps` (fallback: inherited Job `Steps`) | |
| TransformationStep | Id, Name, PublicType, order via `StepPrecedence` |
| ClassifierMap | (traversal only) |
| Source/target table | Id, SASTableName, Libref via `TablePackage` → SASLibrary (+ Id) |
| FeatureMap | (traversal only) |
| Source/target column | Id, SASColumnName, owning table Id |
| TextStore (`SourceCode`) | StoredText |
| Custom transform use → definition | placeholder until confirmed **pilot** |

Association names come from doc summaries; GetTypes confirms them. **pilot**

## 2. The run folder contract

Written under `<run_id>.partial/`, renamed to `<run_id>/` only after the
last request succeeds. **pilot** (directory rename from SAS)

```
<run_id>/
  existing_output.csv        # copy, with run_id, extracted_at, source_path, source_modified_at
  requested_jobs.csv         # run_id, request, job_meta_id
  <run_id>_req001.xml ...    # raw PROC METADATA responses, unchanged
```

- XML is never flattened in SAS; wraith parses it with stdlib `xml.etree`.
  Raw XML is the run's archive.
- No manifest: completeness = the folder rename + `requested_jobs.csv`
  compared with the jobs returned.
- Resume only inside the session holding the run ID; a session that ends
  means abort and rerun under a new ID. Whether in-session resume is needed
  depends on the full-estate wall time. **pilot**

## 3. Ingestion in wraith

[Joining the existing output into Full lineage](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/15),
[Merging metadata, code and log edges per step](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/22).

### CLI

`sas-parse --metadata-run DIR` (a promoted `<run_id>/` folder). `--code-dir`
and `--log-dir` become optional. `provenance.json` stays the only seam.
Guard edits: `cli.py` (`required`), `ProvenanceBuilder(code_dir: Path |
None, log_dir: Path | None, ...)`, `walk_pairs` takes `log_dir=None`
(log paths None), `build()` skips `walk_pairs` with no code dir. No code
dir and no metadata run is a usage error. Excel stays a post-build step.

### Build shape

[When table identity is resolved](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/26),
[Shape of the edge merge seam](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/27).

1. **Scope phase.** Read every job once and parse the metadata run's XML
   once; collect the libref scope (per-job LIBNAMEs, estate-wide fallback,
   metadata SASLibrary rows). The parsed metadata bundles are kept for the
   extraction phase.
2. **Extraction phase.** Code extractors run per block with the scope and a
   `StepRef(n, name)` passed in explicitly (n = step blocks only, 1-based;
   globals blocks are not counted). The log input re-runs code extraction on
   executed code, as today. The metadata input reads the run folder as one
   bundle per job, like the DI header harvest. One **Table identity**
   module mints every table id, once.
3. **Merge phase.** One pure **Edge merge** module (its own file, no file
   I/O) takes the edge lists and returns merged edges plus Flags. It owns
   the job-scoped key, precedence, multi-writer keying, per-job stitching
   and the disagreement and `custom_transform_unmapped` Flags. No adapter Protocol: code
   is per-block, metadata is a per-job bundle, logs reuse code extraction.

The builder only orchestrates. The cross-job leak in `_merge_log_edges`
(it keys over every job's edges, so one job's log can confirm another
job's edge) is a live bug and can be fixed first, on its own.

### Refusals (hard error, no `provenance.json`)

- A `.partial` folder.
- Files in one run folder disagreeing on run ID.

A promoted folder means every request returned, so the run is complete. A
job missing from a returned response is data about the estate, not an
incomplete run: it is Flagged (`job_not_returned`).

### Jobs from metadata

The metadata input names each job by its deployed file stem, the name the
walker gives code files, so `job_id(name)` matches across inputs (ADR
0001). The metadata Job name is kept as an attribute; when the two differ
for a job, `job_name_mismatch` is raised. **pilot** (does the deployed file stem equal
the Job name?). With no code directory, jobs are enumerated from the
metadata run. A custom transform step's `StoredText` is run through code extraction as
that step's code only when the job has no code file, so metadata-only runs
still get custom transform lineage without double-counting.

### Existing output

- Its job → table rows never become `TableLineage` (no source → target
  pairing). They become `Job.inputs` / `Job.outputs` sets: the cross-check
  against step-level edges and the OpenLineage fallback.
- Flows and triggers come only from it. Triggers are not freshness-checked
  (known gap).

### Merge

- Join key: job + (target column, source column), extended by the writing
  step only for target columns with more than one writer. No global step
  pairing.
- Precedence per column pair from each edge's own transform: a new
  `LineageChain.transform_type` (free text: DI header transform or metadata
  `PublicType`; an empty header transform becomes None) maps inside the merge to a precedence class. `StepType` is
  not widened. Standard transform → metadata primary; custom transform or `%macro` →
  code primary, log confirms, metadata a check. SYSLAST edges with no
  transform type defer to a standard metadata edge when one covers the
  pair. Which input an edge came from is read from its `evidence` (None
  for edges no extractor attributes).
- Evidence ([Evidence when sources agree](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/28)):
  `evidence` stays single-valued and holds the winning source (stored, not
  derived); new `confirmed_by: set[Evidence]` holds agreeing sources only.
  A disagreeing source raises `step_disagreement` with its step and
  evidence in `context`. This stops today's overwrite of the static source
  with `log_confirmed`.
- Multi-writer columns: write order decides the final writer.
  Code/metadata step-count disagreement raises `step_count_mismatch`.
- `custom_transform_unmapped`: raised when no code or log edge in the job targets a
  custom transform use's target columns (target columns from metadata).
- Intermediate = libref `WORK`; the `W`-prefix only when the libref is
  unknown (replaces today's conjunction in `_classify_intermediates`;
  `test_builder.py` pins the old rule and changes with it).

### Identity

[Identity of remote-libref tables](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/24).

- Local tables: `table_id(libref, name)`, unchanged. Ids never depend on
  which inputs a run has, with one exception: a libref the run cannot
  resolve gives a **provisional** id `table_id(libref, name)`, Flagged
  `unresolved_libref` (not for `WORK`). A later run that resolves it to a
  remote library renames it once; resolved ids never move
  ([Remote id when libref resolution depends on inputs](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/32)). **pilot** (how often are
  remote librefs unresolved in code-only runs?)
- Remote tables: `table_id(f"{server}.{remote_libref}", name)`, with the
  remote libref taken after `slibref=` alias resolution (ADR 0001), minted at
  source from the scope phase, never re-keyed (column ids and typed Flag
  refs embed table ids). `libname.py` keeps the slibref it drops today;
  the `LIBNAME_SLIBREF` pattern accepts `server=` and `slibref=` in either
  order.
- Scope lookup: the job's own LIBNAME, then estate-wide, then metadata
  SASLibrary. Two different estate-wide definitions of one libref raise
  `libref_conflict` (today the first one silently wins: library rows are kept with
`setdefault`).
- Library rows become their own type in the Table identity module,
  replacing the `name == libref` sentinel, which collides with a dataset
  named like its libref.
- Two local librefs with the same resolved path: `libref_alias` record +
  Flag, never merged. Carry `path_resolved` onto `Table`. **pilot** (count)
- Metadata object IDs are attributes; one name with two object IDs, or one
  object ID with two names, raises a Flag (replaces first-write-wins in
  `_harvest_headers` and `di_headers.py`).

## 4. `provenance.json` changes

| Where | Change |
|---|---|
| top level | `flows: [Flow {id, name, meta_id}]`; `libref_aliases: [{table_id_a, table_id_b, path}]` |
| `meta` | `metadata_run: {run_id, extracted_at, existing_output_modified_at}` or null (`existing_output_modified_at` = the copy's `source_modified_at`) |
| `Job` | `flow_id` set; `triggers: [{type: time\|file\|dependency, raw_text}]`; `inputs`, `outputs` (table id sets); `meta_id`; `folder_path` |
| `Table` | `path_resolved` |
| `Column` | `meta_id` |
| `LineageChain` | `transform_type: str \| None`; `confirmed_by: set[Evidence]`; `hop_id`; id becomes `lc(hop_id, terminal, order)` (job-scoped; today's ids have no job and overwrite across jobs) |
| `TableLineage` | `confirmed_by: set[Evidence]` |
| `Evidence` | + `metadata_query` (metadata extract; distinct from `metadata_macro`, the DI header `%let` mappings) |
| `Flag.reason` | widened from `UnmappableReason` to a new `FlagReason` superset (model + schema; `lineage_chain.unmappable_reason` keeps `UnmappableReason`), adding `custom_transform_unmapped`, `source_stale`, `membership_mismatch`, `job_in_two_flows`, `job_not_returned`, `step_disagreement`, `libref_alias`, `meta_id_conflict`, `unresolved_libref`, `job_name_mismatch`, `libref_conflict`; `step_count_mismatch` carries over |
| `Flag.ref_id` | typed prefix + canonical id, exact match (below) |

`frequency_evidence` stays a token vocabulary; raw trigger text never goes
in it. `Job.frequency` keeps its name/log inference.

### Flag `ref_id`

[Flag ref_id format](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/23).

`column:col_<hash>`, `table:tbl_<hash>`, `job:job_<hash>`,
`step:<job_id>#<n>` for code steps (n = position; step name in
`context`), `step:<job_id>@<metadata step Id>` for metadata steps (DI steps
and code blocks are not 1:1, so the two never alias;
[Step refs from metadata](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/31)),
`flow:<flow id>`, `edge:<hop_id>`
([Edge refs across stitching](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/30)). (`request:` from the
ref ticket is dropped: a run is all-or-nothing, so nothing is
request-keyed.) Split on the first colon, match exactly. One Flag
module builds and parses every ref and holds the reason set; extractors
pass facts (a `StepRef`, an id), never ref strings. Producers to move:
`extractor.py` (`extract()` gains the `StepRef` and scope), `data_step.py`,
`proc_sql.py`, `proc_generic.py`, `scd2.py`, `rsubmit.py`,
`macro_call.py`, `di_headers.py`, `_factory.py` (`flag_macro`),
`builder.py`. Every consumer reads
refs through it: `odcs.py` (drops substring matching), `gaps.py`,
`loader.py`, and `diff.py`, which today reads a log-only Flag's ref as a
bare lineage id and must parse `edge:`. A hop id is minted once in `ids.py`
from the merge key (job, target column, source column, plus writing step
for multi-writer columns); every stitched row carries the hop id it was
built from, and consumers resolve `edge:<hop_id>` by that column. A hop
that reaches no stitched row (a self-loop column is never terminal) is
Flagged on `column:<target column id>` with the hop id in `context`. Flag ids hash the ref, so every
flag id changes once; the DB rebuild (below) clears the old rows.

### Flags raised by the metadata input

| Reason | ref_id |
|---|---|
| `source_stale` (existing output > 30 days) | `flow:` each flow from the copy |
| `job_not_returned` | `job:` |
| `membership_mismatch` (job in one list only) | `job:` |
| `job_in_two_flows` | `job:` |
| `step_disagreement` | `edge:<hop_id>`, once per hop; other source in `context` |
| `custom_transform_unmapped` | `step:<job_id>@<metadata step Id>` |
| `libref_alias` | `table:` each side |
| `meta_id_conflict` | `table:` / `column:` / `job:` |
| `unresolved_libref` | `table:` provisional id |
| `job_name_mismatch` (deployed file stem ≠ Job name) | `job:` |
| `libref_conflict` (two estate-wide definitions) | `table:` library row of the libref |
| `step_count_mismatch` (code vs metadata step count) | `job:` |

### Persistence

[Keeping model, schema, DDL and loader in step](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/29).

- Every row above lands in three hand-written places: `models.py`,
  `schema/provenance.schema.json` and `schema/turso.sql`. New DDL:
  `libref_aliases` table; `tables.path_resolved`,
  `columns.meta_id`, `jobs.meta_id` / `folder_path`, job input/output sets,
  `lineage_chain.transform_type` / `hop_id`, `confirmed_by` (JSON-array TEXT, like
  `frequency_evidence`); widened CHECKs for reason and evidence.
  `meta.metadata_run` stays in `provenance.json` only (no DB consumer).
- The DB is a derived cache: the loader rebuilds it on every load into a
  temp file, then `os.replace` (no migrations; clears orphan rows and stale
  CHECKs). It inserts by column name and fails loudly when the DDL is
  missing (`loader.connect()` changes: today it applies `CREATE ... IF NOT
  EXISTS` to the existing file and skips a missing DDL).
- Flows and triggers stay in `provenance.json` only (OpenLineage reads
  them there); DB tables for them wait for the UI views, which are out of
  scope. `jobs.flow_id` is kept.
- Tests that change: `test_builder.py`, `test_extractors.py`,
  `test_walker.py`, `test_diff.py`, `test_odcs.py`, `test_loader.py`,
  `test_cli.py`, `test_di_headers.py` (asserts today's ref format),
  `test_gaps.py`, `test_models.py`, `test_web_ui/test_app.py`, and
  `test_hardening_gate.py` (pins Flag reasons to `UnmappableReason`).
- Sets (`confirmed_by`, job inputs/outputs) serialise as sorted lists, so
  output stays diffable. `_stitch_chains` rebuilds rows field by field and
  must copy `transform_type` and `confirmed_by`.
- One drift test: every StrEnum equals its CHECK list and schema enum, both
  directions. Tests validate builder output against the JSON schema
  (add `jsonschema` as a dev dependency; nothing loads the schema today).
- The flags view needs no change (`web_ui/views/flags.py` groups by
  reason).

### Behaviour changes to expect

Stitching per job (not estate-wide) and the WORK intermediate rule change
`lineage_chain` output, which `web_ui/views/provenance.py` renders. Merged
edges keep their static source as `evidence`; `diff.py` reads
`log_confirmed` from `evidence` or `confirmed_by`. Remote tables get new
ids (`server.remote_libref` instead of the local libref) even in code-only
runs, wherever the LIBNAME is visible.

## 5. OpenLineage mapping

[Mapping provenance.json onto OpenLineage](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/16);
see `docs/adr/0002-static-openlineage-jobevents-with-sas-native-names.md`.
Building the emitter is out of scope.

- **Events**: one JobEvent per SAS job (no `run`). `eventTime` =
  `metadata_run.extracted_at`, else `meta.generated_at`. Optional, off by
  default: one `COMPLETE` RunEvent per job (fresh UUIDv7 `runId`) for
  run-only consumers such as Dataplex, marked `kind: "extraction"`.
- **Jobs**: namespace `sas://{estate}`, name = SAS job name. Steps are not
  jobs; flows are neither parents nor namespaces.
- **Datasets**: namespace `sas://{estate}`, name `{libref}.{table}` or
  `{server}.{remote_libref}.{table}`. Physical identity and alias tables
  only in `symlinks.identifiers[]`. Inputs/outputs = non-intermediate
  tables; jobs with no step-level edges use `Job.inputs`/`outputs`.
- **Field lineage** (`columnLineage` facet): stitch within a job through intermediate tables only
  (fix `_stitch_chains`, which ignores `is_intermediate` today). Each edge
  reaching an output field → `inputFields` entry, `type: DIRECT`;
  `subtype: IDENTITY` only when the normalised expression equals the source
  column (trim; strip one `alias.` or `libref.table.`; case-fold; quoted
  names not normalised), else no subtype. `description` = ordered step path
  + verbatim logic. No INDIRECT (known gap). Unmappable edges → Flags, not
  `inputFields`.
- **Provenance facets** (each with a published `_schemaURL`):
  `wraith_job` (run_id, parser_version, estate, kind; flow; triggers; job
  meta_id; job and step flags) and `wraith_dataset` (table meta_id; table
  flags; per output field `{evidence, flag_ids}`, no input lists).

## 6. ODCS

Contract-level `lineageFlags` list with a `jobRef`, so flow-, job- and
step-keyed Flags reach contracts (dropped today by `odcs.py`). Routing:
a job or step Flag goes to the contracts of that job's output tables; a
flow Flag goes to the contracts of tables output by the flow's jobs; an
edge Flag goes to its target column's table.

## 7. Open, pilot-gated

Checks for the pilot (full list on the pilot ticket): association names via
GetTypes; `job_meta_id` object type; existing output's generation time;
PROC METADATA on an unknown job ID; directory rename from SAS; wall time per
request; membership read matches the copy; job in two flows and per-flow
triggers; local libref path collisions; whether DI Studio or SMC finds a
job by object ID (if yes, `folder_path` can go); raw `Condition` strings
beside the scheduler's schedule (decides whether trigger decoding
becomes a ticket).

Not yet specified: LIBNAMEs defined outside job files (autoexec, `%include`)
and dynamic librefs (`&lib`) are not read by any input yet; the pilot
shows how DI jobs get their librefs.

## Out of scope

Unscheduled jobs; changing the existing query; `.spk` export; expression
parsing; building the OpenLineage emitter; UI views for flows and triggers;
incremental extract runs.
