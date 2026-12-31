"""Declarations, inserts and running values still give column lineage."""

import pytest

from tests.test_parser.test_refused_for_dbt_lineage import of
from tests.test_parser.test_user_program_lineage import hops, parse

HEAD = "data mart.a;\n  set ods.trip(keep=route fare seats);\n  "
KEPT = {
    ("route", "ods.trip.route"),
    ("fare", "ods.trip.fare"),
    ("seats", "ods.trip.seats"),
}
LATER = "\ndata mart.b; set mart.a; run;\n"


def whys(p: dict) -> str:
    return " ".join(f["context"] for f in p["flags"])


def step(tmp_path, body, later=""):
    return parse(tmp_path, {"j.sas": HEAD + body + "\nrun;\n" + later})


@pytest.mark.parametrize(
    "declared, names",
    [
        ("length v 8;", "v"),
        ("length v $ 4 w 8;", "vw"),
        ("attrib v length=8 label='a b' w length=$3 format=$char3.;", "vw"),
        ("attrib v format=date9.;", "v"),
        ("format v 8.2;", "v"),
        ("retain v;", "v"),
    ],
)
def test_declared_before_set_keeps_its_source(tmp_path, declared, names):
    p = parse(
        tmp_path,
        {
            "j.sas": f"data mart.a; {declared} set ods.trip; run;\n"
            "data mart.b; set mart.a; keep v; run;\n"
        },
    )
    assert of(p, "mart.a") == {(n, f"ods.trip.{n}") for n in names}
    assert of(p, "mart.b") == {("v", "mart.a.v")}


@pytest.mark.parametrize("name", ["sum", "scan", "max", "lag"])
def test_an_array_with_a_function_name_is_the_array(tmp_path, name):
    p = step(
        tmp_path,
        f"array {name}{{2}} fare seats;\n  x = {name}(1);\n  y = {name}{{2}};",
    )
    assert of(p, "mart.a") == KEPT | {
        ("x", "ods.trip.fare"),
        ("y", "ods.trip.seats"),
    }


@pytest.mark.parametrize(
    "written", ["mart.a", "ods.a"], ids=["own master", "other master"]
)
def test_update_writes_only_the_table_of_the_data_statement(tmp_path, written):
    p = parse(
        tmp_path,
        {"j.sas": f"data mart.a; update {written} ods.b; by route; run;\n"},
    )
    tables = {t["id"]: t for t in p["tables"]}
    gapped = {
        "{libref}.{name}".format(**tables[g["table_id"]]).lower()
        for g in p["gaps"]
    }
    assert gapped <= {"mart.a"}


def test_date_letters_and_of_are_not_columns(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.a;\n"
            "  merge ods.trip(keep=fare seats t n) ods.o(keep=w);\n"
            "  x = fare + '01jan2020'd + '1'b;\n"
            "  y = sum(of fare seats);\n"
            "  if t > '12:00't and t < \"01jan2020:0:0\"dt then z = w;\n"
            "run;\n"
        },
    )
    names = {c["name"].lower() for c in p["columns"]}
    assert not names & {"d", "t_", "dt", "of", "b"}


def test_insert_values_into_a_made_table_are_generated(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sql;\n"
            "  create table mart.t (a char(1), b num);\n"
            "  insert into mart.t values ('x', 1);\nquit;\n"
        },
    )
    assert of(p, "mart.t") == set()
    assert p["gaps"] == []
    assert "left out" not in whys(p)


@pytest.mark.parametrize(
    "body",
    [
        "retain total 0;\n  total = max(total, fare);",
        "retain total 0;\n  total = total + fare;",
        "total = total + fare;",
        "total + fare;",
    ],
)
def test_running_values_give_their_hop_and_the_order_flag(tmp_path, body):
    p = step(tmp_path, body, LATER)
    assert of(p, "mart.a") == KEPT | {("total", "ods.trip.fare")}
    assert ("total", "mart.a.total") in of(p, "mart.b")
    assert "order of the rows" in whys(p)
    assert p["gaps"] == []


def test_a_total_started_again_in_each_group(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sort data=ods.trip(keep=route fare) out=t;\n"
            "  by route;\nrun;\n"
            "data mart.a;\n  set t;\n  by route;\n"
            "  if first.route then total = 0;\n  total + fare;\nrun;\n" + LATER
        },
    )
    assert ("total", "work.t.fare") in of(p, "mart.a")
    assert ("total", "mart.a.total") in of(p, "mart.b")
    assert "order of the rows" in whys(p)
    assert p["gaps"] == []


def retained(tmp_path, code):
    p = parse(tmp_path, {"j.sas": "libname l 'x';\n" + code + "\n"})
    gaps = [g["context"] for g in p["gaps"]]
    return p, " ".join(c for c in gaps if "RETAIN" in c)


@pytest.mark.parametrize(
    "code",
    [
        "data t; retain zz; set l.src; y = a + 1; run;",
        "data t; set l.src; retain zz; y = a + 1; run;",
        "data t; retain zz; set l.src(keep=a zz:); y = a + 1; run;",
        "data t; retain zz; merge l.src l.two; by a; y = a + 1; run;",
        "data t; retain zz; set l.src; if 0 then set l.two; y = a; run;",
        "data t; if _n_ = 1 then do; declare hash h(dataset: 'l.two');\n"
        "h.definekey('a'); h.definedata('b'); h.definedone(); end;\n"
        "retain zz; set l.src; rc = h.find(); y = a + 1; run;",
    ],
)
def test_a_name_only_retain_writes_is_named_in_a_gap(tmp_path, code):
    p, why = retained(tmp_path, code)
    assert "zz: only RETAIN writes the name" in why
    assert not any(c == "zz" for c, _ in of(p, "work.t"))


def test_a_later_read_settles_a_retained_name(tmp_path):
    p, why = retained(
        tmp_path,
        "data work.t; set l.src; retain zz; y = a + 1; run;\n"
        "data l.u; set work.t; q = zz; keep q; run;",
    )
    assert of(p, "l.u") == {("q", "work.t.zz")}
    assert ("l.u.q", "l.src.zz") in hops(p, every=True)
    assert why == ""


@pytest.mark.parametrize(
    "code",
    [
        "data t; retain zz 0; set l.src; y = a + 1; run;",
        "data t; retain zz; set l.src; zz = a; run;",
        "data t; retain zz; set l.src; y = zz + 1; run;",
        "data t; retain zz; set l.src; keep a y; run;",
        "data t; retain zz; set l.src; drop zz; y = a; run;",
        "data t(drop=zz); retain zz; set l.src; y = a; run;",
        "data t; retain zz; set l.src(keep=a); y = a; run;",
        "data t; retain zz; y = 1; run;",
        "data l.src; a = 1; run;\ndata t; retain zz; set l.src; y = a; run;",
    ],
)
def test_no_retain_gap_where_the_name_is_settled(tmp_path, code):
    assert retained(tmp_path, code)[1] == ""


@pytest.mark.parametrize(
    "read",
    [
        "set l.src; by zz;",
        "set l.src; by descending zz;",
        "merge l.src l.two; by zz;",
        "update l.src l.two; by zz;",
    ],
)
def test_a_retained_name_in_by_is_a_column_of_the_input(tmp_path, read):
    p, why = retained(tmp_path, f"data work.t; retain zz; {read} y = a; run;")
    assert ("zz", "l.src.zz") in of(p, "work.t")
    assert why == ""
