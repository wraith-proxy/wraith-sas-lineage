"""The viewer's pure JS functions, run under node on real viewer data."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from sas_lineage.viewer.data import build_viewer_data

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None, reason="node not installed"
)

CORE = Path(__file__).parents[2] / "docs" / "viewer" / "viewer-core.js"


def _event(job, inputs, outputs):
    return {
        "job": {"name": job},
        "inputs": [{"name": n} for n in inputs],
        "outputs": [{"name": n} for n in outputs],
    }


DATA = build_viewer_data(
    [
        _event("LOAD_A", ["RAW.A"], ["ODS.A"]),
        _event("BUILD", ["ODS.A", "RAW.B"], ["MART.M"]),
        _event("PUBLISH", ["MART.M"], ["OUT.X", "OUT.Y"]),
    ]
)


def run(expr: str, state: dict | None = None):
    script = (
        f"const C=require({json.dumps(str(CORE))});"
        f"const data={json.dumps(DATA)};"
        f"const state={json.dumps(state)};"
        f"process.stdout.write(JSON.stringify({expr}));"
    )
    out = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True, check=True
    )
    return json.loads(out.stdout)


def test_hash_round_trips_focus_depth_and_direction():
    state = {
        "focus": "ds:ODS.A",
        "depth": 3,
        "dir": "down",
        "cols": ["ds:ODS.A|A_ID", "ds:RAW.A|X"],
    }
    h = run("C.formatHash(state)", state)
    assert run(f"C.parseHash({json.dumps(h)})") == state


def test_hash_defaults_and_clamps():
    assert run('C.parseHash("")') == {
        "focus": None,
        "depth": 2,
        "dir": "both",
        "cols": [],
    }
    parsed = run('C.parseHash("#focus=ds:X&depth=99&dir=sideways")')
    assert parsed == {
        "focus": "ds:X",
        "depth": 5,
        "dir": "both",
        "cols": [],
    }


def test_neighbourhood_respects_depth_and_direction():
    state = {"focus": "ds:ODS.A", "depth": 1, "dir": "both"}
    view = run("C.select(data, state)", state)
    assert sorted(n["id"] for n in view["nodes"]) == [
        "ds:ODS.A",
        "job:BUILD",
        "job:LOAD_A",
    ]
    state["dir"] = "down"
    view = run("C.select(data, state)", state)
    assert sorted(n["id"] for n in view["nodes"]) == [
        "ds:ODS.A",
        "job:BUILD",
    ]


def test_showing_n_of_m_and_more_counts():
    state = {"focus": "ds:ODS.A", "depth": 1, "dir": "down"}
    view = run("C.select(data, state)", state)
    # downstream of ODS.A: BUILD, MART.M, PUBLISH, OUT.X, OUT.Y
    assert (view["shown"], view["total"]) == (2, 6)
    assert view["more"] == {"job:BUILD": 1}


def test_edges_only_join_visible_nodes():
    state = {"focus": "ds:ODS.A", "depth": 1, "dir": "both"}
    view = run("C.select(data, state)", state)
    assert sorted(view["edges"]) == [
        ["ds:ODS.A", "job:BUILD"],
        ["job:LOAD_A", "ds:ODS.A"],
    ]


def test_rows_list_upstream_and_downstream_with_depth():
    state = {"focus": "ds:ODS.A", "depth": 2, "dir": "both"}
    rows = run("C.rows(data, state)", state)
    assert [(r["direction"], r["depth"], r["name"]) for r in rows] == [
        ("upstream", 1, "LOAD_A"),
        ("upstream", 2, "RAW.A"),
        ("downstream", 1, "BUILD"),
        ("downstream", 2, "MART.M"),
    ]


def test_csv_quotes_and_has_header():
    rows = [
        {"direction": "upstream", "depth": 1, "kind": "job", "name": 'a,"b"'}
    ]
    csv = run(f"C.toCsv({json.dumps(rows)})")
    assert csv == 'direction,depth,kind,name\r\nupstream,1,job,"a,""b"""\r\n'


