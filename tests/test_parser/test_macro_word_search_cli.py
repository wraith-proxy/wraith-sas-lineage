"""`%index`, `indexw` and `findw` decide a `%if` as SAS does, and a `%if`
that cannot be decided costs only the columns it may change."""

import pytest

from sas_lineage.translator.program import read_program
from sas_lineage.translator.steps import Stub
from tests.test_parser.conftest import column_sources
from tests.test_sas_dbt.conftest import run_sas_dbt


def _job(body: str, by: str = "day") -> str:
    return (
        "%macro level(by);\n"
        "  data mart.t;\n"
        "    set src.trips(keep=route fare depot);\n"
        f"{body}"
        "  run;\n"
        "%mend;\n"
        f"%level({by})\n"
    )


def _of(parsed: dict, column: str) -> set[str]:
    return column_sources(parsed, "MART.T", column)


def _gapped(parsed: dict) -> set[str]:
    """The columns of MART.T that have a Gap."""
    names = {c["id"]: c["name"].upper() for c in parsed["columns"]}
    return {
        names[g["column_id"]]
        for g in parsed["gaps"]
        if g.get("column_id") in names
    }


@pytest.mark.parametrize(
    "test",
    [
        "%index(day route,route) = 5",
        "%index(day,route) = 0",
        "%index(Route,route) = 0",
        "%sysfunc(indexw(day route, route)) = 5",
        "%sysfunc(indexw(daytime, day)) = 0",
        "%sysfunc(indexw(day-route, route)) = 0",
        "%sysfunc(indexw(Route, route)) = 0",
        "%sysfunc(findw(day-route, route)) = 5",
        "%sysfunc(findw(day.route route, route)) = 5",
        "%sysfunc(findw(daytime, day)) = 0",
    ],
)
def test_a_word_search_is_worked_out(parse_jobs, test):
    body = (
        f"%if {test} %then %do; x = fare; %end;\n%else %do; x = depot; %end;\n"
    )
    parsed = parse_jobs({"JOB_A": _job(body)})
    assert _of(parsed, "X") == {"SRC.TRIPS.FARE"}


def test_a_word_search_in_a_loop_over_a_list(parse_jobs):
    body = (
        "%let cols = route fare;\n"
        "%do i = 1 %to 2;\n"
        "  %let col = %scan(&cols, &i);\n"
        "  %if %sysfunc(indexw(&by, %scan(&cols, &i))) = 0 %then %do;\n"
        "    no_&col = depot;\n"
        "  %end;\n"
        "  %if %index(&by,&col) > 0 %then %do; by_&col = &col; %end;\n"
        "%end;\n"
    )
    parsed = parse_jobs({"JOB_A": _job(body, by="route")})
    assert _of(parsed, "NO_FARE") == {"SRC.TRIPS.DEPOT"}
    assert _of(parsed, "BY_ROUTE") == {"SRC.TRIPS.ROUTE"}
    names = {c["name"].upper() for c in parsed["columns"]}
    assert not names & {"NO_ROUTE", "BY_FARE"}


_NOT_WORKED = "%sysfunc(verify(&by, route)) = 0"


@pytest.mark.parametrize(
    "body",
    [
        f"%if {_NOT_WORKED} %then %do; route = '*'; %end;\n",
        f"%if {_NOT_WORKED} %then route = '*';;\n",
        f"%if {_NOT_WORKED} %then %do; %end;\n"
        "%else %do; if fare > 0 then do; route = '*'; end; %end;\n",
    ],
)
def test_a_test_not_worked_out_costs_what_it_may_change(parse_jobs, body):
    parsed = parse_jobs({"JOB_A": _job(body)})
    assert _of(parsed, "FARE") == {"SRC.TRIPS.FARE"}
    assert _of(parsed, "DEPOT") == {"SRC.TRIPS.DEPOT"}
    assert _of(parsed, "ROUTE") == set()
    assert _gapped(parsed) == {"ROUTE"}


