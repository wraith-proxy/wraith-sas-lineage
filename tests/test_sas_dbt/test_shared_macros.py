"""Macros kept in shared folders are found and followed; some become dbt
macros. Two invented bus programs share Utility macros through `%include`.

The final tables are worked out by hand from SAS's rules, twice.

Trips (delay_mins; trip 4 has none, and a missing number is below every
number in SAS):  1 R1 3 | 2 R1 12 | 3 R2 5 | 4 R2 . | 5 R3 10 | 6 R3 8

First pass, trip by trip. `delay_band`: 10 or more is severe, 5 or more is
late, else ok. `late_flag` is delay > 5. `peak_limit(1)` is 8.
  trip 1: ok,     late 0, 3 >= 8 no
  trip 2: severe, late 1, 12 >= 8 yes
  trip 3: late,   late 0, 5 >= 8 no
  trip 4: ok,     late 0, missing >= 8 no
  trip 5: severe, late 1, 10 >= 8 yes
  trip 6: late,   late 1, 8 >= 8 yes
Second pass, route by route: R1 holds trips 1 and 2 (ok, severe; late
trips: 2; at the limit or over: 2, count 1); R2 holds 3 and 4 (late, ok;
late trips: none; none at the limit); R3 holds 5 and 6 (severe, late; late
trips: 5 and 6; at the limit or over: both, count 2).
"""

import json
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.dbt_project.cli import main
from sas_lineage.translator import macros
from sas_lineage.translator.program import read_program
from sas_lineage.translator.shared import Library
from sas_lineage.translator.steps import Step, Stub

from .conftest import check_sas, dbt_build, write_inputs

TRIPS = [
    {"trip_id": 1, "route_id": "R1", "delay_mins": 3},
    {"trip_id": 2, "route_id": "R1", "delay_mins": 12},
    {"trip_id": 3, "route_id": "R2", "delay_mins": 5},
    {"trip_id": 4, "route_id": "R2", "delay_mins": None},
    {"trip_id": 5, "route_id": "R3", "delay_mins": 10},
    {"trip_id": 6, "route_id": "R3", "delay_mins": 8},
]

DELAYS = """\
%macro delay_band(mins);
    case when &mins >= 10 then 'severe'
         when &mins >= 5 then 'late'
         else 'ok' end
%mend delay_band;

%macro late_flag(mins);
    (&mins > 5)
%mend late_flag;

%macro over(mins, limit);
    (&mins > &limit)
%mend over;
"""

CALENDAR = """\
%macro peak_limit(period);
    %if &period = 1 %then %do; 8 %end;
    %else %do; 12 %end;
%mend peak_limit;
"""

BANDS = """\
%include 'delays.sas';
proc sql;
    create table mi.trip_band as
    select trip_id, route_id, %delay_band(delay_mins) as band
    from ods.trip;
quit;
"""

LATE = """\
%include 'delays.sas';
data mi.late_trips;
    set ods.trip;
    late = %late_flag(delay_mins);
    if late = 1;
run;
proc sql;
    create table mi.route_peak as
    select route_id, count(*) as n from ods.trip
    where delay_mins >= %peak_limit(1)
    group by route_id;
quit;
"""

BAND_ROWS = [
    {"trip_id": 1, "route_id": "R1", "band": "ok"},
    {"trip_id": 2, "route_id": "R1", "band": "severe"},
    {"trip_id": 3, "route_id": "R2", "band": "late"},
    {"trip_id": 4, "route_id": "R2", "band": "ok"},
    {"trip_id": 5, "route_id": "R3", "band": "severe"},
    {"trip_id": 6, "route_id": "R3", "band": "late"},
]
LATE_ROWS = [
    {"trip_id": 2, "route_id": "R1", "delay_mins": 12, "late": 1},
    {"trip_id": 5, "route_id": "R3", "delay_mins": 10, "late": 1},
    {"trip_id": 6, "route_id": "R3", "delay_mins": 8, "late": 1},
]
PEAK_ROWS = [
    {"route_id": "R1", "n": 1},
    {"route_id": "R3", "n": 2},
]


