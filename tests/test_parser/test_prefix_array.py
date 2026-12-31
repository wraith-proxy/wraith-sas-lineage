"""An array over name prefix lists (`array v(*) p: q:;`) on an input whose
columns are not listed: only the names under the prefixes are in doubt.
Invented programs."""

import pytest

from sas_lineage.parser.pdv import Unknown
from tests.test_parser.test_pdv import run, sources
from tests.test_parser.test_user_program_lineage import hops, parse

LOOP = "do i = 1 to dim(v); v(i) = round(v(i), 0.01); end; drop i; run;"
ARRAY = "array v(*) amt_: fee_:;"


def step(before="total = net + tax;", loop=LOOP, after=""):
    return f"data t; set a; {before} {ARRAY} {after} {loop}"


def test_the_rest_of_the_step_is_read():
    t = sources(step())["t"]
    assert t["total"] == "a.net a.tax"
    assert t["net"] == "a.net"


def test_a_prefix_column_already_named_has_its_own_hop():
    t = sources(step("total = amt_x + tax;"))["t"]
    assert t["amt_x"] == "a.amt_x"
    assert t["total"] == "a.amt_x a.tax"


@pytest.mark.parametrize("after", ["format amt_y 8.2;", "keep net amt_y;", ""])
def test_a_prefix_column_not_known_has_a_gap_and_no_hop(after):
    loop = LOOP.replace("round(v(i), 0.01)", "0")
    (table,) = run(step(after=after, loop=loop))
    assert table.open_prefixes == ("amt_", "fee_")
    for column in table.columns:
        if column.name == "amt_y":
            assert not column.sources and column.gap


@pytest.mark.parametrize("name", ["amt_q", "fee_q"])
def test_a_later_step_gets_no_hop_for_a_prefix_column(tmp_path, name):
    sas = (
        "data a; set lib.one; run;\n"
        + step(loop=LOOP.replace("round(v(i), 0.01)", "0"))
        + f"\ndata d; set t; keep {name} net; run;\n"
    )
    found = hops(parse(tmp_path, {"j.sas": sas}), every=True)
    assert ("work.t.total", "work.a.net") in found
    assert not [s for t, s in found if t == f"work.t.{name}"]


@pytest.mark.parametrize(
    "sas",
    [
        # one queue for all elements: each gets the one before
        step("x = amt_x;", LOOP.replace("round(v(i), 0.01)", "lag(v(i))")),
        step("x = amt_x;", LOOP.replace("round(v(i), 0.01)", "dif(v(i))")),
        # which element is first is not known
        step(loop="total = v{1}; run;"),
        step(loop=LOOP.replace("round(v(i), 0.01)", "v(1)")),
        # neither is how many there are
        step(loop="n = dim(v); run;"),
        step(loop="do i = 1 to dim(v); if i = 1 then v(i) = 0; end; run;"),
        step(loop="do i = 1 to dim(v); v(i) = i; end; run;"),
        step(loop=LOOP.replace("drop i;", "last = i;")),
        step(loop="do i = 1 to 2; v(i) = 0; end; run;"),
        # what is made from the elements reads columns not known
        step(loop="do i = 1 to dim(v); s = sum(s, v(i)); end; run;"),
        step(loop="total = sum(of v(*)); run;"),
        step(loop="call missing(of v(*)); run;"),
        # pairs elements by position
        step("array w(2) c d;", "do i=1 to dim(v); v(i) = w(i); end; run;"),
        # a name under the prefix that the loop may then change
        step(after="x = amt_new;", loop=LOOP),
        step(after="amt_new = net;", loop=LOOP),
        # no read before the array
        "data t; array v(*) amt_:; set a; " + LOOP,
    ],
)
def test_a_form_that_could_draw_a_wrong_hop_refuses_the_step(sas):
    assert isinstance(run(sas), Unknown)


def test_a_known_input_takes_the_columns_it_has():
    t = sources(step(), a="net tax amt_a")["t"]
    assert t["amt_a"] == "a.amt_a"


def test_a_name_set_on_some_rows_only_does_not_prove_the_input_has_it():
    code = step(
        "if net > 0 then flag = 1; else if net < 0 then flag = 2;",
        after="format flag 8.;",
    )
    assert sources(code)["t"]["flag"] == "a.net"


def test_a_column_another_step_proves_gets_no_copy(tmp_path):
    sas = (
        "data a; set lib.one; run;\ndata p; set a; x = amt_q + 1; run;\n"
        + step(loop=LOOP.replace("round(v(i), 0.01)", "0"))
    )
    found = hops(parse(tmp_path, {"j.sas": sas}), every=True)
    assert ("work.t.total", "work.a.net") in found
    assert not [s for t, s in found if t == "work.t.amt_q"]


def test_a_read_after_a_set_on_some_rows_does_not_prove_the_input_has_it():
    code = step(
        "if net > 0 then flag = 1; else if net < 0 then flag = 2;",
        after="y = hour(flag);",
    )
    assert sources(code)["t"]["y"] == "a.net"


def test_names_learned_on_an_unlisted_input_are_in_the_copy(tmp_path):
    sas = """\
data work.b; set r.a; run;
data work.t; set work.b; x = fare_a + tip + conm; run;
data work.c; set work.b;
  array v(*) fare_:;
  do i = 1 to dim(v); v(i) = round(v(i), 0.01); end;
  drop i;
run;
data work.d; set work.c; z = tip; run;
"""
    result = parse(tmp_path, {"j.sas": sas})
    found = hops(result, every=True)
    assert ("work.c.conm", "work.b.conm") in found
    assert ("work.c.fare_a", "work.b.fare_a") in found
    assert ("work.d.tip", "work.b.tip") in found
    logic = [h["transformation_logic"] for h in result["lineage_chain"]]
    assert any("round" in text for text in logic)
    assert any("not listed" in g["context"] for g in result["gaps"])
