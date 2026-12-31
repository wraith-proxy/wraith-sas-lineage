"""Macro code is worked out into plain SQL; a month set by hand and the run
date become dbt variables. Expected values are worked out by hand from SAS's
macro rules, and the builds run on DuckDB through `sas-dbt`."""

import datetime
import itertools

import jinja2
import pytest

from sas_lineage.translator import macros
from sas_lineage.translator.macros import expand
from sas_lineage.translator.program import read_program
from sas_lineage.translator.steps import Step, Stub

from .conftest import dbt_build, run_sas_dbt, write_inputs

TRIPS = [
    {"trip_id": 1, "route_id": "R1", "delay_mins": 3, "service_month": 202402},
    {"trip_id": 2, "route_id": "R1", "delay_mins": 8, "service_month": 202402},
    {"trip_id": 3, "route_id": "R2", "delay_mins": 6, "service_month": 202402},
    {"trip_id": 4, "route_id": "R2", "delay_mins": 9, "service_month": 202401},
    {"trip_id": 5, "route_id": "R3", "delay_mins": 7, "service_month": 202402},
    {"trip_id": 6, "route_id": "R1", "delay_mins": 7, "service_month": 202403},
]

LOOP_PROGRAM = """\
%let month = 202402;
%let use_late = 1;
%macro by_route(count);
    %do i = 1 %to &count;
        proc sql;
            create table work.route_&i as
            select trip_id, route_id, delay_mins from ods.trip
            where route_id = "R&i" and service_month = &month;
        quit;
    %end;
%mend;
%by_route(2)
data mi.month_trips;
    set work.route_1 work.route_2;
    %if &use_late = 1 %then %do;
    late = delay_mins > 5;
    %end;
    %else %do;
    late = 0;
    %end;
run;
"""


def built(tmp_path, programs, inputs):
    result, project = run_sas_dbt(programs, tmp_path)
    assert result.exit_code == 0, result.output
    write_inputs(project, inputs)
    return project


def final_rows(project, table):
    import duckdb

    con = duckdb.connect(str(project / "dev.duckdb"), read_only=True)
    try:
        rows = con.execute(f'select * from main."{table}"').fetchall()
        names = [d[0] for d in con.description]
    finally:
        con.close()
    return sorted(
        (
            {
                n: (int(v) if isinstance(v, bool) else v)
                for n, v in zip(names, r)
            }
            for r in rows
        ),
        key=lambda r: r["trip_id"],
    )


@pytest.fixture(scope="module")
def loop_project(tmp_path_factory):
    return built(
        tmp_path_factory.mktemp("macro"),
        {"loop.sas": LOOP_PROGRAM},
        {"ods.trip": TRIPS},
    )


def test_loop_condition_and_month_match_the_final_table(loop_project):
    done = dbt_build(loop_project)
    assert done.returncode == 0, done.stdout
    assert final_rows(loop_project, "month_trips") == [
        {"trip_id": 1, "route_id": "R1", "delay_mins": 3, "late": 0},
        {"trip_id": 2, "route_id": "R1", "delay_mins": 8, "late": 1},
        {"trip_id": 3, "route_id": "R2", "delay_mins": 6, "late": 1},
    ]


def test_another_month_variable_gives_that_months_answer(loop_project):
    done = dbt_build(loop_project, "--vars", "{month: 202403}")
    assert done.returncode == 0, done.stdout
    assert final_rows(loop_project, "month_trips") == [
        {"trip_id": 6, "route_id": "R1", "delay_mins": 7, "late": 1},
    ]
    done = dbt_build(loop_project, "--vars", "{month: 202401}")
    assert done.returncode == 0, done.stdout
    assert final_rows(loop_project, "month_trips") == [
        {"trip_id": 4, "route_id": "R2", "delay_mins": 9, "late": 1},
    ]


def test_the_month_is_a_variable_in_the_model_and_the_project(loop_project):
    models = "".join(
        p.read_text() for p in (loop_project / "models").rglob("*.sql")
    )
    assert "var('month', 202402)" in models
    assert "route_id = 'R1'" in models
    assert (
        "vars:\n  month: 202402"
        in (loop_project / "dbt_project.yml").read_text()
    )
    assert "use_late" not in models


def previous_month(today):
    first = today.replace(day=1)
    last = first - datetime.timedelta(days=1)
    return last.year * 100 + last.month


