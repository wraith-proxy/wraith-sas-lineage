"""A table that keeps versions (SCD2) on a table that already holds rows.
The expected table is worked out by hand in the fixture's README."""

import datetime
import shutil
from pathlib import Path

import duckdb
import pytest
import sqlglot
from jinja2 import Environment

from .conftest import check_sas, dbt_build

FIXTURE = Path(__file__).parents[1] / "fixtures" / "mi" / "driver_history"
PROGRAM = (FIXTURE / "code" / "driver_history.sas").read_text()


@pytest.fixture(scope="module")
def checked(tmp_path_factory):
    work = tmp_path_factory.mktemp("history") / "work"
    return check_sas(FIXTURE, work), work / "project"


def table(project: Path, name: str = "dim_driver") -> list[tuple]:
    con = duckdb.connect(str(project / "dev.duckdb"), read_only=True)
    try:
        return con.execute(
            f"select driver_sk, driver_id, driver_name, home_depot, grade, "
            f'valid_from, valid_to, current_flag from main."{name}" '
            "order by driver_sk"
        ).fetchall()
    finally:
        con.close()


def test_the_table_matches_sas_after_one_run(checked):
    result, _ = checked
    assert result.outcome("dim_driver") == ("pass", ""), result.message


def row(rows, sk):
    return next(r for r in rows if r[0] == sk)


def test_each_kind_of_row_is_what_sas_leaves(checked):
    _, project = checked
    rows = table(project)
    assert len(rows) == 9
    # changed: the old version is closed the day before, a new one is added
    assert row(rows, 3)[6:] == (
        datetime.date(2026, 3, 14),
        "N",
    )
    assert row(rows, 10)[1:5] == ("D02", "Ben Ode", "North", 3)
    # unchanged, unchanged with a missing value, and a name-only change
    for sk in (1, 4, 5):
        assert row(rows, sk)[7] == "Y"
    assert row(rows, 1)[2] == "Asha Khan"
    # missing from the source: left as it is
    assert row(rows, 9) == (
        9,
        "D05",
        "Eli Fox",
        "East",
        1,
        datetime.date(2025, 1, 1),
        datetime.date(2099, 12, 31),
        "Y",
    )


def test_new_keys_follow_the_highest_key_in_the_order_of_the_code(checked):
    _, project = checked
    rows = table(project)
    added = [(r[0], r[1]) for r in rows if r[0] > 9]
    assert added == [(10, "D02"), (11, "D06"), (12, "D07")]
    before = {r[0]: r for r in table(project, "dim_driver") if r[0] <= 9}
    assert sorted(before) == [1, 2, 3, 4, 5, 9]


def test_a_second_run_changes_nothing(checked, tmp_path):
    _, built = checked
    project = tmp_path / "again"
    shutil.copytree(built, project)
    first = table(project)
    again = dbt_build(project, "--select", "dim_driver")
    assert again.returncode == 0, again.stdout
    assert table(project) == first


def bigquery_text(text: str, incremental: bool) -> str:
    """The model as BigQuery gets it: `on_duckdb()` is false."""
    return (
        Environment(extensions=["jinja2.ext.do"])
        .from_string(text)
        .render(
            config=lambda **_: "",
            is_incremental=lambda: incremental,
            this="`p.d.dim_driver`",
            adapter=type(
                "A", (), {"get_columns_in_relation": lambda self, r: []}
            )(),
            ref=lambda name: f"`p.d.{name}`",
            on_duckdb=lambda: "",
            quote_name=lambda n: f"`{n}`",
        )
    )


def test_the_sql_for_bigquery_parses_without_duckdb_syntax(checked):
    _, project = checked
    text = (project / "models/marts/dim_driver.sql").read_text()
    for incremental in (True, False):
        found = bigquery_text(text, incremental)
        sqlglot.parse_one(found, dialect="bigquery")
        assert "concat_ws" not in found
        assert " - 1" not in found.lower().replace("date_sub", "")
    assert "date_sub(cast('2026-03-15' as date), interval 1 day)" in (
        " ".join(bigquery_text(text, True).lower().split())
    )


