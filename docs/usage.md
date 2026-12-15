# 👻 Usage

--8<-- "README.md:slice"

---

## `sas-parse`

Turns job inputs into `provenance.json`. Give `--code-dir`, `--metadata-run`,
or both.

| Option | Default | Description |
|---|---|---|
| `--code-dir` | | Folder of deployed `.sas` files, searched recursively |
| `--log-dir` | | Folder of logs. Sub-folders must mirror `--code-dir` |
| `--metadata-run` | | A promoted metadata run folder (see below) |
| `--flow-inventory` | | `.xlsx` or `.csv`: `FlowName`, `JobName`, optional `TableName`, `Usage`. Fills each job's flows. Jobs with no code get their tables from it |
| `--excel` | | Hand-written mapping `.xlsx` with `source`, `target`, `job` headers, or a folder of them. Repeatable. Compared with the parser, never merged into it |
| `--estate` | `sas-estate` | Name of the estate; becomes the OpenLineage namespace `sas://{estate}` |
| `--output` | `provenance.json` | Output path |
| `--report` | `parse_report.json` | Counts, flags by reason, row counts, reconciliation |

### Logs

Logs are optional but matter. Run jobs with
`OPTIONS MPRINT MLOGIC SYMBOLGEN;` so macro variables resolve from what
actually ran. Without a log, only `%LET` and `%SYSLPUT` in the code are used.

A job's log is `JOB.log`, or else the newest `JOB_YYYY.MM.DD_HH.MM.SS.log`.

### Metadata run folder

The folder is named after its run id and holds:

| File | Content |
|---|---|
| `existing_output.csv` | flow × job × table × direction, with triggers |
| `requested_jobs.csv` | the jobs the extract asked for |
| `<run_id>_reqNNN.xml` | GetMetadataObjects responses |

A folder ending `.partial` is refused. So are files whose run ids disagree. A
working example is in `tests/fixtures/bus/metadata_run/`.

---

## `sas-openlineage`

```bash
uv run sas-openlineage --input provenance.json --output openlineage.json
```

| Option | Description |
|---|---|
| `--input` | `provenance.json` |
| `--output` | A `.json` file (array of events) or a folder (one file per job) |

Events are static `JobEvent`s with no run. Datasets are named `LIB.TABLE` in
namespace `sas://{estate}`, temporary tables are left out, and column lineage
is in the standard `columnLineage` facet. The custom facets `wraith_job`,
`wraith_dataset` and `wraith_statements` carry flows, triggers, flags and the
verbatim code behind each column.

---

## `sas-viewer-data`

```bash
uv run sas-viewer-data --input openlineage.json --output docs/viewer/data/viewer-data.json
```

Both options are required. `--input` must be the single-file form.
`scripts/viewer_data.sh` does the whole chain for the bus fixture, and
`scripts/viewer_data_local.sh` does it for your own jobs in `inputs/`.

---

## `sas-map`

```bash
uv run sas-map --provenance provenance.json --db lineage.db --contracts-dir contracts/
```

| Option | Default | Description |
|---|---|---|
| `--provenance` | required | `provenance.json` |
| `--db` | `lineage.db` | SQLite database |
| `--contracts-dir` | `contracts` | ODCS contracts. Contracts from the last run are removed first; other files stay |
| `--gaps` | `mapping_gaps.json` | Missing owners and domains, flagged columns, unmapped rules |
| `--diff` | `lineage_diff.json` | Intended against executed lineage |
| `--owners` | | CSV: `job,owner,domain` |
| `--params` | | CSV: `job,rule_name,rule_definition,column_id` |

There is one contract per persistent table, `LIBREF.TABLE.yml`, in
[ODCS v2.3.0](https://github.com/bitol-io/open-data-contract-standard).
wraith-modelgen needs v3 and rejects these for now
([#129](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/129)).
Temporary tables and flat files get none. Flags that match no contract are
printed at the end of the run.

In the diff, `intended_not_executed` lists edges in the code that no log
confirmed, and `executed_not_intended` lists edges only a log revealed.

`freshness` in a contract is inferred from tokens in the job name (`DAILY`,
`WKLY`, `MTHLY` and so on) or, with three or more run timestamps in the log,
from the median gap between them.

---

## `sas-ui`

```bash
uv run sas-ui --db lineage.db --port 5000
```

| Route | Shows |
|---|---|
| `/flags` | All flags, by reason |
| `/provenance?col=NAME` | Everything upstream of a column |
| `/lineage?col=NAME` | What a column feeds |

`NAME` is a column or `TABLE.COLUMN`, in any case. It is a local development
server: see the [security statement](security.md).

---

## Flags

Whatever cannot be traced is flagged, not dropped.

| Reason | Meaning |
|---|---|
| `macro_unresolved` | A `&variable` that neither the log nor the code resolves |
| `dynamic_column_name` | An output column name is an unresolved macro |
| `hand_written_code` | Code that is not column-traced: unknown macro, generic `PROC`, DATA step with no input, SCD2 columns and similar |
| `remote_execution` | `RSUBMIT`: the block runs on another server |
| `step_count_mismatch` | Code, log and metadata disagree on the number of steps |
| `multi_source` | A column could come from more than one source table |
| `custom_transform_unmapped` | A custom transform declares columns that no code or log writes |
| `step_disagreement` | Two sources derive the same hop differently |
| `code_source_mismatch` | The `.sas` file and the code stored in metadata differ; the file wins |
| `log_only_provenance` | The only evidence for a hop is the executed log |
| `unstitched_hop` | A hop that joins no end-to-end chain |
| `invariant_violated` | The output failed a consistency check |
| `query_alias_rebound` | One query alias names two tables in a statement |
| `multi_writer_temp_column` | Several steps write a temporary column; its sources are combined |
| `literal_only_temp_table` | A temporary table built from literals only |
| `unreached_temp_table` | No step in the run writes this temporary table |
| `unresolved_libref` | No `LIBNAME` for a libref; the table id is provisional |
| `libref_conflict` | One libref defined differently in two jobs |
| `libref_alias` | Two librefs share a path; the tables are not merged |
| `meta_id_conflict` | Metadata ids disagree about a table |
| `source_stale` | The existing output was over 30 days old when extracted |
| `membership_mismatch` | A job is in the existing output or the request, not both |
| `job_in_two_flows` | A job belongs to more than one flow |
| `job_not_returned` | A requested job is missing from the metadata responses |
| `job_name_mismatch` | The file name and the metadata job name differ |
| `duplicate_job_stem` | Two `.sas` files give one job name; the last by path is kept |
| `inventory_row_skipped` | An inventory row's table was not usable |
