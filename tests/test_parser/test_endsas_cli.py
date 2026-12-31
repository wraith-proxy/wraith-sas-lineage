"""ENDSAS ends the job: what is after it is not traced, or has a Gap where
it is not known whether SAS stops. Every program is invented."""

import pytest

from tests.test_parser.test_data_step_forms_cli import columns, of
from tests.test_parser.test_user_program_lineage import parse

A = "data work.a; set r.a(keep=k); run;\n"
B = "data work.b; set r.b(keep=k); run;\n"
HEAD = "libname r '/r';\n" + A


def run(tmp_path, code: str, more: dict | None = None) -> dict:
    return parse(tmp_path, {"j.sas": HEAD + code, **(more or {})})


def doubted(p: dict) -> bool:
    return "ENDSAS may have stopped" in str(p["gaps"])


def traced(p: dict) -> None:
    assert of(p, "work.a") == {"k": {"r.a.k"}}
    assert of(p, "work.b") == {"k": {"r.b.k"}}


@pytest.mark.parametrize("stop", ["endsas;", "ENDSAS ;", "/* over */ endsas;"])
def test_nothing_after_endsas_is_traced(tmp_path, stop):
    p = run(tmp_path, f"{stop}\n{B}")

    assert of(p, "work.a") == {"k": {"r.a.k"}}
    assert of(p, "work.b") == {}
    assert columns(p, "work.b") == set()
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "not_a_stop",
    [
        "%let x = 0; %if &x = 1 %then %do; endsas; %end;",
        "%macro never; endsas; %mend;",
        "/* endsas; */",
        "* endsas;",
        "title 'endsas;';",
        "%let endsas = 1;",
    ],
)
def test_an_endsas_that_does_not_run_changes_nothing(tmp_path, not_a_stop):
    p = run(tmp_path, f"{not_a_stop}\n{B}")

    traced(p)
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "maybe",
    [
        "%let x = 1; %if &x = 1 %then %do; endsas; %end;",
        "%macro m; endsas; %mend; %m;",
        "%if &sysparm = 1 %then %do; endsas; %end;",
        "data _null_; set r.c; if k = 1 then endsas; run;",
        "%include 'stop.sas';",
        'data _null_; call execute("endsas;"); run;',
    ],
)
def test_an_endsas_that_may_run_leaves_a_gap(tmp_path, maybe):
    p = run(tmp_path, f"{maybe}\n{B}", {"stop.sas": "endsas;\n"})

    traced(p)
    assert doubted(p)


MAYBE = "data _null_; set r.c; if k = 1 then endsas; run;"


@pytest.mark.parametrize(
    "code",
    [
        f"{MAYBE} {B}",
        f"%macro job;\n{B}%mend;\n{MAYBE}\n%job;\n",
        f"%macro job;\n{B}%mend;\n%macro all;\n%job;\n%mend;\n"
        f"{MAYBE}\n%all;\n",
        f"%macro job;\n{B}%mend;\n{MAYBE}\n"
        "data _null_; call execute('%job'); run;\n",
        f"{MAYBE}\n%include 'b.sas';\n",
    ],
)
def test_the_order_of_running_says_what_is_after_an_endsas(tmp_path, code):
    p = run(tmp_path, code, {"b.sas": B})

    traced(p)
    assert doubted(p)


def test_a_macro_that_ran_before_the_endsas_is_not_in_doubt(tmp_path):
    p = run(tmp_path, f"%macro job;\n{B}%mend;\n%job;\n{MAYBE}\n")

    traced(p)
    assert not doubted(p)


def test_an_endsas_sent_to_a_server_session_stops_nothing_here(tmp_path):
    p = run(tmp_path, f"signon h;\nrsubmit;\nendsas;\nendrsubmit;\n{B}")

    traced(p)
    assert doubted(p)


@pytest.mark.parametrize("opens", ["datalines4", "cards4", "lines4"])
def test_endsas_in_data_that_ends_at_four_semicolons_is_data(tmp_path, opens):
    p = run(
        tmp_path,
        f"data work.d; input x $; {opens};\na\nendsas;\n;;;;\nrun;\n{B}",
    )

    traced(p)
    assert not doubted(p)


def test_endsas_after_plain_datalines_leaves_a_gap(tmp_path):
    p = run(
        tmp_path, f"data work.d; input x $; datalines;\na\nendsas;\nrun;\n{B}"
    )

    traced(p)
    assert doubted(p)


@pytest.mark.parametrize(
    "unsettled",
    [
        "%macro s; endsas; %mend;\n"
        "%macro go; %if &sysparm = 1 %then %s; %mend;\n%go;",
        "%if &sysparm = 1 %then %do; %include 'stop.sas'; %end;",
        'data _null_; call execute("endsas;"); run;',
    ],
)
def test_a_later_endsas_does_not_settle_an_earlier_one(tmp_path, unsettled):
    p = run(tmp_path, f"{unsettled}\n{B}{MAYBE}\n", {"stop.sas": "endsas;\n"})

    traced(p)
    assert doubted(p)


EXECUTED = 'data _null_; call execute("endsas;"); run;\n'


@pytest.mark.parametrize(
    ("used", "included"),
    [
        ("%include 'ce.sas';", EXECUTED),
        ("%include 'ce.sas';\n%q;", f"%macro q; {EXECUTED}%mend;\n"),
    ],
)
def test_call_execute_of_endsas_in_an_included_file(tmp_path, used, included):
    p = run(tmp_path, f"{used}\n{B}", {"ce.sas": included})

    traced(p)
    assert doubted(p)
