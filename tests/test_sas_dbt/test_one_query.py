import re
import subprocess
import sys

import pytest
import yaml

from .conftest import run_sas_dbt

PROGRAM = """\
libname ods '/data/ods';
libname mi '/data/mi';

proc sql;
    create table mi.late_trips as
    select route_id, count(*) as late_trips
    from ods.trip
    where delay_mins >= 5 and status = 'LATE'
    group by route_id;
quit;
"""

TRIPS = [
    {"trip_id": 1, "route_id": "R1  ", "delay_mins": 7, "status": "LATE"},
    {"trip_id": 2, "route_id": "R1", "delay_mins": 9, "status": "LATE  "},
    {"trip_id": 3, "route_id": "R2", "delay_mins": 2, "status": "LATE"},
    {"trip_id": 4, "route_id": "R2", "delay_mins": 8, "status": "ONTIME"},
    {"trip_id": 5, "route_id": "R3", "delay_mins": 6, "status": "LATE"},
]


ROUTES_PROGRAM = """\
proc sql;
    create table mi.route_list as select * from ods.route;
    create table mi.long_routes as
    select route_id, km from mi.route_list where km > 10;
quit;
"""

BROKEN_PROGRAM = """\
proc sql;
    select from where;
    drop table mi.old;
quit;
%%% ;;; 'never closed
"""

ROUTES = [
    {"route_id": "R1   ", "km": 12, "name": "Harbour  "},
    {"route_id": "R2", "km": 8, "name": "Hill"},
]


REPEATS_PROGRAM = """\
proc sql;
    create table mi.pick as
    select trip_id from ods.trip where delay_mins > 5;
    create table mi.pick as
    select trip_id from ods.trip where delay_mins > 8;
    create table ods.shared as select trip_id from ods.trip;
    create table dw.shared as select route_id from ods.route;
    create table mart.Final_V2_USE_THIS as
    select Trip_ID, count(*) as Trip_Count from ods.trip group by Trip_ID;
quit;
"""

WORKING_PROGRAM = """\
proc sql;
    create table work.tmp as select trip_id from ods.trip;
    create table mi.from_tmp as select trip_id from work.tmp;
quit;
"""

UNQUALIFIED_PROGRAM = """\
proc sql;
    create table mi.trip_names as
    select trip_id, name
    from ods.trip as t inner join ods.route as r on t.route_id = r.route_id;
    create table mi.trips_on_long_routes as
    select trip_id from ods.trip
    where route_id in (select route_id from ods.route where km > 10);
quit;
"""

QUOTED_PROGRAM = """\
proc sql;
    create table mi.stop_names as
    select 'Weird Col'n, 'Odd Num'n from ods.stop
    where 'Weird Col'n like 'N%';
quit;
"""

STOPS = [
    {"Weird Col": "North  ", "Odd Num": 3},
    {"Weird Col": "South", "Odd Num": 4},
]


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(
        {
            "late_trips.sas": PROGRAM,
            "routes.sas": ROUTES_PROGRAM,
            "broken.sas": BROKEN_PROGRAM,
            "repeats.sas": REPEATS_PROGRAM,
            "working.sas": WORKING_PROGRAM,
            "unqualified.sas": UNQUALIFIED_PROGRAM,
            "quoted.sas": QUOTED_PROGRAM,
        },
        {"ods.trip": TRIPS, "ods.route": ROUTES, "ods.stop": STOPS},
    )


def test_dbt_build_passes_and_gives_the_rows_sas_would(built):
    assert built.build.returncode == 0, built.build.stdout
    rows = sorted(built.rows("late_trips"), key=lambda r: r["route_id"])
    assert rows == [
        {"route_id": "R1", "late_trips": 2},
        {"route_id": "R3", "late_trips": 1},
    ]


def test_sqlfluff_finds_nothing(built):
    done = subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", "."],
        cwd=built.project,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout


def test_mart_keeps_sas_names_and_staging_is_named_for_its_source(built):
    assert (built.project / "models/marts/late_trips.sql").exists()
    assert (built.project / "models/staging/ods/stg_ods__trips.sql").exists()
    mart = built.file("models/marts/late_trips.sql")
    assert "late_trips" in mart and "route_id" in mart


def test_every_ref_is_in_a_cte_at_the_top_and_the_last_line_is_final(built):
    mart = built.file("models/marts/late_trips.sql")
    assert mart.startswith("with ")
    assert mart.count("ref(") == 1
    assert mart.index("ref(") < mart.index("final as (")
    assert mart.rstrip().splitlines()[-1] == "select * from final"


def test_each_model_description_names_the_program_and_its_lines(built):
    docs = built.file("models/marts/_marts__models.yml")
    assert "late_trips.sas" in docs
    assert "lines 4 to 10" in docs
    staging = built.file("models/staging/ods/_ods__models.yml")
    assert "late_trips.sas" in staging