RUN_PROGRAM = """\
%let prev = %sysfunc(intnx(month, %sysfunc(today()), -1, b), yymmn6.);
proc sql;
    create table mi.last_month as
    select trip_id, route_id from ods.trip
    where service_month = &prev;
quit;
"""


def test_a_run_date_is_a_variable_not_a_fixed_date(tmp_path):
    today = datetime.date.today()
    wanted = previous_month(today)
    other = 202312
    trips = [
        {"trip_id": 1, "route_id": "R1", "service_month": wanted},
        {"trip_id": 2, "route_id": "R2", "service_month": other},
        {"trip_id": 3, "route_id": "R3", "service_month": 202403},
    ]
    project = built(tmp_path, {"run.sas": RUN_PROGRAM}, {"ods.trip": trips})
    models = "".join(
        p.read_text() for p in (project / "models").rglob("*.sql")
    )
    assert "run_date(" in models
    for fixed in (str(wanted), today.isoformat(), today.strftime("%Y%m%d")):
        assert fixed not in models
    done = dbt_build(project)
    assert done.returncode == 0, done.stdout
    assert [r["trip_id"] for r in final_rows(project, "last_month")] == [1]
    compiled = "".join(
        f.read_text() for f in (project / "target" / "compiled").rglob("*.sql")
    )
    assert "run_date_needs_dbt" not in compiled


def test_a_run_date_variable_set_to_march_gives_february(tmp_path):
    trips = [
        {"trip_id": 1, "route_id": "R1", "service_month": 202402},
        {"trip_id": 2, "route_id": "R2", "service_month": 202403},
    ]
    project = built(tmp_path, {"run.sas": RUN_PROGRAM}, {"ods.trip": trips})
    done = dbt_build(project, "--vars", "{run_date: '2024-03-15'}")
    assert done.returncode == 0, done.stdout
    assert [r["trip_id"] for r in final_rows(project, "last_month")] == [1]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("%let a = 5;\n%let b = &a;\nx=1;", "\n\nx=1;"),
        (
            "%let n=2;\n%macro m(p, q=7);\ny = &p + &q;\n%mend;\n%m(1)",
            "\n\n\ny = 1 + 7;\n",
        ),
        (
            "%let s = 1;\n%macro m;\n%do k = 1 %to 3;\nz&k = &k;\n%end;"
            "\n%mend;\n%m",
            "\n\n\n\nz1 = 1;\nz2 = 2;\nz3 = 3;\n\n",
        ),
        (
            "%let t = 2;\n%let v1 = a;\n%let v2 = b;\nx = '&t' &&v&t;",
            "\n\n\nx = '&t' b;",
        ),
        (
            "%let j = 2;\n%if &j > 1 and &j < 5 %then x=1; %else x=2;",
            "\nx=1;",
        ),
        (
            "%let j = 9;\n%if &j > 1 and &j < 5 %then x=1; %else x=2;",
            "\nx=2;",
        ),
        (
            "%let n = 2;\n%if ^&n = 1 %then x=1; %else x=2;",
            "\nx=2;",
        ),
        (
            "%let n = 0;\n%if ^&n = 1 %then x=1; %else x=2;",
            "\nx=1;",
        ),
        (
            "%let n = 1;\n%if not (&n = 1) %then x=1; %else x=2;",
            "\nx=2;",
        ),
        (
            "%let d = %sysfunc(mdy(2, 29, 2024));\nx = &d;",
            "\nx = 23435;",
        ),
        (
            "%let d = %sysfunc(mdy(1, 5, 99));\nx = &d;",
            "\nx = 14249;",
        ),
        (
            "%let d = %sysfunc(intnx(month, %sysfunc(mdy(1, 31, 2024)), 1, e),"
            ' date9.);\nx = "&d";',
            '\nx = "29FEB2024";',
        ),
        (
            "%let d = %sysfunc(inputn(2024-03-05, yymmdd10.));\nx = &d;",
            "\nx = 23440;",
        ),
        (
            "%let d = %sysfunc(putn(%sysfunc(mdy(3, 5, 2024)), yymmddn8.));"
            "\nx = &d;",
            "\nx = 20240305;",
        ),
        ("x = &gone;", "x = &gone;"),
    ],
)
def test_text_worked_out_by_hand(source, expected):
    assert expand(source).text.split() == expected.split()


