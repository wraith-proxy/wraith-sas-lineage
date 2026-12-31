"""`sas-parse` on hand-written DATA steps that are followed as SAS runs
them. Every answer is worked out by hand from SAS's rules."""

import json
import time

import pytest

from tests.test_parser.test_user_program_lineage import (
    flags_about,
    hops,
    parse,
)

TABLES = """\
libname mart '/m';
data work.a; k = 1; v = 2; p = 3; run;
data work.b; k = 1; v = 2; q = 3; run;
"""


def of(p: dict, table: str) -> dict[str, set[str]]:
    """`{column: its sources}` for one table, typed-in rows left out."""
    found: dict = {}
    for target, source in hops(p):
        name, column = target.rsplit(".", 1)
        if name == table:
            found.setdefault(column, set()).add(source)
    return found


def report(tmp_path) -> dict:
    return json.loads((tmp_path / "r.json").read_text())["data_steps"]


def test_a_variable_in_both_tables_of_a_merge(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": TABLES
            + "data mart.t; merge work.a work.b; by k; run;\n"
            + "data mart.u; set mart.t; w = v; run;\n"
        },
    )

    assert of(p, "mart.t") == {
        "k": {"work.a.k", "work.b.k"},
        "v": {"work.a.v", "work.b.v"},
        "p": {"work.a.p"},
        "q": {"work.b.q"},
    }
    assert of(p, "mart.u")["w"] == {"mart.t.v"}
    assert p["gaps"] == []
    assert flags_about(p, "which of", "depends on the rows")
    assert report(tmp_path) == {"followed": 4, "left_to_other_readers": {}}


def test_several_statements_on_one_line(tmp_path):
    p = parse(
        tmp_path,
        {"j.sas": TABLES + "data mart.t; merge work.a work.b; by k; run;"},
    )

    assert of(p, "mart.t")["v"] == {"work.a.v", "work.b.v"}


def test_a_step_the_translator_refuses(tmp_path):
    code = """data mart.t; set work.a;
    do i = 1 to p; link_no = sum(link_no, v); end;
    array n{2} k v; do j = 1 to dim(n); if n{j} > 0 then m = n{j}; end;
    run;
    data mart.u; set mart.t; w = link_no; run;
    """
    p = parse(tmp_path, {"j.sas": TABLES + code})

    found = of(p, "mart.t")
    assert found["link_no"] == {"work.a.v", "work.a.p"}
    assert found["m"] == {"work.a.k", "work.a.v"}
    assert of(p, "mart.u")["w"] == {"mart.t.link_no"}
    assert p["gaps"] == []
    assert not flags_about(p, "could not be translated")


def test_a_hop_shows_the_statement_that_made_it(tmp_path):
    p = parse(
        tmp_path,
        {"j.sas": TABLES + "data mart.t; set work.a; w = v * 2; run;"},
    )

    logic = {h["transformation_logic"] for h in p["lineage_chain"]}
    assert any("v * 2" in x for x in logic)


def test_a_statement_that_is_not_known_leaves_the_whole_step(tmp_path):
    p = parse(
        tmp_path,
        {
            "j.sas": TABLES
            + "data mart.t; set work.a; w = v; link far; return;\n"
            + "far: w = p; return; run;\n"
        },
    )

    left = report(tmp_path)["left_to_other_readers"]
    assert left == {"the link statement": 1}
    assert flags_about(p, "could not be translated")


def test_an_input_whose_columns_are_not_known(tmp_path):
    code = "libname mart '/m';\ndata mart.t; set raw.x; w = amt; run;"
    p = parse(tmp_path, {"j.sas": code})

    assert of(p, "mart.t")["w"] == {"raw.x.amt"}
    assert report(tmp_path) == {
        "followed": 0,
        "left_to_other_readers": {
            "an input table whose columns are not known": 1
        },
    }


def test_a_hash_output(tmp_path):
    code = """data _null_; if 0 then set work.a; declare hash h(ordered: 'a');
    h.definekey('k'); h.definedata('k', 'total'); h.definedone();
    do until (eof); set work.a end=eof; total = v; h.add(); end;
    h.output(dataset: 'mart.sums'); stop; run;
    """
    p = parse(tmp_path, {"j.sas": TABLES + code})

    assert of(p, "mart.sums")["total"] >= {"work.a.v"}
    assert of(p, "mart.sums")["k"] == {"work.a.k"}


