"""A step that copies every column of a table made by a step that could
not be translated gets all its columns."""

import pytest

from tests.test_parser.test_user_program_lineage import parse

CSV = """\
data work.trips;
  infile '/s/trips.csv' dsd firstobs=2 truncover;
  length route $ 8;
  input route $ fare day;
run;
"""
RETAIN = "%let s = 0;\n" + CSV.replace("run;", "  retain total &s;\nrun;")
QUERY = "proc sql; create table {0} as select a.* from {1} as a{2}; quit;\n"
WHERE = " where a.fare > 3"
SORT = "proc sort data={1} out={0}; by route; run;\n"
SET = "data {0}; set {1}; run;\n"
LAST = {
    "a star with a where": QUERY.format("mart.t", "work.trips", WHERE),
    "a star": QUERY.format("mart.t", "work.trips", ""),
    "a sort": SORT.format("mart.t", "work.trips"),
    "a set": "data mart.t; set work.trips; cost = fare * 2; run;\n",
    "several copies": SORT.format("work.a", "work.trips")
    + SET.format("work.b", "work.a")
    + QUERY.format("mart.t", "work.b", WHERE),
    "a copy that is not translated": SORT.format("work.a", "work.trips")
    + "data work.b; set work.a; retain seen 1; put seen=; run;\n"
    + QUERY.format("mart.t", "work.b", ""),
}


def table_gaps(p: dict, name: str = "t") -> list[dict]:
    ids = {t["id"] for t in p["tables"] if t["name"].lower() == name}
    return [
        g for g in p["gaps"] if g["table_id"] in ids and not g["column_id"]
    ]


def sources(p: dict) -> dict[str, set[str]]:
    """Each column of MART.T, with the columns of files on its trail."""
    tables = {t["id"]: t for t in p["tables"]}
    cols = {c["id"]: c for c in p["columns"]}

    def label(i: str) -> str:
        t = tables[cols[i]["table_id"]]
        return f"{t['libref']}.{t['name']}.{cols[i]['name']}".lower()

    found: dict[str, set[str]] = {}
    for hop in p["lineage_chain"]:
        target, source = map(
            label, (hop["mart_column_id"], hop["source_column_id"])
        )
        if target.startswith("mart.t."):
            fed = found.setdefault(target.removeprefix("mart.t."), set())
            if source.startswith("file."):
                fed.add(source)
    return found


@pytest.mark.parametrize("first", [CSV, RETAIN], ids=["csv", "retain"])
@pytest.mark.parametrize("last", LAST)
def test_a_copy_has_every_column_of_the_file(tmp_path, first, last):
    p = parse(tmp_path, {"j.sas": first + LAST[last]})

    names = ["route", "fare", "day"]
    if first == RETAIN:
        names.append("total")
    expected = {n: {f"file./s/trips.csv.{n}"} for n in names}
    if first == RETAIN:
        del expected["total"]  # it comes from no column
    if last == "a set":
        expected["cost"] = {"file./s/trips.csv.fare"}
    found = sources(p)
    assert {k: found.get(k) for k in expected} == expected
    columns = {
        c["name"].lower()
        for c in p["columns"]
        for t in p["tables"]
        if t["id"] == c["table_id"] and t["name"].lower() == "t"
    }
    assert columns >= set(names)
    assert not table_gaps(p)


# a step not translated, whose own columns cannot be said
HASH = "declare hash h();"
UNKNOWN = f"data work.a; set src.trips; {HASH} run;\n"


@pytest.mark.parametrize(
    "last",
    [
        LAST["a star with a where"].replace("work.trips", "work.a"),
        "data mart.t; set work.a; cost = fare * 2; run;",
        SORT.format("work.b", "work.a")
        + "data mart.t; set work.b; cost = fare * 2; run;",
    ],
    ids=["a query", "a set", "after a copy"],
)
def test_a_copy_of_unknown_columns_keeps_a_gap(tmp_path, last):
    p = parse(tmp_path, {"j.sas": UNKNOWN + last})

    assert table_gaps(p)


def test_a_later_write_that_is_not_read_hides_the_columns(tmp_path):
    again = f"data work.trips; set src.more; {HASH} run;\n"
    p = parse(tmp_path, {"j.sas": CSV + again + LAST["a star with a where"]})

    assert table_gaps(p)
    assert "day" not in sources(p)


@pytest.mark.parametrize(
    "more, names",
    [
        ("cost = fare * 2; n + 1; length note $ 4;", "cost n note"),
        ("if fare > 3 then band = 'high'; else band = 'low';", "band"),
        ("if fare > 3; format day date9.; label fare = 'x = y';", ""),
    ],
)
def test_the_copy_has_the_columns_a_file_step_adds(tmp_path, more, names):
    first = CSV.replace("run;", f"  {more}\nrun;")
    p = parse(tmp_path, {"j.sas": first + LAST["a star"]})

    assert set(sources(p)) == {"route", "fare", "day", *names.split()}
    assert not table_gaps(p)


@pytest.mark.parametrize(
    "more", ["drop day;", "rename day = d;", "do i = 1 to 2; x = i; end;"]
)
def test_a_file_step_that_is_followed_lists_every_column(tmp_path, more):
    first = CSV.replace("run;", f"  {more}\nrun;")
    p = parse(tmp_path, {"j.sas": first + LAST["a star"]})

    assert not table_gaps(p)


