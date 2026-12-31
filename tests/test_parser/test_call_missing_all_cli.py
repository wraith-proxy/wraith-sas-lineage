"""`call missing(of _all_)` sets every variable the step has there."""

import pytest

_HEAD = "libname w '/x';\n"
_IN = "set w.in(keep=x y); "
_CALL = "call missing(of _all_); "


def _read(parse_jobs, body: str, after: str = ""):
    code = f"{_HEAD}data w.out; {body} run;\n{after}"
    parsed = parse_jobs({"JOB_A": code})
    tables = {t["id"]: t["name"].lower() for t in parsed["tables"]}
    names = {
        c["id"]: f"{tables[c['table_id']]}.{c['name'].lower()}"
        for c in parsed["columns"]
    }
    hops = {
        (names[h["source_column_id"]], names[h["mart_column_id"]])
        for h in parsed["lineage_chain"]
    }
    return hops, "\n".join(g["context"] for g in parsed["gaps"])


@pytest.mark.parametrize(
    "body, hops",
    [
        # SAS: x is missing by the time n takes it
        (_IN + "CALL MISSING( OF _ALL_ ); n=x;", set()),
        (_IN + "call /* x */ missing(of /* y */ _all_); ", set()),
        ("%let v=_all_; " + _IN + "call missing(of &v); ", set()),
        (_IN + "n=y; " + _CALL, set()),
        ("set w.in(rename=(x=a) keep=x); n=1; " + _CALL + "m=a;", set()),
        (
            _CALL + "set w.in(keep=x); n=x;",
            {("in.x", "out.x"), ("in.x", "out.n")},
        ),
    ],
)
def test_the_variables_there_are_set_missing(parse_jobs, body, hops):
    found, gaps = _read(parse_jobs, body)
    assert found == hops
    assert "could not be read" not in gaps


def test_under_a_condition_the_values_may_stay(parse_jobs):
    found, gaps = _read(parse_jobs, _IN + "if y=1 then " + _CALL + "n=x;")
    assert {("in.x", "out.x"), ("in.x", "out.n"), ("in.y", "out.y")} <= found
    assert "could not be read" not in gaps


def test_a_later_step_reads_the_missing_column(parse_jobs):
    later = "data w.last; set w.out; m=x; run;\n"
    found, gaps = _read(parse_jobs, _IN + _CALL, later)
    assert not {h for h in found if h[0].startswith("in.")}
    assert "could not be read" not in gaps


@pytest.mark.parametrize(
    "body",
    [
        "set w.in; " + _CALL + "n=x;",
        "set w.in w.more(keep=x); " + _CALL,
        "merge w.in w.more(keep=k x); by k; " + _CALL,
    ],
)
def test_an_unlisted_input_is_a_gap(parse_jobs, body):
    _, gaps = _read(parse_jobs, body)
    assert "does not list every variable" in gaps


def test_quoted_text_is_no_call(parse_jobs):
    found, gaps = _read(parse_jobs, _IN + "t='call missing(of _all_);';")
    assert ("in.x", "out.x") in found
    assert "could not be read" not in gaps


def test_a_counter_beside_it_stops_nothing(parse_jobs):
    body = "c + 1; " + _CALL + "set w.in(keep=x); n=x;"
    found, gaps = _read(parse_jobs, body)
    assert ("in.x", "out.n") in found
    assert ("in.x", "out.x") in found
    assert "call missing" not in gaps


def test_a_retain_beside_it_is_a_gap(parse_jobs):
    body = "retain n; " + _CALL + "set w.in(keep=x); n=x;"
    found, gaps = _read(parse_jobs, body)
    assert "beside a retain statement" in gaps
    assert ("in.x", "out.n") not in found
