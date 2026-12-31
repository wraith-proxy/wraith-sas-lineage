"""SAS labels as column facts (#222)."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main as sas_parse
from tests.test_parser.test_log_listing import _columns

_BUS = Path(__file__).parents[1] / "fixtures" / "bus"
_RUN = next((_BUS / "metadata_run").iterdir())

_PROGRAM = """\
libname mart "/data/mart";
%let year = 2025;
data mart.fares;
    set raw.tickets;
    label takings = "Takings; cash & card"
          route='L''arrêt {{ n }}'
          depot_code = 'Depot code'
          seats = "Seats in &year"
          gone = ' '
          note = "Seats in &unset";
    attrib driver label='Driver "on duty"' length=$20;
    keep takings route depot_code seats gone driver note;
run;
proc sql;
    create table mart.stops as
    select takings as paid label='Paid by riders',
           route
    from mart.fares;
    create table mart.depots
        (depot char(4) label='Home depot', bays num label='BAYS');
quit;
proc datasets lib=mart;
    modify stops;
    label route='Route as riders see it';
quit;
"""

# by hand from the SAS above; None is a column that says nothing
_WANT = {
    "FARES.TAKINGS": "Takings; cash & card",
    "FARES.ROUTE": "L'arrêt {{ n }}",
    "FARES.DEPOT_CODE": None,
    "FARES.SEATS": "Seats in 2025",
    "FARES.GONE": None,
    "FARES.NOTE": "Seats in &unset",
    "FARES.DRIVER": 'Driver "on duty"',
    "STOPS.PAID": "Paid by riders",
    "STOPS.ROUTE": "Route as riders see it",
    "DEPOTS.DEPOT": "Home depot",
    "DEPOTS.BAYS": None,
}


def _parse(tmp_path: Path, *args: str) -> dict:
    out = tmp_path / "provenance.json"
    result = CliRunner().invoke(
        sas_parse,
        [
            *args,
            "--output",
            str(out),
            "--report",
            str(tmp_path / "report.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text())


def _named(data: dict) -> dict[str, dict]:
    tables = {t["id"]: t["name"] for t in data["tables"]}
    return {
        f"{tables[c['table_id']]}.{c['name']}".upper(): c
        for c in data["columns"]
    }


def _job(tmp_path: Path, code: str, *args: str) -> dict[str, dict]:
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "job.sas").write_text(code)
    data = _parse(tmp_path, "--code-dir", str(tmp_path / "code"), *args)
    return _named(data)


def test_a_user_program_states_labels(tmp_path):
    columns = _job(tmp_path, _PROGRAM)

    assert {n: columns[n].get("label") for n in _WANT} == _WANT
    assert columns["FARES.TAKINGS"]["label_evidence"] == "code_statement"
    assert "label_evidence" not in columns["FARES.GONE"]


def test_a_format_with_decimals_names_no_column(tmp_path):
    columns = _job(
        tmp_path,
        "data mart.r;\n"
        "  set stg.r(keep=takings on_time);\n"
        "  extra = takings + on_time;\n"
        "  format takings comma12.2 on_time percent8.1 extra 8.2;\n"
        "run;\n",
    )

    assert not [n for n in columns if n.endswith(("COMMA12", "PERCENT8"))]


_DI_JOB = """\
/*=====
 * Step:          Table Loader          A1.B1
 * Source Table:  takings - stg.takings  A1.C1
 * Target Table:  daily - mart.daily     A1.C2
 *=====*/
%let _OUTPUT = mart.daily;
%let _OUTPUT1 = mart.daily;
%let _OUTPUT1_col0_name = fare;
%let _OUTPUT1_col0_label = %nrquote(Fare paid %(pence%));
%let _OUTPUT1_col1_name = day_no;
%let _OUTPUT1_col1_label = Day No;
%let _OUTPUT1_col2_name = on_time;
%let _OUTPUT1_col2_label = %nrquote(% on time);
data mart.daily;
    set stg.takings;
    attrib fare length=8 label='Fare paid (pence)';
    attrib day_no length=8 label='DAY_NO';
    attrib zone length=$4 label='Fare zone';
