"""Run sas-parse on a generated estate and measure it."""

from __future__ import annotations

import json
import resource
import subprocess
import sys
import time
from pathlib import Path

from tests.benchmark.estate import generate

_CMD = "from sas_lineage.parser.cli import main; main()"


def measure(root: Path, jobs: int, flows: int) -> dict:
    """Generate an estate, parse it in a subprocess, return the numbers."""
    paths = generate(root, jobs, flows)
    report = root / "parse_report.json"
    start = time.perf_counter()
    done = subprocess.run(
        [
            sys.executable,
            "-c",
            _CMD,
            "--code-dir",
            str(paths["code_dir"]),
            "--flow-inventory",
            str(paths["inventory"]),
            "--excel",
            str(paths["excel_dir"]),
            "--output",
            str(root / "provenance.json"),
            "--report",
            str(report),
        ],
        capture_output=True,
        text=True,
    )
    wall = time.perf_counter() - start
    peak_kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    return {
        "returncode": done.returncode,
        "stderr": done.stderr[-2000:],
        "wall_s": wall,
        "peak_rss_mb": peak_kb / 1024,
        "workbooks": len(list(paths["excel_dir"].glob("*.xlsx"))),
        "report": json.loads(report.read_text()) if report.exists() else {},
    }
