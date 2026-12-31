"""An unknown macro text that may be a whole condition, or that stands behind
a column, is told; one that is only a value compared is not."""

import pytest

from tests.test_parser.conftest import column_sources

_HOPS = {"ROUTE": {"SRC.TRIPS.ROUTE"}, "FARE": {"SRC.TRIPS.FARE"}}


def _parsed(parse_jobs, items: str, rest: str) -> dict:
    code = (
        "proc sql;\n"
        f"   create table MART.FARES as select {items}\n"
        f"   from SRC.TRIPS {rest};\n"
        "quit;\n"
    )
    return parse_jobs({"JOB_A": code})


def _hops(parsed: dict) -> dict[str, set[str]]:
    return {c: column_sources(parsed, "MART.FARES", c) for c in _HOPS}


def _told(parsed: dict) -> bool:
    return "%sysget" in str(parsed.get("gaps", []))


@pytest.mark.parametrize(
    ("items", "rest"),
    [
        ("route, fare %sysget(x)", ""),
        ("route %sysget(x), fare", ""),
        ("route, fare label='q' %sysget(x)", ""),
        ("route, sum(fare) as fare %sysget(x)", ""),
        ("route, fare", "where %sysget(x)"),
        ("route, fare", "where (%sysget(x))"),
        ("route, fare", "where not %sysget(x)"),
        ("route, fare", "where %sysget(x) and depot = 1"),
        ("route, fare", "where depot = 1 and (fare = 2 or %sysget(x))"),
        ("route, fare", "where fare between 1 and 2 and %sysget(x)"),
        ("route, fare", "having %sysget(x)"),
        ("route, fare", "where %sysget(x) %sysget(y)"),
        (
            "t.route, t.fare",
            "as t join SRC.D as d on %sysget(x) where t.fare > 0",
        ),
    ],
)
def test_a_text_that_may_name_a_column_is_told(parse_jobs, items, rest):
    parsed = _parsed(parse_jobs, items, rest)
    assert _told(parsed)
    assert _hops(parsed) == _HOPS


@pytest.mark.parametrize(
    ("items", "rest"),
    [
        ("route, fare label=%sysget(x)", ""),
        ("route, fare", "where fare > %sysget(x)"),
        ("route, fare", "where fare = (%sysget(x))"),
        ("route, fare", "where depot in (%sysget(x))"),
        ("route, fare", "where depot = route || %sysget(x)"),
        ("route, fare", "where fare between %sysget(x) and %sysget(y)"),
    ],
)
def test_a_value_compared_or_a_label_is_not(parse_jobs, items, rest):
    parsed = _parsed(parse_jobs, items, rest)
    assert not _told(parsed)
    assert _hops(parsed) == _HOPS


@pytest.mark.parametrize(
    ("condition", "told"),
    [
        ("where %sysget(x);", True),
        ("if %sysget(x);", True),
        ("if %sysget(x) then output;", True),
        ("where fare = %sysget(x);", False),
        ("if fare = %sysget(x) then delete;", False),
    ],
)
def test_a_data_step_is_read_the_same_way(parse_jobs, condition, told):
    code = (
        "data MART.FARES;\n   set SRC.TRIPS(keep=route fare);\n"
        f"   {condition}\nrun;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert _told(parsed) is told
    assert _hops(parsed) == _HOPS


def _sorted_under_if(parse_jobs, step: str, read: str = "eq") -> dict:
    code = (
        "data eq; set t; r = 1; run;\n"
        "%macro m;\n"
        "    %if &mode = full %then %do;\n"
        f"        {step}\n"
        "    %end;\n"
        "%mend;\n"
        "%m\n"
        f"data z; set {read}; keep p q; run;\n"
    )
    return parse_jobs({"JOB_A": code})


def _from_t(parsed: dict) -> list[bool]:
    """Whether the hops behind each column of z lead back to t."""

    def reaches(table: str, column: str, seen: set) -> bool:
        if table.upper() == "WORK.T":
            return True
        seen.add((table, column))
        return any(
            reaches(*source.rsplit(".", 1), seen)
            for source in column_sources(parsed, table, column.upper())
            if tuple(source.rsplit(".", 1)) not in seen
        )

    return [reaches("WORK.Z", c, set()) for c in ("P", "Q")]


@pytest.mark.parametrize(
    "step",
    [
        "proc sort data=eq; by k; run;",
        "proc sort data = eq nodupkey; by k; run;",
        "proc sort data=work.eq force; by descending k; where k > 0; run;",
    ],
)
def test_a_sort_in_place_under_an_unknown_if_cuts_no_column(parse_jobs, step):
    parsed = _sorted_under_if(parse_jobs, step)
    assert _from_t(parsed) == [True, True]
    assert "condition &mode = full" in str(parsed["gaps"])


@pytest.mark.parametrize(
    ("step", "read"),
    [
        ("proc sort data=eq out=s; by k; run;", "s"),
        ("proc sort data=eq(keep=k p) ; by k; run;", "eq"),
        ("proc sort data=eq(drop=q); by k; run;", "eq"),
        ("proc sort data=eq(rename=(q=p)); by k; run;", "eq"),
        ("proc sort data=eq &opts; by k; run;", "eq"),
        ("proc sort data=eq dupout=d nodupkey; by k; run;", "eq"),
        ("proc transpose data=eq out=eq; by k; var p q; run;", "eq"),
    ],
)
def test_another_step_under_an_unknown_if_still_cuts(parse_jobs, step, read):
    parsed = _sorted_under_if(parse_jobs, step, read)
    assert _from_t(parsed) == [False, False]
    assert parsed["gaps"]
