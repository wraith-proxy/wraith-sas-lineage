"""SAS's words for an operator are also names a column may have: `ne` is an
operator between two values and a column anywhere else. No dbt build here."""

import pytest

from sas_lineage.translator import sas_sql_text
from sas_lineage.translator.context import Context
from sas_lineage.translator.readers.proc_sql import _create
from sas_lineage.translator.steps import Statement, Step


@pytest.mark.parametrize(
    "query, sql",
    [
        (
            "select ne, eq, contains, date from ods.w where ne > 0",
            "select ne, eq, contains, date from ods.w where ne > 0",
        ),
        (
            "select w.ne, w.eq, w.lt from ods.w as w where w.ne > 0",
            "select w.ne, w.eq, w.lt from ods.w as w where w.ne > 0",
        ),
        (
            "select ne from ods.w where ne ne eq",
            "select ne from ods.w where ne <> eq",
        ),
        (
            "select lt from ods.w where lt lt le and gt ge 2",
            "select lt from ods.w where lt < le and gt >= 2",
        ),
        (
            "select ne from ods.w where w.ne eq w.eq",
            "select ne from ods.w where w.ne = w.eq",
        ),
        (
            "select contains from ods.w where contains contains 'x'",
            "select contains from ods.w where contains like '%x%' escape '!'",
        ),
        (
            "select a from t where (a) ne 1 and count(*) gt 1 and 'x' ne b",
            "select a from t where (a) <> 1 and count(*) > 1 and 'x' <> b",
        ),
        (
            "select a from t where not ne > 0 and a not contains 'x'",
            "select a from t where not ne > 0 and a not like '%x%' escape '!'",
        ),
        (
            "select a from t where a ne . and ne = 1",
            "select a from t where a <> cast(null as double) and ne = 1",
        ),
    ],
)
def test_an_operator_word_is_a_column_unless_it_sits_between_two_values(
    query, sql
):
    assert sas_sql_text.to_sql(query) == sql


@pytest.mark.parametrize(
    "written, sql",
    [
        ("a=1 ! b=2", "a=1  or  b=2"),
        ("a=1!b=2", "a=1 or b=2"),
        ("a=1 \u00a6 b=2", "a=1  or  b=2"),
        ("c !! d = 'x'", "c || d = 'x'"),
        ("c \u00a6\u00a6 d = 'x'", "c || d = 'x'"),
        ("a != 1", "a != 1"),
        ("c = 'a!b\u00a6\u00a6'", "c = 'a!b\u00a6\u00a6'"),
    ],
)
def test_the_other_signs_for_or_and_for_joining_text(written, sql):
    query = f"select a from t where {written}"
    assert sas_sql_text.to_sql(query) == f"select a from t where {sql}"


def _reason(query):
    statement = Statement("a.sas", 0, 1, 1, f"create table mi.x as {query}")
    return _create(statement, Context())


def test_a_column_named_like_an_operator_does_not_stop_the_query():
    for query in (
        "select w.ne, w.date from ods.w as w where w.eq = 2",
        "select ne, contains from ods.w where ne ne eq",
    ):
        assert isinstance(_reason(query), Step), query


def test_a_reason_names_what_is_really_wrong():
    reason = _reason("select ne from ods.w where ne contains eq")
    assert reason == "`contains` with something other than a text"
