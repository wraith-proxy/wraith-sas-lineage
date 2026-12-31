"""`proc format` lookups through `sas-dbt` and DuckDB: typed in the program
(a CASE), from the shared catalogue seed, and from a `cntlin=` table.

The expected rows are worked out by hand from SAS's rules for one invented
bus company program whose per-region blocks are pasted three times. They
were derived once, by the author of the code; the independent second
derivation the ticket asks for has not been done.
"""

import csv
from pathlib import Path

import pytest

from .conftest import dbt_build, run_sas_dbt, write_inputs

FORMATS = """\
proc format;
  value $region 'N'='North' 'S'='South' 'E','W'='Coast' other='Unknown';
  value $mode 'B'='Bus' 'T'='Tram';
  value band low-<0='Early' 0='On time' 0<-<5='Slight' 5-<15='Late'
    15-high='Very late' other='Unknown';
run;
"""

BLOCKS = """\
libname ods '/data/ods';
libname mart '/data/mart';

%(formats)s
/* north */
data north;
  set ods.trip;
  where region = 'N';
  region_name = put(region, $region.);
  mode_name = put(mode, $mode.);
  lateness = put(minutes_late, band.);
  format region $region.;
  keep trip_id region_name mode_name lateness;
run;

/* south */
data south;
  set ods.trip;
  where region = 'S';
  region_name = put(region, $region.);
  mode_name = put(mode, $mode.);
  lateness = put(minutes_late, band.);
  format region $region.;
  keep trip_id region_name mode_name lateness;
run;

/* every other region */
data other;
  set ods.trip;
  where region not in ('N', 'S');
  region_name = put(region, $region.);
  mode_name = put(mode, $mode.);
  lateness = put(minutes_late, band.);
  format region $region.;
  keep trip_id region_name mode_name lateness;
run;

data mart.late_report;
  set north south other;
run;
"""

TRIPS = [
    {"trip_id": 1, "region": "N", "mode": "B", "minutes_late": -3},
    {"trip_id": 2, "region": "N", "mode": "T", "minutes_late": 0},
    {"trip_id": 3, "region": "N", "mode": "M", "minutes_late": 4},
    {"trip_id": 4, "region": "S", "mode": "B", "minutes_late": 5},
    {"trip_id": 5, "region": "S", "mode": "T", "minutes_late": 14},
    {"trip_id": 6, "region": "S", "mode": "B", "minutes_late": 15},
    {"trip_id": 7, "region": "E", "mode": "T", "minutes_late": 120},
    {"trip_id": 8, "region": "W", "mode": "M", "minutes_late": 1},
    {"trip_id": 9, "region": "X", "mode": "B", "minutes_late": 2},
    {"trip_id": 10, "region": "S", "mode": "T", "minutes_late": -1},
    {"trip_id": 11, "region": "", "mode": "T", "minutes_late": ""},
]

# Worked out by hand. Region: N North, S South, E and W Coast, anything
# else, a blank too, Unknown. Mode: B Bus, T Tram, no label for M, which
# stays M. Minutes late: below 0 Early, 0 On time, above 0 and below 5
# Slight, 5 up to but not 15 Late, 15 up Very late, a missing one Unknown
# (`low` holds no missing number, `other` holds it).
EXPECTED = [
    (1, "North", "Bus", "Early"),
    (2, "North", "Tram", "On time"),
    (3, "North", "M", "Slight"),
    (4, "South", "Bus", "Late"),
    (5, "South", "Tram", "Late"),
    (6, "South", "Bus", "Very late"),
    (7, "Coast", "Tram", "Very late"),
    (8, "Coast", "M", "Slight"),
    (9, "Unknown", "Bus", "Slight"),
    (10, "South", "Tram", "Early"),
    (11, "Unknown", "Tram", "Unknown"),
]

