"""A column assigned from itself many times is read in bounded time (#442).

Each such line doubles the expression the column holds. Lineage holds each
value once and points to it; only the SQL of `sas-dbt` keeps it whole.
"""

import time
from pathlib import Path

import pytest

from sas_lineage.translator import data_step_sql
from tests.test_parser.test_di_data_steps_lineage import gapped
from tests.test_parser.test_refused_for_dbt_lineage import of
from tests.test_parser.test_user_program_lineage import parse
from tests.test_sas_dbt.conftest import run_sas_dbt


def step(body, source="src.t(keep=a b c)"):
    return f"data mart.out;\n set {source};\n{body}\nrun;\n"


def read(tmp_path, code):
    return parse(tmp_path, {"j.sas": code})


def drawn(p):
    hops = sorted(of(p, "mart.out"))
    return hops, gapped(p), sorted(g["reason"] for g in p["gaps"])


SHAPES = {
    "sequence": "x = a;\n" + "x = x + x;\n" * 40,
    "if-do": "x = a;\n"
    + "if b > 0 then do; x = x + x; end; else x = x * x;\n" * 30,
    "in-turn": "x = a; y = b;\n" + "x = x + y; y = y + x;\n" * 30,
    "loop": "x = a;\ndo i = 1 to 60; x = x + x; end;",
    "text": "x = c;\n" + "x = x || x;\n" * 40,
    "lag": "x = a;\n" + "x = x + lag(x);\n" * 30,
    # no assignment holds the value: the merge of the branches does
    "if-old": "x = a;\n" + "if x > 0 then x = x + 1;\n" * 40,
    "if-new": "x = a; y = b;\n" + "if x > y then do; y = x + 1; end;\n" * 40,
    "select": "x = a;\n"
    + "select; when (x > 1) x = x + 1; otherwise; end;\n" * 40,
    "else-if": "x = a;\n"
    + "if x = 1 then x = x + 1; else if x = 2 then x = x + b;\n" * 40,
}


@pytest.mark.parametrize("body", SHAPES.values(), ids=SHAPES)
def test_many_self_assignments_are_read(tmp_path, body):
    p = read(tmp_path, step(body))
    assert ("x", "src.t.a") in of(p, "mart.out") or (
        ("x", "src.t.c") in of(p, "mart.out")
    )


def test_the_hop_of_the_ticket(tmp_path):
    p = read(tmp_path, step("x = a;\n" + "x = x + x;\n" * 18, "src.t"))
    assert ("x", "src.t.a") in of(p, "mart.out")


SMALL = {
    "sequence": "x = a;\n" + "x = x + x;\n" * 4,
    "condition": "x = a;\nif b > 0 then x = x + x; else x = c;\nx = x + x;",
    "in-turn": "x = a; y = b;\n" + "x = x + y; y = y + x;\n" * 3,
    "lag": "x = a;\n" + "x = x + lag(b);\n" * 3,
    "first": "by a; x = b;\nif first.a then x = x + x;\nx = x + x;",
    "constant": "x = 1;\n" + "x = x + x;\n" * 4,
    "call": "x = c;\n" + "x = tranwrd(x, 'u', x);\n" * 3,
    "unknown": "x = a;\n" + "x = nosuch(x, x) + b;\n" * 3,
    "copy": "x = a;\ny = x;\nz = y + y;",
    "if-old": "x = a;\n" + "if x > 0 then x = x + 1;\n" * 4,
    "else-if": "x = a;\n"
    + "if x = 1 then x = b; else if x = 2 then x = x + c;\n" * 3,
}


@pytest.mark.parametrize("body", SMALL.values(), ids=SMALL)
def test_a_kept_down_value_draws_what_the_whole_one_does(
    tmp_path, monkeypatch, body
):
    (tmp_path / "whole").mkdir()
    (tmp_path / "short").mkdir()
    whole = drawn(read(tmp_path / "whole", step(body)))
    monkeypatch.setattr(data_step_sql, "HELD_LIMIT", 3)
    assert drawn(read(tmp_path / "short", step(body))) == whole


