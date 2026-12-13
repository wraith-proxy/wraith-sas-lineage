# Static OpenLineage JobEvents with SAS-native names

wraith emits one OpenLineage JobEvent per SAS DI job, with no run, and
names every dataset `sas://{estate}` + `{libref}.{table}` (remote:
`{server}.{remote_libref}.{table}`). wraith reads code and metadata; it
never sees a SAS job execute, and the spec describes JobEvent as
design-time and "not associated with a Run". The extract's run ID
therefore rides in a `wraith_job` facet, never as a `runId`. Names stay
SAS-native because they match wraith's canonical identity (ADR 0001) and
can be built from every input. A physical name (`oracle://…`) would
switch namespace once host data is captured, and OpenLineage warns that
switching namespace formats disconnects existing nodes. Physical identity
goes in `symlinks` instead.

## Considered Options

- RunEvents with the extract run ID as `runId`: rejected because it
  asserts executions that never happened. A `COMPLETE` RunEvent copy
  stays available, off by default, for consumers that only accept runs,
  such as GCP Dataplex.
- Physical namespace where known, SAS-native as the fallback: rejected
  because each improvement in resolution would become a naming
  migration.
- One OpenLineage job per SAS step: rejected because step names are not
  unique and step keys would change with every DI edit.

## Consequences

Consumers that only accept runs need the projection switched on. Lineage
across two local librefs aliasing one directory shows as two nodes linked
by symlinks. Physical-primary naming needs a planned dual-emit migration.
One sanctioned rename: a table whose libref a run could not resolve gets
a provisional name, Flagged `unresolved_libref`, which becomes
`{server}.{remote_libref}.{table}` once a later run resolves it to a
remote library. Keying every table on the libref alone would instead merge
two datasets when one libref names two servers, which cannot be undone.
