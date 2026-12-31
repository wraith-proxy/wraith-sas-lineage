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


def test_cli_converts_the_bus_events(tmp_path):
    from pathlib import Path

    from sas_lineage.openlineage.cli import main as sas_openlineage
    from sas_lineage.parser.cli import main as sas_parse

    bus = Path(__file__).parents[1] / "fixtures" / "bus"
    runner = CliRunner()
    p = tmp_path / "p.json"
    assert runner.invoke(
        sas_parse,
        [
            "--code-dir", str(bus / "jobs"),
            "--log-dir", str(bus / "logs"),
            "--estate", "bus",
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
    key = json.loads((bus / "expected_lineage.json").read_text())
    assert len(jobs) == sum(1 for j in key["jobs"].values() if j["file"])
    assert any(
        n["name"] == "MART.LINE_PUNCTUALITY_DAILY" for n in data["nodes"]
    )


def test_severity_by_reason():
    from sas_lineage.viewer.data import severity

    assert severity("macro_unresolved") == "error"
    assert severity("libref_alias") == "info"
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
                                                    "hopStatements": [
                                                        {
                                                            "step": "S_1",
                                                            "logic": "a.Y",
                                                        },
                                                        {
                                                            "step": "T_2",
                                                            "logic": "X",
                                                        },
                                                    ],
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
def bus_events(tmp_path_factory):
    from pathlib import Path

    from sas_lineage.openlineage.cli import main as sas_openlineage
    from sas_lineage.parser.cli import main as sas_parse

    tmp = tmp_path_factory.mktemp("bus")
    bus = Path(__file__).parents[1] / "fixtures" / "bus"
    runner = CliRunner()
    parse = runner.invoke(
        sas_parse,
        [
            "--code-dir", str(bus / "jobs"),
            "--log-dir", str(bus / "logs"),
            "--estate", "bus",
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


def test_every_bus_flag_is_on_a_node_or_a_field(bus_events):
    data = build_viewer_data(bus_events)
    emitted = {
        f["id"]
        for e in bus_events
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


def test_bus_mart_field_reaches_raw_through_every_hop(bus_events):
    data = build_viewer_data(bus_events)
    cols = data["columns"]
    assert any(ds.startswith("ds:RAW.") for ds in cols)
    sources, seen = set(), set()
    queue = [("ds:MART.FACT_JOURNEY", "DELAY_MINS")]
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
    assert "ds:RAW.VEHICLE_ACTIVITY" in {k[0] for k in seen}
    assert sources


def test_every_bus_flag_keeps_its_reason(bus_events):
    data = build_viewer_data(bus_events)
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


def _linked_event(statement_id, reason=None):
    transformation = {"type": "DIRECT", "description": "S_1: a.Y"}
    if statement_id:
        transformation["statementId"] = statement_id
        transformation["hopStatements"] = [
            {"step": "S_1", "logic": "a.Y", "statementId": statement_id}
        ]
    if reason:
        transformation["noStatementReason"] = reason
        transformation["hopStatements"] = [
            {"step": "S_1", "logic": "a.Y", "noStatementReason": reason}
        ]
    return {
        "job": {
            "name": "J",
            "facets": {
                "wraith_statements": {
                    "statements": [
                        {
                            "id": "stmt_1",
                            "text": "data B.T; set A.T; run;",
                            "location": {
                                "kind": "file",
                                "path": "J.sas",
                                "start_line": 3,
                                "end_line": 3,
                            },
                            "query_aliases": [],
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
                    "columnLineage": {
                        "fields": {
                            "X": {
                                "inputFields": [
                                    {
                                        "name": "A.T",
                                        "field": "Y",
                                        "transformations": [transformation],
                                    }
                                ]
                            }
                        }
                    }
                },
            }
        ],
    }


def test_statements_map_and_field_inputs_link_by_id():
    data = build_viewer_data([_linked_event("stmt_1")])
    assert data["statements"] == {
        "stmt_1": {
            "text": "data B.T; set A.T; run;",
            "location": {
                "kind": "file",
                "path": "J.sas",
                "start_line": 3,
                "end_line": 3,
            },
            "query_aliases": [],
        }
    }
    (inp,) = data["columns"]["ds:B.T"]["X"]["inputs"]
    assert inp["statement_id"] == "stmt_1"
    assert inp["hop_statements"] == [{"statement_id": "stmt_1"}]


def test_an_input_without_a_statement_carries_its_reason():
    data = build_viewer_data([_linked_event(None, "log_origin")])
    (inp,) = data["columns"]["ds:B.T"]["X"]["inputs"]
    assert inp["statement_id"] is None
    assert inp["no_statement_reason"] == "log_origin"
    assert inp["hop_statements"] == [{"no_statement_reason": "log_origin"}]


def test_an_input_with_a_statement_has_no_reason():
    data = build_viewer_data([_linked_event("stmt_1")])
    (inp,) = data["columns"]["ds:B.T"]["X"]["inputs"]
    assert inp["no_statement_reason"] is None


def test_an_input_without_a_statement_says_so_with_null():
    data = build_viewer_data([_linked_event(None)])
    (inp,) = data["columns"]["ds:B.T"]["X"]["inputs"]
    assert inp["statement_id"] is None
    assert inp["hop_statements"] == []


def test_bus_statements_reach_the_viewer_data(bus_events):
    data = build_viewer_data(bus_events)
    assert data["statements"]
    linked = {
        inp["statement_id"]
        for cols in data["columns"].values()
        for f in cols.values()
        for inp in f["inputs"]
        if inp["statement_id"]
    }
    assert linked and linked <= set(data["statements"])
    assert all(
        s["text"] and s["location"]["start_line"]
        for s in data["statements"].values()
    )
    inputs = [
        inp
        for cols in data["columns"].values()
        for f in cols.values()
        for inp in f["inputs"]
    ]
    assert all(
        bool(inp["statement_id"]) != bool(inp["no_statement_reason"])
        for inp in inputs
    )
    logged = {
        sid
        for sid, s in data["statements"].items()
        if s["location"]["kind"] == "log"
    }
    assert any(inp["statement_id"] in logged for inp in inputs)


def test_a_logic_containing_the_arrow_keeps_hops_aligned():
    event = _linked_event("stmt_1")
    (t,) = event["outputs"][0]["facets"]["columnLineage"]["fields"]["X"][
        "inputFields"
    ][0]["transformations"]
    t["description"] = "S_1: a -> b -> T_2: X"
    t["hopStatements"] = [
        {"step": "S_1", "logic": "a -> b", "statementId": "stmt_0"},
        {"step": "T_2", "logic": "X", "statementId": "stmt_1"},
    ]
    (inp,) = build_viewer_data([event])["columns"]["ds:B.T"]["X"]["inputs"]
    assert inp["path"] == [
        {"step": "S_1", "logic": "a -> b"},
        {"step": "T_2", "logic": "X"},
    ]
    assert inp["hop_statements"] == [
        {"statement_id": "stmt_0"},
        {"statement_id": "stmt_1"},
    ]


@pytest.fixture(scope="module")
def bus_meta_events(tmp_path_factory):
    from pathlib import Path

    from sas_lineage.openlineage.cli import main as sas_openlineage
    from sas_lineage.parser.cli import main as sas_parse

    tmp = tmp_path_factory.mktemp("bus-meta")
    bus = Path(__file__).parents[1] / "fixtures" / "bus"
    run = next((bus / "metadata_run").iterdir())
    runner = CliRunner()
    parse = runner.invoke(
        sas_parse,
        [
            "--code-dir", str(bus / "jobs"),
            "--log-dir", str(bus / "logs"),
            "--metadata-run", str(run),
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
    return json.loads((tmp / "ol.json").read_text())


def test_a_flow_lists_its_job_node_ids_sorted(bus_meta_events):
    flows = build_viewer_data(bus_meta_events)["flows"]
    assert list(flows) == sorted(flows)
    jobs = flows["FL_BUS_DAILY"]
    assert jobs == sorted(jobs)
    assert jobs and all(j.startswith("job:") for j in jobs)
    node_ids = {n["id"] for n in build_viewer_data(bus_meta_events)["nodes"]}
    assert set(jobs) <= node_ids
    assert "job:ODS_TRIP" in jobs


def test_without_a_flow_input_flows_is_empty(bus_events):
    assert build_viewer_data(bus_events)["flows"] == {}


def test_job_facet_carries_flow_names(bus_meta_events, bus_events):
    def names(events):
        return {
            e["job"]["name"]: e["job"]["facets"]["wraith_job"]["flow_names"]
            for e in events
        }

    assert names(bus_meta_events)["ODS_TRIP"] == ["FL_BUS_DAILY"]
    assert all(v == [] for v in names(bus_events).values())


def _metadata_order(libref, table):
    import xml.etree.ElementTree as ET
    from pathlib import Path

    xml = (
        Path(__file__).parents[1] / "fixtures/bus/metadata/tables.response.xml"
    )
    for el in ET.parse(xml).getroot().iter("PhysicalTable"):
        lib = el.find("TablePackage/SASLibrary").get("Libref")
        if (lib, el.get("SASTableName")) == (libref, table):
            return [c.get("SASColumnName") for c in el.iter("Column")]
    raise AssertionError(f"{libref}.{table} not in the fixture")


def test_metadata_table_fields_carry_document_order_ordinals(
    bus_meta_events,
):
    columns = build_viewer_data(bus_meta_events)["columns"]
    order = _metadata_order("RAW", "VEHICLE_ACTIVITY")
    fields = columns["ds:RAW.VEHICLE_ACTIVITY"]
    seen = {n: f["ordinal"] for n, f in fields.items()}
    assert seen and all(o is not None for o in seen.values())
    assert seen == {n: order.index(n) + 1 for n in seen}
    assert min(seen.values()) >= 1


def test_every_field_has_the_ordinal_key(bus_meta_events, bus_events):
    for events in (bus_meta_events, bus_events):
        columns = build_viewer_data(events)["columns"]
        fields = [f for ds in columns.values() for f in ds.values()]
        assert fields
        assert all("ordinal" in f for f in fields)
        assert all(f["ordinal"] is None or f["ordinal"] >= 1 for f in fields)


def test_tables_without_metadata_have_null_ordinals(bus_events):
    columns = build_viewer_data(bus_events)["columns"]
    assert all(
        f["ordinal"] is None for ds in columns.values() for f in ds.values()
    )


def test_input_only_fields_carry_the_key():
    events = [
        {
            **_event("J", ["RAW.A"], ["ODS.A"]),
            "outputs": [
                {
                    "namespace": "sas://t",
                    "name": "ODS.A",
                    "facets": {
                        "columnLineage": {
                            "fields": {
                                "X": {
                                    "inputFields": [
                                        {
                                            "namespace": "sas://t",
                                            "name": "RAW.A",
                                            "field": "Y",
                                            "transformations": [],
                                        }
                                    ]
                                }
                            }
                        }
                    },
                }
            ],
        }
    ]
    columns = build_viewer_data(events)["columns"]
    assert columns["ds:RAW.A"]["Y"]["ordinal"] is None
    assert columns["ds:ODS.A"]["X"]["ordinal"] is None
    assert columns["ds:RAW.A"]["Y"]["type"] is None


def test_a_source_only_table_gets_ordinals_from_its_input_facet(
    bus_meta_events,
):
    written = {
        o["name"] for e in bus_meta_events for o in e.get("outputs", [])
    }
    columns = build_viewer_data(bus_meta_events)["columns"]
    order = _metadata_order("TTSRC", "ROUTES")
    assert "TTSRC.ROUTES" not in written
    fields = columns["ds:TTSRC.ROUTES"]
    seen = {n: f["ordinal"] for n, f in fields.items()}
    assert seen and all(o is not None for o in seen.values())
    assert seen == {n: order.index(n) + 1 for n in seen}


def test_a_bus_hop_runs_two_logic_steps_for_the_more_count(bus_events):
    # Locks the fixture case for the v2 hop node's "+N more" rule (#87 Q3).
    data = build_viewer_data(bus_events)
    inputs = data["columns"]["ds:ODS.JOURNEY"]["DISTANCE_KM"]["inputs"]
    (inp,) = [i for i in inputs if i["field"] == "LATITUDE"]
    assert inp["ds"] == "ds:STG.VEHICLE_PINGS"
    logic = [s["logic"] for s in inp["path"]]
    assert any("HAVERSINE" in x for x in logic)
    assert any(x.startswith("sum(") for x in logic)
    assert len(inp["hop_statements"]) == len(inp["path"])


def test_metadata_fields_carry_their_sas_type(bus_meta_events):
    columns = build_viewer_data(bus_meta_events)["columns"]
    for ds in ("ds:RAW.VEHICLE_ACTIVITY", "ds:TTSRC.ROUTES"):
        types = {n: f["type"] for n, f in columns[ds].items()}
        assert types and set(types.values()) <= {"CHAR", "NUM"}


def test_every_field_has_the_type_key_and_unknown_is_null(
    bus_meta_events, bus_events
):
    for events in (bus_meta_events, bus_events):
        fields = [
            f
            for ds in build_viewer_data(events)["columns"].values()
            for f in ds.values()
        ]
        assert all("type" in f for f in fields)
        assert all(f["type"] in (None, "CHAR", "NUM") for f in fields)


def test_an_input_on_many_paths_says_so():
    event = _linked_event("stmt_1")
    (output,) = event["outputs"]
    fields = output["facets"]["columnLineage"]["fields"]
    (source,) = fields["X"]["inputFields"]
    source["transformations"][0]["pathsMerged"] = True

    (inp,) = build_viewer_data([event])["columns"]["ds:B.T"]["X"]["inputs"]

    assert inp["paths_merged"] is True


def test_an_input_on_listed_paths_has_no_mark():
    (inp,) = build_viewer_data([_linked_event("stmt_1")])["columns"]["ds:B.T"][
        "X"
    ]["inputs"]

    assert "paths_merged" not in inp


def test_a_column_made_in_a_job_says_which_job():
    made = {"evidence": [], "flag_ids": [], "generated": True}
    events = []
    for job, fields in (("JOB_A", {"X": made}), ("JOB_B", {})):
        event = _event(job, [], ["B.T"])
        facet = {"wraith_dataset": {"fields": fields}}
        event["outputs"][0]["facets"] = facet
        events.append(event)
    field = build_viewer_data(events)["columns"]["ds:B.T"]["X"]
    assert field["made_in"] == ["job:JOB_A"]
