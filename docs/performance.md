# Performance

`sas-parse` was timed on a synthetic estate built from the bus fixture
jobs: renamed copies of the 24 job templates, each copy keeping its
lineage self-consistent, with neighbouring copies sharing table names so
tables are reused across flows. Flows are consecutive slices of the job
list. Input is `--code-dir`, one `--flow-inventory` CSV and one mapping
workbook per flow (`--excel <folder>`).

| Estate | Value |
|---|---|
| Jobs | 5,000 |
| Flows | 400 |
| Mapping workbooks | 400 (one per flow) |
| Tables / columns / lineage hops | 15,126 / 99,291 / 125,285 |
| Wall time | 491 s (about 8 minutes) |
| Peak RSS | 1,127 MB |
| Machine | 6 CPUs, 31 GB RAM, single process |

A 100-job, 8-flow run takes about 4 s and 55 MB, so the large run costs
about 0.1 s per job against 0.04 s per job at small size: mildly
super-linear. Parsing is single-threaded.

## Run it

The small run is part of the normal suite. The large one is deselected
by default (marker `benchmark`):

    uv run --extra dev pytest -m benchmark -s --no-cov tests/benchmark

Set `BENCH_JOBS` and `BENCH_FLOWS` to change the size. The generator is
`tests/benchmark/estate.py`; the timing harness is
`tests/benchmark/run.py`.
