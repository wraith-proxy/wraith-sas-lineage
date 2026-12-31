"""`||` keeps the padding of the first value: `s || '-' || u` is `x  -x`
where `s` is longer than its text. A column's length is not in the code, so
the SQL cannot say, and the step is flagged. Text that is trimmed or written
out is certain. No dbt build here."""

import pytest

from sas_lineage.translator.context import Context
from sas_lineage.translator.readers.proc_sql import _create
from sas_lineage.translator.steps import Statement, Step

from .conftest import run_sas_dbt


def flags(query):
    statement = Statement("a.sas", 0, 1, 1, f"create table mi.x as {query}")
    step = _create(statement, Context())
    assert isinstance(step, Step), step
    return [f.code for f in step.flags]


@pytest.mark.parametrize(
    "query",
    [
        "select s || '-' || u as j from ods.t",
        "select upcase(s) || '-' as j from ods.t",
        "select substr(s, 1, 2) || 'x' as j from ods.t",
        "select coalesce(s, 'n') || 'x' as j from ods.t",
        "select id from ods.t where s || u = 'xy'",
    ],
)
def test_text_that_sas_may_pad_is_flagged(query):
    assert flags(query) == ["padded-text"]


@pytest.mark.parametrize(
    "query",
    [
        "select trim(s) || '-' || trim(u) as j from ods.t",
        "select 'a' || 'b' as j from ods.t",
        "select trim(s) || 'x' as j from ods.t",
        "select trim(s) || u as j from ods.t",
        "select 'a' || s as j from ods.t",
        "select s from ods.t",
        "select id || 'x' as j from ods.t where id > 1",
    ],
)
def test_text_that_is_trimmed_or_written_out_is_not(query):
    assert "padded-text" not in flags(query)


def test_only_text_with_something_after_it_matters():
    """Padding on the last value is trailing, and trailing blanks do not
    count."""
    assert flags("select 'n=' || s as j from ods.t") == []
    assert flags("select s || 'n=' as j from ods.t") == ["padded-text"]
    assert flags("select ('n=' || trim(s)) || u as j from ods.t") == []
    assert flags("select (s || 'n=') || trim(u) as j from ods.t") == [
        "padded-text"
    ]


def test_the_report_names_the_step(tmp_path):
    result, project = run_sas_dbt(
        {
            "main.sas": (
                "libname ods '/d';\nlibname mi '/m';\nproc sql;\n"
                "create table mi.padded as select s || '-' || u as j "
                "from ods.t;\n"
                "create table mi.certain as select trim(s) || '-' || "
                "trim(u) as j from ods.t;\nquit;\n"
            )
        },
        tmp_path,
    )
    assert result.exit_code == 0, result.output
    lines = (project / "report.md").read_text().splitlines()
    said = [line for line in lines if "padded-text" in line]
    assert len(said) == 1
    assert "mi.padded" in said[0]
