"""From the second review of #158. Rows are worked out by hand from SAS's
rules, never from our output; DuckDB runs the SQL, no dbt build here."""

import re

import duckdb
import pytest
import sqlglot
from sqlglot import exp

from sas_lineage.translator import sas_rows, sas_sql_text
from sas_lineage.translator.refused import Refused

from .conftest import translated

# Text as staging writes it: a blank or empty text is NULL.
T = [
    (1, "x", "x"),
    (2, None, None),
    (3, "x", "y"),
    (4, "abc", "abc"),
    (5, None, "y"),
    (6, "x", None),
]


@pytest.fixture(scope="module")
def con():
    connection = duckdb.connect()
    connection.execute("create table t (id int, s text, u text, n double)")
    for i, s, u in T:
        connection.execute(
            "insert into t values (?, ?, ?, ?)",
            [i, s, u, None if i in (2, 5) else float(i)],
        )
    connection.execute("create table w (id int, s text)")
    for i, s, _ in T:
        connection.execute("insert into w values (?, ?)", [i, s])
    yield connection
    connection.close()


def ids(con, query):
    sql = translated(query).sql(dialect="duckdb")
    return sorted(r[0] for r in con.execute(sql).fetchall())


# `coalesce(s, ' ')` is a missing text where s is missing: a blank is
# missing, so it does not make the answer certain.
@pytest.mark.parametrize(
    "condition, want",
    [
        ("coalesce(s, ' ') = coalesce(u, ' ')", [1, 2, 4]),
        ("coalesce(s, ' ') = u", [1, 2, 4]),
        ("s = coalesce(u, ' ')", [1, 2, 4]),
        ("coalescec(s, ' ') = u", [1, 2, 4]),
        ("coalesce(s, ' ') ne coalesce(u, ' ')", [3, 5, 6]),
        ("coalesce(s, '') = coalesce(u, '')", [1, 2, 4]),
        ("coalesce(s, 'n') = coalesce(u, 'n')", [1, 2, 4]),
        ("n = coalesce(n, .)", [1, 2, 3, 4, 5, 6]),
        ("coalesce(s, ' ') = ' '", [2, 5]),
    ],
)
def test_a_text_that_may_still_be_missing_is_compared_as_any_column(
    con, condition, want
):
    assert ids(con, f"select id from t where {condition}") == want


def test_a_blank_text_does_not_make_a_join_key_certain(con):
    query = (
        "select x.id, y.id as yid from t as x inner join t as y "
        "on coalesce(x.s, ' ') = coalesce(y.s, ' ') and x.id < y.id"
    )
    sql = translated(query).sql(dialect="duckdb")
    assert "IS NOT DISTINCT FROM" not in sql
    got = sorted(con.execute(sql).fetchall())
    want = sorted(
        (a[0], b[0]) for a in T for b in T if a[0] < b[0] and a[1] == b[1]
    )
    assert got == want


@pytest.mark.parametrize(
    "query",
    [
        "select id, n from t having n > avg(n)",
        "select g, id, n from t group by g having n = max(n)",
        "select id from t group by s having max(n) > 1",
    ],
)
def test_a_summary_remerged_in_a_having_is_refused_not_sent_to_dbt(query):
    with pytest.raises(Refused, match="remerged"):
        translated(query)


@pytest.mark.parametrize(
    "query",
    [
        "select s, sum(n) as total from t group by s having total > 3",
        "select s, sum(n) as total from t group by s having sum(n) > 3",
        "select s from t group by s having s > 'a'",
        "select s from t group by s having count(*) > 1",
        "select count(*) as k from t having count(*) > 1",
    ],
)
def test_a_having_that_needs_no_remerge_is_translated(query):
    translated(query)


def flags(query):
    from sas_lineage.translator.context import Context
    from sas_lineage.translator.readers.proc_sql import _create
    from sas_lineage.translator.steps import Statement, Step

    statement = Statement("a.sas", 0, 1, 1, f"create table mi.x as {query}")
    step = _create(statement, Context())
    assert isinstance(step, Step), step
    return [f.code for f in step.flags]


