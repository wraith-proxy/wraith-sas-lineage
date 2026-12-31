"""The checked SQL of docs/questions.md, run on the bus estate.

The SQL is read out of the page. Every expected answer is worked out by
hand from the bus jobs in tests/fixtures/bus/jobs or from the answer key.
"""

import csv
import json
import re
import sqlite3
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main as parse_main
from sas_lineage.schema_mapper.cli import main as map_main

_ROOT = Path(__file__).parents[1]
_BUS = _ROOT / "tests" / "fixtures" / "bus"
_PAGE = (_ROOT / "docs" / "questions.md").read_text()
_PAIRS = dict(
    re.findall(
        r"^## ([^\n]+)\n(?:(?!^## ).)*?^```sql\n(.*?)^```",
        _PAGE,
        re.M | re.S,
    )
)
# Two jobs are left without an owner.
_UNOWNED = {"MART_DIM_STOP", "MART_ADHOC_NAMES"}
_CSV = "FILE./landing/bus/naptan/naptan_stops_20261212.csv"
_NOC = "FILE./landing/bus/reference/noc_operators.csv"


@pytest.fixture(scope="module")
def database(tmp_path_factory):
    out = tmp_path_factory.mktemp("questions")
    jobs = [p.stem for p in (_BUS / "jobs").glob("*.sas")]
    with (out / "owners.csv").open("w", newline="") as fh:
        rows = csv.writer(fh)
        rows.writerow(["job", "owner", "domain"])
        for job in sorted({*jobs, "MART_DIM_DAY_TYPE"} - _UNOWNED):
            rows.writerow([job, "bus-team", "bus"])
    runner = CliRunner()
    for command, args in (
        (
            parse_main,
            [
                "--code-dir",
                _BUS / "jobs",
                "--log-dir",
                _BUS / "logs",
                "--metadata-run",
                next((_BUS / "metadata_run").iterdir()),
                "--estate",
                "bus",
                "--output",
                out / "p.json",
                "--report",
                out / "r.json",
            ],
        ),
        (
            map_main,
            [
                "--provenance",
                out / "p.json",
                "--db",
                out / "lineage.db",
                "--contracts-dir",
                out / "contracts",
                "--gaps",
                out / "gaps.json",
                "--owners",
                out / "owners.csv",
            ],
        ),
    ):
        result = runner.invoke(command, [str(a) for a in args])
        assert result.exit_code == 0, result.output
    connection = sqlite3.connect(
        f"file:{out / 'lineage.db'}?mode=ro", uri=True
    )
    connection.row_factory = sqlite3.Row
    yield connection
    connection.close()


def ask(database, question, **parameters):
    return [dict(r) for r in database.execute(_PAIRS[question], parameters)]


def _short(name):
    """A WORK table's name is made up by SAS, so only say it is one."""
    library, _, rest = name.partition(".")
    if library.upper() == "WORK":
        return f"work.{rest.rpartition('.')[2]}"
    return name


def _of(rows, kind):
    return [r for r in rows if r["kind"] == kind]


def _hops(rows):
    return {
        (_short(r["column_name"]), _short(r["comes_from"]))
        for r in _of(rows, "hop")
    }


def _locality_back_to_the_file(column):
    """STG_STOPS cleanses, dedupes and loads; ODS_STOP keeps history."""
    return {
        ("ODS.STOP." + column, "STG.STOPS." + column),
        ("STG.STOPS." + column, "work." + column),
        ("RAW.NAPTAN_STOPS." + column, "work." + column),
        ("RAW.NAPTAN_STOPS." + column, f"{_CSV}.{column}"),
    }


def test_the_page_holds_six_pairs():
    assert list(_PAIRS) == [
        "Where does a column come from?",
        "What depends on a column?",
        "Which job writes a table?",
        "Which columns have no known type?",
        "Which tables have no owner?",
        "Which Flags touch a table?",
    ]


