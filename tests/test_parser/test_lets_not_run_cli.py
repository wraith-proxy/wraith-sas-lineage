"""A `%let` that does not run, or may not, sets no value."""

import pytest

# What makes a job DI Studio's: a step header.
_HEADER = "/*===*\n * Step:      Work it out      *\n *===*/\n"
_SET = "%let k = amt;\n"
_MACRO = "%macro m;\n   %let k = other;\n%mend;\n"


def _job(lets: str) -> str:
    return (
        f"{_HEADER}{lets}data MART.OUT;\n"
        "   set SRC.ONE;\n"
        "   z = &k;\n"
        "   keep z;\n"
        "run;\n"
    )


def _sources(parsed: dict) -> set[str]:
    names = {c["id"]: c["name"].upper() for c in parsed["columns"]}
    return {names[h["source_column_id"]] for h in parsed["lineage_chain"]}


@pytest.mark.parametrize(
    ("lets", "expected"),
    [
        # A macro nothing calls sets nothing.
        (_SET + _MACRO, {"AMT"}),
        # A called one sets it where it is called.
        (_MACRO + _SET + "%m;\n", {"OTHER"}),
        (_SET + "%if 0 %then %let k = other;\n", {"AMT"}),
        (_SET + "%if 1 = 2 %then %do;\n%let k = other;\n%end;\n", {"AMT"}),
        (
            "%if 0 %then %do;\n%let k = other;\n%end;\n"
            "%else %do;\n%let k = amt;\n%end;\n",
            {"AMT"},
        ),
    ],
)
def test_only_a_let_that_runs_sets_a_value(parse_jobs, lets, expected):
    assert _sources(parse_jobs({"JOB_A": _job(lets)})) == expected


@pytest.mark.parametrize(
    "lets",
    [
        _MACRO,
        "%let k = amt;\n%if &unknown = 1 %then %let k = other;\n",
        # which %if of the chain runs is the first one's to say
        "%if &unknown = 1 %then %let k = amt;\n"
        "%else %if 1 %then %let k = other;\n",
        "%if &unknown = 1 %then %let k = amt;\n"
        "%else %if 0 %then %do; %end;\n"
        "%else %let k = other;\n",
        "%macro m(p);\n%let k = &p;\n%mend;\n%m(amt);\n",
    ],
)
def test_a_value_that_cannot_be_told_is_a_gap(parse_jobs, lets):
    parsed = parse_jobs({"JOB_A": _job(lets)})
    assert _sources(parsed) == set()
    assert "k" in " ".join(
        f["context"].lower()
        for f in parsed["flags"]
        if f["reason"] == "macro_unresolved"
    )


def test_a_password_a_let_that_does_not_run_sets_is_still_known(parse_jobs):
    # Invented, and built so that detect-secrets does not read it as real.
    secret = "Zq4" + "NotRealExample"
    lets = f"%let dbpass = {secret};\n"
    code = _job(f"%macro m;\n{lets}%mend;\n%let k = amt;\n").replace(
        "z = &k;", f'z = &k;\n   y = "{secret}";'
    )
    parsed = parse_jobs({"JOB_A": code.replace("keep z;", "keep z y;")})
    assert secret not in str(parsed)
