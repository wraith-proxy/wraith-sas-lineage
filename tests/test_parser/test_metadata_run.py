"""sas-parse --metadata-run: a promoted run folder is the metadata input."""

import csv
import json
import re
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.ids import job_id
from sas_lineage.parser.cli import main

_BUS = Path(__file__).parents[1] / "fixtures" / "bus"
_RUN = next((_BUS / "metadata_run").iterdir())
_KEY = json.loads((_BUS / "expected_lineage.json").read_text())


def _parse(tmp_path: Path, *args: str):
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            *args,
            "--estate",
            "bus",
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    return result, out


def _run_copy(tmp_path: Path) -> Path:
    dest = tmp_path / "runs" / _RUN.name
    shutil.copytree(_RUN, dest)
    return dest


def _rewrite_csv(path: Path, edit) -> None:
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
        fields = list(rows[0])
    edit(rows)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def test_metadata_only_run_lists_every_job_with_meta_id_and_folder(tmp_path):
    result, out = _parse(tmp_path, "--metadata-run", str(_RUN))
    assert result.exit_code == 0, result.output
    jobs = {j["id"]: j for j in json.loads(out.read_text())["jobs"]}
    assert len(jobs) == 25
    job = jobs[job_id("RAW_LOAD_VEHICLE_ACTIVITY")]
    assert job["name"] == "RAW_LOAD_VEHICLE_ACTIVITY"
    assert job["meta_id"].startswith("A5BUSCO1.")
    assert job["folder_path"] == "01 RAW"
    assert all(j["meta_id"] and j["folder_path"] for j in jobs.values())
    assert set(jobs) == {job_id(n) for n in _KEY["jobs"]}


def test_code_and_metadata_share_job_ids(tmp_path):
    result, out = _parse(
        tmp_path,
        "--metadata-run",
        str(_RUN),
        "--code-dir",
        str(_BUS / "jobs"),
        "--log-dir",
        str(_BUS / "logs"),
    )
    assert result.exit_code == 0, result.output
    data = json.loads(out.read_text())
    assert len(data["jobs"]) == 25
    assert all(j["meta_id"] for j in data["jobs"])
    assert data["meta"]["job_count"] == 25


def test_code_only_run_leaves_meta_fields_empty(tmp_path):
    result, out = _parse(
        tmp_path,
        "--code-dir",
        str(_BUS / "jobs"),
        "--log-dir",
        str(_BUS / "logs"),
    )
    assert result.exit_code == 0, result.output
    jobs = json.loads(out.read_text())["jobs"]
    assert all(j["meta_id"] is None and j["folder_path"] is None for j in jobs)


def test_no_code_dir_and_no_metadata_run_is_a_usage_error(tmp_path):
    result, out = _parse(tmp_path)
    assert result.exit_code == 2
    assert not out.exists()


def test_partial_folder_is_refused(tmp_path):
    partial = tmp_path / "runs" / f"{_RUN.name}.partial"
    shutil.copytree(_RUN, partial)
    result, out = _parse(tmp_path, "--metadata-run", str(partial))
    assert result.exit_code != 0
    assert "partial" in result.output
    assert not out.exists()


def test_run_id_disagreement_in_csv_is_refused(tmp_path):
    run = _run_copy(tmp_path)

    def edit(rows):
        rows[3]["run_id"] = "01940b2e-0000-7000-8000-000000000000"

    _rewrite_csv(run / "requested_jobs.csv", edit)
    result, out = _parse(tmp_path, "--metadata-run", str(run))
    assert result.exit_code != 0
    assert "run id" in result.output.lower()
    assert not out.exists()


def test_run_id_disagreement_in_response_name_is_refused(tmp_path):
    run = _run_copy(tmp_path)
    second = next(run.glob("*_req002.xml"))
    second.rename(run / "01940b2e-0000-7000-8000-000000000000_req002.xml")
    result, out = _parse(tmp_path, "--metadata-run", str(run))
    assert result.exit_code != 0
    assert not out.exists()


def test_job_name_mismatch_is_flagged_and_stem_names_the_job(tmp_path):
    run = _run_copy(tmp_path)
    meta_id = None

    def edit(rows):
        nonlocal meta_id
        for r in rows:
            if r["job_name"] == "RAW_LOAD_VEHICLE_ACTIVITY":
                r["job_name"] = "RAW_LOAD_VEHICLE_ACTIVITY_DEPLOYED"
                meta_id = r["job_meta_id"]

    _rewrite_csv(run / "existing_output.csv", edit)
    result, out = _parse(tmp_path, "--metadata-run", str(run))
    assert result.exit_code == 0, result.output
    data = json.loads(out.read_text())
    stem_id = job_id("RAW_LOAD_VEHICLE_ACTIVITY_DEPLOYED")
    assert {j["meta_id"] for j in data["jobs"] if j["id"] == stem_id} == {
        meta_id
    }
    flags = [f for f in data["flags"] if f["reason"] == "job_name_mismatch"]
    assert [f["ref_id"] for f in flags] == [f"job:{stem_id}"]
    assert "RAW_LOAD_VEHICLE_ACTIVITY" in flags[0]["context"]


def test_job_not_returned_is_flagged_not_refused(tmp_path):
    run = _run_copy(tmp_path)
    second = next(run.glob("*_req002.xml"))
    text = second.read_text()
    gone = re.search(r'<Job Id="([^"]+)" Name="MART_FACT_JOURNEY"', text)
    stripped = re.sub(
        rf'<Job Id="{re.escape(gone.group(1))}".*?\n    </Job>\n',
        "",
        text,
        flags=re.S,
    )
    assert stripped != text
    second.write_text(stripped)
    result, out = _parse(tmp_path, "--metadata-run", str(run))
    assert result.exit_code == 0, result.output
    data = json.loads(out.read_text())
    flags = [f for f in data["flags"] if f["reason"] == "job_not_returned"]
    assert [f["ref_id"] for f in flags] == [
        f"job:{job_id('MART_FACT_JOURNEY')}"
    ]
    assert len(data["jobs"]) == 24


def test_clean_run_raises_no_metadata_flags(tmp_path):
    _, out = _parse(tmp_path, "--metadata-run", str(_RUN))
    reasons = {f["reason"] for f in json.loads(out.read_text())["flags"]}
    assert not reasons & {"job_not_returned", "job_name_mismatch"}


@pytest.mark.parametrize("name", ["existing_output.csv", "requested_jobs.csv"])
def test_missing_run_file_is_refused(tmp_path, name):
    run = _run_copy(tmp_path)
    (run / name).unlink()
    result, out = _parse(tmp_path, "--metadata-run", str(run))
    assert result.exit_code != 0
    assert not out.exists()
