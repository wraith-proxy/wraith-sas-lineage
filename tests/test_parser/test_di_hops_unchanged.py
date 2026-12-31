"""DI-generated blocks keep today's extractors: their hops and table edges
are exactly what they were before hand-written code got its own reader.
The snapshot was taken from the code as it stood before that reader."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main

TESTS = Path(__file__).parents[1]
SNAPSHOT = json.loads(
    (Path(__file__).parent / "snapshots" / "di_hops.json").read_text()
)
BUS = TESTS / "fixtures" / "bus"
USER_JOB = "ODS_JOURNEY"
CASES = {
    "bus": [
        "--code-dir",
        str(BUS / "jobs"),
        "--log-dir",
        str(BUS / "logs"),
        "--metadata-run",
        str(next((BUS / "metadata_run").iterdir())),
        "--flow-inventory",
        str(BUS / "flow_inventory/flow_inventory.csv"),
        "--estate",
        "bus",
    ],
    "bus_code_only": [
        "--code-dir",
        str(BUS / "jobs"),
        "--estate",
        "bus",
    ],
    "di": [
        "--code-dir",
        str(TESTS / "test_parser/fixtures/di"),
        "--estate",
        "x",
    ],
}


def normalised(p: dict) -> dict:
    tables = {t["id"]: t for t in p["tables"]}
    columns = {c["id"]: c for c in p["columns"]}
    jobs = {j["id"]: j["name"] for j in p["jobs"]}

    def col(i):
        c = columns[i]
        t = tables[c["table_id"]]
        return f"{t['libref']}.{t['name']}.{c['name']}"

    hops = sorted(
        [
            jobs[h["job_id"]],
            h["step_name"],
            col(h["mart_column_id"]),
            col(h["source_column_id"]),
            h["step_type"],
            h["evidence"],
            h["transformation_logic"],
            h.get("no_statement_reason"),
            h.get("statement_id") is not None,
        ]
        for h in p["lineage_chain"]
    )
    edges = sorted(
        [
            jobs[e["job_id"]],
            e["step_name"],
            tables[e["source_table_id"]]["name"],
            tables[e["target_table_id"]]["name"],
        ]
        for e in p["table_lineage"]
    )
    return {"hops": hops, "table_lineage": edges}


def without_user_job(found: dict) -> dict:
    """ODS_JOURNEY holds a user-written step: its hops, and the chains
    stitched through them, are the user reader's."""
    return {
        key: [row for row in rows if row[0] != USER_JOB]
        for key, rows in found.items()
    }


@pytest.mark.parametrize("case", sorted(CASES))
def test_di_hops_are_unchanged(case, tmp_path):
    out, report = tmp_path / "p.json", tmp_path / "r.json"
    result = CliRunner().invoke(
        main,
        [*CASES[case], "--output", str(out), "--report", str(report)],
    )
    assert result.exit_code == 0, result.output
    got = normalised(json.loads(out.read_text()))
    assert without_user_job(got) == without_user_job(SNAPSHOT[case])