def convert(tmp_path, programs, shared, order=None):
    """Run `sas-dbt` on `{name: text}` with `--macro-dir` for each folder in
    `shared` (`{folder: {file: text}}`)."""
    code = tmp_path / "code"
    code.mkdir(parents=True, exist_ok=True)
    for name, text in programs.items():
        (code / name).parent.mkdir(parents=True, exist_ok=True)
        (code / name).write_text(text)
    args = ["--code-dir", str(code), "--output", str(tmp_path / "project")]
    for folder, files in shared.items():
        (tmp_path / folder).mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (tmp_path / folder / name).write_text(text)
        args += ["--macro-dir", str(tmp_path / folder)]
    result = CliRunner().invoke(main, args)
    assert result.exit_code == 0, result.output
    return result, tmp_path / "project"


def table(project, name):
    import duckdb

    con = duckdb.connect(str(project / "dev.duckdb"), read_only=True)
    try:
        cursor = con.execute(f'select * from main."{name}"')
        names = [d[0] for d in cursor.description]
        rows = [
            {
                n: (int(v) if isinstance(v, bool) else v)
                for n, v in zip(names, r)
            }
            for r in cursor.fetchall()
        ]
    finally:
        con.close()
    return sorted(rows, key=lambda r: json.dumps(r, sort_keys=True))


def ordered(rows):
    return sorted(rows, key=lambda r: json.dumps(r, sort_keys=True))


def built(tmp_path, programs, shared=None):
    shared = {"utility": {"delays.sas": DELAYS, "calendar.sas": CALENDAR}} | (
        shared or {}
    )
    _, project = convert(tmp_path, programs, shared)
    write_inputs(project, {"ods.trip": TRIPS})
    done = dbt_build(project)
    assert done.returncode == 0, done.stdout
    return project


@pytest.fixture(scope="module")
def both(tmp_path_factory):
    return built(
        tmp_path_factory.mktemp("both"),
        {"bands.sas": BANDS, "late.sas": LATE},
    )


def test_both_programs_match_their_final_tables(both):
    assert table(both, "trip_band") == ordered(BAND_ROWS)
    assert table(both, "late_trips") == ordered(LATE_ROWS)
    assert table(both, "route_peak") == ordered(PEAK_ROWS)


def test_one_program_alone_gives_the_same_macro_result(tmp_path_factory):
    alone = built(tmp_path_factory.mktemp("a"), {"bands.sas": BANDS})
    assert table(alone, "trip_band") == ordered(BAND_ROWS)
    other = built(tmp_path_factory.mktemp("b"), {"late.sas": LATE})
    assert table(other, "late_trips") == ordered(LATE_ROWS)
    assert table(other, "route_peak") == ordered(PEAK_ROWS)


def test_a_one_expression_macro_is_a_dbt_macro_unless_the_sql_differs(both):
    models = "".join(p.read_text() for p in (both / "models").rglob("*.sql"))
    assert "sas_macro_delay_band(" in models
    assert not (both / "macros" / "sas_macro_late_flag.sql").exists()
    assert "late_flag" not in models
    text = (both / "macros" / "sas_macro_delay_band.sql").read_text()
    assert "macro sas_macro_delay_band(p_mins)" in text
    assert "severe" in text


def test_a_macro_with_a_condition_is_worked_out_in_place(both):
    names = {p.name for p in (both / "macros").iterdir()}
    assert "sas_macro_peak_limit.sql" not in names
    models = "".join(p.read_text() for p in (both / "models").rglob("*.sql"))
    assert "peak_limit" not in models
    assert ">= 8" in models


def test_a_macro_found_nowhere_stubs_its_step_and_is_named(tmp_path):
    programs = {
        "bands.sas": BANDS,
        "gone.sas": (
            "proc sql;\n create table mi.gone as\n"
            " select trip_id, %no_such_band(delay_mins) as band\n"
            " from ods.trip;\nquit;\n"
        ),
    }
    _, project = convert(
        tmp_path, programs, {"utility": {"delays.sas": DELAYS}}
    )
    report = (project / "report.md").read_text()
    assert "%no_such_band" in report
    stub = (project / "models" / "stubs" / "gone.sql").read_text()
    assert "no_such_band" in stub
    write_inputs(project, {"ods.trip": TRIPS})
    dbt_build(project)
    assert table(project, "trip_band") == ordered(BAND_ROWS)


def read(source, tmp_path, **folders):
    for folder, files in folders.items():
        (tmp_path / folder).mkdir(exist_ok=True)
        for name, text in files.items():
            (tmp_path / folder / name).write_text(text)
    library = Library(
        tmp_path / "code",
        tuple(tmp_path / f for f in folders),
    )
    return library.for_program("p.sas"), source


