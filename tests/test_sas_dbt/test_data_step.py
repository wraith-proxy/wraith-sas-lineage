"""DATA steps that work row by row, through `sas-dbt` and a DuckDB build.

Expected rows are worked out by hand from SAS's rules. Many small steps
share one build; each test asserts on its own table.
"""

import re

import pytest

from .conftest import run_sas_dbt

TRIPS = [
    {
        "trip_id": 1,
        "route_id": "R1",
        "delay_mins": 7,
        "fare": 2.5,
        "status": "LATE",
    },
    {
        "trip_id": 2,
        "route_id": "R1",
        "delay_mins": "",
        "fare": 3.0,
        "status": "ONTIME",
    },
    {
        "trip_id": 3,
        "route_id": "R2",
        "delay_mins": 2,
        "fare": 4.0,
        "status": "",
    },
    {
        "trip_id": 4,
        "route_id": "R2",
        "delay_mins": 9,
        "fare": "",
        "status": "LATE",
    },
]

ROWS = """\
libname ods '/data/ods';
libname mi '/data/mi';

data mi.late_fares;
    set ods.trip;
    where delay_mins > 1;
    fare_x = fare * 2;
    if fare_x > 5;
    late = delay_mins > 5;
run;

data mi.where_first;
    set ods.trip;
    where delay_mins > 6;
    delay_mins = delay_mins + 10;
run;

data mi.if_after;
    set ods.trip;
    delay_mins = delay_mins + 10;
    if delay_mins > 6;
run;
"""

BRANCHES = """\
data mi.sized;
    length size $ 5;
    set ods.trip;
    if delay_mins >= 5 then size = 'BIG';
    else if delay_mins > 0 then size = 'SMALL';
    else size = 'NONE';
    fare = fare + 1;
    fare = fare * 2;
    keep trip_id size fare;
run;

data mi.cut;
    set ods.trip;
    if delay_mins >= 5 then size = 'BIG';
    else size = 'NONE';
    keep trip_id size;
run;

data mi.on_time mi.late_ones(keep=trip_id delay_mins rename=(delay_mins=mins));
    set ods.trip;
    if delay_mins > 5 then do;
        output mi.late_ones;
    end;
    else output mi.on_time;
run;

data mi.stages;
    set ods.trip(keep=trip_id fare);
    where trip_id <= 2;
    stage = 1;
    output;
    stage = 2;
    fare = fare * 10;
    output;
run;

data mi.snap;
    set ods.trip(keep=trip_id fare);
    output;
    if fare > 3;
    flag = 1;
    output;
run;

data mi.kept;
    set ods.trip;
    if status = 'LATE' then delete;
    drop route_id delay_mins;
run;
"""

STACKS = """\
proc sql;
    create table mi.trips_a as
    select trip_id, route_id from ods.trip where trip_id <= 2;
    create table mi.trips_b as
    select trip_id, fare from ods.trip where trip_id > 2;
quit;

data mi.stacked;
    set mi.trips_a mi.trips_b;
run;

data mi.stacked_where;
    set mi.trips_a mi.trips_b;
    where trip_id <> 2;
run;

data mi.stacked_rename;
    set mi.trips_a mi.trips_b(rename=(fare=price));
run;
"""

LOOPS = """\
data mi.takings_long(keep=route_id quarter amount);
    set ods.takings(keep=route_id q1 q2 q3);
    array q{3} q1-q3;
    do quarter = 1 to 3;
        amount = q{quarter};
        output;
    end;
run;

data mi.with_total;
    set ods.trip(keep=trip_id) nobs=n;
    where trip_id > 2;
    total = n;
run;

data mi.truth;
    set ods.trip(keep=trip_id delay_mins);
    if delay_mins - 2 then ok = 1; else ok = 0;
    late = delay_mins > 5;
run;

data mi.fixed_count;
    do n = 1 to 3;
        square = n * n;
        output;
    end;
run;
"""

TAKINGS = [
    {"route_id": "R1", "q1": 10, "q2": 20, "q3": ""},
    {"route_id": "R2", "q1": 5, "q2": "", "q3": 7},
]

ORDER = """\
data mi.ordered;
    format total 8.2;
    set ods.trip(keep=trip_id fare);
    total = fare * 2;
    length note $ 4;
    note = 'LONGER';
run;

data mi.star_edit;
    set ods.trip(drop=route_id status);
    delay_mins = delay_mins * 2;
    extra = trip_id + 100;
run;
"""

PROGRAMS = {
    "order.sas": ORDER,
    "rows.sas": ROWS,
    "branches.sas": BRANCHES,
    "stacks.sas": STACKS,
    "loops.sas": LOOPS,
}


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(
        PROGRAMS,
        {
            "ods.trip": TRIPS,
            "ods.takings": TAKINGS,
            "ods.route": [{"route_id": "R1", "km": 12}],
        },
    )


