"""Shape OpenLineage JobEvents into the viewer's static data file."""

from __future__ import annotations

from collections import defaultdict, deque

from sas_lineage.temporary import is_temporary
from sas_lineage.viewer.working import WorkTrails

MAX_DEPTH = 5

_ERROR = {
    "macro_unresolved",
    "dynamic_column_name",
    "remote_execution",
    "custom_transform_unmapped",
    "unresolved_libref",
}
_INFO = {"libref_alias"}
# Taken from a table's facet; a fact nothing states has no key.
_FIELD_FACTS = (
    "ordinal",
    "type",
    "format",
    "format_evidence",
    "length",
    "length_evidence",
    "kind",
    "kind_evidence",
    "label",
    "label_evidence",
    "nullable",
    "primary_key_position",
    "stated_by_job",
    "family",
)


def severity(reason: str | None) -> str:
    """Viewer severity of a flag reason.

    Unknown or missing reasons count as warnings.

    Args:
        reason: the flag's reason, or None when it has none

    Returns:
        The level the viewer shows: error, info or warning.
    """
    if reason in _ERROR:
        return "error"
    if reason in _INFO:
        return "info"
    return "warning"


def _hop_statement(link: dict) -> dict:
    """Pick the statement or reason a hop lacks one.

    Args:
        link: one hop link from the column lineage

    Returns:
        The statement_id or no_statement_reason key, or an empty dict when
        neither is set.
    """
    if "statementId" in link:
        return {"statement_id": link["statementId"]}
    if "noStatementReason" in link:
        return {"no_statement_reason": link["noStatementReason"]}
    return {}


def _path_step(link: dict) -> dict:
    """Turn one hop link into one step of a lineage path.

    Keeps the logic, whether a person confirmed it, and the statement chain
    when present.

    Args:
        link: one hop link from the column lineage

    Returns:
        A dict with the step and logic, plus confirmed and statement_chain when
        set.
    """
    step = {"step": link["step"], "logic": link["logic"]}
    if link.get("confirmedByPerson"):
        step["confirmed"] = True
    if "statementChain" in link:
        step["statement_chain"] = link["statementChain"]
    return step


