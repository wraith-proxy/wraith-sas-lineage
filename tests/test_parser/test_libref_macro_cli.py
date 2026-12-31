"""A libref or table name written with macro variables names the table SAS
would read, with a Gap where a macro not supplied may have changed it."""

import pytest

from tests.test_parser.test_doubted_names_cli import _doubted
from tests.test_parser.test_macro_known_values_cli import (
    HEADER,
    _hops,
    _parse,
)

_LETS = "%let t = ONE; %let lib = src; %let p = src.; %let o = OUT; %let\n"
_ONE = ("SRC.ONE.AMT", "MART.X.Z")
_JOIN = (
    "proc sql; create table MART.X as select a.amt as z from SRC.TWO b\n"
    "inner join SRC.&t a on a.k = b.k; quit;"
)


@pytest.mark.parametrize("error_check", ["", "%error_check;\n"])
@pytest.mark.parametrize(
    "step, hop",
    [
        (_JOIN, _ONE),
        ("data MART.X; set &lib..&t; z = amt; keep z; run;", _ONE),
        ("data MART.X; set &p.one; z = amt; keep z; run;", _ONE),
        (
            "data mart.&o; set src.one(keep=amt); run;",
            ("SRC.ONE.AMT", "MART.OUT.AMT"),
        ),
        (
            "proc sql; create table &lib..x as select amt as z\n"
            "from &p.one; quit;",
            ("SRC.ONE.AMT", "SRC.X.Z"),
        ),
    ],
)
def test_a_libref_written_with_a_macro_variable_is_kept(
    tmp_path, step, hop, error_check
):
    doc, _ = _parse(tmp_path, f"{_LETS}{error_check}{HEADER}{step}\n")
    assert _hops(doc) == {hop}
    assert bool(_doubted(doc)) == bool(error_check)


@pytest.mark.parametrize(
    "step, hops",
    [
        (
            "proc sql; insert into mart.&o (amt) select amt from src.one;\n"
            "quit;",
            {("SRC.ONE.AMT", "MART.OUT.AMT")},
        ),
        (
            "%let n = price;\n"
            "data MART.X; set SRC.ONE(keep=amt rename=(amt=&n)); run;",
            {("SRC.ONE.AMT", "MART.X.PRICE")},
        ),
        (
            "%let n = price;\n"
            "data MART.X(rename=(amt=&n)); set SRC.ONE(keep=amt); run;",
            {("SRC.ONE.AMT", "MART.X.PRICE")},
        ),
        (
            "%let n = amt;\n"
            "data MART.X; set SRC.ONE(rename=(&n=price) keep=&n); run;",
            {("SRC.ONE.AMT", "MART.X.PRICE")},
        ),
        (
            "%let k = amt qty;\n"
            "data MART.X; set SRC.ONE(keep=&k); keep &k; run;",
            {
                ("SRC.ONE.AMT", "MART.X.AMT"),
                ("SRC.ONE.QTY", "MART.X.QTY"),
            },
        ),
    ],
)
def test_known_values_in_names_give_the_right_hops(tmp_path, step, hops):
    doc, _ = _parse(tmp_path, f"{_LETS}{HEADER}{step}\n")
    assert _hops(doc) == hops
