"""%eval, %sysevalf and %sysfunc of a value only the data says."""

import pytest

_FROM = (
    "libname raw '/d/raw';\nlibname mart '/d/mart';\n"
    "data work.pct; set raw.s(keep=p99); run;\n"
    "data _null_; set work.pct; call symput('cutoff', p99); run;\n"
)
_CALLS = ["%sysevalf(&cutoff)", "%eval(&cutoff + 1)", "%sysfunc(abs(&cutoff))"]


def _gap_columns(parsed: dict) -> str:
    return "\n".join(g["context"] for g in parsed["gaps"])


@pytest.mark.parametrize("call", _CALLS)
@pytest.mark.parametrize(
    "step",
    [
        "data mart.t; set raw.f(keep=a); s1 = {}; run;\n",
        "proc sql; create table mart.t as select a, {} as s1 from raw.f;"
        " quit;\n",
    ],
    ids=["data", "sql"],
)
def test_the_call_leaves_a_gap(parse_jobs, step, call):
    parsed = parse_jobs({"JOB_A": _FROM + step.format(call)})
    assert "&cutoff" in _gap_columns(parsed)
    gapped = {g["column_id"] for g in parsed["gaps"]}
    assert [
        c for c in parsed["columns"] if c["id"] in gapped and c["name"] == "s1"
    ]


@pytest.mark.parametrize(
    "before",
    ["", "proc sql; select p99 into :cutoff from raw.s; quit;\n"],
    ids=["unset", "into"],
)
def test_other_values_the_code_does_not_say(parse_jobs, before):
    step = "data mart.t; set raw.f(keep=a); s1 = %sysevalf(&cutoff); run;\n"
    libs = "libname raw '/d/raw';\nlibname mart '/d/mart';\n"
    parsed = parse_jobs({"JOB_A": libs + before + step})
    assert "&cutoff" in _gap_columns(parsed)
