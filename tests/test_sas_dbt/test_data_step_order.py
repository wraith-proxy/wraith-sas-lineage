"""`first.`, `last.`, `retain`, `lag` and the sum statement.

Expected rows are worked out by hand from SAS's rules.
"""

import shutil
from pathlib import Path

import pytest

from .conftest import check_sas, dbt_build, run_sas_dbt, write_inputs

VEHICLE_USAGE = (
    Path(__file__).parent.parent / "fixtures" / "mi" / "vehicle_usage"
)


def test_the_vehicle_usage_program_gives_its_tables(tmp_path):
    folder = tmp_path / "vehicle_usage"
    shutil.copytree(VEHICLE_USAGE, folder)
    checked = check_sas(folder, tmp_path / "work")
    assert checked.passed, checked.message


def _trip(trip_id, route, stop, riders):
    return {
        "trip_id": trip_id,
        "route": route,
        "stop": stop,
        "riders": riders,
    }


TRIPS = [
    _trip(1, "R1", 1, 5),
    _trip(2, "R1", 2, ""),
    _trip(3, "R1", "", 4),
    _trip(4, "R2", 1, 10),
    _trip(5, "R2", 2, 1),
]
TIED = [_trip(1, "R1", 1, 5), _trip(2, "R1", 1, 6)]

PROGRAM = """\
proc sort data=ods.trip out=trips;
  by route stop;
run;

data mart.running;
  set trips;
  retain fare 2 trip_id;
  total + riders;
  if riders > 4 then busy + 1;
  two_back = lag2(riders);
  change = dif(riders);
  charge = riders * fare;
run;

data mart.ends;
  set trips;
  by route;
  is_first = first.route;
  is_last = last.route;
  retain opening;
  if first.route then opening = stop;
run;

proc sort data=ods.trip out=backwards;
  by descending route descending stop;
run;

data mart.back;
  set backwards;
  earlier = lag(trip_id);
run;
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    result, project = run_sas_dbt(
        {"o.sas": PROGRAM}, tmp_path_factory.mktemp("order")
    )
    assert result.exit_code == 0, result.output
    write_inputs(project, {"ods.trip": TRIPS})
    done = dbt_build(project)
    assert done.returncode == 0, done.stdout

    class Out:
        def rows(self, table, column):
            from .conftest import Built

            found = Built(project, "").rows(table)
            return [r[column] for r in sorted(found, key=_order)]

        def sql(self, table):
            return next(project.rglob(f"models/**/{table}.sql")).read_text()

    return Out()


def _order(row):
    return row["trip_id"]


@pytest.mark.parametrize(
    "column, expected",
    [
        # in SAS's order the missing stop of R1 comes first: 3, 1, 2, 4, 5
        ("total", [9, 9, 4, 19, 20]),
        ("busy", [1, 1, 0, 2, 2]),
        ("two_back", [None, 4, None, 5, None]),
        ("change", [1, None, None, None, -9]),
        ("charge", [10, None, 8, 20, 2]),
    ],
)
def test_values_taken_from_the_rows_before(built, column, expected):
    assert built.rows("running", column) == expected


@pytest.mark.parametrize(
    "column, expected",
    [
        ("is_first", [0, 0, 1, 1, 0]),
        ("is_last", [0, 1, 0, 0, 1]),
        ("opening", [None, None, None, 1, 1]),
    ],
)
def test_the_ends_of_a_group(built, column, expected):
    assert built.rows("ends", column) == expected


def test_a_descending_sort_is_followed_and_missing_comes_last(built):
    # read order: 5, 4, 2, 1, 3
    assert built.rows("back", "earlier") == [2, 4, 1, 5, None]


@pytest.mark.parametrize(
    "program",
    [
        "proc sort data=ods.trip out=trips(drop=stop); by route stop; run;\n"
        "data mart.cut; set trips; by route stop; b = first.stop; run;\n",
        "proc sort data=ods.trip out=trips; by route stop; run;\n"
        "data mart.cut; set trips(drop=stop); by route;"
        " b = first.route; run;\n",
    ],
)
def test_a_sort_column_that_is_gone_is_a_stub(tmp_path, program):
    result, project = run_sas_dbt({"g.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    assert (project / "models" / "stubs" / "cut.sql").exists()


def test_a_tie_in_the_order_fails_the_build(tmp_path):
    result, project = run_sas_dbt(
        {
            "t.sas": "proc sort data=ods.trip out=trips; by route stop; run;\n"
            "data mart.tied; set trips; before = lag(riders); run;\n"
        },
        tmp_path,
    )
    assert result.exit_code == 0, result.output
    write_inputs(project, {"ods.trip": TIED})
    done = dbt_build(project)
    assert done.returncode != 0
    assert "unique" in done.stdout


SORTED = "proc sort data=ods.trip out=trips; by route stop; run;\n"
STUBS = {
    "retain that feeds on itself": "retain b 1; b = b * riders;",
    "lag inside a condition": "if riders > 1 then b = lag(riders);",
    "lag in an else": "if riders > 1 then b = 1; else b = lag(riders);",
    "lag after rows are dropped": "if riders > 1; b = lag(riders);",
    "a total read before its sum": "b = total; total + 1;",
    "a kept value set on any row": "retain b; if riders > 1 then b = riders;",
    "first. of no by variable": "by route; b = first.stop;",
    "a lag of a total": "total + 1; b = lag(total);",
    "by another order than the sort": "by stop; b = first.stop;",
    "a row written before a kept value": (
        "by route; retain b; output; if first.route then b = stop;"
    ),
    "a row written before a total": "output; total + 1;",
    "lag of a value the table may lack": (
        "if riders > 1 then y = riders; b = lag(y);"
    ),
}


@pytest.fixture(scope="module")
def stubbed(tmp_path_factory):
    steps = [
        f"data mart.s{i}; set trips; {code} run;\n"
        for i, code in enumerate(STUBS.values())
    ]
    steps.append("data mart.unsorted; set ods.trip; b = lag(riders); run;\n")
    result, project = run_sas_dbt(
        {"s.sas": SORTED + "".join(steps)}, tmp_path_factory.mktemp("stubs")
    )
    assert result.exit_code == 0, result.output
    return project / "models" / "stubs"


@pytest.mark.parametrize(
    "table", [f"s{i}" for i in range(len(STUBS))] + ["unsorted"]
)
def test_what_the_order_does_not_settle_is_a_stub(stubbed, table):
    assert (stubbed / f"{table}.sql").exists()
