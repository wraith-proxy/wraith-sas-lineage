"""The columns of PROC TRANSPOSE, worked out from the rows typed into the
program. The names follow the SAS documentation of the procedure (BY, COPY,
ID, VAR), and every program is an invented bus company one.
"""

import pytest

from sas_lineage.trace import Tracer
from tests.test_parser.test_user_program_lineage import hops, parse

LOADS = """\
data loads;
  input route $ stop $ boardings alightings;
  datalines;
r1 north 5 1
r1 south 7 2
r2 north 3 4
r2 east 9 0
r2 west 2 2
;
run;
"""


def made(tmp_path, code: str, name: str = "o"):
    """Each column of mart.`name` with the input columns it reads, and the
    Gaps of that table."""
    p = parse(tmp_path, {"j.sas": code})
    found = {t["id"]: t["name"].lower() for t in p["tables"]}
    columns = {
        c["name"].lower(): set()
        for c in p["columns"]
        if found[c["table_id"]] == name
    }
    for target, source in hops(p):
        if target.startswith(f"mart.{name}."):
            columns[target.rsplit(".", 1)[1]].add(source.rsplit(".", 1)[1])
    ident = [i for i, n in found.items() if n == name]
    return columns, [g for g in p["gaps"] if g["table_id"] in ident]


def names(tmp_path, code: str, name: str = "o"):
    columns, gaps = made(tmp_path, code, name)
    return set(columns), gaps


def test_id_values_name_the_columns(tmp_path):
    code = LOADS + (
        "proc sort data=loads; by route; run;\n"
        "proc transpose data=loads out=mart.o;\n"
        "  by route; id stop; var boardings;\n"
        "run;\n"
    )

    columns, gaps = made(tmp_path, code)

    read = {"boardings", "stop"}
    assert gaps == []
    assert columns == {
        "route": {"route"},
        "_name_": set(),
        "north": read,
        "south": read,
        "east": read,
        "west": read,
    }


def test_the_options_that_spell_the_names(tmp_path):
    code = (
        "data t;\n"
        "  input depot $ day ride_day fare;\n"
        "  datalines;\n"
        "d1 1 21915 4\n"
        "d1 2 21916 5\n"
        ";\n"
        "run;\n"
        "data t2; set t; format ride_day date9.; run;\n"
        "proc transpose data=t2 out=mart.o(drop=_name_) suffix=_f;\n"
        "  by depot; id ride_day; var fare;\n"
        "run;\n"
        "proc transpose data=t out=mart.p prefix=day delimiter=x\n"
        "  name=measure;\n"
        "  by depot; id day fare; idlabel depot; var ride_day;\n"
        "run;\n"
    )

    assert names(tmp_path, code) == (
        {"depot", "_01jan2020_f", "_02jan2020_f"},
        [],
    )
    (tmp_path / "p").mkdir()
    assert names(tmp_path / "p", code, "p") == (
        {"depot", "measure", "day1x4", "day2x5"},
        [],
    )


def test_without_id_the_largest_group_counts_the_columns(tmp_path):
    code = LOADS + (
        "proc transpose data=loads out=mart.o; by route; var boardings; run;\n"
        "proc transpose data=loads out=mart.p prefix=s; var boardings; run;\n"
    )

    columns, gaps = made(tmp_path, code)
    assert gaps == []
    assert columns == {
        "route": {"route"},
        "_name_": set(),
        "col1": {"boardings"},
        "col2": {"boardings"},
        "col3": {"boardings"},
    }
    (tmp_path / "p").mkdir()
    assert names(tmp_path / "p", code, "p") == (
        {"_name_", "s1", "s2", "s3", "s4", "s5"},
        [],
    )


def test_without_var_every_other_number_is_transposed(tmp_path):
    code = LOADS + (
        "data l; set loads; label alightings='Left the bus'; run;\n"
        "proc transpose data=l out=mart.o; by route; id stop; run;\n"
    )

    columns, gaps = made(tmp_path, code)

    read = {"boardings", "alightings", "stop"}
    assert gaps == []
    assert columns["north"] == read
    assert set(columns) == {
        "route", "_name_", "_label_", "north", "south", "east", "west",
    }  # fmt: skip


def test_an_input_with_a_name_column_names_from_its_values(tmp_path):
    code = LOADS + (
        "proc transpose data=loads(obs=max) out=t; "
        "var boardings alightings; run;\n"
        "proc transpose data=t out=mart.o; var col1 col2; run;\n"
    )

    assert names(tmp_path, code) == (
        {"_name_", "boardings", "alightings"},
        [],
    )


