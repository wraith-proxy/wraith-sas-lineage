"""DATA step forms that end in a trace, or in a Gap where SAS's rules or
the code do not settle the answer. Every program is invented."""

import pytest

from tests.test_parser.test_user_program_lineage import hops, parse

TABLES = """\
libname mart '/m';
data work.d1; k = 1; v = 2; run;
data work.d2; k = 1; w = 2; run;
"""
FILE = "data mart.t; infile '/x/trips.txt'; "


def of(p: dict, table: str) -> dict[str, set[str]]:
    found: dict = {}
    for target, source in hops(p):
        name, column = target.rsplit(".", 1)
        if name == table:
            found.setdefault(column, set()).add(source)
    return found


def run(tmp_path, code: str) -> dict:
    return parse(tmp_path, {"j.sas": TABLES + code})


def columns(p: dict, table: str) -> set[str]:
    ids = {
        t["id"]
        for t in p["tables"]
        if f"{t['libref']}.{t['name']}".lower() == table
    }
    return {c["name"].lower() for c in p["columns"] if c["table_id"] in ids}


@pytest.mark.parametrize("goto", ["goto skip", "go to skip"])
def test_a_forward_goto_skips_what_is_before_its_label(tmp_path, goto):
    p = run(
        tmp_path,
        f"data mart.t; set work.d1; if v > 0 then {goto}; x = k; "
        "skip: y = k; run;",
    )

    assert of(p, "mart.t")["x"] == {"work.d1.k", "work.d1.v"}
    assert of(p, "mart.t")["y"] == {"work.d1.k"}
    assert p["gaps"] == []


def test_a_goto_with_no_condition_leaves_dead_code(tmp_path):
    p = run(
        tmp_path,
        "data mart.t; set work.d1; x = v; goto s; x = k; s: y = k; run;",
    )

    assert of(p, "mart.t")["x"] == {"work.d1.v"}
    assert p["gaps"] == []


def test_a_goto_to_a_section_after_return(tmp_path):
    p = run(
        tmp_path,
        "data mart.t; set work.d1; if v = . then do; z = 1; goto bad; end; "
        "x = v; return; bad: y = k; return; run;",
    )

    assert of(p, "mart.t")["x"] == {"work.d1.v"}
    assert "work.d1.k" in of(p, "mart.t")["y"]
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "body",
    [
        "again: n = sum(n, v); if n < 3 then goto again;",
        "do i = 1 to 2; if v then goto s; x = v; end; s: y = k;",
        "if k then goto a; if v then goto b; x = v; a: y = k; b: z = v;",
    ],
)
def test_a_goto_that_is_not_followed_stays_a_gap(tmp_path, body):
    p = run(tmp_path, f"data mart.t; set work.d1; {body} run;")

    assert p["gaps"]


def test_a_file_read_with_the_input_buffer(tmp_path):
    p = run(
        tmp_path,
        FILE + "input id $; a = scan(_infile_, 2); b = _infile_; run;",
    )

    assert of(p, "mart.t") == {
        "id": {"file./x/trips.txt.id"},
        "a": {"file./x/trips.txt._infile_"},
        "b": {"file./x/trips.txt._infile_"},
    }
    assert columns(p, "mart.t") == {"id", "a", "b"}
    assert p["gaps"] == []


def test_a_bare_input_fills_the_buffer(tmp_path):
    p = run(tmp_path, FILE + "input; a = substr(_infile_, 1, 4); run;")

    assert of(p, "mart.t") == {"a": {"file./x/trips.txt._infile_"}}
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "code",
    [
        FILE
        + "input @; _infile_ = tranwrd(_infile_, 'a', 'b'); input c; run;",
        "data mart.t; input; a = _infile_; datalines;\nx\n;\nrun;",
    ],
)
def test_a_buffer_that_is_not_the_file_line_stays_a_gap(tmp_path, code):
    p = run(tmp_path, code)

    assert p["gaps"]
    assert not any("_infile_" in source for _, source in hops(p))


