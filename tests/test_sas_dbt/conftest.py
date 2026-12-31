"""Helpers every sas-dbt test uses: SAS folder in, dbt build, rows out."""

import contextlib
import csv
import faulthandler
import io
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from unittest import mock

import duckdb
import pytest
import sqlglot
from click.testing import CliRunner

from sas_lineage.dbt_project.cli import main
from sas_lineage.translator import proc_sql_query, sas_rows, sas_sql_text

DBT_ENV = {
    **os.environ,
    "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
    "DO_NOT_TRACK": "1",
}


@dataclass
class Built:
    """A generated dbt project, and what building it on DuckDB produced."""

    project: Path
    sas_dbt_output: str
    build: subprocess.CompletedProcess | None = None

    def rows(self, table: str) -> list[dict]:
        con = duckdb.connect(str(self.project / "dev.duckdb"), read_only=True)
        try:
            cursor = con.execute(f'select * from main."{table}"')
            names = [d[0] for d in cursor.description]
            return [dict(zip(names, row)) for row in cursor.fetchall()]
        finally:
            con.close()

    def file(self, relative: str) -> str:
        return (self.project / relative).read_text()


def run_sas_dbt(programs: dict[str, str], workdir: Path):
    """Run `sas-dbt` over `{file name: SAS text}`; return (result, project)."""
    code = workdir / "code"
    code.mkdir(parents=True, exist_ok=True)
    for name, text in programs.items():
        (code / name).write_text(text)
    project = workdir / "project"
    result = CliRunner().invoke(
        main, ["--code-dir", str(code), "--output", str(project)]
    )
    return result, project


def write_inputs(project: Path, inputs: dict[str, list[dict]]) -> None:
    """Write `{"library.table": rows}` where the DuckDB sources read them."""
    folder = project / "sas_check" / "input"
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in inputs.items():
        with (folder / f"{name}.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def dbt_build(
    project: Path,
    *extra: str,
    command: tuple[str, ...] = ("build",),
) -> subprocess.CompletedProcess:
    """The only place these tests start dbt, whatever the command.

    dbt runs in this process, so it is imported once per worker, and its
    command line entry point gives the exit codes and output a process of
    its own would. A hung dbt cannot be stopped from inside: after 300
    seconds the whole worker dies with a traceback.
    """
    args = [
        *command,
        "--project-dir",
        ".",
        "--profiles-dir",
        ".",
        "--target",
        "dev",
        *extra,
    ]
    out, err = io.StringIO(), io.StringIO()
    faulthandler.dump_traceback_later(300, exit=True)
    try:
        with (
            contextlib.chdir(project),
            mock.patch.dict(os.environ, DBT_ENV, clear=True),
            # dbt warns of a deprecated flag only if it finds it here.
            mock.patch.object(sys, "argv", ["dbt", *args]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            code = _run_dbt(args)
    finally:
        faulthandler.cancel_dump_traceback_later()
    return subprocess.CompletedProcess(
        args, code, out.getvalue(), err.getvalue()
    )


def _run_dbt(args: list[str]) -> int:
    # Imported late: dbt takes about 2 s to import, which a run with no
    # dbt test need not pay.
    from dbt.adapters.duckdb.connections import DuckDBConnectionManager
    from dbt.cli.main import cli
    from dbt.deprecations import reset_deprecations
    from dbt_common.tests import enable_test_caching

    # Keeps the parsed form of each macro, by its text. Otherwise every call
    # parses the ~560 macros dbt ships with again, about 1 s.
    enable_test_caching()
    try:
        cli.main(args=args, prog_name="dbt")
    except SystemExit as stop:
        return stop.code
    finally:
        # What only a process exit would drop. dbt resets its adapters
        # itself, but DuckDB keeps the database file open afterwards.
        DuckDBConnectionManager.close_all_connections()
        DuckDBConnectionManager._LOGGED_MESSAGES.clear()
        reset_deprecations()


def load_before(project: Path) -> subprocess.CompletedProcess:
    """The one command the README gives for `sas_check/before/`."""
    return dbt_build(project, command=("run-operation", "load_before"))


@dataclass
class SasCheck:
    """`check_sas`' answer: did every `matches_sas` test pass, and what dbt
    said."""

    passed: bool
    message: str
    output: str
    results: dict[str, tuple[str, str]]

    def outcome(self, target: str) -> tuple[str, str]:
        """(status, dbt's message) of the `matches_sas` test on a model."""
        return self.results[target]


def check_sas(
    folder: Path, workdir: Path, macro_dirs: tuple[Path, ...] = ()
) -> SasCheck:
    """Check a folder of `code/`, `sas_check/input/` and `sas_check/expected/`.

    Runs `sas-dbt` on `code/`, puts `sas_check/` in the project and builds
    it on DuckDB once. `passed` is true when the build is clean; `message`
    holds dbt's message for each test that failed or errored (or the build's
    own output when nothing ran); `outcome(model)` gives one test's.
    """
    result, project = run_sas_dbt_dir(folder / "code", workdir, macro_dirs)
    assert result.exit_code == 0, result.output
    shutil.copytree(folder / "sas_check", project / "sas_check")
    if (project / "sas_check" / "before").exists():
        loaded = load_before(project)
        assert loaded.returncode == 0, loaded.stdout
    done = dbt_build(project)
    results: dict[str, tuple[str, str]] = {}
    run_results = project / "target" / "run_results.json"
    if run_results.exists():
        for item in json.loads(run_results.read_text())["results"]:
            unique = item["unique_id"].split(".")
            if unique[0] == "test" and unique[2].startswith("matches_sas_"):
                model = unique[2].removeprefix("matches_sas_")
                results[model] = (item["status"], item["message"] or "")
    bad = [
        f"{model}: {message}"
        for model, (status, message) in results.items()
        if status != "pass"
    ]
    message = "\n".join(bad) or ("" if done.returncode == 0 else done.stdout)
    return SasCheck(done.returncode == 0, message, done.stdout, results)


def run_sas_dbt_dir(code: Path, workdir: Path, macro_dirs=()):
    project = workdir / "project"
    args = ["--code-dir", str(code), "--output", str(project)]
    for folder in macro_dirs:
        args += ["--macro-dir", str(folder)]
    result = CliRunner().invoke(main, args)
    return result, project


@pytest.fixture(scope="module")
def build_programs(tmp_path_factory):
    """Build once per test module: `build(programs, inputs) -> Built`.

    Many small programs in one folder share one dbt start, which costs
    seconds; tests then assert per target.
    """

    def build(programs: dict[str, str], inputs: dict[str, list[dict]]):
        workdir = tmp_path_factory.mktemp("sas_dbt")
        result, project = run_sas_dbt(programs, workdir)
        assert result.exit_code == 0, result.output
        write_inputs(project, inputs)
        built = Built(project, result.output)
        built.build = dbt_build(project)
        return built

    return build


def translated(query):
    tree = sqlglot.parse_one(sas_sql_text.to_sql(query))
    return sas_rows.apply(proc_sql_query.settle(tree))
