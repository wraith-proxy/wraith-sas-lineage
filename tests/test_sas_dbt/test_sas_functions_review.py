"""Second round on SAS functions, dates and types (#160), through `sas-dbt`
and `dbt build` on DuckDB. Every expected row is worked out by hand from
SAS's rules, never from our output:

- a two-digit year is read in a 100-year window that starts at YEARCUTOFF=
  (1920 in SAS 9.3 and earlier, 1926 in 9.4, 1940 in the current manual);
  the years every window gives the same century are 40 to 99 (19yy) and 00
  to 19 (20yy), so 99 is 1999 and 05 is 2005;
- a date minus a date is the number of days between them;
- ROUND(x, u) is the nearest multiple of u, halves away from zero.
"""

import re
import subprocess
import sys

import pytest

from sas_lineage.dbt_project.parts import warehouses

from .conftest import check_sas, run_sas_dbt
from .test_sas_functions import _csv, _macros

TABLES = {
    "pr": [
        ["id", "a", "b"],
        [1, "2026-01-31", "2026-02-01"],
        [2, "2025-12-31", "2026-01-01"],
        [3, "2026-02-15", "2026-02-15"],
        [4, "2026-03-31", "2026-01-01"],
        [5, "", "2026-01-01"],
    ],
    "rd": [
        ["id", "x"],
        [1, 12.5],
        [2, -12.5],
        [3, 11],
        [4, 0.375],
        [5, 2.675],
        [6, ""],
    ],
    "nm": [["id", "n", "m"], [1, 5, 2], [2, "", 1]],
}
FIVE = ["1999-03-05"] * 5
# target: (select list after `id,`, from, SAS's rows after the id)
CASES = {
    "mdy_99": ("mdy(3, 5, 99) as r", "pr", FIVE),
    "mdy_05": ("mdy(3, 5, 05) as r", "pr", ["2005-03-05"] * 5),
    "mdy_40": ("mdy(3, 5, 40) as r", "pr", ["1940-03-05"] * 5),
    "mdy_19": ("mdy(3, 5, 19) as r", "pr", ["2019-03-05"] * 5),
    "mdy_four": ("mdy(3, 5, 2026) as r", "pr", ["2026-03-05"] * 5),
    "mdy_no_such_day": ("mdy(2, 30, 99) as r", "pr", [""] * 5),
    "literal_99": ("'05MAR99'd as r", "pr", FIVE),
    "literal_dt_99": (
        "'05MAR99:10:30:00'dt as r",
        "pr",
        ["1999-03-05 10:30:00"] * 5,
    ),
    "input_date7": ("input('05MAR99', date7.) as r", "pr", FIVE),
    "input_date9_two": ("input('05MAR99', date9.) as r", "pr", FIVE),
    "input_yymmdd8": ("input('99-03-05', yymmdd8.) as r", "pr", FIVE),
    "input_ddmmyy8": ("input('05/03/99', ddmmyy8.) as r", "pr", FIVE),
    "input_mmddyy8": ("input('03/05/99', mmddyy8.) as r", "pr", FIVE),
    "input_four": (
        "input('2026-01-31', yymmdd10.) as r",
        "pr",
        ["2026-01-31"] * 5,
    ),
    "input_bad": ("input('bad', date9.) as r", "pr", [""] * 5),
    "days_literal_minus_column": (
        "'05MAR2026'd - a as r",
        "pr",
        ["33", "64", "18", "-26", ""],
    ),
    "days_column_minus_column": (
        "b - a as r, year(a) as ya, year(b) as yb",
        "pr",
        [
            "1,2026,2026",
            "1,2025,2026",
            "0,2026,2026",
            "-89,2026,2026",
            ",,2026",
        ],
    ),
    "days_function_minus_literal": (
        "mdy(3, 5, 2026) - '01JAN2026'd as r",
        "pr",
        ["63"] * 5,
    ),
    "plain_numbers": ("n - m as r", "nm", ["3", ""]),
    "round_5": ("round(x, 5) as r", "rd", ["15", "-15", "10", "0", "5", ""]),
    "round_025": (
        "round(x, 0.25) as r",
        "rd",
        ["12.5", "-12.5", "11", "0.5", "2.75", ""],
    ),
    "round_001": (
        "round(x, 0.01) as r",
        "rd",
        ["12.5", "-12.5", "11", "0.38", "2.68", ""],
    ),
    "round_01": (
        "round(x, 0.1) as r",
        "rd",
        ["12.5", "-12.5", "11", "0.4", "2.7", ""],
    ),
    "exclude": (
        "* exclude (b)",
        "pr",
        ["2026-01-31", "2025-12-31", "2026-02-15", "2026-03-31", ""],
    ),
}


