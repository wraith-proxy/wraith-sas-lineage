"""A join matches a missing key to a missing key, as SAS does.

Where the condition is a top-level `and` part of an `on`, of a `where`
over a comma join, or of a subquery's `where` that matches the outer query,
it is written `(a.k = b.k or (a.k is null and b.k is
null))`, which BigQuery runs as a hash join. Elsewhere it is `is not distinct
from`, since the first form gives NULL, not false, when one side is missing.
The rows are worked out by hand in Python, where `None == None`, and DuckDB
runs the SQL.
"""

import re

import duckdb
import pytest
from sqlglot import exp

from sas_lineage.translator import sas_rows

from .conftest import translated

LEFT = [
    {"k1": 1, "k2": "a", "lv": "L1"},
    {"k1": None, "k2": "a", "lv": "L2"},
    {"k1": 2, "k2": None, "lv": "L3"},
    {"k1": None, "k2": None, "lv": "L4"},
    {"k1": 3, "k2": "b", "lv": "L5"},
]
RIGHT = [
    {"k1": 1, "k2": "a", "rv": "R1"},
    {"k1": None, "k2": "a", "rv": "R2"},
    {"k1": 2, "k2": None, "rv": "R3"},
    {"k1": None, "k2": None, "rv": "R4"},
    {"k1": 4, "k2": "c", "rv": "R5"},
    {"k1": None, "k2": "a", "rv": "R6"},
]
THIRD = [
    {"k1": 1, "tv": "T1"},
    {"k1": None, "tv": "T2"},
    {"k1": 7, "tv": "T3"},
]

JOIN_KEY = "(l.k1 = r.k1 OR (l.k1 IS NULL AND r.k1 IS NULL))"
SECOND_KEY = "(l.k2 = r.k2 OR (l.k2 IS NULL AND r.k2 IS NULL))"


@pytest.fixture(scope="module")
def con():
    connection = duckdb.connect()
    connection.execute("create table l (k1 int, k2 text, lv text)")
    connection.execute("create table r (k1 int, k2 text, rv text)")
    connection.execute("create table x (k1 int, tv text)")
    for name, rows in (("l", LEFT), ("r", RIGHT), ("x", THIRD)):
        for row in rows:
            marks = ", ".join("?" for _ in row)
            connection.execute(
                f"insert into {name} values ({marks})", list(row.values())
            )
    yield connection
    connection.close()


def rows_of(con, query):
    sql = translated(query).sql(dialect="duckdb")
    return sorted(con.execute(sql).fetchall(), key=repr)


def sas_join(kind, keys, left=LEFT, right=RIGHT):
    """The pairs of `(left, right)` rows a SAS join gives, a missing key
    equal to a missing key; the unmatched side is None."""
    pairs, used = [], set()
    for a in left:
        found = [
            i for i, b in enumerate(right) if all(a[k] == b[k] for k in keys)
        ]
        used.update(found)
        pairs += [(a, right[i]) for i in found]
        if not found and kind in ("left", "full"):
            pairs.append((a, None))
    if kind in ("right", "full"):
        pairs += [(None, b) for i, b in enumerate(right) if i not in used]
    return pairs


def values(pairs):
    return sorted(
        ((a["lv"] if a else None, b["rv"] if b else None) for a, b in pairs),
        key=repr,
    )


@pytest.mark.parametrize("kind", ["inner", "left", "right", "full"])
@pytest.mark.parametrize("keys", [("k1",), ("k1", "k2")])
def test_each_join_matches_a_missing_key_to_a_missing_key(con, kind, keys):
    on = " and ".join(f"l.{k} = r.{k}" for k in keys)
    query = f"select l.lv, r.rv from l {kind} join r on {on}"
    assert rows_of(con, query) == values(sas_join(kind, keys))


def test_a_comma_join_matches_a_missing_key_to_a_missing_key(con):
    query = "select l.lv, r.rv from l, r where l.k1 = r.k1 and l.k2 = r.k2"
    assert rows_of(con, query) == values(sas_join("inner", ("k1", "k2")))


def test_three_tables_match_missing_keys(con):
    query = (
        "select l.lv, r.rv, x.tv from l inner join r on l.k1 = r.k1 "
        "left join x on r.k1 = x.k1"
    )
    want = []
    for a, b in sas_join("inner", ("k1",)):
        found = [t for t in THIRD if t["k1"] == b["k1"]]
        want += [(a["lv"], b["rv"], t["tv"]) for t in found] or [
            (a["lv"], b["rv"], None)
        ]
    assert rows_of(con, query) == sorted(want, key=repr)


