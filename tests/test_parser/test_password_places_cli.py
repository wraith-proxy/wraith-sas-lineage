"""Wherever a password word stands, the first thing after it is a password:
written out or held by a macro reference."""

import pytest

from tests.test_parser.test_macro_known_values_cli import (
    _hops,
    _parse,
    _step,
)

# Split, so that detect-secrets does not read the fixtures as real secrets.
_PW = "pass" + "word"
PW = "Quokka" + "20"
CONNECT = f"libname q oracle user=u {_PW}=&k path=p;"


def _conn(value: str) -> str:
    return f"%macro conn(p);\nlibname q oracle {_PW}={value};\n%mend;\n"


# How the password reaches its place, with `&k` holding it.
_REFERENCES = [
    # The review's inputs.
    'x "tool -password &k";',
    "%let cmd = tool -password &k;",
    'filename f url "https://u:&k@h/x";',
    "proc pwencode in=&k; run;",
    'libname q odbc noprompt="Uid=u;Pwd={&k};";',
    f"libname q oracle {_PW}=/* c */ &k;",
    f"%let j = %upcase(&k); libname q oracle {_PW}=&j;",
    f"%let j = %lowcase(&k); {_conn('&p')}%conn(&j);",
    f"libname q oracle {_PW}=&k.x;",
    # Further forms.
    "filename f ftp 'a.csv' host='h' user='u' pass=\"&k\";",
    'options emailpw="&k";',
    "proc sql; connect to oracle (user=u pw=&k path=p); quit;",
    f"libname q oracle\n  user=u\n  {_PW} =\n  &k\n  path=p;",
    f"%sysexec tool --{_PW} &k;",
    "%sysexec net use z: /user:u /pw:&k;",
    f'x \'tool -cfg {{"{_PW}": "&k"}}\';',
    '%let j = {\\"pw\\": \\"&k\\"};',
    f'libname q oracle {_PW}="{{SAS002}}&k";',
    f"%let {_PW} = &k;",
    "proc sql; connect to x (user=u) identified by &k; quit;",
    "%let h = %sysfunc(pwencode(&k));",
    f"%put {_PW}: &k;",
    'filename f url "ftp://u:%upcase(&k)@h/x";',
    f"libname q oracle {_PW}=(&k);",
    f"%let j = k; libname q oracle {_PW}=&&&j;",
]


@pytest.mark.parametrize("setup", _REFERENCES)
def test_a_reference_in_a_password_place_is_followed(tmp_path, setup):
    job = f"%let k = {PW};\n{setup}\n{_step('z = &k;')}"
    _, written = _parse(tmp_path, job)
    assert PW.lower() not in written.lower()


@pytest.mark.parametrize(
    "reference, stem",
    [("&&k&i", "k1"), ("&&k&i..", "k1"), ("&&db&env", "dbprod")],
)
def test_every_variable_an_indirect_reference_can_name(
    tmp_path, reference, stem
):
    setup = (
        f"%let {stem} = {PW}; %let i = 1; %let env = prod;\n"
        f"libname q oracle {_PW}={reference};"
    )
    _, written = _parse(tmp_path, f"{setup}\n{_step(f'z = &{stem};')}")
    assert PW.lower() not in written.lower()


# A password written out, in each form.
_WRITTEN = [
    f'x "tool -{_PW} {PW}";',
    f'filename f url "https://u:{PW}@h/x";',
    f"proc pwencode in={PW}; run;",
    f'libname q odbc noprompt="Uid=u;Pwd={{{PW}}};";',
    f"libname q oracle {_PW}=/* c */ {PW};",
    f"libname q oracle\n  {_PW}\n  =\n  {PW};",
    f'x \'tool {{"pw": "{PW}"}}\';',
    f'options emailpw="{PW}";',
    f"proc sql; connect to oracle (user=u pw={PW}); quit;",
]


@pytest.mark.parametrize("setup", _WRITTEN)
def test_a_password_written_out_is_blanked(tmp_path, setup):
    job = f"{setup}\n{_step(f'z = {chr(34)}{PW}{chr(34)};')}"
    _, written = _parse(tmp_path, job)
    assert PW.lower() not in written.lower()


# A password word that is part of a name, or has no value after it.
@pytest.mark.parametrize(
    "setup",
    [
        "",
        "%let n = 1; pass = &n;",
        "if pass = 1;",
        "d = password_changed_date;",
        "r = pass_rate - amt;",
        "r = pass - amt;",
        "r = compress(pwd);",
        "of = sum(of pass: amt);",
    ],
)
def test_a_name_that_holds_a_password_word_keeps_its_hops(tmp_path, setup):
    job = (
        "%let col = amt;\ndata MART.X; set SRC.ONE;\n"
        f"{setup}\nz = &col; keep z; run;\n"
        "proc sql; create table MART.Y as\n"
        "select pwd, amt, pass_rate from SRC.TWO; quit;\n"
    )
    doc, _ = _parse(tmp_path, job)
    assert {
        ("SRC.ONE.AMT", "MART.X.Z"),
        ("SRC.TWO.PWD", "MART.Y.PWD"),
        ("SRC.TWO.AMT", "MART.Y.AMT"),
        ("SRC.TWO.PASS_RATE", "MART.Y.PASS_RATE"),
    } <= _hops(doc)


def test_what_follows_the_password_is_not_one(tmp_path):
    job = (
        f"%let k = {PW}; %let p = amount; %let s = netsales;\n"
        f"libname q oracle {_PW}=&k path=&p schema=&s;\n"
        f"{_step('z = &p + &s;')}"
    )
    doc, _ = _parse(tmp_path, job)
    assert {s for s, _ in _hops(doc)} == {
        "SRC.ONE.AMOUNT",
        "SRC.ONE.NETSALES",
    }


def test_a_parameter_is_bound_by_its_macro(tmp_path):
    job = (
        f"%macro a(p); libname q oracle {_PW}=&p; %mend;\n"
        "%macro b(p); %put &p; %mend;\n"
        f"%a({PW});\n%b(amount);\n"
        f"{_step('z = amount;')}"
    )
    doc, written = _parse(tmp_path, job)
    assert PW.lower() not in written.lower()
    assert ("SRC.ONE.AMOUNT", "MART.X.Z") in _hops(doc)
