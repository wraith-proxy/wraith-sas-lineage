"""Hash objects, set operators and the other leftovers of #249."""

import json
import re

import pytest
from click.testing import CliRunner

from sas_lineage.dbt_project.cli import main
from tests.test_parser.test_di_data_steps_lineage import (
    BANNER,
    BOTH,
    gapped,
    read,
)
from tests.test_parser.test_refused_for_dbt_lineage import of

LOOK = {("code", "src.look.code"), ("descr", "src.look.descr")}

HASH = """data _null_;
  if 0 then set src.look;
  declare hash h(dataset:'src.look');
  h.definekey('code'); h.definedata('code','descr'); h.definedone();
  {}
  h.output(dataset:'mart.out');
run;
"""


@BOTH
def test_a_hash_written_out_has_hops_from_what_it_holds(tmp_path, banner):
    p = read(tmp_path, banner, HASH.format(""))
    assert of(p, "mart.out") == LOOK
    assert not p["gaps"]


def test_a_hash_the_code_adds_to_gives_a_gap_in_generated_code(tmp_path):
    p = read(tmp_path, BANNER, HASH.format("set src.t; h.add();"))
    assert not of(p, "mart.out")
    assert any("adds rows" in g["context"] for g in p["gaps"])


def test_a_hash_the_code_adds_to_holds_what_both_tables_give(tmp_path):
    p = read(tmp_path, "", HASH.format("set src.t; h.add();"))
    added = {("code", "src.t.code"), ("descr", "src.t.descr")}
    assert of(p, "mart.out") == LOOK | added


def looked_up(body):
    return f"""data mart.out;
  length descr $10;
  if _n_=1 then do;
    declare hash h(dataset:'src.look');
    h.definekey('code'); h.definedata('descr'); h.definedone();
  end;
  set src.t(keep=id code);
  {body}
run;
"""


@BOTH
@pytest.mark.parametrize(
    "body", ["rc = h.find();", "if h.find() = 0 then out=descr;"]
)
def test_the_looked_up_column_has_its_hop(tmp_path, banner, body):
    p = read(tmp_path, banner, looked_up(body))
    assert ("descr", "src.look.descr") in of(p, "mart.out")
    if "out=" in body:
        assert ("out", "src.look.descr") in of(p, "mart.out")
    assert "out" not in gapped(p)


@pytest.mark.parametrize("operator", ["intersect", "except"])
def test_intersect_reads_both_queries_and_except_the_first(tmp_path, operator):
    code = (
        "proc sql; create table mart.out as select id, a as v from src.x\n"
        f"{operator} select k, b from src.y; quit;"
    )
    p = read(tmp_path, "", code)
    first = {("id", "src.x.id"), ("v", "src.x.a")}
    second = {("id", "src.y.k"), ("v", "src.y.b")}
    both = first | second if operator == "intersect" else first
    assert of(p, "mart.out") == both
    assert not p["gaps"]


MODIFY = "modify mart.m src.tx{}; by id; bal = bal + amt;"


@BOTH
def test_modify_with_a_transaction_has_hops(tmp_path, banner):
    step = MODIFY.format("(keep=id amt fee)")
    p = read(tmp_path, banner, f"data mart.m; {step} run;")
    assert of(p, "mart.m") == {
        ("bal", "mart.m.bal"),
        ("bal", "src.tx.amt"),
        # A missing value in the transaction leaves the master's own.
        ("fee", "src.tx.fee"),
        ("fee", "mart.m.fee"),
    }


@BOTH
def test_modify_with_an_unlisted_transaction_has_a_table_gap(tmp_path, banner):
    p = read(tmp_path, banner, f"data mart.m; {MODIFY.format('')} run;")
    assert any(not g.get("column_id") for g in p["gaps"])


@BOTH
def test_keep_all_after_an_assignment_keeps_every_column(tmp_path, banner):
    step = "set src.t(keep=n q); p = n; keep _all_;"
    p = read(tmp_path, banner, f"data mart.out; {step} run;")
    assert of(p, "mart.out") == {
        ("n", "src.t.n"),
        ("p", "src.t.n"),
        ("q", "src.t.q"),
    }
    assert not p["gaps"]


@BOTH
@pytest.mark.parametrize(
    "call",
    [
        "array v{*} a b c; call sortn(of v{*});",
        "array v{*} a b c; call sortc(of v{*});",
    ],
)
def test_values_sorted_between_variables_feed_each_of_them(
    tmp_path, banner, call
):
    step = f"set src.t(keep=a b c); {call}"
    p = read(tmp_path, banner, f"data mart.out; {step} run;")
    if banner:  # the translated step does not follow the call
        assert gapped(p) == {"a", "b", "c"}
    else:
        assert of(p, "mart.out") == {
            (x, f"src.t.{y}") for x in "abc" for y in "abc"
        }
        assert not p["gaps"]


@BOTH
def test_a_constant_update_of_a_loaded_column_is_flagged(tmp_path, banner):
    code = (
        "proc sql; create table mart.out as select id, f from src.x;\n"
        "update mart.out set f = 'Y' where id = 1; quit;"
    )
    p = read(tmp_path, banner, code)
    ident = next(c["id"] for c in p["columns"] if c["name"].lower() == "f")
    assert any(
        f["ref_id"].endswith(ident) and "update" in f["context"].lower()
        for f in p["flags"]
    )


SET_BY_HAND = """%let h = 5;
proc sql; create table mart.out as
  select a, coalesce(a, &h.) as b from src.t; quit;
data mart.o2; set mart.out; x = b + &h.; call foo(a); run;
"""


def test_lineage_shows_no_code_number_for_a_macro_variable(tmp_path):
    p = read(tmp_path, "", SET_BY_HAND)
    assert "COALESCE" in json.dumps(p)
    assert not re.search(r"5\d{15}", json.dumps(p))


def test_a_stub_names_the_macro_variable_as_written(tmp_path):
    (tmp_path / "in").mkdir()
    (tmp_path / "in/j.sas").write_text(SET_BY_HAND)
    out = tmp_path / "out"
    run = CliRunner().invoke(
        main, ["--code-dir", str(tmp_path / "in"), "--output", str(out)]
    )
    assert run.exit_code == 0, run.output
    written = "".join(
        f.read_text() for f in out.rglob("*") if f.suffix in (".sql", ".md")
    )
    assert "x = b + &h;" in written
    assert not re.search(r"\b5\d{15}\b", written)
