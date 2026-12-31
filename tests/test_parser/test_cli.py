"""Tests for sas-parse CLI."""

import json
from pathlib import Path

from click.testing import CliRunner

from sas_lineage.parser.cli import main

_FIXTURE = Path(__file__).parent / "fixtures"


def test_cli_runs(tmp_path: Path):
    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "--code-dir",
            str(_FIXTURE),
            "--log-dir",
            str(_FIXTURE),
            "--estate",
            "test",
            "--output",
            str(tmp_path / "p.json"),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output


def test_cli_writes_provenance(tmp_path: Path):
    runner = CliRunner()
    out = tmp_path / "p.json"
    runner.invoke(
        main,
        [
            "--code-dir",
            str(_FIXTURE),
            "--log-dir",
            str(_FIXTURE),
            "--estate",
            "test",
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    assert out.exists()
    data = json.loads(out.read_text())
    assert data["meta"]["estate"] == "test"


def test_cli_writes_report(tmp_path: Path):
    runner = CliRunner()
    report = tmp_path / "r.json"
    runner.invoke(
        main,
        [
            "--code-dir",
            str(_FIXTURE),
            "--log-dir",
            str(_FIXTURE),
            "--estate",
            "test",
            "--output",
            str(tmp_path / "p.json"),
            "--report",
            str(report),
        ],
    )
    assert report.exists()
    data = json.loads(report.read_text())
    assert "job_count" in data
    assert "flag_count" in data


def test_cli_flag_count_in_report(tmp_path: Path):
    runner = CliRunner()
    report = tmp_path / "r.json"
    runner.invoke(
        main,
        [
            "--code-dir",
            str(_FIXTURE),
            "--log-dir",
            str(_FIXTURE),
            "--estate",
            "test",
            "--output",
            str(tmp_path / "p.json"),
            "--report",
            str(report),
        ],
    )
    data = json.loads(report.read_text())
    assert data["flag_count"] >= 1
    assert "remote_execution" in data["flags_by_reason"]
    gaps = json.loads((tmp_path / "p.json").read_text())["gaps"]
    assert data["gap_count"] == len(gaps)
    assert sum(data["gaps_by_reason"].values()) == len(gaps)


_STEPS = (
    "data MART.OUT;\n    set SALESODS.SRC;\n    AMOUNT = QTY * PRICE;\nrun;\n"
)
_COMMENTED = (
    "/* header\n   spanning lines */\n"
    "* statement comment;\n"
    "data MART.OUT;\n"
    "    /* inside the step */\n"
    "    set SALESODS.SRC;\n"
    "    * another one;\n"
    "    AMOUNT = QTY * PRICE; /* trailing */\n"
    "run;\n"
)


def _parse_chain(tmp_path: Path, name: str, code: str) -> list:
    code_dir = tmp_path / name / "code"
    log_dir = tmp_path / name / "log"
    code_dir.mkdir(parents=True)
    log_dir.mkdir()
    (code_dir / "j.sas").write_text(code)
    out = tmp_path / name / "p.json"
    result = CliRunner().invoke(
        main,
        [
            "--code-dir",
            str(code_dir),
            "--log-dir",
            str(log_dir),
            "--estate",
            "test",
            "--output",
            str(out),
            "--report",
            str(tmp_path / name / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    chain = json.loads(out.read_text())["lineage_chain"]
    assert chain
    # A Statement keeps its comments, so its id is not the lineage.
    return [
        {
            **hop,
            "statement_id": None,
            # comments move a Statement's line, not its text
            "statement_chain": [s["text"] for s in hop["statement_chain"]],
        }
        for hop in chain
    ]


def test_comments_before_and_inside_a_step_leave_lineage_unchanged(
    tmp_path: Path,
):
    assert _parse_chain(tmp_path, "a", _COMMENTED) == _parse_chain(
        tmp_path, "b", _STEPS
    )
