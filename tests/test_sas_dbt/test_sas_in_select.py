"""`x in (select ...)` and `x not in (select ...)` give SAS's rows: a missing
value in the list matches a missing `x`. The SQL has no subquery that refers
to the outer query unless the SAS did, since BigQuery refuses some of those,
and the query in the list is written once where that is certain.
"""

from collections import Counter

import duckdb
import pytest
import sqlglot
from sqlglot import exp

from sas_lineage.translator import proc_sql_query, sas_rows, sas_sql_text

from .conftest import translated

LEFT = [
    {"k1": 1, "k2": "a", "lv": "L1"},
    {"k1": None, "k2": "a", "lv": "L2"},
    {"k1": 5, "k2": None, "lv": "L3"},
    {"k1": 2, "k2": "b", "lv": "L4"},
]
RIGHT = [
    {"k1": 1, "k2": "a", "rv": "R1"},
    {"k1": None, "k2": "c", "rv": "R2"},
    {"k1": 3, "k2": "b", "rv": "R3"},
]

# The list each query gives, written the way SAS reads it, and which rows of
# RIGHT it holds.
LISTS = {
    "all": ("select r.k1 from r", lambda r: True),
    "no_missing": (
        "select r.k1 from r where r.k1 is not missing",
        lambda r: r["k1"] is not None,
    ),
    "empty": ("select r.k1 from r where r.rv = 'zzz'", lambda r: False),
    "only_missing": (
        "select r.k1 from r where r.k1 is missing",
        lambda r: r["k1"] is None,
    ),
    "unqualified": (
        "select k1 from r where k2 = 'b'",
        lambda r: r["k2"] == "b",
    ),
}


@pytest.fixture(scope="module")
def con():
    connection = duckdb.connect()
    connection.execute("create table l (k1 int, k2 text, lv text)")
    connection.execute("create table r (k1 int, k2 text, rv text)")
    for name, rows in (("l", LEFT), ("r", RIGHT)):
        for row in rows:
            marks = ", ".join("?" for _ in row)
            connection.execute(
                f"insert into {name} values ({marks})", list(row.values())
            )
    yield connection
    connection.close()


def run(con, query):
    tree = translated(query)
    sql = tree.sql(dialect="duckdb")
    return sorted(r[0] for r in con.execute(sql).fetchall()), tree


def members(name):
    keep = LISTS[name][1]
    return [r["k1"] for r in RIGHT if keep(r)]


@pytest.mark.parametrize("name", list(LISTS))
@pytest.mark.parametrize("negated", [False, True])
def test_a_where_keeps_the_rows_sas_keeps(con, name, negated):
    word = "not in" if negated else "in"
    query = f"select l.lv from l where l.k1 {word} ({LISTS[name][0]})"
    want = sorted(
        r["lv"] for r in LEFT if (r["k1"] in members(name)) != negated
    )
    got, _ = run(con, query)
    assert got == want


@pytest.mark.parametrize("name", list(LISTS))
def test_a_turned_round_answer_is_true_or_false(con, name):
    text = LISTS[name][0]
    query = f"select l.lv from l where not (l.k1 in ({text}))"
    want = sorted(r["lv"] for r in LEFT if r["k1"] not in members(name))
    got, _ = run(con, query)
    assert got == want
    query = f"select l.lv from l where not (l.k1 not in ({text}))"
    want = sorted(r["lv"] for r in LEFT if r["k1"] in members(name))
    got, _ = run(con, query)
    assert got == want


def test_a_value_that_is_never_missing_needs_no_second_look(con):
    got, tree = run(con, "select l.lv from l where 1 in (select r.k1 from r)")
    assert got == sorted(r["lv"] for r in LEFT)
    assert "WITH" not in tree.sql()


def outer_columns(tree):
    """The columns of each subquery that name a table it does not read."""
    found = []
    for sub in tree.find_all(exp.Exists, exp.In):
        query = sub.args.get("query") or sub.this
        inner = query.this if isinstance(query, exp.Subquery) else query
        if not isinstance(inner, exp.Select):
            continue
        own = {
            t.alias_or_name.lower()
            for t in inner.find_all(exp.Table, exp.Subquery)
        }
        found += [
            c.sql()
            for c in inner.find_all(exp.Column)
            if c.table and c.table.lower() not in own
        ]
    return found