def stub_reasons(source):
    program = read_program("t.sas", source)
    return [s.reason for s in program.steps if isinstance(s, Stub)] + [
        u.reason for u in program.untranslated
    ]


@pytest.mark.parametrize(
    ("source", "named"),
    [
        (
            "%let x = %eval(1 + 2);\ndata mi.a; set ods.t; y = &x; run;",
            "%eval",
        ),
        ("%put hello;\ndata mi.a; set ods.t; run;", "%put"),
        ("%include 'other.sas';", "%include"),
        ("%eval(1);\ndata mi.b; set ods.t; run;", "%eval"),
        ("%missing(1);\ndata mi.a; set ods.t; run;", "%missing"),
        (
            "%let d = %sysfunc(mdy(1, 5, 30));\ndata mi.a; set ods.t; run;",
            "two-digit year 30",
        ),
        (
            "options yearcutoff=1950;\n%let d = %sysfunc(mdy(1, 5, 20));\n"
            "data mi.a; set ods.t; run;",
            "yearcutoff",
        ),
        (
            "%let y = %sysfunc(compress(abc));\ndata mi.a; set ods.t; run;",
            "compress",
        ),
        (
            "%macro m;\n%do i = 1 %to &unknown;\n"
            "data mi.t&i; set ods.t; run;\n%end;\n%mend;\n%m",
            "%do",
        ),
        (
            "%let a = 1;\n%let b = 2;\n"
            "%if &a = 1 %then %if &b = 1 %then x = 1; %else x = 2;\n"
            "data mi.a; set ods.t; run;",
            "%then is not worked out",
        ),
        (
            "%if &unknown = 1 %then %do;\ndata mi.a; set ods.t; run;\n%end;",
            "%if",
        ),
    ],
)
def test_each_thing_off_the_list_makes_a_stub_that_names_it(source, named):
    reasons = stub_reasons(source)
    assert any(named in r for r in reasons), reasons


def test_a_step_inside_an_unworkable_condition_is_not_translated():
    program = read_program(
        "t.sas",
        "%if &unknown = 1 %then %do;\ndata mi.a; set ods.t; run;\n%end;",
    )
    assert not [s for s in program.steps if isinstance(s, Step)]


def test_a_library_in_a_macro_variable_is_worked_out_first():
    program = read_program(
        "t.sas",
        "%let lib = mi;\ndata &lib..out; set ods.t; run;\n",
    )
    [step] = program.steps
    assert isinstance(step, Step)
    assert (step.output.library, step.output.name) == ("mi", "out")


def test_a_library_that_cannot_be_worked_out_is_flagged():
    program = read_program("t.sas", "data &lib..out; set ods.t; run;\n")
    assert [u.reason for u in program.untranslated] == [
        "table name &lib..out depends on &lib"
    ]


def test_lines_stay_those_of_the_source():
    program = read_program(
        "t.sas",
        "%macro m;\ndata mi.a;\n set ods.t;\nrun;\n%mend;\n\n%m\n",
    )
    [step] = program.steps
    assert (step.first_line, step.last_line) == (2, 4)


def test_one_unworkable_query_does_not_stub_the_others_in_proc_sql():
    program = read_program(
        "t.sas",
        "proc sql;\n"
        "create table mi.a as select 1 as x from ods.t;\n"
        "create table mi.b as select %put(1) as x from ods.t;\n"
        "quit;\n",
    )
    kinds = {s.output.name: type(s) for s in program.steps}
    assert kinds == {"a": Step, "b": Stub}


def test_a_comment_statement_runs_its_macro_code():
    text = expand("%let mon = 5;\n* %let mon = 1;\ny = 2;\nx = &mon;").text
    assert text.split() == ["*", "y", "=", "2;", "x", "=", "1;"]


def test_a_block_comment_runs_nothing():
    done = expand("%let mon = 5;\n/* %let mon = 1; */\nx = &mon;")
    assert "/* %let mon = 1; */" in done.text
    assert [v.default for v in done.variables] == ["5"]


def problems_of(source):
    return [p.reason for p in expand(source).problems]


