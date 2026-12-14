# Spec: the bus fixture estate replaces the pizza estate

Ticket: TJP-13121 (Gitea #70).

## Problem Statement

The synthetic SAS DI estate every acceptance test runs against is a
make-believe pizza shop. It exercises the parser well, but its domain is
invented: nobody owns its data, its marts answer no real question, and
its tables, columns and rules have no counterpart outside the fixture.
Meanwhile the owner runs a real, public-data bus platform (BODS SIRI-VM
vehicle positions, NaPTAN stops, the NOC operator list, GTFS timetables)
whose entities, keys and punctuality rules are already known and
documented. Lineage over a domain the owner knows is easier to judge by
eye, and the end goal (SAS in, OpenLineage + ODCS out for modelgen) is
easier to sanity-check when the tables mean something.

## Solution

Replace the pizza estate with a bus estate of the same shape and size,
generated the same way. The bus domain is not ported from the bus
platform's dbt SQL; it is redesigned as a native SAS DI Studio estate:

- **Sources**: an Oracle vehicle-location schema (positions landed from
  the SIRI-VM feed), an Oracle timetable schema (the published GTFS
  routes, trips, stop times and calendar), and two landing files (NaPTAN
  stops, NOC operators).
- **RAW**: 1:1 land. **STG**: cleanse, ephemeral. **ODS**: integrated,
  third normal form with SCD Type 2 history (Inmon-ish). **MART**: a
  Kimball star of four dimensions, one fact and one aggregate.
- Jobs are mostly DI-generated code (Extract, File Reader, Splitter,
  Join, Lookup, Sort, Table Loader, SCD Type 2 Loader, Surrogate Key
  Generator), with exactly two User Written steps, each a node inside a
  larger generated job.

Every deliberate trap in the pizza estate survives with a bus
counterpart, so the parser's coverage does not drop. One Flow,
`FL_BUS_DAILY`, runs all 24 jobs.

## User Stories

1. As the maintainer, I want the fixture estate to model bus data I
   already understand, so that I can judge emitted lineage by eye.
2. As the maintainer, I want the bus estate generated from one spec by
   one generator, so that jobs, flow, metadata, logs, workbooks and the
   answer key always agree.
3. As the maintainer, I want the generator's domain-free machinery (job
   code, flow and metadata XML, logs, workbooks, answer key) reused
   unchanged, so that the swap is a spec change and not a rewrite.
4. As the maintainer, I want 24 jobs split RAW 7, STG 6, ODS 5, MART 6,
   so that the estate keeps pizza's size and every count-based test
   still means the same thing.
5. As the maintainer, I want at least as many of each DI transform kind
   as pizza had (Extract, File Reader, Join, Lookup, Sort, Splitter,
   Table Loader, SCD Type 2 Loader, Surrogate Key Generator, User
   Written, Append-style loads), so that no step parser loses its
   fixture coverage.
6. As the maintainer, I want five Oracle source tables and two landing
   files, so that both database and file sources stay covered.
7. As the maintainer, I want `RAW_LOAD_VEHICLE_ACTIVITY` to append the
   last day of positions under a datetime WHERE clause, so that
   incremental-append loads stay covered.
8. As the maintainer, I want the NaPTAN file named
   `naptan_stops_&RUN_DATE..csv`, resolved only by the log's SYMBOLGEN
   and INFILE notes, so that the dynamic-file-path trap survives.
9. As the maintainer, I want `STG_VEHICLE_PINGS` to Splitter its input
   into `STG.VEHICLE_PINGS` and `STG.PINGS_REJECTED` (outside the GB
   box or stale), so that the multi-target Splitter trap survives.
10. As the maintainer, I want `STG_TRIPS` to join trips to calendar and
    Lookup each trip's route, writing unmatched trips straight to an
    exception table, so that the lookup-exception multi-target trap
    survives.
11. As the maintainer, I want `ODS_OPERATOR` to read `RAW.NOC_OPERATORS`
    directly, so that the skip-layer edge trap survives.
12. As the maintainer, I want `ODS_STOP` and `ODS_LINE` to keep history
    with SCD Type 2 Loaders, so that SCD2 column lineage stays covered.
13. As the maintainer, I want the ODS in third normal form (operator →
    line → trip; stop; journey → ping), so that the Inmon layer looks
    like one.
14. As the maintainer, I want `ODS_JOURNEY` to write both `ODS.JOURNEY`
    and `ODS.JOURNEY_PING`, so that the multi-target ODS trap survives.
