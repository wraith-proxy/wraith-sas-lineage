# 👻 Architecture

One parser writes `provenance.json`. Everything else reads that file and never
goes back to the code.

```mermaid
flowchart TD
    CODE[".sas files"] --> PARSE["sas-parse"]
    LOGS["logs"] --> PARSE
    META["metadata run"] --> PARSE
    INV["flow inventory"] --> PARSE
    XLS["mapping workbooks"] -.->|compare only| PARSE
    PARSE --> PROV["provenance.json"]
    PROV --> OL["sas-openlineage"] --> EVENTS["OpenLineage JobEvents"]
    EVENTS --> VD["sas-viewer-data"] --> VIEW["lineage viewer"]
    PROV --> MAP["sas-map"]
    MAP --> ODCS["ODCS contracts"]
    MAP --> DB["lineage.db"] --> UI["sas-ui"]
```

---

## Inside the parser

1. **Walk.** Each `.sas` file is paired with its log. The file name is the job
   name.
2. **Scope librefs.** Every job's `LIBNAME` statements are read before any
   table is named, so a libref means the same thing across jobs.
3. **Split and extract.** Code is split at step boundaries and every extractor
   that recognises a block runs on it: flat file reads, surrogate keys, DATA,
   PROC SQL, PROC APPEND, PROC SORT, other PROCs, RSUBMIT, SCD2 and unknown
   macros. A job that reads a table whose columns another job declares is run
   again with that knowledge.
4. **Merge.** Metadata run and flow inventory add jobs, flows, triggers and
   tables.
5. **Stitch.** Hops through temporary tables are joined into chains between
   real tables. Query aliases are resolved to the tables they name.
6. **Check.** Consistency checks run on the result; failures become flags.

### Where values come from

A macro variable is taken from the log first and from `%LET` in the code
otherwise. The exception is variables that DI Studio reassigns at every step,
where the code is right and the log's single value is not
([ADR 0003](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/docs/adr/0003-in-code-values-beat-log-for-step-scoped-macro-vars.md)).

### Stable ids

Ids are `<prefix>_<first 12 of sha256>` of the upper-cased name, so reruns can
be compared
([ADR 0001](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/docs/adr/0001-name-hashed-identity-over-metadata-ids.md)).

---

## Modules

All under `src/sas_lineage/`.

| Module | Does |
|---|---|
| `models.py`, `ids.py` | Data model and stable ids |
| `parser/builder.py` | Runs the pipeline above |
| `parser/walker.py`, `log_resolver.py` | Pairs files; reads logs |
| `parser/extractor.py`, `extractors/` | The extractor interface and one per step type |
| `parser/sql_tokeniser.py` | Depth- and quote-aware SQL scanning |
| `parser/di_headers.py`, `edge_merge.py` | DI Studio mapping macros; stitching |
| `parser/metadata_run.py`, `metadata_steps.py` | Metadata run folders |
| `parser/flow_inventory.py`, `reconciler.py` | Spreadsheet inputs |
| `invariants.py` | Consistency checks |
| `openlineage/`, `viewer/` | JobEvents and viewer data |
| `schema_mapper/`, `web_ui/` | SQLite, ODCS, Flask explorer |

---

## Decisions

- **Flag, never drop.** A silent gap makes a lineage graph wrong.
- **One seam.** `provenance.json` keeps every consumer independent of SAS.
- **Static OpenLineage events.** wraith reads code and never watches a run
  ([ADR 0002](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/docs/adr/0002-static-openlineage-jobevents-with-sas-native-names.md)).