def test_in_flags_several_outputs_and_options_on_every_table(tmp_path):
    code = """data mart.t(rename=(v=amount)) mart.u(keep=p);
    merge work.a(in=ina rename=(p=price)) work.b(drop=q); by k;
    p = price; if ina then output mart.t; else output mart.u; run;
    """
    p = parse(tmp_path, {"j.sas": TABLES + code})

    assert of(p, "mart.t") == {
        "k": {"work.a.k", "work.b.k"},
        "amount": {"work.a.v", "work.b.v"},
        "price": {"work.a.p"},
        "p": {"work.a.p"},
    }
    assert of(p, "mart.u") == {"p": {"work.a.p"}}


def test_retain_first_and_a_self_overwrite(tmp_path):
    code = """data mart.t; set work.a; v = v + p; run;
    data mart.u; if 0 then set work.b; set mart.t; by k; retain held;
    if first.k then held = v; total + p; run;
    """
    p = parse(tmp_path, {"j.sas": TABLES + code})

    assert of(p, "mart.t")["v"] == {"work.a.v", "work.a.p"}
    found = of(p, "mart.u")
    assert found["held"] == {"mart.t.v", "mart.t.k"}
    assert found["total"] == {"mart.t.p"}


def test_a_column_is_spelled_as_the_code_writes_it(tmp_path):
    code = """data mart.t; set raw.r(keep=KEY_NO); LOAD_NO = KEY_NO; run;"""
    p = parse(tmp_path, {"j.sas": "libname mart '/m';\n" + code})

    names = {c["name"] for c in p["columns"]}
    assert {"KEY_NO", "LOAD_NO"} <= names


TYPED = "datalines;\n1 A 2\n;\nrun;\n"


@pytest.mark.parametrize(
    "read, table",
    [
        ("input x kind $ y;", "work.t_datalines"),
        ("input x 1 kind $ 3 y 5;", "work.t_datalines"),
        ("input x : best12. kind :$1. @5 y 1. @@;", "work.t_datalines"),
        ("infile datalines dsd; input x kind $ y;", "work.t_datalines"),
        ("infile '/x/in.txt'; input x kind $ y;", "work.t_file"),
        ("infile '/x/in.txt' firstobs=2; input x kind $ y;", "file./x/in.txt"),
    ],
)
def test_what_input_reads_comes_from_the_rows_or_the_file(
    tmp_path, read, table
):
    rows = "run;\n" if "/x/" in read else TYPED
    code = f"data mart.t; {read} z = x + y; {rows}"
    p = parse(
        tmp_path, {"j.sas": code + "data mart.u; set mart.t; w = z; run;"}
    )

    assert of(p, "mart.t") == {
        "x": {f"{table}.x"},
        "kind": {f"{table}.kind"},
        "y": {f"{table}.y"},
        "z": {f"{table}.x", f"{table}.y"},
    }
    assert of(p, "mart.u")["w"] == {"mart.t.z"}
    assert p["gaps"] == []
    assert report(tmp_path) == {"followed": 2, "left_to_other_readers": {}}


def test_a_condition_chooses_what_a_later_input_reads(tmp_path):
    code = (
        "data mart.t; input kind $ @; if kind = 'A' then input x y;\n"
        "  else input x; z = x; datalines;\nA 1 2\n;\nrun;\n"
    )
    p = parse(tmp_path, {"j.sas": code})

    t = "work.t_datalines"
    assert of(p, "mart.t") == {
        "kind": {f"{t}.kind"},
        "x": {f"{t}.kind", f"{t}.x"},
        "y": {f"{t}.kind", f"{t}.y"},
        "z": {f"{t}.kind", f"{t}.x"},
    }


def test_typed_in_rows_hold_no_code(tmp_path):
    code = (
        "data mart.t; length who $ 20; input who $ rate; cards4;\n"
        "R&D 5% off;\n'x; symget\n;;;;\n"
    )
    p = parse(tmp_path, {"j.sas": code})

    assert of(p, "mart.t") == {
        "who": {"work.t_datalines.who"},
        "rate": {"work.t_datalines.rate"},
    }
    assert report(tmp_path) == {"followed": 1, "left_to_other_readers": {}}


