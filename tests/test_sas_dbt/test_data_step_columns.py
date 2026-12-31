"""DATA steps over a table whose columns the code does not name.

A column such a step sets may or may not be in the table: SAS replaces it
in its place or adds it last. Each test builds the same programs over a
table with the columns and over one without. Rows are worked out by hand
from SAS's rules.
"""

import json

import pytest

from .conftest import dbt_build, run_sas_dbt, write_inputs
from .test_data_step import TRIPS

ROUTES = [
    {"route_id": "R1", "km": 12},
    {"route_id": "R3", "km": 5},
]
BASE = ["trip_id", "route_id", "delay_mins", "fare", "status"]

FRESH = """\
libname ods '/data/ods';
libname mi '/data/mi';

data mi.new_column;
    set ods.trip;
    extra = 0;
run;

data mi.one_branch;
    set ods.trip;
    if delay_mins > 5 then extra = 'LATE';
run;

data mi.declared_text;
    set ods.trip;
    length code $ 3;
    code = status;
run;

data mi.renamed;
    set ods.trip;
    rename fare = fare_gbp;
run;

data mi.edited_then_renamed;
    set ods.trip;
    fare = fare * 2;
    rename fare = price;
run;

data mi.kept_renamed;
    set ods.trip;
    keep trip_id fare;
    rename fare = price;
run;

data mi.stack_unknown;
    set ods.trip ods.route;
run;

data mi.stack_where;
    set ods.trip ods.route;
    where route_id = 'R1';
run;

data mi.stack_new;
    set ods.trip ods.route;
    extra = 1;
run;

data mi.renamed_option;
    set ods.trip(rename = (fare = fare_gbp) where = (fare_gbp > 3));
run;

data whole;
    set ods.trip;
    keep trip_id;
run;

data work.second;
    set ods.trip;
    keep trip_id fare;
run;

data mi.bare_as_work;
    set work.whole;
run;

data mi.work_as_bare;
    set second;
run;

data mi.bare_and_work;
    set whole work.second;
run;
"""

OVERWRITES = """\
libname ods '/data/ods';
libname mi '/data/mi';

data mi.overwrite;
    set ods.trip;
    delay_mins = 0;
run;

data mi.one_branch;
    set ods.trip;
    if fare > 3 then status = 'DEAR';
run;

data mi.several;
    set ods.trip;
    delay_mins = 0;
    surcharge = 1;
run;

data mi.swap;
    set ods.trip;
    flag2 = surcharge;
    surcharge = fare;
run;

data mi.kept;
    keep trip_id delay_mins;
    set ods.trip;
    delay_mins = fare;
run;

data mi.dropped;
    set ods.trip;
    drop route_id;
    delay_mins = 0;
run;

data mi.renamed_too;
    set ods.trip;
    rename fare = fare_gbp;
    delay_mins = 0;
run;

data mi.stacked;
    set ods.trip ods.route;
    delay_mins = 0;
run;

data work.whole;
    set ods.trip;
run;

data mi.via_working;
    set work.whole;
    delay_mins = 0;
run;

data mi.branch_via_working;
    set work.whole;
    if fare > 3 then status = 'DEAR';
run;

data mi.fine;
    set ods.route;
    miles = km * 0.6;
run;
"""

READS_FIRST = """\
libname ods '/data/ods';
libname mi '/data/mi';

data mi.read_first;
    set ods.trip;
    delay_mins = delay_mins + 1;
run;

data mi.dropped_first;
    set ods.trip(drop = delay_mins);
    delay_mins = 0;
run;

data mi.where_option_wins;
    set ods.trip(where = (delay_mins > 1));
    where route_id = 'R1';
run;

data mi.where_first;
    set ods.trip;
    where delay_mins > 1;
    delay_mins = 0;
run;
"""

PRESENT = [
    {
        "trip_id": 1,
        "route_id": "R1",
        "delay_mins": 7,
        "fare": 2.5,
        "status": "LATE",
        "surcharge": 10,
    },
    {
        "trip_id": 2,
        "route_id": "R1",
        "delay_mins": "",
        "fare": 3.0,
        "status": "ONTIME",
        "surcharge": 20,
    },
    {
        "trip_id": 3,
        "route_id": "R2",
        "delay_mins": 2,
        "fare": 4.0,
        "status": "",
        "surcharge": 30,
    },
    {
        "trip_id": 4,
        "route_id": "R2",
        "delay_mins": 9,
        "fare": "",
        "status": "LATE",
        "surcharge": 40,
    },
]
ABSENT = [{k: r[k] for k in ("trip_id", "route_id", "fare")} for r in PRESENT]
FULL = ["trip_id", "route_id", "delay_mins", "fare", "status", "surcharge"]
SHORT = ["trip_id", "route_id", "fare"]


