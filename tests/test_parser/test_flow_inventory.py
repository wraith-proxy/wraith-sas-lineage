"""--flow-inventory: flow membership from an inventory (spec #119, #118)."""

import csv
import json
import shutil
from pathlib import Path

from click.testing import CliRunner

from sas_lineage.flag_refs import job_ref
from sas_lineage.ids import flow_id, job_id
from sas_lineage.parser.cli import main

_BUS = Path(__file__).parents[1] / "fixtures" / "bus"
_INVENTORY = _BUS / "flow_inventory"
_RUN = next((_BUS / "metadata_run").iterdir())
_HEADER = ["FlowName", "JobName", "TableName", "Usage"]


def _parse(tmp_path, *extra, code=_BUS / "jobs", logs=_BUS / "logs"):
    result = CliRunner().invoke(
        main,
        [
            "--code-dir",
            str(code),
            "--log-dir",
            str(logs),
            "--estate",
            "bus",
            "--output",
            str(tmp_path / "p.json"),
            "--report",
            str(tmp_path / "r.json"),
            *extra,
        ],
    )
    return result


def _ok(tmp_path, *extra, **kw):
    result = _parse(tmp_path, *extra, **kw)
    assert result.exit_code == 0, result.output
    return (
        json.loads((tmp_path / "p.json").read_text()),
        json.loads((tmp_path / "r.json").read_text()),
    )


