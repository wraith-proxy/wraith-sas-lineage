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

The large run was measured before the work on column lineage and has not been
repeated. A 100-job, 8-flow run then took about 4 s and 55 MB, so the large
run cost about 0.1 s per job against 0.04 s per job at small size: mildly
super-linear. The same small run now takes 12 s and 107 MB (load average about
6). Parsing is single-threaded.

## The bus estate

The bus fixture estate (`tests/fixtures/bus/jobs`, `--estate bus`, code
only) was timed in CPU seconds (`user`) on a shared 6-CPU machine with a
load average of 7 to 10.

| Code | CPU time |
|---|---|
| Before the work on column lineage (244ca1b, fewer jobs) | 1.9 s |
| Each place read from the top of the program (90b3f52) | 32 s |
| Now | 5.3 s |

The macro values at a place are read on from the last statement end already
read, so that reading grows with the length of a program and not with its
square. The blanking of comments, the SQL tokens and the cut into steps of a
text already seen are not worked out again.

One program of 100 short steps took 1.3 s, and one of 400 steps 4.4 s.

## Run it

The small run is part of the normal suite. The large one is deselected
by default (marker `benchmark`):

    uv run --extra dev pytest -m benchmark -s --no-cov tests/benchmark

Set `BENCH_JOBS` and `BENCH_FLOWS` to change the size. The generator is
`tests/benchmark/estate.py`; the timing harness is
`tests/benchmark/run.py`.