def test_rows_read_beside_a_table(tmp_path):
    code = TABLES + (
        "data mart.t; set work.a; if _n_ = 1 then input top;\n"
        "  share = v / top; datalines;\n9\n;\nrun;\n"
    )
    p = parse(tmp_path, {"j.sas": code})

    assert of(p, "mart.t")["share"] == {"work.a.v", "work.t_datalines.top"}
    assert of(p, "mart.t")["k"] == {"work.a.k"}


@pytest.mark.parametrize(
    "read",
    [
        "input n x $varying10. n;",
        "input @'id=' x;",
        "input x #2 y;",
        "input @at x;",
        "input x= y=;",
        "input x; line = _infile_;",
        "input q; infile '/x/a'; input x; infile '/x/b'; input y;",
    ],
)
def test_an_input_it_does_not_know_is_left(tmp_path, read):
    code = f"data mart.t; {read} datalines;\n1\n;\nrun;\n"
    if "infile" in read:
        code = f"data mart.t; {read} run;\n"
    parse(tmp_path, {"j.sas": code})

    assert report(tmp_path)["followed"] == 0


SRC = "data work.src; input a b; datalines;\n1 2\n;\nrun;\n"


@pytest.mark.parametrize(
    "step",
    [
        "data mart.t(rename=(a=b)); set work.src; run;",
        "data mart.t(rename=(a=b)); set work.src; x = 1; run;",
        "data mart.t; set work.src; rename a=b; run;",
    ],
)
def test_a_rename_to_a_name_the_table_has_does_not_take_place(tmp_path, step):
    p = parse(tmp_path, {"j.sas": SRC + step})

    found = of(p, "mart.t")
    assert found["a"] == {"work.src.a"}
    assert found["b"] == {"work.src.b"}


@pytest.mark.parametrize(
    "step, expected",
    [
        (
            "data mart.t(drop=b rename=(a=b)); set work.src; run;",
            {"b": {"work.src.a"}},
        ),
        (
            "data mart.t(rename=(a=b b=a)); set work.src; run;",
            {"a": {"work.src.b"}, "b": {"work.src.a"}},
        ),
    ],
)
def test_a_rename_to_a_name_that_is_free_takes_place(tmp_path, step, expected):
    p = parse(tmp_path, {"j.sas": SRC + step})

    assert of(p, "mart.t") == expected


def test_a_rename_on_set_to_a_name_in_use_is_told(tmp_path):
    step = "data mart.t; set work.src(rename=(a=b)); run;"
    p = parse(tmp_path, {"j.sas": SRC + step})

    assert flags_about(p, "gives b, a name")


CODES = (
    "libname ref '/r';\n"
    "data work.ctl; set ref.codes; keep fmtname start label; run;\n"
    "proc format cntlin=work.ctl; run;\n"
)


@pytest.mark.parametrize(
    "read, source",
    [
        ("set ref.visits(keep=visit);", "ref.visits.visit"),
        ("input visit; datalines;\n1\n;\n", "work.t_datalines.visit"),
    ],
)
def test_a_format_made_from_a_table_keeps_that_table(tmp_path, read, source):
    first, _, rows = read.partition(" datalines;")
    body = f"data mart.t; {first} label = put(visit, codes.); "
    body += f"datalines;{rows}run;" if rows else "run;"
    p = parse(tmp_path, {"j.sas": CODES + body})

    found = of(p, "mart.t")["label"]
    assert source in found
    assert "work.ctl.label" in found


ROW = "data work.s; k = 1; x = 2; y = 3; z = 4; run;\n"


@pytest.mark.parametrize(
    "body, sources",
    [
        # the row returned early is written with t = x: y says which
        ("t = x; if y > 1 then return; t = z;", "xyz"),
        ("if y > 1 then return; t = z;", "yz"),
        ("t = x; if y > 1 then return; else t = z;", "xyz"),
        ("if k then do; if y > 1 then return; end; t = z;", "kyz"),
        # t = x and z go to one column, by y
        ("t = x; do i = 1 to 2; if y > i then return; end; t = z;", "xyz"),
        ("t = x; do i = 1 to 2; if y then leave; t = z; end;", "xyz"),
        ("t = x; do i = 1 to 2; if y then continue; t = z; end;", "xyz"),
        ("t = x; output; if y then return; t = z; output;", "xz"),
        ("if y then return; t = z; output;", "z"),
        ("t = x; if y then do; output; return; end; t = z; output;", "xyz"),
        # these choose which rows there are, and no value in one
        ("t = x; if y then delete; t = z;", "z"),
        ("if y then stop; t = z;", "z"),
        ("if y; t = z;", "z"),
    ],
)
def test_what_can_be_passed_over_chooses_the_value(tmp_path, body, sources):
    code = f"{ROW}data mart.o; set work.s; {body} run;\n"

    p = parse(tmp_path, {"j.sas": code})

    assert of(p, "mart.o")["t"] == {f"work.s.{c}" for c in sources}
    assert p["gaps"] == []
    assert report(tmp_path)["left_to_other_readers"] == {}


