"""The table each PROC SQL statement names, and the code shown for it."""

import pytest

from tests.test_parser.test_di_data_steps_lineage import BANNER, BOTH, read
from tests.test_parser.test_refused_for_dbt_lineage import hops


@BOTH
@pytest.mark.parametrize(
    "code, expected",
    [
        (
            "%let o=a; proc sql; create table mart.&o as select amt as p "
            "from src.one; %let o=b; create table mart.&o as select amt as q "
            "from src.two; quit;",
            {("mart.a.p", "src.one.amt"), ("mart.b.q", "src.two.amt")},
        ),
        (
            "%let t=one; proc sql; create table mart.a as select amt as p "
            "from src.&t; %let t=two; create table mart.b as select x.amt "
            "as q from src.&t x; quit;",
            {("mart.a.p", "src.one.amt"), ("mart.b.q", "src.two.amt")},
        ),
    ],
)
def test_a_name_has_the_value_set_just_before(
    tmp_path, banner, code, expected
):
    p = read(tmp_path, banner, code)
    assert {tuple(x.lower() for x in h) for h in hops(p)} == expected


@BOTH
@pytest.mark.parametrize("name", ["t", "a_much_longer_table_name"])
def test_the_code_shown_is_whole_after_a_filled_in_name(
    tmp_path, banner, name
):
    first = "create table mart.&o as select amt as p from src.one;"
    second = "create table mart.b as select amt as q from src.two;"
    p = read(
        tmp_path,
        banner,
        f"%let o={name};\nproc sql;\n{first}\n{second}\nquit;",
    )
    shown = [s["text"].strip().rstrip(";") for s in p["statements"]]
    assert sorted(shown) == sorted([first.rstrip(";"), second.rstrip(";")])


def test_options_after_a_table_are_no_part_of_its_name(tmp_path):
    code = (
        "proc sql; create table mart.a as select amt as p, x.k "
        "from src.one(where=(amt > max(1, 2))) o, "
        "src.two (keep=k amt2 where=(k in (1, 2))) as x; quit;"
    )
    found = {
        tuple(x.lower() for x in h) for h in hops(read(tmp_path, BANNER, code))
    }
    assert ("mart.a.k", "src.two.k") in found
    assert all("(" not in source for _, source in found)


def test_a_renaming_option_is_followed(tmp_path):
    code = (
        "proc sql; create table mart.a as select n from "
        "src.one(rename=(amt=n)); quit;"
    )
    p = read(tmp_path, BANNER, code)
    found = {tuple(x.lower() for x in h) for h in hops(p)}
    assert found == {("mart.a.n", "src.one.amt")}
