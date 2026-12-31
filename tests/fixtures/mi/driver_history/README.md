# driver_history: how the expected table was worked out

Invented bus-company program. `mi.dim_driver` keeps one row per version of a
driver's home depot and grade. The run date is 15 Mar 2026, so a version
closed today ends on 14 Mar 2026, and an open version ends on 31 Dec 2099.
(`matches_sas` compares dates as nanosecond timestamps, which stop in 2262,
so the open end is 2099 and not 9999.)

## Before the run (`sas_check/before/dim_driver.csv`)

| sk | id | name | depot | grade | from | to | flag |
|---|---|---|---|---|---|---|---|
| 1 | D01 | Asha Khan | North | 3 | 2025-01-01 | 2099-12-31 | Y |
| 2 | D02 | Ben Ode | South | 2 | 2025-01-01 | 2025-06-30 | N |
| 3 | D02 | Ben Ode | North | 2 | 2025-07-01 | 2099-12-31 | Y |
| 4 | D03 | Cara Lin | (missing) | 4 | 2025-01-01 | 2099-12-31 | Y |
| 5 | D04 | Dev Rao | East | (missing) | 2025-01-01 | 2099-12-31 | Y |
| 9 | D05 | Eli Fox | East | 1 | 2025-01-01 | 2099-12-31 | Y |

The highest key is 9, not 6 (the row count): keys 6 to 8 went with rows an
earlier clean-up removed. New keys must start at 10.

## The source (`sas_check/input/ods.driver.csv`), in this file order

D07 Gus Wen West 2; D02 Ben Ode North 3; D01 Asha Khan-Smith North 3;
D03 Cara Lin (missing) 4; D04 Dev Rao East (missing); D06 Fay Ng South 1.
D05 is not in it.

## Step by step, as SAS runs the program

1. `select coalesce(max(driver_sk), 0) into :max_sk`: `max_sk` = 9.
2. The update closes a driver whose key is in the source, whose current
   version (flag Y) differs from the source in home depot or grade. SAS
   compares a missing value equal to a missing value (text and number
   alike) and unequal to any other value.
   - D01: North = North, 3 = 3. Same. The name differs
     (`Asha Khan` / `Asha Khan-Smith`) but the name is not tracked. Not
     closed.
   - D02: current version is sk 3, North / 2. Source says North / 3.
     Grade differs. Sk 3 is closed: to = 2026-03-14, flag N. (Sk 2 has
     flag N, so the `where flag = 'Y'` leaves it as it is.)
   - D03: missing = missing, 4 = 4. Same. Not closed.
   - D04: East = East, missing = missing. Same. Not closed.
   - D06, D07: no current version to compare. Not closed.
   - D05: not in the source, so not in the subquery. Not closed: its row
     stays as it is.
3. `work.added`: source rows whose key has no current version left in the
   table. After step 2 the current keys are D01 (sk 1), D03 (sk 4), D04
   (sk 5), D05 (sk 9). Not among them: D02 (just closed), D06, D07. The
   rows are sorted by `driver_id`: D02, D06, D07 (the source order, D07
   first, does not count).
4. The data step numbers them from `max_sk` = 9, one per row in that order:
   D02 = 10, D06 = 11, D07 = 12. Each gets from = 2026-03-15,
   to = 2099-12-31, flag Y, and the source's name, depot and grade.
5. `proc append` adds them. Nothing else in the table moves.

## After the run (`sas_check/expected/dim_driver.csv`)

Sk 1, 2, 4, 5 and 9 are as before; sk 3 is closed (to 2026-03-14, flag N);
sk 10 (D02 North 3), 11 (D06 South 1) and 12 (D07 West 2) are new. Nine rows.

| case | row | result |
|---|---|---|
| changed | D02 | sk 3 closed, sk 10 added |
| unchanged | D01 | no change, the new name is not taken |
| unchanged, missing values | D03 (text), D04 (number) | no change |
| new | D06, D07 | sk 11, 12 |
| missing from the source | D05 | stays as it is, flag Y |
