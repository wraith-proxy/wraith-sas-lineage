"""Everyday statements of a hand-written step still give column lineage."""

import pytest

from tests.test_parser.test_refused_for_dbt_lineage import of, said
from tests.test_parser.test_user_program_lineage import parse

HEAD = "data mart.a;\n  set ods.trip(keep=route fare seats);\n  "
KEPT = {
    ("route", "ods.trip.route"),
    ("fare", "ods.trip.fare"),
    ("seats", "ods.trip.seats"),
}


def step(tmp_path, body):
    return parse(tmp_path, {"j.sas": HEAD + body + "\nrun;\n"})


@pytest.mark.parametrize(
    "body, source",
    [
        ("%put hello fare;\n  x = fare;", "fare"),
        ("%let q = 1;\n  x = fare;", "fare"),
        ("x = %str(fare);", "fare"),
        ("x = %upcase(route);", "route"),
        ("x = upcase(%upcase(%str(route)));", "route"),
        ("%sysexec ls;\n  x = fare;", "fare"),
        ("x = fare + %eval(1+1);", "fare"),
        ("x = fare * %sysevalf(1/2);", "fare"),
        ("x = fare * %length(abc);", "fare"),
        # the macro cuts the text "seats", so the column it names is s
        ("x = %substr(seats_x,1,5);", "seats"),
    ],
)
def test_macro_words_of_sas_keep_the_hops(tmp_path, body, source):
    p = step(tmp_path, body)
    assert of(p, "mart.a") == KEPT | {("x", f"ods.trip.{source}")}
    assert "built into SAS" not in str(p["flags"])


@pytest.mark.parametrize(
    "body, more",
    [
        (
            "select (route);\n    when ('a') x = fare;\n"
            "    when ('b', 'c') x = seats;\n    otherwise x = 0;\n  end;",
            {("x", "route"), ("x", "fare"), ("x", "seats")},
        ),
        (
            "select;\n    when (seats > 1) x = fare;\n"
            "    when (seats = 0);\n"
            "    otherwise do; y = route; end;\n  end;",
            {("x", "seats"), ("x", "fare"), ("y", "seats"), ("y", "route")},
        ),
        ("x = seats in (1, 2) + fare;", {("x", "seats"), ("x", "fare")}),
        ("x = seats not in (1) * fare;", {("x", "seats"), ("x", "fare")}),
        ("call symput('a', put(fare, 8.));\n  x = fare;", {("x", "fare")}),
        ("call symputx('a', fare);\n  x = fare;", {("x", "fare")}),
        (
            "call scan(route, 1, p, l);\n  x = p;",
            {("p", "route"), ("l", "route"), ("x", "route")},
        ),
        (
            "length x $20;\n  call catx('-', x, route, fare);",
            {("x", "route"), ("x", "fare")},
        ),
        (
            "x = route;\n  substr(x, 1, 1) = fare;",
            {("x", "route"), ("x", "fare")},
        ),
    ],
)
def test_statements_give_their_hops(tmp_path, body, more):
    p = step(tmp_path, body)
    assert of(p, "mart.a") == KEPT | {(t, f"ods.trip.{s}") for t, s in more}
    assert "could not be translated" not in str(p["flags"])


def test_substr_into_an_input_column_keeps_its_own_value(tmp_path):
    p = step(tmp_path, "substr(route, 1, 1) = fare;")
    assert of(p, "mart.a") == KEPT | {("route", "ods.trip.fare")}


def test_call_missing_leaves_no_source(tmp_path):
    p = step(tmp_path, "call missing(fare, x);")
    assert of(p, "mart.a") == KEPT - {("fare", "ods.trip.fare")}


def test_unknown_call_routine_flags_its_arguments(tmp_path):
    p = step(tmp_path, "call foo(route, x);\n  y = fare;")
    assert of(p, "mart.a") == KEPT | {("y", "ods.trip.fare")}
    assert "call foo" in said(p, "mart.a.route")
    assert "call foo" in said(p, "mart.a.x")
    assert said(p, "mart.a.y") == ""