def test_the_model_is_an_incremental_merge_on_the_surrogate_key(checked):
    _, project = checked
    text = (project / "models/marts/dim_driver.sql").read_text()
    assert "materialized='incremental'" in text
    assert "incremental_strategy='merge'" in text
    assert "unique_key=['driver_sk']" in text
    assert "merge_update_columns=['valid_to', 'current_flag']" in text
    assert "snapshot" not in text.lower()


def test_the_generated_tests_run_and_pass(checked):
    result, project = checked
    import yaml

    tests = {}
    for path in (project / "models").rglob("*.yml"):
        for model in yaml.safe_load(path.read_text()).get("models", []):
            tests[model["name"]] = model
    mart = tests["dim_driver"]
    assert mart["columns"] == [{"name": "driver_sk", "data_tests": ["unique"]}]
    names = " ".join(
        t if isinstance(t, str) else next(iter(t))
        for m in tests.values()
        for t in m.get("data_tests", [])
    )
    assert "unique_by" in names and "no_missing_key" in names
    for ran in (
        "PASS unique_dim_driver_driver_sk",
        "PASS unique_by_stg_ods__drivers_driver_id",
        "PASS no_missing_key_stg_ods__drivers_driver_id",
    ):
        assert ran in result.output, result.output


def test_a_full_refresh_leaves_the_history_alone(checked, tmp_path):
    _, built = checked
    project = tmp_path / "refresh"
    shutil.copytree(built, project)
    before = table(project)
    done = dbt_build(
        project, "--select", "dim_driver", "--full-refresh", command=("run",)
    )
    assert done.returncode == 0, done.stdout
    assert table(project) == before
    assert (
        "full_refresh=false"
        in (project / "models/marts/dim_driver.sql").read_text()
    )
    assert "full-refresh" in (project / "report.md").read_text()
    assert "--full-refresh" in (project / "README.md").read_text()


def test_trailing_blanks_in_the_held_table_are_no_change(tmp_path):
    folder = tmp_path / "case"
    shutil.copytree(FIXTURE, folder)
    for name in ("before", "expected"):
        path = folder / "sas_check" / name / "dim_driver.csv"
        text = path.read_text().replace(
            ",D01,Asha Khan,North,", ",D01,Asha Khan,North  ,"
        )
        path.write_text(text)
    result = check_sas(folder, tmp_path / "work")
    assert result.outcome("dim_driver") == ("pass", ""), result.message


