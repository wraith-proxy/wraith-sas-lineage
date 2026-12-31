"""Forms met seldom, each of which gave a wrong table, column or hop (#256)."""

import json

import pytest
from click.testing import CliRunner

from sas_lineage.parser.cli import main
from sas_lineage.parser.extractors.file_reader import input_names
from tests.test_parser.test_step_names_cli import (
    _HEADER,
    _ODS,
    _names,
    _parsed,
)
from tests.test_parser.test_user_program_lineage import hops, parse


def _read(tmp_path, header, *steps):
    code = "".join(header + step for step in steps)
    data = _parsed(tmp_path, _ODS + code)
    return data, _names(data)[0], _hops(data)


def _hops(data):
    _, columns = _names(data)
    return {
        (columns[h["source_column_id"]], columns[h["mart_column_id"]])
        for h in data["lineage_chain"]
    }


_BOTH = pytest.mark.parametrize("header", ["", _HEADER.format("Load")])
_DI = _HEADER.format("Load")


@_BOTH
@pytest.mark.parametrize(
    "where",
    [
        "substr(upcase(id),1,1)='X'",
        "upcase(trim(left(id))) in ('A)','(B')",
        "%scan(&list,1)>1",
    ],
)
def test_brackets_in_a_where_option_name_no_table(tmp_path, header, where):
    step = f"data mart.d; set ods.k(where=({where}) keep=id nm); z=nm; run;\n"
    _, tables, hops = _read(tmp_path, header, step)

    assert tables == {"ODS.K", "MART.D"}
    assert hops == {
        ("ODS.K.ID", "MART.D.ID"),
        ("ODS.K.NM", "MART.D.NM"),
        ("ODS.K.NM", "MART.D.Z"),
    }


@_BOTH
def test_a_made_name_in_a_rename_option_names_no_table(tmp_path, header):
    step = (
        "data mart.d; set ods.k(rename=(%scan(&list,1)=x) keep=id nm); run;\n"
    )
    data, tables, _ = _read(tmp_path, header, step)

    assert tables == {"ODS.K", "MART.D"}
    assert any("%scan" in g["context"] for g in data["gaps"])


def test_an_input_statement_lists_only_its_variables(tmp_path):
    step = (
        "data mart.d; infile '/f';\ninput %scan(a b,1) $ nm $ @9 n 8.; run;\n"
    )
    data, _, hops = _read(tmp_path, _DI, step)

    assert {t for _, t in hops} == {"MART.D.NM", "MART.D.N"}
    assert any("%scan" in g["context"] for g in data["gaps"])


@pytest.mark.parametrize(
    "text, names",
    [
        ("id $ c", "ID C"),
        ("@1 a $char5. @6 b date9. c : comma8.", "A B C"),
        ("a / d 5-9 #2 e & $20.", "A D E"),
        ("(a b c) (5. 3.) x1-x3 y01-y02 @", "A B C X1 X2 X3 Y01 Y02"),
        ("@'tok' name $ @@", "NAME"),
        ("a 1-5 .2 b $ 6-10 q ?? 8. +3 z", "A B Q Z"),
    ],
)
def test_the_variables_of_an_input_statement(text, names):
    assert input_names(text) == names.split()


@_BOTH
@pytest.mark.parametrize(
    "body, sources",
    [
        ("amt=c; amt=d; z=amt;", {"Z": "D", "AMT": "D"}),
        ("amt=c; z=amt; amt=d;", {"Z": "C", "AMT": "D"}),
        ("amt=c; amt=amt+d; z=amt;", {"Z": "CD", "AMT": "CD"}),
        ("amt=c; if e then amt=d; z=amt;", {"Z": "CDE", "AMT": "CDE"}),
        ("amt=c; output; amt=d; output;", {"AMT": "CD"}),
    ],
)
def test_a_value_set_again_leaves_nothing_of_the_first(
    tmp_path, header, body, sources
):
    step = f"data mart.t; set ods.k(keep=c d e); {body} run;\n"
    _, _, hops = _read(tmp_path, header, step)

    for column, wanted in sources.items():
        found = {s[-1] for s, t in hops if t == f"MART.T.{column}"}
        assert found == set(wanted), column