def worked(source, tmp_path, **folders):
    library, source = read(source, tmp_path, **folders)
    return macros.expand(source, library)


def test_the_first_folder_with_the_macro_wins(tmp_path):
    done = worked(
        "x = %m;",
        tmp_path,
        one={"a.sas": "%macro m;1%mend;"},
        two={"a.sas": "%macro m;2%mend;"},
    )
    assert done.text.split() == ["x", "=", "1;"]


def test_the_program_wins_over_its_include_and_the_include_over_a_folder(
    tmp_path,
):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "inc.sas").write_text("%macro m;2%mend;")
    done = worked(
        "%macro m;1%mend;\n%include 'inc.sas';\nx = %m;",
        tmp_path,
        one={"a.sas": "%macro m;3%mend;"},
    )
    assert done.text.split() == ["x", "=", "2;"]
    done = (
        worked(
            "%macro m;1%mend;\nx = %m;",
            tmp_path / "again",
            one={"a.sas": "%macro m;3%mend;"},
        )
        if (tmp_path / "again").mkdir() is None
        else None
    )
    assert done.text.split() == ["x", "=", "1;"]


def test_an_include_found_nowhere_is_a_problem_naming_it(tmp_path):
    done = worked("%include 'nope.sas';\nx = 1;", tmp_path)
    assert any("nope.sas" in p.reason for p in done.problems)


def test_an_include_with_code_in_it_is_not_half_read(tmp_path):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "inc.sas").write_text(
        "%macro m;1%mend;\ndata mi.a; set ods.t; run;\n"
    )
    done = worked("%include 'inc.sas';\nx = %m;", tmp_path)
    assert any("inc.sas" in p.reason for p in done.problems)


def test_without_a_library_the_old_reason_stays():
    program = read_program("t.sas", "%gone(1);\ndata mi.a; set ods.t; run;")
    assert any("%gone" in u.reason for u in program.untranslated)


def test_a_name_from_a_shared_macro_still_stubs_when_the_macro_is_missing(
    tmp_path,
):
    library, _ = read("", tmp_path)
    program = read_program(
        "p.sas", "data mi.a;\n set ods.t;\n y = %gone(1);\nrun;\n", library
    )
    [stub] = program.steps
    assert isinstance(stub, Stub)
    assert "%gone" in stub.reason
    assert not [s for s in program.steps if isinstance(s, Step)]


def test_a_call_whose_sql_differs_from_the_macros_is_worked_out_in_place(
    tmp_path,
):
    (tmp_path / "u").mkdir()
    (tmp_path / "u" / "delays.sas").write_text(DELAYS)
    library = Library(tmp_path / "code", (tmp_path / "u",))
    program = read_program(
        "p.sas",
        "%include 'delays.sas';\ndata mi.o;\n set ods.trip;\n"
        " late = %over(delay_mins, 5);\nrun;\n",
        library,
    )
    [step] = program.steps
    assert isinstance(step, Step)
    assert program.dbt_macros == ()
    assert "macro_over" not in step.tree.sql()


SECRET = "TOP_SECRET_DEPOT_CODE"  # pragma: allowlist secret


def project_text(project):
    return "".join(
        p.read_text(errors="replace")
        for p in project.rglob("*")
        if p.is_file() and p.suffix in {".sql", ".md", ".yml", ".csv"}
    )


@pytest.mark.parametrize("kind", ["dotdot", "absolute"])
def test_an_include_outside_the_allowed_folders_is_refused(tmp_path, kind):
    (tmp_path / "outside").mkdir()
    secret = tmp_path / "outside" / "secret.sas"
    secret.write_text(f"%macro leak;'{SECRET}'%mend;\n")
    written = "../outside/secret.sas" if kind == "dotdot" else str(secret)
    programs = {
        "p.sas": (
            f"%include '{written}';\nproc sql;\n create table mi.o as\n"
            " select trip_id, %leak as x from ods.trip;\nquit;\n"
        )
    }
    base = tmp_path / "base"
    base.mkdir()
    _, project = convert(base, programs, {"utility": {}})
    assert SECRET not in project_text(project)
    report = (project / "report.md").read_text()
    assert "secret.sas" in report
    assert "outside" in report


