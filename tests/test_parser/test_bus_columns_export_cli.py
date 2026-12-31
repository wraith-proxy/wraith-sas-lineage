"""The bus estate run with its columns export, scored against the key."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main
from tests import bus_misses

_BUS = Path(__file__).parents[1] / "fixtures" / "bus"
_KEY = bus_misses.adjusted(
    json.loads((_BUS / "expected_lineage.json").read_text())
)
_JOBS = {n: j for n, j in _KEY["jobs"].items() if j["file"]}

# MODIFY keeps its master's value in a row the transaction does not match.
# The export is what lists LINE_NUMBER on the master; the key omits it.
_NOT_IN_KEY = {
    "MART_LINE_LOAD_PROFILE": {("MART.LINE_RUNNING.LINE_NUMBER",) * 2}
}


def _parse(jobs: Path, out: Path) -> dict:
    result = CliRunner().invoke(
        main,
        [
            *("--code-dir", str(jobs), "--log-dir", str(_BUS / "logs")),
            *("--estate", "bus", "--output", str(out / "lineage.json")),
            *("--columns", str(_BUS / "bus_columns_export.csv")),
            *("--report", str(out / "report.json")),
        ],
    )
    assert result.exit_code == 0, result.output
    return json.loads((out / "lineage.json").read_text())


@pytest.fixture(scope="module")
def found_by_job(tmp_path_factory) -> dict[str, set[tuple[str, str]]]:
    data = _parse(_BUS / "jobs", tmp_path_factory.mktemp("export"))
    persistent = {
        t["id"]: f"{t['libref']}.{t['name']}".upper()
        for t in data["tables"]
        if not t["is_intermediate"] and t["libref"] != "FILE"
    }
    columns = {
        c["id"]: f"{persistent[c['table_id']]}.{c['name']}".upper()
        for c in data["columns"]
        if c["table_id"] in persistent
    }
    job_name = {j["id"]: j["name"] for j in data["jobs"]}
    found: dict[str, set[tuple[str, str]]] = {n: set() for n in _JOBS}
    for hop in data["lineage_chain"]:
        pair = (
            columns.get(hop["mart_column_id"]),
            columns.get(hop["source_column_id"]),
        )
        if all(pair):
            found[job_name[hop["job_id"]]].add(pair)
    return found


@pytest.mark.parametrize("job", list(_JOBS))
def test_no_hop_is_lost_and_none_is_wrong(job, found_by_job):
    expected = {
        (col["to"], src)
        for col in _JOBS[job]["columns"]
        for src in col["from"]
        if not src.startswith("FILE:")
    } | _NOT_IN_KEY.get(job, set())
    missed = bus_misses.hops(job)
    assert bus_misses.compare(found_by_job[job], expected, missed) == {}