def _facts(data) -> dict:
    _, names = _names(data)
    return {
        names[c["id"]]: (c.get("format"), c.get("label"))
        for c in data["columns"]
    }


_FIRST = (
    "proc sql; create table work.a as\n"
    "  select c format=date9. label='Day' from ods.k; quit;\n"
)


@pytest.mark.parametrize(
    "steps, facts",
    [
        # The second one works c out, so nothing copied is left.
        ("data mart.d; set work.a; run;\n{}", (None, None)),
        # Another step had read the first.
        (
            "data mart.d; set work.a; run;\ndata mart.e; set mart.d; run;\n{}",
            ("date9.", "Day"),
        ),
        ("{}data mart.d; set work.a; run;\n", ("date9.", "Day")),
        # It adds rows and leaves the table as it is.
        (
            "data mart.d; set work.a; run;\n"
            "proc append base=mart.d data=ods.j; run;\n",
            ("date9.", "Day"),
        ),
    ],
)
def test_a_table_made_again_keeps_nothing_of_its_first_copy(
    tmp_path, steps, facts
):
    again = "data mart.d; set ods.j; c = q * 2; keep c; run;\n"
    data = _parsed(tmp_path, _ODS + _FIRST + steps.format(again))

    assert _facts(data)["MART.D.C"] == facts
    if "{}" in steps:
        assert ("ODS.J.Q", "MART.D.C") in _hops(data)
        assert ("WORK.A.C", "MART.D.C") in _hops(data)


@_BOTH
def test_format_all_takes_every_format_away_and_no_label(tmp_path, header):
    step = (
        "data mart.d; set work.a; format c date7. n 8.; format _all_;"
        " format m 5.; run;\n"
    )
    code = _ODS + header + _FIRST + header + step
    facts = _facts(_parsed(tmp_path, code))

    assert facts["MART.D.C"] == (None, "Day")


_COPY = "data mart.d; set ods.k(keep=c d); run;\n"


@pytest.mark.parametrize(
    "header, sort",
    [
        ("", "proc sort data=mart.d(drop=c); by d; run;\n"),
        ("", "data mart.d; set mart.d; drop c; run;\n"),
        ("", "data mart.d; set mart.d(keep=d); run;\n"),
        (_DI, "proc sort data=mart.d(drop=c); by d; run;\n"),
        (_DI, "proc sort data=mart.d(keep=d); by d; run;\n"),
    ],
)
def test_a_column_that_a_sort_in_place_drops_is_gone(tmp_path, header, sort):
    code = _ODS + header + _COPY + header + sort
    data = _parsed(tmp_path, code)

    assert {n for n in _names(data)[1].values() if n[:4] == "MART"} == {
        "MART.D.D"
    }
    assert _hops(data) == {("ODS.K.D", "MART.D.D")}
    assert not data["gaps"]


_SORT = "proc sort data=mart.d(drop=c); by d; run;\n"
_USE = "data mart.e; set mart.d(keep=c); run;\n"


@_BOTH
@pytest.mark.parametrize(
    "steps", [(_COPY, _USE, _SORT), (_COPY, _SORT, _COPY)]
)
def test_a_dropped_column_stays_where_it_is_used(tmp_path, header, steps):
    _, _, hops = _read(tmp_path, header, *steps)

    assert ("ODS.K.C", "MART.D.C") in hops
    assert (("MART.D.C", "MART.E.C") in hops) == (_USE in steps)


