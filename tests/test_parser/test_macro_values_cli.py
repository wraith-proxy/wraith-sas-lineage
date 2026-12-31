"""A macro value or the text inside a macro function is never a column."""

import pytest

# What makes a job DI Studio's: a step header. Its code is not a person's.
_HEADER = "/*===*\n * Step:      Work it out      *\n *===*/\n"


def _step(assignment: str, lets: str = "") -> str:
    return (
        f"{lets}data MART.OUT;\n"
        "   set SRC.ONE;\n"
        f"   {assignment};\n"
        "   keep z;\n"
        "run;\n"
    )


def _query(expr: str, lets: str = "") -> str:
    return (
        f"{lets}proc sql;\n"
        "   create table MART.OUT as\n"
        f"   select {expr} as z from SRC.ONE;\n"
        "quit;\n"
    )


def _sources(parsed: dict) -> set[str]:
    """The names of the columns any hop into Z comes from."""
    names = {c["id"]: c["name"] for c in parsed["columns"]}
    return {
        names[h["source_column_id"]].upper()
        for h in parsed["lineage_chain"]
        if names[h["mart_column_id"]].upper() == "Z"
    }


def _macro_flags(parsed: dict) -> str:
    return " ".join(
        f["context"]
        for f in parsed["flags"]
        if f["reason"] == "macro_unresolved"
    )


@pytest.fixture
def run(parse_jobs):
    return lambda code: parse_jobs({"JOB_A": _HEADER + code})


@pytest.mark.parametrize("build", [_step, _query])
def test_a_macro_value_is_no_column(run, build):
    expr = "z = &k" if build is _step else "&k"
    assert _sources(run(build(expr, "%let k = 1;\n"))) == set()


@pytest.mark.parametrize("build", [_step, _query])
def test_a_value_holding_a_column_name_gives_that_column(run, build):
    expr = "z = &k" if build is _step else "&k"
    assert _sources(run(build(expr, "%let k = amt;\n"))) == {"AMT"}


def test_the_value_at_the_place_counts(run):
    code = (
        _step("z = &k", "%let k = first;\n")
        + "%let k = last;\n"
        + _step("z = &k").replace("MART.OUT", "MART.TWO")
    )
    parsed = run(code)
    assert _sources(parsed) == {"FIRST", "LAST"}
    values = [s["macro_values"] for s in parsed["statements"]]
    assert sorted(v["value"] for row in values for v in row) == [
        "first",
        "last",
    ]


@pytest.mark.parametrize("build", [_step, _query])
@pytest.mark.parametrize(
    "call", ["%length(ab)", "%substr(abc, 1, 1)", "%sysget(HOME)"]
)
def test_the_text_of_a_value_function_is_no_column(run, build, call):
    expr = f"z = {call}" if build is _step else call
    assert _sources(run(build(expr))) == set()


@pytest.mark.parametrize("build", [_step, _query])
def test_an_unknown_macro_variable_is_named_and_is_no_column(run, build):
    expr = "z = &nowhere" if build is _step else "&nowhere"
    parsed = run(build(expr))
    assert _sources(parsed) == set()
    assert "&nowhere" in _macro_flags(parsed).lower()


def test_an_unknown_macro_variable_in_a_condition_is_named(run):
    parsed = run(_step("if amt > &limit then z = amt"))
    assert _sources(parsed) == {"AMT"}
    assert "&limit" in _macro_flags(parsed).lower()


def test_an_unknown_part_of_a_name_drops_the_whole_name(run):
    assert _sources(run(_step("z = col&i + amt"))) == {"AMT"}


def test_a_value_set_only_later_is_not_known(run):
    parsed = run(_step("z = &k") + "%let k = amt;\n")
    assert _sources(parsed) == set()
    assert "&k" in _macro_flags(parsed).lower()


