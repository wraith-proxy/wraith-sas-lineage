"""The WORK trails in the viewer data: the ones `sas-trace` shows, read from
the provenance.json beside the events file. Worked out from the SAS by hand."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.viewer.cli import main as sas_viewer_data
from tests.test_viewer.test_core_js import run

# WORK.A feeds the mart. WORK.SPARE goes nowhere. WORK.T is made by a macro
# nobody supplied and WORK.U is read from it. Nothing says what is in
# WORK.LOST, which WORK.W copies.
JOB = """\
libname raw '/r';
libname mart '/m';
data work.a; set raw.a(keep=x y); run;
data mart.b; set work.a(keep=x); run;
data work.spare; set work.a(keep=y); z = y * 2; run;
%mystery(in=work.a, out=work.t);
data work.u; set work.t(keep=x); run;
%report(data=work.lost);
data work.w; set work.lost; run;
"""
OTHER = """\
libname raw '/r';
data work.spare; set raw.c(keep=w); run;
"""


def build(tmp, jobs, provenance="provenance.json") -> dict:
    (tmp / "jobs").mkdir()
    for name, text in jobs.items():
        (tmp / "jobs" / f"{name}.sas").write_text(text)
    p, ol, viewer = (tmp / n for n in (provenance, "ol.json", "v.json"))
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
    return json.loads(viewer.read_text())


@pytest.fixture(scope="module")
def data(tmp_path_factory) -> dict:
    return build(tmp_path_factory.mktemp("work"), {"J": JOB})


def fields(data, table) -> dict:
    return {k.lower(): v for k, v in data["columns"][f"ds:{table}"].items()}


def sources(data, table, column) -> set:
    return {
        (i["ds"], i["field"].lower())
        for i in fields(data, table)[column]["inputs"]
    }


def temporary(data) -> set:
    return {n["name"] for n in data["nodes"] if n.get("temporary")}


def test_a_work_trail_runs_back_to_its_sources(data):
    assert sources(data, "WORK.SPARE", "y") == {("ds:RAW.A", "y")}
    assert sources(data, "WORK.SPARE", "z") == {("ds:RAW.A", "y")}
    assert ["ds:RAW.A", "job:J"] in data["edges"]
    assert ["job:J", "ds:WORK.SPARE"] in data["edges"]


def test_temporary_tables_are_marked(data):
    assert temporary(data) == {
        "WORK.SPARE",
        "WORK.T",
        "WORK.U",
        "WORK.LOST",
        "WORK.W",
    }
    assert data["default_focus"].split(":")[1] not in temporary(data)


def test_a_mart_trail_still_goes_straight_to_its_source(data):
    assert sources(data, "MART.B", "x") == {("ds:RAW.A", "x")}


def test_a_work_table_keeps_its_table_gap(data):
    [node] = [n for n in data["nodes"] if n["id"] == "ds:WORK.LOST"]
    [gap_id] = node["gap_ids"]
    assert data["gaps"][gap_id]["macro"] == "report"


def test_a_work_column_carries_the_gap_behind_it(data):
    assert sources(data, "WORK.U", "x") == {("ds:WORK.T", "x")}
    [gap_id] = fields(data, "WORK.U")["x"]["gaps"]
    assert fields(data, "WORK.T")["x"]["gaps"] == [gap_id]
    assert data["gaps"][gap_id]["macro"] == "mystery"


def test_two_jobs_with_one_work_name_stay_two_tables(tmp_path):
    data = build(tmp_path, {"J": JOB, "K": OTHER})
    assert {"WORK.SPARE@J", "WORK.SPARE@K"} <= temporary(data)
    assert "ds:WORK.SPARE" not in data["columns"]
    assert sources(data, "WORK.SPARE@K", "w") == {("ds:RAW.C", "w")}


def test_no_provenance_beside_the_events_no_work_table(tmp_path):
    data = build(tmp_path, {"J": JOB}, provenance="p.json")
    assert temporary(data) == set()
    assert not [n for n in data["nodes"] if n["name"].startswith("WORK.")]


def test_the_card_says_the_table_is_temporary(data, tmp_path):
    cards = run(
        "C.graph(data, C.parseHash('#q=WORK.SPARE.y')).cards"
        ".map(c => [c.name, c.temporary])",
        data,
        scratch_dir=tmp_path,
    )
    assert dict(cards) == {"WORK.SPARE": True, "RAW.A": False}
