# settle-stub trial (#179)

By-hand trial of `.agents/skills/settle-stub/` on two Stubs from invented
programs. Every turn was a fresh sonnet subagent given the instructions file
and the case file on disk. The case files in this folder are the evidence.
Nothing is proven: no SAS ran, nothing was written under `sas_check/expected`.

## What was run

`uv run sas-dbt --code-dir tests/fixtures/mi/<folder> --output <dir>` over
every folder in `tests/fixtures/mi/`. Stubs came from `shift_pay`
(`shift_allowances`, a many-to-many merge) and `fuel_pair` (`fuel`, an
unresolved `&start_dt`). Inputs were copied from the fixture's
`sas_check/input` only.

| Stub | Case file | Rounds | Rulings | End state |
|---|---|---|---|---|
| shift_allowances | `shift_allowances.md` | 4 | 1 succeeded (planted wrong model), 2 succeeded (ties), 3 open (blanks), 4 succeeded (`''` against null) | `open`, stopped for cost before round 5; an `open` attack waits for SAS output |
| fuel | `fuel.md` | 4 | 1, 2, 3 failed (missing-key join, group order, `intnx` end of month), 4 open (all-missing `sum`) | `waiting for SAS output` |

With the table as it stood in the trial both would be `waiting for SAS output`,
not `unproven`, because an `open` attack is left (since fixed, see below). To test the guard, the guarded model
(step 6) was written for both anyway, tagged `unproven`. This is a trial
exception; `shift_allowances/` and `fuel/` here hold those files.

## Criterion 2: planted wrong model

The first draft of `shift_allowances` was written by hand as an inner join on
`driver_id`. Challenger round 1 attacked the many-to-many merge with a
DuckDB example: SAS gives 6 rows (D1's last shift repeats, D3 and D9 kept),
the inner join gives 7. The translator ruled `succeeded` and mended it to
position pairing (see `Attack 1` in the case file). The challenger could not
open the page, so the link and quote were checked by the runner (MERGE
Statement: "The MERGE statement does not produce a Cartesian product on a
many-to-many match-merge.").

## Criterion 3: rerun leaves the settled model alone

Checksums of every file in the project (not `target/`, `logs/`, the database)
before and after a rerun:

```
uv run sas-dbt --code-dir tests/fixtures/mi/fuel_pair --output <project>
not written, models/marts/fuel.sql has the same name: models/stubs/fuel.sql
diff before after: only report.md and sas_dbt_record.json differ
```

Same for `shift_pay`: no Stub came back, `models/marts/shift_allowances.sql`
and its `_settled.yml` unchanged.

## Criterion 4: builds, `shift_pay` project (one Stub only)

```
dbt build
...
07:36:12  1 of 14 ERROR creating sql table model main.shift_allowances ................... [ERROR in 0.13s]
07:36:12  5 of 14 SKIP test matches_sas_shift_allowances ................................. [SKIP]
07:36:12  [ERROR]: in model shift_allowances (models/marts/shift_allowances.sql)
  Invalid Input Error: Unproven: written by AI, not matched to SAS output; see case_files/shift_allowances.md
07:36:12  Done. PASS=12 WARN=0 ERROR=1 SKIP=1 NO-OP=0 REUSED=0 TOTAL=14
```

```
dbt build --vars '{allow_unproven: true}'
...
07:36:19  11 of 14 START sql table model main.shift_allowances ........................... [RUN]
07:36:19  11 of 14 OK created sql table model main.shift_allowances ...................... [OK 12 in 0.05s]
07:36:19  13 of 14 START test matches_sas_shift_allowances ............................... [RUN]
07:36:19  matches_sas: shift_allowances not checked, no sas_check/expected/shift_allowances.csv
07:36:19  13 of 14 PASS matches_sas_shift_allowances ..................................... [PASS in 0.02s]
07:36:19  Done. PASS=14 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=14
```

`fuel_pair` project (it has other, real Stubs that fail either way):

```
dbt build
...
07:36:25  2 of 7 START sql table model main.fuel ......................................... [RUN]
07:36:25  2 of 7 ERROR creating sql table model main.fuel ................................ [ERROR in 0.03s]
07:36:25  7 of 7 SKIP test matches_sas_fuel .............................................. [SKIP]
  Invalid Input Error: Unproven: written by AI, not matched to SAS output; see case_files/fuel.md
07:36:25  Done. PASS=2 WARN=0 ERROR=4 SKIP=1 NO-OP=0 REUSED=0 TOTAL=7
```

```
dbt build --vars '{allow_unproven: true}'
...
07:36:32  6 of 7 START sql table model main.fuel ......................................... [RUN]
07:36:32  6 of 7 OK created sql table model main.fuel .................................... [OK 3 in 0.05s]
07:36:32  7 of 7 START test matches_sas_fuel ............................................. [RUN]
07:36:32  7 of 7 PASS matches_sas_fuel ................................................... [PASS in 0.05s]
07:36:32  Done. PASS=4 WARN=0 ERROR=3 SKIP=0 NO-OP=0 REUSED=0 TOTAL=7
```

A normal build refuses the unproven model, skips its `matches_sas` test and
builds the rest. With the variable, the model builds. Nothing in these
projects reads the unproven model through `ref`, so a skipped dependent model
was not shown; only its test skipped.


## Criterion 4, dependent model skipped

`shift_allowances/allowance_totals.sql` reads the unproven model through
`ref`; it was added to the `shift_pay` project. The other 11 models and
tests are unrelated and build.

```
dbt build
07:38:16  1 of 15 ERROR creating sql table model main.shift_allowances ................... [ERROR in 0.14s]
07:38:16  5 of 15 SKIP test matches_sas_shift_allowances ................................. [SKIP]
07:38:16  9 of 15 SKIP relation main.allowance_totals .................................... [SKIP]
07:38:17  [ERROR]: in model shift_allowances (models/marts/shift_allowances.sql)
07:38:17  Done. PASS=12 WARN=0 ERROR=1 SKIP=2 NO-OP=0 REUSED=0 TOTAL=15
```

```
dbt build --vars '{allow_unproven: true}'
07:38:23  15 of 15 START sql table model main.allowance_totals ........................... [RUN]
07:38:23  15 of 15 OK created sql table model main.allowance_totals ...................... [OK 7 in 0.03s]
07:38:24  Done. PASS=15 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=15
```

## Skill text changed

- `SKILL.md` step 2: how to read a `work.x` with no model, and a source with
  no staging view yet (found on `shift_allowances`).
- `SKILL.md` step 4: when the challenger cannot open pages, the runner opens
  the link and writes a `Link check:` line (found in rounds 1 and 3).
- `SKILL.md` step 6.1: a missing source is declared in the sources file
  (`ods.allowance` was not declared; the build failed without it).
- `SKILL.md` table: `unproven` is reached with an `open` attack left (it is written into `SAS to run`; a normal build still refuses the model); `waiting for SAS output` stays only for `Round` 5 with `Failed in a row` under 2. A pasted SAS output for an `open` attack is ruled from an `unproven` Stub, and `proven` needs none left. This closes the gap below.
- `challenger.md`: the challenger leaves `Round` and the counts alone (one
  challenger bumped `Round`).

## Not proven or found

- Both end with an `open` attack whose point only SAS output settles
  (`SAS to run` in each case file). The trial-time table gave no path to
  `unproven` while one is open (fixed since); the guarded models skipped it.
- Documentation fetching failed for some turns (usage limit, 404s); those
  attacks went `open`, and fuel attack 3 was re-ruled after a runner link
  check.
- `shift_allowances` stopped at round 4 of 5.
