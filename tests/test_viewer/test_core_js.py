"""The viewer v2 core's pure JS functions, run under node on viewer data."""

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.viewer.data import build_viewer_data

CORE = Path(__file__).parents[2] / "docs" / "viewer" / "viewer-core.js"
BUS = Path(__file__).parents[1] / "fixtures" / "bus"


@pytest.fixture(autouse=True)
def _node():
    if shutil.which("node") is None:
        msg = "node is not installed"
        if os.environ.get("CI"):
            pytest.fail(msg)
        pytest.skip(msg)


@pytest.fixture(scope="session")
def scratch(tmp_path_factory):
    return tmp_path_factory.mktemp("core")


def run(expr, data=None, state=None, scratch_dir=None):
    """Evaluate a JS expression with C (core), data and state in scope."""
    path = None
    if data is not None:
        blob = json.dumps(data, sort_keys=True)
        path = (
            scratch_dir
            / f"data-{hashlib.sha1(blob.encode()).hexdigest()}.json"
        )
        if not path.exists():
            path.write_text(blob)
    load = (
        f"JSON.parse(fs.readFileSync({json.dumps(str(path))}))"
        if path
        else "null"
    )
    script = (
        "const fs=require('fs');"
        f"const C=require({json.dumps(str(CORE))});"
        f"const data={load};"
        f"const state={json.dumps(state)};"
        f"process.stdout.write(JSON.stringify({expr}));"
    )
    out = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout) if out.stdout else None


@pytest.fixture
def js(scratch):
    def call(expr, data=None, state=None):
        return run(expr, data, state, scratch)

    return call


# ---------------------------------------------------------------- fixtures


def _events(specs):
    """specs: [(job, out_ds, {col: [(src_ds, src_col, [(step, logic)])]})]."""
    events = []
    for job, out, cols in specs:
        srcs = sorted({s[0] for ins in cols.values() for s in ins})
        fields = {}
        for col, ins in cols.items():
            fields[col] = {
                "inputFields": [
                    {
                        "namespace": "n",
                        "name": ds,
                        "field": field,
                        "transformations": [
                            {
                                "type": "DIRECT",
                                "subtype": None,
                                "description": "x",
                                "hopStatements": [
                                    {"step": a, "logic": b} for a, b in path
                                ],
                            }
                        ],
                    }
                    for ds, field, path in ins
                ]
            }
        events.append(
            {
                "job": {"name": job},
                "inputs": [{"name": s} for s in srcs],
                "outputs": [
                    {
                        "name": out,
                        "facets": {"columnLineage": {"fields": fields}},
                    }
                ],
            }
        )
    return events


def _copy(ds, col):
    return (ds, col, [("Load", col)])


def chain(n=6):
    """L.T0.ID -> L.T1.ID -> ... -> L.T<n>.ID, one job per hop."""
    specs = [
        (f"J{i}", f"L.T{i}", {"ID": [_copy(f"L.T{i - 1}", "ID")]})
        for i in range(1, n + 1)
    ]
    return build_viewer_data(_events(specs))


def ordinals(data, ds, order):
    for i, col in enumerate(order, 1):
        data["columns"][f"ds:{ds}"][col]["ordinal"] = i
    return data


@pytest.fixture(scope="module")
def bus():
    import tempfile

    from sas_lineage.openlineage.cli import main as sas_openlineage
    from sas_lineage.parser.cli import main as sas_parse

    tmp = Path(tempfile.mkdtemp())
    (run_dir,) = (BUS / "metadata_run").iterdir()
    runner = CliRunner()
    parse = runner.invoke(
        sas_parse,
        [
            "--code-dir", str(BUS / "jobs"),
            "--log-dir", str(BUS / "logs"),
            "--metadata-run", str(run_dir),
            "--estate", "bus",
            "--output", str(tmp / "p.json"),
            "--report", str(tmp / "r.json"),
        ],
    )  # fmt: skip
    assert parse.exit_code == 0, parse.output
    ol = runner.invoke(
        sas_openlineage,
        ["--input", str(tmp / "p.json"), "--output", str(tmp / "ol.json")],
    )
    assert ol.exit_code == 0, ol.output
    return build_viewer_data(json.loads((tmp / "ol.json").read_text()))


def _names(cards):
    return sorted(c["name"] for c in cards)


# ------------------------------------------------------------------ search


def _search_data():
    specs = [
        (
            "LOAD_DELAY",
            "MART.DELAY",
            {"DELAY": [_copy("RAW.A", "AVG_DELAY_MINS")]},
        ),
        ("J2", "MART.OTHER", {"AVG_DELAY_MINS": [_copy("RAW.A", "X")]}),
        ("J3", "MART.DELAYED", {"X": [_copy("RAW.A", "X")]}),
        ("J4", "MART.XDELAYX", {"X": [_copy("RAW.A", "X")]}),
    ]
    data = build_viewer_data(_events(specs))
    data["flows"] = {"FL_DELAY": ["job:J2", "job:J3"]}
    return data


def _tiers(groups, kind):
    return [
        (i["text"], i["rank"])
        for g in groups
        if g["kind"] == kind and not g["contains"]
        for i in g["items"]
    ]


def test_ranking_runs_exact_prefix_word_boundary_then_contains(js):
    data = _search_data()
    res = js('C.search(data, "delay")', data)
    by_text = {
        i["text"]: i["rank"]
        for g in res["groups"]
        for i in g["items"]
        if g["kind"] == "table"
    }
    assert by_text == {
        "MART.DELAY": 0,
        "MART.DELAYED": 1,
        "MART.XDELAYX": 3,
    }
    tables = [g for g in res["groups"] if g["kind"] == "table"]
    assert [i["text"] for i in tables[0]["items"]] == [
        "MART.DELAY",
        "MART.DELAYED",
    ]
    assert tables[1]["contains"] and tables[1]["items"][0]["rank"] == 3


def test_word_boundary_splits_on_dot_and_underscore(js):
    data = _search_data()
    res = js('C.search(data, "delay")', data)
    cols = [
        i
        for g in res["groups"]
        if g["kind"] == "column" and not g["contains"]
        for i in g["items"]
    ]
    assert "RAW.A.AVG_DELAY_MINS" in [i["text"] for i in cols]
    assert all(i["rank"] == 2 for i in cols if "AVG_DELAY" in i["text"])


def test_contains_group_needs_three_characters(js):
    data = _search_data()
    three = js('C.search(data, "ELA")', data)
    contains = [g for g in three["groups"] if g["contains"]]
    assert contains and all(
        i["rank"] == 3 for g in contains for i in g["items"]
    )
    assert any(
        i["text"] == "MART.XDELAYX" for g in contains for i in g["items"]
    )
    two = js('C.search(data, "EL")', data)
    assert [g for g in two["groups"] if g["contains"]] == []