def test_a_macro_word_in_a_condition_leaves_the_condition_a_source(tmp_path):
    p = step(tmp_path, 'if route = %str("a") then x = fare;')
    assert of(p, "mart.a") == KEPT | {
        ("x", "ods.trip.fare"),
        ("x", "ods.trip.route"),
    }


@pytest.mark.parametrize(
    "value",
    [
        "%upcase(fare)",
        "%str(fare)",
        "%trim(fare)",
        "%lowcase(FARE)",
        "%substr(xfarex,2,4)",
        "%upcase(%substr(%str(xfare),2))",
    ],
)
@pytest.mark.parametrize("ahead", [False, True], ids=["inside", "ahead"])
def test_a_macro_function_in_a_let_value_is_worked_out(tmp_path, value, ahead):
    let = f"%let k={value};\n  "
    code = let + HEAD + "y = &k;" if ahead else HEAD + let + "y = &k;"
    p = parse(tmp_path, {"j.sas": code + "\nrun;\n"})
    assert of(p, "mart.a") == KEPT | {("y", "ods.trip.fare")}
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "value", ["%eval(1+1)", "%length(abc)", "%eval(%length(ab) * 3)"]
)
def test_a_number_worked_out_in_a_let_value_names_no_column(tmp_path, value):
    p = step(tmp_path, f"%let k={value};\n  y = fare + &k;")
    assert of(p, "mart.a") == KEPT | {("y", "ods.trip.fare")}
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "value",
    [
        "%upcase(&nowhere)",
        "%substr(fare,2,9)",
        "%str(a%'b)",
        "%str(a-b)",
    ],
)
def test_a_value_that_cannot_be_worked_out_is_a_gap(tmp_path, value):
    p = step(tmp_path, f"%let k={value};\n  y = &k;")
    assert not any(t == "y" for t, _ in of(p, "mart.a"))
    assert p["gaps"]


@pytest.mark.parametrize(
    "value", ["%eval(7/2)", "%eval(1.5+1)", "%length( fare )"]
)
def test_a_number_never_names_a_column(tmp_path, value):
    p = step(tmp_path, f"%let k={value};\n  y = &k;")
    assert not any(t == "y" for t, _ in of(p, "mart.a"))
    assert p["gaps"] == []


def test_a_word_scanned_into_a_variable_names_its_column(tmp_path):
    p = step(tmp_path, "%let k=%scan(fare,1);\n  y = &k;")
    assert ("y", "ods.trip.fare") in of(p, "mart.a")
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "call",
    [
        "call sortn(fare, seats);",
        "call sortc(fare, seats);",
        "call sortn(of fare seats);",
    ],
)
def test_call_sort_may_move_every_value_to_every_argument(tmp_path, call):
    p = step(tmp_path, f"{call}\n  x = fare;")
    both = {"ods.trip.fare", "ods.trip.seats"}
    assert of(p, "mart.a") == {("route", "ods.trip.route")} | {
        (t, s) for t in ("fare", "seats", "x") for s in both
    }
    assert p["gaps"] == []


@pytest.mark.parametrize("call", ["call foo", "call vnext"])
def test_an_unknown_call_routine_gives_a_gap_beside_the_hop(tmp_path, call):
    p = step(tmp_path, f"{call}(route, x);\n  y = fare;\n  z = x;")
    assert of(p, "mart.a") == KEPT | {("y", "ods.trip.fare")}
    columns = {c["id"]: c["name"] for c in p["columns"]}
    assert {columns[g["column_id"]] for g in p["gaps"]} == {"route", "x", "z"}


