"""`sas-dbt` blanks a password one program states wherever in the project
it turns up, also where no name is beside it."""

from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.dbt_project.cli import main
from tests.test_sas_dbt.conftest import dbt_build, write_inputs

# Split, so that detect-secrets does not read the fixtures as real secrets.
_PW = "pass" + "word"
_SECRET = "Plant3dShared"

# States the password; the other program only holds its value.
STATES = f"""\
libname SRC odbc dsn=sales user=bob {_PW}="{_SECRET}";
data mart.first; set src.a; run;
"""
REPEATS = f"""\
data mart.second;
  set src.b;
  KEY = "{_SECRET}" || ID;
run;
"""


def _run(tmp_path: Path, programs: dict[str, str], *args: str) -> str:
    code = tmp_path / "code"
    code.mkdir(exist_ok=True)
    for name, text in programs.items():
        (code / name).write_text(text)
    result = CliRunner().invoke(
        main,
        ["--code-dir", str(code), "--output", str(tmp_path / "out"), *args],
    )
    assert result.exit_code == 0, result.output
    return result.output


def _project(tmp_path: Path) -> dict[str, str]:
    out = tmp_path / "out"
    return {
        p.relative_to(out).as_posix(): p.read_text()
        for p in out.rglob("*")
        if p.is_file()
    }


def test_a_password_of_one_program_is_blanked_in_another(tmp_path):
    screen = _run(tmp_path, {"a.sas": STATES, "b.sas": REPEATS})
    project = _project(tmp_path)
    assert [n for n, t in project.items() if _SECRET in t] == []
    assert "'XXXX' || coalesce(ID" in project["models/marts/second.sql"]
    said = "models/marts/second.sql: a quoted string holds a password"
    section = project["report.md"].split(
        "## Models changed by password blanking"
    )[1]
    assert said in section.split("\n## ")[0]
    assert (
        "password blanking changed the SQL of models/marts/second.sql: "
        "a known password" in screen
    )
    assert "models/marts/first.sql: a" not in screen


def test_a_second_run_changes_nothing(tmp_path):
    _run(tmp_path, {"a.sas": STATES, "b.sas": REPEATS})
    before = _project(tmp_path)
    screen = _run(tmp_path, {})
    assert "this run wrote 0 files" in screen
    assert _project(tmp_path) == before


def test_without_the_statement_the_value_stays(tmp_path):
    _run(tmp_path, {"b.sas": REPEATS})
    project = _project(tmp_path)
    assert f"'{_SECRET}' ||" in project["models/marts/second.sql"]
    assert "password blanking" not in project["report.md"]


def test_what_the_log_shows_of_another_name_is_blanked(tmp_path):
    """A log value is shown bare, so quotes cannot be what finds it."""
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "b.log").write_text(
        f"SYMBOLGEN:  Macro variable KEY resolves to {_SECRET}\n"
    )
    _run(
        tmp_path,
        {
            "a.sas": STATES,
            "b.sas": "%let key = other;\n"
            'data mart.second; set src.b; X = "&key"; run;\n',
        },
        *("--log-dir", str(logs)),
    )
    project = _project(tmp_path)
    assert "the log resolved KEY to XXXX" in project["report.md"]
    assert [n for n, t in project.items() if _SECRET in t] == []


def test_a_variable_holding_a_known_password_is_blanked(tmp_path):
    """A `%let` value becomes a dbt variable, in YAML without quotes."""
    job = (
        f"%let key = {_SECRET};\n"
        "proc sql; create table mart.second as\n"
        'select * from src.b where c = "&key"; quit;\n'
    )
    _run(tmp_path, {"a.sas": STATES, "b.sas": job})
    project = _project(tmp_path)
    assert "key: XXXX" in project["dbt_project.yml"]
    assert [n for n, t in project.items() if _SECRET in t] == []


def _leaks(tmp_path: Path, screen: str, secret: str) -> list[str]:
    """Where `secret` is: a file of the project, or the screen."""
    found = {**_project(tmp_path), "screen": screen}
    return [n for n, t in found.items() if secret.upper() in t.upper()]


