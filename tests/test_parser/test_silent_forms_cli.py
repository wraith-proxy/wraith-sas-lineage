"""Rare forms that dropped a source, or gave a wrong one, with no Gap
(#283)."""

import pytest
from click.testing import CliRunner
from openpyxl import load_workbook

from sas_lineage.trace_export.cli import main as sas_trace
from tests.test_parser.test_gaps_cli import (
    BANNER,
    _columns,
    _tables,
    gaps,
    parse,  # noqa: F401
)

_MAPPED_SYMGET = """\
/*==========================================================================*
 * Step:            Shape                                   A5X.AAZ00001 *
 * Transform:       User Written                                            *
 * Source Table:    IN - raw.orders                         A5X.AAG00001 *
 * Target Table:    OUT - mart.orders                       A5X.AAG00002 *
 *==========================================================================*/
libname mart "/data/mart";
%let jobID = %quote(AA);
%let etls_jobName = %quote(AA);
%let _INPUT_count = 1;
%let _INPUT1 = raw.orders;
%let _OUTPUT_count = 1;
%let _OUTPUT1 = mart.orders;
%let _OUTPUT1_col_count = 2;
%let _OUTPUT1_col0_name = placed;
%let _OUTPUT1_col0_table = mart.orders;
%let _OUTPUT1_col0_type = N;
%let _OUTPUT1_col0_format = datetime20.;
%let _OUTPUT1_col0_length = 8;
%let _OUTPUT1_col1_name = id;
%let _OUTPUT1_col1_table = mart.orders;
%let _OUTPUT1_col1_type = C;
%let _OUTPUT1_col0_input_count = 1;
%let _OUTPUT1_col0_input = id;
%let _OUTPUT1_col0_exp = ;
%let _OUTPUT1_col1_length = 10;
/*---- Start of User Written Code  ----*/
data mart.orders;
    set raw.orders;
    placed = symget(id);
    keep id placed;
run;
/*---- End of User Written Code  ----*/
"""


def test_a_di_mapping_does_not_settle_a_value_read_by_symget(parse):  # noqa: F811
    found = gaps(parse({"Shape": _MAPPED_SYMGET}))

    assert found["MART.ORDERS.PLACED"] == [("no_source_found", None, [])]


@pytest.mark.parametrize(
    "statement",
    [
        "create table mart.t as select symget(x) as v, x from raw.a",
        "create table mart.t as select symget('mx') as v, x from raw.a",
        "create table mart.t as select x, symget('mx') as w, "
        "calculated w as v from raw.a",
        "create table mart.t as select x, x as v from raw.a; "
        "update mart.t set v = resolve(x)",
    ],
)
def test_a_value_a_query_reads_out_of_sight_is_a_gap(parse, statement):  # noqa: F811
    found = gaps(parse({"load": f"proc sql; {statement}; quit;\n"}))

    assert [g[0] for g in found["MART.T.V"]] == ["no_source_found"]


_OLD = "data mart.t; set ods.a(keep=k); run;\n"
_LATER = "data mart.r; set mart.t; z=k; y=nm; run;\n"


@pytest.mark.parametrize(
    "copy",
    [
        "proc copy in=ods out=mart; run;",
        "proc copy in=ods out=mart; exclude u; run;",
        "proc copy in=ods out=mart; select t:; run;",
        "proc datasets lib=ods nolist; copy out=mart; quit;",
    ],
)
def test_a_copy_of_tables_not_listed_may_replace_a_table(parse, copy):  # noqa: F811
    found = parse({"load": f"{_OLD}{copy}\n{_LATER}"})

    # MART.T may now be ODS.T: its old list is gone and it has a Gap
    assert "step_not_read" in {g[0] for g in gaps(found)["MART.T"]}
    columns = _columns(found)
    assert ("MART.T.NM", "MART.R.Y") in {
        (columns[h["source_column_id"]], columns[h["mart_column_id"]])
        for h in found["lineage_chain"]
    }


@pytest.mark.parametrize(
    "copy",
    [
        "proc copy in=ods out=mart; select t; run;",
        "proc datasets lib=ods; copy out=mart; select t; quit;",
    ],
)
def test_a_copy_in_a_di_step_is_a_gap_on_the_table_copied(parse, copy):  # noqa: F811
    found = gaps(parse({"load": f"{BANNER}{_OLD}{copy}\n{_LATER}"}))

    assert "step_not_read" in {g[0] for g in found["MART.T"]}


