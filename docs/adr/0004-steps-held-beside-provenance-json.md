# Steps are held beside `provenance.json`, in memory

`sas-dbt` needs more of a program than lineage does. Lineage says which
column feeds which. A dbt model also needs the filters, joins, grouping, row
order and load mode, and how working tables fold into the model that needs
them. The translator holds all of that as **steps**: a step has an output
table, its inputs, one `sqlglot` `SELECT` tree, a load mode, its place in the
source and its flags, and a Stub is a step that has no tree. Steps are a
second model of the code, beside `provenance.json`. They are not a field of
it, and they are not written to a file.

`provenance.json` keeps its format. `sas-parse` gets the lineage of
hand-written code by reading it into steps with the translator (the user
reader, `parser/user_reader.py`) and turning each step into tables, columns
and hops. `sas-dbt` reads the same steps into a dbt project and never writes
`provenance.json`.

## Considered Options

- Add the step fields to `provenance.json`: rejected because every consumer
  of the file (OpenLineage, the viewer, `sas-map`, the contracts) and its JSON
  Schema would carry fields that only `sas-dbt` uses, and a `sqlglot` tree has
  no stable JSON form. One change to the step model could break a consumer
  that has no use for steps.
- Write the steps to a file of their own, such as `steps.json`: rejected
  because nothing would read it. The one consumer that needs steps is in the
  same process. A file would add a second format to version and keep in
  sync, and the trees would need a serialisation.

## Consequences

A new SAS construct is one new reader. Nothing after the readers knows SAS,
and `provenance.json` consumers do not change.

For hand-written code, the lineage and the dbt come from one reading, so the
two cannot disagree. DI-generated steps still have two readers, the
extractors and the translator. There the `sas-parse` hop stands and a
difference is flagged `lineage-differs`.

Steps cannot be inspected or compared after a run. What is left to look at is
the dbt project and `report.md`. If another tool ever needs steps, a file
format has to be designed then, and `provenance.json` is still not the place.
