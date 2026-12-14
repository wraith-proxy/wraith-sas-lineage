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


def test_a_bus_copy_hop_is_a_plain_chip(js, bus):
    st = _state(["ODS.JOURNEY.JOURNEY_ID"], depth="all", dir="up")
    g = js("C.graph(data, state)", bus, st)
    copies = [h for h in g["hops"] if h["kind"] == "copy"]
    assert copies and all(h["more"] == 0 for h in copies)
    plain = [e for e in g["edges"] if e["plain"]]
    assert plain and all(e["chip"] for e in plain)


def test_a_hop_without_a_statement_is_a_gap_with_a_reason(js, bus):
    (one,) = [
        (ds, f, i)
        for ds, cols in bus["columns"].items()
        for f, v in cols.items()
        for i in v["inputs"]
        if i["no_statement_reason"] == "log_origin"
    ][:1]
    ds, col, inp = one
    frm = json.dumps({"ds": inp["ds"], "col": inp["field"]})
    to = json.dumps({"ds": ds, "col": col})
    cls = js(f"C.classifyInput(data, {frm}, {to}, {json.dumps(inp)})", bus)
    assert cls["gap"]["reason"] == "log_origin"
    assert cls["gap"]["text"].startswith("No Statement")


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


# ------------------------------------------------------ parallel job chips


def test_parallel_jobs_on_one_column_edge_share_one_chip(js):
    specs = [
        ("JOB_A", "B.T", {"X": [_copy("A.S", "X")]}),
        ("JOB_B", "B.T", {"X": [_copy("A.S", "X")]}),
        ("JOB_C", "B.T", {"X": [_copy("A.S", "X")]}),
    ]
    data = build_viewer_data(_events(specs))
    g = js("C.graph(data, state)", data, _state(["B.T.X"]))
    (edge,) = g["edges"]
    assert edge["chip"] == "JOB_A +2"
    assert edge["jobs"] == ["job:JOB_A", "job:JOB_B", "job:JOB_C"]
    assert edge["plain"] is True and len(edge["hops"]) == 3
    assert js('C.chipLabel(["job:Z"])') == "Z"
    t = js("C.graph(data, state)", data, _state(["B.T"], depth=1))
    (link,) = t["tableLinks"]
    assert link["chip"] == "JOB_A +2"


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
    assert hop["headline"]["step"] == "Keep each day type once"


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
