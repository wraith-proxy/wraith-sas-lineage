"""A macro called from data: `call execute`, `dosubl`, `call symputx`."""

import pytest

_LIBS = "libname raw '/d/raw';\nlibname mart '/d/mart';\n"
_ONE = (
    "%macro one(k, t);\n"
    "  data work.a; set raw.&t(keep=v); v = v * &k; run;\n"
    "  proc append base=mart.out data=work.a; run;\n"
    "%mend;\n"
)
_EXECUTE = "call execute(cats('%one(', k, ',m', k, ')'));"
_DOSUBL = "rc = dosubl(cats('%one(', k, ',m', k, ')'));"
_ALL = {"RAW.M1.v", "RAW.M2.v", "RAW.M3.v", "WORK.A.v"}


def _parse(parse_jobs, code: str) -> dict:
    return parse_jobs({"JOB_A": _LIBS + _ONE + code})


def _names(parsed: dict) -> dict[str, str]:
    tables = {
        t["id"]: f"{t['libref']}.{t['name']}".upper() for t in parsed["tables"]
    }
    return {
        c["id"]: f"{tables[c['table_id']]}.{c['name'].lower()}"
        for c in parsed["columns"]
    }


def _feeds(parsed: dict, column: str = "MART.OUT.v") -> set[str]:
    names = _names(parsed)
    return {
        names[h["source_column_id"]]
        for h in parsed["lineage_chain"]
        if names[h["mart_column_id"]] == column
    }


def _flags(parsed: dict) -> str:
    return "\n".join(f["context"] for f in parsed["flags"])


def _gaps(parsed: dict) -> str:
    return "\n".join(g["context"] for g in parsed["gaps"])


def test_a_loop_over_constants_traces_each_call(parse_jobs):
    step = f"data _null_; do k = 1 to 3; {_EXECUTE} end; run;\n"
    parsed = _parse(parse_jobs, step)
    assert _feeds(parsed) == _ALL
    assert "run time" not in _flags(parsed)


def test_data_leaves_the_macro_read_once_with_a_gap(parse_jobs):
    step = f"data _null_; set raw.list; {_EXECUTE} run;\n"
    parsed = _parse(parse_jobs, step)
    assert _feeds(parsed) == {"WORK.A.v"}
    assert "made from data" in _gaps(parsed)
    assert "run time" in _flags(parsed)
    shown = [t["name"] for t in parsed["tables"]]
    assert not [n for n in shown if "zq" in n.lower()]


@pytest.mark.parametrize(
    "step",
    [
        f"data _null_; do k = 1 to 3; {_DOSUBL} end; run;\n",
        f"data _null_;\n  input k;\n  {_EXECUTE}\n"
        "  datalines;\n1\n2\n3\n;\nrun;\n",
        "data _null_;\n  call execute('%one(1, m1) %one(2, m2)');\n"
        '  call execute("%nrstr(%one)(3, m3)");\n  run;\n',
        "data _null_;\n  do k = 1 to 3;\n"
        "    t = 'm' || put(k, 1.);\n"
        "    call execute('%one(' || put(k, 1.) || ',' || t || ')');\n"
        "  end;\nrun;\n",
    ],
    ids=["dosubl", "rows", "literal", "joined"],
)
def test_what_the_code_settles_is_traced(parse_jobs, step):
    assert _feeds(_parse(parse_jobs, step)) == _ALL


@pytest.mark.parametrize(
    "step",
    [
        f"data _null_; set raw.list; {_DOSUBL} run;\n",
        f"data _null_; do k = 1 to n; {_EXECUTE} end; run;\n",
        # one call is unsure, so none is written out
        "data _null_;\n  call execute('%one(1, m1)');\n  set raw.list;\n"
        f"  {_EXECUTE}\nrun;\n",
    ],
    ids=["dosubl", "bound", "one-unsure"],
)
def test_what_only_data_says_is_not_guessed(parse_jobs, step):
    parsed = _parse(parse_jobs, step)
    assert "WORK.A.v" in _feeds(parsed)
    assert "made from data" in _gaps(parsed)
    assert not {"RAW.M2.v", "RAW.M3.v"} & _feeds(parsed)


