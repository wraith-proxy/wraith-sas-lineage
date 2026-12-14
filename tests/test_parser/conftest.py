import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main


@pytest.fixture
def parse_jobs(tmp_path):
    """sas-parse over `{job name: code}`, with optional `{job name: log}`;
    returns the parsed provenance document."""

    def parse(
        jobs: dict[str, str],
        logs: dict[str, str] | None = None,
        *,
        workdir: Path = tmp_path,
    ) -> dict:
        code = workdir / "code"
        code.mkdir(exist_ok=True)
        for name, text in jobs.items():
            (code / f"{name}.sas").write_text(text)
        args = ["--code-dir", str(code)]
        if logs is not None:
            log_dir = workdir / "logs"
            log_dir.mkdir(exist_ok=True)
            for name, text in logs.items():
                (log_dir / f"{name}.log").write_text(text)
            args += ["--log-dir", str(log_dir)]
        result = CliRunner().invoke(
            main,
            [
                *args,
                "--estate",
                "test",
                "--output",
                str(workdir / "p.json"),
                "--report",
                str(workdir / "r.json"),
            ],
        )
        assert result.exit_code == 0, result.output
        return json.loads((workdir / "p.json").read_text())

    return parse