CODES = ",".join(str(i) for i in range(200))
AS_WRITTEN = {
    "one": f"flag = a in ({CODES});",
    "then-kept": f"flag = a in ({CODES});\nif b > 0 then flag = 0;",
}


@pytest.mark.parametrize("body", AS_WRITTEN.values(), ids=AS_WRITTEN)
def test_a_long_expression_as_written_is_still_a_model(
    tmp_path, monkeypatch, body
):
    # a low limit: the real one needs a list that takes minutes to write
    monkeypatch.setattr(data_step_sql, "HELD_LIMIT", 50)
    result, project = run_sas_dbt({"j.sas": step(body)}, tmp_path)
    assert result.exit_code == 0, result.output
    written = "".join(p.read_text() for p in project.rglob("out*.sql"))
    assert "199" in written
    assert "so many times over" not in result.output + written


def test_a_value_grown_from_itself_is_not_written_as_sql(tmp_path):
    body = "x = a;\n" + "if x > 0 then x = x + 1;\n" * 20
    result, project = run_sas_dbt({"j.sas": step(body)}, tmp_path)
    texts = [p.read_text() for p in project.rglob("*") if p.is_file()]
    assert any("so many times over" in t for t in [result.output, *texts])


def hops_of(
    tmp_path: Path, code: str
) -> dict[tuple[str, str], tuple[str, list[int]]]:
    """Read a program and list its hops.

    Args:
        tmp_path: The folder the program is read in.
        code: The SAS program.

    Returns:
        For each `(source column, target column)`, the hop's logic and
        the lines of its Statement chain.
    """
    found = read(tmp_path, code.replace("src.t(keep=a b c)", "src.t"))
    names = {c["id"]: c["name"] for c in found["columns"]}
    return {
        (names[h["source_column_id"]], names[h["mart_column_id"]]): (
            h["transformation_logic"],
            [
                s["location"]["start_line"]
                for s in h.get("statement_chain", [])
            ],
        )
        for h in found["lineage_chain"]
    }


def test_a_hop_through_a_held_value_shows_its_statements(tmp_path):
    hops = hops_of(tmp_path, step(" x = a + b;\n y = x * x;"))
    assert hops["a", "y"] == ("x = a + b; y = x * x;", [2, 3, 4])
    assert hops["b", "x"] == ("x = a + b;", [2, 3])


def test_a_statement_that_only_decides_is_in_the_chain_alone(tmp_path):
    hops = hops_of(
        tmp_path, step(" w = c + 1;\n if w > 0 then do;\n x = a;\n end;")
    )
    assert hops["a", "x"] == ("x = a;", [2, 3, 4, 5])


def test_two_branches_of_one_value_keep_both_statements(tmp_path):
    hops = hops_of(
        tmp_path, step(" if c > 0 then x = a;\n else x = a;\n y = x;")
    )
    assert hops["a", "y"][1] == [2, 3, 4, 5]


def test_two_held_values_of_the_same_columns_stay_two(tmp_path):
    body = " x = a + b;\n w = a - b;\n if c > 0 then y = x;\n else y = w;"
    assert {("a", "y"), ("b", "y"), ("c", "y")} <= set(
        hops_of(tmp_path, step(body))
    )


def test_a_copy_of_an_input_column_stays_a_copy(tmp_path):
    hops = hops_of(tmp_path, step(" x = a;"))
    assert hops["a", "x"] == ("x = a;", [2, 3])
    assert hops["a", "a"] == ("a", [2])


def test_the_thousand_line_program_finishes(tmp_path):
    code = step(" x = a;\n" + " x = x + x;\n" * 999, source="src.a")
    started = time.monotonic()
    hops = hops_of(tmp_path, code)
    assert time.monotonic() - started < 60
    logic, chain = hops["a", "x"]
    assert chain == list(range(2, 1003))
    assert logic.startswith("x = a; x = x + x;") and "(" not in logic


