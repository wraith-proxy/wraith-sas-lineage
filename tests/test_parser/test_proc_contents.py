"""PROC CONTENTS `out=`: the step makes its columns, or those of them it
keeps.

The rule that came out of one settled Gap; see docs/usage.md (#241).
"""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from sas_lineage.parser.cli import main

# An invented job of the bus estate: the column names of the fare load are
# listed for a later loop.
JOB = """\
data work.fares;
  set stage.fare(keep=route_id fare_amt);
run;
proc contents data=work.fares out=work.fare_cols{keep} noprint;
run;
data _null_;
  set work.fare_cols;
  call symput('last_col', name);
run;
"""


def _run(folder: Path, keep: str) -> tuple[dict[str, bool], int]:
    """Each column of WORK.FARE_COLS and whether the job makes it, and the
    number of Gaps of that table."""
    (folder / "list_fare_columns.sas").write_text(JOB.format(keep=keep))
    args = ["--code-dir", str(folder), "--output", str(folder / "p.json")]
    args += ["--report", str(folder / "r.json")]
    result = CliRunner().invoke(main, args)
    assert result.exit_code == 0, result.output
    document = json.loads((folder / "p.json").read_text())
    (table,) = [
        t["id"] for t in document["tables"] if t["name"].upper() == "FARE_COLS"
    ]
    columns = {
        c["name"]: bool(c["generated_in"])
        for c in document["columns"]
        if c["table_id"] == table
    }
    return columns, sum(g["table_id"] == table for g in document["gaps"])


def test_the_kept_columns_are_made_by_the_step(tmp_path: Path):
    columns, gaps = _run(tmp_path, "(keep=name varnum)")

    assert columns == {"name": True, "varnum": True}
    assert gaps == 0


def test_without_keep_every_column_is_made(tmp_path: Path):
    columns, gaps = _run(tmp_path, "")

    assert len(columns) == 41
    assert all(columns.values())
    assert gaps == 0
