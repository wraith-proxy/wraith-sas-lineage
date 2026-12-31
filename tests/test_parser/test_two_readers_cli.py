"""One rule for macro values in DI code, in a User program and between the
User Written markers, and no hand-written code dropped in silence."""

import pytest

from tests.test_parser.test_macro_known_values_cli import (
    HEADER,
    _hops,
    _parse,
)

OUT = "data mart.out; set src.t(keep=id amt); run;"
HOPS = {
    ("SRC.T.ID", "MART.OUT.ID"),
    ("SRC.T.AMT", "MART.OUT.AMT"),
}


def _user(tmp_path, code, log=""):
    return _parse(tmp_path, code, log=log)


def _marked(tmp_path, before, inside, log=""):
    job = (
        f"{before}\n{HEADER}"
        "/*---- Start of User Written Code  ----*/\n"
        f"{inside}\n"
        "/*---- End of User Written Code  ----*/\n"
    )
    return _parse(tmp_path, job, log=log)


def _flags(doc):
    return " | ".join(f["context"] for f in doc["flags"])


def _said(doc):
    return " | ".join([_flags(doc), *(g["context"] for g in doc["gaps"])])


@pytest.mark.parametrize("sep", ["\n", " "])
def test_an_unsupplied_call_with_no_semicolon_ends_before_a_step(
    tmp_path, sep
):
    doc, _ = _user(tmp_path, f"%setup_env(x){sep}{OUT}\n")
    assert _hops(doc) == HOPS
    assert "setup_env" in _flags(doc)


@pytest.mark.parametrize(
    "code",
    [
        "data mart.&t; set src.t(keep=id amt); run;",
        "proc sql; insert into mart.&t select id from src.t; quit;",
        "proc sql; create table mart.&t as select id from src.t; quit;",
    ],
)
def test_a_table_name_that_is_not_known_is_flagged(tmp_path, code):
    doc, _ = _user(tmp_path, code + "\n")
    assert "&t" in _flags(doc)


READ = "data mart.out; set src.&t(keep=id amt); run;"
INTO = "proc sql noprint; select max(nm) into :t from src.p; quit;"
DOUBT = "may have been changed by"


@pytest.mark.parametrize("reader", ["di", "user", "marked"])
def test_a_value_replaced_from_a_table_is_not_used(tmp_path, reader):
    code = f"%let t = one;\n{INTO}\n"
    if reader == "marked":
        doc, _ = _marked(tmp_path, code, READ)
    else:
        head = HEADER if reader == "di" else ""
        doc, _ = _parse(tmp_path, f"{code}{head}{READ}\n")
    assert not [h for h in _hops(doc) if h[0].startswith("SRC.ONE.")]
    assert "&t" in _said(doc).lower()


@pytest.mark.parametrize("reader", ["di", "user"])
@pytest.mark.parametrize(
    "changes",
    [
        "data _null_; set src.p; call symputx('c', colname); run;",
        "proc sql noprint; select max(nm) into :c from src.p; quit;",
    ],
)
def test_an_expression_does_not_use_a_replaced_value(
    tmp_path, reader, changes
):
    head = HEADER if reader == "di" else ""
    step = "data mart.out; set src.one; z = &c; keep z; run;"
    doc, _ = _parse(tmp_path, f"%let c = a;\n{changes}\n{head}{step}\n")
    assert ("SRC.ONE.A", "MART.OUT.Z") not in _hops(doc)
    assert "&c" in _said(doc).lower()


@pytest.mark.parametrize("reader", ["di", "user"])
@pytest.mark.parametrize(
    "call",
    [
        "%error_check;",
        "%&which;",
        "data _null_; rc = dosubl('x'); run;",
        "data _null_; v = resolve('x'); run;",
        "%syscall set(dsid);",
    ],
)
def test_a_gap_stands_beside_a_hop_from_a_doubtful_value(
    tmp_path, reader, call
):
    head = HEADER if reader == "di" else ""
    step = "data mart.out; set src.one; z = &c; keep z; run;"
    doc, _ = _parse(tmp_path, f"%let c = a;\n{call}\n{head}{step}\n")
    assert ("SRC.ONE.A", "MART.OUT.Z") in _hops(doc)
    assert any("&c" in g["context"] for g in doc["gaps"])
    assert f"&c {DOUBT}" in _flags(doc)


