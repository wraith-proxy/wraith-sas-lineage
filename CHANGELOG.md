# Changelog

All notable changes to `wraith-sas-lineage` are documented here.

## v0.7.0 (2026-12-12)

### Bug Fixes

- two declared edges for one hop no longer crash the reconcile' (#69) from feature/TJP-12121-spec-68 into main
- two declared edges for one hop no longer crash the reconcile
- mint no table for an unresolved SET macro; exempt self-lookup keys and drop xfails
- give each hop and column flag its own ref so flag ids stay distinct
- clear invariant markers that findings 13 scenario and 14 flipped
- merge spec 68 integration tip
- file reader resolves a macro output table
- a retained accumulator is not read from the input table
- viewer tolerates paths through datasets that are not graph nodes
- unresolved in-code LET keeps the log value
- events take inputs and outputs from column chains too
- dataset facet carries flag reasons so the viewer keeps severity
- skip and flag metadata tables with no libref
- declared edge twins with its code writer when several write the column
- job inputs and outputs use the minted table id, remote librefs included
- SQL keywords are not source columns
- flag metadata-vs-code disagreement for untyped code edges
- hash lookup tables join the step's tables
- diff counts log-confirmed hops that keep static evidence
- viewer pizza path test follows the longer chain
- edge merge as a pure module; log confirms only its own job's edges
- keep the banner's metadata ID out of step names
- read 4.905 step banners and stop SYSLAST false edges
- name contracts LIBREF.NAME and replace stale ones
- stop flagging SAS and DI runtime macros
- one contract per persistent table
- parser finds the pizza estate's tables and row counts

### Features