@pytest.mark.parametrize(
    "step, read",
    [
        ("proc print data=mart.a(where=(x=1)) noobs; var c; run;", {"MART.A"}),
        ("data _null_; set &t; put c=; run;", {"MART.C"}),
        ("proc means data=mart.a; var x; run;", {"MART.A"}),
        (
            "proc sql; select c from mart.a join mart.b on 1; quit;",
            {"MART.A", "MART.B"},
        ),
        ("%include 'more.sas';", {"MART.K"}),
        # These write a table or read none.
        ("proc means data=mart.a; output out=mart.b sum=; run;", set()),
        ("proc sort data=mart.a; by c; run;", set()),
        ("proc delete data=mart.a; run;", set()),
        ("proc print; title 'data=mart.a'; run;", set()),
        ("/* proc print data=mart.a; run; */", set()),
        ("data mart.d; set mart.a; run; proc print data=mart.d; run;", set()),
    ],
)
def test_a_table_that_is_only_read_is_an_input(tmp_path, step, read):
    (tmp_path / "jobs").mkdir()
    (tmp_path / "jobs" / "more.sas").write_text(
        "proc sql; select max(c) into :m from mart.k; quit;\n"
    )
    code = _ODS + "%let t = mart.c;\n" + step + "\n%let t = mart.z;\n"
    (tmp_path / "jobs" / "job.sas").write_text(code)
    out = tmp_path / "out.json"
    result = CliRunner().invoke(
        main,
        ["--code-dir", str(tmp_path / "jobs"), "--output", str(out)]
        + ["--report", str(tmp_path / "r.json")],
    )
    assert result.exit_code == 0, result.output
    data = json.loads(out.read_text())
    tables = {t["id"]: f"{t['libref']}.{t['name']}" for t in data["tables"]}
    job = next(j for j in data["jobs"] if j["name"].lower() == "job")

    assert {tables[i].upper() for i in job["inputs"]} == read


@pytest.mark.parametrize(
    "jump", ["if x then return;", "if x then goto e;", "if x then link e;"]
)
def test_a_value_set_again_past_a_jump_keeps_both_sources(tmp_path, jump):
    step = (
        f"data mart.d; set ods.k(keep=c d x); amt = c; {jump} amt = d;"
        " e: z = amt; run;\n"
    )
    _, _, hops = _read(tmp_path, _DI, step)

    assert {("ODS.K.C", "MART.D.AMT"), ("ODS.K.D", "MART.D.AMT")} <= hops
    assert {("ODS.K.C", "MART.D.Z"), ("ODS.K.D", "MART.D.Z")} <= hops


def test_an_output_named_in_any_case_is_the_table_it_writes(tmp_path):
    split = (
        "data work.t work.u; set ods.a; amt = b; output work.t;"
        " amt = c; output work.u; run;\n"
    )
    use = "proc sql; create table mart.v as select amt from work.t; quit;\n"
    _, _, hops = _read(tmp_path, _DI, split, use)

    assert ("ODS.A.B", "MART.V.AMT") in hops
    assert ("ODS.A.C", "MART.V.AMT") not in hops


def test_a_column_that_user_written_code_makes_again_stays(tmp_path):
    user = (
        _HEADER.format("User Written")
        + "/*---- Start of User Written Code ----*/\n"
        "data mart.d; merge mart.d ods.z(keep=k c); by k; run;\n"
        "/*---- End of User Written Code ----*/\n"
    )
    load = _DI + "data mart.d; set ods.a(keep=k b c); run;\n"
    sort = _DI + "proc sort data=mart.d(drop=c); by k; run;\n"
    _, _, hops = _read(tmp_path, "", load, sort, user)

    assert ("ODS.Z.C", "MART.D.C") in hops


@_BOTH
def test_a_string_that_says_format_all_takes_no_format_away(tmp_path, header):
    step = "data mart.d; set work.a; x = 'format _all_;'; run;\n"
    code = _ODS + header + _FIRST + header + step

    assert _facts(_parsed(tmp_path, code))["MART.D.C"] == ("date9.", "Day")


