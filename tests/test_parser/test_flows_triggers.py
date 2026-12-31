"""Metadata run: flows, triggers and job table sets (spec #68 section 3)."""

import csv
import json
import re
import shutil
from pathlib import Path

from click.testing import CliRunner
from jsonschema import Draft202012Validator

from sas_lineage.ids import job_id, table_id
from sas_lineage.parser.cli import main

_ROOT = Path(__file__).parents[2]
_BUS = _ROOT / "tests" / "fixtures" / "bus"
_RUN = next((_BUS / "metadata_run").iterdir())
_KEY = json.loads((_BUS / "expected_lineage.json").read_text())
_SCHEMA = json.loads((_ROOT / "schema" / "provenance.schema.json").read_text())


def _parse(tmp_path: Path, run: Path = _RUN) -> dict:
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            "--metadata-run",
            str(run),
            "--estate",
            "bus",
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text())


def _edit_csv(tmp_path: Path, edit) -> Path:
    run = tmp_path / "runs" / _RUN.name
    shutil.copytree(_RUN, run)
    path = run / "existing_output.csv"
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
        fields = list(rows[0])
    edit(rows)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return run


def _flags(data: dict, reason: str) -> list[dict]:
    return [f for f in data["flags"] if f["reason"] == reason]


def test_bus_run_yields_the_keys_one_flow(tmp_path):
    data = _parse(tmp_path)
    assert [f["name"] for f in data["flows"]] == [_KEY["flow"]["name"]]
    flow_id = data["flows"][0]["id"]
    assert {j["flow_id"] for j in data["jobs"]} == {flow_id}
    assert data["meta"]["flow_count"] == 1


def test_flow_dependencies_equal_the_keys(tmp_path):
    data = _parse(tmp_path)
    found = {
        j["name"]: {
            d
            for t in j["triggers"]
            if t["type"] == "dependency"
            for d in re.findall(r"done\((\w+)\)", t["raw_text"])
        }
        for j in data["jobs"]
    }
    expected = {
        name: set(deps) for name, deps in _KEY["flow"]["dependencies"].items()
    }
    assert found == expected


def test_every_job_carries_the_keys_trigger(tmp_path):
    data = _parse(tmp_path)
    # A hand-written program is in no flow: no trigger.
    found = {j["name"]: j["triggers"] for j in data["jobs"]}
    expected = {
        name: [
            {"type": j["trigger"]["type"], "raw_text": j["trigger"]["text"]}
        ]
        for name, j in _KEY["jobs"].items()
        if "trigger" in j
    }
    assert found == expected


def test_every_job_carries_the_keys_table_sets(tmp_path):
    data = _parse(tmp_path)
    with (_RUN / "existing_output.csv").open(newline="") as f:
        files = {
            table_id("FILE", r["table_name"])
            for r in csv.DictReader(f)
            if r["table_libref"] == "FILE"
        }

    def ids(names):
        return {table_id(*n.split(".", 1)) for n in names if ":" not in n}

    wrong = {}
    for j in data["jobs"]:
        key = _KEY["jobs"][j["name"]]
        for side, k in (("inputs", "reads"), ("outputs", "writes")):
            got = set(j[side]) - files
            if got != ids(key[k]):
                wrong[(j["name"], side)] = len(got)
    assert wrong == {}


def test_job_table_rows_never_become_table_lineage(tmp_path):
    assert _parse(tmp_path)["table_lineage"] == []


def test_meta_records_the_run(tmp_path):
    meta = _parse(tmp_path)["meta"]["metadata_run"]
    assert meta["run_id"] == _RUN.name
    assert meta["extracted_at"] == "2026-12-11T14:00:00Z"
    assert meta["existing_output_modified_at"] == "2026-12-11T14:00:00Z"


def test_provenance_validates_against_the_schema(tmp_path):
    data = _parse(tmp_path)
    errors = [
        e.message for e in Draft202012Validator(_SCHEMA).iter_errors(data)
    ]
    assert errors == []


def test_clean_run_raises_none_of_the_new_flags(tmp_path):
    reasons = {f["reason"] for f in _parse(tmp_path)["flags"]}
    assert not reasons & {
        "source_stale",
        "membership_mismatch",
        "job_in_two_flows",
    }


def test_copy_older_than_30_days_flags_every_flow_stale(tmp_path):
    def edit(rows):
        for r in rows:
            r["source_modified_at"] = "2026-11-10T14:00:00Z"

    data = _parse(tmp_path, _edit_csv(tmp_path, edit))
    flags = _flags(data, "source_stale")
    assert [f["ref_id"] for f in flags] == [
        f"flow:{f['id']}" for f in data["flows"]
    ]


def test_copy_exactly_30_days_old_is_not_stale(tmp_path):
    def edit(rows):
        for r in rows:
            r["source_modified_at"] = "2026-11-11T14:00:00Z"

    data = _parse(tmp_path, _edit_csv(tmp_path, edit))
    assert _flags(data, "source_stale") == []


def test_job_in_two_flows_is_flagged(tmp_path):
    def edit(rows):
        first = next(r for r in rows if r["job_name"] == "STG_VEHICLE_PINGS")
        first["flow_name"] = "FL_OTHER"

    data = _parse(tmp_path, _edit_csv(tmp_path, edit))
    assert len(data["flows"]) == 2
    flags = _flags(data, "job_in_two_flows")
    assert [f["ref_id"] for f in flags] == [
        f"job:{job_id('STG_VEHICLE_PINGS')}"
    ]
    assert "FL_OTHER" in flags[0]["context"]


def test_job_in_the_copy_but_not_requested_is_a_membership_mismatch(tmp_path):
    def edit(rows):
        for r in rows:
            if r["job_name"] == "STG_VEHICLE_PINGS":
                r["job_meta_id"] = "A5BUSCO1.BY0000ZZ"

    data = _parse(tmp_path, _edit_csv(tmp_path, edit))
    refs = {f["ref_id"] for f in _flags(data, "membership_mismatch")}
    assert refs == {f"job:{job_id('STG_VEHICLE_PINGS')}"}