def by_id(rows):
    return sorted(rows, key=lambda r: r["trip_id"])


def test_a_where_subsetting_if_and_assignments_give_the_rows_sas_keeps(built):
    assert built.build.returncode == 0, built.build.stdout
    assert built.rows("late_fares") == [
        {
            "trip_id": 3,
            "route_id": "R2",
            "delay_mins": 2,
            "fare": 4.0,
            "status": None,
            "fare_x": 8.0,
            "late": 0,
        }
    ]


def test_where_filters_before_the_step_and_if_after_the_assignments(built):
    where = by_id(built.rows("where_first"))
    after = by_id(built.rows("if_after"))
    assert [r["trip_id"] for r in where] == [1, 4]
    assert [r["delay_mins"] for r in where] == [17, 19]
    assert [r["trip_id"] for r in after] == [1, 3, 4]
    assert [r["delay_mins"] for r in after] == [17, 12, 19]


def test_if_else_chains_and_assignments_see_the_values_set_above(built):
    assert by_id(built.rows("sized")) == [
        {"trip_id": 1, "fare": 7.0, "size": "BIG"},
        {"trip_id": 2, "fare": 8.0, "size": "NONE"},
        {"trip_id": 3, "fare": 10.0, "size": "SMALL"},
        {"trip_id": 4, "fare": None, "size": "BIG"},
    ]


def test_several_output_tables_each_get_their_rows_and_their_options(built):
    assert by_id(built.rows("late_ones")) == [
        {"trip_id": 1, "mins": 7},
        {"trip_id": 4, "mins": 9},
    ]
    assert [r["trip_id"] for r in by_id(built.rows("on_time"))] == [2, 3]
    assert set(built.rows("on_time")[0]) == {
        "trip_id",
        "route_id",
        "delay_mins",
        "fare",
        "status",
    }


def test_an_output_in_the_middle_writes_that_moment_and_stops_the_last(built):
    rows = sorted(
        built.rows("stages"), key=lambda r: (r["trip_id"], r["stage"])
    )
    assert rows == [
        {"trip_id": 1, "fare": 2.5, "stage": 1},
        {"trip_id": 1, "fare": 25.0, "stage": 2},
        {"trip_id": 2, "fare": 3.0, "stage": 1},
        {"trip_id": 2, "fare": 30.0, "stage": 2},
    ]


def test_an_output_before_a_subsetting_if_keeps_every_row(built):
    rows = sorted(
        built.rows("snap"), key=lambda r: (r["trip_id"], r["flag"] or 0)
    )
    assert rows == [
        {"trip_id": 1, "fare": 2.5, "flag": None},
        {"trip_id": 2, "fare": 3.0, "flag": None},
        {"trip_id": 3, "fare": 4.0, "flag": None},
        {"trip_id": 3, "fare": 4.0, "flag": 1},
        {"trip_id": 4, "fare": None, "flag": None},
    ]


def test_delete_and_the_keep_drop_rename_statements(built):
    rows = by_id(built.rows("kept"))
    assert [r["trip_id"] for r in rows] == [2, 3]
    assert set(rows[0]) == {"trip_id", "fare", "status"}
    assert [r["fare"] for r in rows] == [3.0, 4.0]


def test_a_text_is_cut_to_the_length_its_first_value_gave_it(built):
    assert [r["size"] for r in by_id(built.rows("cut"))] == [
        "BIG",
        "NON",
        "NON",
        "BIG",
    ]


def test_a_length_before_set_puts_the_column_first(built):
    assert list(built.rows("sized")[0]) == ["size", "trip_id", "fare"]
    assert list(built.rows("late_fares")[0])[-2:] == ["fare_x", "late"]


def test_set_with_several_tables_stacks_by_name_and_lacking_is_missing(built):
    rows = by_id(built.rows("stacked"))
    assert rows == [
        {"trip_id": 1, "route_id": "R1", "fare": None},
        {"trip_id": 2, "route_id": "R1", "fare": None},
        {"trip_id": 3, "route_id": None, "fare": 4.0},
        {"trip_id": 4, "route_id": None, "fare": None},
    ]
    assert list(rows[0]) == ["trip_id", "route_id", "fare"]


def test_a_where_and_a_rename_on_stacked_tables(built):
    rows = by_id(built.rows("stacked_where"))
    assert [r["trip_id"] for r in rows] == [1, 3, 4]
    rows = by_id(built.rows("stacked_rename"))
    assert list(rows[0]) == ["trip_id", "route_id", "price"]
    assert [r["price"] for r in rows] == [None, None, 4.0, None]


