"""DI DATA steps are read with what hand-written ones are read with."""

import pytest

from sas_lineage.parser.extractors.data_step import DataStepExtractor
from tests.test_parser.test_refused_for_dbt_lineage import of
from tests.test_parser.test_user_program_lineage import parse

# DI's step banner: the code under it is read as DI code, not as hand code.
BANNER = "/*\n * Step: Make out   A5XXXXXX.BV000001\n */\n"
BOTH = pytest.mark.parametrize("banner", ["", BANNER], ids=["hand", "di"])


def read(tmp_path, banner, code):
    return parse(tmp_path, {"j.sas": banner + code})


def gapped(p) -> set[str]:
    """The names of the columns a Gap is written for."""
    names = {c["id"]: c["name"].lower() for c in p["columns"]}
    return {names[g["column_id"]] for g in p["gaps"] if g.get("column_id")}


LOOKUP = """data mart.out;
  if 0 then set src.look(keep=code descr);
  if _n_=1 then do;
    declare hash h(dataset:'src.look');
    h.definekey('code'); h.definedata('descr'); h.definedone();
  end;
  set src.t(keep=id code);
  if h.find()=0 then out=descr;
run;
"""


@BOTH
def test_a_hash_lookup_is_read(tmp_path, banner):
    p = read(tmp_path, banner, LOOKUP)
    assert ("descr", "src.look.descr") in of(p, "mart.out")
    # the hand reader has no `find`: it says so for OUT
    assert ("out", "src.look.descr") in of(p, "mart.out") or (
        not banner and "out" in gapped(p)
    )


def test_a_step_that_fails_is_flagged_and_the_rest_is_read(
    tmp_path, monkeypatch
):
    real = DataStepExtractor.extract

    def fails(self, block, *args):
        if "mart.bad" in block:
            raise KeyError("boom")
        return real(self, block, *args)

    monkeypatch.setattr(DataStepExtractor, "extract", fails)
    code = (
        "data mart.bad; set src.t(keep=id); run;\n"
        "data mart.good; set src.t(keep=id); run;\n"
    )
    p = read(tmp_path, BANNER, code)
    assert ("id", "src.t.id") in of(p, "mart.good")
    (flag,) = [f for f in p["flags"] if "could not be read" in f["context"]]
    assert "KeyError" in flag["context"] and flag["ref_id"].startswith("step:")


COPIED = {
    "data": "data work.s; set src.t(keep=id amt); run;\n",
    "sql": "proc sql; create table work.s as\n"
    "  select id, amt from src.t; quit;\n",
    "sort": "proc sort data=src.t(keep=id amt) out=work.s; by id; run;\n",
}


@BOTH
@pytest.mark.parametrize("made_by", COPIED)
def test_a_set_with_no_keep_list_copies_the_known_columns(
    tmp_path, banner, made_by
):
    code = COPIED[made_by] + "data mart.out; set work.s; pct = amt/100; run;"
    got = of(read(tmp_path, banner, code), "mart.out")
    for name, source in (("id", "id"), ("amt", "amt"), ("pct", "amt")):
        assert (name, f"work.s.{source}") in got


def test_a_set_of_unknown_columns_leaves_a_gap(tmp_path):
    code = "data mart.out; set src.t; pct = amt/100; run;"
    p = read(tmp_path, BANNER, code)
    assert any("not listed" in g["context"] for g in p["gaps"])


@BOTH
@pytest.mark.parametrize(
    "outputs",
    [
        "mart.&g(keep=id amt)",
        "mart.first(keep=id) mart.&g(keep=id amt)",
    ],
)
def test_an_output_named_by_a_macro_variable(tmp_path, banner, outputs):
    code = f"%let g = ok;\ndata {outputs}; set src.t(keep=id amt cd); run;"
    p = read(tmp_path, banner, code)
    assert of(p, "mart.ok") == {("id", "src.t.id"), ("amt", "src.t.amt")}


