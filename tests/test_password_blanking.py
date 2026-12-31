"""A password written in SAS reaches nothing sas-parse writes, nor anything
built from what it writes."""

import json
import os
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.dbt_project.cli import main as dbt_main
from sas_lineage.openlineage.cli import main as openlineage_main
from sas_lineage.parser.cli import main as parse_main
from sas_lineage.schema_mapper.cli import main as map_main
from sas_lineage.secrets import KnownPasswords, blank
from sas_lineage.viewer.cli import main as viewer_main

# Split, so that detect-secrets does not read the fixtures as real secrets.
_PW = "pass" + "word"

# Where a job can hold a password -> a value found nowhere else.
_PLANTED = {
    "libname": "Plant3dLibname",
    "connect": "Plant3dConnect",
    "let": "Plant3dLet",
    "encoded": "Plant3dEncoded",
    "url": "Plant3dUrl",
    "remote": "Plant3dRemote",
    "assigned": "Plant3dAssigned",
    "comment": "Plant3dComment",
    "log": "Plant3dLog",
    "infile": "Plant3dInfile",
    "import": "Plant3dImport",
    "argument": "Plant3dArgument",
    "default": "Plant3dDefault",
    "gap": "Plant3dGap",
}


def _job(secret: dict[str, str]) -> str:
    return f"""\
%let dbpass = {secret["let"]};
libname SRC odbc dsn=sales user=bob {_PW}="{secret["libname"]}";
libname MART base '/data/mart' pw="{secret["libname"]}";

proc sql;
  connect to odbc (dsn=sales user=bob {_PW}="{secret["connect"]}");
  create table MART.ORDERS as
  select ID, NET from connection to odbc
    (select ID, NET from ORDERS where pwd='{secret["connect"]}');
quit;

proc sql;
  create table MART.SALES as
  select s.ID, s.GROSS as TOTAL /* {_PW}={secret["comment"]} */
  from SRC.SALES s
  where s.CODE ne "{{SAS002}}{secret["encoded"]}";
quit;

data MART.WEB;
  infile "ftp://bob:{secret["url"]}@files/web.csv" dlm=',';
  input ID AMOUNT;
run;

data MART.PAGE;
  infile "http://bob:{secret["infile"]}@host/f.csv";
  input ID AMOUNT;
run;

proc import datafile="http://bob:{secret["import"]}@host/g.csv"
  out=MART.PULLED dbms=csv replace;
run;

%macro load(user=, {_PW}=);
  data MART.LOADED; set SRC.A; KEY = "&{_PW}" || ID; run;
%mend;
%load(user=bob, {_PW}={secret["argument"]});

%macro pull(pw="{secret["default"]}");
  data MART.PULL; set SRC.B; KEY = &pw || ID; run;
%mend;
%pull();

data MART.USERS;
  set SRC.USERS;
  user_{_PW} = "{secret["assigned"]}" || ID;
  CHECKED = ID;
run;

data MART.TOKENS;
  set SRC.TOKENS;
  TOKEN = cats("&dbpass", ID);
run;

%nobody_has_this(table=MART.HIDDEN, {_PW}={secret["gap"]});

proc sql;
  create table MART.ODD as
  select dog("{_PW}={secret["gap"]}", ID) as NET from SRC.ODD;
quit;

rsubmit PROD {_PW}="{secret["remote"]}";
  data MART.FAR;
    set SRC.FAR;
    NET = GROSS;
  run;
endrsubmit;
"""


def _log(secret: dict[str, str]) -> str:
    return (
        f"SYMBOLGEN:  Macro variable DBPASS resolves to {secret['let']}\n"
        f'MPRINT(LOAD):   libname SRC odbc {_PW}="{secret["log"]}";\n'
        "MPRINT(LOAD):   data MART.TOKENS;\n"
        "MPRINT(LOAD):   set SRC.TOKENS;\n"
        f'MPRINT(LOAD):   TOKEN = cats("{secret["let"]}", ID);\n'
        "MPRINT(LOAD):   run;\n"
        "MPRINT(LOAD):   proc sql;\n"
        "MPRINT(LOAD):   create table MART.LOGGED as select ID,\n"
        f"MPRINT(LOAD):   case when {_PW}='{secret['log']}' then A end as B\n"
        "MPRINT(LOAD):   from SRC.LOGGED;\n"
        "MPRINT(LOAD):   quit;\n"
    )


