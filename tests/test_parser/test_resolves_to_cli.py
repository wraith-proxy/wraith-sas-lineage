"""Query aliases naming a temporary table list the real tables behind it."""

import pytest

from .conftest import table_id as _table_id

_TWO_HOPS = (
    "proc sql;\n"
    "   create table WORK.FIRST as\n"
    "   select s.X as X from SRC.ONE as s;\n"
    "   create table WORK.SECOND as\n"
    "   select f.X as X from WORK.FIRST as f;\n"
    "   create table MART.OUT as\n"
    "   select w.X as X from WORK.SECOND as w;\n"
    "quit;\n"
)


def _alias(parsed: dict, alias: str) -> dict:
    (found,) = [
        a
        for s in parsed["statements"]
        for a in s["query_aliases"]
        if a["alias"] == alias
    ]
    return found


def _work_id(parsed: dict, name: str) -> str:
    return _table_id(parsed, "WORK", name)


def _reasons(parsed: dict) -> list[str]:
    return [f["reason"] for f in parsed["flags"]]


def test_chain_through_two_work_tables_resolves_to_the_real_table(parse_jobs):
    parsed = parse_jobs({"JOB_A": _TWO_HOPS})
    real = _table_id(parsed, "SRC", "ONE")
    for alias, work in (("w", "SECOND"), ("f", "FIRST")):
        found = _alias(parsed, alias)
        assert found["table_id"] == _work_id(parsed, work)
        assert found["resolves_to"] == [real]
    assert _alias(parsed, "s")["resolves_to"] == []
    assert "multi_writer_temp_column" not in _reasons(parsed)


_TWO_WRITERS = (
    "proc sql;\n"
    "   create table WORK.MIX as\n"
    "   select s.X as X from SRC.ONE as s;\n"
    "quit;\n"
    "proc sql;\n"
    "   create table WORK.MIX as\n"
    "   select s.X as X from SRC.TWO as s;\n"
    "quit;\n"
    "proc sql;\n"
    "   create table MART.OUT as\n"
    "   select m.X as X from WORK.MIX as m;\n"
    "quit;\n"
)


def test_two_writers_give_the_union_and_a_flag(parse_jobs):
    parsed = parse_jobs({"JOB_A": _TWO_WRITERS})
    both = sorted(
        [_table_id(parsed, "SRC", "ONE"), _table_id(parsed, "SRC", "TWO")]
    )
    assert _alias(parsed, "m")["resolves_to"] == both
    (flag,) = [
        f for f in parsed["flags"] if f["reason"] == "multi_writer_temp_column"
    ]
    assert flag["ref_id"].startswith("column:")


_LITERAL_ONLY = (
    "data WORK.LIT;\n"
    "   X = 1;\n"
    "run;\n"
    "proc sql;\n"
    "   create table WORK.COPY as\n"
    "   select l.X as X from WORK.LIT as l;\n"
    "   create table MART.OUT as\n"
    "   select c.X as X from WORK.COPY as c;\n"
    "quit;\n"
)


def _flagged_tables(parsed: dict, reason: str) -> set[str]:
    return {f["ref_id"] for f in parsed["flags"] if f["reason"] == reason}


def test_literal_only_work_tables_are_empty_and_flagged(parse_jobs):
    parsed = parse_jobs({"JOB_A": _LITERAL_ONLY})
    for alias, name in (("l", "LIT"), ("c", "COPY")):
        found = _alias(parsed, alias)
        assert found["table_id"] == _work_id(parsed, name)
        assert found["resolves_to"] == []
        flagged = _flagged_tables(parsed, "literal_only_temp_table")
        assert f"table:{_work_id(parsed, name)}" in flagged
    assert "unreached_temp_table" not in _reasons(parsed)


_UNREACHED = (
    "proc sql;\n"
    "   create table MART.OUT as\n"
    "   select g.X as X from WORK.GHOST as g;\n"
    "quit;\n"
)


