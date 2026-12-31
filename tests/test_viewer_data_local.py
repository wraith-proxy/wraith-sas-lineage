"""The local viewer script passes the columns export when there is one."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts/viewer_data_local.sh"
EXPORT = "inputs/metadata/columns.csv"


@pytest.mark.parametrize("exported", [False, True])
def test_passes_the_columns_export(tmp_path: Path, exported: bool) -> None:
    for folder in ("scripts", "docs/viewer", "inputs/metadata", "bin"):
        (tmp_path / folder).mkdir(parents=True)
    shutil.copy(SCRIPT, tmp_path / "scripts")
    (tmp_path / "docs/viewer/index.html").write_text("")
    (tmp_path / "docs/viewer/app.js").write_text("")
    uv = tmp_path / "bin/uv"
    uv.write_text('#!/bin/sh\necho "$@" >> calls.txt\n')
    uv.chmod(0o755)
    if exported:
        (tmp_path / EXPORT).write_text("")

    subprocess.run(
        ["sh", str(tmp_path / "scripts" / SCRIPT.name)],
        env={**os.environ, "PATH": f"{uv.parent}:{os.environ['PATH']}"},
        check=True,
    )

    parse = (tmp_path / "calls.txt").read_text().splitlines()[0]
    assert parse.startswith("run sas-parse")
    assert (f"--columns {EXPORT}" in parse) is exported
