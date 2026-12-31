"""PROC SORT: a plain sort changes no rows; `nodupkey` keeps the first row of
each key. Expected rows are worked out by hand from SAS's rules, and the
build runs on DuckDB through `sas-dbt`."""

import pytest

from .conftest import run_sas_dbt

TRIPS = [
    {"trip_id": 1, "route_id": "R1", "driver": "Ann", "delay_mins": 5},
    {"trip_id": 2, "route_id": "R1", "driver": "Bob", "delay_mins": 9},
    {"trip_id": 3, "route_id": "R2", "driver": "Cy", "delay_mins": 2},
    {"trip_id": 4, "route_id": "R2", "driver": "Dee", "delay_mins": None},
    {"trip_id": 5, "route_id": None, "driver": "Eve", "delay_mins": 4},
    {"trip_id": 1, "route_id": "R1", "driver": "Ann", "delay_mins": 5},
]

PROGRAMS = {
    "plain.sas": """\
proc sort data=ods.trip out=mi.sorted_trips;
    by route_id descending delay_mins;
run;
""",
    "in_place.sas": """\
proc sql;
    create table mi.copied as select trip_id, route_id from ods.trip;
quit;
proc sort data=mi.copied;
    by route_id;
run;
""",
    "keeps_best.sas": """\
proc sort data=ods.trip out=work.by_delay;
    by route_id descending delay_mins;
run;
proc sort data=work.by_delay out=mi.worst nodupkey;
    by route_id;
run;
""",
    "all_keys.sas": """\
proc sort data=ods.trip out=mi.distinct_trips nodupkey;
    by _all_;
run;
""",
    "tie.sas": """\
proc sort data=ods.trip out=mi.one_per_route nodupkey;
    by route_id;
run;
""",
    "dupout.sas": """\
proc sort data=ods.trip out=mi.firsts dupout=mi.later nodupkey;
    by trip_id;
run;
""",
    "options.sas": """\
proc sort data=ods.trip(where=(delay_mins > 3) keep=trip_id delay_mins)
          out=mi.slow;
    by trip_id;
run;
proc sort data=ods.trip out=mi.on_r1;
    by trip_id;
    where route_id = 'R1';
run;
""",
}


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(PROGRAMS, {"ods.trip": TRIPS})


def ordered(rows, key="trip_id"):
    return sorted(rows, key=lambda r: tuple(str(r[k]) for k in key.split()))


def test_a_plain_sort_changes_no_rows(built):
    assert built.build.returncode == 0, built.build.stdout
    got = ordered(built.rows("sorted_trips"), "trip_id driver")
    assert got == ordered(TRIPS, "trip_id driver")


def test_a_sort_without_out_overwrites_the_table_with_the_same_rows(built):
    got = ordered(built.rows("copied"), "trip_id route_id")
    assert got == ordered(
        [{"trip_id": r["trip_id"], "route_id": r["route_id"]} for r in TRIPS],
        "trip_id route_id",
    )


def test_nodupkey_keeps_the_first_row_of_a_key_in_the_earlier_sort(built):
    # R1 sorted by delay descending starts with trip 2 (9); R2 with trip 3
    # (2, as a missing delay is lowest and so last); the missing route is
    # one row.
    got = {r["trip_id"] for r in built.rows("worst")}
    assert got == {2, 3, 5}


def test_nodupkey_on_every_column_is_distinct(built):
    got = ordered(built.rows("distinct_trips"))
    assert got == ordered(TRIPS[:5])


def test_nodupkey_on_a_key_keeps_one_row_per_key_and_says_the_tie_is_open(
    built,
):
    routes = [r["route_id"] for r in built.rows("one_per_route")]
    assert sorted(routes, key=str) == [None, "R1", "R2"]
    report = built.file("report.md")
    assert "nodupkey" in report and "mi.one_per_route" in report


def test_dupout_is_a_second_table_of_the_rows_taken_out(built):
    kept = built.rows("firsts")
    later = built.rows("later")
    assert sorted(r["trip_id"] for r in kept) == [1, 2, 3, 4, 5]
    assert [r["trip_id"] for r in later] == [1]


def test_where_keep_and_the_where_statement_are_read(built):
    slow = ordered(built.rows("slow"))
    assert slow == [
        {"trip_id": 1, "delay_mins": 5},
        {"trip_id": 1, "delay_mins": 5},
        {"trip_id": 2, "delay_mins": 9},
        {"trip_id": 5, "delay_mins": 4},
    ]
    assert {r["trip_id"] for r in built.rows("on_r1")} == {1, 2}


STUBS = {
    "noduprecs.sas": (
        "proc sort data=ods.trip out=mi.nd noduprecs;\n"
        "    by route_id;\nrun;\n",
        "noduprecs",
    ),
    "obs.sas": (
        "proc sort data=ods.trip(obs=3) out=mi.first_three;\n"
        "    by trip_id;\nrun;\n",
        "obs=",
    ),
    "odd_statement.sas": (
        "proc sort data=ods.trip out=mi.odd;\n"
        "    by trip_id;\n    label driver = 'x';\nrun;\n",
        "label statement",
    ),
    "odd_option.sas": (
        "proc sort data=ods.trip out=mi.linguistic sortseq=linguistic;\n"
        "    by trip_id;\nrun;\n",
        "sortseq",
    ),
}


@pytest.mark.parametrize("name", STUBS)
def test_what_is_not_handled_is_a_stub_that_names_it(name, tmp_path):
    program, word = STUBS[name]
    result, project = run_sas_dbt({name: program}, tmp_path)
    assert result.exit_code == 0, result.output
    stub = next((project / "models/stubs").glob("*.sql")).read_text()
    assert "Stub:" in stub and word in stub


def test_a_sort_with_no_by_statement_is_a_stub(tmp_path):
    result, project = run_sas_dbt(
        {"x.sas": "proc sort data=ods.trip out=mi.x; run;\n"}, tmp_path
    )
    stub = next((project / "models/stubs").glob("*.sql")).read_text()
    assert "by statement" in stub
