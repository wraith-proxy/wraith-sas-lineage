"""Rows typed into a program (datalines) and files read by one (infile, an
Excel or CSV import): steps, seeds and the `manual` source.

Expected rows are worked out by hand from SAS's list input: values are
split on blanks, `.` is a missing number, a text variable with no length is
8 characters long, and a short line is read on into the next one unless
`missover` or `truncover` says otherwise.
"""

import pytest

from .conftest import run_sas_dbt

TYPED = """\
libname mi '/data/mi';

data mi.stops;
    input stop_id name $ zone fare;
    datalines;
1 Depot 1 2.5
2 Harbour . 3
3 Riverside 2 .
;
run;

data mi.doubled;
    input stop_id fare;
    fare_x2 = fare * 2;
    datalines;
1 2.5
2 .
;
run;

data mi.riders;
    infile datalines dsd;
    length rider_name $ 12 email $ 20;
    input rider_id rider_name $ email $ trips;
    datalines;
1,"Ada, Q",ada@example.invalid,4
2,Bo,,
;
run;

data mi.padded;
    infile datalines missover;
    input a b c;
    datalines;
1 2 3
4 5
;
run;

data work.zone_names;
    input zone label $;
    datalines;
1 North
2 South
;
run;

data work.codes;
    infile datalines dsd;
    input code $ label $ n;
    datalines;
007,NA,1
008,,2
;
run;

data mi.codes_a;
    set work.codes;
    where n = 1;
run;

data mi.codes_b;
    set work.codes;
    where n = 2;
run;

data mi.zone_a;
    set work.zone_names;
    where zone = 1;
run;

data mi.zone_b;
    set work.zone_names;
    where zone = 2;
run;
"""

SHORT_LINE = """\
data mi.broken;
    input a b;
    datalines;
1 2
3
;
run;

data mi.char_dot;
    input a b $;
    datalines;
1 .
;
run;

data mi.formatted;
    input a date9.;
    datalines;
1 01JAN2024
;
run;
"""

FILES = """\
libname mi '/data/mi';

data mi.from_csv;
    infile '/in/zone_list.csv';
    input zone label $;
run;

proc import datafile='/in/fares.xlsx' out=mi.fares dbms=xlsx replace;
    sheet='Weekly';
run;

data mi.cheap;
    set mi.fares;
    where fare < 3;
run;
"""


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs({"typed.sas": TYPED}, {})


def table(built, name):
    return sorted(built.rows(name), key=lambda r: tuple(map(str, r.values())))


def test_typed_in_rows_keep_types_missing_values_and_the_text_length(built):
    assert built.build.returncode == 0, built.build.stdout
    rows = {r["stop_id"]: r for r in built.rows("stops")}
    assert rows[1] == {"stop_id": 1, "name": "Depot", "zone": 1, "fare": 2.5}
    assert rows[2]["zone"] is None and rows[2]["fare"] == 3
    assert rows[3]["name"] == "Riversid"
    assert rows[3]["fare"] is None


def test_a_statement_between_input_and_datalines_runs_on_the_rows(built):
    rows = {r["stop_id"]: r["fare_x2"] for r in built.rows("doubled")}
    assert rows == {1: 5.0, 2: None}


def test_delimited_rows_read_quotes_and_empty_fields(built):
    rows = {r["rider_id"]: r for r in built.rows("riders")}
    assert rows[1]["rider_name"] == "Ada, Q"
    assert rows[1]["email"] == "ada@example.invalid"
    assert rows[1]["trips"] == 4
    assert rows[2]["email"] is None and rows[2]["trips"] is None


def test_missover_leaves_the_missing_values_of_a_short_line(built):
    rows = {r["a"]: r for r in built.rows("padded")}
    assert rows[4]["b"] == 5 and rows[4]["c"] is None


def test_personal_looking_typed_in_columns_are_flagged(built):
    report = built.file("report.md")
    assert "personal" in report
    assert "rider_name" in report and "email" in report


def test_the_same_rows_read_by_two_models_are_one_seed(built):
    seeds = list((built.project / "seeds").glob("*.csv"))
    assert len(seeds) == 2
    zones = [s for s in seeds if "zone" in s.name]
    assert zones[0].read_text().splitlines()[0] == "zone,label"
    assert [r["label"] for r in built.rows("zone_a")] == ["North"]
    assert [r["label"] for r in built.rows("zone_b")] == ["South"]
    assert "seeds/zone_names_datalines.csv" in built.file("report.md")


