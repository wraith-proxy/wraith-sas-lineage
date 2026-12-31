# Case file: shift_allowances

State: open
Round: 4
Failed in a row: 0
Passwords: none here. Blank any you meet; add none.
Data: every row below is invented. No real data, no rows from `sas_check/`.

## Stub header

```
-- Stub: many-to-many merge: shifts and allowances are each sorted within driver_id, so both repeat a key, and SAS pairs the rows by position
-- From: code/shift_pay.sas, lines 41 to 44
-- Writes: mart.shift_allowances
-- Reads: work.shifts (a working table with no model of its own, made by code/shift_pay.sas, lines 10 to 15), work.allowances (a working table with no model of its own, made by code/shift_pay.sas, lines 36 to 38)
-- Needed by: nothing
--
-- SAS:
-- data mart.shift_allowances;
-- merge shifts allowances;
-- by driver_id;
-- run;
```

Lines 1 to 15 and 36 to 38 of `code/shift_pay.sas` make the two inputs:

```
proc sort data=ods.shift out=shifts;  by driver_id shift_date;  run;
proc sort data=ods.driver out=drivers; by driver_id; run;
data shifts;
  merge shifts(in=a) drivers(in=b keep=driver_id driver_name grade);
  by driver_id;
  if a;
  known_driver = b;
run;
proc sort data=ods.allowance out=allowances;
  by driver_id allowance_type;
run;
```

## Inputs and outputs

| Table | Read or written | How SQL reads it | Columns |
|---|---|---|---|
| work.shifts | read | built in a `with` part from `{{ ref('stg_ods__shifts') }}` and `{{ ref('drivers') }}` (no model of its own) | shift_id, driver_id, shift_date, hours, driver_name, grade, known_driver |
| work.allowances | read | built from `{{ source('ods', 'allowance') }}` (no staging view yet) | driver_id, allowance_type, amount |
| mart.shift_allowances | written | this model | all of the above |

## Current SQL

```sql
with shifts as (
    select
        s.shift_id,
        s.driver_id,
        s.shift_date,
        s.hours,
        d.driver_name,
        d.grade,
        case when d.driver_id is null then 0 else 1 end as known_driver,
        row_number() over (
            partition by s.driver_id
            order by s.shift_date nulls first, s.file_rn
        ) as rn
    from (
        select *, row_number() over () as file_rn
        from {{ ref('stg_ods__shifts') }}
    ) s
    left join {{ ref('drivers') }} d
        on s.driver_id is not distinct from d.driver_id
),

allowances as (
    select
        driver_id,
        allowance_type,
        amount,
        row_number() over (
            partition by driver_id
            order by coalesce(allowance_type, ''), file_rn
        ) as rn
    from (
        select *, row_number() over () as file_rn
        from {{ source('ods', 'allowance') }}
    )
),

slots as (
    select
        k.driver_id,
        g.slot,
        coalesce(sc.n, 0) as shift_n,
        coalesce(ac.n, 0) as allowance_n
    from (
        select driver_id from shifts
        union
        select driver_id from allowances
    ) k
    left join (
        select driver_id, count(*) as n from shifts group by driver_id
    ) sc on sc.driver_id is not distinct from k.driver_id
    left join (
        select driver_id, count(*) as n from allowances group by driver_id
    ) ac on ac.driver_id is not distinct from k.driver_id
    cross join unnest(
        generate_series(1, greatest(coalesce(sc.n, 0), coalesce(ac.n, 0)))
    ) as g(slot)
),

final as (
    select
        s.shift_id,
        k.driver_id,
        s.shift_date,
        s.hours,
        s.driver_name,
        s.grade,
        s.known_driver,
        a.allowance_type,
        a.amount,
        k.slot
    from slots k
    left join shifts s
        on s.driver_id is not distinct from k.driver_id
        and s.rn = least(k.slot, k.shift_n)
    left join allowances a
        on a.driver_id is not distinct from k.driver_id
        and a.rn = least(k.slot, k.allowance_n)
)

select * exclude (slot) from final
order by driver_id nulls first, slot
```

## Translator notes