def test_a_call_the_log_shows_run_is_not_read_again(parse_jobs, tmp_path):
    step = f"data _null_; set raw.list; {_EXECUTE} run;\n"
    log = "".join(
        f"MPRINT(ONE):   data work.a;\n"
        f"MPRINT(ONE):   set raw.m{k}(keep=v);\n"
        f"MPRINT(ONE):   v = v * {k};\n"
        "MPRINT(ONE):   run;\n"
        "MPRINT(ONE):   proc append base=mart.out data=work.a;\n"
        "MPRINT(ONE):   run;\n"
        for k in (1, 2, 3)
    )
    parsed = parse_jobs({"JOB_A": _LIBS + _ONE + step}, logs={"JOB_A": log})
    assert _feeds(parsed) == _ALL
    assert "made from data" not in _gaps(parsed)


_LOOP = "%macro all; %do i = 1 %to &n; %one(&i, &&t&i) %end; %mend;\n%all;\n"
_PUTS = "  call symputx(cats('t', _n_), name);\n  call symputx('n', _n_);\n"
_ROWS = "m1\nm2\nm3\n"


@pytest.mark.parametrize(
    "step",
    [
        f"data _null_;\n  input name $;\n{_PUTS}"
        f"  datalines;\n{_ROWS};\nrun;\n",
        f"data _null_;\n  input name $;\n{_PUTS}"
        f"  datalines4;\n{_ROWS};;;;\nrun;\n",
        f"data cfg;\n  input name $;\n  datalines;\n{_ROWS};\nrun;\n"
        f"data _null_;\n  set cfg;\n{_PUTS}run;\n",
        f"data work.cfg;\n  input name $;\n  datalines4;\n{_ROWS};;;;\n"
        f"data _null_;\n  set work.cfg;\n{_PUTS}run;\n",
        "data _null_;\n  do k = 1 to 3;\n"
        "    call symputx(cats('t', k), cats('m', k));\n"
        "    call symputx('n', k);\n  end;\nrun;\n",
    ],
    ids=["datalines", "datalines4", "set", "set-datalines4", "loop"],
)
def test_symputx_values_the_code_settles_are_traced(parse_jobs, step):
    assert _feeds(_parse(parse_jobs, step + _LOOP)) == _ALL


@pytest.mark.parametrize(
    "step",
    [
        f"data _null_; set raw.config;\n{_PUTS}run;\n",
        # the typed-in table is written again from data
        f"data cfg;\n  input name $;\n  datalines;\n{_ROWS};\nrun;\n"
        "data cfg; set raw.config; run;\n"
        f"data _null_;\n  set cfg;\n{_PUTS}run;\n",
    ],
    ids=["config", "rewritten"],
)
def test_symputx_values_from_data_read_the_loop_once(parse_jobs, step):
    parsed = _parse(parse_jobs, step + _LOOP)
    assert _feeds(parsed) == {"WORK.A.v"}
    assert "made from data" in _gaps(parsed)
    assert not [t for t in parsed["tables"] if "zq" in t["name"].lower()]


def test_an_indirect_reference_in_a_step_is_not_guessed(parse_jobs):
    code = (
        f"data _null_; set raw.config;\n{_PUTS}run;\n"
        "%macro all; %do i = 1 %to &n;\n"
        "  data mart.out; set raw.&&t&i(keep=v); run;\n%end; %mend;\n%all;\n"
    )
    parsed = _parse(parse_jobs, code)
    assert "made from data" in _gaps(parsed)
    assert not _feeds(parsed)
    assert "MART.OUT.v" in _names(parsed).values()


