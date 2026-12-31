"""A second SET of a table with listed columns beside one unlisted input.
Invented programs."""

import pytest

from tests.test_parser.test_user_program_lineage import hops, parse

P = "data p; set l.ref; keep score_p1; run;\n"
ONCE = "if _n_=1 then set p; "
CAP = "y=age; if score<score_p1 then score=score_p1; run;"


def read(tmp_path, sas):
    return parse(tmp_path, {"j.sas": "libname l 'x';\n" + sas})


def lost(p):
    return [g for g in p["gaps"] if "could not be placed" in str(g)]


@pytest.mark.parametrize(
    "sets",
    [
        ONCE + "set l.visits; ",
        "set l.visits; " + ONCE,
        "if _n_=1 then set p(keep=score_p1); set l.visits; ",
    ],
)
def test_a_name_the_listed_table_lacks_is_not_left_unplaced(tmp_path, sets):
    p = read(tmp_path, P + "data t; " + sets + CAP)

    assert not lost(p)
    assert ("work.t.y", "l.visits.age") in hops(p, every=True)


def test_three_sets_with_one_unlisted_input(tmp_path):
    p = read(
        tmp_path,
        P
        + "data q; set l.ref; keep cap; run;\n"
        + "data t; if _n_=1 then set p; if _n_=1 then set q; set l.visits; "
        + CAP,
    )

    assert not lost(p)
    assert ("work.t.y", "l.visits.age") in hops(p, every=True)


@pytest.mark.parametrize(
    "first",
    [
        "",  # p is never made here, so two inputs are unlisted
        "proc nosuch data=l.ref out=p; run;\n",
    ],
)
def test_two_unlisted_inputs_keep_the_gap(tmp_path, first):
    p = read(tmp_path, first + "data t; " + ONCE + "set l.visits; " + CAP)

    assert lost(p)
    assert ("work.t.y", "l.visits.age") not in hops(p, every=True)


def test_a_name_dropped_from_the_unlisted_input_gets_no_hop(tmp_path):
    p = read(
        tmp_path, P + "data t; " + ONCE + "set l.visits(drop=age); " + CAP
    )

    assert ("work.t.y", "l.visits.age") not in hops(p, every=True)
