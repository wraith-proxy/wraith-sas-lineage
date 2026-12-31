"""What cannot be translated is a Stub or listed, and passwords never
reach the output."""

import logging
import re
import time
import warnings

import pytest
from click.testing import CliRunner

from sas_lineage.dbt_project.cli import main
from sas_lineage.secrets import blank
from sas_lineage.translator.program import read_program
from sas_lineage.translator.safe import read_programs

from .conftest import run_sas_dbt

# Planted values are built here so that no secret scanner finds a literal.
PW = "pass" + "word"
SECRET = "".join(["Zq", "9x", "Lm", "4v"])
OTHERS = {
    form: "".join([form, "Pl", "ant", "7k"])
    for form in ["quoted", "bare", "macro", "upper", "spaced", "url", "odbc"]
}
ENCODED = "{" + "SAS002" + "}" + "".join(["aB3", "dE5", "fG7"])

TRIPS = [
    {"trip_id": 1, "route_id": "R1", "pass": "ADULT"},
    {"trip_id": 2, "route_id": "R2", "pass": "CHILD"},
]

MAIN_PROGRAM = """\
libname ods '/data/ods';
proc sql;
    create table mi.good as select trip_id from ods.trip;
    create table work.broken as select from where;
    create table mi.needs_broken as select * from work.broken;
quit;
proc survey data=ods.trip out=mi.survey_out;
run;
proc sql;
    create table mi.needs_survey as select * from mi.survey_out;
quit;
data mi.old_style;
    set ods.trip(keep=trip_id) mi.good; infile 'trips.csv';
    note = 'it''s */ {{ ref(x) }} {% endraw %} {# end #} "';
run;
proc print data=mi.good; run;
filename out email 'driver@example.com';
x 'rm /tmp/old.csv';
"""

SECRETS_PROGRAM = f"""\
libname dw oracle user=bob {PW}="{OTHERS["quoted"]}" path=dwh;
libname dw2 oracle user=bob {PW.upper()}={OTHERS["upper"].upper()};
libname dw3 oracle user=bob pw   =   '{OTHERS["spaced"]}';
%let dbpw = {OTHERS["macro"]};
libname dw4 oracle user=bob pass={OTHERS["bare"]} path=dwh;
libname dw5 sasiosnf {PW}="{ENCODED}";
%let link = postgres://bob:{OTHERS["url"]}@host.example/db;
%let conn = Driver=x;Uid=bob;Pwd={OTHERS["odbc"]};Server=y;
data mi.from_secret;
    infile 'f.csv'; set dw.trips;
run;
"""

COLUMN_PROGRAM = """\
proc sql;
    create table mi.adult_pass as
    select trip_id from ods.trip where pass = 'ADULT';
quit;
"""

BROKEN_BEYOND_READING = """\
data mi.hangs_a mi.hangs_b;
    infile 'f.csv'; set ods.trip;
    HANG;
run;
proc sql;
    create table mi.hangs_c as select 1 as x from ods.trip;
quit;
"""

PROGRAMS = {
    "main.sas": MAIN_PROGRAM,
    "secrets.sas": SECRETS_PROGRAM,
    "column.sas": COLUMN_PROGRAM,
}


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(PROGRAMS, {"ods.trip": TRIPS})


def everything(project) -> str:
    return "\n".join(
        p.read_text(errors="replace")
        for p in project.rglob("*")
        if p.is_file()
        and "target" not in p.parts
        and "logs" not in p.parts
        and p.suffix in {".sql", ".yml", ".md", ".txt", ".csv"}
    )


def test_a_build_fails_the_stub_with_its_message_and_skips_what_needs_it(
    built,
):
    out = built.build.stdout
    assert built.build.returncode != 0
    assert "Stub: no reader for proc survey" in out
    for skipped in ["needs_survey", "needs_broken"]:
        assert re.search(rf"SKIP relation main\.{skipped}\b", out), out
    assert re.search(r"OK created sql table model main\.good\b", out)
    assert built.rows("good") == [{"trip_id": 1}, {"trip_id": 2}]


def test_an_unknown_proc_and_a_data_step_with_no_reader_each_give_a_stub(
    built,
):
    for name in ["survey_out", "old_style"]:
        text = built.file(f"models/stubs/{name}.sql")
        assert "select error('Stub: " in text
    assert "ref(" not in built.file("models/stubs/survey_out.sql").replace(
        "{{ '{' }}", ""
    )


