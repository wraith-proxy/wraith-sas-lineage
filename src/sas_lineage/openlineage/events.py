"""Static OpenLineage JobEvents from provenance.json (ADR 0002)."""

from __future__ import annotations

from sas_lineage.openlineage.column_lineage import build_facets
from sas_lineage.openlineage.wraith_facets import (
    PRODUCER as _PRODUCER,
)
from sas_lineage.openlineage.wraith_facets import (
    DatasetFacets,
    FlagRouter,
    JobTrails,
    job_facet,
    statements_facet,
)
from sas_lineage.temporary import permanent_only

_SCHEMA_URL = (
    "https://openlineage.io/spec/2-0-2/OpenLineage.json#/$defs/JobEvent"
)


def build_job_events(provenance: dict) -> list[dict]:
    """Builds one static JobEvent per job, with no run.

    Only permanent tables and columns appear. Each job's inputs and outputs
    come from its table edges, its metadata store and its column chains.

    Args:
        provenance: The provenance document from sas-parse.

    Returns:
        One JobEvent for each job, in the order of the jobs.
    """
    provenance = permanent_only(provenance)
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
    trails = JobTrails(provenance)
    events = []
    for job in provenance["jobs"]:
        ds_facets = DatasetFacets(
            provenance,
            job["id"],
            router,
            trails.generated.get(job["id"], set()),
            trails.confirmed.get(job["id"], set()),
        )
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
                    | _statements(provenance, job)
                    | _gaps(trails, job),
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
    """The wraith_statements facet of a job, when it has Statements.

    Args:
        provenance: The provenance document.
        job: The job the facet is for.

    Returns:
        The facet under its key, or an empty dict when there is none.
    """
    facet = statements_facet(provenance, job)
    return {"wraith_statements": facet} if facet else {}


def _gaps(trails: JobTrails, job: dict) -> dict:
    """The wraith_gaps facet of a job, when it has Gaps.

    Args:
        trails: The trails of the columns the jobs write.
        job: The job the facet is for.

    Returns:
        The facet under its key, or an empty dict when there are no Gaps.
    """
    facet = trails.gaps_facet(job["id"])
    return {"wraith_gaps": facet} if facet else {}


def _job_table_ids(
    job: dict, job_edges: list[dict]
) -> tuple[set[str], set[str]]:
    """Finds the tables a job reads and writes.

    They are the ends of its table edges plus the metadata store's own. The
    caller adds the ends of its column chains.

    A flat file read is not a table edge (the file feeds a WORK table), so
    only the metadata store's own inputs carry it.

    Args:
        job: The job, with the metadata store's inputs and outputs.
        job_edges: The table lineage edges of the job.

    Returns:
        The ids of the tables the job reads, then the ids of those it writes.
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
    """The datasets of a job's event, each with its wraith_dataset facet.

    Args:
        ids: The ids of the tables to list.
        datasets: The datasets that are kept, by table id.
        ds_facets: The dataset facets, as seen from the job.
        written: Whether the job writes these tables.

    Returns:
        The datasets, sorted by name. Tables that are not kept are left out.
    """
    found = [
        datasets[i]
        | {"facets": {"wraith_dataset": ds_facets.for_table(i, written)}}
        for i in ids
        if i in datasets
    ]
    return sorted(found, key=lambda d: d["name"])


def _with_facets(outputs: list[dict], facets: dict[str, dict]) -> list[dict]:
    """Adds each output's columnLineage facet where the job has one.

    Args:
        outputs: The output datasets of the job.
        facets: The columnLineage facets of the job, by dataset name.

    Returns:
        The outputs, each with its columnLineage facet when it has one.
    """
    return [
        {**o, "facets": o["facets"] | {"columnLineage": facets[o["name"]]}}
        if o["name"] in facets
        else o
        for o in outputs
    ]