# SAS compares a date, a number of days, with a datetime, a number of
# seconds, as two numbers. The step is flagged where the code itself shows
# both kinds, in one comparison or against one column.
@pytest.mark.parametrize(
    "condition",
    [
        "'01mar2024'd < '01mar2024:08:00'dt",
        "today() > '01mar2024:08:00'dt",
        "datepart(ts) = '01mar2024:08:00'dt",
        "d >= '01mar2024'd and d < '02mar2024:00:00:00'dt",
        "ts >= '01mar2024:08:00'dt and ts < today()",
        "d between '01mar2024'd and '01apr2024:00:00:00'dt",
        "d in ('01mar2024'd, '01mar2024:08:00:00'dt)",
        "x.d = today() and '01mar2024:08:00'dt > x.d",
    ],
)
def test_a_date_beside_a_datetime_that_the_code_shows_is_flagged(condition):
    assert "date-and-datetime" in flags(
        f"select id from ods.t as x where {condition}"
    )


@pytest.mark.parametrize(
    "condition",
    [
        "d < ts",
        "d < '01mar2024'd and ts >= '01mar2024:10:00:00'dt",
        "d = today() and datepart(ts) = '01mar2024'd",
        "d > '01mar2024'd",
        "ts > '01mar2024:08:00:00'dt",
        "ts = '01mar2024:08:00'dt",
        "d is not missing",
    ],
)
def test_what_the_code_does_not_show_is_left_alone(condition):
    assert "date-and-datetime" not in flags(
        f"select id from ods.t where {condition}"
    )


@pytest.mark.parametrize(
    "query",
    [
        "select id from t where ts is not missing",
        "select id from t where a > .",
        "select id from t where a ne .",
        "select id from t where a < b",
        "select id from t where a > b",
        "select id from t where a <= b and a >= b",
        "select id from t where not (a < b)",
        "select id, a ne . as f from t",
    ],
)
def test_a_value_that_is_not_missing_is_printed_is_not_null(query):
    sql = translated(query).sql(dialect="duckdb")
    assert "IS NOT NULL" in sql or "IS NULL" in sql
    assert not re.search(r"NOT \(?[\w.]+\)? IS NULL", sql), sql
    assert not re.search(r"NOT \w+ IS", sql), sql


def test_is_not_null_gives_the_rows_of_not_is_null(con):
    got = ids(con, "select id from t where s is not missing")
    assert got == sorted(r[0] for r in T if r[1] is not None)


# The lexer gives `id`, `label`, `format` and the like a keyword kind. After
# a `.`, or where SQL does not reserve the word, it is a column, so a `ne`
# after it is an operator, not a column of its own.
@pytest.mark.parametrize(
    "condition",
    [
        "y.id ne 3",
        "y.id ne x.id",
        "y.label ne x.format",
        "id ne 3",
        "label eq 'a'",
        "format ne x.id and x.id ne 2",
        "x.id gt y.id",
    ],
)
def test_a_word_sas_reserves_is_a_column_before_a_comparison_word(condition):
    tree = sqlglot.parse_one(
        sas_sql_text.to_sql(f"select 1 from t as x, t as y where {condition}")
    )
    assert tree.find(exp.NEQ, exp.EQ, exp.GT)
    assert not [
        c for c in tree.find_all(exp.Column) if c.name.lower() in ("ne", "eq")
    ]


def test_a_correlated_ne_gives_sas_rows(con):
    got = ids(
        con,
        "select id from t as x where s in "
        "(select s from w as y where y.id ne x.id)",
    )
    want = sorted(
        a[0]
        for a in T
        if any(
            b[0] != a[0] and (b[1] == a[1] or (b[1] is None and a[1] is None))
            for b in T
        )
    )
    assert got == want


def test_the_date_flag_says_what_sas_compares_and_what_to_use():
    said = sas_rows.DATE_AND_DATETIME
    assert "days with seconds" in said
    assert "datepart()" in said
    assert "meet" not in said
