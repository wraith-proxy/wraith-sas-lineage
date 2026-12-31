# Case file: fuel

State: waiting for SAS output
Round: 4
Failed in a row: 3
Passwords: none here. Blank any you meet; add none.
Data: every row below is invented. No real data, no rows from `sas_check/`.

## Stub header

```
-- Stub: the macro variable &start_dt is not worked out
-- From: code/fuel_by_depot.sas, lines 6 to 12
-- Writes: work.fuel
-- Reads: ods.fuel (source), ods.vehicle (source)
-- Needed by: fuel_by_depot
--
-- SAS:
-- proc sql;
-- create table fuel as
--   select v.depot, sum(f.litres) as litres, sum(f.cost) as cost
--   from ods.fuel f
--   inner join ods.vehicle v on f.vehicle_id = v.vehicle_id
--   where f.fuel_date between &start_dt and &end_dt
--   group by v.depot;
```

Where `&start_dt` and `&end_dt` come from (same program, lines 1 to 4, and
the `%include`d file):

```
%include "../shared/include/run_dates.sas";
%let month = 202611;
%run_dates(&month)

%macro run_dates(yyyymm);
  %global start_dt end_dt;
  %let start_dt = %sysfunc(inputn(&yyyymm.01, yymmdd8.));
  %let end_dt = %sysfunc(intnx(month, &start_dt, 0, e));
%mend run_dates;
```

## Inputs and outputs

| Table | Read or written | How SQL reads it | Columns |
|---|---|---|---|
| ods.fuel | read | `{{ ref('stg_ods__fuels') }}` | fuel_id, vehicle_id, fuel_date (date), litres, cost |
| ods.vehicle | read | `{{ ref('stg_ods__vehicles') }}` | vehicle_id, depot |
| work.fuel | written | this model | depot, litres, cost |

## Current SQL

```sql
with params as (
    select date '2026-11-01' as start_dt, date '2026-11-30' as end_dt
),
final as (
    select
        v.depot,
        sum(f.litres) as litres,
        sum(f.cost) as cost
    from {{ ref('stg_ods__fuels') }} as f
    inner join {{ ref('stg_ods__vehicles') }} as v
        on f.vehicle_id is not distinct from v.vehicle_id
    cross join params as p
    where f.fuel_date between p.start_dt and p.end_dt
    group by v.depot
    order by v.depot nulls first
)
select * from final
```

## Translator notes

- `%let month = 202611` and `%run_dates`: start_dt is 2026-11-01
  (`inputn('20261101', yymmdd8.)`), end_dt is `intnx(month, start, 0, e)`, the
  last day of that month, 2026-11-30. Both are SAS date numbers, so the SQL
  uses date literals in `params`. SAS rule: dates are day counts, no time part.
  `intnx` alignment `e` is settled by the INTNX page (attack 3): "END specifies that
  the returned date or datetime value is aligned to the end of the interval."
  `doubtful`: `inputn` with `yymmdd8.` is not covered by a page opened; see
  `SAS to run`.
- `from ods.fuel f inner join ods.vehicle v on f.vehicle_id = v.vehicle_id`:
  inner join keeps only matched rows. SQL uses `is not distinct from`, so a
  missing `vehicle_id` on both sides matches. I believe PROC SQL
  treats missing = missing as true in a join. Settled by the SAS documentation
  (attack 1, link checked): "Any null will match with any other null of the
  same type (character or numeric) in a join." Several missing keys on each
  side give every pairing, as `is not distinct from` does.
- `where f.fuel_date between &start_dt and &end_dt`: `between` is inclusive at
  both ends, so 2026-11-01 and 2026-11-30 are kept. A missing `fuel_date`
  is dropped (a missing number is below the start).
- `sum(f.litres)`, `sum(f.cost)` with `group by v.depot`: SAS sum ignores
  missing values; the sum of only missing values being missing is `doubtful`
  (attack 4): the SUM function page says so for the function, not for the PROC
  SQL aggregate; see `SAS to run`.
  A missing depot forms its own group, as in SQL.
- `create table fuel` (work.fuel): `group by` in SAS returns rows sorted by
  depot, missing first; the SQL ends with `order by v.depot nulls first`.
  The documentation says only that `group by` acts as `order by` and that
  missing values form one group; byte order (uppercase first) and missing
  first are not stated there (attack 2), so they rest on my belief.

## Example rows

ods.fuel (`stg_ods__fuels`):

| fuel_id | vehicle_id | fuel_date | litres | cost |
|---|---|---|---|---|
| 1 | 10 | 2026-10-31 | 50 | 100 |
| 2 | 10 | 2026-11-01 | 40 | 80 |
| 3 | 11 | 2026-11-15 | 30 | 60 |
| 4 | 10 | 2026-11-30 | 20 | 40 |
| 5 | 12 | 2026-12-01 | 99 | 99 |
| 6 | 11 | 2026-11-20 | missing | missing |
| 7 | 13 | 2026-11-10 | 5 | 10 |
| 8 | missing | 2026-11-12 | 7 | 14 |
| 9 | 14 | 2026-11-05 | missing | missing |

