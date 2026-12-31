"""A macro value SAS read from a table is read again on every run: it
becomes a query in the model, never a number fixed at conversion. Expected
tables are worked out by hand from SAS's rules and checked a second way in
plain Python; the builds run on DuckDB through `sas-dbt`."""

import shutil
from pathlib import Path

import pytest

from sas_lineage.translator.macros import expand
from sas_lineage.translator.program import read_program
from sas_lineage.translator.steps import Step, Stub

from .conftest import check_sas, dbt_build, write_inputs
from .test_macros import built, final_rows

TRIPS = [
    (1, 1, 3, 202402),
    (2, 1, 8, 202402),
    (3, 2, 6, 202402),
    (4, 2, 9, 202401),
    (5, 3, 7, 202402),
    (6, 1, 7, 202403),
    (7, 3, 4, 202403),
    (8, 2, 5, 202403),
    (9, 4, 10, 202403),
    (10, 1, 9, 202403),
    (11, 3, 6, 202403),
    (12, 1, 2, 202403),
]
COLUMNS = ("trip_id", "route_no", "delay_mins", "service_month")
CLOSED = [{"route_no": 2}, {"route_no": 4}]


def trip_rows(rows=TRIPS):
    return [dict(zip(COLUMNS, r)) for r in rows]


PROGRAM = """\
%let month = 202402;
%let cutoff = %sysfunc(intnx(month, %sysfunc(today()), 0, b), yymmn6.);
proc sql;
    select max(service_month) into :latest from ods.trip;
    select count(*) into :n_closed from ods.closed_route;
    select route_no into :closed separated by ',' from ods.closed_route;
quit;
proc sql;
    create table mi.latest_trips as
    select trip_id, route_no, delay_mins, &n_closed as closed_routes
    from ods.trip
    where service_month = &latest and route_no not in (&closed);
quit;
proc sql;
    create table mi.month_trips as
    select trip_id, route_no from ods.trip where service_month = &month;
quit;
proc sql;
    create table mi.past_trips as
    select trip_id from ods.trip where service_month < &cutoff;
quit;
proc means data=mi.latest_trips noprint nway;
    class route_no;
    var delay_mins;
    output out=mi.route_delay mean=avg_delay n=trips;
run;
proc freq data=mi.latest_trips noprint;
    tables route_no / out=mi.route_freq;
run;
"""

RUN_DATE = "{run_date: '2024-03-15'}"


def rows(project, name, key):
    import duckdb

    con = duckdb.connect(str(project / "dev.duckdb"), read_only=True)
    try:
        found = con.execute(f'select * from main."{name}"').fetchall()
        names = [d[0].lower() for d in con.description]
    finally:
        con.close()
    return sorted((dict(zip(names, r)) for r in found), key=lambda r: r[key])


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("macro_data")
    made = built(
        tmp,
        {"bus.sas": PROGRAM},
        {"ods.trip": trip_rows(), "ods.closed_route": CLOSED},
    )
    done = dbt_build(made, "--vars", RUN_DATE)
    assert done.returncode == 0, done.stdout
    return made


def test_latest_trips_match_the_hand_worked_table(project):
    assert final_rows(project, "latest_trips") == [
        {"trip_id": 6, "route_no": 1, "delay_mins": 7, "closed_routes": 2},
        {"trip_id": 7, "route_no": 3, "delay_mins": 4, "closed_routes": 2},
        {"trip_id": 10, "route_no": 1, "delay_mins": 9, "closed_routes": 2},
        {"trip_id": 11, "route_no": 3, "delay_mins": 6, "closed_routes": 2},
        {"trip_id": 12, "route_no": 1, "delay_mins": 2, "closed_routes": 2},
    ]


def test_hand_set_month_and_run_date_still_work(project):
    assert [r["trip_id"] for r in final_rows(project, "month_trips")] == [
        1,
        2,
        3,
        5,
    ]
    assert [r["trip_id"] for r in final_rows(project, "past_trips")] == [
        1,
        2,
        3,
        4,
        5,
    ]


def test_means_and_freq_match_the_hand_worked_tables(project):
    delay = rows(project, "route_delay", "route_no")
    assert [(r["route_no"], r["avg_delay"], r["trips"]) for r in delay] == [
        (1, 6, 3),
        (3, 5, 2),
    ]
    freq = rows(project, "route_freq", "route_no")
    assert [(r["route_no"], r["count"], r["percent"]) for r in freq] == [
        (1, 3, 60),
        (3, 2, 40),
    ]


def test_a_second_working_in_python_agrees_with_the_hand_table():
    closed = {r["route_no"] for r in CLOSED}
    latest = max(r["service_month"] for r in trip_rows())
    kept = [
        r
        for r in trip_rows()
        if r["service_month"] == latest and r["route_no"] not in closed
    ]
    assert sorted(r["trip_id"] for r in kept) == [6, 7, 10, 11, 12]
    by_route = {}
    for r in kept:
        by_route.setdefault(r["route_no"], []).append(r["delay_mins"])
    assert {k: sum(v) / len(v) for k, v in by_route.items()} == {1: 6, 3: 5}
    assert {k: 100 * len(v) / len(kept) for k, v in by_route.items()} == {
        1: 60,
        3: 40,
    }


