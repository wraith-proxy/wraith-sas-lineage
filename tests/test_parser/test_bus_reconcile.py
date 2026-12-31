"""sas-parse --excel on the bus estate, against both workbooks."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main
from tests import bus_misses

_BUS = Path(__file__).parents[1] / "fixtures" / "bus"
_KEY = json.loads((_BUS / "expected_lineage.json").read_text())
# Read from `--code-dir` alone: the metadata-only job has no file to parse.
_JOBS = {n: j for n, j in _KEY["jobs"].items() if j["file"]}

# Jobs whose stitched column lineage is not yet right show up as noise
# against any workbook; the checks tighten as transform tickets land.
_TARGETS = {c["to"] for name, job in _JOBS.items() for c in job["columns"]}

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


def _reconcile(tmp_path: Path, *workbooks: str) -> dict:
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            "--code-dir",
            str(_BUS / "jobs"),
            "--log-dir",
            str(_BUS / "logs"),
            "--estate",
            "bus",
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
            *[a for w in workbooks for a in ("--excel", str(_BUS / w))],
        ],
    )
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text())["reconciliation"]


def _in_scope(entries: list[dict]) -> list[dict]:
    return [e for e in entries if e["target"] in _TARGETS | _PLANNED]


@pytest.fixture(scope="module")
def truth(tmp_path_factory):
    return _reconcile(
        tmp_path_factory.mktemp("truth"), "bus_column_lineage.xlsx"
    )


@pytest.fixture(scope="module")
def doc(tmp_path_factory):
    return _reconcile(tmp_path_factory.mktemp("doc"), "bus_mapping_spec.xlsx")


def _differences(reconciliation: dict) -> set[tuple[str, str]]:
    found = set()
    for entry in _in_scope(reconciliation["mismatches"]):
        for wb in entry["workbooks"]:
            found.add((entry["target"], wb["kind"]))
    for bucket in ("parser_only", "excel_only"):
        found |= {
            (e["target"], bucket) for e in _in_scope(reconciliation[bucket])
        }
    return found


def test_true_workbook_reports_only_the_listed_misses(truth):
    assert truth["excel_supplied"] is True
    assert truth["matches"] > 0
    assert _differences(truth) == bus_misses.unreconciled(_JOBS)


def test_analyst_doc_reports_exactly_the_keys_drifts(doc):
    expected = {
        (d["target"], _DRIFT_KIND[d["kind"]])
        for d in _KEY["mapping_doc_drift"]
        if d["target"] in _TARGETS | _PLANNED
    }
    expected |= bus_misses.unreconciled(_JOBS)
    assert _differences(doc) == expected


def test_mapping_sheet_is_the_first_with_all_three_headers(truth):
    [wb] = truth["workbooks"]
    assert wb["sheet"] == "Mapping"
    assert wb["sheets"] == ["Mapping", "Steps"]
    assert truth["unmatched_workbooks"] == []


def test_two_workbooks_are_each_reconciled_in_one_run(tmp_path):
    both = _reconcile(
        tmp_path, "bus_column_lineage.xlsx", "bus_mapping_spec.xlsx"
    )
    assert [w["workbook"] for w in both["workbooks"]] == [
        "bus_column_lineage.xlsx",
        "bus_mapping_spec.xlsx",
    ]
    drifted = {
        e["target"]
        for e in _in_scope(both["mismatches"] + both["parser_only"])
    }
    assert drifted
    for entry in _in_scope(both["mismatches"]):
        assert [(w["workbook"], w["kind"]) for w in entry["workbooks"]][-1][
            0
        ] == "bus_mapping_spec.xlsx"


def test_a_folder_is_read_like_the_repeated_flag(tmp_path):
    folder = tmp_path / "wbs"
    folder.mkdir()
    for name in ("bus_column_lineage.xlsx", "bus_mapping_spec.xlsx"):
        (folder / name).write_bytes((_BUS / name).read_bytes())
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            "--code-dir",
            str(_BUS / "jobs"),
            "--log-dir",
            str(_BUS / "logs"),
            "--estate",
            "bus",
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
            "--excel",
            str(folder),
        ],
    )
    assert result.exit_code == 0, result.output
    rec = json.loads(out.read_text())["reconciliation"]
    assert len(rec["workbooks"]) == 2
    report = json.loads((tmp_path / "r.json").read_text())
    assert report["reconciliation"]["workbooks"] == 2


def test_rows_of_a_job_the_parser_lacks_stay_in_excel_only(truth):
    entries = {e["target"]: e for e in truth["excel_only"]}
    for column in ("DAY_TYPE", "IS_WEEKEND"):
        entry = entries[f"MART.DIM_DAY_TYPE.{column}"]
        assert entry["job"] == "MART_DIM_DAY_TYPE"
        [wb] = entry["workbooks"]
        assert (wb["workbook"], wb["sheet"]) == (
            "bus_column_lineage.xlsx",
            "Mapping",
        )
