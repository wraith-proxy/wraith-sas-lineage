"""PROC FREQ with `tables ... / out=`: `COUNT` and `PERCENT`, how a missing
level and `missing` change both, and what a `weight` statement does. Rows
are worked out by hand from the SAS documentation; the build runs on DuckDB
through `sas-dbt`."""

from math import isclose

import pytest

from .conftest import run_sas_dbt

TRIPS = [
    {"trip_id": 1, "route_id": "R1", "shift": "AM", "pax": 2},
    {"trip_id": 2, "route_id": "R1", "shift": "AM", "pax": 3},
    {"trip_id": 3, "route_id": "R1", "shift": "PM", "pax": 1},
    {"trip_id": 4, "route_id": "R2", "shift": "AM", "pax": 4},
    {"trip_id": 5, "route_id": "R2", "shift": None, "pax": 0},
    {"trip_id": 6, "route_id": None, "shift": "PM", "pax": 5},
    {"trip_id": 7, "route_id": "R1", "shift": "AM", "pax": None},
    {"trip_id": 8, "route_id": "R3", "shift": "AM", "pax": -1},
]

DEPOTS = [
    {"depot": "N", "shift": "AM", "pax": 1},
    {"depot": "N", "shift": "AM", "pax": 2},
    {"depot": "N", "shift": "PM", "pax": 3},
    {"depot": "S", "shift": "AM", "pax": 4},
    {"depot": "S", "shift": None, "pax": 5},
    {"depot": None, "shift": "AM", "pax": 6},
]

PROGRAMS = {
    "one_way.sas": """\
proc freq data=ods.trip(where=(trip_id < 8)) noprint;
    tables route_id / out=mi.by_route;
run;
proc freq data=ods.trip(where=(trip_id < 8)) noprint;
    tables route_id / missing out=mi.by_route_missing;
run;
""",
    "two_way.sas": """\
proc freq data=ods.trip(where=(trip_id < 8));
    tables route_id*shift / out=mi.cells nocum norow nocol;
    tables route_id*shift / missing out=mi.cells_missing;
run;
""",
    "weighted.sas": """\
proc freq data=ods.trip(where=(trip_id < 8)) noprint;
    tables route_id / out=mi.weighted;
    weight pax;
run;
proc freq data=ods.trip(where=(trip_id < 8)) noprint;
    tables route_id / missing out=mi.weighted_missing;
    weight pax;
run;
proc freq data=ods.trip(where=(trip_id in (1, 8))) noprint;
    tables route_id / out=mi.negative;
    weight pax;
run;
""",
    "by.sas": """\
proc sort data=ods.trip out=work.in_order;
    by route_id;
run;
proc freq data=work.in_order(where=(trip_id < 8)) noprint;
    by route_id;
    tables shift / out=mi.shifts_by_route;
run;
""",
    "options.sas": """\
proc freq data=ods.trip noprint;
    tables shift / out=mi.shifts(rename=(count=trips) drop=percent);
    where route_id = 'R1';
run;
""",
    "depots.sas": """\
proc freq data=ods.depots;
    tables depot / out=mi.depot_counts;
run;
proc freq data=ods.depots;
    tables depot / missing out=mi.depot_counts_missing;
run;
proc freq data=ods.depots;
    tables depot*shift / out=mi.depot_shift;
run;
proc freq data=ods.depots;
    tables depot / out=mi.depot_weighted;
    weight pax;
run;
proc freq data=ods.depots(where=(depot is not null)) noprint;
    tables depot / out=mi.depot_complete;
run;
""",
    "prints.sas": """\
proc freq data=ods.trip;
    tables route_id shift;
run;
""",
}


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(PROGRAMS, {"ods.trip": TRIPS, "ods.depots": DEPOTS})


def by(rows, *keys):
    return {tuple(r[k] for k in keys): r for r in rows}


def test_a_one_way_table_writes_the_missing_level_outside_the_percentages(
    built,
):
    # SAS's Missing Values page: "The TABLES statement OUT= data set
    # includes an observation that contains the missing value frequency";
    # missing values are not in the percentages.
    # https://support.sas.com/documentation/cdl/en/statug/63962/HTML/default/statug_freq_sect016.htm
    assert built.build.returncode == 0, built.build.stdout
    rows = by(built.rows("by_route"), "route_id")
    assert {k: v["COUNT"] for k, v in rows.items()} == {
        ("R1",): 4,
        ("R2",): 2,
        (None,): 1,
    }
    assert isclose(rows[("R1",)]["PERCENT"], 100 * 4 / 6)
    assert isclose(rows[("R2",)]["PERCENT"], 100 * 2 / 6)
    assert rows[(None,)]["PERCENT"] is None