ods.vehicle (`stg_ods__vehicles`):

| vehicle_id | depot |
|---|---|
| 10 | North |
| 11 | North |
| 12 | South |
| 14 | East |
| missing | Ghost |

Output of the SQL in DuckDB (fuel 1, 5 outside the month; 7 has no vehicle):

| depot | litres | cost |
|---|---|---|
| East | missing | missing |
| Ghost | 7 | 14 |
| North | 90 | 180 |

The Ghost row depends on the missing-key join, which the documentation settles (attack 1).

## Trap checklist

- missing values: applies (missing `vehicle_id` join key, tried in attack 1 and held; missing litres/cost in sums, tried in attack 4, ruled `open`: all-missing aggregate sum not in documentation, awaiting SAS output)
- blanks: not in this SAS: depot is only grouped and ordered, never compared with a literal or padded (SAS lines 21-25)
- sort order: applies (`group by` output order, tried in attack 2 and held; byte order and missing-first not stated in the documentation)
- ties: not in this SAS: no rank, top-n or first-by-group; only sum (SAS line 19)
- many-to-many `merge`: not in this SAS: it is a PROC SQL join, no data step `merge` (SAS line 23)
- `retain`: not in this SAS: no data step, no retain or sum statement
- `first.` and `last.`: not in this SAS: no `by` in a data step (SAS line 25 is SQL group by)
- dates: applies (`&start_dt`/`&end_dt` from `inputn` and `intnx`, tried in attack 3, held: INTNX page says END aligns to the end of the interval; `inputn` with `yymmdd8.` still awaits SAS output)
- lengths: not in this SAS: no data step creating character variables; depot comes straight from ods.vehicle
- dividing by zero: not in this SAS: no division (SAS lines 19-25)
- `where=` against `if`: not in this SAS: a single SQL `where`, no data step `if` (SAS line 24)
- rounding: not in this SAS: no `round()` call

## Attacks

### Attack 1: Missing values
SAS rule: PROC SQL matches a missing join key to a missing join key of the same type, and several missings on each side give every pairing.
Link: https://support.sas.com/documentation/cdl/en/sqlproc/62086/HTML/default/a001361784.htm
Quote: "PROC SQL treats nulls as missing values and as matches for joins." and "Any null will match with any other null of the same type (character or numeric) in a join."
Example:
```
create table f as select * from (values (8,NULL::int,date '2026-11-12',7,14),(2,10,date '2026-11-01',40,80),(10,NULL,date '2026-11-13',3,6)) t(fuel_id,vehicle_id,fuel_date,litres,cost);
create table v as select * from (values (NULL::int,'Ghost'),(10,'North'),(NULL,'Ghost2')) t(vehicle_id,depot);
with params as (select date '2026-11-01' as s, date '2026-11-30' as e)
select v.depot,sum(f.litres) litres,sum(f.cost) cost from f inner join v on f.vehicle_id is not distinct from v.vehicle_id cross join params p where f.fuel_date between p.s and p.e group by v.depot order by v.depot nulls first;
```
SAS gives: Ghost 10 20; Ghost2 10 20; North 40 80 (each missing fuel key pairs with each missing vehicle key, per the doc quote; not run in SAS).
Model gives: Ghost 10 20; Ghost2 10 20; North 40 80
Ruling: failed: the example runs in DuckDB and its output (Ghost 10 20; Ghost2 10 20; North 40 80) equals the SAS rows the attack expects. The link opens and both quoted sentences are on it (section "The Effects of Null Values on Joins"). The attack confirms the model's `is not distinct from` join rather than refuting it.

### Attack 2: Sort order
SAS rule: PROC SQL sorts `group by` output itself, ascending by byte order (uppercase before lowercase), a missing value first.
Link: http://support.sas.com/documentation/cdl/en/sqlproc/62086/HTML/default/a001334122.htm
Quote: "PROC SQL treats the GROUP BY clause as if it were an ORDER BY clause" and "When a column contains missing values, PROC SQL treats the missing values as a single group." The page does not itself state the byte order or that missing comes first (the Continent example only shows blank rows listed before Africa), so the documentation only partly settles this: the translator may rule `open` on the byte-order part.
Example:
```
create table f as select * from (values (1,10,date '2026-11-01',1,1),(2,11,date '2026-11-02',2,2),(3,12,date '2026-11-03',4,4),(4,13,date '2026-11-04',8,8)) t(fuel_id,vehicle_id,fuel_date,litres,cost);
create table v as select * from (values (10,'north'),(11,'South'),(12,'East'),(13,NULL)) t(vehicle_id,depot);
with params as (select date '2026-11-01' s, date '2026-11-30' e) select v.depot,sum(f.litres) litres,sum(f.cost) cost from f inner join v on f.vehicle_id is not distinct from v.vehicle_id cross join params p where f.fuel_date between p.s and p.e group by v.depot order by v.depot nulls first;
```
SAS gives: (missing) 8 8; East 4 4; South 2 2; north 1 1 (missing first, then bytes: E < S < n; not run in SAS).
Model gives: None 8 8; East 4 4; South 2 2; north 1 1
Ruling: failed: the example runs in DuckDB and its output (missing 8 8; East 4 4; South 2 2; north 1 1) equals the SAS rows the attack expects, so it shows no difference. The link opens and both quoted sentences are on the page (checked by fetching it). The page does not state byte order or missing-first; that part of the expected rows is a guess about SAS, but the model already gives those rows.