15. As the maintainer, I want a User Written step inside `ODS_JOURNEY`,
    between a generated Join and a generated loader, that cuts pings
    into journeys with a RETAIN/BY DATA step and a haversine distance,
    with its mapping carried only by `_OUTPUT1_colN_*` macros, so that
    opaque code inside a generated job stays covered.
16. As the maintainer, I want `MART_DIM_DATE` to read no table (a User
    Written node followed by a Table Loader), so that the no-input job
    trap survives.
17. As the maintainer, I want `MART_DIM_STOP` to read `MART.DIM_STOP`
    for retained surrogate keys, so that the self-read trap survives.
18. As the maintainer, I want a Surrogate Key Generator on a dimension,
    so that its column lineage stays covered.
19. As the maintainer, I want `MART.FACT_JOURNEY` at one row per
    observed journey, carrying dimension surrogate keys and the delay
    measured at the destination, so that the star has a real fact.
20. As the maintainer, I want `MART.LINE_PUNCTUALITY_DAILY` to use
    `calculated` columns (on-time percentage) and
    `count(distinct …)` (vehicles), so that the aggregate traps survive.
21. As the maintainer, I want internal `work.etls_*` tables kept and
    never emitted as lineage nodes, so that that trap survives.
22. As the maintainer, I want the analyst mapping spec to drift from
    the code in exactly four ways (one renamed source, one column
    missing from the doc, one different rule, one planned but not
    built), so that drift reconciliation stays covered.
23. As the maintainer, I want the renamed-source drift to be the line
    label (doc says `LINE_REF`, code reads the GTFS short name into
    `LINE_NUMBER`), so that the drift mirrors a rename that really
    happened in the bus platform.
24. As the maintainer, I want the different-rule drift to be the
    on-time window (doc and code disagree on how early counts as on
    time), so that the drift is a plausible analyst error.
25. As the maintainer, I want the missing-from-doc column to be the
    fact's delay minutes, and the planned-not-built column to be an
    operator fleet size from a source that does not exist yet, so that
    every drift kind has a bus instance.
26. As the maintainer, I want the metadata XML (jobs, tables, flow) and
    the Extract run folder regenerated for the bus estate in the same
    shapes, so that metadata-only ingest stays covered.
27. As the maintainer, I want table and column descriptions in the data
    dictionary written for bus entities, so that the dictionary reads
    as a real one.
28. As the maintainer, I want the true column lineage workbook and the
    answer key regenerated for bus, so that acceptance scores against
    the new estate.
29. As the maintainer, I want the pizza fixture, its files and its
    names removed entirely, so that there is one fixture estate and no
    dead one.
30. As the maintainer, I want every test that names a pizza job, table
    or column rewritten to name its bus counterpart, testing the same
    behaviour, so that no test is lost in the swap.
31. As the maintainer, I want test files and helpers named for pizza
    renamed for bus, so that names do not lie.
32. As the maintainer, I want the CI pages job to build the viewer data
    from the bus estate, so that the published viewer shows bus
    lineage.
33. As the maintainer, I want the fixture README rewritten for bus (what
    is here, the model, shape sources, assumptions, traps), so that the
    fixture explains itself.
34. As the maintainer, I want every name, host, path and ID in the bus
    estate fictional or from public open data, so that the public repo
    carries no estate facts.
35. As a reviewer, I want the generator to run with the same one-line
    command as before, so that regeneration stays trivial.
36. As a reviewer, I want regeneration to be idempotent (a second run
    changes no file), so that generated output is trustworthy in diffs.
37. As the maintainer, I want mart and column names chosen so that
    `LINE_PUNCTUALITY` echoes the bus platform's mart, so that a loose
    comparison with its ODCS contracts is possible later.

## Implementation Decisions

- **Only the generator's domain spec changes.** The libraries, sources,
  job list, User Written bodies, table and column descriptions, seed row
  counts, drift list, file map and flow name are rewritten for bus. The
  domain-free machinery (job class, code, flow, metadata, run folder,
  log simulation, workbooks, answer key) is reused; change it only
  where a bus job needs a shape pizza never used, and then minimally.
- **Libraries**: Bus Vehicle Location (Oracle), Bus Timetable (Oracle),
  Bus Raw, Bus Staging, Bus ODS, Bus Mart. Librefs stay short and
  generic.
- **Sources (5 database + 2 files)**: vehicle activity (positions:
  vehicle ref, recorded time, line, lat, lon, bearing, operator,
  direction, journey ref, origin/destination refs, names and aimed
  times, block ref); timetable routes, trips, stop times, calendar;
  NaPTAN stops file (dynamic date in its name); NOC operators file.
