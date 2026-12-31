"""wraith_job and wraith_dataset facets on the bus events."""

import json
from pathlib import Path

import pytest
import yaml
from click.testing import CliRunner
from jsonschema import Draft202012Validator

from sas_lineage.flag_refs import parse_ref
from sas_lineage.ids import flag_id
from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse

_ROOT = Path(__file__).parents[2]
_BUS = _ROOT / "tests" / "fixtures" / "bus"
_SITE = "https://www.thomaspeoples.com/gitea-repos/wraith-sas-lineage/"


@pytest.fixture(scope="module")
def prov(tmp_path_factory) -> dict:
    out = tmp_path_factory.mktemp("facets")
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
    job = events["MART_DIM_OPERATOR"]["job"]["facets"]["wraith_job"]
    ds = events["MART_DIM_OPERATOR"]["outputs"][0]["facets"]["wraith_dataset"]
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
    f = events["MART_DIM_OPERATOR"]["job"]["facets"]["wraith_job"]
    assert f["run_id"] == "01940b2e-3c5d-7a1f-8e62-4b7c9d0a2e15"
    assert f["estate"] == "bus"
    assert f["kind"] == "extraction"
    assert f["flow"] == "FL_BUS_DAILY"
    assert f["meta_id"] == "A5BUSCO1.BY00000K"
    assert f["triggers"] == [
        {
            "type": "dependency",
            "raw_text": "done(ODS_OPERATOR) AND done(RAW_LOAD_OPERATORS)",
        }
    ]
    assert f["parser_version"]


def test_dataset_facet_carries_table_meta_id(events):
    outs = events["MART_DIM_OPERATOR"]["outputs"]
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


# Flags on WORK hops, columns and tables: no dataset is emitted for WORK.
_WORK_ONLY_REASONS = {
    "unstitched_hop",
    "multi_writer_temp_column",
    "literal_only_temp_table",
    "unreached_temp_table",
}