def test_a_seed_keeps_leading_zeros_text_na_and_missing_text(built):
    a = built.rows("codes_a")
    b = built.rows("codes_b")
    assert a == [{"code": "007", "label": "NA", "n": 1}]
    assert b == [{"code": "008", "label": None, "n": 2}]


def test_rows_read_by_one_model_are_inline_not_a_seed(built):
    stops = built.file("models/marts/stops.sql")
    assert "union all" in stops.lower()
    names = [p.stem for p in (built.project / "seeds").glob("*.csv")]
    assert all("stops" not in n for n in names)


def test_rows_that_might_be_misread_become_stubs_with_the_reason(
    tmp_path,
):
    result, project = run_sas_dbt({"bad.sas": SHORT_LINE}, tmp_path)
    assert result.exit_code == 0, result.output
    report = (project / "report.md").read_text()
    for name in ("broken", "char_dot", "formatted"):
        assert (project / "models" / "stubs" / f"{name}.sql").exists()
    assert "has 1 of the 2" in report
    assert "in the text column b" in report
    assert "only list input" in report


@pytest.fixture(scope="module")
def filed(build_programs):
    return build_programs(
        {"files.sas": FILES},
        {
            "manual.in_zone_list_csv": [
                {"zone": 1, "label": "North"},
                {"zone": 2, "label": "007"},
            ],
            "manual.in_fares_xlsx_weekly": [
                {"stop": "A", "fare": 2.5},
                {"stop": "B", "fare": 4},
            ],
        },
    )


def test_a_file_read_by_infile_comes_from_the_manual_source(filed):
    assert filed.build.returncode == 0, filed.build.stdout
    rows = {r["zone"]: r["label"] for r in filed.rows("from_csv")}
    assert rows == {1: "North", 2: "007"}
    sources = filed.file("models/staging/manual/_manual__sources.yml")
    assert "in_zone_list_csv" in sources


def test_an_excel_import_builds_once_its_csv_is_in_place(filed):
    assert [r["stop"] for r in filed.rows("cheap")] == ["A"]


def test_the_report_lists_every_source_that_needs_loading(filed):
    report = filed.file("report.md")
    assert "manual.in_zone_list_csv" in report
    assert "manual.in_fares_xlsx_weekly" in report
    loading = report.split("## Sources to load")[1].split("##")[0]
    assert loading.count("needs loading") == 2


def test_a_program_with_files_runs_without_them_only_up_to_the_loader(
    tmp_path,
):
    result, project = run_sas_dbt({"files.sas": FILES}, tmp_path)
    assert result.exit_code == 0, result.output
    assert (project / "models/staging/manual").exists()


NAMES = """\
data mi.people;
    input CustomerName $ EmailAddress $ PatientDOB PhoneNumber telephone
        zipcode dateofbirth username $ route_id riders;
    datalines;
a b 1 2 3 4 5 c 6 7
;
run;
"""

OPTIONS = """\
data mi.skip_header;
    infile '/in/a.csv' firstobs=2;
    input zone label $;
run;

data mi.delimited;
    infile '/in/b.csv' dsd;
    input zone label $;
run;

data mi.one;
    infile '/in/x/stops.csv';
    input zone;
run;

data mi.two;
    infile '/in/y/stops.csv';
    input zone;
run;
"""


def test_personal_names_are_flagged_in_any_spelling_and_others_are_not(
    tmp_path,
):
    result, project = run_sas_dbt({"p.sas": NAMES}, tmp_path)
    assert result.exit_code == 0, result.output
    report = (project / "report.md").read_text()
    line = next(x for x in report.splitlines() if "personal-data" in x)
    for name in (
        "CustomerName",
        "EmailAddress",
        "PatientDOB",
        "PhoneNumber",
        "telephone",
        "zipcode",
        "dateofbirth",
        "username",
    ):
        assert name in line
    assert "route_id" not in line and "riders" not in line