def test_five_depots_and_one_missing_give_three_rows(built):
    rows = by(built.rows("depot_counts"), "depot")
    assert {k: v["COUNT"] for k, v in rows.items()} == {
        (None,): 1,
        ("N",): 3,
        ("S",): 2,
    }
    assert rows[(None,)]["PERCENT"] is None
    assert isclose(rows[("N",)]["PERCENT"], 60)
    assert isclose(rows[("S",)]["PERCENT"], 40)


def test_with_missing_the_depot_level_is_like_any_other(built):
    rows = by(built.rows("depot_counts_missing"), "depot")
    assert isclose(rows[(None,)]["PERCENT"], 100 / 6)
    assert isclose(rows[("N",)]["PERCENT"], 50)


def test_no_missing_value_means_no_extra_row(built):
    rows = by(built.rows("depot_complete"), "depot")
    assert set(rows) == {("N",), ("S",)}
    assert isclose(rows[("N",)]["PERCENT"], 60)


def test_a_two_way_table_writes_each_combination_with_a_missing_value(built):
    rows = by(built.rows("depot_shift"), "depot", "shift")
    assert {k: v["COUNT"] for k, v in rows.items()} == {
        ("N", "AM"): 2,
        ("N", "PM"): 1,
        ("S", "AM"): 1,
        ("S", None): 1,
        (None, "AM"): 1,
    }
    assert isclose(rows[("N", "AM")]["PERCENT"], 50)
    assert isclose(rows[("N", "PM")]["PERCENT"], 25)
    assert isclose(rows[("S", "AM")]["PERCENT"], 25)
    assert rows[("S", None)]["PERCENT"] is None
    assert rows[(None, "AM")]["PERCENT"] is None


def test_a_weighted_table_counts_the_weight_of_the_missing_level(built):
    rows = by(built.rows("depot_weighted"), "depot")
    assert {k: v["COUNT"] for k, v in rows.items()} == {
        (None,): 6,
        ("N",): 6,
        ("S",): 9,
    }
    assert rows[(None,)]["PERCENT"] is None
    assert isclose(rows[("N",)]["PERCENT"], 100 * 6 / 15)


def test_missing_makes_a_level_and_enters_the_percentages(built):
    rows = by(built.rows("by_route_missing"), "route_id")
    assert {k: v["COUNT"] for k, v in rows.items()} == {
        ("R1",): 4,
        ("R2",): 2,
        (None,): 1,
    }
    assert isclose(rows[("R1",)]["PERCENT"], 100 * 4 / 7)
    assert isclose(rows[(None,)]["PERCENT"], 100 / 7)


def test_a_two_way_row_missing_either_variable_has_no_percent(built):
    rows = by(built.rows("cells"), "route_id", "shift")
    assert {k: v["COUNT"] for k, v in rows.items()} == {
        ("R1", "AM"): 3,
        ("R1", "PM"): 1,
        ("R2", "AM"): 1,
        ("R2", None): 1,
        (None, "PM"): 1,
    }
    assert isclose(rows[("R1", "AM")]["PERCENT"], 60)
    assert isclose(rows[("R1", "PM")]["PERCENT"], 20)
    assert rows[("R2", None)]["PERCENT"] is None


def test_missing_keeps_every_cell_of_a_two_way_table(built):
    rows = by(built.rows("cells_missing"), "route_id", "shift")
    assert {k: v["COUNT"] for k, v in rows.items()} == {
        ("R1", "AM"): 3,
        ("R1", "PM"): 1,
        ("R2", "AM"): 1,
        ("R2", None): 1,
        (None, "PM"): 1,
    }
    assert isclose(rows[("R2", None)]["PERCENT"], 100 / 7)


def test_a_weight_statement_counts_the_weight_not_the_row(built):
    # Weight 0 (trip 5) and a missing weight (trip 7) leave the table.
    rows = by(built.rows("weighted"), "route_id")
    assert {k: v["COUNT"] for k, v in rows.items()} == {
        ("R1",): 6,
        ("R2",): 4,
        (None,): 5,
    }
    assert isclose(rows[("R1",)]["PERCENT"], 60)
    assert rows[(None,)]["PERCENT"] is None
    missing = by(built.rows("weighted_missing"), "route_id")
    assert {k: v["COUNT"] for k, v in missing.items()} == {
        ("R1",): 6,
        ("R2",): 4,
        (None,): 5,
    }
    assert isclose(missing[(None,)]["PERCENT"], 100 / 3)