def test_a_column_is_followed_through_work_tables_to_the_file(database):
    rows = ask(
        database,
        "Where does a column come from?",
        column="mart.dim_stop.stop_name",
    )

    assert _hops(rows) == {
        ("MART.DIM_STOP.STOP_NAME", "work.STOP_NAME"),
        ("MART.DIM_STOP.STOP_NAME", "ODS.STOP.STOP_NAME"),
        ("ODS.STOP.STOP_NAME", "STG.STOPS.STOP_NAME"),
        ("STG.STOPS.STOP_NAME", "work.STOP_NAME"),
        ("STG.STOPS.STOP_NAME", "RAW.NAPTAN_STOPS.COMMON_NAME"),
        ("RAW.NAPTAN_STOPS.COMMON_NAME", "work.COMMON_NAME"),
        ("RAW.NAPTAN_STOPS.COMMON_NAME", f"{_CSV}.COMMON_NAME"),
    }
    assert "propcase(strip(COMMON_NAME))" in {r["detail"] for r in rows}
    assert [r["column_name"] for r in _of(rows, "end")] == [
        f"{_CSV}.COMMON_NAME"
    ]
    assert not _of(rows, "gap")


def test_a_gap_on_the_way_is_said_with_the_table_it_goes_on_to(database):
    rows = ask(
        database,
        "Where does a column come from?",
        column="MART.STOP_AREAS.HOME_AREA",
    )

    # HOME_AREA = &AREA_COL, after a macro that may have changed AREA_COL.
    assert {
        ("MART.STOP_AREAS.HOME_AREA", "ODS.STOP.LOCALITY_NAME"),
        *_locality_back_to_the_file("LOCALITY_NAME"),
    } <= _hops(rows)
    [gap] = _of(rows, "gap")
    assert gap["column_name"] == "MART.STOP_AREAS.HOME_AREA"
    assert gap["comes_from"] == "goes on to ODS.STOP"
    assert gap["job"] == "MART_ADHOC_NAMES"
    assert gap["detail"].startswith("step_not_read: ")


def test_a_gap_that_knows_no_table_says_the_way_is_unknown(database):
    # `set &SRC`, and SRC comes from the data. Only `keep=` names a column.
    rows = ask(
        database,
        "Where does a column come from?",
        column="MART.PICKED_STOPS.ATCO_CODE",
    )

    # the column's own Gap, and the table's: `&src` may name a second table
    gaps = _of(rows, "gap")
    assert sorted(g["column_name"] for g in gaps) == [
        "MART.PICKED_STOPS (column not known)",
        "MART.PICKED_STOPS.ATCO_CODE",
    ]
    assert {g["comes_from"] for g in gaps} == {"unknown"}
    assert not _of(rows, "hop")


def test_a_circle_ends_and_a_gap_on_the_table_is_said(database):
    # RUN_TOTAL = sum(RUN_TOTAL, JOURNEY_COUNT)
    rows = ask(
        database,
        "Where does a column come from?",
        column="MART.LINE_RUNNING.RUN_TOTAL",
    )

    assert {
        ("MART.LINE_RUNNING.RUN_TOTAL", "MART.LINE_RUNNING.RUN_TOTAL"),
        ("MART.LINE_RUNNING.RUN_TOTAL", "work.JOURNEY_COUNT"),
        (
            "MART.LINE_RUNNING.RUN_TOTAL",
            "MART.LINE_PUNCTUALITY_DAILY.JOURNEY_COUNT",
        ),
    } <= _hops(rows)
    assert "MART.LINE_RUNNING (column not known)" in {
        r["column_name"] for r in _of(rows, "gap")
    }


def test_a_name_that_is_not_there_is_said(database):
    rows = ask(
        database, "Where does a column come from?", column="MART.NO.SUCH"
    )

    assert [r["kind"] for r in rows] == ["not in the database"]