HEADERS = {"exclude": "id,a"}


def _header(name, select):
    if name in HEADERS:
        return HEADERS[name]
    return "id," + ",".join(re.findall(r"\bas (\w+)", select))


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    folder = tmp_path_factory.mktemp("review")
    (folder / "code").mkdir()
    code = "libname ods '/data/ods';\nlibname mi '/data/mi';\nproc sql;\n"
    for name, (select, table, _) in CASES.items():
        first = "" if select.startswith("*") else "id, "
        code += (
            f"create table mi.{name} as select {first}{select} "
            f"from ods.{table};\n"
        )
    (folder / "code" / "main.sas").write_text(code + "quit;\n")
    inputs = folder / "sas_check" / "input"
    inputs.mkdir(parents=True)
    for table, rows in TABLES.items():
        (inputs / f"ods.{table}.csv").write_text(_csv(rows))
    expected = folder / "sas_check" / "expected"
    expected.mkdir()
    for name, (select, _, rows) in CASES.items():
        lines = [f"{i},{row}" for i, row in enumerate(rows, 1)]
        (expected / f"{name}.csv").write_text(
            "\n".join([_header(name, select), *lines]) + "\n"
        )
    work = tmp_path_factory.mktemp("work")
    result = check_sas(folder, work)
    result.project = work / "project"
    return result


def _status(built, name):
    return built.results.get(name, ("no model", ""))[0]


def _model(built, name):
    return (built.project / "models" / "marts" / f"{name}.sql").read_text()


@pytest.mark.parametrize("name", [n for n in CASES if n != "exclude"])
def test_each_target_gives_what_sas_gives(built, name):
    assert _status(built, name) == "pass", built.message


def test_exclude_gives_the_other_columns(built):
    assert _status(built, "exclude") == "pass", built.message


def test_exclude_is_a_macro_so_both_warehouses_run_it(built):
    text = _model(built, "exclude")
    assert "{{ sas_exclude(" in text, text
    assert "exclude (" not in text.lower(), text
    report = (built.project / "report.md").read_text()
    assert "warehouses:" not in report, report


def test_a_date_minus_a_date_is_the_datediff_macro_in_days(built):
    for name in (
        "days_literal_minus_column",
        "days_column_minus_column",
        "days_function_minus_literal",
    ):
        text = _model(built, name)
        assert '{{ sas_datediff("day",' in text, text


def test_a_subtraction_of_unknown_types_is_left_alone_with_no_flag(built):
    text = _model(built, "plain_numbers")
    assert "sas_datediff" not in text, text
    assert "n - m" in text, text
    report = (built.project / "report.md").read_text()
    assert not [
        line
        for line in report.splitlines()
        if "plain_numbers" in line and "warehouses" in line
    ]


def test_a_column_known_only_from_a_date_literal_is_in_the_report(built):
    report = (built.project / "report.md").read_text()
    section = report.split("## Source columns treated as dates")[1]
    section = section.split("\n## ")[0]
    assert "ods.pr.a" in section and "ods.pr.b" in section, section
    assert "ods.nm" not in section, section


def test_round_to_a_unit_is_one_macro_for_every_unit(built):
    for name, unit in (
        ("round_5", "5"),
        ("round_025", "0.25"),
        ("round_001", "0.01"),
    ):
        text = _model(built, name)
        assert f'{{{{ sas_round("x", "{unit}") }}}}' in text, text