Mended in round 1 after attack 1 succeeded, in round 2 after attack 2 succeeded, and in round 4 after attack 4 succeeded.
- `proc sort ... out=shifts; by driver_id shift_date`: `row_number()` partitioned by driver_id, ordered by shift_date then `file_rn`, missing first (SAS sorts missing first). `file_rn` is `row_number() over ()` taken on the staging read before the join, so it is the file's row order; SAS keeps input order on ties because EQUALS is the default (PROC SORT page, Default: EQUALS). Relies on DuckDB keeping file order for a CSV read (insertion order is preserved by default; checked on a CSV with 3 rows).
- `data shifts; merge shifts(in=a) drivers(...); by driver_id; if a; known_driver = b`: left join from shifts, so every shift is kept (`if a`); known_driver is 1 when a driver matched, else 0 (b is 0 or 1 in SAS). Keys compared with `is not distinct from` because SAS matches missing keys to each other.
- `proc sort data=ods.allowance out=allowances; by driver_id allowance_type`: `row_number()` partitioned by driver_id, ordered by `coalesce(allowance_type, '')` (SAS has one blank for a missing character value, so null and '' are the same sort value and sort first; per the SAS Missing Values page, "Missing values of character variables are smaller than any printable character value."); `file_rn` (row order of the source read, taken before any other step) breaks ties, not amount. Output is ordered by driver_id then merge slot, which is SAS's output order (slot k pairs sorted row k of each side).
- `merge shifts allowances; by driver_id`: many-to-many, per the MERGE Statement page ("does not produce a Cartesian product ... performs a one-to-one merge while there are observations in the BY group in at least one data set"). Per key, slots 1 to max(count of shifts, count of allowances); slot k takes row least(k, count) of each side, so the shorter side repeats its last row; a key on one side only is kept with the other side's columns missing (null). Output ordered by driver_id, shift_date, allowance_type, as the sorted inputs give.
- Attack 4 note: DuckDB reads an empty CSV field as null, never '' (checked on a 3-row CSV: both empty fields came back null, `= ''` null), so a null and an '' in one column cannot come from this project's CSV reads; the example puts '' in by hand. The attack still meets the skill's rules (runs, SAS rows differ, quote on the page), so it succeeded and the mend is kept; it is harmless on real inputs. Not applied to `driver_id` keys or shifts: shift_date is a date, and a driver_id '' against null is the same input-cannot-happen case, untried.
- doubtful: whether a trailing blank in a by key (`'D1 '` against `'D1'`) joins one by group; the model compares keys exactly. Attack 3 is open; SAS to run written.

## Example rows

```sql
create table shifts as select * from (values
  (1,'D1','2026-11-02',8.0,'Ann','A',1),
  (2,'D1','2026-11-03',3.5,'Ann','A',1),
  (3,'D2','2026-11-02',7.5,'Bo','B',1),
  (4,'D3','2026-11-02',10.0,'Cy','A',1)
) t(shift_id,driver_id,shift_date,hours,driver_name,grade,known_driver);
create table allowances as select * from (values
  ('D1','MEAL',5),('D1','NIGHT',12),('D1','TRAVEL',7),
  ('D2','MEAL',5),('D9','MEAL',5)
) t(driver_id,allowance_type,amount);
```

## Trap checklist

- missing values: applies (attack 4 succeeded, mended round 4 with coalesce in the allowance order by; the example cannot arise from CSV reads, which give null; a missing driver_id key matching in `by driver_id`, line 43, still untried)
- blanks: applies (attack 3, trailing blank in a by key, ruled open, waiting for SAS output; leading blanks still untried; '' against null in allowance_type tried by attack 4)
- sort order: applies (untried again, order by of the allowances sort changed in round 4 (coalesce), final order by changed in round 2 to driver_id then slot; the model orders rows itself, SAS takes the proc sort order of lines 28 and 36 to 37)
- ties: applies (attack 2 succeeded, mended with file_rn; attack 2 example re-run in round 4 on the new SQL gives 9 then 5, but the order by changed, so untried as a trap)
- many-to-many `merge`: applies (attack 1, succeeded, mended; re-run in rounds 2 and 4 on the new SQL, still gives the 6 SAS rows)
- `retain`: not in this SAS: no retain or sum statement in lines 41 to 44
- `first.` and `last.`: not in this SAS: no first. or last. in lines 41 to 44
- dates: not in this SAS: shift_date is only a sort key (line 28), no date arithmetic or format in lines 41 to 44
- lengths: not in this SAS: no new character variable is made in lines 41 to 44
- dividing by zero: not in this SAS: no division in lines 41 to 44
- `where=` against `if`: not in this SAS: no where= anywhere in lines 28 to 44; the `if a` at line 33 is a plain subsetting if with no first. or retain after it
- rounding: not in this SAS: no round() in lines 41 to 44