def test_what_depends_on_a_column(database, bus_key):
    rows = ask(
        database, "What depends on a column?", column="ODS.STOP.STOP_NAME"
    )

    # MART_DIM_STOP, MART_NAME_REFRESH and MART_SEARCH_NAME select it.
    listed = {r["name"] for r in _of(rows, "depends")}
    assert listed == {
        "MART.DIM_STOP.STOP_NAME",
        "MART.STOP_LABELS.STOP_NAME",
        "MART.SEARCH_NAME.SEARCH_NAME",
    }
    # A Gap reads ODS.STOP, and another reads a table nothing names.
    assert [r["name"] for r in _of(rows, "may depend")] == [
        "MART.STOP_AREAS.HOME_AREA"
    ]
    assert [r["name"] for r in _of(rows, "unknown")] == ["MART.PICKED_STOPS"]
    readers = {
        job for job, v in bus_key.items() if "ODS.STOP" in v["reads"]
    } - {"MART_DIM_STOP", "MART_NAME_REFRESH", "MART_SEARCH_NAME"}
    assert {r["job"] for r in _of(rows, "reads the table")} == readers


@pytest.fixture(scope="module")
def bus_key():
    return json.loads((_BUS / "expected_lineage.json").read_text())["jobs"]


@pytest.mark.parametrize(
    "table, jobs",
    [
        ("MART.DIM_STOP", ["MART_DIM_STOP"]),
        ("mart.picked_stops", ["MART_ADHOC_NAMES"]),
        ("TTSRC.TRIPS", [None]),
    ],
)
def test_which_job_writes_a_table(database, table, jobs):
    rows = ask(database, "Which job writes a table?", table=table)

    assert [r["job"] for r in rows] == jobs


def test_a_table_that_is_not_there_has_no_writer_row(database):
    assert ask(database, "Which job writes a table?", table="MART.NO") == []


def test_which_columns_have_no_known_type(database):
    rows = ask(database, "Which columns have no known type?")

    # The two landing files state no type: the `input` lists of
    # RAW_LOAD_STOPS and RAW_LOAD_OPERATORS.
    stops = (
        "ATCO_CODE NAPTAN_CODE COMMON_NAME LOCALITY_NAME LATITUDE "
        "LONGITUDE STOP_TYPE STOP_STATUS"
    )
    operators = (
        "NOC_CODE OPERATOR_NAME LICENCE_NAME TRANSPORT_MODE TRAFFIC_REGION"
    )
    assert sorted(f"{r['table_name']}.{r['column_name']}" for r in rows) == (
        sorted(
            [f"{_CSV}.{c}" for c in stops.split()]
            + [f"{_NOC}.{c}" for c in operators.split()]
        )
    )


def test_which_tables_have_no_owner(database):
    rows = ask(database, "Which tables have no owner?")

    sources = {
        _CSV,
        _NOC,
        "MART.LOAD_CONTROL",
        "TTSRC.CALENDAR",
        "TTSRC.ROUTES",
        "TTSRC.STOP_TIMES",
        "TTSRC.TRIPS",
        "VEHSRC.VEHICLE_ACTIVITY",
    }
    unowned = {
        "MART.DIM_STOP": "MART_DIM_STOP",
        "MART.PICKED_OPERATORS": "MART_ADHOC_NAMES",
        "MART.PICKED_STOPS": "MART_ADHOC_NAMES",
        "MART.PICKED_TRIPS": "MART_ADHOC_NAMES",
        "MART.STOP_AREAS": "MART_ADHOC_NAMES",
    }
    assert {r["table_name"]: r["written_by"] for r in rows} == {
        **dict.fromkeys(sources),
        **unowned,
    }
    assert len(rows) == len(sources) + len(unowned)


def test_which_flags_touch_a_table(database):
    rows = ask(database, "Which Flags touch a table?", table="MART.STOP_AREAS")

    # MART_ADHOC_NAMES: two `select into`, %bus_env, `set &SRC`, and
    # &AREA_COL in HOME_AREA.
    assert sorted((r["reason"], r["about"]) for r in rows) == [
        ("hand_written_code", "MART.STOP_AREAS.HOME_AREA"),
        ("hand_written_code", "job MART_ADHOC_NAMES"),
        ("hand_written_code", "job MART_ADHOC_NAMES"),
        ("hand_written_code", "job MART_ADHOC_NAMES"),
        ("macro_unresolved", "job MART_ADHOC_NAMES"),
    ]