T = "set src.t(keep=id a b c d x1 x2 y1 y2 q1 q2 q3 i); "


def step(tmp_path, banner, body):
    return read(tmp_path, banner, f"data mart.out; {T}{body} run;")


def froms(p, column):
    return {s.split(".")[-1] for n, s in of(p, "mart.out") if n == column}


def said(p, column):
    """The column has a Gap, or the hand reader left a plain copy."""
    return column in gapped(p)


@BOTH
@pytest.mark.parametrize(
    "body, expected",
    [
        ("array v{2} a b; z = v{1} + v{2};", {"z": {"a", "b"}}),
        ("array v{2} a b; z = sum(of v{*});", {"z": {"a", "b"}}),
        ("array v(2) a b; z = v(2);", {"z": {"b"}}),
        (
            "array x{2} x1 x2; array y{2} y1 y2; array e{2} e1 e2;"
            " do i = 1 to 2; e{i} = x{i} - y{i}; end;",
            {"e1": {"x1", "y1"}, "e2": {"x2", "y2"}},
        ),
        ("array v{2} a b; v{1} = d;", {"a": {"d"}}),
        ("z = sum(of q1-q3);", {"z": {"q1", "q2", "q3"}}),
        (
            "array o{3} a b c; array n{3} n1-n3;"
            " do i = 1 to 3; n{i} = o{i}; end; keep id n1-n3;",
            {"n1": {"a"}, "n2": {"b"}, "n3": {"c"}},
        ),
    ],
    ids=["elements", "of-all", "parens", "loop", "target", "of-range", "new"],
)
def test_an_array_or_a_numbered_list_stands_for_its_columns(
    tmp_path, banner, body, expected
):
    p = step(tmp_path, banner, body)
    for column, sources in expected.items():
        assert froms(p, column) == sources or (
            not banner and column in gapped(p) and froms(p, column) <= sources
        ), column


@BOTH
def test_an_index_the_code_does_not_settle_spreads_no_hop(tmp_path, banner):
    p = step(tmp_path, banner, "array v{2} a b; z = v{i}; keep id z;")
    if banner:
        assert not froms(p, "z")
        assert "z" in gapped(p)
    else:  # the hand reader writes the choice out: a or b, by i
        assert froms(p, "z") == {"a", "b", "i"}


@BOTH
def test_retain_takes_a_numbered_list(tmp_path, banner):
    p = step(tmp_path, banner, "retain m1-m3; keep id m1-m3;")
    assert not {n for n, _ in of(p, "mart.out")} & {"m1", "m2", "m3"}
    assert "m1-m3" not in {c["name"].lower() for c in p["columns"]}


@BOTH
def test_modify_writes_only_the_master_columns(tmp_path, banner):
    code = (
        "data mart.m; modify mart.m src.chg(keep=id delta); by id;"
        " bal = bal + delta; run;"
    )
    p = read(tmp_path, banner, code)
    got = of(p, "mart.m")
    assert ("delta", "src.chg.delta") not in got
    # the hand reader does not translate MODIFY: it writes a Gap
    assert ("bal", "src.chg.delta") in got or (
        not banner and "bal" in gapped(p)
    )
    if banner:
        assert "bal" not in gapped(p)
        assert any("DELTA" in f["context"] for f in p["flags"])


@BOTH
def test_modify_of_a_known_master_adds_no_column(tmp_path, banner):
    code = (
        "data mart.m; set src.m(keep=id bal); run;\n"
        "data mart.m; set src.t(keep=id x rename=(x=nb));\n"
        " modify mart.m key=id; bal = nb; run;"
    )
    p = read(tmp_path, banner, code)
    names = {n for n, _ in of(p, "mart.m")}
    assert "nb" not in names
    assert ("bal", "src.t.x") in of(p, "mart.m") or (
        not banner and "bal" in gapped(p)
    )


