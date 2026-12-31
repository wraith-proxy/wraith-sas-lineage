"""A folder of programs that feed each other is one dbt project."""

import re

import pytest

from .conftest import check_sas, run_sas_dbt
from .test_several_writers import statuses

TRIPS = [
    {"trip_id": 1, "route_id": "R1", "delay_mins": 7},
    {"trip_id": 2, "route_id": "R1", "delay_mins": 9},
    {"trip_id": 3, "route_id": "R2", "delay_mins": 2},
    {"trip_id": 4, "route_id": "R3", "delay_mins": 6},
]

WRITER = """\
proc sql;
    create table mi.late_trips as
    select trip_id, route_id from ods.trip where delay_mins >= 5;
quit;
"""

READER = """\
proc sql;
    create table mi.late_by_route as
    select route_id, count(*) as n from MI.Late_Trips group by route_id;
quit;
"""

SURVEY = """\
proc survey data=ods.trip out=mi.survey_out;
run;
"""

AFTER_SURVEY = """\
proc sql;
    create table mi.after_survey as select trip_id from mi.survey_out;
quit;
"""

LAST_SURVEY = """\
proc sql;
    create table mi.last_survey as select trip_id from mi.after_survey;
quit;
"""

WORK_ONE = """\
proc sql;
    create table work.trips as select trip_id from ods.trip where trip_id < 3;
    create table mi.low_trips as select trip_id from work.trips;
quit;
"""

WORK_TWO = """\
proc sql;
    create table work.trips as select trip_id from ods.trip where trip_id > 2;
    create table mi.high_trips as select trip_id from work.trips;
quit;
"""


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(
        {
            "z_writer.sas": WRITER,
            "a_reader.sas": READER,
            "m_survey.sas": SURVEY,
            "b_after_survey.sas": AFTER_SURVEY,
            "y_last_survey.sas": LAST_SURVEY,
            "w_one.sas": WORK_ONE,
            "w_two.sas": WORK_TWO,
        },
        {"ods.trip": TRIPS},
    )


def test_a_program_reading_the_table_another_wrote_gets_its_rows(built):
    assert statuses(built.project) == {
        "stg_ods__trips": "success",
        "late_trips": "success",
        "late_by_route": "success",
        "survey_out": "error",
        "after_survey": "skipped",
        "last_survey": "skipped",
        "low_trips": "success",
        "high_trips": "success",
    }
    rows = {r["route_id"]: r["n"] for r in built.rows("late_by_route")}
    assert rows == {"R1": 2, "R3": 1}
    assert len(built.rows("late_trips")) == 3


def test_that_read_is_a_ref_to_the_model_and_not_a_source(built):
    sql = built.file("models/marts/late_by_route.sql")
    assert "ref('late_trips')" in sql
    assert "source(" not in sql
    assert not (built.project / "models/staging/mi").exists()


def test_a_reader_of_a_stub_from_another_program_names_the_stub(built):
    stub = built.file("models/stubs/survey_out.sql")
    assert "Needed by: after_survey" in stub
    report = built.file("report.md")
    assert "reads mi.survey_out, which is not a model" not in report
    assert "ref('survey_out')" in built.file("models/marts/after_survey.sql")


def test_the_report_says_which_stub_a_target_waits_for(built):
    targets = built.file("report.md").split("## Targets")[1].split("\n## ")[0]
    lines = {
        name: line
        for line in targets.splitlines()
        for name in ("after_survey", "last_survey", "late_trips")
        if f"as model {name} " in line
    }
    assert "waits for the Stub survey_out" in lines["after_survey"]
    assert "waits for the Stub survey_out" in lines["last_survey"]
    assert "waits for" not in lines["late_trips"]


def test_two_programs_with_work_trips_never_meet(built):
    assert sorted(r["trip_id"] for r in built.rows("low_trips")) == [1, 2]
    assert sorted(r["trip_id"] for r in built.rows("high_trips")) == [3, 4]


def project_files(project) -> dict[str, str]:
    return {
        path.relative_to(project).as_posix(): path.read_text()
        for path in sorted(project.rglob("*"))
        if path.is_file()
        and path.suffix in {".sql", ".yml"}
        and "target" not in path.parts
        and "dbt_packages" not in path.parts
    }


def test_renaming_the_files_gives_the_same_project(tmp_path):
    texts = [
        WRITER,
        READER,
        SURVEY,
        AFTER_SURVEY,
        LAST_SURVEY,
        WORK_ONE,
        WORK_TWO,
    ]
    names = "abcdefg"
    forward = {f"{n}.sas": t for n, t in zip(names, texts)}
    backward = {f"{n}.sas": t for n, t in zip(reversed(names), texts)}
    _, one = run_sas_dbt(forward, tmp_path / "first")
    _, two = run_sas_dbt(backward, tmp_path / "second")
    assert _nameless(project_files(one)) == _nameless(project_files(two))


def _nameless(files: dict[str, str]) -> dict[str, str]:
    return {k: re.sub(r"\b[a-g]\.sas", "FILE", v) for k, v in files.items()}


SAME_NAME = {
    "mi_trips.sas": """\
proc sql;
    create table mi.trips as
    select trip_id from ods.trip where trip_id < 3;
quit;
""",
    "rep_trips.sas": """\
proc sql;
    create table rep.trips as
    select trip_id from ods.trip where trip_id > 2;
quit;
""",
    "plain.sas": """\
proc sql;
    create table mi.plain as select trip_id from ods.trip;
quit;
""",
}


def test_two_targets_sharing_a_table_name_are_checked_by_model_name(tmp_path):
    folder = tmp_path / "check"
    (folder / "code").mkdir(parents=True)
    for name, text in SAME_NAME.items():
        (folder / "code" / name).write_text(text)
    for place, files in {
        "input": {"ods.trip": "trip_id\n1\n2\n3\n4\n"},
        "expected": {
            "mi_trips": "trip_id\n1\n2\n",
            "rep_trips": "trip_id\n3\n4\n",
            "plain": "trip_id\n1\n2\n3\n4\n",
        },
    }.items():
        (folder / "sas_check" / place).mkdir(parents=True)
        for name, text in files.items():
            (folder / "sas_check" / place / f"{name}.csv").write_text(text)
    result = check_sas(folder, tmp_path / "work")
    assert result.passed, result.message
    assert "not checked" not in result.output
    assert {k: v[0] for k, v in result.results.items()} == {
        "mi_trips": "pass",
        "rep_trips": "pass",
        "plain": "pass",
    }
