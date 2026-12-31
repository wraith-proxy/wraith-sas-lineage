"""A `_numeric_` or `_character_` list on the data set PROC APPEND reads is
not worked out: the step stays a Gap."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main

MADE = "data work.k; length a 8 b $4; a=1; b='x'; run;\n"


@pytest.mark.parametrize(
    "option",
    [
        "drop=_character_",
        "keep=_numeric_",
        "keep=_character_",
        "drop=_numeric_",
    ],
)
def test_a_list_by_type_leaves_a_gap(tmp_path, option):
    code = tmp_path / "code"
    code.mkdir()
    (code / "j.sas").write_text(
        f"{MADE}proc append base=work.h data=work.k({option}); run;\n"
    )
    out = tmp_path / "p.json"
    args = ["--code-dir", str(code), "--output", str(out)]
    args += ["--report", str(tmp_path / "r.json")]
    assert CliRunner().invoke(main, args).exit_code == 0
    got = json.loads(out.read_text())
    h = next(t["id"] for t in got["tables"] if t["name"].upper() == "H")
    assert [g for g in got["gaps"] if g["table_id"] == h]
    assert not got["lineage_chain"]
