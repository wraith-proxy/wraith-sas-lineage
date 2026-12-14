"""The OpenLineage ``columnLineage`` output-dataset facet (spec 68 §5)."""

from __future__ import annotations

import re

from sas_lineage.ids import hop_id

SCHEMA_URL = (
    "https://openlineage.io/spec/facets/1-2-0/"
    "ColumnLineageDatasetFacet.json#/$defs/ColumnLineageDatasetFacet"
)
_QUALIFIER = re.compile(r"^(?:\w+\.\w+\.|\w+\.)(?=\w+$)")


def build_facets(
    provenance: dict, namespace: str, producer: str
) -> dict[str, dict[str, dict]]:
    """Facet per (job id, output dataset name), from stitched chains."""
    tables = {t["id"]: t for t in provenance["tables"]}
    columns = {c["id"]: c for c in provenance["columns"]}

    def persistent(col_id: str) -> bool:
        return not tables[columns[col_id]["table_id"]]["is_intermediate"]

    def dataset(col_id: str) -> str:
        table = tables[columns[col_id]["table_id"]]
        return f"{table['libref']}.{table['name']}"

    rows: dict[tuple[str, str], list[dict]] = {}
    for row in provenance["lineage_chain"]:
        rows.setdefault((row["job_id"], row["mart_column_id"]), []).append(row)

    facets: dict[str, dict[str, dict]] = {}
    for (job_id, terminal), chain in rows.items():
        if not persistent(terminal):
            continue
        for path in _paths(job_id, chain, persistent):
            if any(hop["unmappable_reason"] for hop in path):
                continue
            leaf = path[0]["source_column_id"]
            fields = facets.setdefault(job_id, {}).setdefault(
                dataset(terminal),
                {
                    "_producer": producer,
                    "_schemaURL": SCHEMA_URL,
                    "fields": {},
                },
            )["fields"]
            inputs = fields.setdefault(
                columns[terminal]["name"], {"inputFields": []}
            )["inputFields"]
            entry = _input_field(
                inputs, namespace, dataset(leaf), columns[leaf]["name"]
            )
            entry["transformations"].append(_transformation(path, columns))
    return facets


def _paths(job_id: str, chain: list[dict], persistent) -> list[list[dict]]:
    """Source-to-terminal hop lists, one per persistent source reached."""
    by_order: dict[int, list[dict]] = {}
    for hop in chain:
        by_order.setdefault(hop["chain_order"], []).append(hop)
    paths = []
    for hop in chain:
        if persistent(hop["source_column_id"]):
            paths.extend(_walk(job_id, hop, by_order, [hop], len(chain)))
    return paths


def _walk(job_id, hop, by_order, path, writers):
    """Append the hop whose source is this hop's target, down to order 1.

    A hop id carries the writing step's position when its target has
    several writers, so every position up to ``writers`` is tried.
    """
    order = hop["chain_order"]
    if order == 1:
        return [path]
    found = []
    for parent in by_order.get(order - 1, ()):
        produced = {
            hop_id(
                job_id,
                parent["source_column_id"],
                hop["source_column_id"],
                writer,
            )
            for writer in (None, *range(writers))
        }
        if hop["hop_id"] in produced:
            found.extend(
                _walk(job_id, parent, by_order, [*path, parent], writers)
            )
    return found


def _input_field(inputs, namespace, name, field) -> dict:
    for entry in inputs:
        if (entry["name"], entry["field"]) == (name, field):
            return entry
    entry = {
        "namespace": namespace,
        "name": name,
        "field": field,
        "transformations": [],
    }
    inputs.append(entry)
    return entry


def _transformation(path: list[dict], columns: dict) -> dict:
    """``path`` runs from the persistent source toward the terminal."""
    steps = " -> ".join(
        f"{hop['step_name']}: {hop['transformation_logic']}" for hop in path
    )
    transformation = {
        "type": "DIRECT",
        "description": steps,
        "masking": False,
    }
    if all(_is_identity(hop, columns) for hop in path):
        transformation["subtype"] = "IDENTITY"
    # `statementId` is the terminal hop's alone; an upstream hop's
    # Statement is not the one that produced this column.
    transformation.update(_statement_link(path[-1]))
    transformation["hopStatements"] = [
        {
            "step": h["step_name"],
            "logic": h["transformation_logic"],
            **_statement_link(h),
        }
        for h in path
    ]
    return transformation


def _statement_link(hop: dict) -> dict:
    """The hop's Statement, or why it has none."""
    if hop["statement_id"]:
        return {"statementId": hop["statement_id"]}
    if hop.get("no_statement_reason"):
        return {"noStatementReason": hop["no_statement_reason"]}
    return {}


def _is_identity(hop: dict, columns: dict) -> bool:
    logic = _QUALIFIER.sub("", hop["transformation_logic"].strip())
    return (
        logic.casefold() == columns[hop["source_column_id"]]["name"].casefold()
    )