def test_a_name_column_of_unknown_values_gives_no_col1(tmp_path):
    code = (
        "data w; set src.stats(keep=_name_ fare route); run;\n"
        "proc transpose data=w out=mart.o; by route; var fare; run;\n"
    )

    columns, gaps = made(tmp_path, code)

    assert "col1" not in columns
    assert gaps


def test_a_column_renamed_to_name_gives_no_col1(tmp_path):
    code = (
        "data w; set src.stats; run;\n"
        "proc transpose data=w(rename=(stop=_name_)) out=mart.o;\n"
        "  by route; var fare;\n"
        "run;\n"
    )

    columns, gaps = made(tmp_path, code)

    assert "col1" not in columns
    assert gaps


def test_statements_for_the_whole_program_change_no_name(tmp_path):
    code = LOADS + (
        "proc transpose data=loads out=mart.o; goptions reset=all;\n"
        "  symbol1 v=dot; var boardings;\n"
        "run;\n"
    )

    assert names(tmp_path, code) == (
        {"_name_", "col1", "col2", "col3", "col4", "col5"},
        [],
    )


def test_by_copy_and_name_are_listed_whatever_the_data_holds(tmp_path):
    code = (
        "proc transpose data=src.a out=mart.o name=measure;\n"
        "  by route; copy depot;\n"
        "run;\n"
    )

    columns, gaps = made(tmp_path, code)

    assert columns == {
        "route": {"route"},
        "depot": {"depot"},
        "measure": set(),
    }
    assert gaps


RUNS = """\
data a;
  input k $ s $ v;
  datalines;
x b 1
x a 2
y c 3
;
run;
"""
BY_STOP = "proc transpose data=a2 out=mart.o; by k; id s; var v; run;\n"


def refused(tmp_path, code: str, gone: set, name: str = "o"):
    """No column of `gone` is listed, and the table has a Gap."""
    columns, gaps = names(tmp_path, code, name)
    assert not columns & gone
    assert gaps


@pytest.mark.parametrize(
    "query",
    [
        "select max(v) as v from a",
        "select count(*) as v from a",
        "select unique k as v, s from a",
        "select k, s, v from a order by s",
    ],
)
def test_a_query_that_is_no_plain_copy_hides_the_rows(tmp_path, query):
    code = RUNS + (
        f"proc sql; create table a2 as {query}; quit;\n"
        "proc transpose data=a2 out=mart.o; var v; run;\n"
    )

    refused(tmp_path, code, {"col1", "col2", "col3"})


def test_a_prefix_leaves_an_input_name_column_unsettled(tmp_path):
    code = (
        "data a; input _name_ $ v; datalines;\n"
        "p 1\n"
        "q 2\n"
        ";\n"
        "run;\n"
        "proc transpose data=a out=mart.o prefix=m; var v; run;\n"
    )

    refused(tmp_path, code, {"m1", "m2", "mp", "mq"})


def test_a_sort_gives_the_rows_their_new_order(tmp_path):
    code = (
        "data a; input k $ s v $; datalines;\n"
        "x 2 zz\n"
        "x 1 aa\n"
        ";\n"
        "run;\n"
        "proc sort data=a; by k s; run;\n"
        "proc transpose data=a out=b; by k; var v; run;\n"
        "proc transpose data=b out=mart.o; id col1; var k; run;\n"
        "proc sort data=a out=c; by descending s; run;\n"
        "proc transpose data=c out=mart.p; id v; var k; run;\n"
    )

    columns, gaps = made(tmp_path, code)
    assert (list(columns), gaps) == (["_name_", "aa"], [])
    (tmp_path / "p").mkdir()
    columns, gaps = made(tmp_path / "p", code, "p")
    assert (list(columns), gaps) == (["_name_", "zz", "aa"], [])


@pytest.mark.parametrize(
    "change",
    [
        "proc sort data=a; by k; where v > 1; run;\ndata a2; set a; run;\n",
        "proc sort data=a noequals; by k; run;\ndata a2; set a; run;\n",
        "data a2; set a(in=i); run;\n",
        "data a2; set a end=last; run;\n",
        "proc sql; create table a2 as select k, s format=$f., v from a;"
        " quit;\n",
        'proc sql; create table a2 as select k, s, v label="Val" from a;'
        " quit;\n",
        "data a2; set a; format _character_ $f.; run;\n",
        "data a2; set a; format s: $f.; run;\n",
        "data a2; set a; format k--s $f.; run;\n",
        "data a2; set a; attrib s format=$f.; run;\n",
        "data a2; set a; label v=' '; run;\n",
        "proc datasets lib=work; modify a; format s $f.; quit;\n"
        "data a2; set a; run;\n",
        'proc datasets lib=work; modify a; label v="Val"; quit;\n'
        "data a2; set a; run;\n",
        "data a2; set a; run;\n"
        "proc datasets; modify a2; format s $f.; quit;\n",
        "proc sql; alter table a modify s format=$f.; quit;\n"
        "data a2; set a; run;\n",
        "options obs=1;\ndata a2; set a; run;\n",
    ],
)
def test_a_change_that_is_not_followed_hides_the_table(tmp_path, change):
    code = "proc format; value $f 'b'='bee'; run;\n" + RUNS + change

    refused(tmp_path, code + BY_STOP, {"a", "b", "c", "bee"})