CNTLOUT = [
    ("REGION", "N", "N", "North", "C", "N", "N", ""),
    ("REGION", "S", "S", "South", "C", "N", "N", ""),
    ("REGION", "E", "E", "Coast", "C", "N", "N", ""),
    ("REGION", "W", "W", "Coast", "C", "N", "N", ""),
    ("REGION", "**OTHER**", "**OTHER**", "Unknown", "C", "N", "N", "O"),
    ("MODE", "B", "B", "Bus", "C", "N", "N", ""),
    ("MODE", "T", "T", "Tram", "C", "N", "N", ""),
    ("BAND", "LOW", "0", "Early", "N", "N", "Y", "L"),
    ("BAND", "0", "0", "On time", "N", "N", "N", ""),
    ("BAND", "0", "5", "Slight", "N", "Y", "Y", ""),
    ("BAND", "5", "15", "Late", "N", "N", "Y", ""),
    ("BAND", "15", "HIGH", "Very late", "N", "N", "N", "H"),
    ("BAND", "**OTHER**", "**OTHER**", "Unknown", "N", "N", "N", "O"),
]
KEYS = "FMTNAME START END LABEL TYPE SEXCL EEXCL HLO".split()


def _cntlout_rows(rows=CNTLOUT) -> list[dict]:
    return [dict(zip(KEYS, row)) for row in rows]


def _drop_seed(project: Path, rows: list[dict]) -> None:
    path = project / "seeds" / "sas_formats.csv"
    with path.open() as handle:
        header = next(csv.reader(handle))
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)


def _final(built) -> list[tuple]:
    return sorted(
        (r["trip_id"], r["region_name"], r["mode_name"], r["lateness"])
        for r in built.rows("late_report")
    )


@pytest.fixture(scope="module")
def typed(build_programs):
    program = BLOCKS % {"formats": FORMATS}
    return build_programs({"late.sas": program}, {"ods.trip": TRIPS})


def test_formats_typed_in_the_program_are_one_case_each(typed):
    assert typed.build.returncode == 0, typed.build.stdout
    assert _final(typed) == EXPECTED


def test_a_typed_format_needs_no_seed(typed):
    assert not (typed.project / "seeds").exists()
    sql = typed.file("models/marts/late_report.sql")
    assert "case" in sql and "sas_format_lookup" not in sql


@pytest.fixture(scope="module")
def catalogue(tmp_path_factory):
    work = tmp_path_factory.mktemp("catalogue")
    program = BLOCKS % {"formats": ""}
    result, project = run_sas_dbt({"late.sas": program}, work)
    assert result.exit_code == 0, result.output
    write_inputs(project, {"ods.trip": TRIPS})
    _drop_seed(project, _cntlout_rows())
    from .conftest import Built

    built = Built(project, result.output)
    built.build = dbt_build(project)
    return built


def test_the_catalogue_seed_gives_the_same_table(catalogue):
    assert catalogue.build.returncode == 0, catalogue.build.stdout
    assert _final(catalogue) == EXPECTED


def test_the_seed_is_written_with_headers_only(tmp_path):
    result, project = run_sas_dbt(
        {"late.sas": BLOCKS % {"formats": ""}}, tmp_path
    )
    assert result.exit_code == 0, result.output
    seed = (project / "seeds" / "sas_formats.csv").read_text()
    header, *rows = seed.splitlines()
    assert rows == []
    assert header.split(",")[:4] == ["FMTNAME", "START", "END", "LABEL"]
    assert "HLO" in header.split(",") and "SEXCL" in header.split(",")


def test_an_empty_seed_fails_naming_the_formats_it_lacks(tmp_path):
    result, project = run_sas_dbt(
        {"late.sas": BLOCKS % {"formats": ""}}, tmp_path
    )
    write_inputs(project, {"ods.trip": TRIPS})
    run = dbt_build(project)
    assert run.returncode != 0
    assert "sas_formats_known" in run.stdout
    for name in ("$REGION", "$MODE", "BAND"):
        assert name in run.stdout


def test_a_seed_missing_one_format_names_only_that_one(tmp_path):
    result, project = run_sas_dbt(
        {"late.sas": BLOCKS % {"formats": ""}}, tmp_path
    )
    write_inputs(project, {"ods.trip": TRIPS})
    rows = [r for r in _cntlout_rows() if r["FMTNAME"] != "MODE"]
    _drop_seed(project, rows)
    run = dbt_build(project)
    assert run.returncode != 0
    assert "has no row for the formats the project uses: $MODE" in run.stdout


