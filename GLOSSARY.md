# SAS Lineage

Extracting data lineage from a SAS DI Studio estate: what moves from which
table and column to which, through which job.

## Language

**Custom transform**:
A custom DI Studio transform, defined once and reused across many jobs.
_Avoid_: User Written Code

**Flow**:
A scheduled group of DI jobs, deployed from DI Studio to the scheduler.
Every job in scope belongs to one.
_Avoid_: Schedule, batch

**Trigger**:
The scheduler event that starts a job within a flow: a time event,
a file event, or a dependency on another flow or job. Jobs in one flow
can have different triggers.
_Avoid_: Trigger timing (a trigger is not always a time)

**Flow → job → table lineage**:
The estate's existing coarse lineage: which jobs a flow runs, their input
and output tables, and their triggers, produced by a scheduled
metadata query.
_Avoid_: Impact analysis (that is the DI Studio GUI feature)

**Full lineage**:
The unbroken chain flow → job → table → column, with triggers, for
any column in the estate.
_Avoid_: Column lineage (that is only the last hop)

**Metadata object ID**:
The identifier of an object in one SAS metadata repository, written
`Reposid.Objectid`; a promoted or re-imported copy gets a new one.
_Avoid_: meta ID, repository ID (that is only the first half)

**Extract run**:
One execution of the metadata extract: it copies the Flow → job → table
lineage and reads the column mappings beside it, all under one run ID.
A run is complete or it does not count.
_Avoid_: batch, batch run (batch is ambiguous with Flow)

**Step-scoped macro variable**:
A DI macro variable the generated code reassigns at each step boundary
(SYSLAST, `_INPUT`, `_OUTPUT`). Its value at a step is the code's, not
the log's flat value.
_Avoid_: step variable, reassigned macro

**Query alias**:
A short name a single statement gives a table it reads, such as `j` for
a journey table; it means nothing outside that statement.
_Avoid_: alias, table alias (ambiguous with Libref alias)

**Libref alias**:
Two librefs that reach the same physical dataset on one path, so one
table appears under two names.
_Avoid_: alias, table alias (ambiguous with Query alias)

**Statement**:
The complete step of code that produced a column hop: one SQL statement
or one DATA step, verbatim as written, macro references unexpanded.
_Avoid_: snippet, transformation logic (that is only the expression)

**Provenance**:
For every column hop, its Statement, its Query aliases resolved to the
tables they name (temporary tables followed back to real ones) and,
where known, where the Statement sits in the source.
_Avoid_: lineage (that is only which column feeds which)