def test_what_reads_a_column_the_if_may_change_is_in_doubt(parse_jobs):
    body = (
        f"%if {_NOT_WORKED} %then %do; route = depot; %end;\n"
        "both = route || fare;\n"
    )
    parsed = parse_jobs({"JOB_A": _job(body)})
    assert _of(parsed, "BOTH") == set()
    assert _gapped(parsed) == {"ROUTE", "BOTH"}


@pytest.mark.parametrize(
    "branch",
    [
        "set src.other;",
        "keep route;",
        "drop fare;",
        "%other_step",
        "do; route = '*';",
        "length route $ 8;",
        "call missing(fare);",
    ],
)
def test_a_branch_that_may_change_anything_costs_the_step(parse_jobs, branch):
    body = f"%if {_NOT_WORKED} %then %do; {branch} %end;\n"
    parsed = parse_jobs({"JOB_A": _job(body)})
    assert _of(parsed, "FARE") == set()


def test_sas_dbt_still_stubs_a_step_it_cannot_decide():
    body = f"%if {_NOT_WORKED} %then %do; route = '*'; %end;\n"
    program = read_program("job.sas", _job(body))
    assert [type(step) for step in program.steps] == [Stub]


@pytest.mark.parametrize(
    "statement",
    [
        f"keep route fare %if {_NOT_WORKED} %then depot;;",
        "keep route %if &by ne %sysfunc(verify(&by, abc)) %then fare;;",
        f"set src.other(keep=q) %if {_NOT_WORKED} %then src.more;;",
        f"set %if {_NOT_WORKED} %then src.other(keep=q); %else src.more;;",
        f"%if {_NOT_WORKED} %then %do; keep = fare %end;;",
        f"%if {_NOT_WORKED} %then %do; %end; drop fare %else depot;;",
        "data_a = fare %other_step;",
    ],
)
def test_macro_code_inside_a_statement_costs_the_step(parse_jobs, statement):
    parsed = parse_jobs({"JOB_A": _job(f"{statement}\n")})
    assert _of(parsed, "FARE") == set()
    names = {c["name"].upper() for c in parsed["columns"]}
    assert not names & {"0", "NE", "Q", "KEEP"}


@pytest.mark.parametrize(
    "test",
    [
        "%index(&list,day) > 0",
        "%sysfunc(indexw(&list, day)) > 0",
        "%sysfunc(findw(&list, day)) > 0",
    ],
)
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_a_line_break_in_a_searched_value_is_a_blank(
    parse_jobs, test, newline
):
    body = (
        f"%let list=route{newline}day{newline}depot;\n"
        f"%if {test} %then %do; x = fare; %end;\n"
        "%else %do; x = depot; %end;\n"
    )
    parsed = parse_jobs({"JOB_A": _job(body)})
    assert _of(parsed, "X") == {"SRC.TRIPS.FARE"}


def test_a_searched_argument_may_run_over_lines(parse_jobs):
    source = _job(
        "%if %sysfunc(indexw(&by, day)) > 0 %then %do; x = fare; %end;\n"
        "%else %do; x = depot; %end;\n",
        by="route\nday",
    )
    parsed = parse_jobs({"JOB_A": source})
    assert _of(parsed, "X") == {"SRC.TRIPS.FARE"}


@pytest.mark.parametrize(
    "test",
    [
        "%index(&list,day) > 0",
        "%sysfunc(indexw(&list, day)) > 0",
        "%sysfunc(findw(&list, day)) > 0",
    ],
)
@pytest.mark.parametrize("value", ["route /* day */", "route\tday"])
def test_a_value_with_a_comment_or_tab_is_not_searched(
    parse_jobs, test, value
):
    body = (
        f"%let list={value};\n"
        f"%if {test} %then %do; x = fare; %end;\n"
        "%else %do; x = depot; %end;\n"
    )
    parsed = parse_jobs({"JOB_A": _job(body)})
    assert _of(parsed, "X") == set()
    assert "X" in _gapped(parsed)
    assert _of(parsed, "FARE") == {"SRC.TRIPS.FARE"}


