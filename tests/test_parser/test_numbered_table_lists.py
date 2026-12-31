"""A numbered range list `q1-q3` in SET and MERGE names every table."""

import pytest

from sas_lineage.translator.sas_sql_text import (
    expand_table_ranges,
    name_range,
)
from tests.test_parser.test_user_program_lineage import hops, parse

MADE = """\
data q1; set out.s1; keep v; run;
data q2; set out.s2; keep v; run;
data q3; set out.s3; keep v; run;
"""

EVERY = {f"mart.tgt.v|work.q{k}.v" for k in (1, 2, 3)}


def found(p: dict, every=False) -> set[str]:
    return {f"{to}|{of}" for to, of in hops(p, every=every)}


@pytest.mark.parametrize(
    "reads",
    [
        "set q1-q3",
        "set work.q1 - work.q3",
        "set work.q1-q3",
        "set q3-q1",
        "merge q1 - q3",
        "set q1-q3(keep=v)",
    ],
)
def test_every_table_of_the_range_gives_hops(tmp_path, reads):
    p = parse(tmp_path, {"j.sas": f"{MADE}data mart.tgt; {reads}; run;"})

    assert EVERY <= found(p)


def test_a_refused_step_lists_every_table_of_the_range(tmp_path):
    step = "data mart.tgt; set q1-q3; %unknown_call(v); run;"
    p = parse(tmp_path, {"j.sas": MADE + step})
    names = {t["id"]: t["name"].lower() for t in p["tables"]}
    into = {
        names[e["source_table_id"]]
        for e in p["table_lineage"]
        if names[e["target_table_id"]] == "tgt"
    }

    assert into == {"q1", "q2", "q3"}


def loaded(reads: str, names: list[str]) -> str:
    """Tables that steps not read leave, so that none lists its columns."""
    loads = "".join(
        f'proc import datafile="&indir./{n}.csv" out=work.{n} dbms=csv '
        f"replace; run;\nproc sort data=work.{n}; by region; run;\n"
        for n in names
    )
    return (
        f"libname outlib 'x';\n{loads}"
        f"data work.all_sales; {reads}; run;\n"
        "data outlib.report; set work.all_sales; keep region amount; run;\n"
    )


def shown(p: dict) -> tuple:
    gaps = sorted((g["reason"], g["context"]) for g in p["gaps"])
    tables = sorted(t["name"].lower() for t in p["tables"])
    return found(p, every=True), tables, gaps


YEARS = ["sales_2001", "sales_2002", "sales_2003"]
PADDED = ["sales_01", "sales_02", "sales_03"]


@pytest.mark.parametrize(
    "ranged, listed, names",
    [
        (
            "set work.sales_2001 - work.sales_2003",
            "set work.sales_2001 work.sales_2002 work.sales_2003",
            YEARS,
        ),
        (
            "set sales_2001-sales_2003",
            "set sales_2001 sales_2002 sales_2003",
            YEARS,
        ),
        (
            "merge work.sales_2001-work.sales_2003; by region",
            "merge work.sales_2001 work.sales_2002 work.sales_2003; by region",
            YEARS,
        ),
        (
            "merge sales_2001 - sales_2003; by region",
            "merge sales_2001 sales_2002 sales_2003; by region",
            YEARS,
        ),
        (
            "set sales_01-sales_03",
            "set sales_01 sales_02 sales_03",
            PADDED,
        ),
        (
            "set sales_01 - sales_03(where=(amount > 0))",
            "set sales_01(where=(amount > 0)) "
            "sales_02(where=(amount > 0)) sales_03(where=(amount > 0))",
            PADDED,
        ),
    ],
)
def test_a_range_of_unlisted_tables_is_as_the_names_written_out(
    tmp_path, ranged, listed, names
):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a = parse(tmp_path / "a", {"j.sas": loaded(ranged, names)})
    b = parse(tmp_path / "b", {"j.sas": loaded(listed, names)})

    assert {f"outlib.report.region|work.{n}.region" for n in names} <= found(
        a, every=True
    )
    assert shown(a) == shown(b)


@pytest.mark.parametrize(
    "reads",
    [
        "set sales_2003-sales_2001",
        "set sales_2001-costs_2003",
        "set sales_2001-sales_&last",
        "set sales_2001-sales_999999999",
    ],
)
def test_a_list_not_written_out_leaves_a_gap(tmp_path, reads):
    p = parse(tmp_path, {"j.sas": loaded(reads, YEARS)})

    assert not any("work.sales_2002." in hop for hop in found(p, every=True))
    assert any(g["reason"] == "no_source_found" for g in p["gaps"])


def test_the_step_keeps_the_statement_as_written(tmp_path):
    reads = "set sales_2001-sales_2003"
    p = parse(tmp_path, {"j.sas": loaded(reads, YEARS)})
    text = (tmp_path / "p.json").read_text()

    assert reads in text
    assert "sales_2001 sales_2002" not in text
    assert p["lineage_chain"]


def test_a_column_renamed_on_the_range_comes_from_every_table(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": 'libname outlib "/data/out";\n'
            "data t; merge s1-s3(rename=(amount=amt)); by region; run;\n"
            "data outlib.report; set t; keep region amt; run;"
        },
    )

    assert {f"outlib.report.amt|work.s{n}.amount" for n in (1, 2, 3)} <= found(
        p, every=True
    )


def test_a_range_of_tables_is_cut_off_before_one_of_columns():
    assert len(name_range("x1", "x12000")) == 12_000
    assert expand_table_ranges("set x1-x12000") == "set x1-x12000"