def test_a_negative_weight_leaves_percent_missing(built):
    rows = by(built.rows("negative"), "route_id")
    assert {k: v["COUNT"] for k, v in rows.items()} == {
        ("R1",): 2,
        ("R3",): -1,
    }
    assert {v["PERCENT"] for v in rows.values()} == {None}
    assert "negative weight" in built.file("report.md")


def test_by_groups_have_their_own_percentages(built):
    rows = by(built.rows("shifts_by_route"), "route_id", "shift")
    assert rows[("R1", "AM")]["COUNT"] == 3
    assert isclose(rows[("R1", "AM")]["PERCENT"], 75)
    assert isclose(rows[("R2", "AM")]["PERCENT"], 100)
    assert (None, "PM") in rows and isclose(rows[(None, "PM")]["PERCENT"], 100)
    assert rows[("R2", None)]["COUNT"] == 1
    assert rows[("R2", None)]["PERCENT"] is None


def test_the_where_statement_and_output_options_are_read(built):
    rows = built.rows("shifts")
    assert sorted((r["shift"], r["trips"]) for r in rows) == [
        ("AM", 3),
        ("PM", 1),
    ]
    assert "PERCENT" not in rows[0] and "COUNT" not in rows[0]


STUBS = {
    "format": (
        "proc freq data=ods.trip noprint;\n    tables shift / out=mi.f;\n"
        "    format shift $shiftfmt.;\nrun;\n",
        "format statement",
    ),
    "outpct": (
        "proc freq data=ods.trip noprint;\n"
        "    tables route_id*shift / outpct out=mi.o;\nrun;\n",
        "outpct",
    ),
    "sparse": (
        "proc freq data=ods.trip noprint;\n"
        "    tables route_id*shift / sparse out=mi.o;\nrun;\n",
        "sparse",
    ),
    "two_requests": (
        "proc freq data=ods.trip noprint;\n"
        "    tables route_id shift / out=mi.o;\nrun;\n",
        "out=",
    ),
    "output_statement": (
        "proc freq data=ods.trip noprint;\n"
        "    tables route_id / out=mi.o;\n    output out=mi.stats n;\nrun;\n",
        "output statement",
    ),
    "zeros": (
        "proc freq data=ods.trip noprint;\n"
        "    tables route_id / out=mi.o;\n    weight pax / zeros;\nrun;\n",
        "zeros",
    ),
    # SAS reads the replaced request too, and fails on it
    "replaced_request": (
        "proc freq data=ods.trip(keep=pax) noprint;\n"
        "    tables shift / out=mi.o;\n    tables pax / out=mi.o;\nrun;\n",
        "keep=",
    ),
}


@pytest.mark.parametrize("name", STUBS)
def test_what_is_not_handled_is_a_stub_that_names_it(name, tmp_path):
    program, word = STUBS[name]
    result, project = run_sas_dbt({f"{name}.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    stubs = list((project / "models/stubs").glob("*.sql"))
    assert stubs, result.output
    text = "".join(s.read_text() for s in stubs)
    assert "Stub:" in text and word in text


def test_a_freq_with_no_out_prints_and_writes_no_table(tmp_path):
    result, project = run_sas_dbt({"p.sas": PROGRAMS["prints.sas"]}, tmp_path)
    assert "3 not translated" in result.output
    assert not list((project / "models").rglob("*.sql"))


@pytest.mark.parametrize(
    "request_", ["route_id * shift", "route_id\n*shift", "route_id*\nshift"]
)
def test_spaces_beside_the_star_write_the_same_model(request_, tmp_path):
    models = []
    for number, spelled in enumerate(["route_id*shift", request_]):
        program = (
            "proc freq data=ods.trip noprint;\n"
            f"    tables {spelled} / out=mi.cells;\nrun;\n"
        )
        result, project = run_sas_dbt(
            {"p.sas": program}, tmp_path / str(number)
        )
        assert result.exit_code == 0, result.output
        assert not list((project / "models").glob("stubs/*.sql"))
        models.append(
            {
                p.name: p.read_text()
                for p in (project / "models").rglob("*.sql")
            }
        )
    assert models[0] == models[1]