def _run(command, *args) -> str:
    result = CliRunner().invoke(command, [str(a) for a in args])
    assert result.exit_code == 0, result.output
    return result.output


def _build(root: Path, secret: dict[str, str]) -> dict[str, str]:
    """Every output of every tool, and the screen, by name."""
    code, logs, out = root / "code", root / "logs", root / "out"
    for folder in (code, logs, out):
        folder.mkdir(parents=True)
    (code / "LOAD_SALES.sas").write_text(_job(secret))
    (logs / "LOAD_SALES.log").write_text(_log(secret))
    provenance, events = out / "provenance.json", out / "events.json"
    screen = _run(
        parse_main,
        *("--code-dir", code, "--log-dir", logs),
        *("--output", provenance, "--report", out / "report.json"),
    )
    screen += _run(openlineage_main, "--input", provenance, "--output", events)
    screen += _run(
        viewer_main, "--input", events, "--output", out / "viewer.json"
    )
    screen += _run(
        map_main,
        *("--provenance", provenance, "--db", out / "lineage.db"),
        *("--contracts-dir", out / "contracts"),
        *("--gaps", out / "gaps.json", "--diff", out / "diff.json"),
    )
    screen += _run(
        dbt_main,
        *("--code-dir", code, "--log-dir", logs, "--output", out / "dbt"),
    )
    texts = {
        str(p.relative_to(out)): p.read_bytes().decode(errors="replace")
        for p in out.rglob("*")
        if p.is_file()
    }
    return {**texts, "screen": screen}


@pytest.fixture(scope="module")
def outputs(tmp_path_factory) -> dict[str, str]:
    return _build(tmp_path_factory.mktemp("planted"), _PLANTED)


def test_every_kind_of_output_is_searched(outputs):
    assert {
        "provenance.json",
        "report.json",
        "events.json",
        "viewer.json",
        "lineage.db",
        "gaps.json",
        "diff.json",
        "screen",
    } <= set(outputs)
    assert any(name.startswith("contracts") for name in outputs)
    assert {"dbt/report.md", "dbt/sas_dbt_record.json"} <= set(outputs)
    assert any(
        name.startswith("dbt/models") and "MART.PULL" in text.upper()
        for name, text in outputs.items()
    )


@pytest.mark.parametrize("place", sorted(_PLANTED))
def test_a_password_is_in_no_output(outputs, place):
    secret = _PLANTED[place].upper()
    assert [n for n, text in outputs.items() if secret in text.upper()] == []


def _statements(outputs: dict[str, str]) -> dict[str, str]:
    found = json.loads(outputs["provenance.json"])["statements"]
    return {s["id"]: s["text"] for s in found}


def test_a_statement_stays_the_real_code_but_for_the_password(outputs):
    (text,) = (t for t in _statements(outputs).values() if "MART.USERS" in t)
    assert text == (
        "data MART.USERS;\n  set SRC.USERS;\n"
        f'  user_{_PW} = "XXXX" || ID;\n  CHECKED = ID;\nrun;'
    )


def test_the_job_has_gaps_that_could_carry_one(outputs):
    gaps = json.loads(outputs["provenance.json"])["gaps"]
    assert {"macro_not_supplied", "step_not_read"} <= {
        g["reason"] for g in gaps
    }


def test_ids_do_not_depend_on_the_password(outputs, tmp_path):
    other = _build(tmp_path, {k: f"Changed{k}" for k in _PLANTED})
    assert _statements(other) == _statements(outputs)
    tables = [
        {t["id"] for t in json.loads(o["provenance.json"])["tables"]}
        for o in (other, outputs)
    ]
    assert tables[0] == tables[1]


