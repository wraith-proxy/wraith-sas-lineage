"""`%sysfunc(inputn(text, w.d))` reads a number, so the tables named with
it are the ones SAS names."""

import pytest

from tests.test_parser.conftest import column_sources


def _program(n: str, lets: str = "%let id=P0007;\n") -> str:
    return (
        f'libname w "/x";\n{lets}{n}\ndata w.out&n.; set w.in&n.; y=x; run;\n'
    )


@pytest.mark.parametrize(
    "n",
    [
        "%let n=%sysfunc(inputn(%sysfunc(substr(&id.,4,2)),8.));",
        "%LET n=%SYSFUNC(INPUTN(07,2.));",
        "%let n=%sysfunc(inputn(/* the month's */ 07 , 8.));",
        "%let f=8.;\n%let n=%sysfunc(inputn(007,&f));",
        "%let n=%sysfunc(inputn(700,8.2));",
        "%let n=%sysfunc(inputn(7.0,8.));",
        "%macro m(v=07);\n%global n;\n"
        "%let n=%sysfunc(inputn(&v,8.));\n%mend;\n%m()",
        "%macro m;\n%global n;\n%if 1=1 %then %do;\n"
        "%let n=%sysfunc(inputn(07,8.));\n%end;\n%mend;\n%m",
    ],
)
def test_the_number_names_the_tables(parse_jobs, n):
    parsed = parse_jobs({"job": _program(n)})
    assert column_sources(parsed, "W.OUT7", "X") == {"W.IN7.X"}
    assert column_sources(parsed, "W.OUT7", "Y") == {"W.IN7.X"}


@pytest.mark.parametrize(
    "call",
    [
        "inputn(07,zz9.)",
        "inputn(07,8)",
        "inputn('07',8.)",
        "inputn(1e1,8.)",
        "inputn(7.5,8.)",
        "inputn(123,2.)",
        "inputn(7,8.2)",
    ],
)
def test_a_form_not_worked_out_names_no_table(parse_jobs, call):
    code = _program(f"%let n=%sysfunc({call});")
    parsed = parse_jobs({"job": code + "data w.z; set w.out7; run;\n"})
    names = {t["name"] for t in parsed["tables"]}
    assert not {"IN7", "IN07", "IN10"} & names
    assert any("inputn" in g["context"] for g in parsed["gaps"])