def test_each_kind_caps_at_twelve_with_a_more_count(js):
    specs = [
        (f"J{i:02}", f"LIB.T{i:02}", {"X": [_copy("RAW.A", "X")]})
        for i in range(15)
    ]
    data = build_viewer_data(_events(specs))
    res = js('C.search(data, "LIB.T")', data)
    (tables,) = [g for g in res["groups"] if g["kind"] == "table"]
    assert len(tables["items"]) == 12
    assert tables["more"] == 3


def test_enter_commits_only_an_exact_or_prefix_hit(js):
    data = _search_data()
    assert js('C.enterCommit(data, "MART.DEL")', data)["text"] == "MART.DELAY"
    assert js('C.enterCommit(data, "j2")', data)["text"] == "J2"
    assert js('C.enterCommit(data, "FL_DELAY")', data)["kind"] == "flow"
    assert js('C.enterCommit(data, "MINS")', data) is None
    assert js('C.enterCommit(data, "nope")', data) is None


def test_a_pasted_list_commits_exact_matches_and_keeps_the_rest(js):
    data = _search_data()
    pasted = "mart.delay, J2\nnope  FL_DELAY MART.DEL"
    got = js(f"C.parsePaste(data, {json.dumps(pasted)})", data)
    assert [(e["text"], e["found"]) for e in got] == [
        ("MART.DELAY", True),
        ("J2", True),
        ("nope", False),
        ("FL_DELAY", True),
        ("MART.DEL", False),
    ]


def test_hash_tokens_that_match_nothing_are_named_in_the_status(js):
    data = chain(2)
    state = {"tokens": ["L.T1", "GONE.T"]}
    g = js("C.graph(data, state)", data, state)
    assert g["missing"] == ["GONE.T"]
    assert g["status"] == "no match: GONE.T"
    assert _names(g["cards"]) == ["L.T0", "L.T1", "L.T2"]


def test_a_bare_column_token_matches_every_table_with_it(js):
    data = chain(2)
    tok = js('C.resolveToken(data, "id")', data)
    assert tok["kind"] == "column" and tok["bare"] is True
    assert len(tok["cols"]) == 3


# ------------------------------------------------------------- union reach


def _state(tokens, **kw):
    return {"tokens": tokens, **kw}


def test_depth_and_direction_cut_a_column_path(js):
    data = chain(6)
    got = {}
    for dep, d in [(1, "both"), (2, "up"), (2, "down"), ("all", "both")]:
        st = _state(["L.T3.ID"], depth=dep, dir=d)
        got[(dep, d)] = _names(js("C.graph(data, state)", data, st)["cards"])
    assert got[(1, "both")] == ["L.T2", "L.T3", "L.T4"]
    assert got[(2, "up")] == ["L.T1", "L.T2", "L.T3"]
    assert got[(2, "down")] == ["L.T3", "L.T4", "L.T5"]
    assert len(got[("all", "both")]) == 7


def test_a_union_of_tokens_draws_one_graph(js):
    data = chain(6)
    st = _state(["L.T0.ID", "L.T6.ID"], depth=1)
    g = js("C.graph(data, state)", data, st)
    assert _names(g["cards"]) == ["L.T0", "L.T1", "L.T5", "L.T6"]
    assert len(g["hops"]) == 2


def test_each_boundary_click_adds_exactly_one_hop_per_side(js):
    data = chain(6)
    base = _state(["L.T3.ID"], depth=1)
    g = js("C.graph(data, state)", data, base)
    edge = {c["name"]: c for c in g["cards"]}
    assert (edge["L.T2"]["up"], edge["L.T2"]["down"]) == (1, 0)
    assert (edge["L.T4"]["up"], edge["L.T4"]["down"]) == (0, 1)
    assert (edge["L.T3"]["up"], edge["L.T3"]["down"]) == (0, 0)
    one = {**base, "x": [{"side": "up", "ds": "ds:L.T2"}]}
    g1 = js("C.graph(data, state)", data, one)
    assert _names(g1["cards"]) == ["L.T1", "L.T2", "L.T3", "L.T4"]
    two = {
        **base,
        "x": [
            {"side": "up", "ds": "ds:L.T2"},
            {"side": "up", "ds": "ds:L.T1"},
            {"side": "down", "ds": "ds:L.T4"},
        ],
    }
    g2 = js("C.graph(data, state)", data, two)
    assert _names(g2["cards"]) == [
        "L.T0",
        "L.T1",
        "L.T2",
        "L.T3",
        "L.T4",
        "L.T5",
    ]


def test_handles_follow_the_global_direction(js):
    data = chain(6)
    st = _state(["L.T3.ID"], depth=1, dir="up")
    g = js("C.graph(data, state)", data, st)
    assert all(c["down"] == 0 for c in g["cards"])
    assert any(c["up"] for c in g["cards"])


def test_x_clears_when_tokens_depth_or_direction_change(js):
    st = _state(["L.T3.ID"], x=[{"side": "up", "ds": "ds:L.T2"}])
    for patch in (
        {"tokens": ["L.T4.ID"]},
        {"depth": 4},
        {"dir": "up"},
    ):
        assert js(f"C.update(state, {json.dumps(patch)}).x", None, st) == []
    kept = js('C.update(state, {"pin": true}).x', None, st)
    assert kept == [{"side": "up", "ds": "ds:L.T2"}]


def test_a_card_cap_reports_showing_n_of_m_nearest_first(js):
    data = chain(6)
    st = _state(["L.T3.ID"], depth="all")
    g = js("C.graph(data, state, {cap: 3})", data, st)
    assert (g["shown"], g["total"]) == (3, 7)
    assert "L.T3" in _names(g["cards"])


def test_table_and_job_tokens_add_cards_without_rows(js):
    data = chain(4)
    for tok in ("L.T2", "J2"):
        g = js("C.graph(data, state)", data, _state([tok], depth=1))
        assert all(
            r["type"] != "row" for c in g["cards"] for r in c["rows"]
        ), tok
        assert {"L.T1", "L.T2"} <= set(_names(g["cards"]))
    assert _names(
        js("C.graph(data, state)", data, _state(["L.T2"], depth=1))["cards"]
    ) == ["L.T1", "L.T2", "L.T3"]
    assert js("C.graph(data, state)", data, _state(["L.T2"], depth=1))[
        "tableLinks"
    ]


def test_rows_are_the_columns_on_a_searched_path_only(js):
    specs = [
        (
            "J",
            "B.T",
            {"X": [_copy("A.S", "X")], "Y": [_copy("A.S", "Y")]},
        )
    ]
    data = build_viewer_data(_events(specs))
    g = js("C.graph(data, state)", data, _state(["B.T.X"]))
    rows = {
        c["name"]: [r["col"] for r in c["rows"] if r["type"] == "row"]
        for c in g["cards"]
    }
    assert rows == {"A.S": ["X"], "B.T": ["X"]}