def test_reading_a_table_changes_nothing(tmp_path):
    code = RUNS + (
        "proc print data=a; run;\n"
        "proc sql; create table other as select * from a; quit;\n"
        "data other2; set a; run;\n"
        "proc sort data=a out=other3; by v; run;\n"
        "options obs=max nocenter;\n"
        "data a2(label='kept'); set a; length s $8; run;\n"
    )

    assert names(tmp_path, code + BY_STOP) == (
        {"k", "_name_", "b", "a", "c"},
        [],
    )


def test_a_shorter_length_cuts_the_values(tmp_path):
    code = (
        "data a; input k $ s $ v; datalines;\n"
        "x bus 1\n"
        ";\n"
        "run;\n"
        "data a2; length s $2; set a; run;\n"
    )

    refused(tmp_path, code + BY_STOP, {"bus"})


def test_a_copy_into_a_shorter_variable_hides_its_values(tmp_path):
    code = RUNS.replace("x b 1", "x bus 1") + "data a2; set a; k = s; run;\n"
    code += "proc transpose data=a2 out=mart.o; id k; var v; run;\n"

    refused(tmp_path, code, {"bus"})


@pytest.mark.parametrize(
    "setting, value",
    [("options validvarname=any;\n", "b-1"), ("options obs=1;\n", "b")],
)
def test_an_option_that_changes_the_names(tmp_path, setting, value):
    code = setting + (
        f"data a; input s $ v; datalines;\n{value} 1\n;\nrun;\n"
        "proc transpose data=a out=mart.o; id s; var v; run;\n"
    )

    refused(tmp_path, code, {"b", "b_1"})


def test_a_reference_in_datalines_is_text(tmp_path):
    code = (
        "%let z=seven;\n"
        "data a; input k $ z $ v; datalines;\n"
        "x &z 1\n"
        ";\n"
        "run;\n"
        "proc transpose data=a out=mart.o; id z; var v; run;\n"
    )

    assert names(tmp_path, code) == ({"_name_", "_z"}, [])


def test_a_number_too_large_to_be_a_date(tmp_path):
    code = (
        "data a; input d v; format d date9.; datalines;\n"
        "99999999999999999999 1\n"
        ";\n"
        "run;\n"
        "proc transpose data=a out=mart.o; id d; var v; run;\n"
    )

    columns, gaps = names(tmp_path, code)
    assert columns <= {"_name_", "one_new_column_for_each_value_of_d"}
    assert [g["context"] for g in gaps if "failed" in g["context"]] == []


def test_no_col1_for_an_input_that_may_hold_name(tmp_path):
    code = (
        "proc transpose data=lib.x out=t; by k; run;\n"
        "data u; set t; run;\n"
        "proc transpose data=u out=mart.o; by k; var v; run;\n"
        "proc transpose data=lib.x out=mart.p prefix=m; by k; var v; run;\n"
        "proc transpose data=lib.x(drop=_name_) out=mart.q;\n"
        "  by k; var v;\n"
        "run;\n"
    )

    refused(tmp_path, code, {"col1"})
    (tmp_path / "p").mkdir()
    refused(tmp_path / "p", code, {"m1"}, "p")
    (tmp_path / "q").mkdir()
    assert "col1" in names(tmp_path / "q", code, "q")[0]


@pytest.mark.parametrize(
    "lines, naming",
    [("by route; id sensor; ", ["sensor"]), ("", [])],
)
def test_names_only_the_rows_decide_are_a_column_family(
    tmp_path, lines, naming
):
    code = (
        "data mart.o; run;\n"
        "proc transpose data=raw.readings out=mart.wide prefix=s_;\n"
        f"{lines}var amount;\nrun;\n"
    )
    p = parse(tmp_path, {"j.sas": code})
    [column] = [c for c in p["columns"] if c.get("family")]
    assert column["family"] == {
        "naming": naming,
        "prefix": "s_",
        "suffix": "",
    }
    name = "value_of_sensor" if naming else "row_of_input"
    assert column["name"].lower() == f"one_new_column_for_each_{name}"
    trail = Tracer(p).trail(column["id"])
    assert len(trail.hops) == 1 + len(naming)
    assert [h.row.get("choosing", False) for h in trail.hops].count(
        True
    ) == len(naming)
    assert "dynamic_column_name" in [g.gap["reason"] for g in trail.gaps]


