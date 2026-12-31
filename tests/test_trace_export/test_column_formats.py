"""Length and format of the mart column and of each source in the workbook."""

import json

from click.testing import CliRunner
from openpyxl import load_workbook

from sas_lineage.trace_export.cli import main as sas_trace
from tests.test_trace_score import BUS, INPUTS, parse

KEY = json.loads((BUS / "expected_lineage.json").read_text())


def test_each_column_and_source_has_its_length_and_format(tmp_path):
    done = parse(
        BUS / "jobs", tmp_path, ["--estate", "bus", *INPUTS["every input"]]
    )
    assert done.exit_code == 0, done.output
    args = ["--provenance", tmp_path / "p.json"]
    args += ["--output", tmp_path / "t.xlsx", "--library", "MART"]
    done = CliRunner().invoke(sas_trace, [str(a) for a in args])
    assert done.exit_code == 0, done.output
    head, *rows = load_workbook(tmp_path / "t.xlsx")["Columns"].values
    assert head == (
        "Final column",
        "Length",
        "Format",
        "Ultimate sources",
        "Source lengths",
        "Source formats",
        "Hops",
        "Gaps",
        "Fully traced",
        "Table kind",
    )
    stated = KEY["column_formats"]
    finals = sources = 0
    for row in rows:
        cell = {h: "" if v is None else v for h, v in zip(head, row)}
        fact = stated.get(cell["Final column"])
        if fact:
            finals += 1
            assert cell["Length"] == fact["length"]
            assert cell["Format"] == fact.get("format", "")
        names = cell["Ultimate sources"].split("\n")
        for what, heading in (
            ("length", "Source lengths"),
            ("format", "Source formats"),
        ):
            written = cell[heading].split("\n") if cell[heading] else []
            written = written or [""] * len(names)
            assert len(written) == len(names), cell
            for name, value in zip(names, written):
                if name in stated:
                    sources += 1
                    assert value == str(stated[name].get(what, "")), name
    assert finals > 50 and sources > 100