def flagged(p: dict, *words: str) -> set[str]:
    """The columns that a flag holding `words` is on."""
    names = {f"column:{c['id']}": c["name"].lower() for c in p["columns"]}
    names |= {c["id"]: c["name"].lower() for c in p["columns"]}
    return {names[f["ref_id"]] for f in flags_about(p, *words)}


@pytest.mark.parametrize(
    "body, columns",
    [
        ("array w{1} _temporary_ (0); w{1} = w{1} + x; t = w{1};", {"t"}),
        ("array m{2} m1 m2 (0 0); m{1} = m{1} + x; u = m1;", {"m1", "u"}),
        ("retain r; r = sum(r, x); t = r * 2; u = z;", {"r", "t"}),
        ("n + x; if n > 5 then t = z;", {"n", "t"}),
    ],
)
def test_what_is_made_from_a_kept_value_depends_on_the_order(
    tmp_path, body, columns
):
    code = f"{ROW}data mart.o; set work.s; {body} run;\n"

    p = parse(tmp_path, {"j.sas": code})

    found = flagged(p, "order of the rows")
    assert found - {"m2"} == columns


def test_what_is_made_from_a_value_of_either_table_is_flagged(tmp_path):
    code = """data work.s; k = 1; x = 2; run;
    data work.t; k = 1; x = 3; w = 4; run;
    data mart.o; merge work.s work.t; by k;
    t = x; u = x + 1; if x then v = w; z = w; run;
    """

    p = parse(tmp_path, {"j.sas": code})

    assert flagged(p, "which of", "depends on the rows") == {
        "x",
        "t",
        "u",
        "v",
    }


def test_a_thousand_assignments_in_a_chain(tmp_path):
    chain = " ".join(f"v{i} = v{i - 1} + x;" for i in range(1, 1001))
    code = f"{ROW}data mart.o; set work.s; {chain} run;\n"

    p = parse(tmp_path, {"j.sas": code})

    assert of(p, "mart.o")["v1000"] == {"work.s.x"}


@pytest.mark.parametrize(
    "body",
    [
        "retain id col1; keep id col1; col1 = age;",
        "retain id _name_ col1; keep id _name_ col1; _name_ = 'a'; "
        "col1 = age; output; col1 = symptom; _name_ = y; output;",
    ],
)
def test_a_retain_that_only_orders_keeps_the_column_of_the_table(
    tmp_path, body
):
    code = f"libname mart '/m';\ndata mart.o; set lib.u; {body} run;\n"

    p = parse(tmp_path, {"j.sas": code})

    assert of(p, "mart.o")["id"] == {"lib.u.id"}


def test_a_step_that_stops_before_it_writes_a_row(tmp_path):
    """STOP ends the step before the implicit OUTPUT: the table has its
    columns and no row, so nothing flows into it."""
    code = """data mart.shell; length route $ 8 km 8; stop; run;
    data mart.copy; set work.a; extra = v; stop; run;
    data mart.one; set work.a; output; stop; run;
    """
    p = parse(tmp_path, {"j.sas": TABLES + code})

    assert names(p, "shell") == ["route", "km"]
    assert names(p, "copy") == ["k", "v", "p", "extra"]
    assert of(p, "mart.copy") == {}
    assert of(p, "mart.one")["v"] == {"work.a.v"}
    assert p["gaps"] == []


def names(p: dict, table: str) -> list[str]:
    ids = [t["id"] for t in p["tables"] if t["name"].lower() == table]
    return [c["name"] for c in p["columns"] if c["table_id"] in ids]


