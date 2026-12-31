"""`matches_sas`: the generated test that compares a final table with the
SAS output the user put in `sas_check/expected/`."""

import shutil
from pathlib import Path

import duckdb
import pytest

from .conftest import check_sas, dbt_build

CODE = """\
libname ods '/data/ods';
libname mi '/data/mi';

proc sql;
    create table mi.m_ok as
    select trip_id, route_id, fare, note, row_number from ods.trip;
    create table mi.m_wrong_decimal as
    select trip_id, route_id, fare, note from ods.trip;
    create table mi.m_missing_row as
    select trip_id, route_id, fare, note from ods.trip;
    create table mi.m_extra_row as
    select trip_id, route_id, fare, note from ods.trip;
    create table mi.m_missing_value as
    select trip_id, route_id, fare, note from ods.trip;
    create table mi.m_unchecked as
    select trip_id, route_id, fare, note from ods.trip;
    create table mi.m_extra_column as
    select trip_id, route_id, fare, note from ods.trip;
    create table mi.m_short_column as
    select trip_id, route_id, fare, note from ods.trip;
    create table mi.m_shuffled as
    select trip_id, route_id, fare, note from ods.trip;
    create table mi.m_blank_text as
    select trip_id, route_id, fare, note from ods.trip;
    create table mi.M_Upper as
    select trip_id, route_id, fare, note from ods.trip;
    create table mi.m_dupes as select route_id from ods.trip;
    create table mi.m_dupes_once as select route_id from ods.trip;
    create table mi.m_codes as
    select trip_id,
           case when route_id = '007' then 1 else 0 end as is_007,
           route_id,
           case when bay = '9' then 1 else 0 end as is_9,
           bay
    from ods.trip;
    create table mi.n_dec_pass as
    select id, cast(amt as decimal(10, 2)) as amt from ods.reading;
    create table mi.n_dec_fraction as
    select id, cast(amt as decimal(10, 2)) as amt from ods.reading;
    create table mi.n_int_fraction as select id from ods.reading;
    create table mi.n_int_point0 as select id from ods.reading;
    create table mi.n_big_int_ok as select big from ods.reading;
    create table mi.n_big_int as select big from ods.reading;
    create table mi.n_large as select large from ods.reading;
    create table mi.n_price as select price from ods.reading;
    create table mi.n_sum as select 0.1 + 0.2 as s from ods.reading;
    create table mi.n_digits as select digits from ods.reading;
    create table mi.n_third as select one / three as t from ods.reading;
    create table mi.n_sci_ok as select tiny from ods.reading;
    create table mi.n_sci_big as select large from ods.reading;
    create table mi.n_sci_fail as select tiny2 from ods.reading;
    create table mi.n_date_time as select day from ods.reading;
    create table mi.n_date_ok as select day from ods.reading;
    create table mi.n_bad_value as select id from ods.reading;
    create table mi.n_noise as select g, x + y as a, w + 0 as b from ods.pairs;
quit;
"""

READING = """\
id,big,amt,large,price,digits,one,three,tiny,tiny2,day
3,9007199254740992,2.50,1000000000001.0,1234567890.13,1234567.890123,\
1.0,3.0,1.5e-7,1.6e-7,2026-11-02
"""

PAIRS = """\
g,x,y,w
1,0.1,0.2,1.5
1,0.3,0.0,2.5
"""

INPUT = """\
trip_id,route_id,fare,note,bay,row_number
1,007,2.50,early,9,5
2,007,3.10,,12,6
3,12,0.10,late  ,9,7
"""

BASE = ["trip_id,route_id,fare,note", "1,007,2.50,early", "2,007,3.10,"]
FULL = [*BASE, "3,12,0.10,late"]

EXPECTED = {
    "m_ok": [
        "trip_id,route_id,fare,note,row_number",
        "1,007,2.50,early,5",
        "2,007,3.10,,6",
        "3,12,0.10,late,7",
    ],
    "m_wrong_decimal": [*BASE, "3,12,0.11,late"],
    "m_missing_row": BASE,
    "m_extra_row": [*FULL, "4,12,0.10,late"],
    "m_missing_value": [*BASE, "3,12,,late"],
    "m_extra_column": [
        "trip_id,route_id,fare,note,km",
        "1,007,2.50,early,1",
        "2,007,3.10,,1",
        "3,12,0.10,late,1",
    ],
    "m_short_column": [
        "trip_id,route_id,fare",
        "1,007,2.50",
        "2,007,3.10",
        "3,12,0.10",
    ],
    "m_shuffled": [
        "NOTE,Fare,ROUTE_ID,Trip_Id",
        "late,0.10,12,3",
        "early,2.50,007,1",
        ",3.10,007,2",
    ],
    "m_blank_text": [*BASE, '3,12,0.10,"late   "'],
    "m_upper": FULL,
    "m_dupes": ["route_id", "007", "007", "12"],
    "m_dupes_once": ["route_id", "007", "12"],
    "m_codes": [
        "trip_id,is_007,route_id,is_9,bay",
        "1,1,007,1,9",
        "2,1,007,0,12",
        "3,0,12,1,9",
    ],
}


