# Order of evidence for a table's columns and what each is

Sources can state different things of one column. Each fact is taken from
the surest source that states it, and shown with that source:

1. PROC CONTENTS in a log, for that table: what SAS printed of the table
   that exists
2. DI column macros and generated code: what writes the table
3. Statements in hand-written code
4. The columns export, for that table
5. The metadata run
6. Inherited through a plain copy

In a User Written step the hand-written code is what writes the table, so
there it stands above DI's column macros, which only describe it. The
macros of such a step rank below the code and are still shown as
`di_macro`.

PROC CONTENTS is first because it describes the real table: rows appended
to an existing table keep that table's attributes, whatever the code says.
ADR 0003 already puts the log above code for every name that is not
step-scoped.

The columns export also shows the real table, but as it was on the day it
was made, not as the job ran. For a table no job writes, nothing above it
but PROC CONTENTS states anything, so it is in effect first, beside PROC
CONTENTS, and PROC CONTENTS wins where they differ. For a table a job
writes, the code wins and a Flag names both.

A type that a log gives by column name alone, without its table, is not
item 1. It ranks below the code and above the metadata run, until the log
is read by table and column.

## Which columns a table has

The same sources settle which columns a read sees, in this order: what this
job wrote; a person's Gap answer of an imported table's columns (it is that
write); what another job wrote; the columns export; columns known only from
INSERT statements, unless the export holds all of them. The export never
passes for a job's code. Where an answer or the code differs from the
export, a Flag names both.

An SCD2 loader target is the exception to "what this job wrote": the job
stages only some of its columns. An export that holds all the staged ones
gives the list. Without one, a table that copies all of the target's columns
gets a Gap, since SET reads every variable unless told otherwise.

## Considered Options

- Metadata run first: rejected because a registered table is a copy that
  somebody must keep up to date, and the tool already flags where it lags
  behind the code.
- The log second, after the code: rejected for the reason it is first.
- The export above the code for every table: rejected, since an export older
  than the code would hide what the job does.

## Consequences

A new reader says what it saw and names its source; it decides nothing.
The order of facts lives only in
`parser/column_types.py`; the order of known shapes only in
`parser/known_shape.py`.

Within one source, what two jobs state differently is not settled by which
was read first, since a job's name is its file's. Two kinds give none and a
Flag. Otherwise a job that writes the table wins over one that only reads
it, and where writers differ nothing is chosen.
