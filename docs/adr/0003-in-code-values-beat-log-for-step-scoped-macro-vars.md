# The code wins where it settles a value; the log fills the rest

A value the code settles at a place wins, for every macro variable.
The log fills what the code cannot say: a value made by what is not run
here, or set by code that is not supplied. A name made by a function
whose result differs from run to run stays a Gap.

The log records one flat value per name for the whole run. That is right
for at most one step for a **step-scoped macro variable** (SYSLAST,
`_INPUT`, `_OUTPUT`), which the generated DI code assigns again at each
step, and it is why the code must win.

Where a value the code settles is none of those the log states of the
name, and the code's value is read, a `code_log_disagreement` Flag names
both. Step-scoped names are not flagged: they differ by nature. A column's
type, format and length still come from PROC CONTENTS in the log (ADR
0006), with the same Flag where the code states otherwise.

The code's value is replayed by `LogResolver`: `%let`s in order, read
before the log's table. `load_code_macros` seeds the flat table from code
only through `setdefault`, for reads that no replay reaches.

## Considered Options

- Log always wins: rejected because SYSLAST would resolve to the run's
  last value for every step, and because a log may be of a run of older
  code.
- Per-step values taken from the log: rejected because the log's
  resolution store is keyed by name alone, so there is no step key to
  match against.

## Consequences

Hand-written code is followed statement by statement, and a name it
cannot work out there is not taken from the log: one flat value could be
of another step. It stays a Gap.

A reassignment inside a step block is not replayed by `apply_lets`. SYSLAST
chains are instead harvested from the DI headers by `_harvest_syslast`.

## A write under a name that does not settle

A missing hop carries a Gap on the column that lacks it. A write under a
table name that does not settle has no column to put one on, so it gets a
table row named by its pattern, with no columns or hops, and a table Gap
for each job that writes it. The row is never matched against a read and
gets no contract. A name of which nothing is known (`work.*` or `*.*`) gets
no row. Where no read takes the write up, `parse_report.json`
also lists it in `unread_unsettled_writes`, with the job, line, call, name
pattern, inputs read and what is missing. Where a read may be that name,
the Gap is on the columns read too.