## Attacks

### Attack 1: many-to-many merge
SAS rule: a merge with by pairs the rows of a repeated key by position, repeats the last row of the shorter side, and keeps keys found in only one input (the other side's columns stay missing); it does not make a cross product and does not drop unmatched keys.
Link: https://support.sas.com/documentation/cdl/en/lrcon/65287/HTML/default/viewer.htm#p0kvovq2cfuk4tn19i2l6n3gx9pf.htm
Quote: NOT VERIFIED. The page would not open as text (only site navigation came back), so I cannot quote it. From memory, the Match-Merging section says that when several data sets have observations with the same BY value, the observations are combined one to one in order, and the last one repeats when one side runs out. The translator should rule this `open` until someone reads the page.
Example:
```sql
create table shifts as select * from (values
  (1,'D1','2026-11-02',8.0,'Ann','A',1),
  (2,'D1','2026-11-03',3.5,'Ann','A',1),
  (3,'D2','2026-11-02',7.5,'Bo','B',1),
  (4,'D3','2026-11-02',10.0,'Cy','A',1)
) t(shift_id,driver_id,shift_date,hours,driver_name,grade,known_driver);
create table allowances as select * from (values
  ('D1','MEAL',5),('D1','NIGHT',12),('D1','TRAVEL',7),
  ('D2','MEAL',5),('D9','MEAL',5)
) t(driver_id,allowance_type,amount);
select s.*, a.allowance_type, a.amount from shifts s inner join allowances a using (driver_id);
```
SAS gives (7 rows is wrong; SAS gives 6, sorted by driver_id, shift_date, allowance_type):
(1,D1,2026-11-02,8.0,Ann,A,1,MEAL,5)
(2,D1,2026-11-03,3.5,Ann,A,1,NIGHT,12)
(2,D1,2026-11-03,3.5,Ann,A,1,TRAVEL,7)  -- last shift row repeats
(3,D2,2026-11-02,7.5,Bo,B,1,MEAL,5)
(4,D3,2026-11-02,10.0,Cy,A,1,blank,missing)  -- D3 has no allowance, kept
(.,D9,missing,missing,blank,blank,missing,MEAL,5)  -- D9 has no shift, kept
Model gives (7 rows, run in DuckDB):
(1,D1,2026-11-02,8.0,Ann,A,1,TRAVEL,7)
(1,D1,2026-11-02,8.0,Ann,A,1,NIGHT,12)
(1,D1,2026-11-02,8.0,Ann,A,1,MEAL,5)
(2,D1,2026-11-03,3.5,Ann,A,1,TRAVEL,7)
(2,D1,2026-11-03,3.5,Ann,A,1,NIGHT,12)
(2,D1,2026-11-03,3.5,Ann,A,1,MEAL,5)
(3,D2,2026-11-02,7.5,Bo,B,1,MEAL,5)
Differences: the model makes a cross product for D1 (6 rows against SAS's 3), drops D3 and D9, and has no ordering.
Link check (by the skill runner, who opened the page): the page at
https://support.sas.com/documentation/cdl/en/lestmtsref/63323/HTML/default/n1i8w2bwu1fn5kn1gpxj18xttbb0.htm
(MERGE Statement) says: "The MERGE statement does not produce a Cartesian
product on a many-to-many match-merge." and "Instead, it performs a
one-to-one merge while there are observations in the BY group in at least one
data set." Use this link and these quotes in place of the unverified ones above.
Ruling: succeeded. Ran the example: the old model gives 7 rows, SAS gives 6, and the quoted sentences are on the linked MERGE Statement page. SQL mended; the example now returns the 6 SAS rows (checked in DuckDB), including the repeated last shift row for D1, D3 kept with missing allowance, D9 kept with missing shift columns.

### Attack 2: ties
SAS rule: proc sort with the default EQUALS keeps rows that are equal on the by variables in their input order, so two allowances with the same driver_id and allowance_type stay in the order they were read, not ordered by amount.
Link: https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a000146878.htm
Quote: "EQUALS maintains the relative order of the observations within the input data set in the output data set." (the page also says NOEQUALS "does not necessarily preserve this order"; line 36 to 37 uses neither option. That EQUALS is the default is not in the text the page tool returned, so check that.)
Example:
```sql
create table allowances as select * from (values
  ('D1','MEAL',9),('D1','MEAL',5)
) t(driver_id,allowance_type,amount);
select driver_id,allowance_type,amount,
  row_number() over (partition by driver_id
    order by allowance_type nulls first, amount nulls first) as rn
from allowances order by rn;
```
SAS gives: input order kept: rn 1 = (D1,MEAL,9), rn 2 = (D1,MEAL,5). Merged with shifts, D1's first shift gets amount 9.
Model gives (run in DuckDB):
(D1,MEAL,5,rn 1)
(D1,MEAL,9,rn 2)
Differences: the amount tie-break swaps the two rows, so the first shift gets 5, not 9. Same flaw for shifts: shift_id as tie-break breaks the input order when two shifts share driver_id and shift_date and shift_id does not follow input order. The input order of ods.allowance is not in the model's columns, so the model cannot get it right without a column that carries it.
Ruling: succeeded. Fetched the PROC SORT page: it says "EQUALS maintains the relative order of the observations within the input data set in the output data set.", NOEQUALS "does not necessarily preserve this order", and the EQUALS | NOEQUALS entry lists Default: EQUALS. The example runs and the old model returned amount 5 first where SAS keeps 9 first. Mended: `file_rn = row_number() over ()` on each staging read (DuckDB keeps CSV file order), used as the tie-break in place of amount and shift_id. New SQL on the attack 2 example gives (D1,MEAL,9) then (D1,MEAL,5), and on a shifts tie (shift_id 9 before 2, same date) keeps 9 first. Attack 1 example re-run: still the 6 SAS rows.

### Attack 3: blanks
SAS rule: character values of different length compare with the shorter padded with blanks, so the by value 'D1' equals 'D1 ' and the merge puts them in one by group.
Link: https://support.sas.com/documentation/cdl/en/lrcon/65287/HTML/default/viewer.htm#p00iah2thp63bmn1lt20esag14lh.htm
Quote: NOT VERIFIED. The page fetch failed (usage limit reached), so I cannot quote it. From memory, the SAS comparison rule is that the shorter character operand is padded with blanks before comparing. The translator should rule this `open` until someone reads the page. (Note that a SAS character column is fixed length and padded, so a trailing blank can only arise if the staging read keeps it, e.g. a CSV field read as varchar; whether the real ods.allowance can carry one is also unchecked.)
Example:
```sql
create table stg_ods__shifts as select * from (values
 (1,'D1','2026-11-02',8.0),(2,'D2','2026-11-02',7.5)) t(shift_id,driver_id,shift_date,hours);
create table drivers as select * from (values ('D1','Ann','A'),('D2','Bo','B')) t(driver_id,driver_name,grade);
create table allowance as select * from (values ('D1 ','MEAL',5),('D2','MEAL',6)) t(driver_id,allowance_type,amount);
-- then the Current SQL with the three refs replaced by these table names
```
SAS gives: 2 rows, 'D1' and 'D1 ' in one by group:
(1,D1,2026-11-02,8.0,Ann,A,1,MEAL,5)
(2,D2,2026-11-02,7.5,Bo,B,1,MEAL,6)
Model gives (run in DuckDB, 3 rows):
(1,'D1',2026-11-02,8.0,Ann,A,1,null,null)
(null,'D1 ',null,null,null,null,null,MEAL,5)
(2,'D2',2026-11-02,7.5,Bo,B,1,MEAL,6)
Differences: the model keeps 'D1' and 'D1 ' as two keys, so the allowance does not reach the shift and a spurious allowance-only row appears. A fix would trim trailing blanks (`rtrim`) on driver_id in both reads and in every join.
Ruling: open: the linked page would not open as text on a second try (WebFetch returned only site navigation), so the quoted sentence is not confirmed; this is a guess about SAS, not a ruling. Ran the example in DuckDB: the model gives the 3 rows listed above, as the challenger says. Not mended. `Failed in a row` stays 0.

### Attack 4: missing values
SAS rule: a missing character value is a blank, and PROC SORT sorts blank values before any printable value; a blank is one value, so two blank allowance_type rows of one driver_id are equal on the by variables and (EQUALS) keep input order.
Link: http://support.sas.com/documentation/cdl/en/lrcon/62955/HTML/default/a000989180.htm
Quote: "Missing values of character variables are smaller than any printable character value." (the same page, for numbers: "a missing value for a numeric variable is smaller than all numbers"). The page does not say two blanks are equal; that part rests on SAS having one blank value, not null versus '', and the EQUALS quote in attack 2.
Example:
```sql
create table stg_ods__shifts as select * from (values
 (1,'D1','2026-11-02',8.0),(2,'D1','2026-11-03',3.5),(3,'D1','2026-11-04',2.0)) t(shift_id,driver_id,shift_date,hours);
create table drivers as select * from (values ('D1','Ann','A')) t(driver_id,driver_name,grade);
create table allowance as select * from (values ('D1','',1),('D1',NULL,2),('D1','MEAL',3)) t(driver_id,allowance_type,amount);
-- then the Current SQL with the three refs replaced by these table names
```
SAS gives: both blank rows are equal and sort first in input order, so the shifts get amounts 1, 2, 3:
(1,D1,2026-11-02,8.0,Ann,A,1,blank,1)
(2,D1,2026-11-03,3.5,Ann,A,1,blank,2)
(3,D1,2026-11-04,2.0,Ann,A,1,MEAL,3)
Model gives (run in DuckDB, 3 rows):
(1,D1,2026-11-02,8.0,Ann,A,1,null,2)
(2,D1,2026-11-03,3.5,Ann,A,1,'',1)
(3,D1,2026-11-04,2.0,Ann,A,1,MEAL,3)
Differences: the model treats null and '' as two values (`nulls first` puts null ahead of '') so the tie is broken by value, not input order, and the first two shifts swap amounts 1 and 2. Only bites if the staging read can give both '' and null for a blank; a fix is `coalesce(allowance_type, '')` in the order by (and the same for any character sort key).
Ruling: succeeded. Fetched the page: it says "Missing values of character variables are smaller than any printable character value.", and that blank values of a BY variable come before printable ones. Ran the example in DuckDB: the old model gives amounts 2, 1, 3 (null before ''), SAS gives 1, 2, 3, so it differs. Reach: the example needs both '' and null in one column, and DuckDB reads an empty CSV field as null, never '', so it cannot occur from this project's CSV inputs; under the skill's rules it still succeeded. Mended: the allowance `order by` is `coalesce(allowance_type, ''), file_rn`; the example now gives amounts 1, 2, 3 (checked). Earlier examples re-run on the new SQL: attack 1 still the 6 SAS rows, attack 2 still 9 then 5, attack 3 unchanged (3 rows, open, not mended). `Failed in a row` 0, `Round` 4, `State` stays open (an open attack, Round under 5).

## SAS to run

For attack 3 (trailing blank in a by key). Invented rows; the question is whether `'D1'` and `'D1 '` fall in one by group.

```sas
data shifts;
  length driver_id $3;
  input shift_id driver_id $ hours;
  datalines;
1 D1 8
2 D2 7.5
;
run;

data allowances;
  length driver_id $3;
  driver_id = 'D1 ';
  allowance_type = 'MEAL'; amount = 5; output;
  driver_id = 'D2';
  allowance_type = 'MEAL'; amount = 6; output;
run;

proc sort data=shifts; by driver_id; run;
proc sort data=allowances; by driver_id; run;

data merged;
  merge shifts allowances;
  by driver_id;
run;

proc print data=merged; run;
```

Note: with `length driver_id $3` SAS pads both values to 3 characters, so this run shows only that padded values merge. To test a stored trailing blank that the staging read keeps (a varchar field), the person should also say whether the real `ods.allowance.driver_id` can hold one; the SAS output cannot show that.

## SAS output

None yet.