def test_a_flow_token_outlines_the_cards_of_its_jobs_datasets(js):
    data = chain(4)
    data["flows"] = {"FL": ["job:J2", "job:J3"]}
    g = js("C.graph(data, state)", data, _state(["FL"], depth=1))
    outlined = {c["name"] for c in g["cards"] if c["roots"]}
    assert outlined == {"L.T1", "L.T2", "L.T3"}
    assert g["cards"][0]["roots"][0]["kind"] == "flow"


# --------------------------------------------------------------- row order


def _wide(cols, ds="B.T"):
    specs = [(f"J_{ds}", ds, {c: [_copy("A.S", "SRC")] for c in cols})]
    return build_viewer_data(_events(specs))


def _card_rows(g, name):
    (card,) = [c for c in g["cards"] if c["name"] == name]
    return card["rows"]


def test_rows_follow_ordinals_then_unknown_ones_under_a_divider(js):
    data = _wide(["B", "A", "D", "C", "E"])
    ordinals(data, "B.T", ["D", "A"])
    st = _state(["B.T.A", "B.T.B", "B.T.C", "B.T.D", "B.T.E"])
    rows = _card_rows(js("C.graph(data, state)", data, st), "B.T")
    assert [r.get("col", r["type"]) for r in rows] == [
        "D",
        "A",
        "divider",
        "B",
        "C",
        "E",
    ]


def test_a_table_without_ordinals_sorts_in_code_unit_order(js):
    data = _wide(["b", "C", "a", "_"])
    st = _state(["B.T.b", "B.T.C", "B.T.a", "B.T._"])
    rows = _card_rows(js("C.graph(data, state)", data, st), "B.T")
    assert [r["col"] for r in rows] == ["C", "_", "a", "b"]


def test_a_column_keeps_its_place_across_searches(js):
    data = _wide(["A", "B", "C"])
    ordinals(data, "B.T", ["C", "B", "A"])
    one = _card_rows(
        js("C.graph(data, state)", data, _state(["B.T.A"])), "B.T"
    )
    two = _card_rows(
        js("C.graph(data, state)", data, _state(["B.T.A", "B.T.C"])), "B.T"
    )
    assert [r["col"] for r in one] == ["A"]
    assert [r["col"] for r in two] == ["C", "A"]


# -------------------------------------------------------------- safety net


def _fan_in(n=30):
    cols = [f"S{i:02}" for i in range(n)]
    specs = [("J", "M.T", {"TOTAL": [_copy("A.S", c) for c in cols]})]
    return build_viewer_data(_events(specs)), cols


def _shown(g, name="A.S"):
    return [
        (r["col"] if r["type"] == "row" else r["type"])
        for r in _card_rows(g, name)
    ]


def test_more_than_twenty_unexempt_rows_collapse_into_one_more_row(js):
    data, cols = _fan_in(30)
    g = js("C.graph(data, state)", data, _state(["M.T.TOTAL"]))
    assert _shown(g) == ["more"]
    (more,) = _card_rows(g, "A.S")
    assert more["count"] == 30 and more["cols"] == cols
    assert more["label"] == "+30 more"
    twenty, c20 = _fan_in(20)
    g2 = js("C.graph(data, state)", twenty, _state(["M.T.TOTAL"]))
    assert len(_shown(g2)) == 20 and "more" not in _shown(g2)


def test_the_selected_column_the_hovered_path_and_the_hop_stay_visible(js):
    data, cols = _fan_in(30)
    base = _state(["M.T.TOTAL"])
    sel = {**base, "sel": {"ds": "ds:A.S", "col": "S07"}}
    assert _shown(js("C.graph(data, state)", data, sel)) == ["S07", "more"]
    hover = js(
        'C.graph(data, state, {hover: {ds: "ds:A.S", col: "S03"}})',
        data,
        base,
    )
    assert _shown(hover) == ["S03", "more"]
    hop = js("C.graph(data, state).hops[0].id", data, base)
    sel_hop = {**base, "hop": hop}
    assert len(_shown(js("C.graph(data, state)", data, sel_hop))) == 30


def test_searched_and_pinned_rows_never_hide(js):
    data, cols = _fan_in(30)
    st = _state(["A.S.S01", "A.S.S02"])
    got = _shown(js("C.graph(data, state)", data, st))
    assert got[:2] == ["S01", "S02"]
    pin = {
        **_state(["M.T.TOTAL"]),
        "pin": True,
        "sel": {"ds": "ds:M.T", "col": "TOTAL"},
    }
    g = js("C.graph(data, state)", data, pin)
    assert _shown(g) == [f"S{i:02}" for i in range(30)]
    assert len(g["pinned"]["keys"]) == 31


def test_open_expands_a_collapsed_card(js):
    data, cols = _fan_in(30)
    st = _state(["M.T.TOTAL"], open=["ds:A.S"])
    assert len(_shown(js("C.graph(data, state)", data, st))) == 30


# --------------------------------------------------------- copy detection


def _identity(js, logic, src="ID", dst="ID"):
    frm = {"ds": "ds:A", "col": src}
    to = {"ds": "ds:B", "col": dst}
    return js(
        f"C.isIdentityStep({json.dumps(logic)}, {json.dumps(frm)}, "
        f"{json.dumps(to)})"
    )


def test_a_step_is_a_copy_when_it_is_a_bare_reference_to_the_column(js):
    assert _identity(js, "ID")
    assert _identity(js, "id")
    assert _identity(js, "a.ID")
    assert _identity(js, "")
    assert _identity(js, "OLD", src="OLD", dst="NEW")
    assert _identity(js, "NEW", src="OLD", dst="NEW")


def test_a_step_is_not_a_copy_when_it_changes_the_value(js):
    assert not _identity(js, "ID + 1")
    assert not _identity(js, "coalesce(ID, 0)")
    assert not _identity(js, "OTHER")
    assert not _identity(js, "a.b.ID")
    assert not _identity(js, "g.ID, g.OTHER")


def test_a_hop_is_a_plain_copy_only_if_every_step_is(js):
    specs = [
        (
            "J",
            "B.T",
            {
                "X": [("A.S", "X", [("Load", "X"), ("Write", "X")])],
                "Y": [("A.S", "Y", [("Load", "Y"), ("Calc", "Y * 2")])],
            },
        )
    ]
    data = build_viewer_data(_events(specs))
    g = js("C.graph(data, state)", data, _state(["B.T.X", "B.T.Y"]))
    kinds = {h["to"]["col"]: h["kind"] for h in g["hops"]}
    assert kinds == {"X": "copy", "Y": "logic"}
    y = [h for h in g["hops"] if h["to"]["col"] == "Y"][0]
    assert y["headline"]["step"] == "Calc" and y["more"] == 0


# ----------------------------------------------------- hop node on the bus


def _bus_hop(js, bus, target, source_col):
    st = _state([target], depth=1, dir="up")
    g = js("C.graph(data, state)", bus, st)
    (hop,) = [
        h
        for h in g["hops"]
        if h["to"]["col"] == target.split(".")[-1]
        and h["from"]["col"] == source_col
    ]
    return hop