class _Facets:
    """Collects flags and per-dataset field facts from the event facets."""

    def __init__(self) -> None:
        """Create empty collections for the viewer's facets."""
        self.flags: dict[str, dict] = {}
        self.node_flags: dict[str, list[str]] = defaultdict(list)
        self.columns: dict[str, dict[str, dict]] = defaultdict(dict)
        self.statements: dict[str, dict] = {}
        self.flows: dict[str, list[str]] = defaultdict(list)
        self.gaps: dict[str, dict] = {}
        self.node_gaps: dict[str, list[str]] = defaultdict(list)

    def work(self, trails: WorkTrails) -> None:
        """Attach temporary-table Gaps to the fields showing them.

        Args:
            trails: the working trails whose Gaps are placed
        """
        for name in trails.shared:
            self.node_gaps.pop(f"ds:{name}", None)
        for gap_id, table in trails.gap_tables.items():
            if gap_id in self.gaps:
                self.gaps[gap_id]["table"] = table
        for gap_id, table, column in trails.gaps:
            if gap_id not in self.gaps:
                continue
            if column is None:
                found = self.node_gaps[f"ds:{table}"]
            else:
                found = self.field(f"ds:{table}", column)["gaps"]
            if gap_id not in found:
                found.append(gap_id)

    def flag(
        self, flag_id: str, reason: str | None = None, **more: str
    ) -> str:
        """Record a flag once, keeping a known reason.

        A later call that brings a reason fills in a flag stored without one.

        Args:
            flag_id: the id of the flag
            reason: why the flag was raised, or None
            **more: extra fields such as ref or context

        Returns:
            The flag id, for use in field and node lists.
        """
        known = self.flags.get(flag_id)
        if known is None or (reason and not known["reason"]):
            self.flags[flag_id] = {
                "id": flag_id,
                "reason": reason,
                "severity": severity(reason),
                **more,
            }
        return flag_id

    def field(self, ds_id: str, name: str) -> dict:
        """Get or create a column's record on a dataset.

        Args:
            ds_id: the node id of the dataset
            name: the column name

        Returns:
            The column's record, created empty if it is new.
        """
        return self.columns[ds_id].setdefault(
            name,
            {
                "evidence": [],
                "flags": [],
                "inputs": [],
                "gaps": [],
                "generated": False,
                "ordinal": None,
                "type": None,
            },
        )

    def job(self, event: dict) -> None:
        """Record a job's flows, flags, statements and Gaps.

        Args:
            event: one extract event, with the job's facets
        """
        facet = event["job"].get("facets", {}).get("wraith_job", {})
        node = f"job:{event['job']['name']}"
        for name in facet.get("flow_names", []):
            self.flows[name].append(node)
        for f in facet.get("flags", []):
            self.flag(f["id"], f["reason"], ref=f["ref"])
            self.node_flags[node].append(f["id"])
        for s in (
            event["job"]
            .get("facets", {})
            .get("wraith_statements", {})
            .get("statements", [])
        ):
            self.statements[s["id"]] = {
                k: v for k, v in s.items() if k != "id"
            }

        for g in (
            event["job"]
            .get("facets", {})
            .get("wraith_gaps", {})
            .get("gaps", [])
        ):
            self.gap(g, node)

    def gap(self, gap: dict, job_id: str) -> None:
        """Record a Gap once and link it to what it breaks.

        Its id goes on each column whose trail it breaks, or on the table when
        no column of it is known.

        Args:
            gap: the Gap as the job's facet gives it
            job_id: the node id of the job that reports the Gap
        """
        self.gaps[gap["id"]] = {
            k: v for k, v in gap.items() if k not in ("id", "breaks")
        } | {
            "job": job_id,
            "source_tables": [f"ds:{t}" for t in gap["source_tables"]],
        }
        for broken in gap["breaks"]:
            field = self.field(f"ds:{broken['table']}", broken["column"])
            field["gaps"].append(gap["id"])
        if gap["column"] is None and not is_temporary(
            gap["table"].partition(".")[0]
        ):
            self.node_gaps[f"ds:{gap['table']}"].append(gap["id"])

    def described(self, ds: dict) -> None:
        """Take a read table's field facts, not its lineage.

        Args:
            ds: a dataset the job reads, with its facets
        """
        wraith = ds.get("facets", {}).get("wraith_dataset", {})
        for name, info in wraith.get("fields", {}).items():
            field = self.field(f"ds:{ds['name']}", name)
            for key in _FIELD_FACTS:
                if info.get(key) is not None:
                    field[key] = info[key]

    def dataset(self, ds: dict, job_id: str) -> None:
        """Record a written dataset's fields, lineage and flags.

        Args:
            ds: a dataset the job writes, with its facets
            job_id: the node id of the job that writes it
        """
        ds_id = f"ds:{ds['name']}"
        facets = ds.get("facets", {})
        wraith = facets.get("wraith_dataset", {})
        for f in wraith.get("flags", []):
            more = {k: f[k] for k in ("ref", "context") if k in f}
            self.flag(f["id"], f["reason"], **more)
        for fid in wraith.get("flag_ids", []):
            self.node_flags[ds_id].append(self.flag(fid))
        for name, info in wraith.get("fields", {}).items():
            field = self.field(ds_id, name)
            field["evidence"] = sorted(
                set(field["evidence"]) | set(info["evidence"])
            )
            field["flags"] += [self.flag(f) for f in info["flag_ids"]]
            field["generated"] |= info.get("generated", False)
            if info.get("generated"):
                # Which writer it is, when a table has several.
                field.setdefault("made_in", []).append(job_id)
            if info.get("confirmed_by_person"):
                field["confirmed_by_person"] = True
            for key in _FIELD_FACTS:
                if info.get(key) is not None:
                    field[key] = info[key]
        lineage = facets.get("columnLineage", {}).get("fields", {})
        for name, info in lineage.items():
            field = self.field(ds_id, name)
            for src in info["inputFields"]:
                self.field(f"ds:{src['name']}", src["field"])
                for t in src["transformations"]:
                    # A list of hops, not one path.
                    merged = (
                        {"paths_merged": True} if t.get("pathsMerged") else {}
                    )
                    field["inputs"].append(
                        merged
                        | {
                            "ds": f"ds:{src['name']}",
                            "field": src["field"],
                            "job": job_id,
                            "subtype": t.get("subtype"),
                            "statement_id": t.get("statementId"),
                            "no_statement_reason": t.get("noStatementReason"),
                            "hop_statements": [
                                _hop_statement(h)
                                for h in t.get("hopStatements", [])
                            ],
                            "path": [
                                _path_step(h)
                                for h in t.get("hopStatements", [])
                            ],
                        }
                    )


