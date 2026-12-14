"""An inline view is its own query: lineage reaches its real sources."""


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


def _run(parse_jobs, select: str) -> dict:
    return parse_jobs(
        {
            "JOB_A": (
                f"proc sql;\n   create table MART.T as\n   {select};\nquit;\n"
            )
        }
    )


def test_top_level_inline_view_resolves_to_its_source(parse_jobs):
    parsed = _run(
        parse_jobs,
        "select v.y as m from (select b.y from SRC.B b) v",
    )
    assert _column_sources(parsed, "MART.T", "M") == {"SRC.B.Y"}
    assert "WORK.V" not in _tables(parsed)


def test_view_output_alias_maps_to_the_underlying_column(parse_jobs):
    parsed = _run(
        parse_jobs,
        "select v.z as m from (select b.y as z from SRC.B b) as v",
    )
    assert _column_sources(parsed, "MART.T", "M") == {"SRC.B.Y"}
    assert "WORK.V" not in _tables(parsed)


def test_view_joined_with_a_table(parse_jobs):
    parsed = _run(
        parse_jobs,
        "select v.y as m, a.x as n from SRC.A a inner join "
        "(select b.y from SRC.B b) v on a.id = v.y",
    )
    assert _column_sources(parsed, "MART.T", "M") == {"SRC.B.Y"}
    assert _column_sources(parsed, "MART.T", "N") == {"SRC.A.X"}
    assert "WORK.V" not in _tables(parsed)


def test_inline_view_inside_a_scalar_subquery(parse_jobs):
    parsed = _run(
        parse_jobs,
        "select (select max(v.y) from (select b.y from SRC.B b) v) as m "
        "from SRC.A a",
    )
    assert _column_sources(parsed, "MART.T", "M") == {"SRC.B.Y"}
    assert "WORK.V" not in _tables(parsed)


def test_nested_inline_views(parse_jobs):
    parsed = _run(
        parse_jobs,
        "select w.y as m from (select v.y from (select b.y from SRC.B b) v) w",
    )
    assert _column_sources(parsed, "MART.T", "M") == {"SRC.B.Y"}
    tables = _tables(parsed)
    assert "WORK.V" not in tables and "WORK.W" not in tables


def test_inline_view_with_a_union(parse_jobs):
    parsed = _run(
        parse_jobs,
        "select v.y as m from (select b.y from SRC.B b "
        "union select c.q from SRC.C c) v",
    )
    assert _column_sources(parsed, "MART.T", "M") == {"SRC.B.Y", "SRC.C.Q"}
    assert "WORK.V" not in _tables(parsed)


def test_unqualified_column_of_the_only_view(parse_jobs):
    parsed = _run(
        parse_jobs,
        "select y as m from (select b.y from SRC.B b) v",
    )
    assert _column_sources(parsed, "MART.T", "M") == {"SRC.B.Y"}
    assert "WORK.V" not in _tables(parsed)


def test_star_view_over_one_table_resolves_to_that_table(parse_jobs):
    parsed = _run(
        parse_jobs,
        "select v.y as m from (select * from SRC.B b) v",
    )
    assert _column_sources(parsed, "MART.T", "M") == {"SRC.B.Y"}
    assert "WORK.V" not in _tables(parsed)


def test_star_view_qualified_star_picks_its_table(parse_jobs):
    parsed = _run(
        parse_jobs,
        "select v.y as m from "
        "(select b.* from SRC.B b, SRC.C c where b.id = c.id) v",
    )
    assert _column_sources(parsed, "MART.T", "M") == {"SRC.B.Y"}


def test_star_view_over_two_tables_is_flagged_ambiguous(parse_jobs):
    parsed = _run(
        parse_jobs,
        "select v.y as m from "
        "(select * from SRC.B b, SRC.C c where b.id = c.id) v",
    )
    assert _column_sources(parsed, "MART.T", "M") == set()
    assert any(f["reason"] == "multi_source" for f in parsed["flags"])


def test_star_over_a_table_joined_with_a_view_keeps_the_table(parse_jobs):
    parsed = _run(
        parse_jobs,
        "select w.x as m from (select * from SRC.A a inner join "
        "(select b.y from SRC.B b) v on a.id = v.y) w",
    )
    assert _column_sources(parsed, "MART.T", "M") == {"SRC.A.X"}
    assert "WORK.W" not in _tables(parsed)


def test_unqualified_column_beside_a_star_view_is_ambiguous(parse_jobs):
    parsed = _run(
        parse_jobs,
        "select x as m from SRC.A a, (select * from SRC.B b) v",
    )
    assert _column_sources(parsed, "MART.T", "M") == set()
    assert any(f["reason"] == "multi_source" for f in parsed["flags"])


def test_unqualified_column_only_a_named_view_has_resolves_there(
    parse_jobs,
):
    parsed = _run(
        parse_jobs,
        "select y as m from SRC.A a, (select * from SRC.B b) v, "
        "(select c.y from SRC.C c) u",
    )
    assert _column_sources(parsed, "MART.T", "M") == {"SRC.C.Y"}