def test_the_bus_hop_node_headlines_the_first_non_copy_step(js, bus):
    hop = _bus_hop(js, bus, "ODS.JOURNEY.DISTANCE_KM", "LATITUDE")
    assert hop["from"]["ds"] == "ds:STG.VEHICLE_PINGS"
    assert hop["kind"] == "logic"
    assert hop["headline"]["step"] == "Cut pings into journeys"
    assert "HAVERSINE" in hop["headline"]["logic"]
    assert hop["more"] == 1
    (inp,) = [
        i
        for i in bus["columns"]["ds:ODS.JOURNEY"]["DISTANCE_KM"]["inputs"]
        if i["field"] == "LATITUDE"
    ]
    own = inp["hop_statements"][1]["statement_id"]
    assert hop["statementId"] == own != inp["statement_id"]


def test_a_bus_copy_hop_is_a_row_that_says_copy(js, bus):
    st = _state(["ODS.JOURNEY.JOURNEY_ID"], depth="all", dir="up")
    g = js("C.graph(data, state)", bus, st)
    copies = [h for h in g["hops"] if h["kind"] == "copy"]
    assert copies and all(h["more"] == 0 for h in copies)
    rows = [r for b in g["boxes"] for r in b["rows"]]
    plain = [r for r in rows if r["kind"] == "copy"]
    assert plain and all(r["logic"] == "copy" for r in plain)


def test_a_hop_without_a_statement_is_a_gap_with_a_reason(js):
    inp = {
        "ds": "ds:A.S",
        "field": "X",
        "path": [{"step": "S", "logic": "a.Y"}],
        "hop_statements": [{"no_statement_reason": "log_origin"}],
        "statement_id": None,
        "no_statement_reason": "log_origin",
    }
    frm = json.dumps({"ds": "ds:A.S", "col": "X"})
    to = json.dumps({"ds": "ds:B.T", "col": "X"})
    data = {"nodes": [], "edges": [], "statements": {}}
    cls = js(f"C.classifyInput(data, {frm}, {to}, {json.dumps(inp)})", data)
    assert cls["gap"]["reason"] == "log_origin"
    assert cls["gap"]["text"].startswith("No Statement")


def test_a_hop_shows_the_statement_chain_of_its_step(js):
    def said(kind, first, last, path, text):
        at = {"kind": kind, "path": path}
        return {
            "location": at | {"start_line": first, "end_line": last},
            "text": text,
        }

    chain = [
        said("file", 3, 3, "jobs/a.sas", "set work.a;"),
        said("file", 4, 6, None, "x = y\n + 1;"),
        said("log", 20, 21, "run.log", "z = x;"),
    ]
    inp = {
        "ds": "ds:A.S",
        "field": "X",
        "path": [{"step": "S", "logic": "a.Y", "statement_chain": chain}],
        "hop_statements": [{"no_statement_reason": "no_code"}],
    }
    frm = json.dumps({"ds": "ds:A.S", "col": "X"})
    to = json.dumps({"ds": "ds:B.T", "col": "X"})
    data = {"nodes": [], "edges": [], "statements": {}, "flags": {}}
    shown = js(
        f"C.hopDetail(data, Object.assign({{from: {frm}, to: {to}, "
        f"job: 'j'}}, C.classifyInput(data, {frm}, {to}, "
        f"{json.dumps(inp)}))).chain",
        data,
    )
    assert shown == [
        {"where": "jobs/a.sas, line 3", "text": "set work.a;"},
        {"where": "lines 4-6", "text": "x = y\n + 1;"},
        {"where": "run log run.log, lines 20 to 21", "text": "z = x;"},
    ]


# ---------------------------------------------------------- drawer helpers


def test_resolved_expression_and_alias_line_on_a_bus_hop(js, bus):
    hop = _bus_hop(js, bus, "ODS.JOURNEY.OBSERVED_ARR_TS", "RECORDED_AT_TS")
    detail = js(
        "C.hopDetail(data, C.graph(data, state).hops.filter("
        "h => h.id === state.hop)[0])",
        bus,
        {
            **_state(["ODS.JOURNEY.OBSERVED_ARR_TS"], depth=1, dir="up"),
            "hop": hop["id"],
        },
    )
    assert detail["step"]["step"] == "Summarise journeys"
    assert (
        detail["resolved"]["text"] == "max(STG.VEHICLE_PINGS.RECORDED_AT_TS)"
    )
    assert detail["resolved"]["flagged"] is True
    assert detail["resolved"]["notes"][0]["reason"] == "several_sources"
    assert [a["text"] for a in detail["aliases"]] == [
        "g = work.WQPGWEP6 · table sources: ODS.TRIP, STG.VEHICLE_PINGS"
    ]
    assert all("→" not in a["text"] for a in detail["aliases"])
    assert detail["source"] == "STG.VEHICLE_PINGS.RECORDED_AT_TS"
    assert detail["hit"] is not None


def _stmt(aliases, text="select a.X from t as a"):
    return {
        "text": text,
        "location": {"kind": "file", "path": "J.sas", "start_line": 10},
        "query_aliases": aliases,
    }


def test_a_log_statement_is_located_by_its_log_line_range(js):
    """Other log lines sit between, so no single line can be named."""
    stmt = {
        "location": {
            "kind": "log",
            "path": "J.log",
            "start_line": 3,
            "end_line": 7,
        }
    }
    assert (
        js("C.locationText(data, {start: 2, end: 2})", stmt)
        == "run log J.log, lines 3 to 7"
    )


def test_resolves_to_is_used_only_when_it_has_exactly_one_entry(js):
    data = {
        "nodes": [],
        "edges": [],
        "statements": {
            "s": _stmt(
                [
                    {
                        "alias": "g",
                        "table_id": "tbl_w",
                        "table": "work.W1",
                        "resolves_to": ["tbl_a"],
                    },
                    {
                        "alias": "p",
                        "table_id": "tbl_a",
                        "table": "RAW.PINGS",
                        "resolves_to": [],
                    },
                    {
                        "alias": "z",
                        "table_id": "tbl_z",
                        "table": "work.W9",
                        "resolves_to": [],
                    },
                ]
            )
        },
    }

    def resolve(logic, inp="ds:ODS.X"):
        return js(
            f"C.resolveExpression(data, data.statements.s, "
            f"{json.dumps(logic)}, {json.dumps(inp)})",
            data,
        )

    one = resolve("sum(g.AMT)")
    assert one["text"] == "sum(RAW.PINGS.AMT)" and not one["flagged"]
    real = resolve("p.AMT")
    assert real["text"] == "RAW.PINGS.AMT" and not real["flagged"]
    empty = resolve("z.AMT")
    assert empty["text"] == "work.W9.AMT"
    assert empty["flagged"] and empty["notes"][0]["reason"] == "no_sources"
    lines = js("C.aliasLines(data, data.statements.s).map(l => l.text)", data)
    assert lines == [
        "g = work.W1 · table sources: RAW.PINGS",
        "p = RAW.PINGS",
        "z = work.W9 · not traced to a real table",
    ]