- **Job list (24)**:

  | Layer | Jobs |
  |---|---|
  | RAW | `RAW_LOAD_VEHICLE_ACTIVITY` (append, daily WHERE), `RAW_LOAD_ROUTES`, `RAW_LOAD_TRIPS`, `RAW_LOAD_STOP_TIMES`, `RAW_LOAD_CALENDAR`, `RAW_LOAD_STOPS` (file, dynamic name), `RAW_LOAD_OPERATORS` (file) |
  | STG | `STG_VEHICLE_PINGS` (Splitter → pings + rejects), `STG_STOPS`, `STG_OPERATORS`, `STG_ROUTES`, `STG_TRIPS` (Join calendar, Lookup route → exception table), `STG_STOP_TIMES` |
  | ODS | `ODS_OPERATOR` (reads RAW, skip-layer), `ODS_STOP` (SCD2), `ODS_LINE` (SCD2, FK operator), `ODS_TRIP` (scheduled trips with stop times), `ODS_JOURNEY` (Join + User Written segmenting → `ODS.JOURNEY` and `ODS.JOURNEY_PING`, matched to trips) |
  | MART | `MART_DIM_DATE` (no input, User Written), `MART_DIM_OPERATOR`, `MART_DIM_LINE`, `MART_DIM_STOP` (self-read, Surrogate Key Generator), `MART_FACT_JOURNEY`, `MART_LINE_PUNCTUALITY_DAILY` (aggregate) |

  Exact step order inside each job is the implementer's call, as long
  as the transform-kind counts are at least pizza's and each trap above
  lands in the named job.
- **User Written steps: exactly two**, each a node inside a generated
  job, never a whole job of hand code. They are not Custom transforms.
- **Flow**: `FL_BUS_DAILY`, same trigger shapes as pizza's flow (time
  event, job dependencies), same Extract run folder layout and split.
- **Drift list**: four entries, one per kind, as in user stories 22–25.
- **Fixture location and names**: the fixture directory, its workbooks,
  its flow files and the `--estate` value all say `bus` instead of
  `pizza`. Pizza files are deleted, not kept beside bus.
- **Outside the fixture**: the CI pages job, the lint per-file ignore
  for the generator, the `.gitignore` comment, the viewer docs page and
  the research note's pointer move to bus. The changelog is history and
  is not edited.
- **Vocabulary**: GLOSSARY.md terms throughout (Flow, Trigger, Extract
  run, Full lineage, Metadata object ID). "Line number" is the bus
  label, as in the bus platform's glossary.

## Testing Decisions

- **The seam is the existing acceptance test**: the estate through the
  CLIs, scored against the answer key and the column lineage workbook.
  No new seam. If acceptance passes on the bus estate with the same
  assertions (every job emitted, reads and writes per job, job-level
  column pairs, generated columns, flow dependencies and triggers,
  drift is exactly the key's four, metadata-only run resolves every
  libref), the swap is done.
- **Fixture-specific tests below that seam** (estate shape, columns,
  reconcile, merge, workbook, metadata run, metadata columns, flows and
  triggers, aliases and metadata IDs, log resolver, DI headers,
  OpenLineage events and facets, invariants, schema validation, viewer
  data) keep testing the same behaviour; only the names they assert on
  change to the bus counterpart of the same trap.
- A good test here asserts emitted lineage against the answer key or a
  named trap, never generator internals. Tests must survive a later
  regeneration with different row counts.
- No test is deleted without a bus counterpart covering the same
  behaviour. Coverage stays at or above the current floor.
- Prior art: the current acceptance test and the per-trap pizza tests.

## Out of Scope

- Porting the bus platform's dbt SQL (window functions, medians,
  regressions) into SAS.
- ETA regression models (a third User Written step with PROC REG).
- Diffing emitted ODCS against the bus platform's real contracts; the
  redesigned marts do not match the dbt marts, so this is a later,
  separate piece of work.
- Any parser, OpenLineage or viewer behaviour change. If a bus job
  exposes a parser gap, it is raised as its own bug ticket, not fixed
  here.
- Keeping pizza as a second estate.

## Further Notes

- Risk: hand-checking the answer key's column lineage through the SCD2
  and User Written nodes. The generator derives the key, so the check
  is a read-through of the regenerated workbook, not a re-derivation.
- Shape sources stay as the pizza README lists them (public SAS DI
  docs and papers, Apache-2.0 SAS repos); the bus domain adds only
  public open data (BODS, NaPTAN, NOC, GTFS).
- Expected effort: about two hours, most of it the test rename.