CONSTANTS = {
    "counter": "j = 1; j = j + 1;\ny = v{j};",
    "difference": "n = 3; m = n - 1;\ny = v{m};",
    "brackets": "j = -(1); j = j * -2;\ny = v{j};",
    "doubled": "j = 1;\n" + "j = j + j;\n" * 40 + "j = j / 1; y = v{2};",
}


@pytest.mark.parametrize("body", CONSTANTS.values(), ids=CONSTANTS)
def test_a_computed_constant_is_still_worked_out(tmp_path, body):
    code = step("array v{3} a b c;\n" + body, "src.t")
    p = read(tmp_path, code)
    assert [s for t, s in of(p, "mart.out") if t == "y"] == ["src.t.b"]


def test_a_computed_constant_bounds_a_loop(tmp_path):
    body = "n = 1; n = n + 1;\narray v{3} a b c;\n"
    p = read(
        tmp_path, step(body + "do i = n to n;\n y = v{i};\nend;", "src.t")
    )
    assert [s for t, s in of(p, "mart.out") if t == "y"] == ["src.t.b"]


WINDOWS = {
    "sum": (
        "x = a + b;\nif x > 3 then n + x;\nm = n * 2;",
        {("a", "n"): [2, 3, 4], ("b", "m"): [2, 3, 4, 5]},
        ("n", "n + x;"),
    ),
    "lag": (
        "x = a + b;\ny = lag(x);\nz = y + 1;\nw = dif(x);",
        {
            ("a", "y"): [2, 3, 4],
            ("a", "z"): [2, 3, 4, 5],
            ("a", "w"): [2, 3, 6],
        },
        ("y", "y = lag(x);"),
    ),
    "kept": (
        "retain f;\nby a;\nx = b + c;\nif first.a then f = x;\ny = f + 1;",
        {("b", "f"): [2, 5, 6], ("b", "y"): [2, 5, 6, 7]},
        ("y", "y = f + 1;"),
    ),
    "total": (
        "by a;\nif first.a then tot = 0;\ntot + b;",
        {("b", "tot"): [2, 4, 5]},
        ("tot", "tot + b;"),
    ),
}


@pytest.mark.parametrize(
    "body, chains, written", WINDOWS.values(), ids=WINDOWS
)
def test_a_value_kept_across_rows_shows_its_statements(
    tmp_path, body, chains, written
):
    hops = hops_of(tmp_path, step(body))
    assert {k: hops[k][1] for k in chains} == chains
    target, text = written
    assert all(text in hops[k][0] for k in chains if k[1] == target)


def test_a_merge_statement_is_in_the_chain(tmp_path):
    code = (
        "data mart.out;\n"
        " merge src.t(keep=a b) src.u(keep=a d);\n"
        " by a;\n"
        " x = b + d;\n"
        "run;"
    )
    hops = hops_of(tmp_path, code)
    assert hops["d", "x"] == ("x = b + d;", [2, 4])


def test_a_do_header_is_in_the_chain_of_what_reads_its_variable(tmp_path):
    body = "do i = 1 to 2;\n x = a + i;\nend;"
    assert hops_of(tmp_path, step(body))["a", "x"] == ("x = a + i;", [2, 3, 4])


def test_a_hash_look_up_is_in_the_chain(tmp_path):
    code = """data mart.out;
 set src.t;
 if _n_ = 1 then do;
  declare hash h(dataset:'src.h');
  h.defineKey('k');
  h.defineData('d');
  h.defineDone();
 end;
 rc = h.find();
 z = d * 2;
run;
"""
    hops = hops_of(tmp_path, code)
    said = "h.defineDone(); rc = h.find();"
    assert hops["d", "d"] == (said, [2, 3, 7, 9])
    assert hops["d", "z"] == (f"{said} z = d * 2;", [2, 3, 7, 9, 10])
