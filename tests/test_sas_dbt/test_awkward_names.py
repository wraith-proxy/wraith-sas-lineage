"""Table names that are not plain identifiers: dbt and CTE names are plain,
the warehouse keeps the SAS name."""

import re
import subprocess
import sys

import pytest

NAMES_PROGRAM = """\
proc sql;
    create table mart.'Trip Summary'n as
    select route_id, count(*) as trips
    from ods.'Trip Raw'n
    group by route_id;

    create table mart.'Trip_Summary'n as
    select route_id, max(delay_mins) as worst
    from ods.'Trip_Raw'n
    group by route_id;

    create table mart.'Late Report'n as
    select s.route_id, s.trips, w.worst
    from mart.'Trip Summary'n as s
    inner join mart.'Trip_Summary'n as w on s.route_id = w.route_id;

    create table mart.'Order'n as
    select route_id from ods.'Trip Raw'n where delay_mins > 5;
quit;
"""

WORDS_PROGRAM = """\
proc sql;
    create table mart.crew_roster as
    select Name, Date, 'End'n, 'Order'n, c.'Group'n
    from ods.crew as c
    where Name = 'Sam' or 'Order'n > 5
    order by 'Order'n;
quit;
"""

CREW = [
    {
        "Name": "Sam  ",
        "Date": "2026-01-02",
        "End": "late",
        "Order": 1,
        "Group": "A",
    },
    {
        "Name": "Lee",
        "Date": "2026-01-03",
        "End": "early",
        "Order": 9,
        "Group": "B",
    },
    {
        "Name": "Kim",
        "Date": "2026-01-04",
        "End": "mid",
        "Order": 2,
        "Group": "B",
    },
]

LITERALS_PROGRAM = """\
proc sql;
    create table mart.driver_names as
    select driver_id, 'Driver Name'n, 'Driver''s Pay'n as pay
    from ods.driver
    where 'Driver Name'n = 'Sam' and driver_id > 0;
quit;
"""

DRIVERS = [
    {"driver_id": 1, "Driver Name": "Sam  ", "Driver's Pay": 12},
    {"driver_id": 2, "Driver Name": "Lee", "Driver's Pay": 14},
]

TRIP_RAW = [
    {"route_id": "R1", "delay_mins": 7},
    {"route_id": "R1", "delay_mins": 3},
    {"route_id": "R2", "delay_mins": 9},
]
TRIP_UNDERSCORE = [
    {"route_id": "R1", "delay_mins": 40},
    {"route_id": "R2", "delay_mins": 50},
]


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(
        {
            "names.sas": NAMES_PROGRAM,
            "words.sas": WORDS_PROGRAM,
            "literals.sas": LITERALS_PROGRAM,
        },
        {
            "ods.trip_raw": TRIP_RAW,
            "ods.trip_raw_2": TRIP_UNDERSCORE,
            "ods.crew": CREW,
            "ods.driver": DRIVERS,
        },
    )


def test_the_warehouse_tables_keep_their_sas_names(built):
    assert built.build.returncode == 0, built.build.stdout
    assert sorted(
        (r["route_id"], r["trips"]) for r in built.rows("Trip Summary")
    ) == [("R1", 2), ("R2", 1)]
    assert sorted(
        (r["route_id"], r["worst"]) for r in built.rows("Trip_Summary")
    ) == [("R1", 40), ("R2", 50)]


def test_two_names_that_become_the_same_stay_two_models(built):
    late = sorted(built.rows("Late Report"), key=lambda r: r["route_id"])
    assert [(r["trips"], r["worst"]) for r in late] == [(2, 40), (1, 50)]


def test_dbt_and_cte_names_are_plain_identifiers(built):
    names = [
        p.stem for p in built.project.rglob("*.sql") if "macros" not in p.parts
    ]
    assert names
    assert all(n.replace("_", "a").isalnum() for n in names), names
    mart = built.file("models/marts/Late_Report.sql")
    ctes = re.findall(r"^(?:with )?(.+) as \($", mart, re.MULTILINE)
    assert len(ctes) == 3
    assert all(re.fullmatch(r"[A-Za-z_]\w*", c) for c in ctes), ctes


def test_a_table_named_like_a_sql_word_builds(built):
    assert sorted(r["route_id"] for r in built.rows("Order")) == ["R1", "R2"]


def test_sqlfluff_finds_nothing_in_the_awkwardly_named_project(built):
    done = subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", "."],
        cwd=built.project,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout


def test_sql_words_used_as_column_names_are_quoted_and_build(built):
    rows = built.rows("crew_roster")
    assert [(r["Name"], r["End"], r["Order"], r["Group"]) for r in rows] == [
        ("Sam", "late", 1, "A"),
        ("Lee", "early", 9, "B"),
    ]


def test_names_like_name_and_date_are_not_flagged_as_keywords(built):
    done = subprocess.run(
        [sys.executable, "-m", "sqlfluff", "lint", ".", "--rules", "RF04"],
        cwd=built.project,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout


def test_a_sas_name_literal_is_a_column_name_not_a_text_value(built):
    assert built.rows("driver_names") == [
        {"driver_id": 1, "Driver Name": "Sam", "pay": 12}
    ]


def test_programs_and_logs_are_read_as_utf8_then_latin1(tmp_path):
    from sas_lineage.dbt_project.cli import _logs, _read

    code = "create table mi.t as select délai from ods.trip;\n"
    utf8 = tmp_path / "a.sas"
    utf8.write_bytes(code.encode("utf-8"))
    latin = tmp_path / "b.sas"
    latin.write_bytes(code.encode("latin-1"))
    assert _read(utf8) == code
    assert _read(latin) == code
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "a.log").write_bytes("NOTE: délai\n".encode())
    assert _logs(tmp_path, logs, {"a.sas": code}) == {"a.sas": "NOTE: délai\n"}