@pytest.mark.parametrize("build", [_step, _query])
@pytest.mark.parametrize(
    "call", ["%upcase(amt)", "%str(amt)", "%left(%upcase(&k))"]
)
def test_a_macro_function_around_a_column_traces_it(run, build, call):
    expr = f"z = {call}" if build is _step else call
    assert _sources(run(build(expr, "%let k = amt;\n"))) == {"AMT"}


def test_a_statement_lists_its_macro_values(run):
    code = (
        "%let pwd = hunter2secret;\n"
        "%let SYSLAST = SRC.LAST;\n"
        "%let last_table = &SYSLAST;\n"
        f"%let long = {'x' * 900};\n"
        "proc sql;\n"
        "   create table MART.OUT as\n"
        '   select amt as z, "&pwd" as p, "&long" as l, \'&SYSLAST\' as q,\n'
        "          &nowhere as n\n"
        "   from &last_table;\n"
        "quit;\n"
    )
    (statement,) = run(code)["statements"]
    values = {v["name"]: v["value"] for v in statement["macro_values"]}
    assert set(values) == {"pwd", "long", "last_table"}
    assert values["last_table"] == "SRC.LAST"
    assert values["pwd"] == "XXXX"
    assert values["long"] == "x" * 200 + "..."


def _masked(call: str, body: str) -> str:
    return f"libname src '/s';\n%macro m(o);\n{body}\n%mend;\n%m({call});\n"


_DATA_BODY = "data work.t({}); set src.a(keep=k amt); run;"
_SQL_BODY = (
    "proc sql; create table work.t({}) as select k, amt from src.a; quit;"
)


def _hops(parsed: dict) -> set[str]:
    names = {c["id"]: c["name"].upper() for c in parsed["columns"]}
    return {names[h["source_column_id"]] for h in parsed["lineage_chain"]}


@pytest.mark.parametrize("body", [_DATA_BODY, _SQL_BODY])
@pytest.mark.parametrize(
    "call, option",
    [
        ("%str(drop=amt)", "&o"),
        ("o=%str(drop=amt)", "&o"),
        ("%quote(drop=amt)", "&o"),
        ("%str(amt)", "drop=&o"),
    ],
)
def test_a_quoted_equals_sign_loses_no_step(parse_jobs, body, call, option):
    code = _masked(call, body.format(option))
    assert _hops(parse_jobs({"JOB_A": code})) == {"K"}


@pytest.mark.parametrize(
    "call, body",
    [
        ("drop=amt", _DATA_BODY.format("&o")),
        (
            "%str(drop=amt)",
            "%if &o=x %then %put a;\n" + _DATA_BODY.format("keep=k"),
        ),
        (
            "drop=amt",
            "proc sort data=src.a out=work.t; by k; run;\n",
        ),
    ],
)
def test_a_call_that_cannot_be_bound_leaves_a_gap(parse_jobs, call, body):
    parsed = parse_jobs({"JOB_A": _masked(call, body)})
    assert _hops(parsed) == set()
    assert any("%m was not read" in g["context"] for g in parsed["gaps"])


@pytest.mark.parametrize(
    "macros, call",
    [
        ("%macro inner(a); {} %mend;", "%inner(&o)"),
        ("%macro inner(a=&o); {} %mend;", "%inner()"),
        ("%macro inner(b); %let a=&b; {} %mend;", "%inner(&o)"),
    ],
)
def test_a_quoted_equals_sign_decides_no_condition_in_an_inner_macro(
    parse_jobs, macros, call
):
    """The masked `z=w` is not 0: SAS writes work.f only."""
    step = "data work.{}; set src.a(keep=k); run;"
    either = (
        f"%if &a=0 %then %do; {step.format('e')} %end;\n"
        f"%else %do; {step.format('f')} %end;"
    )
    code = (
        "libname src '/s';\n"
        + macros.format(either)
        + f"\n%macro m(o); {call} %mend;\n%m(%str(z=w));\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert "F" in {t["name"] for t in parsed["tables"]}
    assert "hand_written_code" in str(parsed)
