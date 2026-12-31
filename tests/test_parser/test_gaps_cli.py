"""A trail that breaks shows a Gap, through sas-parse. Every expected Gap
is worked out from the SAS by hand."""

import json
from collections import Counter

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main

LIBS = (
    "libname raw '/r'; libname ods '/o'; libname stg '/s'; "
    "libname mart '/m';\n"
)
# DI's step banner: the job's code belongs to the extractors, not to the
# reader of hand-written code.
BANNER = (
    "/*==========================================================*\n"
    " * Step:            Load                        A5X.BP000001 *\n"
    " *==========================================================*/\n"
)


@pytest.fixture
def parse(tmp_path):
    def run(jobs, macros=None, logs=None, extra=()):
        folders = {"code": jobs, "macros": macros, "logs": logs}
        args = ["--estate", "test"]
        for name, files in folders.items():
            if files is None:
                continue
            folder = tmp_path / name
            folder.mkdir(exist_ok=True)
            suffix = "log" if name == "logs" else "sas"
            for stem, text in files.items():
                (folder / f"{stem}.{suffix}").write_text(text)
            option = {"code": "code", "macros": "macro", "logs": "log"}[name]
            args += [f"--{option}-dir", str(folder)]
        out, report = tmp_path / "p.json", tmp_path / "r.json"
        args += ["--output", str(out), "--report", str(report), *extra]
        result = CliRunner().invoke(main, args)
        assert result.exit_code == 0, result.output
        return json.loads(out.read_text())

    return run


def _tables(p):
    return {t["id"]: f"{t['libref']}.{t['name']}" for t in p["tables"]}


def _columns(p):
    tables = _tables(p)
    return {
        c["id"]: f"{tables[c['table_id']]}.{c['name']}".upper()
        for c in p["columns"]
    }


def gaps(p):
    """`{column (or table): [(reason, macro, tables it goes on to)]}`."""
    tables, columns = _tables(p), _columns(p)
    found = {}
    for gap in p["gaps"]:
        where = columns.get(gap["column_id"]) or tables[gap["table_id"]]
        found.setdefault(where.upper(), []).append(
            (
                gap["reason"],
                gap["macro"],
                sorted(tables[t].upper() for t in gap["source_table_ids"]),
            )
        )
    return found


def hops(p):
    columns = _columns(p)
    return {
        (columns[h["source_column_id"]], columns[h["mart_column_id"]])
        for h in p["lineage_chain"]
    }


def generated(p):
    columns = _columns(p)
    return {columns[c["id"]] for c in p["columns"] if c["generated_in"]}


# --- a macro that is not supplied ----------------------------------------

READER = "data mart.c; set mart.b(keep=x y); run;\n"


def test_a_missing_macro_gives_a_gap_on_the_columns_of_the_table_it_names(
    parse,
):
    p = parse({"J": LIBS + "%mystery(in=raw.a, out=mart.b);\n" + READER})
    missing = [("macro_not_supplied", "mystery", ["RAW.A"])]
    assert gaps(p) == {"MART.B.X": missing, "MART.B.Y": missing}


def test_the_gap_is_there_when_the_column_has_other_hops(parse):
    p = parse(
        {
            "J": LIBS
            + "data mart.b; set raw.a(keep=x y); run;\n"
            + "%mystery(table=mart.b);\n"
        }
    )
    assert ("RAW.A.X", "MART.B.X") in hops(p)
    # nothing says what else the macro read: the end is unknown
    missing = [("macro_not_supplied", "mystery", [])]
    assert gaps(p) == {"MART.B.X": missing, "MART.B.Y": missing}


def test_a_gap_says_where_the_trail_breaks(parse):
    p = parse({"J": LIBS + "%mystery(in=raw.a, out=mart.b);\n" + READER})
    gap = p["gaps"][0]
    (job,) = p["jobs"]
    assert gap["job_id"] == job["id"]
    assert gap["location"] == {
        "kind": "file",
        "path": "J.sas",
        "start_line": 2,
        "end_line": 2,
    }
    assert "%mystery" in gap["context"]


def test_a_missing_macro_called_inside_another_is_found_with_its_values(
    parse,
):
    p = parse(
        {
            "J": LIBS
            + "%macro outer(t);\n"
            + "  data &t; set raw.a(keep=x); run;\n"
            + "  %mystery(table=&t);\n"
            + "%mend;\n"
            + "%outer(mart.b);\n"
        }
    )
    assert gaps(p) == {"MART.B.X": [("macro_not_supplied", "mystery", [])]}


def test_a_missing_macro_in_a_di_job_gives_the_same_gap(parse):
    p = parse(
        {
            "J": LIBS
            + BANNER
            + "data mart.b(keep=X); set raw.a(keep=X); run;\n"
            + "%mystery(table=mart.b);\n"
        }
    )
    assert ("RAW.A.X", "MART.B.X") in hops(p)
    assert gaps(p) == {"MART.B.X": [("macro_not_supplied", "mystery", [])]}


def test_a_table_with_no_known_column_has_one_gap_for_the_table(parse):
    p = parse({"J": LIBS + "%mystery(in=raw.a, out=mart.b);\n"})
    assert gaps(p) == {
        "MART.B": [("macro_not_supplied", "mystery", ["RAW.A"])]
    }


def test_a_file_name_in_a_call_is_not_a_table(parse):
    p = parse({"J": LIBS + "%report(raw.a, file=late.csv, by=x);\n"})
    assert gaps(p) == {"RAW.A": [("macro_not_supplied", "report", [])]}


MYSTERY = {
    "mystery": "%macro mystery(in=, out=);\n"
    "  data &out;\n    set &in(keep=x y);\n    z = x + 1;\n  run;\n"
    "%mend;\n"
}


@pytest.mark.parametrize("banner", ["", BANNER], ids=["user", "di"])
def test_no_gap_when_the_macro_is_in_a_macro_folder(parse, banner):
    call = "%mystery(in=raw.a, out=mart.b);"
    p = parse(
        {"J": LIBS + "%let pad=1;\n" * 9 + banner + call + "\n" + READER},
        macros=MYSTERY,
    )
    assert gaps(p) == {}
    assert ("RAW.A.X", "MART.B.X") in hops(p)
    # the code a person can open is the call
    statements = {s["id"]: s for s in p["statements"]}
    into_b = [
        statements[h["statement_id"]]["text"]
        for h in p["lineage_chain"]
        if _columns(p)[h["mart_column_id"]].startswith("MART.B.")
    ]
    assert set(into_b) == {call}


@pytest.mark.parametrize("banner", ["", BANNER], ids=["user", "di"])
def test_no_gap_when_the_log_shows_what_the_macro_did(parse, banner):
    log = (
        "MPRINT(MYSTERY):   data mart.b;\n"
        "MPRINT(MYSTERY):   set raw.a(keep=x y);\n"
        "MPRINT(MYSTERY):   z = 1;\n"
        "MPRINT(MYSTERY):   run;\n"
    )
    p = parse(
        {"J": LIBS + banner + "%mystery(in=raw.a, out=mart.b);\n"},
        logs={"J": log},
    )
    assert gaps(p) == {}
    assert ("RAW.A.X", "MART.B.X") in hops(p)
    assert generated(p) == {"MART.B.Z"}


def test_a_step_only_the_log_shows_can_have_a_gap_too(parse):
    log = (
        "MPRINT(MYSTERY):   proc glm data=raw.a;\n"
        "MPRINT(MYSTERY):   output out=mart.b p=x;\n"
        "MPRINT(MYSTERY):   run;\n"
    )
    p = parse(
        {
            "J": LIBS
            + BANNER
            + "%mystery(in=raw.a, out=mart.b);\n"
            + "data mart.c; set mart.b(keep=x); run;\n"
        },
        logs={"J": log},
    )
    gap, table = p["gaps"]
    if gap["column_id"] is None:
        gap, table = table, gap
    assert table["column_id"] is None
    assert gaps(p) == {
        "MART.B.X": [("step_not_read", None, ["RAW.A"])],
        "MART.B": [("step_not_read", None, ["RAW.A"])],
    }
    assert gap["location"] == {
        "kind": "log",
        "path": "J.log",
        "start_line": 1,
        "end_line": 3,
    }


# --- a step that could not be read ----------------------------------------


def test_a_step_no_reader_reads_gives_a_gap_on_each_column(parse):
    p = parse(
        {
            "J": LIBS
            + "proc glm data=raw.a; model y = z; output out=mart.b p=x;"
            + " run;\n"
            + READER
        }
    )
    unread = [("step_not_read", None, ["RAW.A"])]
    assert gaps(p) == {
        "MART.B": unread,
        "MART.B.X": unread,
        "MART.B.Y": unread,
    }


