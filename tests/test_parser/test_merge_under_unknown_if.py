"""A MERGE under a `%if` the code does not settle keeps the names known on
its inputs: the program data vector holds the variables of every data set
(SAS 9.4 MERGE statement). Invented program.
"""

import pytest

from tests.test_parser.test_user_program_lineage import (
    flags_about,
    hops,
    parse,
)

MADE = """\
data work.aeq; set r.a; run;
data work.beq; set r.b; run;
data work.t; set work.aeq; x = fare_a + 1; run;
data work.u; set work.beq; y = fare_b + 1; run;
"""
STEP = "data work.c; merge work.aeq work.beq; by k; run;\n"
UNDER = f"""\
%macro top;
%if &ct = Policy %then %do;
  {STEP}%end;
%mend;
%top
"""


@pytest.mark.parametrize("tail", [STEP, UNDER], ids=["open", "under_if"])
def test_names_known_on_the_inputs_reach_the_output(tmp_path, tail):
    p = parse(tmp_path, {"j.sas": MADE + tail})

    got = {(s, t) for t, s in hops(p) if t.startswith("work.c.")}
    assert got >= {
        ("work.aeq.fare_a", "work.c.fare_a"),
        ("work.beq.fare_b", "work.c.fare_b"),
    }
    assert {t for _, t in got} == {
        "work.c.fare_a",
        "work.c.fare_b",
        "work.c.k",
    }
    assert flags_about(p, "fare_a may also come from work.beq")
    assert flags_about(p, "fare_b may also come from work.aeq")


def under(statements: str) -> str:
    return (
        "%macro top;\n%if &ct = Policy %then %do;\n"
        f"data work.c; {statements} run;\n%end;\n%mend;\n%top\n"
    )


def into_c(p: dict) -> set:
    return {(s, t) for t, s in hops(p) if t.startswith("work.c.")}


@pytest.mark.parametrize(
    "statements",
    [
        "set work.aeq work.beq;",
        "merge work.aeq(rename=(fare_a=paid)) work.beq; by k;",
        "merge work.aeq work.beq; by k; rename fare_a=paid;",
        "merge work.aeq work.beq(drop=fare_b); by k;",
        "merge work.aeq work.beq; by k; fare_a = 0;",
        "merge work.aeq work.beq; by k; fare_a = fare_b + 1;",
    ],
)
def test_the_hops_are_those_of_the_step_outside_the_if(tmp_path, statements):
    reader = "data work.r; set work.c; keep fare_a fare_b paid; run;\n"
    (tmp_path / "open").mkdir()
    (tmp_path / "under").mkdir()
    step = f"data work.c; {statements} run;\n"
    plain = parse(tmp_path / "open", {"j.sas": step.join([MADE, reader])})
    guarded = parse(
        tmp_path / "under", {"j.sas": under(statements).join([MADE, reader])}
    )

    assert into_c(guarded) == into_c(plain)