@pytest.mark.parametrize("name", list(LISTS))
@pytest.mark.parametrize("word", ["in", "not in"])
def test_no_subquery_refers_to_the_outer_query_unless_the_sas_did(name, word):
    query = f"select l.lv from l where l.k1 {word} ({LISTS[name][0]})"
    assert outer_columns(translated(query)) == []


def test_the_users_own_reference_is_kept_and_none_is_added():
    tree = translated(
        "select l.lv from l where l.k1 not in "
        "(select r.k1 from r where r.k2 = l.k2)"
    )
    assert set(outer_columns(tree)) == {"l.k2"}


def test_a_correlated_list_gives_the_rows_sas_gives(con):
    got, _ = run(
        con,
        "select l.lv from l where l.k1 not in "
        "(select r.k1 from r where r.k2 = l.k2)",
    )
    want = sorted(
        r["lv"]
        for r in LEFT
        if r["k1"] not in [b["k1"] for b in RIGHT if b["k2"] == r["k2"]]
    )
    assert got == want


@pytest.mark.parametrize("name", ["all", "no_missing", "empty"])
def test_the_list_is_written_once(name):
    sql = translated(
        f"select l.lv from l where l.k1 not in ({LISTS[name][0]})"
    ).sql()
    assert sql.count("FROM r") == 1


def test_a_comment_says_why():
    tree = translated("select l.lv from l where l.k1 in (select r.k1 from r)")
    said = "SAS: a missing value in the list matches a missing value"
    assert tree.sql(comments=True).count(said) == 1


def test_the_list_is_a_cte_of_the_query():
    tree = translated("select l.lv from l where l.k1 in (select r.k1 from r)")
    assert [c.alias for c in tree.args["with_"].expressions] == ["sas_in_1"]


def test_a_list_from_the_same_table_stays_where_it_is(con):
    query = (
        "select l.lv from l where l.k1 not in "
        "(select l.k1 from l where l.k2 = 'b')"
    )
    got, tree = run(con, query)
    assert got == ["L1", "L2", "L3"]
    assert tree.args.get("with_") is None
    assert outer_columns(tree) == []


def _defined(tree):
    """Each name the tree gives to a table, a subquery, a CTE or a column."""
    found = Counter()
    for node in tree.find_all(exp.TableAlias, exp.CTE, exp.Alias):
        name = node.name if isinstance(node, exp.TableAlias) else node.alias
        if name:
            found[name.lower()] += 1
    return found


def _written(tree):
    return {i.name.lower() for i in tree.find_all(exp.Identifier)}


@pytest.mark.parametrize(
    "query",
    [
        "select id from sas_in_1 where id in (select id from m)",
        "select id from sas_in where id in (select id from m)",
        "select id from sas_in_value where id in (select id from m)",
        "select sas_in_value from m "
        "where sas_in_value in (select sas_in_value from m)",
        "select id from m as sas_in where n in "
        "(select n from m as y where y.id <> sas_in.id)",
        "select id from m as sas_in_1 where n in "
        "(select n from m as y where y.id <> sas_in_1.id)",
        "select id as sas_in_1 from m where id in (select id from m)",
        "select id from m where id in (select id from m) "
        "and id in (select id from sas_in_1) "
        "and id in (select id from sas_in_2)",
        "select a.id from sas.in_1 as a, other.in_1 as b "
        "where a.id = b.id and a.id in (select id from m)",
        "select id from m where id in (select id as sas_in_value from sas_in)",
    ],
)
def test_a_name_made_here_is_never_one_the_query_uses(query):
    """A generated name that is also a table, alias, CTE or column of the
    query hides it; so would the CTE a source table gets, which is named
    for the table, with its library in front where two tables share a
    name."""
    before = sqlglot.parse_one(sas_sql_text.to_sql(query))
    after = sas_rows.apply(proc_sql_query.settle(before.copy()))
    # The user's own subquery is read twice, so its aliases are too.
    made = {
        name
        for name in _defined(after) - _defined(before)
        if name.startswith("sas_in")
    }
    used = _written(before) | {
        f"{t.db}_{t.name}".lower() for t in before.find_all(exp.Table) if t.db
    }
    assert not made & used, made & used