def test_a_relative_include_inside_the_code_folder_is_followed(tmp_path):
    programs = {
        "sub/inc.sas": "%macro two;2%mend;\n",
        "sub/p.sas": (
            "%include 'inc.sas';\nproc sql;\n create table mi.o as\n"
            " select trip_id, %two as x from ods.trip;\nquit;\n"
        ),
    }
    _, project = convert(tmp_path, programs, {"utility": {}})
    write_inputs(project, {"ods.trip": TRIPS})
    assert dbt_build(project).returncode == 0
    assert {r["x"] for r in table(project, "o")} == {2}


def test_a_refused_include_leaves_none_of_its_macros(tmp_path):
    library = Library(tmp_path / "code", (tmp_path / "u",))
    (tmp_path / "u").mkdir()
    (tmp_path / "u" / "mixed.sas").write_text(
        "%macro m;1%mend;\ndata mi.a; set ods.t; run;\n"
    )
    program = read_program(
        "p.sas",
        "%include 'mixed.sas';\ndata mi.b;\n set ods.t;\n y = %m;\nrun;\n",
        library,
    )
    [stub] = program.steps
    assert isinstance(stub, Stub)
    assert "mixed.sas" in stub.reason


def test_braces_in_text_reach_the_table_as_written(tmp_path):
    utility = {"wrap.sas": "%macro wrap(t);\n    (&t || '!')\n%mend wrap;\n"}
    programs = {
        "p.sas": (
            "%include 'wrap.sas';\nproc sql;\n create table mi.msg as\n"
            " select trip_id, 'say {{ 1 }} {% x %} {# y' as plain,\n"
            '  %wrap("say ""hi"" {{ 1 }}") as wrapped\n'
            " from ods.trip where trip_id = 1;\nquit;\n"
        )
    }
    _, project = convert(tmp_path, programs, {"utility": utility})
    write_inputs(project, {"ods.trip": TRIPS})
    done = dbt_build(project)
    assert done.returncode == 0, done.stdout
    [row] = table(project, "msg")
    assert row["plain"] == "say {{ 1 }} {% x %} {# y"
    assert row["wrapped"] == 'say "hi" {{ 1 }}!'


def test_an_operator_argument_keeps_sas_textual_precedence(tmp_path):
    utility = {"twice.sas": "%macro twice(x);\n    &x * 2\n%mend twice;\n"}
    programs = {
        "p.sas": (
            "%include 'twice.sas';\nproc sql;\n create table mi.pairs as\n"
            " select a, b, %twice(a - b) as t from ods.pair;\nquit;\n"
        )
    }
    _, project = convert(tmp_path, programs, {"utility": utility})
    write_inputs(project, {"ods.pair": [{"a": 10, "b": 3}]})
    assert dbt_build(project).returncode == 0
    assert [r["t"] for r in table(project, "pairs")] == [4]


FUEL_PAIR = Path(__file__).parent.parent / "fixtures" / "mi" / "fuel_pair"


def fuel_check(tmp_path, only=None):
    folder = tmp_path / "fuel_pair"
    shutil.copytree(FUEL_PAIR, folder)
    if only:
        for program in (folder / "code").glob("*.sas"):
            if program.name != only:
                program.unlink()
        for expected in (folder / "sas_check" / "expected").glob("*.csv"):
            if expected.stem != only.removesuffix(".sas"):
                expected.unlink()
    return check_sas(folder, tmp_path / "work", (folder / "shared",))


def test_the_fuel_pair_matches_its_expected_tables(tmp_path):
    checked = fuel_check(tmp_path)
    assert checked.passed, checked.message
    assert set(checked.results) == {"fuel_by_depot", "fuel_by_vehicle"}


@pytest.mark.parametrize(
    "program", ["fuel_by_depot.sas", "fuel_by_vehicle.sas"]
)
def test_each_fuel_program_alone_gives_the_same_table(tmp_path, program):
    checked = fuel_check(tmp_path, program)
    assert checked.passed, checked.message
    assert set(checked.results) == {program.removesuffix(".sas")}


def test_code_from_a_macro_folder_has_the_line_of_its_call(tmp_path):
    """The program is 5 lines and the macro's step far further down its
    own file: the step left out is at the call, on line 4."""
    program = "data work.a;\n  set ods.trip;\nrun;\n%odd;\n/* the end */\n"
    macro = (
        "\n" * 10
        + "%macro odd;\n  data work.b;\n    set work.a;\n"
        + "    x = dog(y);\n  run;\n%mend;\n"
    )
    _, project = convert(
        tmp_path, {"p.sas": program}, {"lib": {"odd.sas": macro}}
    )
    assert "(p.sas, line 4)" in (project / "report.md").read_text()