def _reach(
    start: str, adjacency: dict[str, list[str]], max_depth: int
) -> list[list]:
    """Breadth-first list of nodes reached within max_depth.

    Each node is listed once, at the fewest hops from the start.

    Args:
        start: the node to walk from
        adjacency: the next nodes for each node
        max_depth: the furthest number of hops to walk

    Returns:
        A [node id, hops] pair for each node first reached.
    """
    seen = {start}
    rows: list[list] = []
    queue = deque([(start, 0)])
    while queue:
        node, depth = queue.popleft()
        if depth == max_depth:
            continue
        for nxt in adjacency[node]:
            if nxt not in seen:
                seen.add(nxt)
                rows.append([nxt, depth + 1])
                queue.append((nxt, depth + 1))
    return rows


def build_viewer_data(
    events: list[dict],
    max_depth: int = MAX_DEPTH,
    provenance: dict | None = None,
) -> dict:
    """Build nodes, edges, search index and reach lists.

    Reach lists hold [node id, hops] up to max_depth each way, so the page only
    filters by the chosen depth. With the provenance the events came from, the
    trails ending in temporary tables are added and marked.

    Args:
        events: extract events, one per job run
        max_depth: the furthest number of hops each way that reach lists keep
        provenance: the provenance the events came from, or None

    Returns:
        A dict with flags, gaps, flows, statements, columns, nodes, edges,
        search, reach and default_focus.
    """
    trails = WorkTrails(provenance) if provenance else None
    nodes: dict[str, dict] = {}
    edges: set[tuple[str, str]] = set()
    facets = _Facets()
    for event in [*events, *(trails.events if trails else ())]:
        job = f"job:{event['job']['name']}"
        facets.job(event)
        nodes[job] = {"id": job, "kind": "job", "name": event["job"]["name"]}
        for side, ds_list in (
            ("in", event.get("inputs", [])),
            ("out", event.get("outputs", [])),
        ):
            for ds in ds_list:
                ds_id = f"ds:{ds['name']}"
                nodes[ds_id] = {
                    "id": ds_id,
                    "kind": "dataset",
                    "name": ds["name"],
                }
                edges.add((ds_id, job) if side == "in" else (job, ds_id))
                if side == "out":
                    facets.dataset(ds, job)
                else:
                    facets.described(ds)

    for event in events:
        for ds in (*event.get("inputs", []), *event.get("outputs", [])):
            if ds.get("facets", {}).get("wraith_dataset", {}).get("exported"):
                nodes[f"ds:{ds['name']}"]["exported"] = True

    temporary = set()
    if trails:
        facets.work(trails)
        temporary = {f"ds:{name}" for name in trails.names}

    # A table only an unread macro names is in no event: the macro may read
    # or write it, so it stands alone, with its Gap on it.
    for ds_id in facets.node_gaps:
        name = ds_id.removeprefix("ds:")
        nodes.setdefault(ds_id, {"id": ds_id, "kind": "dataset", "name": name})

    # A temporary table only a Gap is on is in no event either.
    for ds_id in temporary:
        name = ds_id.removeprefix("ds:")
        nodes.setdefault(ds_id, {"id": ds_id, "kind": "dataset", "name": name})
        nodes[ds_id]["temporary"] = True

    down: dict[str, list[str]] = defaultdict(list)
    up: dict[str, list[str]] = defaultdict(list)
    for src, dst in sorted(edges):
        down[src].append(dst)
        up[dst].append(src)

    reach = {
        node: {
            "up": _reach(node, up, max_depth),
            "down": _reach(node, down, max_depth),
        }
        for node in nodes
    }
    search = sorted(
        (
            {"id": n["id"], "name": n["name"], "kind": n["kind"]}
            for n in nodes.values()
        ),
        key=lambda s: (s["name"], s["id"]),
    )
    default = max(
        sorted(nodes.keys() - temporary),
        key=lambda n: len(reach[n]["up"]) + len(reach[n]["down"]),
        default=None,
    )
    for node_id, flag_ids in facets.node_flags.items():
        nodes[node_id]["flag_ids"] = sorted(set(flag_ids))
    for node_id, gap_ids in facets.node_gaps.items():
        nodes[node_id]["gap_ids"] = gap_ids
    return {
        "flags": facets.flags,
        "gaps": facets.gaps,
        "flows": {n: sorted(set(j)) for n, j in sorted(facets.flows.items())},
        "statements": facets.statements,
        "columns": facets.columns,
        "nodes": sorted(nodes.values(), key=lambda n: n["id"]),
        "edges": [list(e) for e in sorted(edges)],
        "search": search,
        "reach": reach,
        "default_focus": default,
    }
