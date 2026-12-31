"""PERCENT of PROC FREQ OUT= reads the WEIGHT variable or nothing (#463)."""

import pytest

from tests.test_parser.test_rewrite_keeps_hops import hops

_PREP = "data work.p; set r.people(keep=a b c w); run;\n"
_FORMS = {
    "plain": ("tables a*b / out=work.f;", set()),
    "one_way": ("tables a / out=work.f;", set()),
    "missing": ("tables a*b / missing out=work.f;", set()),
    "weight": ("tables a*b / out=work.f; weight w;", {"w"}),
    "by": ("by c; tables a*b / out=work.f;", set()),
    "by_weight": ("by c; tables a / out=work.f; weight w;", {"w"}),
    "weight_in_table": ("tables a*w / out=work.f; weight w;", {"w"}),
}


def _found(tmp_path, body):
    return hops(tmp_path, f"{_PREP}proc freq data=work.p; {body} run;")


@pytest.mark.parametrize("form", _FORMS)
def test_percent_reads_only_the_weight(tmp_path, form):
    body, weight = _FORMS[form]
    found = _found(tmp_path, body)
    into = {
        h.split(">")[0]
        for h in found
        if h.endswith(">work.f.percent") and h.startswith("work.p.")
    }
    assert into == {f"work.p.{w}" for w in weight}


@pytest.mark.parametrize("form", _FORMS)
def test_count_reads_only_the_weight(tmp_path, form):
    body, weight = _FORMS[form]
    found = _found(tmp_path, body)
    into = {
        h.split(">")[0]
        for h in found
        if h.endswith(">work.f.count") and h.startswith("work.p.")
    }
    assert into == {f"work.p.{w}" for w in weight}


def test_the_table_variables_still_reach_themselves(tmp_path):
    found = _found(tmp_path, "by c; tables a*b / out=work.f;")
    assert {
        "work.p.a>work.f.a",
        "work.p.b>work.f.b",
        "work.p.c>work.f.c",
    } <= found
