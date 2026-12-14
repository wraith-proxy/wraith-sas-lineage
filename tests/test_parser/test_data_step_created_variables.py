"""A variable the DATA step creates is never a source column.

RETAIN'd counters, sum-statement targets and helpers assigned before they
are read do not exist on the input table; a column built from one traces
through it to the input columns that decided its value.
"""

import time
from pathlib import Path

import pytest

from sas_lineage.flag_refs import StepRef
from sas_lineage.parser.builder import ProvenanceBuilder
from sas_lineage.parser.extractors.data_step import DataStepExtractor
from sas_lineage.parser.log_resolver import LogResolver

_STEP = StepRef("j1", position=1)
_BUS = Path(__file__).parents[1] / "fixtures" / "bus"


def _sources(code: str) -> dict[str, set[str]]:
    """Target column name -> the input column names it is drawn from."""
    _, cols, lineage, _ = DataStepExtractor().extract(
        code, LogResolver(None), _STEP, "d1"
    )
    names = {c.id: c.name for c in cols}
    found: dict[str, set[str]] = {}
    for e in lineage:
        found.setdefault(names[e.mart_column_id], set()).add(
            names[e.source_column_id]
        )
    return found


_JOURNEY_CUT = """data WORK.OUT (keep = ID SEG);
   set WORK.PINGS;
   by VEH SVC REF;
   length ID $60;
   retain SEQ PREV_TS PREV_X;
   if first.SVC then SEQ = 0;
   if first.REF or TS - PREV_TS > 1800 then do;
      SEQ + 1;
      SEG = 0;
   end;
   else do;
      STEP = abs(X - PREV_X);
      SEG = round(STEP, 0.001);
   end;
   ID = catx('-', VEH, put(SVC, yymmddn8.), REF, SEQ);
   PREV_TS = TS;
   PREV_X = X;
run;"""


def test_counter_is_not_a_source_column_its_inputs_are():
    assert _sources(_JOURNEY_CUT)["ID"] == {"VEH", "SVC", "REF", "TS"}


def test_helper_carries_the_conditions_it_was_set_under():
    assert _sources(_JOURNEY_CUT)["SEG"] == {"VEH", "SVC", "REF", "TS", "X"}


def test_keyword_and_accumulator_dense_step_emits_no_phantom():
    code = """data WORK.OUT (keep = OUT CNT);
   set WORK.IN;
   retain TOT 0;
   if not missing(A) and B in (1, 2) and C ne 0 and _N_ gt 1 then FLAG = 1;
   else FLAG = 0;
   CNT + (E eq 0);
   TOT = sum(TOT, D);
   OUT = FLAG * D + TOT;
run;"""
    assert _sources(code) == {
        "OUT": {"A", "B", "C", "D"},
        "CNT": {"E"},
    }


def test_constant_set_under_a_condition_has_no_source():
    code = """data WORK.OUT (keep = REASON);
   set WORK.IN;
   rc = h.find(key: ID);
   if rc ne 0 then REASON = 'not found';
run;"""
    assert _sources(code) == {}


def test_column_read_before_it_is_written_stays_an_input():
    code = """data WORK.OUT (keep = NAME FULL);
   set WORK.IN;
   FULL = catx(' ', NAME, SURNAME);
   NAME = upcase(NAME);
run;"""
    assert _sources(code) == {
        "FULL": {"NAME", "SURNAME"},
        "NAME": {"NAME"},
    }


# When unsure, a name is an input column: only a name the input cannot
# supply, or whose input value no statement can see, is the step's own.


def test_conditional_write_leaves_the_input_value_visible():
    code = """data WORK.OUT;
   set WORK.IN;
   if X > 0 then AMT = 0;
   else AMT = AMT * 2;
   Y = AMT;
run;"""
    found = _sources(code)
    assert found["Y"] == {"AMT"}
    assert found["AMT"] == {"AMT"}


def test_lookup_data_column_is_never_the_steps_own():
    code = """data WORK.OUT (keep = OUTNAME);
   if _n_ = 1 then do;
      declare hash h(dataset: "WORK.LKP");
      h.defineKey("ID");
      h.defineData("NAME");
      h.defineDone();
   end;
   set WORK.IN;
   rc = h.find();
   if rc ne 0 then NAME = 'UNK';
   OUTNAME = NAME;
run;"""
    tables, cols, lineage, _ = DataStepExtractor().extract(
        code, LogResolver(None), _STEP, "d1"
    )
    names = {t.id: t.name for t in tables}
    by_id = {c.id: c for c in cols}
    assert {
        (
            names[by_id[e.source_column_id].table_id],
            by_id[e.source_column_id].name,
        )
        for e in lineage
    } == {("LKP", "NAME")}


@pytest.mark.parametrize(
    "line",
    ["%if &mode = FULL %then X = A;", "%mysetup\n   X = A;"],
)
def test_assignment_behind_macro_code_is_still_seen(line):
    code = f"data WORK.OUT (keep = X);\n   set WORK.IN;\n   {line}\nrun;"
    assert _sources(code) == {"X": {"A"}}


