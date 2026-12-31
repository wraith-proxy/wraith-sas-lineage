"""A macro function built into SAS never costs a step its hops."""

import pytest
from click.testing import CliRunner
from openpyxl import load_workbook

from sas_lineage.trace_export.cli import main as sas_trace
from sas_lineage.translator.program import read_program
from sas_lineage.translator.steps import Stub
from tests.test_parser.conftest import column_sources
from tests.test_sas_dbt.test_macros import stub_reasons

# What makes a job DI Studio's: a step header. Its code is not a person's.
_HEADER = "/*===*\n * Step:      Count the fares   *\n *===*/\n"

_PLACES = {
    "open code": "{}",
    "in a macro": "%macro work;\n{}%mend;\n%work\n",
    "DI code": _HEADER + "{}",
}


def _step(expr: str, lets: str = "") -> str:
    return (
        f"{lets}data MART.FARES;\n"
        "   set SRC.TRIPS;\n"
        f"   total = fare + {expr};\n"
        "   keep total route depot;\n"
        "run;\n"
    )


ALL_HOPS = {
    "TOTAL": {"SRC.TRIPS.FARE"},
    "ROUTE": {"SRC.TRIPS.ROUTE"},
    "DEPOT": {"SRC.TRIPS.DEPOT"},
}


def _hops(parsed: dict) -> dict[str, set[str]]:
    return {
        column: found
        for column in ALL_HOPS
        if (found := column_sources(parsed, "MART.FARES", column))
    }


def _gaps(parsed: dict) -> str:
    return " ".join(str(g) for g in parsed.get("gaps", []))


@pytest.mark.parametrize("place", _PLACES)
@pytest.mark.parametrize(
    "call",
    [
        "%sysfunc(max(1,2))",
        "%scan(1 2,1)",
        "%sysfunc(today())",
        "%qscan(1 2,2)",
        "%sysfunc(floor(2.5))",
        "%qsysfunc(today())",
        "%substr(&unseen,1,2)",
        "%sysget(FARE_STEP)",
        "%symget(step)",
        "%superq(unseen)",
        "%index(&unseen,a)",
        "%sysevalf(&unseen*2)",
    ],
)
def test_the_step_keeps_every_hop(parse_jobs, place, call):
    parsed = parse_jobs({"JOB_A": _PLACES[place].format(_step(call))})
    assert _hops(parsed) == ALL_HOPS


# DI's own reader takes a call without brackets for a column (not this one)
@pytest.mark.parametrize("place", ["open code", "in a macro"])
def test_a_call_without_brackets_keeps_every_hop(parse_jobs, place):
    code = _PLACES[place].format(_step("%sysmexecdepth"))
    assert _hops(parse_jobs({"JOB_A": code})) == ALL_HOPS


@pytest.mark.parametrize("place", ["open code", "in a macro"])
@pytest.mark.parametrize(
    "lets",
    [
        "%let k = %sysfunc(today());\n",
        "%let k = %scan(1 2,1);\n",
        "%let k = %sysfunc(compress(1 2));\n",
    ],
)
def test_a_value_set_from_a_function_costs_no_hop(parse_jobs, place, lets):
    code = _PLACES[place].format(_step("&k", lets))
    assert _hops(parse_jobs({"JOB_A": code})) == ALL_HOPS


def test_a_run_date_in_a_date_literal_costs_no_hop(parse_jobs):
    code = (
        "data MART.FARES;\n"
        "   set SRC.TRIPS;\n"
        '   where day < "%sysfunc(today(),date9.)"d;\n'
        "   total = fare;\n"
        "   keep total route depot;\n"
        "run;\n"
    )
    assert _hops(parse_jobs({"JOB_A": code})) == ALL_HOPS


def test_a_number_from_a_function_leaves_no_gap(parse_jobs):
    parsed = parse_jobs({"JOB_A": _step("%sysfunc(today())")})
    assert parsed.get("gaps", []) == []


def test_a_known_word_scanned_out_is_the_column_it_names(parse_jobs):
    code = _step("%scan(toll tip,2)")
    assert _hops(parse_jobs({"JOB_A": code})) == {
        **ALL_HOPS,
        "TOTAL": {"SRC.TRIPS.FARE", "SRC.TRIPS.TIP"},
    }


@pytest.mark.parametrize(
    "call", ["%scan(&extras,1)", "%sysfunc(compress(&extras),$32.)"]
)
def test_a_column_name_from_a_function_is_a_gap(parse_jobs, call):
    parsed = parse_jobs({"JOB_A": _step(call)})
    assert _hops(parsed) == ALL_HOPS
    assert call.split("(")[0] in _gaps(parsed)
    (gap,) = parsed["gaps"]
    total = {c["id"]: c["name"] for c in parsed["columns"]}[gap["column_id"]]
    assert total.upper() == "TOTAL"


