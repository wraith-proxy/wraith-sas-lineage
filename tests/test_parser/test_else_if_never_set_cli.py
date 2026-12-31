"""`%if &zz = 1` with ZZ never set, then `%else`: which branch ran is not
known, as ZZ may be set outside the program, so no hop is drawn."""

import pytest

_STEP = "data MART.OUT; set SRC.&k(keep=x); run;"
_IF = "%if &zz=1 %then %do; %end; "


def _parsed(parse_jobs, code: str) -> dict:
    return parse_jobs({"JOB_A": code})


@pytest.mark.parametrize(
    "code",
    [
        f"%let k=a;\n{_IF}%else %if 1 %then %let k=b;\n{_STEP}\n",
        f"%let k=a;\n{_IF}%else %do; %let k=b; %end;\n{_STEP}\n",
        f"%let k=a;\n{_IF}%else %if 0 %then %do; %end; %else %let k=b;\n"
        f"{_STEP}\n",
        "%let k=a;\n%if %length(&zz) %then %do; %end; "
        f"%else %if 1 %then %let k=b;\n{_STEP}\n",
        f"%macro m;\n%let k=a;\n{_IF}%else %if 1 %then %let k=b;\n{_STEP}\n"
        "%mend;\n%m\n",
        f"%let k=a;\n{_IF}%else %if 1 %then %let k=b;\n"
        "proc sql;\ncreate table MART.OUT as select x from SRC.&k;\nquit;\n",
        f"%let k=a;\n{_IF}%else %if 1 %then %let k=b;\n"
        "proc sort data=SRC.&k(keep=x) out=MART.OUT; by x; run;\n",
    ],
)
def test_no_hop_and_a_gap(parse_jobs, code):
    parsed = _parsed(parse_jobs, code)
    assert parsed["lineage_chain"] == []
    assert "not known" in str(parsed["gaps"])


def test_a_condition_that_is_set_still_picks_the_branch(parse_jobs):
    code = (
        f"%let zz=2;\n%let k=a;\n{_IF}%else %if 1 %then %let k=b;\n{_STEP}\n"
    )
    parsed = _parsed(parse_jobs, code)
    tables = {t["id"]: t["name"].upper() for t in parsed["tables"]}
    of = {c["id"]: tables[c["table_id"]] for c in parsed["columns"]}
    found = {of[h["source_column_id"]] for h in parsed["lineage_chain"]}
    assert found == {"B"}