run;
"""


def test_di_job_code_states_labels(tmp_path):
    columns = _job(tmp_path, _DI_JOB)

    assert columns["DAILY.FARE"]["label"] == "Fare paid (pence)"
    assert columns["DAILY.FARE"]["label_evidence"] == "di_macro"
    assert "label" not in columns["DAILY.DAY_NO"]


def test_a_heading_after_a_listing_is_no_label(tmp_path):
    code = "data mart.daily;\n    set stg.takings(keep=fare zone);\nrun;\n"
    log = _LOG.split("3    day_no")[0] + (
        "\n                                          Sort Information\n"
        "\n                                                 The SAS System\n"
    )
    columns = _columns(tmp_path, log, code)

    assert "label" not in columns["DAILY.ZONE"]


@pytest.mark.parametrize(
    "written, label",
    [
        ("'Seats &year'", "Seats &year"),
        ('"Seats &year"', "Seats 2025"),
        ('"Driver\'s seats &year"', "Driver's seats 2025"),
    ],
)
def test_a_single_quoted_label_stays_as_written(tmp_path, written, label):
    code = (
        "%let year = 2025;\ndata mart.daily;\n"
        "    set stg.takings(keep=seats);\n"
        f"    label seats={written};\nrun;\n"
    )
    assert _job(tmp_path, code)["DAILY.SEATS"]["label"] == label


def test_the_column_macros_alone_give_a_label(tmp_path):
    code = _DI_JOB.split("data mart.daily;")[0]
    columns = _job(tmp_path, code)

    assert columns["DAILY.FARE"]["label"] == "Fare paid (pence)"
    assert columns["DAILY.ON_TIME"]["label"] == "% on time"


_LOG = """\
                          The CONTENTS Procedure

Data Set Name        MART.DAILY             Observations          2

#    Variable    Type    Len    Format    Label

1    fare        Num       8    8.2       Fare the rider
                                          paid; in pence
2    zone        Char      4
3    day_no      Num       8              day no
"""


def test_a_listing_states_labels_and_wins(tmp_path):
    code = (
        "data mart.daily;\n    set stg.takings(keep=fare zone day_no);\nrun;\n"
    )
    columns = _columns(tmp_path, _LOG, code)

    assert columns["DAILY.FARE"]["label"] == "Fare the rider paid; in pence"
    assert columns["DAILY.FARE"]["label_evidence"] == "proc_contents"
    assert columns["DAILY.FARE"]["format"] == "8.2"
    assert "label" not in columns["DAILY.ZONE"]
    assert "label" not in columns["DAILY.DAY_NO"]


def test_every_bus_column_has_the_label_of_the_key(tmp_path):
    data = _parse(
        tmp_path,
        "--code-dir",
        str(_BUS / "jobs"),
        "--metadata-run",
        str(_RUN),
    )
    tables = {t["id"]: t for t in data["tables"]}
    columns = {
        f"{tables[c['table_id']]['libref']}."
        f"{tables[c['table_id']]['name']}.{c['name']}".upper(): c
        for c in data["columns"]
    }
    key = json.loads((_BUS / "expected_lineage.json").read_text())
    want = {n: c.get("label") for n, c in key["column_formats"].items()}
    found = {n: columns[n] for n in want.keys() & columns.keys()}

    assert len(found) > 200
    assert {n: c.get("label") for n, c in found.items()} == {
        n: want[n] for n in found
    }
    assert {c["label_evidence"] for c in found.values() if "label" in c} == {
        "metadata_run"
    }


@pytest.mark.parametrize("header", ["", "/*===*\n * Step: Load *\n *===*/\n"])
def test_a_label_with_no_equals_sign_names_no_column(tmp_path, header):
    code = (
        "libname mart '/m'; libname ods '/o';\n"
        f"{header}proc sql; create table mart.trips as select x 'One',"
        " k.x as y 'Day', sum(q) as z format=8. \"Total\","
        " case when x='a' then 'b' else 'c' end as c from ods.k as k; quit;\n"
    )
    columns = _job(tmp_path, code)

    assert {n.upper(): c.get("label") for n, c in columns.items()} == {
        "TRIPS.X": "One",
        "TRIPS.Y": "Day",
        "TRIPS.Z": "Total",
        "TRIPS.C": None,
        "K.X": None,
        "K.Q": None,
    }
