"""Builder output must satisfy schema/provenance.schema.json."""

import json
from pathlib import Path

from click.testing import CliRunner
from jsonschema import Draft202012Validator

from sas_lineage.parser.cli import main

_ROOT = Path(__file__).parents[1]
_PIZZA = _ROOT / "tests" / "fixtures" / "pizza"
_SCHEMA = json.loads((_ROOT / "schema" / "provenance.schema.json").read_text())


def _parse(out: Path) -> dict:
    result = CliRunner().invoke(
        main,
        [
            "--code-dir",
            str(_PIZZA / "jobs"),
            "--log-dir",
            str(_PIZZA / "logs"),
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


def test_pizza_provenance_validates_against_schema(tmp_path: Path):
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
