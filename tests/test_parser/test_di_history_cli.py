"""DATA steps as the history, date and check transforms write them (#238)."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main

# The box DI puts above a step: under it the step's code is read as DI's own.
BANNER = f"""\
/*{"=" * 74}*
 * Step:            Check                        A5TEST01.BZ000001 *
 * Transform:       Data Validation *
 *{"=" * 74}*/
"""


def parse(tmp_path, code):
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "J.sas").write_text(code)
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            *("--code-dir", str(tmp_path / "code")),
            *("--output", str(out)),
            *("--report", str(tmp_path / "r.json")),
        ],
    )
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text())


def names(p):
    tables = {t["id"]: t["name"] for t in p["tables"]}
    return {
        c["id"]: f"{tables[c['table_id']]}.{c['name'].upper()}"
        for c in p["columns"]
    }


def hops(p):
    n = names(p)
    return {
        (n[h["mart_column_id"]], n[h["source_column_id"]])
        for h in p["lineage_chain"]
    }


def said(p):
    n = names(p)
    return [
        (n.get(f["ref_id"].split(":")[-1]), f["context"]) for f in p["flags"]
    ]


def test_a_date_literal_is_not_a_column(tmp_path):
    p = parse(
        tmp_path,
        BANNER + "data L.OUT;\n set L.IN (keep = A);\n"
        " if A then E = '31DEC9999'd;\n else E = '00:00't;\nrun;\n",
    )

    assert hops(p) == {("OUT.A", "IN.A"), ("OUT.E", "IN.A")}


def test_a_value_replaced_under_a_condition_is_still_kept(tmp_path):
    p = parse(
        tmp_path,
        BANNER + "data L.OUT;\n set L.IN (keep = K A B);\n"
        " if missing(A) then A = K;\n"
        " if missing(B) then B = 'Unknown';\nrun;\n",
    )

    assert hops(p) == {
        ("OUT.K", "IN.K"),
        ("OUT.A", "IN.A"),
        ("OUT.A", "IN.K"),
        ("OUT.B", "IN.B"),
    }


def test_a_value_every_branch_replaces_is_not_kept(tmp_path):
    p = parse(
        tmp_path,
        BANNER + "data L.OUT;\n set L.IN (keep = K A);\n"
        " if missing(A) then A = K;\n else A = 'x';\nrun;\n",
    )

    # A is not kept, but it chooses the value
    assert hops(p) == {
        ("OUT.K", "IN.K"),
        ("OUT.A", "IN.K"),
        ("OUT.A", "IN.A"),
    }


def test_a_key_from_a_counter_says_it_has_no_source_column(tmp_path):
    p = parse(
        tmp_path,
        BANNER + "data L.OUT;\n set L.IN (keep = K SK);\n"
        " retain nxt 0;\n"
        " if missing(SK) then do;\n  nxt + 1;\n  SK = nxt;\n end;\n"
        " drop nxt;\nrun;\n",
    )

    assert hops(p) == {("OUT.K", "IN.K"), ("OUT.SK", "IN.SK")}
    assert "OUT.NXT" not in names(p).values()
    assert (
        "OUT.SK",
        "SK is a value the step makes by counting rows; a new value has "
        "no source column",
    ) in said(p)


def test_a_running_total_is_not_called_a_key(tmp_path):
    p = parse(
        tmp_path,
        BANNER + "data L.OUT;\n set L.IN (keep = A);\n"
        " tot + A;\n T = tot;\nrun;\n",
    )

    assert not [c for _, c in said(p) if "counting rows" in c]


def test_an_update_to_a_constant_is_flagged(tmp_path):
    p = parse(
        tmp_path,
        BANNER + "proc sql;\n create table L.OUT as select A from L.IN;\n"
        " update L.OUT set A = 0;\nquit;\n",
    )

    assert "OUT.A" in [column for column, _ in said(p)]


@pytest.mark.parametrize(
    "body",
    [
        " if missing(A) then delete;\n else A = K;\n",
        " select;\n  when (missing(A)) delete;\n  otherwise A = K;\n end;\n",
        " select;\n  when (A = '') A = K;\n  otherwise delete;\n end;\n",
        " if missing(A) then do; delete; end;\n else A = K;\n",
    ],
)
def test_a_branch_that_deletes_the_row_keeps_no_old_value(tmp_path, body):
    p = parse(
        tmp_path,
        BANNER + f"data L.OUT;\n set L.IN (keep = K A);\n{body}run;\n",
    )

    assert hops(p) == {("OUT.K", "IN.K"), ("OUT.A", "IN.K")}


def test_a_row_written_before_a_delete_keeps_its_value(tmp_path):
    p = parse(
        tmp_path,
        BANNER + "data L.OUT;\n set L.IN (keep = K A);\n"
        " if missing(K) then do; output; delete; end;\n"
        " else A = K;\n output;\nrun;\n",
    )

    assert ("OUT.A", "IN.A") in hops(p)


def test_a_rename_applies_to_an_assigned_name(tmp_path):
    p = parse(
        tmp_path,
        BANNER + "data L.OUT;\n set L.IN (keep = K A);\n"
        " if missing(A) then A = K;\n rename A = Z;\nrun;\n",
    )

    assert hops(p) == {
        ("OUT.K", "IN.K"),
        ("OUT.Z", "IN.A"),
        ("OUT.Z", "IN.K"),
    }


SHAPE = "data L.IN;\n set L.RAW (keep = A B C);\nrun;\n"


def sorted_hops(tmp_path, proc, shape=SHAPE):
    p = parse(tmp_path, shape + proc + "\n by A;\nrun;\n")
    return {(o, i) for o, i in hops(p) if o.startswith("S.")}


@pytest.mark.parametrize(
    ("proc", "want"),
    [
        ("data=L.IN (keep=A B) out=L.S;", {"A": "A", "B": "B"}),
        ("data=L.IN out=L.S (keep=A B);", {"A": "A", "B": "B"}),
        ("data=L.IN (drop=C) out=L.S;", {"A": "A", "B": "B"}),
        ("data=L.IN out=L.S (drop=A B);", {"C": "C"}),
        (
            "data=L.IN (rename=(B=Z) where=(C in (1,2))) out=L.S;",
            {"A": "A", "Z": "B", "C": "C"},
        ),
        (
            "data=L.IN (keep=A B rename=(B=Y)) out=L.S (rename=(Y=Z) drop=A);",
            {"Z": "B"},
        ),
    ],
)
def test_a_sort_honours_keep_drop_and_rename(tmp_path, proc, want):
    got = sorted_hops(tmp_path, "proc sort " + proc)

    assert got == {(f"S.{o}", f"IN.{i}") for o, i in want.items()}


@pytest.mark.parametrize(
    "proc",
    ["data=L.IN (keep=A B) out=L.S;", "data=L.IN out=L.S (keep=A B);"],
)
def test_a_sort_of_an_unknown_table_passes_its_kept_columns(tmp_path, proc):
    got = sorted_hops(tmp_path, "proc sort " + proc, shape="")

    assert got == {("S.A", "IN.A"), ("S.B", "IN.B")}


@pytest.mark.parametrize(
    "body",
    [
        " n + 1;\n SEQ = n;\n",
        " retain n 0;\n n = n + 1;\n SEQ = n;\n",
    ],
)
def test_a_running_count_is_a_value_made_by_counting_rows(tmp_path, body):
    p = parse(
        tmp_path,
        BANNER + f"data L.OUT;\n set L.IN (keep = A);\n{body}run;\n",
    )

    assert (
        "OUT.SEQ",
        "SEQ is a value the step makes by counting rows; a new value has "
        "no source column",
    ) in said(p)
