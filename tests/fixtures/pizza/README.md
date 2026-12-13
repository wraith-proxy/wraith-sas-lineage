# Pizza Co: a fake SAS DI Studio estate

Fictional. Every job, ID, host, path and number here is made up. Generated
by `generate.py` from one spec, so jobs, flow, metadata, logs, mapping
spec and the answer key always agree.

    uv run --no-project --with openpyxl python generate.py

## What is here

| Path | What |
|---|---|
| `jobs/*.sas` | 24 deployed DI 4.905-style jobs: RAW (7), STG (6), ODS (5), MART (6) |
| `flow/FL_PIZZA_DAILY.*.xml` | Deployed flow as a GetMetadataObjects request and synthetic response (DeployedFlow → JobActivities → Steps → DeployedJob → SourceCode/File, TriggeringEvents) |
| `metadata/jobs.*.xml` | Job → TransformationStep → ClassifierMap/Select → Sources/Targets → FeatureMaps → Columns, with expressions |
| `metadata/tables.*.xml` | Data dictionary: PhysicalTable → Columns (type, length, format, description) → SASLibrary |
| `metadata_run/<run_id>/` | Spec-shaped promoted run folder: `existing_output.csv` (flow x job x table x direction, raw trigger text + type), `requested_jobs.csv`, jobs response split over `_req001.xml` / `_req002.xml` |
| `logs/*.log` | One batch log per job, named as the flow's CmdLine names them |
| `pizza_mapping_spec.xlsx` | Analyst mapping spec (`source, target, job, …`) plus Tables and Columns sheets |
| `pizza_column_lineage.xlsx` | True column lineage, no drift: Mapping (job level, `--excel` shape), Steps (every step edge with transform and expression), one tab per target table with sources, rule and step path |
| `expected_lineage.json` | Answer key: per-job reads, writes, column lineage (job level and step level), flow dependencies, mapping-doc drift |

Model: POS (Oracle) and two landing files → RAW (1:1 land) → STG
(cleanse, ephemeral) → ODS (integrated, SCD2 history, Inmon-ish) → MART
(Kimball star: four dims, one fact, one aggregate
`ORDERS_BY_CUSTOMER_TOWN`).

## Shape sources

Shapes follow public material: SAS DI docs (macro names), Mistry 2013
and Dyson 2019 papers, Apache-2.0 `sas-studio-custom-steps` (step
preamble) and `technical-support-code` (flow associations), and
unlicensed public DI jobs read for shape only. Nothing is copied from
any of them.

## Assumed (no public evidence; must surface as Flags if wrong)

- Event `Condition` syntax (`done(JOB) AND …`, `time(02:00)`) and the
  `PredecessorStep` / `StartTime` property names.
- FeatureMap expression stored as `SourceCode/TextStore/@StoredText`.
- `Select` for joins vs `ClassifierMap` for other transforms; the
  `TransformRole` values.
- That responses mirror the request template with values filled in.
- Table Loader, SCD Type 2 Loader, Surrogate Key Generator and Lookup
  bodies: plausible, not captured DI output.
- `Start of User Written Code` and `Pre-Process Code` markers.

## Deliberate traps

- Dynamic file path: `deliveries_&RUN_DATE..csv`; the log resolves it
  (SYMBOLGEN and INFILE notes).
- Self-read: `MART_DIM_STORE` reads `MART.DIM_STORE` for retained keys.
- Multi-target jobs: `ODS_ORDERS`, `STG_DELIVERIES`, `STG_ORDER_LINES`
  (lookup writes an exception table directly).
- Skip-layer edge: `ODS_STORE` reads `RAW.STORES`.
- `calculated` columns in the aggregate; `count(distinct …)`.
- No-input job: `MART_DIM_DATE` (user written).
- Opaque code: two User Written steps; their `_OUTPUT1_colN_*` macros
  carry the mapping.
- Internal work tables (`work.etls_*`) that are not lineage nodes.
- Performance macros only in RAW and MART jobs.
- Mapping spec drift (listed in `expected_lineage.json` →
  `mapping_doc_drift`): renamed source, missing row, different rule,
  planned-not-built column.

## First run (2026-12-12)

`sas-parse` + `sas-map` run end to end, but against the answer key:
76 tables found vs 34 real (work tables, `%NRQUOTE(…)`, `END`,
`ETLS_LASTREC` taken as tables), 71 contracts, 518 flags, 0 row counts
(logs not matched to jobs: timestamped names). Pilot work.
