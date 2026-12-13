"""Acceptance: the pizza estate through the CLIs, scored against its key.

One run (sas-parse with code, logs, metadata run and the analyst's mapping
spec, then sas-openlineage) and every dimension of the answer key must
score 100%: job reads and writes, job-level column pairs (generated columns
included), flow dependencies and triggers, and the mapping-doc drift.
"""

import json
import re
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse

_PIZZA = Path(__file__).parent / "fixtures" / "pizza"
_KEY = json.loads((_PIZZA / "expected_lineage.json").read_text())
_RUN = next((_PIZZA / "metadata_run").iterdir())

# The key names a file by its logical name; the parser resolves the path
# the job reads (generate.py FILES, with &RUN_DATE. as the logs resolve it).
_FILE_PATHS = {
    "FILE:DELIVERIES": "/landing/pizza/deliveries/deliveries_20261212.csv",
    "FILE:POSTCODES": "/landing/pizza/reference/postcode_towns.csv",
}

_DRIFT_KIND = {
    "renamed source": "renamed source",
    "different rule": "different rule",
    "missing from doc": "parser_only",
    "planned, not built": "excel_only",
}


def _path(ref: str) -> str:
    """A key table or column ref, with a FILE: name as its resolved path."""
    for name, path in _FILE_PATHS.items():
        if ref == name or ref.startswith(name + "."):
            return "FILE." + path + ref[len(name) :]
    return ref


@pytest.fixture(scope="module")
def run(tmp_path_factory) -> dict:
    out = tmp_path_factory.mktemp("acceptance")
    parsed = CliRunner().invoke(
        sas_parse,
        [
            "--code-dir",
            str(_PIZZA / "jobs"),
            "--log-dir",
            str(_PIZZA / "logs"),
            "--metadata-run",
            str(_RUN),
            "--excel",
            str(_PIZZA / "pizza_mapping_spec.xlsx"),
            "--estate",
            "pizza",
            "--output",
            str(out / "p.json"),
            "--report",
            str(out / "r.json"),
        ],
    )
    assert parsed.exit_code == 0, parsed.output
    emitted = CliRunner().invoke(
        sas_openlineage,
        ["--input", str(out / "p.json"), "--output", str(out / "ol.json")],
    )
    assert emitted.exit_code == 0, emitted.output
    return {
        "events": {
            e["job"]["name"]: e
            for e in json.loads((out / "ol.json").read_text())
        },
        "reconciliation": json.loads((out / "p.json").read_text())[
            "reconciliation"
        ],
    }


def test_every_job_is_emitted(run):
    assert sorted(run["events"]) == sorted(_KEY["jobs"])


def test_reads_and_writes_per_job(run):
    wrong = {}
    for name, job in _KEY["jobs"].items():
        event = run["events"][name]
        found = {
            "reads": {d["name"] for d in event["inputs"]},
            "writes": {d["name"] for d in event["outputs"]},
        }
        expected = {
            side: {_path(t) for t in job[side]} for side in ("reads", "writes")
        }
        if found != expected:
            wrong[name] = {
                s: {
                    "missing": sorted(expected[s] - found[s]),
                    "extra": sorted(found[s] - expected[s]),
                }
                for s in expected
                if found[s] != expected[s]
            }
    assert wrong == {}


def _column_pairs(event) -> set[tuple[str, str]]:
    pairs = set()
    for out in event["outputs"]:
        fields = out["facets"].get("columnLineage", {}).get("fields", {})
        for column, body in fields.items():
            for src in body["inputFields"]:
                pairs.add(
                    (
                        f"{out['name']}.{column}",
                        f"{src['name']}.{src['field']}",
                    )
                )
    return pairs


def _output_columns(event) -> set[str]:
    return {
        f"{out['name']}.{column}"
        for out in event["outputs"]
        for column in out["facets"]["wraith_dataset"]["fields"]
    }


def test_job_level_column_pairs(run):
    wrong = {}
    for name, job in _KEY["jobs"].items():
        expected = {
            (c["to"], _path(src)) for c in job["columns"] for src in c["from"]
        }
        found = _column_pairs(run["events"][name])
        if found != expected:
            wrong[name] = {
                "missing": sorted(expected - found),
                "extra": sorted(found - expected),
            }
    assert wrong == {}


def test_generated_columns_are_written_columns_with_no_source(run):
    wrong = {}
    for name, job in _KEY["jobs"].items():
        expected = {c["to"] for c in job["columns"]}
        found = _output_columns(run["events"][name])
        if found != expected:
            wrong[name] = {
                "missing": sorted(expected - found),
                "extra": sorted(found - expected),
            }
    assert wrong == {}


def _predecessors(triggers: list[dict]) -> list[str]:
    return sorted(
        name
        for t in triggers
        for name in re.findall(r"done\((\w+)\)", t["raw_text"])
    )


def test_flow_dependencies_and_triggers(run):
    wrong = {}
    for name, job in _KEY["jobs"].items():
        facet = run["events"][name]["job"]["facets"]["wraith_job"]
        found = (
            facet["flow"],
            _predecessors(facet["triggers"]),
            [(t["type"], t["raw_text"]) for t in facet["triggers"]],
        )
        expected = (
            _KEY["flow"]["name"],
            sorted(_KEY["flow"]["dependencies"][name]),
            [(job["trigger"]["type"], job["trigger"]["text"])],
        )
        if found != expected:
            wrong[name] = {"found": found, "expected": expected}
    assert wrong == {}


def test_mapping_doc_drift_is_exactly_the_keys_four(run):
    rec = run["reconciliation"]
    found = set()
    for entry in rec["mismatches"]:
        target, kind, _ = entry.split(": ", 2)
        found.add((target, kind))
    for bucket in ("parser_only", "excel_only"):
        found |= {(e.split(":", 1)[0], bucket) for e in rec[bucket]}
    expected = {
        (d["target"], _DRIFT_KIND[d["kind"]])
        for d in _KEY["mapping_doc_drift"]
    }
    assert len(_KEY["mapping_doc_drift"]) == 4
    assert found == expected


def test_metadata_only_run_resolves_every_libref(tmp_path):
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        sas_parse,
        [
            "--metadata-run",
            str(_RUN),
            "--estate",
            "pizza",
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    flags = json.loads(out.read_text())["flags"]
    assert [f for f in flags if f["reason"] == "unresolved_libref"] == []
