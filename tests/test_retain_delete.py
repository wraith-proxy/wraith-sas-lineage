"""A retained step: a row that is kept has had an IF assignment whose ELSE
deletes."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main

CODE = """
data lib.base; set lib.src; run;
data lib.ready;
  set lib.base;
  retain prior;
  change = amount - prior;
  prior = amount;
  if amount > 0 then ratio = change / amount;
  else delete;
  share = ratio * 100;
run;
"""


def _sources(tmp_path, code: str, column: str) -> set[str]:
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "a.sas").write_text(code)
    out = tmp_path / "provenance.json"
    args = ["--code-dir", str(tmp_path / "code"), "--output", str(out)]
    args += ["--report", str(tmp_path / "report.json")]
    assert CliRunner().invoke(main, args).exit_code == 0
    found = json.loads(out.read_text())
    names = {c["id"]: c["name"].lower() for c in found["columns"]}
    return {
        names[hop["source_column_id"]]
        for hop in found["lineage_chain"]
        if names[hop["mart_column_id"]] == column and hop["source_column_id"]
    }


@pytest.mark.parametrize("column", ["ratio", "share"])
def test_no_hop_from_the_input_column_of_the_same_name(tmp_path, column):
    assert _sources(tmp_path, CODE, column) == {"amount"}
