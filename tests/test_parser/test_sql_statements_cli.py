"""PROC SQL hops carry their own Statement and Query aliases."""

import pytest

from .conftest import table_id as _table_id

_TWO = (
    "%let a = 1;\n"
    "proc sql;\n"
    "   create table MART.FIRST as\n"
    "   select j.ARR as ARRIVAL\n"
    "   from SRC.JOURNEY as j;\n"
    "   /* the second */\n"
    "   create table MART.SECOND as\n"
    "   select s.NAME as STOP_NAME\n"
    "   from SRC.STOP s;\n"
    "quit;\n"
)


def _sql_hops(parsed: dict) -> list[dict]:
    return [r for r in parsed["lineage_chain"] if r["step_type"] == "PROC_SQL"]


def test_each_sql_statement_is_its_own_statement(parse_jobs):
    parsed = parse_jobs({"JOB_A": _TWO})
    statements = {s["id"]: s for s in parsed["statements"]}
    assert len(statements) == 2
    by_start = sorted(
        statements.values(), key=lambda s: s["location"]["start_line"]
    )
    first, second = by_start
    assert first["text"] == (
        "create table MART.FIRST as\n"
        "   select j.ARR as ARRIVAL\n"
        "   from SRC.JOURNEY as j;"
    )
    assert first["location"]["start_line"] == 3
    assert first["location"]["end_line"] == 5
    assert second["text"].startswith("create table MART.SECOND as")
    assert second["location"]["start_line"] == 7
    assert second["location"]["end_line"] == 9
    table_of = {c["id"]: c["table_id"] for c in parsed["columns"]}
    by_target = {
        table_of[r["mart_column_id"]]: r["statement_id"]
        for r in _sql_hops(parsed)
    }
    assert by_target == {
        _table_id(parsed, "MART", "FIRST"): first["id"],
        _table_id(parsed, "MART", "SECOND"): second["id"],
    }


def test_query_aliases_resolve_to_their_tables(parse_jobs):
    parsed = parse_jobs({"JOB_A": _TWO})
    by_start = sorted(
        parsed["statements"],
        key=lambda s: s["location"]["start_line"],
    )
    assert by_start[0]["query_aliases"] == [
        {
            "alias": "j",
            "table_id": _table_id(parsed, "SRC", "JOURNEY"),
            "resolves_to": [],
        }
    ]
    assert by_start[1]["query_aliases"] == [
        {
            "alias": "s",
            "table_id": _table_id(parsed, "SRC", "STOP"),
            "resolves_to": [],
        }
    ]


def test_rsubmit_sql_statement_is_located_by_absolute_lines(parse_jobs):
    code = (
        "%let a = 1;\n"
        "\n"
        "rsubmit PROD;\n"
        "   proc sql;\n"
        "      create table MART.OUT as\n"
        "      select j.ARR as ARRIVAL\n"
        "      from SRC.JOURNEY as j;\n"
        "   quit;\n"
        "endrsubmit;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    (statement,) = parsed["statements"]
    assert statement["location"]["start_line"] == 5
    assert statement["location"]["end_line"] == 7
    assert statement["text"].startswith("create table MART.OUT as")
    assert statement["text"].endswith("j;")


def test_alias_rebound_in_a_nested_block_is_flagged(parse_jobs):
    code = (
        "proc sql;\n"
        "   create table MART.OUT as\n"
        "   select t.ARR as ARRIVAL\n"
        "   from (select x.ARR from SRC.JOURNEY as x) as t\n"
        "   join SRC.STOP as x on t.ARR = x.ARR;\n"
        "quit;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    reasons = [f["reason"] for f in parsed["flags"]]
    assert "query_alias_rebound" in reasons


def test_the_same_alias_for_the_same_table_is_not_flagged(parse_jobs):
    code = (
        "proc sql;\n"
        "   create table MART.OUT as\n"
        "   select t.ARR as ARRIVAL\n"
        "   from (select x.ARR from SRC.JOURNEY as x) as t\n"
        "   join SRC.JOURNEY as x on t.ARR = x.ARR;\n"
        "quit;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert "query_alias_rebound" not in [f["reason"] for f in parsed["flags"]]


def test_rebound_alias_keeps_the_outermost_table(parse_jobs):
    code = (
        "proc sql;\n"
        "   create table MART.T as select j.x from SRC.A as j\n"
        "   where j.x in (select j.x from SRC.B as j);\n"
        "quit;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    (statement,) = parsed["statements"]
    assert [
        (a["alias"], a["table_id"]) for a in statement["query_aliases"]
    ] == [("j", _table_id(parsed, "SRC", "A"))]
    assert "query_alias_rebound" in [f["reason"] for f in parsed["flags"]]


def test_a_format_with_no_equals_changes_no_hop(parse_jobs):
    code = (
        "proc sql;\n"
        "   create table MART.LATEST as\n"
        "   select j.ID, max(j.DAY) as LAST_DAY format date9.,\n"
        "          j.CODE format $8.\n"
        "   from SRC.JOURNEY as j group by j.ID;\n"
        "quit;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    name = {c["id"]: c["name"] for c in parsed["columns"]}
    assert {
        (name[r["source_column_id"]], name[r["mart_column_id"]])
        for r in _sql_hops(parsed)
    } >= {("ID", "ID"), ("DAY", "LAST_DAY"), ("CODE", "CODE")}
    assert not parsed["gaps"]


@pytest.mark.parametrize("sign", ["|", "!", "\u00a6"])
def test_each_sign_for_or_is_read(parse_jobs, sign):
    parsed = parse_jobs(
        {
            "JOB_A": "proc sql; create table work.o as select x, y "
            f"from r.a where x=1 {sign} y=2; quit;\n"
        }
    )
    assert len(_sql_hops(parsed)) == 2
    assert parsed["gaps"] == []
