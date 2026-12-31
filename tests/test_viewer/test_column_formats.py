"""Type, length and format of each column in the viewer data and core."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.viewer.cli import main as sas_viewer_data
from tests import bus_misses
from tests.test_trace_score import BUS, INPUTS, parse
from tests.test_viewer.test_core_js import (
    _node,  # noqa: F401 (a fixture: skips without node)
    run,
)

FACTS = ("format", "format_evidence", "length", "length_evidence")
KEY = json.loads((BUS / "expected_lineage.json").read_text())


@pytest.fixture(scope="module")
def bus(tmp_path_factory):
    """The bus's provenance facts by `LIB.TABLE.COL`, and its viewer data."""
    out = tmp_path_factory.mktemp("formats")
    done = parse(
        BUS / "jobs", out, ["--estate", "bus", *INPUTS["every input"]]
    )
    assert done.exit_code == 0, done.output
    doc = json.loads((out / "p.json").read_text())
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    stated = {
        f"{tables[c['table_id']]}.{c['name']}": {
            k: c[k] for k in FACTS if k in c
        }
        for c in doc["columns"]
    }
    events = out / "openlineage.json"
    args = ["--input", str(out / "p.json"), "--output", str(events)]
    done = CliRunner().invoke(sas_openlineage, args)
    assert done.exit_code == 0, done.output
    args = ["--input", str(events), "--output", str(out / "viewer.json")]
    done = CliRunner().invoke(sas_viewer_data, args)
    assert done.exit_code == 0, done.output
    return stated, json.loads((out / "viewer.json").read_text())


def test_viewer_data_has_what_provenance_states(bus):
    stated, data = bus
    # A column with only a Gap has no OpenLineage field to carry its facts.
    no_field = {column for _, column in bus_misses.NO_FIELD}
    seen = set()
    for ds, columns in data["columns"].items():
        for name, field in columns.items():
            full = f"{ds.removeprefix('ds:')}.{name}"
            want = {} if full in no_field else stated.get(full, {})
            assert {k: field[k] for k in FACTS if k in field} == want, full
            seen.add(full)
    # The answer key's columns, so the check is not of nothing.
    keyed = set(KEY["column_formats"]) & seen - no_field
    assert len(keyed) > 50
    for full in keyed:
        ds, name = full.rsplit(".", 1)
        field = data["columns"][f"ds:{ds}"][name]
        assert field["length"] == KEY["column_formats"][full]["length"]
        assert field.get("format") == KEY["column_formats"][full].get("format")


@pytest.mark.parametrize(
    "field,text,evidence",
    [
        (
            {
                "type": "NUM",
                "length": 8,
                "length_evidence": "metadata_run",
                "format": "DATE9.",
                "format_evidence": "metadata_run",
            },
            "NUM 8 DATE9.",
            "length and format from metadata run",
        ),
        (
            {
                "type": "NUM",
                "length": 8,
                "length_evidence": "metadata_run",
                "format": "date9.",
                "format_evidence": "log_by_name",
            },
            "NUM 8 date9.",
            "length from metadata run, format from log by name",
        ),
        (
            {"type": None, "length": 3, "length_evidence": "di_macro"},
            "3",
            "length from di macro",
        ),
        ({"type": "CHAR"}, "CHAR", ""),
        ({"type": None}, "", ""),
    ],
)
def test_stored_says_only_what_is_stated(tmp_path, field, text, evidence):
    data = {"columns": {"ds:A.B": {"C": field}}}
    out = run(
        "C.stored(data, {ds: 'ds:A.B', col: 'C'})",
        data,
        scratch_dir=tmp_path,
    )
    assert out == {"text": text, "evidence": evidence}
