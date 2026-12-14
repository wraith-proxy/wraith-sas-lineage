"""Time sas-parse on synthetic estates.

The small run is part of the normal suite. The large one is deselected
by default: `uv run --extra dev pytest -m benchmark -s tests/benchmark`.
"""

from __future__ import annotations

import os
import sys

import pytest

from tests.benchmark.run import measure

LARGE_JOBS, LARGE_FLOWS = 5000, 400
SMALL_JOBS, SMALL_FLOWS = 100, 8


def _check(result: dict, jobs: int, flows: int) -> None:
    assert result["returncode"] == 0, result["stderr"]
    assert result["report"]["job_count"] == jobs
    assert result["report"]["flow_count"] == flows
    assert result["workbooks"] == flows


def test_small_estate_parses(tmp_path):
    _check(measure(tmp_path, SMALL_JOBS, SMALL_FLOWS), 100, 8)


@pytest.mark.benchmark
def test_large_estate_parses(tmp_path):
    jobs = int(os.environ.get("BENCH_JOBS", LARGE_JOBS))
    flows = int(os.environ.get("BENCH_FLOWS", LARGE_FLOWS))
    result = measure(tmp_path, jobs, flows)
    _check(result, jobs, flows)
    r = result["report"]
    sys.stderr.write(
        f"\nBENCH jobs={jobs} flows={flows} workbooks={result['workbooks']}"
        f" wall={result['wall_s']:.1f}s rss={result['peak_rss_mb']:.0f}MB"
        f" tables={r['table_count']} columns={r['column_count']}"
        f" hops={r['lineage_chain_count']}\n"
    )
