"""A condition SAS gives is true or false, never unknown, so what it means
cannot depend on what it sits beside.

Each condition `sas_rows` can make is put under `and`, `or` and `not`, in a
`where`, a `case`, a value and a join, next to conditions that are true,
false and missing. The rows must be the rows SAS keeps, worked out by hand in
`SAS` below, and no `or` may be printed without brackets where a bracket
changes the rows. DuckDB runs the SQL; no dbt build here.
"""

import math
from math import isfinite

import duckdb
import pytest
from sqlglot import exp

from .conftest import translated


def low(value):
    """SAS puts a missing value below every other, text and number."""
    return (0,) if value is None else (1, value)


def lt(x, y):
    return low(x) < low(y)


def eq(x, y):
    return low(x) == low(y)


def known(*values):
    return all(v is not None for v in values)


def total(*values):
    seen = [v for v in values if v is not None]
    return sum(seen) if seen else None


def biggest(*values):
    seen = [v for v in values if v is not None]
    return max(seen) if seen else None


def like(text, start):
    return text is not None and text.startswith(start)


# The lists a subquery gives: m1 has no missing value, m2 has one, m3 is
# empty.
M1 = (1.0, 5.0)
M2 = (1.0, None)
M3 = ()


def members_below(b):
    """What `select v from m2 where v >= b` gives."""
    return [v for v in M2 if not lt(v, b)]


