"""What makes a parallel run of the tests fast."""

import gc
import json
from collections import Counter
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft201909Validator

# dbt and SQLFluff keep large object trees alive, and Python's default
# settings scan them again and again. Costs about 15 MB per worker.
gc.set_threshold(100_000, 20, 100)

# xdist starts the files with the most tests first, so a slow file with few
# tests starts late and one worker finishes long after the others. These go
# first, slowest first by measured time: the heaviest sas-dbt files, and
# those over 20 s that the count would leave late. A name that no longer
# exists does nothing.
_SLOW_FILES = [
    "test_sas_rows_review.py",
    "test_sas_rows.py",
    "test_fold.py",
    "test_formats.py",
    "test_sas_functions.py",
    "test_existing_tables.py",
    "test_shared_macros.py",
    "test_data_step_columns.py",
    "test_several_writers.py",
    "test_history_load.py",
    "test_dbt_helper.py",
    "test_macro_data.py",
    "test_data_step_merge.py",
    "test_rank_transpose.py",
]
_RANK = {
    Path(__file__).parent / "test_sas_dbt" / name: rank
    for rank, name in enumerate(_SLOW_FILES)
}


def pytest_collection_modifyitems(items):
    """Slow files first, then xdist's own order: most tests first.

    `--no-loadscope-reorder` in addopts makes xdist keep this order.
    """
    tests = Counter(item.path for item in items)
    items.sort(
        key=lambda item: (
            _RANK.get(item.path, len(_RANK)),
            -tests[item.path],
        )
    )


def pytest_terminal_summary(terminalreporter):
    """The trace score, on every run: `record_property` carries each line
    back from the xdist worker that scored it."""
    lines = [
        value
        for reports in terminalreporter.stats.values()
        for report in reports
        if getattr(report, "when", None) == "call"
        for name, value in report.user_properties
        if name == "trace score"
    ]
    if lines:
        terminalreporter.section("trace score")
        for line in sorted(lines):
            terminalreporter.line(line)


@pytest.fixture(scope="session")
def odcs_errors():
    """What makes a contract invalid ODCS v3.2.0, as a list."""
    schema = Path(__file__).parent / "fixtures" / "odcs"
    validator = Draft201909Validator(
        json.loads((schema / "odcs-json-schema-v3.2.0.json").read_text())
    )

    def errors(contract: dict) -> list[str]:
        found = [e.message[:80] for e in validator.iter_errors(contract)]
        # The schema takes older versions too.
        if contract.get("apiVersion") != "v3.2.0":
            found.append(f"apiVersion {contract.get('apiVersion')}")
        return found

    return errors


@pytest.fixture(scope="session", autouse=True)
def _contracts_are_valid_odcs(tmp_path_factory, odcs_errors):
    """Every contract the tests leave in their temp directories is valid."""
    yield
    invalid = {}
    for path in tmp_path_factory.getbasetemp().rglob("*.yml"):
        if path.is_dir():  # dbt compiles into directories named so
            continue
        written = path.read_text(errors="replace")
        if "kind: DataContract" not in written:
            continue
        if found := odcs_errors(yaml.safe_load(written)):
            invalid[str(path)] = found
    assert invalid == {}
