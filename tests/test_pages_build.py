"""The published viewer data is built from the bus fixture and its run."""

import json
import shlex
from pathlib import Path

import yaml
from click.testing import CliRunner

from sas_lineage.openlineage.cli import main as sas_openlineage
from sas_lineage.parser.cli import main as sas_parse
from sas_lineage.viewer.cli import main as sas_viewer_data

_ROOT = Path(__file__).parents[1]


def _pages_sas_parse_args(out: Path) -> list[str]:
    workflow = yaml.safe_load(
        (_ROOT / ".gitea/workflows/pages.yml").read_text()
    )
    (script,) = [
        step["run"]
        for job in workflow["jobs"].values()
        for step in job["steps"]
        if step.get("name") == "Build viewer data from the bus fixture"
    ]
    line = script.replace("\\\n", " ").split("uv run sas-parse")[1]
    line = line.splitlines()[0].replace("$D", "tests/fixtures/bus")
    line = line.replace("$OUT", str(out))
    return [
        str(_ROOT / a) if a.startswith("tests/") else a
        for a in shlex.split(line)
    ]


def build_published_viewer_data(out: Path) -> Path:
    """Run the pages.yml data steps into ``out``; return viewer-data.json."""
    out.mkdir(parents=True, exist_ok=True)
    runner = CliRunner()
    for cmd, args in (
        (sas_parse, _pages_sas_parse_args(out)),
        (
            sas_openlineage,
            ["--input", str(out / "provenance.json")]
            + ["--output", str(out / "openlineage.json")],
        ),
        (
            sas_viewer_data,
            ["--input", str(out / "openlineage.json")]
            + ["--output", str(out / "viewer-data.json")],
        ),
    ):
        result = runner.invoke(cmd, args)
        assert result.exit_code == 0, result.output
    return out / "viewer-data.json"


def test_published_build_reads_the_metadata_run(tmp_path):
    result = CliRunner().invoke(sas_parse, _pages_sas_parse_args(tmp_path))
    assert result.exit_code == 0, result.output
    parsed = json.loads((tmp_path / "provenance.json").read_text())
    assert any(
        s["location"]["kind"] == "metadata" for s in parsed["statements"]
    )
    assert "MART_DIM_DAY_TYPE" in {j["name"] for j in parsed["jobs"]}
