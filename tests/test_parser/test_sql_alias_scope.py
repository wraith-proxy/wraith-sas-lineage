"""A subquery's alias does not rewrite the outer query's alias."""


def _sources(parsed: dict, target: str) -> set[str]:
    cols = {c["id"]: c for c in parsed["columns"]}
    names = {t["id"]: f"{t['libref']}.{t['name']}" for t in parsed["tables"]}
    return {
        names[cols[h["source_column_id"]]["table_id"]]
        for h in parsed["lineage_chain"]
        if names[cols[h["mart_column_id"]]["table_id"]] == target
    }


def test_outer_alias_survives_a_subquery_that_rebinds_it(parse_jobs):
    parsed = parse_jobs(
        {
            "JOB_A": (
                "proc sql;\n"
                "   create table MART.T as\n"
                "   select j.x from SRC.A as j\n"
                "   where j.x in (select j.x from SRC.B as j);\n"
                "quit;\n"
            )
        }
    )
    assert _sources(parsed, "MART.T") == {"SRC.A"}


def test_subquery_uses_an_outer_alias_it_does_not_rebind(parse_jobs):
    parsed = parse_jobs(
        {
            "JOB_A": (
                "proc sql;\n"
                "   create table MART.T as\n"
                "   select j.x from SRC.A as j\n"
                "   where exists (select 1 from SRC.B as k"
                " where k.x = j.x);\n"
                "quit;\n"
            )
        }
    )
    assert _sources(parsed, "MART.T") == {"SRC.A"}


def test_a_parenthesised_join_is_not_a_subquery(parse_jobs):
    parsed = parse_jobs(
        {
            "JOB_A": (
                "proc sql;\n"
                "   create table MART.T as\n"
                "   select j.x from (SRC.A as j inner join SRC.B as k"
                " on j.id = k.id)\n"
                "   where j.x in (select j.x from SRC.C as j);\n"
                "quit;\n"
            )
        }
    )
    assert _sources(parsed, "MART.T") == {"SRC.A"}


def _column_sources(parsed: dict, target: str, column: str) -> set[str]:
    cols = {c["id"]: c for c in parsed["columns"]}
    tabs = {t["id"]: f"{t['libref']}.{t['name']}" for t in parsed["tables"]}
    out = set()
    for h in parsed["lineage_chain"]:
        m = cols[h["mart_column_id"]]
        if tabs[m["table_id"]] == target and m["name"].upper() == column:
            s = cols[h["source_column_id"]]
            out.add(f"{tabs[s['table_id']]}.{s['name'].upper()}")
    return out


def _tables(parsed: dict) -> set[str]:
    return {f"{t['libref']}.{t['name']}" for t in parsed["tables"]}


def test_scalar_subquery_in_select_item_is_its_own_scope(parse_jobs):
    parsed = parse_jobs(
        {
            "JOB_A": (
                "proc sql;\n"
                "   create table MART.T as\n"
                "   select (select max(j.y) from SRC.B as j) as m\n"
                "   from SRC.A as j;\n"
                "quit;\n"
            )
        }
    )
    assert _column_sources(parsed, "MART.T", "M") == {"SRC.B.Y"}
    assert "WORK.SRC" not in _tables(parsed)


def test_correlated_scalar_subquery_sees_unrebound_outer_alias(parse_jobs):
    parsed = parse_jobs(
        {
            "JOB_A": (
                "proc sql;\n"
                "   create table MART.T as\n"
                "   select (select max(k.y + o.z) from SRC.B as k) as m\n"
                "   from SRC.A as o;\n"
                "quit;\n"
            )
        }
    )
    assert _column_sources(parsed, "MART.T", "M") == {
        "SRC.B.Y",
        "SRC.A.Z",
    }
    assert "WORK.SRC" not in _tables(parsed)


def test_macro_call_across_a_line_keeps_the_alias_on_its_source(parse_jobs):
    parsed = parse_jobs(
        {
            "JOB_A": (
                "proc sql;\n"
                "   create table MART.T as\n"
                "   select a %upcase(b)\n"
                " * 2 as c from SRC.A a;\n"
                "quit;\n"
            )
        }
    )
    assert "WORK.A" not in _tables(parsed)
    assert _tables(parsed) == {"MART.T", "SRC.A"}


def _m(parsed: dict, col: str = "M") -> set[str]:
    return _column_sources(parsed, "MART.T", col)


def _one(parse_jobs, select: str) -> dict:
    return parse_jobs(
        {"JOB_A": (f"proc sql;\n create table MART.T as\n {select};\nquit;\n")}
    )


def test_union_inside_a_scalar_subquery_reads_every_branch(parse_jobs):
    parsed = _one(
        parse_jobs,
        "select (select max(b.y) from SRC.B b union "
        "select max(c.y) from SRC.C c) as m from SRC.A a",
    )
    assert _m(parsed) == {"SRC.B.Y", "SRC.C.Y"}


def test_inline_view_in_a_scalar_subquery_reads_like_top_level(parse_jobs):
    sub = _one(
        parse_jobs,
        "select (select max(v.y) from (select b.y from SRC.B b) v) as m "
        "from SRC.A a",
    )
    top = _one(parse_jobs, "select v.y as m from (select b.y from SRC.B b) v")
    assert _m(sub) == _m(top)


def test_column_qualified_by_full_table_name_without_alias(parse_jobs):
    sub = _one(
        parse_jobs,
        "select (select max(SRC.B.y) from SRC.B) as m from SRC.A a",
    )
    assert _m(sub) == {"SRC.B.Y"}
    top = _one(parse_jobs, "select SRC.A.x as m from SRC.A")
    assert _m(top) == {"SRC.A.X"}


def test_top_level_union_maps_later_branches_to_first_names(parse_jobs):
    parsed = _one(
        parse_jobs,
        "select b.y as m from SRC.B b union all select c.z from SRC.C c",
    )
    assert _m(parsed) == {"SRC.B.Y", "SRC.C.Z"}


def test_union_branches_may_reuse_an_alias(parse_jobs):
    parsed = _one(
        parse_jobs,
        "select a.y as m from SRC.B a union select a.y from SRC.C a",
    )
    assert _m(parsed) == {"SRC.B.Y", "SRC.C.Y"}
    assert "QUERY_ALIAS_REBOUND" not in str(parsed["flags"]).upper()
