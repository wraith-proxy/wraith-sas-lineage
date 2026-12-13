"""The pizza lineage workbook says exactly what the answer key says."""

import json
from pathlib import Path

import openpyxl

PIZZA = Path(__file__).parent.parent / "fixtures" / "pizza"


def _rows(ws):
    return list(ws.iter_rows(min_row=2, values_only=True))


def _key():
    return json.loads((PIZZA / "expected_lineage.json").read_text())["jobs"]


def _book():
    return openpyxl.load_workbook(PIZZA / "pizza_column_lineage.xlsx")


def test_mapping_tab_is_the_keys_job_level_lineage():
    want = {
        (src, e["to"], job)
        for job, j in _key().items()
        for e in j["columns"]
        for src in e["from"] or [""]
    }
    got = {(s or "", t, j) for s, t, j, *_ in _rows(_book()["Mapping"])}
    assert got == want


def test_steps_tab_is_the_keys_step_level_lineage():
    want = {
        (job, e["step"], e["to"], src, e["expr"])
        for job, j in _key().items()
        for e in j["steps"]
        for src in e["from"] or [""]
    }
    got = {
        (j, st, t, s or "", x) for j, st, _, t, s, x in _rows(_book()["Steps"])
    }
    assert got == want


def test_every_target_table_has_its_own_tab():
    targets = {
        e["to"].rsplit(".", 1)[0]
        for j in _key().values()
        for e in j["columns"]
    }
    assert targets <= set(_book().sheetnames)
