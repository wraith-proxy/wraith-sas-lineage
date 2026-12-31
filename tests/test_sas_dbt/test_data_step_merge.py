"""`merge`, `update` and hash look-ups, through `sas-dbt` and DuckDB.

Expected rows are worked out by hand from SAS's rules.
"""

import shutil
from pathlib import Path

import pytest

from .conftest import check_sas, dbt_build, run_sas_dbt, write_inputs

SHIFT_PAY = Path(__file__).parent.parent / "fixtures" / "mi" / "shift_pay"


def test_the_shift_pay_program_gives_its_table_and_its_stub(tmp_path):
    folder = tmp_path / "shift_pay"
    shutil.copytree(SHIFT_PAY, folder)
    checked = check_sas(folder, tmp_path / "work")
    assert checked.outcome("shift_pay") == ("pass", ""), checked.message
    stubs = tmp_path / "work" / "project" / "models" / "stubs"
    stub = (stubs / "shift_allowances.sql").read_text()
    assert "many-to-many merge" in stub


TRIP = [
    {"trip_id": 1, "route": "R1", "note": "a"},
    {"trip_id": 2, "route": "R1", "note": "b"},
    {"trip_id": 3, "route": "R2", "note": "c"},
    {"trip_id": 4, "route": "R3", "note": "d"},
]
ROUTE = [
    {"route": "R1", "note": "north"},
    {"route": "R2", "note": "south"},
    {"route": "R4", "note": "east"},
]
FARE = [
    {"trip_id": 1, "fare": 2, "zone": "A"},
    {"trip_id": 2, "fare": 3, "zone": "B"},
]
FIX = [
    {"trip_id": 2, "fare": "", "zone": "C"},
    {"trip_id": 5, "fare": 9, "zone": "D"},
]
INPUTS = {
    "ods.trip": TRIP,
    "ods.route": ROUTE,
    "ods.fare": FARE,
    "ods.fix": FIX,
}

PROGRAM = """\
proc sort data=ods.trip(keep=trip_id route note) out=trips;
  by route trip_id;
run;
proc sort data=ods.route(keep=route note) out=routes;
  by route;
run;
proc sort data=ods.fare(keep=trip_id fare zone) out=fares;
  by trip_id;
run;
proc sort data=ods.fix(keep=trip_id fare zone) out=fixes;
  by trip_id;
run;

data mart.many_first;
  merge trips routes;
  by route;
run;

data mart.one_first;
  merge routes(in=r) trips(in=t);
  by route;
  has_route = r;
  has_trip = t;
run;

data mart.fixed;
  update fares fixes;
  by trip_id;
run;
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    result, project = run_sas_dbt(
        {"m.sas": PROGRAM}, tmp_path_factory.mktemp("merge")
    )
    assert result.exit_code == 0, result.output
    write_inputs(project, INPUTS)
    return project


def rows(project, table, order):
    import duckdb

    found = duckdb.connect(str(next(project.rglob("*.duckdb"))))
    try:
        cursor = found.execute(f'select * from "{table}" order by {order}')
        names = [c[0] for c in cursor.description]
        return names, cursor.fetchall()
    finally:
        found.close()


def test_a_shared_column_takes_the_later_value_on_the_first_row(built):
    run = dbt_build(built)
    assert run.returncode == 0, run.stdout
    # R1 has two trips: only its first row takes the route's note
    assert rows(built, "many_first", "route, trip_id") == (
        ["trip_id", "route", "note"],
        [
            (1, "R1", "north"),
            (2, "R1", "b"),
            (3, "R2", "south"),
            (4, "R3", "d"),
            (None, "R4", "east"),
        ],
    )
    # listed first, the one side is overwritten on every row
    assert rows(built, "one_first", "route, trip_id") == (
        ["route", "note", "trip_id", "has_route", "has_trip"],
        [
            ("R1", "a", 1, 1, 1),
            ("R1", "b", 2, 1, 1),
            ("R2", "c", 3, 1, 1),
            ("R3", "d", 4, 0, 1),
            ("R4", "east", None, 1, 0),
        ],
    )


def test_update_keeps_a_value_the_transaction_leaves_missing(built):
    assert dbt_build(built).returncode == 0
    assert rows(built, "fixed", "trip_id") == (
        ["trip_id", "fare", "zone"],
        [(1, 2, "A"), (2, 3, "C"), (5, 9, "D")],
    )


def test_a_key_repeated_on_the_one_side_fails_the_build(built):
    write_inputs(built, {"ods.route": [*ROUTE, ROUTE[0]]})
    run = dbt_build(built)
    write_inputs(built, {"ods.route": ROUTE})
    assert run.returncode != 0
    assert "unique_by" in run.stdout


def test_an_unnamed_shared_column_fails_the_build(tmp_path):
    program = """\
proc sort data=ods.trip out=trips;
  by route;
run;
proc sort data=ods.route out=routes;
  by route;
run;
data mart.joined;
  merge trips(in=a) routes;
  by route;
  if a;
run;
"""
    result, project = run_sas_dbt({"m.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    write_inputs(project, INPUTS)
    run = dbt_build(project)
    assert run.returncode != 0
    assert "shares_no_column" in run.stdout


@pytest.mark.parametrize(
    ("body", "named"),
    [
        ("merge ods.trip ods.route;", "no by statement"),
        (
            "set ods.trip ods.route; by route;",
            "does not follow one table's set",
        ),
        (
            "merge ods.trip(keep=route) ods.route(keep=route note); "
            "by route; note = 'x';",
            "keeps a variable a merge read",
        ),
    ],
)
def test_a_merge_it_cannot_translate_is_a_stub(tmp_path, body, named):
    program = f"data mart.s;\n  {body}\nrun;\n"
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    assert named in (project / "models/stubs/s.sql").read_text()


def test_a_hash_miss_leaves_a_variable_the_table_lacks_missing(tmp_path):
    program = """\
data mart.looked;
  set ods.trip;
  if _n_ = 1 then do;
    declare hash areas(dataset: 'ods.area');
    areas.defineKey('route');
    areas.defineData('area');
    areas.defineDone();
  end;
  rc = areas.find();
run;
"""
    result, project = run_sas_dbt({"h.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    area = [{"route": "R1", "area": "north"}]
    write_inputs(project, {"ods.trip": TRIP, "ods.area": area})
    run = dbt_build(project)
    assert run.returncode == 0, run.stdout
    names, found = rows(project, "looked", "trip_id")
    values = [dict(zip(names, row, strict=True)) for row in found]
    assert [v["area"] for v in values] == ["north", "north", None, None]
    assert [v["rc"] for v in values] == [0, 0, 1, 1]