# Nothing can stand for a name: the step stays refused, with a Gap
@pytest.mark.parametrize(
    "statements",
    [
        "set SRC.TRIPS;\n   %scan(&extras,1) = fare;",
        "set SRC.TRIPS;\n   keep total %scan(&extras,1);",
        "set SRC.TRIPS;\n   length %scan(&extras,1) $8;",
        "set SRC.TRIPS;\n   total = %scan(&extras,1)_fee;",
    ],
)
def test_a_name_made_by_a_function_is_a_gap_that_names_it(
    parse_jobs, statements
):
    code = f"data MART.FARES;\n   {statements}\n   total = fare;\nrun;\n"
    parsed = parse_jobs({"JOB_A": code})
    assert "%scan" in _gaps(parsed)
    names = {c["name"].lower() for c in parsed["columns"]}
    assert not {n for n in names if "scan" in n or "fee" in n}


def test_an_unknown_value_in_a_query_is_a_gap_on_its_column(parse_jobs):
    code = (
        "proc sql;\n"
        "   create table MART.FARES as\n"
        "   select %scan(&extras,1) as total, route from SRC.TRIPS;\n"
        "quit;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert column_sources(parsed, "MART.FARES", "ROUTE") == {"SRC.TRIPS.ROUTE"}
    assert column_sources(parsed, "MART.FARES", "TOTAL") == set()
    assert "%scan" in _gaps(parsed)


def test_an_unnamed_item_of_a_select_list_is_a_name(parse_jobs):
    code = (
        "proc sql;\n"
        "   create table MART.FARES as\n"
        "   select %scan(&extras,1), route from SRC.TRIPS;\n"
        "quit;\n"
    )
    assert "%scan" in _gaps(parse_jobs({"JOB_A": code}))


@pytest.mark.parametrize("call", ["%sysfunc(max(1,2))", "%scan(toll tip,2)"])
def test_the_reading_for_sql_still_refuses(call):
    """A wrong model is worse than a Stub."""
    program = read_program("job.sas", _step(call))
    assert [type(s) for s in program.steps] == [Stub]


def _kept(parse_jobs, call: str, cols: str = "a_key - b_key - ") -> dict:
    code = (
        f"%let cols = {cols};\n"
        "%macro m;\n"
        f"    %let keys = {call};\n"
        "    data o; set t; keep &keys; run;\n"
        "%mend;\n"
        "%m\n"
    )
    return parse_jobs({"JOB_A": code})


_BOTH = [{"WORK.T.A_KEY"}, {"WORK.T.B_KEY"}]


def _keys(parsed: dict) -> list[set[str]]:
    return [
        column_sources(parsed, "WORK.O", column)
        for column in ("A_KEY", "B_KEY")
    ]


@pytest.mark.parametrize(
    "call, cols",
    [
        ("%sysfunc(compress(&cols,'-'))", "a_key - b_key - "),
        # the quote marks are characters too, and so is a quoted comma
        ("%sysfunc(compress(&cols,'#,'))", "'a_key# b_key#'"),
        ("%sysfunc(compress(&cols,-))", "a_key - b_key -"),
    ],
)
def test_a_compressed_list_is_the_columns_it_names(parse_jobs, call, cols):
    assert _keys(_kept(parse_jobs, call, cols)) == _BOTH


@pytest.mark.parametrize(
    "call, cols",
    [
        # modifiers
        ("%sysfunc(compress(&cols,'-',k))", "a_key - b_key"),
        ("%sysfunc(compress(&unseen,'-'))", "a_key"),
        ("%sysfunc(compress(&cols,&unseen))", "a_key"),
        # no characters are written, only perhaps a blank
        ("%sysfunc(compress(&cols, ))", "a_key b_key"),
        # and so may the blank left for a comment
        ("%sysfunc(compress(&cols,/* c */'-'))", "a_key - b_key"),
        ("%sysfunc(compress(&cols,'-'/* c */))", "a_key - b_key"),
        # a comma in a value would make one more argument
        ("%sysfunc(compress(&cols,'-'))", "%str(a_key,b_key)"),
        # nothing is resolved between single quotes
        ("%sysfunc(compress(&cols,'&cols'))", "a_key b_key"),
    ],
)
def test_a_compress_that_is_not_sure_is_a_gap(parse_jobs, call, cols):
    parsed = _kept(parse_jobs, call, cols)
    assert _keys(parsed) != _BOTH
    assert "compress" in _gaps(parsed)


_TRACED = "MART.T1.total"
_NOTE = "blanks round an argument of %sysfunc(compress())"


def _listed(call: str, tail: str = "") -> str:
    return (
        "libname raw '/r'; libname mart '/m';\n"
        "%macro m(list=);\n"
        f"  %let names = {call};\n"
        "  %do i = 1 %to 2;\n"
        "    %let v = %scan(&names, &i);\n"
        "    data mart.t&i; set raw.s; total = &v; keep total; run;\n"
        "  %end;\n"
        f"{tail}"
        "%mend;\n"
        "%m(list=fare - tax)\n"
    )


def _noted(parsed: dict) -> list[str]:
    return [str(g) for g in parsed.get("gaps", []) if _NOTE in str(g)]


@pytest.mark.parametrize(
    "call",
    [
        "%sysfunc(compress( &list , '-' ))",
        "%sysfunc(compress(&list, '-'))",
    ],
)
def test_blanks_round_compress_arguments_draw_with_a_gap(call, parse_jobs):
    other = "data mart.other; set raw.s; keep fare; run;\n"
    parsed = parse_jobs({"JOB_A": _listed(call, other)})

    for table, column in (("MART.T1", "FARE"), ("MART.T2", "TAX")):
        assert column_sources(parsed, table, "TOTAL") == {f"RAW.S.{column}"}
    names = {t["id"]: str(t).upper() for t in parsed["tables"]}
    said = {
        table
        for gap in parsed["gaps"]
        if _NOTE in str(gap)
        for table in ("MART.T1", "MART.T2", "MART.OTHER")
        if table.split(".")[1] in names[gap["table_id"]]
    }
    assert said == {"MART.T1", "MART.T2"}


@pytest.mark.parametrize(
    "call",
    [
        "%sysfunc(compress(&list,'-'))",
        "%sysfunc(compress( &list ,'-'))",
    ],
)
def test_one_reading_of_compress_gives_no_gap(call, parse_jobs):
    parsed = parse_jobs({"JOB_A": _listed(call)})

    assert column_sources(parsed, "MART.T2", "TOTAL") == {"RAW.S.TAX"}
    assert not _noted(parsed)


@pytest.mark.parametrize(
    "step",
    [
        "data mart.u; set raw.s; where &v > 0; keep fare; run;\n",
        "data _null_; set raw.s; where &v > 0; run;\n",
        "%inner(&v)\n",
    ],
)
def test_a_step_the_list_reaches_keeps_the_gap(step, parse_jobs):
    sas = (
        "%macro inner(x); data mart.u; set raw.s; y = &x; run; %mend;\n"
        + _listed(
            "%sysfunc(compress( &list , '-' ))",
            "%let v = %scan(&names, 1);\n" + step,
        )
    )

    assert _noted(parse_jobs({"JOB_A": sas}))


def test_sas_trace_shows_the_gap(parse_jobs, tmp_path):
    parse_jobs({"JOB_A": _listed("%sysfunc(compress( &list , '-' ))")})
    out = tmp_path / "t.xlsx"
    args = ["--provenance", str(tmp_path / "p.json"), "--output", str(out)]

    result = CliRunner().invoke(sas_trace, [*args, "--column", _TRACED])

    assert result.exit_code == 0, result.output
    cells = [
        str(cell)
        for sheet in load_workbook(out)
        for row in sheet.values
        for cell in row
    ]
    assert any(_NOTE in cell for cell in cells)
    assert any("RAW.S" in cell.upper() for cell in cells)


def test_sas_dbt_still_refuses_the_blanks():
    reasons = stub_reasons(
        "%let y = %sysfunc(compress( a - b , '-' ));\n"
        "data mi.a; set ods.t; run;"
    )

    assert any("compress" in r for r in reasons), reasons


_SPACED = "%sysfunc(compress( fare - tax , '-' ))"
_TIGHT = "%sysfunc(compress(fare - tax,'-'))"
_PICK = "%if %scan(&names,2)=tax %then %let c=tax; %else %let c=fare;\n"
_STEP = "data mart.t; set raw.s; total={}; keep total; run;\n"


def _inside(body: str) -> str:
    return f"%macro m;\n{body}%mend;\n%m\n"


# each takes the call that makes the list
_WAYS = {
    "parameter default": lambda n: (
        f"%macro inner(x={n});\n%let y=%scan(&x,2);\n"
        + _STEP.format("&y")
        + "%mend;\n%inner()\n"
    ),
    "condition of %if": lambda n: _inside(
        f"%let names={n};\n{_PICK}" + _STEP.format("&c")
    ),
    "select into": lambda n: (
        f"%let names={n};\n"
        'proc sql noprint; select "%scan(&names,2)" into :v from raw.s; '
        "quit;\n" + _STEP.format("&v")
    ),
    "branch of %if": lambda n: _inside(
        f"%let names={n};\n%if %scan(&names,2)=tax %then %do;\n"
        + _STEP.format("tax")
        + "%end; %else %do;\n"
        + _STEP.format("fare")
        + "%end;\n"
    ),
    "branch of %if ne": lambda n: _inside(
        f"%let names={n};\n%if &names ne fare %then %do;\n"
        + _STEP.format("tax")
        + "%end;\n"
    ),
}


def _decided(parse_jobs, way: str, call: str, tail: str = "") -> dict:
    sas = "libname raw '/r'; libname mart '/m';\n" + _WAYS[way](call)
    parsed = parse_jobs({"JOB_A": sas + tail})
    assert column_sources(parsed, "MART.T", "TOTAL") == {"RAW.S.TAX"}
    return parsed


@pytest.mark.parametrize("way", ["parameter default", "select into"])
def test_what_an_unconfirmed_reading_decides_keeps_the_gap(way, parse_jobs):
    assert _noted(_decided(parse_jobs, way, _SPACED))


@pytest.mark.parametrize("way", _WAYS)
def test_what_one_reading_decides_has_no_gap(way, parse_jobs):
    assert not _noted(_decided(parse_jobs, way, _TIGHT))


_UNDECIDED = {
    "a %let not run": "%if %scan(&n,2) ne tax %then %let c=zz;\n",
    "a name made of a name": (
        "%let to=c;\n%if %scan(&n,2) ne tax %then %let &to=zz;\n"
    ),
    "a macro not called": (
        "%let w=other;\n%if %scan(&n,2) ne tax %then %do;\n%&w\n%end;\n"
    ),
    "a file not read": (
        "%if %scan(&n,2) ne tax %then %do;\n%include 'x.sas';\n%end;\n"
    ),
}


@pytest.mark.parametrize("way", _UNDECIDED)
def test_a_choice_on_an_unconfirmed_reading_is_not_made(way, parse_jobs):
    body = f"%let n={_SPACED};\n%let c=fare;\n" + _UNDECIDED[way]
    sas = "%macro other;\n%let c=zz;\n%mend;\n" + _inside(
        body + _STEP.format("&c")
    )

    assert parse_jobs({"JOB_A": "libname raw '/r';\n" + sas})["gaps"]


def test_both_branches_of_such_a_choice_are_drawn(parse_jobs):
    sas = _WAYS["branch of %if"](_SPACED)

    parsed = parse_jobs({"JOB_A": "libname raw '/r';\n" + sas})

    sources = column_sources(parsed, "MART.T", "TOTAL")
    assert sources == {"RAW.S.FARE", "RAW.S.TAX"}


def test_the_number_of_a_pass_is_sure(parse_jobs):
    sas = _inside(
        f"%let n={_SPACED};\n%do i=1 %to %sysfunc(countw(&n));\n"
        "%if &i=2 %then %do;\n" + _STEP.format("%scan(&n,&i)") + "%end;\n"
        "%end;\n"
    )

    parsed = parse_jobs({"JOB_A": "libname raw '/r';\n" + sas})

    assert column_sources(parsed, "MART.T", "TOTAL") == {"RAW.S.TAX"}
    assert _noted(parsed)


def test_a_return_on_an_unconfirmed_reading_keeps_the_table(parse_jobs):
    body = f"%let n={_SPACED};\n%if %scan(&n,2)=tax %then %return;\n"
    sas = _inside(body + _STEP.format("fare"))

    parsed = parse_jobs({"JOB_A": "libname raw '/r';\n" + sas})

    assert column_sources(parsed, "MART.T", "TOTAL") == {"RAW.S.FARE"}


def test_a_name_set_after_an_undecided_return_is_not_followed(parse_jobs):
    body = (
        f"%let n={_SPACED};\n%if %scan(&n,2)=tax %then %return;\n"
        "%global g;\n%let g=tax;\n"
    )
    sas = "%let g=fare;\n" + _inside(body) + _STEP.format("&g")

    parsed = parse_jobs({"JOB_A": "libname raw '/r';\n" + sas})

    assert parsed["gaps"]
    assert not column_sources(parsed, "MART.T", "TOTAL")
