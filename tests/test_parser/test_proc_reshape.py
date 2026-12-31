"""PROC MEANS/SUMMARY, PROC TRANSPOSE and SQL set operators in DI steps,
through sas-parse on one-step jobs. Expected hops are worked out by hand."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main
from sas_lineage.trace import Tracer

# The step banner makes it a DI job, so the extractors read its code.
_BANNER = """/*=====*
 * Step:            Reshape        A5X.BZ000001 *
 * Transform:       Reshape *
 *=====*/
"""


def parse(tmp_path: Path, code: str) -> dict:
    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "J.sas").write_text(_BANNER + code)
    out = tmp_path / "p.json"
    result = CliRunner().invoke(
        main,
        [
            *("--code-dir", str(tmp_path / "code"), "--estate", "x"),
            *("--output", str(out), "--report", str(tmp_path / "r.json")),
        ],
    )
    assert result.exit_code == 0, result.output
    return json.loads(out.read_text())


def columns(p: dict) -> dict[str, str]:
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in p["tables"]}
    return {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}" for c in p["columns"]
    }


def hops(p: dict) -> set[tuple[str, str]]:
    """(target, source) pairs, as LIB.TABLE.COLUMN."""
    names = columns(p)
    return {
        (names[h["mart_column_id"]], names[h["source_column_id"]])
        for h in p["lineage_chain"]
    }


def into_out(p: dict) -> set[tuple[str, str]]:
    return {
        (
            to.upper().removeprefix("L.OUT."),
            source.upper().removeprefix("L."),
        )
        for to, source in hops(p)
    }


def flags(p: dict) -> list[tuple[str, str]]:
    return [
        (f["reason"], f["context"])
        for f in p["flags"]
        if f["reason"] != "unresolved_libref"  # no LIBNAME in these jobs
    ]


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        (
            "mean(A B) = MA MB max(B) = TOP",
            {("MA", "A"), ("MB", "B"), ("TOP", "B")},
        ),
        ("sum = SA SB", {("SA", "A"), ("SB", "B")}),
        # No names: each statistic keeps its variable's name.
        ("min =", {("A", "A"), ("B", "B")}),
        ("sum(B) =", {("B", "B")}),
    ],
)
def test_summary_statistics_name_their_sources(tmp_path, output, expected):
    p = parse(
        tmp_path,
        "proc summary data = L.IN nway;\n"
        "   class K / missing;\n"
        "   var A B;\n"
        f"   output out = L.OUT (drop = _TYPE_ _FREQ_) {output};\n"
        "run;\n",
    )

    assert into_out(p) == {("K", "IN.K")} | {
        (to, f"IN.{source}") for to, source in expected
    }
    assert flags(p) == []


@pytest.mark.parametrize(
    "body",
    [
        "var A; output out = L.OUT mean = / autoname;",
        "var _numeric_; output out = L.OUT sum =;",
        "output out = L.OUT sum =;",
        "var A; output out = L.OUT idgroup(max(A) out(B) = TOP);",
    ],
)
def test_summary_output_the_code_does_not_name_is_a_gap(tmp_path, body):
    p = parse(tmp_path, f"proc means data = L.IN; class K; {body} run;\n")

    assert hops(p) == set()
    assert flags(p) == [
        ("hand_written_code", "PROC MEANS output OUT not column-traced")
    ]


_TRANSPOSE = (
    "proc transpose data = L.IN out = L.OUT;\n"
    "   by K;\n   id D;\n   var A B;\n   copy C;\nrun;\n"
)
_NAMED = (
    "".join(
        f"%let _OUTPUT1_col{i}_name = {name};\n"
        f"%let _OUTPUT1_col{i}_table = L.OUT;\n"
        for i, name in enumerate(["K", "_NAME_", "C", "MON", "TUE"])
    )
    + "%let _OUTPUT1_col_count = 5;\n"
)


def test_transpose_shows_values_names_and_the_name_column(tmp_path):
    p = parse(tmp_path, _NAMED + _TRANSPOSE)

    assert into_out(p) == {
        ("K", "IN.K"),
        ("C", "IN.C"),
        *((day, f"IN.{v}") for day in ("MON", "TUE") for v in "ABD"),
    }
    assert flags(p) == [
        (
            "dynamic_column_name",
            "PROC TRANSPOSE output OUT: columns named by the values of D; "
            "MON TUE are the names in the step's column macros",
        )
    ]


def test_transpose_columns_nothing_names_are_a_gap(tmp_path):
    """Only the data holds their names: none is invented."""
    p = parse(tmp_path, _TRANSPOSE)

    family = "ONE_NEW_COLUMN_FOR_EACH_VALUE_OF_D"
    assert into_out(p) == {
        ("K", "IN.K"),
        ("C", "IN.C"),
        *((family, f"IN.{v}") for v in "ABD"),
    }
    [column] = [c for c in p["columns"] if c.get("family")]
    assert column["family"] == {"naming": ["d"], "prefix": "", "suffix": ""}
    chosen = [h for h in p["lineage_chain"] if h.get("choosing")]
    named = {c["id"]: c["name"].upper() for c in p["columns"]}
    assert [named[h["source_column_id"]] for h in chosen] == ["D"]
    reasons = [g.gap["reason"] for g in Tracer(p).trail(column["id"]).gaps]
    assert reasons == ["dynamic_column_name"]
    assert flags(p) == [
        (
            "dynamic_column_name",
            "PROC TRANSPOSE output OUT: columns named by the values of D; "
            "the values in them are not traced",
        )
    ]


def sql(tmp_path, query: str) -> set[tuple[str, str]]:
    return into_out(
        parse(tmp_path, f"proc sql; create table L.OUT as {query}; quit;\n")
    )


def test_union_matches_by_position(tmp_path):
    found = sql(tmp_path, "select X, Y from L.A union select Y, X from L.B")

    assert found == {
        ("X", "A.X"),
        ("Y", "A.Y"),
        ("X", "B.Y"),
        ("Y", "B.X"),
    }


def test_union_corr_matches_by_name_and_drops_the_rest(tmp_path):
    found = sql(
        tmp_path,
        "select X, Y, ONLY_A from L.A union corr "
        "select ONLY_B, Y, Z as X from L.B",
    )

    assert found == {
        ("X", "A.X"),
        ("Y", "A.Y"),
        ("X", "B.Z"),
        ("Y", "B.Y"),
    }


def test_outer_union_corr_keeps_the_columns_of_both(tmp_path):
    found = sql(
        tmp_path,
        "select X, ONLY_A from L.A outer union corr "
        "select ONLY_B, X from L.B union all select P, Q, R from L.C",
    )

    assert found == {
        ("X", "A.X"),
        ("ONLY_A", "A.ONLY_A"),
        ("X", "B.X"),
        ("ONLY_B", "B.ONLY_B"),
        # The last branch is positional against all three columns.
        ("X", "C.P"),
        ("ONLY_A", "C.Q"),
        ("ONLY_B", "C.R"),
    }


def test_except_takes_no_value_from_the_second_query(tmp_path):
    found = sql(tmp_path, "select X from L.A except select X from L.B")

    assert found == {("X", "A.X")}


def hand_written(p: dict) -> list[str]:
    return [c for reason, c in flags(p) if reason == "hand_written_code"]


@pytest.mark.parametrize(
    ("first", "later", "expected"),
    [
        (
            "select '' as k1, '' as k1, a from L.X",
            "select b, c, d from L.Y",
            {("P", "Y.b"), ("Q", "Y.c"), ("R", "X.a"), ("R", "Y.d")},
        ),
        (
            "select ., ., a from L.X",
            "select b, c, d from L.Y",
            {("P", "Y.b"), ("Q", "Y.c"), ("R", "X.a"), ("R", "Y.d")},
        ),
        (
            "select x.id, y.id, '' from L.X x, L.Y y",
            "select m, n, o from L.Z",
            {
                ("P", "X.id"),
                ("Q", "Y.id"),
                ("P", "Z.m"),
                ("Q", "Z.n"),
                ("R", "Z.o"),
            },
        ),
    ],
)
def test_equal_names_in_the_first_query_keep_their_positions(
    tmp_path, first, later, expected
):
    p = parse(
        tmp_path,
        f"proc sql; insert into L.OUT (P, Q, R) {first} union all {later};"
        " quit;\n",
    )

    assert {(t, s.upper()) for t, s in into_out(p)} == {
        (t, s.upper()) for t, s in expected
    }


def test_a_longer_later_query_is_still_flagged(tmp_path):
    p = parse(
        tmp_path,
        "proc sql; insert into L.OUT (P) select a from L.X union all "
        "select b, c from L.Y; quit;\n",
    )

    assert into_out(p) == {("P", "X.A"), ("P", "Y.B")}
    assert any("shorter" in c for c in hand_written(p))


_STAR = "`*` over columns"
# The job writes X and Y first, so their columns are known.
_KNOWN = (
    "proc sql; create table L.X as select a, b from L.RAW1; quit;\n"
    "proc sql; create table L.Y as select c, a from L.RAW2; quit;\n"
)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        (
            "select a, b from L.X union corr select * from L.Y",
            {("A", "X.A"), ("A", "Y.A")},
        ),
        (
            "select * from L.X union corr select c, a from L.Y",
            {("A", "X.A"), ("A", "Y.A")},
        ),
        (
            "select * from L.X union select c, a from L.Y",
            {("A", "X.A"), ("B", "X.B"), ("A", "Y.C"), ("B", "Y.A")},
        ),
        (
            "select t.* from L.X t outer union corr select * from L.Y",
            {("A", "X.A"), ("B", "X.B"), ("A", "Y.A"), ("C", "Y.C")},
        ),
    ],
)
def test_a_star_over_known_columns_is_expanded(tmp_path, query, expected):
    p = parse(
        tmp_path,
        f"{_KNOWN}proc sql; create table L.OUT as {query}; quit;\n",
    )

    found = {(t, s) for t, s in into_out(p) if t in "ABC"}
    assert {(t, s) for t, s in found if s.startswith(("X.", "Y."))} == expected
    assert not [c for c in hand_written(p) if _STAR in c]


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        (
            "select a, b from L.X union corr select * from L.Y",
            {("A", "X.A"), ("B", "X.B")},
        ),
        ("select * from L.X union corr select c, d from L.Y", set()),
        ("select * from L.X union select c, d from L.Y", set()),
        (
            "select * from L.X outer union corr select c from L.Y",
            {("C", "Y.C")},
        ),
        (
            "select a, * from L.X union select c, d from L.Y",
            {("A", "X.A"), ("A", "Y.C")},
        ),
        (
            "select a, b from L.X union select c, * from L.Y",
            {("A", "X.A"), ("B", "X.B"), ("A", "Y.C")},
        ),
    ],
)
def test_a_star_over_unknown_columns_is_flagged(tmp_path, query, expected):
    assert sql(tmp_path, query) == expected
    p = json.loads((tmp_path / "p.json").read_text())
    assert [c for c in hand_written(p) if _STAR in c]


@pytest.mark.parametrize(
    ("data", "out", "expected"),
    [
        ("(rename=(z=a))", "", {("K", "K"), ("SA", "Z")}),
        ("(where=(a > 0) keep=k a)", "", {("K", "K"), ("SA", "A")}),
        ("", "(rename=(sa=total))", {("K", "K"), ("TOTAL", "A")}),
        ("", "(drop=k)", {("SA", "A")}),
        ("", "(keep=sa rename=(sa=total))", {("TOTAL", "A")}),
    ],
)
def test_summary_statistics_follow_data_set_options(
    tmp_path, data, out, expected
):
    p = parse(
        tmp_path,
        f"proc means data = L.IN{data} nway;\n   class K;\n   var A;\n"
        f"   output out = L.OUT{out} sum = SA;\nrun;\n",
    )

    assert into_out(p) == {(t, f"IN.{s}") for t, s in expected}


@pytest.mark.parametrize(
    ("data", "out"),
    [
        ("(rename=(x1-x3=a b c))", ""),
        ("(keep=K)", ""),
        ("", "(drop=s:)"),
        ("", "(rename=&renames)"),
    ],
)
def test_summary_options_that_are_not_certain_are_a_gap(tmp_path, data, out):
    p = parse(
        tmp_path,
        f"proc means data = L.IN{data}; class K; var A;\n"
        f"output out = L.OUT{out} sum = SA; run;\n",
    )

    assert hops(p) == set()
    assert hand_written(p) == ["PROC MEANS output OUT not column-traced"]


@pytest.mark.parametrize(
    ("options", "name_column"),
    [
        ("(rename=(_name_=metric))", set()),
        ("(drop=_name_)", set()),
    ],
)
def test_transpose_follows_data_set_options(tmp_path, options, name_column):
    p = parse(
        tmp_path,
        "proc transpose data = L.IN(rename=(z=k)) "
        f"out = L.OUT{options};\n   by K;\n   var A B;\nrun;\n",
    )

    assert into_out(p) == {("K", "IN.Z")} | {
        (t, f"IN.{s}") for t, s in name_column
    } | {("ONE_NEW_COLUMN_FOR_EACH_ROW_OF_INPUT", f"IN.{v}") for v in "AB"}


def test_transpose_without_macros_says_the_values_are_not_traced(tmp_path):
    p = parse(tmp_path, _TRANSPOSE)

    ((_, context),) = flags(p)
    assert "values in them are not traced" in context


@pytest.mark.parametrize(
    ("statements", "weighted"),
    [
        ("var A B; weight W;", {"MA", "MB"}),
        ("var A B / weight = W;", {"MA", "MB"}),
        ("var A / weight=W; var B;", {"MA"}),
    ],
)
def test_a_weight_feeds_the_statistics_it_weights(
    tmp_path, statements, weighted
):
    p = parse(
        tmp_path,
        f"proc means data = L.IN; {statements}\n"
        "output out = L.OUT mean(A B) = MA MB max(A) = TOP n(A) = HOWMANY;\n"
        "run;\n",
    )

    assert {t for t, s in into_out(p) if s == "IN.W"} == weighted


def test_freq_and_type_say_they_have_no_source_column(tmp_path):
    p = parse(
        tmp_path,
        "proc means data = L.IN; class K; var A;\n"
        "output out = L.OUT sum = SA; run;\n",
    )

    assert flags(p) == [
        (
            "hand_written_code",
            "PROC MEANS output OUT: _TYPE_ _FREQ_ are generated; they have "
            "no source column",
        )
    ]


def test_freq_comes_from_the_freq_variable(tmp_path):
    p = parse(
        tmp_path,
        "proc means data = L.IN; var A; freq F;\n"
        "output out = L.OUT (drop = _TYPE_) sum = SA n = N; run;\n",
    )

    assert into_out(p) == {
        ("SA", "IN.A"),
        ("SA", "IN.F"),
        ("N", "IN.A"),
        ("N", "IN.F"),
        ("_FREQ_", "IN.F"),
    }


def test_transpose_labels_come_from_the_var_columns(tmp_path):
    p = parse(
        tmp_path,
        "proc transpose data = L.IN out = L.OUT label = WHAT;\n"
        "   var A;\nrun;\n",
    )

    assert into_out(p) == {
        ("WHAT", "IN.A"),
        ("ONE_NEW_COLUMN_FOR_EACH_ROW_OF_INPUT", "IN.A"),
    }


_SET_INPUTS = (
    "proc sql; create table L.X as select a, b from L.RAW1; quit;\n"
    "proc sql; create table L.Y as select a, c from L.RAW2; quit;\n"
)


def set_into_out(p: dict) -> set[tuple[str, str]]:
    return {(t, s) for t, s in into_out(p) if s.startswith(("X.", "Y."))}


@pytest.mark.parametrize(
    ("inputs", "expected"),
    [
        (
            "L.X (keep=a b) L.Y (keep=a c)",
            {("A", "X.A"), ("B", "X.B"), ("A", "Y.A"), ("C", "Y.C")},
        ),
        (
            "L.X (drop=b) L.Y (rename=(c=b))",
            {("A", "X.A"), ("A", "Y.A"), ("B", "Y.C")},
        ),
        (
            "L.X (keep=a b rename=(a=z)) L.Y (keep=c)",
            {("Z", "X.A"), ("B", "X.B"), ("C", "Y.C")},
        ),
    ],
)
def test_set_of_several_inputs_takes_what_each_gives(
    tmp_path, inputs, expected
):
    p = parse(tmp_path, f"{_SET_INPUTS}data L.OUT;\n   set {inputs};\nrun;\n")

    assert set_into_out(p) == expected


def test_set_output_drop_keeps_its_columns_out(tmp_path):
    p = parse(
        tmp_path,
        f"{_SET_INPUTS}data L.OUT (drop=c);\n"
        "   set L.X (keep=a b) L.Y (keep=a c);\n   drop b;\nrun;\n",
    )

    assert set_into_out(p) == {("A", "X.A"), ("A", "Y.A")}


@pytest.mark.parametrize(
    "inputs",
    ["L.X (keep=a) L.UNSEEN (drop=z)", "L.X (keep=a) L.UNSEEN"],
)
def test_set_input_of_unknown_columns_is_flagged(tmp_path, inputs):
    p = parse(tmp_path, f"{_SET_INPUTS}data L.OUT;\n   set {inputs};\nrun;\n")

    assert set_into_out(p) == {("A", "X.A")}
    assert any("not all known" in c for c in hand_written(p))


# -- a `*` outside a set operation ----------------------------------------


def starred(p: dict) -> bool:
    return any(_STAR in c for c in hand_written(p))


def from_x_y(p: dict) -> set[tuple[str, str]]:
    return {(t, s) for t, s in into_out(p) if s.startswith(("X.", "Y."))}


@pytest.mark.parametrize(
    ("statement", "expected"),
    [
        (
            "create table L.OUT as select * from L.X",
            {("A", "X.A"), ("B", "X.B")},
        ),
        ("insert into L.OUT (p) select * from L.X(drop=a)", {("P", "X.B")}),
        (
            "create table L.OUT as select distinct * from L.X",
            {("A", "X.A"), ("B", "X.B")},
        ),
        # A table keeps the first column of a name.
        (
            "create table L.OUT as select t.*, u.* from L.X t, L.Y u",
            {("A", "X.A"), ("B", "X.B"), ("C", "Y.C")},
        ),
        (
            "create table L.OUT as select t.*, u.c as b from L.X t, L.Y u",
            {("A", "X.A"), ("B", "X.B")},
        ),
        # An INSERT goes by position, repeated names and all.
        (
            "insert into L.OUT (p, q, r) select t.*, u.c from L.X t, L.Y u",
            {("P", "X.A"), ("Q", "X.B"), ("R", "Y.C")},
        ),
        (
            "insert into L.OUT (p, q, r, s) select * from L.X t, L.Y u "
            "where t.a = u.a and (t.b > 0)",
            {("P", "X.A"), ("Q", "X.B"), ("R", "Y.C"), ("S", "Y.A")},
        ),
    ],
)
def test_a_single_star_over_known_columns_is_expanded(
    tmp_path, statement, expected
):
    p = parse(tmp_path, f"{_KNOWN}proc sql; {statement}; quit;\n")

    assert from_x_y(p) == expected
    assert not starred(p)


@pytest.mark.parametrize(
    ("statement", "expected"),
    [
        (
            "insert into L.OUT (p, q, r) select t.*, u.c from L.V t, L.W u",
            set(),
        ),
        (
            "insert into L.OUT (p, q) select d, t.* from L.V t",
            {("P", "V.D")},
        ),
        ("create table L.OUT as select d, t.* from L.V t", {("D", "V.D")}),
        ("create table L.OUT as select * from L.V", set()),
        # An inline view's columns are not looked into.
        (
            "insert into L.OUT (p, q) select t.a, u.* from L.X t, "
            "(select c from L.Y) u",
            {("P", "X.A")},
        ),
    ],
)
def test_a_single_star_that_cannot_be_expanded_is_flagged(
    tmp_path, statement, expected
):
    p = parse(tmp_path, f"{_KNOWN}proc sql; {statement}; quit;\n")

    assert into_out(p) >= expected
    assert {(t, s) for t, s in into_out(p) if t in "PQRD"} == expected
    assert starred(p)


def test_a_table_made_from_an_unknown_star_has_no_known_shape(tmp_path):
    p = parse(
        tmp_path,
        "proc sql; create table L.MID as select d, t.* from L.V t; quit;\n"
        "proc sql; create table L.OUT as select * from L.MID; quit;\n",
    )

    assert {t for t, _ in into_out(p)} == {"L.MID.D"}
    assert starred(p)


# -- variable lists the code does not write out ---------------------------

_W = (
    "proc sql; create table L.W as select x1, x2, y from L.RAW1; quit;\n"
    "proc sql; create table L.B as select z from L.RAW2; quit;\n"
)


def data_out(tmp_path, step: str) -> tuple[set[tuple[str, str]], list[str]]:
    p = parse(tmp_path, f"{_W}{step}\n")
    found = {(t, s) for t, s in into_out(p) if s.startswith(("W.", "B."))}
    return found, [c for c in hand_written(p) if "variable list" in c]


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        ("data L.OUT; set L.W(drop=x1-x2); run;", {("Y", "W.Y")}),
        (
            "data L.OUT; set L.W L.B(keep=z); drop x1-x2; run;",
            {("Y", "W.Y"), ("Z", "B.Z")},
        ),
        (
            "data L.OUT; set L.W(keep=x1-x2) L.B(keep=z); run;",
            {("X1", "W.X1"), ("X2", "W.X2"), ("Z", "B.Z")},
        ),
        (
            "data L.OUT(drop=x1 - x2); set L.W(rename=(y=k)); run;",
            {("K", "W.Y")},
        ),
    ],
)
def test_a_numbered_range_is_written_out(tmp_path, step, expected):
    assert data_out(tmp_path, step) == (expected, [])


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        ("data L.OUT; set L.W(drop=x1--x2); run;", set()),
        ("data L.OUT; set L.W(rename=(x1--x2=a1-a2)); run;", set()),
        ("data L.OUT; set L.W(drop=&gone); run;", set()),
        ("data L.OUT(drop=_numeric_); set L.W(keep=y); run;", set()),
    ],
)
def test_a_list_that_cannot_be_written_out_gives_no_hop(
    tmp_path, step, expected
):
    found, flagged = data_out(tmp_path, step)

    assert found == expected
    assert flagged


@pytest.mark.parametrize(
    "step",
    [
        "data L.OUT; set L.W(rename=(x1-x2=a1-a2)); run;",
        "data L.OUT; set L.W(keep=x1 x2 y); rename x1 - x2 = a1 - a2; run;",
        "data L.OUT(rename=(x1-x2=a1-a2)); set L.W(keep=x1 x2 y); run;",
    ],
)
def test_a_renamed_numbered_range_keeps_the_other_columns(tmp_path, step):
    assert data_out(tmp_path, step) == (
        {("A1", "W.X1"), ("A2", "W.X2"), ("Y", "W.Y")},
        [],
    )


@pytest.mark.parametrize("sources", ["L.a(keep=x y:)", "L.a(keep=x y:) L.B"])
def test_a_named_column_beside_a_prefix_is_certain(tmp_path, sources):
    p = parse(tmp_path, f"data L.OUT; set {sources}; run;\n")

    assert ("X", "A.X") in {(t, s) for t, s in into_out(p)}
    assert any("variable list" in c for _, c in flags(p))


def test_an_assignment_reading_a_prefixed_column_keeps_its_source(tmp_path):
    p = parse(tmp_path, "data L.OUT; set L.a(keep=x y:); z = y1; run;\n")

    assert into_out(p) >= {("X", "A.X"), ("Z", "A.Y1")}


def test_means_and_transpose_write_out_a_numbered_range(tmp_path):
    p = parse(
        tmp_path,
        "proc means data = L.IN(keep=a1-a2); var a1-a2;\n"
        "output out = L.OUT (drop=_type_ _freq_) sum = s1 s2; run;\n",
    )

    assert into_out(p) == {("S1", "IN.A1"), ("S2", "IN.A2")}


# -- a prefix is applied by name match ------------------------------------

_XY = {("X", "a.X"), ("Y", "a.Y")}


def from_a(tmp_path, step: str) -> tuple[set[tuple[str, str]], list[str]]:
    p = parse(tmp_path, f"{step}\n")
    found = {
        (t, s.replace("A.", "a."))
        for t, s in into_out(p)
        if s.startswith("A.")
    }
    return found, hand_written(p)


@pytest.mark.parametrize(
    "step",
    [
        "data L.OUT; set L.a(keep=x y); drop _:; run;",
        "data L.OUT; set L.a(keep=x y zz drop=z:); run;",
        "data L.OUT(drop=q:) L.OUT2; set L.a(keep=x y); run;",
        "data L.OUT; set L.a(keep=x y zz); drop z:; run;",
        "data L.OUT; set L.a(keep=x y); drop /* a - b */ zz; run;",
        "data L.OUT; set L.a(keep=x y rename=(x=q /* a: b */)); run;",
    ],
)
def test_a_dropped_prefix_leaves_the_other_columns(tmp_path, step):
    found, flagged = from_a(tmp_path, step)

    assert {s for _, s in found} == {"a.X", "a.Y"}
    assert not flagged


@pytest.mark.parametrize(
    ("step", "expected"),
    [
        ("data L.OUT; set L.W(drop=x:) L.B(keep=z); run;", {("Y", "W.Y")}),
        (
            "data L.OUT; set L.W(keep=x:); run;",
            {("X1", "W.X1"), ("X2", "W.X2")},
        ),
        (
            "data L.OUT(keep=x:); set L.W; run;",
            {("X1", "W.X1"), ("X2", "W.X2")},
        ),
        (
            "data L.OUT; set L.W; keep y x2:; run;",
            {("Y", "W.Y"), ("X2", "W.X2")},
        ),
        (
            "data L.OUT; set L.W(keep=x1 y); drop x:; run;",
            {("Y", "W.Y")},
        ),
        ("data L.OUT; set L.W(keep=y); keep y:; run;", {("Y", "W.Y")}),
    ],
)
def test_a_prefix_over_a_known_shape(tmp_path, step, expected):
    found, flagged = data_out(tmp_path, step)

    assert {(t, s) for t, s in found if s.startswith("W.")} == expected
    assert not flagged


@pytest.mark.parametrize(
    "step",
    [
        "data L.OUT; set L.a(keep=x:); run;",
        "data L.OUT(keep=x:); set L.a; run;",
    ],
)
def test_a_kept_prefix_over_an_unknown_shape_is_flagged(tmp_path, step):
    found, flagged = from_a(tmp_path, step)

    assert found == set()
    assert flagged


# -- which table an expanded `*` reads ------------------------------------

_TWO = (
    "proc sql;\n"
    " create table L.X as select a, b from L.S;\n"
    " create table M.X as select c, d from L.T;\n"
    " create table L.Y as select b, c from L.U;\n"
    "quit;\n"
)


def read_of(tmp_path, query: str) -> tuple[dict[str, str], list[str]]:
    p = parse(
        tmp_path, f"{_TWO}proc sql; create table L.OUT as {query}; quit;\n"
    )
    found = {
        h[0].removeprefix("L.OUT."): h[1]
        for h in hops(p)
        if h[0].startswith("L.OUT.")
    }
    return found, hand_written(p)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        (
            "select a.*, b.d as e from L.X a, M.X b",
            {"A": "L.X.A", "B": "L.X.B", "E": "M.X.D"},
        ),
        (
            "select * from L.X a, M.X b",
            {"A": "L.X.A", "B": "L.X.B", "C": "M.X.C", "D": "M.X.D"},
        ),
        (
            "select a.*, x.c from L.X a, L.Y x",
            {"A": "L.X.A", "B": "L.X.B", "C": "L.Y.C"},
        ),
        ("select * from L.X a, L.X b", {"A": "L.X.A", "B": "L.X.B"}),
        ("select distinct a, b from L.X", {"A": "L.X.A", "B": "L.X.B"}),
    ],
)
def test_a_star_reads_the_table_its_alias_names(tmp_path, query, expected):
    found, flagged = read_of(tmp_path, query)

    assert found == expected
    assert not flagged


def test_a_star_over_two_tables_of_one_name_is_flagged(tmp_path):
    found, flagged = read_of(tmp_path, "select * from L.X, M.X")

    assert found == {}
    assert flagged


def test_a_star_over_an_unnamed_column_is_flagged(tmp_path):
    p = parse(
        tmp_path,
        "proc sql; create table L.MID as select a, a*2 from L.S; quit;\n"
        "proc sql; insert into L.OUT (p, q) select * from L.MID; quit;\n",
    )

    assert not {(t, s) for t, s in into_out(p) if t in "PQ"}
    assert starred(p)