# What each condition means in SAS: (name, the text with {p} before each
# column, what a row gives). A row is a dict of a, b (numbers) and s (text).
SAS = [
    ("lt", "{p}a < 3", lambda r: lt(r["a"], 3)),
    ("le", "{p}a <= 1", lambda r: not lt(1, r["a"])),
    ("gt", "{p}a > 1", lambda r: lt(1, r["a"])),
    ("ge", "{p}a >= 5", lambda r: not lt(r["a"], 5)),
    ("eq", "{p}a = 1", lambda r: eq(r["a"], 1)),
    ("ne", "{p}a ne 5", lambda r: not eq(r["a"], 5)),
    ("lt_columns", "{p}a < {p}b", lambda r: lt(r["a"], r["b"])),
    ("ge_columns", "{p}a >= {p}b", lambda r: not lt(r["a"], r["b"])),
    ("eq_columns", "{p}a = {p}b", lambda r: eq(r["a"], r["b"])),
    ("ne_columns", "{p}a ne {p}b", lambda r: not eq(r["a"], r["b"])),
    ("lt_dot", "{p}a < .", lambda r: False),
    ("ge_dot", "{p}a >= .", lambda r: True),
    ("eq_dot", "{p}a = .", lambda r: r["a"] is None),
    ("ne_dot", "{p}a ne .", lambda r: r["a"] is not None),
    (
        "between",
        "{p}a between 1 and 3",
        lambda r: not lt(r["a"], 1) and not lt(3, r["a"]),
    ),
    (
        "not_between",
        "{p}a not between 1 and 3",
        lambda r: lt(r["a"], 1) or lt(3, r["a"]),
    ),
    (
        "between_columns",
        "{p}a between {p}b and 5",
        lambda r: not lt(r["a"], r["b"]) and not lt(5, r["a"]),
    ),
    ("in", "{p}a in (1, 5)", lambda r: r["a"] in (1, 5)),
    ("not_in", "{p}a not in (1, 5)", lambda r: r["a"] not in (1, 5)),
    ("in_missing", "{p}a in (1, .)", lambda r: r["a"] in (1, None)),
    (
        "not_in_missing",
        "{p}a not in (1, .)",
        lambda r: r["a"] not in (1, None),
    ),
    ("is_missing", "{p}a is missing", lambda r: r["a"] is None),
    ("is_not_missing", "{p}a is not missing", lambda r: r["a"] is not None),
    ("sum_lt", "sum({p}a, {p}b) < 3", lambda r: lt(total(r["a"], r["b"]), 3)),
    (
        "max_gt",
        "max({p}a, {p}b) > 1",
        lambda r: lt(1, biggest(r["a"], r["b"])),
    ),
    (
        "plus_lt",
        "{p}a + {p}b < 3",
        lambda r: lt(
            r["a"] + r["b"] if known(r["a"], r["b"]) else None,
            3,
        ),
    ),
    (
        "divide_gt",
        "{p}a / {p}b > 1",
        lambda r: lt(
            1,
            r["a"] / r["b"] if known(r["a"], r["b"]) else None,
        ),
    ),
    (
        "coalesce_lt",
        "coalesce({p}a, 0) < 1",
        lambda r: lt(r["a"] if r["a"] is not None else 0, 1),
    ),
    (
        "case",
        "case when {p}a < 3 then 1 else 0 end = 1",
        lambda r: lt(r["a"], 3),
    ),
    ("text_eq", "{p}s = 'x'", lambda r: r["s"] == "x"),
    ("text_ne", "{p}s ne 'x'", lambda r: r["s"] != "x"),
    ("text_lt", "{p}s < 'y'", lambda r: lt(r["s"], "y")),
    ("text_gt", "{p}s > 'x'", lambda r: lt("x", r["s"])),
    ("text_ge", "{p}s >= 'x'", lambda r: not lt(r["s"], "x")),
    ("text_blank", "{p}s = ' '", lambda r: r["s"] is None),
    ("text_not_blank", "{p}s ne ' '", lambda r: r["s"] is not None),
    ("text_in", "{p}s in ('x', ' ')", lambda r: r["s"] in ("x", None)),
    (
        "text_not_in",
        "{p}s not in ('x', ' ')",
        lambda r: r["s"] not in ("x", None),
    ),
    ("text_not_in_plain", "{p}s not in ('x')", lambda r: r["s"] != "x"),
    ("like", "{p}s like 'x%'", lambda r: like(r["s"], "x")),
    ("not_like", "{p}s not like 'x%'", lambda r: not like(r["s"], "x")),
    ("contains", "{p}s contains 'x'", lambda r: r["s"] == "x"),
    ("not_contains", "{p}s not contains 'x'", lambda r: r["s"] != "x"),
    (
        "text_between",
        "{p}s between 'x' and 'y'",
        lambda r: not lt(r["s"], "x") and not lt("y", r["s"]),
    ),
    ("text_missing", "{p}s is missing", lambda r: r["s"] is None),
    ("upcase", "upcase({p}s) = 'X'", lambda r: r["s"] == "x"),
    ("in_select", "{p}a in (select v from m2)", lambda r: r["a"] in M2),
    (
        "not_in_select",
        "{p}a not in (select v from m2)",
        lambda r: r["a"] not in M2,
    ),
    ("in_select_set", "{p}a in (select v from m1)", lambda r: r["a"] in M1),
    (
        "not_in_select_set",
        "{p}a not in (select v from m1)",
        lambda r: r["a"] not in M1,
    ),
    ("in_empty", "{p}a in (select v from m3)", lambda r: False),
    ("not_in_empty", "{p}a not in (select v from m3)", lambda r: True),
    ("literal_in_select", "5 in (select v from m2)", lambda r: False),
    ("literal_not_in_select", "5 not in (select v from m2)", lambda r: True),
    (
        "literal_not_in_found",
        "1 not in (select v from m2)",
        lambda r: False,
    ),
    (
        "text_in_select",
        "{p}s in (select s from t where s ne 'y')",
        lambda r: r["s"] in ("x", None),
    ),
    (
        "text_not_in_select",
        "{p}s not in (select s from t where s ne 'y')",
        lambda r: r["s"] not in ("x", None),
    ),
    (
        "in_aggregate",
        "{p}a in (select max(v) from m1)",
        lambda r: r["a"] == 5,
    ),
    (
        "not_in_aggregate",
        "{p}a not in (select max(v) from m2)",
        lambda r: r["a"] != 1,
    ),
    (
        "not_in_correlated",
        "{p}a not in (select v from m2 where v >= {p}b)",
        lambda r: r["a"] not in members_below(r["b"]),
    ),
    (
        "inner_and",
        "({p}a < 3 and {p}b ne 1)",
        lambda r: lt(r["a"], 3) and not eq(r["b"], 1),
    ),
    (
        "inner_or",
        "({p}a < 3 or {p}b ne 1)",
        lambda r: lt(r["a"], 3) or not eq(r["b"], 1),
    ),
    (
        "inner_not",
        "not ({p}a < 3 or {p}s = 'x')",
        lambda r: not (lt(r["a"], 3) or r["s"] == "x"),
    ),
]