def test_sqlfluff_finds_nothing_in_the_project(built):
    done = subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", "."],
        cwd=built.project,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout


# Stubs
STUBS = {
    "mdy_26": ("select id, mdy(3, 5, 26) as r from ods.pr", "1926"),
    "mdy_20": ("select id, mdy(3, 5, 20) as r from ods.pr", "1920"),
    "mdy_39": ("select id, mdy(3, 5, 39) as r from ods.pr", "two-digit"),
    "literal_26": ("select id, '05MAR26'd as r from ods.pr", "two-digit"),
    "literal_dt_30": (
        "select id, '05MAR30:10:30:00'dt as r from ods.pr",
        "two-digit",
    ),
    "input_ymd8_26": (
        "select id, input('26-03-05', yymmdd8.) as r from ods.pr",
        "two-digit",
    ),
    "input_ymd8_column": (
        "select id, input(a, yymmdd8.) as r from ods.pr",
        "two-digit",
    ),
    "input_date7_column": (
        "select id, input(a, date7.) as r from ods.pr",
        "two-digit",
    ),
    "round_zero": ("select id, round(x, 0) as r from ods.rd", "round"),
    "round_negative": ("select id, round(x, -5) as r from ods.rd", "round"),
    "round_column": ("select id, round(x, id) as r from ods.rd", "round"),
}


@pytest.fixture(scope="module")
def stubs(tmp_path_factory):
    code = "proc sql;\n" + "".join(
        f"create table mi.{name} as {query};\n"
        for name, (query, _) in STUBS.items()
    )
    workdir = tmp_path_factory.mktemp("review_stubs")
    result, project = run_sas_dbt({"main.sas": code + "quit;\n"}, workdir)
    assert result.exit_code == 0, result.output
    return {
        path.stem: path.read_text()
        for path in (project / "models" / "stubs").glob("*.sql")
    }


@pytest.mark.parametrize("name", list(STUBS))
def test_what_has_no_certain_form_is_a_stub_that_says_why(stubs, name):
    assert name in stubs, "no Stub"
    first = stubs[name].split("select error")[0].split("-- From:")[0]
    assert STUBS[name][1] in first, first


def test_a_two_digit_year_stub_names_the_windows_that_disagree(stubs):
    text = stubs["mdy_26"].split("-- From:")[0]
    for start in ("1920", "1926", "1940"):
        assert start in text, text
    assert "YEARCUTOFF" in text.upper(), text


def test_a_program_that_sets_yearcutoff_stubs_every_two_digit_year(
    tmp_path,
):
    code = (
        "options yearcutoff=1950;\nproc sql;\n"
        "create table mi.two as select id, mdy(3, 5, 99) as r from ods.pr;\n"
        "create table mi.lit as select id, '05MAR99'd as r from ods.pr;\n"
        "create table mi.four as select id, mdy(3, 5, 2026) as r "
        "from ods.pr;\nquit;\n"
    )
    result, project = run_sas_dbt({"main.sas": code}, tmp_path)
    assert result.exit_code == 0, result.output
    stubs = {
        p.stem: p.read_text() for p in (project / "models/stubs").glob("*")
    }
    assert set(stubs) == {"two", "lit"}, stubs.keys()
    assert "yearcutoff" in stubs["two"].lower().split("-- from:")[0]
    assert (project / "models" / "marts" / "four.sql").exists()


def test_yearcutoff_in_one_program_does_not_reach_another(tmp_path):
    programs = {
        "a.sas": "options yearcutoff=1950;\n",
        "b.sas": (
            "proc sql;\ncreate table mi.b as select id, mdy(3, 5, 99) as r "
            "from ods.pr;\nquit;\n"
        ),
    }
    result, project = run_sas_dbt(programs, tmp_path)
    assert result.exit_code == 0, result.output
    assert (project / "models" / "marts" / "b.sql").exists()


