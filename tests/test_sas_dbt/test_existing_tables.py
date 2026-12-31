"""Tables that already hold rows: delete then load, append, and update then
insert by key. Each expected table is worked out by hand from SAS's rules."""

import csv
import datetime
import shutil
import sys
from pathlib import Path

import duckdb
import pytest

from .conftest import (
    check_sas,
    dbt_build,
    load_before,
    run_sas_dbt,
    write_inputs,
)

TODAY = datetime.date.today().isoformat()
YESTERDAY = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()

PROGRAM = """\
libname ods '/data/ods';
libname mi '/data/mi';

proc sql;
    delete from mi.route_boardings;
    insert into mi.route_boardings (route_id, boardings)
    select route_id, sum(riders) from ods.boarding group by route_id;
quit;

proc sql;
    create table work.new_trips as
    select trip_id, route_id, delay_mins from ods.trip
    where delay_mins is not null;
quit;
proc append base=mi.trip_log data=work.new_trips;
run;

proc sql;
    create table work.today_delays as
    select today() as load_date, route_id, sum(delay_mins) as total_delay
    from ods.trip group by route_id;
quit;
proc append base=mi.daily_delays data=work.today_delays;
run;

proc sql;
    create table work.changes as
    select route_id, fare, note from ods.fare_change;
quit;
proc sort data=work.changes out=work.changes_sorted;
    by route_id;
run;
data mi.fare_book;
    update mi.fare_book work.changes_sorted;
    by route_id;
run;
"""

INPUTS = {
    "ods.boarding": [
        {"route_id": "R1", "riders": 10},
        {"route_id": "R1", "riders": 5},
        {"route_id": "R2", "riders": 7},
    ],
    "ods.trip": [
        {"trip_id": 1, "route_id": "R1", "delay_mins": 5},
        {"trip_id": 2, "route_id": "R1", "delay_mins": 9},
        {"trip_id": 3, "route_id": "R2", "delay_mins": 2},
        {"trip_id": 4, "route_id": "R2", "delay_mins": ""},
    ],
    "ods.fare_change": [
        {"route_id": "R1", "fare": 2.75, "note": ""},
        {"route_id": "R2", "fare": "", "note": "new note"},
        {"route_id": "R4", "fare": 4.0, "note": "fresh"},
    ],
}

BEFORE = {
    "trip_log": [
        {"trip_id": 10, "route_id": "R1", "delay_mins": 3},
        {"trip_id": 11, "route_id": "R2", "delay_mins": 4},
    ],
    "daily_delays": [
        {"load_date": YESTERDAY, "route_id": "R1", "total_delay": 50},
        {"load_date": TODAY, "route_id": "R1", "total_delay": 777},
    ],
    "fare_book": [
        {"route_id": "R1", "fare": 2.5, "note": "old"},
        {"route_id": "R2", "fare": 3.0, "note": "keep"},
        {"route_id": "R3", "fare": 1.5, "note": "x"},
    ],
}

# SAS: delete empties the table, so only the new sums stay. An append adds
# the rows that have a delay (trip 4 has none). A rerun of the run date's
# rows replaces them: the 777 of today is gone. An update keeps a value the
# transaction leaves missing (R1's note, R2's fare), adds R4, leaves R3.
EXPECTED = {
    "route_boardings": [
        {"route_id": "R1", "boardings": 15},
        {"route_id": "R2", "boardings": 7},
    ],
    "trip_log": [
        *BEFORE["trip_log"],
        {"trip_id": 1, "route_id": "R1", "delay_mins": 5},
        {"trip_id": 2, "route_id": "R1", "delay_mins": 9},
        {"trip_id": 3, "route_id": "R2", "delay_mins": 2},
    ],
    "daily_delays": [
        BEFORE["daily_delays"][0],
        {"load_date": TODAY, "route_id": "R1", "total_delay": 14},
        {"load_date": TODAY, "route_id": "R2", "total_delay": 2},
    ],
    "fare_book": [
        {"route_id": "R1", "fare": 2.75, "note": "old"},
        {"route_id": "R2", "fare": 3.0, "note": "new note"},
        {"route_id": "R3", "fare": 1.5, "note": "x"},
        {"route_id": "R4", "fare": 4.0, "note": "fresh"},
    ],
}


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def folder_for(tmp_path: Path, program: str = PROGRAM, inputs=INPUTS) -> Path:
    folder = tmp_path / "case"
    (folder / "code").mkdir(parents=True)
    (folder / "code" / "run.sas").write_text(program)
    for name, rows in inputs.items():
        write_csv(folder / "sas_check" / "input" / f"{name}.csv", rows)
    for name, rows in BEFORE.items():
        write_csv(folder / "sas_check" / "before" / f"{name}.csv", rows)
    for name, rows in EXPECTED.items():
        write_csv(folder / "sas_check" / "expected" / f"{name}.csv", rows)
    return folder