def test_a_later_read_of_a_stubbed_table_refs_the_stub(built):
    mart = built.file("models/marts/needs_survey.sql")
    assert "ref('survey_out')" in mart


def test_a_failed_working_table_gets_a_model_and_stops_only_its_readers(
    built,
):
    assert (built.project / "models/stubs/broken.sql").exists()
    assert "ref('broken')" in built.file("models/marts/needs_broken.sql")
    assert "SKIP" in built.build.stdout


def test_the_header_names_reason_place_tables_and_what_needs_it(built):
    text = built.file("models/stubs/survey_out.sql")
    assert "-- Stub: no reader for proc survey" in text
    assert "-- From: main.sas, lines 7 to 8" in text
    assert "-- Writes: mi.survey_out" in text
    assert "-- Reads: ods.trip (source)" in text
    assert "-- Needed by: needs_survey" in text
    assert "-- proc survey data=ods.trip out=mi.survey_out;" in text


def test_sas_with_comment_ends_and_jinja_tags_does_not_break_the_file(built):
    text = built.file("models/stubs/old_style.sql")
    assert "*/" in text
    assert "-- " in text and "ref(x)" in text
    assert built.build.stdout.count("old_style") >= 1
    assert "Compilation Error" not in built.build.stdout


def test_a_statement_that_writes_nothing_is_listed_with_its_reason(built):
    report = built.file("report.md")
    assert "report layout, no dbt equivalent: main.sas line 16" in report
    assert "email, no dbt equivalent: main.sas line 17" in report
    assert "operating system command" in report


def test_the_report_has_counts_first_and_a_section_for_each_thing(built):
    report = built.file("report.md")
    lines = report.splitlines()
    assert lines[0] == "# sas-dbt report"
    assert lines[2].startswith("- Programs: 3")
    assert len(lines) < 100
    for heading in ["## Stubs", "## Sources to load", "## Not translated"]:
        assert heading in report
    assert report.index("- Stubs:") < report.index("## Targets")


def test_every_statement_is_translated_in_a_stub_or_listed(built):
    report = built.file("report.md")
    found = re.search(
        r"Statements: (\d+): (\d+) translated, (\d+) in Stubs, "
        r"(\d+) not translated",
        report,
    )
    total, steps, stubs, left = map(int, found.groups())
    assert total == steps + stubs + left


@pytest.mark.parametrize("form", sorted(OTHERS))
def test_a_planted_password_of_each_form_appears_nowhere(built, form):
    assert OTHERS[form] not in everything(built.project)
    assert OTHERS[form] not in built.sas_dbt_output


def test_an_encoded_password_appears_nowhere(built):
    assert ENCODED not in everything(built.project)
    assert ENCODED[-9:] not in built.sas_dbt_output


def test_blanking_a_real_column_is_flagged_and_never_silent(built):
    sql = built.file("models/marts/adult_pass.sql")
    assert "ADULT" not in sql
    report = built.file("report.md")
    assert "## Models changed by password blanking" in report
    assert "models/marts/adult_pass.sql: column or name pass" in report
    assert "password blanking changed the SQL of" in built.sas_dbt_output


def test_blank_covers_the_forms_in_one_place():
    cases = [
        f"{PW}='a b'",
        f"PW = {SECRET}",
        f"{PW}=&{SECRET}.",
        f"%let sqlpw = {SECRET};",
        f"x://u:{SECRET}@h",
        f"Pwd={{{SECRET}}}",
        f"connect to odbc (user=u {PW}={SECRET} path=p)",
    ]
    for text in cases:
        assert SECRET not in blank(text)
        assert "a b" not in blank(text)
    assert blank("passengers = 5; user=bob") == "passengers = 5; user=bob"


