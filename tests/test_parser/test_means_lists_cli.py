"""The columns of PROC MEANS and SUMMARY with ID, DESCENDING, variable
lists, and the LEVELS and WAYS options, as SAS 9.4 documents them. Every
program is an invented bus company one.
"""

import pytest

from tests.test_parser.test_transpose_columns_cli import made, names
from tests.test_parser.test_user_program_lineage import parse

TRIPS = """\
data trips;
  input depot $ route $ driver $ fare1 fare2 miles;
  datalines;
d1 r1 kay 2 3 10
d1 r2 lee 4 5 12
;
run;
"""


def test_id_columns_pass_through(tmp_path):
    code = TRIPS + (
        "proc means data=trips noprint; class depot; id driver; var miles;\n"
        "  output out=mart.o mean=m;\n"
        "run;\n"
    )

    columns, gaps = made(tmp_path, code)

    assert gaps == []
    assert set(columns) == {"depot", "driver", "_type_", "_freq_", "m"}
    assert columns["driver"] == {"driver"}


def test_numbered_lists_and_lists_by_type(tmp_path):
    code = TRIPS + (
        "proc summary data=trips; class _character_; var fare1-fare2;\n"
        "  output out=mart.o sum=s1-s2;\n"
        "run;\n"
        "proc means data=trips noprint descending; by depot;\n"
        "  output out=mart.p max= / levels ways;\n"
        "run;\n"
    )

    assert names(tmp_path, code) == (
        {"depot", "route", "driver", "_type_", "_freq_", "s1", "s2"},
        [],
    )
    (tmp_path / "p").mkdir()
    assert names(tmp_path / "p", code, "p") == (
        {
            "depot", "_type_", "_freq_", "_level_", "_way_",
            "fare1", "fare2", "miles",
        },
        [],
    )  # fmt: skip


def test_what_only_picks_rows_stops_no_column(tmp_path):
    code = TRIPS + (
        "proc means data=trips noprint nway; format depot $8.;\n"
        "  var miles; output out=mart.o mean=m;\n"
        "run;\n"
    )

    assert names(tmp_path, code) == ({"_type_", "_freq_", "m"}, [])


def test_a_padded_range_keeps_its_zeros(tmp_path):
    code = (
        "data t; input g $ k08 k09 k10; datalines;\n"
        "x 1 2 3\n"
        ";\n"
        "run;\n"
        "proc means data=t noprint; class g; var k08-k10;\n"
        "  output out=mart.o sum=;\n"
        "run;\n"
        "proc means data=t noprint; var k08-k09;\n"
        "  output out=mart.p sum=s01-s02;\n"
        "run;\n"
        "proc means data=lib.x noprint; var k08-k10;\n"
        "  output out=mart.q sum=;\n"
        "run;\n"
        "proc transpose data=t out=mart.r; by g; var k08-k10; run;\n"
    )
    stats = {"_type_", "_freq_"}

    assert names(tmp_path, code) == ({"g", "k08", "k09", "k10"} | stats, [])
    (tmp_path / "p").mkdir()
    assert names(tmp_path / "p", code, "p") == ({"s01", "s02"} | stats, [])
    (tmp_path / "q").mkdir()
    assert names(tmp_path / "q", code, "q")[0] == {"k08", "k09", "k10"} | stats
    (tmp_path / "r").mkdir()
    assert names(tmp_path / "r", code, "r") == ({"g", "_name_", "col1"}, [])


def test_a_range_counts_down(tmp_path):
    code = TRIPS + (
        "proc means data=trips noprint; var fare2-fare1;\n"
        "  output out=mart.o sum=;\n"
        "run;\n"
    )

    assert names(tmp_path, code) == (
        {"fare1", "fare2", "_type_", "_freq_"},
        [],
    )


@pytest.mark.parametrize(
    "said",
    ["title2 'Depots'", "goptions reset=all", "ods select none"],
)
def test_a_global_statement_inside_a_step_changes_no_column(tmp_path, said):
    step = (
        "data work.t; set src.trips(keep=fare); run;\n"
        f"proc means data=work.t noprint; {said}; var fare;\n"
        "output out=mart.o sum=total; run;\n"
    )

    p = parse(tmp_path, {"j.sas": step})

    o = next(t["id"] for t in p["tables"] if t["name"].lower() == "o")
    assert sorted(
        c["name"].lower() for c in p["columns"] if c["table_id"] == o
    ) == ["_freq_", "_type_", "total"]
    assert [g for g in p["gaps"] if g["table_id"] == o] == []


@pytest.mark.parametrize("asked", ["noduprec", "nodupkey noequals"])
def test_dupout_has_the_columns_whatever_picks_the_rows(tmp_path, asked):
    code = (
        "data work.t; set src.trips(keep=depot fare); run;\n"
        f"proc sort data=work.t out=work.n {asked} dupout=mart.o;\n"
        "by depot; run;\n"
    )

    p = parse(tmp_path, {"j.sas": code})

    o = next(t["id"] for t in p["tables"] if t["name"].lower() == "o")
    assert sorted(
        c["name"].lower() for c in p["columns"] if c["table_id"] == o
    ) == ["depot", "fare"]
    assert [g for g in p["gaps"] if g["table_id"] == o] == []