- merge last review fixes (finding 5, unresolved SET macro, self-lookup exemption)
- merge review fixes (findings 9, 11-14)
- drop xfail markers for review findings 2, 4, 8 and 10, now fixed
- merge review fixes so far (findings 1-4, 6-8, 10)
- merge provenance invariants and schema enum drift checks
- check provenance invariants in tests and flag violations in sas-parse
- drift-test every JSON schema enum against the model enums
- Gitea tracker script for agents; close ticks the parent checklist
- merge #67 pizza acceptance
- end-to-end pizza acceptance test, file paths unified, generated columns and SASLibrary rows
- merge #55 merge precedence across code, log and metadata
- merge spec-68 tip into #55
- merge #66 viewer column drill-down
- merge #48 File Reader and Sort
- merge spec-68 tip (79b5ce0) into #48
- merge spec-68 tip into #48
- column edges for File Reader and Sort steps
- viewer column side pane, flag badges and evidence edges
- merge precedence, confirmed_by and multi-writer hop keys (#55)
- stop pinning the pizza flag count in the facet test
- merge #49 DATA-step Splitter, Lookup and SCD2
- merge spec-68 tip into datastep columns
- trace DATA-step pass-through columns, per-output routing and SCD2 collapse
- merge #54 column edges from metadata FeatureMaps
- merge spec-68 tip into metadata columns
- metadata column edges with metadata_query evidence
- merge #57 aliases metaids
- table aliases, meta id conflicts, metadata libraries (#57)
- merge #62 xlsx reconcile
- reconcile per target column against the xlsx check (#62)
- merge #60 wraith_job and wraith_dataset facets
- add wraith_job and wraith_dataset facets to OpenLineage events
- merge #59 column lineage facet
- emit columnLineage facet from stitched job lineage
- merge #51 user written
- reconcile user-written mapping macros with DATA-step code
- merge #50 sql join sk
- column lineage for calculated items and surrogate key generator
- ignore the local HANDOFF.md
- merge #53 flows, triggers and job table sets
- merge spec-68 tip into flows and triggers
- merge #47 per-job stitching through WORK
- merge #56 remote-libref ids into per-job stitching
- merge #56 remote-libref table ids and libref scope
- merge spec-68 tip (#52 metadata run) into remote-libref ids
- merge spec-68 tip into remote-libref ids
- remote-libref table identity with scoped libref lookup
- merge spec-68 tip, route odcs edge flags by hop id
- stitch column lineage per job through WORK, with hop ids
- flows, triggers and job table sets from the metadata run
- merge #52 metadata run ingest
- merge spec-68 tip into metadata ingest
- ingest a promoted metadata run folder (#52)
- merge #65 OpenLineage viewer on Pages
- merge #61 ODCS contracts carry lineage flags
- merge #46 column scoring, Extract and Table Loader edges
- adapt column-edge extractors to StepRef and FlagReason after merging #44
- column edges for Extract views and Table Loader appends and upserts, scored per job
- route job, step, flow and edge flags onto contracts
- merge #44 Flag module with typed refs
- merge spec-68 tip into flag refs
- typed flag refs from one module, widened reason set
- add static lineage viewer over pizza OpenLineage JSON
- merge #45 model, schema and DDL in step
- make provenance fields safe to add: drift test, schema validation, rebuilt DB (#45)
- merge #64 viewer design language
- merge spec-68 into viewer design (#64)
- add viewer design tokens and docs page (#64)
- merge #43 pure edge merge module
- merge #58 OpenLineage JobEvents
- emit static OpenLineage JobEvents from provenance (#58)
- ADR 0003 in-code values of step-scoped macro vars beat the log
- true column lineage workbook for the pizza estate
- survey lineage tool UIs for the OpenLineage viewer
- synthetic pizza DI estate and fixture research

## v0.6.2 (2026-12-12)

### Bug Fixes

- keep local-only notes out of the repo' (#42) from fix/TJP-12121-local-notes into main
- keep local-only notes out of the repo

## v0.6.1 (2026-12-12)

### Bug Fixes

- use generic terms in docs and research' (#41) from fix/TJP-12121-generic-terms into main
- use generic terms in docs and research

## v0.6.0 (2026-12-12)

### Bug Fixes

- detect secrets typed into agent commands (#6) [skip ci]

### Features

- spec consistency pass' (#33) from feature/TJP-12121-wayfinder-setup into main
- spec consistency pass
- spec fixes from architecture review rounds
- full lineage spec, OpenLineage ADR, trigger glossary fix
- add Extract run to glossary
- wayfinder setup, glossary and identity ADR
- research bulk DI metadata querying' (#20) from research/bulk-metadata-query into main
- research bulk DI metadata querying
- research DI column mappings in metadata' (#19) from research/di-column-mappings into main
- research DI column mappings in metadata
- research custom transform storage in DI metadata' (#18) from research/custom-transform-metadata into main
- research custom transform storage in DI metadata
- research OpenLineage column lineage model' (#17) from research/openlineage-model into main
- research OpenLineage column lineage model

## v0.5.1 (2026-10-27)

### Bug Fixes

- override black past upstream pin' (#5) from security/TJP-26101-deps into main
- override black past upstream pin
- upgrade locked deps flagged by trivy

## v0.5.0 (2026-10-26)

### Features

- upgrade vulnerable locked dependencies' (#4) from feature/TJP-26101 into main
- upgrade vulnerable locked dependencies

## v0.4.0 (2026-10-22)

### Bug Fixes

- exclude .claude and SAS files from sdist' (#2) from feature/TJP-22101 into main
- exclude .claude and SAS files from sdist
- generic layer names ODS/STG/MART, scrub roadmap, gitignore .claude and SAS [skip ci]

### Features

- generic ODS/STG/MART layer model' (#3) from feature/TJP-22101 into main
- generic ODS/STG/MART layer model

## v0.3.0 (2026-07-02)

### Features

- All your base are belong to us' (#1) from feature/TJP-02071 into main
- All your base are belong to us

## v0.2.0 (2026-06-21)

### Features

- on a pig it looks nice' (#3) from feature/TJP-21061 into main
- on a pig it looks nice
- release v0.1.0 -> v0.2.0 [skip ci]

## v0.0.1 (2026-06-20)

### Features

- Initial scaffold: parser, schema mapper, and web UI skeletons
- Provenance JSON schema and Turso DDL
- Extractor protocol and implementations for DATA step, PROC SQL, RSUBMIT, SCD2, LIBNAME
