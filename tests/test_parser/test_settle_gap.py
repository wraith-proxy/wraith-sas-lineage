"""The demonstration of the settle-gap skill, run as written (#241).

tests/fixtures/settle_gap/TRIAL.md tells it. The yes and no in the answers
file are invented.
"""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from sas_lineage.parser import report_tables
from sas_lineage.parser.cli import main

FIXTURES = Path(__file__).parents[1] / "fixtures"
CODE = FIXTURES / "borrowed" / "sas-lexer"
ANSWERS = FIXTURES / "settle_gap" / "gap_answers.json"


def _run(folder: Path) -> tuple[dict, dict[str, str]]:
    """The document, and the state of each answer by its table."""
    args = ["--code-dir", str(CODE), "--output", str(folder / "p.json")]
    args += ["--report", str(folder / "r.json")]
    args += ["--gap-answers", str(ANSWERS)]
    result = CliRunner().invoke(main, args)
    assert result.exit_code == 0, result.output
    report = json.loads((folder / "r.json").read_text())
    return (
        json.loads((folder / "p.json").read_text()),
        {a["table"]: a["state"] for a in report["gap_answers"]},
    )


def _column_of_names(document: dict) -> dict:
    """The one column of WORK.NAMES."""
    (names,) = [
        t["id"] for t in document["tables"] if t["name"].upper() == "NAMES"
    ]
    (column,) = [c for c in document["columns"] if c["table_id"] == names]
    return column


def _job(document: dict) -> str:
    (job,) = [
        j["id"] for j in document["jobs"] if j["name"] == "random_projections"
    ]
    return job


def _gap_contexts(document: dict) -> dict[str, str]:
    tables = {t["id"]: t["name"].upper() for t in document["tables"]}
    return {tables[g["table_id"]]: g["context"] for g in document["gaps"]}


def test_without_the_rule_the_answers_settle_the_gaps(
    tmp_path: Path, monkeypatch
):
    monkeypatch.delitem(report_tables._READERS, "CONTENTS")

    document, states = _run(tmp_path)

    assert states == {
        "WORK.NAMES": "applied",
        "WORK.RANDOM_FEATURES": "rejected",
    }
    gaps = _gap_contexts(document)
    assert set(gaps) == {"RANDOM_FEATURES"}
    assert "turned down on 2026-12-22" in gaps["RANDOM_FEATURES"]
    name = _column_of_names(document)
    assert name["name"].lower() == "name"
    assert name["person_confirmed_in"] == [_job(document)]


def test_with_the_rule_the_accepted_answer_is_not_needed(tmp_path: Path):
    document, states = _run(tmp_path)

    assert states == {
        "WORK.NAMES": "not_needed",
        "WORK.RANDOM_FEATURES": "rejected",
    }
    assert set(_gap_contexts(document)) == {"RANDOM_FEATURES"}
    name = _column_of_names(document)
    assert name["generated_in"] == [_job(document)]
    assert not name.get("person_confirmed_in")