@pytest.mark.parametrize(
    ("step", "more_columns"),
    [
        ("proc glm data=raw.a; output out=mart.b p=x; run;\n", True),
        (
            "%let tgt=mart.b;\nproc means data=raw.a; output out=&tgt mean=x;"
            " run;\n",
            False,
        ),
        (
            "rsubmit;\nproc glm data=raw.a; output out=mart.b p=x; run;\n"
            "endrsubmit;\n",
            True,
        ),
    ],
    ids=["proc", "macro-named output", "remote"],
)
def test_a_di_proc_with_no_column_trace_gives_a_gap(parse, step, more_columns):
    p = parse(
        {
            "J": LIBS + BANNER + step,
            "K": LIBS + BANNER + "data mart.c(keep=X); set mart.b(keep=X);"
            " run;\n",
        }
    )
    unread = [("step_not_read", None, ["RAW.A"])]
    expected = {"MART.B.X": unread}
    if more_columns:
        expected["MART.B"] = unread
    assert gaps(p) == expected


def test_every_column_copied_from_a_table_not_listed_is_a_gap(parse):
    p = parse(
        {
            "J": LIBS
            + BANNER
            + "proc sql; create table mart.b as select * from raw.a; quit;\n",
            "K": LIBS + BANNER + "data mart.c(keep=X); set mart.b(keep=X);"
            " run;\n",
        }
    )
    unlisted = [("no_source_found", None, ["RAW.A"])]
    assert gaps(p) == {"MART.B": unlisted, "MART.B.X": unlisted}


def test_two_inputs_with_keep_lists_are_traced_to_each(parse):
    p = parse(
        {
            "J": LIBS + BANNER + "data mart.b;\n"
            "  set raw.a(keep=X) raw.c(keep=Y);\nrun;\n"
        }
    )
    assert hops(p) >= {("RAW.A.X", "MART.B.X"), ("RAW.C.Y", "MART.B.Y")}
    assert gaps(p) == {}


def test_a_column_name_made_at_run_time_is_a_gap(parse):
    p = parse(
        {
            "J": LIBS
            + BANNER
            + "proc sql; create table mart.b as\n"
            + "  select &input_1_col_name as X, a.Y from raw.a a; quit;\n"
        }
    )
    assert gaps(p) == {"MART.B.X": [("dynamic_column_name", None, ["RAW.A"])]}


def test_a_work_table_no_step_writes_is_a_gap(parse):
    p = parse(
        {
            "J": LIBS
            + BANNER
            + "%loadall;\ndata mart.b(keep=X); set work.t(keep=X); run;\n"
        }
    )
    assert gaps(p) == {"WORK.T.X": [("no_source_found", None, [])]}


# --- what is not a Gap ----------------------------------------------------


@pytest.mark.parametrize("banner", ["", BANNER], ids=["user", "di"])
def test_a_column_made_from_nothing_is_not_a_gap(parse, banner):
    p = parse(
        {
            "J": LIBS
            + banner
            + "data mart.b(keep=X FIXED LOADED SEQ);\n"
            + "  set raw.a(keep=X);\n  FIXED = 'yes';\n"
            + "  LOADED = datetime();\n  SEQ + 1;\nrun;\n"
            + "proc sql; create table mart.c as\n"
            + "  select a.X, 1 as ONE, today() as DAY, count(*) as N\n"
            + "  from raw.a a; quit;\n"
        }
    )
    assert gaps(p) == {}
    assert generated(p) == {
        "MART.B.FIXED",
        "MART.B.LOADED",
        "MART.B.SEQ",
        "MART.C.ONE",
        "MART.C.DAY",
        "MART.C.N",
    }


def test_rows_typed_into_the_code_are_not_a_gap(parse):
    p = parse(
        {
            "J": LIBS + BANNER + "data mart.b;\n  input X Y;\n  datalines;\n"
            "1 2\n;\nrun;\n",
            "K": LIBS + BANNER + "data mart.c(keep=X); set mart.b(keep=X);"
            " run;\n",
        }
    )
    assert gaps(p) == {}
    assert generated(p) == {"MART.B.X"}


# --- the id ---------------------------------------------------------------


def _ids(p):
    columns = _columns(p)
    tables = _tables(p)
    return {
        columns.get(g["column_id"]) or tables[g["table_id"]]: g["id"]
        for g in p["gaps"]
    }


def test_a_gap_keeps_its_id_when_code_around_it_changes(parse):
    broken = "%mystery(in=raw.a, out=mart.b);\n" + (
        "proc glm data=raw.q; output out=mart.d p=x; run;\n"
        "data mart.e; set mart.d(keep=x); run;\n"
    )
    before = _ids(parse({"J": LIBS + broken + READER}))
    after = _ids(
        parse(
            {
                "J": LIBS
                + "/* a note */\n\ndata work.z; set raw.z(keep=q); run;\n"
                + broken
                + READER
            }
        )
    )
    named = {"MART.B.X", "MART.B.Y", "MART.D.X", "MART.D"}
    assert {name.upper() for name in before} == named
    assert before == after


def test_two_breaks_of_one_column_are_two_gaps(parse):
    p = parse(
        {
            "J": LIBS
            + "%mystery(in=raw.a, out=mart.b);\n"
            + "%mystery(in=raw.c, out=mart.b);\n"
            + "data mart.c; set mart.b(keep=x); run;\n"
        }
    )
    assert gaps(p) == {
        "MART.B.X": [
            ("macro_not_supplied", "mystery", ["RAW.A"]),
            ("macro_not_supplied", "mystery", ["RAW.C"]),
        ]
    }
    assert max(Counter(g["id"] for g in p["gaps"]).values()) == 1


# `attrib` stops the translator; the step still reads nothing.
CALENDAR = (
    "data mart.b;\n  attrib D length=8 format=date9.;\n"
    "  do D = 1 to 9;\n    Y = year(D);\n    output;\n  end;\nrun;\n"
)


def test_a_step_that_reads_nothing_is_no_gap_even_when_not_translated(parse):
    p = parse({"J": LIBS + CALENDAR})
    assert gaps(p) == {}
    assert "MART.B.Y" in generated(p)


@pytest.mark.parametrize(
    "read",
    [
        "set &src;",
        "ID = open('raw.z'); Y = getvarn(ID, 1);",
        "declare hash h(dataset: 'raw.z'); h.find();",
        "%fill;",
    ],
)
def test_a_step_that_reads_out_of_sight_has_a_gap(parse, read):
    step = f"data mart.b; attrib D length=8; {read} run;\n"
    p = parse({"J": LIBS + step})
    assert gaps(p) and not generated(p)


# --- code inside a step that no reader follows ----------------------------

BOTH = pytest.mark.parametrize("banner", ["", BANNER], ids=["user", "di"])
READ_ON = "data mart.u; set mart.t(keep=x y); run;\n"
FIX = ("macro_not_supplied", "fix", ["RAW.A"])
FILE = ("step_not_read", None, ["RAW.A"])


@BOTH
@pytest.mark.parametrize(
    ("step", "gap"),
    [
        ("data mart.t; set raw.a(keep=x y); %fix(y); run;\n", FIX),
        ("data mart.t; set raw.a(keep=x y); %fix; run;\n", FIX),
        ("data mart.t; set raw.a(keep=x y); %fix run;\n", FIX),
        (
            "data mart.t; set raw.a(keep=x y); if %fix(x) then delete; run;\n",
            FIX,
        ),
        ("data mart.t; set raw.a(keep=x y);\n%include '/no/f.sas';\nrun;\n",
         FILE),
        ("proc sql; create table mart.t as select x, y from raw.a;\n"
         "%include '/no/f.sas';\nquit;\n", FILE),
        ("proc sql; create table mart.t as select x, y from raw.a\n"
         "where %fix(y); quit;\n", FIX),
        ("proc sql; create table mart.t as select x, y from raw.a;\n"
         "%fix(y);\nquit;\n", FIX),
    ],
)  # fmt: skip
def test_hidden_code_in_a_step_is_a_gap_on_every_column_it_writes(
    parse, banner, step, gap
):
    p = parse({"J": LIBS + banner + step + READ_ON})
    found = gaps(p)
    assert found["MART.T.X"] == [gap]
    assert found["MART.T.Y"] == [gap]


@BOTH
@pytest.mark.parametrize(
    "step",
    [
        "data mart.t(keep=x y z w); set raw.a(keep=x y); z = %fix(y); "
        "w = z + 1; run;\n",
        "data mart.t(keep=x y z w); set raw.a(keep=x y); "
        "if x then z = %fix(y); w = z + 1; run;\n",
        "proc sql; create table mart.t as select x, y, %fix(y) as z, "
        "calculated z + 1 as w from raw.a; quit;\n",
    ],
)
def test_hidden_code_in_an_expression_is_a_gap_on_the_columns_it_feeds(
    parse, banner, step
):
    reader = "data mart.u; set mart.t(keep=x y z w); run;\n"
    found = gaps(parse({"J": LIBS + banner + step + reader}))
    assert found["MART.T.Z"] == [FIX]
    assert found["MART.T.W"] == [FIX]
    if banner:  # the user reader refuses the whole step
        assert "MART.T.X" not in found and "MART.T.Y" not in found


