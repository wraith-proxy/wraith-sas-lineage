"""
ODCS contract generator: one contract per data product (table at layer).

Emits best-effort contracts even for flagged/incomplete columns. Flags are
carried into the contract so the UI and humans can see them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from sas_lineage.flag_refs import ParsedRef, job_ref, parse_ref


@dataclass(frozen=True)
class TableScope:
    """What writes one table: its jobs (id -> flow id) and its edge ids
    (id -> writing job id). Routes job, step, flow and edge Flags."""

    jobs: dict[str, str | None] = field(default_factory=dict)
    edges: dict[str, str] = field(default_factory=dict)


def table_scopes(data: dict) -> dict[str, TableScope]:
    """Scope of every table, from the lineage chain of a provenance doc."""
    col_to_table = {c["id"]: c["table_id"] for c in data.get("columns", [])}
    flow_of = {j["id"]: j.get("flow_id") for j in data.get("jobs", [])}
    scopes: dict[str, TableScope] = {}
    for hop in data.get("lineage_chain", []):
        tid = col_to_table.get(hop["mart_column_id"])
        if tid is None:
            continue
        scope = scopes.setdefault(tid, TableScope())
        scope.jobs[hop["job_id"]] = flow_of.get(hop["job_id"])
        scope.edges[hop["hop_id"]] = hop["job_id"]
    return scopes


def route_flag(
    flag: dict, table_id: str, column_ids: set[str], scope: TableScope
) -> dict | None:
    """The flag as it appears on this table's contract, or None if it
    belongs elsewhere. Job-keyed flags carry a `jobRef`."""
    ref = parse_ref(flag["ref_id"])
    if ref.kind == "table" and ref.id == table_id:
        return flag
    if ref.kind == "column" and ref.id in column_ids:
        return flag
    owner: str | None = None
    if ref.kind == "job" and ref.id in scope.jobs:
        owner = ref.id
    elif ref.step is not None and ref.step.job_id in scope.jobs:
        owner = ref.step.job_id
    elif ref.kind == "flow":
        in_flow = sorted(j for j, f in scope.jobs.items() if f == ref.id)
        owner = in_flow[0] if in_flow else None
    elif ref.kind == "edge":
        owner = scope.edges.get(ref.id)
    if owner is None:
        return None
    return {**flag, "jobRef": job_ref(owner)}


def generate_contract(
    table: dict,
    columns: list[dict],
    job: dict | None,
    quality_rules: list[dict],
    flags: list[dict],
    output_dir: Path,
    scope: TableScope | None = None,
) -> Path:
    """Generate one ODCS YAML contract for a table."""
    contract: dict[str, Any] = {
        "apiVersion": "v2.3.0",
        "kind": "DataContract",
        "id": table["id"],
        "name": table["name"],
        "version": "0.0.1",
        "status": "draft",
        "domain": job.get("domain") if job else None,
        "owner": job.get("owner") if job else None,
        "freshness": _freshness(job),
        "schema": {
            "type": "table",
            "physicalName": f"{table['libref']}.{table['name']}",
            "layer": table["layer"],
            "engine": table["engine"],
            "columns": [_column_def(c, flags) for c in columns],
        },
        "quality": [_quality_rule(r) for r in quality_rules],
        "lineageFlags": _lineage_flags(
            flags, table["id"], columns, scope or TableScope()
        ),
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    # The physical two-level name, upper-cased like the table id: layer is
    # not identity (two RAW-layer libraries can both hold CUSTOMERS), and
    # `.` cannot occur in a SAS name, so the name is unique per table.
    physical = f"{table['libref']}.{table['name']}".upper()
    out_path = output_dir / f"{physical}.yml"
    out_path.write_text(
        yaml.dump(contract, sort_keys=False, allow_unicode=True)
    )
    return out_path


def _freshness(job: dict | None) -> dict:
    if not job:
        return {"frequency": None, "evidence": []}
    return {
        "frequency": job.get("frequency"),
        "evidence": job.get("frequency_evidence", []),
    }


def _column_def(col: dict, flags: list[dict]) -> dict:
    col_flags = [f["reason"] for f in flags if _ref_is(f, "column", col["id"])]
    return {
        "name": col["name"],
        "dataType": col["data_type"],
        "nullable": col["nullable"],
        "flags": col_flags or None,
    }


def _quality_rule(rule: dict) -> dict:
    return {
        "name": rule["rule_name"],
        "rule": rule["rule_definition"],
        "columnId": rule.get("applies_to_column_id"),
    }


def _ref_is(flag: dict, kind: str, ident: str) -> bool:
    return parse_ref(flag["ref_id"]) == ParsedRef(kind, ident)


def _lineage_flags(
    flags: list[dict],
    table_id: str,
    columns: list[dict],
    scope: TableScope,
) -> list[dict]:
    column_ids = {c["id"] for c in columns}
    routed = (route_flag(f, table_id, column_ids, scope) for f in flags)
    return [f for f in routed if f is not None]
