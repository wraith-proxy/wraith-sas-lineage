"""One PROC IMPORT statement in a macro loop makes a run of tables from files
that are not read. A SET of them takes a column a later step names from every
one, with a Gap: "each observation in the new data set includes all variables
from the SAS data sets that are named in the SET statement" (SAS 9.4,
Concatenating Data Sets with the SET Statement). Invented programs.
"""

import pytest

from tests.test_parser.test_user_program_lineage import hops, parse

IMPORT = """proc import datafile="&dir\\sales_&i..csv" out=work.sales_&i
  dbms=csv replace;
run;
"""
PART = "data work.sales_&i; set work.sales_&i; part = &i; run;\n"
STACK = "data work.all; set work.sales_1 - work.sales_2; run;\n"
LAST = """data work.picked; set work.all; where branch = "B1"; run;
proc sql;
  create table work.out as select amount, region from work.picked;
quit;
"""
TAKEN = "one proc import statement in a loop makes them"


def looped(body: str) -> str:
    return f"%macro load;\n%do i = 1 %to 2;\n{body}%end;\n%mend;\n%load;\n"


def fed_from(p: dict, column: str) -> set:
    """The tables of the loop that feed a column of the last tables."""
    return {
        table
        for target, source in hops(p, every=True)
        for table, _, name in [source.rpartition(".")]
        if target.endswith(f".{column}")
        and name == column
        and not table.endswith((".all", ".picked"))
    }


def gaps(p: dict, column: str, table: str = "all") -> list[str]:
    tables = {t["id"]: t["name"].lower() for t in p["tables"]}
    ids = {
        c["id"]
        for c in p["columns"]
        if tables[c["table_id"]] == table and c["name"].lower() == column
    }
    return [g["context"] for g in p["gaps"] if g["column_id"] in ids]


BOTH = {"work.sales_1", "work.sales_2"}


@pytest.mark.parametrize("column", ["amount", "region", "branch"])
def test_every_table_of_the_loop_is_a_source_with_a_gap(tmp_path, column):
    p = parse(tmp_path, {"j.sas": looped(IMPORT + PART) + STACK + LAST})

    assert fed_from(p, column) == BOTH
    (gap,) = gaps(p, column)
    assert TAKEN in gap
    assert "work.sales_1, work.sales_2" in gap


def assert_left_open(p: dict) -> None:
    assert fed_from(p, "amount") == set()
    (gap,) = gaps(p, "amount")
    assert "the column may come from any of" in gap


def test_tables_of_two_statements_stay_as_they_were(tmp_path):
    """Two files read by two statements need not share a layout."""
    made = "".join(IMPORT.replace("&i.", n).replace("&i", n) for n in "12")
    p = parse(tmp_path, {"j.sas": f"%let a = 1;\n{made}{STACK}{LAST}"})

    assert_left_open(p)


@pytest.mark.parametrize("between", ["\n", " "])
def test_two_calls_of_a_macro_are_no_loop(tmp_path, between):
    """Each call may read a file of its own kind, on one line or on two."""
    macro = f"%macro load(i);\n{IMPORT}%mend;\n"
    calls = f"%load(1){between}%load(2)\n"
    p = parse(tmp_path, {"j.sas": macro + calls + STACK + LAST})

    assert_left_open(p)


def test_a_macro_called_in_the_loop_is_one_statement(tmp_path):
    macro = f"%macro one(i);\n{IMPORT}%mend;\n"
    p = parse(tmp_path, {"j.sas": macro + looped("%one(&i)\n") + STACK + LAST})

    assert fed_from(p, "amount") == BOTH


def test_two_calls_in_each_turn_are_two_statements(tmp_path):
    macro = f"%macro one(i);\n{IMPORT}%mend;\n"
    calls = looped("%one(&i) %one(1&i)\n")
    stack = "data work.all; set work.sales_1 work.sales_11; run;\n"
    p = parse(tmp_path, {"j.sas": macro + calls + stack + LAST})

    assert_left_open(p)


