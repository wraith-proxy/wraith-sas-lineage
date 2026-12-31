"""What a hash object's arguments say, or a Gap (#249)."""

import pytest

from tests.test_parser.test_di_data_steps_lineage import BANNER, BOTH, read
from tests.test_parser.test_refused_for_dbt_lineage import of


def hops(p):
    return of(p, "mart.out")


def said(p) -> str:
    return " ".join(g["context"] for g in p["gaps"])


def hashed(loaded="src.look", data="'code','descr'", output="'mart.out'"):
    return f"""data _null_;
  if 0 then set src.look;
  declare hash h(dataset:'{loaded}');
  h.definekey('code'); h.definedata({data}); h.definedone();
  h.output(dataset:{output});
run;
"""


def found(data, loaded="src.look", held="id code"):
    return f"""data mart.out;
  if _n_=1 then do;
    declare hash h(dataset:'{loaded}');
    h.definekey('code'); h.definedata({data}); h.definedone();
  end;
  set src.t(keep={held});
  rc=h.find();
run;
"""


KEPT = "src.look(keep=code descr)"


@BOTH
@pytest.mark.parametrize("every", ["all:'yes'", 'all : "Y"'])
def test_every_known_column_is_looked_up(tmp_path, banner, every):
    code = found(every, KEPT).replace("run;", "  up=upcase(descr);\nrun;")
    p = read(tmp_path, banner, code)
    assert {("descr", "src.look.descr"), ("up", "src.look.descr")} <= hops(p)
    assert not p["gaps"]
    assert not {c for c, _ in hops(p)} & {"yes", "y"}


@BOTH
@pytest.mark.parametrize("data", ["all:'yes'", "vars", "all:'no'"])
def test_a_look_up_of_unknown_columns_gives_a_gap(tmp_path, banner, data):
    p = read(tmp_path, banner, found(data))
    assert not {c for c, _ in hops(p)} & {"yes", "no", "vars", "descr"}
    assert p["gaps"]


@BOTH
def test_every_known_column_is_written_out(tmp_path, banner):
    loaded = "src.look(keep=code descr amt)"
    p = read(tmp_path, banner, hashed(loaded, "all:'yes'"))
    assert hops(p) == {(c, f"src.look.{c}") for c in ("code", "descr", "amt")}
    assert not p["gaps"]


@BOTH
@pytest.mark.parametrize("data", ["all:'yes'", "cats('de','scr')", "x"])
def test_unknown_columns_written_out_give_a_gap(tmp_path, banner, data):
    p = read(tmp_path, banner, hashed(data=data))
    assert not hops(p)
    assert "hash h" in said(p)


@BOTH
@pytest.mark.parametrize(
    "options, names",
    [
        ("rename=(code=c2)", {("c2", "code"), ("descr", "descr")}),
        ("drop=code", {("descr", "descr")}),
        ("keep=code", {("code", "code")}),
        ("where=(descr ne ' ')", {("code", "code"), ("descr", "descr")}),
    ],
)
def test_the_options_of_the_output_are_applied(
    tmp_path, banner, options, names
):
    code = hashed(output=f'"mart.out({options})"')
    p = read(tmp_path, banner, code)
    assert hops(p) == {(c, f"src.look.{was}") for c, was in names}
    assert not p["gaps"]


@BOTH
def test_a_column_renamed_as_it_loads_keeps_its_source(tmp_path, banner):
    loaded = "src.look(rename=(txt=descr) obs=5)"
    p = read(tmp_path, banner, hashed(loaded))
    assert ("descr", "src.look.txt") in hops(p)


@BOTH
def test_an_option_that_is_not_read_gives_a_gap(tmp_path, banner):
    code = hashed(output="'mart.out(nosuch=1)'")
    p = read(tmp_path, banner, code)
    assert not hops(p)
    assert "hash h" in said(p)


@BOTH
@pytest.mark.parametrize(
    "output", ["cats('mart.out_', x)", "where_to", "'mart.out_&nope'"]
)
def test_a_computed_output_name_gives_a_gap(tmp_path, banner, output):
    p = read(tmp_path, banner, hashed(output=output))
    assert not of(p, "mart.out")
    assert p["gaps"] or p["flags"]
    assert "hash h" in " ".join(
        x["context"] for x in [*p["gaps"], *p["flags"]]
    )


@BOTH
def test_a_computed_loaded_name_gives_a_gap(tmp_path, banner):
    code = found("'descr'").replace("'src.look'", "cats('src.', x)")
    p = read(tmp_path, banner, code)
    assert not any(c == "descr" for c, _ in hops(p))
    assert p["gaps"]


@BOTH
def test_a_looked_up_column_the_input_holds_has_both(tmp_path, banner):
    code = found("'descr'", held="id code descr")
    p = read(tmp_path, banner, code)
    assert {("descr", "src.look.descr"), ("descr", "src.t.descr")} <= hops(p)


@BOTH
@pytest.mark.parametrize("after", ["=0 then put 'ok';", " ne 0 then abort;"])
def test_an_output_inside_an_if_is_read(tmp_path, banner, after):
    code = hashed(KEPT).replace("  h.output", "  if h.output")
    code = code.replace("'mart.out');", f"'mart.out'){after}")
    assert after in code
    p = read(tmp_path, banner, code)
    assert hops(p) == {(c, f"src.look.{c}") for c in ("code", "descr")}


@BOTH
def test_a_return_code_rests_on_the_key_at_most(tmp_path, banner):
    code = found("'descr'", held="id k2").replace("find()", "find(key:k2)")
    p = read(tmp_path, banner, code)
    assert {s for c, s in hops(p) if c == "rc"} <= {"src.t.k2"}


def test_a_new_hash_is_no_column(tmp_path):
    code = found("'descr'").replace(
        "declare hash h(", "declare hash h; h = _new_ hash("
    )
    p = read(tmp_path, BANNER, code)
    assert ("descr", "src.look.descr") in hops(p)
    assert not [c for c, _ in hops(p) if c == "h"]


def test_an_input_with_unknown_columns_is_named(tmp_path):
    code = found("'descr'").replace(
        "data mart.out;", "data mart.out(keep=descr);"
    )
    code = code.replace("(keep=id code)", "")
    p = read(tmp_path, BANNER, code)
    assert ("descr", "src.look.descr") in hops(p)
    assert "whether SRC.T holds DESCR is not known" in str(p["flags"])
