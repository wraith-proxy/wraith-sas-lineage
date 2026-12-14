"""wraith_job and wraith_dataset facets: provenance OpenLineage lacks."""

from __future__ import annotations

from sas_lineage.flag_refs import parse_ref
from sas_lineage.ids import flag_id

PRODUCER = "https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage"
_SITE = "https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/"
JOB_SCHEMA_URL = _SITE + "schemas/wraith_job.json"
DATASET_SCHEMA_URL = _SITE + "schemas/wraith_dataset.json"
STATEMENTS_SCHEMA_URL = _SITE + "schemas/wraith_statements.json"


class FlagRouter:
    """Index the flags by the job, table and column they land on."""

    def __init__(self, provenance: dict) -> None:
        columns = {c["id"]: c for c in provenance["columns"]}
        flow_jobs: dict[str, list[str]] = {}
        for job in provenance["jobs"]:
            flow_jobs.setdefault(job["flow_id"], []).append(job["id"])
        hop_target = {}
        for row in provenance["lineage_chain"]:
            hop_target[row["hop_id"]] = row["mart_column_id"]
            hop_target[row["id"]] = row["mart_column_id"]
        self.by_job: dict[str, list[dict]] = {}
        self.by_table: dict[str, list[str]] = {}
        self.by_column: dict[str, list[str]] = {}
        self.entries: dict[str, dict] = {}
        for flag in provenance["flags"]:
            ref = parse_ref(flag["ref_id"])
            fid = flag_id(flag["ref_id"], flag["reason"])
            entry = {
                "id": fid,
                "ref": flag["ref_id"],
                "reason": flag["reason"],
            }
            self.entries[fid] = entry
            if ref.kind == "job":
                self.by_job.setdefault(ref.id, []).append(entry)
            elif ref.kind == "step" and ref.step:
                self.by_job.setdefault(ref.step.job_id, []).append(entry)
            elif ref.kind == "flow":
                for job_id in flow_jobs.get(ref.id, []):
                    self.by_job.setdefault(job_id, []).append(entry)
            elif ref.kind == "table":
                self.by_table.setdefault(ref.id, []).append(fid)
            else:
                column_id = (
                    hop_target.get(ref.id) if ref.kind == "edge" else ref.id
                )
                if column_id in columns:
                    self.by_column.setdefault(column_id, []).append(fid)


def job_facet(provenance: dict, job: dict, router: FlagRouter) -> dict:
    meta = provenance["meta"]
    flows = {f["id"]: f["name"] for f in provenance.get("flows", [])}
    facet = {
        "_producer": PRODUCER,
        "_schemaURL": JOB_SCHEMA_URL,
        "parser_version": meta["parser_version"],
        "estate": meta["estate"],
        "kind": "extraction",
        "triggers": job.get("triggers", []),
        "flow_names": job.get("flow_names", []),
        "flags": router.by_job.get(job["id"], []),
    }
    optional = {
        "run_id": (meta.get("metadata_run") or {}).get("run_id"),
        "flow": flows.get(job.get("flow_id")),
        "meta_id": job.get("meta_id"),
    }
    return facet | {k: v for k, v in optional.items() if v}


def statements_facet(provenance: dict, job: dict) -> dict | None:
    """The job's Statements, each stored once; None when it has none.

    Transformations point at them by `statementId`, so the long text stays
    out of the column lineage. Each Query alias also names its table as
    SAS does, since a table id means nothing outside the provenance.
    """
    name = {
        t["id"]: f"{t['libref']}.{t['name']}" for t in provenance["tables"]
    }
    mine = [
        {k: v for k, v in s.items() if k != "job_id"}
        | {
            "query_aliases": [
                a
                | {
                    "table": name[a["table_id"]],
                    "resolves_to": [name[t] for t in a["resolves_to"]],
                }
                for a in s["query_aliases"]
            ]
        }
        for s in provenance["statements"]
        if s["job_id"] == job["id"]
    ]
    if not mine:
        return None
    return {
        "_producer": PRODUCER,
        "_schemaURL": STATEMENTS_SCHEMA_URL,
        "statements": mine,
    }


def _known_type(data_type: str | None) -> str | None:
    return None if data_type == "UNKNOWN" else data_type


class DatasetFacets:
    """The wraith_dataset facet of any table, as seen from one job."""

    def __init__(self, provenance: dict, job_id: str, router: FlagRouter):
        self._router = router
        self._tables = {t["id"]: t for t in provenance["tables"]}
        self._cols: dict[str, list[dict]] = {}
        for col in provenance["columns"]:
            self._cols.setdefault(col["table_id"], []).append(col)
        self._evidence: dict[str, set[str]] = {}
        for row in provenance["lineage_chain"]:
            if row["job_id"] == job_id and row["evidence"]:
                self._evidence.setdefault(row["mart_column_id"], set()).update(
                    [row["evidence"], *row["confirmed_by"]]
                )

    def for_table(self, table_id: str, written: bool = False) -> dict:
        """``written``: list every column, generated ones with no evidence."""
        table = self._tables[table_id]
        fields = {}
        for col in self._cols.get(table_id, []):
            evidence = sorted(self._evidence.get(col["id"], ()))
            flag_ids = self._router.by_column.get(col["id"], [])
            known = {
                "ordinal": col.get("ordinal"),
                "type": _known_type(col.get("data_type")),
            }
            known = {k: v for k, v in known.items() if v is not None}
            if written or evidence or flag_ids or known:
                fields[col["name"]] = {
                    "evidence": evidence,
                    "flag_ids": flag_ids,
                } | known
        table_flags = self._router.by_table.get(table_id, [])
        used = list(
            dict.fromkeys(
                [
                    *table_flags,
                    *(i for f in fields.values() for i in f["flag_ids"]),
                ]
            )
        )
        facet = {
            "_producer": PRODUCER,
            "_schemaURL": DATASET_SCHEMA_URL,
            "flag_ids": table_flags,
            "flags": [self._router.entries[i] for i in used],
            "fields": fields,
        }
        if table.get("meta_id"):
            facet["meta_id"] = table["meta_id"]
        return facet
