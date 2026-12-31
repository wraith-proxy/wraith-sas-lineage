
## Running again

`sas-dbt` keeps `sas_dbt_record.json`, the hash of each file it wrote. Commit
it with the project. A file you edited, a Stub you settled, and a file that
was there before the first run are never overwritten; `report.md` lists them.
When the SAS behind an edited model changes, the report says so on every run
until you delete the file and run `sas-dbt` again.

`report.md` is rewritten on every run. If a `report.md` of your own is
already there, it is left alone and the report goes to `sas_dbt_report.md`.
