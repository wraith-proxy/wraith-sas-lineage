[![Documentation](https://img.shields.io/badge/docs-live-brightgreen)](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/)
![License](https://img.shields.io/badge/license-MIT-blue)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)

# 👻 wraith-sas-lineage

Column-level lineage from a SAS DI Studio estate. It reads job code, logs,
metadata extracts and spreadsheets, and writes OpenLineage events and ODCS
data contracts.

`sas-dbt` goes the other way: it turns a folder of SAS, hand-written code
included, into a dbt project that builds on DuckDB and BigQuery. What it
cannot translate with certainty becomes a Stub, never a quiet guess.

The contracts are ODCS v3.2.0, meant for
[wraith-modelgen](https://git.thomaspeoples.com/thomaspeoples/wraith-modelgen).
Each contract carries its own lineage: per column the permanent sources and
every hop, per table the Statements behind them, and what could not be traced.

`modelgen sources` takes a contract as `sas-map` wrote it. `modelgen schema`
does too, once `--servers` says where each library lives and every column has
a kind. `modelgen validate` needs more that is not in the SAS source, such as
the load column, so a person adds it to a copy outside `--contracts-dir`: a
rerun rewrites the contracts in it. See
[usage](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/usage/#with-wraith-modelgen).

It reads files only. It never connects to SAS or a database, and never reads
row data.

```
.sas  .log  metadata run  flow inventory  columns export  mapping .xlsx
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
| `sas-parse` | code, logs, metadata run, inventory, columns export, mappings | `provenance.json`, `parse_report.json` |
| `sas-dbt` | code, shared macros, logs, metadata run | a dbt project and `report.md` |
| `sas-openlineage` | `provenance.json` | one OpenLineage JobEvent per job |
| `sas-viewer-data` | OpenLineage events | data file for the lineage viewer |
| `sas-trace` | `provenance.json` | an Excel workbook, one row per hop |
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
├── metadata/   a metadata run folder or columns.csv, both optional
└── flow.xlsx   one or more rows per job
```

`flow.xlsx` (or `.csv`) is read from its first sheet:

| Column | Required | Value |
|---|---|---|
| `FlowName` | yes | the flow |
| `JobName` | yes | the `.sas` file name without `.sas` |
| `TableName` | no | `LIB.TABLE` |
| `Usage` | no | `Input`, `Output` or `Input&Output` |

`metadata/columns.csv` is the columns export: every table's columns, as SAS
holds them. It is optional but recommended, for hand-written code often never
lists the columns of a table it reads. Make it with the short program under
[Columns export](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/usage/#columns-export),
and add
`--columns inputs/metadata/columns.csv` to the command below.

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
builds your own copy of the lineage viewer. It passes `--columns` when
`inputs/metadata/columns.csv` is there.

Run it again whenever `inputs/` changes.

Outputs hold your code and table names. `.local/`, `inputs/` and
`docs/viewer-local/` are all ignored by git, so your page exists only on your
machine and never on the published site. A local `zensical build` does put it
in `site/`, so do not copy that folder anywhere public.
<!-- --8<-- [end:slice] -->

## Settling a Stub with an AI agent

The folder `.agents/skills/settle-stub/` in this repository lets an agent turn
one Stub of a `sas-dbt` project into SQL, with a second agent trying to break
it. Result: an unproven model that a normal build refuses (`dbt build --vars
'allow_unproven: true'` builds it), or a Stub that stays one. Only SAS output
you put in `sas_check/expected/` makes it proven. The built wheel does not
hold the skill: [install it](#installing-a-skill) in your dbt project and
start it with "settle the Stub <name>".

## Settling a Gap with an AI agent

The folder `.agents/skills/settle-gap/` lets an agent propose the missing
source of one Gap, with the line of SAS that shows it. You say yes or no, and
later runs read your answer. The tools themselves call no AI service. See
[Answering a Gap](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/usage/#answering-a-gap).

## Installing a skill

Copy the skill's folder to `.agents/skills/<skill>/` in the project you work
in. For GitHub Copilot, `.github/skills/<skill>/` is the fallback. This follows
the published docs of GitHub Copilot and Google Antigravity. It was not tried
in either.

Claude Code reads `.claude/skills/`, so link the folder there. From the root
of the project:

```sh
mkdir -p .claude/skills
ln -s ../../.agents/skills/settle-stub .claude/skills/settle-stub
```

In a clone of this repository, do the same for `settle-gap`. The links are
local: do not commit them.

## What is not proven

No SAS was ever run, and no BigQuery was ever run. Every `sas-dbt` result is
checked against answers worked out by hand from SAS's rules, and run on
DuckDB. A table is proven only when it matches SAS output you supply. See
[usage](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/usage/#what-is-not-proven).

## Credits and licences

This project's own code is under the MIT licence (`LICENSE`).

[`sas-lexer`](https://github.com/mishamsk/sas-lexer) by Mike Perlov turns SAS
into tokens. `sas-dbt` and `sas-parse` cannot work without it. Its
licence is **AGPL-3.0-or-later**: the GNU Affero General Public License,
version 3 or later. It is a plain dependency,
installed from PyPI. Its code is not copied into this repository. Read its
licence before you redistribute this tool together with it. The reasons are
in [ADR 0005](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/docs/adr/0005-sas-lexer-as-the-tokeniser.md).

Tests also use `sas-lexer`'s own test cases (AGPL-3.0) and 23 SAS programs
from [`enlighten-apply`](https://github.com/sassoftware/enlighten-apply)
(Apache-2.0), each kept with its licence and source commit under
`tests/fixtures/borrowed/`. They are test data, never in the built package.

The columns that PROC UNIVARIATE, FREQ, CONTENTS, COMPARE and CORR write
were measured with
OpenSAS 0.9.2 (Apache-2.0). None of its code is in this repository.

Also used: [`sqlglot`](https://github.com/tobymao/sqlglot) (MIT) and
[`sqlfluff`](https://github.com/sqlfluff/sqlfluff) (MIT) at run time;
[`dbt-core`](https://github.com/dbt-labs/dbt-core) and
[`dbt-duckdb`](https://github.com/duckdb/dbt-duckdb) (Apache-2.0) to build
the projects `sas-dbt` writes.

## Documentation

- [Usage](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/usage/): every command and option, `sas-dbt` from folder to check, and what is not proven
- [Questions and SQL](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/questions/): questions to ask of `lineage.db`, each with its SQL
- [Architecture](https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/architecture/): how the parser and the translator work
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

## Releasing

A push to `main` runs `release.yml`, which bumps the version, pushes the
`vX.Y.Z` tag and starts `publish.yml` to upload that tag to PyPI.

If a tag is not on PyPI, open Actions, choose `publish.yml` and run it from
`main` with that tag. This applies whether the publish run failed or never
started. It is safe to repeat: files already on PyPI are skipped.

Do not re-run `release.yml` for this, and never delete or move a tag.

---

*Part of the [Ghost Stack](https://git.thomaspeoples.com/thomaspeoples). Sovereign. Self-hosted. No nonsense.*
