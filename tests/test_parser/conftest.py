import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.flag_refs import StepRef
from sas_lineage.parser.cli import main
from sas_lineage.parser.extractors.data_step import DataStepExtractor
from sas_lineage.parser.log_resolver import LogResolver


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


def column_sources(parsed: dict, target: str, column: str) -> set[str]:
    cols = {c["id"]: c for c in parsed["columns"]}
    tabs = {t["id"]: f"{t['libref']}.{t['name']}" for t in parsed["tables"]}
    out = set()
    for h in parsed["lineage_chain"]:
        m = cols[h["mart_column_id"]]
        if tabs[m["table_id"]] == target and m["name"].upper() == column:
            s = cols[h["source_column_id"]]
            out.add(f"{tabs[s['table_id']]}.{s['name'].upper()}")
    return out


def data_step_sources(code: str) -> dict[str, set[str]]:
    """Target column name -> the input column names it is drawn from."""
    _, cols, lineage, _ = DataStepExtractor().extract(
        code, LogResolver(None), StepRef("j1", position=1), "d1"
    )
    names = {c.id: c.name for c in cols}
    found: dict[str, set[str]] = {}
    for e in lineage:
        found.setdefault(names[e.mart_column_id], set()).add(
            names[e.source_column_id]
        )
    return found


def hop_with_logic(parsed: dict, logic: str) -> dict:
    (hop,) = [
        h
        for h in parsed["lineage_chain"]
        if "".join(h["transformation_logic"].split()) == logic
    ]
    return hop


def table_id(parsed: dict, libref: str, name: str) -> str:
    (found,) = [
        t["id"]
        for t in parsed["tables"]
        if (t["libref"], t["name"]) == (libref, name)
    ]
    return found
