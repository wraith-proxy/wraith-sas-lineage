"""The invented MI programs are User programs: what the user reader makes
satisfies the schema and the invariants, every hop has its Statement with
Query aliases, and every doubtful column carries a flag."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from jsonschema import Draft202012Validator

from sas_lineage.invariants import check_all
from sas_lineage.openlineage.events import build_job_events
from sas_lineage.parser.cli import main
from sas_lineage.viewer.data import build_viewer_data

ROOT = Path(__file__).parents[2]
MI = ROOT / "tests" / "fixtures" / "mi"
SCHEMA = json.loads((ROOT / "schema" / "provenance.schema.json").read_text())
PROGRAMS = sorted(p.parent for p in MI.glob("*/code"))


def parse(tmp_path: Path, folder: Path) -> dict:
    args = ["--code-dir", str(folder / "code")]
    for shared in ("macros", "include"):
        if (folder / "shared" / shared).is_dir():
            args += ["--macro-dir", str(folder / "shared" / shared)]
    result = CliRunner().invoke(
        main,
        [
            *args,
            "--output",
            str(tmp_path / "p.json"),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    return json.loads((tmp_path / "p.json").read_text())


@pytest.mark.parametrize("folder", PROGRAMS, ids=lambda p: p.name)
def test_user_program_output_is_accepted(folder, tmp_path):
    p = parse(tmp_path, folder)
    assert p["lineage_chain"]
    assert not list(Draft202012Validator(SCHEMA).iter_errors(p))
    assert check_all(p) == []
    statements = {s["id"]: s for s in p["statements"]}
    for hop in p["lineage_chain"]:
        statement = statements[hop["statement_id"]]
        assert statement["text"].strip()
        assert isinstance(statement["query_aliases"], list)


@pytest.mark.parametrize("folder", PROGRAMS, ids=lambda p: p.name)
def test_user_program_output_builds_events_and_viewer_data(folder, tmp_path):
    p = parse(tmp_path, folder)
    events = build_job_events(p)
    assert events
    assert build_viewer_data(events)


def test_format_named_columns_are_not_sources(tmp_path):
    """`put(garage_code, $garage.)` reads garage_code, and the format
    `$garage.` is no column: the old hops garage <- ods.trip.garage and
    delay_band <- ods.trip.delayband named columns ods.trip does not
    have, and were removed."""
    p = parse(tmp_path, MI / "region_delays")
    tables = {t["id"]: t for t in p["tables"]}
    columns = {c["id"]: c for c in p["columns"]}

    def label(i):
        c = columns[i]
        return f"{tables[c['table_id']]['name']}.{c['name']}".lower()

    got = {
        (label(h["mart_column_id"]), label(h["source_column_id"]))
        for h in p["lineage_chain"]
    }
    assert ("region_delays.garage", "trip.garage_code") in got
    assert ("region_delays.delay_band", "trip.delay_mins") in got
    assert ("region_delays.garage", "trip.garage") not in got
    assert ("region_delays.delay_band", "trip.delayband") not in got
    own = {
        (label(h["mart_column_id"]), label(h["source_column_id"]))
        for h in p["lineage_chain"]
        if h["chain_order"] == 1
    }
    for region in ("north", "south", "east"):
        assert (f"{region}.garage", "trip.garage") not in own
        assert (f"{region}.delay_band", "trip.delayband") not in own
