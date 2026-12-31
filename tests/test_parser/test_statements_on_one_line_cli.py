"""SAS reads statements and not lines: what shares a line with a macro that
is not supplied is read as if it stood on a line of its own."""

import pytest

from tests.test_parser.conftest import column_sources

_CASES = {
    "a step after the call": [
        "%setup;",
        "data mart.a; set src.trips(keep=fare); run;",
    ],
    "a rename after the call": [
        "data mart.a; set src.trips(keep=fare); run;",
        "%setup;",
        "proc datasets lib=mart; change a=b; quit;",
    ],
    "a step before the call and one after": [
        "data mart.a; set src.trips(keep=fare); run;",
        "%setup;",
        "data mart.c; set mart.a; run;",
    ],
    "a comment before the call": [
        "data mart.a; set src.trips(keep=fare); run; /* why */",
        "%setup;",
    ],
    "a statement of the step": [
        "data mart.a; set src.trips(keep=fare);",
        "%setup;",
        "cost = fare; run;",
    ],
    "a statement of PROC SQL": [
        "proc sql;",
        "%setup;",
        "create table mart.a as select fare from src.trips; quit;",
    ],
    "a condition not worked out": [
        "%if &kind = 1 %then %do; data mart.g; set src.g; run; %end;",
        "data mart.a; set src.trips(keep=fare); run;",
    ],
}


def _found(parsed: dict) -> tuple:
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in parsed["tables"]}
    names = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}"
        for c in parsed["columns"]
    }
    return (
        sorted(tables.values()),
        sorted(names.values()),
        sorted(
            (names[h["source_column_id"]], names[h["mart_column_id"]])
            for h in parsed["lineage_chain"]
        ),
        sorted((g["reason"], g["context"]) for g in parsed["gaps"]),
    )


@pytest.mark.parametrize("pieces", _CASES.values(), ids=_CASES)
def test_one_line_reads_as_several_do(parse_jobs, pieces):
    apart = _found(parse_jobs({"JOB_A": "\n".join(pieces) + "\n"}))
    assert apart[0]
    assert _found(parse_jobs({"JOB_A": " ".join(pieces) + "\n"})) == apart


def test_a_gap_after_a_call_names_the_line_of_the_program(parse_jobs):
    job = "%setup; data mart.a; set src.trips; run;\ndata mart.b; x = 1; run;"
    parsed = parse_jobs({"JOB_A": job})
    lines = [g["location"]["start_line"] for g in parsed["gaps"]]
    assert lines == [1]


@pytest.mark.parametrize("end", [" ", "\n"])
@pytest.mark.parametrize("call", ["%setup", "%setup(1)", "%sysget(x)"])
def test_a_table_made_after_a_call_with_no_semicolon(parse_jobs, call, end):
    made = "create table mart.a as select fare from src.trips;"
    parsed = parse_jobs({"JOB_A": f"proc sql;\n{call}{end}{made}\nquit;\n"})
    assert column_sources(parsed, "MART.A", "FARE") == {"SRC.TRIPS.FARE"}