def test_a_comma_join_of_three_tables(con):
    query = (
        "select l.lv, r.rv, x.tv from l, r, x "
        "where l.k1 = r.k1 and r.k1 = x.k1"
    )
    want = [
        (a["lv"], b["rv"], t["tv"])
        for a, b in sas_join("inner", ("k1",))
        for t in THIRD
        if t["k1"] == b["k1"]
    ]
    assert rows_of(con, query) == sorted(want, key=repr)


def conditions(tree):
    """The `on` of each join, and the `where`, as SQL text."""
    found = [
        join.args["on"].sql()
        for join in tree.find_all(exp.Join)
        if join.args.get("on")
    ]
    where = tree.args.get("where")
    return found, where.this.sql() if where else None


def test_two_keys_are_two_readable_conditions():
    tree = translated(
        "select l.lv from l inner join r on l.k1 = r.k1 and l.k2 = r.k2"
    )
    assert conditions(tree)[0] == [f"{JOIN_KEY} AND {SECOND_KEY}"]


def test_one_key_needs_no_outer_bracket():
    tree = translated("select l.lv from l left join r on l.k1 = r.k1")
    assert conditions(tree)[0] == [
        "l.k1 = r.k1 OR (l.k1 IS NULL AND r.k1 IS NULL)"
    ]


def test_a_comma_join_where_is_written_the_same_way():
    tree = translated("select l.lv from l, r where l.k1 = r.k1 and l.lv = 'x'")
    assert conditions(tree)[1] == f"{JOIN_KEY} AND l.lv = 'x'"


def test_a_key_in_an_expression_repeats_the_expression():
    tree = translated(
        "select l.lv from l inner join r on upcase(l.k2) = upcase(r.k2)"
    )
    assert conditions(tree)[0] == [
        "UPPER(l.k2) = UPPER(r.k2) OR "
        "(UPPER(l.k2) IS NULL AND UPPER(r.k2) IS NULL)"
    ]


LONG = "substr(upcase(trim({t}.k2)), 1, 3)"


def test_a_long_key_is_repeated_as_a_short_one_is():
    tree = translated(
        f"select l.lv from l full join r on {LONG.format(t='l')} = "
        f"{LONG.format(t='r')}"
    )
    on = conditions(tree)[0][0]
    assert "IS NOT DISTINCT FROM" not in on
    assert " OR " in on


def test_a_full_join_on_a_long_key_matches_missing_keys(con):
    query = (
        f"select l.lv, r.rv from l full join r on {LONG.format(t='l')} = "
        f"{LONG.format(t='r')}"
    )

    def key(row):
        return None if row["k2"] is None else row["k2"][:3].upper()

    want = []
    used = set()
    for a in LEFT:
        found = [i for i, b in enumerate(RIGHT) if key(a) == key(b)]
        used.update(found)
        want += [(a["lv"], RIGHT[i]["rv"]) for i in found] or [(a["lv"], None)]
    want += [(None, b["rv"]) for i, b in enumerate(RIGHT) if i not in used]
    assert rows_of(con, query) == sorted(want, key=repr)


@pytest.mark.parametrize(
    "query",
    [
        "select l.lv from l inner join r on lv = rv",
        "select l.lv from l, r where lv = rv",
        "select l.lv from l inner join r on k1 = rv and lv = rv",
    ],
)
def test_keys_with_no_table_named_are_written_the_same_way(query):
    sql = translated(query).sql()
    assert "IS NOT DISTINCT FROM" not in sql
    assert " OR " in sql


@pytest.mark.parametrize(
    "query",
    [
        "select l.lv from l inner join r on l.k1 = r.k1 where l.k2 = r.k2",
        "select l.lv from l inner join r on not (l.k1 = r.k1)",
        "select l.lv from l inner join r on l.k1 = r.k1 or l.lv = 'x'",
        "select l.lv from l inner join r on l.k1 = r.k1 and l.k2 = l.lv",
        "select l.lv from l, r where l.k1 = r.k1 or l.lv = 'x'",
        "select l.lv from l, r where not l.k1 = r.k1",
        "select l.lv from l, r where case when l.k1 = r.k1 then 1 end = 1",
        "select l.lv, case when l.k1 = r.k1 then 1 else 0 end as f from l, r",
        "select l.lv from l, r group by l.lv having max(l.k1) = max(r.k1)",
        "select l.lv from l where l.k1 = l.k2",
        "select l.lv from l inner join r on l.k1 = r.k1 and l.k1 = l.k2",
    ],
)
def test_where_a_missing_key_gives_unknown_the_old_form_stays(query):
    assert "IS NOT DISTINCT FROM" in translated(query).sql()


