"""`dbt_build` runs dbt inside the test process. These hold it to what a
command line start of its own gave: nothing of one call reaches the next."""

import os
import re
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from .conftest import DBT_ENV, dbt_build

PROFILE = """tiny:
  target: dev
  outputs:
    dev: {type: duckdb, path: dev.duckdb, threads: 1}
"""


def tiny(root: Path, files: dict[str, str]) -> Path:
    files = {
        "dbt_project.yml": "name: tiny\nprofile: tiny\n",
        "profiles.yml": PROFILE,
        **files,
    }
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def values(project: Path, model: str = "m") -> list:
    con = duckdb.connect(str(project / "dev.duckdb"), read_only=True)
    try:
        return [row[0] for row in con.execute(f"from {model}").fetchall()]
    finally:
        con.close()


def test_cwd_and_environment_come_back_when_dbt_raises(tmp_path, monkeypatch):
    def broken(*args, **kwargs):
        os.environ["LEFT_BY_DBT"] = "1"
        raise RuntimeError("boom")

    monkeypatch.setattr("dbt.cli.main.cli.main", broken)
    before = os.getcwd(), dict(os.environ), sys.stdout, sys.stderr
    with pytest.raises(RuntimeError, match="boom"):
        dbt_build(tiny(tmp_path, {}))
    assert (os.getcwd(), dict(os.environ), sys.stdout, sys.stderr) == before


def command_line(project: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "dbt.cli.main", "build", "--profiles-dir"]
        + [".", "--project-dir", ".", "--target", "dev"],
        cwd=project,
        env=DBT_ENV,
        capture_output=True,
        text=True,
    )


def lines(output: str) -> list[str]:
    """dbt's output without what differs between any two runs."""
    output = re.sub(r"\d\d:\d\d:\d\d|\d+\.\d+ ?s\w*|\x1b\[\d+m", "", output)
    output = re.sub(r"\(0 hours.*?\)", "", output)
    return [line.strip() for line in output.splitlines()]


def test_a_failed_test_matches_the_command_line(tmp_path):
    files = {
        "models/m.sql": "select 1 as a union all select 1",
        "models/m.yml": "models:\n- name: m\n  columns:\n"
        "  - {name: a, data_tests: [unique]}\n",
    }
    expected = command_line(tiny(tmp_path / "cli", files))
    assert expected.returncode == 1
    for again in ("first", "second"):
        done = dbt_build(tiny(tmp_path / again, files))
        assert done.returncode == 1
        assert lines(done.stdout) == lines(expected.stdout)


def test_a_failed_model_gives_1_and_its_error(tmp_path):
    project = tiny(tmp_path, {"models/m.sql": "select no_such_column"})
    done = dbt_build(project)
    assert done.returncode == 1
    assert "no_such_column" in done.stdout


def test_a_usage_error_gives_2_and_its_message(tmp_path):
    project = tiny(tmp_path, {"models/m.sql": "select 1"})
    done = dbt_build(project, "--no-such-flag")
    assert done.returncode == 2
    assert "no-such-flag" in done.stderr


def test_the_database_is_free_after_a_build_even_a_failed_one(tmp_path):
    project = tiny(
        tmp_path,
        {"models/m.sql": "select 1 as a", "models/bad.sql": "select nope"},
    )
    assert dbt_build(project).returncode == 1
    assert values(project) == [1]
    # A read-write open fails while dbt still holds the file.
    with duckdb.connect(str(project / "dev.duckdb")) as con:
        con.execute("create table outside as select 7 as a")
    (project / "models" / "bad.sql").write_text("select a from outside")
    assert dbt_build(project).returncode == 0
    assert values(project, "bad") == [7]


def test_vars_and_flags_stop_at_their_own_call(tmp_path):
    project = tiny(tmp_path, {"models/m.sql": "select {{ var('x', 1) }} as a"})
    assert dbt_build(project, "--vars", "x: 5", "--quiet").stdout == ""
    assert values(project) == [5]
    assert "Done. PASS=1" in dbt_build(project).stdout
    assert values(project) == [1]


def test_a_warning_shown_once_per_process_is_shown_by_every_call(tmp_path):
    project = tiny(
        tmp_path,
        {"models/m.sql": "{% do adapter.warn_once('once') %}select 1 as a"},
    )
    for _ in range(2):
        done = dbt_build(project, "--models", "m", "--no-partial-parse")
        assert "[ModelParamUsageDeprecation]" in done.stdout
        assert "DuckDB adapter: once" in done.stdout


def test_one_projects_macros_do_not_reach_the_next(tmp_path):
    for name in ("first", "second"):
        project = tiny(
            tmp_path / name,
            {
                "macros/which.sql": "{% macro which() %}"
                f"'{name}'"
                "{% endmacro %}",
                "models/m.sql": "select {{ which() }} as a",
            },
        )
        assert dbt_build(project).returncode == 0
        assert values(project) == [name]
