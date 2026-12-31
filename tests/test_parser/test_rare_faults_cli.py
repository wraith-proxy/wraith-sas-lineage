"""Rare faults that lost a hop without a word, or answered wrong (#253)."""

import pytest

from tests.test_parser.test_macro_known_values_cli import (
    HEADER,
    _hops,
    _parse,
)


def _doc(tmp_path, reader, code, files=None):
    head = HEADER if reader == "di" else ""
    doc, _ = _parse(tmp_path, head + code, files)
    return doc


@pytest.mark.parametrize("reader", ["di", "hand"])
def test_a_column_named_through_a_macro_keeps_its_hop(tmp_path, reader):
    code = (
        "%let col = balance;\n"
        "data mart.x; set src.t(keep=balance); pass = &col; run;\n"
    )
    hops = _hops(_doc(tmp_path, reader, code))
    assert ("SRC.T.BALANCE", "MART.X.PASS") in hops


def _gap_columns(doc):
    names = {c["id"]: c["name"].lower() for c in doc["columns"]}
    return sorted(names[g["column_id"]] for g in doc["gaps"] if g["column_id"])


@pytest.mark.parametrize(
    "body",
    [
        "data mart.x; set src.t(keep=a b); keep _numeric_; run;",
        "data mart.x; set src.t(keep=a b); keep _character_; run;",
    ],
)
def test_a_list_by_type_tells_which_columns_it_may_leave_out(tmp_path, body):
    doc = _doc(tmp_path, "hand", body + "\n")
    assert _gap_columns(doc) == ["a", "b"]
    assert _hops(doc) == set()


APPENDS = "proc sql; create table mart.x as select a from src.t; quit;\n"


@pytest.mark.parametrize("reader", ["di", "hand"])
def test_an_append_with_data_first_is_read(tmp_path, reader):
    code = "proc append data=src.u(keep=a) base=mart.x; run;\n"
    hops = _hops(_doc(tmp_path, reader, code))
    assert hops == {("SRC.U.A", "MART.X.A")}


def test_an_append_with_data_first_says_what_it_cannot_trace(tmp_path):
    code = APPENDS + "proc append data=src.u base=mart.x; run;\n"
    doc = _doc(tmp_path, "di", code)
    assert doc["gaps"]
    assert any("PROC APPEND" in f["context"] for f in doc["flags"])


@pytest.mark.parametrize("reader", ["di", "hand"])
def test_an_include_that_is_nowhere_is_told(tmp_path, reader):
    code = APPENDS + '/* %include "no.sas"; */\n%include "gone.sas";\n'
    doc = _doc(tmp_path, reader, code)
    told = [f["context"] for f in doc["flags"] if "%include" in f["context"]]
    assert len(told) == 1 and "gone.sas" in told[0]


def test_an_include_that_is_there_is_not_told(tmp_path):
    code = APPENDS + '%include "here.sas";\n'
    doc = _doc(tmp_path, "di", code, {"here.sas": "options nonotes;\n"})
    assert not [f for f in doc["flags"] if "%include" in f["context"]]


@pytest.mark.parametrize("reader", ["di", "hand"])
@pytest.mark.parametrize(
    "option", ["keep=a", "drop=b", "where=(a in (1, 2)) keep=a"]
)
def test_a_column_a_sort_in_place_dropped_is_not_passed_on(
    tmp_path, reader, option
):
    code = (
        "data work.a; set src.t(keep=a b); run;\n"
        f"proc sort data=work.a({option}); by a; run;\n"
        "data mart.x; set work.a; run;\n"
    )
    into_x = {m for _, m in _hops(_doc(tmp_path, reader, code))}
    assert "MART.X.A" in into_x and "MART.X.B" not in into_x


@pytest.mark.parametrize("reader", ["di", "hand"])
@pytest.mark.parametrize(
    "item", ["max(a) into :top", "a into :all separated by ';'"]
)
def test_a_table_read_only_into_a_macro_variable_is_read(
    tmp_path, reader, item
):
    code = (
        f"proc sql noprint; select {item} from src.k; quit;\n"
        "data mart.x; set src.t(keep=b); run;\n"
    )
    doc = _doc(tmp_path, reader, code)
    names = {t["id"]: f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    read = {names[i].upper() for j in doc["jobs"] for i in j["inputs"]}
    assert read == {"SRC.K"}


# The hand reader gives such a step a Gap: PROC APPEND is read for DI only.
@pytest.mark.parametrize(
    "base", ["&lib..&t", "&lib..x"], ids=["both", "libref"]
)
def test_an_append_to_a_table_named_by_macro_variables(tmp_path, base):
    code = (
        "%let lib=mart;\n%let t=x;\n"
        f"proc append base={base} data=src.u(keep=a); run;\n"
    )
    hops = _hops(_doc(tmp_path, "di", code))
    assert hops == {("SRC.U.A", "MART.X.A")}


def test_an_append_to_an_unknown_table_is_told(tmp_path):
    code = "proc append base=&lib..&t data=src.u(keep=a); run;\n"
    doc = _doc(tmp_path, "di", code)
    assert _hops(doc) == set()
    assert any(f["reason"] == "macro_unresolved" for f in doc["flags"])


@pytest.mark.parametrize("reader", ["di", "hand"])
@pytest.mark.parametrize(
    "sort",
    [
        "data=&in(keep=a) out=&o",
        "data=src.u(keep=a) out=&lib..x",
    ],
)
def test_a_sort_of_tables_named_by_macro_variables(tmp_path, reader, sort):
    code = (
        "%let in=src.u;\n%let o=mart.x;\n%let lib=mart;\n"
        f"proc sort {sort}; by a; run;\n"
    )
    hops = _hops(_doc(tmp_path, reader, code))
    assert hops == {("SRC.U.A", "MART.X.A")}


def test_a_sort_to_an_unknown_table_is_told(tmp_path):
    code = "proc sort data=src.u(keep=a) out=&o; by a; run;\n"
    doc = _doc(tmp_path, "di", code)
    assert _hops(doc) == set()
    assert any(f["reason"] == "macro_unresolved" for f in doc["flags"])