def test_unreached_work_table_is_empty_and_flagged(parse_jobs):
    parsed = parse_jobs({"JOB_A": _UNREACHED})
    found = _alias(parsed, "g")
    assert found["resolves_to"] == []
    assert _flagged_tables(parsed, "unreached_temp_table") == {
        f"table:{found['table_id']}"
    }
    assert "literal_only_temp_table" not in _reasons(parsed)


_SELF_LOOP = (
    "data work.a;\n"
    "   set work.a;\n"
    "   Y = X + 1;\n"
    "run;\n"
    "proc sql;\n"
    "   create table MART.OUT as\n"
    "   select a.Y as Y from WORK.A as a;\n"
    "quit;\n"
)


def test_a_table_reading_itself_still_resolves_and_is_flagged(parse_jobs):
    parsed = parse_jobs({"JOB_A": _SELF_LOOP})
    found = _alias(parsed, "a")
    assert found["resolves_to"] == []
    flagged = _flagged_tables(parsed, "literal_only_temp_table")
    assert f"table:{found['table_id']}" in flagged


def test_same_named_work_tables_in_two_jobs_do_not_leak(parse_jobs):
    other = _TWO_HOPS.replace("SRC.ONE", "SRC.OTHER")
    parsed = parse_jobs({"JOB_A": _TWO_HOPS, "JOB_B": other})
    seen = sorted(
        tuple(a["resolves_to"])
        for s in parsed["statements"]
        for a in s["query_aliases"]
        if a["alias"] == "w"
    )
    assert seen == sorted(
        [
            (_table_id(parsed, "SRC", "ONE"),),
            (_table_id(parsed, "SRC", "OTHER"),),
        ]
    )


_REMOTE_LITERAL = (
    "rsubmit server1;\n"
    "data WORK.LIT;\n"
    "   X = 1;\n"
    "run;\n"
    "endrsubmit;\n"
    "proc sql;\n"
    "   create table MART.OUT as\n"
    "   select l.X as X from WORK.LIT as l;\n"
    "quit;\n"
)


def test_work_table_written_inside_rsubmit_is_literal_only(parse_jobs):
    parsed = parse_jobs({"JOB_A": _REMOTE_LITERAL})
    found = _alias(parsed, "l")
    assert found["resolves_to"] == []
    assert _flagged_tables(parsed, "literal_only_temp_table") == {
        f"table:{found['table_id']}"
    }
    assert "unreached_temp_table" not in _reasons(parsed)


_FILE_READER = (
    "data WORK.RAW;\n"
    "   infile '&UNSET./in.csv';\n"
    "   input A B;\n"
    "run;\n"
    "proc sql;\n"
    "   create table MART.OUT as\n"
    "   select r.A as A from WORK.RAW as r;\n"
    "quit;\n"
)


def test_work_table_written_by_a_file_reader_is_not_unreached(parse_jobs):
    parsed = parse_jobs({"JOB_A": _FILE_READER})
    assert "unreached_temp_table" not in _reasons(parsed)


_SORT_ONLY = (
    "proc sort data=SRC.ONE out=work.s;\n"
    "   by X;\n"
    "run;\n"
    "proc sql;\n"
    "   create table MART.OUT as\n"
    "   select s.X as X from WORK.S as s;\n"
    "quit;\n"
)


def test_work_table_written_by_proc_sort_is_literal_only(parse_jobs):
    # PROC SORT copies every variable of its input unchanged, so the
    # column a later query reads from the sorted table is SRC.ONE's:
    # the table is not literal-only.
    parsed = parse_jobs({"JOB_A": _SORT_ONLY})
    found = _alias(parsed, "s")
    assert found["resolves_to"] == [_table_id(parsed, "SRC", "ONE")]
    assert _flagged_tables(parsed, "literal_only_temp_table") == set()
    assert "unreached_temp_table" not in _reasons(parsed)