@pytest.mark.parametrize(
    ("source", "named"),
    [
        ("%let d = %sysfunc(mdy(2, 30, 2024));\nx = &d;", "mdy(2, 30, 2024)"),
        (
            "%let d = %sysfunc(putn(20240105, yymmddn8.));\nx = &d;",
            "putn(20240105",
        ),
        (
            "%let d = %sysfunc(intnx(month, 99999999, 1));\nx = &d;",
            "intnx(month",
        ),
    ],
)
def test_a_date_out_of_range_is_a_problem_not_a_crash(source, named):
    assert any(named in r for r in problems_of(source))
    assert stub_reasons(source + "\ndata mi.a; set ods.t; y = &d; run;")


def test_any_failure_inside_expand_is_a_problem(monkeypatch):
    def broken(self):
        raise KeyError("boom")

    monkeypatch.setattr(macros.Expander, "run", broken)
    [reason] = problems_of("%let a = 1;\nx = &a;")
    assert "KeyError" in reason
    assert stub_reasons("%let a = 1;\ndata mi.a; set ods.t; run;")


MACRO = (
    __import__("pathlib").Path(macros.__file__).parents[1]
    / "dbt_project/templates/static/macros/run_date.sql"
)


def macro_day(base, interval, count, align):
    env = jinja2.Environment()
    template = env.from_string(
        MACRO.read_text()
        + "{{ run_date('date', [[interval, count, align]], '%Y-%m-%d', "
        "False) }}"
    )
    return template.render(
        modules=type("M", (), {"datetime": datetime}),
        var=lambda name, default: base.isoformat(),
        interval=interval,
        count=count,
        align=align,
    ).strip()


@pytest.mark.parametrize(
    ("base", "interval", "count", "align"),
    [
        (datetime.date(*d), i, n, a)
        for d, i, n, a in itertools.product(
            [(2024, 1, 31), (2024, 2, 29), (2023, 3, 15), (2024, 12, 31)],
            ["day", "month", "year"],
            [-14, -1, 0, 1, 13],
            ["b", "e", "s"],
        )
    ],
)
def test_intnx_in_python_and_in_the_dbt_macro_agree(
    base, interval, count, align
):
    worked = macros.shift(base, interval, count, align)
    assert macro_day(base, interval, count, align) == worked.isoformat()


def test_a_global_set_inside_a_macro_is_seen_outside_it():
    text = expand(
        "%macro m;\n%global g;\n%let g = 7;\n%mend;\n%m\nx = &g;"
    ).text
    assert text.split() == ["x", "=", "7;"]


def test_a_real_number_equal_to_a_code_number_is_left_alone():
    import zlib

    expression = "var('month', 202402)"
    clash = macros.SENTINEL + zlib.crc32(expression.encode())
    code = (
        "%let month = 202402;\n"
        "proc sql;\n"
        f"    create table mi.t as select trip_id, {clash} as code\n"
        "    from ods.trip where service_month = &month;\n"
        "quit;\n"
    )
    done = expand(code, set())
    assert [v.expression for v in done.variables] == [expression]
    assert done.variables[0].sentinel != clash
    assert str(clash) in done.text


def _scan_in_a_test(value, call):
    return (
        f"%let list={value};\n"
        f"%macro m; %if {call} %then %do; data t; set s; run; %end; %mend;\n"
        "%m;\n"
    )


@pytest.mark.parametrize(
    "value, call",
    [
        ("aa-bb-c\nd", "%scan(&list,1,-)=aa"),
        ("aa-bb-c\r\nd", "%scan(&list,2,-)=bb"),
    ],
)
def test_a_word_before_a_line_end_in_a_list_is_scanned(value, call):
    done = expand(_scan_in_a_test(value, call))
    assert done.text.split() == "data t; set s; run; ;".split()


@pytest.mark.parametrize("call", ["%scan(&list,3,-)=c", "%scan(&list,1)=aa"])
def test_a_scanned_word_or_list_that_holds_a_line_end_is_refused(call):
    done = expand(_scan_in_a_test("aa-bb-c\nd", call))
    assert [p.reason for p in done.problems] == [
        "%if: %scan is not worked out (line 3)"
    ]


@pytest.mark.parametrize("comment", ["/* c */", "%* c;"])
def test_a_comment_before_an_else_is_as_if_not_there(comment):
    source = (
        "%macro m;\n%if 0 %then %do; %end;\n{}\n"
        "%else %do;\ndata mi.a; set ods.t; run;\n%end;\n%mend;\n%m"
    )
    with_it = expand(source.format(comment))
    assert not with_it.problems
    assert with_it.text.split() == expand(source.format("")).text.split()
