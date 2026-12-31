"""sas-openlineage on the bus estate, scored against its answer key."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse
from tests import bus_misses

_ROOT = Path(__file__).parents[2]
_BUS = _ROOT / "tests" / "fixtures" / "bus"
_KEY = json.loads((_BUS / "expected_lineage.json").read_text())
# Read from `--code-dir` alone: the metadata-only job has no file to parse.
_JOBS = {n: j for n, j in _KEY["jobs"].items() if j["file"]}
_SCHEMA = json.loads(
    (_ROOT / "schema/openlineage/OpenLineage-2-0-2.json").read_text()
)
_FACET_SCHEMA = json.loads(
    (
        _ROOT / "schema/openlineage/ColumnLineageDatasetFacet-1-2-0.json"
    ).read_text()
)


@pytest.fixture(scope="module")
def run(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("bus")
    result = CliRunner().invoke(
        sas_parse,
        [
            "--code-dir",
            str(_BUS / "jobs"),
            "--log-dir",
            str(_BUS / "logs"),
            "--estate",
            "bus",
            "--output",
            str(out / "p.json"),
            "--report",
            str(out / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    return out


@pytest.fixture(scope="module")
def events(run) -> dict[str, dict]:
    out = run / "events"
    result = CliRunner().invoke(
        sas_openlineage,
        ["--input", str(run / "p.json"), "--output", str(out)],
    )
    assert result.exit_code == 0, result.output
    loaded = [json.loads(p.read_text()) for p in sorted(out.glob("*.json"))]
    return {e["job"]["name"]: e for e in loaded}


def _names(datasets) -> set[str]:
    return {d["name"].upper() for d in datasets}


def _persistent(tables) -> set[str]:
    return {t for t in tables if not t.startswith("FILE:")}


def test_one_job_event_per_job(events):
    assert sorted(events) == sorted(_JOBS)


def test_inputs_and_outputs_equal_the_keys_reads_and_writes(events):
    wrong = {}
    for name, event in events.items():
        sides = (
            ("inputs", "reads", bus_misses.reads(name)),
            ("outputs", "writes", bus_misses.writes(name)),
        )
        for field, side, missed in sides:
            expected = _persistent(_JOBS[name][side])
            found = _names(event[field])
            if diff := bus_misses.compare(found, expected, missed):
                wrong[name, side] = diff
    assert wrong == {}


def test_every_event_validates_against_the_published_schema(events):
    validator = Draft202012Validator(_SCHEMA)
    bad = {
        name: [e.message for e in validator.iter_errors(ev)]
        for name, ev in events.items()
        if not validator.is_valid(ev)
    }
    assert bad == {}
    assert all("run" not in ev for ev in events.values())


def test_names_are_sas_native_in_the_estate_namespace(events):
    event = events["RAW_LOAD_ROUTES"]
    assert (event["job"]["namespace"], event["job"]["name"]) == (
        "sas://bus",
        "RAW_LOAD_ROUTES",
    )
    assert {d["namespace"] for d in event["inputs"] + event["outputs"]} == {
        "sas://bus"
    }
    assert _names(event["outputs"]) == {"RAW.ROUTES"}


def test_no_work_table_is_a_dataset(events):
    datasets = [d for e in events.values() for d in e["inputs"] + e["outputs"]]
    assert [d["name"] for d in datasets if d["name"].startswith("WORK.")] == []


def test_event_time_is_the_build_time_without_a_metadata_run(run, events):
    generated = json.loads((run / "p.json").read_text())["meta"][
        "generated_at"
    ]
    assert {e["eventTime"] for e in events.values()} == {generated}


def test_metadata_run_extraction_time_wins(run, tmp_path):
    prov = json.loads((run / "p.json").read_text())
    prov["meta"]["metadata_run"] = {
        "run_id": "r1",
        "extracted_at": "2026-01-02T03:04:05+00:00",
    }
    src = tmp_path / "p.json"
    src.write_text(json.dumps(prov))
    out = tmp_path / "all.json"
    result = CliRunner().invoke(
        sas_openlineage, ["--input", str(src), "--output", str(out)]
    )
    assert result.exit_code == 0, result.output
    emitted = json.loads(out.read_text())
    assert len(emitted) == len(_JOBS)
    assert {e["eventTime"] for e in emitted} == {"2026-01-02T03:04:05+00:00"}


def test_job_without_table_edges_falls_back_to_the_metadata_table_sets(
    tmp_path,
):
    p = tmp_path / "p.json"
    result = CliRunner().invoke(
        sas_parse,
        [
            "--code-dir",
            str(_BUS / "jobs"),
            "--log-dir",
            str(_BUS / "logs"),
            "--metadata-run",
            str(next((_BUS / "metadata_run").iterdir())),
            "--estate",
            "bus",
            "--output",
            str(p),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    prov = json.loads(p.read_text())
    prov["table_lineage"] = []
    p.write_text(json.dumps(prov))
    out = tmp_path / "all.json"
    result = CliRunner().invoke(
        sas_openlineage, ["--input", str(p), "--output", str(out)]
    )
    assert result.exit_code == 0, result.output
    event = {e["job"]["name"]: e for e in json.loads(out.read_text())}[
        "RAW_LOAD_ROUTES"
    ]
    assert _names(event["inputs"]) == {"TTSRC.ROUTES"}
    assert _names(event["outputs"]) == {"RAW.ROUTES"}


def _facet_pairs(event) -> set[tuple[str, str]]:
    pairs = set()
    for out in event["outputs"]:
        facet = out.get("facets", {}).get("columnLineage", {})
        for field, body in facet.get("fields", {}).items():
            for src in body["inputFields"]:
                pairs.add(
                    (
                        f"{out['name']}.{field}".upper(),
                        f"{src['name']}.{src['field']}".upper(),
                    )
                )
    return pairs


def _transformations(events, job, out_col, src_col):
    for out in events[job]["outputs"]:
        field = out["facets"]["columnLineage"]["fields"].get(out_col)
        for src in (field or {}).get("inputFields", []):
            if src["field"] == src_col:
                return src["transformations"]
    raise AssertionError("no such inputField")


@pytest.mark.parametrize("job", list(_JOBS))
def test_column_lineage_facets_equal_the_keys_job_level_columns(job, events):
    expected = {
        (c["to"], src)
        for c in _JOBS[job]["columns"]
        for src in c["from"]
        if not src.startswith("FILE:")
    }
    found = {
        p for p in _facet_pairs(events[job]) if not p[1].startswith("FILE.")
    }
    assert bus_misses.compare(found, expected, bus_misses.hops(job)) == {}


def test_column_lineage_facets_validate_against_the_published_schema(events):
    registry = Registry().with_resources(
        [
            (_SCHEMA["$id"], Resource.from_contents(_SCHEMA)),
            (
                _FACET_SCHEMA["$id"],
                Resource.from_contents(_FACET_SCHEMA),
            ),
        ]
    )
    validator = Draft202012Validator(_FACET_SCHEMA, registry=registry)
    facets = [
        out["facets"]["columnLineage"]
        for ev in events.values()
        for out in ev["outputs"]
        if "columnLineage" in out.get("facets", {})
    ]
    assert facets
    assert [e.message for f in facets for e in validator.iter_errors(f)] == []
    assert {f["_schemaURL"] for f in facets} == {
        _FACET_SCHEMA["$id"] + "#/$defs/ColumnLineageDatasetFacet"
    }


def test_identity_only_for_pure_pass_through_columns(events):
    passthrough = _transformations(events, "STG_TRIPS", "TRIP_ID", "TRIP_ID")
    assert [(t["type"], t.get("subtype")) for t in passthrough] == [
        ("DIRECT", "IDENTITY")
    ]
    changed = _transformations(
        events, "STG_TRIPS", "TRIP_HEADSIGN", "TRIP_HEADSIGN"
    )
    assert [(t["type"], t.get("subtype")) for t in changed] == [
        ("DIRECT", None)
    ]
    assert "propcase(strip(t.TRIP_HEADSIGN))" in changed[0]["description"]


def _hop(job: str, target: str, source: str) -> dict:
    return {
        "id": f"lc_{target}",
        "hop_id": f"hop_{target}",
        "fed_by": [],
        "mart_column_id": target,
        "source_column_id": source,
        "chain_order": 1,
        "job_id": job,
        "step_name": "DATA_1",
        "step_type": "DATA",
        "transformation_logic": "X",
        "unmappable_reason": None,
        "evidence": "parsed_sql",
        "transform_type": None,
        "confirmed_by": [],
        "statement_id": None,
    }


def test_hand_written_job_has_inputs_and_outputs_from_its_column_chain():
    from sas_lineage.openlineage.events import build_job_events

    def table(tid: str, libref: str, name: str) -> dict:
        return {
            "id": tid,
            "libref": libref,
            "name": name,
            "is_intermediate": False,
        }

    prov = {
        "meta": {
            "estate": "t",
            "generated_at": "2026-01-01T00:00:00Z",
            "parser_version": "0",
        },
        "tables": [table("t_in", "SRC", "A"), table("t_out", "STG", "B")],
        "columns": [
            {"id": "c_in", "table_id": "t_in", "name": "X"},
            {"id": "c_out", "table_id": "t_out", "name": "X"},
        ],
        "jobs": [{"id": "j", "name": "J", "flow_id": None}],
        "statements": [],
        "lineage_chain": [_hop("j", "c_out", "c_in")],
        "table_lineage": [],
        "flags": [],
    }

    (event,) = build_job_events(prov)

    assert [d["name"] for d in event["inputs"]] == ["SRC.A"]
    assert [d["name"] for d in event["outputs"]] == ["STG.B"]
    assert "columnLineage" in event["outputs"][0]["facets"]
