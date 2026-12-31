"""Steps a dbt model cannot be made from still give column lineage."""

import pytest

from tests.test_parser.test_user_program_lineage import hops, parse


def said(p: dict, column: str) -> str:
    """The text of the flags on the column `lib.table.name`."""
    tables = {t["id"]: t for t in p["tables"]}
    refs = {
        "column:" + c["id"]
        for c in p["columns"]
        if "{libref}.{name}".format(**tables[c["table_id"]]).lower()
        + f".{c['name']}".lower()
        == column
    }
    return " ".join(f["context"] for f in p["flags"] if f["ref_id"] in refs)


def of(p: dict, table: str) -> set[tuple[str, str]]:
    return {
        (a.removeprefix(table + "."), b)
        for a, b in hops(p)
        if a.startswith(table + ".")
    }


def statements(p: dict) -> str:
    return " ".join(s["text"] for s in p["statements"])


SORTED = "proc sort data=ods.trip out=work.t; by route; run;\n"


def test_row_counter(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.a;\n  set ods.trip(keep=route fare);\n"
            "  id = _n_;\n  tag = fare + _n_;\n  if _n_ = 1 then x = fare;\n"
            "run;\n"
        },
    )
    assert of(p, "mart.a") == {
        ("route", "ods.trip.route"),
        ("fare", "ods.trip.fare"),
        ("tag", "ods.trip.fare"),
        ("x", "ods.trip.fare"),
    }
    assert "generated" in said(p, "mart.a.id")
    assert "row counter" in said(p, "mart.a.tag")
    assert said(p, "mart.a.fare") == ""
    assert "could not be translated" not in str(p["flags"])
    assert "id = _n_" in statements(p)


def test_unsettled_row_order(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.b;\n  set ods.trip(keep=route fare);\n"
            "  was = lag(fare);\n  total + fare;\nrun;\n"
        },
    )
    assert of(p, "mart.b") == {
        ("route", "ods.trip.route"),
        ("fare", "ods.trip.fare"),
        ("was", "ods.trip.fare"),
        ("total", "ods.trip.fare"),
    }
    assert "order of the rows" in said(p, "mart.b.was")
    assert "order of the rows" in said(p, "mart.b.total")
    assert said(p, "mart.b.fare") == ""
    assert "lag(fare)" in statements(p)


def test_descending_by(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sort data=ods.trip out=work.t;\n"
            "  by descending route; run;\n"
            "data mart.c;\n  set work.t(keep=route fare);\n"
            "  by descending route;\n  if first.route then total = 0;\n"
            "  total + fare;\nrun;\n"
        },
    )
    assert of(p, "mart.c") >= {
        ("route", "work.t.route"),
        ("fare", "work.t.fare"),
        ("total", "work.t.fare"),
    }
    assert "order of the rows" in said(p, "mart.c.total")
    assert said(p, "mart.c.fare") == ""


def test_a_first_row_filter_flags_the_copies_but_not_the_key(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": SORTED + "data mart.d;\n  set work.t(keep=route fare);\n"
            "  by route;\n  if first.route;\nrun;\n"
        },
    )
    assert of(p, "mart.d") == {
        ("route", "work.t.route"),
        ("fare", "work.t.fare"),
    }
    assert "which row" in said(p, "mart.d.fare")
    assert said(p, "mart.d.route") == ""


def test_many_to_many_merge(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sort data=ods.a out=work.a; by k d; run;\n"
            "proc sort data=ods.b out=work.b; by k e; run;\n"
            "data mart.e;\n  merge work.a(keep=k d x) work.b(keep=k e y);\n"
            "  by k;\n  z = x + y;\nrun;\n"
        },
    )
    assert of(p, "mart.e") >= {
        ("k", "work.a.k"),
        ("x", "work.a.x"),
        ("y", "work.b.y"),
        ("z", "work.a.x"),
        ("z", "work.b.y"),
    }
    assert "pairs the rows" in said(p, "mart.e.x")
    assert "pairs the rows" in said(p, "mart.e.z")
    assert said(p, "mart.e.k") == ""


def test_append_with_force_onto_a_table_made_here(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.held; set ods.a(keep=k x); run;\n"
            "data work.more; set ods.b(keep=k extra); run;\n"
            "proc append base=mart.held data=work.more force; run;\n"
        },
    )
    assert of(p, "mart.held") == {
        ("k", "ods.a.k"),
        ("x", "ods.a.x"),
        ("k", "work.more.k"),
    }
    assert "proc append base=mart.held" in statements(p)


def test_append_with_force_onto_an_outside_table_says_so(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data work.more; set ods.b(keep=k x); run;\n"
            "proc append base=mart.hist data=work.more force; run;\n"
        },
    )
    assert of(p, "mart.hist") == {
        ("k", "work.more.k"),
        ("x", "work.more.x"),
    }
    assert any("force" in f["context"] for f in p["flags"])


def one_step(tmp_path, body: str) -> dict:
    return parse(
        tmp_path,
        {"j.sas": f"data mart.d;\n  set ods.t(keep=id v);\n  {body}\nrun;\n"},
    )


