"""Review fixes for #159: passwords in quoted text, names that mean a
password, programs that end inside a comment or quote, one-line origins.
Planted values are built at run time so no secret scanner finds one."""

import re

import pytest

from sas_lineage.secrets import blank

from .conftest import run_sas_dbt

PW = "pass" + "word"
S = "".join(["Sec", "K", "9q"])


def everything(project) -> str:
    return "\n".join(
        p.read_text(errors="replace")
        for p in project.rglob("*")
        if p.is_file() and p.suffix in {".sql", ".yml", ".md"}
    )


def test_a_password_in_doubled_quotes_leaves_a_stub_and_a_model(tmp_path):
    program = (
        "data mi.old;\n"
        "    infile 'f.csv';\n"
        "    set ods.trip;\n"
        f"    note = '{PW}=''{S}'' ';\n"
        "run;\n"
        "proc sql;\n"
        f"    create table mi.m as select 'pw=''{S}2''' as n from ods.trip;\n"
        "quit;\n"
    )
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    text = everything(project) + result.output
    assert S not in text
    model = (project / "models/marts/m.sql").read_text()
    assert "'pw=''XXXX'''" in model


@pytest.mark.parametrize(
    "text, kept",
    [
        (f"x = '{PW}=''{S}'' ';", "x = '{PW}=''XXXX'' ';"),
        (f'x = "{PW}=""{S}"" ";', 'x = "{PW}=""XXXX"" ";'),
        (f"x = \"{PW}='{S}'\";", "x = \"{PW}='XXXX'\";"),
        (f"x = '{PW}=\"{S}\"';", "x = '{PW}=\"XXXX\"';"),
        (f"{PW}='ab''{S}'", "{PW}='XXXX'"),
        (f'{PW}="ab""{S}"', '{PW}="XXXX"'),
        (f"x = '{PW}=''{S}", "x = '{PW}=''XXXX"),
        (f"{PW}='{S}", "{PW}='XXXX"),
        (f"{PW}=''; y = 1", "{PW}='XXXX'; y = 1"),
    ],
)
def test_blank_takes_the_whole_value_and_keeps_the_quotes(text, kept):
    got = blank(text)
    assert S not in got
    assert got == kept.replace("{PW}", PW)


@pytest.mark.parametrize(
    "name", ["pass_count", "pass_type", "passenger", "bypass", "compass"]
)
def test_a_name_that_only_contains_pass_is_left_alone(name):
    assert blank(f"{name} = 3") == f"{name} = 3"


@pytest.mark.parametrize(
    "name",
    [PW, "passwd", "pwd", "pw", "pass", "pswd", "passphrase", "db_" + PW]
    + ["ora_pw", "dbpass", "pwd2", "pass2", "PW", "my_pass"],
)
def test_a_name_that_means_a_password_is_blanked(name):
    assert S not in blank(f"{name} = {S}")


def test_a_count_column_called_pass_count_survives_in_a_model(tmp_path):
    program = (
        "proc sql;\n"
        "    create table mi.m as select trip_id from ods.trip\n"
        "    where pass_count = 3;\nquit;\n"
    )
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    assert "pass_count = 3" in (project / "models/marts/m.sql").read_text()
    assert "blanking" not in result.output


@pytest.mark.parametrize(
    "tail, kind",
    [
        ("/* never closed\nrun;\n", "comment"),
        ("x = 'never closed;\nrun;\n", "quote"),
    ],
)
def test_a_program_ending_inside_a_comment_or_quote_is_flagged(
    tmp_path, tail, kind
):
    program = (
        "proc sql;\n    create table mi.m as select 1 as a;\nquit;\n"
        f"data mi.d;\n{tail}"
    )
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    report = (project / "report.md").read_text()
    where = f"a.sas: a {kind} opens at line 5 and never closes"
    assert where in report
    assert where in result.output
    assert "not read" in result.output


def test_a_one_line_origin_says_line_not_lines(tmp_path):
    program = "data mi.o; infile 'f.csv'; set ods.trip; run;\n"
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    stub = (project / "models/stubs/o.sql").read_text()
    assert "-- From: a.sas, line 1\n" in stub
    assert "to 1" not in (project / "report.md").read_text()


