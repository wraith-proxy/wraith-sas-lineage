"""Build-time shaping of OpenLineage events into viewer data."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.viewer.cli import main
from sas_lineage.viewer.data import build_viewer_data


def _event(job, inputs, outputs):
    ds = [{"namespace": "sas://t", "name": n} for n in inputs]
    out = [{"namespace": "sas://t", "name": n} for n in outputs]
    return {
        "job": {"namespace": "sas://t", "name": job},
        "inputs": ds,
        "outputs": out,
    }


# RAW.A -> LOAD_A -> ODS.A -> BUILD -> MART.M <- BUILD ; RAW.B -> BUILD
EVENTS = [
    _event("LOAD_A", ["RAW.A"], ["ODS.A"]),
    _event("BUILD", ["ODS.A", "RAW.B"], ["MART.M"]),
]


def test_nodes_are_jobs_and_datasets_with_stable_ids():
    data = build_viewer_data(EVENTS)
    kinds = {n["id"]: n["kind"] for n in data["nodes"]}
    assert kinds == {
        "job:LOAD_A": "job",
        "job:BUILD": "job",
        "ds:RAW.A": "dataset",
        "ds:ODS.A": "dataset",
        "ds:RAW.B": "dataset",
        "ds:MART.M": "dataset",
    }


def test_edges_run_input_to_job_to_output():
    data = build_viewer_data(EVENTS)
    assert sorted(data["edges"]) == sorted(
        [
            ["ds:RAW.A", "job:LOAD_A"],
            ["job:LOAD_A", "ds:ODS.A"],
            ["ds:ODS.A", "job:BUILD"],
            ["ds:RAW.B", "job:BUILD"],
            ["job:BUILD", "ds:MART.M"],
        ]
    )


def test_search_index_lists_every_node_by_name():
    data = build_viewer_data(EVENTS)
    assert {"id": "ds:ODS.A", "name": "ODS.A", "kind": "dataset"} in data[
        "search"
    ]
    assert len(data["search"]) == 6
    names = [s["name"] for s in data["search"]]
    assert names == sorted(names)


def test_reach_gives_hop_distance_each_way():
    data = build_viewer_data(EVENTS)
    reach = data["reach"]["ds:ODS.A"]
    assert sorted(reach["up"]) == sorted([["job:LOAD_A", 1], ["ds:RAW.A", 2]])
    assert sorted(reach["down"]) == sorted(
        [["job:BUILD", 1], ["ds:MART.M", 2]]
    )


def test_reach_stops_at_max_depth():
    data = build_viewer_data(EVENTS, max_depth=1)
    assert data["reach"]["ds:ODS.A"]["down"] == [["job:BUILD", 1]]


def test_default_focus_is_the_best_connected_node():
    assert build_viewer_data(EVENTS)["default_focus"] == "ds:MART.M"


def test_cli_converts_the_pizza_events(tmp_path):
    from pathlib import Path

    from sas_lineage.openlineage.cli import main as sas_openlineage
    from sas_lineage.parser.cli import main as sas_parse

    pizza = Path(__file__).parents[1] / "fixtures" / "pizza"
    runner = CliRunner()
    p = tmp_path / "p.json"
    assert runner.invoke(
        sas_parse,
        [
            "--code-dir", str(pizza / "jobs"),
            "--log-dir", str(pizza / "logs"),
            "--estate", "pizza",
            "--output", str(p),
            "--report", str(tmp_path / "r.json"),
        ],
    ).exit_code == 0  # fmt: skip
    ol = tmp_path / "ol.json"
    assert runner.invoke(
        sas_openlineage, ["--input", str(p), "--output", str(ol)]
    ).exit_code == 0  # fmt: skip
    out = tmp_path / "viewer-data.json"
    result = runner.invoke(main, ["--input", str(ol), "--output", str(out)])
    assert result.exit_code == 0, result.output
    data = json.loads(out.read_text())
    jobs = [n for n in data["nodes"] if n["kind"] == "job"]
    assert len(jobs) == 24
    assert any(
        n["name"] == "MART.ORDERS_BY_CUSTOMER_TOWN" for n in data["nodes"]
    )


def test_severity_by_reason():
    from sas_lineage.viewer.data import severity

    assert severity("macro_unresolved") == "error"
    assert severity("table_alias") == "info"
    assert severity("step_count_mismatch") == "warning"
    assert severity(None) == "warning"


def test_flags_land_on_nodes_and_field_facts_carry_inputs():
    events = [
        {
            "job": {
                "name": "J",
                "facets": {
                    "wraith_job": {
                        "flags": [
                            {
                                "id": "f1",
                                "ref": "job:x",
                                "reason": "macro_unresolved",
                            }
                        ]
                    }
                },
            },
            "inputs": [{"name": "A.T"}],
            "outputs": [
                {
                    "name": "B.T",
                    "facets": {
                        "wraith_dataset": {
                            "flag_ids": ["f3"],
                            "fields": {
                                "X": {
                                    "evidence": ["parsed_sql"],
                                    "flag_ids": [],
                                }
                            },
                        },
                        "columnLineage": {
                            "fields": {
                                "X": {
                                    "inputFields": [
                                        {
                                            "name": "A.T",
                                            "field": "Y",
                                            "transformations": [
                                                {
                                                    "type": "DIRECT",
                                                    "description": "S_1: a.Y -> T_2: X",  # noqa: E501
                                                }
                                            ],
                                        }
                                    ]
                                }
                            }
                        },
                    },
                }
            ],
        }
    ]
    data = build_viewer_data(events)
    nodes = {n["id"]: n for n in data["nodes"]}
    assert nodes["job:J"]["flag_ids"] == ["f1"]
    assert nodes["ds:B.T"]["flag_ids"] == ["f3"]
    assert data["flags"]["f1"]["severity"] == "error"
    assert data["flags"]["f3"]["reason"] is None
    x = data["columns"]["ds:B.T"]["X"]
    assert x["evidence"] == ["parsed_sql"]
    assert x["inputs"][0]["ds"] == "ds:A.T"
    assert x["inputs"][0]["path"] == [
        {"step": "S_1", "logic": "a.Y"},
        {"step": "T_2", "logic": "X"},
    ]
    assert "Y" in data["columns"]["ds:A.T"]


@pytest.fixture(scope="module")
def pizza_events(tmp_path_factory):
    from pathlib import Path

    from sas_lineage.openlineage.cli import main as sas_openlineage
    from sas_lineage.parser.cli import main as sas_parse

    tmp = tmp_path_factory.mktemp("pizza")
    pizza = Path(__file__).parents[1] / "fixtures" / "pizza"
    runner = CliRunner()
    parse = runner.invoke(
        sas_parse,
        [
            "--code-dir", str(pizza / "jobs"),
            "--log-dir", str(pizza / "logs"),
            "--estate", "pizza",
            "--output", str(tmp / "p.json"),
            "--report", str(tmp / "r.json"),
        ],
    )  # fmt: skip
    assert parse.exit_code == 0
    ol = runner.invoke(
        sas_openlineage,
        ["--input", str(tmp / "p.json"), "--output", str(tmp / "ol.json")],
    )
    assert ol.exit_code == 0
    return json.loads((tmp / "ol.json").read_text())


def test_every_pizza_flag_is_on_a_node_or_a_field(pizza_events):
    data = build_viewer_data(pizza_events)
    emitted = {
        f["id"]
        for e in pizza_events
        for f in e["job"]["facets"]["wraith_job"]["flags"]
    }
    assert emitted
    on_nodes = {i for n in data["nodes"] for i in n.get("flag_ids", [])}
    on_fields = {
        i
        for cols in data["columns"].values()
        for f in cols.values()
        for i in f["flags"]
    }
    assert emitted <= on_nodes | on_fields
    assert all(f["severity"] for f in data["flags"].values())


def test_pizza_mart_field_reaches_raw_through_every_hop(pizza_events):
    data = build_viewer_data(pizza_events)
    cols = data["columns"]
    assert any(ds.startswith("ds:RAW.") for ds in cols)
    sources, seen = set(), set()
    queue = [("ds:MART.FACT_ORDER_LINE", "DELIVERED_FLAG")]
    while queue:
        key = queue.pop()
        if key in seen:
            continue
        seen.add(key)
        inputs = cols[key[0]][key[1]]["inputs"]
        if not inputs:
            sources.add(key[0])
        for inp in inputs:
            assert inp["path"] and inp["path"][0]["logic"]
            queue.append((inp["ds"], inp["field"]))
    assert "ds:RAW.DELIVERIES" in {k[0] for k in seen}
    assert sources


def test_every_pizza_flag_keeps_its_reason(pizza_events):
    data = build_viewer_data(pizza_events)
    assert data["flags"]
    assert all(f["reason"] for f in data["flags"].values())


def test_dataset_flag_reason_and_severity_come_from_the_facet():
    events = [
        {
            "job": {"name": "J", "facets": {}},
            "inputs": [],
            "outputs": [
                {
                    "name": "B.T",
                    "facets": {
                        "wraith_dataset": {
                            "flag_ids": ["f3"],
                            "flags": [
                                {
                                    "id": "f3",
                                    "ref": "table:x",
                                    "reason": "macro_unresolved",
                                }
                            ],
                            "fields": {},
                        }
                    },
                }
            ],
        }
    ]
    flag = build_viewer_data(events)["flags"]["f3"]
    assert (flag["reason"], flag["severity"]) == (
        "macro_unresolved",
        "error",
    )