def test_a_flag_names_its_hop_by_columns_and_job_not_by_id(js):
    specs = [("J", "B.T", {"X": [_copy("A.S", "X")]})]
    events = _events(specs)
    events[0]["outputs"][0]["facets"]["wraith_dataset"] = {
        "flag_ids": [],
        "flags": [
            {"id": "f1", "ref": "step:job_1#2", "reason": "libref_alias"}
        ],
        "fields": {"X": {"evidence": [], "flag_ids": ["f1"]}},
    }
    data = build_viewer_data(events)
    flags = js(
        "C.hopFlags(data, C.graph(data, state).hops[0])",
        data,
        _state(["B.T.X"]),
    )
    assert [f["where"] for f in flags] == ["A.S.X → B.T.X (J)"]
    assert "job_1" not in flags[0]["where"]


def test_field_paths_group_per_hop_on_fan_in(js):
    specs = [
        (
            "J1",
            "B.T",
            {"TOTAL": [_copy("A.S", "P"), _copy("A.S", "Q")]},
        ),
        ("J2", "B.T", {"TOTAL": [_copy("A.R", "Z")]}),
    ]
    data = build_viewer_data(_events(specs))
    groups = js('C.fieldPaths(data, {ds: "ds:B.T", col: "TOTAL"})', data)
    assert [(g["jobName"], len(g["paths"]), g["fanIn"]) for g in groups] == [
        ("J1", 2, True),
        ("J2", 1, False),
    ]


# ----------------------------------------------------------- parallel jobs


def test_parallel_jobs_share_one_column_edge_and_one_table_link(js):
    specs = [
        ("JOB_A", "B.T", {"X": [_copy("A.S", "X")]}),
        ("JOB_B", "B.T", {"X": [_copy("A.S", "X")]}),
        ("JOB_C", "B.T", {"X": [_copy("A.S", "X")]}),
    ]
    data = build_viewer_data(_events(specs))
    g = js("C.graph(data, state)", data, _state(["B.T.X"]))
    (edge,) = g["edges"]
    assert edge["jobs"] == ["job:JOB_A", "job:JOB_B", "job:JOB_C"]
    assert len(edge["hops"]) == 3
    t = js("C.graph(data, state)", data, _state(["B.T"], depth=1))
    (link,) = t["tableLinks"]
    assert link["jobs"] == ["job:JOB_A", "job:JOB_B", "job:JOB_C"]


def test_the_table_view_lists_every_parallel_job(js):
    specs = [
        ("JOB_A", "B.T", {"X": [_copy("A.S", "X")]}),
        ("JOB_B", "B.T", {"X": [_copy("A.S", "X")]}),
    ]
    data = build_viewer_data(_events(specs))
    rows = js(
        "C.linkRows(data, C.graph(data, state))", data, _state(["B.T.X"])
    )
    assert sorted(r["job"] for r in rows) == ["JOB_A", "JOB_B"]
    assert rows[0]["from"] == "A.S.X" and rows[0]["to"] == "B.T.X"
    csv = js(f"C.toCsv({json.dumps(rows)})")
    assert csv.splitlines()[0] == "from,to,job,kind,step,statement,reason"


# -------------------------------------------------------------------- hash


FULL = {
    "tokens": ["L.T1.ID", "FL_BUS", "J2"],
    "dir": "down",
    "depth": 5,
    "x": [{"side": "up", "ds": "ds:L.T1"}, {"side": "down", "ds": "ds:L.T2"}],
    "open": ["ds:L.T1"],
    "pin": True,
    "sel": {"ds": "ds:L.T1", "col": "ID"},
    "hop": None,
    "job": None,
    "view": "table",
}


def test_hash_round_trips_every_key(js):
    h = js("C.formatHash(state)", None, FULL)
    assert h == (
        "#q=L.T1.ID,FL_BUS,J2&dir=down&depth=5&x=up:L.T1,down:L.T2"
        "&open=L.T1&pin=1&sel=L.T1.ID&view=table"
    )
    assert js(f"C.parseHash({json.dumps(h)})") == FULL


def test_hash_omits_defaults_and_all_is_a_depth(js):
    assert js('C.formatHash(C.parseHash(""))') == ""
    assert js('C.parseHash("")')["depth"] == 3
    assert js('C.parseHash("#depth=all")')["depth"] == "all"
    assert js('C.parseHash("#depth=99&dir=sideways")')["depth"] == 5
    assert js('C.parseHash("#depth=99&dir=sideways")')["dir"] == "both"
    assert js('C.formatHash({tokens: ["A"], depth: 3, dir: "both"})') == "#q=A"


def test_sel_hop_and_job_are_mutually_exclusive(js):
    parsed = js('C.parseHash("#sel=A.T.C&hop=x&job=J")')
    assert parsed["sel"] == {"ds": "ds:A.T", "col": "C"}
    assert parsed["hop"] is None and parsed["job"] is None
    only_job = js('C.parseHash("#job=J1")')
    assert only_job["job"] == "job:J1"
    both = {"tokens": [], "sel": FULL["sel"], "hop": "h", "job": "job:J"}
    assert js("C.formatHash(state)", None, both) == "#sel=L.T1.ID"
    patched = js(
        'C.update(state, {job: "job:Z"})',
        None,
        {"sel": FULL["sel"], "hop": None, "job": None},
    )
    assert patched["sel"] is None and patched["job"] == "job:Z"


def test_a_hop_id_survives_the_hash(js, bus):
    hop = _bus_hop(js, bus, "ODS.JOURNEY.DISTANCE_KM", "LATITUDE")
    state = {"tokens": ["ODS.JOURNEY.DISTANCE_KM"], "hop": hop["id"]}
    h = js("C.formatHash(state)", None, state)
    assert js(f"C.parseHash({json.dumps(h)}).hop") == hop["id"]
    parsed = js(f"C.parseHopId({json.dumps(hop['id'])})")
    assert parsed["to"] == {"ds": "ds:ODS.JOURNEY", "col": "DISTANCE_KM"}
    assert parsed["from"] == {"ds": "ds:STG.VEHICLE_PINGS", "col": "LATITUDE"}
    assert parsed["job"] == hop["job"]


def test_generated_work_table_names_round_trip_without_a_tilde(js):
    state = {"tokens": ["WORK.A~1.X", "B,C", "D&E"], "x": []}
    h = js("C.formatHash(state)", None, state)
    assert h.count("~") == 1 and "," in h
    assert js(f"C.parseHash({json.dumps(h)}).tokens") == state["tokens"]