### Attack 3: Dates
SAS rule: `intnx(month, start, 0, e)` returns the last day of the month as a SAS date (a day count, no time part), so `between &start_dt and &end_dt` keeps rows dated 2026-11-01 through 2026-11-30 inclusive and drops 2026-10-31 and 2026-12-01.
Link: none opened. The pages tried (support.sas.com lefunctionsref/63354 pages and documentation.sas.com pgmsascdc 9.4_3.5 INTNX page, guessed URLs) returned HTTP 404, and a web search failed (usage limit). Documentation could not be reached, so this attack has no verified link.
Quote: none verified. Claimed from memory, not checked: INTNX alignment `E` "aligns the date to the end of the interval"; the translator may rule `open`.
Example:
```
create table f as select * from (values (1,10,date '2026-10-31',1,1),(2,10,date '2026-11-01',2,2),(3,10,date '2026-11-30',4,4),(4,10,date '2026-12-01',8,8)) t(fuel_id,vehicle_id,fuel_date,litres,cost);
create table v as select * from (values (10,'North')) t(vehicle_id,depot);
with params as (select date '2026-11-01' s, date '2026-11-30' e) select v.depot,sum(f.litres) litres,sum(f.cost) cost from f inner join v on f.vehicle_id is not distinct from v.vehicle_id cross join params p where f.fuel_date between p.s and p.e group by v.depot;
```
SAS gives: North 6 6 (rows 2 and 3 kept; 2026-10-31 and 2026-12-01 dropped; not run in SAS).
Model gives: North 6 6
Link check (by the skill runner, who opened the page): https://support.sas.com/documentation/cdl/en/lefunctionsref/63354/HTML/default/p10v3sa3i4kfxfn1sovhi5xzxh8n.htm (INTNX Function) says: "END specifies that the returned date or datetime value is aligned to the end of the interval." Its example `intnx('month','01jan95'd,5,'end')` returns 30JUN95. Use this link and quote in place of the missing ones above; the translator re-rules this attack.
Ruling: failed: the example runs in DuckDB and gives North 6 6, equal to the SAS rows the attack expects, so it shows no difference. I opened the link (INTNX Function, SAS 9.3 Functions and CALL Routines): "END specifies that the returned date or datetime value is aligned to the end of the interval." and its example `intnx('month','01jan95'd,5,'end')` returns 30JUN95, so `intnx(month, start, 0, e)` is the last day of the month as the model has it. This replaces the earlier `open` ruling. `inputn(..., yymmdd8.)` is not covered by this page; the attack does not claim it, and `SAS to run` point 2 still covers it.