def sort_by_id(rows):
    return sorted(rows, key=lambda r: r["trip_id"])


@pytest.fixture(scope="module")
def fresh(build_programs):
    return build_programs(
        {"a.sas": FRESH}, {"ods.trip": TRIPS, "ods.route": ROUTES}
    )


@pytest.fixture(scope="module", params=["present", "absent"])
def either(request, build_programs):
    """The same programs built over a table that has the columns they set
    and over one that has not."""
    present = request.param == "present"
    programs = {"a.sas": OVERWRITES}
    if present:
        programs["b.sas"] = READS_FIRST
    built = build_programs(
        programs,
        {
            "ods.trip": PRESENT if present else ABSENT,
            "ods.route": ROUTES,
        },
    )
    return present, built


def test_a_new_column_is_added_and_the_view_test_passes(fresh):
    assert fresh.build.returncode == 0, fresh.build.stdout
    rows = sort_by_id(fresh.rows("new_column"))
    assert list(rows[0]) == [*BASE, "extra"]
    assert [r["extra"] for r in rows] == [0, 0, 0, 0]


def test_a_column_given_in_one_branch_is_missing_in_the_others(fresh):
    rows = sort_by_id(fresh.rows("one_branch"))
    assert [r["extra"] for r in rows] == ["LATE", None, None, "LATE"]


def test_a_variable_declared_text_is_cut_whatever_it_is_given(fresh):
    rows = sort_by_id(fresh.rows("declared_text"))
    assert [r["code"] for r in rows] == ["LAT", "ONT", None, "LAT"]


def test_rename_of_a_column_that_is_not_named_keeps_its_place(fresh):
    rows = sort_by_id(fresh.rows("renamed"))
    assert list(rows[0]) == [
        "trip_id",
        "route_id",
        "delay_mins",
        "fare_gbp",
        "status",
    ]
    assert [r["fare_gbp"] for r in rows] == [2.5, 3.0, 4.0, None]


def test_a_column_edited_and_renamed_gives_the_new_value_under_the_new_name(
    fresh,
):
    rows = sort_by_id(fresh.rows("edited_then_renamed"))
    assert list(rows[0])[3] == "price"
    assert [r["price"] for r in rows] == [5.0, 6.0, 8.0, None]


def test_rename_with_keep_renames_the_kept_column(fresh):
    rows = sort_by_id(fresh.rows("kept_renamed"))
    assert list(rows[0]) == ["trip_id", "price"]
    assert [r["price"] for r in rows] == [2.5, 3.0, 4.0, None]


def test_set_of_tables_not_named_stacks_by_name_first_table_first(fresh):
    rows = fresh.rows("stack_unknown")
    assert list(rows[0]) == [*BASE, "km"]
    trips = sort_by_id([r for r in rows if r["trip_id"] is not None])
    assert [r["km"] for r in trips] == [None] * 4
    routes = sorted(
        (r for r in rows if r["trip_id"] is None), key=lambda r: r["km"]
    )
    assert routes == [
        {**dict.fromkeys(BASE), "route_id": "R3", "km": 5},
        {**dict.fromkeys(BASE), "route_id": "R1", "km": 12},
    ]


def test_a_where_statement_filters_each_table_stacked(fresh):
    rows = fresh.rows("stack_where")
    assert sorted(r["trip_id"] or 0 for r in rows) == [0, 1, 2]
    assert sorted(r["km"] or 0 for r in rows) == [0, 0, 12]


def test_stacked_tables_with_a_new_column_give_it_to_every_row(fresh):
    rows = fresh.rows("stack_new")
    assert len(rows) == 6
    assert {r["extra"] for r in rows} == {1}
    assert list(rows[0])[-2:] == ["km", "extra"]


def test_rename_option_on_a_table_not_named_renames_in_place_and_where_uses_it(
    fresh,
):
    rows = fresh.rows("renamed_option")
    assert list(rows[0]) == [
        "trip_id",
        "route_id",
        "delay_mins",
        "fare_gbp",
        "status",
    ]
    assert [r["trip_id"] for r in rows] == [3]


def test_a_name_with_no_library_is_the_table_in_work_whichever_way_read(fresh):
    assert sorted(r["trip_id"] for r in fresh.rows("bare_as_work")) == [
        1,
        2,
        3,
        4,
    ]
    rows = sort_by_id(fresh.rows("work_as_bare"))
    assert list(rows[0]) == ["trip_id", "fare"]
    rows = fresh.rows("bare_and_work")
    assert list(rows[0]) == ["trip_id", "fare"]
    assert sorted(r["fare"] or 0 for r in rows) == [
        0,
        0,
        0,
        0,
        0,
        2.5,
        3.0,
        4.0,
    ]