def _pick(position: str, end: int = 3, word: str = "&t.g") -> str:
    return (
        "libname l 'x';\n"
        "%let v=x-y-p-q;\n"
        "%macro m;\n"
        "  data t; set l.src; keep yg qg a; run;\n"
        f"  %do j=1 %to {end} %by 2;\n"
        f"    %let t={position};\n"
        "    proc summary data=t nway;\n"
        f"      class {word};\n"
        "      var a;\n"
        "      output out=s&j sum=total;\n"
        "    run;\n"
        "  %end;\n"
        "%mend;\n"
        "%m;\n"
    )


def _made(parsed: dict, table: str) -> set[str]:
    of = {t["id"]: f"{t['libref']}.{t['name']}" for t in parsed["tables"]}
    cols = parsed["columns"]
    return {c["name"].upper() for c in cols if of[c["table_id"]] == table}


def _refused(parsed: dict) -> int:
    return sum(g["reason"] == "step_not_read" for g in parsed["gaps"])


@pytest.mark.parametrize(
    "position",
    [
        "%scan(&v,&j + 1,-)",
        "%scan(&v, (&j+1)*1, -)",
        "%qscan(&v,&j + 1,-)",
    ],
)
def test_a_scan_position_written_as_a_sum(parse_jobs, position):
    parsed = parse_jobs({"JOB_A": _pick(position)})
    assert column_sources(parsed, "WORK.S1", "YG") == {
        "L.SRC.YG",
        "WORK.T.YG",
    }
    assert column_sources(parsed, "WORK.S3", "QG") == {
        "L.SRC.QG",
        "WORK.T.QG",
    }
    assert column_sources(parsed, "WORK.S3", "TOTAL") == {
        "L.SRC.A",
        "WORK.T.A",
    }
    assert _refused(parsed) == 0


@pytest.mark.parametrize(
    "position",
    ["&j + 0.5", "&j + k", "&j + &unknown", "&j - &j", "&j - 9", "&j + 9"],
)
def test_a_position_that_is_not_known_keeps_its_gap(parse_jobs, position):
    parsed = parse_jobs({"JOB_A": _pick(f"%scan(&v,{position},-)")})
    assert _refused(parsed)
    assert not {"XG", "YG", "PG", "QG"} & _made(parsed, "WORK.S1")


def test_a_sum_past_the_last_word_keeps_its_gap(parse_jobs):
    parsed = parse_jobs({"JOB_A": _pick("%scan(&v,&j + 1,-)", end=5)})
    assert column_sources(parsed, "WORK.S3", "QG") == {
        "L.SRC.QG",
        "WORK.T.QG",
    }
    assert not {"XG", "YG", "PG", "QG"} & _made(parsed, "WORK.S5")
    assert _refused(parsed)


def test_a_substr_position_written_as_a_sum(parse_jobs):
    position = "%substr(ygqg,&j + 0,&j - &j + 2)"
    parsed = parse_jobs({"JOB_A": _pick(position, word="&t")})
    assert column_sources(parsed, "WORK.S1", "YG") == {
        "L.SRC.YG",
        "WORK.T.YG",
    }
    assert column_sources(parsed, "WORK.S3", "QG") == {
        "L.SRC.QG",
        "WORK.T.QG",
    }


@pytest.mark.parametrize("position, read", [("2", True), ("1 + 1", False)])
def test_sas_dbt_takes_no_sum_as_a_position(tmp_path, position, read):
    program = (
        "%macro m;\n"
        f"  %if %scan(a-b-c,{position},-)=b %then %do;\n"
        "    data mart.t; set src.trips; run;\n"
        "  %end;\n"
        "%mend;\n"
        "%m\n"
    )
    result, _ = run_sas_dbt({"job.sas": program}, tmp_path)
    assert ("0 in 0 Stubs" in result.output) is read, result.output
