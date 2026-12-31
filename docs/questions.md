# Questions and SQL

Six questions on lineage, each with SQL that is known to work on the
`lineage.db` that [`sas-map`](usage.md#sas-map) writes. The tests read the
SQL out of this page and run it on the bus estate, so a change to the
database that breaks a query breaks the build.

## Running a query

A word that starts with a colon, such as `:column`, is a parameter. Save the
SQL to a file and give the parameter beside it:

```python
import sqlite3
from pathlib import Path

database = sqlite3.connect("file:lineage.db?mode=ro", uri=True)
sql = Path("where_from.sql").read_text()
for row in database.execute(sql, {"column": "MART.DIM_STOP.STOP_NAME"}):
    print(row)
```

| Parameter | How to fill it in |
|---|---|
| `:column` | `LIBRARY.TABLE.COLUMN`, in any case, such as `MART.DIM_STOP.STOP_NAME` |
| `:table` | `LIBRARY.TABLE`, in any case, such as `MART.DIM_STOP` |

## Giving the pairs to an agent

Give the agent this file and read-only access to `lineage.db`. Tell it to
use the SQL as written, to fill in only the parameters, and to repeat what
"Does not say" tells it beside the answer. No tool here calls an AI service:
nothing in `sas-parse`, `sas-map` or `sas-ui` sends your code or your lineage
anywhere. Which agent reads this file, and what it may send on, is your
choice.

## Where does a column come from?

```sql
with recursive
asked(id) as (
    select c.id from columns c join tables t on t.id = c.table_id
    where upper(t.libref || '.' || t.name || '.' || c.name)
          = upper(:column)
),
trail(id) as (
    select id from asked
    union
    select l.source_column_id
    from trail join lineage_chain l on l.mart_column_id = trail.id
),
named as (
    select c.id, c.table_id, c.generated_in, t.is_intermediate,
           t.libref || '.' || t.name || '.' || c.name as name
    from columns c join tables t on t.id = c.table_id
),
-- The tables on the way, and the table asked about even where the
-- database lists no such column in it.
on_the_way(id) as (
    select table_id from named where id in trail
    union
    select id from tables
    where upper(substr(:column, 1, length(libref || '.' || name) + 1))
          = upper(libref || '.' || name || '.')
)
select 'hop' as kind, m.name as column_name, s.name as comes_from,
       j.name as job, l.step_name, l.transformation_logic as detail
from trail
join lineage_chain l on l.mart_column_id = trail.id
join named m on m.id = l.mart_column_id
join named s on s.id = l.source_column_id
join jobs j on j.id = l.job_id
union all
select 'gap',
       coalesce(c.name, t.libref || '.' || t.name || ' (column not known)'),
       coalesce(
           'goes on to ' || (
               select group_concat(s.libref || '.' || s.name, ', ')
               from json_each(g.source_table_ids) e
               join tables s on s.id = e.value
           ),
           'unknown'
       ),
       j.name, g.step_name, g.reason || ': ' || g.context
from gaps g
join tables t on t.id = g.table_id
join jobs j on j.id = g.job_id
left join named c on c.id = g.column_id
where g.column_id in trail
   or (g.column_id is null and g.table_id in on_the_way)
union all
select 'made here', n.name, null, j.name, null, 'made by the job itself'
from named n, json_each(n.generated_in) e
join jobs j on j.id = e.value
where n.id in trail
union all
select 'end', n.name, null, null, null, 'no hop leads into it'
from named n
where n.id in trail and n.is_intermediate = 0 and n.generated_in = '[]'
  and not exists (
      select 1 from lineage_chain l where l.mart_column_id = n.id
  )
union all
select 'not in the database', :column, null, null, null, null
where not exists (select 1 from asked);
```

**What the answer means.** A `hop` row says that `job` fills `column_name`
from `comes_from`, with `detail` as the code of the step. Follow `comes_from`
to the rows where it is `column_name`. A column of a `WORK` table is a stage
inside one job: several hops of one column can stand between it and the
permanent column the job reads. An `end` row is a column the trail stops at,
such as a column of a source table. A `made here` row is a value the job
makes itself, such as a literal or a key. A `not in the database` row says
that no column of that name is listed; a `gap` row beside it says why.

A `gap` row is a [Gap](usage.md#gaps): a hop is missing at `column_name`,
so the hop rows above may not be the whole answer. `comes_from` says which
table the trail goes on to, or `unknown` where no input knows it: then the
way back from that column is not known. A `no_statement` Gap is different:
the hop is there, and only its code is missing.

**Does not say.** Which rows a value comes from: a column read only in a
`where`, a join or a sort is not a source. A trail that stops inside a `WORK`
table has no `end` row. Look for [Flags](usage.md#flags) on the tables too:
a hop the code hides from the tool may be flagged and not listed as a Gap.

## What depends on a column?

```sql
with recursive
asked(id, table_id) as (
    select c.id, c.table_id
    from columns c join tables t on t.id = c.table_id
    where upper(t.libref || '.' || t.name || '.' || c.name)
          = upper(:column)
),
reach(id) as (
    select id from asked
    union
    select l.mart_column_id
    from reach join lineage_chain l on l.source_column_id = reach.id
),
named as (
    select c.id, c.table_id, t.libref || '.' || t.name || '.' || c.name
           as name
    from columns c join tables t on t.id = c.table_id
),
reached(table_id) as (
    select table_id from named where id in reach
),
-- Columns behind a Gap that goes on to a table on the way.
behind(id) as (
    select g.column_id from gaps g, json_each(g.source_table_ids) e
    where g.column_id is not null and e.value in reached
    union
    select l.mart_column_id
    from behind join lineage_chain l on l.source_column_id = behind.id
),
-- Tables with a column nobody knows, and what is filled from them.
behind_table(id) as (
    select g.table_id from gaps g, json_each(g.source_table_ids) e
    where g.column_id is null and e.value in reached
    union
    select l.target_table_id
    from behind_table join table_lineage l
      on l.source_table_id = behind_table.id
)
select 'depends' as kind, n.name,
       (select group_concat(name, ', ') from (
            select distinct j.name
            from lineage_chain l join jobs j on j.id = l.job_id
            where l.mart_column_id = n.id and l.source_column_id in reach
            order by j.name
        )) as job
from named n
where n.id in reach and n.id not in (select id from asked)
  and n.table_id not in (select id from tables where is_intermediate = 1)
union all
select 'may depend', name, null from named
where id in behind and id not in reach
  and table_id not in (select id from tables where is_intermediate = 1)
union all
select 'may depend', t.libref || '.' || t.name, null
from tables t
where t.id in behind_table and t.is_intermediate = 0
union all
select distinct 'unknown', t.libref || '.' || t.name, j.name
from gaps g
join tables t on t.id = g.table_id
join jobs j on j.id = g.job_id
where g.source_table_ids = '[]' and exists (select 1 from asked)
union all
select 'reads the table', null, j.name
from jobs j
where j.id in (
        select job_id from table_lineage
        where source_table_id in (select table_id from asked)
    )
  and j.id not in (
        select job_id from lineage_chain
        where source_column_id in (select id from asked)
    )
union all
select 'not in the database', :column, null
where not exists (select 1 from asked);
```

**What the answer means.** A `depends` row is a permanent column that a hop
fills from the column asked about, directly or through other columns, and
the jobs that do so. A `may depend` row lies behind a [Gap](usage.md#gaps):
a column, or a table with no known column. An `unknown` row is a table with
a Gap that knows no table at all, so it may or may not read the column. A
`reads the table` row is a job that reads the table with no known use of the
column: it may filter or join on it, so check it. The query gives the name
of a `reads the table` job in `job`; its `name` is empty.

**Does not say.** Who reads a table outside the jobs given to `sas-parse`,
such as a report. Those are not here, so check them by hand.

## Which job writes a table?

```sql
with asked(id) as (
    select id from tables
    where upper(libref || '.' || name) = upper(:table)
),
writes(job_id, seen_in) as (
    select l.job_id, 'column lineage'
    from lineage_chain l join columns c on c.id = l.mart_column_id
    where c.table_id in asked
    union
    select job_id, 'table lineage' from table_lineage
    where target_table_id in asked
    union
    select j.id, 'job outputs' from jobs j, json_each(j.outputs) e
    where e.value in asked
    union
    select job_id, 'a Gap' from gaps where table_id in asked
)
select j.name as job, j.owner, j.frequency,
       group_concat(w.seen_in, ', ') as seen_in
from writes w join jobs j on j.id = w.job_id
group by j.id
union all
select null, null, null, 'no job writes it'
where exists (select 1 from asked) and not exists (select 1 from writes)
order by job;
```

**What the answer means.** One row for each job that writes the table.
`seen_in` says what shows it. A row with no `job` says that no job in the
database writes the table: it is a source, or its job was not given to
`sas-parse`. No row at all says that the database has no such table.

**Does not say.** When the job last ran, or whether it adds rows, changes
them or replaces the table.

## Which columns have no known type?

```sql
select t.libref || '.' || t.name as table_name, c.name as column_name
from columns c join tables t on t.id = c.table_id
where c.data_type = 'UNKNOWN' and t.is_intermediate = 0
order by table_name, column_name;
```

**What the answer means.** No input says whether SAS stores the column as a
number or as text. A log with `proc contents` output, or metadata, closes
it. See [Constraints](reference.md#constraints).

**Does not say.** Whether a type that is known is right. A table with no
listed column is not here at all. A column can have a type and no `kind`
(whether a number is a date, say): query `kind is null` for that.

## Which tables have no owner?

```sql
with writes(table_id, job_id) as (
    select c.table_id, l.job_id
    from lineage_chain l join columns c on c.id = l.mart_column_id
    union
    select target_table_id, job_id from table_lineage
    union
    select e.value, j.id from jobs j, json_each(j.outputs) e
    union
    select table_id, job_id from gaps
)
select t.libref || '.' || t.name as table_name,
       (select group_concat(name, ', ') from (
            select j.name from writes w join jobs j on j.id = w.job_id
            where w.table_id = t.id order by j.name
        )) as written_by
from tables t
where t.is_intermediate = 0
  and not exists (
      select 1 from writes w join jobs j on j.id = w.job_id
      where w.table_id = t.id and j.owner is not null
  )
order by table_name;
```

**What the answer means.** A table has the owner of the job that writes it,
given to `sas-map` by `--owners`. These permanent tables get none that way.
Where `written_by` is empty, no job writes the table, so `--owners` cannot
give it one.

**Does not say.** Who looks after a source table. Where several jobs write
one table and only some have an owner, it is not listed here, though its
contract takes the owner of one job only.

## Which Flags touch a table?

```sql
with asked(id) as (
    select id from tables
    where upper(libref || '.' || name) = upper(:table)
),
writes(job_id) as (
    select l.job_id
    from lineage_chain l join columns c on c.id = l.mart_column_id
    where c.table_id in asked
    union
    select job_id from table_lineage where target_table_id in asked
    union
    select j.id from jobs j, json_each(j.outputs) e where e.value in asked
    union
    select job_id from gaps where table_id in asked
),
refs(ref, about) as (
    select 'table:' || id, libref || '.' || name from tables
    where id in asked
    union
    select 'column:' || c.id, t.libref || '.' || t.name || '.' || c.name
    from columns c join tables t on t.id = c.table_id
    where c.table_id in asked
    union
    select 'job:' || j.id, 'job ' || j.name from jobs j
    where j.id in writes
    union
    select 'flow:' || j.flow_id, 'the flow of job ' || min(j.name)
    from jobs j
    where j.id in writes and j.flow_id is not null
    group by j.flow_id
    union
    select distinct 'edge:' || l.hop_id, 'a hop into ' || c.name
    from lineage_chain l join columns c on c.id = l.mart_column_id
    where c.table_id in asked
)
select f.reason, r.about, f.context, f.snippet
from flags f join refs r on r.ref = f.ref_id
union all
-- A Flag on one step of a job is `step:<job id>#<n>` or `...@<id>`.
select f.reason, 'job ' || j.name, f.context, f.snippet
from flags f
join jobs j
  on substr(f.ref_id, 1, length(j.id) + 6)
     in ('step:' || j.id || '#', 'step:' || j.id || '@')
where j.id in writes
order by reason, about;
```

**What the answer means.** Each [Flag](usage.md#flags) on the table, on a
column of it, on a hop into it, or on a job that writes it or its flow. A
Flag says something is worth a look, not that the lineage is wrong. A Flag
on a job or a step is about the job, so it may be about another table the
same job writes: read `context`.

**Does not say.** Flags further up the trail: ask again for each table on
the way. Flags on the `WORK` tables inside a job are not listed.
