[![Documentation](https://img.shields.io/badge/docs-live-brightgreen)](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/)
![License](https://img.shields.io/badge/license-MIT-blue)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)

# 👻 wraith-sas-lineage

Column-level lineage from a SAS DI Studio estate. It reads job code, logs,
metadata extracts and spreadsheets, and writes OpenLineage events and ODCS
data contracts.

The contracts are meant for [wraith-modelgen](https://git.thomaspeoples.com/thomaspeoples/wraith-modelgen)
to generate dbt on BigQuery from. It does not accept them yet: they are ODCS
v2.3.0 and it needs v3
([#129](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/issues/129)).

It reads files only. It never connects to SAS or a database, and never reads
row data.

```
.sas  .log  metadata run  flow inventory  mapping .xlsx
                        │
                    sas-parse ──► provenance.json + parse_report.json
                                        │
                  ┌─────────────────────┴─────────────────────┐
           sas-openlineage                                 sas-map
                  │                                           │
         OpenLineage JSON                  lineage.db, ODCS contracts, gap reports
                  │                                           │
          sas-viewer-data ──► lineage viewer               sas-ui ──► localhost:5000
```

| Command | Reads | Writes |
|---|---|---|
| `sas-parse` | code, logs, metadata run, inventory, mappings | `provenance.json`, `parse_report.json` |
| `sas-openlineage` | `provenance.json` | one OpenLineage JobEvent per job |
| `sas-viewer-data` | OpenLineage events | data file for the lineage viewer |
| `sas-map` | `provenance.json` | `lineage.db`, ODCS contracts, `mapping_gaps.json`, `lineage_diff.json` |
| `sas-ui` | `lineage.db` | local web explorer |

## Install

```bash
git clone https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage.git
cd wraith-sas-lineage
uv run poe setup
```

Or, for the commands alone: `uv tool install wraith-sas-lineage` (then drop
the `uv run` prefix below).

<!-- --8<-- [start:slice] -->
## Try one flow first

Start small: one flow, a handful of jobs, then fix what the report says and
run again.

`inputs/` is in the repo as empty folders. Git ignores everything you put
under it.

```
inputs/
├── code/       one .sas per job:  JOB.sas
├── logs/       one log per job:   JOB.log or JOB_YYYY.MM.DD_HH.MM.SS.log
├── metadata/   leave empty unless you have a metadata run folder
└── flow.xlsx   one or more rows per job
```

`flow.xlsx` (or `.csv`) is read from its first sheet:

| Column | Required | Value |
|---|---|---|
| `FlowName` | yes | the flow |
| `JobName` | yes | the `.sas` file name without `.sas` |
| `TableName` | no | `LIB.TABLE` |
| `Usage` | no | `Input`, `Output` or `Input&Output` |

Then:

```bash
mkdir -p .local/out

uv run sas-parse \
  --code-dir inputs/code --log-dir inputs/logs \
  --flow-inventory inputs/flow.xlsx \
  --output .local/out/provenance.json \
  --report .local/out/parse_report.json

uv run sas-openlineage \
  --input .local/out/provenance.json \
  --output .local/out/openlineage.json
```

`openlineage.json` holds one event per job. Give `--output` a folder instead
of a `.json` name to get one file per job.

**Check `parse_report.json` before trusting the output:**

- `flow_inventory.jobs_without_code` and
  `flow_inventory.code_files_in_no_flow` should be empty. If not, job and
  file names do not match.
- `flags_by_reason` lists what could not be traced.
- The inventory does not filter: every `.sas` under `inputs/code` is parsed.
- With `TableName` blank, every parsed table is counted as `parser_only`
  under `reconciliation.inventory_tables`.

### See it in the viewer

Put your files in `inputs/`, then:

```bash
scripts/viewer_data.sh          # bus page, if you want both locally
scripts/viewer_data_local.sh    # your page
uv run zensical serve           # localhost:8000/viewer/ and /viewer-local/
```

`viewer_data_local.sh` does the parse and OpenLineage steps above for you, then
builds your own copy of the lineage viewer.

Run it again whenever `inputs/` changes.

Outputs hold your code and table names. `.local/`, `inputs/` and
`docs/viewer-local/` are all ignored by git, so your page exists only on your
machine and never on the published site. A local `zensical build` does put it
in `site/`, so do not copy that folder anywhere public.
<!-- --8<-- [end:slice] -->

## Documentation

- [Usage](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/usage/): every command, option and flag
- [Architecture](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/architecture/): how the parser works
- [Technical reference](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/reference/): file and database schemas
- [Lineage viewer](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/viewer/): live, built from a fictional bus company estate (`tests/fixtures/bus`)
- [Security statement](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/security/)

## Develop

```bash
uv run poe test        # pytest
uv run poe test-ci     # pytest, coverage floor 80%
uv run poe lint        # ruff check
uv run poe format      # ruff format
uv run poe docs-serve  # docs on localhost:8000
uv run playwright install chromium && uv run pytest -m browser   # viewer smoke test
uv run cz commit       # all commits
```

See [CONTRIBUTING.md](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/CONTRIBUTING.md).

---

*Part of the [Ghost Stack](https://git.thomaspeoples.com/thomaspeoples). Sovereign. Self-hosted. No nonsense.*