@_BOTH
def test_a_table_given_another_name_keeps_its_columns(tmp_path, header):
    rename = "proc datasets lib=mart nolist; change d=e; quit;\n"
    _, _, hops = _read(tmp_path, header, _COPY, rename)

    assert {("MART.D.C", "MART.E.C"), ("MART.D.D", "MART.E.D")} <= hops


def test_a_table_with_unknown_columns_given_another_name_is_flagged(tmp_path):
    rename = "proc datasets lib=mart nolist; change d=e; quit;\n"
    data, tables, _ = _read(tmp_path, _DI, rename)

    assert {"MART.D", "MART.E"} <= tables
    assert any("not all its columns" in f["context"] for f in data["flags"])


def test_every_input_statement_of_a_step_is_read(tmp_path):
    step = (
        "data mart.d; infile '/f'; input a $ @; input e @; if a = 'x' then"
        " input b $ 8. c 8.; else put 'bad input here;';"
        " d = input (a, 8.); run;\n"
    )
    _, _, hops = _read(tmp_path, _DI, step)

    assert {t for _, t in hops} == {f"MART.D.{c}" for c in "AEBC"}


EXPORTED = (
    "data work.fares; input route $ fare seats; datalines;\n"
    "a 2 40\n;\nrun;\n"
    "proc export data=fares(drop=seats) outfile='out/fares.csv'\n"
    "  dbms=csv replace; run;\n"
)
IMPORTED = (
    "proc import datafile='out/fares.csv' out=mart.back dbms=csv replace;\n"
    "run;\n"
)


def _exported_columns(p: dict) -> set[str]:
    back = next(t["id"] for t in p["tables"] if t["name"].lower() == "back")
    return {c["name"].lower() for c in p["columns"] if c["table_id"] == back}


def test_a_file_the_program_exports_and_imports_keeps_its_columns(tmp_path):
    p = parse(tmp_path, {"j.sas": EXPORTED + IMPORTED})

    assert _exported_columns(p) == {"route", "fare"}
    assert ("mart.back.fare", "work.fares.fare") in hops(p)


@pytest.mark.parametrize(
    "between",
    [
        # something else may have written the file
        "data _null_; file 'out/fares.csv'; put 'x'; run;\n",
        # the exported table is not the one that was exported
        "data work.fares; set work.fares; extra=1; run;\n",
    ],
)
def test_an_import_of_a_file_that_may_differ_lists_nothing(tmp_path, between):
    p = parse(tmp_path, {"j.sas": EXPORTED + between + IMPORTED})

    assert _exported_columns(p) == set()


def test_alter_table_drop_takes_no_column_of_an_earlier_version(tmp_path):
    program = (
        "data mart.m; x = 1; y = 9; run;\n"
        "proc sql;\n"
        "  alter table mart.m add z num;\n"
        "  alter table mart.m drop y;\n"
        "  alter table mart.m add w num;\n"
        "  alter table mart.m drop w;\n"
        "quit;\n"
    )
    p = parse(tmp_path, {"j.sas": program})

    assert sorted(c["name"].lower() for c in p["columns"]) == [
        "w",
        "x",
        "y",
        "z",
    ]


def test_add_with_a_constraint_lists_the_columns(tmp_path):
    program = (
        "data mart.m; x = 1; run;\n"
        "proc sql; alter table mart.m add y num, constraint c1 check (x > 0),"
        "\n  primary key (x); quit;\n"
    )
    p = parse(tmp_path, {"j.sas": program})

    assert sorted(c["name"].lower() for c in p["columns"]) == ["x", "y"]
    assert p["gaps"] == []


_OTHER_EXPORT = (
    "data work.other; x = 1; run;\n"
    "proc export data=other outfile='{}' dbms=csv replace; run;\n"
)


def test_the_export_of_another_path_before_is_not_the_same_file(tmp_path):
    program = _OTHER_EXPORT.format("out/fares.csv.bak") + EXPORTED + IMPORTED
    p = parse(tmp_path, {"j.sas": program})

    assert _exported_columns(p) == {"route", "fare"}