@pytest.mark.parametrize(
    "body, more",
    [
        (
            "length x $20;\n  call catx('-', x, of route fare);",
            {("x", "route"), ("x", "fare")},
        ),
        (
            "length x $20;\n  call cats(x, of route fare);",
            {("x", "route"), ("x", "fare")},
        ),
        ("x = fare in (1:5) + seats;", {("x", "fare"), ("x", "seats")}),
        ("x = fare in (1 2) + seats;", {("x", "fare"), ("x", "seats")}),
        ("x = fare in (1, 2) + seats;", {("x", "fare"), ("x", "seats")}),
        ("x = fare not in (1:3 7) * seats;", {("x", "fare"), ("x", "seats")}),
    ],
)
def test_of_lists_and_in_lists(tmp_path, body, more):
    p = step(tmp_path, body)
    assert of(p, "mart.a") == KEPT | {(t, f"ods.trip.{s}") for t, s in more}
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "columns",
    [
        "a num format=date9., b char(3)",
        "a num label='x', b char(3) informat=$3.",
        "a num format = date9. label = 'x', b char(3)",
    ],
)
def test_a_column_definition_with_options_leaves_no_column_out(
    tmp_path, columns
):
    code = (
        f"proc sql; create table mart.t ({columns});\n"
        "insert into mart.t values (1, 'a'); quit;\n"
        "data mart.out; set mart.t; run;\n"
    )
    p = parse(tmp_path, {"j.sas": code})
    assert of(p, "mart.out") == {("a", "mart.t.a"), ("b", "mart.t.b")}
    assert p["gaps"] == []
    assert "left out" not in str(p["flags"])


SORTED = "proc sort data=ods.t(keep=id a) out=work.s; by id; run;\n"


def sorted_step(tmp_path, body):
    code = f"{SORTED}data mart.out; set work.s; {body} run;\n"
    return parse(tmp_path, {"j.sas": code})


@pytest.mark.parametrize(
    "body",
    [
        "by id; total + a;",
        "total + a;",
        "by id; retain total 0; total = total + a;",
    ],
)
def test_a_running_total_takes_no_source_from_the_sort(tmp_path, body):
    p = sorted_step(tmp_path, body)
    assert {s for t, s in of(p, "mart.out") if t == "total"} == {"work.s.a"}
    assert "order of the rows" in said(p, "mart.out.total")


def test_a_total_started_again_in_a_group_reads_the_group(tmp_path):
    p = sorted_step(tmp_path, "by id; if first.id then total = 0; total + a;")
    sources = {s for t, s in of(p, "mart.out") if t == "total"}
    assert sources == {"work.s.a", "work.s.id"}


@pytest.mark.parametrize(
    "body",
    [
        "retain cnt 0 last_a; if a ne last_a then cnt=cnt+1; last_a=a;",
        "retain cnt 0 last_a; if a ne last_a then cnt+1; last_a=a;",
        "retain cnt 0 last_a; cnt = last_a; last_a=a;",
    ],
)
def test_a_count_of_changes_reads_the_value_kept(tmp_path, body):
    p = sorted_step(tmp_path, body)
    assert ("last_a", "work.s.a") in of(p, "mart.out")
    assert {s for t, s in of(p, "mart.out") if t == "cnt"} == {"work.s.a"}
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "body, name, sources",
    [
        ("retain last_a; x = cats(last_a, id); last_a=a;", "x", "a id"),
        ("retain last_a; x = cats(last_a, id); y = x; last_a=a;", "y", "a id"),
        (
            "retain cnt 0 last_a; cnt = cats(last_a, id); last_a=a;",
            "cnt",
            "a id",
        ),
        ("retain last_a; x = cats(last_a, a); last_a=a;", "x", "a"),
        (
            "by id; retain cnt last_a; if first.id then cnt=0;"
            " if a ne last_a then cnt=cnt+1; last_a=a;",
            "cnt",
            "a id",
        ),
        ("retain last_a; if a ne last_a then x=1; last_a=a;", "x", "a"),
        (
            "retain n last_a; if a=last_a then n=0; else n=n+1; last_a=a;",
            "n",
            "a",
        ),
        (
            "retain cnt 0 last_a; if a ne last_a then cnt=cnt+id; last_a=a;",
            "cnt",
            "a id",
        ),
        (
            "retain cnt 0 last_a; if a ne last_a then do; cnt+id; end;"
            " last_a=a;",
            "cnt",
            "a id",
        ),
        (
            "retain cnt 0 last_a; new = a ne last_a; if new then cnt+id;"
            " last_a=a;",
            "cnt",
            "a id",
        ),
    ],
)
def test_a_value_kept_from_the_row_before_is_traced(
    tmp_path, body, name, sources
):
    p = sorted_step(tmp_path, body)
    found = {s for t, s in of(p, "mart.out") if t == name}
    assert found == {f"work.s.{s}" for s in sources.split()}
    assert p["gaps"] == []