def test_an_item_hidden_code_may_name_puts_the_gap_on_every_column(parse):
    step = (
        "proc sql; create table mart.t as select x, y %fix(y) from raw.a; "
        "quit;\n"
    )
    p = parse({"J": LIBS + BANNER + step})
    assert gaps(p)["MART.T.X"] == [FIX]


@BOTH
@pytest.mark.parametrize("where", ["macros", "job"])
def test_a_macro_we_have_is_read_inside_a_step(parse, banner, where):
    macro = "%macro fix(c);\n&c * 2\n%mend;\n"
    step = "data mart.t; set raw.a(keep=x y); z = %fix(y); keep x z; run;\n"
    given = {"macros": {"fix": macro}} if where == "macros" else {}
    code = LIBS + (macro if where == "job" else "") + banner + step
    p = parse({"J": code}, **given)
    assert gaps(p) == {}
    assert {("RAW.A.Y", "MART.T.Z"), ("RAW.A.X", "MART.T.X")} <= hops(p)


def test_a_log_that_shows_the_whole_step_closes_the_gap(parse):
    step = "data mart.t; set raw.a(keep=x y); %fix(y); run;\n"
    log = (
        "MPRINT(LOAD):   data mart.t;\n"
        "MPRINT(LOAD):   set raw.a(keep=x y);\n"
        "MPRINT(LOAD.FIX):   y = y * 2;\n"
        "MPRINT(LOAD):   run;\n"
    )
    code = LIBS + BANNER + step
    assert set(gaps(parse({"J": code}))) == {"MART.T.X", "MART.T.Y"}
    assert gaps(parse({"J": code}, logs={"J": log})) == {}


def test_a_log_with_the_macros_lines_alone_does_not_close_it(parse):
    """They are a piece of a step: nothing was read from them."""
    step = "data mart.t; set raw.a(keep=x y); %fix(y); run;\n"
    log = "MPRINT(FIX):   y = x * 2;\n"
    p = parse({"J": LIBS + BANNER + step}, logs={"J": log})
    assert set(gaps(p)) == {"MART.T.X", "MART.T.Y"}


# --- a table named in two parameters --------------------------------------


@BOTH
@pytest.mark.parametrize(
    "call",
    [
        "%fix(lib=mart, ds=t);",
        "%fix(target=t, libref=mart);",
        "%fix(inlib=raw, inds=a, outlib=mart, outds=t);",
        "%fix(mart, t);",
    ],
)
def test_a_libref_and_a_table_name_make_a_table(parse, banner, call):
    base = "data mart.t; set raw.a(keep=x y); run;\n"
    found = gaps(parse({"J": LIBS + banner + base + call + "\n"}))
    assert set(found) == {"MART.T.X", "MART.T.Y"}
    assert found["MART.T.X"][0][:2] == ("macro_not_supplied", "fix")


def test_an_argument_nobody_can_work_out_names_no_table(parse):
    base = "data mart.t; set raw.a(keep=x y); run;\n"
    p = parse({"J": LIBS + BANNER + base + "%fix(&unknown);\n"})
    assert gaps(p) == {}
    assert any("%fix" in f["context"] for f in p["flags"])


# --- part of an expression ------------------------------------------------


@pytest.mark.parametrize(
    ("banner", "step", "tables"),
    [
        (b, "proc sql; create table mart.t as select " + item
         + " as v from raw.a a, raw.b b; quit;\n", ["RAW.A", "RAW.B"])
        for b in ("", BANNER)
        for item in ("a.p + q", "coalesce(a.p, q)")
    ]
    + [
        (BANNER, "data mart.t; merge raw.a(keep=id p) raw.b; by id; "
         "v = p + q; keep v; run;\n", ["RAW.B"]),
        ("", "data mart.t; merge raw.a raw.b(keep=id p) raw.c; by id; "
         "v = p + q; keep v; run;\n", ["RAW.A", "RAW.C"]),
        (BANNER, "proc sql; create table mart.t as select s.v from "
         "(select a.p + q as v from raw.a a, raw.b b) s; quit;\n",
         ["RAW.A", "RAW.B"]),
    ],
)  # fmt: skip
def test_an_input_that_cannot_be_placed_is_a_gap(parse, banner, step, tables):
    p = parse({"J": LIBS + banner + step})
    assert gaps(p) == {"MART.T.V": [("no_source_found", None, tables)]}
    [gap] = p["gaps"]
    assert " q " in f" {gap['context'].lower()} "
    assert any(source.endswith(".P") for source, _ in hops(p))


def test_a_bare_name_beside_a_qualified_one_is_of_the_only_table(parse):
    step = (
        "proc sql; create table mart.t as select a.p + q as v, "
        "put(a.d, date9.) as s, a.p + '01jan2020'd as w from raw.a a; quit;\n"
    )
    p = parse({"J": LIBS + BANNER + step})
    assert gaps(p) == {}
    assert ("RAW.A.Q", "MART.T.V") in hops(p)


# --- a value read by a function -------------------------------------------


@BOTH
@pytest.mark.parametrize(
    ("body", "column", "tables"),
    [
        ("dsid = open('raw.b'); v = getvarn(dsid, 1);", "V", ["RAW.B"]),
        ("dsid = open('raw.b'); v = getvarc(dsid, 1);", "V", ["RAW.B"]),
        ("dsid = open('raw.b'); v = attrn(dsid, 'nobs');", "V", ["RAW.B"]),
        ("dsid = open('raw.b'); v = fetch(dsid);", "V", ["RAW.B"]),
        ("dsid = open('raw.b'); u = getvarn(dsid, 1); v = u + 1;", "V",
         ["RAW.B"]),
        ("v = symget('mx');", "V", []),
    ],
)  # fmt: skip
def test_a_function_that_reads_out_of_sight_is_a_gap(
    parse, banner, body, column, tables
):
    step = f"data mart.t; set raw.a(keep=x); {body} keep x {column}; run;\n"
    p = parse({"J": LIBS + banner + step})
    assert gaps(p) == {f"MART.T.{column}": [("no_source_found", None, tables)]}
    assert generated(p) == set()


@BOTH
@pytest.mark.parametrize("lists", ["keep x v:;", "keep x; keep v;"])
def test_a_column_kept_by_a_prefix_or_a_second_keep_has_its_gap(
    parse, banner, lists
):
    step = f"data mart.t; set raw.a(keep=x); v = symget('mx'); {lists} run;\n"
    p = parse({"J": LIBS + banner + step})
    assert gaps(p)["MART.T.V"] == [("no_source_found", None, [])]


@BOTH
def test_a_column_dropped_by_a_prefix_has_no_gap(parse, banner):
    step = "data mart.t; set raw.a(keep=x); v = symget('mx'); drop v:; run;\n"
    p = parse({"J": LIBS + banner + step})
    assert gaps(p) == {}


@BOTH
def test_a_macro_variable_with_a_known_value_is_made_in_the_code(
    parse, banner
):
    step = "data mart.t; set raw.a(keep=x); v = symget('mx'); run;\n"
    p = parse({"J": LIBS + "%let mx = 5;\n" + banner + step})
    assert gaps(p) == {}
    assert generated(p) == {"MART.T.V"}


# --- code run as text -----------------------------------------------------

UPDATE = "proc sql; update mart.t set x = 1; quit;"


@BOTH
@pytest.mark.parametrize(
    ("run", "tables"),
    [
        (f"data _null_; call execute('{UPDATE}'); run;\n", []),
        (f"data _null_; rc = dosubl('{UPDATE}'); run;\n", []),
        (f'data _null_; call execute("proc sql; " || "{UPDATE[10:]}"); '
         "run;\n", []),
        ("data _null_; call execute('data mart.t; set raw.b; run;'); run;\n",
         ["RAW.B"]),
        ("data _null_; call execute('%fix(mart.t)'); run;\n", []),
    ],
)  # fmt: skip
def test_code_run_as_text_is_a_gap_on_the_table_it_writes(
    parse, banner, run, tables
):
    base = "data mart.t; set raw.a(keep=x y); run;\n"
    found = gaps(parse({"J": LIBS + banner + base + run}))
    assert set(found) == {"MART.T.X", "MART.T.Y"}
    [(reason, _, sources)] = found["MART.T.X"]
    assert reason in ("step_not_read", "macro_not_supplied")
    assert sources == tables


@BOTH
def test_code_made_from_data_is_flagged_on_the_job(parse, banner):
    run = (
        "data _null_; set raw.ctl(keep=nm);\n"
        "  call execute('proc sql; drop table '||nm||'; quit;'); run;\n"
    )
    p = parse({"J": LIBS + banner + run})
    [job] = p["jobs"]
    assert [
        f
        for f in p["flags"]
        if f["ref_id"] == f"job:{job['id']}"
        and "call execute" in f["context"].lower()
    ]