@pytest.mark.parametrize(
    "query",
    [
        "select l.lv from l inner join r on l.k1 = r.k1 and l.k2 = 'a'",
        "select l.lv from l, r where l.k1 = r.k1 and l.k2 = 'a'",
    ],
)
def test_nothing_that_can_be_missing_leaves_a_plain_equals(query):
    sql = translated(query).sql()
    assert "l.k2 = 'a'" in sql
    assert "l.k2 IS" not in sql


@pytest.mark.parametrize(
    "query",
    [
        "select l.lv from l inner join r on l.k1 = r.k1 and l.k2 = r.k2",
        "select l.lv from l left join r on l.k1 = r.k1",
        "select l.lv from l right join r on l.k1 = r.k1",
        "select l.lv from l full join r on l.k1 = r.k1 and l.k2 = r.k2",
        "select l.lv from l inner join r on l.k1 = r.k1 "
        "inner join x on r.k1 = x.k1",
    ],
)
def test_no_join_condition_compares_every_pair(query):
    for join in translated(query).find_all(exp.Join):
        assert not list(join.args["on"].find_all(exp.NullSafeEQ))


def test_one_comment_says_why():
    tree = translated(
        "select l.lv from l inner join r on l.k1 = r.k1 and l.k2 = r.k2"
    )
    text = tree.sql(comments=True)
    assert text.count("SAS: a missing key matches a missing key") == 1


def test_the_function_later_tickets_call_picks_the_form():
    a = exp.column("k", table="l")
    b = exp.column("k", table="r")
    joined, why = sas_rows.equal_with_missing(a, b, join_key=True)
    assert joined.sql() == "(l.k = r.k OR (l.k IS NULL AND r.k IS NULL))"
    assert why == "SAS: a missing key matches a missing key"
    elsewhere, _ = sas_rows.equal_with_missing(a, b, join_key=False)
    assert elsewhere.sql() == "l.k IS NOT DISTINCT FROM r.k"
    same, _ = sas_rows.equal_with_missing(
        a, exp.column("j", table="l"), join_key=True
    )
    assert isinstance(same, exp.NullSafeEQ)


@pytest.mark.parametrize(
    "query",
    [
        "select l.lv from l where exists (select 1 from r where r.k1 = l.k1)",
        "select l.lv from l where not exists "
        "(select 1 from r where r.k1 = l.k1)",
        "select l.lv from l where l.lv in "
        "(select r.rv from r where r.k1 = l.k1 and r.k2 = 'a')",
        "select l.lv from l where l.lv in "
        "(select r.rv from r where l.k1 = r.k1)",
    ],
)
def test_a_subquery_matching_the_outer_query_is_written_as_a_join_key(query):
    sql = translated(query).sql()
    assert "IS NOT DISTINCT FROM" not in sql
    assert re.search(
        r"(\w\.k\d) = (\w\.k\d) OR \(\1 IS NULL AND \2 IS NULL\)", sql
    )


def test_a_subquery_that_matches_the_outer_query_gives_sas_rows(con):
    exists = (
        "select l.lv from l where exists (select 1 from r where r.k1 = l.k1)"
    )
    assert rows_of(con, exists) == [("L1",), ("L2",), ("L3",), ("L4",)]
    absent = exists.replace("exists", "not exists")
    assert rows_of(con, absent) == [("L5",)]
    keyed = (
        "select l.lv from l where l.k1 in "
        "(select r.k1 from r where r.k2 = l.k2)"
    )
    want = sorted(
        (a["lv"],)
        for a in LEFT
        if any(a["k2"] == b["k2"] and a["k1"] == b["k1"] for b in RIGHT)
    )
    assert rows_of(con, keyed) == want


@pytest.mark.parametrize(
    "query",
    [
        "select l.lv from l where exists "
        "(select 1 from r where r.k1 = l.k1 or r.k2 = 'z')",
        "select l.lv from l where exists "
        "(select 1 from r where not r.k1 = l.k1)",
        "select l.lv from l where exists (select 1 from r where r.k1 = r.k2)",
        "select l.lv from l where l.k1 = l.k2 and exists (select 1 from r)",
    ],
)
def test_a_subquery_condition_that_can_give_unknown_keeps_the_old_form(query):
    sql = translated(query).sql()
    assert "IS NOT DISTINCT FROM" in sql
    assert "OR (" not in sql.replace("OR r.k2", "")