@pytest.fixture(scope="module")
def checked(tmp_path_factory):
    base = tmp_path_factory.mktemp("existing")
    work = base / "work"
    return check_sas(folder_for(base), work), work / "project"


@pytest.mark.parametrize("target", sorted(EXPECTED))
def test_each_table_matches_sas_after_one_run(checked, target):
    result, _ = checked
    assert result.outcome(target) == ("pass", ""), result.message


def table(project: Path, name: str) -> list[tuple]:
    con = duckdb.connect(str(project / "dev.duckdb"), read_only=True)
    try:
        return sorted(
            con.execute(f'select * from main."{name}"').fetchall(),
            key=str,
        )
    finally:
        con.close()


def test_the_materialization_follows_the_kind_of_write(checked):
    _, project = checked
    marts = project / "models" / "marts"
    assert "materialized" not in (marts / "route_boardings.sql").read_text()
    log = (marts / "trip_log.sql").read_text()
    assert "'append' if on_duckdb() else 'merge'" in log
    daily = (marts / "daily_delays.sql").read_text()
    assert "'delete+insert' if on_duckdb() else 'insert_overwrite'" in daily
    assert "unique_key='load_date'" in daily
    book = (marts / "fare_book.sql").read_text()
    assert "incremental_strategy='merge'" in book
    assert "unique_key=['route_id']" in book


def test_the_readme_gives_the_one_command_that_loads_the_before_tables(
    checked,
):
    _, project = checked
    assert (
        "dbt run-operation load_before" in (project / "README.md").read_text()
    )


def test_an_append_with_no_period_is_flagged_and_one_with_is_not(checked):
    _, project = checked
    report = (project / "report.md").read_text()
    flagged = [x for x in report.splitlines() if "append-no-period" in x]
    assert len(flagged) == 1 and "mi.trip_log" in flagged[0]


def test_a_rerun_replaces_the_period_rows_and_adds_the_rest_again(
    checked, tmp_path
):
    _, built = checked
    project = tmp_path / "again"
    shutil.copytree(built, project)
    before = {n: table(project, n) for n in EXPECTED}
    again = dbt_build(project)
    assert "FAIL" in again.stdout
    assert table(project, "daily_delays") == before["daily_delays"]
    assert table(project, "fare_book") == before["fare_book"]
    assert table(project, "route_boardings") == before["route_boardings"]
    assert len(before["trip_log"]) == 5
    assert len(table(project, "trip_log")) == 8


def test_a_duplicate_incoming_key_fails_the_unique_test(tmp_path):
    twice = {
        **INPUTS,
        "ods.fare_change": [
            *INPUTS["ods.fare_change"],
            {"route_id": "R1", "fare": 9.0, "note": "again"},
        ],
    }
    folder = folder_for(tmp_path, inputs=twice)
    checked = check_sas(folder, tmp_path / "work")
    assert not checked.passed
    assert "unique_by" in checked.output
    lines = checked.output.splitlines()
    assert any("FAIL" in x and "unique_by_changes" in x for x in lines)
    assert any("SKIP" in x and "fare_book" in x for x in lines)


RUN_DATE = """\
%let run_day = %sysfunc(today());
proc sql;
    create table work.picked as
    select &run_day as load_date, route_id, count(*) as trips
    from ods.trip group by route_id;
quit;
proc append base=mi.run_trips data=work.picked;
run;
"""


def test_a_number_period_from_the_run_date_replaces_its_rows_on_a_rerun(
    tmp_path,
):
    result, project = run_sas_dbt({"run.sas": RUN_DATE}, tmp_path)
    assert result.exit_code == 0, result.output
    write_inputs(project, {"ods.trip": INPUTS["ods.trip"]})
    write_csv(
        project / "sas_check" / "before" / "run_trips.csv",
        [{"load_date": 23000, "route_id": "R1", "trips": 99}],
    )
    assert load_before(project).returncode == 0
    first = dbt_build(project, "--vars", "{run_date: '2024-03-15'}")
    assert first.returncode == 0, first.stdout
    once = table(project, "run_trips")
    assert once == [
        (23000, "R1", 99),
        (23450, "R1", 2),
        (23450, "R2", 2),
    ]
    dbt_build(project, "--vars", "{run_date: '2024-03-15'}")
    assert table(project, "run_trips") == once
    model = (project / "models/marts/run_trips.sql").read_text()
    assert "delete+insert' if on_duckdb() else 'merge'" in model
    assert "append-no-period" not in (project / "report.md").read_text()
    assert "BigQuery cannot overwrite" in (project / "report.md").read_text()


