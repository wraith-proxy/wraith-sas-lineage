"""PROC SQL set operators, views, and changes to a working table. Expected
rows are worked out by hand from SAS's rules; the build runs on DuckDB."""

import pytest

from .conftest import run_sas_dbt

MON = [
    {"route_id": "R1", "delay": 5},
    {"route_id": "R1", "delay": 5},
    {"route_id": "R2", "delay": None},
    {"route_id": "R2", "delay": None},
    {"route_id": "R3", "delay": 7},
]
TUE = [
    {"route_id": "R1", "delay": 5},
    {"route_id": "R2", "delay": None},
    {"route_id": "R4", "delay": 2},
    {"route_id": "R4", "delay": 2},
]
WED = [
    {"delay": 5, "route_id": "R1"},
    {"delay": 9, "route_id": "R9"},
    {"delay": None, "route_id": "R2"},
]
NOTES = [
    {"route_id": "R1", "note": "late"},
    {"route_id": "R5", "note": None},
]
SPARE = [
    {"bus_id": 5, "depot": "West", "seats": 30},
    {"bus_id": 6, "depot": "North", "seats": None},
]

MON_TUE = "select route_id, delay from ods.mon {op} "
MON_TUE += "select route_id, delay from ods.tue"

PROGRAMS = {
    "set_ops.sas": """\
proc sql;
    create table mi.u_distinct as
    select route_id, delay from ods.mon
    union select route_id, delay from ods.tue;
    create table mi.u_all as
    select route_id, delay from ods.mon
    union all select route_id, delay from ods.tue;
    create table mi.ex as
    select route_id, delay from ods.mon
    except select route_id, delay from ods.tue;
    create table mi.inter as
    select route_id, delay from ods.mon
    intersect select route_id, delay from ods.tue;
    create table mi.u_three as
    select route_id, delay from ods.mon
    union select route_id, delay from ods.tue
    union select route_id, delay from ods.mon;
    create table mi.u_order as
    select route_id, delay from ods.mon
    union select route_id, delay from ods.tue
    order by route_id desc;
    create table mi.u_bracketed as
    (select route_id, delay from ods.mon where route_id = 'R3')
    union all
    (select route_id, delay from ods.tue where route_id = 'R4');
quit;
""",
    "corr.sas": """\
proc sql;
    create table mi.u_corr as
    select route_id, delay from ods.mon
    union corr select delay, route_id from ods.wed;
    create table mi.ex_corr as
    select route_id, delay from ods.mon
    except corresponding select delay, route_id from ods.wed;
    create table mi.inter_corr as
    select route_id, delay from ods.mon
    intersect corr select delay, route_id from ods.wed;
    create table mi.all_corr as
    select route_id, delay from ods.mon
    union all corr select delay, route_id from ods.wed;
    create table mi.drops as
    select route_id, delay from ods.mon
    union corr select route_id, delay as late from ods.tue;
    create table mi.outer_corr as
    select route_id, delay from ods.mon
    outer union corr select note, route_id from ods.notes;
quit;
""",
    "view.sas": """\
proc sql;
    create view work.late as
    select route_id, delay from ods.mon where delay > 4;
    create table mi.from_view as select * from work.late;
quit;
""",
    "changes.sas": """\
proc sql;
    create table work.fleet (bus_id num, depot char(8), seats num);
    insert into work.fleet values (1, 'North', 40) values (2, 'South', .)
        values (3, 'North', 50);
    insert into work.fleet (bus_id, depot) values (4, 'East');
    insert into work.fleet select bus_id, depot, seats from ods.spare;
    create table mi.fleet_in as select * from work.fleet;
    update work.fleet set seats = seats + 10 where depot = 'North';
    create table mi.fleet_up as select * from work.fleet;
    delete from work.fleet where seats < 45;
    create table mi.fleet_del as select * from work.fleet;
    alter table work.fleet add retired num;
    alter table work.fleet drop seats;
    create table mi.fleet_end as select * from work.fleet;
quit;
""",
    "shapes.sas": """\
proc sql;
    create table work.blank like ods.spare;
    insert into work.blank select * from ods.spare where bus_id = 5;
    create table mi.blank_end as select * from work.blank;
    create table mi.like_only like ods.spare;
    create table work.d as select bus_id, depot, seats from ods.spare;
    update work.d set seats = 0, depot = 'Closed' where seats is missing;
    create table mi.upd as select * from work.d;
    delete from work.d;
    create table mi.nothing_left as select * from work.d;
    create table work.e as select bus_id, depot, seats from ods.spare;
    alter table work.e add note char(10) label='free text', n2 num;
    insert into work.e (bus_id, note) select bus_id, depot from work.e;
    create table mi.e_end as select * from work.e;
quit;
""",
}


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(
        PROGRAMS,
        {
            "ods.mon": MON,
            "ods.tue": TUE,
            "ods.wed": WED,
            "ods.notes": NOTES,
            "ods.spare": SPARE,
        },
    )