def _write_csv(path: Path, rows: list[list[str]], header=_HEADER) -> Path:
    with path.open("w", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows([header, *rows])
    return path


def _code(tmp_path: Path, *names: str) -> Path:
    code = tmp_path / "code"
    code.mkdir(exist_ok=True)
    for name in names:
        (code / f"{name}.sas").write_text("data x; set y; run;")
    return code


def _small(tmp_path, rows, *extra, names=("JOB_A", "JOB_B", "JOB_C")):
    inv = _write_csv(tmp_path / "inv.csv", rows)
    return _ok(
        tmp_path,
        "--flow-inventory",
        str(inv),
        *extra,
        code=_code(tmp_path, *names),
        logs=tmp_path,
    )


def _by_name(data: dict) -> dict:
    return {j["name"]: j for j in data["jobs"]}


def test_inventory_fills_flow_names_and_flows(tmp_path):
    data, _ = _small(
        tmp_path,
        [["F1", "JOB_A", "", ""], ["F2", "JOB_B", "", ""]],
    )
    jobs = _by_name(data)
    assert jobs["JOB_A"]["flow_names"] == ["F1"]
    assert jobs["JOB_A"]["flow_id"] == flow_id("F1")
    assert jobs["JOB_B"]["flow_id"] == flow_id("F2")
    assert [f["name"] for f in data["flows"]] == ["F1", "F2"]
    assert data["meta"]["flow_count"] == 2


def test_job_in_two_flows_is_parsed_once_and_flagged(tmp_path):
    data, _ = _small(
        tmp_path,
        [["F1", "JOB_A", "", ""], ["F2", "JOB_A", "", ""]],
    )
    assert [j["name"] for j in data["jobs"]].count("JOB_A") == 1
    job = _by_name(data)["JOB_A"]
    assert job["flow_names"] == ["F1", "F2"]
    flags = [f for f in data["flags"] if f["reason"] == "job_in_two_flows"]
    assert [f["ref_id"] for f in flags] == [job_ref(job_id("JOB_A"))]
    assert "F1, F2" in flags[0]["context"]


def test_inventory_job_name_matches_the_stem_case_insensitively(tmp_path):
    data, _ = _small(tmp_path, [["F1", "job_a", "", ""]])
    assert _by_name(data)["JOB_A"]["flow_names"] == ["F1"]


def test_report_lists_jobs_without_code_and_code_in_no_flow(tmp_path):
    _, report = _small(
        tmp_path,
        [["F1", "JOB_A", "", ""], ["F1", "GHOST", "", ""]],
    )
    inv = report["flow_inventory"]
    assert inv["jobs_without_code"] == ["GHOST"]
    assert inv["code_files_in_no_flow"] == ["JOB_B.sas", "JOB_C.sas"]
    assert inv["flows"] == {"F1": {"jobs": 2, "with_code": 1}}


def test_without_the_flag_nothing_changes(tmp_path):
    data, report = _ok(tmp_path, code=_code(tmp_path, "JOB_A"), logs=tmp_path)
    assert data["flows"] == []
    assert data["jobs"][0]["flow_names"] == []
    assert "flow_inventory" not in report


def test_csv_and_xlsx_inventories_parse_alike(tmp_path):
    out = {}
    for ext in ("csv", "xlsx"):
        sub = tmp_path / ext
        sub.mkdir()
        data, report = _ok(
            sub, "--flow-inventory", str(_INVENTORY / f"flow_inventory.{ext}")
        )
        data["meta"].pop("generated_at")
        out[ext] = (data, report)
    assert out["csv"] == out["xlsx"]


def test_bus_inventory_groups_the_estate_into_two_flows(tmp_path):
    data, report = _ok(
        tmp_path, "--flow-inventory", str(_INVENTORY / "flow_inventory.csv")
    )
    jobs = _by_name(data)
    assert [f["name"] for f in data["flows"]] == [
        "FL_BUS_LOAD",
        "FL_BUS_MART",
    ]
    assert jobs["RAW_LOAD_TRIPS"]["flow_names"] == ["FL_BUS_LOAD"]
    assert jobs["MART_DIM_LINE"]["flow_names"] == ["FL_BUS_MART"]
    assert jobs["STG_TRIPS"]["flow_names"] == ["FL_BUS_LOAD", "FL_BUS_MART"]
    inv = report["flow_inventory"]
    assert inv["jobs_without_code"] == ["MART_DIM_DAY_TYPE"]
    # Hand-written programs are in no flow.
    key = json.loads((_BUS / "expected_lineage.json").read_text())
    assert inv["code_files_in_no_flow"] == sorted(
        f"{name}.sas" for name, j in key["jobs"].items() if "trigger" not in j
    )
    assert inv["flows"]["FL_BUS_MART"] == {"jobs": 28, "with_code": 27}


def test_inventory_merges_with_the_metadata_run(tmp_path):
    rows = [["FL_EXTRA", "STG_TRIPS", "", ""]]
    inv = _write_csv(tmp_path / "inv.csv", rows)
    data, _ = _ok(
        tmp_path,
        "--metadata-run",
        str(_RUN),
        "--flow-inventory",
        str(inv),
    )
    job = _by_name(data)["STG_TRIPS"]
    assert job["flow_names"] == ["FL_BUS_DAILY", "FL_EXTRA"]
    assert [f["name"] for f in data["flows"]] == ["FL_BUS_DAILY", "FL_EXTRA"]
    flags = [f for f in data["flags"] if f["reason"] == "job_in_two_flows"]
    assert len(flags) == 1


def test_sas7bdat_inventory_is_refused_with_a_pointer_to_the_export(
    tmp_path,
):
    path = tmp_path / "inv.sas7bdat"
    path.write_bytes(b"")
    result = _parse(tmp_path, "--flow-inventory", str(path))
    assert result.exit_code != 0
    assert ".xlsx" in result.output and ".csv" in result.output


def test_inventory_missing_a_header_is_refused(tmp_path):
    inv = _write_csv(
        tmp_path / "inv.csv", [["F1", "JOB_A"]], ["FlowName", "Job"]
    )
    result = _parse(tmp_path, "--flow-inventory", str(inv))
    assert result.exit_code != 0
    assert "JobName" in result.output


def test_two_code_files_for_one_job_are_flagged(tmp_path):
    code = _code(tmp_path, "JOB_A")
    (code / "sub").mkdir()
    shutil.copy(code / "JOB_A.sas", code / "sub" / "JOB_A.sas")
    data, _ = _ok(tmp_path, code=code, logs=tmp_path)
    flags = [f for f in data["flags"] if f["reason"] == "duplicate_job_stem"]
    assert len(flags) == 1
    assert "JOB_A.sas" in flags[0]["context"]
    assert "sub/JOB_A.sas" in flags[0]["context"]


def test_flow_ids_do_not_depend_on_row_order(tmp_path):
    fwd = _INVENTORY / "flow_inventory.csv"
    lines = fwd.read_text().splitlines()
    rev = tmp_path / "rev.csv"
    rev.write_text("\n".join([lines[0], *reversed(lines[1:])]) + "\n")
    a, _ = _ok(
        tmp_path / "a" if _mk(tmp_path / "a") else tmp_path,
        "--flow-inventory",
        str(fwd),
    )
    b, _ = _ok(
        tmp_path / "b" if _mk(tmp_path / "b") else tmp_path,
        "--flow-inventory",
        str(rev),
    )
    job_a, job_b = _by_name(a)["STG_TRIPS"], _by_name(b)["STG_TRIPS"]
    assert job_a["flow_names"] == job_b["flow_names"]
    assert job_a["flow_id"] == job_b["flow_id"] == flow_id("FL_BUS_LOAD")
    assert [f["name"] for f in a["flows"]] == [f["name"] for f in b["flows"]]


def _mk(path):
    path.mkdir()
    return True


def test_every_inventory_flow_is_a_flow_even_without_code(tmp_path):
    data, report = _small(
        tmp_path, [["F1", "JOB_A", "", ""], ["FL_GHOST", "NOT_A_JOB", "", ""]]
    )
    names = [f["name"] for f in data["flows"]]
    assert (
        names
        == ["F1", "FL_GHOST"]
        == sorted(report["flow_inventory"]["flows"])
    )
    assert data["meta"]["flow_count"] == 2
    ghost = _by_name(data)["NOT_A_JOB"]
    assert ghost["flow_id"] == flow_id("FL_GHOST")