@pytest.mark.parametrize(
    "before",
    ["%one(z1)\n", "%one(z1) ", "%one(z1)\n/* next */\n", "%one(z1)\n%two\n"],
)
def test_a_call_with_no_semicolon_hides_no_call_execute(parse, before):  # noqa: F811
    macros = (
        "%macro one(t); data mart.&t; set raw.&t; run; %mend;\n"
        "%macro two; %mend;\n"
    )
    step = "data _null_; call execute('%one(m1)'); run;\n"

    found = parse({"load": macros + before + step})

    names = set(_columns(found).values()) | {
        t.upper() for t in _tables(found).values()
    }
    assert {"MART.Z1", "RAW.M1", "MART.M1"} <= names


@pytest.mark.parametrize(
    "put, use",
    [
        ("call symput('n', 1)", "raw.m&n"),
        ("call symput('n', 1.0)", "raw.m&n."),
        ("call symput('n', put(1, 3.))", "raw.m&n"),
        ("length v $ 8; v = 'm'; call symput('n', v)", "raw.&n.x"),
    ],
)
def test_a_padded_symput_value_joined_to_text_names_no_table(parse, put, use):  # noqa: F811
    code = f"data _null_; {put}; run;\ndata mart.r; set {use}; run;\n"

    found = parse({"load": code})

    assert {t.upper() for t in _tables(found).values()} <= {"MART.R"}
    assert "MART.R" in gaps(found)


@pytest.mark.parametrize(
    "put, use",
    [
        ("call symput('n', '1')", "raw.m&n"),
        ("call symputx('n', 1)", "raw.m&n"),
        ("call symput('n', 1)", "raw.m%left(&n)"),
        ("call symput('n', 1)", "raw.m&k"),
    ],
)
def test_a_value_that_reads_alone_is_the_value(parse, put, use):  # noqa: F811
    code = (
        f"data _null_; {put}; run;\n%let k = &n;\n"
        f"data mart.r; set {use}; run;\n"
    )

    found = parse({"load": code})

    assert "RAW.M1" in {t.upper() for t in _tables(found).values()}


@pytest.mark.parametrize("lib", ["mart", "work"])
def test_a_read_after_a_constant_over_a_column_shows_no_other_write(
    parse,  # noqa: F811
    tmp_path,
    lib,
):
    code = (
        f"data {lib}.t; set ods.a(keep=v); run;\n"
        f"data {lib}.t; set {lib}.t; v = 0; run;\n"
        f"data mart.r; set {lib}.t; run;\n"
        f"data {lib}.t; set ods.b(keep=v); run;\n"
    )
    parse({"load": code})

    out = tmp_path / "t.xlsx"
    args = ["--provenance", str(tmp_path / "p.json"), "--output", str(out)]
    result = CliRunner().invoke(sas_trace, [*args, "--column", "MART.R.v"])

    assert result.exit_code == 0, result.output
    hops = list(load_workbook(out)["Hops"].values)[1:]
    assert [row[2].upper() for row in hops] == [f"{lib}.T.V".upper()]


def _into_mart_t(found):
    """(gaps, the names of the columns of MART.T)."""
    names = {
        name for name in _columns(found).values() if name.startswith("MART.T.")
    }
    return gaps(found), names


_FIRST = "create table mart.t as select x as v from raw.a"
_BLIND = "select symget(x) from raw.b"


@pytest.mark.parametrize(
    "code",
    [
        f"proc sql; {_FIRST} union {_BLIND}; quit;\n",
        f"proc sql; {_FIRST}; insert into mart.t {_BLIND}; quit;\n",
        f"proc sql; {_FIRST}; insert into mart.t(v) select x from raw.c "
        f"union {_BLIND}; quit;\n",
        "data mart.t; set raw.a(keep=v); run;\n"
        f"proc sql; insert into mart.t {_BLIND}; quit;\n",
    ],
)
def test_a_value_out_of_sight_is_on_the_column_at_its_place(parse, code):  # noqa: F811
    later = "data mart.r; set mart.t(keep=v); run;\n"

    found, names = _into_mart_t(parse({"load": code + later}))

    assert [g[0] for g in found["MART.T.V"]] == ["no_source_found"]
    assert names == {"MART.T.V"}


def test_a_value_with_no_name_is_a_gap_on_its_table(parse):  # noqa: F811
    code = f"proc sql; create table mart.t as {_BLIND}; quit;\n"

    found, names = _into_mart_t(parse({"load": code}))

    assert [g[0] for g in found["MART.T"]] == ["no_source_found"]
    assert not {n for n in names if "SYMGET" in n}


