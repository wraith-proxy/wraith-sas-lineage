"""Everyday forms that the last check of #209's step 2 found lost."""

import pytest

from tests.test_parser.test_di_data_steps_lineage import BANNER, BOTH, read
from tests.test_parser.test_refused_for_dbt_lineage import hops, of


def low(found):
    return {tuple(x.lower() for x in h) for h in found}


@BOTH
@pytest.mark.parametrize(
    "options",
    [
        "(compress=yes)",
        " (label='Q (1)' compress=char)",
        "(index=(id))",
        "(index=(k=(id amt)))",
    ],
)
def test_options_of_a_created_table_lose_no_hop(tmp_path, banner, options):
    code = (
        f"proc sql; create table mart.res{options} as select id, amt "
        "from src.t; quit;"
    )
    p = read(tmp_path, banner, code)
    assert low(of(p, "mart.res")) == {("id", "src.t.id"), ("amt", "src.t.amt")}


@BOTH
def test_an_option_that_changes_the_columns_is_applied(tmp_path, banner):
    code = (
        "proc sql; create table mart.res(drop=amt) as select id, amt "
        "from src.t; quit;"
    )
    p = read(tmp_path, banner, code)
    assert low(of(p, "mart.res")) == {("id", "src.t.id")}
    assert ("could not be translated" in str(p["flags"])) is not bool(banner)


@BOTH
def test_a_block_that_writes_its_row_keeps_its_condition(tmp_path, banner):
    code = """data mart.ok(drop=msg) mart.bad; set src.t(keep=id a b);
  if missing(a) then do; msg='no a'; output mart.bad; end;
  else if b<0 then do; msg='neg'; output mart.bad; end;
  else output mart.ok;
run;
"""
    p = read(tmp_path, banner, code)
    bad = low(of(p, "mart.bad"))
    assert {s for c, s in bad if c == "msg"} == {"src.t.a", "src.t.b"}
    assert {s for c, s in bad if c == "id"} == {"src.t.id"}


@BOTH
def test_a_value_chosen_in_blocks_that_write_rests_on_the_test(
    tmp_path, banner
):
    code = (
        "data mart.x; set src.t(keep=a b c); if a=1 then do; x=b; output; "
        "end; else do; x=c; output; end; run;"
    )
    found = low(of(read(tmp_path, banner, code), "mart.x"))
    assert {s for c, s in found if c == "x"} == {
        "src.t.a",
        "src.t.b",
        "src.t.c",
    }


@pytest.mark.parametrize("item, name", [("&col", "amt"), ("x.&col", "amt")])
def test_a_select_item_that_is_a_variable_has_its_name(tmp_path, item, name):
    code = (
        f"%let col=amt; proc sql; create table mart.res as select {item} "
        "from src.t x; quit;"
    )
    assert low(hops(read(tmp_path, BANNER, code))) == {
        (f"mart.res.{name}", "src.t.amt")
    }


@BOTH
def test_a_running_total_rests_on_the_key_that_resets_it(tmp_path, banner):
    code = (
        "data mart.out(keep=r k total); set src.t(keep=r k amt); by r k; "
        "if first.k then total=0; total+amt; if last.k; run;"
    )
    found = low(of(read(tmp_path, banner, code), "mart.out"))
    assert {s for c, s in found if c == "total"} == {"src.t.amt", "src.t.k"}


@BOTH
@pytest.mark.parametrize(
    "find",
    ["h.find()", "h.find(key: k)", "h.find(key: put(substr(k,1,2),$2.))"],
)
def test_the_key_of_a_look_up_is_no_source(tmp_path, banner, find):
    """It chooses the row that is found, as a join's ON does."""
    code = f"""data mart.out(keep=id x); if _n_=1 then do;
  declare hash h(dataset:'src.look(keep=k descr)');
  h.definekey('k'); h.definedata('descr'); h.definedone(); end;
  set src.t(keep=id k); rc={find};
  if rc=0 then x=descr; else x='none';
run;
"""
    found = low(of(read(tmp_path, banner, code), "mart.out"))
    # Hand code does not read `key:` and says so with a Gap.
    if banner or find == "h.find()":
        assert ("x", "src.look.descr") in found
    assert ("x", "src.t.k") not in found


@BOTH
def test_a_quoted_text_selected_into_a_variable_is_its_value(tmp_path, banner):
    code = (
        "%let o=src.old; proc sql noprint; select 'src.new' into :o trimmed "
        "from ctl.any; quit; data mart.out; set &o(keep=a); run;"
    )
    assert low(hops(read(tmp_path, banner, code))) == {
        ("mart.out.a", "src.new.a")
    }


@BOTH
def test_a_replaced_column_may_keep_the_masters_value(tmp_path, banner):
    code = (
        "data mart.run; modify mart.run(keep=k nm) src.t(keep=k nm); by k; "
        "run;"
    )
    assert low(of(read(tmp_path, banner, code), "mart.run")) == {
        ("nm", "src.t.nm"),
        ("nm", "mart.run.nm"),
    }