_TYPED = "data t;\n  input x $;\n  datalines;\nm1\nm2\n;\nrun;\n"
_CALL_X = "call execute(cats('%one(1,', x, ')'));"
_COND = "call execute(cats('%one(', k, ',m', k, ')'));"


def _raw(parsed: dict) -> set[str]:
    return {n for n in _feeds(parsed) if n.startswith("RAW.")}


def _not_settled(parsed: dict) -> None:
    assert _feeds(parsed) == {"WORK.A.v"}
    assert "made from data" in _gaps(parsed)
    assert "run time" in _flags(parsed)


@pytest.mark.parametrize(
    "step",
    [
        # SAS cuts `m234` to the length `m1` fixed
        "data _null_;\n  t = 'm1';\n  call execute(cats('%one(1,', t, ')'));\n"
        "  t = 'm234';\n  call execute(cats('%one(1,', t, ')'));\nrun;\n",
        f"{_TYPED}data _null_; set t; x = 'longer_name'; {_CALL_X} run;\n",
        "data _null_;\n  input x $;\n  " + _CALL_X + "\n"
        "  datalines;\nabcdefghij\n;\n",
        # a loop that never runs still fixes the length
        "data _null_;\n  do k = 1 to 0; t = 'a'; end;\n  t = 'm1';\n"
        "  call execute(cats('%one(1,', t, ')'));\nrun;\n",
        # SET is not the first thing run, or runs more than once
        f"{_TYPED}data _null_; do k = 1 to 2; set t; {_CALL_X} end; run;\n",
        f"{_TYPED}data _null_; {_CALL_X} set t; run;\n",
        f"{_TYPED}data _null_; set t; set t; {_CALL_X} run;\n",
        "data _null_;\n  do k = 1 to 2; input x $; " + _CALL_X + " end;\n"
        "  datalines;\nm1\nm2\n;\n",
        # the loop index is written inside its loop
        f"data _null_; do k = 1 to 3; {_EXECUTE} k = 3; end; run;\n",
    ],
    ids=[
        "cut",
        "cut-set",
        "cut-input",
        "no-run",
        "set-in-do",
        "set-late",
        "set-twice",
        "input-in-do",
        "index",
    ],
)
def test_what_the_reader_does_not_model_is_not_settled(parse_jobs, step):
    parsed = _parse(parse_jobs, step)
    assert not _raw(parsed)
    assert "WORK.A.v" in _feeds(parsed)
    assert "made from data" in _gaps(parsed)


@pytest.mark.parametrize(
    ("step", "tables"),
    [
        # a text keeps its blanks to the length first fixed
        (
            "data _null_;\n  t = 'm222'; t = 'm1';\n"
            "  call execute('%one(1,' || t || ')');\nrun;\n",
            {"RAW.M1.v"},
        ),
        # after `do k = 1 to 2` the index is 3
        (
            f"data _null_; do k = 1 to 2; end;\n  {_EXECUTE}\nrun;\n",
            {"RAW.M3.v"},
        ),
    ],
    ids=["padded", "index-after"],
)
def test_values_are_those_sas_holds(parse_jobs, step, tables):
    assert _raw(_parse(parse_jobs, step)) == tables


def test_a_settled_call_keeps_the_flag_of_the_same_text_elsewhere(
    parse_jobs,
):
    steps = (
        f"data _null_; do k = 1 to 2; {_EXECUTE} end; run;\n"
        f"data _null_; set raw.ctl; if f then {_EXECUTE} run;\n"
    )
    parsed = _parse(parse_jobs, steps)
    assert _raw(parsed) == {"RAW.M1.v", "RAW.M2.v"}
    assert _flags(parsed).count("run time") == 1
    assert "made from data" in _gaps(parsed)


def test_calls_over_a_typed_table_are_not_flagged(parse_jobs):
    step = f"{_TYPED}data _null_; set t; {_CALL_X} run;\n"
    parsed = _parse(parse_jobs, step)
    assert _raw(parsed) == {"RAW.M1.v", "RAW.M2.v"}
    assert "run time" not in _flags(parsed)


