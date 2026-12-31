"""A table a step writes has a Gap unless every column of it is listed."""

import pytest

from tests.test_parser.test_gaps_cli import BANNER, LIBS
from tests.test_parser.test_user_program_lineage import hops, parse
from tests.test_sas_dbt.conftest import run_sas_dbt

ROWS = """\
data work.d;
  input id amt;
  datalines;
1 2
;
{after}
title 'Totals of the data set by region';
data work.e;
  set work.d;
run;
"""


def tables(p: dict) -> set[str]:
    return {f"{t['libref']}.{t['name']}".lower() for t in p["tables"]}


def of(p: dict, name: str) -> set[str]:
    ids = {t["id"] for t in p["tables"] if t["name"].lower() == name}
    return {c["name"].lower() for c in p["columns"] if c["table_id"] in ids}


def table_gaps(p: dict) -> dict[str, str]:
    names = {t["id"]: t["name"].lower() for t in p["tables"]}
    return {
        names[g["table_id"]]: g["context"]
        for g in p["gaps"]
        if not g["column_id"]
    }


@pytest.mark.parametrize(
    "after",
    [
        "",
        "ods listing;",
        "options nodate;",
        "footnote 'Read from the data file';",
        "run;",
    ],
)
def test_a_step_ends_with_its_typed_in_rows(tmp_path, after):
    p = parse(tmp_path, {"j.sas": ROWS.format(after=after)})

    assert {t for t in tables(p) if not t.endswith("_datalines")} == {
        "work.d",
        "work.e",
    }
    assert of(p, "e") == {"id", "amt"}
    assert table_gaps(p) == {}, p["gaps"]


def test_typed_in_rows_followed_by_a_title_are_translated(tmp_path):
    text = ROWS.format(after="").replace("work.e", "mart.e")
    result, project = run_sas_dbt(
        {"j.sas": "libname mart '/m';\n" + text}, tmp_path
    )

    assert result.exit_code == 0, result.output
    written = "".join(f.read_text() for f in project.rglob("*.sql"))
    assert "could not be translated" not in written.lower()
    assert list(project.rglob("e.sql"))


A = "data work.a; id=1; amt=2; run;\n"
LOOPS = {
    "copy": "data work.b; set src.t; do copy=1 to 2; output; end; run;",
    "age": "data work.b; set src.t; output;\n"
    "  if _n_=1 then do; age=.; output; end; run;",
}


@pytest.mark.parametrize("name", LOOPS)
def test_a_column_made_beside_an_unlisted_input_is_listed(tmp_path, name):
    p = parse(tmp_path, {"j.sas": LOOPS[name]})

    assert of(p, "b") == {name}
    assert "copies every column" in table_gaps(p)["b"]


TYPED_IN = {
    "held line": ("input id amt @@;\ndatalines;\n1 2 3 4\n;", "id amt"),
    "informat": ("input day :date9.;\ndatalines;\n01JAN2020\n;", "day"),
    "columns": ("input id 1-2 nm $ 3-8;\ndatalines;\n01abc\n;", "id nm"),
    "long loop": ("do i=1 to 2000; x=i; output; end;", "i x"),
}


@pytest.mark.parametrize("name", TYPED_IN)
def test_a_step_that_reads_no_table_lists_what_it_names(tmp_path, name):
    body, names = TYPED_IN[name]
    p = parse(tmp_path, {"j.sas": f"data work.b;\n{body}\nrun;"})

    assert of(p, "b") == set(names.split())
    assert table_gaps(p) == {}, p["gaps"]


def test_a_loop_over_values_lists_what_it_names(tmp_path):
    step = "data work.b; do g='a','b'; x=1; output; end; run;"
    p = parse(tmp_path, {"j.sas": step})

    assert of(p, "b") == {"g", "x"}
    assert table_gaps(p) == {}, p["gaps"]


REPORTS = {
    "freq": "proc freq data=work.a; tables id*amt / chisq;\n"
    "  output out=work.c chisq; run;",
    "univariate": "proc univariate data=work.a outhistogram=work.c noprint;\n"
    "  var amt; histogram amt; run;",
    "transpose": "proc transpose data=work.a out=work.c;\n"
    "  by id; var amt; run;",
}


@pytest.mark.parametrize("name", REPORTS)
def test_a_table_a_procedure_writes_is_listed_with_a_gap(tmp_path, name):
    p = parse(tmp_path, {"j.sas": A + REPORTS[name]})

    assert "work.c" in tables(p)
    assert "c" in table_gaps(p), p["gaps"]