@pytest.mark.parametrize("reads", ["set d:", "set work.d:", "set D:"])
def test_a_prefix_list_reads_every_table_made_with_it(tmp_path, reads):
    p = run(tmp_path, f"data mart.t; {reads}; run;")

    assert of(p, "mart.t") == {
        "k": {"work.d1.k", "work.d2.k"},
        "v": {"work.d1.v"},
        "w": {"work.d2.w"},
    }
    assert not {t["name"].lower() for t in p["tables"]} & {"d"}
    assert p["gaps"] == []


@pytest.mark.parametrize(
    "code",
    [
        "data mart.t; set mart.d:; run;",
        "data mart.t; set zz:; run;",
        "proc datasets lib=work; delete d2; quit; data mart.t; set d:; run;",
        "data mart.u; set work.d1; call execute('x'); run; "
        "data mart.t; set d:; run;",
    ],
)
def test_a_prefix_list_whose_members_are_not_certain(tmp_path, code):
    p = run(tmp_path, code)

    assert any("prefix" in g["context"] for g in p["gaps"])


def test_modify_rename_writes_the_column_of_the_table(tmp_path):
    p = run(
        tmp_path,
        "data work.d1; modify work.d1(rename=(v=z)) work.d2; by k; "
        "z = w; run;",
    )

    assert of(p, "work.d1")["v"] == {"work.d1.v", "work.d2.w"}
    assert columns(p, "work.d1") == {"k", "v"}
    assert p["gaps"] == []


def test_modify_rename_of_a_table_with_unknown_columns(tmp_path):
    p = run(
        tmp_path,
        "data mart.m; modify mart.m(rename=(v=z)); z = k + 1; run;",
    )

    assert of(p, "mart.m") == {"v": {"mart.m.k"}}
    assert "z" not in columns(p, "mart.m")
    assert any("modify" in g["context"] for g in p["gaps"])


@pytest.mark.parametrize("sign", ["!", "\u00a6"])
def test_the_other_signs_for_or_and_joining_text(tmp_path, sign):
    parsed = run(
        tmp_path,
        f"data work.o; set r.a(where=(x=1 {sign} y=2));\n"
        f"  where x=1 {sign} y=2;\n"
        f"  if x=1 {sign} z=2 then f=c {sign}{sign} d; keep x f; run;\n",
    )
    assert parsed["gaps"] == []
    assert of(parsed, "work.o")["f"] >= {"r.a.c", "r.a.d", "r.a.z"}


# `!=` is not equal: its `!` is not the `!` that means or. The columns of
# `r.a` are not known, so these are read for their columns only
@pytest.mark.parametrize(
    "code",
    [
        "proc sql; create table work.o as select x format=8. label='z',\n"
        "  case when a != 1 then b else c end as f from r.a(where=(d != 2))\n"
        "  where calculated f ? 'q' and e != 1 order by x; quit;\n",
        "proc sql; select a into :m from r.a where b != 1; quit;\n",
        "data work.o; set r.a; by k; if first.k; where x != ' '; run;\n",
        "data work.o; set r.a(where=(d != 2)); by k; if first.k; run;\n",
        "data work.o; set r.a; by k; if first.k then z=1;\n"
        "  if a != 1 and b !=: 'q' then m = n; run;\n",
    ],
)
def test_not_equal_written_with_an_exclamation_mark(tmp_path, code):
    (tmp_path / "ne").mkdir()
    p = run(tmp_path, code)
    written_ne = run(tmp_path / "ne", code.replace("!=", "ne"))

    assert hops(p) == hops(written_ne)
    assert [g["reason"] for g in p["gaps"]] == [
        g["reason"] for g in written_ne["gaps"]
    ]


@pytest.mark.parametrize(
    "statement",
    [
        "dm 'log;clear'",
        "x 'cp a b'",
        "x",
        "goptions reset=all",
        "ods listing close",
        "title1 'a'",
        "skip 2",
        "page",
        "lock work.d2",
        "sasfile work.d2 load",
        "sysecho 'here'",
        "catname work.c (work.a work.b)",
        "checkpoint execute_always",
        "dm /* c */ 'log;clear'",
    ],
)
def test_a_global_statement_is_no_part_of_a_step(tmp_path, statement):
    p = run(
        tmp_path,
        f"data mart.t; set work.d1; {statement}; run;\n"
        f"data mart.u; set work.d1; if k then do; {statement}; end; run;\n"
        f"proc sort data=work.d1 out=mart.s; {statement}; by k; run;\n"
        f"proc means data=work.d1; {statement}; var v; "
        "output out=mart.m sum=total; run;\n",
    )

    for table in ("mart.t", "mart.u", "mart.s"):
        assert of(p, table) == {"k": {"work.d1.k"}, "v": {"work.d1.v"}}
    assert of(p, "mart.m")["total"] == {"work.d1.v"}
    assert p["gaps"] == []