def test_a_library_path_is_kept_and_a_password_is_not_a_path(outputs):
    tables = json.loads(outputs["provenance.json"])["tables"]
    paths = {t["libref"]: t["path"] for t in tables if t["libref"] != "FILE"}
    assert paths["MART"] == "/data/mart"
    assert paths["SRC"] == "SALES"


def test_only_passwords_are_blanked_by_value():
    known = KnownPasswords(
        f"first_pass = 'FAIL'; {_PW}='&dbpass'; pass = score; "
        f"db_{_PW} = 'Plant3d';",
        [("KEY", "cust_id"), ("DBPASS", "Plant3dLet"), ("USER_PW", "Y")],
    )
    kept = "case when a='FAIL' or b='Y' then 'score' else 'cust_id' end"
    assert known.blank(kept) == kept
    assert known.blank('cats("&dbpass", x)') == 'cats("&dbpass", x)'
    assert known.blank("concat('bob/Plant3d', 'Plant3dLet')") == (
        "concat('bob/XXXX', 'XXXX')"
    )
    # An apostrophe in a comment must not hide the strings after it.
    assert known.blank("* don't; x='Plant3dLet';") == "* don't; x='XXXX';"
    assert known.blank("PLANT = Plant3d") == "PLANT = Plant3d"


def test_an_apostrophe_on_an_earlier_line_does_not_hide_a_string():
    known = KnownPasswords(f"%let db{_PW} = Plant3d;")
    assert known.blank("SAS's note\nx = 'bob/Plant3d';") == (
        "SAS's note\nx = 'bob/XXXX';"
    )


# Each has a quote of its own that opens no string.
_COMMENTS = [
    "* the users' note;",
    "/* I'm done */",
    "/* the '90s feed */",
    """/* 5" pipe */""",
]


def _neither_tool_keeps_it(tmp_path: Path, job: str) -> None:
    """`job`, run through both tools, with the password Plant9Sub."""
    code = tmp_path / "code"
    code.mkdir()
    # Stated in the same job: sas-parse learns a password for its own job.
    (code / "b.sas").write_text(f"%let db{_PW} = Plant9Sub;\n{job}\n")
    out = tmp_path / "p.json"
    screen = _run(
        parse_main,
        *("--code-dir", code),
        *("--output", out, "--report", tmp_path / "r.json"),
    )
    parsed = screen + out.read_text() + (tmp_path / "r.json").read_text()
    built = _dbt(code, tmp_path / "dbt")
    for text in (parsed, built):
        assert "bob/" in text
        assert "Plant9Sub" not in text


@pytest.mark.parametrize("quote", ["'", '"'])
@pytest.mark.parametrize("gap", ["\n", " "], ids=["above", "beside"])
@pytest.mark.parametrize("comment", _COMMENTS)
def test_a_quote_in_a_comment_hides_no_password(tmp_path, comment, gap, quote):
    step = (
        f"data mart.c; set src.b; K = {quote}bob/Plant9Sub{quote} || ID; run;"
    )
    _neither_tool_keeps_it(tmp_path, f"{comment}{gap}{step}")


_STEP_C = "data mart.c; set src.b;"
_STRAY = {
    "a string over two lines": (
        f"* the users' note;\n{_STEP_C} K = 'a\n bob/Plant9Sub' || ID; run;"
    ),
    "a comment opener in a string": (
        f'{_STEP_C} P="/d/*"; /* 5" */ K = "bob/Plant9Sub" || ID; run;'
    ),
    "a statement comment with a double quote": (
        f'{_STEP_C} * 5" pipe; K = "bob/Plant9Sub" || ID; run;'
    ),
    "a statement comment between strings": (
        f"""{_STEP_C} a="it's"; * users' x; y='bob/Plant9Sub' || ID; run;"""
    ),
}