def test_an_array_with_no_size_has_the_elements_it_lists(tmp_path):
    code = """data mart.t; set work.a; array s v p;
    do i = 1 to dim(s); s{i} = s{i} * k; end; run;
    data mart.u; array leg v1 v2 (1, 2); x = leg{1}; run;
    """
    p = parse(tmp_path, {"j.sas": TABLES + code})

    assert of(p, "mart.t")["v"] == {"work.a.v", "work.a.k"}
    assert of(p, "mart.t")["p"] == {"work.a.p", "work.a.k"}
    assert names(p, "u") == ["v1", "v2", "x"]
    assert p["gaps"] == []


def test_do_over_reads_and_writes_each_element(tmp_path):
    code = """data mart.t; set work.a; array s v p;
    do over s; if s > 0 then s = s * k; end; run;
    """
    p = parse(tmp_path, {"j.sas": TABLES + code})

    assert names(p, "t") == ["k", "v", "p"]
    assert of(p, "mart.t")["v"] == {"work.a.v", "work.a.k"}
    assert of(p, "mart.t")["p"] == {"work.a.p", "work.a.k"}
    assert p["gaps"] == []


def test_the_bare_name_of_an_array_with_no_size_is_its_element(tmp_path):
    code = """data mart.t; set work.a; array s v p; array far f1 f2;
    do over s; far = s * k; end; run;
    data mart.w; set work.a; array s{2} v p; do over s; s = k; end; run;
    data mart.u; set work.a; array s v p; last = s; run;
    """
    p = parse(tmp_path, {"j.sas": TABLES + code})

    assert names(p, "t") == ["k", "v", "p", "f1", "f2"]
    assert of(p, "mart.t")["f1"] == {"work.a.v", "work.a.k"}
    assert of(p, "mart.t")["f2"] == {"work.a.p", "work.a.k"}
    assert of(p, "mart.w")["p"] == {"work.a.k"}
    assert names(p, "w") == ["k", "v", "p"]
    assert of(p, "mart.u")["last"] == {"work.a.v", "work.a.p"}
    assert p["gaps"] == []


@pytest.mark.parametrize("name", ["lines", "cards", "lines4"])
def test_a_variable_named_as_the_rows_are_is_a_variable(tmp_path, name):
    code = f"""data mart.t; set src.s(keep=a b); {name} = a; {name} + b;
      w = {name}; drop b; run;
    data mart.u; set mart.t; run;
    """
    p = parse(tmp_path, {"j.sas": code})

    assert names(p, "t") == ["a", name, "w"]
    assert of(p, "mart.t")["w"] == {"src.s.a", "src.s.b"}
    assert names(p, "u") == ["a", name, "w"]


def test_lines_is_another_word_for_datalines(tmp_path):
    rows = "data work.r; input k v; {}\n1 2\n;\nrun;\n"
    use = "data mart.t; set work.r; w = v; run;\n"
    got = {}
    for word in ("datalines;", "lines;", "cards;"):
        folder = tmp_path / word.strip(";")
        folder.mkdir()
        p = parse(folder, {"j.sas": rows.format(word) + use})
        got[word] = (names(p, "t"), of(p, "mart.t"), p["gaps"])

    assert got["lines;"] == got["cards;"] == got["datalines;"]
    assert got["lines;"][0] == ["k", "v", "w"]


def test_an_array_is_no_column_of_a_step_that_is_not_followed(tmp_path):
    code = """data mart.t; set raw.unknown; array s v p;
    do over s; s = s * k; end; run;
    """
    p = parse(tmp_path, {"j.sas": code})

    assert "s" not in names(p, "t")
    assert p["gaps"]


def test_a_fileref_is_the_file_its_filename_names(tmp_path):
    code = """filename feed '/data/trips.txt' lrecl=200;
    data mart.t; infile feed; input route $ km; far = km * 2; run;
    filename feed temp;
    data mart.u; infile feed; input z; run;
    """
    p = parse(tmp_path, {"j.sas": code})

    assert of(p, "mart.t")["far"] == {"file./data/trips.txt.km"}
    assert of(p, "mart.u") == {}
    assert {g["context"] for g in p["gaps"]} == {
        "the source file is not known: the infile feed"
    }


def test_an_unknown_fileref_keeps_the_columns_of_input(tmp_path):
    code = """data mart.o; infile rawin; input a b; run;
    data mart.p; set mart.o; c = a + b; run;
    """
    p = parse(tmp_path, {"j.sas": code})

    assert of(p, "mart.o") == {}
    assert of(p, "mart.p") == {
        "a": {"mart.o.a"},
        "b": {"mart.o.b"},
        "c": {"mart.o.a", "mart.o.b"},
    }
    assert {g["context"] for g in p["gaps"]} == {
        "the source file is not known: the infile rawin"
    }