def test_the_model_reads_the_table_and_holds_no_fixed_value(project):
    models = "".join(
        p.read_text() for p in (project / "models").rglob("*.sql")
    )
    assert "max(service_month)" in models.lower()
    assert "202403" not in models
    assert "(2, 4)" not in models and "in (2" not in models


def test_changing_the_rows_changes_the_result_with_no_new_conversion(
    tmp_path,
):
    made = built(
        tmp_path,
        {"bus.sas": PROGRAM},
        {"ods.trip": trip_rows(), "ods.closed_route": CLOSED},
    )
    more = [(13, 1, 5, 202404), (14, 2, 8, 202404), (15, 3, 1, 202404)]
    write_inputs(
        made,
        {
            "ods.trip": trip_rows(TRIPS + more),
            "ods.closed_route": [{"route_no": 3}],
        },
    )
    done = dbt_build(made, "--vars", RUN_DATE)
    assert done.returncode == 0, done.stdout
    assert final_rows(made, "latest_trips") == [
        {"trip_id": 13, "route_no": 1, "delay_mins": 5, "closed_routes": 1},
        {"trip_id": 14, "route_no": 2, "delay_mins": 8, "closed_routes": 1},
    ]


LOOP = """\
proc sql;
    select count(*) into :n from ods.closed_route;
quit;
%macro each;
    %do i = 1 %to &n;
        proc sql;
            create table work.r&i as
            select trip_id from ods.trip where route_no = &i;
        quit;
    %end;
%mend;
%each
"""

SYMPUT = """\
data _null_;
    set ods.trip;
    call symput('last', put(service_month, 6.));
run;
proc sql;
    create table mi.last_trips as
    select trip_id from ods.trip where service_month = &last;
quit;
"""

MANY = """\
proc sql;
    select service_month into :m from ods.trip;
    create table mi.some as
    select trip_id from ods.trip where service_month = &m;
quit;
"""

WRITTEN = """\
proc sql;
    create table work.recent as
    select * from ods.trip where delay_mins > 5;
    select max(service_month) into :latest from work.recent;
    delete from work.recent where delay_mins > 8;
    create table mi.latest as
    select trip_id from ods.trip where service_month = &latest;
quit;
"""

CONDITION = """\
proc sql;
    select max(service_month) into :latest from ods.trip;
quit;
%if &latest = 202403 %then %do;
proc sql;
    create table mi.march as select trip_id from ods.trip;
quit;
%end;
"""


def reasons(source):
    program = read_program("bus.sas", source)
    return [u.reason for u in program.untranslated] + [
        s.reason for s in program.steps if isinstance(s, Stub)
    ]


def test_the_value_is_a_subquery_in_the_worked_out_text():
    text = expand(PROGRAM).text
    assert "(select max(service_month) from ods.trip)" in text
    assert "(select route_no from ods.closed_route)" in text
    assert "(select count(*) from ods.closed_route)" in text
    assert "into" not in text.lower()


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        (LOOP, "read from a table"),
        (SYMPUT, "call symput"),
        (MANY, "more than one row"),
        (WRITTEN, "writes"),
        (CONDITION, "read from a table"),
    ],
)
def test_what_cannot_be_a_query_is_a_stub_with_the_reason(source, reason):
    assert any(reason in why for why in reasons(source)), reasons(source)


def test_a_loop_over_rows_that_differs_per_pass_makes_a_stub():
    program = read_program("bus.sas", LOOP)
    assert not [s for s in program.steps if isinstance(s, Step)]
    assert any("read from a table" in why for why in reasons(LOOP))


DATA_STEP = """\
proc sql;
    select max(service_month) into :latest from ods.trip;
quit;
data mi.flagged;
    set ods.trip;
    if service_month = &latest then newest = 1; else newest = 0;
run;
"""


def test_a_value_read_from_a_table_works_in_a_data_step(tmp_path):
    made = built(
        tmp_path, {"d.sas": DATA_STEP}, {"ods.trip": trip_rows(TRIPS[:6])}
    )
    done = dbt_build(made)
    assert done.returncode == 0, done.stdout
    flags = [r["newest"] for r in final_rows(made, "flagged")]
    assert flags == [0, 0, 0, 0, 0, 1]


def after_count(middle):
    return (
        "proc sql;\n    select count(*) into :n from ods.b;\nquit;\n"
        + middle
        + "data mi.out;\n    set ods.a;\n    cnt = &n;\nrun;\n"
    )


REWRITES = {
    "sort": "proc sort data=ods.b nodupkey; by id; run;\n",
    "append": "proc append base=ods.b data=ods.c; run;\n",
    "datasets": "proc datasets lib=ods; delete b; run;\n",
    "insert": "proc sql; insert into ods.b select * from ods.c; quit;\n",
    "delete": "proc sql; delete from ods.b where id = 1; quit;\n",
    "update": "proc sql; update ods.b set id = 2; quit;\n",
    "alter": "proc sql; alter table ods.b add x num; quit;\n",
    "modify": "data ods.b; modify ods.b; id = 2; run;\n",
    "two outputs": "data ods.a ods.b; set ods.c; run;\n",
}