def test_v1_links_migrate_to_tokens(js):
    focus = js('C.parseHash("#focus=ds:ODS.A&depth=2&dir=down")')
    assert focus["tokens"] == ["ODS.A"]
    assert (focus["depth"], focus["dir"]) == (2, "down")
    col = js('C.parseHash("#focus=ds:ODS.A&col=A_ID&depth=1")')
    assert col["tokens"] == ["ODS.A.A_ID"]
    keyed = js(
        'C.parseHash("#focus=ds:ODS.A&col=ds:ODS.A%7CA_ID&col=ds:RAW.A%7CX")'
    )
    assert keyed["tokens"] == ["ODS.A.A_ID", "RAW.A.X"]
    job = js('C.parseHash("#focus=job:BUILD")')
    assert job["tokens"] == ["BUILD"]


def test_prototype_hops_key_is_ignored(js):
    parsed = js('C.parseHash("#q=A&hops=4")')
    assert parsed["tokens"] == ["A"] and parsed["depth"] == 3
    assert "hops" not in parsed


# ------------------------------------------------------------ review fixes


def test_the_twelve_cap_spans_a_kinds_main_and_contains_groups(js):
    specs = [
        (f"J{i:02}", f"LIB.T{i:02}", {"X": [_copy("RAW.A", "X")]})
        for i in range(13)
    ] + [
        (f"K{i:02}", f"XLIB.T{i:02}", {"X": [_copy("RAW.A", "X")]})
        for i in range(13)
    ]
    data = build_viewer_data(_events(specs))
    res = js('C.search(data, "LIB.T")', data)
    tables = [g for g in res["groups"] if g["kind"] == "table"]
    assert sum(len(g["items"]) for g in tables) == 12
    assert sum(g["more"] for g in tables) == 26 - 12
    assert all(i["rank"] <= 1 for i in tables[0]["items"])


def test_enter_and_paste_resolve_the_same_names(js):
    specs = [("J", "MART.DELAY", {"DELAY": [_copy("RAW.A", "X")]})]
    data = build_viewer_data(_events(specs))
    enter = js('C.enterCommit(data, "DELAY")', data)
    pasted = js('C.parsePaste(data, "DELAY")', data)[0]
    assert enter["kind"] == pasted["token"]["kind"] == "table"
    assert pasted["text"] == enter["text"] == "MART.DELAY"


def test_a_resolves_to_dataset_id_never_leaks_as_a_raw_id(js):
    stmt = _stmt(
        [
            {
                "alias": "g",
                "table_id": "tbl_w",
                "table": "work.W1",
                "resolves_to": ["ds:ODS.TRIP"],
            }
        ]
    )
    data = {"nodes": [], "edges": [], "statements": {"s": stmt}}
    lines = js("C.aliasLines(data, data.statements.s)[0].text", data)
    assert lines == "g = work.W1 · table sources: ODS.TRIP"
    got = js(
        'C.resolveExpression(data, data.statements.s, "g.A", "ds:X.Y").text',
        data,
    )
    assert got == "ODS.TRIP.A"


def test_identity_subtype_does_not_hide_a_non_copy_step(js):
    inp = {
        "ds": "ds:A.S",
        "field": "X",
        "job": "job:J",
        "subtype": "IDENTITY",
        "statement_id": "s",
        "no_statement_reason": None,
        "hop_statements": [{"statement_id": "s"}, {"statement_id": "s"}],
        "path": [
            {"step": "Load", "logic": "X"},
            {"step": "Calc", "logic": "X * 2"},
        ],
    }
    frm = {"ds": "ds:A.S", "col": "X"}
    to = {"ds": "ds:B.T", "col": "X"}
    cls = js(
        f"C.classifyInput(data, {json.dumps(frm)}, {json.dumps(to)}, "
        f"{json.dumps(inp)})"
    )
    assert cls["kind"] == "logic"
    assert cls["headline"]["step"] == "Calc"
    inp["path"][1]["logic"] = ""
    cls = js(
        f"C.classifyInput(data, {json.dumps(frm)}, {json.dumps(to)}, "
        f"{json.dumps(inp)})"
    )
    assert cls["kind"] == "copy"


def test_edges_stay_apart_when_names_contain_the_old_separator(js):
    specs = [
        ("J1", "L.D", {"E": [_copy("L.A", "B>L.C")]}),
        ("J2", "L.C>L.D", {"E": [_copy("L.A", "B")]}),
    ]
    data = build_viewer_data(_events(specs))
    st = _state(["L.D.E", "L.C>L.D.E"], depth=1, dir="up")
    g = js("C.graph(data, state)", data, st)
    assert len(g["edges"]) == 2
    assert len(g["hops"]) == 2


def test_a_copy_hop_takes_its_statement_from_any_step_that_has_one(js, bus):
    st = _state(["MART.DIM_DAY_TYPE.DAY_TYPE"], dir="up", depth=1)
    g = js("C.graph(data, state)", bus, st)
    (hop,) = [h for h in g["hops"] if h["job"] == "job:MART_DIM_DAY_TYPE"]
    assert hop["kind"] == "copy"
    assert hop["gap"] is None
    assert hop["statementId"] in bus["statements"]
    assert hop["headline"]["step"] == "Load MART.DIM_DAY_TYPE"


def _classify(js, path, hop_statements, statement_id=None):
    inp = {
        "path": [{"step": s, "logic": lg} for s, lg in path],
        "hop_statements": hop_statements,
        "statement_id": statement_id,
        "no_statement_reason": None,
    }
    expr = (
        "C.classifyInput(null,{ds:'ds:A',col:'X'},"
        f"{{ds:'ds:B',col:'X'}},{json.dumps(inp)})"
    )
    return js(expr)


def test_copy_hop_headline_is_the_step_whose_statement_is_chosen(js):
    got = _classify(
        js,
        [("one", "X"), ("two", "X")],
        [{"statement_id": "S1"}, {"statement_id": "S2"}],
        statement_id="S2",
    )
    assert got["statementId"] == "S2"
    assert got["headline"]["step"] == "two"
    assert got["headline"]["statementId"] == got["statementId"]


def test_logic_hop_with_a_later_statement_is_not_a_gap(js):
    got = _classify(
        js,
        [("one", "x*2"), ("two", "X")],
        [{"no_statement_reason": "log_origin"}, {"statement_id": "S"}],
    )
    assert got["kind"] == "logic"
    assert got["headline"]["step"] == "one"
    assert got["statementId"] == "S"
    assert got["gap"] is None


def test_logic_hop_is_a_gap_only_when_no_step_has_a_statement(js):
    got = _classify(
        js,
        [("one", "x*2"), ("two", "X")],
        [
            {"no_statement_reason": "log_origin"},
            {"no_statement_reason": "no_code"},
        ],
    )
    assert got["statementId"] is None
    assert got["gap"]["reason"] == "log_origin"