def test_a_name_read_later_joins_the_family(tmp_path):
    code = (
        "data mart.o; run;\n"
        "proc transpose data=raw.readings out=work.wide prefix=s_;\n"
        "by route; id sensor; var amount;\nrun;\n"
        "data mart.out; set work.wide;\n"
        "keep route s_north total _name_;\n"
        "total = s_south + other;\nrun;\n"
    )
    p = parse(tmp_path, {"j.sas": code})
    tables = {t["id"]: t["name"].lower() for t in p["tables"]}
    members = {
        c["name"].lower()
        for c in p["columns"]
        if c.get("member") and tables[c["table_id"]] == "wide"
    }
    assert members == {"s_north", "s_south"}
    [out] = [
        c
        for c in p["columns"]
        if c["name"].lower() == "s_north" and tables[c["table_id"]] == "out"
    ]
    trail = Tracer(p).trail(out["id"])
    named = {c["id"]: c["name"].lower() for c in p["columns"]}
    ends = {named[h.row["source_column_id"]] for h in trail.hops}
    assert ends >= {"amount", "sensor"}
    assert all(h.row["statement_id"] for h in trail.hops)


def test_a_member_is_read_from_the_write_in_force(tmp_path):
    code = "data mart.o; run;\n" + "".join(
        f"proc transpose data=raw.{source} out=work.wide prefix=s_;\n"
        f"by route; id sensor; var {source};\nrun;\n"
        f"data mart.{out}; set work.wide; keep s_north total;\n"
        "total = s_south + 1;\nrun;\n"
        for source, out in [("heat", "warm"), ("noise", "loud")]
    )
    p = parse(tmp_path, {"j.sas": code})
    tables = {t["id"]: t["name"].lower() for t in p["tables"]}
    named = {c["id"]: c["name"].lower() for c in p["columns"]}

    ends = {
        (tables[c["table_id"]], c["name"].lower()): {
            named[h.row["source_column_id"]]
            for h in Tracer(p).trail(c["id"]).hops
        }
        & {"heat", "noise"}
        for c in p["columns"]
        if tables[c["table_id"]] in ("warm", "loud")
    }

    assert ends == {
        ("warm", "s_north"): {"heat"},
        ("warm", "total"): {"heat"},
        ("loud", "s_north"): {"noise"},
        ("loud", "total"): {"noise"},
    }


def test_a_write_that_may_not_run_leaves_the_one_before_it(tmp_path):
    # The second PROC is not translated, and `unk` is not known: which write
    # is in force cannot be told, so neither is dropped.
    code = (
        "proc transpose data=raw.heat out=work.wide prefix=s_;\n"
        "by route; id sensor; var heat;\nrun;\n"
        "%if &unk = 1 %then %do;\n"
        "proc transpose data=raw.noise prefix=s_\n"
        "out=work.wide(where=(route = 'A'));\n"
        "by route; id sensor; var noise;\nrun;\n%end;\n"
        "data mart.o; set work.wide; keep total;\n"
        "total = s_south + 1;\nrun;\n"
    )
    p = parse(tmp_path, {"j.sas": code})
    named = {c["id"]: c["name"].lower() for c in p["columns"]}
    [total] = [i for i, name in named.items() if name == "total"]

    hops = Tracer(p).trail(total).hops

    assert {named[h.row["source_column_id"]] for h in hops} >= {
        "heat",
        "noise",
    }


def test_a_name_listed_in_a_log_joins_the_family(tmp_path):
    code = (
        "data mart.o; run;\n"
        "proc transpose data=raw.readings out=mart.wide prefix=s_;\n"
        "id sensor; var amount;\nrun;\n"
    )
    log = (
        "Data Set Name        MART.WIDE\n\n"
        "#    Variable    Type    Len\n"
        "1    _NAME_      Char      8\n"
        "2    s_east      Num       8\n"
        "3    other       Num       8\n"
    )
    p = parse(tmp_path, {"j.sas": code}, logs={"j.log": log})
    members = [c["name"].lower() for c in p["columns"] if c.get("member")]
    assert members == ["s_east"]
    assert [c["name"] for c in p["columns"] if c.get("family")]