def test_end_of_a_select_closes_the_select_not_its_do():
    code = """data WORK.OUT (keep = Y);
   set WORK.IN (keep = A B);
   if A then do;
      select (B);
         when (1) H = 1;
         otherwise H = 2;
      end;
      H2 = 1;
   end;
   Y = H2;
run;"""
    assert _sources(code) == {"Y": {"A"}}


def test_helper_read_sees_only_the_writes_before_it():
    code = """data WORK.OUT (keep = Y);
   set WORK.IN;
   FLAG = 0;
   Y = FLAG;
   FLAG = Z;
run;"""
    assert "Z" not in _sources(code).get("Y", set())


@pytest.mark.parametrize("read", ["if AMT > 0;", "where AMT > 0;"])
def test_any_statement_that_reads_a_name_keeps_it_an_input(read):
    code = f"""data WORK.OUT (keep = Y);
   set WORK.IN;
   {read}
   AMT = 0;
   Y = AMT;
run;"""
    assert _sources(code) == {"Y": {"AMT"}}


@pytest.mark.parametrize(
    "body",
    [
        "set WORK.IN end = EOF;\n   if EOF then FLAG = 1;\n   Y = FLAG;",
        "set WORK.IN;\n   do I = 1 to 3;\n      H + I;\n   end;\n   Y = H;",
        "set WORK.IN (in = INA) nobs = N;\n   Y = INA + N;",
    ],
)
def test_step_local_names_are_never_columns(body):
    code = f"data WORK.OUT (keep = Y);\n   {body}\nrun;"
    assert not _sources(code).get("Y", set()) & {"EOF", "I", "INA", "N"}


def test_set_after_a_write_brings_the_input_value_back():
    code = """data WORK.OUT (keep = Y);
   FLAG = 'N';
   set WORK.SRC;
   if AMT > 0 then FLAG = 'Y';
   Y = FLAG;
run;"""
    assert _sources(code)["Y"] == {"FLAG"}


def test_renamed_input_column_traces_to_its_name_on_the_input():
    code = """data WORK.OUT (keep = Y);
   set WORK.A (keep = X rename = (X = Z));
   Y = Z;
   Z = Z * 2;
run;"""
    assert _sources(code)["Y"] == {"X"}


@pytest.mark.parametrize("stmt", ["put +2 NAME;", "input +1 CODE $3.;"])
def test_pointer_controls_are_not_sum_statements(stmt):
    code = f"data WORK.OUT;\n   set WORK.IN;\n   {stmt}\n   Y = 1;\nrun;"
    assert not {"PUT", "INPUT"} & _sources(code).keys()


@pytest.mark.parametrize(
    ("loop", "read"),
    [("do while (STATUS = 0);", "STATUS"), ("do until (A >= B);", "A")],
)
def test_loop_condition_is_read_whole(loop, read):
    code = f"""data WORK.OUT (keep = Y);
   set WORK.IN;
   {loop}
      H + 1;
   end;
   Y = H;
run;"""
    assert read in _sources(code)["Y"]


def test_then_inside_a_string_does_not_split_the_if():
    code = """data WORK.OUT (keep = STATUS);
   set WORK.IN;
   if NOTE = 'paid then refunded' then STATUS = CODE;
run;"""
    assert _sources(code) == {"STATUS": {"CODE"}}


def test_deep_shared_helper_chain_is_traced_quickly():
    lines = ["H0 = A;", "G0 = B;"]
    for n in range(1, 26):
        lines += [
            f"H{n} = H{n - 1} + G{n - 1};",
            f"G{n} = H{n - 1} + G{n - 1};",
        ]
    body = "\n   ".join(lines)
    code = (
        "data WORK.OUT (keep = Y);\n   set WORK.IN;\n"
        f"   {body}\n   Y = H25;\nrun;"
    )
    started = time.perf_counter()
    found = _sources(code)
    assert time.perf_counter() - started < 1
    assert found == {"Y": {"A", "B"}}


_PING = {"VEHICLE_REF", "SERVICE_DT", "JOURNEY_REF", "RECORDED_AT_TS"}


@pytest.mark.parametrize(
    ("column", "expected"),
    [
        ("JOURNEY_ID", _PING),
        ("SEGMENT_KM", _PING | {"LATITUDE", "LONGITUDE"}),
    ],
)
def test_bus_journey_cut_reads_no_helper_from_its_input(column, expected):
    run = next((_BUS / "metadata_run").iterdir())
    prov = ProvenanceBuilder.with_default_extractors(
        None, None, estate="bus", metadata_run=run
    ).build()
    names = {c.id: c.name for c in prov.columns}
    found = {
        names[e.source_column_id]
        for e in prov.lineage_chain
        if e.step_name == "Cut pings into journeys"
        and names[e.mart_column_id] == column
    }
    assert found == expected