@pytest.mark.parametrize("name", ["dm", "x", "page", "skip", "lock"])
def test_a_variable_named_like_a_global_statement(tmp_path, name):
    p = run(
        tmp_path,
        f"data mart.t; set work.d1; {name} = v; {name} + k; run;",
    )

    assert of(p, "mart.t")[name] == {"work.d1.v", "work.d1.k"}


@pytest.mark.parametrize(
    "statement",
    [
        "endsas",
        "ods output summary=work.o",
        "libname mart '/n'",
        "page : set work.d2",
        "skip: set work.d2",
        "options /* a */ : set work.d2",
    ],
)
def test_a_statement_that_is_not_passed_over_stays_a_gap(tmp_path, statement):
    p = run(tmp_path, f"data mart.t; set work.d1; {statement}; run;")

    assert p["gaps"]


@pytest.mark.parametrize(
    ("body", "left"),
    [
        ("x = 1; a = x; y = 2; z = 3; keep x--y;", {"x", "a", "y"}),
        ("x = 1; a = 1; y = 2; z = 3; drop x - - y;", {"z"}),
        ("length x a y z 8; x = 1; keep x--y;", {"x", "a", "y"}),
        (
            "input x a y z; keep x--y; datalines;\n1 2 3 4\n;\n",
            {"x", "a", "y"},
        ),
    ],
)
def test_a_range_over_variables_already_made(tmp_path, body, left):
    p = run(tmp_path, f"data mart.t; {body} run;")

    assert columns(p, "mart.t") == left
    assert p["gaps"] == []


@pytest.mark.parametrize(
    ("body", "sure"),
    [
        # no page says when a range before its names is worked out
        ("x = 1; keep x--y; a = 1; y = 2; z = 3;", {"x", "y"}),
        ("x = 1; drop x--y; a = 1; y = 2; z = 3;", set()),
        ("x = 1; keep x -- y z; a = 1; y = 2; z = 3;", {"x", "y", "z"}),
        # the order in which these make their variables is not followed
        ("x = 1; if x then a = 1; y = 2; z = 3; keep x--y;", {"x", "y"}),
        ("y = b + x; x = 1; a = 1; z = 3; keep y--x;", {"x", "y"}),
    ],
)
def test_a_range_in_no_known_order_leaves_a_gap(tmp_path, body, sure):
    p = run(tmp_path, f"data mart.t; {body} run;")

    assert columns(p, "mart.t") == sure
    assert any("cannot be worked out" in g["context"] for g in p["gaps"])


ELEMENT = (
    "data mart.t; set work.d1; array va{{*}} k v; do i = 1 to dim(va); "
    "if {0} then flag = 1; end; keep k v flag; run;"
)


@pytest.mark.parametrize(
    "condition",
    [
        "va[i] ne 0",
        "va{i} ne 0",
        "va[i] eq 0",
        "va[i] gt 0",
        "va[i] ge 0",
        "va[i] lt 0",
        "va[i] le 0",
        "va{i} NE 0",
        "va[i] /* ne ] */ ne 0",
        "va[i] ne 'ne ] 0'",
        "va[i] in (1, 2)",
        "va{i} not in (1, 2)",
        "va[i] eqt 'a'",
        "va[i] net 'a'",
        "va{i} gtt 'a'",
        "va[1] ne va[2] and va{i} eq k",
        "va[i] ^= 0",
        "va(i) ne 0",
    ],
)
def test_a_word_operator_after_an_array_element(tmp_path, condition):
    p = run(tmp_path, ELEMENT.format(condition))

    assert of(p, "mart.t")["flag"] == {"work.d1.k", "work.d1.v"}
    assert p["gaps"] == []