def stub_text(tmp_path, program):
    from .conftest import run_sas_dbt

    result, project = run_sas_dbt({"p.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    assert not list((project / "models" / "marts").glob("*.sql"))
    return "".join(
        s.read_text() for s in (project / "models/stubs").glob("*.sql")
    )


def cut(program, start, end=None):
    """The program without the text from `start` up to `end`."""
    a = program.index(start)
    b = program.index(end) if end else len(program)
    return program[:a] + program[b:]


EXTRA = {
    "extra_data_step": "data work.added;\n    set work.added;\n    "
    "if driver_id ne 'D06';\nrun;\n\ndata work.versions;",
    "extra_delete": "proc sql;\n    delete from work.added where "
    "driver_id = 'D06';\nquit;\n\ndata work.versions;",
}


@pytest.mark.parametrize("name", EXTRA)
def test_a_statement_between_the_parts_that_touches_them_is_a_stub(
    name, tmp_path
):
    program = PROGRAM.replace("data work.versions;", EXTRA[name])
    text = stub_text(tmp_path, program)
    assert "touches work.added, a table of the history load" in text


PARTIAL = {
    "closes_but_never_adds": (
        cut(PROGRAM, "data work.versions"),
        "never adds the new ones",
    ),
    "adds_but_never_closes": (
        cut(PROGRAM, "proc sql;\n    update", "proc sql;\n    create"),
        "never closes the old ones",
    ),
    "no_order_for_new_keys": (
        PROGRAM.replace("    order by s.driver_id;", "    ;"),
        "no order for the new keys",
    ),
    "order_does_not_settle_ties": (
        PROGRAM.replace("order by s.driver_id", "order by s.home_depot"),
        "does not include driver_id",
    ),
    "keys_start_from_a_fixed_number": (
        PROGRAM.replace("retain next_sk &max_sk;", "retain next_sk 1000;"),
        "starts from 1000, not the highest key held",
    ),
    "keys_skip_numbers": (
        PROGRAM.replace("next_sk + 1;", "next_sk + 2;"),
        "adds 2, not one",
    ),
    "key_taken_before_the_counter_adds": (
        PROGRAM.replace(
            "    next_sk + 1;\n    driver_sk = next_sk;",
            "    driver_sk = next_sk;\n    next_sk + 1;",
        ),
        "read before it is added to",
    ),
    "key_taken_without_the_counter_adding": (
        PROGRAM.replace("    next_sk + 1;\n", ""),
        "the counter is read before it is added to",
    ),
    "change_is_not_column_against_column": (
        PROGRAM.replace(
            "s.home_depot ne t.home_depot",
            "upper(s.home_depot) ne t.home_depot",
        ),
        "comparing a column of the source",
    ),
    "closing_sets_a_column_new_versions_lack": (
        PROGRAM.replace(
            "current_flag = 'N'", "current_flag = 'N', closed_by = 'job'"
        ),
        "closed_by",
    ),
}


@pytest.mark.parametrize("name", PARTIAL)
def test_a_partial_pattern_or_a_missing_order_is_a_stub_that_says_why(
    name, tmp_path
):
    program, why = PARTIAL[name]
    assert program != PROGRAM
    assert why in stub_text(tmp_path, program)


def test_a_first_run_on_no_table_numbers_every_row_from_one(tmp_path):
    folder = tmp_path / "case"
    shutil.copytree(FIXTURE, folder)
    shutil.rmtree(folder / "sas_check" / "before")
    (folder / "sas_check" / "expected" / "dim_driver.csv").write_text(
        "driver_sk,driver_id,driver_name,home_depot,grade,valid_from,"
        "valid_to,current_flag\n"
        "1,D01,Asha Khan-Smith,North,3,2026-03-15,2099-12-31,Y\n"
        "2,D02,Ben Ode,North,3,2026-03-15,2099-12-31,Y\n"
        "3,D03,Cara Lin,,4,2026-03-15,2099-12-31,Y\n"
        "4,D04,Dev Rao,East,,2026-03-15,2099-12-31,Y\n"
        "5,D06,Fay Ng,South,1,2026-03-15,2099-12-31,Y\n"
        "6,D07,Gus Wen,West,2,2026-03-15,2099-12-31,Y\n"
    )
    result = check_sas(folder, tmp_path / "work")
    assert result.outcome("dim_driver") == ("pass", ""), result.message


DIGEST = (
    "    record_digest = put(md5(catx('|', home_depot, grade)), $hex32.);\n"
)


def test_a_digest_kept_in_the_table_is_built_and_flagged(tmp_path):
    import hashlib

    folder = tmp_path / "case"
    shutil.copytree(FIXTURE, folder)
    program = (folder / "code" / "driver_history.sas").read_text()
    program = program.replace(
        "    drop next_sk;\n", DIGEST + "    drop next_sk;\n"
    )
    (folder / "code" / "driver_history.sas").write_text(program)
    before = folder / "sas_check" / "before" / "dim_driver.csv"
    lines = before.read_text().splitlines()
    before.write_text(
        "\n".join(
            [lines[0] + ",record_digest"]
            + [f"{x},OLD{i}" for i, x in enumerate(lines[1:])]
        )
        + "\n"
    )
    expected = folder / "sas_check" / "expected" / "dim_driver.csv"
    out = expected.read_text().splitlines()
    rows = [out[0] + ",record_digest"]
    for i, line in enumerate(out[1:]):
        sk = int(line.split(",")[0])
        if sk <= 9:
            order = [1, 2, 3, 4, 5, 9].index(sk)
            rows.append(f"{line},OLD{order}")
            continue
        depot, grade = line.split(",")[3:5]
        digest = hashlib.md5(f"{depot}|{grade}".encode()).hexdigest()
        rows.append(f"{line},{digest.upper()}")
    expected.write_text("\n".join(rows) + "\n")
    result = check_sas(folder, tmp_path / "work")
    assert result.outcome("dim_driver") == ("pass", ""), result.message
    project = tmp_path / "work" / "project"
    assert "history-digest" in (project / "report.md").read_text()
    text = (project / "models/marts/dim_driver.sql").read_text()
    found = bigquery_text(text, True)
    sqlglot.parse_one(found, dialect="bigquery")
    assert "to_hex(md5(array_to_string(" in "".join(found.split())
    assert "concat_ws" not in found