def test_a_trail_says_what_a_person_confirmed_is_made(js):
    data = {
        "columns": {
            "ds:MART.A": {"c": {"confirmed_by_person": True, "inputs": []}}
        },
        "nodes": [],
        "gaps": {},
    }
    key = "{ds: 'ds:MART.A', col: 'c'}"
    assert js(f"C.stepBack(data, {key}).confirmed", data) is True
    assert js(f"C.trail(data, {key}).confirmed.length", data) == 1


def _merged_data():
    """L.T.X: many paths from L.S.A, one from L.S.B."""
    steps = [("one", "a + 1"), ("two", "a + 2")]
    events = _events(
        [("J", "L.T", {"X": [("L.S", "A", steps), ("L.S", "B", steps)]})]
    )
    fields = events[0]["outputs"][0]["facets"]["columnLineage"]["fields"]
    a = fields["X"]["inputFields"][0]["transformations"]
    a[0]["pathsMerged"] = True
    # One entry for each Statement of the last hop.
    a.append(dict(a[0]))
    return build_viewer_data(events)


def test_steps_on_many_paths_are_marked_and_not_counted_as_a_path(js):
    data = _merged_data()
    key = "{ds:'ds:L.T',col:'X'}"

    hops = js(f"C.stepBack(data,{key}).hops", data)
    (group,) = js(f"C.fieldPaths(data,{key})", data)
    counted = js(f"C.pathCount(C.fieldPaths(data,{key}))", data)

    assert {h["from"]["col"]: h["merged"] for h in hops} == {
        "A": True,
        "B": False,
    }
    assert [(p["from"]["col"], p["merged"]) for p in group["paths"]] == [
        ("A", True),
        ("A", True),
        ("B", False),
    ]
    assert group["inputs"] == 2
    assert counted == "1, and 1 source on many paths"


# --------------------------------------------------------------- job boxes


def _key_jobs():
    return json.loads((BUS / "expected_lineage.json").read_text())["jobs"]


def _bare(id_):
    return id_.split(":", 1)[1]


def _tables(ids):
    """Table names, without the raw files the answer key leaves out."""
    return sorted(_bare(i) for i in ids if not _bare(i).startswith("FILE"))


def _column(name):
    """A file's column by its name alone: the key calls the file by its
    fileref, the data by its path."""
    return "FILE." + name.rsplit(".", 1)[1] if name[:4] == "FILE" else name


def _name(key):
    return f"{_bare(key['ds'])}.{key['col']}"


def _graph(js, data, tokens, **kw):
    state = _state(tokens, depth="all", **kw)
    return js("C.graph(data, state, {cap: 1000})", data, state)


def _boxes(g):
    """Boxes by job name. A job is drawn once."""
    names = [_bare(b["job"]) for b in g["boxes"]]
    assert len(names) == len(set(names)), names
    return dict(zip(names, g["boxes"]))


def test_a_job_is_one_box_with_one_line_per_table(js, bus):
    g = _graph(js, bus, ["FL_BUS_DAILY"])
    boxes = _boxes(g)
    shown = {c["name"] for c in g["cards"]}
    key = _key_jobs()
    for job, box in boxes.items():
        reads = {t for t in key[job]["reads"] if t in shown}
        writes = {t for t in key[job]["writes"] if t in shown}
        assert _tables(box["reads"]) == sorted(reads), job
        assert _tables(box["writes"]) == sorted(writes), job
        assert box["rows"] == []
    assert sorted(map(_bare, boxes["STG_TRIPS"]["reads"])) == [
        "RAW.CALENDAR",
        "RAW.TRIPS",
        "STG.ROUTES",
    ]
    assert sorted(map(_bare, boxes["STG_TRIPS"]["writes"])) == [
        "STG.TRIPS",
        "STG.TRIP_REJECTS",
    ]
    assert len(boxes["MART_DIM_LINE"]["reads"]) == 2
    assert len(boxes["MART_DIM_LINE"]["writes"]) == 2
    stop = boxes["MART_DIM_STOP"]
    assert "ds:MART.DIM_STOP" in stop["reads"]
    assert stop["writes"] == ["ds:MART.DIM_STOP"]


def test_a_box_has_a_row_for_each_column_with_the_keys_sources(js, bus):
    key = _key_jobs()
    want = {}
    for job, spec in key.items():
        for col in spec["columns"]:
            if col["from"]:
                want.setdefault((job, col["to"]), set()).update(
                    map(_column, col["from"])
                )
    tokens = sorted({to for _, to in want})
    boxes = _boxes(_graph(js, bus, tokens))
    got = {}
    for job, box in boxes.items():
        assert box["reads"] == [] and box["writes"] == [], job
        for row in box["rows"]:
            if not row["sources"]:
                continue  # see test_a_column_with_no_source_has_a_row
            assert (job, _name(row["to"])) not in got
            got[job, _name(row["to"])] = {
                _column(_name(s["from"])) for s in row["sources"]
            }
    assert got == want


def test_two_jobs_that_load_the_same_thing_are_two_boxes(js):
    specs = [
        ("JOB_A", "B.T", {"X": [_copy("A.S", "X")]}),
        ("JOB_B", "B.T", {"X": [_copy("A.S", "X")]}),
    ]
    data = build_viewer_data(_events(specs))
    for tokens in (["B.T.X"], ["B.T"]):
        boxes = _boxes(_graph(js, data, tokens))
        assert sorted(boxes) == ["JOB_A", "JOB_B"], tokens
    assert boxes["JOB_A"]["reads"] == ["ds:A.S"]
    assert boxes["JOB_A"]["writes"] == ["ds:B.T"]


def test_a_column_written_by_two_hops_is_one_row_that_keeps_both(js):
    specs = [
        (
            "J",
            "B.T",
            {
                "Y": [
                    ("A.S", "P", [("First", "P + 1")]),
                    ("A.S", "Q", [("Second", "Q * 2")]),
                    ("A.S", "Y", []),
                ],
                "Z": [_copy("A.S", "Z")],
            },
        )
    ]
    data = build_viewer_data(_events(specs))
    g = _graph(js, data, ["B.T.Y", "B.T.Z"])
    y, z = _boxes(g)["J"]["rows"]
    assert (y["name"], z["name"]) == ("Y", "Z")
    ids = ["B.T.Y<A.S.P@J", "B.T.Y<A.S.Q@J", "B.T.Y<A.S.Y@J"]
    assert [s["hop"] for s in y["sources"]] == ids
    assert y["hop"] == ids[0]
    assert (y["step"], y["logic"], y["more"]) == ("First", "P + 1", 1)
    assert (z["step"], z["logic"], z["more"]) == ("", "copy", 0)


def test_a_table_written_with_no_row_keeps_its_table_lines(js):
    """A column search of one output must not lose the job's other one."""
    specs = [
        ("J", "B.T", {"X": [_copy("A.S", "X")]}),
        ("J", "B.U", {"X": [_copy("A.S", "X")]}),
    ]
    data = build_viewer_data(_events(specs))
    box = _boxes(_graph(js, data, ["B.T.X", "J"]))["J"]
    assert [_name(r["to"]) for r in box["rows"]] == ["B.T.X"]
    assert (box["reads"], box["writes"]) == (["ds:A.S"], ["ds:B.U"])