def test_the_stack_is_flagged(fresh):
    report = fresh.file("report.md")
    assert "takes its length from the first table that has it" in report


def columns_of(rows):
    return list(rows[0])


def test_the_build_passes_with_the_column_there_or_not(either):
    _, built = either
    assert built.build.returncode == 0, built.build.stdout


def test_a_column_set_is_replaced_in_its_place_or_added_last(either):
    present, built = either
    rows = sort_by_id(built.rows("overwrite"))
    assert columns_of(rows) == (FULL if present else [*SHORT, "delay_mins"])
    assert [r["delay_mins"] for r in rows] == [0, 0, 0, 0]
    assert [r["fare"] for r in rows] == [2.5, 3.0, 4.0, None]


def test_a_column_set_in_one_branch_keeps_its_old_value_elsewhere(either):
    present, built = either
    rows = sort_by_id(built.rows("one_branch"))
    if present:
        assert columns_of(rows) == FULL
        assert [r["status"] for r in rows] == [
            "LATE",
            "ONTIME",
            "DEAR",
            "LATE",
        ]
    else:
        assert columns_of(rows) == [*SHORT, "status"]
        assert [r["status"] for r in rows] == [None, None, "DEAR", None]


def test_a_column_read_for_its_old_value_is_added_when_the_table_lacks_it(
    either,
):
    present, built = either
    rows = sort_by_id(built.rows("swap"))
    assert columns_of(rows) == (
        [*FULL, "flag2"] if present else [*SHORT, "flag2", "surcharge"]
    )
    assert [r["surcharge"] for r in rows] == [2.5, 3.0, 4.0, None]
    assert [r["flag2"] for r in rows] == (
        [10, 20, 30, 40] if present else [None] * 4
    )


def test_several_columns_set_at_once(either):
    present, built = either
    rows = sort_by_id(built.rows("several"))
    assert columns_of(rows) == (
        FULL if present else [*SHORT, "delay_mins", "surcharge"]
    )
    assert {r["delay_mins"] for r in rows} == {0}
    assert {r["surcharge"] for r in rows} == {1}


def test_keep_names_the_columns_whether_or_not_the_table_has_them(either):
    _, built = either
    rows = sort_by_id(built.rows("kept"))
    assert columns_of(rows) == ["trip_id", "delay_mins"]
    assert [r["delay_mins"] for r in rows] == [2.5, 3.0, 4.0, None]


def test_drop_and_rename_leave_the_set_column_where_sas_puts_it(either):
    present, built = either
    rows = sort_by_id(built.rows("dropped"))
    assert columns_of(rows) == (
        ["trip_id", "delay_mins", "fare", "status", "surcharge"]
        if present
        else ["trip_id", "fare", "delay_mins"]
    )
    rows = sort_by_id(built.rows("renamed_too"))
    assert columns_of(rows) == (
        [
            "trip_id",
            "route_id",
            "delay_mins",
            "fare_gbp",
            "status",
            "surcharge",
        ]
        if present
        else ["trip_id", "route_id", "fare_gbp", "delay_mins"]
    )
    assert {r["delay_mins"] for r in rows} == {0}


def test_set_of_two_tables_sets_the_column_in_every_row(either):
    present, built = either
    rows = built.rows("stacked")
    assert len(rows) == 6
    assert {r["delay_mins"] for r in rows} == {0}
    assert columns_of(rows) == (
        [*FULL, "km"] if present else [*SHORT, "km", "delay_mins"]
    )


def test_a_working_table_between_gives_the_same_rows(either):
    present, built = either
    rows = sort_by_id(built.rows("via_working"))
    assert columns_of(rows) == (FULL if present else [*SHORT, "delay_mins"])
    assert {r["delay_mins"] for r in rows} == {0}
    rows = sort_by_id(built.rows("branch_via_working"))
    assert [r["status"] for r in rows] == (
        ["LATE", "ONTIME", "DEAR", "LATE"]
        if present
        else [None, None, "DEAR", None]
    )


def test_a_column_read_before_it_is_set_gives_its_old_value_plus_one(either):
    present, built = either
    if present:
        rows = sort_by_id(built.rows("read_first"))
        assert [r["delay_mins"] for r in rows] == [8, None, 3, 10]


def test_a_column_the_code_drops_or_filters_on_is_plain_sql(either):
    present, built = either
    if not present:
        return
    rows = sort_by_id(built.rows("dropped_first"))
    assert columns_of(rows) == [
        "trip_id",
        "route_id",
        "fare",
        "status",
        "surcharge",
        "delay_mins",
    ]
    assert {r["delay_mins"] for r in rows} == {0}
    assert "union all" not in built.file("models/marts/dropped_first.sql")
    rows = sort_by_id(built.rows("where_first"))
    assert [r["trip_id"] for r in rows] == [1, 3, 4]
    assert {r["delay_mins"] for r in rows} == {0}
    assert "union all" not in built.file("models/marts/where_first.sql")