def _facet_event():
    def field(ds, name, step):
        return {
            "inputFields": [
                {
                    "namespace": "n",
                    "name": ds,
                    "field": name,
                    "transformations": [
                        {
                            "type": "DIRECT",
                            "subtype": "IDENTITY",
                            "description": f"{step}: {name} -> T_1: ID",
                        }
                    ],
                }
            ]
        }

    def out(name, src, step, evidence, flags=()):
        return {
            "name": name,
            "facets": {
                "columnLineage": {"fields": {"ID": field(src, "ID", step)}},
                "wraith_dataset": {
                    "flag_ids": [],
                    "fields": {
                        "ID": {"evidence": evidence, "flag_ids": list(flags)}
                    },
                },
            },
        }

    return [
        {
            "job": {"name": "J1", "facets": {"wraith_job": {"flags": []}}},
            "inputs": [{"name": "RAW.A"}],
            "outputs": [out("ODS.A", "RAW.A", "S_1", ["metadata_query"])],
        },
        {
            "job": {
                "name": "J2",
                "facets": {
                    "wraith_job": {
                        "flags": [
                            {
                                "id": "f1",
                                "ref": "job:x",
                                "reason": "hand_written_code",
                            }
                        ]
                    }
                },
            },
            "inputs": [{"name": "ODS.A"}],
            "outputs": [
                out(
                    "MART.M",
                    "ODS.A",
                    "S_2",
                    ["parsed_sql", "log_confirmed"],
                    ["f2"],
                )
            ],
        },
    ]


FACETS = build_viewer_data(_facet_event())


def run_f(expr: str, state: dict | None = None):
    global DATA
    saved, DATA = DATA, FACETS
    try:
        return run(expr, state)
    finally:
        DATA = saved


def test_trace_walks_a_mart_field_back_to_raw_with_steps_and_logic():
    hops = run_f('C.trace(data, "ds:MART.M|ID")')
    assert [(h["from"]["ds"], h["to"]["ds"], h["job"]) for h in hops] == [
        ("ds:ODS.A", "ds:MART.M", "job:J2"),
        ("ds:RAW.A", "ds:ODS.A", "job:J1"),
    ]
    assert hops[0]["path"] == [
        {"step": "S_2", "logic": "ID"},
        {"step": "T_1", "logic": "ID"},
    ]
    assert hops[0]["evidence"] == ["log_confirmed", "parsed_sql"]
    assert hops[0]["flags"][0]["id"] == "f2"


def test_field_filter_is_case_insensitive_and_lists_evidence():
    rows = run_f('C.fieldRows(data, "ds:MART.M", "i")')
    assert [(r["name"], r["evidence"], r["traced"]) for r in rows] == [
        ("ID", "log_confirmed", True)
    ]
    assert run_f('C.fieldRows(data, "ds:MART.M", "zzz")') == []
    raw = run_f('C.fieldRows(data, "ds:RAW.A", "")')
    assert [(r["name"], r["traced"]) for r in raw] == [("ID", False)]


def test_path_edges_cover_job_hops_with_the_strongest_evidence():
    edges = run_f('C.pathEdges(C.trace(data, "ds:MART.M|ID"))')
    assert edges == {
        "ds:ODS.A|job:J2": "log_confirmed",
        "job:J2|ds:MART.M": "log_confirmed",
        "ds:RAW.A|job:J1": "metadata_query",
        "job:J1|ds:ODS.A": "metadata_query",
    }


def test_flag_counts_per_severity_include_field_flags():
    assert run_f('C.flagCounts(data, "job:J2")') == {
        "info": 0,
        "warning": 1,
        "error": 0,
    }
    assert run_f('C.flagCounts(data, "ds:MART.M")')["warning"] == 1
    assert run_f('C.flagCounts(data, "ds:RAW.A")') == {
        "info": 0,
        "warning": 0,
        "error": 0,
    }


def test_name_of_falls_back_for_ids_that_are_not_graph_nodes():
    assert run('C.nameOf(data, "ds:ODS.A")') == "ODS.A"
    assert run('C.nameOf(data, "ds:GONE.T")') == "GONE.T"


def test_known_cols_drops_keys_of_datasets_not_in_the_graph():
    cols = ["ds:ODS.A|A_ID", "ds:GONE.T|X", "junk"]
    got = run(f"C.knownCols(data, {json.dumps(cols)})")
    assert got == ["ds:ODS.A|A_ID"]
