# Making dbt faster

Settings that cut the time dbt spends on itself: starting up, parsing and
running tests in CI. None of them makes a query faster. To see how much
there is to win, compare `time dbt parse` with the time of the whole job.

Measured with dbt 1.12.8 on DuckDB, 6 cores, December 2026. The times are
single runs unless stated, so treat differences under 10% as noise.

## Any dbt project

A project of 150 models and 300 tests:

| Knob | Before | After |
|---|---|---|
| Keep `target/partial_parse.msgpack` between runs | parse 6.5 s | 3.4 s |
| The same, after changing one model | parse 6.5 s | 4.2 s |
| Build only what changed: `--select <model>+` | build 15.7 s | 5.5 s |
| Run `parse`, `build` and `ls` in one process | 25.2 s | 18.5 s |
| No log file: `--log-level-file none` | build 15.7 s | 13.7 s |

### Keep the parsed project

dbt saves what it parsed in `target/partial_parse.msgpack` and next time
parses only what changed. A CI job that starts from a clean checkout throws
that away, so cache the file between jobs.

dbt parses everything again when any of these change: `--vars`,
`profiles.yml`, `dbt_project.yml`, the installed packages, the dbt version,
or a few widely used macros such as `generate_schema_name`
([dbt docs](https://docs.getdbt.com/reference/parsing)). A `--vars` value that
differs on every run, such as a timestamp, therefore makes the file useless:
the parse took 6.7 s with it, as slow as with no file. The same goes for an
environment variable read in `profiles.yml` or `dbt_project.yml`.

### Build only what changed

In CI, `--select state:modified+ --defer --state <folder>` builds the changed
models and what reads them, and takes the rest from the last good run.
`<folder>` holds that run's `manifest.json`. The table shows a plain
`--select m5+`; `state:modified` was not measured here.

### Run several commands in one process

Importing dbt takes about 2 s, and every `dbt` command pays it. A job that
runs several can start them from one Python script:

```python
from dbt.cli.main import dbtRunner

dbt = dbtRunner()
for command in (["parse"], ["build"], ["docs", "generate"]):
    if not dbt.invoke(command).success:
        raise SystemExit(1)
```

Run them one after another. dbt does not support parallel runs in one
process ([dbt docs](https://docs.getdbt.com/reference/programmatic-invocations)).

## Tests that start dbt

For a Python test suite that runs dbt many times on small projects. One
build of 3 nodes:

| How dbt is started | Time |
|---|---|
| A new process each time | 5.9 s |
| In the test process | 1.6 s |
| In the test process, with dbt's test cache | 0.45 s |

### Start dbt inside the test process

Use `dbtRunner`, or `cli.main` when a test checks the exit code and output
that the command line gives. What a new process used to reset is now up to
the helper:

- run with the project as the working directory, and restore it afterwards,
  with the environment;
- on DuckDB, close the database after each run:
  `DuckDBConnectionManager.close_all_connections()`;
- reset the warnings dbt shows once per process:
  `dbt.deprecations.reset_deprecations()`.

This repo's helper is `dbt_build` in `tests/test_sas_dbt/conftest.py`.

### Turn on dbt's test cache

dbt parses the 560 or so macros it ships with on every run, which was most of
the 1.6 s above. It has a cache for its own tests:

```python
from dbt_common.tests import enable_test_caching

enable_test_caching()
```

It remembers each macro by its full text, so two projects cannot mix. It only
helps when one process runs dbt more than once. It is internal to dbt, not a
documented setting: use it in tests, not in production, and check it after an
upgrade.

### Run the tests in parallel

With `pytest-xdist`:

- `-n auto --dist loadfile` keeps a file on one worker, so a build shared by
  the file happens once.
- xdist starts the files with the most tests first. If the slow files have few
  tests, put them first in `pytest_collection_modifyitems` and pass
  `--no-loadscope-reorder`.
- Python's garbage collector scans dbt's large object trees again and again.
  `gc.set_threshold(100_000, 20, 100)` in `conftest.py` makes that rare, for
  about 15 MB more memory per worker.

### Use the faster coverage method

With dbt in the test process, coverage traces dbt as well. On Python 3.12 or
later, coverage.py can use Python's own monitoring instead. This repo's full
suite took 2 min 30 s with it and 5 min 50 s without, with the same lines
covered:

```toml
[tool.coverage.run]
core = "sysmon"
```

On Python 3.12 and 3.13 it cannot measure branches: with `branch = true`,
coverage.py warns and goes back to the slower method.

## What the steps gave here

The 2,200 tests in `tests/test_sas_dbt`, which run dbt about 140 times:

| Step | Time |
|---|---|
| A new dbt process for each run | 241 s |
| dbt in the test process | about 160 s |
| dbt's test cache, and no second formatting pass in `sas-dbt` | 123 s |
| Slow files first | 118 s |
| Fewer garbage collections | 110 s (median of three runs) |

## What did not help

- **More or fewer dbt threads.** 1, 4 and 8 threads took 16.3, 15.7 and
  15.8 s on DuckDB. On a warehouse that runs queries elsewhere, more threads
  can help: measure it.
- **Test folders in memory** (`/dev/shm`): 134 s against 135 s.
- **No dbt log file in the small test builds:** no change. It showed only on
  the 150-model project.
- **Slow files first, before the other steps:** no change over eleven runs.
  It paid off only once dbt itself was cheaper.