# --- a step that was not read still says what it makes ---------------------


@BOTH
def test_what_a_refused_step_makes_itself_is_no_gap(parse, banner):
    step = (
        "proc sql; create table mart.t as select dog(x) as c, today() as d, "
        "'a' as k, x from raw.a; quit;\n"
    )
    p = parse({"J": LIBS + banner + step})
    assert generated(p) == {"MART.T.D", "MART.T.K"}
    # `dog()` has no SQL form; the column it reads still gets its hop.
    assert ("RAW.A.X", "MART.T.C") in {
        (a.upper(), b.upper()) for a, b in hops(p)
    }
    assert set(gaps(p)) == set()


# --- words that are not column names ---------------------------------------


@BOTH
@pytest.mark.parametrize(
    "expression",
    [
        "'01jan2020'd",
        "'12:00't",
        '"01jan2020:00:00"dt',
        "'My Name'n",
        "'0a'x",
        "sum(of p id)",
        "max(1, of p id)",
    ],
)
def test_a_literal_suffix_and_of_are_no_column(parse, banner, expression):
    step = (
        "data mart.t; merge raw.a(keep=id p) raw.b(keep=id); by id; "
        f"v = {expression}; keep id p v; run;\n"
    )
    assert gaps(parse({"J": LIBS + banner + step})) == {}


# --- a macro written on one line -------------------------------------------


@BOTH
@pytest.mark.parametrize(
    "macro",
    [
        "%macro x(c); z=&c; %mend;",
        "%macro x(c); &c %mend x;",
    ],
)
def test_the_step_after_a_one_line_macro_is_read(parse, banner, macro):
    step = "data mart.t; set raw.a(keep=x y); run;\n"
    p = parse({"J": LIBS + banner + macro + "\n" + step})
    assert {("RAW.A.X", "MART.T.X"), ("RAW.A.Y", "MART.T.Y")} <= hops(p)


# --- a supplied macro whose code a step needs ------------------------------


def _parsed_inside(parse, banner, where, macro, step):
    given = {"macros": {"m": macro}} if where == "macros" else {}
    code = LIBS + (macro if where == "job" else "") + banner + step
    return parse({"J": code}, **given)


def _inside(parse, banner, where, macro, step):
    return gaps(_parsed_inside(parse, banner, where, macro, step))


def _from_raw(*pairs):
    """Hops from `raw.a` to `mart.t`, as "source target" column names."""
    return {
        (f"RAW.A.{source}".upper(), f"MART.T.{target}".upper())
        for source, target in (pair.split() for pair in pairs)
    }


WHERE = pytest.mark.parametrize("where", ["macros", "job"])
UNREAD = ("step_not_read", "m", ["RAW.A"])
DATA = "data mart.t; set raw.a(keep=x y w); %s run;\n"


@BOTH
@WHERE
@pytest.mark.parametrize(
    ("step", "passed"),
    [
        (DATA % "z=%m(y);", ["x x", "y y", "w w"]),
        (
            "proc sql; create table mart.t as select x, %m(y) as z "
            "from raw.a; quit;\n",
            ["x x"],
        ),
    ],
    ids=["data", "sql"],
)
@pytest.mark.parametrize("body", ["&c + w", "&c + &extra"])
def test_a_macro_that_adds_a_name_gives_a_gap(
    parse, banner, where, step, passed, body
):
    """The reader of hand-written code runs the macro, so it has the hops
    and no Gap. DI's own step is read as written. So is, in effect, a folder
    macro of one expression: it is kept as a call, so `w` is not seen."""
    macro = f"%macro m(c);\n{body}\n%mend;\n"
    step = "%let extra=w;\n" + step
    p = _parsed_inside(parse, banner, where, macro, step)
    if banner or (where == "macros" and body == "&c + w"):
        assert gaps(p)["MART.T.Z"] == [UNREAD]
    else:
        assert gaps(p) == {}
        assert hops(p) == _from_raw(*passed, "y z", "w z")


@BOTH
@WHERE
def test_a_macro_that_writes_a_statement_gives_a_gap(parse, banner, where):
    macro = "%macro m(c);\nz=&c;\n%mend;\n"
    p = _parsed_inside(parse, banner, where, macro, DATA % "%m(y)")
    if banner:
        assert gaps(p)["MART.T.X"] == [UNREAD]
        assert gaps(p)["MART.T.Y"] == [UNREAD]
    else:
        assert gaps(p) == {}
        assert hops(p) == _from_raw("x x", "y y", "w w", "y z")


@BOTH
@WHERE
def test_a_macro_that_writes_a_select_item_gives_a_gap(parse, banner, where):
    macro = "%macro m(c);\n&c as z\n%mend;\n"
    step = "proc sql; create table mart.t as select x, %m(y) from raw.a;quit;"
    p = _parsed_inside(parse, banner, where, macro, step)
    if banner:
        assert gaps(p)["MART.T.X"] == [UNREAD]
    else:
        assert gaps(p) == {}
        assert hops(p) == _from_raw("x x", "y z")


@BOTH
@WHERE
def test_a_macro_that_writes_nothing_gives_no_gap(parse, banner, where):
    macro = "%macro m(c);\n%let seen=&c;\n%mend;\n"
    assert _inside(parse, banner, where, macro, DATA % "%m(y)") == {}


# --- SAS's own macro statements and functions ------------------------------

QUIET = {
    "put": "%put NOTE: hi &c;",
    "if": "%if &c=1 %then %put yes;",
    "if_do": "%if %length(&c)=0 %then %do; %put none; %end;",
    "global": "%global g; %let g=%sysfunc(today());",
    "functions": "%put %upcase(&c) %str(a);",
    "loop": "%do i=1 %to 2; %put &i; %end;",
    "eval": "%local k; %let k=%eval(1+1);",
    "nested": "%put a; %n(&c)",
}
NESTED = "%macro n(c);\n%put &c;\n%mend;\n"


@WHERE
@pytest.mark.parametrize("body", QUIET.values(), ids=QUIET)
def test_a_macro_that_only_logs_or_sets_variables_gives_no_gap(
    parse, where, body
):
    macro = f"{NESTED}%macro m(c);\n{body}\n%mend;\n"
    assert _inside(parse, BANNER, where, macro, DATA % "%m(1)") == {}


@WHERE
@pytest.mark.parametrize(
    "body",
    [
        "%put a; w=x;",
        "%if &c=1 %then w=x;",
        "%if &c=1 %then %do; w=x; %end;",
        "%n(&c) w=x;",
        "%let rc=%sysfunc(dosubl(%str(data a; run;)));",
    ],
)
def test_a_macro_that_logs_and_adds_code_gives_a_gap(parse, where, body):
    macro = f"{NESTED}%macro m(c);\n{body}\n%mend;\n"
    found = _inside(parse, BANNER, where, macro, DATA % "%m(1)")
    assert found["MART.T.X"] == [UNREAD]


@pytest.mark.parametrize(
    "value",
    [
        "%eval(1+1)",
        "%sysevalf(1+2)",
        "%str(1)",
        "%upcase('a')",
        "%qsysfunc(today())",
        "mdy(1,1,%eval(2000+1))",
    ],
)
def test_a_constant_made_by_a_built_in_has_no_source(parse, value):
    step = f"data mart.t; set raw.a(keep=x y); z={value}; run;\n"
    p = parse({"J": LIBS + BANNER + step})
    assert gaps(p) == {}
    assert "MART.T.Z" in generated(p)


@pytest.mark.parametrize(
    "step",
    [
        "data mart.t; set raw.a(keep=x y); z=%upcase(x); run;\n",
        "proc sql; create table mart.t as select x, %upcase(x) as z "
        "from raw.a; quit;\n",
    ],
    ids=["data", "sql"],
)
def test_a_column_a_built_in_names_is_still_read(parse, step):
    p = parse({"J": LIBS + BANNER + step})
    assert ("RAW.A.X", "MART.T.Z") in hops(p)


HAND = "data mart.t; set raw.a(keep=x y); %s run;\n"


@pytest.mark.parametrize(
    "step",
    [
        HAND % "%sysget(x);",
        HAND % "%qscan(x,1);",
        "proc sql; create table mart.t as select x, %sysget(x) as y "
        "from raw.a; quit;\n",
    ],
    ids=["sysget", "qscan", "sql_sysget"],
)
def test_a_built_in_is_never_a_macro_to_supply(parse, step):
    p = parse({"J": LIBS + step})
    ((found,),) = gaps(p).values()
    assert found == ("step_not_read", None, ["RAW.A"])


@pytest.mark.parametrize(
    "step, source",
    [
        (HAND % "z=%scan(x,1);", "X"),
        (HAND % "z=%qsubstr(x,1,1);", "X"),
        (
            "proc sql; create table mart.t as select x, %scan(y,1) as z "
            "from raw.a; quit;\n",
            "Y",
        ),
    ],
    ids=["scan", "qsubstr", "sql_scan"],
)
def test_a_built_in_of_known_text_is_worked_out(parse, step, source):
    p = parse({"J": LIBS + step})
    into_z = {s.upper() for s, t in hops(p) if t.upper() == "MART.T.Z"}
    assert into_z == {f"RAW.A.{source}"}
    assert not p["gaps"]


