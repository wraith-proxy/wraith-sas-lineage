"""A `%if` that compares with a macro value the program sets to nothing is
worked out for `=` and `^=`; a value the code does not say stays unknown."""

import pytest

from tests.test_parser.conftest import column_sources


def _job(cond: str, sets: str = "%let f = ;") -> str:
    return (
        f"{sets}\n"
        "%macro p;\n"
        f"data mart.t; %if {cond} %then %do; set src.a; %end;\n"
        "%else %do; set src.b; %end; score = age; run;\n"
        "%mend;\n"
        "%p\n"
    )


def _score(parse_jobs, job: str):
    return column_sources(parse_jobs({"JOB_A": job}), "MART.T", "SCORE")


@pytest.mark.parametrize(
    ("cond", "source"),
    [
        ("&f = Y", "SRC.B.AGE"),
        ("&f eq Y", "SRC.B.AGE"),
        ("Y = &f", "SRC.B.AGE"),
        ("&f ne Y", "SRC.A.AGE"),
        ("&f ^= Y", "SRC.A.AGE"),
        ("&f ne", "SRC.B.AGE"),
        ("&f =", "SRC.A.AGE"),
        ("(&f = Y)", "SRC.B.AGE"),
        ("&f = Y or &f ne Y", "SRC.A.AGE"),
    ],
)
def test_an_empty_side_is_compared(parse_jobs, cond, source):
    assert _score(parse_jobs, _job(cond)) == {source}


@pytest.mark.parametrize(
    ("cond", "sets"),
    [
        ("&f = Y", ""),
        ("Y = &f", ""),
        ("&f ne", "%global f;\n%include 'x.sas';"),
        ("&f < Y", "%let f = ;"),
        ("&f > Y", "%let f = ;"),
        ("&f <> Y", "%let f = ;"),
    ],
)
def test_what_the_pages_do_not_settle_stays_a_gap(parse_jobs, cond, sets):
    parsed = parse_jobs({"JOB_A": _job(cond, sets)})
    assert not column_sources(parsed, "MART.T", "SCORE")
    assert parsed["gaps"]


@pytest.mark.parametrize(
    "unread",
    ["%setit;", "%display w;", "%sysrputx f=1;"],
)
def test_an_empty_value_unread_code_may_have_set_is_unknown(
    parse_jobs, unread
):
    job = _job("&f = Y").replace("data mart.t;", f"{unread}\ndata mart.t;")
    assert not _score(parse_jobs, job)


def test_an_empty_value_set_after_unread_code_is_compared(parse_jobs):
    job = _job("&f = Y", "%display w;\n%let f = ;")
    assert _score(parse_jobs, job) == {"SRC.B.AGE"}