def test_a_where_option_on_a_table_wins_over_the_where_statement(either):
    present, built = either
    if present:
        rows = sort_by_id(built.rows("where_option_wins"))
        assert [r["trip_id"] for r in rows] == [1, 3, 4]


def test_a_text_set_in_a_branch_is_flagged_as_possibly_cut(either):
    _, built = either
    assert "if the table already has status, SAS cuts" in built.file(
        "report.md"
    )


def test_a_model_that_does_not_need_the_view_is_still_built(either):
    _, built = either
    assert {float(r["miles"]) for r in built.rows("fine")} == {7.2, 3.0}


def test_a_step_over_the_table_of_a_stub_waits_for_it(
    tmp_path,
):
    program = (
        "libname ods '/data/ods';\nlibname mi '/data/mi';\n"
        "data mi.first; set ods.trip; do while (x < 3); x + 1; end; run;\n"
        "data mi.second; set mi.first; z = 1; run;\n"
    )
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    write_inputs(project, {"ods.trip": TRIPS})
    done = dbt_build(project)
    found = json.loads((project / "target/run_results.json").read_text())
    status = {
        r["unique_id"].split(".")[2]: r["status"] for r in found["results"]
    }
    assert done.returncode != 0
    assert status["first"] == "error"
    assert status["second"] == "skipped"
    report = (project / "report.md").read_text()
    assert "do while loop (a.sas, line 3); needed by second" in report


WAREHOUSE = """\
libname ods '/data/ods';
libname mi '/data/mi';

data mi.warehouse;
    set ods.trip;
    drop route_id;
    rename fare = price;
    flag2 = surcharge;
    surcharge = fare;
run;

data mi.fns;
    set ods.trip;
    where not missing(delay_mins);
    late = ifn(missing(fare), 0, fare);
    if upcase(route_id) = 'R2' and abs(delay_mins) > 2 then late = 99;
    code = substr(route_id, 2, 1);
run;
"""


@pytest.fixture(scope="module")
def warehouse(build_programs):
    return build_programs(
        {"w.sas": WAREHOUSE}, {"ods.trip": ABSENT_WITH_DELAY}
    )


ABSENT_WITH_DELAY = [
    {**r, "delay_mins": d} for r, d in zip(ABSENT, [8, None, 2, 9])
]


def test_exclude_rename_replace_and_by_name_go_through_the_macros(warehouse):
    assert warehouse.build.returncode == 0, warehouse.build.stdout
    text = warehouse.file("models/marts/warehouse.sql")
    assert 'sas_exclude("route_id")' in text
    assert "sas_rename([" in text
    assert "{{ sas_by_name_side() }}" in text
    assert "from one_row" in text
    rows = sort_by_id(warehouse.rows("warehouse"))
    assert [r["surcharge"] for r in rows] == [r["price"] for r in rows]
    assert [r["flag2"] for r in rows] == [None] * len(rows)


def test_mapped_functions_work_in_where_if_and_assignments(warehouse):
    rows = sort_by_id(warehouse.rows("fns"))
    assert [r["trip_id"] for r in rows] == [1, 3, 4]
    assert [r["late"] for r in rows] == [2.5, 4.0, 99.0]
    assert [r["code"] for r in rows] == ["1", "2", "2"]


NEVER_SET = """\
libname ods '/data/ods';
libname mi '/data/mi';

data mi.drop_unseen;
    set ods.trip;
    drop surcharge;
run;

data mi.retain_unseen;
    set ods.trip;
    retain surcharge;
run;

data mi.length_unseen;
    set ods.trip;
    length surcharge 8 status $ 3;
run;
"""


@pytest.fixture(scope="module", params=["present", "absent"])
def never_set(request, build_programs):
    present = request.param == "present"
    built = build_programs(
        {"n.sas": NEVER_SET},
        {"ods.trip": PRESENT if present else ABSENT},
    )
    return present, built


def test_a_drop_of_a_column_the_table_may_lack_builds(never_set):
    present, built = never_set
    assert built.build.returncode == 0, built.build.stdout
    rows = sort_by_id(built.rows("drop_unseen"))
    assert "surcharge" not in rows[0]
    assert "trip_id" in rows[0]


def test_a_column_only_retained_or_given_a_length_is_in_the_output(
    never_set,
):
    present, built = never_set
    for name in ("retain_unseen", "length_unseen"):
        rows = sort_by_id(built.rows(name))
        assert "surcharge" in rows[0], name
        want = [10, 20, 30, 40] if present else [None] * 4
        assert [r["surcharge"] for r in rows] == want, name