def test_infile_options_that_change_what_is_read_make_a_stub(tmp_path):
    result, project = run_sas_dbt({"o.sas": OPTIONS}, tmp_path)
    assert result.exit_code == 0, result.output
    report = (project / "report.md").read_text()
    for name in ("skip_header", "delimited"):
        assert (project / "models" / "stubs" / f"{name}.sql").exists()
    assert "the infile option firstobs" in report
    assert "the infile option dsd" in report


def test_files_of_one_name_in_two_folders_are_two_sources(tmp_path):
    result, project = run_sas_dbt({"o.sas": OPTIONS}, tmp_path)
    sources = (
        project / "models/staging/manual/_manual__sources.yml"
    ).read_text()
    assert "in_x_stops_csv" in sources and "in_y_stops_csv" in sources


def test_a_text_column_with_a_dollar_or_braces_reads_back_as_written():
    from string import Template

    from sas_lineage.dbt_project.fold import Staging
    from sas_lineage.dbt_project.parts.staging import _as_text

    names = frozenset({"fare$", "{zone}", "a$b}"})
    staging = Staging(
        "ods", "trip", "trip", "trip", "trip", text_columns=names
    )
    meta = _as_text("ods", staging)["config"]["meta"]
    assert meta["formatter"] == "template"
    shown = Template(meta["external_location"]).substitute(name="trip")
    for name in names:
        assert f"'{name}': 'VARCHAR'" in shown


SKIPPED = """\
data mi.after_header;
    infile datalines firstobs=2;
    input zone label $;
    datalines;
0 header
1 Depot
;
run;

data mi.first_two;
    infile datalines obs=2;
    input zone label $;
    datalines;
1 Depot
2 Harbour
3 Riverside
;
run;
"""


def test_firstobs_or_obs_on_datalines_is_a_stub_not_extra_rows(tmp_path):
    result, project = run_sas_dbt({"s.sas": SKIPPED}, tmp_path)
    assert result.exit_code == 0, result.output
    report = (project / "report.md").read_text()
    for name in ("after_header", "first_two"):
        assert (project / "models" / "stubs" / f"{name}.sql").exists()
    assert "infile option firstobs on datalines" in report
    assert "the infile option obs" in report


HUGE = """\
data mi.too_big;
    input stop_id fare;
    datalines;
1 1e400
;
run;
"""


def test_a_number_too_large_for_a_double_is_a_stub_not_inf(tmp_path):
    result, project = run_sas_dbt({"h.sas": HUGE}, tmp_path)
    assert result.exit_code == 0, result.output
    assert (project / "models" / "stubs" / "too_big.sql").exists()
    assert "too large to be a number" in (project / "report.md").read_text()


# `$CHARw.` takes w columns as they stand, from the column `@` names:
# leading blanks stay, trailing blanks are padding, and a line of nothing
# is a record whose values are missing.
COLUMNS = """\
data mi.picked;
    input @1 code $char4. @6 label $CHAR8.;
    datalines;
ab   first
  cd  two
e f      last one

;
run;
data mi.none;
    input @1 name $char32.;
    datalines4;
;;;;
run;
"""


@pytest.fixture(scope="module")
def column_input(build_programs):
    return build_programs({"columns.sas": COLUMNS}, {})


def test_column_pointer_input_reads_the_columns_it_names(column_input):
    assert column_input.build.returncode == 0, column_input.build.stdout
    assert table(column_input, "picked") == table_of(
        ("ab", "first"),
        ("  cd", " two"),
        ("e f", "    last"),
        (None, None),
    )
    assert column_input.rows("none") == []


def table_of(*rows):
    return sorted(
        ({"code": c, "label": label} for c, label in rows),
        key=lambda r: tuple(map(str, r.values())),
    )


@pytest.mark.parametrize(
    "statement",
    [
        "input @1 a $char4. b $;",
        "input @78 a $char4.;",
        "input @1 a $4.;",
        "input @1 a 4.;",
        "format a $2.; input @1 a $char4.;",
        "informat a $2.; input @1 a $char4.;",
        "retain a 'q'; input @1 a $char4.;",
    ],
)
def test_other_column_input_stays_a_stub(tmp_path, statement):
    body = f"data mi.t;\n {statement}\n datalines;\nabcd\n;\nrun;\n"
    result, project = run_sas_dbt({"a.sas": body}, tmp_path)

    assert result.exit_code == 0, result.output
    assert (project / "models" / "stubs" / "t.sql").exists()
