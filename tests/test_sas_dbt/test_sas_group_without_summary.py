"""A `group by` with no summary function in the `select` or the `having`
does not group in PROC SQL: SAS turns it into an `order by`, keeps every row
and keeps the `having` as a filter. Rows are worked out by hand from that
rule, never from our output; DuckDB runs the SQL, no dbt build here."""

import duckdb
import pytest
from sqlglot import exp

from sas_lineage.translator.refused import Refused

from .conftest import translated

# trip_id, route_id, delay_mins: one route is missing, one delay is missing.
TRIP = [
    (10, 1, 5.0),
    (11, 1, None),
    (12, 2, 3.0),
    (13, 2, 3.0),
    (14, None, 7.0),
]


@pytest.fixture(scope="module")
def con():
    connection = duckdb.connect()
    connection.execute(
        "create table trip (trip_id int, route_id int, delay_mins double)"
    )
    for row in TRIP:
        connection.execute("insert into trip values (?, ?, ?)", row)
    yield connection
    connection.close()


def rows(con, query):
    sql = translated(query).sql(dialect="duckdb")
    return con.execute(sql).fetchall()


def test_a_group_by_with_no_summary_keeps_every_row_in_order(con):
    got = rows(con, "select route_id from trip group by route_id")
    assert [r[0] for r in got] == [None, 1, 1, 2, 2]


def test_no_group_by_is_written_and_the_rows_are_ordered():
    tree = translated("select route_id from trip group by route_id")
    sql = tree.sql(dialect="duckdb")
    assert "GROUP BY" not in sql
    assert "ORDER BY route_id NULLS FIRST" in sql


def test_a_comment_says_what_sas_does():
    tree = translated("select route_id from trip group by route_id")
    said = "SAS: a group by with no summary only sorts the rows"
    assert tree.sql(comments=True).count(said) == 1


def test_a_having_with_no_summary_filters_after_the_where(con):
    got = rows(
        con,
        "select trip_id from trip where delay_mins is not missing "
        "group by trip_id having delay_mins > 3",
    )
    assert [r[0] for r in got] == [10, 14]


def test_the_having_follows_an_or_in_the_where_in_brackets(con):
    got = rows(
        con,
        "select trip_id from trip where trip_id = 10 or trip_id = 14 "
        "group by trip_id having delay_mins = 5 or route_id = 2",
    )
    assert [r[0] for r in got] == [10]


def test_a_having_with_no_group_by_and_no_summary_is_a_where(con):
    got = rows(con, "select trip_id from trip having delay_mins > 4")
    assert sorted(r[0] for r in got) == [10, 14]
    sql = translated("select trip_id from trip having delay_mins > 4").sql()
    assert "HAVING" not in sql
    assert "ORDER BY" not in sql


def test_distinct_is_kept(con):
    got = rows(con, "select distinct route_id from trip group by route_id")
    assert [r[0] for r in got] == [None, 1, 2]


def test_a_subquery_keeps_every_row_and_is_not_sorted(con):
    query = (
        "select count(*) as n from "
        "(select route_id from trip group by route_id)"
    )
    assert rows(con, query) == [(5,)]
    tree = translated(query)
    assert not list(tree.find_all(exp.Group))
    assert not list(tree.find_all(exp.Order))


def test_a_subquery_in_a_condition_keeps_every_row(con):
    got = rows(
        con,
        "select trip_id from trip where trip_id in "
        "(select trip_id from trip group by route_id having delay_mins > 4)",
    )
    assert sorted(r[0] for r in got) == [10, 14]


def test_calculated_in_the_group_by_orders_by_what_it_names(con):
    got = rows(
        con,
        "select delay_mins * 2 as dbl, trip_id from trip "
        "group by calculated dbl",
    )
    assert [r[0] for r in got] == [None, 6.0, 6.0, 10.0, 14.0]


def test_a_position_in_the_group_by_orders_by_that_column(con):
    got = rows(con, "select route_id, trip_id from trip group by 1")
    assert [r[0] for r in got] == [None, 1, 1, 2, 2]


def test_a_having_that_names_a_calculated_column_is_a_where(con):
    got = rows(
        con,
        "select delay_mins * 2 as dbl, trip_id from trip "
        "group by trip_id having calculated dbl > 6",
    )
    assert [(r[0], r[1]) for r in got] == [(10.0, 10), (14.0, 14)]


def test_a_sum_of_several_columns_is_no_summary(con):
    got = rows(
        con,
        "select route_id, sum(delay_mins, trip_id) as s from trip "
        "group by route_id",
    )
    assert [r[0] for r in got] == [None, 1, 1, 2, 2]
    assert sorted(r[1] for r in got) == [11.0, 15.0, 15.0, 16.0, 21.0]