CNTLIN_BLOCKS = """\
libname ods '/data/ods';
libname mart '/data/mart';

proc format cntlin=ods.fmt;
run;

data north;
  set ods.trip;
  where region = 'N';
  region_name = put(region, $region.);
  mode_name = put(mode, $mode.);
  lateness = put(minutes_late, band.);
  keep trip_id region_name mode_name lateness;
run;

data other;
  set ods.trip;
  where region <> 'N' or region is null;
  region_name = put(region, $region.);
  mode_name = put(mode, $mode.);
  lateness = put(minutes_late, band.);
  keep trip_id region_name mode_name lateness;
run;

data mart.late_report;
  set north other;
run;
"""


def test_a_cntlin_table_is_joined_in_place_of_the_seed(build_programs):
    built = build_programs(
        {"late.sas": CNTLIN_BLOCKS},
        {"ods.trip": TRIPS, "ods.fmt": _cntlout_rows()},
    )
    assert built.build.returncode == 0, built.build.stdout
    assert _final(built) == EXPECTED
    assert not (built.project / "seeds").exists()


KNOWN_COLUMNS = """\
libname ods '/data/ods';
libname mart '/data/mart';

proc sql;
  create table codes as
  select 'MODE' as fmtname, 'C' as type, code as start, name as label
  from ods.mode_code;
quit;

proc format cntlin=codes;
run;

data mart.moded;
  set ods.trip;
  mode_name = put(mode, $mode.);
  keep trip_id mode_name;
run;
"""


def test_a_cntlin_table_without_end_or_flags_reads_end_as_start(
    build_programs,
):
    codes = [
        {"code": "B", "name": "Bus"},
        {"code": "T", "name": "Tram"},
    ]
    built = build_programs(
        {"moded.sas": KNOWN_COLUMNS},
        {"ods.trip": TRIPS, "ods.mode_code": codes},
    )
    assert built.build.returncode == 0, built.build.stdout
    got = {r["trip_id"]: r["mode_name"] for r in built.rows("moded")}
    assert got[1] == "Bus" and got[2] == "Tram" and got[3] == "M"


STUBBED = [
    (
        "overlap",
        "value $a 'A'-'M'='x' 'F'='y';",
        "gives one value several labels",
    ),
    (
        "multilabel",
        "value $a (multilabel) 'A'='x';",
        "option multilabel",
    ),
    (
        "picture",
        "picture $a 'A'='x';",
        "the picture format",
    ),
    (
        "twice",
        "value $a 'A'='x'; value $a 'A'='y';",
        "more than once, differently",
    ),
    ("labels", "value $a 'A'=[date9.];", "in a value statement"),
]