def _key(t):
    return tuple((v is not None, v) for v in t)


def _pairs(rows, *names):
    return sorted((tuple(r[n] for n in names) for r in rows), key=_key)


def test_the_build_is_clean(built):
    assert built.build.returncode == 0, built.build.stdout


def test_union_removes_repeated_rows_and_counts_missing_as_equal(built):
    got = _pairs(built.rows("u_distinct"), "route_id", "delay")
    want = [("R1", 5), ("R2", None), ("R3", 7), ("R4", 2)]
    assert got == sorted(want, key=_key)


def test_union_all_keeps_every_row(built):
    got = _pairs(built.rows("u_all"), "route_id", "delay")
    assert len(got) == 9
    assert got.count(("R1", 5)) == 3
    assert got.count(("R2", None)) == 3
    assert got.count(("R4", 2)) == 2


def test_except_keeps_distinct_rows_only_in_the_first(built):
    assert built.rows("ex") == [{"route_id": "R3", "delay": 7}]


def test_intersect_keeps_distinct_rows_in_both_missing_equal(built):
    got = _pairs(built.rows("inter"), "route_id", "delay")
    assert got == sorted([("R1", 5), ("R2", None)], key=_key)


def test_three_queries_are_taken_left_to_right(built):
    assert len(built.rows("u_three")) == 4


def test_an_order_by_after_the_last_query_sorts_the_whole_result(built):
    got = [(r["route_id"], r["delay"]) for r in built.rows("u_order")]
    assert got == [("R4", 2), ("R3", 7), ("R2", None), ("R1", 5)]


def test_bracketed_queries_are_each_a_side(built):
    got = _pairs(built.rows("u_bracketed"), "route_id", "delay")
    assert got == [("R3", 7), ("R4", 2), ("R4", 2)]


def test_corr_lines_columns_up_by_name_not_place(built):
    got = _pairs(built.rows("u_corr"), "route_id", "delay")
    want = [("R1", 5), ("R2", None), ("R3", 7), ("R9", 9)]
    assert got == sorted(want, key=_key)
    assert list(built.rows("u_corr")[0]) == ["route_id", "delay"]


def test_except_and_intersect_corr_match_by_name(built):
    assert built.rows("ex_corr") == [{"route_id": "R3", "delay": 7}]
    got = _pairs(built.rows("inter_corr"), "route_id", "delay")
    assert got == sorted([("R1", 5), ("R2", None)], key=_key)


def test_union_all_corr_keeps_repeats(built):
    assert len(built.rows("all_corr")) == 8


def test_corr_drops_columns_that_are_not_on_both_sides(built):
    rows = built.rows("drops")
    assert sorted(r["route_id"] for r in rows) == ["R1", "R2", "R3", "R4"]
    assert list(rows[0]) == ["route_id"]


def test_outer_union_corr_keeps_every_row_and_fills_missing(built):
    rows = built.rows("outer_corr")
    assert list(rows[0]) == ["route_id", "delay", "note"]
    got = sorted(
        ((r["route_id"], r["delay"], r["note"]) for r in rows), key=_key
    )
    assert got == [
        ("R1", None, "late"),
        ("R1", 5, None),
        ("R1", 5, None),
        ("R2", None, None),
        ("R2", None, None),
        ("R3", 7, None),
        ("R5", None, None),
    ]