@pytest.mark.parametrize("job", _STRAY.values(), ids=list(_STRAY))
def test_a_stray_quote_hides_no_password(tmp_path, job):
    _neither_tool_keeps_it(tmp_path, job)


@pytest.mark.parametrize(
    "part",
    [
        "x = 'Plant9Sub",
        "Plant9Sub' || ID",
        "x = 'bob/Plant9Sub",
        'bob/Plant9Sub" || ID',
        '* 5" pipe; x = "bob/Plant9Sub";',
        """a="it's"; * users' x; y='bob/Plant9Sub';""",
    ],
)
def test_a_part_of_a_string_keeps_no_password(part):
    known = KnownPasswords(f"%let db{_PW} = Plant9Sub;")
    assert "Plant9Sub" not in known.blank(part)


def test_a_number_password_does_not_match_inside_a_longer_number():
    known = KnownPasswords(f"%let db{_PW} = 1234;")
    kept = "%let limit = '512349'; x = '12345';"
    assert known.blank(kept) == kept
    assert known.blank_value("512349") == "512349"
    assert known.blank("x = 'id-1234';") == "x = 'id-XXXX';"
    assert known.blank_value("bob/1234") == "bob/XXXX"


def test_a_known_password_is_found_in_either_case():
    known = KnownPasswords(f"%let db{_PW} = Plant9Cut;")
    assert known.blank("intnx('plant9cut', d) 'a PLANT9CUT'") == (
        "intnx('XXXX', d) 'a XXXX'"
    )
    assert known.blank_value("bob/PLANT9CUT") == "bob/XXXX"
    assert known.scrub("ran plant9cut") == "ran XXXX"


@pytest.mark.parametrize("name", [f"{_PW}_status", "pwd_type", "pwd_expiry"])
def test_a_name_that_only_holds_the_word_teaches_nothing(name):
    known = KnownPasswords(f"{name} = 'FAIL'; libname a odbc {name}=FAIL;")
    kept = "if RESULT = 'FAIL' then BAD = 'FAILED rows';"
    assert known.blank(kept) == kept


@pytest.mark.parametrize(
    "stated, translated",
    [
        ('"O\'Brien77"', "'O''Brien77'"),
        ("'O''Brien77'", '"O\'Brien77"'),
        ("'Say\"So77'", '"Say""So77"'),
        ('"Say""So77"', "'Say\"So77'"),
    ],
)
def test_a_password_with_a_quote_in_it_is_known_however_written(
    stated, translated
):
    known = KnownPasswords(f"db_{_PW}2 = {stated};")
    assert (
        known.blank(f"x = {translated}")
        == f"x = {translated[0]}XXXX" + (translated[0])
    )


@pytest.mark.parametrize(
    "statement",
    [
        "libname a oracle user=bob pw=Plant3dBare;",
        "libname a oracle user=bob orapw='Plant3dBare' path=x;",
        "filename f ftp 'f.csv' user='bob' pass=Plant3dBare;",
        "proc sql; connect to odbc (user=bob dbpass=Plant3dBare);",
        "signon prod user=bob pass=Plant3dBare;",
        "rsubmit prod pw='Plant3dBare';",
        f"/* bob's; */\nlibname a odbc {_PW}=Plant3dBare;",
        f"libname a /* bob's; */ odbc {_PW}=Plant3dBare;",
        "libname a odbc\n  noprompt='uid=bob;pwd=Plant3dBare;';",
    ],
)
def test_a_statement_that_connects_teaches_its_password(statement):
    known = KnownPasswords(statement)
    assert known.blank("x = 'Plant3dBare';") == "x = 'XXXX';"