@pytest.mark.parametrize(
    ("body", "reason"),
    [(b, r) for _, b, r in STUBBED],
    ids=[i for i, _, _ in STUBBED],
)
def test_a_format_that_cannot_be_read_stubs_the_table_using_it(
    body, reason, tmp_path
):
    program = f"""\
libname ods '/data/ods';
libname mart '/data/mart';
proc format; {body} run;
data mart.t;
  set ods.trip;
  name = put(region, $a.);
run;
"""
    result, project = run_sas_dbt({"p.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    stub = (project / "models" / "stubs" / "t.sql").read_text()
    assert reason in " ".join(stub.split())


def test_a_width_on_a_user_format_stubs_the_table(tmp_path):
    program = """\
libname ods '/data/ods';
libname mart '/data/mart';
proc format; value $a 'A'='x'; run;
data mart.t;
  set ods.trip;
  name = put(region, $a3.);
run;
"""
    result, project = run_sas_dbt({"p.sas": program}, tmp_path)
    stub = (project / "models" / "stubs" / "t.sql").read_text()
    assert "a format given a width" in " ".join(stub.split())


def test_cntlout_is_not_read_and_is_listed_with_its_reason(tmp_path):
    program = """\
libname ods '/data/ods';
libname mart '/data/mart';
proc format library=work cntlout=mart.catalogue;
run;
"""
    result, project = run_sas_dbt({"p.sas": program}, tmp_path)
    report = (project / "report.md").read_text()
    assert "cntlout= writes the formats of a catalogue" in report


def test_a_number_no_range_holds_is_written_as_it_is_with_a_word(tmp_path):
    program = """\
libname ods '/data/ods';
libname mart '/data/mart';
proc format; value gap 1='one' 2='two'; run;
data mart.t;
  set ods.trip;
  name = put(minutes_late, gap.);
run;
"""
    result, project = run_sas_dbt({"p.sas": program}, tmp_path)
    sql = (project / "models" / "marts" / "t.sql").read_text()
    assert "right-aligned" in sql


GAP = """\
libname ods '/data/ods';
libname mart '/data/mart';
%(formats)s
%(cntlin)s
data mart.gapped;
  set ods.reading;
  name = put(value, gap.);
run;
"""
READINGS = [
    {"reading_id": 1, "value": 1.0},
    {"reading_id": 2, "value": 3.0},
    {"reading_id": 3, "value": 2.5},
    {"reading_id": 4, "value": -4.0},
]
# One is held by the format, so it is 'one'. The others no range holds, and
# are written as they are: 3.0 is 3, 2.5 is 2.5, -4.0 is -4.
GAP_EXPECTED = {1: "one", 2: "3", 3: "2.5", 4: "-4"}
GAP_ROWS = [("GAP", "1", "1", "one", "N", "N", "N", "")]


def _gapped(built) -> dict:
    return {r["reading_id"]: r["name"] for r in built.rows("gapped")}


def test_an_unmatched_number_is_written_whole_when_it_is_whole_typed(
    build_programs,
):
    program = GAP % {
        "formats": "proc format; value gap 1='one'; run;",
        "cntlin": "",
    }
    built = build_programs({"g.sas": program}, {"ods.reading": READINGS})
    assert built.build.returncode == 0, built.build.stdout
    assert _gapped(built) == GAP_EXPECTED


def test_an_unmatched_number_is_written_whole_when_it_is_whole_seed(
    tmp_path,
):
    program = GAP % {"formats": "", "cntlin": ""}
    result, project = run_sas_dbt({"g.sas": program}, tmp_path)
    write_inputs(project, {"ods.reading": READINGS})
    _drop_seed(project, _cntlout_rows(GAP_ROWS))
    from .conftest import Built

    built = Built(project, result.output)
    built.build = dbt_build(project)
    assert built.build.returncode == 0, built.build.stdout
    assert _gapped(built) == GAP_EXPECTED


def test_an_unmatched_number_is_written_whole_when_it_is_whole_cntlin(
    build_programs,
):
    program = GAP % {
        "formats": "",
        "cntlin": "proc format cntlin=ods.fmt; run;",
    }
    built = build_programs(
        {"g.sas": program},
        {"ods.reading": READINGS, "ods.fmt": _cntlout_rows(GAP_ROWS)},
    )
    assert built.build.returncode == 0, built.build.stdout
    assert _gapped(built) == GAP_EXPECTED


def test_a_seed_with_two_rows_holding_one_value_fails_naming_the_format(
    tmp_path,
):
    result, project = run_sas_dbt(
        {"late.sas": BLOCKS % {"formats": ""}}, tmp_path
    )
    write_inputs(project, {"ods.trip": TRIPS})
    twice = ("BAND", "3", "3", "Also slight", "N", "N", "N", "")
    _drop_seed(project, _cntlout_rows([*CNTLOUT, twice]))
    run = dbt_build(project)
    assert run.returncode != 0
    assert "sas_formats gives one value several labels in: BAND" in run.stdout


def test_a_seed_with_two_text_ranges_that_meet_is_named_with_its_dollar(
    tmp_path,
):
    result, project = run_sas_dbt(
        {"late.sas": BLOCKS % {"formats": ""}}, tmp_path
    )
    write_inputs(project, {"ods.trip": TRIPS})
    twice = ("MODE", "A", "C", "x", "C", "N", "N", "")
    again = ("MODE", "C", "D", "y", "C", "N", "N", "")
    _drop_seed(project, _cntlout_rows([*CNTLOUT, twice, again]))
    run = dbt_build(project)
    assert "several labels in: $MODE" in run.stdout