@pytest.mark.parametrize(
    "keep, last", [("", " drop b1-b24000;"), ("(keep=id tot)", "")]
)
def test_a_step_with_a_very_long_array_is_read_quickly(tmp_path, keep, last):
    job = (
        "libname mart '/m';\ndata work.a; id = 1; v = 2; run;\n"
        f"data mart.t{keep}; set work.a; array b{{24000}} b1-b24000;"
        " do i = 1 to 24000; b{i} = v; end;"
        f" tot = sum(of b{{*}});{last} run;\n"
    )

    start = time.monotonic()
    p = parse(tmp_path, {"j.sas": job})

    assert time.monotonic() - start < 8
    found = of(p, "mart.t")
    assert found["id"] == {"work.a.id"}
    assert not [c for c in found if c.startswith("b")]
    # a loop this long is not followed, and says so
    assert any("24000 turns" in g["context"] for g in p["gaps"])


def chain_of(p: dict, target: str) -> list[list[tuple[int, str]]]:
    """Each hop into `target`: its Statement chain as (line, text)."""
    names = {
        t["id"]: f"{t['libref']}.{t['name']}".lower() for t in p["tables"]
    }
    columns = {
        c["id"]: f"{names[c['table_id']]}.{c['name']}" for c in p["columns"]
    }
    return [
        [
            (s["location"]["start_line"], s["text"])
            for s in hop.get("statement_chain", [])
        ]
        for hop in p["lineage_chain"]
        if columns[hop["mart_column_id"]] == target
    ]


def test_a_hop_has_the_statements_its_value_rests_on(tmp_path):
    code = """data mart.t; set work.a;
    total = 0;
    total = total + v;
    if p > 0 then total = total * 2;
    other = k;
    do i = 1 to 3;
      x = sum(total, y);
      y = x;
    end;
    if _n_ = 1 then first = k;
    run;
    data mart.u; set mart.t; z = x; run;
    proc sort data=mart.t out=mart.s; by k; run;
    """
    p = parse(tmp_path, {"j.sas": TABLES + code})
    first = TABLES.count("\n") + 1

    chains = chain_of(p, "mart.t.x")
    assert chains and all(c == chains[0] for c in chains)
    assert chains[0] == [
        (first, "set work.a;"),
        (first + 1, "total = 0;"),
        (first + 2, "total = total + v;"),
        (first + 3, "if p > 0 then total = total * 2;"),
        (first + 6, "x = sum(total, y);"),
        (first + 7, "y = x;"),
    ]
    assert chain_of(p, "mart.t.first") == [
        [
            (first, "set work.a;"),
            (first + 9, "if _n_ = 1 then first = k;"),
        ]
    ]
    assert chain_of(p, "mart.u.z") == [
        [(first + 11, "set mart.t;"), (first + 11, "z = x;")]
    ]
    # A later step does not carry the chain of the step before it.
    assert chain_of(p, "mart.s.x") == [[]]


@pytest.mark.parametrize(
    "body, decides",
    [
        ("if _n_ = 1 then do; z = k; end;", ["if _n_ = 1 then do;"]),
        ("if today() > 2 then do; z = k; end;", ["if today() > 2 then do;"]),
        (
            "set work.b end=eof; if eof then do; z = k; end;",
            ["if eof then do;"],
        ),
        ("do while (today() < 2); z = k; end;", ["do while (today() < 2);"]),
        (
            "select (p); when (1) z = k; otherwise z = 2; end;",
            ["select (p);", "when (1) z = k;"],
        ),
    ],
)
def test_a_statement_that_only_decides_is_in_the_chain(
    tmp_path, body, decides
):
    code = f"data mart.t; set work.a; {body} run;\n"

    p = parse(tmp_path, {"j.sas": TABLES + code})

    columns = {c["id"]: c["name"] for c in p["columns"]}
    [hop] = [
        h
        for h in p["lineage_chain"]
        if columns[h["mart_column_id"]].lower() == "z"
        and columns[h["source_column_id"]] == "k"
    ]
    said = [s["text"] for s in hop["statement_chain"]]
    assert [s for s in decides if s not in said] == []
    # what only decides is no logic of the hop
    assert "if " not in hop["transformation_logic"]