@pytest.mark.parametrize(
    "text",
    [
        f'{{"{PW}": "{S}"}}',
        f"'{PW}' => '{S}'",
        f"{PW}=%str({S})",
        f"{PW}=%quote({S})",
        f"proc pwencode in='{S}'; run;",
        f"{PW}:{S}",
        f"{PW}\n=\n'{S}'",
        f"jdbc:mysql://h/db?user=u&{PW}={S}&ssl=1",
        f"userpw={S}",
        f"sysaccpw={S}",
        f"x 'tool -{PW} {S}'",
        f"alter user x identified by '{S}'",
        f"%let pw = '{S}';",
        f"%let {PW}=%sysfunc(compress({S}));",
    ],
)
def test_more_forms_of_a_password_are_blanked(text):
    assert S not in blank(text)


def test_a_cast_to_a_column_called_pass_is_left_alone():
    assert blank("select pass::int from t") == "select pass::int from t"


def test_a_stub_that_reads_a_table_from_a_skipped_step_still_writes(tmp_path):
    program = (
        "proc sql; create table work.o1 as select trip_id from ods.trip; "
        "quit;\n"
        "proc survey data=work.o1 out=work.o1; run;\n"
    )
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    stubs = list((project / "models/stubs").glob("*.sql"))
    assert stubs
    text = "\n".join(p.read_text() for p in stubs)
    assert "no model of its own, made by a.sas, line 1" in text
    assert "skipped" not in text
    assert (project / "report.md").exists()


MIXED = """\
proc sql; create table mi.good as select trip_id from ods.trip; quit;
proc sql; create table work.w as select trip_id from ods.trip; quit;
data mi.st_w; infile 'f.csv'; set work.w; run;
data mi.st3; infile 'f.csv'; set ods.trip; run;
proc sql; create table mi.top as select trip_id from mi.st3; quit;
proc sql; create table mi.final as select trip_id from mi.top; quit;
data mi.over1; infile 'f.csv'; set ods.trip; run;
proc sql; create table mi.over1 as select trip_id from ods.trip; quit;
proc sql; create table mi.over2 as select trip_id from ods.trip; quit;
data mi.over2; infile 'f.csv'; set ods.trip; run;
data mi.st_early; infile 'f.csv'; set mi.good; run;
proc sql; create table mi.good as select trip_id from ods.trip; quit;
data mi.st_late; infile 'f.csv'; set mi.good; run;
proc sql; create table work.s as select trip_id from ods.trip; quit;
proc survey data=work.s out=work.s; run;
proc survey data=work.s out=work.s; run;
data mi.st_s; infile 'f.csv'; set work.s; run;
"""


def test_a_program_mixing_steps_and_stubs_in_every_order_is_written(tmp_path):
    result, project = run_sas_dbt({"a.sas": MIXED}, tmp_path)
    assert result.exit_code == 0, result.output
    report = (project / "report.md").read_text()
    assert "skipped" in report
    names = ["st_w", "st3", "over1_2", "over2", "st_early", "st_late"]
    for name in names + ["s", "s_2", "st_s"]:
        assert (project / f"models/stubs/{name}.sql").exists(), name
    assert (project / "models/marts/final.sql").exists()
    assert (
        "no model of its own"
        in (project / "models/stubs/st_w.sql").read_text()
    )


@pytest.mark.parametrize(
    "text", ["'Day pass: adult'", "pass: 1", "select 'pass: adult' as t"]
)
def test_the_colon_form_is_kept_for_names_that_mean_only_a_password(text):
    assert blank(text) == text


@pytest.mark.parametrize(
    "text",
    [f'{{"pass": "{S}"}}', f"{PW}: {S}", f"db_{PW}:{S}", f"'pw': '{S}'"],
)
def test_the_colon_form_is_blanked_for_a_password_name_or_a_quoted_key(text):
    assert S not in blank(text)


def two_programs(tmp_path):
    return run_sas_dbt(
        {
            "bad.sas": "proc sql; create table mi.bad as select 1 as x; quit;"
            "\ndata mi.badstub; infile 'f.csv'; set mi.bad; run;\n",
            "fine.sas": "proc sql; create table mi.fine as select 2 as x; "
            "quit;\ndata mi.finestub; infile 'f.csv'; set mi.fine; run;\n",
        },
        tmp_path,
    )


