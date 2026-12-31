"""A macro whose code is not supplied, called between a `%let` and a step
that uses its value."""

import pytest

from tests.test_parser.test_macro_known_values_cli import (
    _parse,
    _sources,
    _step,
)

DOUBT = "may have been changed by %error_check, whose code is not supplied"


def _about(doc):
    return [f["context"] for f in doc["flags"] if "&col" in f["context"]]


@pytest.mark.parametrize(
    "call",
    [
        "%error_check;",
        "%error_check(&col);",
        "%let other = %error_check(x);",
        "data _null_; call execute('%error_check'); run;",
    ],
)
def test_the_hop_is_drawn_with_a_gap_beside_it(tmp_path, call):
    job = f"%let col = amt;\n{call}\n{_step('z = &col;')}"
    doc, _ = _parse(tmp_path, job)
    assert _sources(doc) == ["SRC.ONE.AMT"]
    assert _about(doc) == [f"&col {DOUBT}"]
    (gap,) = (f for f in doc["flags"] if DOUBT in f["context"])
    names = {f"column:{c['id']}": c["name"].lower() for c in doc["columns"]}
    assert names[gap["ref_id"]] == "z"


def test_a_value_taken_from_a_doubtful_one_is_doubtful(tmp_path):
    job = f"%let a = amt;\n%error_check;\n%let col = &a;\n{_step('z = &col;')}"
    doc, _ = _parse(tmp_path, job)
    assert _sources(doc) == ["SRC.ONE.AMT"]
    assert _about(doc) == [f"&col {DOUBT}"]


def test_a_value_set_again_has_no_doubt(tmp_path):
    job = f"%let col = a;\n%error_check;\n%let col = amt;\n{_step('z=&col;')}"
    doc, _ = _parse(tmp_path, job)
    assert _sources(doc) == ["SRC.ONE.AMT"]
    assert _about(doc) == []


@pytest.mark.parametrize(
    "call", ["%error_check(col);", "%error_check(outvar=col);"]
)
def test_a_name_written_in_the_call_is_unknown(tmp_path, call):
    job = f"%let col = amt;\n{call}\n{_step('z = &col;')}"
    doc, _ = _parse(tmp_path, job)
    assert _sources(doc) == []
    assert any("&col" in gap for gap in _about(doc))


@pytest.mark.parametrize("call", ["%rcSet(&syserr);", "%etls_recordCheck;"])
def test_sas_own_macros_change_nothing(tmp_path, call):
    job = f"%let col = amt;\n{call}\n{_step('z = &col;')}"
    doc, _ = _parse(tmp_path, job)
    assert _sources(doc) == ["SRC.ONE.AMT"]
    assert _about(doc) == []


def test_a_value_read_before_the_step_sets_it_again_is_the_old_one(tmp_path):
    job = f"%let col = amt;\n{_step('z = &col; %let col = other;')}"
    doc, _ = _parse(tmp_path, job)
    assert _sources(doc) == ["SRC.ONE.AMT"]
    assert _about(doc) == []
