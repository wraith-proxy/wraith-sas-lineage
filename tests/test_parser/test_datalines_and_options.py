"""Datalines masking and dataset-option pattern robustness (#154)."""

import subprocess
import sys
from pathlib import Path

import pytest

from sas_lineage.parser.builder import _split_into_blocks


def _names(code: str) -> list[str]:
    return [b.name for b in _split_into_blocks(code)]


def _prog(keyword: str, one_line: bool = False) -> str:
    head = f"data fares; input route $; {keyword};\n"
    if not one_line:
        head = f"data fares;\n  input route $;\n  {keyword};\n"
    return (
        head
        + "run; proc sql;\ncreate table x as select 1;\nquit;\n;;;;\nrun;\n"
    )


@pytest.mark.parametrize(
    "keyword",
    ["datalines4", "cards4", "DATALINES4", "Cards4", "lines4", "LiNeS4"],
)
@pytest.mark.parametrize("one_line", [False, True])
def test_four_semicolon_text_never_becomes_a_block(keyword, one_line):
    names = _names(_prog(keyword, one_line))
    assert not any("sql" in n.lower() for n in names), names


@pytest.mark.parametrize("keyword", ["datalines", "cards", "Datalines"])
def test_plain_datalines_ends_at_first_semicolon_line(keyword):
    code = (
        f"data fares;\n  input route $;\n  {keyword};\n"
        "north\nsouth\n;\n"
        "proc sql;\ncreate table x as select 1;\nquit;\n"
    )
    names = _names(code)
    assert any("sql" in n.lower() for n in names), names


def test_text_after_four_semicolon_keyword_on_same_line_stays_data():
    code = (
        "data fares;\n  input route $;\n  datalines4; proc sql;\n"
        "proc sql;\ncreate table x as select 1;\nquit;\n;;;;\nrun;\n"
    )
    names = _names(code)
    assert not any("sql" in n.lower() for n in names), names


_UNCLOSED = "a(" + "b " * 40 + ";"


@pytest.mark.parametrize("pattern", ["_DS_OPTION", "_DS_TOKEN"])
def test_unclosed_option_list_finishes_in_time(pattern):
    script = (
        "import sys\n"
        "from sas_lineage.parser.extractors import data_step as d\n"
        f"list(d.{pattern}.finditer(sys.stdin.read()))\n"
    )
    subprocess.run(
        [sys.executable, "-c", script],
        input=_UNCLOSED,
        text=True,
        timeout=10,
        check=True,
    )


def test_cli_finishes_on_unclosed_option_list(tmp_path: Path):
    (tmp_path / "a.sas").write_text(
        f"data o;\n  set bus.trips({_UNCLOSED}\nrun;\n"
    )
    script = "from sas_lineage.parser.cli import main\nmain()\n"
    subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            "--code-dir",
            str(tmp_path),
            "--output",
            str(tmp_path / "p.json"),
            "--report",
            str(tmp_path / "r.json"),
        ],
        timeout=15,
        check=True,
    )
