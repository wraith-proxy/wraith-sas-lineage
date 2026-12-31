# 👻 Usage

--8<-- "README.md:slice"

---

## `sas-parse`

Turns job inputs into `provenance.json`. Give `--code-dir`, `--metadata-run`,
or both.

It reads DI jobs as before. It now also traces column lineage through
hand-written code: User programs, and the User-written steps of DI jobs. It
reads that code with the same step reader as [`sas-dbt`](#sas-dbt), so the
lineage and the dbt come from the same reading. `provenance.json` now
needs `fed_by` on a hop, so `sas-map`, `sas-trace` and `sas-openlineage`
refuse a file written by 1.4.1: run `sas-parse` again.

Lineage asks which columns an expression reads, not what it computes. So a
PROC SQL statement or DATA step with a function that has no SQL form, a
function the tool has never heard of, or a format of your own in `put` still
gives a hop from each column it reads, with what the SAS writes: the
expression for PROC SQL, the statement for a DATA step. In `sas-dbt` the
same step stays a Stub. A column whose sources the code does not settle, such
as an array element picked by a variable, gets a hop from each column it may
read, and a flag.

A step often copies every column of a table whose columns nothing lists. Each
column the step itself names (in a `by`, a test or an expression) is then in
the table it writes, and has a hop, unless the step drops it, renames it away
or assigns it. With two or more inputs, a column whose input is not certain is
flagged, and no input is guessed for it.

Steps are read in the order they run, so a copy also has the columns of a
table made by a step that cannot be translated, such as one that reads a
file. Where that step does not say them all, the copy keeps a Gap for the
whole table, whatever else is listed.

Hand-written code whose columns cannot be told with certainty gets its
tables and its plain column copies, and a flag (`hand_written_code`, or
`macro_unresolved` when a macro variable is the reason).

A macro variable in a step, also one that names a table, is filled first, as
the program sets it, so it hides no column. Where the value is not known, the Gap says so. A
DATA step or PROC SQL that cannot be translated keeps a Gap for its whole
table unless every one of its columns is listed, so a short list of columns
never looks like the whole table. A `keep` list whose columns are all listed
shows that, and a `modify` adds no column.

A PROC COPY, or a `copy` in PROC DATASETS, that does not name its tables may
write any table of its `out=` library that `exclude` does not name. So a job
that reads a table there that no step is seen to write has a Gap, and the
table is not taken to be a source. There is no such Gap where the tables are
known: a copy of WORK after code that could all be read, or `memtype=view`.

A hash object may write a table under a name made at run time, such as
`output(dataset: cats('mart.g', region))`. A name made of constants only is
worked out. Otherwise, a table that the job reads later, that no step of it
is seen to write and whose name starts as the constant start of the text
does (any name, where there is none), has a `step_not_read` Gap.

| Option | Default | Description |
|---|---|---|
| `--code-dir` | | Folder of deployed `.sas` files, searched recursively |
| `--log-dir` | | Folder of logs. Sub-folders must mirror `--code-dir` |
| `--metadata-run` | | A promoted metadata run folder (see below) |
| `--flow-inventory` | | `.xlsx` or `.csv`: `FlowName`, `JobName`, optional `TableName`, `Usage`. Fills each job's flows. Jobs with no code get their tables from it |
| `--columns` | | Export of `dictionary.columns`: `.csv`, tab separated (`.tsv`, `.txt`) or `.xlsx` (first sheet), as UTF-8, UTF-16 or Windows-1252 text. Names the columns of source tables that no job writes, and for later reads those of a table written by a step whose columns are not known, or of an SCD2 loader target, of which a job stages only some; a hop that rests on it has `columns_export` evidence. Also gives each listed column's type, length, format and label. See [Columns export](#columns-export) |
| `--excel` | | Hand-written mapping `.xlsx` with `source`, `target`, `job` headers, or a folder of them. Repeatable. Compared with the parser, never merged into it |
| `--macro-dir` | | Folder of shared macros, searched in the order given. Repeatable |
| `--estate` | `sas-estate` | Name of the estate; becomes the OpenLineage namespace `sas://{estate}` |
| `--output` | `provenance.json` | Output path |
| `--report` | `parse_report.json` | Counts, flags and Gaps by reason, row counts, reconciliation, DATA steps followed and why the others were not; `unread_unsettled_writes`: writes under a table name that did not settle and that nothing reads |

If the tool itself fails while it reads one program, the run goes on. Each
table a plain scan of that program finds written has a `step_not_read` Gap,
and `parse_report.json` names the program and the error under
`failed_programs` (the error's type, file and line). The files are written,
the last lines of output name each failed program, and the exit code is 1.

`data;`, `set;` and `_last_`, and PROC FREQ, MEANS, SUMMARY, UNIVARIATE,
TABULATE and CORR with no `data=`, are read as the table SAS would pick (`DATA1`,
`DATA2` and so on for `data;`) where the code shows which one: the step before is a
DATA step with one output, PROC SQL with a `create table`, or PROC SORT
(PROC PRINT, and PROC SQL that makes no table, change nothing in between). Otherwise, and after a macro call,
`ods output` or `run cancel`, it is not guessed, and the table has a Gap.

### Logs

Logs are optional but matter. Run jobs with the options in
[Log options to ask for](#log-options-to-ask-for) so macro variables resolve
from what actually ran. Without a log, only `%LET` and `%SYSLPUT` in the code
are used.

A hop that only the log shows, such as one made by a macro the code does not
define, gets its Statement from the log: the step as the `MPRINT` lines show
it ran, marked `location.kind: log`. Turn on `linesize=max`. An `MPRINT` line
is taken as wrapped when it does not end in `;` (outside strings and
comments) and the next non-blank line is not `MPRINT`, `MLOGIC` or
`SYMBOLGEN`. This assumes that `MPRINT` puts nothing after a `;` that is not
on the same line. A step with a wrapped line is not read for columns: it gets no Statement, its
column hops are claimed only where the code states them, its tables are still
linked and a `log_only_provenance` flag names the line.

A log also says how many columns each table got, in `NOTE: The data set
MART.X has 1190 observations and 3 variables.` and PROC SQL's `Table MART.X
created, with 1190 rows and 3 columns.` Where that number is not the number
listed for that write, the table has a Gap that states both. No column name
is guessed. Where the two agree, and the only doubt was that columns may be
missing, that Gap is dropped. It is dropped only if the log fits the code:
it shows as many DATA and PROC steps as the code has, and no step that ran
differs from the code. Counts and writes of a table are paired in order; if
there are more of one than of the other, nothing is dropped.

`sas-parse` blanks passwords in what it writes. See the
[security statement](security.md).

A job's log is `JOB.log`, or else the newest `JOB_YYYY.MM.DD_HH.MM.SS.log`.

A job of a metadata run with no `.sas` file may still have its log, anywhere
under `--log-dir`. A hop the metadata states, and no stored code shows, takes
its Statement from the source that log shows: its echoed lines and its MPRINT
lines. The log adds no hop or column of its own there. What the log does not
show (NOSOURCE, macro code without MPRINT) keeps its Gap.

A step gives a Statement only when the log shows it whole. Where a line number
is missing, repeated or out of order inside it, or a line stands there that is
not a known kind of log line (a line too long for the log, or a page head with
your own TITLE), its hops keep their Gap. A step the log says stopped, or
that ran with `OBS=0`, keeps its Statement but is not marked `log_confirmed`.
Where two folders hold a log of the job, neither is read, and a flag names
both.

### Metadata run folder

The folder is named after its run id and holds:

| File | Content |
|---|---|
| `existing_output.csv` | flow × job × table × direction, with triggers |
| `requested_jobs.csv` | the jobs the extract asked for |
| `<run_id>_reqNNN.xml` | GetMetadataObjects responses |

A folder ending `.partial` is refused. So are files whose run ids disagree. A
working example is in `tests/fixtures/bus/metadata_run/`.

### Columns export

Hand-written code often never lists the columns of a table it reads. Without
them `sas-parse` can only give a [Gap](#gaps). SAS already knows them:
[`dictionary.columns`](https://go.documentation.sas.com/doc/en/pgmsascdc/9.4_3.5/sqlproc/n02s19q65mw08gn140bwfdh7spx7.htm)
holds the columns of all the tables known to the current SAS session. One
export gives the tool all of them. `--columns` is optional, but recommended: a
run with it is much better than one without.

**Assign the libraries first.** Only libraries assigned in the session are
listed, so pre-assign every library the jobs use yourself. No program to assign
them all from metadata is given: the one written for it has not been run on a
SAS server
([ADR 0011](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/docs/adr/0011-why-the-assigning-program-is-not-run-yet.md)).
Then run, in that session:

```sas
proc sql;
  create table work.columns as
  select libname, memname, memtype, name, type, length, varnum, format, label
  from dictionary.columns
  where libname ne 'WORK';
quit;
proc export data=work.columns outfile="inputs/metadata/columns.csv"
  dbms=csv replace;
run;
```

The `outfile=` path is one the SAS session can write. Where SAS runs elsewhere,
give a path there and copy the file to `inputs/metadata/columns.csv`. `WORK`
is left out: `sas-parse` works those tables out from the code.

Watch for these:

- A library assigned with the `meta` engine may show only the tables registered
  in metadata. Where possible, assign it with its own engine and path.
- Two libraries given one libref overwrite each other: only the one assigned
  last is listed.
- A library that cannot connect is missing from the export. Check the SAS log.
- The query can be slow over database libraries. Run it at a quiet time, or
  library by library, joining the rows into one file under one header.
- Run it within about a month of the jobs and logs. The export shows the tables
  as they are on the day you make it, and `sas-parse` does not check its age.

**What it adds over `--metadata-run`.** A metadata run already gives the tables
and columns registered in metadata: the mappings of DI jobs, and what each
column is. It does not tell `sas-parse` which columns a hand-written step
reads from a table. The export does, and it lists what the assigned library
holds, so it adds most where a table was never registered or its registration
is stale. To get those, assign the library with its own engine and path rather
than `meta`, where possible.

---

## `sas-dbt`

Turns a folder of SAS into a dbt project. It runs on DuckDB for a quick
check and on BigQuery for real.

It needs no log, no metadata and no network. It calls no AI service. It
never writes `provenance.json`.

What it cannot translate with certainty becomes a **Stub**: a model that
fails with a clear message and holds the original SAS. Nothing is dropped
quietly. Every statement is in a step, in a Stub, or listed in `report.md` as
not translated.

### Install

```bash
uv tool install wraith-sas-lineage
uv tool install dbt-core --with dbt-duckdb
```

From a checkout, `uv run poe setup` installs both, and you put `uv run` in
front of `sas-dbt` and `dbt`. To build on BigQuery you also need
`dbt-bigquery`. That path is [not proven](#what-is-not-proven).

### A worked example

This is an invented bus company program. Run every command below in a new,
empty folder, after the install. They are exactly the commands that were run
to write this page.

The first program counts late trips per route. The second one calls
`call execute`, which `sas-dbt` does not translate, so it becomes a Stub.

```bash
mkdir bus_example && cd bus_example
mkdir code

cat > code/late_trips.sas <<'EOF'
/* Late trips per route */
libname ods "/data/ods";
libname mart "/data/mart";

proc sql;
  create table mart.late_by_route as
  select route,
         count(*) as late_trips,
         avg(delay_min) as avg_delay,
         max(trip_date) as last_late_date format=yymmdd10.
  from ods.trip
  where delay_min > 5
  group by route;
quit;
EOF

cat > code/trip_audit.sas <<'EOF'
/* Tell the scheduler how many trips were read */
data mart.trip_audit;
  set ods.trip;
  call execute('%put trip read;');
run;
EOF
```

Convert the folder:

```bash
sas-dbt --code-dir code --output bus_dbt
```

```text
2 programs, 9 statements: 3 in 1 steps, 4 in 1 Stubs, 2 not translated; 0 flags; 1 models in the project, 0 steps skipped; this run wrote 20 files, kept 0, removed 0 (to bus_dbt); see report.md
```

Read `bus_dbt/report.md`. It lists one model, one Stub and one source to
load, `ods.trip`. The two `libname` statements are listed as not translated:
the project reads tables, not libraries.

Now check the model against SAS. Real SAS writes the two files below. Here
they are worked out by hand from the SAS rules. A missing delay is not
greater than 5, so trip 5 is not late.

```bash
mkdir -p bus_dbt/sas_check/input bus_dbt/sas_check/expected

cat > bus_dbt/sas_check/input/ods.trip.csv <<'EOF'
trip_id,route,trip_date,delay_min
1,R10,2026-11-02,3
2,R10,2026-11-02,12
3,R10,2026-11-03,8
4,R22,2026-11-02,6
5,R22,2026-11-04,
6,R22,2026-11-04,20
7,R30,2026-11-03,0
EOF

cat > bus_dbt/sas_check/expected/late_by_route.csv <<'EOF'
route,late_trips,avg_delay,last_late_date
R10,2,10,2026-11-03
R22,2,13,2026-11-04
EOF
```

Build and test:

```bash
cd bus_dbt
dbt build
```

```text
1 of 4 OK created sql view model main.stg_ods__trips
2 of 4 ERROR creating sql table model main.trip_audit
3 of 4 OK created sql table model main.late_by_route
4 of 4 PASS matches_sas_late_by_route
...
Invalid Input Error: Stub: a call statement that is not call missing(names) (trip_audit.sas, lines 2 to 5; writes mart.trip_audit)
Done. PASS=3 WARN=0 ERROR=1 SKIP=0 NO-OP=0 REUSED=0 TOTAL=4
```

The model built and `matches_sas_late_by_route` passed. The Stub failed on
purpose, so `dbt build` ends with an error status. Anything that reads a Stub
is skipped, and the rest builds. To build
everything else without the error:

```bash
dbt build --exclude tag:stub
```

```text
Done. PASS=3 WARN=0 ERROR=0 SKIP=0 NO-OP=0 REUSED=0 TOTAL=3
```

The Stub is in `models/stubs/trip_audit.sql`. Its header gives the reason,
the lines, what it reads and writes, what needs it, and the SAS. See
[Settling a Stub](#settling-a-stub).

### Options

| Option | Description |
|---|---|
| `--code-dir` | Required. Folder of SAS programs, searched recursively. One folder makes one project |
| `--output` | Required. Folder for the dbt project. Its name becomes the project name |
| `--macro-dir` | Folder of shared macros. Repeatable. Searched in the order given, first match wins |
| `--log-dir` | Folder of SAS logs, laid out like the code. See [logs](#log-options-to-ask-for) |
| `--metadata-run` | A promoted metadata run folder, for DI jobs. See [DI jobs](#di-jobs) |
| `--time-limit` | Seconds one program may take to read. Default 60. A program that passes it becomes a Stub for each table it writes |

Every option is in the [reference](reference.md#sas-dbt).

### Checking against SAS

The check is one test, `matches_sas`. You give it what real SAS read and
wrote. It runs on DuckDB only and is switched off on BigQuery.

Put the files in `sas_check/` in the dbt project. Git ignores that folder,
because it may hold real data.

| Folder | Holds | File name |
|---|---|---|
| `sas_check/input` | Each source table SAS read | `<library>.<table>.csv`, in lower case, as listed under "Sources to load" in `report.md` |
| `sas_check/expected` | Each final table SAS wrote | `<table>.csv`. If two targets share a table name, `<model name>.csv` instead; `report.md` gives the model name |
| `sas_check/before` | A table as it stood before the SAS run, for models that add to or update a table the program does not make | Named like the expected file |

All files are CSV with a header row. A target with no expected file is not
checked, and the build log says so. Only final tables are compared.

**Exporting from SAS.** Run the program on SAS as it normally runs, then
export. For each source table and each final table:

```sas
data work.out;
  set ods.trip;
  format trip_date yymmdd10.;
run;

proc export data=work.out
  outfile="sas_check/input/ods.trip.csv"
  dbms=csv replace;
run;
```

Three rules for the export:

- Write a date as `2026-11-02` (`yymmdd10.`) and a datetime as
  `2026-11-02T10:30:00` (`e8601dt.`). DuckDB reads those. A date written as
  `02NOV2026` cannot be read, and the check stops and names the value.
- Write numbers with all their digits. A format that rounds, such as the
  default `best12.`, gives the check less to compare, and for a source table
  it changes the input.
- A missing number and a blank text are both written as nothing. That is
  right. Both are read as missing.

**Exporting formats.** A program that uses a format it never defines reads it
from the seed `seeds/sas_formats.csv`. `sas-dbt` writes that file with
headers only, in the layout `proc format cntlout=` exports. Export your
catalogue and replace the file:

```sas
proc format library=<your format library> cntlout=work.sas_formats;
run;

proc export data=work.sas_formats
  outfile="seeds/sas_formats.csv"
  dbms=csv replace;
run;
```

A generated test fails and names any format the project uses that the seed
lacks. A format built from a table (`cntlin=`) reads that table instead.

**Tables that build up.** A model that appends to, updates, or keeps history
in a table the program never makes starts from `sas_check/before/<target>.csv`.
Load those once, before the build:

```bash
dbt run-operation load_before
```

Such a model is `full_refresh=false`. `dbt run --full-refresh` leaves it as it
is, because the old rows cannot be rebuilt from the source.

**What the check accepts.**

| Value | Rule |
|---|---|
| Text | Trailing blanks are ignored. A blank is missing |
| Whole numbers | Must be equal. `3.0` equals `3`; `3.4` does not |
| Other numbers | Compared as doubles. They may differ by a relative 1e-9 (absolute 1e-9 below 1), but never by more than half of the last digit SAS wrote. A relative 1e-13, the noise of a double, is always allowed |
| Dates | A date keeps its time. A date column does not match `2026-11-02 10:30:00` |
| Missing | A missing value on one side only fails |
| Rows | Paired by sorted position. A missing, extra or different row fails. A column only one side has fails and is named |

A failed test returns one row for each row that differs. The comparison
rules are in the header of `macros/matches_sas.sql` in the project.

### What the output does with missing values

SAS and SQL differ here, and the models follow SAS.

- A missing text is always NULL in the output. A blank text is missing, and
  staging trims trailing blanks and writes a blank as NULL.
- A missing number is lower than every number and equal to another missing
  number. `x < 5` keeps the rows where `x` is missing, with a comment
  saying so.
- Join keys match a missing key to a missing key, as SAS does. In a join
  that is `(a = b or (a is null and b is null))`. BigQuery runs that form as
  a hash join. Where two columns are known to be of one table, and anywhere
  outside a join condition, it is `a is not distinct from b`.
- Missing values sort first.

### Values kept from row to row

`first.`, `last.`, `lag`, `dif`, a sum statement (`total + x`) and a
`retain`ed value set on the first row of a by group become window functions
over the order a sort left the rows in. These `retain` forms are translated
too, where the step writes only the last row of the by group:

| SAS | Result |
|---|---|
| `total = total + x`, reset to a number on `first.` | the sum, missing if any `x` is missing |
| `if x > top then top = x`, `top = x` on `first.` | the highest `x`, missing only if all are |
| `if x < low then low = x`, `low = x` on `first.` | the lowest `x`, missing if any is |
| `top = max(top, x)` or `min`, `top` = `x`, missing or a number on `first.` | the highest or lowest of those, missing ones passed over |

With `set ... end=`, a total, `max` or `min` over every row read that is
written on the last row is translated too, whether `set` names one table or
several. A subsetting `if` or `delete` ahead of a value kept by group is
translated only where it reads by variables alone, so that it drops whole
groups. Rows that tie on the sort do not
matter here unless the step also writes another column of the last row: then
a dbt test fails on a tie. The same holds for a sum statement where every row
written is the last of a by group. `indsname=` gives each row the name of its table,
such as `WORK.TRIPS`. Other uses of these are Stubs, among them a kept total
written on every row.

### Library-less table names

A table name with no library is in WORK, as in SAS. `trips` and `work.trips`
are one table, whatever the case. A program that sets `options user=` or
`libname user` changes that, and `sas-dbt` flags every step of it
(`user-library`).

`sas-parse` reads the setting: from that statement on, `data trips;` is
`lib.trips` (`user.trips` for `libname user`), and the lineage names it so,
in its statements too. Where a later name cannot be read (a macro variable
or macro call, `%include`, `proc datasets`, `ods output`), or the library
itself is a macro variable, the job is flagged.

### Temporary libraries

WORK and SPDSWORK are temporary, and so is any library assigned on the SPDE
or SASSPDS engine with `temp=yes`. A table in one belongs to its job and is
left out of the exports, contracts and the viewer. `sas-dbt` does not read
`temp=yes`.

### Macros and variables

`sas-dbt` works out `%let`, macro parameters, `&var`, `%if` and `%do` on
known values, nested calls, `%include` with a known path, `%index`, and
`%sysfunc` with `today date datetime time intnx mdy putn inputn indexw findw`
(`indexw` and `findw` with two arguments; in these three a line break counts
as a blank, and a text that holds a comment or a tab is not searched).
Anything else is left as it is and
the statements it touches become Stubs, with the reason.

A number or word that a top-level `%let` sets and the SQL uses only as a value
becomes a dbt variable, with its default in `dbt_project.yml`:

```bash
dbt build --vars '{cutoff: 8}'
```

The run clock (`today()`, `datetime()`) becomes `run_date` or
`run_datetime`, both defaulting to now:

```bash
dbt build --vars '{run_date: 2026-11-02}'
```

A value read from data (`select ... into :name`) becomes a query where it is
used. Other ways of filling a variable from data make a Stub.

**Shared macros.** `--macro-dir` names the folders your programs' shared
macros live in. A macro the program does not define is searched there: the
first folder, in the order given, that holds `<name>.sas` wins over any other
file that defines it. Without such a file, the first folder that defines it
is used. Where its files define it differently, `sas-parse` draws no hop from
it and leaves a Gap. A `%include` with a quoted path is read from the program's
folder, the code folder or a macro folder, and from nowhere else.

A macro from a macro folder becomes a dbt macro, `macros/sas_macro_<name>.sql`,
only when its body (with its own `%let`, `%local` and `%global` removed) has
no `;`, `%if` or `%do` and reads as one SQL expression. Any other macro is
worked out in place.

`sas-parse` takes the same `--macro-dir`. Where it cannot follow the path of
an `%include`, it reads the macro-folder file of the same name and flags it
(`include_by_name`). Where several files fit alike it reads none, and a
`step_not_read` Gap names them, on the tables those files write and on each
table written from that line on. A file found nowhere, or outside the
folders, leaves the same Gap.

### Log options to ask for

A log is optional. With one, `--log-dir` checks the macro work against what
ran. It adds flags and evidence in Stubs, and it never changes a model.

Ask for these options when the program runs:

```sas
options source source2 notes mprint mlogic symbolgen linesize=max;
```

What the reader uses:

| Option | Why |
|---|---|
| `mprint` | The statements that ran. A statement the log ran that the worked-out code does not make is flagged, and so is a macro statement that never ran |
| `symbolgen` | Each macro variable's value. A variable the log resolved to another value is flagged |
| `mlogic` | `%LET` values and nested macro names, such as `MPRINT(OUTER.INNER)` |
| `source`, `source2` | Numbered source lines, including included code. They keep the log whole. The reader skips them |
| `notes` | `NOTE:` lines. The reader accepts them |
| `linesize=max` | One log line per MPRINT line. A wrapped continuation line is read as unreadable and flagged `log-unreadable` |

A log is `JOB.log`, or the newest `JOB_YYYY.MM.DD_HH.MM.SS.log`. Put it under
the same relative path as the program. The program `code/mart/late.sas` has
the log `logs/mart/late.log`.

A value that came from data on the day of the log appears in a Stub as
evidence. It is never written into a model, because it would be wrong on the
next run.

A SAS log can hold passwords. See the [security statement](security.md).

### DI jobs

A DI job with at least one User-written step is converted from its real
sources to its targets. The scaffolding DI adds is left out: performance
statistics, return codes, record counts, library statements and deletes of
working tables. `report.md` lists what was left out, by kind.

A DI job with no User-written step is skipped and listed under "DI jobs
skipped": its lineage is already in the metadata. So is a job whose
User Written markers are unbalanced.

`--metadata-run` takes a promoted metadata run folder (the same folder
`sas-parse` takes). Its output tables say which tables each job has as
targets. `report.md` lists each job whose code disagrees. No model is
dropped because of it.

Where the translator reads a generated step differently from `sas-parse`,
the step gets a `lineage-differs` flag.

### Several programs, one project

A table that a program of the folder writes is made by a model. Any other
table is a source. File order is never used.

Two programs that write one table are added together (`union all`) when
every one only appends and none has a key. Otherwise the table is one Stub
that names every writer. Tables that read each other in a loop are each a
Stub that names the loop.

### Running again

`sas-dbt` keeps `sas_dbt_record.json`, the hash of each file it wrote.
Commit it with the project.

A file you edited, a Stub you settled, a filled seed and a file that was
there before the first run are never overwritten. `report.md` lists them. If
the SAS behind an edited model changes, the report says so on every run until
you delete your copy and run `sas-dbt` again.

`report.md` is rewritten on every run. If a `report.md` of your own is there,
the report goes to `sas_dbt_report.md`.

### Settling a Stub

The folder `.agents/skills/settle-stub/` in this repository turns one Stub
into SQL with an agent, and a second agent tries to break it with runnable
DuckDB examples. See the README for how to install it.

Start it with "settle the Stub `trip_audit`". The result is one of two
things:

- An **unproven** model, `models/marts/<name>.sql`. A normal `dbt build`
  refuses it and skips what reads it. `dbt build --vars 'allow_unproven: true'`
  builds it.
- A Stub that stays a Stub, with what was learnt in `case_files/<name>.md`.

Agents share the same beliefs about SAS, so they cannot prove anything about
it. A model is **proven** only when its final table matches real SAS output
that you put in `sas_check/expected/<name>.csv`. The skill never writes
there and never runs SAS. Where only SAS can settle a point, the skill writes
a short SAS program into the case file and asks you for its printed output.

### What is not proven

Read this before you trust a result.

- **No SAS was ever run.** Every statement about what SAS does comes from
  SAS documentation and known rules. Nothing was checked against SAS output
  from a real run. That includes the SAS in this page.
- **No BigQuery was ever run.** The SQL is written for both warehouses and
  printed for each, but only DuckDB ran it. BigQuery syntax comes from its
  documentation.
- **What was checked.** Each invented program under `tests/fixtures/mi/` has
  tables worked out by hand, twice, by two workers who saw neither each
  other's answer nor the code. The built project matches them on DuckDB. A
  borrowed collection of SAS only proves that nothing crashes, hangs, or
  loses a statement without a flag. It says nothing about the rows.
- **No real log was read.** The log reader was written to SAS's documented
  line forms and tested on logs written by hand.
- **Proven means matched.** Only a table that matched SAS output you supplied
  is proven. A model written by an agent is unproven until then.

Two choices are made on purpose and can be wrong:

- **`keep=` of a column the input may lack** becomes a direct column
  reference. If the column is missing, dbt fails. SAS fails too: a missing
  `keep=` variable on input is an error there.
- **`today() - n` treats `n` as a date.** The model builds a day difference.
  If `n` is a plain number, BigQuery fails loudly and no rows are wrong. The
  report lists these columns under "Source columns treated as dates", so
  check that list.

Not tried, or not modelled:

- `--log-dir` together with DI jobs.
- The text form of `digest` against SAS.
- `insert_overwrite` on an existing table that is not partitioned, on
  BigQuery.
- Column `length`: it is not modelled. A DI `length`, `format` or `label`
  clause is listed as skipped.
- Loaders other than replace stay Stubs.
- A model rendered with the trim Jinja prints unformatted.
- A long line that ends inside a quote is left unmarked, so SQLFluff LT05
  may still flag it.
- The check for a name that collides with `sas-dbt`'s own markers reads the
  program's own source, not an `%include`d file.
- `%else` after a bare `%then %if` is a Stub with a generic reason.
- A clock token in a log check that `sas-dbt` does not know becomes a
  wildcard, so it never raises `log-differs`.
- `sas-lexer` is AGPL-3.0-or-later and this project is MIT. What that means
  for redistribution is not settled in
  [ADR 0005](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/docs/adr/0005-sas-lexer-as-the-tokeniser.md).

Expect plenty of flags at first. Each is a place the translator says it was
not certain.

---

## `sas-openlineage`

```bash
uv run sas-openlineage --input provenance.json --output openlineage.json
```

| Option | Description |
|---|---|
| `--input` | `provenance.json` |
| `--output` | A `.json` file (array of events) or a folder (one file per job) |

Events are static `JobEvent`s with no run. Datasets are named `LIB.TABLE` in
namespace `sas://{estate}`, temporary tables are left out, and column lineage
is in the standard `columnLineage` facet. The custom facets `wraith_job`,
`wraith_dataset` and `wraith_statements` carry flows, triggers, flags and the
verbatim code behind each column, but for blanked passwords. `wraith_gaps`
lists the [Gaps](#gaps) of a job: the columns of permanent tables each one
breaks, and the permanent tables behind it. A column the job makes itself has
`generated` in `wraith_dataset`. There each field also has the SAS `format`,
the `length` and the evidence for each, as
[`columns[]`](reference.md#columns) of `provenance.json` gives them. A column
with nothing stated has none of those keys.

In `columnLineage`, each source of a column has one entry in
`transformations` for each path from the source to the column, with the hops
of that path in `hopStatements`. Two columns that are each made from both
double the paths with every step. So when a source has more than 8 paths, the
paths are not listed. Its entries have `pathsMerged: true`, one for each
Statement that the last hop has. `hopStatements` then holds every hop on any
of those paths once, those farther from the column first. It is not one path:
two hops next to each other may be on different branches. `sas-viewer-data`
marks such an input `paths_merged`, and the viewer shows its hops as a list of
steps on many paths, not as one path.

---

## `sas-viewer-data`

```bash
uv run sas-viewer-data --input openlineage.json --output docs/viewer/data/viewer-data.json
```

Both options are required. `--input` must be the single-file form.
With a `provenance.json` in the same directory as the input, the viewer also
shows the `WORK` trails that `sas-trace` shows, and every Gap on a `WORK`
table. Those tables are marked temporary; where several jobs use one name, each
is shown as `WORK.NAME@job`.
In the output, `gaps` holds each Gap by id, and a column's `gaps` lists the
ids of those on its trail. A table with no known column has them in `gap_ids`.
A column has `format`, `format_evidence`, `length` and `length_evidence` as
[`provenance.json`](reference.md#columns) states them; one that nothing states
is absent. An input of a column has `paths_merged: true` when its `path` and
`hop_statements` are the hops of many paths, not one path.
`label`, `label_evidence`, `kind` and `kind_evidence` are there too,
and so are `nullable` (only when `false`) and `primary_key_position`, from
[constraints](reference.md#constraints). Deployed DI jobs alone give them too, with no metadata run: from the
column macros, and from the `length`, `format`, `label` and `attrib` statements, `create
table` lists and SELECT items the job runs. Each goes to the table the step
writes; where the job's code and a metadata run differ, the code is shown. A
`length=` on a SELECT item states no type.
To fill in more of them, put `proc contents data=lib._all_;` output
in your logs: it beats every other source. Hand-written `length`, `format` and
`attrib` statements and SELECT items are read too. A format shown as `&name.`
is a macro variable that no input gave a value for.
The trace-back view shows type, length and format beside each column
on the trail, as written (`NUM 8 DATE9.`), and the evidence for the column
traced (on the others, on hover). A SAS date is a `NUM` with a date format.
**See impact**, on a column, lists what a change to it reaches: the columns,
tables, jobs and flows downstream, how many hops away each is, and whether it
is direct. "May be reached" means the way there passes a [Gap](#gaps), or a
table with no known column. **Copy as text** gives the list for a change
request. A job that reads one of the tables, with no known use of the column,
is listed with the table it reads. A report that no metadata run or flow
inventory names is not listed, so check those by hand.

`scripts/viewer_data.sh` does the whole chain for the bus fixture, and
`scripts/viewer_data_local.sh` does it for your own jobs in `inputs/`.

---

## `sas-trace`

```bash
uv run sas-trace --provenance provenance.json --output trace.xlsx --library MART
```

The trail of each final column in an Excel workbook, back to its ultimate
sources, to read and filter.

| Option | Default | Description |
|---|---|---|
| `--provenance` | required | `provenance.json` |
| `--output` | required | Workbook to write |
| `--library` | | `LIBREF` to trace every table of. May be given again |
| `--table` | | `LIBREF.TABLE` whose columns to trace. May be given again |
| `--column` | | `LIBREF.TABLE.COLUMN` to trace. May be given again |

`--library MART` takes every table of the library, so it is the way
to get a whole mart. `--library`, `--table` and `--column` add to each other.
Names ignore case. A name the estate does not have is an error. A `WORK` table
is named as `--table work.x` and a column of one as `--column work.x.y`; where
several jobs use the name, each is traced, and `Table kind` names the job.

With none of the three, it traces every column of the **final tables** and of
the **last `WORK` tables**: those that are written and
that no other table is made from. The final tables are the
permanent tables that are written and that no step reads on into another
permanent table, directly or through temporary tables. A mart table that
another table is built from (a dimension that a fact looks up, say) is
therefore not one of them. The command says how many written tables it left
out and names them (at most ten, then `and N more`).

Sheet `Hops` has one row per hop, sorted by final column and then nearest
first: `Final column`, `Hop` (its number counted back from the final column),
`Source column`, `Target column`, `Job`, `Transform` (the transform's type, or
the step's name), `Expression`, `Statement`, `Gap`, `Reason`, `Macro values`,
`Confirmed by a person` (`yes` for a hop an [answer](#answering-a-gap) gave),
`Gap id` (what `sas-parse --show-gap` takes) and `Statement chain` (the SAS
statements the value rests on, each with its lines). A hop here is one step on
any branch; the viewer's "steps back" count jobs.
Query aliases in the expression and the Statement are resolved as the viewer
does it. `Macro values` lists each macro variable of the Statement whose value
is known, as `&name = value`, one to a line.

A value is known only when the parser can tell that nothing has changed it
since it was set, and the whole value was worked out. A `%let` in an included
file or in a called macro is followed. After `call symput`, `into :`,
`%symdel`, an include or macro that is not at hand, or a macro function such
as `%eval`, the value is the one the log gives, or unknown. An unknown value
is never read as a column: it gives a Gap that names the variable.

A hop with no Statement says why in `Gap`, in the viewer's words, and `no_statement` in `Reason`.
Every other [Gap](#gaps) on the trail has a row of its own, naming the tables
it goes on to, where known. Past a Gap only the tables are known, so those
rows name tables and have no job.

Sheet `Columns` has one row per final column: `Final column`, `Length`,
`Format`, `Ultimate sources`, `Source lengths`, `Source formats`, `Hops` (hops
and table steps), `Gaps`, `Fully traced` and `Table kind`: `temporary` with the
job's name, else empty. `Source lengths` and
`Source formats` go line by line with `Ultimate sources`. A format is as
written; a fact that nothing states is left empty.
A column the code makes itself is marked `(made by the code)`. `unknown`
means an end of the trail is not known.
A row `LIB.TABLE (other columns)` stands for a Gap on a table of which only
some columns are known.

Every text cell is stored as text, never as a formula. A character that XML
does not allow becomes `�`. A text longer than a cell holds (32767
characters) is cut and ends with `[cut: too long for an Excel cell]`. A
literal such as `_x000D_` is shown as written.

A file that is not a `provenance.json`, or one from an older `sas-parse`, ends
with one line and exit code 2: run `sas-parse` again. So does a trace with
more rows than a sheet holds (1048575): the line gives the count. Narrow it
with `--library` or `--table`.

---

## `sas-map`

```bash
uv run sas-map --provenance provenance.json --db lineage.db --contracts-dir contracts/
```

| Option | Default | Description |
|---|---|---|
| `--provenance` | required | `provenance.json` |
| `--db` | `lineage.db` | SQLite database |
| `--contracts-dir` | `contracts` | ODCS contracts. Contracts from the last run are removed first; other files stay |
| `--gaps` | `mapping_gaps.json` | Missing owners and domains, flagged columns, unmapped rules, skipped CSV rows |
| `--diff` | `lineage_diff.json` | Intended against executed lineage |
| `--owners` | | CSV: `job,owner,domain` |
| `--params` | | CSV: `job,rule_name,rule_definition,column_id` |
| `--servers` | | CSV: where each library lives, see [below](#where-each-library-lives) |

There is one contract per persistent table, `LIBREF.TABLE.yml`, in
[ODCS v3.2.0](https://github.com/bitol-io/open-data-contract-standard).
Temporary tables and flat files get none. Flags that match no contract are
printed at the end of the run. Where each fact sits is in the
[reference](reference.md#odcs-contracts).

In the diff, `intended_not_executed` lists edges in the code that no log
confirmed, and `executed_not_intended` lists edges only a log revealed.

### Where each library lives

No SAS source says which warehouse a library is in. State it once, in a CSV
file, and every rerun writes it into the contracts. An invented example:

```csv
libref,server,type,project,dataset,database,schema
*,warehouse,bigquery,example-project,,,
MART,warehouse,bigquery,example-project,bus_marts,,
REF,desk,duckdb,,,bus.duckdb,reference
```

```bash
uv run sas-map --provenance provenance.json --contracts-dir contracts/ \
  --servers servers.csv
```

| Column | What it holds |
|---|---|
| `libref` | The SAS library, in any case. `*` is every library with no row of its own |
| `server` | The name of the ODCS server |
| `type` | `bigquery` or `duckdb` |
| `project`, `dataset` | BigQuery only |
| `database`, `schema` | DuckDB only |

All seven columns are in the header. A row fills the two of its type and
leaves the other two blank. In the `*` row a blank `dataset` or `schema` means
the name of the library, as the contract's name spells it.

A contract of a library with a row then has that entry under `servers`, and a
`physicalType` on each column that has a kind:

| Kind | BigQuery | DuckDB |
|---|---|---|
| `text` | `STRING` | `VARCHAR` |
| `number` | `FLOAT64` | `DOUBLE` |
| `date` | `DATE` | `DATE` |
| `datetime` | `DATETIME` | `TIMESTAMP` |
| `time` | `TIME` | `TIME` |

A SAS number is an 8-byte float, so it is never written as an integer or a
decimal. A column with no kind gets no `physicalType`.

With no `*` row, a library the file does not name gets no `servers` entry and
no `physicalType`, and the run prints its name.

Excel's "CSV UTF-8" and plain CSV with ASCII text are read. Spaces around a
cell and rows with nothing in them are ignored. The run stops before it writes
anything, and says why, when the file cannot be read, is not UTF-8, is
separated by semicolons, lacks a column or has one twice, has no rows, has two
rows for one library, leaves blank a cell its type needs, fills a cell of the
other type, names another server type, or names a libref that is not in the
run.

### Inferred frequency

A job's frequency is inferred from tokens in the job name (`DAILY`, `WKLY`,
`MTHLY` and so on) or, with three or more run timestamps in the log, from the
median gap between them. The contract holds it with its evidence under
`inferredFrequency`, in the table's `customProperties`. It is a hint, not a
service level.

The frequency, owner and domain all come from one job that writes the table:
the first in the column lineage, else the first in the table lineage, else the
first job that lists the table in its `outputs`.

### Quality rules

`column_id` in the params file is the `id` of a column in
[`columns[]`](reference.md#columns) of `provenance.json`.

| `column_id` | The rule goes on |
|---|---|
| filled | That column, whichever job the row names |
| empty | Every table its job writes, by the column lineage, the table lineage or the job's `outputs` |

A rule is written as text: its name and its definition. No SQL is made from
it. A row with no `rule_name`, or whose `job` is not in `provenance.json`, is
skipped and listed in the gaps report. So is an `--owners` row whose `job` is
not there.

### Gaps report

`mapping_gaps.json` lists what the contracts lack: owners, domains and
mappings. It does not list a [Gap](#gaps), which is a hop missing from a
column's trail.

| Key | Lists |
|---|---|
| `missing_owner` | Jobs with no owner |
| `missing_domain` | Jobs with no domain |
| `flagged_columns` | Every flag, on a column or not |
| `tables_without_grain` | Persistent tables whose [grain](reference.md#grain) is not shown, and why |
| `unmapped_quality_rules` | Rules that no contract carries, with the column each named, if any |
| `skipped_owners` | Rows of the `--owners` file that match no job, and why |
| `skipped_quality_rules` | Rows of the `--params` file that make no rule, and why |

A rule is in no contract when its `column_id` is not in the run, when that
column's table gets no contract, or, with no `column_id`, when its job writes
no table that gets one. A rule whose `column_id` is not in the run is left out
of `lineage.db` too.

### With wraith-modelgen

This was tried with modelgen 0.20.0 on contracts from the invented bus
company.

| Command | Contract written without `--servers` | With `--servers` | What a person still states |
|---|---|---|---|
| `modelgen sources` | accepted | accepted | nothing |
| `modelgen schema` | rejected: no server | accepted when every column has a kind | the type of each column with no kind |
| `modelgen validate` | rejected: no server | rejected: no load column | the list below |

`modelgen schema` names the first column that has no `physicalType`:

```text
Invalid contract: Column 'OBSERVED_ARR_TS' has no physicalType; schema mode
needs it for the enforced data_type.
```

For each such column, give the SAS code or a log something that states its
kind and run again, or add the `physicalType` by hand.

For `modelgen validate`, a person states:

- the load column, as `modelgenLoadedAtField` in the `customProperties` of the
  table in `schema`
- `primaryKey: true` on the key column or columns, where the SAS source has
  none
- a lower-case `name` for the table in `schema`
- a `physicalName` with no libref

None of this is in the SAS source, so `sas-map` does not write it. Add it to a
copy outside `--contracts-dir`: a rerun removes and rewrites every contract in
it.

What to watch with `modelgen sources`:

- A column of unknown type is listed like any other, with no warning.
- A text quality rule is reported as "not mapped" and becomes no test. With
  `--strict` the command then exits 3.
- The source is named `LIB.TABLE`, so tables of one name in two libraries do
  not collide in one output folder. dbt 1.12.8 parses these files.
- The output names no dataset, with or without `--servers`. dbt then takes the
  source's name, such as `MART.DIM_STOP`, as the schema, so point it at the
  real one before a run.

---

## `sas-ui`

```bash
uv run sas-ui --db lineage.db --port 5000
```

| Route | Shows |
|---|---|
| `/flags` | All flags, by reason |
| `/provenance?col=NAME` | Everything upstream of a column |
| `/lineage?col=NAME` | What a column feeds |

`NAME` is a column or `TABLE.COLUMN`, in any case. It is a local development
server: see the [security statement](security.md).

---

## Gaps

A Gap is a hop missing from the trail that leads from a column back to its
source. `sas-parse` writes one for each column a hop is missing from, with
the place, the reason and the tables the trail goes on to.

A table that a step writes also has a Gap of its own, with no column, unless
the code shows that every column of it is listed. A keep list, a list of
columns in SQL, input tables whose columns are all known, typed-in rows read
by names the tool follows, and the column list in DI's generated code show
it. A PROC that is not read for its columns, a PROC TRANSPOSE, and a copy of
a table whose columns are not known do not, and neither does a later step
that copies such a table whole. `do while`, `do until`, `stop` and `page`
do not put the list of columns in doubt.

A PROC TRANSPOSE has no such Gap where the program fixes its columns: the
rows are typed into it and reach the step through steps that only copy or
sort them. Then each new column is listed, with the VAR and ID
columns as its sources.

Where the rows decide the column names, the table holds a Column family: one
column that stands for the names the code cannot give. The viewer and
`sas-trace` mark it. An ODCS contract has no property for it, only the table
custom property `columnFamilies`, and the `--excel` comparison leaves it out.

These PROC steps are read for their columns, each column with the variables
it is computed from:

- PROC UNIVARIATE: `output out=` with percentiles, `outtable=`,
  `outhistogram=` and `outkernel=`.
- PROC FREQ: `tables / out=` and `output out=`. Some statistics are written
  only for a 2x2 or a square table, which the data decides: the Gap names
  them, unless the program types in the values of a table of two variables
  and no step after them can change the rows: another write, a sort without
  `OUT=`, or `options obs=` or `firstobs=` leaves the Gap. It also names the
  columns that `TEST`, `EXACT` and `BINOMIAL(OUTLEVEL)` add.
  `output out=` lists a statistic only where `TABLES`, `EXACT` or `TEST`
  asks for it.
- `ods output` for the FREQ and UNIVARIATE tables whose columns the code
  settles, and for the `Summary` table of PROC MEANS and SUMMARY. That
  includes the tests, confidence limits, Monte Carlo and agreement tables of
  FREQ, and the fit, bin and missing value tables of UNIVARIATE. The old
  layout of `AGREE(TABLES=RESTORE)` is not listed.
- An `ods output` name that the step does not make is no table: a flag says
  why, and a table of that name made earlier stays. So for `NOPRINT` of PROC
  FREQ and UNIVARIATE (not the tables of `HISTOGRAM`), `NOPRINT` of a
  fitted curve, `Bins` and `HistogramBins` without `MIDPERCENTS`, and the
  partial tables of PROC CORR without `PARTIAL`.
- PROC TABULATE `out=`, for `N`, `Sum`, `Mean`, `Min` and `Max`.
- PROC CONTENTS `out=`, and the same of `contents` in PROC DATASETS. The
  columns describe a table and hold none of its values, so they have no
  source. `out2=` is not listed.
- PROC COMPARE `out=`: `_TYPE_`, `_OBS_`, the `BY` and `ID` variables and the
  compared ones, each read from both tables. Without `VAR` the columns of both
  tables must be known. `outstats=` is not listed.
- PROC CORR: `outp=`, `outs=`, `outk=`, `outh=`, `outplc=`, `outpls=` (with
  `WITH`) and `out=`, with the `VAR` variables as columns. Its ODS tables
  too. Without `VAR` the variables are
  not known. An ODS table may hold a `Label` column, and the number of
  observations of each pair without `NOMISS`. Rows the program types in, with
  no step in between that can change them, settle both; else the Gap says
  so.
- The output tables of PROC ACECLUS, CORRESP, FACTOR, FASTCLUS, GLMMOD,
  KRIGE2D, MI, MODECLUS, PLAN, PRINCOMP, PRINQUAL, REG, SIM2D, SIMNORMAL,
  STANDARD, STDIZE, SURVEYSELECT, TPSPLINE, TREE and VARCLUS, and
  `cntlout=` of PROC FORMAT. A table that keeps the input's columns needs
  them to be listed. The scores of PROC SCORE are named where the rows of
  the `SCORE=` table are typed in the program, or a PROC REG or a PROC
  FACTOR with `SCORE` and `N=` made it, and nothing later can have changed
  it. Each score reads the variables whose coefficients it uses. A step that
  stops because `DATA=` has only some of the `BY` variables makes no table,
  and so does PROC COMPARE when one side has only some. Where the
  data decides a column (other scores, the distances of PROC DISTANCE,
  design columns of a `CLASS` effect, factors without `NFACTORS=`) the Gap
  says so. PROC DISTANCE, PRINQUAL, SCORE, SIMNORMAL, STANDARD, STDIZE and
  SURVEYSELECT with no `out=` write the next `DATAn` table.

Any other ODS table, and a form of these steps that is not read, keeps its
Gap.

PROC MEANS and SUMMARY forms that have no SQL (WEIGHT and FREQ, IDGROUP,
more AUTONAME statistics, fewer names than variables, a formatted `CLASS`
variable) still have their columns listed. A column that SAS is not shown to
name keeps the Gap.

A CSV file that PROC EXPORT wrote earlier in the same program, read back by
PROC IMPORT, holds the columns of the table exported, where nothing in
between can have changed that table, or written a file: a `FILE` statement,
another export, ODS, `x`, `call system`, a macro call, or a procedure that
may write one.

Where one PROC IMPORT statement in a macro loop makes several tables, a SET
of them takes each column a later step names from every one of the tables.
The files are not read, so that is an assumption: the column has a Gap that
says so. Tables of two statements, or of two calls of a macro, do not count
as made by one statement.

An option that is not known to leave the columns alone is named in a Gap
beside the columns listed. So are `_LABEL_` of `outtable=` when no label is
seen in the code, and the columns made without a `VAR` statement, whose
source is not known.

| Reason | Meaning | What closes it |
|---|---|---|
| `macro_not_supplied` | A macro names the table, or is called inside a step that writes it, and its code was not supplied. A column with other hops has a Gap too | The macro in a `--macro-dir` folder, or a log that shows what it ran |
| `step_not_read` | A step writes the column and could not be read, a step includes a file that was not found, an `%include` before the table's write was not read (no file of the name, several that fit, or it stands in a branch that may not run), or `call execute` or `dosubl` runs code that names the table | A log of the job, the included file (where several fit, make the include fit one file only), or a read of the code by hand |
| `dynamic_column_name` | A column's name is a macro variable nothing resolves | A log of the job |
| `no_source_found` | The step was read, and nothing in it says where the column, or one input of it, comes from. A value read by a function such as `GETVARN` or `SYMGET` is one. So is a table for which the log counts more or fewer columns than are listed. So is a table that copies all columns of an SCD2 loader target, of which a job stages only some | Metadata or a log that lists the columns; for an SCD2 loader target, `--columns` listing all of them |
| `no_statement` | The hop is known, and no code was found for it | The job's `.sas` file or its log |
| `job_not_supplied` | Only the job's name and tables are known | The job's `.sas` file |

- A macro or `%include` that stands in the expression of a column gives a Gap
  on the columns it feeds. Anywhere else in the step it gives one on every
  column the step writes.
- An `%include` in DI's own code, outside every step, whose file cannot be
  read names no table: the job has a `hand_written_code` flag, and no Gap.
- A `dynamic_column_name` Gap stays where the metadata's mapping gives the
  column a hop: a mapping does not say which column the name picks.
- `call execute` and `dosubl` run a string as code, and `call symputx` sets
  macro variables. Where the code alone settles the values (a counted loop
  over constants, rows typed in with `datalines` or `datalines4`, in the step
  or in a table it reads with `set`), each macro call is traced, after the
  step, and each variable is set. Such a step holds only `set` or `input` as
  its first statement, assignments, `do` loops and the calls. A step with
  anything else (say `if`), with a text longer than the length first fixed,
  with more than 1000 loop runs, or with both `call execute` or `dosubl` and
  `call symputx`, is not settled.
- Where data settles them, the log of the run is used if there is one. Else
  the macro is read once: a name made from data is never guessed, and what
  comes from it has a Gap that says the name is made from data. A `%do` loop
  whose bound is made from data is read once too. A `call execute` or `dosubl`
  of this kind also has a `hand_written_code` flag.
- A `%do` loop that cannot be run at all gives a `step_not_read` Gap to each
  table its body writes by a name written out. A name that the macro code
  makes (say `mart.y&i`) names no table: the job has a `hand_written_code`
  flag with the statement as written.
- In PROC SQL, `where=`, `keep=`, `drop=`, `rename=`, `obs=` and
  `firstobs=` after a table are read for lineage, as in a DATA step. `sas-dbt`
  still refuses them.
- `countw`, `scan`, `substr`, `upcase`, `lowcase`, `strip`, `trim`,
  `compress`, `tranwrd`, `cats` and `length` of `%sysfunc` are worked out on
  known text. Without a delimiter list, `countw` and `scan` use the default
  list of SAS on ASCII: blank ``!$%&()*+,-./;<^|``.
  `%scan` and `countw` cut a list at the same delimiters. A line end in a list
  is taken to be a blank (inferred: no SAS page found says so); `sas-dbt`
  does not read it so. SAS may or may not keep a blank written round an argument, so
  the words must come out the same both ways, else there is a Gap. Where the
  `%scan` is the whole value of a `%let`, blanks at the ends of the word do
  not count.
- Any other constant string is read for the tables it names. A string that is
  no call of a supplied macro and cannot be worked out has a
  `hand_written_code` flag, and no Gap.
- A macro called inside a hand-written step is run, and the step's hops come
  from the code it gives. It gives no Gap when all of it ran: the macro is
  defined once and before the call (or is in a macro folder), everything in it
  could be worked out, every macro it calls too, and the step could then be
  read whole. A macro-folder macro that is a single expression, with
  parameters, is kept as a call: it is judged as below.
- Any other call, and every call in a step of DI's own code, is not put into
  the step: hops come from the step's own text. A supplied macro then gives
  the same Gap as a missing one, with the reason `step_not_read`, unless it
  works out to nothing, or to a piece of an expression that names only what
  the call passes in, as `&c * 2` does. A macro that only logs or sets macro
  variables (`%put`, `%let`, `%if`, `%do`) writes nothing into the step and
  gives none.
- A word built into SAS, such as `%put` or `%upcase`, is never named as a
  missing macro. Most are read past or worked out. A hand-written step that
  still cannot be read because of one has a
  `step_not_read` Gap that says so.
  A macro you supply under such a name, as your own `%left` or `%verify`, is
  read as any other macro of yours. The macros DI Studio puts in its own jobs
  (`%rcSet` and names that start `etls_`) are always taken as plumbing.
- Past a Gap the trail goes on by table. Where the Gap knows no table, the end
  of the trail is unknown and it has no percentage.
- A table that a macro call only reads, by a parameter such as `in=` beside an
  `out=`, has no Gap. Any other table in the call has one.
- A column with no source has no Gap: a literal, a counter, a generated key, a
  date from the clock. `generated_in` names the job that makes it.
- A Gap is not a flag. A flag says something about the code is worth a look;
  the flags below are written as well.

### Answering a Gap

A person can settle a Gap that no input closes. The answers are kept in a
local JSON file
([schema](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/docs/schemas/gap_answers.json))
that every later run reads. It quotes your SAS, so do not publish it.

```bash
# The Gap ids are in provenance.json, under "gaps"
sas-parse --code-dir code --show-gap gap_1a2b3c4d5e6f
sas-parse --code-dir code --gap-answers gap_answers.json
```

`--show-gap` writes no file. It prints the step with its line numbers, the
macros it calls, the macro values, the columns of the tables around it, and
the keys and fingerprint to copy into an answer. Give it the same inputs as
a real run. Known passwords are blanked.

```json
{"answers": [{
  "job": "load_price", "table": "MART.PRICE", "column": "region",
  "reason": "macro_not_supplied", "macro": "add_region",
  "verdict": "accepted",
  "hops": [{"table": "WORK.REGION", "column": "region_name",
            "line": "            from=work.region);"}],
  "fingerprint": "b6845bd48087-44136fa355b3-44136fa355b3",
  "date": "2026-12-22"
}]}
```

An answer may instead give a macro value the code does not say, such as the
count of a `%do`. The Gap of such a loop names the variable, the table names
the loop writes and the fingerprint:

```json
{"answers": [{
  "job": "load_shop", "macro_variable": "nshops", "value": "2",
  "source": "the picks workbook has two rows",
  "verdict": "accepted",
  "fingerprint": "<from the Gap>", "date": "2026-12-28"
}]}
```

A count is a whole number. An answer with which no table of the loop can be
named is `refused`, and the Gap stays.

The value is used only where the code does not give one. The hops of the
tables the loop then writes are `person_confirmed`. The fingerprint covers
the text of the loop.

Any other macro value is given the same way, as for a `%if` that is not worked
out. `--show-gap` names the variables a Gap waits for and prints the
fingerprint to copy. The value goes in for the whole job, so it is `refused`
where one value may be wrong: the code may set the variable more than once,
reads it before it sets it, may set it for one macro only, runs code that is
not supplied between two reads of it, or uses the name for a parameter, a local
variable or an index of a macro. So is a value with macro code, a semicolon or a comment
in it, or for a variable named as a password.

An answer may also give the columns of a table that PROC IMPORT makes from a
file:

```json
{"answers": [{
  "job": "load_shop", "table": "WORK.PICKS", "columns": ["shop", "amount"],
  "source": "the header row of the picks workbook",
  "verdict": "accepted",
  "fingerprint": "<from --show-gap>", "date": "2026-12-29"
}]}
```

Give every column, as the import leaves them. The list is `refused` where the
code reads a column it lacks, where more than one PROC IMPORT makes the table,
or where the import renames columns. Where the file itself is not known, the
import keeps its Gap.

The run reads the estate again for these two kinds, more than once where one
answer opens the Gap of another. Each hop found only with them is
`person_confirmed`, and its `answer_source` shows the answer and its source.

- A hop is a source table and column, or `{"made_in_step": true}` for a
  column the step makes from nothing. Each cites one whole line of SAS.
- An accepted hop has the evidence `person_confirmed`, and its Statement is
  the step or call the line is in. The Gap of that column is gone. A Gap with
  no column (none of its table is known) stays, and says which columns are
  answered: the others are still not known. A column made in the
  step is named in `person_confirmed_in`. `lineage.db`, the OpenLineage
  dataset facet, the viewer and `sas-trace` all say that a person confirmed
  it.
- `rejected` (with no `hops`) leaves the Gap, which says that a proposal was
  turned down.
- An answer is about a step and the columns it names. It applies while the
  code it rests on is unchanged, whether the run now writes that step's Gap
  for a column or for the whole table. The order of the answers in the file
  does not matter.
- The fingerprint covers the step or call, each macro variable it uses with
  the value in force at that step, and the code of the macros it calls.
  Comments and white space do not count. When one of these changes, the
  answer is not applied, the Gap stays and the run says which part changed.
- A value is certain where the run works it out from the code, or reads it
  from the log and no code of the job sets it. It is not certain where the
  run cannot tell it, where a macro that is not supplied may have changed
  it, where only the log says what the job's own code set it to, or where
  the job has a call by a computed name (`%&name`), `dosubl`, `resolve`,
  `%syscall`, `call symdel`, `%sysrput`, `%input`, `%window`, `%goto`,
  `%return` or `%abort`. The answer then also depends on all macro code of the job and
  of the shared files it uses, in program order: macro definitions, calls,
  statements and the steps that set a variable. Any change to that code
  stops it, related or not. A change to an ordinary step does not.
  `--show-gap` and the run name the variable.
- In a DI step, a Gap can stand beside a hop that was drawn from a value a
  macro may have changed. It is answered like any other. The hops of the
  answer take the place of the doubtful one. `rejected` removes the doubtful
  hop and leaves the Gap. A column the step also names in its own text keeps
  its hop. Where no Gap is listed there is only a Flag, which
  takes no answer.
- Two Gaps with the same code and the same values cannot be told apart, so an
  answer is applied to neither. Answers that disagree are not applied either.
- The run says an answer is not needed, and can be deleted, only when it
  finds every hop of the answer itself. (A `rejected` answer is not needed
  when its Gap is gone.) It says an answer is refused for an unknown job,
  table or column, or a line that is not in the code, and stale when the code
  changed. The message names the Gap to look at. `parse_report.json` lists
  every answer under `gap_answers`.
- A source column that nothing lists is accepted when the cited line names
  it, unless the line's alias makes it another table's, or metadata lists
  the table's columns without it.
- For a Gap with no column each hop names the column it fills in `"to"`. The
  cited line, or a later step that reads the table, has to name that column,
  or the step has to copy the source table whole (`set`, `merge`,
  `select *`), or the answer is refused.
- A macro that changes one column in place leaves a Gap on the others too.
  Answer each with the column itself as its source; it shows as a hop that
  feeds itself.
- A `no_statement` Gap and a Gap with no code in a `.sas` file take no hop.

The folder `.agents/skills/settle-gap/` in this repository walks an agent
through one Gap: it proposes the hops with their lines, you say yes or no,
and it writes the pattern as an invented job and a test, so that a rule can
replace the answer. One trial, on a public program and with invented answers,
is in
[TRIAL.md](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/tests/fixtures/settle_gap/TRIAL.md).

---

## Flags

Whatever cannot be traced is flagged, not dropped. These are the flags of
`sas-parse`. The flags of `sas-dbt` are in the
[reference](reference.md#sas-dbt-flags).

| Reason | Meaning |
|---|---|
| `macro_unresolved` | A `&variable` whose value neither the log nor the code gives |
| `dynamic_column_name` | An output column name is an unresolved macro |
| `hand_written_code` | Code that is not column-traced: unknown macro, generic `PROC`, DATA step with no input, SCD2 columns and similar |
| `include_by_name` | The job reads an `%include`d file found by its file name in the macro folders, not by its path; each hop from that step on has the flag |
| `remote_execution` | `RSUBMIT`: the block runs on another server |
| `step_count_mismatch` | Code, log and metadata disagree on the number of steps |
| `multi_source` | A column could come from more than one source table |
| `custom_transform_unmapped` | A custom transform declares columns that no code or log writes |
| `step_disagreement` | Two sources derive the same hop differently |
| `code_source_mismatch` | The `.sas` file and the code stored in metadata differ; the file wins |
| `log_only_provenance` | The only evidence for a hop is the executed log |
| `unstitched_hop` | A hop that joins no end-to-end chain. Written by older versions only |
| `invariant_violated` | The output failed a consistency check |
| `query_alias_rebound` | One query alias names two tables in a statement |
| `multi_writer_temp_column` | Several steps write a temporary column; its sources are combined |
| `write_order_unknown` | A hop's source has several writes and which is in force cannot be told (all are listed), or the hop rewrites rows added to a kept table, so it has no place after the writes of other jobs |
| `literal_only_temp_table` | A temporary table built from literals only |
| `unreached_temp_table` | No step in the run writes this temporary table |
| `unresolved_libref` | No `LIBNAME` for a libref; the table id is provisional |
| `libref_conflict` | One libref defined differently in two jobs |
| `libref_alias` | Two librefs share a path; the tables are not merged |
| `meta_id_conflict` | Metadata ids disagree about a table |
| `source_stale` | The existing output was over 30 days old when extracted |
| `membership_mismatch` | A job is in the existing output or the request, not both |
| `job_in_two_flows` | A job belongs to more than one flow |
| `job_not_returned` | A requested job is missing from the metadata responses |
| `job_name_mismatch` | The file name and the metadata job name differ |
| `duplicate_job_stem` | Two `.sas` files give one job name; the last by path is kept. Or two log folders hold a log of a job with no `.sas` file; neither is read |
| `inventory_row_skipped` | An inventory row's table was not usable |
| `code_log_disagreement` | The code and the log state different things of one value: the code wins for a macro variable, `PROC CONTENTS` for a column. Also when the columns export states a type, length or format otherwise than `PROC CONTENTS` in the log |
| `columns_export_disagreement` | The columns export and the code or a person's answer differ on a table's columns, a hop rests on the export in a job whose own `LIBNAME` assigns the libref, or the code reads a name the export does not list and a hop from it is lost for that. Also when the export states a type, length or format otherwise than the code. |
| `kind_conflict` | Jobs state a column to be of two [kinds](reference.md#where-jobs-differ) |
