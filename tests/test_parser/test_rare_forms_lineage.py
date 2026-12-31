"""Rare forms of a DATA step where a source was lost or wrong with no Gap
(#283). The expected sources are worked out by hand from SAS's rules."""

import pytest

from tests.test_parser.test_di_data_steps_lineage import BOTH, gapped, read
from tests.test_parser.test_refused_for_dbt_lineage import of

NAMES = "libname src '/s'; libname mart '/m';\n"


def sources(p: dict) -> dict[str, set[str]]:
    found: dict = {}
    for column, source in of(p, "mart.t"):
        found.setdefault(column, set()).add(source.removeprefix("src."))
    return found


@BOTH
def test_a_return_keeps_the_value_from_before_it(tmp_path, banner):
    code = """data mart.t; set src.s(keep=a b g);
  x=a; if g then return; x=b; run;
"""
    p = read(tmp_path, banner, NAMES + code)

    assert {"s.a", "s.b"} <= sources(p)["x"]


@BOTH
def test_what_decides_a_continue_counts(tmp_path, banner):
    code = """data mart.t;
  do until (e);
    set src.s(keep=a y b) end=e;
    if a then continue;
    z=y; y=b; output;
  end;
run;
"""
    p = read(tmp_path, banner, NAMES + code)

    assert {"s.a", "s.y"} <= sources(p)["z"] or p["gaps"]


@BOTH
def test_an_array_element_made_from_the_one_before(tmp_path, banner):
    code = """data mart.t; set src.s(keep=p1 p2 p3);
  array v{3} p1 p2 p3; do i=2 to 3; v{i}=v{i-1}; end; drop i; run;
"""
    p = read(tmp_path, banner, NAMES + code)

    found = sources(p)
    assert found["p2"] == {"s.p1"}
    assert found.get("p3") == {"s.p1"} or "p3" in gapped(p)


@BOTH
def test_a_column_renamed_to_a_statement_word(tmp_path, banner):
    code = """data mart.t; set src.s(keep=end rename=(end=stop)); y=stop; run;
"""
    p = read(tmp_path, banner, NAMES + code)

    assert sources(p)["y"] == {"s.end"}


@BOTH
def test_a_table_read_once_by_point_is_a_source(tmp_path, banner):
    code = """data mart.t; p=1; if _n_=1 then set src.a(keep=v) point=p;
  set src.s(keep=k); run;
"""
    p = read(tmp_path, banner, NAMES + code)

    assert sources(p)["v"] == {"a.v"}


@BOTH
def test_update_with_options_on_both_tables(tmp_path, banner):
    code = """data mart.t;
  update src.a(keep=k v rename=(v=w) in=ina)
         src.b(keep=k v f rename=(v=w f=flag) in=inb);
  by k;
  if ina;
run;
"""
    p = read(tmp_path, banner, NAMES + code)

    assert sources(p) == {
        "k": {"a.k", "b.k"},
        "w": {"a.v", "b.v"},
        "flag": {"b.f"},
    }
    assert not p["gaps"]


@BOTH
def test_update_with_options_and_unlisted_columns(tmp_path, banner):
    code = """data mart.t;
  update src.a(rename=(v=w) in=ina) src.b(rename=(v=w) in=inb);
  by k;
  flag = inb;
run;
"""
    p = read(tmp_path, banner, NAMES + code)

    columns = {c["name"].lower() for c in p["columns"]}
    assert "flag" in columns
    assert p["gaps"]


@BOTH
@pytest.mark.parametrize("how", ["merge", "set", "update"])
def test_an_in_flag_stays_local_to_the_step(tmp_path, banner, how):
    code = f"""data mart.t;
  {how} src.a(in=ina keep=k a) src.b(in=inb keep=k v); by k;
  fa=ina; fb=inb;
run;
"""
    p = read(tmp_path, banner, NAMES + code)

    assert not {"fa", "fb"} & gapped(p)


@BOTH
def test_an_element_set_earlier_in_the_turn_order_is_kept(tmp_path, banner):
    code = """data mart.t; set src.s(keep=p1-p4);
  array v{4} p1-p4; array w{4} q1-q4;
  do i=1 to 4; w{i}=v{i}; if i>1 then v{i}=w{i-1}; end; drop i; run;
"""
    p = read(tmp_path, banner, NAMES + code)

    found = sources(p)
    assert "s.p1" in found["p2"]
    assert "s.p2" in found["p3"]
    assert "s.p3" in found["p4"]
    assert not {"p2", "p3", "p4"} & gapped(p)


@BOTH
@pytest.mark.parametrize(
    "options",
    [
        "rename = hh_base = hh rename = iu_base = iu",
        "rename=(hh_base=hh) rename=(iu_base=iu)",
    ],
)
def test_every_rename_in_one_option_list_applies(tmp_path, banner, options):
    code = f"""data mart.t;
  set src.s ({options});
  a = hh; b = iu; keep a b;
run;
"""
    p = read(tmp_path, banner, NAMES + code)

    assert sources(p) == {"a": {"s.hh_base"}, "b": {"s.iu_base"}}


@BOTH
@pytest.mark.parametrize(
    "then",
    [
        'call symputx("n", y);',
        'do; call symput("n", y); call symputx("m", a); end;',
    ],
    ids=["plain", "do"],
)
def test_a_macro_value_set_on_the_last_row_stops_nothing(
    tmp_path, banner, then
):
    code = f"""data mart.t; set src.s end=last; y=a;
  if last then {then}
  keep y;
run;
"""
    p = read(tmp_path, banner, NAMES + code)

    assert sources(p) == {"y": {"s.a"}}
    assert not p["gaps"]