EXPECTED.update(
    {
        "n_dec_pass": ["id,amt", "3,2.5"],
        "n_dec_fraction": ["id,amt", "3,2.504"],
        "n_int_fraction": ["id", "3.4"],
        "n_int_point0": ["id", "3.0"],
        "n_big_int_ok": ["big", "9007199254740992"],
        "n_big_int": ["big", "9007199254740993"],
        "n_large": ["large", "1000000000000"],
        "n_price": ["price", "1234567890.12"],
        "n_sum": ["s", "0.3"],
        "n_digits": ["digits", "1234567.89012"],
        "n_third": ["t", "0.333333333333"],
        "n_sci_ok": ["tiny", "1.5E-7"],
        "n_sci_big": ["large", "1.000000000001E12"],
        "n_sci_fail": ["tiny2", "1.5E-7"],
        "n_date_time": ["day", "2026-11-02 10:30:00"],
        "n_date_ok": ["day", "2026-11-02"],
        "n_bad_value": ["id", "abc"],
        "n_noise": ["g,a,b", "1,0.3,1.5", "1,0.3,2.5"],
    }
)


@pytest.fixture(scope="module")
def checked(tmp_path_factory):
    folder = tmp_path_factory.mktemp("folder")
    (folder / "code").mkdir()
    (folder / "code" / "main.sas").write_text(CODE)
    (folder / "sas_check" / "input").mkdir(parents=True)
    (folder / "sas_check" / "input" / "ods.trip.csv").write_text(INPUT)
    (folder / "sas_check" / "input" / "ods.reading.csv").write_text(READING)
    (folder / "sas_check" / "input" / "ods.pairs.csv").write_text(PAIRS)
    expected = folder / "sas_check" / "expected"
    expected.mkdir()
    for name, lines in EXPECTED.items():
        spelled = "M_UPPER" if name == "m_upper" else name
        (expected / f"{spelled}.csv").write_text("\n".join(lines) + "\n")
    work = tmp_path_factory.mktemp("work")
    result = check_sas(folder, work)
    result.project = work / "project"
    return result


@pytest.mark.parametrize(
    "target",
    ["m_ok", "m_shuffled", "m_blank_text", "M_Upper", "m_codes"]
    + [
        "n_dec_pass",
        "n_int_point0",
        "n_big_int_ok",
        "n_sum",
        "n_digits",
        "n_third",
        "n_sci_ok",
        "n_sci_big",
        "n_date_ok",
        "n_noise",
    ],
)
def test_passes_on_a_match(checked, target):
    assert checked.outcome(target)[0] == "pass"


@pytest.mark.parametrize(
    "target",
    [
        "m_wrong_decimal",
        "m_missing_row",
        "m_extra_row",
        "m_missing_value",
        "n_dec_fraction",
        "n_int_fraction",
        "n_big_int",
        "n_large",
        "n_price",
        "n_sci_fail",
        "n_date_time",
    ],
)
def test_fails_on_one_difference(checked, target):
    assert checked.outcome(target)[0] == "fail"


def test_duplicate_rows_are_counted(checked):
    assert checked.outcome("m_dupes")[0] == "pass"
    assert checked.outcome("m_dupes_once")[0] == "fail"


@pytest.mark.parametrize(
    "target, column",
    [("m_extra_column", "km"), ("m_short_column", "note")],
)
def test_a_column_on_one_side_only_is_named(checked, target, column):
    status, message = checked.outcome(target)
    assert status == "error"
    assert column in message


def test_one_failure_fails_the_check(checked):
    assert not checked.passed
    assert "m_wrong_decimal" in checked.message


def test_a_target_without_expected_file_is_passed_and_named(checked):
    assert checked.outcome("m_unchecked")[0] == "pass"
    assert "m_unchecked" in checked.output
    assert "not checked" in checked.output
    assert "m_ok" not in checked.output.split("not checked")[0][-40:]


def test_a_code_proved_text_column_keeps_its_zeros(checked):
    con = duckdb.connect(str(checked.project / "dev.duckdb"), read_only=True)
    try:
        rows = con.execute(
            "select route_id, bay from main.m_codes order by trip_id"
        ).fetchall()
    finally:
        con.close()
    assert rows == [("007", "9"), ("007", "12"), ("12", "9")]


def _tests_listed(project: Path) -> str:
    done = dbt_build(
        project,
        "--resource-type",
        "test",
        "--output",
        "name",
        command=("ls",),
    )
    assert done.returncode == 0, done.stdout
    return done.stdout


def test_matches_sas_is_enabled_only_for_duckdb(checked, tmp_path):
    marts = "models/marts/_marts__models.yml"
    text = (checked.project / marts).read_text()
    assert "target.type == ''duckdb''" in text
    assert "matches_sas_m_ok" in _tests_listed(checked.project)
    # BigQuery cannot be reached here: make the same condition false and
    # show dbt then leaves the tests out.
    project = tmp_path / "p"
    shutil.copytree(
        checked.project,
        project,
        ignore=shutil.ignore_patterns("target", "logs", "*.duckdb"),
    )
    (project / marts).write_text(text.replace("''duckdb''", "''bigquery''"))
    assert "matches_sas" not in _tests_listed(project)


def test_the_project_ignores_sas_check(checked):
    ignored = (checked.project / ".gitignore").read_text().split()
    assert "sas_check/" in ignored


def test_the_readme_explains_it(checked):
    readme = (checked.project / "README.md").read_text()
    assert "matches_sas" in readme and "sas_check/expected" in readme


def test_a_value_the_type_cannot_hold_is_named(checked):
    status, message = checked.outcome("n_bad_value")
    assert status == "error"
    assert "abc" in message and "id" in message