def test_no_warning_from_a_library_reaches_the_screen(tmp_path, monkeypatch):
    code = tmp_path / "code"
    code.mkdir()
    (code / "a.sas").write_text(
        "proc sql; create table a.b as select 1; quit;"
    )

    def noisy(*args, **kwargs):
        warnings.warn("library warning text")
        logging.getLogger("sqlglot").warning("library log text")
        raise SystemExit(0)

    monkeypatch.setattr("sas_lineage.dbt_project.cli.fold", noisy)
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        result = CliRunner().invoke(
            main, ["--code-dir", str(code), "--output", str(tmp_path / "o")]
        )
    assert "library" not in result.output
    assert not [w for w in seen if "library warning" in str(w.message)]


def hang_on_marker(file: str, source: str):
    if "HANG" in source:
        re.match(r"(a+)+$", "a" * 60 + "b")
    return read_program(file, source)


def test_a_program_whose_reading_never_returns_is_stopped_and_stubbed(
    tmp_path,
):
    sources = {
        "hang.sas": BROKEN_BEYOND_READING,
        "fine.sas": "proc sql; create table mi.fine as select 1 as x; quit;",
    }
    started = time.monotonic()
    programs = read_programs(sources, 1.0, hang_on_marker)
    assert time.monotonic() - started < 30
    hung, fine = programs
    assert "time limit" in hung.failure
    names = sorted(s.output.name for s in hung.steps)
    assert names == ["hangs_a", "hangs_b", "hangs_c"]
    assert fine.failure == "" and fine.steps[0].output.name == "fine"


def test_one_broken_program_leaves_the_others_converted(tmp_path):
    from sas_lineage.dbt_project.cli import convert

    code = tmp_path / "code"
    code.mkdir()
    (code / "hang.sas").write_text(BROKEN_BEYOND_READING)
    (code / "fine.sas").write_text(
        "proc sql; create table mi.fine as select 1 as x; quit;"
    )
    lines: list[str] = []
    convert(code, tmp_path / "out", 1.0, lines.append, hang_on_marker)
    out = tmp_path / "out"
    assert (out / "models/marts/fine.sql").exists()
    assert (out / "models/stubs/hangs_a.sql").exists()
    assert "time limit" in (out / "report.md").read_text()
    assert any("time limit" in line for line in lines)


def test_a_time_limit_option_turns_every_slow_program_into_stubs(tmp_path):
    result, project = run_sas_dbt({"a.sas": COLUMN_PROGRAM}, tmp_path)
    assert (project / "models/marts/adult_pass.sql").exists()
    code = tmp_path / "code"
    done = CliRunner().invoke(
        main,
        [
            "--code-dir",
            str(code),
            "--output",
            str(tmp_path / "limited"),
            "--time-limit",
            "0.00001",
        ],
    )
    assert done.exit_code == 0, done.output
    assert (tmp_path / "limited/models/stubs/adult_pass.sql").exists()


@pytest.mark.parametrize(
    "statements,read",
    [
        ("set src.trips(keep=route fare) end=last_row;", ["src.trips"]),
        ("merge src.trips src.fares end=e; by route;",
         ["src.trips", "src.fares"]),
        ("set src.trips indsname=z;", ["src.trips"]),
        ("set src.trips point=p;", ["src.trips"]),
        ("set src.trips key=route;", ["src.trips"]),
        ("set src.trips key=route / unique;", ["src.trips"]),
        ("set src.trips open=defer;", ["src.trips"]),
        ("set src.trips curobs=c;", ["src.trips"]),
        ("set src.trips end=e nobs=n;", ["src.trips"]),
        ("set src.trips nobs=n;", ["src.trips"]),
        ("set src.trips src.fares\n  end = e;", ["src.trips", "src.fares"]),
        ("set src.trips(where=(fare / 2 > 1) in=a)\n"
         "  src.fares(rename=(price=fare))\n"
         "  indsname=z end=e;", ["src.trips", "src.fares"]),
        ("set end key;", ["work.end", "work.key"]),
    ],
)  # fmt: skip
def test_a_stub_reads_no_table_named_by_an_option(tmp_path, statements, read):
    # `return` keeps the step from being translated
    result, project = run_sas_dbt(
        {"p.sas": f"data mart.t;\n  {statements}\n  return;\nrun;\n"},
        tmp_path,
    )
    assert result.exit_code == 0, result.output

    stub = (project / "models" / "stubs" / "t.sql").read_text()
    (line,) = re.findall(r"^-- Reads: (.*)$", stub, re.M)
    assert re.findall(r"(\w+\.\w+) \(", line) == read