# The conditions it is put beside: true, false and missing in turn.
BESIDE = [
    ("b_eq", "{p}b = 2", lambda r: r["b"] == 2),
    ("b_lt", "{p}b < 2", lambda r: lt(r["b"], 2)),
]

# How it is put beside them: the text, and what the rows give, from the
# truth of the condition x and of the two beside it, y and z.
COMBINED = [
    ("{x}", lambda x, y, z: x),
    ("{x} and {y}", lambda x, y, z: x and y),
    ("{y} and {x}", lambda x, y, z: y and x),
    ("{x} or {y}", lambda x, y, z: x or y),
    ("{y} or {x}", lambda x, y, z: y or x),
    ("not {x}", lambda x, y, z: not x),
    ("not {x} and {y}", lambda x, y, z: not x and y),
    ("not {x} or {y}", lambda x, y, z: not x or y),
    ("{y} or {x} and {z}", lambda x, y, z: y or (x and z)),
    ("{y} and {x} or {z}", lambda x, y, z: (y and x) or z),
    ("not ({x} or {y})", lambda x, y, z: not (x or y)),
    ("not ({x} and {y})", lambda x, y, z: not (x and y)),
    ("{x} and {y} and {z}", lambda x, y, z: x and y and z),
    ("{x} or {y} or {z}", lambda x, y, z: x or y or z),
]
FEWER = COMBINED[:6]

ROWS = [
    {"id": i, "a": a, "b": b, "s": s}
    for i, (a, b, s) in enumerate(
        (a, b, s)
        for a in (1.0, 5.0, None)
        for b in (1.0, 2.0, None)
        for s in ("x", "y", None)
    )
]


@pytest.fixture(scope="module")
def con():
    connection = duckdb.connect()
    connection.execute("create table t (id int, a double, b double, s text)")
    connection.executemany(
        "insert into t values (?, ?, ?, ?)",
        [(r["id"], r["a"], r["b"], r["s"]) for r in ROWS],
    )
    for name, values in (("m1", M1), ("m2", M2), ("m3", M3)):
        connection.execute(f"create table {name} (v double)")
        for value in values:
            connection.execute(f"insert into {name} values (?)", [value])
    yield connection
    connection.close()


def run(con, query):
    tree = translated(query)
    return con.execute(tree.sql(dialect="duckdb")).fetchall(), tree


def written(template, x, y, z, p=""):
    return template.format(
        x=x[1].format(p=p), y=y[1].format(p=p), z=z[1].format(p=p)
    )


def keep(want, x, y, z):
    return {r["id"] for r in ROWS if want(x[2](r), y[2](r), z[2](r))}


def unbracketed(tree):
    """Each `and` and `or` that has no bracket where one is needed."""
    found = []
    for node in tree.find_all(exp.Or, exp.And):
        parent = node.parent
        if isinstance(parent, exp.Connector):
            bad = isinstance(parent, exp.And) and isinstance(node, exp.Or)
        else:
            bad = isinstance(
                parent, (exp.Unary, exp.Binary, exp.Predicate)
            ) and not isinstance(parent, exp.Paren)
        if bad:
            found.append(node.sql())
    return found


def _every(check):
    return pytest.mark.parametrize("x", SAS, ids=[name for name, _, _ in SAS])(
        check
    )


@_every
def test_where_keeps_the_rows_sas_keeps(con, x):
    for y, z in [(BESIDE[0], BESIDE[1]), (BESIDE[1], BESIDE[0])]:
        for template, want in COMBINED:
            query = "select id from t where " + written(template, x, y, z)
            rows, tree = run(con, query)
            assert {r[0] for r in rows} == keep(want, x, y, z), query
            assert not unbracketed(tree), query


@_every
def test_case_keeps_the_rows_sas_keeps(con, x):
    y, z = BESIDE
    for template, want in FEWER:
        condition = written(template, x, y, z)
        query = (
            f"select id from t where case when {condition} "
            "then 1 else 0 end = 1"
        )
        rows, tree = run(con, query)
        assert {r[0] for r in rows} == keep(want, x, y, z), query
        assert not unbracketed(tree), query


@_every
def test_a_value_is_1_when_sas_keeps_the_row(con, x):
    y, z = BESIDE
    for template, want in FEWER:
        condition = written(template, x, y, z)
        rows, tree = run(con, f"select id, ({condition}) as f from t")
        wanted = keep(want, x, y, z)
        assert {r[0]: r[1] for r in rows} == {
            r["id"]: int(r["id"] in wanted) for r in ROWS
        }, condition
        assert not unbracketed(tree), condition


