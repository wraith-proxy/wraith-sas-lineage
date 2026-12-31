"""Data set options, read once for every reader (`dataset_options`): what
rows and columns a read gives, run on DuckDB with rows worked out by hand."""

import duckdb
import pytest
from sqlglot import exp

from sas_lineage.translator import dataset_options
from sas_lineage.translator.refused import Refused


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect()
    c.execute("create table trip (id int, route text, delay int, pax int)")
    c.execute(
        "insert into trip values (1,'R1',5,10),(2,'R2',null,7),(3,'R1',9,4)"
    )
    yield c
    c.close()


def rows(con, ds, columns=None, where_statement=None):
    relation = ds.relation(columns, where_statement)
    names = columns or ["*"]
    items = [
        exp.Star() if n == "*" else exp.column(n, table="src") for n in names
    ]
    sql = exp.select(*items).from_(relation).sql(dialect="duckdb")
    return sorted(con.execute(sql).fetchall(), key=str)


def test_where_keep_and_rename_apply_with_the_names_the_step_sees(con):
    ds = dataset_options.parse(
        "trip(keep=id delay rename=(delay=late) where=(late > 6))"
    )
    assert rows(con, ds) == [(3, 9)]
    assert rows(con, ds, ["late"]) == [(9,)]


def test_drop_leaves_the_other_columns(con):
    ds = dataset_options.parse("trip(drop=route pax)")
    assert rows(con, ds) == [(1, 5), (2, None), (3, 9)]


def test_where_option_beats_the_where_statement_in_a_data_step_only(con):
    cond = dataset_options.condition("pax > 5")
    assert rows(con, dataset_options.parse("trip"), ["id"], cond) == [
        (1,),
        (2,),
    ]
    own = dataset_options.parse("trip(where=(id = 3))")
    with pytest.raises(Refused, match="not for a PROC"):
        own.relation(["id"], cond)
    relation = own.relation(["id"], cond, data_step=True)
    sql = exp.select(exp.column("id", table="src")).from_(relation)
    assert con.execute(sql.sql(dialect="duckdb")).fetchall() == [(3,)]


def test_a_missing_number_is_lower_than_any_in_a_where(con):
    ds = dataset_options.parse("trip(where=(delay < 6))")
    assert rows(con, ds, ["id"]) == [(1,), (2,)]


def test_a_column_the_options_leave_out_is_refused():
    ds = dataset_options.parse("trip(keep=id)")
    with pytest.raises(Refused, match="pax"):
        ds.relation(["pax"])


@pytest.mark.parametrize(
    "text, word",
    [
        ("trip(obs=3)", "obs="),
        ("trip(firstobs=2)", "firstobs="),
        ("trip(pw=secret)", "pw="),
        ("trip(keep=a drop=b)", "keep= and drop="),
        ("trip(rename=(a b))", "rename="),
        ("trip(where=(a contains))", "contains"),
        ("trip(keep=a-c)", "plain list"),
    ],
)
def test_an_option_with_no_certain_form_is_refused_by_name(text, word):
    with pytest.raises(Refused, match=word):
        dataset_options.parse(text)


def test_options_that_change_nothing_and_obs_max_are_read():
    ds = dataset_options.parse("work.trip(label='x' obs=max index=(id))")
    assert (ds.library, ds.name) == ("work", "trip")
    assert ds.where is None and ds.keep is None


def test_a_rename_that_only_changes_case_gives_the_new_spelling(con):
    ds = dataset_options.parse("trip(rename=(delay=Delay))")
    relation = ds.relation(["id", "Delay"])
    sql = exp.select(exp.Star()).from_(relation).sql(dialect="duckdb")
    assert [d[0] for d in con.execute(sql).description] == ["id", "Delay"]
    shaped = dataset_options.parse("x(rename=(delay=Delay))").shape(
        exp.select("id", "delay").from_("trip")
    )
    cursor = con.execute(shaped.sql(dialect="duckdb"))
    assert [d[0] for d in cursor.description] == ["id", "Delay"]


def test_a_rename_onto_a_kept_name_is_refused_when_names_are_known():
    ds = dataset_options.parse("x(rename=(delay=id))")
    with pytest.raises(Refused, match="another column has"):
        ds.shape(exp.select("id", "delay").from_("trip"))
    swap = dataset_options.parse("x(rename=(id=delay delay=id))")
    swap.shape(exp.select("id", "delay").from_("trip"))
