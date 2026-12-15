# 👻 Roadmap

What is left. How it works today is in [Usage](usage.md) and
[Architecture](architecture.md).

## Outstanding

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
- ODCS version target and the modelgen tool's exact input expectations.

### 3. Heuristic hardening (after first real run)

SCD2 and generic-PROC steps emit tables + a flag but no column-level lineage.
Column detail is opaque from code alone. Revisit with real logs, watching the
flag tallies in `parse_report.json`.

Timings on a 5,000-job synthetic estate: see [Performance](performance.md).