def test_the_outsscp_table_of_proc_reg_is_listed(tmp_path):
    step = "proc reg data=work.a outsscp=work.c noprint; model amt=id; run;"
    p = parse(tmp_path, {"j.sas": A + step})

    assert of(p, "c") == {"_type_", "_name_", "intercept", "id", "amt"}
    assert "c" not in table_gaps(p), p["gaps"]


def test_the_outp_table_of_proc_corr_is_listed(tmp_path):
    step = "proc corr data=work.a outp=work.c; var id amt; run;"
    p = parse(tmp_path, {"j.sas": A + step})

    assert of(p, "c") == {"_type_", "_name_", "id", "amt"}
    assert "c" not in table_gaps(p), p["gaps"]


NEVER_WRITTEN = {
    "end=": "data work.b; set work.a end=last; keep id last; run;",
    "nobs=": "data work.b; set work.a nobs=n; keep id n; run;",
    "empty retain": "data work.b; set work.a; retain ghost; keep id; run;",
}


@pytest.mark.parametrize("name", NEVER_WRITTEN)
def test_what_sas_writes_to_no_table_is_not_listed(tmp_path, name):
    p = parse(tmp_path, {"j.sas": A + NEVER_WRITTEN[name]})

    assert of(p, "b") == {"id"}
    assert table_gaps(p) == {}, p["gaps"]


def test_an_empty_retain_alone_adds_no_column(tmp_path):
    step = "data work.b; set work.a; retain ghost; run;"
    p = parse(tmp_path, {"j.sas": A + step})

    assert of(p, "b") == {"id", "amt"}
    assert table_gaps(p) == {}, p["gaps"]


def test_a_copy_of_a_transposed_table_keeps_the_gap(tmp_path):
    step = REPORTS["transpose"] + "\ndata work.d; set work.c; run;"
    p = parse(tmp_path, {"j.sas": A + step})

    assert "d" in table_gaps(p), p["gaps"]


@pytest.mark.parametrize("option", ["outpls", "outem"])
def test_more_options_that_name_a_table_get_a_gap(tmp_path, option):
    step = f"proc corr data=work.a {option}=work.c; var id; run;"
    p = parse(tmp_path, {"j.sas": A + step})

    assert "c" in table_gaps(p), p["gaps"]


def test_a_kept_list_of_a_type_in_typed_in_code_is_not_all_listed(tmp_path):
    step = "data work.b; a=1; s='x'; keep _numeric_; b=2; t='y'; run;"
    p = parse(tmp_path, {"j.sas": step})

    assert "b" in table_gaps(p), p["gaps"]


def test_the_gap_of_a_transposed_table_says_why(tmp_path):
    p = parse(tmp_path, {"j.sas": A + REPORTS["transpose"]})

    assert "data decides" in table_gaps(p)["c"]


# work.t has columns the data decides: id, _NAME_ and one for each row
TRANSPOSED = A + "proc transpose data=work.a out=work.t; var amt; run;\n"
READS = {
    "set": "data work.c; set work.t; run;",
    "sort": "proc sort data=work.t out=work.c; by _name_; run;",
    "star": "proc sql; create table work.c as select * from work.t; quit;",
    "append": "proc append base=work.c data=work.t; run;",
    "keeps another input": "data work.c; set work.t work.a(keep=id); run;",
    "after a refused step": (
        "data work.u; set work.t; do while(0); end; run;\n"
        "data work.c; set work.u; run;"
    ),
}


@pytest.mark.parametrize("name", READS)
def test_every_reader_of_a_transposed_table_gets_a_gap(tmp_path, name):
    p = parse(tmp_path, {"j.sas": TRANSPOSED + READS[name]})

    assert "c" in table_gaps(p), p["gaps"]


def test_means_with_no_var_lists_its_type_and_frequency(tmp_path):
    step = "proc means data=raw.a; output out=mart.b mean=x; run;\n"
    p = parse(tmp_path, {"j.sas": LIBS + BANNER + step})

    assert of(p, "b") == {"_type_", "_freq_", "x"}
    assert "b" not in table_gaps(p), p["gaps"]


@pytest.mark.parametrize(
    "step",
    [
        "proc print data=work.a; where outs=amt; run;",
        "proc print data=work.a(where=(outp=amt)); run;",
    ],
)
def test_a_word_of_an_expression_names_no_table(tmp_path, step):
    p = parse(tmp_path, {"j.sas": A + step})

    assert tables(p) == {"work.a"}