def test_a_macro_that_is_missing_is_still_named(parse):
    p = parse({"J": LIBS + HAND % "%other(x);"})
    assert gaps(p)["MART.T"] == [("macro_not_supplied", "other", ["RAW.A"])]


# --- a macro we were given that has the name of one of SAS's own ----------

OWN_NAMES = pytest.mark.parametrize(
    "name",
    [
        "verify",
        "cmpres",
        "datatyp",
        "qleft",
        "left",
        "trim",
        "lowcase",
        "index",
        "length",
        "scan",
        "list",
        "window",
    ],
)
SUPPLY = pytest.mark.parametrize("where", ["macros", "job", "include"])


def _given(parse, where, name, macro, steps):
    """The run with the macro in a macro folder, in the job, in a file the
    job includes, or (`nowhere`) not supplied."""
    macros = {"macros": {name: macro}} if where == "macros" else {}
    ahead = macro if where == "job" else ""
    jobs = {}
    if where == "include":
        ahead = "%include 'shared.sas';\n"
        jobs["shared"] = macro
    return parse({"J": LIBS + ahead + steps, **jobs}, **macros)


@OWN_NAMES
@SUPPLY
def test_a_given_macro_is_read_by_its_body_whatever_its_name(
    parse, where, name
):
    macro = f"%macro {name}(c);\nz=x;\n%mend;\n"
    step = BANNER + DATA % f"%{name}(1)"
    p = _given(parse, where, name, macro, step)
    unread = [("step_not_read", name, ["RAW.A"])]
    assert gaps(p)["MART.T.X"] == unread
    assert gaps(p)["MART.T.Y"] == unread
    assert f"unrecognised macro %{name}:" in json.dumps(p["flags"])


@OWN_NAMES
def test_a_name_of_sas_that_nobody_supplied_is_sas_own(parse, name):
    p = _given(parse, "nowhere", name, "", BANNER + DATA % f"%{name}(1)")
    assert gaps(p) == {}
    assert "unrecognised macro" not in json.dumps(p["flags"])


VALUES = pytest.mark.parametrize(
    "step",
    [
        DATA % "z=%{}(1);",
        "proc sql; create table mart.t as select x, %{}(1) as z "
        "from raw.a; quit;\n",
        "proc sql; create table mart.t as select x, y from raw.a; "
        "update mart.t set z = %{}(1); quit;\n",
    ],
    ids=["data", "sql", "update"],
)


@OWN_NAMES
@SUPPLY
@VALUES
def test_a_value_from_a_given_macro_is_not_made_in_the_code(
    parse, where, name, step
):
    macro = f"%macro {name}(c);\n&c + w\n%mend;\n"
    p = _given(parse, where, name, macro, BANNER + step.format(name))
    assert [g[:2] for g in gaps(p)["MART.T.Z"]] == [("step_not_read", name)]
    assert "MART.T.Z" not in generated(p)


@OWN_NAMES
@VALUES
def test_a_value_from_sas_own_macro_is_made_in_the_code(parse, name, step):
    p = _given(parse, "nowhere", name, "", BANNER + step.format(name))
    assert "MART.T.Z" not in gaps(p)


BETWEEN = (
    "{0}data mart.u; set raw.a(keep=y); run;\n\n%{1};\n\n"
    "{0}data mart.v; set mart.t(keep=z); run;\n"
)
WRITES = "data mart.t; set raw.a(keep=x); z=x; run;"


@OWN_NAMES
@WHERE
def test_a_given_macro_between_di_steps_keeps_its_hops(parse, where, name):
    macro = f"%macro {name};\n{WRITES}\n%mend;\n"
    p = _given(parse, where, name, macro, BETWEEN.format(BANNER, name))
    assert {("RAW.A.X", "MART.T.X"), ("RAW.A.X", "MART.T.Z")} <= hops(p)
    assert gaps(p) == {}


@OWN_NAMES
def test_a_name_of_sas_between_di_steps_is_no_missing_macro(parse, name):
    p = _given(parse, "nowhere", name, "", BETWEEN.format(BANNER, name))
    assert all(m is None for g in gaps(p).values() for _, m, _ in g)


@OWN_NAMES
@WHERE
def test_a_given_macro_called_by_another_is_read_by_its_body(
    parse, where, name
):
    def found(body):
        inner = f"%macro {name}(c);\n{body}\n%mend;\n"
        macro = f"{inner}%macro m(c);\n%{name}(&c)\n%mend;\n"
        step = BANNER + DATA % "%m(1)"
        return gaps(_given(parse, where, "m", macro, step))

    assert found("%put &c;") == {}
    assert found("w=x;")["MART.T.X"] == [UNREAD]


@pytest.mark.parametrize("name", ["rcSet", "etls_setup"])
def test_the_macros_di_puts_in_its_jobs_stay_plumbing(parse, name):
    macro = f"%macro {name}(c);\n%global rc; %let rc=&c;\n%mend;\n"
    steps = BANNER + DATA % "" + f"%{name}(&syserr);\n"
    p = _given(parse, "job", name, macro, steps)
    assert gaps(p) == {}
    assert "unrecognised macro" not in json.dumps(p["flags"])


@WHERE
@pytest.mark.parametrize("quote", ["'", '"'])
def test_a_quote_marked_with_a_percent_opens_no_string(parse, where, quote):
    mark = f"%str(%{quote})"
    macro = f"%macro m(c);\n%put it{mark}s; z=w; %put {mark};\n%mend;\n"
    found = _inside(parse, BANNER, where, macro, DATA % "%m(1)")
    assert found["MART.T.X"] == [UNREAD]


@WHERE
@pytest.mark.parametrize("quote", ["'", '"'])
def test_a_marked_quote_in_a_log_line_hides_nothing(parse, where, quote):
    macro = f"%macro m(c);\n%put it%str(%{quote})s &c;\n%mend;\n"
    assert _inside(parse, BANNER, where, macro, DATA % "%m(1)") == {}


# --- SQL that writes without a query ---------------------------------------

_MADE = "data mart.t; set raw.a(keep=k x y); run;\n"


def _di_sql(statement):
    return BANNER + _MADE + BANNER + f"proc sql;\n{statement}\nquit;\n"


@pytest.mark.parametrize(
    "statement",
    [
        "update mart.t set x = x + 1, y = 'u';",
        "merge into mart.t t using raw.b s on (t.k = s.k) "
        "when matched then update set t.x = s.x, t.y = 'u' "
        "when not matched then insert (k, z) values (s.k, 'n');",
        "connect to oracle (path=x); execute (insert into mart.t (k, z) "
        "select k, trunc(sysdate) from mart.t) by oracle;",
    ],
    ids=["update", "merge", "pass-through"],
)
def test_a_sql_write_with_no_source_to_find_is_no_gap(parse, statement):
    p = parse({"J": LIBS + _di_sql(statement)})
    assert gaps(p) == {}


def test_a_merge_value_with_no_source_found_is_a_gap(parse):
    statement = (
        "merge into mart.t t using raw.b s on (t.k = s.k) "
        "when not matched then insert (k, z) values (s.k, &unset);"
    )
    p = parse({"J": LIBS + _di_sql(statement)})
    assert set(gaps(p)) == {"MART.T.Z"}


def test_a_table_made_by_unread_database_sql_is_a_gap(parse):
    statement = (
        "connect to oracle (path=x); create table mart.u as select * from "
        "connection to oracle (select cast(x as int) as x from s.a);"
    )
    p = parse({"J": LIBS + BANNER + f"proc sql;\n{statement}\nquit;\n"})
    [(reason, _, _)] = gaps(p)["MART.U"]
    assert reason == "step_not_read"


# --- a value that depends on the order of the rows -----------------------


def _flagged(p, words):
    columns = {f"column:{key}": name for key, name in _columns(p).items()}
    return {
        columns[f["ref_id"]]
        for f in p["flags"]
        if f["ref_id"] in columns and words in f["context"]
    }


def _froms(p, table):
    return {(a, b) for a, b in hops(p) if b.startswith(f"{table}.")}