@_every
def test_a_join_keeps_the_rows_sas_keeps(con, x):
    y, z = BESIDE
    for template, want in FEWER:
        condition = written(template, x, y, z, p="x.")
        query = (
            "select x.id from t as x inner join t as y "
            f"on x.id = y.id and {condition}"
        )
        rows, tree = run(con, query)
        assert {r[0] for r in rows} == keep(want, x, y, z), query
        assert not unbracketed(tree), query


def test_a_missing_text_is_tested_as_null_and_nothing_else():
    sql = translated(
        "select id from t where s = ' ' or s is missing or s in ('x', ' ')"
    ).sql(dialect="duckdb")
    assert "IS NULL" in sql
    assert "''" not in sql


# Where SQL gives NaN, inf or an error, SAS gives a missing value.
XS = (-2.0, 0.0, 4.0, None)
YS = (-1.0, 0.5, 2.0, 0.0, None)
NUMBERS = [
    (i, x, y) for i, (x, y) in enumerate((x, y) for x in XS for y in YS)
]


def power_of(x, y):
    if x is None or y is None:
        return None
    if (x < 0 and y != int(y)) or (x == 0 and y < 0):
        return None
    return x**y


def divided(x, y):
    return None if x is None or y in (None, 0) else x / y


def remainder(x, y):
    return None if x is None or y in (None, 0) else math.fmod(x, y)


def root(x, y):
    return None if x is None or x < 0 else math.sqrt(x)


@pytest.fixture(scope="module")
def numbers():
    connection = duckdb.connect()
    connection.execute("create table n (id int, x double, y double)")
    for row in NUMBERS:
        connection.execute("insert into n values (?, ?, ?)", list(row))
    yield connection
    connection.close()


@pytest.mark.parametrize(
    "text, want",
    [
        ("x ** y", power_of),
        ("x ** 0.5", lambda x, y: power_of(x, 0.5)),
        ("x ** -1", lambda x, y: power_of(x, -1.0)),
        ("x ** 2", lambda x, y: power_of(x, 2.0)),
        ("(-2) ** y", lambda x, y: power_of(-2.0, y)),
        ("0 ** y", lambda x, y: power_of(0.0, y)),
        ("x / y", divided),
        ("x / 0", lambda x, y: None),
        ("mod(x, y)", remainder),
        ("sqrt(x)", root),
    ],
)
def test_where_sql_gives_nan_inf_or_an_error_sas_gives_missing(
    numbers, text, want
):
    rows, _ = run(numbers, f"select id, {text} as r from n")
    got = {i: r for i, r in rows}
    assert got == pytest.approx(
        {i: want(x, y) for i, x, y in NUMBERS}, nan_ok=False
    )
    assert not [r for r in got.values() if r is not None and not isfinite(r)]


def comments(query):
    return [
        c.strip()
        for c in translated(query).sql(comments=True).split("/*")[1:]
        for c in c.split("*/")[:1]
    ]


def test_a_comment_about_missing_values_is_true_for_text_and_numbers():
    for query in (
        "select id from t where a < 3",
        "select id from t where s < 'y'",
        "select id from t where s < a",
    ):
        said = comments(query)
        assert said == ["SAS: a missing value is lower than any value"], query


def test_a_comment_about_a_missing_dot_says_what_the_comparison_tests():
    assert comments("select id from t where a < .") == [
        "SAS: nothing is lower than a missing value"
    ]
    assert comments("select id from t where a = .") == [
        "SAS: . is a missing value, so this tests for one"
    ]


def test_two_missing_dots_compare_the_way_sas_does(con):
    rows, _ = run(con, "select id from t where . = . and not . < .")
    assert len(rows) == len(ROWS)
    rows, _ = run(con, "select id from t where . ne .")
    assert rows == []


def test_no_condition_is_written_where_it_can_never_matter():
    sql = translated("select id from t where coalesce(a, 0) < 1").sql()
    assert "NULL" not in sql
    assert comments("select id from t where coalesce(a, 0) < 1") == []
    sql = translated("select id, a / 0 as z, b / (a - a) as w from t").sql()
    assert "NULLIF(0, 0)" not in sql
    assert sql.count("NULLIF") == 1
