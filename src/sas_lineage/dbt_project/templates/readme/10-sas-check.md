
## Check against SAS

Put SAS's files in `sas_check/` (git ignores it):

- `sas_check/input/ods.trip.csv`: the source table `ods.trip`.
- `sas_check/expected/late_trips.csv`: what SAS wrote to `late_trips`.

Run `dbt build`. On DuckDB every target gets a `matches_sas` test; it fails
on a missing, extra or different row, or a column only one side has, and
names it. A BigQuery build leaves it out.

Where two targets share a table name (`mi.trips` and `rep.trips`), the
expected file is named after the model instead (`mi_trips.csv`,
`rep_trips.csv`); the model name is in `report.md`. Other targets keep the
table name.

A model that adds to or updates a table the program never makes (`proc
append`, `data t; update t trans; by key;`) carries on from the rows the table
holds. Put the table as it stood before the SAS run in
`sas_check/before/<target>.csv`, named like the expected file, and load it
once, before the build, with the one command

```bash
dbt run-operation load_before
```

It is DuckDB only, and is in the project only when such a model is.

Such a model is `full_refresh=false`: `dbt run --full-refresh` leaves it as
it is, because the rows the table held before the SAS run (and the closed
versions of a history table) cannot be rebuilt from the source. To start it
over, drop the table by hand.

A target with no expected file is not checked, and the log says so.
Columns the code shows are text are read as text; DuckDB guesses the rest.