### Attack 4: Missing values (litres and cost in sums)
SAS rule: the SUM aggregate skips missing values, so a group with some missing litres or cost sums the rest, and a group where every value is missing gives missing (not 0). Litres and cost are summed separately, so one can be missing while the other is not.
Link: https://support.sas.com/documentation/cdl/en/lefunctionsref/63354/HTML/default/n0zxive1z1ctqin12w06c85jfigd.htm
Quote: "If you use only one argument, then the value of that argument is returned." (under "If all the arguments have missing values") and "Otherwise, the result is the sum of the nonmissing values." This is the Base SAS SUM function page, opened and checked; it is not the PROC SQL aggregate page. The PROC SQL page https://support.sas.com/documentation/cdl/en/sqlproc/63043/HTML/default/p0xwc73ekemkapn1byhceqrwrisb.htm only says "many aggregate functions ignore missing values" and does not name SUM or the all-missing case. So the documentation settles the one-argument function and only supports the aggregate by analogy: the translator may rule `open` on the all-missing aggregate.
Example:
```
create table f as select * from (values (1,10,date '2026-11-01',40,80),(2,10,date '2026-11-02',NULL::int,NULL::int),(3,11,date '2026-11-03',NULL,30),(4,14,date '2026-11-05',NULL,NULL),(5,14,date '2026-11-06',NULL,NULL)) t(fuel_id,vehicle_id,fuel_date,litres,cost);
create table v as select * from (values (10,'North'),(11,'West'),(14,'East')) t(vehicle_id,depot);
with params as (select date '2026-11-01' s, date '2026-11-30' e) select v.depot,sum(f.litres) litres,sum(f.cost) cost from f inner join v on f.vehicle_id is not distinct from v.vehicle_id cross join params p where f.fuel_date between p.s and p.e group by v.depot order by v.depot nulls first;
```
SAS gives: East . .; North 40 80; West . 30 (missing skipped; East has only missing so both sums are missing; West litres missing but cost 30; not run in SAS).
Model gives: East NULL NULL; North 40 80; West NULL 30
Ruling: open: the example runs in DuckDB (East NULL NULL; North 40 80; West NULL 30) and equals the SAS rows the attack expects. The link opens and the quoted sentences are on it (SUM Function: "Returns the sum of the nonmissing arguments."; "If you use two or more arguments, then a standard missing value (.) is returned."; "If you use only one argument, then the value of that argument is returned."), but it is the Base SAS SUM function and does not mention PROC SQL or aggregates. Whether the PROC SQL aggregate SUM of only missing values is missing (not 0) is not stated in documentation; it is a guess about SAS. SAS to run, point 3. `Failed in a row` stays at 3.

## SAS to run

Doubtful point: does a PROC SQL inner join match a missing `vehicle_id` to a
missing `vehicle_id`? Expect one row for Ghost (litres 7, cost 14) if yes.

```
data ods_fuel;
  input fuel_id vehicle_id fuel_date :yymmdd10. litres cost;
  format fuel_date yymmdd10.;
  datalines;
8 . 2026-11-12 7 14
2 10 2026-11-01 40 80
;
run;
data ods_vehicle;
  length depot $8;
  input vehicle_id depot $;
  datalines;
. Ghost
10 North
;
run;
proc sql;
  create table fuel as
    select v.depot, sum(f.litres) as litres, sum(f.cost) as cost
    from ods_fuel f
    inner join ods_vehicle v on f.vehicle_id = v.vehicle_id
    where f.fuel_date between '01nov2026'd and '30nov2026'd
    group by v.depot;
quit;
proc print data=fuel; run;
```

Doubtful point 2 (attack 3): do `&start_dt` and `&end_dt` resolve to
2026-11-01 and 2026-11-30, and is the range inclusive at both ends? Expect
`start=01NOV2026 end=30NOV2026` and North 6 6 (rows 2 and 3 only).

```
%macro run_dates(yyyymm);
  %global start_dt end_dt;
  %let start_dt = %sysfunc(inputn(&yyyymm.01, yymmdd8.));
  %let end_dt = %sysfunc(intnx(month, &start_dt, 0, e));
%mend run_dates;
%run_dates(202611)
%put start=%sysfunc(putn(&start_dt, date9.)) end=%sysfunc(putn(&end_dt, date9.));
data ods_fuel;
  input fuel_id vehicle_id fuel_date :yymmdd10. litres cost;
  format fuel_date yymmdd10.;
  datalines;
1 10 2026-10-31 1 1
2 10 2026-11-01 2 2
3 10 2026-11-30 4 4
4 10 2026-12-01 8 8
;
run;
data ods_vehicle;
  length depot $8;
  input vehicle_id depot $;
  datalines;
10 North
;
run;
proc sql;
  create table fuel as
    select v.depot, sum(f.litres) as litres, sum(f.cost) as cost
    from ods_fuel f
    inner join ods_vehicle v on f.vehicle_id = v.vehicle_id
    where f.fuel_date between &start_dt and &end_dt
    group by v.depot;
quit;
proc print data=fuel; run;
```

Doubtful point 3 (attack 4): does PROC SQL `sum()` of only missing values give
missing (not 0)? Expect East `.` `.`; North 40 80; West `.` 30.

```
data ods_fuel;
  input fuel_id vehicle_id fuel_date :yymmdd10. litres cost;
  format fuel_date yymmdd10.;
  datalines;
1 10 2026-11-01 40 80
2 10 2026-11-02 . .
3 11 2026-11-03 . 30
4 14 2026-11-05 . .
5 14 2026-11-06 . .
;
run;
data ods_vehicle;
  length depot $8;
  input vehicle_id depot $;
  datalines;
10 North
11 West
14 East
;
run;
proc sql;
  create table fuel as
    select v.depot, sum(f.litres) as litres, sum(f.cost) as cost
    from ods_fuel f
    inner join ods_vehicle v on f.vehicle_id = v.vehicle_id
    where f.fuel_date between '01nov2026'd and '30nov2026'd
    group by v.depot;
quit;
proc print data=fuel; run;
```

## SAS output

None yet.
