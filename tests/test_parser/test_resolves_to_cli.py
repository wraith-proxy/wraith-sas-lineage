"""Query aliases naming a temporary table list the real tables behind it."""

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


def _table_id(parsed: dict, libref: str, name: str) -> str:
    (found,) = [
        t["id"]
        for t in parsed["tables"]
        if (t["libref"], t["name"]) == (libref, name)
    ]
    return found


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
    parsed = parse_jobs({"JOB_A": _SORT_ONLY})
    found = _alias(parsed, "s")
    assert found["resolves_to"] == []
    assert _flagged_tables(parsed, "literal_only_temp_table") == {
        f"table:{found['table_id']}"
    }
    assert "unreached_temp_table" not in _reasons(parsed)