def test_an_array_and_a_do_loop_with_output_make_one_row_per_turn(built):
    rows = sorted(
        built.rows("takings_long"),
        key=lambda r: (r["route_id"], r["quarter"]),
    )
    assert rows == [
        {"route_id": "R1", "quarter": 1, "amount": 10},
        {"route_id": "R1", "quarter": 2, "amount": 20},
        {"route_id": "R1", "quarter": 3, "amount": None},
        {"route_id": "R2", "quarter": 1, "amount": 5},
        {"route_id": "R2", "quarter": 2, "amount": None},
        {"route_id": "R2", "quarter": 3, "amount": 7},
    ]
    assert list(rows[0]) == ["route_id", "quarter", "amount"]


def test_nobs_counts_the_table_and_ignores_the_where(built):
    rows = by_id(built.rows("with_total"))
    assert rows == [
        {"trip_id": 3, "total": 4},
        {"trip_id": 4, "total": 4},
    ]


def test_a_number_is_true_unless_it_is_zero_or_missing(built):
    rows = by_id(built.rows("truth"))
    assert [r["ok"] for r in rows] == [1, 0, 0, 1]
    assert [r["late"] for r in rows] == [1, 0, 0, 1]


def test_a_step_with_no_set_and_a_loop_writes_each_turn(built):
    rows = sorted(built.rows("fixed_count"), key=lambda r: r["n"])
    assert rows == [
        {"n": 1, "square": 1},
        {"n": 2, "square": 4},
        {"n": 3, "square": 9},
    ]


def stub_reason(tmp_path, body):
    head = "" if body.lstrip().startswith("set ") else "    set ods.trip;\n"
    program = f"data mi.s;\n{head}{body}\nrun;\n"
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    text = (project / "models/stubs/s.sql").read_text()
    return next(
        line for line in text.splitlines() if line.startswith("-- Stub: ")
    )


@pytest.mark.parametrize(
    "body, named",
    [
        ("    modify ods.trip;", "modify"),
        ("    set ods.trip point=n;", "point="),
        ("    do while (x < 3); x + 1; end;", "do while"),
        ("    do until (x > 3); x = x + 1; end;", "do until"),
        ("    if delay_mins = .A then x = 1;", ".A"),
        ("    if delay_mins = ._ then x = 1;", "._"),
        ("    by route_id; x = first.route_id;", "order of the rows"),
        ("    retain total 0; total = total + 1;", "feeds on the row"),
        ("    x = _n_;", "_n_"),
        ("    x = 'a' + 1;", "text used in arithmetic"),
        ("    if status = 'LATE'; x = status + 1;", "status"),
        ("    size = 'A'; size = 1;", "size"),
        ("    x = delay_mins || 'a'; y = delay_mins + 1;", "delay_mins"),
        ("    set ods.route(where=(km > 1) rename=(km=k));", "rename="),
        ("    set ods.trip(obs=2);", "obs="),
        ("    x = trim(status) = 3;", "text compared with a number"),
        ("    array q{2} a b; x = q{delay_mins};", "array q"),
        ("    do i = 1 to delay_mins; output; end;", "do loop"),
        (
            "    array c{1} $ 5 c1; c1 = 'abcdefgh';",
            "a length of 5 for its text elements",
        ),
    ],
)
def test_a_pattern_it_does_not_translate_is_a_stub_that_names_it(
    tmp_path, body, named
):
    assert named in stub_reason(tmp_path, body)


def test_a_statement_in_front_of_set_fixes_the_place_of_its_column(built):
    rows = by_id(built.rows("ordered"))
    assert list(rows[0]) == ["total", "trip_id", "fare", "note"]
    assert [r["note"] for r in rows] == ["LONG"] * 4


def test_the_columns_of_a_table_not_named_are_carried_whole(built):
    rows = by_id(built.rows("star_edit"))
    assert list(rows[0]) == ["trip_id", "delay_mins", "fare", "extra"]
    assert [r["delay_mins"] for r in rows] == [14, None, 4, 18]
    assert [r["extra"] for r in rows] == [101, 102, 103, 104]


def test_no_model_nests_a_query_or_shows_an_internal_name(built):
    for path in (built.project / "models/marts").glob("*.sql"):
        sql = path.read_text()
        assert not re.search(
            r"(from|join|union all( by name)?)\s*\($", sql, re.M
        )
        assert not re.search(r"\b(raw|src|out|sas_source_\d+)\b", sql), path


def test_an_if_chain_is_one_case_and_each_output_has_one_condition(built):
    sized = built.file("models/marts/sized.sql")
    assert sized.count("case") == 1
    assert "not " not in sized
    late = built.file("models/marts/late_ones.sql")
    assert late.count("delay_mins > 5") == 1


def test_a_keep_list_needs_no_star_and_a_typed_text_is_already_cut(built):
    kept = built.file("models/marts/takings_long.sql")
    # the import and the closing select are the only stars
    assert kept.count("*") == 2
    assert "substr" not in built.file("models/marts/cut.sql")
