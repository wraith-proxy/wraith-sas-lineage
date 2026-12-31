# 👻 Roadmap

What is left. How it works today is in [Usage](usage.md) and
[Architecture](architecture.md).

## Outstanding

### 0. `sas-dbt`: not done

Built and checked on DuckDB against hand-worked answers. Not done:

- **Run SAS, and run BigQuery.** No SAS output and no BigQuery run has ever
  checked a result. The first real run on each is the next test. See
  [what is not proven](usage.md#what-is-not-proven).
- **A real log.** The log reader is written to SAS's documented lines. No
  full-option log from a real run has been read. How SAS wraps long lines is
  not documented, so log reading is a help and never a requirement.
- **The User Written markers.** Not confirmed that every deployed DI job
  carries them. A job with unbalanced markers is skipped and listed.
- **Stubs.** Whatever the translator is not certain of stays a Stub. Some
  that are Stubs today: a many-to-many `merge`, a `merge` with no `by`
  statement, a special missing value such as `.A`, `descending` or
  `notsorted` in a `by` statement, `alter table ... modify`, a `proc datasets`
  `copy`, and `call execute`. The `settle-stub` skill works on them one at a
  time. Every Stub's reason is in `report.md`.
- **Out of scope:** DI jobs with no User-written step, Enterprise Guide
  `.egp` files, report layout, emails, file handling, operating system
  commands, loading Excel or CSV into the warehouse, and changes to
  wraith-modelgen.
- **Expect many flags** on a first run. A flag says the translator was not
  certain.

Built since the first cut, and part of what `sas-dbt` does today: PROC SQL set
operators and changes to a table (`union`, `except`, `intersect`, `outer
union corr`, `insert`, `update`, `delete`, `alter table`); a table name with
no library as the same table in WORK; and DATA step models that read like a
person wrote them.

### 1. sas-ui: remaining views

Built: provenance, reverse lineage, flag dashboard. Missing per spec:

- **Filter view**: by layer / domain / flow / frequency.
- **Quality view**: per contract, rules and the columns they govern.
- **Gaps view**: missing owner/domain, unmatched quality rules (data already
  in `mapping_gaps.json` / `quality_rules` / `jobs`).
- **Export**: any lineage chain as markdown.

All are flat SQLite queries + a template; no new dependencies.

### 2. Open items (blocked on real-estate samples)

- Exact DI autogen macro naming convention: confirm against a real job. The
  `DI_AUTOGEN_COL` pattern is a best-effort guess until then.
- Log format anchors that reliably mark macro resolution and step boundaries.
- Bank-holiday / calendar exception source for freshness (config vs audit log).

### 3. Lineage

On the bus estate `sas-parse` finds 98.6% of the hops from the code alone and
99.0% with every input, and invents none. What it does not find is a Gap or a
Flag. Not done:

- **Real code.** The bus estate is invented. The share on a real estate is not
  known: count the Gaps in `parse_report.json`, and settle them with the
  `settle-gap` skill.
- **Formats and copies.** Which kind a format means, and what each step
  carries to a copy, are general knowledge of SAS and not proven in SAS.
- **Reports.** A job with a `proc print` or a `data _null_` is known to read
  the table, but not which columns, so an impact list says "may be reached".
- **Rare forms** that are not read give a Gap or a Flag, never a guess.

Timings on a 5,000-job synthetic estate: see [Performance](performance.md).
