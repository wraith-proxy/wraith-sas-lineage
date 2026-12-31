"""Intended-vs-executed diff: compare static-parse lineage against the log.

Edges parsed from code or DI metadata are the *intended* lineage; edges
the MPRINT log confirmed (or revealed) are the *executed* lineage. The
gap between them is where an estate lies to you.

Output: lineage_diff.json
"""

from __future__ import annotations

import json
from pathlib import Path

from sas_lineage.flag_refs import parse_ref
from sas_lineage.temporary import permanent_only

_EXECUTED = "log_confirmed"
_LOG_ONLY_MARK = "log-only edge"


def _slim(edge: dict) -> dict:
    """Trims an edge to the fields the diff report shows.

    Keeps each entry in the report small while retaining the identifiers needed
    to trace it back to its hop and job.

    Args:
        edge: A lineage edge from the permanent provenance chain.

    Returns:
        The edge's identifiers, step name, job ID and evidence, with evidence
        None when absent.
    """
    return {
        "id": edge["id"],
        "hop_id": edge["hop_id"],
        "mart_column_id": edge["mart_column_id"],
        "source_column_id": edge["source_column_id"],
        "step_name": edge["step_name"],
        "job_id": edge["job_id"],
        "evidence": edge.get("evidence"),
    }


def generate_diff_report(provenance: dict, output_path: Path) -> dict:
    """Writes a diff of intended versus executed lineage edges.

    Only permanent lineage chains are compared. An edge counts as executed when
    its evidence or confirmations show execution, and as unattributed when it
    has no evidence. Executed edges whose hop comes from hand-written code seen
    only in the run log are reported as executed but not intended.

    Args:
        provenance: The provenance dict holding the lineage chains and their
            flags.
        output_path: The file the diff is written to as JSON.

    Returns:
        The diff dict, with summary counts and the intended-not-executed and
        executed-not-intended edge lists.
    """
    chains = permanent_only(provenance)["lineage_chain"]
    log_only_ids = {
        parsed.id
        for f in provenance.get("flags", [])
        if f.get("reason") == "hand_written_code"
        and _LOG_ONLY_MARK in f.get("context", "")
        and (parsed := parse_ref(f["ref_id"])).kind == "edge"
    }

    intended_not_executed = []
    executed = []
    unattributed = []
    for edge in chains:
        evidence = edge.get("evidence")
        if evidence == _EXECUTED or _EXECUTED in edge.get("confirmed_by", []):
            executed.append(edge)
        elif evidence is None:
            unattributed.append(edge)
        else:
            intended_not_executed.append(edge)

    executed_not_intended = [
        e for e in executed if e["hop_id"] in log_only_ids
    ]

    diff = {
        "summary": {
            "edges": len(chains),
            "executed": len(executed),
            "intended_not_executed": len(intended_not_executed),
            "executed_not_intended": len(executed_not_intended),
            "unattributed": len(unattributed),
        },
        "intended_not_executed": [_slim(e) for e in intended_not_executed],
        "executed_not_intended": [_slim(e) for e in executed_not_intended],
    }
    output_path.write_text(json.dumps(diff, indent=2))
    return diff