@pytest.mark.parametrize(
    "body",
    [
        "if _n_ = 1; y = v;",
        "if _n_ > 10 then delete; y = v;",
        "y = v; if _n_ <= 5 then output;",
        "k = _n_; if k = 1; y = v;",
        "k = _n_; m = k + 1; if m = 2; y = v;",
        "if _n_ = 1 then x = 1; if x = 1; y = v;",
    ],
)
def test_a_filter_on_the_row_counter_flags_the_copies(tmp_path, body):
    p = one_step(tmp_path, body)
    for column in ("id", "v", "y"):
        assert "which row" in said(p, f"mart.d.{column}")


def test_a_filter_without_the_row_counter_flags_nothing(tmp_path):
    p = one_step(tmp_path, "k = _n_; y = v; if v > 1;")
    for column in ("id", "v", "y"):
        assert "which row" not in said(p, f"mart.d.{column}")


def test_outputs_split_on_the_row_counter(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "data mart.d mart.e;\n  set ods.t(keep=id v);\n"
            "  if mod(_n_, 2) = 0 then output mart.d;\n"
            "  else output mart.e;\nrun;\n"
        },
    )
    for column in ("d.id", "d.v", "e.id", "e.v"):
        assert "which row" in said(p, f"mart.{column}")


def test_a_partition_that_does_not_choose_the_rows_is_flagged(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sort data=ods.t(keep=id seq v) out=work.t;\n"
            "  by id seq; run;\n"
            "data mart.d;\n  set work.t;\n  by id seq;\n"
            "  if last.seq then z = v;\n  if first.id;\nrun;\n"
        },
    )
    assert "which row" in said(p, "mart.d.seq")
    assert "which row" in said(p, "mart.d.v")
    assert said(p, "mart.d.id") == ""


def test_a_last_row_filter_leaves_both_keys_certain(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sort data=ods.t(keep=id seq v) out=work.t;\n"
            "  by id seq; run;\n"
            "data mart.d;\n  set work.t;\n  by id seq;\n  if last.seq;\nrun;\n"
        },
    )
    assert "which row" in said(p, "mart.d.v")
    assert said(p, "mart.d.id") == said(p, "mart.d.seq") == ""


@pytest.mark.parametrize(
    "options, key",
    [("out=mart.d", "id"), ("out=mart.d(rename=(id=n))", "n")],
)
def test_nodupkey_flags_the_columns_outside_the_by(tmp_path, options, key):
    p = parse(
        tmp_path,
        {
            "j.sas": f"proc sort data=ods.t(keep=id v) {options} nodupkey;\n"
            "  by id; run;\n"
        },
    )
    assert "nodupkey" in said(p, "mart.d.v")
    assert said(p, f"mart.d.{key}") == ""


def test_nodupkey_on_every_column_flags_nothing(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": "proc sort data=ods.t(keep=id v) out=mart.d nodupkey;\n"
            "  by id v; run;\n"
        },
    )
    assert said(p, "mart.d.id") == said(p, "mart.d.v") == ""


@pytest.mark.parametrize(
    "program, key",
    [
        (
            "data mart.d; set ods.t(keep=code v rename=(code=id));\n"
            "by id; if first.id; run;",
            "id",
        ),
        (
            "data mart.d; set ods.t(keep=id v rename=(id=n));\n"
            "by n; if first.n; run;",
            "n",
        ),
        (
            "proc sort data=ods.t(keep=code v rename=(code=id))\n"
            "  out=mart.d nodupkey; by id; run;",
            "id",
        ),
    ],
)
def test_a_by_key_renamed_on_input_stays_certain(tmp_path, program, key):
    p = parse(tmp_path, {"j.sas": program + "\n"})
    assert "which row" in said(p, "mart.d.v")
    assert said(p, f"mart.d.{key}") == ""


@pytest.mark.parametrize(
    "body",
    [
        "if k > 1; k = _n_;",
        "if v > 1; v = _n_; y = k;",
    ],
)
def test_a_filter_before_the_counter_is_assigned_flags_nothing(tmp_path, body):
    p = parse(
        tmp_path,
        {"j.sas": f"data mart.d; set ods.t(keep=id v k); {body} run;\n"},
    )
    copies = ("id", "v", "y") if "y =" in body else ("id", "v")
    for column in copies:
        assert "which row" not in said(p, f"mart.d.{column}")


@pytest.mark.parametrize("option", ["(obs=5)", "(firstobs=2)"])
@pytest.mark.parametrize(
    "step",
    [
        "proc append base=mart.new data=work.a{}; run;",
        "proc sort data=work.a{} out=mart.new; by route; run;",
        "proc transpose data=work.a{} out=mart.new; by route; var fare;\nrun;",
        "proc means data=work.a{} noprint; class route; var fare;\n"
        "  output out=mart.new sum=total; run;",
        "proc freq data=work.a{}; tables route / out=mart.new; run;",
    ],
)
def test_rows_picked_by_place_stop_no_lineage(tmp_path, step, option):
    made = "data work.a;\n  set ods.trip(keep=route fare);\nrun;\n"
    for name in ("picked", "whole"):
        (tmp_path / name).mkdir()
    picked, whole = (
        parse(tmp_path / name, {"j.sas": made + step.format(written)})
        for name, written in (("picked", option), ("whole", ""))
    )
    assert of(picked, "mart.new")
    assert of(picked, "mart.new") == of(whole, "mart.new")
    assert [g["reason"] for g in picked["gaps"]] == [
        g["reason"] for g in whole["gaps"]
    ]
