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