@pytest.mark.parametrize(
    "guard",
    [
        "if first.k then " + _COND,
        "if k = 2 then " + _COND,
        "if k = 2 then x = 1; else " + _COND,
        "select; when (k = 2) " + _COND + " otherwise; end;",
        "if k = 2 then do; " + _COND + " end;",
        "if k = 2 then rc = dosubl(cats('%one(', k, ',m', k, ')'));",
    ],
    ids=["first", "if", "else", "when", "do", "dosubl"],
)
def test_a_call_behind_a_condition_is_read_once(parse_jobs, guard):
    step = f"data _null_; set raw.list; by k; {guard} run;\n"
    _not_settled(_parse(parse_jobs, step))


@pytest.mark.parametrize(
    "guard",
    ["if k = 2 then", "if f then x = 1; else", "select; when (f)"],
    ids=["if", "else", "when"],
)
def test_symputx_behind_a_condition_is_read_once(parse_jobs, guard):
    end = " end;" if "when" in guard else ""
    step = (
        f"data _null_; set raw.list; {guard} call symputx('t', name);{end}"
        " run;\n%one(1, &t)\n"
    )
    parsed = _parse(parse_jobs, step)
    assert _feeds(parsed) == {"WORK.A.v"}
    assert "made from data" in _gaps(parsed)


def test_data_takes_over_what_the_code_had_set(parse_jobs):
    code = (
        "data _null_; call symputx('t', 'm1'); run;\n"
        "data _null_; set raw.list; if f then call symputx('t', name); run;\n"
        "%one(1, &t)\n"
    )
    parsed = _parse(parse_jobs, code)
    assert not _raw(parsed)
    assert "made from data" in _gaps(parsed)


def test_a_call_in_a_step_that_also_sets_variables_is_not_settled(
    parse_jobs,
):
    code = (
        "%let t = m9;\n"
        "data _null_; call execute('%one(1, &t)');"
        " call symputx('t', 'm1'); run;\n"
    )
    parsed = _parse(parse_jobs, code)
    assert "RAW.M1.v" not in _feeds(parsed)
    assert "run time" in _flags(parsed)


def test_nested_loops_end(parse_jobs):
    step = (
        "data _null_; do a = 1 to 999; do b = 1 to 999; do c = 1 to 999;"
        " x = a; end; end; end;\n"
        "  call execute(cats('%one(1,m', a, ')'));\nrun;\n"
    )
    parsed = _parse(parse_jobs, step)
    assert not _raw(parsed)
    assert "more than 1000 times" in _gaps(parsed)


def test_a_loop_too_long_to_follow_says_so(parse_jobs):
    step = f"data _null_; do k = 1 to 5000; {_EXECUTE} end; run;\n"
    parsed = _parse(parse_jobs, step)
    assert "more than 1000 times" in _gaps(parsed)
    assert "made from data" not in _gaps(parsed) + _flags(parsed)


def test_the_log_of_one_macro_leaves_another_read_once(parse_jobs):
    two = "%macro two(t);\n  data mart.two; set raw.&t(keep=v); run;\n%mend;\n"
    code = (
        "%one(1, z1);\n"
        f"data _null_; set raw.config;\n{_PUTS}run;\n"
        "%macro all; %do i = 1 %to &n; %two(&&t&i) %end; %mend;\n%all;\n"
    )
    log = (
        "MPRINT(ONE):   data work.a;\n"
        "MPRINT(ONE):   set raw.z1(keep=v);\n"
        "MPRINT(ONE):   v = v * 1;\n"
        "MPRINT(ONE):   run;\n"
    )
    parsed = parse_jobs(
        {"JOB_A": _LIBS + _ONE + two + code}, logs={"JOB_A": log}
    )
    assert "MART.TWO.v" in _names(parsed).values()
    assert "made from data" in _gaps(parsed)