@pytest.mark.parametrize("between", ["\n", " "])
def test_a_file_included_twice_is_no_loop(tmp_path, between):
    job = "%let i = 1; %include 'imp.sas';" + between
    job += "%let i = 2; %include 'imp.sas';\n" + STACK + LAST
    p = parse(tmp_path, {"j.sas": job, "imp.sas": IMPORT})

    assert_left_open(p)


def test_a_file_included_in_the_loop_is_one_statement(tmp_path):
    job = looped("%include 'imp.sas';\n") + STACK + LAST
    p = parse(tmp_path, {"j.sas": job, "imp.sas": IMPORT})

    assert fed_from(p, "amount") == BOTH


def test_a_table_from_elsewhere_in_the_set_leaves_it_open(tmp_path):
    stack = STACK.replace("sales_2;", "sales_2 lib.other;")
    p = parse(tmp_path, {"j.sas": looped(IMPORT) + stack + LAST})

    assert_left_open(p)


def test_a_merge_of_the_tables_stays_as_it_was(tmp_path):
    """Files to be merged by a key mostly hold different columns."""
    merge = "data work.all; merge work.sales_1 work.sales_2; by k; run;\n"
    p = parse(tmp_path, {"j.sas": looped(IMPORT) + merge + LAST})

    assert_left_open(p)


def test_a_column_one_turn_makes_says_nothing_of_the_file(tmp_path):
    made = """data work.sales_&i; set work.sales_&i;
  %if &i = 1 %then %do; amount = 0; %end;
run;
"""
    p = parse(tmp_path, {"j.sas": looped(IMPORT + made) + STACK + LAST})

    assert "work.sales_2" not in fed_from(p, "amount")
    assert fed_from(p, "region") == BOTH


def test_a_column_renamed_in_each_turn_goes_back_to_one_name(tmp_path):
    named = "data work.sales_&i; set work.sales_&i(rename=(v=amount)); run;\n"
    p = parse(tmp_path, {"j.sas": looped(IMPORT + named) + STACK + LAST})

    assert fed_from(p, "amount") == BOTH


def test_a_name_from_another_column_in_each_turn_stays_open(tmp_path):
    named = (
        "data work.sales_&i; set work.sales_&i(rename=(v&i=amount)); run;\n"
    )
    p = parse(tmp_path, {"j.sas": looped(IMPORT + named) + STACK + LAST})

    assert TAKEN not in "".join(gaps(p, "amount"))


def test_a_step_that_also_assigns_reads_the_same_tables(tmp_path):
    stack = STACK.replace("; run;", "; amount = amount * 2; run;")
    p = parse(tmp_path, {"j.sas": looped(IMPORT) + stack + LAST})

    for column in ("region", "amount"):
        assert fed_from(p, column) == BOTH
        (gap,) = gaps(p, column)
        assert TAKEN in gap


def test_a_name_another_step_reads_from_one_table(tmp_path):
    read = "proc print data=work.sales_1; var amount; run;\n"
    seen = "data work.seen; set work.sales_1; keep amount; run;\n"
    p = parse(tmp_path, {"j.sas": looped(IMPORT) + read + seen + STACK + LAST})

    assert fed_from(p, "amount") == BOTH
    assert TAKEN in "".join(gaps(p, "amount"))


def test_a_copy_of_the_result_has_the_columns_too(tmp_path):
    copy = (
        "data work.other; set work.all; keep amount; run;\n"
        "data work.copy; set work.all; run;\n"
    )
    p = parse(tmp_path, {"j.sas": looped(IMPORT) + STACK + LAST + copy})

    sources = {s for t, s in hops(p, every=True) if t == "work.copy.amount"}
    assert {"work.sales_1.amount", "work.sales_2.amount"} <= sources


@pytest.mark.parametrize("word", ["set", "merge"])
def test_what_is_taken_here_is_not_sure_in_a_later_step(tmp_path, word):
    """The first SET rests on the files sharing a layout, so it is no proof
    that either table holds the column."""
    again = f"data work.again; {word} work.sales_1 work.sales_2; run;\n"
    read = "data work.last; set work.again; keep amount; run;\n"
    first = STACK.replace("; run;", "; total = amount * 2; run;")
    p = parse(tmp_path, {"j.sas": looped(IMPORT) + first + again + read})

    assert gaps(p, "amount", "again")