@BOTH
def test_substr_on_the_left_keeps_the_old_source(tmp_path, banner):
    p = step(tmp_path, banner, "substr(a,1,2) = b; keep id a;")
    assert froms(p, "a") == {"a", "b"}


ARRAYS = {
    "numeric": "array n{*} _numeric_; do i=1 to dim(n);"
    " if n{i}=. then n{i}=0; end; drop i;",
    "character": "array n{*} _character_; n{1}='x';",
    "temporary": "array n{2} _temporary_; n{1}=a;",
}


@BOTH
@pytest.mark.parametrize("over", ARRAYS)
def test_an_element_with_no_variable_to_name_is_no_column(
    tmp_path, banner, over
):
    code = (
        f"data mart.out; set src.t(keep=id a b); {ARRAYS[over]} run;\n"
        "data mart.fin; set mart.out; run;"
    )
    p = read(tmp_path, banner, code)
    assert "" not in {c["name"] for c in p["columns"]}
    if banner:  # the hand reader does not translate these arrays
        assert ("a", "mart.out.a") in of(p, "mart.fin")
        said = [g for g in p["gaps"] if "array N " in g["context"]]
        assert bool(said) == (over != "temporary")


@pytest.mark.parametrize(
    "over, gaps", [("_numeric_", True), ("_temporary_", False)]
)
def test_an_element_read_takes_away_only_itself(tmp_path, over, gaps):
    p = step(
        tmp_path,
        BANNER,
        f"array t{{2}} {over}; z = t{{1}} + a; keep id b z;",
    )
    assert froms(p, "z") == {"a"}
    assert froms(p, "b") == {"b"}
    assert ("z" in gapped(p)) == gaps


@pytest.mark.parametrize(
    "write",
    [
        "data work.s; set src.u; q=1; run;",
        "data work.s; merge work.s src.u; by id; run;",
        "proc sql; create table work.s as select * from src.u; quit;",
        "proc sql; create table work.s like src.u; quit;",
        "proc sort data=src.u out=work.s; by id; run;",
    ],
    ids=["set", "merge", "sql", "like", "sort"],
)
def test_a_later_write_replaces_the_known_columns(tmp_path, write):
    code = (
        "data work.s; set src.t(keep=id a); run;\n"
        f"{write}\n"
        "data mart.out; set work.s; z=a; run;"
    )
    p = read(tmp_path, BANNER, code)
    (table,) = [t["id"] for t in p["tables"] if t["name"].lower() == "out"]
    assert any(
        g.get("table_id") == table and not g.get("column_id")
        for g in p["gaps"]
    )


def test_modify_of_an_unknown_master_draws_the_flagged_hop(tmp_path):
    code = "data mart.m; modify mart.m src.chg(keep=id delta); by id; run;"
    p = read(tmp_path, BANNER, code)
    assert of(p, "mart.m") == {
        ("delta", "src.chg.delta"),
        ("delta", "mart.m.delta"),
    }
    assert any("not known" in f["context"] for f in p["flags"])


def test_modify_by_key_does_not_write_the_key(tmp_path):
    code = (
        "data mart.m; set src.chg(keep=id delta); modify mart.m key=id; run;"
    )
    p = read(tmp_path, BANNER, code)
    assert of(p, "mart.m") == {("delta", "src.chg.delta")}


@pytest.mark.parametrize("how", ["set", "merge"])
def test_a_known_table_is_copied_beside_an_unknown_one(tmp_path, how):
    code = (
        "data work.k; set src.t(keep=id a); run;\n"
        f"data mart.out; {how} work.k src.u;"
        + (" by id;" if how == "merge" else "")
        + " run;"
    )
    p = read(tmp_path, BANNER, code)
    assert {("id", "work.k.id"), ("a", "work.k.a")} <= of(p, "mart.out")
    assert any("not listed" in g["context"] for g in p["gaps"])


