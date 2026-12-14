"""sas-parse and sas-map on the bus estate, scored against its answer key."""

import json
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner

from sas_lineage.parser.cli import main
from sas_lineage.schema_mapper.cli import main as sas_map

_BUS = Path(__file__).parents[1] / "fixtures" / "bus"
_KEY = json.loads((_BUS / "expected_lineage.json").read_text())
# Read from `--code-dir` alone: the metadata-only job has no file to parse.
_JOBS = {n: j for n, j in _KEY["jobs"].items() if j["file"]}
_PERSISTENT = {
    t
    for job in _JOBS.values()
    for t in job["reads"] + job["writes"]
    if not t.startswith("FILE:")
}


@pytest.fixture(scope="module")
def run(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("bus")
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
            str(out / "p.json"),
            "--report",
            str(out / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    return out


@pytest.fixture(scope="module")
def provenance(run) -> dict:
    return json.loads((run / "p.json").read_text())


@pytest.fixture(scope="module")
def report(run) -> dict:
    return json.loads((run / "r.json").read_text())


def test_finds_exactly_the_persistent_tables(provenance):
    expected = _PERSISTENT
    found = {
        f"{t['libref']}.{t['name']}".upper()
        for t in provenance["tables"]
        if not t["is_intermediate"] and t["libref"] != "FILE"
    }
    assert sorted(found - expected) == []
    assert sorted(expected - found) == []


def test_row_counts_come_from_each_jobs_timestamped_log(report):
    # MART_LINE_PUNCTUALITY_DAILY_2026.12.12_02.24.05.log: 249 rows loaded.
    assert report["row_counts"]["MART.LINE_PUNCTUALITY_DAILY"] == 249


def test_one_contract_per_persistent_table(run):
    contracts = run / "contracts"
    result = CliRunner().invoke(
        sas_map,
        [
            "--provenance",
            str(run / "p.json"),
            "--db",
            str(run / "l.db"),
            "--contracts-dir",
            str(contracts),
            "--gaps",
            str(run / "g.json"),
            "--diff",
            str(run / "d.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    found = [
        yaml.safe_load(y.read_text())["schema"]["physicalName"].upper()
        for y in contracts.glob("*.yml")
    ]
    assert sorted(found) == sorted(_PERSISTENT)


def test_only_the_autocall_macro_is_flagged_unrecognised(provenance):
    # SAS built-ins and the DI runtime macros hide no transform; the one
    # autocall macro whose code only the log shows is the sole flag.
    flagged = sorted(
        {
            f["context"]
            for f in provenance["flags"]
            if f["context"].startswith("unrecognised macro")
        }
    )
    assert flagged == ["unrecognised macro %agency_label: lineage not traced"]


def test_each_job_reads_and_writes_its_persistent_tables(provenance):
    persistent = {
        t["id"]: f"{t['libref']}.{t['name']}".upper()
        for t in provenance["tables"]
        if not t["is_intermediate"]
    }
    job_name = {j["id"]: j["name"] for j in provenance["jobs"]}
    found = {name: {"reads": set(), "writes": set()} for name in _JOBS}
    for edge in provenance["table_lineage"]:
        job = found[job_name[edge["job_id"]]]
        if edge["source_table_id"] in persistent:
            job["reads"].add(persistent[edge["source_table_id"]])
        if edge["target_table_id"] in persistent:
            job["writes"].add(persistent[edge["target_table_id"]])
    expected = {
        name: {
            side: {t for t in job[side] if not t.startswith("FILE:")}
            for side in ("reads", "writes")
        }
        for name, job in _JOBS.items()
    }
    wrong = {
        n: (found[n], expected[n]) for n in expected if found[n] != expected[n]
    }
    assert wrong == {}


def test_step_names_are_the_banner_names(provenance):
    expected = {s["step"] for job in _JOBS.values() for s in job["steps"]}
    found = {e["step_name"] for e in provenance["table_lineage"]}
    assert sorted(found - expected) == []
