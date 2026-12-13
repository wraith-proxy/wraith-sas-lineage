"""wraith_job and wraith_dataset facets on the pizza events."""

import json
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner
from jsonschema import Draft202012Validator

from sas_lineage.ids import flag_id
from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse

_ROOT = Path(__file__).parents[2]
_PIZZA = _ROOT / "tests" / "fixtures" / "pizza"
_SITE = "https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/"


@pytest.fixture(scope="module")
def prov(tmp_path_factory) -> dict:
    out = tmp_path_factory.mktemp("facets")
    result = CliRunner().invoke(
        sas_parse,
        [
            "--code-dir",
            str(_PIZZA / "jobs"),
            "--log-dir",
            str(_PIZZA / "logs"),
            "--metadata-run",
            str(next((_PIZZA / "metadata_run").iterdir())),
            "--estate",
            "pizza",
            "--output",
            str(out / "p.json"),
            "--report",
            str(out / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    return json.loads((out / "p.json").read_text())


@pytest.fixture(scope="module")
def events(prov, tmp_path_factory) -> dict[str, dict]:
    out = tmp_path_factory.mktemp("facets_out")
    (out / "p.json").write_text(json.dumps(prov))
    result = CliRunner().invoke(
        sas_openlineage,
        ["--input", str(out / "p.json"), "--output", str(out / "e.json")],
    )
    assert result.exit_code == 0, result.output
    loaded = json.loads((out / "e.json").read_text())
    return {e["job"]["name"]: e for e in loaded}


def _schema(name: str) -> dict:
    return json.loads((_ROOT / "docs/schemas" / f"{name}.json").read_text())


def _datasets(events):
    return [d for e in events.values() for d in e["inputs"] + e["outputs"]]


def test_schema_urls_are_served_from_the_docs_site(events):
    assert (
        yaml.safe_load(
            (_ROOT / "mkdocs.yml").read_text().replace("!!python/name:", "")
        )["site_url"]
        == _SITE
    )
    job = events["MART_DIM_CUSTOMER"]["job"]["facets"]["wraith_job"]
    ds = events["MART_DIM_CUSTOMER"]["outputs"][0]["facets"]["wraith_dataset"]
    assert job["_schemaURL"] == _SITE + "schemas/wraith_job.json"
    assert ds["_schemaURL"] == _SITE + "schemas/wraith_dataset.json"
    assert _schema("wraith_job")["$id"] == job["_schemaURL"]
    assert _schema("wraith_dataset")["$id"] == ds["_schemaURL"]


def test_every_facet_validates_against_its_schema(events):
    job_v = Draft202012Validator(_schema("wraith_job"))
    ds_v = Draft202012Validator(_schema("wraith_dataset"))
    errors = [
        e.message
        for ev in events.values()
        for e in job_v.iter_errors(ev["job"]["facets"]["wraith_job"])
    ] + [
        e.message
        for d in _datasets(events)
        for e in ds_v.iter_errors(d["facets"]["wraith_dataset"])
    ]
    assert errors == []


def test_job_facet_carries_run_estate_flow_triggers_and_meta_id(events):
    f = events["MART_DIM_CUSTOMER"]["job"]["facets"]["wraith_job"]
    assert f["run_id"] == "0193a5c0-7e2b-7c3d-9a41-5f6e8d2b1c07"
    assert f["estate"] == "pizza"
    assert f["kind"] == "extraction"
    assert f["flow"] == "FL_PIZZA_DAILY"
    assert f["meta_id"] == "A5PIZZA1.BY00000K"
    assert f["triggers"] == [
        {"type": "dependency", "raw_text": "done(ODS_CUSTOMER)"}
    ]
    assert f["parser_version"]


def test_dataset_facet_carries_table_meta_id(events):
    outs = events["MART_DIM_CUSTOMER"]["outputs"]
    metas = {d["facets"]["wraith_dataset"].get("meta_id") for d in outs}
    assert metas and None not in metas


def test_output_fields_carry_evidence(events):
    fields = [
        f
        for e in events.values()
        for d in e["outputs"]
        for f in d["facets"]["wraith_dataset"]["fields"].values()
    ]
    assert fields
    assert {"parsed_sql"} <= {ev for f in fields for ev in f["evidence"]}


def test_every_pizza_flag_reaches_a_facet(prov, events):
    reached = set()
    for ev in events.values():
        reached |= {
            f["id"] for f in ev["job"]["facets"]["wraith_job"]["flags"]
        }
        for d in ev["inputs"] + ev["outputs"]:
            ds = d["facets"]["wraith_dataset"]
            reached |= set(ds["flag_ids"])
            for f in ds["fields"].values():
                reached |= set(f["flag_ids"])
    expected = {
        flag_id(f["ref_id"], f["reason"])
        for f in prov["flags"]
        if f["reason"] != "unstitched_hop"
    }
    assert expected
    assert expected - reached == set()


def test_column_lineage_walk_follows_multi_writer_hop_ids():
    from sas_lineage.ids import hop_id
    from sas_lineage.openlineage.column_lineage import build_facets

    def table(i, libref, name, work):
        return {
            "id": i,
            "libref": libref,
            "name": name,
            "is_intermediate": work,
        }

    def row(order, src, hop):
        return {
            "id": f"lc{order}",
            "mart_column_id": "out",
            "source_column_id": src,
            "chain_order": order,
            "job_id": "J",
            "step_name": f"S{order}",
            "transformation_logic": "x",
            "unmappable_reason": None,
            "hop_id": hop,
        }

    prov = {
        "tables": [
            table("t_in", "P", "IN", False),
            table("t_w", "WORK", "W", True),
            table("t_out", "P", "OUT", False),
        ],
        "columns": [
            {"id": "src", "table_id": "t_in", "name": "A"},
            {"id": "mid", "table_id": "t_w", "name": "A"},
            {"id": "out", "table_id": "t_out", "name": "A"},
        ],
        "lineage_chain": [
            row(1, "mid", hop_id("J", "out", "mid", 1)),
            row(2, "src", hop_id("J", "mid", "src", 0)),
        ],
    }

    fields = build_facets(prov, "ns", "p")["J"]["P.OUT"]["fields"]

    assert [i["name"] for i in fields["A"]["inputFields"]] == ["P.IN"]


def test_dataset_facet_carries_the_reason_of_each_flag():
    from sas_lineage.openlineage.wraith_facets import (
        DatasetFacets,
        FlagRouter,
    )

    prov = {
        "tables": [{"id": "t1", "name": "T"}],
        "columns": [{"id": "c1", "table_id": "t1", "name": "X"}],
        "jobs": [],
        "lineage_chain": [],
        "flags": [
            {"ref_id": "table:t1", "reason": "unresolved_libref"},
            {"ref_id": "column:c1", "reason": "macro_unresolved"},
        ],
    }
    facet = DatasetFacets(prov, "j", FlagRouter(prov)).for_table("t1")
    assert {f["reason"] for f in facet["flags"]} == {
        "unresolved_libref",
        "macro_unresolved",
    }
    assert {f["id"] for f in facet["flags"]} == set(facet["flag_ids"]) | set(
        facet["fields"]["X"]["flag_ids"]
    )