@BOTH
def test_a_selected_list_of_columns_is_several_columns(tmp_path, banner):
    code = (
        "%let col=id, amt; proc sql; create table mart.o as select &col, "
        "code from src.t; quit;"
    )
    assert low(of(read(tmp_path, banner, code), "mart.o")) == {
        (c, f"src.t.{c}") for c in ("id", "amt", "code")
    }


@BOTH
def test_a_table_of_a_subquery_in_the_where_hides_no_source(tmp_path, banner):
    code = (
        "proc sql; create table mart.a as select id, amt*2 as amt2 "
        "from src.t where id in (select id from src.u); quit;"
    )
    assert low(of(read(tmp_path, banner, code), "mart.a")) == {
        ("id", "src.t.id"),
        ("amt2", "src.t.amt"),
    }


@BOTH
def test_a_test_around_the_output_alone_chooses_rows(tmp_path, banner):
    code = (
        "data mart.o; set src.t(keep=a b c); if a then do; x=c; "
        "if b then output; end; run;"
    )
    found = low(of(read(tmp_path, banner, code), "mart.o"))
    assert {s for c, s in found if c == "x"} == {"src.t.c"}


@BOTH
def test_an_edge_in_an_expression_counts_as_its_key(tmp_path, banner):
    code = (
        "data mart.o; set src.t(keep=k k2 amt); by k k2; "
        "p=ifn(first.k2, 0, amt); run;"
    )
    found = low(of(read(tmp_path, banner, code), "mart.o"))
    assert {s for c, s in found if c == "p"} == {"src.t.amt", "src.t.k2"}


# -- data set options that change no column and no source (#375)

KEPT = (
    'label="Q (1)" type=corr compress=yes index=(id) sortedby=id replace=yes '
    "bufno=2 encoding=any genmax=2 repempty=no"
)


def test_a_drop_beside_a_label_is_applied_to_a_created_table(tmp_path):
    code = (
        'proc sql; create table mart.res(drop=amt label="t" type=corr) as '
        "select id, amt from src.t; quit;"
    )
    p = read(tmp_path, "", code)
    assert low(of(p, "mart.res")) == {("id", "src.t.id")}
    assert not p["gaps"]


@BOTH
@pytest.mark.parametrize(
    "code",
    [
        f"proc sql; create table mart.res({KEPT}) as select id from src.t; "
        "quit;",
        'proc sql; create table mart.res as select id from src.t(label="q" '
        "type=corr drop=amt); quit;",
        f"proc sql; create table mart.res as select id from src.t({KEPT}); "
        "quit;",
        f"data mart.res({KEPT}); set src.t(keep=id); run;",
        f"data mart.res; set src.t(keep=id {KEPT}); run;",
        f"proc sort data=src.t(keep=id {KEPT}) out=mart.res({KEPT}); "
        "by id; run;",
    ],
)
def test_an_option_that_changes_no_column_stops_nothing(
    tmp_path, banner, code
):
    p = read(tmp_path, banner, code)
    # the DI reading says it cannot list what PROC SORT copies, options or not
    assert "step_not_read" not in str(p["gaps"])
    assert low(of(p, "mart.res")) == {("id", "src.t.id")}


@BOTH
def test_a_password_beside_a_label_is_still_not_shown(tmp_path, banner):
    code = (
        'proc sql; create table mart.res(label="t" pw=sekret1) as select id '
        "from src.t; quit;\n"
        "data mart.two(label='t' pw=sekret2); set mart.res; run;"
    )
    p = read(tmp_path, banner, code)
    assert low(of(p, "mart.two")) == {("id", "mart.res.id")}
    assert "sekret" not in str(p)


@pytest.mark.parametrize("option", ["gennum=1", "nosuch=1", "replace=no"])
def test_an_option_not_known_to_be_harmless_is_still_said(tmp_path, option):
    code = (
        f'proc sql; create table mart.res(label="t" {option}) as select id '
        "from src.t; quit;"
    )
    assert read(tmp_path, "", code)["gaps"]


def test_a_sort_that_may_not_write_its_table_has_a_gap(tmp_path):
    code = (
        "proc sort data=src.t(keep=id) out=mart.res(replace=no); by id; run;"
    )
    assert "replace=" in str(read(tmp_path, "", code)["gaps"])


def test_a_data_step_that_may_not_write_keeps_what_the_table_held(tmp_path):
    code = (
        "data mart.res; set src.a(keep=id); run;"
        "data mart.res(replace=no); set src.t(keep=id); run;"
    )
    found = low(of(read(tmp_path, "", code), "mart.res"))
    assert {("id", "src.a.id"), ("id", "src.t.id")} <= found