@pytest.mark.parametrize(
    "statement",
    [
        "data a; first_pass = 'FAIL'; pass = FAIL; run;",
        "proc print; where pass='FAIL'; run;",
        "libname a oracle pw=&FAIL user=bob; libname b oracle pw=%FAIL;",
        "libname a oracle pw=abc; x = 'abc';",
        "libname a oracle user=bob; pass = 'FAIL';",
    ],
)
def test_a_password_name_elsewhere_teaches_nothing(statement):
    kept = "x = 'FAIL'; y = 'abc';"
    assert KnownPasswords(statement).blank(kept) == kept


def _dbt(code: Path, out: Path, *args) -> str:
    """Every file of the project `sas-dbt` writes, and its screen."""
    screen = _run(dbt_main, "--code-dir", code, "--output", out, *args)
    return screen + "".join(
        p.read_text(errors="replace")
        for p in sorted(out.rglob("*"))
        if p.is_file()
    )


def test_a_default_in_a_shared_macro_is_known(tmp_path):
    code, macros = tmp_path / "code", tmp_path / "macros"
    code.mkdir()
    macros.mkdir()
    (macros / "outer.sas").write_text("%macro outer(); %inner(); %mend;\n")
    (macros / "inner.sas").write_text(
        f"%macro inner({_PW}=Plant3dShared); %mend;\n"
    )
    (code / "defs.inc").write_text("%let dbpass = Plant3dInclude;\n")
    (code / "J.sas").write_text(
        "%include 'defs.inc';\n"
        "%outer();\n"
        "data MART.C; set SRC.A;\n"
        '  KEY = "Plant3dShared" || "Plant3dInclude" || ID;\n'
        "run;\n"
    )
    out = tmp_path / "p.json"
    _run(
        parse_main,
        *("--code-dir", code, "--macro-dir", macros),
        *("--output", out, "--report", tmp_path / "r.json"),
    )
    assert "KEY" in out.read_text()
    assert "Plant3d" not in out.read_text()
    project = _dbt(code, tmp_path / "dbt", "--macro-dir", macros)
    assert "KEY" in project
    assert "Plant3d" not in project


def test_an_argument_only_the_log_states_is_known(tmp_path):
    code, logs = tmp_path / "code", tmp_path / "logs"
    code.mkdir()
    logs.mkdir()
    (code / "J.sas").write_text(
        'data MART.C; set SRC.A; KEY = "Plant3dLogged" || ID; run;\n'
    )
    (logs / "J.log").write_text(
        f"MLOGIC(LOAD):  Parameter {_PW.upper()} has value Plant3dLogged\n"
    )
    out = tmp_path / "p.json"
    _run(
        parse_main,
        *("--code-dir", code, "--log-dir", logs),
        *("--output", out, "--report", tmp_path / "r.json"),
    )
    assert "KEY" in out.read_text()
    assert "Plant3d" not in out.read_text()
    project = _dbt(code, tmp_path / "dbt", "--log-dir", logs)
    assert "KEY" in project
    assert "Plant3d" not in project


def _parse_one(tmp_path: Path, job: str, *args, log: str = "") -> str:
    """provenance.json of one job, run through sas-parse."""
    code, logs = tmp_path / "code", tmp_path / "logs"
    code.mkdir()
    logs.mkdir()
    (code / "J.sas").write_text(job)
    if log:
        (logs / "J.log").write_text(log)
    out = tmp_path / "p.json"
    _run(
        parse_main,
        *("--code-dir", code, "--log-dir", logs, *args),
        *("--output", out, "--report", tmp_path / "r.json"),
    )
    return out.read_text()


_STEP = 'data MART.C; set SRC.A; KEY = "Plant3dValue" || ID; run;\n'


def test_a_log_value_with_blanks_after_it_is_known(tmp_path):
    log = f"MLOGIC(A):  Parameter {_PW.upper()} has value Plant3dValue   \n"
    assert "Plant3d" not in _parse_one(tmp_path, _STEP, log=log)


def test_an_include_name_too_long_to_open_does_not_stop_the_run(tmp_path):
    assert "KEY" in _parse_one(tmp_path, f"%include '{'x' * 300}';\n{_STEP}")


