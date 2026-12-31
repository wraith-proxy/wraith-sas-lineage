"""The OpenLineage ``columnLineage`` output-dataset facet (spec 68 §5)."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator

SCHEMA_URL = (
    "https://openlineage.io/spec/facets/1-2-0/"
    "ColumnLineageDatasetFacet.json#/$defs/ColumnLineageDatasetFacet"
)
# A hop with one of these is still traced: it is one of several
# candidates, or its column has a disputed number of writing steps.
_STILL_TRACED = (None, "multi_source", "step_count_mismatch")
# A column fed by two columns that feed each other doubles its paths with
# each step, so a source with more paths than this is listed hop by hop.
_MAX_PATHS = 8
_QUALIFIER = re.compile(r"^(?:\w+\.\w+\.|\w+\.)(?=\w+$)")


def build_facets(
    provenance: dict, namespace: str, producer: str
) -> dict[str, dict[str, dict]]:
    """Builds the columnLineage facet for each output dataset of each job.

    Each lineage chain ends at a column of a kept table. Its routes from
    the persistent source columns are grouped by job and then by the
    dataset that holds the column they end at.

    Args:
        provenance: The provenance document, with its tables, columns and
            lineage_chain rows.
        namespace: The OpenLineage namespace of the input datasets.
        producer: The producer URI written into each facet.

    Returns:
        The facets, by job id and then by output dataset name.
    """
    tables = {t["id"]: t for t in provenance["tables"]}
    columns = {c["id"]: c for c in provenance["columns"]}

    def persistent(col_id: str) -> bool:
        """Tells whether a column sits in a table that is kept.

        Args:
            col_id: The id of the column.

        Returns:
            True when its table is not an intermediate one.
        """
        return not tables[columns[col_id]["table_id"]]["is_intermediate"]

    def dataset(col_id: str) -> str:
        """Names the dataset that holds a column.

        Args:
            col_id: The id of the column.

        Returns:
            The libref and the table name, joined by a dot.
        """
        table = tables[columns[col_id]["table_id"]]
        return f"{table['libref']}.{table['name']}"

    rows: dict[tuple[str, str], list[dict]] = {}
    for row in provenance["lineage_chain"]:
        rows.setdefault((row["job_id"], row["mart_column_id"]), []).append(row)

    facets: dict[str, dict[str, dict]] = {}
    for (job_id, terminal), chain in rows.items():
        if not persistent(terminal):
            continue
        for leaf, path, merged in _routes(chain, persistent):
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
            entry["transformations"].append(
                _transformation(path, columns, merged)
            )
    return facets


def _routes(
    chain: list[dict], persistent: Callable[[str], bool]
) -> Iterator[tuple[str, list[dict], bool]]:
    """Lists the routes to the terminal for each persistent source of a chain.

    Each path to the terminal is listed. Past `_MAX_PATHS` of them, every
    hop on any of them is listed once (``merged``), in one entry for each
    Statement the last hop has. Hops run from the source toward the
    terminal.

    Only counting and reachability, each hop once, happen before the choice:
    the paths themselves are walked only when there are few.

    Args:
        chain: The lineage rows of one job that end at one terminal column.
        persistent: Tells whether a column sits in a table that is kept.

    Yields:
        The id of a persistent source column, the hops from it toward the
        terminal, and whether those hops are merged over many paths.
    """
    hops = [h for h in chain if h["unmappable_reason"] in _STILL_TRACED]
    parents = _parents(hops)
    # The hops no other hop reads are the last writes of the column.
    read = {hop for row in chain for hop in row["fed_by"]}
    last = [hop["hop_id"] not in read for hop in hops]
    count = [0] * len(hops)
    # The Statements of the last hops that each hop leads to.
    ends: list[dict] = [{} for _ in hops]
    for i in sorted(range(len(hops)), key=lambda i: hops[i]["chain_order"]):
        if last[i]:
            count[i] = 1
            ends[i] = {tuple(_statement_link(hops[i]).items()): None}
        for p in parents[i]:
            count[i] += count[p]
            ends[i].update(ends[p])
    # A hop from a kept column may name writes that are not in this chain.
    here = {row["hop_id"] for row in chain}
    leaves: dict[str, list[int]] = {}
    for i, hop in enumerate(hops):
        source = hop["source_column_id"]
        if count[i] and persistent(source) and here.isdisjoint(hop["fed_by"]):
            leaves.setdefault(source, []).append(i)
    for source, first in leaves.items():
        if sum(count[i] for i in first) <= _MAX_PATHS:
            for i in first:
                for path in _walk(i, hops, parents, count):
                    yield source, path, False
            continue
        reached = dict.fromkeys(first)
        stack = list(first)
        while stack:
            for p in parents[stack.pop()]:
                if count[p] and p not in reached:
                    reached[p] = None
                    stack.append(p)
        ordered = sorted(reached, key=lambda i: (-hops[i]["chain_order"], i))
        for link in {link: None for i in first for link in ends[i]}:
            yield source, [hops[i] for i in ordered if link in ends[i]], True


def _parents(hops: list[dict]) -> list[list[int]]:
    """Finds, for each hop, the hops it feeds.

    Args:
        hops: The hops of one chain.

    Returns:
        For each hop, the indexes of the hops it feeds.
    """
    at = {hop["hop_id"]: i for i, hop in enumerate(hops)}
    parents: list[list[int]] = [[] for _ in hops]
    for i, hop in enumerate(hops):
        for earlier in hop["fed_by"]:
            p = at.get(earlier)
            # Not so where writes feed each other in a circle.
            if p is not None and hops[p]["chain_order"] > hop["chain_order"]:
                parents[p].append(i)
    return parents


def _walk(
    i: int,
    hops: list[dict],
    parents: list[list[int]],
    count: list[int],
) -> Iterator[list[dict]]:
    """Walks every path from one hop to a last hop.

    Args:
        i: The index of the hop to start from.
        hops: The hops of one chain.
        parents: For each hop, the indexes of the hops it feeds.
        count: For each hop, how many paths lead from it to a last hop.

    Yields:
        Each path, as the hops from the start hop onward.
    """
    if not parents[i]:
        yield [hops[i]]
        return
    for p in sorted(parents[i]):
        if count[p]:
            for path in _walk(p, hops, parents, count):
                yield [hops[i], *path]


def _input_field(
    inputs: list[dict], namespace: str, name: str, field: str
) -> dict:
    """Finds the input field entry for a source column, or adds it.

    Args:
        inputs: The input field entries of one output column so far.
        namespace: The OpenLineage namespace of the input dataset.
        name: The name of the input dataset.
        field: The name of the source column.

    Returns:
        The entry for that dataset and column, which is new when it was
        not in `inputs`.
    """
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


def _transformation(path: list[dict], columns: dict, merged: bool) -> dict:
    """Builds the transformation facet for one route to a column.

    Args:
        path: The hops from the persistent source toward the terminal. When
            `merged`, these are the hops of many paths, not of one path.
        columns: The columns of the provenance, by id.
        merged: Whether `path` is merged over many paths.

    Returns:
        The DIRECT transformation, with its description, its Statement link
        and each hop's own link.
    """
    links = [
        {
            "step": h["step_name"],
            "logic": h["transformation_logic"],
            **_statement_link(h),
            **(
                {"confirmedByPerson": True}
                if h.get("evidence") == "person_confirmed"
                else {}
            ),
        }
        | (
            {"statementChain": h["statement_chain"]}
            if h.get("statement_chain")
            else {}
        )
        for h in path
    ]
    if merged:
        # Said once each, where it is nearest the terminal.
        unique = {repr(link): link for link in reversed(links)}
        links = list(reversed(unique.values()))
    steps = (" | " if merged else " -> ").join(
        f"{link['step']}: {link['logic']}" for link in links
    )
    if merged:
        steps = f"many paths, each hop once: {steps}"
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
    transformation["hopStatements"] = links
    if merged:
        transformation["pathsMerged"] = True
    return transformation


def _statement_link(hop: dict) -> dict:
    """Links a hop to its Statement, or says why it has none.

    Args:
        hop: One hop of the lineage chain.

    Returns:
        The statement id when the hop has one, else the reason it has
        none, else an empty dict.
    """
    if hop["statement_id"]:
        return {"statementId": hop["statement_id"]}
    if hop.get("no_statement_reason"):
        return {"noStatementReason": hop["no_statement_reason"]}
    return {}


def _is_identity(hop: dict, columns: dict) -> bool:
    """Tells whether a hop passes its source column on unchanged.

    Args:
        hop: One hop of the lineage chain.
        columns: The columns of the provenance, by id.

    Returns:
        True for a plain copy, or for a transformation logic that is only the
        source column's name, with any table qualifier removed.
    """
    if hop.get("plain_copy"):
        return True
    logic = _QUALIFIER.sub("", hop["transformation_logic"].strip())
    return (
        logic.casefold() == columns[hop["source_column_id"]]["name"].casefold()
    )