@pytest.mark.parametrize(
    "setup, step, table",
    [
        (
            "%let t = one; %let i = 1; %let t1 = two;",
            "data mart.out; set src.&&t&i; z = id; keep z; run;",
            "SRC.TWO.ID",
        ),
        (
            "%let a = c;",
            "proc sql; create table mart.out as select &a..id as z\n"
            "from src.cust as &a; quit;",
            "SRC.CUST.ID",
        ),
        (
            "%let col = id;",
            "proc sql; create table mart.out as select c.&col\n"
            "from src.cust as c; quit;",
            "SRC.CUST.ID",
        ),
    ],
)
@pytest.mark.parametrize("reader", ["di", "user", "marked"])
def test_macro_names_of_two_parts(tmp_path, setup, step, table, reader):
    if reader == "marked":
        doc, _ = _marked(tmp_path, setup, step)
    else:
        head = HEADER if reader == "di" else ""
        doc, _ = _parse(tmp_path, f"{setup}\n{head}{step}\n")
    target = "MART.OUT.ID" if "c.&col" in step else "MART.OUT.Z"
    assert _hops(doc) == {(table, target)}


@pytest.mark.parametrize(
    "before, inside, hops",
    [
        ("%let g = ok;", "data mart.&g; set src.t(keep=id amt); run;", "OK"),
        ("%let k = id amt;", "data mart.OK; set src.t(keep=&k); run;", "OK"),
        ("%let s = t;", "data mart.OK; set src.&s(keep=id amt); run;", "OK"),
        (
            "%macro go; data mart.OK; set src.t(keep=id amt); run; %mend;",
            "%go;",
            "OK",
        ),
    ],
)
def test_the_marked_text_sees_the_jobs_values_and_macros(
    tmp_path, before, inside, hops
):
    doc, _ = _marked(tmp_path, before, inside)
    assert _hops(doc) == {
        ("SRC.T.ID", f"MART.{hops}.ID"),
        ("SRC.T.AMT", f"MART.{hops}.AMT"),
    }


@pytest.mark.parametrize("reader", ["di", "user", "marked"])
@pytest.mark.parametrize(
    "log", ["", "SYMBOLGEN:  Macro variable C resolves to b\n"]
)
def test_an_unsupplied_macro_casts_doubt_in_every_reader(
    tmp_path, reader, log
):
    before = "%let c = a;\n%setup_env(x);"
    step = "data mart.out; set src.one; z = &c; keep z; run;"
    if reader == "marked":
        doc, _ = _marked(tmp_path, before, step, log)
    else:
        head = HEADER if reader == "di" else ""
        doc, _ = _parse(tmp_path, f"{before}\n{head}{step}\n", log=log)
    assert ("SRC.ONE.A", "MART.OUT.Z") in _hops(doc)
    assert f"&c {DOUBT}" in _flags(doc)


@pytest.mark.parametrize("reader", ["di", "user", "marked"])
def test_no_password_reaches_an_output(tmp_path, reader):
    secret = "Zebra" + "96x"
    before = f"%let dbpass = {secret};\n%let u = {secret};"
    step = (
        "libname x oracle password=&u;\n"
        "data mart.out; set src.one; z = '&dbpass'; y = \"&dbpass\"; run;"
    )
    if reader == "marked":
        _, written = _marked(tmp_path, before, step)
    else:
        head = HEADER if reader == "di" else ""
        _, written = _parse(tmp_path, f"{before}\n{head}{step}\n")
    assert secret not in written
