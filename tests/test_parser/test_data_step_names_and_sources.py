"""What a DATA step names as a column, and where it says it comes from."""

from tests.test_parser.test_table_gaps import of
from tests.test_parser.test_user_program_lineage import hops, parse

PREFIX_LIST = """\
data work.faults; set fleet.f1(keep=veh_id severity)
  fleet.f2(keep=veh_id severity); run;
proc transpose data=work.faults out=work.wide prefix=sev;
  by veh_id notsorted; var severity;
run;
data mart.worst;
  set work.wide;
  array s{*} sev:;
  max_sev = max(of s{*});
  n_sev = n(of sev:);
  keep veh_id max_sev n_sev;
run;
"""


def column_gaps(p: dict) -> set[str]:
    names = {c["id"]: c["name"].lower() for c in p["columns"]}
    return {names[g["column_id"]] for g in p["gaps"] if g["column_id"]}


def test_of_and_a_prefix_list_are_no_columns(tmp_path):
    p = parse(tmp_path, {"j.sas": PREFIX_LIST})

    assert not of(p, "wide") & {"of", "sev"}
    assert {"max_sev", "n_sev"} <= column_gaps(p)


HELD = """\
data mart.hours(keep=driver_id tot_hrs max_shift)
     mart.breach(keep=driver_id worked);
  set ods.a;
  by driver_id;
  if first.driver_id then do; tot_hrs = 0; max_shift = 0; end;
  tot_hrs + worked;
  if longest > max_shift then max_shift = longest;
  retain max_shift;
  if over then output mart.breach;
  if last.driver_id then output mart.hours;
run;
"""


def test_a_value_the_step_holds_is_no_column_of_its_input(tmp_path):
    p = parse(tmp_path, {"j.sas": HELD})

    assert "max_shift" not in of(p, "a")


def test_two_outputs_keep_a_total_and_a_held_highest_value(tmp_path):
    p = parse(tmp_path, {"j.sas": HELD})

    assert {
        ("mart.hours.tot_hrs", "ods.a.worked"),
        ("mart.hours.max_shift", "ods.a.longest"),
        ("mart.breach.worked", "ods.a.worked"),
    } <= hops(p)


TWICE = """\
data mart.early(keep=id amt) mart.late(keep=id amt);
  set ods.a;
  amt = gross;
  if flag then output mart.early;
  amt = net;
  output mart.late;
  total + amt;
run;
"""


def test_each_output_takes_the_value_held_where_it_is_written(tmp_path):
    p = parse(tmp_path, {"j.sas": TWICE})

    amounts = {h for h in hops(p) if h[0].endswith(".amt")}
    assert amounts == {
        ("mart.early.amt", "ods.a.gross"),
        ("mart.late.amt", "ods.a.net"),
    }


def test_a_step_with_indsname_is_followed(tmp_path):
    step = """\
data mart.f;
  set fleet.f25(keep=veh fault) fleet.f26(keep=veh fault) indsname=src;
  yr = scan(src, 2, '_');
run;
"""
    p = parse(tmp_path, {"j.sas": step})

    assert hops(p) == {
        (f"mart.f.{c}", f"fleet.{t}.{c}")
        for c in ("veh", "fault")
        for t in ("f25", "f26")
    }
    assert not p["gaps"]


def test_a_column_that_may_be_the_key_of_a_look_up_has_a_gap(tmp_path):
    step = """\
data work.miles; set ops.j; run;
data work.pay;
  set work.miles;
  set ref.rates(keep=contract_id rate) key=k/unique;
  lost = sched - rate;
run;
data mart.pay; set work.pay; keep contract_id lost; run;
"""
    p = parse(tmp_path, {"j.sas": step})

    assert "contract_id" in column_gaps(p)
