"""A WORK table rewritten without a column keeps the hop into it (#455)."""

import pytest

from tests.test_parser.test_write_order import parse

_WRITTEN = """data work.t; set r.people(keep=sex age); run;
data work.u; set work.t; run;
"""
_REWRITES = {
    "keep": "data work.u(keep=age); set work.u; run;",
    "drop_option": "data work.u(drop=sex); set work.u; run;",
    "drop_statement": "data work.u; set work.u; drop sex; run;",
    "input_keep": "data work.u; set work.u(keep=age); run;",
    "sort": "proc sort data=work.u out=work.u(keep=age); by age; run;",
    "sql": "proc sql; create table work.u as select age from work.u; quit;",
}
_LATER = {
    "set": "data mart.o; set work.u; run;",
    "named": "data mart.o; set work.u; y = sex; run;",
    "kept": "data mart.o; set work.u; keep sex; run;",
    "two_inputs": "data mart.o; set work.u work.other; run;",
    "merge": "data mart.o; merge work.u work.other; by age; run;",
    "star": "proc sql; create table mart.o as select * from work.u; quit;",
    "select": "proc sql; create table mart.o as select sex from work.u; quit;",
    "append": "proc append base=mart.o data=work.u; run;",
    "sort": "proc sort data=work.u out=mart.o; by age; run;",
    "unread": "data mart.o; set work.u; z = %unknown(1); run;",
}


def hops(tmp_path, code: str) -> set[str]:
    doc = parse(tmp_path, code)
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in doc["tables"]}
    names = {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".lower()
        for c in doc["columns"]
    }
    return {
        f"{names[h['source_column_id']]}>{names[h['mart_column_id']]}"
        for h in doc["lineage_chain"]
    }


@pytest.mark.parametrize("form", _REWRITES)
def test_the_earlier_hop_stays(tmp_path, form):
    found = hops(tmp_path, _WRITTEN + _REWRITES[form])
    assert "work.t.sex>work.u.sex" in found
    assert "work.u.sex>work.u.sex" not in found


@pytest.mark.parametrize("form", _LATER)
def test_no_later_step_draws_the_column_left_out(tmp_path, form):
    code = f"{_WRITTEN}{_REWRITES['keep']}\n{_LATER[form]}"
    found = hops(tmp_path, code)
    assert "work.t.sex>work.u.sex" in found
    assert not [h for h in found if "mart." in h and "sex" in h]


@pytest.mark.parametrize(
    "code",
    [
        "data work.u(drop=sex); set r.people(keep=sex age); run;",
        "proc sort data=r.people(keep=sex age) out=work.u(keep=age);"
        " by age; run;",
    ],
)
def test_a_column_never_written_gets_no_hop(tmp_path, code):
    assert not [h for h in hops(tmp_path, code) if h.endswith("u.sex")]


def test_a_permanent_table_loses_the_column_as_before(tmp_path):
    code = (_WRITTEN + _REWRITES["keep"]).replace("work.u", "mart.u")
    assert not [h for h in hops(tmp_path, code) if h.endswith("u.sex")]