def _build(tmp_path: Path) -> None:
    """The project's SQL parses and binds against empty sources."""
    project = tmp_path / "out"
    write_inputs(project, {"src.b": [{"ID": "1", "c": "x", "d": "1"}]})
    done = dbt_build(project)
    assert "Parser Error" not in done.stdout, done.stdout
    assert "Compilation Error" not in done.stdout, done.stdout


def test_a_numeric_password_in_a_variable_is_blanked_in_both_places(tmp_path):
    job = (
        "%let key = 31415926;\n"
        "proc sql; create table mart.second as\n"
        'select * from src.b where c = "&key" and d = &key; quit;\n'
    )
    states = f'libname s odbc user=bob {_PW}="31415926";\n'
    screen = _run(tmp_path, {"a.sas": states, "b.sas": job})
    project = _project(tmp_path)
    assert _leaks(tmp_path, screen, "31415926") == []
    assert "key: XXXX" in project["dbt_project.yml"]
    model = project["models/marts/second.sql"]
    assert "'{{ var('key', 'XXXX') }}'" in model
    assert "var('key', XXXX)" not in model
    assert "models/marts/second.sql: " in project["report.md"]
    _build(tmp_path)


@pytest.mark.parametrize(
    "let, blanked",
    [
        ("bob/Plant3dShared", "bob/XXXX"),
        ("bob@Plant3dShared", "bob@XXXX"),
    ],
)
def test_a_variable_that_holds_a_password_is_blanked(tmp_path, let, blanked):
    job = (
        f"%let key = {let};\n"
        "proc sql; create table mart.second as\n"
        'select * from src.b where c = "&key"; quit;\n'
    )
    screen = _run(tmp_path, {"a.sas": STATES, "b.sas": job})
    project = _project(tmp_path)
    assert _leaks(tmp_path, screen, _SECRET) == []
    assert f"key: {blanked}" in project["dbt_project.yml"]
    assert f"var('key', '{blanked}')" in project["models/marts/second.sql"]
    assert "models/marts/second.sql: " in project["report.md"]


# Each puts the password across the place where a log text is cut.
_ACROSS_160 = "v='" + "a" * 149 + _SECRET + "';"
_ACROSS_60 = "SYMBOLGEN:  Macro variable KEY " + "z" * 24 + _SECRET + " end"
_LONG_VALUE = "b" * 54 + _SECRET
_STUB = 'data mart.second; set src.b; array q{3} x y z; K = "&who"; run;\n'


@pytest.mark.parametrize(
    "job, log, shown",
    [
        ("data mart.second; set src.b; run;\n", _ACROSS_160, "log ran"),
        ("data mart.second; set src.b; run;\n", _ACROSS_60, "line 1:"),
        (
            "data _null_; set src.p; call symputx('who', v); run;\n" + _STUB,
            f"SYMBOLGEN:  Macro variable WHO resolves to {_LONG_VALUE}",
            "evidence only",
        ),
    ],
)
def test_a_cut_log_text_keeps_no_start_of_a_password(
    tmp_path, job, log, shown
):
    logs = tmp_path / "logs"
    logs.mkdir()
    prefix = "MPRINT(X):   " if log == _ACROSS_160 else ""
    (logs / "b.log").write_text(prefix + log + "\n")
    screen = _run(
        tmp_path, {"a.sas": STATES, "b.sas": job}, "--log-dir", str(logs)
    )
    assert shown in _project(tmp_path)["report.md"]
    assert _leaks(tmp_path, screen, _SECRET[:5]) == []


def test_a_password_a_stub_reason_lower_cases_is_blanked(tmp_path):
    job = f'data mart.second; set src.b; K = intnx("{_SECRET}", d, 1); run;\n'
    screen = _run(tmp_path, {"a.sas": STATES, "b.sas": job})
    assert "intnx(" in _project(tmp_path)["report.md"]
    assert _leaks(tmp_path, screen, _SECRET) == []
