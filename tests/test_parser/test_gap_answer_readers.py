"""Every output says which hop, or value made in a step, a person confirmed."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from click.testing import CliRunner
from openpyxl import load_workbook

from sas_lineage.openlineage.cli import main as openlineage
from sas_lineage.schema_mapper.cli import main as sas_map
from sas_lineage.trace import Tracer
from sas_lineage.trace_export.cli import main as sas_trace
from sas_lineage.viewer.cli import main as viewer_data
from tests.test_parser.test_gap_answers import (
    CODE,
    EVIDENCE,
    HOP,
    REGION,
    _answer,
    _document,
    _parse,
)
from tests.trace_score import read_trace

MADE = {"made_in_step": True, "line": EVIDENCE}


def _run(command, *args) -> None:
    result = CliRunner().invoke(command, [str(a) for a in args])
    assert result.exit_code == 0, result.output


def _outputs(folder: Path, hop: dict) -> dict:
    """The answered run as each reader writes it out."""
    _parse(folder, CODE, [_answer(folder, hops=[hop])])
    provenance = folder / "p.json"
    events = folder / "ol.json"
    _run(openlineage, "--input", provenance, "--output", events)
    _run(viewer_data, "--input", events, "--output", folder / "v.json")
    _run(
        sas_map,
        "--provenance",
        provenance,
        "--db",
        folder / "l.db",
        "--contracts-dir",
        folder / "contracts",
        "--gaps",
        folder / "gaps.json",
        "--diff",
        folder / "diff.json",
    )
    _run(
        sas_trace,
        "--provenance",
        provenance,
        "--output",
        folder / "t.xlsx",
        "--column",
        "MART.PRICE.region",
    )
    (event,) = json.loads(events.read_text())
    (price,) = [o for o in event["outputs"] if o["name"] == "MART.PRICE"]
    book = load_workbook(folder / "t.xlsx")
    sheets = [
        [dict(zip(s[0], row, strict=True)) for row in s[1:]]
        for s in (list(sheet.values) for sheet in book.worksheets)
    ]
    viewer = json.loads((folder / "v.json").read_text())
    return {
        "dataset": price["facets"]["wraith_dataset"]["fields"]["region"],
        "viewer": viewer["columns"]["ds:MART.PRICE"]["region"],
        "db": sqlite3.connect(folder / "l.db"),
        "trail": Tracer(_document(folder)).trail(REGION),
        "hops": sheets[0],
        "final": sheets[1],
    }


def test_a_value_made_in_the_step_says_a_person_confirmed_it(tmp_path: Path):
    out = _outputs(tmp_path, MADE)

    assert out["dataset"]["confirmed_by_person"] is True
    assert "person_confirmed" in out["dataset"]["evidence"]
    assert out["viewer"]["confirmed_by_person"] is True
    assert "person_confirmed" in out["viewer"]["evidence"]
    (stored,) = (
        out["db"]
        .execute(
            "SELECT person_confirmed_in FROM columns WHERE id = ?", (REGION,)
        )
        .fetchone()
    )
    assert len(json.loads(stored)) == 1
    assert out["trail"].confirmed_column_ids == [REGION]
    (final,) = out["final"]
    assert (
        "MART.PRICE.region (made by the code, confirmed by a person)"
        in final["Ultimate sources"]
    )


def test_an_answered_hop_says_a_person_confirmed_it(tmp_path: Path):
    out = _outputs(tmp_path, HOP)

    assert "person_confirmed" in out["dataset"]["evidence"]
    assert "confirmed_by_person" not in out["dataset"]
    assert "person_confirmed" in out["viewer"]["evidence"]
    (count,) = (
        out["db"]
        .execute(
            "SELECT count(*) FROM lineage_chain "
            "WHERE mart_column_id = ? AND evidence = 'person_confirmed'",
            (REGION,),
        )
        .fetchone()
    )
    assert count >= 1
    said = {
        r["Source column"]: r["Confirmed by a person"] for r in out["hops"]
    }
    assert said["WORK.REGION.region_name"] == "yes"
    assert said["STG.PRICE.region"] in ("", None)


@pytest.mark.parametrize("hop", [HOP, MADE], ids=["hop", "made"])
def test_an_answer_does_not_count_as_found_by_the_tool(
    tmp_path: Path, hop: dict
):
    _parse(tmp_path, CODE)
    before = read_trace(_document(tmp_path))
    _parse(tmp_path, CODE, [_answer(tmp_path, hops=[hop])])
    after = read_trace(_document(tmp_path))

    assert after.hops == before.hops
    assert "MART.PRICE.REGION" in after.gaps