def test_a_fault_writing_one_model_leaves_the_others_written(
    tmp_path, monkeypatch
):
    from sas_lineage.dbt_project.parts import marts

    real = marts._sql

    def broken(model):
        if model.name == "bad":
            raise RuntimeError("boom")
        return real(model)

    monkeypatch.setattr(marts, "_sql", broken)
    result, project = two_programs(tmp_path)
    assert result.exit_code == 0, result.output
    assert (
        "Model could not be written"
        in (project / "models/marts/bad.sql").read_text()
    )
    assert "select 2" in (project / "models/marts/fine.sql").read_text()
    report = (project / "report.md").read_text()
    line = "models/marts/bad.sql: bad.sas: RuntimeError: boom"
    assert line in report
    assert "bad.sas: RuntimeError: boom" in result.output


def test_a_fault_writing_one_stub_leaves_the_others_written(
    tmp_path, monkeypatch
):
    from sas_lineage.dbt_project.parts import stubs

    real = stubs._sql

    def broken(stub, plan):
        if stub.output.name == "badstub":
            raise RuntimeError("boom")
        return real(stub, plan)

    monkeypatch.setattr(stubs, "_sql", broken)
    result, project = two_programs(tmp_path)
    assert result.exit_code == 0, result.output
    assert (
        "could not be written"
        in (project / "models/stubs/badstub.sql").read_text()
    )
    assert (
        "Stub: the infile statement"
        in (project / "models/stubs/finestub.sql").read_text()
    )
    assert "bad.sas: RuntimeError: boom" in (project / "report.md").read_text()


def test_a_fault_building_one_model_skips_it_and_names_the_error(
    tmp_path, monkeypatch
):
    from sas_lineage.dbt_project import fold

    real = fold._model

    def broken(step, *rest):
        if step.output.name == "bad":
            raise RuntimeError("boom")
        return real(step, *rest)

    monkeypatch.setattr(fold, "_model", broken)
    result, project = two_programs(tmp_path)
    assert result.exit_code == 0, result.output
    assert (project / "models/marts/fine.sql").exists()
    assert not (project / "models/marts/bad.sql").exists()
    assert (
        "not built, RuntimeError: boom" in (project / "report.md").read_text()
    )


def test_the_screen_and_the_report_count_the_same_flags(tmp_path):
    program = (
        "proc sql; create table mi.m as select trip_id from ods.trip "
        "where pass = 'A'; quit;\n"
    )
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    report = (project / "report.md").read_text()
    assert "## Models changed by password blanking" in report
    assert "- Flags: 1" in report
    assert "; 1 flags;" in result.output


def test_a_pass_through_query_is_named_for_what_it_is(tmp_path):
    program = (
        "proc sql; create table mi.conn_x as select * from connection to "
        "oracle (select trip_id from trips); quit;\n"
    )
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    stub = (project / "models/stubs/conn_x.sql").read_text()
    assert "-- Stub: pass-through query to oracle, another database" in stub
    assert "-- Reads: nothing" in stub
    assert "not `as select`" not in (project / "report.md").read_text()


@pytest.mark.parametrize(
    "program, macro, text",
    [
        (
            "proc sql; create table mi.count_&ds as select 1 as a from ods.t;"
            " quit;",
            "&ds",
            "mi.count_&ds",
        ),
        (
            "proc sql; create table &lib..trips as select 1 as a from ods.t;"
            " quit;",
            "&lib",
            "&lib..trips",
        ),
        (
            "proc sql; create table mi.&name as select 1 as a from ods.t;"
            " quit;",
            "&name",
            "mi.&name",
        ),
        ("proc sort data=ods.t out=mi.x_&ds; by a; run;", "&ds", "mi.x_&ds"),
        ("data mi.x&ds; infile 'f.csv'; set ods.t; run;", "&ds", "mi.x&ds"),
        (
            "proc sql; create table mi.%nm as select 1 as a from ods.t; quit;",
            "%nm",
            "mi.%nm",
        ),
    ],
)
def test_a_table_name_that_holds_a_macro_is_listed_not_guessed(
    tmp_path, program, macro, text
):
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    assert result.exit_code == 0, result.output
    report = (project / "report.md").read_text()
    assert f"table name {text} depends on {macro}" in report
    assert "## Not translated" in report
    assert not list((project / "models").glob("stubs/*.sql"))