def test_a_view_is_a_step_like_a_table(built):
    got = _pairs(built.rows("from_view"), "route_id", "delay")
    assert got == [("R1", 5), ("R1", 5), ("R3", 7)]
    assert "view" in built.file("report.md").lower()


def _fleet(rows):
    return sorted((tuple(r.values()) for r in rows), key=lambda t: t[0])


def test_insert_values_and_select_build_the_table(built):
    assert _fleet(built.rows("fleet_in")) == [
        (1, "North", 40),
        (2, "South", None),
        (3, "North", 50),
        (4, "East", None),
        (5, "West", 30),
        (6, "North", None),
    ]


def test_a_read_sees_the_table_as_it_was_then(built):
    assert _fleet(built.rows("fleet_up")) == [
        (1, "North", 50),
        (2, "South", None),
        (3, "North", 60),
        (4, "East", None),
        (5, "West", 30),
        (6, "North", None),
    ]


def test_delete_removes_rows_where_the_test_is_true_missing_is_lowest(built):
    assert _fleet(built.rows("fleet_del")) == [
        (1, "North", 50),
        (3, "North", 60),
    ]


def test_alter_adds_and_drops_columns(built):
    rows = built.rows("fleet_end")
    assert list(rows[0]) == ["bus_id", "depot", "retired"]
    assert _fleet(rows) == [(1, "North", None), (3, "North", None)]


def test_create_like_is_empty_and_takes_inserts(built):
    assert built.rows("like_only") == []
    assert built.rows("blank_end") == [
        {"bus_id": 5, "depot": "West", "seats": 30}
    ]


def test_update_sets_only_rows_where_true(built):
    assert _fleet(built.rows("upd")) == [
        (5, "West", 30),
        (6, "Closed", 0),
    ]


def test_delete_with_no_where_empties_the_table(built):
    assert built.rows("nothing_left") == []


def test_insert_with_columns_fills_the_rest_with_missing(built):
    rows = sorted(built.rows("e_end"), key=lambda r: (r["note"] or "", 0))
    assert [r["note"] for r in rows] == [None, None, "North", "West"]
    assert {r["n2"] for r in rows} == {None}
    added = [r for r in rows if r["note"]]
    assert all(r["depot"] is None and r["seats"] is None for r in added)


def test_one_cte_per_statement(built):
    text = built.file("models/marts/fleet_end.sql")
    steps = [
        "create table",
        "insert",
        "insert",
        "insert",
        "update",
        "delete",
        "alter",
        "alter",
    ]
    assert text.count(" as (") >= len(steps)
    assert "union all" in text


READ_F = "    create table mi.t as select * from work.f;\nquit;\n"

STUBS = {
    "count": (
        "proc sql;\n    create table mi.t as\n"
        "    select route_id, delay from ods.mon\n"
        "    union select route_id from ods.tue;\nquit;\n",
        "columns",
    ),
    "type": (
        "proc sql;\n    create table mi.t as\n"
        "    select upper(route_id) as x from ods.mon\n"
        "    union select delay * 2 from ods.tue;\nquit;\n",
        "type",
    ),
    "except_all": (
        "proc sql;\n    create table mi.t as\n"
        "    select route_id from ods.mon\n"
        "    except all select route_id from ods.tue;\nquit;\n",
        "all",
    ),
    "intersect_all": (
        "proc sql;\n    create table mi.t as\n"
        "    select route_id from ods.mon\n"
        "    intersect all select route_id from ods.tue;\nquit;\n",
        "all",
    ),
    "mixed": (
        "proc sql;\n    create table mi.t as\n"
        "    select route_id from ods.mon\n"
        "    union select route_id from ods.tue\n"
        "    except select route_id from ods.wed;\nquit;\n",
        "mixed",
    ),
    "corr_star": (
        "proc sql;\n    create table mi.t as\n"
        "    select * from ods.mon\n"
        "    union corr select route_id from ods.tue;\nquit;\n",
        "names",
    ),
    "corr_no_shared_name": (
        "proc sql;\n    create table mi.t as\n"
        "    select route_id from ods.mon\n"
        "    union corr select delay from ods.tue;\nquit;\n",
        "share",
    ),
    "insert_into_unknown_table": (
        "proc sql;\n    insert into work.f values (1);\n" + READ_F,
        "not made",
    ),
    "insert_count": (
        "proc sql;\n    create table work.f (a num, b num);\n"
        "    insert into work.f values (1);\n" + READ_F,
        "values",
    ),
    "insert_columns_unknown": (
        "proc sql;\n    create table work.f as select * from ods.spare;\n"
        "    insert into work.f (bus_id) values (9);\n" + READ_F,
        "columns",
    ),
    "insert_set_form": (
        "proc sql;\n    create table work.f (a num);\n"
        "    insert into work.f set a = 1;\n" + READ_F,
        "insert",
    ),
    "update_reads_a_column_it_sets": (
        "proc sql;\n    create table work.f (a num, b num);\n"
        "    update work.f set a = 1, b = a + 1;\n" + READ_F,
        "set",
    ),
    "alter_odd_type": (
        "proc sql;\n    create table work.f (a num);\n"
        "    alter table work.f add b blob;\n" + READ_F,
        "type",
    ),
    "alter_existing_column": (
        "proc sql;\n    create table work.f (a num);\n"
        "    alter table work.f add a num;\n" + READ_F,
        "already",
    ),
}