def table_gaps(p, name) -> list[str]:
    """What the Gaps on a table as a whole say."""
    (table,) = [t["id"] for t in p["tables"] if t["name"].lower() == name]
    return [
        g["context"]
        for g in p["gaps"]
        if g.get("table_id") == table and not g.get("column_id")
    ]


@BOTH
def test_modify_lists_no_variable_it_may_not_add(tmp_path, banner):
    """MODIFY adds no variable. One set from no input column may be there
    or not, so it is not listed, and the table has a Gap."""
    code = "data work.m; i = 1; flag = i; modify work.m; run;"
    p = read(tmp_path, banner, code)
    assert not {c["name"].lower() for c in p["columns"]} & {"i", "flag"}
    # hand code already has the Gap of a step that is not translated
    assert any("FLAG" in said for said in table_gaps(p, "m")) or (
        not banner and table_gaps(p, "m")
    )


@BOTH
def test_modify_adds_the_variable_to_the_other_table(tmp_path, banner):
    code = "data work.m work.o; flag = 1; modify work.m; run;"
    p = read(tmp_path, banner, code)
    listed = {
        t["name"].lower()
        for t in p["tables"]
        for c in p["columns"]
        if c["table_id"] == t["id"] and c["name"].lower() == "flag"
    }
    assert listed == {"o"}


def test_modify_keeps_what_the_master_is_seen_to_hold(tmp_path):
    """A variable with a hop, a BY variable and a column another statement
    wrote to the master stay."""
    code = (
        "proc sql; insert into mart.m (seen) select id from src.t; quit;\n"
        "data mart.m; modify mart.m src.chg(keep=id delta); by id;\n"
        " total = total + delta; id = 1; seen = 'y'; run;"
    )
    p = read(tmp_path, BANNER, code)
    names = {n for n, _ in of(p, "mart.m")}
    assert "total" in names
    assert {"id", "seen"} <= {c["name"].lower() for c in p["columns"]}
    assert not any(
        "MODIFY adds no variable" in g["context"] for g in p["gaps"]
    )


@BOTH
@pytest.mark.parametrize(
    "code",
    [
        "data mart.m; modify mart.m src.t(keep=id status); by id;\n"
        " status = 'x'; run;",
        "data mart.m(keep=id status); modify mart.m; status = 'x'; run;",
        "data mart.m; modify mart.m src.t(keep=id status); by id;\n"
        " keep id status; status = .; run;",
        "data mart.m; modify mart.m src.t; by id; keep id status;\n"
        " status = 'x'; run;",
    ],
)
def test_modify_copies_no_column_the_step_sets(tmp_path, banner, code):
    """A column left out as maybe not the master's is still one the step
    sets: no KEEP list makes it a copy of an input."""
    p = read(tmp_path, banner, code)
    assert not any(n == "status" for n, _ in of(p, "mart.m"))
    assert "status" not in {c["name"].lower() for c in p["columns"]}
    assert table_gaps(p, "m")


@BOTH
def test_modify_draws_a_conditional_constant_as_replaced(tmp_path, banner):
    """The input's value can survive: its hop shows what replaces it, and
    a Gap says the master may not have the column."""
    code = (
        "data mart.m; modify mart.m src.t(keep=id status); by id;\n"
        " if id = 1 then status = 'x'; run;"
    )
    p = read(tmp_path, banner, code)
    assert ("status", "src.t.status") in of(p, "mart.m")
    assert any("STATUS" in said for said in table_gaps(p, "m"))


def test_modify_knows_a_renamed_column_of_the_master(tmp_path):
    code = (
        "proc sql; insert into mart.m (st) select id from src.t; quit;\n"
        "data mart.m; modify mart.m(rename=(st=status)); status = 'c'; run;"
    )
    p = read(tmp_path, BANNER, code)
    assert not any(
        "MODIFY adds no variable" in g["context"] for g in p["gaps"]
    )