@pytest.mark.parametrize(
    "statements",
    [
        "create table mart.t as select v, x from "
        "(select symget(x) as v, x from raw.a)",
        "create table mart.t as select a.v, a.x from "
        "(select resolve(x) as v, x from raw.a) as a",
        "create table mart.t as select * from "
        "(select symget(x) as v, x from raw.a)",
        "create table mart.t as select x as v from raw.a; "
        "insert into mart.t values(symget('q'))",
        "create table mart.t as select x as v from raw.a; "
        "insert into mart.t set v=symget('q')",
    ],
)
def test_a_value_out_of_sight_in_a_subquery_or_a_row_is_a_gap(
    parse,  # noqa: F811
    statements,
):
    found = gaps(parse({"load": f"proc sql; {statements}; quit;\n"}))

    assert [g[0] for g in found["MART.T.V"]] == ["no_source_found"]
    assert "MART.T.X" not in found


_PADDED = "data _null_; call symput('n', 1); run;\n"


@pytest.mark.parametrize(
    "harmless",
    [
        "/* uses m&n */",
        "* uses m&n;",
        'title "v&n";',
        'footnote "v&n";',
        "%put n is v&n;",
        "%let e = %eval(&n.0-1);",
        "%let e = %sysevalf(&n.0-1);",
        "%let e = %cmpres(m&n);",
        "data mart.q; x = 10-&n; run;",
    ],
)
def test_a_use_that_makes_no_name_leaves_the_others_known(parse, harmless):  # noqa: F811
    code = f"{_PADDED}{harmless}\ndata mart.s; set raw.m%left(&n); run;\n"

    found = parse({"load": code})

    assert "RAW.M1" in {t.upper() for t in _tables(found).values()}


@pytest.mark.parametrize(
    "use", ["raw.m&n", "raw.m%trim(&n)", "raw.m&&&i", "raw.m&k"]
)
def test_one_joined_use_is_a_gap_of_its_own(parse, use):  # noqa: F811
    code = (
        f"{_PADDED}%let i = n;\n%let k = m&n;\n%let k = &k;\n"
        f"data mart.r; set {use.replace('m&k', '&k')}; run;\n"
        "data mart.s; set raw.k%left(&n); run;\n"
    )

    found = parse({"load": code})

    tables = {t.upper() for t in _tables(found).values()}
    assert tables & {"RAW.M1", "WORK.M1"} == set()
    assert "RAW.K1" in tables
    assert "MART.R" in gaps(found)


@pytest.mark.parametrize(
    "copy",
    [
        "proc copy in=ods out=mart; run;",
        "proc copy in=ods out=mart; select t:; run;",
        "proc datasets lib=ods nolist; copy out=mart; quit;",
    ],
)
@pytest.mark.parametrize(
    "before", ["", "data mart.u; set ods.a(keep=k); run;\n", BANNER]
)
def test_a_copy_onto_a_table_read_later_is_a_gap(parse, before, copy):  # noqa: F811
    code = f"{before}{copy}\ndata mart.r; set mart.t; y=nm; run;\n"

    found = gaps(parse({"load": code}))

    assert "step_not_read" in {g[0] for g in found["MART.T"]}


@pytest.mark.parametrize("before", ["", BANNER])
def test_a_copy_that_names_no_table_and_none_is_read_is_flagged(
    parse,  # noqa: F811
    before,
):
    code = f"{before}proc copy in=ods out=mart; run;\n"

    found = parse({"load": code})

    assert any("copy" in str(f).lower() for f in found["flags"])


def test_the_copy_of_proc_datasets_reads_the_library_of_the_procedure(
    parse,  # noqa: F811
):
    code = (
        f"{BANNER}data work.w; set ods.a(keep=k); run;\n"
        "proc datasets lib=work nolist; copy out=mart; quit;\n"
        "data mart.r; set mart.w; y=nm; run;\n"
    )

    found = gaps(parse({"load": code}))

    assert "step_not_read" in {g[0] for g in found["MART.W"]}


@pytest.mark.parametrize("before", ["", BANNER])
def test_a_copy_of_catalogs_replaces_no_table(parse, before):  # noqa: F811
    code = (
        f"{before}{_OLD}proc copy in=ods out=mart memtype=catalog; run;\n"
        f"{_LATER}"
    )

    found = gaps(parse({"load": code}))

    assert "step_not_read" not in {g[0] for g in found.get("MART.T", [])}


@pytest.mark.parametrize(
    "copy",
    [
        'proc copy in="/x" out=mart; run;',
        'proc copy in="/x" out=mart; select t; run;',
    ],
)
def test_a_quoted_in_path_is_no_table_name(parse, copy):  # noqa: F811
    code = f"{_OLD}{copy}\n{_LATER}"

    found = parse({"load": code})

    assert not [t for t in _tables(found).values() if "/" in t]
    assert "step_not_read" in {g[0] for g in gaps(found)["MART.T"]}