def test_options_are_not_names(tmp_path):
    program = "data mi.t(keep=&vars); infile 'f.csv'; set ods.s; run;\n"
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    stub = (project / "models/stubs/t.sql").read_text()
    assert "-- Stub: keep=&vars is not a plain list of names\n" in stub
    assert "depends on" not in stub
    assert "## Not translated" not in (project / "report.md").read_text()


def test_an_unknown_read_shows_in_the_reads_line_and_changes_no_reason(
    tmp_path,
):
    program = "data mi.out; infile 'f.csv'; set mi.x_&ds; run;\n"
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    stub = (project / "models/stubs/out.sql").read_text()
    assert "-- Stub: the infile statement is not translated\n" in stub
    assert "-- Reads: mi.x_&ds (name depends on &ds)\n" in stub


def test_an_unknown_write_is_listed_beside_an_ordinary_stub(tmp_path):
    program = "data mi.a mi.b_&ds; infile 'f.csv'; set ods.t; run;\n"
    result, project = run_sas_dbt({"a.sas": program}, tmp_path)
    stub = (project / "models/stubs/a.sql").read_text()
    assert "-- Stub: the data statement option &\n" in stub
    report = (project / "report.md").read_text()
    assert "table name mi.b_&ds depends on &ds: a.sas line 1" in report
    found = re.search(
        r"Statements: (\d+): (\d+) translated, (\d+) in Stubs, "
        r"(\d+) not translated",
        report,
    )
    total, steps, stubs, left = map(int, found.groups())
    assert total == steps + stubs + left


SCANNED = [
    ("data mi.t(keep=&vars); set ods.s; run;", ["mi.t"], [], ["ods.s"], []),
    ("data mi.out; set mi.x_&ds; run;", ["mi.out"], [], [], ["mi.x_&ds"]),
    (
        "data mi.a mi.b_&ds; set ods.t; run;",
        ["mi.a"],
        ["mi.b_&ds"],
        ["ods.t"],
        [],
    ),
    (
        "proc sql; create table &lib..trips as select 1 from ods.t; quit;",
        [],
        ["&lib..trips"],
        ["ods.t"],
        [],
    ),
    (
        "proc sort data=ods.t out=mi.x_&ds; by a; run;",
        [],
        ["mi.x_&ds"],
        ["ods.t"],
        [],
    ),
    (
        "proc sql; create table mi.o as select * from ods.t a join "
        "mi.y_&ds b on a.i = b.i; quit;",
        ["mi.o"],
        [],
        ["ods.t"],
        ["mi.y_&ds"],
    ),
    (
        "data mi.o; merge ods.a mi.b_&ds; by id; run;",
        ["mi.o"],
        [],
        ["ods.a"],
        ["mi.b_&ds"],
    ),
    (
        "proc sql; create table mi.o as select * from ods.t where x = &v;"
        " quit;",
        ["mi.o"],
        [],
        ["ods.t"],
        [],
    ),
    ('data mi.o; set ods.t; x = "&a"; run;', ["mi.o"], [], ["ods.t"], []),
]


@pytest.mark.parametrize("sas, writes, bad_writes, reads, bad_reads", SCANNED)
def test_the_scan_separates_known_and_unknown_tables(
    sas, writes, bad_writes, reads, bad_reads
):
    from sas_lineage.translator.statements import split_statements
    from sas_lineage.translator.tables import scan

    found = scan(tuple(split_statements("a.sas", sas)))
    label = lambda t: f"{t[0]}.{t[2]}"  # noqa: E731
    assert [label(t) for t in found.writes] == writes
    assert [u.text for u in found.unknown_writes] == bad_writes
    assert [label(t) for t in found.reads] == reads
    assert [u.text for u in found.unknown_reads] == bad_reads


@pytest.mark.parametrize(
    "text, blanked",
    [
        (
            "libname x oracle user=a password=ab,cd path=p;",
            "libname x oracle user=a password=XXXX path=p;",
        ),
        ("libname x pwd=a(b)c;", "libname x pwd=XXXX;"),
        ("password: ab,cd rest", "password: XXXX rest"),
        ("--password ab(c)d next", "--password XXXX next"),
    ],
)
def test_an_unquoted_value_runs_to_the_space_or_semicolon(text, blanked):
    assert blank(text) == blanked