ORDER = "order of the rows"
# step, the columns it flags, their hops
ROW_ORDER = {
    "lag": (
        "data mart.c; set raw.a(keep=x); y = lag(x); run;\n",
        {"Y"},
        {("X", "X"), ("X", "Y")},
    ),
    "retain": (
        "data mart.c; set raw.a(keep=x);\n"
        "  retain y; if x > 0 then y = x; run;\n",
        {"Y"},
        {("X", "X"), ("X", "Y")},
    ),
    "first": (
        "data mart.c; set raw.a(keep=id); by id; y = first.id; run;\n",
        {"Y"},
        {("ID", "ID"), ("ID", "Y")},
    ),
    "dedup": (
        "data mart.c; set raw.a(keep=id x); by id; if first.id; run;\n",
        {"X"},
        {("ID", "ID"), ("X", "X")},
    ),
    "counter": (
        "data mart.c; set raw.a(keep=x); y = _n_; z = x + _n_; run;\n",
        {"Z"},
        {("X", "X"), ("X", "Z")},
    ),
    "sum": (
        "data mart.c; set raw.a(keep=x); seq + 1; run;\n",
        {"SEQ"},
        {("X", "X")},
    ),
}


@pytest.mark.parametrize("name", ROW_ORDER)
def test_row_order_is_flagged_and_is_no_gap(parse, name):
    step, flagged, expected = ROW_ORDER[name]
    named = " ".join(sorted({b for _, b in expected}))
    later = f"data mart.d; set mart.c(keep={named}); run;\n"
    p = parse({"J": LIBS + step + later})
    assert gaps(p) == {}
    # the translator refuses `retain` here: its flag says why in its own words
    words = {"counter": "row counter", "retain": "row to row"}.get(name, ORDER)
    assert {f"MART.C.{c}" for c in flagged} <= _flagged(p, words)
    assert ("MART.C.Y" in generated(p)) == (name == "counter")
    assert {(f"RAW.A.{a}", f"MART.C.{b}") for a, b in expected} == {
        (a, b) for a, b in _froms(p, "MART.C") if a != b
    }


def test_a_many_to_many_merge_is_flagged_and_is_no_gap(parse):
    p = parse(
        {
            "J": LIBS
            + "proc sort data=raw.a out=work.a; by id x; run;\n"
            + "proc sort data=raw.b out=work.b; by id z; run;\n"
            + "data mart.c; merge work.a(keep=id x) work.b(keep=id z);\n"
            + "  by id; run;\n"
            + "data mart.d; set mart.c; run;\n"
        }
    )
    assert gaps(p) == {
        "WORK.A": [("no_source_found", None, ["RAW.A"])],
        "WORK.B": [("no_source_found", None, ["RAW.B"])],
    }
    assert {"MART.C.X", "MART.C.Z"} <= _flagged(p, ORDER) | _flagged(
        p, "position"
    )
    assert {("WORK.A.X", "MART.C.X"), ("WORK.B.Z", "MART.C.Z")} <= hops(p)


def test_nodupkey_is_flagged_and_is_no_gap(parse):
    p = parse(
        {
            "J": LIBS
            + "proc sort data=raw.a(keep=id x) out=mart.c nodupkey;\n"
            + "  by id; run;\n"
            + "data mart.d; set mart.c; run;\n"
        }
    )
    assert gaps(p) == {}
    assert "MART.C.X" in _flagged(p, "nodupkey")
    assert ("RAW.A.X", "MART.C.X") in hops(p)


@pytest.mark.parametrize("value", ["x", "x + _n_"], ids=["plain", "row_order"])
def test_an_uncertain_source_keeps_its_gap(parse, value):
    p = parse(
        {
            "J": LIBS
            + "data mart.c; merge raw.a raw.b; by id;\n"
            + f"  y = {value}; keep id y; run;\n"
            + "data mart.d; set mart.c(keep=id y); run;\n"
        }
    )
    assert [r for r, _, _ in gaps(p)["MART.C.Y"]] == ["no_source_found"]
    assert set(gaps(p)) == {"MART.C.Y"}
    assert "MART.C.Y" in _flagged(p, "may come from any of")
    assert ("MART.C.Y", "MART.D.Y") in hops(p)
    assert ("MART.C.Y" in _flagged(p, ORDER)) == (value != "x")


@pytest.mark.parametrize("banner", ["", BANNER])
def test_the_by_variable_of_modify_is_a_column_of_the_master(parse, banner):
    """Every BY variable of MODIFY is in the master: it is listed, takes no
    hop of its own and has no Gap."""
    p = parse(
        {
            "a": LIBS + banner + "data mart.total;\n"
            "  modify mart.total stg.day (keep=shop till sales);\n"
            "  by shop descending till;\n"
            "  run_total = sum(run_total, sales);\n"
            "  replace;\n"
            "run;\n"
        }
    )

    assert {"MART.TOTAL.SHOP", "MART.TOTAL.TILL"} <= set(_columns(p).values())
    assert not {"MART.TOTAL.SHOP", "MART.TOTAL.TILL"} & set(gaps(p))
    assert not {t for _, t in hops(p)} & {"MART.TOTAL.SHOP", "MART.TOTAL.TILL"}


@pytest.mark.parametrize("banner", ["", BANNER])
def test_keep_of_a_table_named_by_data_lists_its_column(parse, banner):
    """`keep=` names a variable the step must hold, whatever table `&src`
    is. The step's own `drop` still takes one off, and `rename=` names it."""
    p = parse(
        {
            "a": LIBS + "%let src = stg.shop;\n"
            "proc sql noprint;\n"
            "  select name into :src from stg.control;\n"
            "quit;\n" + banner + "data mart.picked;\n"
            "  set &src (keep = shop_id till rename=(till=counter)\n"
            "            drop = gone);\n"
            "  total = 1;\n"
            "  drop shop_id;\n"
            "run;\n"
        }
    )

    listed = {c for c in _columns(p).values() if c.startswith("MART.PICKED.")}
    assert listed - {"MART.PICKED.TOTAL"} == {"MART.PICKED.COUNTER"}
    assert [g[0] for g in gaps(p)["MART.PICKED.COUNTER"]] == ["step_not_read"]


@pytest.mark.parametrize("banner", ["", BANNER])
def test_a_table_named_by_data_with_no_keep_leaves_the_table_open(
    parse, banner
):
    """`&src` brings columns nothing names, beside `total` and `a`."""
    p = parse(
        {
            "a": LIBS + "%let src = stg.shop;\n"
            "proc sql noprint;\n"
            "  select name into :src from stg.control;\n"
            "quit;\n" + banner + "data mart.picked;\n"
            "  set &src;\n"
            "  total = 1;\n"
            "run;\n" + banner + "data mart.two;\n"
            "  set &src (keep=a) &src;\n"
            "run;\n"
        }
    )

    assert {"MART.PICKED", "MART.TWO"} <= set(gaps(p))


def test_a_column_the_scd2_loader_sets_in_staging_is_listed(parse):
    """DI stages new versions through `work.etls_*` and appends them: the
    target has the column set there, made from no column, whether or not
    the value of the macro variable is known."""
    p = parse(
        {
            "a": LIBS + BANNER + "%let _OUTPUT = mart.shop;\n"
            "%let etls_scdBusKey = SHOP_ID;\n"
            "%let etls_scdRunDttm = %sysfunc(datetime());\n"
            "data work.etls_insert;\n"
            "  set work.etls_new;\n"
            "  VALID_FROM_DTTM = &etls_scdRunDttm;\n"
            "  etls_key + 1;\n"
            "run;\n"
            "proc append base=&_OUTPUT data=work.etls_insert force;\n"
            "run;\n"
        }
    )

    listed = set(_columns(p).values())
    assert "MART.SHOP.VALID_FROM_DTTM" in listed
    assert "MART.SHOP.ETLS_KEY" not in listed
    assert "MART.SHOP.VALID_FROM_DTTM" not in gaps(p)
    assert "MART.SHOP.VALID_FROM_DTTM" not in {t for _, t in hops(p)}


@pytest.mark.parametrize("banner", ["", BANNER])
@pytest.mark.parametrize("output", ["output", "output mart.total"])
def test_rows_that_modify_adds_take_the_by_variable_of_the_transaction(
    parse, banner, output
):
    """An unmatched transaction row is written to the master by OUTPUT, so
    `shop` comes from `stg.day` there, under the name it has there."""
    p = parse(
        {
            "a": LIBS + banner + "data mart.total;\n"
            "  modify mart.total stg.day (keep=store sales\n"
            "                            rename=(store=shop));\n"
            "  by shop;\n"
            "  run_total = sum(run_total, sales);\n"
            "  if _iorc_ = 0 then replace;\n"
            f"  else {output};\n"
            "run;\n"
        }
    )

    into = {s for s, t in hops(p) if t == "MART.TOTAL.SHOP"}
    assert into == {"STG.DAY.STORE"}
    assert "MART.TOTAL.SHOP" not in gaps(p)


@pytest.mark.parametrize("banner", ["", BANNER])
def test_output_to_another_table_adds_no_row_to_the_master(parse, banner):
    p = parse(
        {
            "a": LIBS + banner + "data mart.total mart.unmatched;\n"
            "  modify mart.total stg.day (keep=shop sales);\n"
            "  by shop;\n"
            "  if _iorc_ = 0 then replace mart.total;\n"
            "  else output mart.unmatched;\n"
            "run;\n"
        }
    )

    assert not {s for s, t in hops(p) if t == "MART.TOTAL.SHOP"}
    assert "MART.TOTAL.SHOP" not in gaps(p)