def test_a_max_of_several_columns_is_no_summary(con):
    got = rows(
        con,
        "select trip_id, max(delay_mins, trip_id) as m from trip "
        "group by trip_id having max(delay_mins, trip_id) > 11",
    )
    assert [(r[0], r[1]) for r in got] == [(12, 12.0), (13, 13.0), (14, 14.0)]


@pytest.mark.parametrize(
    "query",
    [
        "select route_id, count(*) as n from trip group by route_id",
        "select route_id from trip group by route_id having count(*) > 1",
        "select route_id from trip group by route_id "
        "having max(delay_mins) > 4",
        "select route_id, max(delay_mins) as m from trip group by route_id",
    ],
)
def test_a_summary_in_the_select_or_the_having_still_groups(con, query):
    assert "GROUP BY" in translated(query).sql()


def test_a_summary_of_a_subquery_in_the_having_is_not_this_ones(con):
    got = rows(
        con,
        "select route_id from trip group by route_id "
        "having route_id > (select count(*) from trip where trip_id < 11)",
    )
    assert [r[0] for r in got] == [2, 2]


# A summary in the select or the having, and a column that is neither
# grouped nor in a summary: SAS merges the summary back on, which the SQL
# cannot say with a `having`. It is a Stub, never SQL that fails in dbt.
@pytest.mark.parametrize(
    "query",
    [
        "select route_id from trip group by route_id "
        "having delay_mins > avg(delay_mins)",
        "select route_id, sum(delay_mins) as t from trip "
        "group by route_id having trip_id > 11",
        "select route_id, count(*) as c from trip group by route_id "
        "having trip_id > 11 and count(*) > 1",
        "select route_id, trip_id from trip group by route_id "
        "having count(*) > 1",
        "select count(*) as c from trip having trip_id > 11",
    ],
)
def test_a_having_with_a_summary_and_a_loose_column_is_refused(query):
    with pytest.raises(Refused, match="remerged"):
        translated(query)


def where_of(query):
    return translated(query).args["where"].sql()


@pytest.mark.parametrize(
    "query",
    [
        "select delay_mins * 2 as dbl, trip_id from trip "
        "group by trip_id having dbl > 6",
        "select delay_mins * 2 as dbl, trip_id from trip having dbl > 6",
    ],
)
def test_a_select_alias_in_a_having_is_its_expression_in_the_where(con, query):
    """BigQuery refuses an alias in a `where`; DuckDB does not, so the
    generated SQL is read, not only the rows."""
    where = where_of(query)
    assert "dbl" not in where
    assert "delay_mins * 2" in where
    got = rows(con, query)
    assert sorted((r[0], r[1]) for r in got) == [(10.0, 10), (14.0, 14)]


def test_an_alias_that_is_its_own_column_with_the_same_value_is_kept(con):
    query = (
        "select delay_mins as delay_mins, trip_id from trip "
        "group by trip_id having delay_mins > 4"
    )
    assert [r[1] for r in rows(con, query)] == [10, 14]


def test_an_alias_that_is_a_column_its_expression_reads_is_a_stub():
    with pytest.raises(Refused, match="delay_mins.*alias.*column"):
        translated(
            "select delay_mins * 2 as delay_mins, trip_id from trip "
            "group by trip_id having delay_mins > 6"
        )


def test_an_alias_in_a_where_or_an_on_keeps_its_name():
    where = where_of("select delay_mins * 2 as dbl from trip where dbl > 6")
    assert "dbl" in where
    tree = translated(
        "select a.trip_id, a.delay_mins * 2 as dbl from trip as a "
        "inner join trip as b on a.trip_id = b.trip_id and dbl > 6"
    )
    assert "dbl" in tree.args["joins"][0].args["on"].sql()


def test_a_having_that_is_only_an_alias_is_its_expression_in_the_where():
    where = where_of(
        "select delay_mins > 4 as late, trip_id from trip "
        "group by trip_id having late"
    )
    assert "late" not in where


@pytest.mark.parametrize(
    "query",
    [
        "select route_id from trip group by route_id order by count(*) desc",
        "select route_id from trip order by max(delay_mins)",
    ],
)
def test_a_summary_only_in_the_order_by_is_a_stub(query):
    with pytest.raises(Refused, match="order by"):
        translated(query)


def test_a_summary_in_the_order_by_and_the_select_stays_as_it_is():
    sql = translated(
        "select route_id, count(*) as n from trip group by route_id "
        "order by count(*) desc"
    ).sql()
    assert "GROUP BY route_id" in sql
