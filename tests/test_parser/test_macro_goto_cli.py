"""A `%label:` is a statement even where a macro has its name, and what a
`%goto` passes over is never run. Where it goes unsaid, there is a Gap."""

import pytest

from tests.test_parser.conftest import column_sources

_PASSED = "data mart.t; set raw.s(keep=tax); total = tax; run;"
_AFTER = "data mart.u; set raw.v(keep=b); a = b; run;"


def _job(body: str, pre: str = "") -> str:
    return f"{pre}%macro m(to=skip);\n{body}\n%mend;\n%m\n"


def _drawn(parsed, table: str, column: str) -> set:
    if table not in {f"{t['libref']}.{t['name']}" for t in parsed["tables"]}:
        return set()
    return column_sources(parsed, table, column)


def test_a_label_named_as_a_macro_keeps_its_step(parse_jobs):
    body = f"  %goto done;\n  %done:\n  {_PASSED}"
    job = "%macro done; %mend;\n" + _job(body)
    parsed = parse_jobs({"JOB_A": job})
    assert column_sources(parsed, "MART.T", "TOTAL") == {"RAW.S.TAX"}
    assert not parsed["gaps"]


@pytest.mark.parametrize(
    ("pre", "goto"),
    [
        ("", "%goto skip;"),
        ("", "%GOTO SKIP /* over; %skip: */;"),
        ("", "%goto &to;"),
        ("%let w = skip;\n", "%goto &w;"),
        ("", "%if 1 %then %goto skip;"),
        ("", "%if 0 %then %put x; %else %goto skip;"),
        ("", "%if 1 %then %do; %goto skip; %end;"),
        ("", "%do i = 1 %to 2; %goto skip; %end;"),
        ("", "%put '%skip:';\n  %goto skip;"),
    ],
)
def test_what_a_goto_passes_is_not_drawn(parse_jobs, pre, goto):
    job = _job(f"  {goto}\n  {_PASSED}\n  %Skip:\n  {_AFTER}", pre)
    parsed = parse_jobs({"JOB_A": job})
    assert not _drawn(parsed, "MART.T", "TOTAL")
    assert column_sources(parsed, "MART.U", "A") == {"RAW.V.B"}
    assert not parsed["gaps"]


def test_a_goto_not_taken_passes_nothing(parse_jobs):
    body = f"  %if 0 %then %goto skip;\n  {_PASSED}\n  %skip:\n  {_AFTER}"
    parsed = parse_jobs({"JOB_A": _job(body)})
    assert column_sources(parsed, "MART.T", "TOTAL") == {"RAW.S.TAX"}
    assert column_sources(parsed, "MART.U", "A") == {"RAW.V.B"}


@pytest.mark.parametrize(
    "body",
    [
        f"%goto &nowhere;\n{_PASSED}\n%skip:",
        f"%if 1 %then %goto &nowhere;\n{_PASSED}\n%skip:",
        f"%goto absent;\n{_PASSED}",
        f"%goto skip;\n%if 1 %then %do;\n%skip:\n{_PASSED}\n%end;",
    ],
)
def test_a_goto_with_no_known_target_leaves_a_gap(parse_jobs, body):
    job = _job(body) + "data mart.w; set mart.t; run;\n"
    parsed = parse_jobs({"JOB_A": job})
    assert parsed["gaps"]


@pytest.mark.parametrize(
    "body",
    [
        f"  %goto init;\n  %main: {_PASSED}\n  %return;\n  %init: %goto main;",
        f"  %if &sysparm = 1 %then %goto far;\n  %goto near;\n"
        f"  %near: {_AFTER}\n  %return;\n  %far: {_PASSED}",
    ],
)
def test_a_step_a_jump_may_run_is_drawn_or_has_a_gap(parse_jobs, body):
    parsed = parse_jobs({"JOB_A": _job(body)})
    drawn = _drawn(parsed, "MART.T", "TOTAL") == {"RAW.S.TAX"}
    names = {t["id"]: f"{t['libref']}.{t['name']}" for t in parsed["tables"]}
    assert drawn or "MART.T" in {
        names.get(g["table_id"]) for g in parsed["gaps"]
    }