@pytest.mark.parametrize("banner", ["", BANNER])
def test_rows_added_from_a_transaction_named_by_data_leave_a_gap(
    parse, banner
):
    p = parse(
        {
            "a": LIBS + "%let src = stg.day;\n"
            "proc sql noprint;\n"
            "  select name into :src from stg.control;\n"
            "quit;\n" + banner + "data mart.total;\n"
            "  modify mart.total &src;\n"
            "  by shop;\n"
            "  output;\n"
            "run;\n"
        }
    )

    assert not {s for s, t in hops(p) if t == "MART.TOTAL.SHOP"}
    assert "MART.TOTAL.SHOP" in gaps(p)


@pytest.mark.parametrize(
    "statement",
    [
        "total = output;",
        "put 'split; output; by depot;';",
        "/* ; output; */ note = 'sorted; by hand;';",
    ],
)
def test_a_word_in_an_expression_or_string_is_no_statement(parse, statement):
    p = parse(
        {
            "a": LIBS + "data mart.total;\n"
            "  modify mart.total stg.day (keep=shop sales);\n"
            "  by shop;\n"
            f"  {statement}\n"
            "  replace;\n"
            "run;\n"
        }
    )

    assert ("STG.DAY.SHOP", "MART.TOTAL.SHOP") not in hops(p)
    listed = set(_columns(p).values())
    assert not listed & {"MART.TOTAL.DEPOT", "MART.TOTAL.HAND"}


@pytest.mark.parametrize(
    "output",
    ["lab: output;", "select; when (sales) output; otherwise; end;"],
)
def test_output_is_a_statement_wherever_one_may_start(parse, output):
    p = parse(
        {
            "a": LIBS + "data mart.total;\n"
            "  modify mart.total stg.day (keep=shop sales);\n"
            "  by shop;\n"
            f"  {output}\n"
            "run;\n"
        }
    )

    assert ("STG.DAY.SHOP", "MART.TOTAL.SHOP") in hops(p)


def _stages(parse, step: str):
    """An SCD2 loader whose staging step is `step`."""
    return parse(
        {
            "a": LIBS + BANNER + "%let _OUTPUT = mart.shop;\n"
            "%let etls_scdBusKey = SHOP_ID;\n"
            f"data work.etls_insert;\n  {step}\nrun;\n"
            "proc append base=&_OUTPUT data=work.etls_insert force;\n"
            "run;\n"
        }
    )


@pytest.mark.parametrize(
    "value",
    ["load_ts", "old_id + 1", "sum(load_ts, closed_on)"],
)
def test_a_staged_column_that_reads_an_unknown_source_is_a_gap(parse, value):
    p = _stages(parse, f"set work.etls_new; ROW_VERSION_ID = {value};")

    assert "MART.SHOP.ROW_VERSION_ID" in set(_columns(p).values())
    assert "MART.SHOP.ROW_VERSION_ID" in gaps(p)
    assert "MART.SHOP.ROW_VERSION_ID" not in {t for _, t in hops(p)}


def test_a_hop_from_the_scratch_tables_is_not_drawn_so_it_is_a_gap(parse):
    p = _stages(
        parse, "set work.etls_new (keep=load_ts); VALID_FROM_DTTM = load_ts;"
    )

    assert "MART.SHOP.VALID_FROM_DTTM" in gaps(p)


@pytest.mark.parametrize("value", ["1", "datetime()", "'load_ts'", "&not_set"])
def test_a_staged_value_that_reads_no_variable_is_no_gap(parse, value):
    p = _stages(parse, f"set work.etls_new; ROW_VERSION_ID = {value};")

    assert "MART.SHOP.ROW_VERSION_ID" in set(_columns(p).values())
    assert "MART.SHOP.ROW_VERSION_ID" not in gaps(p)


def test_a_staged_column_is_traced_to_a_known_input_column(parse):
    p = _stages(
        parse,
        "merge work.etls_new raw.changes (keep=SHOP_ID load_ts);\n"
        "  by SHOP_ID; t = load_ts; VALID_FROM_DTTM = t;",
    )

    into = {s for s, t in hops(p) if t == "MART.SHOP.VALID_FROM_DTTM"}
    assert into == {"RAW.CHANGES.LOAD_TS"}
    assert "MART.SHOP.VALID_FROM_DTTM" not in gaps(p)


@pytest.mark.parametrize("left_out", ["keep SHOP_ID;", "drop VALID_TO_DTTM;"])
def test_a_staged_column_the_step_leaves_out_is_not_listed(parse, left_out):
    p = _stages(
        parse, f"set work.etls_new; VALID_TO_DTTM = closed_on; {left_out}"
    )

    assert "MART.SHOP.VALID_TO_DTTM" not in set(_columns(p).values())


_LOADED = (
    LIBS + BANNER + "%let _OUTPUT = mart.shop;\n"
    "%let etls_scdBusKey = SHOP_ID;\n"
    "data work.etls_incoming;\n"
    "  set stg.shop (keep=SHOP_ID SHOP_NAME);\n"
    "run;\n"
    "data work.etls_insert;\n"
    "  set work.etls_incoming;\n"
    "  VALID_FROM_DTTM = 1;\n"
    "run;\n"
    "proc append base=&_OUTPUT data=work.etls_insert force;\n"
    "run;\n"
)


@pytest.mark.parametrize(
    "step",
    [
        "data mart.copy; set mart.shop; run;",
        "data mart.copy; set mart.shop (drop=SHOP_NAME); run;",
        "data mart.copy; set mart.shop (keep=VALID_:); run;",
        "data mart.copy; merge mart.shop stg.day; by SHOP_ID; run;",
        "proc sql; create table mart.copy as select * from mart.shop; quit;",
        "proc sql; create table mart.copy as select a.* from mart.shop a; "
        "quit;",
        "proc sort data=mart.shop out=mart.copy; by SHOP_ID; run;",
        "proc copy in=mart out=work; select shop; run;",
        "data mart.copy; set mart.shop;\n"
        "  if SHOP_ID and SHOP_NAME and VALID_FROM_DTTM; run;",
    ],
)
def test_a_copy_of_all_of_an_scd2_loader_target_may_lack_columns(parse, step):
    p = parse({"a": _LOADED, "b": LIBS + BANNER + step + "\n"})

    names = {
        t["id"]: f"{t['libref']}.{t['name']}".upper() for t in p["tables"]
    }
    assert {"MART.COPY", "WORK.SHOP"} & {
        names[g["table_id"]] for g in p["gaps"] if g["column_id"] is None
    }


@pytest.mark.parametrize(
    "step",
    [
        "data mart.copy; set mart.shop (keep=SHOP_ID SHOP_NAME); run;",
        "data mart.copy (keep=SHOP_ID); set mart.shop; run;",
        "proc sql; create table mart.copy as\n"
        "  select SHOP_ID, SHOP_NAME, VALID_FROM_DTTM from mart.shop; quit;",
        "proc sql; create table mart.copy as\n"
        "  select SHOP_NAME from mart.shop where SHOP_ID * 2 > 1; quit;",
        "proc sort data=mart.shop (keep=SHOP_ID) out=mart.copy;\n"
        "  by SHOP_ID; run;",
    ],
)
def test_a_read_that_names_the_loader_columns_has_no_such_gap(parse, step):
    p = parse({"a": _LOADED, "b": LIBS + BANNER + step + "\n"})

    assert not any("SCD2 loader stages" in g["context"] for g in p["gaps"])


_PLAIN_COPY = "data mart.copy; set mart.shop; run;\n"


def test_a_plain_job_copying_all_of_a_loader_target_has_the_gap(parse):
    p = parse({"a": _LOADED, "b": LIBS + _PLAIN_COPY})
    assert any("SCD2 loader stages" in g["context"] for g in p["gaps"])


_STAGED_GAP = "SCD2 loader stages"


def _staged_gaps(printed: dict, table: str) -> list[str]:
    tables = _tables(printed)
    return [
        g["context"]
        for g in printed["gaps"]
        if tables[g["table_id"]].lower() == table
        and _STAGED_GAP in g["context"]
    ]


def test_a_copy_that_drops_every_staged_column_has_the_gap(parse):
    copier = (
        "data mart.copy; set mart.shop (drop=SHOP_ID SHOP_NAME"
        " VALID_FROM_DTTM); run;"
    )

    printed = parse({"a_load": _LOADED, "b_copy": LIBS + copier})

    assert _staged_gaps(printed, "mart.copy")


