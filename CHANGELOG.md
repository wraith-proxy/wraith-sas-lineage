# Changelog

All notable changes to `wraith-sas-lineage` are documented here.

## v1.3.0 (2026-12-15)

### Features

- document the local viewer commands and the modelgen contract gap' (#130) from feature/TJP-14123 into main
- document the local viewer commands and the modelgen contract gap
- build a local viewer page from inputs/ beside the bus one

## v1.2.0 (2026-12-14)

### Bug Fixes

- run sas-ui without the Flask debugger

### Features

- build the docs with Zensical instead of MkDocs' (#128) from feature/TJP-14122 into main
- build the docs with Zensical instead of MkDocs
- add one-flow inputs folders and bring README and docs up to date

## v1.1.0 (2026-12-14)

### Features

- document --flow-inventory, inventory_tables and new flag reasons (#119)' (#127) from feature/TJP-14121 into main
- document --flow-inventory, inventory_tables and new flag reasons (#119)
- merge synthetic large-estate benchmark (#125)
- shorten benchmark docstring (#125)
- benchmark sas-parse on a synthetic estate (#125)
- merge many mapping workbooks per run (#116)
- keep unknown-job rows in excel_only, name agreeing workbooks, report unreadable ones (#116)
- --excel takes folders and repeats, hops keep their job (#116)
- reconcile many workbooks keyed by job (#116)
- merge inventory tables fill and check job tables (#124)
- skip and flag inventory rows that are not LIB.NAME, diff every listed code job, share the WORK/FILE exclusion (#124)
- merge integration tip into #124
- merge inline views resolve to their sources (#126)
- treat a star view as one candidate source among several (#126)
- resolve columns read through a star inline view (#126)
- resolve PROC SQL inline views through to their sources (#126)
- inventory table rows fill no-code jobs and diff parsed tables (#124)
- merge flow inventory loader (#118)
- inventory flow ids ignore row order and every inventory flow is a Flow (#118)
- --flow-inventory fills job flows, reports no-code jobs, flags duplicate stems (#118)
- merge scalar subquery scope and set operations (#120)
- top-level set operations read every branch (#120)
- subquery set operations and full-table-name qualifiers (#120)
- pin macro call across lines keeps its alias source (#120)
- scope scalar subqueries in select items (#120)
- merge one SQL comment rule (#121)
- consecutive macro calls each end a statement (#121)
- a macro call ends a statement only when it is the whole statement (#121)
- starred comments only after a semicolon in fragments, macro-call heuristic builder-only (#121)
- one string-aware, token-based comment rule for SQL scan, DI spans and builder (#121)

## v1.0.0 (2026-12-14)

### Breaking Changes

- release v1.0.0 with lineage viewer v2 (#115)

### Bug Fixes

- the sql scanner skips block comments, not a text pre-pass (#114)
- match join-group parens by token and ignore comments (#114)
- parse a parenthesised join group as its own table list (#114)
- only a parenthesised select is a subquery scope, and a join group keeps its first table (#114)
- published viewer build reads the bus metadata run (#114)
- name the real tables behind a temporary alias in the statements facet (#114)
- scope proc sql aliases per query so a subquery cannot rebind the outer one (#114)

### Features

- docs for v1.0.0: roadmap status, flows source, stable classifier (#115)' (#123) from feature/TJP-12121-viewer-v2 into main
- docs for v1.0.0: roadmap status, flows source, stable classifier (#115)
- run the browser smoke test locally only, not in CI (#122)
- name the filter box foreignObject so codespell passes (#122)
- merge the whole-branch review fixes (#122)
- fix paste tokens and hop Statement choice (#122)
- merge the copy-hop Statement fix for r7-4 (#122)
- show a copy hop's Statement from any step that has one (#122)
- merge slice D, viewer checks, smoke test and docs (#122)
- rewrite viewer design doc for v2 and README viewer section (#122)
- manual acceptance screenshot script and local viewer-data command (#122)
- browser smoke test on the built viewer page, wired into CI (#122)
- built-page checks on the mkdocs site and token ratio guard (#122)
- merge slice C, viewer v2 page (#122)
- viewer review fixes for flags, hop node, keys and job list (#122)
- refit on drawer change in full screen, no remote host in viewer.js (#122)
- viewer v2 page, ELK canvas, drawer and table view (#122)
- viewer v2 design tokens and page styles (#122)
- merge slice B, viewer core v2 (#122)
- viewer core review fixes: kind cap, one token resolver, per-step copy, structured keys (#122)
- merge the viewer v2 tip into slice B (#122)
- viewer v2 core: search, union reach, rows, hops, hash (#122)
- merge slice A2, column types in viewer data (#122)
- carry column SAS type into facets and viewer data (#122)
- merge slice A, flows and ordinals in viewer data (#122)
- merge the viewer v2 tip into slice A (#122)
- vendor elk.bundled.js 0.12.2 and its licence (#122)
- let hooks accept vendored elk.bundled.js for viewer v2
- lock the bus hop with two logic steps for the hop node's +N more rule (#122)
- read column ordinals from input datasets too (#122)
- carry job flow names and column ordinals into facets and viewer data (#122)

## v0.9.0 (2026-12-13)

### Bug Fixes

- every table-writing extractor reports its outputs (#101)
- share one parse_jobs fixture across statement CLI tests (#101)
- rename find_aliases to find_libref_aliases (#101)
- every extractor returns ExtractResult (#101)
- raise log_only_provenance flag for each log-only hop (#101)
- hopStatements carry step and logic; viewer stops splitting the description (#101)
- propagate outputs from RSUBMIT and file readers (#101)
- macro blocks drop the second body pass; their hops carry macro_unresolved and no Statement (#108)
- metadata-only and macro-flag bus tests allow the log-only fixture hop (#108)
- metadata Statements are located by their step id (#107)
- every empty resolves_to leaves a flag; unreached_temp_table added (#106)
- a rebound query alias keeps its outermost table (#105)
- acceptance test for per-job WORK tables (#102)
- scope WORK table ids to their job (#102)

### Features

- add a metadata-only job to the bus fixture (#101)
- OpenLineage and viewer data carry the no-statement reason; log-only bus hop and invariant (#108)
- hops without a Statement carry no_statement_reason (#108)
- PROC SORT, PROC APPEND, file reader and key-generator hops take their whole block as Statement (#108)
- user-written steps link their hops to the .sas region or stored metadata code (#107)
- schemas take location kind metadata and the code_source_mismatch flag; bus key holds user-written regions (#107)
- resolves_to lists the real tables behind a temporary table (#106)
- rename TableAlias to LibrefAlias (#109)
- bus PROC SQL statements and Query aliases keyed; OL aliases name their tables (#105)
- PROC SQL statements carry sub-spans and Query aliases (#105)
- drafts carry statement edges; OL hopStatements, terminal statementId (#104)
- viewer data carries the statements map and statement_id per input (#104)
- sas-openlineage emits a statements job facet and statementId links (#104)
- provenance schema gains statements and the hop link (#104)
- bus key asserts DATA-step Statements and their lines (#104)
- DATA-step hops link to a verbatim Statement in provenance.json (#104)
- add Provenance, Statement, Query alias and Libref alias terms (#92)
- blank comments to same-length spaces keeping newlines (#103)

## v0.8.0 (2026-12-13)

### Breaking Changes

- pizza estate deleted; bus is the one fixture estate (#78)

### Bug Fixes

- pin User Written expression with literals kept verbatim (#70)' (#82) from feature/TJP-13121 into main
- pin User Written expression with literals kept verbatim (#70)
- flag INSERT list shorter than SELECT instead of crashing (#70)
- flag run; inside %do that cuts the DATA step walk (#70)
- drop dead xfail branch in invariant scenarios (#70)
- User Written declarations held to the code on literals, undeclared columns and else-if; sources rebuilt from all hops (#72)
- a macro star comment is masked like a star comment (#79)
- a star comment is masked before quotes, so an apostrophe inside it opens no string (#79)
- DATA step statements split once and typed from one table; unknown statements and unmatched closers flagged (#79)
- SET restores input values, RENAME= names the input column, strings cannot split a statement, helper tracing is linear (#79)
- a name is the step's own only when no statement can see an input value for it; macro code, SELECT and step-local names handled (#79)
- a continuation line starting with * is multiplication, not a statement comment (#79)
- DATA step counters and helpers are never source columns; columns built from them trace to their inputs (#79)
- a Table Loader INSERT listing every map column is a full write, not inferred (#81)
- re-runs repeat until settled, a read before the job's own rebuild gets its columns, and INSERT lists only infer a shape (#81)
- a job that read a persistent table before its writer declared it runs again with the writer's columns, whatever the file order (#81)
- jobs run writers before readers and see persistent tables' known columns (#81)
- merge integration tip (#81)
- one flag per hop and reason; disagreements from separate passes fold into it (#80)
- unit test pins a Sort on a persistent input with known columns (#81)

### Features

- bus coalescec literal trap, drop empty xfail machinery (#74)
- column lineage cluster tests read the bus fixture (#74)
- invariant tests drop flag_ids_unique xfails now parser emits unique flag ids (#76)
- invariant and schema tests build the bus fixture (#76)
- parser estate and metadata cluster tests read the bus fixture (#75)
- acceptance checks each User Written output column's sources against the parser's hops (#72)
- one literal-safe assignment scan holds User Written declarations to their code; calendar declares its expressions (#72)
- hold User Written declarations to their code: text checked directly, declared inputs checked against what the code reads (#72)
- User Written declarations spell each column as its code assigns it (#72)
- Viewer data tests, pages build and docs use the bus estate (#77)
- User Written input macros number from 1 as DI does; code alone carries their lineage (#72)
- journey cut maps every column it reads, the 30-minute gap included (#72)
- proc sort log notes name the sorted data set without its semicolon; self-check guards log data set names (#72)
- rename pizza strings to bus in header and log-resolver tests (#73)
- align the haversine continuation lines in the journey cut (#72)
- bus estate ODS + MART, 24 jobs, every pizza trap has a bus counterpart (#72)
- stop tracking CLAUDE.md; agent files ignored locally (#70)
- keep docs/agents local; stop tracking and publishing it (#70)
- drop the superseded .scratch research notes (#70)
- bus estate RAW + STG beside pizza, acceptance parametrised over both (#71)
- spec the bus fixture estate that replaces pizza (#70)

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
