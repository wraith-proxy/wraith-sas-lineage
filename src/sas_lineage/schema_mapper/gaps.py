"""Gaps report missing owners, domains, quality rules and flagged columns.

It also reports skipped rows of the manual CSVs.

Output: mapping_gaps.json
"""

from __future__ import annotations

import json
from pathlib import Path


def generate_gaps_report(
    provenance: dict,
    output_path: Path,
    unplaced_rules: list[dict],
    skipped_owners: list[dict],
    skipped_rules: list[dict],
) -> dict:
    """Write the gaps report to a JSON file.

    Quality rules that no contract carries are listed as unmapped, since only
    the writer of the contracts can tell which those are. The skipped rows are
    those of the manual CSVs that gave nothing.

    Args:
        provenance: Provenance data with the tables, jobs and flags to report
            on.
        output_path: File the JSON report is written to.
        unplaced_rules: Quality rules that no contract carries.
        skipped_owners: Rows of the manual owners CSV that gave nothing.
        skipped_rules: Rows of the manual quality rules CSV that gave nothing.

    Returns:
        The gaps report that was written, as a dict.
    """
    gaps: dict = {
        "missing_owner": [],
        "missing_domain": [],
        "flagged_columns": [],
        "tables_without_grain": [
            {
                "table_id": t["id"],
                "table": f"{t['libref']}.{t['name']}",
                "reason": t["grain_doubt"],
            }
            for t in provenance.get("tables", [])
            if t.get("grain_doubt")
        ],
        "unmapped_quality_rules": [],
        "skipped_owners": skipped_owners,
        "skipped_quality_rules": skipped_rules,
    }

    for job in provenance.get("jobs", []):
        if not job.get("owner"):
            gaps["missing_owner"].append(
                {"job_id": job["id"], "job_name": job["name"]}
            )
        if not job.get("domain"):
            gaps["missing_domain"].append(
                {"job_id": job["id"], "job_name": job["name"]}
            )

    for flag in provenance.get("flags", []):
        gaps["flagged_columns"].append(
            {
                "ref_id": flag["ref_id"],
                "reason": flag["reason"],
                "context": flag["context"],
            }
        )

    for rule in unplaced_rules:
        gaps["unmapped_quality_rules"].append(
            {
                "rule_id": rule["id"],
                "rule_name": rule["rule_name"],
                "job_id": rule["job_id"],
                "column_id": rule.get("applies_to_column_id"),
            }
        )

    output_path.write_text(json.dumps(gaps, indent=2))
    return gaps