@pytest.mark.parametrize(
    "step",
    [
        "proc lifetest data=work.a outsurv=work.s; time amt; run;",
        "proc mcmc data=work.a outpost=work.s; run;",
    ],
)
def test_a_table_of_estimates_gets_a_gap(tmp_path, step):
    p = parse(tmp_path, {"j.sas": A + step})

    assert "s" in table_gaps(p), p["gaps"]


@pytest.mark.parametrize(
    ("option", "columns"),
    [
        ("drop=amt", {"id"}),
        ("keep=id", {"id"}),
        ("rename=(amt=z)", {"id", "z"}),
    ],
)
def test_the_options_of_a_created_table_say_its_columns(
    tmp_path, option, columns
):
    query = f"create table work.b({option}) as select id, amt from work.a;"
    later = "data work.c; set work.b; run;"
    p = parse(tmp_path, {"j.sas": f"{A}proc sql; {query} quit;\n{later}"})

    assert of(p, "b") == of(p, "c") == columns
    assert table_gaps(p) == {}, p["gaps"]


@pytest.mark.parametrize(
    "body",
    [
        "do while(n<1); n=1; end;",
        "do until(amt>0); n=1; end;",
        "n=1; if amt>5 then stop;",
        "n=1; stop;",
        "n=1; page;",
    ],
)
def test_a_loop_or_a_stop_leaves_no_column_in_doubt(tmp_path, body):
    step = f"data work.b; set work.a; {body} run;"
    p = parse(tmp_path, {"j.sas": A + step})

    assert of(p, "b") == {"id", "amt", "n"}
    assert "b" not in table_gaps(p), p["gaps"]


# `x` is typed in on a held line, so the step that reads it is not told its
# columns by the translator
HELD = "data work.h; input a @@; datalines;\n1 2\n;\nrun;\n"


def test_a_variable_set_after_the_last_output_is_not_left_out(tmp_path):
    step = "data work.g; set work.h; do k=1 to 2; output; end; one=1; run;"
    p = parse(tmp_path, {"j.sas": HELD + step})

    assert "one" in of(p, "g") or "g" in table_gaps(p), p["gaps"]


def test_a_star_with_a_renaming_option_loses_no_column(tmp_path):
    query = "create table work.b(rename=(id=h)) as select * from work.a;"
    p = parse(tmp_path, {"j.sas": f"{A}proc sql; {query} quit;"})

    assert "h" in of(p, "b") or "b" in table_gaps(p), p["gaps"]


@pytest.mark.parametrize(
    "option,columns",
    [
        ("rename=(id=h)", {("h", "id"), ("amt", "amt")}),
        ("rename=(id=amt amt=id)", {("amt", "id"), ("id", "amt")}),
        ("drop=amt rename=(id=h)", {("h", "id")}),
        ("keep=id rename=(id=h)", {("h", "id")}),
    ],
)
def test_a_star_is_renamed_by_the_new_table(tmp_path, option, columns):
    query = f"create table work.b({option}) as select * from work.a;"
    p = parse(tmp_path, {"j.sas": f"{A}proc sql; {query} quit;"})

    assert of(p, "b") == {new for new, _ in columns}
    assert hops(p) >= {(f"work.b.{n}", f"work.a.{o}") for n, o in columns}
    assert table_gaps(p) == {}, p["gaps"]


UNLISTED = (
    "proc sql; create table work.n(rename=(a=b)) as {query}; quit;\n"
    "data work.x; set work.n; keep a b c; run;"
)


@pytest.mark.parametrize(
    "query",
    [
        "select * from src.r",
        "select *, q + 1 as f from src.r",
        "select t.*, s.z as y from src.r as t, src.s as s",
    ],
)
def test_a_renamed_column_of_an_unlisted_star_is_traced(tmp_path, query):
    p = parse(tmp_path, {"j.sas": UNLISTED.format(query=query)})

    found = hops(p, every=True)
    assert {("work.x.b", "work.n.b"), ("work.x.b", "src.r.a")} <= found
    assert ("work.x.c", "work.n.c") in found
    # the old name is gone from the new table
    assert not {("work.x.a", "work.n.a"), ("work.x.a", "src.r.a")} & found
    assert "n" in table_gaps(p), p["gaps"]
    assert any(g["context"].startswith("a ") for g in p["gaps"]), p["gaps"]


