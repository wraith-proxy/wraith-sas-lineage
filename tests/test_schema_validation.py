"""Builder output must satisfy schema/provenance.schema.json."""

import json
from pathlib import Path

from click.testing import CliRunner
from jsonschema import Draft202012Validator

from sas_lineage.parser.cli import main

_ROOT = Path(__file__).parents[1]
_BUS = _ROOT / "tests" / "fixtures" / "bus"
_SCHEMA = json.loads((_ROOT / "schema" / "provenance.schema.json").read_text())


def _parse(out: Path) -> dict:
    result = CliRunner().invoke(
        main,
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
    return json.loads((out / "p.json").read_text())


def test_bus_provenance_validates_against_schema(tmp_path: Path):
    data = _parse(tmp_path)
    errors = [
        f"{'/'.join(map(str, e.absolute_path))}: {e.message}"
        for e in Draft202012Validator(_SCHEMA).iter_errors(data)
    ]
    assert not errors, errors[:5]


def test_schema_rejects_an_unknown_enum_value(tmp_path: Path):
    data = _parse(tmp_path)
    data["tables"][0]["layer"] = "BRONZE"
    assert not Draft202012Validator(_SCHEMA).is_valid(data)


def _valid(data: dict) -> bool:
    return Draft202012Validator(_SCHEMA).is_valid(data)


def test_statements_and_the_hop_link_are_required(tmp_path: Path):
    data = _parse(tmp_path)
    without_list = {k: v for k, v in data.items() if k != "statements"}
    assert not _valid(without_list)
    data["lineage_chain"][0].pop("statement_id")
    assert not _valid(data)


def test_every_linked_statement_is_in_the_statements_table(tmp_path: Path):
    data = _parse(tmp_path)
    known = {s["id"] for s in data["statements"]}
    linked = {r["statement_id"] for r in data["lineage_chain"]} - {None}
    assert linked and linked <= known


def test_schema_rejects_a_statement_without_its_line_span(tmp_path: Path):
    data = _parse(tmp_path)
    del data["statements"][0]["location"]["end_line"]
    assert not _valid(data)


def test_schema_rejects_a_location_naming_no_place(tmp_path: Path):
    data = _parse(tmp_path)
    del data["statements"][0]["location"]["path"]
    assert not _valid(data)