def test_a_gap_sits_on_its_row(js):
    cols = {c: [_copy("A.S", c)] for c in ("X", "Y")}
    data = build_viewer_data(_events([("J", "B.T", cols)]))
    fields = data["columns"]["ds:B.T"]
    fields["X"]["inputs"][0]["statement_id"] = "st1"
    fields["Y"]["inputs"][0]["no_statement_reason"] = "log_origin"
    x, y = _boxes(_graph(js, data, ["B.T.X", "B.T.Y"]))["J"]["rows"]
    assert x["gap"] is None
    assert "only in the run log" in y["gap"]["text"]


def test_every_job_that_reads_or_writes_a_shown_table_is_drawn(js, bus):
    """A job that reads no table, or writes none, is a box all the same."""
    g = _graph(js, bus, ["FL_BUS_DAILY"])
    boxes = _boxes(g)
    shown = {c["name"] for c in g["cards"]}
    want = {
        job
        for job, spec in _key_jobs().items()
        if shown & {*spec["reads"], *spec["writes"]}
    }
    assert set(boxes) == want
    date = boxes["MART_DIM_DATE"]
    assert (date["reads"], date["writes"]) == ([], ["ds:MART.DIM_DATE"])


def test_a_job_that_only_reads_keeps_its_line_in(js):
    data = build_viewer_data(
        _events([("J", "B.T", {"X": [_copy("A.S", "X")]})])
    )
    data["edges"] = [e for e in data["edges"] if e[0] != "job:J"]
    box = _boxes(_graph(js, data, ["J"]))["J"]
    assert (box["reads"], box["writes"]) == (["ds:A.S"], [])


def test_a_column_with_no_source_has_a_row(js, bus):
    """The bus key lists each column that no source column feeds."""
    key = _key_jobs()
    want = {
        (job, col["to"])
        for job, spec in key.items()
        for col in spec["columns"]
        if not col["from"]
    }
    # Each of these is a column that no card can show: the viewer data has
    # no such column, as the step is a Gap on the whole table.
    not_shown = {
        ("MART_ADHOC_COUNTS", "MART.DAY_RUNNING.LINE_NUMBER"),
        ("MART_ADHOC_NAMES", "MART.PICKED_STOPS.ATCO_CODE"),
        ("MART_LINE_LOAD_PROFILE", "MART.LINE_RUNNING.LINE_NUMBER"),
    }
    want -= not_shown
    boxes = _boxes(_graph(js, bus, sorted({to for _, to in want})))
    got = {
        (job, _name(row["to"])): row
        for job, box in boxes.items()
        for row in box["rows"]
        if not row["sources"]
    }
    assert set(got) == want
    for row in got.values():
        assert (row["hop"], row["logic"], row["gap"]) == (
            None,
            "no source column",
            None,
        )


def _made(*jobs):
    """Jobs that each write B.T, with X made in the job: no input."""
    data = build_viewer_data(
        _events([(job, "B.T", {"X": []}) for job in jobs])
    )
    fields = data["columns"].setdefault("ds:B.T", {})
    fields.setdefault("X", {"inputs": [], "gaps": [], "flags": []})
    return data


def test_a_column_of_two_writers_has_a_row_only_in_the_job_named(js):
    data = _made("JOB_A", "JOB_B")
    data["columns"]["ds:B.T"]["X"]["generated"] = True
    assert _graph(js, data, ["B.T.X"])["boxes"] == []
    data["columns"]["ds:B.T"]["X"]["made_in"] = ["job:JOB_B"]
    boxes = _boxes(_graph(js, data, ["B.T.X"]))
    assert list(boxes) == ["JOB_B"]
    assert [r["logic"] for r in boxes["JOB_B"]["rows"]] == ["no source column"]


@pytest.mark.parametrize(
    ("field", "reason"),
    [
        ({"gaps": ["gap1"], "generated": True}, "step not read"),
        ({"flags": ["flg1"], "generated": True}, "macro unresolved"),
        ({}, "Nothing is known behind this column"),
    ],
)
def test_an_unknown_source_never_reads_as_none(js, field, reason):
    data = _made("J")
    data["gaps"]["gap1"] = {"job": "job:J", "reason": "step_not_read"}
    data["flags"]["flg1"] = {
        "reason": "macro_unresolved",
        "severity": "error",
    }
    data["columns"]["ds:B.T"]["X"].update(field)
    (row,) = _boxes(_graph(js, data, ["B.T.X"]))["J"]["rows"]
    assert row["logic"] == "source not known"
    assert reason in row["gap"]["text"]


def test_a_row_shows_each_distinct_reason(js):
    ins = [("A.S", c, [("Load", c)]) for c in ("P", "Q", "R")]
    data = build_viewer_data(_events([("J", "B.T", {"Y": ins})]))
    field = data["columns"]["ds:B.T"]["Y"]
    for inp, why in zip(
        field["inputs"], ["log_origin", "no_code", "log_origin"]
    ):
        inp["no_statement_reason"] = why
    data["gaps"]["gap1"] = {"job": "job:J", "reason": "step_not_read"}
    field["gaps"] = ["gap1"]
    (row,) = _boxes(_graph(js, data, ["B.T.Y"]))["J"]["rows"]
    assert row["gap"]["texts"] == [
        "No Statement: this hop was found only in the run log",
        "No Statement: this step has no code",
        "Gap: step not read",
    ]


def test_the_table_view_lists_a_column_with_no_source(js):
    data = _made("J")
    data["gaps"]["gap1"] = {"job": "job:J", "reason": "step_not_read"}
    data["columns"]["ds:B.T"]["X"]["gaps"] = ["gap1"]
    rows = js(
        "C.linkRows(data, C.graph(data, state))", data, _state(["B.T.X"])
    )
    assert [(r["from"], r["to"], r["job"]) for r in rows] == [
        ("source not known", "B.T.X", "J")
    ]
    assert rows[0]["reason"] == "Gap: step not read"


@pytest.mark.parametrize(
    ("field", "notes"),
    [
        (
            {"gaps": ["gap1"]},
            ["Gap: step not read, the step could not be read"],
        ),
        ({"generated": True}, ["No source column: the job makes the value"]),
        ({}, []),
    ],
)
def test_the_column_drawer_says_why_there_is_no_source(js, field, notes):
    data = _made("J")
    data["gaps"]["gap1"] = {
        "job": "job:J",
        "reason": "step_not_read",
        "context": "the step could not be read",
    }
    data["columns"]["ds:B.T"]["X"].update(field)
    said = js('C.columnNotes(data, {ds: "ds:B.T", col: "X"})', data)
    assert said == notes
