"""sas-parse --excel on the pizza estate, against both workbooks."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main
from tests.test_parser.test_pizza_columns import _JOB_XFAIL

_PIZZA = Path(__file__).parents[1] / "fixtures" / "pizza"
_KEY = json.loads((_PIZZA / "expected_lineage.json").read_text())

# Jobs whose stitched column lineage is not yet right show up as noise
# against any workbook; the checks tighten as transform tickets land.
_TARGETS = {
    c["to"]
    for name, job in _KEY["jobs"].items()
    if name not in _JOB_XFAIL
    for c in job["columns"]
}

# A planned-not-built column is in no job's lineage, so no job gates it.
_PLANNED = {
    d["target"]
    for d in _KEY["mapping_doc_drift"]
    if d["kind"] == "planned, not built"
}

_DRIFT_KIND = {
    "renamed source": "renamed source",
    "different rule": "different rule",
    "missing from doc": "parser_only",
    "planned, not built": "excel_only",
}


def _reconcile(tmp_path: Path, workbook: str) -> dict:
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            "--code-dir",
            str(_PIZZA / "jobs"),
            "--log-dir",
            str(_PIZZA / "logs"),
            "--estate",
            "pizza",
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
            "--excel",
            str(_PIZZA / workbook),
        ],
    )
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text())["reconciliation"]


def _in_scope(entries: list[str]) -> list[str]:
    return [e for e in entries if e.split(":", 1)[0] in _TARGETS | _PLANNED]


@pytest.fixture(scope="module")
def truth(tmp_path_factory):
    return _reconcile(
        tmp_path_factory.mktemp("truth"), "pizza_column_lineage.xlsx"
    )


@pytest.fixture(scope="module")
def doc(tmp_path_factory):
    return _reconcile(
        tmp_path_factory.mktemp("doc"), "pizza_mapping_spec.xlsx"
    )


def test_true_workbook_reports_no_difference(truth):
    assert truth["excel_supplied"] is True
    assert truth["matches"] > 0
    assert _in_scope(truth["mismatches"]) == []
    assert _in_scope(truth["parser_only"]) == []
    assert _in_scope(truth["excel_only"]) == []


def test_analyst_doc_reports_exactly_the_keys_drifts(doc):
    expected = {
        (d["target"], _DRIFT_KIND[d["kind"]])
        for d in _KEY["mapping_doc_drift"]
        if d["target"] in _TARGETS | _PLANNED
    }
    found = set()
    for entry in _in_scope(doc["mismatches"]):
        target, kind, _ = entry.split(": ", 2)
        found.add((target, kind))
    for bucket in ("parser_only", "excel_only"):
        found |= {(e.split(":", 1)[0], bucket) for e in _in_scope(doc[bucket])}
    assert found == expected