@pytest.mark.parametrize(
    "copier",
    [
        "data mart.copy; merge mart.shop stg.day (keep=SHOP_ID D);\n"
        " by SHOP_ID; if SHOP_NAME ne '' and VALID_FROM_DTTM; run;",
        "data mart.out2 (keep=SHOP_ID) mart.copy; set mart.shop;\n"
        " if SHOP_ID and SHOP_NAME and VALID_FROM_DTTM; run;",
        "data mart.copy; set mart.shop (keep=SHOP_:);\n"
        " if SHOP_ID and SHOP_NAME; run;",
        "data mart.copy; set mart.shop; N = 'keep'; run;",
    ],
    ids=["other-keep", "other-output", "prefix-keep", "word"],
)
@pytest.mark.parametrize("head", [LIBS + BANNER, LIBS], ids=["di", "plain"])
def test_only_an_explicit_keep_of_the_copy_closes_the_loader_gap(
    parse, copier, head
):
    printed = parse({"a_load": _LOADED, "b_copy": head + copier})

    assert _staged_gaps(printed, "mart.copy")


@pytest.mark.parametrize(
    "copier",
    [
        "proc means data=mart.shop; class SHOP_ID; var VALID_FROM_DTTM;\n"
        " output out=mart.copy sum=S; run;",
        "proc freq data=mart.shop; tables SHOP_NAME / out=mart.copy; run;",
        "proc transpose data=mart.shop out=mart.copy; var SHOP_NAME; run;",
        "proc sql; create table mart.copy as select b.*, a.SHOP_NAME\n"
        " from stg.day b left join mart.shop a on a.SHOP_ID = b.SHOP_ID;"
        " quit;",
        "proc sql; create table mart.copy as select SHOP_ID,\n"
        " 1.*VALID_FROM_DTTM as N from mart.shop; quit;",
    ],
    ids=["means", "freq", "transpose", "other-star", "times"],
)
def test_a_step_that_names_what_it_takes_has_no_loader_gap(parse, copier):
    printed = parse({"a_load": _LOADED, "b_copy": LIBS + copier})

    assert not _staged_gaps(printed, "mart.copy")


def test_a_table_the_job_writes_in_full_later_is_not_staged(parse):
    later = (
        "%let _OUTPUT = mart.outlet;\nproc sql; create table &_OUTPUT as"
        " select D, E from stg.day; quit;\n"
    )

    printed = parse(
        {
            "a_load": _LOADED + later,
            "b_copy": LIBS + "data mart.copy; set mart.outlet; run;",
        }
    )

    assert not _staged_gaps(printed, "mart.copy")


@pytest.mark.parametrize("copier", ["b", "0"])
def test_a_columns_export_lists_the_whole_loader_target(tmp_path, copier):
    code = tmp_path / "code"
    code.mkdir()
    (code / "a.sas").write_text(_LOADED)
    (code / f"{copier}.sas").write_text(LIBS + _PLAIN_COPY)
    names = ["SHOP_ID", "SHOP_NAME", "VALID_FROM_DTTM", "CURRENT_IND"]
    export = tmp_path / "columns.csv"
    export.write_text(
        "libname,memname,memtype,name,type,length,varnum,format,label\n"
        + "".join(
            f"MART,SHOP,DATA,{n},num,8,{i},,\n" for i, n in enumerate(names, 1)
        )
    )
    out = tmp_path / "p.json"
    args = ["--code-dir", code, "--output", out, "--columns", export]
    result = CliRunner().invoke(main, [str(a) for a in args])
    assert result.exit_code == 0, result.output
    p = json.loads(out.read_text())
    tables = {
        t["id"]: f"{t['libref']}.{t['name']}".upper() for t in p["tables"]
    }
    copied = {
        c["name"].upper()
        for c in p["columns"]
        if tables[c["table_id"]] == "MART.COPY"
    }
    assert copied >= set(names)
    assert not [g for g in p["gaps"] if tables[g["table_id"]] == "MART.COPY"]


@pytest.mark.parametrize("exported", [False, True])
@pytest.mark.parametrize("own_job", [False, True])
@pytest.mark.parametrize(
    "copier",
    [
        "data mart.copy; set mart.shop; run;\n",
        "proc sql; create table mart.copy as\n"
        "  select * from mart.shop; quit;\n",
        BANNER + "data mart.copy; set mart.shop; run;\n",
    ],
)
def test_a_copy_carries_what_the_loader_sets_in_staging(
    tmp_path, copier, own_job, exported
):
    loader = (
        LIBS + BANNER + "%let _OUTPUT = mart.shop;\n"
        "%let etls_scdBusKey = SHOP_ID;\n"
        "%let etls_scdRunDttm = %sysfunc(datetime());\n"
        "data work.etls_new; set stg.day(keep=SHOP_ID AMOUNT); run;\n"
        "data work.etls_insert; set work.etls_new;\n"
        "  VALID_FROM_DTTM = &etls_scdRunDttm; run;\n"
        "proc append base=&_OUTPUT data=work.etls_insert force; run;\n"
    )
    code = tmp_path / "code"
    code.mkdir()
    if own_job:
        (code / "a.sas").write_text(loader + copier)
    else:
        (code / "a.sas").write_text(loader)
        (code / "b.sas").write_text(LIBS + copier)
    out = tmp_path / "provenance.json"
    args = ["--code-dir", code, "--output", out]
    if exported:
        export = tmp_path / "columns.csv"
        export.write_text(
            "libname,memname,memtype,name,type,length,varnum,format,label\n"
            "MART,SHOP,DATA,SHOP_ID,num,8,1,,\n"
            "MART,SHOP,DATA,AMOUNT,num,8,2,,\n"
            "MART,SHOP,DATA,VALID_FROM_DTTM,num,8,3,,\n"
        )
        args += ["--columns", str(export)]

    result = CliRunner().invoke(main, [str(a) for a in args])

    assert result.exit_code == 0, result.output
    p = json.loads(out.read_text())
    assert "MART.COPY.VALID_FROM_DTTM" in set(_columns(p).values())
    assert (
        "MART.SHOP.VALID_FROM_DTTM",
        "MART.COPY.VALID_FROM_DTTM",
    ) in hops(p)
    assert bool(_staged_gaps(p, "mart.copy")) is not exported


def test_a_later_staging_step_keeps_what_the_loader_already_set(parse):
    loader = (
        LIBS + BANNER + "%let _OUTPUT = mart.shop;\n"
        "%let etls_scdBusKey = SHOP_ID;\n"
        "data work.etls_insert; set work.etls_new;\n"
        "  VALID_FROM_DTTM = 1; run;\n"
        "data work.etls_close; set stg.day(keep=SHOP_ID); run;\n"
    )

    p = parse({"a": loader, "b": LIBS + _PLAIN_COPY})

    assert (
        "MART.SHOP.VALID_FROM_DTTM",
        "MART.COPY.VALID_FROM_DTTM",
    ) in hops(p)
    assert ("MART.SHOP.SHOP_ID", "MART.COPY.SHOP_ID") in hops(p)
    assert _staged_gaps(p, "mart.copy")


@pytest.mark.parametrize("own_job", [False, True])
@pytest.mark.parametrize(
    "rewrite",
    [
        "data mart.shop; set stg.other(keep=X); run;\n",
        "proc sql; create table mart.shop as\n"
        "  select X from stg.other; quit;\n",
    ],
)
def test_a_full_rewrite_drops_what_the_loader_set(parse, rewrite, own_job):
    loader = (
        LIBS + BANNER + "%let _OUTPUT = mart.shop;\n"
        "%let etls_scdBusKey = SHOP_ID;\n"
        "data work.etls_insert; set work.etls_new;\n"
        "  VALID_FROM_DTTM = 1; run;\n"
    )
    jobs = {"a": loader + rewrite}
    if own_job:
        jobs["a"] += _PLAIN_COPY
    else:
        jobs["b"] = LIBS + _PLAIN_COPY

    p = parse(jobs)

    assert ("MART.SHOP.X", "MART.COPY.X") in hops(p)
    assert "MART.COPY.VALID_FROM_DTTM" not in set(_columns(p).values())


def test_modify_by_variable_is_made_with_or_without_a_columns_export(
    parse, tmp_path
):
    """An export lets the step be followed; the BY variable reads the same."""
    export = tmp_path / "columns.csv"
    export.write_text(
        "libname,memname,memtype,name,type,length,varnum,format,label\n"
        "MART,TOTAL,DATA,SHOP,char,8,1,,\n"
        "MART,TOTAL,DATA,RUN_TOTAL,num,8,2,,\n"
        "STG,DAY,DATA,SHOP,char,8,1,,\n"
        "STG,DAY,DATA,SALES,num,8,2,,\n"
    )
    job = (
        LIBS + "data mart.total;\n"
        "  modify mart.total stg.day (keep=shop sales);\n"
        "  by shop;\n"
        "  run_total = sum(run_total, sales);\n"
        "  replace;\n"
        "run;\n"
    )

    for extra in ([], ["--columns", str(export)]):
        p = parse({"a": job}, extra=extra)
        names = _columns(p)
        made = {names[c["id"]]: c["generated_in"] for c in p["columns"]}
        assert made["MART.TOTAL.SHOP"], extra