def test_a_read_of_a_table_the_program_wrote_is_a_ref_not_a_source(built):
    assert built.build.returncode == 0, built.build.stdout
    assert built.rows("long_routes") == [{"route_id": "R1", "km": 12}]
    mart = built.file("models/marts/long_routes.sql")
    assert "ref('route_list')" in mart
    assert "source(" not in mart


def test_a_table_read_whole_is_trimmed_by_asking_the_warehouse(built):
    names = {r["name"] for r in built.rows("route_list")}
    assert names == {"Harbour", "Hill"}


def test_every_statement_is_in_a_step_or_listed_even_when_the_sas_is_broken(
    built,
):
    found = re.search(
        r"(\d+) programs, (\d+) statements: (\d+) in (\d+) steps, "
        r"(\d+) in (\d+) Stubs, (\d+) not translated",
        built.sas_dbt_output,
    )
    programs, total, in_steps, _steps, in_stubs, _n, left = map(
        int, found.groups()
    )
    assert programs == 7
    assert total == in_steps + in_stubs + left
    assert left >= 3
    assert not (built.project / "models/marts/nothing.sql").exists()


def summary(built) -> dict[str, int]:
    found = re.search(
        r"(\d+) in (\d+) steps.*?; (\d+) flags; (\d+) models in the project, "
        r"(\d+) steps skipped",
        built.sas_dbt_output,
    )
    keys = ["in_steps", "steps", "flags", "models", "skipped"]
    return dict(zip(keys, map(int, found.groups())))


def test_a_table_written_twice_is_one_model_made_by_the_last_write(built):
    assert built.rows("pick") == [{"trip_id": 2}]
    assert built.file("models/marts/pick.sql").count("delay_mins > 8") == 1
    docs = yaml.safe_load(built.file("models/marts/_marts__models.yml"))
    names = [m["name"] for m in docs["models"]]
    assert len(names) == len(set(names))
    assert "pick" in names


def test_the_models_counted_are_the_models_written(built):
    docs = yaml.safe_load(built.file("models/marts/_marts__models.yml"))
    files = list((built.project / "models/marts").glob("*.sql"))
    assert summary(built)["models"] == len(files) == len(docs["models"])


def test_one_table_name_in_two_libraries_gives_two_prefixed_models_and_a_flag(
    built,
):
    marts = built.project / "models/marts"
    assert (marts / "ods_shared.sql").exists()
    assert (marts / "dw_shared.sql").exists()
    assert not (marts / "shared.sql").exists()
    assert summary(built)["flags"] >= 2


def test_target_and_column_names_keep_the_spelling_of_the_code(built):
    assert (built.project / "models/marts/Final_V2_USE_THIS.sql").exists()
    rows = built.rows("Final_V2_USE_THIS")
    assert set(rows[0]) == {"Trip_ID", "Trip_Count"}


def test_a_write_nothing_reads_is_skipped_and_named_in_the_output(built):
    counts = summary(built)
    assert counts["skipped"] == 1
    assert "skipped mi.pick" in built.sas_dbt_output


def test_a_working_table_is_folded_into_the_mart_that_reads_it(built):
    assert (built.project / "models/marts/from_tmp.sql").exists()
    assert not (built.project / "models/marts/tmp.sql").exists()
    assert "skipped work.tmp" not in built.sas_dbt_output
    assert {r["trip_id"] for r in built.rows("from_tmp")} == {1, 2, 3, 4, 5}


def test_a_join_and_a_subquery_with_unqualified_columns_build_and_lint_clean(
    built,
):
    assert built.build.returncode == 0, built.build.stdout
    assert sorted(r["name"] for r in built.rows("trip_names"))
    assert {r["trip_id"] for r in built.rows("trips_on_long_routes")} == {1, 2}
    done = subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", "models"],
        cwd=built.project,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout


def test_names_that_are_not_plain_identifiers_are_quoted(built):
    rows = built.rows("stop_names")
    assert rows == [{"Weird Col": "North", "Odd Num": 3}]


def test_a_model_sqlfluff_cannot_parse_is_named_in_the_output(tmp_path):
    sampled = PROGRAM.replace(
        "from ods.trip", "from ods.trip tablesample (50 percent)"
    )
    result, project = run_sas_dbt(
        {"a.sas": sampled, "b.sas": PROGRAM.replace("late_trips", "ok")},
        tmp_path,
    )
    assert result.exit_code == 0, result.output
    assert "not formatted: models/marts/late_trips.sql" in result.output
    assert "models/marts/ok.sql" not in result.output
    assert (project / "models/marts/late_trips.sql").exists()


def test_a_model_left_from_an_earlier_run_is_removed_if_unchanged(tmp_path):
    run_sas_dbt({"a.sas": PROGRAM}, tmp_path)
    (tmp_path / "code" / "a.sas").unlink()
    other = PROGRAM.replace("late_trips", "other_trips")
    result, project = run_sas_dbt({"b.sas": other}, tmp_path)
    assert not (project / "models/marts/late_trips.sql").exists()
    assert (project / "models/marts/other_trips.sql").exists()