def test_mdy_with_a_column_year_says_two_digit_years_are_not_handled(
    tmp_path,
):
    code = (
        "proc sql;\ncreate table mi.c as select id, mdy(3, 5, id) as r "
        "from ods.pr;\nquit;\n"
    )
    result, project = run_sas_dbt({"main.sas": code}, tmp_path)
    assert result.exit_code == 0, result.output
    text = (project / "models" / "marts" / "c.sql").read_text()
    assert "two-digit year" in text, text


def test_the_report_lists_a_column_compared_with_a_date_literal(tmp_path):
    code = (
        "proc sql;\n"
        "create table mi.c as select id from ods.cmp "
        "where c > '01JAN2026'd;\n"
        "create table mi.e as select id, e - '01JAN2026'd as r "
        "from ods.cmp;\nquit;\n"
    )
    result, project = run_sas_dbt({"main.sas": code}, tmp_path)
    assert result.exit_code == 0, result.output
    report = (project / "report.md").read_text()
    section = report.split("## Source columns treated as dates")[1]
    section = section.split("\n## ")[0]
    assert "ods.cmp.c" in section and "ods.cmp.e" in section, section


def test_exclude_is_run_in_sqlfluff_clean_models(tmp_path):
    code = (
        "proc sql;\ncreate table mi.x as select * exclude (b) from ods.pr;"
        "\nquit;\n"
    )
    result, project = run_sas_dbt({"main.sas": code}, tmp_path)
    assert result.exit_code == 0, result.output
    done = subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", "."],
        cwd=project,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout


# The three forms only a tree can give today: the writer is tested on trees.
def _tree(sql):
    import sqlglot

    return sqlglot.parse_one(sql, read="duckdb")


def test_rename_is_a_macro_and_says_where_bigquery_moves_the_column():
    tree = _tree("select * rename (a as b) from t")
    text = warehouses.printed(tree)
    assert "sas_rename(" in text and "rename (" not in text.lower(), text
    assert warehouses.differences(tree) == []
    assert any(
        "after the other columns" in n for n in warehouses.moved(tree)
    ), "no flag"


def test_union_all_by_name_is_a_macro_and_has_no_difference_left():
    tree = _tree("select * from a union all by name select * from b")
    text = warehouses.printed(tree)
    assert "sas_by_name_side(" in text, text
    assert "union all by name" in text.lower(), text
    assert warehouses.differences(tree) == []


def test_a_union_that_is_not_by_name_has_no_macro():
    tree = _tree("select * from a union all select * from b")
    assert "sas_" not in warehouses.printed(tree)


@pytest.mark.parametrize(
    "name, arguments, target, expected",
    [
        ("sas_exclude", ("a, b",), "duckdb", "exclude (a, b)"),
        ("sas_exclude", ("a, b",), "bigquery", "except (a, b)"),
        ("sas_rename", ([["a", "b"]],), "duckdb", "rename (a as b)"),
        ("sas_rename", ([["a", "b"]],), "bigquery", "except (a), a as b"),
        (
            "sas_rename",
            ([["a", "b"], ["c", "d"]],),
            "bigquery",
            "except (a, c), a as b, c as d",
        ),
        (
            "sas_rename",
            ([["a", "b"]], "t"),
            "bigquery",
            "except (a), t.a as b",
        ),
        ("sas_by_name_side", (), "duckdb", ""),
        ("sas_by_name_side", (), "bigquery", "full outer"),
    ],
)
def test_the_text_each_warehouse_gets_for_the_three_macros(
    name, arguments, target, expected
):
    assert str(getattr(_macros(target), name)(*arguments)).strip() == expected


def test_the_macros_still_render_where_dbt_is_absent():
    from importlib.resources import files

    import jinja2

    source = (
        files("sas_lineage.dbt_project")
        / "templates/static/macros/sas_functions.sql"
    ).read_text()
    module = jinja2.Environment().from_string(source).module
    assert "a" in str(module.sas_exclude("a"))