def test_every_bus_flag_reaches_a_facet(prov, events):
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
    work = {t["id"] for t in prov["tables"] if t["is_intermediate"]}
    on_work = {c["id"] for c in prov["columns"] if c["table_id"] in work}
    on_work |= {
        hop["hop_id"]
        for hop in prov["lineage_chain"]
        if hop["mart_column_id"] in on_work
    }
    expected = {
        flag_id(f["ref_id"], f["reason"])
        for f in prov["flags"]
        if f["reason"] not in _WORK_ONLY_REASONS
        and not (
            f["reason"] == "hand_written_code"
            and parse_ref(f["ref_id"]).id in on_work
        )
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

    def row(order, src, hop, *fed_by):
        return {
            "fed_by": list(fed_by),
            "id": f"lc{order}",
            "mart_column_id": "out",
            "source_column_id": src,
            "chain_order": order,
            "job_id": "J",
            "step_name": f"S{order}",
            "transformation_logic": "x",
            "unmappable_reason": None,
            "hop_id": hop,
            "statement_id": None,
            "no_statement_reason": "no_code",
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
            row(
                1,
                "mid",
                hop_id("J", "out", "mid", 1),
                hop_id("J", "mid", "src", 0),
            ),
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


def _statements_facet(event: dict) -> dict | None:
    return event["job"]["facets"].get("wraith_statements")


def _transformations(events):
    return [
        t
        for e in events.values()
        for d in e["outputs"]
        for body in d["facets"]
        .get("columnLineage", {})
        .get("fields", {})
        .values()
        for src in body["inputFields"]
        for t in src["transformations"]
    ]


def test_statements_facet_holds_the_jobs_statements(prov, events):
    name = {t["id"]: f"{t['libref']}.{t['name']}" for t in prov["tables"]}
    for job in prov["jobs"]:
        facet = _statements_facet(events[job["name"]])
        want = [
            {
                k: v
                for k, v in s.items()
                if k not in ("job_id", "query_aliases")
            }
            | {"writes": [name[t] for t in s["writes"]]}
            for s in prov["statements"]
            if s["job_id"] == job["id"]
        ]
        if not want:
            assert facet is None
            continue
        assert facet["_schemaURL"] == _SITE + "schemas/wraith_statements.json"
        assert [
            {k: v for k, v in s.items() if k != "query_aliases"}
            for s in facet["statements"]
        ] == want
    assert any(_statements_facet(e) for e in events.values())


def test_query_aliases_name_their_tables_in_sas_terms(prov, events):
    name = {t["id"]: f"{t['libref']}.{t['name']}" for t in prov["tables"]}
    want = {
        s["id"]: [
            {
                **a,
                "table": name[a["table_id"]],
                "resolves_to": [name[t] for t in a["resolves_to"]],
            }
            for a in s["query_aliases"]
        ]
        for s in prov["statements"]
    }
    got = {
        s["id"]: s["query_aliases"]
        for e in events.values()
        for s in (_statements_facet(e) or {"statements": []})["statements"]
    }
    assert got == want
    assert any(a["table"] == "ODS.JOURNEY" for v in got.values() for a in v)


def test_resolves_to_holds_librefs_and_names(prov, events):
    aliases = [
        a
        for e in events.values()
        for s in (_statements_facet(e) or {"statements": []})["statements"]
        for a in s["query_aliases"]
    ]
    listed = [t for a in aliases for t in a["resolves_to"]]
    assert listed
    assert all(len(t.split(".")) == 2 for t in listed)
    (g,) = [a for a in aliases if a["alias"] == "g" and a["resolves_to"]]
    assert g["table"].upper() == "WORK.WQPGWEP6"
    assert sorted(g["resolves_to"]) == ["ODS.TRIP", "STG.VEHICLE_PINGS"]


def test_statements_facet_validates_against_its_schema(events):
    schema = _schema("wraith_statements")
    facets = [_statements_facet(e) for e in events.values()]
    facets = [f for f in facets if f]
    assert facets and schema["$id"] == facets[0]["_schemaURL"]
    validator = Draft202012Validator(schema)
    assert [e.message for f in facets for e in validator.iter_errors(f)] == []


def test_transformations_link_to_a_statement_of_their_job(prov, events):
    linked = 0
    for name, event in events.items():
        facet = _statements_facet(event) or {"statements": []}
        known = {s["id"] for s in facet["statements"]}
        for t in _transformations({name: event}):
            if "statementId" in t:
                linked += 1
                assert t["statementId"] in known
    assert linked


def test_a_transformation_without_a_statement_says_why_and_is_emitted(events):
    bare = [t for t in _transformations(events) if "statementId" not in t]
    assert bare and all(t["description"] for t in bare)
    assert {t["noStatementReason"] for t in bare} <= {
        "log_origin",
        "macro_unresolved",
        "no_code",
    }
    assert any(t["noStatementReason"] == "no_code" for t in bare)


def test_a_log_only_hop_still_reaches_openlineage(prov, events):
    (job,) = [j for j in prov["jobs"] if j["name"] == "STG_ROUTES"]
    logged = {
        s["id"]
        for s in prov["statements"]
        if s["job_id"] == job["id"] and s["location"]["kind"] == "log"
    }
    log_only = [
        h for h in prov["lineage_chain"] if h["statement_id"] in logged
    ]
    assert log_only and all(h["unmappable_reason"] is None for h in log_only)
    emitted = _transformations({"STG_ROUTES": events["STG_ROUTES"]})
    assert [t for t in emitted if t.get("statementId") in logged]


def test_a_hop_with_a_reason_and_one_with_a_statement_share_a_path():
    from sas_lineage.ids import hop_id
    from sas_lineage.openlineage.column_lineage import build_facets

    def row(order, src, target, hop, fed_by=(), **link):
        return {
            "fed_by": list(fed_by),
            "id": f"lc{order}",
            "mart_column_id": "out",
            "source_column_id": src,
            "chain_order": order,
            "job_id": "J",
            "step_name": f"S{order}",
            "transformation_logic": "x",
            "unmappable_reason": None,
            "hop_id": hop,
            **link,
        }

    prov = {
        "tables": [
            {"id": "t_in", "libref": "P", "name": "IN", "is_intermediate": 0},
            {"id": "t_w", "libref": "WORK", "name": "W", "is_intermediate": 1},
            {"id": "t_o", "libref": "P", "name": "OUT", "is_intermediate": 0},
        ],
        "columns": [
            {"id": "src", "table_id": "t_in", "name": "A"},
            {"id": "mid", "table_id": "t_w", "name": "A"},
            {"id": "out", "table_id": "t_o", "name": "A"},
        ],
        "lineage_chain": [
            row(
                1,
                "mid",
                "out",
                hop_id("J", "out", "mid"),
                fed_by=[hop_id("J", "mid", "src")],
                statement_id=None,
                no_statement_reason="macro_unresolved",
            ),
            row(
                2,
                "src",
                "mid",
                hop_id("J", "mid", "src"),
                statement_id="stmt_1",
                no_statement_reason=None,
            ),
        ],
    }

    fields = build_facets(prov, "ns", "p")["J"]["P.OUT"]["fields"]

    (t,) = fields["A"]["inputFields"][0]["transformations"]
    assert t["hopStatements"] == [
        {"step": "S2", "logic": "x", "statementId": "stmt_1"},
        {"step": "S1", "logic": "x", "noStatementReason": "macro_unresolved"},
    ]
    assert t["noStatementReason"] == "macro_unresolved"
    assert "statementId" not in t


def test_statement_text_stays_out_of_the_description(prov, events):
    texts = [s["text"] for s in prov["statements"]]
    descriptions = [t["description"] for t in _transformations(events)]
    assert texts and descriptions
    assert not [d for d in descriptions for s in texts if s in d]


def test_hop_statements_align_with_steps_and_terminal_id(events):
    for t in _transformations(events):
        hops = t["hopStatements"]
        assert t["description"] == " -> ".join(
            f"{h['step']}: {h['logic']}" for h in hops
        )
        last = hops[-1]
        assert t.get("statementId") == last.get("statementId")
        assert t.get("noStatementReason") == last.get("noStatementReason")
        said = {"step", "logic", "statementId", "noStatementReason"}
        said |= {"confirmedByPerson", "statementChain"}
        assert all(set(h) <= said for h in hops)
        assert all("step" in h and "logic" in h for h in hops)
        assert ("statementId" in t) != ("noStatementReason" in t)


def test_job_facet_lists_flow_names_and_fields_carry_ordinals(prov, events):
    job = events["ODS_TRIP"]["job"]["facets"]["wraith_job"]
    assert job["flow_names"] == ["FL_BUS_DAILY"]
    assert next(j for j in prov["jobs"] if j["name"] == "ODS_TRIP")[
        "flow_names"
    ] == ["FL_BUS_DAILY"]
    ordinals = [
        f["ordinal"]
        for d in _datasets(events)
        for f in d["facets"]["wraith_dataset"]["fields"].values()
        if "ordinal" in f
    ]
    assert ordinals and min(ordinals) == 1


def test_fields_carry_the_format_and_length_of_provenance(prov, events):
    facts = ("format", "format_evidence", "length", "length_evidence")
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in prov["tables"]}
    stated = {
        (tables[c["table_id"]], c["name"]): {k: c[k] for k in facts if k in c}
        for c in prov["columns"]
    }
    seen = {
        (d["name"], name): {k: f[k] for k in facts if k in f}
        for d in _datasets(events)
        for name, f in d["facets"]["wraith_dataset"]["fields"].items()
    }
    assert seen == {key: stated[key] for key in seen}
    assert any("format" in f for f in seen.values())
    # no stated format: no format keys, the length stays
    assert any("length" in f and "format" not in f for f in seen.values())
