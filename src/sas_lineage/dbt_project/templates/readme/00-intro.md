# {project}

A dbt project written by `sas-dbt` from SAS programs. It builds on DuckDB
for a quick check and on BigQuery for real.

## Run it

```bash
dbt build                      # DuckDB, the `dev` target
dbt build --target bigquery    # BigQuery; set GCP_PROJECT first
```

Each model's description says which program and lines it came from.
Formatting is `sqlfluff`'s: `sqlfluff lint .` should find nothing.

## Names

dbt and CTE names are plain identifiers: every run of other characters in a
SAS name becomes `_`, so `mart."Trip Summary"` is the model `Trip_Summary`.
The warehouse table keeps the SAS name through the model's `alias` in
`models/marts/_marts__models.yml`, and a source keeps it through
`identifier` in `models/staging/<library>/_<library>__sources.yml`. Names
that need quotes (spaces, SQL words such as `order`) are written
`{{ quote_name('Trip Id') }}`, so the same model quotes right on DuckDB
and on BigQuery.

A line marked `-- noqa: LT05` holds a name or text too long to split.
