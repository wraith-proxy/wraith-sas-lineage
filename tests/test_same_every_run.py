"""Two runs over the same input write the same output (#244).

Python's hash seed changes on every run, and with it the order of a set.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_FIXTURES = Path(__file__).parent / "fixtures"
_BUS = _FIXTURES / "bus"
_BORROWED = _FIXTURES / "borrowed" / "enlighten-apply"
_RUN = "from sas_lineage.parser.cli import main; main()"

_INPUTS = {
    "bus": [
        "--code-dir",
        _BUS / "jobs",
        "--log-dir",
        _BUS / "logs",
        "--metadata-run",
        next((_BUS / "metadata_run").iterdir()),
        "--flow-inventory",
        _BUS / "flow_inventory" / "flow_inventory.csv",
        "--excel",
        _BUS / "bus_mapping_spec.xlsx",
    ],
    # The borrowed folder whose hops took their step from the seed.
    "borrowed": [
        "--code-dir",
        _BORROWED / "SAS_Py_Patches_PatternRecognition",
    ],
}


def _written(folder: Path, screen: str) -> dict:
    """Everything a run says, with the order of every list and key."""
    provenance = json.loads((folder / "provenance.json").read_text())
    del provenance["meta"]["generated_at"]
    return {
        "provenance": json.dumps(provenance, indent=1).splitlines(),
        "report": (folder / "parse_report.json").read_text().splitlines(),
        "screen": screen.splitlines(),
    }


@pytest.mark.parametrize("name", _INPUTS)
def test_two_hash_seeds_write_the_same_output(name, tmp_path):
    runs = []
    # 5 is a seed that reordered the borrowed hops; 2 does not.
    for seed in ("1", "5"):
        folder = tmp_path / seed
        folder.mkdir()
        runs.append(
            subprocess.Popen(
                [sys.executable, "-c", _RUN, *map(str, _INPUTS[name])],
                cwd=folder,
                env={**os.environ, "PYTHONHASHSEED": seed},
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
        )
    first, second = ((run.communicate()[0], run.returncode) for run in runs)
    assert (first[1], second[1]) == (0, 0), first[0] + second[0]

    one = _written(tmp_path / "1", first[0])
    two = _written(tmp_path / "5", second[0])
    for part, lines in one.items():
        differing = sum(a != b for a, b in zip(lines, two[part]))
        assert (differing, len(lines)) == (0, len(two[part])), part
