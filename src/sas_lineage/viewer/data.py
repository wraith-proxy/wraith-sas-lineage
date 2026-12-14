"""Shape OpenLineage JobEvents into the viewer's static data file."""

from __future__ import annotations

from collections import defaultdict, deque

MAX_DEPTH = 5

_ERROR = {
    "macro_unresolved",
    "dynamic_column_name",
    "remote_execution",
    "custom_transform_unmapped",
    "unresolved_libref",
}
_INFO = {"libref_alias"}


def severity(reason: str | None) -> str:
    """Viewer severity of a flag reason; unknown or missing is a warning."""
    if reason in _ERROR:
        return "error"
    if reason in _INFO:
        return "info"
    return "warning"


def _hop_statement(link: dict) -> dict:
    if "statementId" in link:
        return {"statement_id": link["statementId"]}
    if "noStatementReason" in link:
        return {"no_statement_reason": link["noStatementReason"]}
    return {}


class _Facets:
    """Collects flags and per-dataset field facts from the event facets."""

    def __init__(self) -> None:
        self.flags: dict[str, dict] = {}
        self.node_flags: dict[str, list[str]] = defaultdict(list)
        self.columns: dict[str, dict[str, dict]] = defaultdict(dict)
        self.statements: dict[str, dict] = {}
        self.flows: dict[str, list[str]] = defaultdict(list)

    def flag(self, flag_id: str, reason: str | None = None, **more) -> str:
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
        return self.columns[ds_id].setdefault(
            name,
            {
                "evidence": [],
                "flags": [],
                "inputs": [],
                "ordinal": None,
                "type": None,
            },
        )

    def job(self, event: dict) -> None:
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

    def described(self, ds: dict) -> None:
        """Take only the ordinals and types of a read table's fields."""
        wraith = ds.get("facets", {}).get("wraith_dataset", {})
        for name, info in wraith.get("fields", {}).items():
            field = self.field(f"ds:{ds['name']}", name)
            for key in ("ordinal", "type"):
                if info.get(key) is not None:
                    field[key] = info[key]

    def dataset(self, ds: dict, job_id: str) -> None:
        ds_id = f"ds:{ds['name']}"
        facets = ds.get("facets", {})
        wraith = facets.get("wraith_dataset", {})
        for f in wraith.get("flags", []):
            self.flag(f["id"], f["reason"], ref=f["ref"])
        for fid in wraith.get("flag_ids", []):
            self.node_flags[ds_id].append(self.flag(fid))
        for name, info in wraith.get("fields", {}).items():
            field = self.field(ds_id, name)
            field["evidence"] = sorted(
                set(field["evidence"]) | set(info["evidence"])
            )
            field["flags"] += [self.flag(f) for f in info["flag_ids"]]
            for key in ("ordinal", "type"):
                if info.get(key) is not None:
                    field[key] = info[key]
        lineage = facets.get("columnLineage", {}).get("fields", {})
        for name, info in lineage.items():
            field = self.field(ds_id, name)
            for src in info["inputFields"]:
                self.field(f"ds:{src['name']}", src["field"])
                for t in src["transformations"]:
                    field["inputs"].append(
                        {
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
                                {"step": h["step"], "logic": h["logic"]}
                                for h in t.get("hopStatements", [])
                            ],
                        }
                    )


def _reach(
    start: str, adjacency: dict[str, list[str]], max_depth: int
) -> list[list]:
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


def build_viewer_data(events: list[dict], max_depth: int = MAX_DEPTH) -> dict:
    """Return nodes, edges, a search index and per-node reach lists.

    Reach lists hold [node id, hops] up to max_depth each way, so the page
    only filters by the chosen depth.
    """
    nodes: dict[str, dict] = {}
    edges: set[tuple[str, str]] = set()
    facets = _Facets()
    for event in events:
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
        sorted(nodes),
        key=lambda n: len(reach[n]["up"]) + len(reach[n]["down"]),
        default=None,
    )
    for node_id, flag_ids in facets.node_flags.items():
        nodes[node_id]["flag_ids"] = sorted(set(flag_ids))
    return {
        "flags": facets.flags,
        "flows": {n: sorted(set(j)) for n, j in sorted(facets.flows.items())},
        "statements": facets.statements,
        "columns": facets.columns,
        "nodes": sorted(nodes.values(), key=lambda n: n["id"]),
        "edges": [list(e) for e in sorted(edges)],
        "search": search,
        "reach": reach,
        "default_focus": default,
    }