@pytest.mark.parametrize(
    "program",
    [
        # only the end of the path is the same
        EXPORTED + IMPORTED.replace("'out/fares.csv'", "'fares.csv'"),
        # anything that can write a file may have written this one
        EXPORTED + _OTHER_EXPORT.format("out/fares.csv.bak") + IMPORTED,
        EXPORTED + "data _null_; file 'out/x'; put 'a'; run;\n" + IMPORTED,
        EXPORTED + "ods csv file='out/x'; ods csv close;\n" + IMPORTED,
        EXPORTED + "x 'cp a b';\n" + IMPORTED,
        EXPORTED + "data _null_; call system('cp a b'); run;\n" + IMPORTED,
        EXPORTED + "%refresh;\n" + IMPORTED,
        EXPORTED + "%include 'more.sas';\n" + IMPORTED,
        # the export says another delimiter than the import reads
        EXPORTED.replace("replace; run", "replace; delimiter='|'; run")
        + IMPORTED,
    ],
)
def test_a_file_that_may_not_be_the_one_exported_is_not_followed(
    tmp_path, program
):
    p = parse(tmp_path, {"j.sas": program})

    assert not {"route", "fare"} & _exported_columns(p)
    assert p["gaps"]


@pytest.mark.parametrize(
    "program",
    [
        # `data;` is given its DATAn name
        "data; set mart.d; run;\ndata mart.f; set data1; run;\n",
        # `set _last_` and a bare `set` are given the last table
        "data a; set mart.d; run;\ndata mart.e; set _last_; run;\n",
        "data a; set mart.d; run;\ndata mart.e; set; run;\n",
        # a procedure with no OUT= is given its DATAn name
        "proc standard data=mart.d mean=0; var c; run;\n"
        "data mart.f; set data1; run;\n",
        # one-level names are given the USER library
        "options user=mart;\ndata e; set d; run;\n",
    ],
)
def test_a_statement_is_the_text_of_the_program_as_written(tmp_path, program):
    program = "data mart.d; c = 1; d = 2; run;\n" + program
    p = parse(tmp_path, {"j.sas": program})

    texts = [s["text"] for s in p["statements"]]
    assert texts
    assert [t for t in texts if t not in program] == []


# PROC MEANS forms that dbt cannot have: the columns do not depend on that

TRIPS = (
    "data work.t; route='a'; fare=1; miles=2; riders=3; w=1; output; run;\n"
)


def _summary(tmp_path, statements: str, head: str = "") -> dict:
    """Each column of mart.o with the columns of work.t it reads."""
    step = f"proc means data=work.t noprint {head};\n  {statements}\nrun;\n"
    p = parse(tmp_path, {"j.sas": TRIPS + step})
    name = {t["id"]: t["name"].lower() for t in p["tables"]}
    found = {
        c["name"].lower(): set()
        for c in p["columns"]
        if name[c["table_id"]] == "o"
    }
    for target, source in hops(p):
        if target.startswith("mart.o.") and source.startswith("work.t."):
            found[target[7:]].add(source[7:])
    return found


BASE = {"_type_": set(), "_freq_": set()}


