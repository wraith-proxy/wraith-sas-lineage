"""The first statement that names a variable gives its length and its place,
and `--` is two signs, not a comment (#255).

Expected rows are worked out by hand from the SAS rules.
"""

import pytest

from .conftest import run_sas_dbt

TRIPS = [{"id": 1, "k": 2, "town": "Harbour"}]
NO_ID = [{"k": 2, "town": "Harbour"}]


def _typed(name: str, before: str, line: str = "abcdef") -> str:
    return (
        f"data mi.{name};\n  {before}\n  input a $;\n  datalines;\n"
        f"{line}\n;\nrun;\n"
    )


PROGRAMS = {
    "declared.sas": "data mi.has; length id z 8; set ods.trip; z=k; "
    "keep id z; run;\n"
    "data mi.lacks; length id z 8; set ods.no_id; z=k; keep id z; run;\n"
    "data mi.all_of_it; length z id 8; set ods.trip; z=k; run;\n"
    "data mi.left_out; length id z 8; set ods.trip; z=k; drop id; run;\n"
    "data mi.cut; length town $4; set ods.trip; keep town; run;\n"
    "data mi.formatted; format town $3.; set ods.trip; keep town; run;\n"
    "data mi.given; format a $2.; set ods.trip; a='abcdef'; keep a; run;\n"
    "data mi.copied; format a $2.; set ods.trip; a=town; keep a; run;\n"
    "data mi.kept; retain town 'ab'; set ods.trip(keep=k town); run;\n"
    "proc sort data=ods.trip out=work.s; by k; run;\n"
    "data mi.first_of; length f $2; set work.s; by k; retain f;\n"
    "  if first.k then f=town; if last.k; keep k f; run;\n"
    "data mi.looked_up; length town $3;\n"
    "  if _n_=1 then do; declare hash h(dataset:'ods.no_id');\n"
    "    h.definekey('k'); h.definedata('town'); h.definedone(); end;\n"
    "  set ods.trip(keep=id k); rc=h.find(); drop rc; run;\n"
    "data mi.copy_not_shown; format a $yn.; set ods.trip; a=town; keep a;"
    " run;\n",
    "minus.sas": "%let below=-3;\n"
    "data mi.signs; set ods.trip;\n"
    "  glued=5--3; apart=5- -3; three=---k; noted=5-/* two */-3;\n"
    "  real=5 /* 5--3 */ -1; quoted='a--b';\n"
    "  one=5-&below; two=k--&below; power=&below**2;\n"
    "  keep glued apart three noted real quoted one two power;\nrun;\n"
    "proc sql;\n  create table mi.signs_sql as\n"
    "  select 5--3 as glued, k--&below as two from ods.trip\n"
    "  where k > --1;\nquit;\n",
    "typed.sas": _typed("by_format", "format a $2.;")
    + _typed("by_informat", "informat a $2.;")
    + _typed("by_retain", "retain a 'xyz';")
    + _typed("by_the_first", "format a $3.; length a $5;")
    + _typed("by_another", "format b $2.; retain c 1;")
    + _typed("not_shown", "format a $town.;")
    + _typed("changed", "informat a $upcase3.;")
    + "data mi.shifted; informat n 8.2; input n; datalines;\n123\n;\nrun;\n",
}


@pytest.fixture(scope="module")
def built(build_programs):
    return build_programs(
        PROGRAMS,
        {"ods.trip": TRIPS, "ods.no_id": NO_ID},
    )


@pytest.mark.parametrize(
    "table, row",
    [
        ("has", {"id": 1, "z": 2}),
        ("lacks", {"id": None, "z": 2}),
        ("all_of_it", {"z": 2, "id": 1, "k": 2, "town": "Harbour"}),
        ("left_out", {"z": 2, "k": 2, "town": "Harbour"}),
        ("cut", {"town": "Harb"}),
        ("formatted", {"town": "Har"}),
        ("given", {"a": "ab"}),
        ("copied", {"a": "Ha"}),
        ("kept", {"town": "Ha", "k": 2}),
        ("first_of", {"f": "Ha", "k": 2}),
        ("looked_up", {"town": "Har", "id": 1, "k": 2}),
        (
            "signs",
            {
                "glued": 8,
                "apart": 8,
                "three": -2,
                "noted": 8,
                "real": 4,
                "quoted": "a--b",
                "one": 8,
                "two": -1,
                "power": -9,
            },
        ),
        ("signs_sql", {"glued": 8, "two": -1}),
        ("by_format", {"a": "ab"}),
        ("by_informat", {"a": "ab"}),
        ("by_retain", {"a": "abc"}),
        ("by_the_first", {"a": "abc"}),
        ("by_another", {"a": "abcdef"}),
    ],
)
def test_the_rows_are_those_of_sas(built, table, row):
    found = built.rows(table)

    # `by_another` also holds b and c, of which only a is read
    assert [{k: r[k] for k in r if k in row} for r in found] == [row]
    if table != "by_another":
        assert list(found[0]) == list(row)


@pytest.mark.parametrize(
    "table, why",
    [
        ("copy_not_shown", "a format that does not show it"),
        ("not_shown", "does not show its length"),
        ("changed", "informat of a"),
        ("shifted", "informat of n"),
    ],
)
def test_a_length_or_value_the_code_does_not_show_is_a_stub(built, table, why):
    found = list(built.project.glob(f"models/**/{table}.sql"))

    assert why in found[0].read_text()


def test_a_value_set_ahead_of_the_set_needs_a_table_without_it(tmp_path):
    sas = "data mi.early; x = 1; set ods.trip; run;\n"
    _, project = run_sas_dbt({"early.sas": sas}, tmp_path)
    tests = "".join(p.read_text() for p in project.glob("models/**/*.yml"))

    assert "- x\n" in tests