@pytest.mark.parametrize("name", STUBS)
def test_what_is_not_certain_is_a_stub_that_says_why(name, tmp_path):
    program, word = STUBS[name]
    result, project = run_sas_dbt({f"{name}.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    stubs = list((project / "models/stubs").glob("*.sql"))
    assert stubs, result.output
    text = "".join(s.read_text() for s in stubs)
    assert "Stub:" in text and word in text


FIT = {
    "fit.sas": """\
proc sql;
    create table work.c (code char(3), n num);
    insert into work.c values ('ABCDE', 1) values ('AB', 2);
    insert into work.c (n, code)
        select bus_id + 10, 'WXYZ' from ods.spare;
    update work.c set code = 'LONGER' where n = 2;
    create table mi.cut as select * from work.c;
quit;
""",
    "unproven.sas": """\
proc sql;
    create table mi.mixed as
    select route_id, delay from ods.mon
    union select note, route_id from ods.notes;
    create table mi.stars as
    select * from ods.mon union select * from ods.tue;
    create table mi.proved as
    select upper(route_id) as r from ods.mon
    union select upper(route_id) from ods.tue;
quit;
""",
}


@pytest.fixture(scope="module")
def fitted(build_programs):
    return build_programs(
        FIT,
        {
            "ods.mon": MON,
            "ods.tue": TUE,
            "ods.notes": NOTES,
            "ods.spare": SPARE,
        },
    )


def test_text_is_cut_to_the_declared_length(fitted):
    assert fitted.build.returncode == 0, fitted.build.stdout
    got = sorted((r["code"], r["n"]) for r in fitted.rows("cut"))
    assert got == [("ABC", 1), ("LON", 2), ("WXY", 15), ("WXY", 16)]
    assert "cut to the length" in fitted.file("models/marts/cut.sql")


def test_a_mix_the_code_does_not_show_is_flagged(fitted):
    report = fitted.file("report.md")
    assert "both text or both numbers" in report
    assert "hides how many columns" in report


MISMATCH = {
    "number_into_text": "insert into work.s values (4, 7);",
    "text_into_number": "insert into work.s values ('a', 'R7');",
    "text_set_into_number": "update work.s set n = 'R7';",
}


@pytest.mark.parametrize("name", MISMATCH)
def test_a_text_number_mismatch_is_a_stub(name, tmp_path):
    program = (
        "proc sql;\n    create table work.s (c char(4), n num);\n    "
        + MISMATCH[name]
        + "\n    create table mi.t as select * from work.s;\nquit;\n"
    )
    result, project = run_sas_dbt({f"{name}.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    text = "".join(
        s.read_text() for s in (project / "models/stubs").glob("*.sql")
    )
    assert "Stub:" in text and "mismatch" in text