@pytest.mark.parametrize("columns", ["p:", "a--b", "_numeric_"])
def test_a_list_that_does_not_name_its_columns_leaves_a_gap(tmp_path, columns):
    first = f"data work.trips; set src.trips; {HASH}\nkeep {columns}; run;\n"
    p = parse(tmp_path, {"j.sas": first + LAST["a star with a where"]})

    assert table_gaps(p)


def columns(p: dict) -> set[str]:
    ids = {t["id"] for t in p["tables"] if t["name"].lower() == "t"}
    return {c["name"].lower() for c in p["columns"] if c["table_id"] in ids}


def of_file_step(tmp_path, step: str) -> dict:
    return parse(tmp_path, {"j.sas": step + LAST["a star"]})


def with_more(tmp_path, more: str) -> dict:
    return of_file_step(tmp_path, CSV.replace("run;", f"  {more}\nrun;"))


READ = {"route", "fare", "day"}


@pytest.mark.parametrize(
    "more",
    [
        "_error_=0;",
        "_n_ = 1; _iorc_ = 0;",
        "_cmd_ = 'a'; _msg_ = 'b';",
        "_infile_ = 'x';",
    ],
)
def test_an_automatic_variable_is_no_column(tmp_path, more):
    p = with_more(tmp_path, more)

    assert columns(p) == READ
    assert not table_gaps(p)


@pytest.mark.parametrize(
    "option, named",
    [("length=len", "len"), ("filename=src", "src"), ("end=last", "last")],
)
def test_a_variable_an_infile_option_fills_is_no_column(
    tmp_path, option, named
):
    step = CSV.replace("truncover;", f"truncover {option};").replace(
        "run;", f"  length {named} $ 20;\nrun;"
    )
    p = of_file_step(tmp_path, step)

    assert columns(p) == READ


def test_the_default_of_a_length_statement_is_no_column(tmp_path):
    p = with_more(tmp_path, "length default=4 r $ 8;")

    assert columns(p) == READ | {"r"}
    assert not table_gaps(p)


def test_a_statement_that_is_not_read_invents_no_column(tmp_path):
    more = "input @; _infile_=compress(_infile_); input r $ f;"
    p = with_more(tmp_path, more)

    assert "_infile_" not in columns(p)
    assert table_gaps(p)


@pytest.mark.parametrize(
    "old, new",
    [
        ("input route $ fare day;", "input\n  route $\n  fare day;"),
        ("run;", "format\n  fare 8.2;\nrun;"),
        ("run;", "informat\n  day date9.;\nrun;"),
        ("run;", "label\n  fare = 'Fare';\nrun;"),
    ],
    ids=["input", "format", "informat", "label"],
)
def test_a_statement_split_over_lines_is_read(tmp_path, old, new):
    p = of_file_step(tmp_path, CSV.replace(old, new))

    assert columns(p) == READ
    assert not table_gaps(p)


@pytest.mark.parametrize(
    "more, added",
    [
        ("put fare=;", set()),
        ("output;", set()),
        ("/* a ; in a comment */", set()),
        ("length seats 4;", {"seats"}),
        ("if fare > 3 then do; band = 'x'; end;", {"band"}),
    ],
)
def test_a_file_step_is_read_as_any_data_step_is(tmp_path, more, added):
    p = with_more(tmp_path, more)

    assert columns(p) == READ | added
    assert not table_gaps(p)


# none of these steps names what it keeps, and every column of its input
# is known from the `keep=` of the table it reads
KEPT_INPUT = (
    "libname src '/data/src'; libname mart '/data/mart';\n"
    "proc sort data=src.x(keep=route fare) out=work.t; by route; run;\n"
)
NO_LIST = {
    "end=": (
        "data work.s; set work.t end=e; y=fare*2; if e then y=0; run;\n"
        "data mart.a; set work.s; run;\n",
        ["route", "fare", "y"],
    ),
    "indsname=": (
        "data work.s; set src.x(keep=route fare) indsname=n; came=n; run;\n"
        "proc sort data=work.s out=mart.a; by route; run;\n",
        ["route", "fare", "came"],
    ),
    "a value kept from row to row": (
        "data work.s; set work.t; retain top; if fare > top then top = fare;"
        " run;\n" + QUERY.format("mart.a", "work.s", ""),
        ["route", "fare", "top"],
    ),
}


@pytest.mark.parametrize("case", NO_LIST)
def test_a_copy_of_a_step_with_no_keep_list_has_every_column(tmp_path, case):
    steps, names = NO_LIST[case]

    p = parse(tmp_path, {"j.sas": KEPT_INPUT + steps})

    tables = {t["id"]: t["name"].lower() for t in p["tables"]}
    cols = {
        c["id"]: (tables[c["table_id"]], c["name"].lower())
        for c in p["columns"]
    }
    hops = {
        (cols[h["mart_column_id"]], cols[h["source_column_id"]])
        for h in p["lineage_chain"]
    }
    assert {n for t, n in cols.values() if t == "a"} == set(names)
    assert hops >= {(("a", n), ("s", n)) for n in names}
    assert table_gaps(p, "a") == []
