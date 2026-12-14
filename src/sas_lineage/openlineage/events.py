"""Static OpenLineage JobEvents from provenance.json (ADR 0002)."""

from __future__ import annotations

from sas_lineage.openlineage.column_lineage import build_facets
from sas_lineage.openlineage.wraith_facets import (
    PRODUCER as _PRODUCER,
)
from sas_lineage.openlineage.wraith_facets import (
    DatasetFacets,
    FlagRouter,
    job_facet,
    statements_facet,
)

_SCHEMA_URL = (
    "https://openlineage.io/spec/2-0-2/OpenLineage.json#/$defs/JobEvent"
)


def build_job_events(provenance: dict) -> list[dict]:
    """One JobEvent per job, with no run."""
    meta = provenance["meta"]
    namespace = f"sas://{meta['estate']}"
    event_time = (meta.get("metadata_run") or {}).get("extracted_at") or meta[
        "generated_at"
    ]
    datasets = {
        t["id"]: {"namespace": namespace, "name": f"{t['libref']}.{t['name']}"}
        for t in provenance["tables"]
        if not t["is_intermediate"]
    }
    edges: dict[str, list[dict]] = {}
    for edge in provenance["table_lineage"]:
        edges.setdefault(edge["job_id"], []).append(edge)

    column_table = {c["id"]: c["table_id"] for c in provenance["columns"]}
    is_file = {t["id"]: t["libref"] == "FILE" for t in provenance["tables"]}
    chain_tables: dict[str, tuple[set, set]] = {}
    for row in provenance["lineage_chain"]:
        ins, outs = chain_tables.setdefault(row["job_id"], (set(), set()))
        source = column_table[row["source_column_id"]]
        if not is_file[source]:
            ins.add(source)
        outs.add(column_table[row["mart_column_id"]])

    facets = build_facets(provenance, namespace, _PRODUCER)
    router = FlagRouter(provenance)
    events = []
    for job in provenance["jobs"]:
        ds_facets = DatasetFacets(provenance, job["id"], router)
        inputs, outputs = _job_table_ids(job, edges.get(job["id"], []))
        chain_in, chain_out = chain_tables.get(job["id"], (set(), set()))
        inputs |= chain_in
        outputs |= chain_out
        events.append(
            {
                "eventTime": event_time,
                "producer": _PRODUCER,
                "schemaURL": _SCHEMA_URL,
                "job": {
                    "namespace": namespace,
                    "name": job["name"],
                    "facets": {
                        "wraith_job": job_facet(provenance, job, router)
                    }
                    | _statements(provenance, job),
                },
                "inputs": _datasets(inputs, datasets, ds_facets),
                "outputs": _with_facets(
                    _datasets(outputs, datasets, ds_facets, True),
                    facets.get(job["id"], {}),
                ),
            }
        )
    return events


def _statements(provenance: dict, job: dict) -> dict:
    facet = statements_facet(provenance, job)
    return {"wraith_statements": facet} if facet else {}


def _job_table_ids(job: dict, job_edges: list[dict]) -> tuple[set, set]:
    """Tables the job reads and writes: its edges plus the metadata store's
    (the caller adds the ends of its column chains).

    A flat file read is not a table edge (the file feeds a WORK table), so
    only the metadata store's own inputs carry it.
    """
    return (
        {e["source_table_id"] for e in job_edges} | set(job.get("inputs", ())),
        {e["target_table_id"] for e in job_edges}
        | set(job.get("outputs", ())),
    )


def _datasets(
    ids: set[str],
    datasets: dict[str, dict],
    ds_facets: DatasetFacets,
    written: bool = False,
) -> list[dict]:
    found = [
        datasets[i]
        | {"facets": {"wraith_dataset": ds_facets.for_table(i, written)}}
        for i in ids
        if i in datasets
    ]
    return sorted(found, key=lambda d: d["name"])


def _with_facets(outputs: list[dict], facets: dict[str, dict]) -> list[dict]:
    return [
        {**o, "facets": o["facets"] | {"columnLineage": facets[o["name"]]}}
        if o["name"] in facets
        else o
        for o in outputs
    ]
