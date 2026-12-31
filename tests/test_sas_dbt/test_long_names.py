"""Long table, column and expression names: lines that cannot be split are
marked, and SQLFluff still checks the rest."""

import shutil
import subprocess
import sys

import pytest

MIDDLE_COLUMN = "assignment_end_datetime_after_late_return_x"
LONG_COLUMN = "upcoming_assignment_end_datetime_after_late_return_adjustment"

PROGRAM = f"""\
proc sql;
    create table mart.assignment_summary as
    select trip_assignment_id,
           assignment_start_datetime,
           {MIDDLE_COLUMN},
           actual_assignment_end_datetime_after_late_return_adjustment_x,
           {LONG_COLUMN}
    from ods.trip_assignment_history_detail
    where {LONG_COLUMN} = 'Late return was recorded by the depot controller'
      and trip_assignment_id > 1;
quit;
"""

ROWS = [
    {
        "trip_assignment_id": 1,
        "assignment_start_datetime": "2026-01-01 05:00:00",
        MIDDLE_COLUMN: "x",
        "actual_assignment_end_datetime_after_late_return_adjustment_x": "a",
        LONG_COLUMN: "Late return was recorded by the depot controller  ",
    },
    {
        "trip_assignment_id": 2,
        "assignment_start_datetime": "2026-01-01 06:00:00",
        MIDDLE_COLUMN: "y",
        "actual_assignment_end_datetime_after_late_return_adjustment_x": "b",
        LONG_COLUMN: "Late return was recorded by the depot controller  ",
    },
]


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(
        {"long.sas": PROGRAM},
        {"ods.trip_assignment_history_detail": ROWS},
    )


def lint(project, *args):
    return subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", ".", *args],
        cwd=project,
        capture_output=True,
        text=True,
    )


def test_a_project_with_long_names_builds_and_has_correct_rows(built):
    assert built.build.returncode == 0, built.build.stdout
    rows = built.rows("assignment_summary")
    assert [r["trip_assignment_id"] for r in rows] == [2]
    assert rows[0][LONG_COLUMN] == (
        "Late return was recorded by the depot controller"
    )


def test_sqlfluff_finds_nothing_in_a_project_with_long_names(built):
    done = lint(built.project)
    assert done.returncode == 0, done.stdout


def test_lines_that_cannot_be_split_are_marked_not_ignored_everywhere(built):
    marked = [
        line
        for path in built.project.glob("models/**/*.sql")
        for line in path.read_text().splitlines()
        if len(line) > 80
    ]
    assert marked
    assert all("noqa: LT05" in line for line in marked), marked


def test_a_long_line_of_ordinary_sql_is_still_flagged(built, tmp_path):
    project = tmp_path / "copy"
    shutil.copytree(
        built.project,
        project,
        ignore=shutil.ignore_patterns("*.duckdb", "target", "logs"),
    )
    mart = project / "models/marts/assignment_summary.sql"
    mart.write_text(
        mart.read_text().replace(
            "select * from final",
            "select * from final where 1 = 1 and 2 = 2 and 3 = 3 "
            "and 4 = 4 and 5 = 5 and 6 = 6 and 7 = 7 and 8 = 8 and 9 = 9",
        )
    )
    done = lint(project, "--rules", "LT05")
    assert "LT05" in done.stdout


def test_a_long_line_inside_a_multi_line_text_is_not_marked(tmp_path):
    from sqlfluff.core import FluffConfig, Linter

    from sas_lineage.dbt_project.formatting import _mark_long_lines

    config = FluffConfig(
        overrides={"dialect": "ansi", "rules": "LT05", "max_line_length": 20}
    )
    sql = (
        "select 'first line of a note that is long\n"
        "second line of the note that is long too' as note,\n"
        "trip_id_that_is_a_very_long_name_indeed\n"
        "from t\n"
    )
    marked = _mark_long_lines(sql, Linter(config=config))
    assert "'first line of a note that is long\nsecond line" in marked
    assert "too' as note,\n" in marked
    assert "indeed  -- noqa: LT05" in marked


def test_a_model_with_no_long_line_is_not_linted_again():
    from sas_lineage.dbt_project.formatting import _mark_long_lines

    class Unused:
        config = {"max_line_length": 20}

        def lint_string(self, text):
            raise AssertionError("linted a model with no long line")

    sql = "select trip_id\nfrom trips\n"
    assert _mark_long_lines(sql, Unused()) == sql
