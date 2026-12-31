"""One comment rule across the SQL scanner and the builder (#121)."""

from pathlib import Path

import pytest

from sas_lineage.parser.blocks import _strip_comments
from sas_lineage.parser.builder import ProvenanceBuilder
from sas_lineage.parser.sql_tokeniser import (
    blank_comments,
    extract_sql_tables,
    scan_tokens,
)

_DI = Path(__file__).parent / "fixtures" / "di"


def _build(tmp_path: Path, code: str):
    code_dir = tmp_path / "code"
    log_dir = tmp_path / "logs"
    code_dir.mkdir()
    log_dir.mkdir()
    (code_dir / "JOB.sas").write_text(code)
    builder = ProvenanceBuilder.with_default_extractors(
        code_dir, log_dir, estate="t"
    )
    prov = builder.build()
    return prov, _column_edges(prov, builder.step_edges)


def _column_edges(prov, hops) -> set[tuple[str, str]]:
    table = {t.id: f"{t.libref}.{t.name}".upper() for t in prov.tables}
    column = {
        c.id: f"{table[c.table_id]}.{c.name}".upper() for c in prov.columns
    }
    return {
        (column[h.source_column_id], column[h.mart_column_id]) for h in hops
    }


# --- scanner ---------------------------------------------------------------


def test_comment_in_a_table_slice_is_not_the_alias():
    assert extract_sql_tables("select 1 from SRC.A /* main */ a") == [
        ("SRC", "A", "a")
    ]


def test_comment_between_table_and_as_keeps_the_alias():
    assert extract_sql_tables("select 1 from SRC.A /* x */ as a;") == [
        ("SRC", "A", "a")
    ]


def test_statement_comment_hides_its_from_clause():
    sql = "proc sql;\n* from SRC.OLD o;\nselect 1 from SRC.NEW n;\nquit;"
    assert extract_sql_tables(sql) == [("SRC", "NEW", "n")]


def test_macro_comment_hides_its_from_clause():
    sql = "%* from SRC.OLD o;\nselect 1 from SRC.NEW n;"
    assert extract_sql_tables(sql) == [("SRC", "NEW", "n")]


def test_star_in_a_select_list_is_not_a_comment():
    sql = "select * from SRC.A a;"
    assert extract_sql_tables(sql) == [("SRC", "A", "a")]


def test_multiplication_after_a_line_break_is_not_a_comment():
    sql = "select a\n * b as c from SRC.A a;"
    assert extract_sql_tables(sql) == [("SRC", "A", "a")]


def test_comment_opener_in_a_literal_is_not_a_comment():
    sql = "select 1 from SRC.A a where a.x like '/*%' and a.y = 1"
    assert extract_sql_tables(sql) == [("SRC", "A", "a")]
    assert blank_comments("x = '/* not */';") == "x = '/* not */';"


def test_comment_inside_a_join_group_is_ignored():
    sql = "select 1 from (SRC.A /* c */ a inner join SRC.B b on 1=1)"
    assert extract_sql_tables(sql) == [("SRC", "A", "a"), ("SRC", "B", "b")]


def test_blanking_keeps_offsets_and_newlines():
    code = "* c;\n/* a\nb */ x;\n%* m;\n"
    out = blank_comments(code, statement_start=True)
    assert len(out) == len(code)
    assert out.strip() == "x;"
    assert [i for i, c in enumerate(out) if c == "\n"] == [
        i for i, c in enumerate(code) if c == "\n"
    ]


def test_scanner_emits_no_token_from_a_comment():
    assert [t.value for t in scan_tokens("; * from a;\nx /* y */ z;")] == [
        ";",
        "x",
        "z",
        ";",
    ]


# --- end to end through ProvenanceBuilder ---------------------------------


def test_comment_in_table_slice_end_to_end(tmp_path: Path):
    _, edges = _build(
        tmp_path,
        "proc sql;\n"
        "  create table MART.OUT as\n"
        "  select a.x from SRC.A /* main */ a;\n"
        "quit;\n",
    )
    assert edges == {("SRC.A.X", "MART.OUT.X")}


def test_di_alias_survives_comments_in_the_step_span(tmp_path: Path):
    code = (_DI / "di_multi_input_ambiguity.sas").read_text()
    code = code.replace(
        "proc sql;\n",
        "proc sql;\n    * from ODSLIB.CUSTOMERS o;\n",
    ).replace("from ODSLIB.ORDERS as o", "from ODSLIB.ORDERS /* main */ as o")
    prov, edges = _build(tmp_path, code)
    assert not [f for f in prov.flags if f.reason.value == "multi_source"]
    assert {src for src, _ in edges} == {
        "ODSLIB.ORDERS.ORDER_ID",
        "ODSLIB.ORDERS.STATUS",
    }


@pytest.mark.parametrize(
    "literal",
    ["a.x like '/*%'", "a.x = 'no */ here /*'"],
)
def test_comment_opener_in_a_literal_loses_no_step(
    tmp_path: Path, literal: str
):
    _, edges = _build(
        tmp_path,
        "proc sql;\n"
        "  create table MART.ONE as select a.x from SRC.A a\n"
        f"  where {literal};\n"
        "quit;\n"
        "proc sql;\n"
        "  create table MART.TWO as select b.y from SRC.B b;\n"
        "quit;\n",
    )
    assert edges == {
        ("SRC.A.X", "MART.ONE.X"),
        ("SRC.B.Y", "MART.TWO.Y"),
    }


def test_filename_glob_does_not_swallow_the_file(tmp_path: Path):
    _, edges = _build(
        tmp_path,
        "filename f '/data/*.csv';\n"
        "proc sql;\n"
        "  create table MART.TWO as select b.y from SRC.B b;\n"
        "quit;\n",
    )
    assert edges == {("SRC.B.Y", "MART.TWO.Y")}


def test_select_star_in_proc_sql_is_not_a_comment(tmp_path: Path):
    _, edges = _build(
        tmp_path,
        "proc sql;\n"
        "  create table MART.T as select *, a.x as z from SRC.A a;\n"
        "quit;\n",
    )
    assert edges == {("SRC.A.X", "MART.T.Z"), ("SRC.A.X", "MART.T.X")}


def test_star_after_a_macro_call_line_in_a_select_is_code():
    sql = "select a %upcase(b)\n * 2 as c from SRC.A a;"
    assert extract_sql_tables(sql) == [("SRC", "A", "a")]


_SELECT_WITH_MACRO_CALL = (
    "proc sql;\ncreate table MART.T as select a %upcase(b)\n"
    " * 2 as c from SRC.A a;\nquit;\n"
)


def test_builder_pass_keeps_a_select_line_after_an_inner_macro_call():
    assert "from SRC.A a" in _strip_comments(_SELECT_WITH_MACRO_CALL)


def test_builder_pass_still_blanks_a_star_line_after_a_lone_macro_call():
    assert "stg.old" not in _strip_comments("%init_vars\n* data stg.old;\n")


def test_select_after_an_inner_macro_call_reads_its_table(tmp_path: Path):
    prov, _ = _build(tmp_path, _SELECT_WITH_MACRO_CALL)
    assert "SRC.A" in {f"{t.libref}.{t.name}" for t in prov.tables}


def test_builder_pass_blanks_a_star_line_after_consecutive_macro_calls():
    assert "stg.old" not in _strip_comments("%a\n%b\n* data stg.old;\n")
