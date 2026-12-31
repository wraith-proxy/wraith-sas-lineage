"""Types, lengths and formats from PROC CONTENTS in a log (#219)."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main

_CODE = """\
libname mart "/data/mart";
data mart.orders;
    set raw.orders;
    keep code amount ship_date note;
run;
data mart.items;
    set raw.items;
    keep code qty;
run;
data mart.loose;
    set mart.orders;
    keep code;
run;
"""

# Page heading between rows, a repeated header, a wrapped label.
_ORDERS = """\
                          The SAS System                         1
                      The CONTENTS Procedure

 Data Set Name        MART.ORDERS                Observations     3
 Member Type          DATA                       Variables        4

             Alphabetic List of Variables and Attributes

 #    Variable     Type    Len    Format       Informat     Label

 2    AMOUNT       Num       8    COMMA12.2
 1    CODE         Char      4    $4.          $4.          Order code,
                                                            wrapped on
^L                          The SAS System                         2
                      The CONTENTS Procedure

 #    Variable     Type    Len    Format       Informat     Label

 4    NOTE         Char     20                 $CHAR20.
 3    SHIP_DATE    Num       8    DATE9.
NOTE: PROCEDURE CONTENTS used (Total process time):
""".replace("^L", "\f")

# `data=mart._all_ varnum`.
_ITEMS = """\
                      The CONTENTS Procedure

                             Directory

 Libref         MART
 Engine         V9

 Data Set Name        MART.ITEMS                 Observations     3

                    Variables in Creation Order

     Variable    Type    Len

     CODE        Num       8
     QTY         Num       3
NOTE: PROCEDURE CONTENTS used (Total process time):
"""


def _columns(tmp_path: Path, log: str, code: str = _CODE) -> dict:
    for name, text in (("code/j.sas", code), ("logs/j.log", log)):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            "--code-dir",
            str(tmp_path / "code"),
            "--log-dir",
            str(tmp_path / "logs"),
            "--estate",
            "t",
            "--output",
            str(out),
            "--report",
            str(tmp_path / "r.json"),
        ],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(out.read_text())
    tables = {
        t["id"]: t["name"].upper()
        for t in data["tables"]
        if t["libref"].upper() == "MART"
    }
    return {
        f"{tables[c['table_id']]}.{c['name'].upper()}": c
        for c in data["columns"]
        if c["table_id"] in tables
    }


def _facts(column: dict) -> tuple:
    return (
        column["data_type"],
        column.get("length"),
        column.get("format"),
    )


def test_a_listing_describes_only_its_own_table(tmp_path):
    columns = _columns(tmp_path, _ORDERS + _ITEMS)

    assert _facts(columns["ORDERS.CODE"]) == ("CHAR", 4, "$4.")
    assert _facts(columns["ORDERS.AMOUNT"]) == ("NUM", 8, "COMMA12.2")
    assert _facts(columns["ORDERS.SHIP_DATE"]) == ("NUM", 8, "DATE9.")
    # Its only format is the informat, which is not one.
    assert _facts(columns["ORDERS.NOTE"]) == ("CHAR", 20, None)
    assert _facts(columns["ITEMS.CODE"]) == ("NUM", 8, None)
    assert _facts(columns["ITEMS.QTY"]) == ("NUM", 3, None)
    assert columns["ORDERS.CODE"]["format_evidence"] == "proc_contents"
    assert columns["ITEMS.CODE"]["length_evidence"] == "proc_contents"
    # No listing of LOOSE: it has what the table it is copied from has.
    assert _facts(columns["LOOSE.CODE"]) == ("CHAR", 4, "$4.")
    assert columns["LOOSE.CODE"]["length_evidence"] == "copy"


def test_a_listing_of_no_clear_table_types_by_name_only(tmp_path):
    rows = " #    Variable    Type    Len    Format\n 1    QTY  Num  3  Z3.\n"
    columns = _columns(tmp_path, rows)

    assert _facts(columns["ITEMS.QTY"]) == ("NUM", None, None)


def test_listings_of_one_table_that_disagree_say_nothing_of_it(tmp_path):
    again = _ITEMS.replace("QTY         Num       3", "QTY  Num  8")
    columns = _columns(tmp_path, _ITEMS + again)

    assert _facts(columns["ITEMS.QTY"]) == ("NUM", None, None)
    assert _facts(columns["ITEMS.CODE"]) == ("NUM", 8, None)


def test_a_blank_format_cell_says_there_is_no_format(tmp_path):
    log = (
        " Data Set Name        MART.ORDERS\n"
        " #    Variable    Type    Len    Format    Informat\n"
        " 1    amount      Num       8              BEST12.\n"
    )
    code = (
        'libname mart "/data/mart";\n'
        "data mart.orders; set raw.orders; format amount z8.;\n"
        " keep amount; run;\n"
    )
    columns = _columns(tmp_path, log, code)

    assert _facts(columns["ORDERS.AMOUNT"]) == ("NUM", 8, None)
    assert "format_evidence" not in columns["ORDERS.AMOUNT"]


def test_a_listing_wrapped_into_a_second_block(tmp_path):
    log = (
        " Data Set Name        MART.ORDERS\n"
        " #    Variable    Type    Len    Pos\n"
        " 2    amount      Num       8      4\n"
        " 1    code        Char      4      0\n"
        "^L                          The SAS System\n"
        " #    Format       Label\n"
        " 2    COMMA12.2    Amount\n"
        " 1\n"
        "NOTE: PROCEDURE CONTENTS used (Total process time):\n"
    ).replace("^L", "\f")
    columns = _columns(tmp_path, log)

    assert _facts(columns["ORDERS.AMOUNT"]) == ("NUM", 8, "COMMA12.2")
    assert _facts(columns["ORDERS.CODE"]) == ("CHAR", 4, None)


def test_a_listed_table_types_no_column_of_another_by_name(tmp_path):
    log = (
        " Data Set Name        RAW.S\n"
        " #    Variable    Type    Len\n"
        " 1    id          Char     10\n"
    )
    code = """\
proc sql;
    create table mart.t as select input(id, 8.) as id from raw.s;
    create table mart.q as select id from raw.other;
quit;
"""

    columns = _columns(tmp_path, log, code)

    assert columns["T.ID"]["data_type"] == "UNKNOWN"
    assert columns["Q.ID"]["data_type"] == "UNKNOWN"


_LISTED = (
    " Data Set Name        MART.ORDERS\n"
    " #    Variable    Type    Len    Format\n"
    " 1    amount      Num       8    COMMA12.2\n"
)
_MADE = "NOTE: The data set MART.ORDERS has 3 observations and 1 variables.\n"


@pytest.mark.parametrize(
    ("log", "format"),
    [
        (_LISTED + _MADE, None),
        (_LISTED + "NOTE: Table MART.ORDERS created, with 3 rows.\n", None),
        (_MADE + _LISTED, "COMMA12.2"),
        (_LISTED + _MADE + _LISTED, "COMMA12.2"),
        # Appending keeps what the table had.
        (
            _LISTED + "NOTE: Appending WORK.NEW to MART.ORDERS.\n" + _MADE,
            "COMMA12.2",
        ),
    ],
)
def test_a_listing_of_a_table_made_again_no_longer_counts(
    tmp_path, log, format
):
    code = "data mart.orders;\n    set raw.orders;\n    keep amount;\nrun;\n"

    columns = _columns(tmp_path, log, code)

    assert columns["ORDERS.AMOUNT"].get("format") == format