@pytest.mark.parametrize(
    "option,query",
    [
        ("rename=(c=h)", "select *, q as c from src.r"),
        ("rename=(q=c)", "select *, q as c from src.r"),
        ("keep=c rename=(c=h)", "select *, q as c from src.r"),
        ("drop=c rename=(c=h)", "select * from src.r"),
    ],
)
def test_a_rename_that_is_not_certain_over_a_star_is_not_read(
    tmp_path, option, query
):
    step = f"proc sql; create table work.n({option}) as {query}; quit;"
    p = parse(tmp_path, {"j.sas": step})

    assert "n" in table_gaps(p), p["gaps"]


def test_a_refused_step_on_a_shared_line_stays_its_own(tmp_path):
    line = (
        "data work.u; set work.a; do while(0); end; run; "
        "proc transpose data=work.a out=work.t; var amt; run;"
    )
    p = parse(tmp_path, {"j.sas": A + line})

    assert "t" in table_gaps(p), p["gaps"]
    assert of(p, "u") == {"id", "amt"}


MERGE = (
    "libname raw '/r'; libname mart '/m';\n"
    "data work.a; set raw.in1(keep=k v x); run; "
    "data work.b; set raw.in2(keep=k v y); run; "
    "data mart.o; merge work.a work.b; by k; run;\n"
)


def test_steps_on_one_line_keep_their_own_columns_and_hops(tmp_path):
    p = parse(tmp_path, {"j.sas": MERGE})

    assert of(p, "a") == {"k", "v", "x"}
    assert of(p, "b") == {"k", "v", "y"}
    assert {
        ("mart.o.k", "work.a.k"),
        ("mart.o.k", "work.b.k"),
        ("mart.o.x", "work.a.x"),
        ("mart.o.y", "work.b.y"),
    } <= hops(p)


@pytest.mark.parametrize("kind", ["table", "view"])
@pytest.mark.parametrize("option", ["drop=amt", "keep=id"])
def test_a_column_an_option_takes_off_a_star_is_not_copied(
    tmp_path, kind, option
):
    step = (
        f"proc sql; create {kind} work.b({option}) as\n"
        "  select * from work.a; quit;\n"
        "data mart.c; set work.b; run;"
    )
    p = parse(tmp_path, {"j.sas": "libname mart '/m';\n" + A + step})

    assert of(p, "b") == {"id"}
    assert of(p, "c") == {"id"}
    assert hops(p) >= {("mart.c.id", "work.b.id")}
    assert "amt" not in {g["context"].split()[0] for g in p["gaps"]}


def test_hand_written_means_with_no_var_lists_what_it_names(tmp_path):
    step = (
        "libname mart '/m';\n"
        "proc means data=raw.a; output out=mart.b mean=x; run;\n"
    )
    p = parse(tmp_path, {"j.sas": step})

    assert of(p, "b") == {"_type_", "_freq_", "x"}
    assert "b" not in table_gaps(p), p["gaps"]
    names = {c["id"]: c["name"].lower() for c in p["columns"]}
    assert {names[g["column_id"]] for g in p["gaps"]} == {"x"}


@pytest.mark.parametrize("option", ["", " move", " memtype=data"])
def test_proc_copy_is_a_plain_copy_of_the_tables_it_selects(tmp_path, option):
    step = (
        "libname mart '/m';\n" + A + f"proc copy in=work out=mart{option};\n"
        "  select a; run;\n"
        "data mart.c; set mart.a; run;"
    )
    p = parse(tmp_path, {"j.sas": step})

    assert of(p, "c") == {"id", "amt"}
    assert hops(p) >= {("mart.a.amt", "work.a.amt")}
    assert "work.mart" not in tables(p)
    assert table_gaps(p) == {}, p["gaps"]


@pytest.mark.parametrize("statements", ["", "  exclude z;\n"])
def test_proc_copy_of_a_whole_library_gives_its_tables_a_gap(
    tmp_path, statements
):
    step = (
        "libname mart '/m';\n" + A + "proc copy in=work out=mart;\n"
        f"{statements}run;"
    )
    p = parse(tmp_path, {"j.sas": step})

    assert "mart.a" in tables(p)
    assert "work.mart" not in tables(p)
    assert "a" in table_gaps(p), p["gaps"]


def test_proc_copy_of_a_library_no_step_wrote_is_flagged(tmp_path):
    step = (
        "libname raw '/r'; libname mart '/m';\nproc copy in=raw out=mart; run;"
    )
    p = parse(tmp_path, {"j.sas": step})

    assert "work.mart" not in tables(p)
    assert any("copies" in f["context"] for f in p["flags"]), p["flags"]