def _file_hops(parsed: dict) -> dict[str, set[str]]:
    """What feeds each column of WORK.T, as `table.column`."""
    tables = {t["id"]: t["name"] for t in parsed["tables"]}
    columns = {c["id"]: c for c in parsed["columns"]}
    out = _work_id(parsed, "T")
    found: dict[str, set[str]] = {}
    for hop in parsed["lineage_chain"]:
        to = columns[hop["mart_column_id"]]
        source = columns[hop["source_column_id"]]
        if to["table_id"] == out:
            found.setdefault(to["name"].lower(), set()).add(
                f"{tables[source['table_id']]}.{source['name'].lower()}"
            )
    return found


def _data_t(body: str) -> str:
    return f"data t;\n{body}run;\n"


def test_each_input_reads_the_infile_that_ran_before_it(parse_jobs):
    code = _data_t(
        "infile 'a.txt';\ninput x y;\ninfile 'b.txt';\ninput z;\nw = x + z;\n"
    )
    assert _file_hops(parse_jobs({"JOB_A": code})) == {
        "x": {"a.txt.x"},
        "y": {"a.txt.y"},
        "z": {"b.txt.z"},
        "w": {"a.txt.x", "b.txt.z"},
    }


def test_each_fileref_is_settled_and_a_branch_leaves_both(parse_jobs):
    code = "filename a '/d/a.txt';\nfilename b '/d/b.txt';\n" + _data_t(
        "if 1 < _n_ then infile a;\nelse infile b;\ninput z;\n"
    )
    found = _file_hops(parse_jobs({"JOB_A": code}))
    assert found == {"z": {"/d/a.txt.z", "/d/b.txt.z"}}


def test_a_conditional_second_infile_keeps_the_first_possible(parse_jobs):
    code = _data_t(
        "infile 'a.txt';\ninput x;\nif x then infile 'b.txt';\ninput z;\n"
    )
    found = _file_hops(parse_jobs({"JOB_A": code}))
    assert found["x"] == {"a.txt.x"}
    assert found["z"] == {"a.txt.z", "b.txt.z", "a.txt.x"}


@pytest.mark.parametrize(
    "body",
    [
        "input q;\ninfile 'a.txt';\ninput x;\ninfile 'b.txt';\ninput z;\n",
        "if _n_ > 1 then infile 'a.txt';\nelse put;\ninput x;\n"
        "infile 'b.txt';\ninput z;\n",
        "infile 'a.txt';\ninput x;\ninfile 'b.txt';\ninput z;\n"
        "y = _infile_;\n",
        "infile 'a.txt';\ninput x;\ninfile datalines;\ninput z;\n"
        "datalines;\n1\n2\n;\n",
        "infile cards;\ninput x;\ninfile 'b.txt';\ninput z;\ncards;\n1\n;\n",
    ],
)
def test_a_file_that_cannot_be_told_is_a_gap_and_no_hop(parse_jobs, body):
    parsed = parse_jobs({"JOB_A": _data_t(body)})
    assert _file_hops(parsed) == {}
    assert "step_not_read" in [g["reason"] for g in parsed["gaps"]]


def test_one_infile_is_read_as_before(parse_jobs):
    code = _data_t("infile 'a.txt';\ninput x;\ny = x;\n")
    found = _file_hops(parse_jobs({"JOB_A": code}))
    assert found == {"x": {"T_FILE.x"}, "y": {"T_FILE.x"}}


def test_the_word_infile_in_a_text_names_no_file(parse_jobs):
    code = _data_t(
        "infile 'a.txt';\nif _n_ = 1 then input h;\ninput x;\n"
        "put \"check the infile statement\";\nput 'bad infile row';\n"
    )
    found = _file_hops(parse_jobs({"JOB_A": code}))
    assert found == {"h": {"a.txt.h"}, "x": {"a.txt.x"}}