@pytest.mark.parametrize("middle", REWRITES.values(), ids=REWRITES.keys())
def test_a_table_the_program_rewrites_in_place_is_not_a_query(middle):
    assert any("writes" in why for why in reasons(after_count(middle)))
    assert "(select count" not in expand(after_count(middle)).text


MORE_THAN_ONE_TABLE = {
    "comma": "from ods.a a, ods.b b where a.id = b.id",
    "join": "from ods.a a join ods.b b on a.id = b.id",
    "subquery": "from ods.a where id in (select id from ods.b)",
}


@pytest.mark.parametrize(
    "tables", MORE_THAN_ONE_TABLE.values(), ids=MORE_THAN_ONE_TABLE.keys()
)
def test_a_query_over_more_than_one_table_is_refused(tables):
    source = (
        f"proc sql;\n    select count(*) into :n {tables};\nquit;\n"
        "proc sql;\n    create table mi.t as\n"
        "    select id, &n as n from ods.a;\nquit;\n"
    )
    assert any("more than one table" in why for why in reasons(source))


def test_a_later_table_that_the_program_writes_is_refused():
    source = (
        "proc sql;\n    select count(*) into :n from ods.a, ods.b;\nquit;\n"
        + REWRITES["sort"]
        + "proc sql;\n    create table mi.t as\n"
        "    select id, &n as n from ods.a;\nquit;\n"
    )
    assert any("more than one table" in why for why in reasons(source))


def flags_of(source):
    program = read_program("bus.sas", source)
    return {f.code for s in program.steps for f in s.flags}


def test_a_value_that_is_unset_on_an_empty_table_is_flagged():
    source = (
        "proc sql;\n    select max(service_month) into :m from ods.trip;\n"
        "quit;\nproc sql;\n    create table mi.t as\n"
        "    select trip_id from ods.trip where service_month = &m;\n"
        "quit;\n"
    )
    assert "empty-table-read" in flags_of(source)
    assert "empty-table-read" not in flags_of(
        source.replace("max(service_month)", "count(*)")
    )


SAME_BODY = """\
proc sql;
    select count(*) into :n from ods.closed_route;
quit;
proc sql;
    create table mi.visits as
    select trip_id from ods.trip where service_month = 202401;
quit;
%macro again;
    %do i = 1 %to &n;
        proc sql;
            insert into mi.visits
            select trip_id from ods.trip
            where service_month = 202403 and route_no = 4;
        quit;
    %end;
%mend;
%again
"""


def test_a_loop_with_the_same_body_each_pass_is_one_query_over_the_rows(
    tmp_path,
):
    made = built(
        tmp_path,
        {"loop.sas": SAME_BODY},
        {"ods.trip": trip_rows(), "ods.closed_route": CLOSED},
    )
    done = dbt_build(made)
    assert done.returncode == 0, done.stdout
    assert [r["trip_id"] for r in final_rows(made, "visits")] == [4, 9, 9]
    for closed, wanted in (
        ([{"route_no": 1}, {"route_no": 2}, {"route_no": 3}], [4, 9, 9, 9]),
        ([{"route_no": 1}], [4, 9]),
    ):
        write_inputs(
            made, {"ods.trip": trip_rows(), "ods.closed_route": closed}
        )
        done = dbt_build(made)
        assert done.returncode == 0, done.stdout
        assert [r["trip_id"] for r in final_rows(made, "visits")] == wanted


def test_a_same_body_loop_that_makes_a_table_stays_a_stub():
    source = SAME_BODY.replace(
        "insert into mi.visits\n            select",
        "create table mi.other as\n            select",
    )
    assert any("read from a table" in why for why in reasons(source))


COMPLAINTS = (
    Path(__file__).parent.parent / "fixtures" / "mi" / ("complaint_summary")
)


def test_the_complaint_summary_program_gives_its_table(tmp_path):
    folder = tmp_path / "complaint_summary"
    shutil.copytree(COMPLAINTS, folder)
    checked = check_sas(folder, tmp_path / "work")
    assert checked.passed, checked.message


def test_a_table_written_before_the_read_is_safe_after_it_is_not():
    before = (
        "proc sql;\n    create table work.c as select * from ods.t;\n"
        "    select mean(x) into :m from work.c;\nquit;\n"
        "data mi.o;\n    set ods.t;\n    y = &m;\nrun;\n"
    )
    assert "(select avg(x) from work.c)" in expand(before).text
    after = before.replace("    select mean", "    select mean", 1) + (
        "proc sort data=work.c; by x; run;\n"
    )
    assert any("writes" in why for why in reasons(after))


def test_a_date_made_by_macro_code_is_a_date_when_compared():
    text = expand(
        "%let s = %sysfunc(mdy(11, 1, 2026));\n"
        "x = d between &s and &s;\ny = &s;"
    ).text
    assert 'between "01NOV2026"d and "01NOV2026"d' in text
    assert "y = 24411" in text
