"""Gaps on their way from the code to the OpenLineage events and the viewer
data, through the CLIs. The Gaps are worked out from the SAS by hand."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from jsonschema import Draft202012Validator

from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.viewer.cli import main as sas_viewer_data

SCHEMAS = Path(__file__).parents[2] / "docs" / "schemas"

# T is made by a macro nobody supplied, from RAW.A; B copies it on.
# S is read, then changed by a macro that names no other table.
JOB = """\
libname raw '/r';
libname mart '/m';
data work.a; set raw.a(keep=x y); run;
%mystery(in=work.a, out=work.t);
data mart.b; set work.t(keep=x); z = x * 2; now = today(); run;
data mart.s; set raw.a(keep=y); run;
%tidy(table=mart.s);
%report(data=mart.lost);
"""


@pytest.fixture(scope="module")
def files(tmp_path_factory) -> tuple[list, dict]:
    tmp = tmp_path_factory.mktemp("gaps")
    (tmp / "jobs").mkdir()
    (tmp / "jobs" / "J.sas").write_text(JOB)
    p, ol, viewer = (tmp / n for n in ("p.json", "ol.json", "v.json"))
    for command, args in (
        (
            sas_parse,
            ["--code-dir", tmp / "jobs", "--estate", "t", "--output", p]
            + ["--report", tmp / "r.json"],
        ),
        (sas_openlineage, ["--input", p, "--output", ol]),
        (sas_viewer_data, ["--input", ol, "--output", viewer]),
    ):
        done = CliRunner().invoke(command, [str(a) for a in args])
        assert done.exit_code == 0, done.output
    return json.loads(ol.read_text()), json.loads(viewer.read_text())


def test_the_job_event_lists_its_gaps(files):
    [event] = files[0]
    facet = event["job"]["facets"]["wraith_gaps"]
    schema = json.loads((SCHEMAS / "wraith_gaps.json").read_text())
    assert list(Draft202012Validator(schema).iter_errors(facet)) == []
    assert facet["_schemaURL"] == schema["$id"]
    b = {"table": "MART.B", "column": "x"}
    z = {"table": "MART.B", "column": "z"}
    found = {
        (g["table"], (g["column"] or "").lower()): (
            g["reason"],
            g["macro"],
            g["source_tables"],
            g["end_unknown"],
            [c | {"column": c["column"].lower()} for c in g["breaks"]],
        )
        for g in facet["gaps"]
    }
    why = "macro_not_supplied"
    assert found == {
        # a temporary table is not in the events: past it is RAW.A, and what
        # it breaks is MART.B
        ("WORK.T", "x"): (why, "mystery", ["RAW.A"], False, [b, z]),
        ("MART.S", "y"): (
            *(why, "tidy", [], True),
            [{"table": "MART.S", "column": "y"}],
        ),
        ("MART.LOST", ""): (why, "report", [], True, []),
    }
    [gap] = [g for g in facet["gaps"] if g["table"] == "WORK.T"]
    assert gap["location"] == {
        "kind": "file",
        "path": "J.sas",
        "start_line": 4,
        "end_line": 4,
    }


def test_the_viewer_data_puts_each_gap_on_its_columns(files):
    data = files[1]
    fields = {
        name.lower(): field
        for name, field in data["columns"]["ds:MART.B"].items()
    }
    [gap_id] = fields["x"]["gaps"]
    assert fields["z"]["gaps"] == [gap_id]
    gap = data["gaps"][gap_id]
    assert gap["reason"] == "macro_not_supplied"
    assert gap["macro"] == "mystery"
    assert "%mystery" in gap["context"]
    assert gap["job"] == "job:J"
    assert gap["source_tables"] == ["ds:RAW.A"]
    assert gap["end_unknown"] is False
    [s] = data["columns"]["ds:MART.S"].values()
    assert data["gaps"][s["gaps"][0]]["end_unknown"] is True


def test_a_table_with_no_known_column_carries_its_gap_itself(files):
    data = files[1]
    [node] = [n for n in data["nodes"] if n["id"] == "ds:MART.LOST"]
    [gap_id] = node["gap_ids"]
    assert data["gaps"][gap_id]["macro"] == "report"


def test_a_column_the_code_makes_is_generated_and_no_gap(files):
    fields = {
        name.lower(): field
        for name, field in files[1]["columns"]["ds:MART.B"].items()
    }
    assert fields["now"]["generated"] is True
    assert fields["now"]["gaps"] == []
    assert fields["x"]["generated"] is False