MODIFIED = {
    "select trip_id, trip_date format=date9. from ods.trips": (
        "select trip_id, trip_date from ods.trips"
    ),
    "select a as n format = date9. label='When' from t": (
        "select a as n from t"
    ),
    "select a format=$garage. as n, b format=comma12.2 from t": (
        "select a as n, b from t"
    ),
    "select a, max(d) as md format date9., b format $12. from t": (
        "select a, max(d) as md, b from t"
    ),
    "select a as n informat=best. transcode=no, b format=best. from t": (
        "select a as n, b from t"
    ),
    "select sum(trips) 'Total trips', b \"Lab el\" from t": (
        "select sum(trips), b from t"
    ),
    "select a from (select a label='x' from t) where a = 1": (
        "select a from (select a from t) where a = 1"
    ),
}


@pytest.mark.parametrize("query, plain", MODIFIED.items())
def test_a_column_modifier_is_taken_out_of_the_query(query, plain):
    from sas_lineage.translator.sas_sql_text import to_sql

    assert (
        re.sub(r"\s+", " ", to_sql(query))
        .replace(" ,", ",")
        .replace(" from", " from")
        .split()
        == plain.split()
    )


def test_a_column_called_format_or_label_is_still_a_column():
    from sas_lineage.translator.sas_sql_text import to_sql

    query = (
        "select label, format from t where label = 'x' "
        "having format = 1 order by label"
    )
    assert to_sql(query) == query
    query = (
        "select case when label = 'x' then 1 end as c, f(format = 1) from t"
    )
    assert to_sql(query) == query


def test_length_cuts_text_and_leaves_a_number(tmp_path):
    code = (
        "libname ods '/data/ods';\nlibname mi '/data/mi';\nproc sql;\n"
        "create table mi.a as select id, s length=2 as t, "
        "n length=4 as m, q length=3 from ods.cl where s = 'x';\nquit;\n"
    )
    result, project = run_sas_dbt({"main.sas": code}, tmp_path)
    assert result.exit_code == 0, result.output
    text = (project / "models" / "marts" / "a.sql").read_text()
    assert "substr(s, 1, 2) as t" in text.replace("  ", " "), text
    assert "sas_cutlength" not in text, text
    assert "substr(n" not in text and "substr(q" not in text, text
    assert "/* SAS: length= cuts" in text, text


def test_the_pjt_cases_with_modifiers_all_become_models(tmp_path):
    code = (
        "libname ods '/data/ods';\nlibname mart '/data/mart';\nproc sql;\n"
        "create table mart.a as select trip_id, trip_date format=date9. "
        "from ods.trips;\n"
        "create table mart.b as select trip_id, trip_date as n format=date9., "
        "trip_id as m from ods.trips;\n"
        "create table mart.c as select trip_id, trip_date as n format = "
        "date9. label='When' from ods.trips;\n"
        "create table mart.d as select trip_id, sum(trip_id) 'Total' "
        "from ods.trips group by trip_id;\nquit;\n"
    )
    result, project = run_sas_dbt({"main.sas": code}, tmp_path)
    assert result.exit_code == 0, result.output
    for name in "abcd":
        assert (project / "models" / "marts" / f"{name}.sql").exists(), name
        assert (
            "format"
            not in (project / "models" / "marts" / f"{name}.sql")
            .read_text()
            .lower()
        )


@pytest.mark.parametrize(
    "select, reason",
    [
        (
            "'01MAR2026'd - '05MAR2026:10:00:00'dt as r",
            "a date and a datetime",
        ),
        (
            "'01MAR2026'd + '05MAR2026:10:00:00'dt as r",
            "a date and a datetime",
        ),
        (
            "input(a, yymmdd10.) as r from ods.pr where a > '01JAN2026'd",
            "input of a date",
        ),
    ],
)
def test_what_has_no_true_answer_is_a_stub_with_its_reason(
    tmp_path, select, reason
):
    from_ = "" if " from " in select else " from ods.pr"
    code = (
        "libname ods '/data/ods';\nlibname mi '/data/mi';\nproc sql;\n"
        f"create table mi.s as select id, {select}{from_};\nquit;\n"
    )
    result, project = run_sas_dbt({"main.sas": code}, tmp_path)
    assert result.exit_code == 0, result.output
    assert not (project / "models" / "marts" / "s.sql").exists()
    assert reason in (project / "report.md").read_text()
