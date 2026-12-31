"""PROC APPEND: the columns are matched by name, so the order in which the
two tables list them does not matter. A base the program makes becomes the
whole table; a base it never makes gets only the rows added, and a flag.
`force` and columns that differ are a Stub. The build runs on DuckDB through
`sas-dbt`."""

import pytest

from sas_lineage.translator.program import read_program

from .conftest import run_sas_dbt

TRIPS = [
    {"trip_id": 1, "route_id": "R1", "delay_mins": 5},
    {"trip_id": 2, "route_id": "R1", "delay_mins": 9},
    {"trip_id": 3, "route_id": "R2", "delay_mins": 2},
    {"trip_id": 4, "route_id": "R2", "delay_mins": None},
]

PROGRAMS = {
    "by_name.sas": """\
proc sql;
    create table work.early as
    select trip_id, route_id, delay_mins from ods.trip where trip_id < 3;
    create table work.late as
    select delay_mins, trip_id, route_id from ods.trip where trip_id >= 3;
quit;
proc append base=work.early data=work.late;
run;
proc sql;
    create table mi.all_trips as select * from work.early;
quit;
""",
    "into_a_target.sas": """\
proc sql;
    create table mi.target as
    select trip_id, route_id from ods.trip where trip_id = 1;
    create table work.extra as
    select route_id, trip_id from ods.trip where trip_id > 1;
quit;
proc append base=mi.target data=work.extra(where=(trip_id < 4)) nowarn;
run;
""",
    "thrice.sas": """\
proc sql;
    create table work.p1 as
    select trip_id, route_id from ods.trip where trip_id = 1;
    create table work.p2 as
    select trip_id, route_id from ods.trip where trip_id = 2;
    create table work.p3 as
    select trip_id, route_id from ods.trip where trip_id > 2;
quit;
proc append base=mi.pooled data=work.p1;
run;
proc append base=mi.pooled data=work.p2;
run;
proc append base=mi.pooled data=work.p3;
run;
""",
    "data_options.sas": """\
proc sql;
    create table mi.shaped as
    select trip_id, route_id from ods.trip where trip_id = 1;
    create table work.odd as
    select delay_mins, trip_id as tid, route_id, route_id as spare
    from ods.trip where trip_id > 1;
quit;
proc append base=mi.shaped
    data=work.odd(drop=spare delay_mins rename=(tid=trip_id));
run;
""",
    "new_base.sas": """\
proc sql;
    create table work.chunk as select trip_id from ods.trip;
quit;
proc append base=mi.fresh data=work.chunk;
run;
""",
}


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(PROGRAMS, {"ods.trip": TRIPS})


def test_columns_are_matched_by_name_not_by_place(built):
    assert built.build.returncode == 0, built.build.stdout
    got = sorted(built.rows("all_trips"), key=lambda r: r["trip_id"])
    assert got == [
        {"trip_id": 1, "route_id": "R1", "delay_mins": 5},
        {"trip_id": 2, "route_id": "R1", "delay_mins": 9},
        {"trip_id": 3, "route_id": "R2", "delay_mins": 2},
        {"trip_id": 4, "route_id": "R2", "delay_mins": None},
    ]


def test_a_target_a_program_wrote_takes_the_appended_rows(built):
    got = sorted(built.rows("target"), key=lambda r: r["trip_id"])
    assert got == [
        {"trip_id": 1, "route_id": "R1"},
        {"trip_id": 2, "route_id": "R1"},
        {"trip_id": 3, "route_id": "R2"},
    ]


def test_a_base_the_program_never_makes_gets_only_the_added_rows(built):
    # The rows already in the table are not known to the program, so they
    # are not in the model; the report says so.
    assert sorted(r["trip_id"] for r in built.rows("fresh")) == [1, 2, 3, 4]
    report = built.file("report.md")
    line = next(x for x in report.splitlines() if "append-to-outside" in x)
    assert "mi.fresh" in line and "already in the table" in line


def test_only_a_base_nobody_makes_is_marked_as_only_adding_rows():
    program = read_program(
        "a.sas", PROGRAMS["by_name.sas"] + PROGRAMS["new_base.sas"]
    )
    appended = {
        (s.output.name, s.appends)
        for s in program.steps
        if s.statements[-1].keyword != "quit"
        or s.output.name in {"early", "fresh"}
    }
    assert ("early", False) in appended
    assert ("fresh", True) in appended
    fresh = next(s for s in program.steps if s.output.name == "fresh")
    assert fresh.key == ()


STUBS = {
    "force": (
        "proc sql;\n    create table work.a as select trip_id from ods.trip;\n"
        "    create table work.b as select trip_id from ods.trip;\nquit;\n"
        "proc append base=work.a data=work.b force;\nrun;\n",
        "force",
    ),
    "differ": (
        "proc sql;\n    create table work.a as select trip_id from ods.trip;\n"
        "    create table work.b as select trip_id, route_id from ods.trip;\n"
        "quit;\nproc append base=work.a data=work.b;\nrun;\n",
        "route_id",
    ),
    "rename_onto_a_name": (
        "proc sql;\n    create table work.a as select trip_id, route_id"
        " from ods.trip;\n    create table work.b as select trip_id as tid,"
        " route_id from ods.trip;\nquit;\n"
        "proc append base=work.a data=work.b(rename=(tid=route_id));\n"
        "run;\n",
        "another column has",
    ),
    "options_leave_columns_differing": (
        "proc sql;\n    create table work.a as select trip_id from ods.trip;"
        "\n    create table work.b as select trip_id, route_id from ods.trip;"
        "\nquit;\nproc append base=work.a data=work.b(keep=route_id);\n"
        "run;\n",
        "differ",
    ),
    "unknown_columns": (
        "proc append base=work.a data=work.b;\nrun;\n",
        "columns",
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


def test_appending_twice_to_an_outside_table_keeps_both_sets_of_rows():
    program = read_program("a.sas", PROGRAMS["thrice.sas"])
    mine = [s for s in program.steps if s.output.name == "pooled"]
    assert len(mine) == 3
    assert all(s.appends for s in mine)
    assert all(
        any(f.code == "append-to-outside" for f in s.flags) for s in mine
    )


def test_three_appends_to_an_outside_table_build_all_rows(built):
    assert sorted(r["trip_id"] for r in built.rows("pooled")) == [1, 2, 3, 4]


def test_keep_drop_and_rename_on_data_apply_before_the_names_are_matched(
    built,
):
    got = sorted(built.rows("shaped"), key=lambda r: r["trip_id"])
    assert got == [
        {"trip_id": 1, "route_id": "R1"},
        {"trip_id": 2, "route_id": "R1"},
        {"trip_id": 3, "route_id": "R2"},
        {"trip_id": 4, "route_id": "R2"},
    ]
