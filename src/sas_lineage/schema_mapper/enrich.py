"""Manual Tool 2 inputs: owner/domain and the quality-rule parameters table.

Both are CSV, keyed by job name (the clean, readable form the plan calls for).
Neither overwrites parser output. They add the human-supplied facts the parser
cannot know. Both loaders return what the file gives, then the rows that give
nothing and why, for the gaps report.

  owners.csv   : job,owner,domain
  params.csv   : job,rule_name,rule_definition,column_id   (column_id optional)
"""

from __future__ import annotations

import csv
from pathlib import Path

from sas_lineage.ids import quality_rule_id as make_qr_id


def load_owners(
    path: Path, jobs: list[dict]
) -> tuple[dict[str, dict[str, str | None]], list[dict]]:
    """Maps known jobs to owner and domain from a CSV.

    Rows naming a job that is not in jobs are returned as skipped rows with the
    reason, so the caller can report them instead of losing them.

    Args:
        path: CSV file with job, owner and domain columns.
        jobs: Job dicts, each with a name key.

    Returns:
        Owners keyed by job name, and the CSV rows naming unknown or missing
        jobs.
    """
    known = {j["name"] for j in jobs}
    owners: dict[str, dict[str, str | None]] = {}
    skipped: list[dict] = []
    for row in _rows(path, ("job", "owner", "domain")):
        job = row["job"]
        facts = {"owner": row["owner"], "domain": row["domain"]}
        if job in known:
            owners[job] = facts
        else:
            skipped.append(
                {"job_name": job, **facts, "reason": _no_job_reason(job)}
            )
    return owners, skipped


def load_quality_rules(
    path: Path, jobs: list[dict]
) -> tuple[list[dict], list[dict]]:
    """Builds quality rule dicts keyed to jobs from a CSV.

    Each rule gets its ID from its job, rule name and column. Rows with no rule
    name, or naming an unknown or missing job, are skipped and returned with
    the reason.

    Args:
        path: CSV file with job, rule name, rule definition and column ID
            columns.
        jobs: Job dicts, each with name and id keys.

    Returns:
        Rule dicts, and the skipped rows with the reason each was skipped.
    """
    job_id_by_name = {j["name"]: j["id"] for j in jobs}
    rules: list[dict] = []
    skipped: list[dict] = []
    for row in _rows(
        path, ("job", "rule_name", "rule_definition", "column_id")
    ):
        job_id = job_id_by_name.get(row["job"])
        rule_name, column_id = row["rule_name"], row["column_id"]
        if not job_id or not rule_name:
            skipped.append(
                {
                    "job_name": row["job"],
                    "rule_name": rule_name,
                    "column_id": column_id,
                    "reason": (
                        "no rule name"
                        if job_id
                        else _no_job_reason(row["job"])
                    ),
                }
            )
            continue
        rules.append(
            {
                "id": make_qr_id(job_id, rule_name, column_id),
                "job_id": job_id,
                "rule_name": rule_name,
                "rule_definition": row["rule_definition"] or "",
                "applies_to_column_id": column_id,
            }
        )
    return rules, skipped


def _no_job_reason(job_name: str | None) -> str:
    """Gives the reason a CSV row's job could not be matched.

    Args:
        job_name: Job name from a CSV row, or None if the cell was empty.

    Returns:
        'no job name' when the job is empty, otherwise 'unknown job'.
    """
    return "unknown job" if job_name else "no job name"


def _rows(path: Path, names: tuple[str, ...]) -> list[dict[str, str | None]]:
    """Reads the named CSV cells of each row, skipping blank rows.

    Cells are stripped, and empty cells become None. Rows with nothing in any
    cell are dropped, as a spreadsheet export can end with them. The file is
    read as UTF-8, and a byte order mark is tolerated.

    Args:
        path: CSV file to read.
        names: Column names to keep from each row.

    Returns:
        One dict per non-blank row, keyed by name, with None for empty cells.
    """
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return [
            {name: (row.get(name) or "").strip() or None for name in names}
            for row in csv.DictReader(fh)
            if any(str(cell or "").strip() for cell in row.values())
        ]