not_root = pytest.mark.skipif(
    os.geteuid() == 0, reason="root may read every file"
)


@pytest.fixture
def locked():
    """Takes permissions away, and gives them back for the clean-up."""
    taken = []

    def lock(path: Path, mode: int = 0) -> None:
        path.chmod(mode)
        taken.append(path)

    yield lock
    for path in taken:
        path.chmod(0o700)


@not_root
def test_an_include_in_a_closed_folder_does_not_stop_the_run(tmp_path, locked):
    closed = tmp_path / "closed"
    closed.mkdir()
    locked(closed)
    job = f"/* %include '{closed}/x.sas'; */\n{_STEP}"
    assert "KEY" in _parse_one(tmp_path, job)


@not_root
@pytest.mark.parametrize("closed", ["file", "folder"])
def test_an_unreadable_shared_macro_is_passed_over(tmp_path, locked, closed):
    macros = tmp_path / "macros"
    (macros / "a").mkdir(parents=True)
    (macros / "a" / "other.sas").write_text("%macro other(); %mend;\n")
    (macros / "z.sas").write_text(f"%macro used({_PW}=Plant3dValue); %mend;\n")
    if closed == "file":
        locked(macros / "a" / "other.sas")
    else:
        # Listed, but nothing in it can be looked at.
        locked(macros / "a", 0o600)
    text = _parse_one(tmp_path, f"%used();\n{_STEP}", "--macro-dir", macros)
    assert "KEY" in text
    assert "Plant3d" not in text


@pytest.mark.parametrize(
    "code",
    [
        "%go(user=bob, pw=Zq30Kw);",
        '%go(pw="Zq30Kw", user=bob);',
        "%go(dbpass='Zq30Kw')",
        "%macro go(user=, pw=Zq30Kw) / des='x'; %mend;",
        "%go(a=%upcase(b,c), d=(1,2), pw=Zq30Kw);",
        "%go(a=%other(pw=Zq30Kw), d=1);",
        "%go(a='x,)(', b=\"y)\", pw=Zq30Kw);",
        "%go(a=1, /* don't ), ( */\n  pw /* , */ = /* ) */ Zq30Kw\n);",
        "%go(\n  user=bob,\n  pw=Zq30Kw\n);",
        'x = "%go(pw=Zq30Kw)";',
        '%outer(t="%go(pw=Zq30Kw)");',
        "%go(a=%str(;), b=%str(%'), pw=Zq30Kw);",
        "%go(pw=%str(Zq30Kw));",
        "%go(a=1; %go(pw=Zq30Kw);",
        "/* %x( don't */ %go(pw=Zq30Kw); y='z';",
        f"%load({_PW}_status=Zq30Kw);",
        "%let dbpass = Zq30Kw;",
        "%let pw=%nrstr(Zq30Kw);",
    ],
)
def test_a_password_named_argument_is_known(code):
    assert KnownPasswords(code).blank("x = 'Zq30Kw';") == "x = 'XXXX';"


@pytest.mark.parametrize(
    "code",
    [
        "%load(status=FAIL);",
        "%go(FAIL);",
        "%go(pw=&FAIL, dbpass=%FAIL, pwd=abc);",
        "%if(pass=FAIL) %then %put;",
        "%let status = FAIL;",
        "data a; x = f(pass=FAIL); run;",
        "%report(cond=%str(pass=FAIL));",
        "%report(cond=%nrstr(a, pwd=FAIL));",
    ],
)
def test_another_argument_teaches_nothing(code):
    kept = "x = 'FAIL'; y = 'abc';"
    assert KnownPasswords(code).blank(kept) == kept


def test_a_quoted_comma_is_part_of_the_password():
    known = KnownPasswords(f"%load({_PW}=%str(abc,def));")
    assert known.blank("x = 'abc,def';") == "x = 'XXXX';"


def test_blanking_twice_changes_nothing_more(outputs):
    for text in _statements(outputs).values():
        assert blank(text) == text