def test_duckdb_can_merge():
    assert tuple(int(p) for p in duckdb.__version__.split(".")[:2]) >= (1, 4)
    assert shutil.which(sys.executable)


STUBS = {
    "force_with_other_columns": (
        "proc sql;\n    create table work.b as select trip_id, route_id "
        "from ods.trip;\nquit;\n"
        "proc append base=mi.trip_log data=work.b force;\nrun;\n",
        "force",
    ),
    "delete_with_no_load": (
        "proc sql;\n    delete from mi.route_boardings;\nquit;\n",
        "nothing in this PROC SQL loads it",
    ),
    "load_without_columns": (
        "proc sql;\n    delete from mi.route_boardings;\n"
        "    insert into mi.route_boardings\n"
        "    select route_id, riders from ods.boarding;\nquit;\n",
        "does not list its columns",
    ),
    "partial_delete": (
        "proc sql;\n    delete from mi.route_boardings where riders < 3;\n"
        "quit;\n",
        "not made in this program",
    ),
    "update_with_unknown_columns": (
        "data mi.fare_book;\n    update mi.fare_book ods.fare_change;\n"
        "    by route_id;\nrun;\n",
        "columns of fare_change are not known",
    ),
    "update_with_options_on_the_table": (
        "proc sql;\n    create table work.c as select route_id, fare "
        "from ods.fare_change;\nquit;\n"
        "data mi.fare_book;\n    update mi.fare_book(keep=fare) work.c;\n"
        "    by route_id;\nrun;\n",
        "options on fare_book are not translated",
    ),
}


@pytest.mark.parametrize("name", STUBS)
def test_what_cannot_be_certain_is_a_stub_that_says_why(name, tmp_path):
    program, why = STUBS[name]
    result, project = run_sas_dbt({f"{name}.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    stubs = "".join(
        s.read_text() for s in (project / "models/stubs").glob("*.sql")
    )
    assert "Stub:" in stubs and why in stubs


def only_update(tmp_path, inputs, before):
    program = PROGRAM.split("proc sql;\n    create table work.changes")[1]
    program = (
        "libname ods 'x';\nproc sql;\n    create table work.changes" + program
    )
    folder = tmp_path / "case"
    (folder / "code").mkdir(parents=True)
    (folder / "code" / "run.sas").write_text(program)
    for name, rows in inputs.items():
        write_csv(folder / "sas_check" / "input" / f"{name}.csv", rows)
    if before is not None:
        write_csv(folder / "sas_check" / "before" / "fare_book.csv", before)
    return folder


def test_a_missing_key_in_the_transaction_fails_a_test_that_names_it(
    tmp_path,
):
    changes = [
        *INPUTS["ods.fare_change"],
        {"route_id": "", "fare": 1.0, "note": "n"},
    ]
    folder = only_update(
        tmp_path, {"ods.fare_change": changes}, BEFORE["fare_book"]
    )
    checked = check_sas(folder, tmp_path / "work")
    assert not checked.passed
    lines = checked.output.splitlines()
    assert any("FAIL" in x and "no_missing_key" in x for x in lines)
    assert any("SKIP" in x and "fare_book" in x for x in lines)


def test_an_update_with_a_column_the_held_table_lacks_fails_the_build(
    tmp_path,
):
    folder = only_update(
        tmp_path,
        {"ods.fare_change": INPUTS["ods.fare_change"]},
        [{"route_id": "R1", "fare": 2.5}],
    )
    checked = check_sas(folder, tmp_path / "work")
    assert not checked.passed
    assert "fare_book" in checked.output and "ERROR" in checked.output


def test_an_append_to_a_table_not_there_yet_builds_the_added_rows(tmp_path):
    folder = folder_for(tmp_path)
    shutil.rmtree(folder / "sas_check" / "before")
    (folder / "sas_check" / "expected" / "trip_log.csv").write_text(
        "trip_id,route_id,delay_mins\n1,R1,5\n2,R1,9\n3,R2,2\n"
    )
    checked = check_sas(folder, tmp_path / "work")
    assert checked.outcome("trip_log") == ("pass", ""), checked.message
