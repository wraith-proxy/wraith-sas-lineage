"""Each scan of `&&name&i..` takes one period of its own."""

import pytest

from tests.test_parser.conftest import column_sources

SET_UP = 'libname w "/x";\n%let k1=aa; %let i=1; %let lib=w;\n'
STEP = "data w.out_&g.; set w.in_&g.; y=x; run;\n"


@pytest.mark.parametrize(
    "code",
    [
        "%let g=&&k&i..;\n" + STEP,
        STEP.replace("&g.", "&&k&i.."),
        STEP.replace("&g.", "&&k&i"),
        "%let g=&&k&i..;\n" + STEP.replace("w.", "&lib.."),
        "%macro m;\n%let g=&&k&i..;\n" + STEP + "%mend;\n%m\n",
    ],
)
def test_the_last_period_is_taken_by_the_second_scan(parse_jobs, code):
    parsed = parse_jobs({"JOB_A": SET_UP + code})
    assert column_sources(parsed, "W.OUT_AA", "Y") == {"W.IN_AA.X"}


def test_one_period_after_a_delayed_name_is_still_text(parse_jobs):
    code = SET_UP + "data w.out; set &&lib..in_aa; y=x; run;\n"
    parsed = parse_jobs({"JOB_A": code})
    assert column_sources(parsed, "W.OUT", "Y") == {"W.IN_AA.X"}