@pytest.mark.parametrize(
    "statements, columns",
    [
        (
            "var fare; weight w; output out=mart.o sum=s n=c max=m;",
            {"s": {"fare", "w"}, "c": {"fare"}, "m": {"fare"}},
        ),
        (
            "var fare miles; var riders / weight=w; output out=mart.o mean=;",
            {
                "fare": {"fare"},
                "miles": {"miles"},
                "riders": {"riders", "w"},
            },
        ),
        (
            "var fare; freq riders; output out=mart.o mean=m;",
            {"m": {"fare", "riders"}, "_freq_": {"riders"}},
        ),
        (
            "class route; format route $8.; var fare;\n"
            "  output out=mart.o sum=s;",
            {"route": {"route"}, "_type_": {"route"}, "s": {"fare"}},
        ),
        (
            "var fare; output out=mart.o stddev= skew= stderr= lclm= "
            "sumwgt= / autoname;",
            {
                f"fare_{suffix}": {"fare"}
                for suffix in ("stddev", "skew", "stderr", "lclm", "sumwgt")
            },
        ),
        # the names given are all the columns of that statistic
        (
            "var fare miles; output out=mart.o max=top min=;",
            {"top": {"fare"}, "fare": {"fare"}, "miles": {"miles"}},
        ),
        (
            "var fare; output out=mart.o idgroup(max(fare) obs "
            "out[2](route miles)=) sum=s;",
            {
                "route_1": {"route"},
                "route_2": {"route"},
                "miles_1": {"miles"},
                "miles_2": {"miles"},
                "_obs_1": set(),
                "_obs_2": set(),
                "s": {"fare"},
            },
        ),
        (
            "var fare; output out=mart.o idgroup(out(route)=first_route);",
            {"first_route": {"route"}},
        ),
    ],
)
def test_means_forms_with_no_sql_list_their_columns(
    tmp_path, statements, columns
):
    assert _summary(tmp_path, statements) == {**BASE, **columns}


@pytest.mark.parametrize(
    "option", ["chartype", "completetypes", "descendtypes", "descending"]
)
def test_an_option_that_changes_only_the_rows_changes_no_column(
    tmp_path, option
):
    found = _summary(
        tmp_path,
        "class route; var fare; output out=mart.o std= / autoname;",
        option,
    )
    assert set(found) == {"route", "_type_", "_freq_", "fare_stddev"}


@pytest.mark.parametrize(
    "statement",
    [
        # SAS is not shown to make a name from these
        "output out=mart.o kurtosis= / autoname;",
        "output out=mart.o max=top / autoname;",
        "output out=mart.o idgroup(max(fare) out[1](route)=);",
        "output out=mart.o idgroup(max(fare) out[2](route miles)=one);",
    ],
)
def test_means_names_that_are_not_shown_are_a_gap(tmp_path, statement):
    step = (
        "proc means data=work.t noprint;\n  var fare miles; "
        + statement
        + "\nrun;\n"
    )
    p = parse(tmp_path, {"j.sas": TRIPS + step})

    assert p["gaps"]


@pytest.mark.parametrize(
    "step",
    [
        "proc append base=mart.o data=work.t; format fare 8.2; run;\n",
        "proc append base=mart.o data=work.t; label fare='Fare paid'; run;\n",
        "proc sort data=work.t out=mart.o; by route;; run;\n",
        "proc compare base=work.t compare=work.t out=mart.o(label='x')\n"
        "  outcomp noprint; var fare; run;\n",
    ],
)
def test_what_adds_no_column_leaves_no_gap_about_columns(tmp_path, step):
    p = parse(tmp_path, {"j.sas": TRIPS + step})

    name = {t["id"]: t["name"].lower() for t in p["tables"]}
    found = {
        c["name"].lower() for c in p["columns"] if name[c["table_id"]] == "o"
    }
    assert "fare" in found
    assert [g for g in p["gaps"] if name[g["table_id"]] == "o"] == []


@pytest.mark.parametrize(
    "between", ["", "drop table work.a;\n"], ids=["replaced", "dropped"]
)
def test_an_insert_after_a_table_is_made_again_keeps_the_old_columns(
    tmp_path, between
):
    code = (
        "proc sql;\n"
        "create table work.a (x num);\n"
        "insert into work.a values(1);\n"
        "alter table work.a add z num;\n"
        f"{between}"
        "create table work.a (v num);\n"
        "insert into work.a values(7);\n"
        "quit;\n"
    )
    _, columns = _names(_parsed(tmp_path, code))

    assert set(columns.values()) == {"WORK.A.X", "WORK.A.Z", "WORK.A.V"}
