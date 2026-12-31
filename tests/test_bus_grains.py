"""The grain stated for a bus mart table is that of the answer key (#224)."""

import json

import pytest
import yaml
from click.testing import CliRunner

from sas_lineage.schema_mapper.cli import main as sas_map
from tests.test_trace_score import BUS, INPUTS, parse

KEY = json.loads((BUS / "expected_lineage.json").read_text())["grains"]


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    out = tmp_path_factory.mktemp("bus_grains")
    args = ["--estate", "bus", *INPUTS["every input"]]
    done = parse(BUS / "jobs", out, args)
    assert done.exit_code == 0, done.output
    return out


@pytest.fixture(scope="module")
def marts(out):
    return {
        f"{t['libref']}.{t['name']}": t
        for t in json.loads((out / "p.json").read_text())["tables"]
        if t["layer"] == "MART" and not t["is_intermediate"]
    }


def test_the_answer_key_has_every_mart_table(marts):
    assert set(marts) == set(KEY)


def test_each_stated_grain_matches_the_answer_key(marts):
    stated = {n: set(t["grain"]) for n, t in marts.items() if "grain" in t}

    assert stated == {n: set(KEY[n] or ()) for n in stated}


def test_the_grains_the_code_plainly_shows_are_stated(marts):
    shown = {n: t.get("grain_evidence") for n, t in marts.items()}

    assert shown["MART.LINE_PUNCTUALITY_DAILY"] == "group_by"
    assert shown["MART.DIM_STOP"] == "business_key"
    assert shown["MART.OPERATOR_CURRENT"] == "business_key"


def test_the_bus_contracts_are_valid_with_their_meaning(
    out, tmp_path, odcs_errors
):
    args = ["--provenance", out / "p.json", "--db", tmp_path / "l.db"]
    args += ["--contracts-dir", tmp_path / "contracts"]
    done = CliRunner().invoke(sas_map, [str(a) for a in args])
    assert done.exit_code == 0, done.output

    contracts = [
        yaml.safe_load(p.read_text())
        for p in (tmp_path / "contracts").glob("*.yml")
    ]

    assert any(
        "dataGranularityDescription" in c["schema"][0] for c in contracts
    )
    assert [e for c in contracts for e in odcs_errors(c)] == []
