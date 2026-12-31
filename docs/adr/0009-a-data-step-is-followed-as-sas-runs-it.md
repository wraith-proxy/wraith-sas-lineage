# A DATA step is followed as SAS runs it

A hand-written DATA step was read for lineage in up to three ways: the reader
that makes SQL for `sas-dbt`, a looser run of the same reader, and text
patterns for what those refuse. Each takes one form after another, so a form
nobody thought of was lost or read wrongly. `parser/pdv` builds the program
data vector and goes through the statements. For each variable it holds the
columns that feed its present value. It makes no SQL, so a value that cannot
be worked out does not stop it.

The interface is one function, `follow(statements, columns_of, input_from)`. It
takes the statements of one DATA step, macro code already worked out, the
columns of a table where they are known, and the file or the typed-in rows that
INPUT reads. It gives the tables the step writes, or the one
statement it cannot follow and why. Never both.

It reuses the tokeniser, the expression reader and the line helpers of
`sas-dbt`'s step reader, `dataset_options`, the variable list names and
`hash_objects`. Its own part is the order of the statements and the state.

## What it may settle

- A column, its sources, the Statements that fed it and whether it is a plain
  copy. A source is listed only where a value can pass that way in some run.
- Branches join. A loop, the step itself being one, is repeated until nothing
  changes. A loop with constant bounds is run once for each value.
- An array element whose index is not known: a read takes every element, a
  write joins every element and replaces none.
- What a condition feeds is in `docs/architecture.md`, under Conditions.
- A table whose columns are not known gives the columns the step names, and
  the result says the list is not complete. A name that an expression reads
  before any statement has set it is a column of that table, where the step
  has one such table. Else the column carries the reason why it may have a
  source that is not listed, which the caller reports as a Gap.
- Such a read shows nothing about the table where the value may be one kept
  from the row before: the step sets the name and RETAIN or a sum statement
  holds it, or RETAIN or ARRAY gives it a first value. That name carries the
  reason too.
- A name that the step sets on some rows only, and that neither RETAIN nor a
  sum statement holds, keeps in the other rows what the one such table holds,
  so that column of the table is a source. A name that only such a table may
  fill, read by a statement that every row runs, brings nothing from the row
  before.
- A table that only `if 0 then set` names is never read. It gives the step its
  columns, and no value. A name that the code uses then comes from the other
  table, as if that one stood alone; a column that only the unread table is
  known to list keeps a Gap where the other table is not listed.
- A loop whose index subscripts an array stays inside the array, so it is
  run for one element at a time and may end after any of them.
- It gives no Flag and writes no SQL.

## Considered Options

- More forms in the present readers: rejected because each form stays a case
  of its own, and the faults came from the forms between them.
- Running the step with OpenSAS: rejected because it needs the rows, and the
  product does not ship it. It is used to test.
- A half result for a step with one unknown statement: rejected because a
  trail that looks complete and is not is the fault this is to end.

## Consequences

In `sas-parse` a step it can follow whole is its step, and any other goes to
the readers as before. So those readers stay. It also leaves to them a step
that makes SQL and has an input whose columns are not known: what a `*` passes
on is traced there, on demand. Two such steps it answers for itself. A step
that has no SQL, because the translator refused it, has no `*`: it gives the
columns the code names, and the Gap on the table stays open. So does a step
with `if 0 then` or a hash object, and there the `*` gives the others. A step that writes no row, and that the readers
can read, stays theirs. Code SAS DI generated keeps its own reader.
