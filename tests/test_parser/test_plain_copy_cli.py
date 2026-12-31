"""A plain copy stays one in OpenLineage, though its logic is a statement."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.openlineage.cli import main as openlineage_main


def _subtypes(events: list, column: str) -> set[str | None]:
    """The subtype of each transformation that makes `column`."""
    return {
        transformation.get("subtype")
        for event in events
        for output in event["outputs"]
        for source in output["facets"]["columnLineage"]["fields"][column][
            "inputFields"
        ]
        for transformation in source["transformations"]
    }


@pytest.mark.parametrize(
    ("statements", "subtype"),
    [
        ("Q = P;", "IDENTITY"),
        ("a = P; Q = a;", "IDENTITY"),
        ("Q = P * 2;", None),
        # the value held by `P` is not the input column `P`
        ("P = P + 1; Q = P;", None),
    ],
)
def test_the_subtype_follows_the_value(
    tmp_path, parse_jobs, statements, subtype
):
    parse_jobs({"J": f"data STG.U; set RAW.R; {statements} run;"})
    out = tmp_path / "events.json"
    args = ["--input", str(tmp_path / "p.json"), "--output", str(out)]
    result = CliRunner().invoke(openlineage_main, args)
    assert result.exit_code == 0, result.output
    assert _subtypes(json.loads(out.read_text()), "Q") == {subtype}
