"""An IN= variable is temporary: SAS writes it to no table (SAS 9.4 MERGE
and SET statements, IN= data set option), and nor does it write what a
`drop` names. A later step that reads such a name finds no column there.
Invented program.
"""

import pytest

from tests.test_parser.test_user_program_lineage import hops, parse

LATER = "data u; set t; keep in_s1; run;\n"
FLAGGED = "data t; set s1(in=in_s1) s2; run;"


def into_in(p: dict) -> set:
    return {s for t, s in hops(p, every=True) if t.endswith(".in_s1")}


def gaps(p: dict, table: str, column: str | None) -> list[str]:
    tables = {t["id"]: t["name"].lower() for t in p["tables"]}
    names = {c["id"]: c["name"].lower() for c in p["columns"]}
    return [
        g["context"]
        for g in p["gaps"]
        if tables[g["table_id"]] == table
        and names.get(g["column_id"]) == column
    ]


@pytest.mark.parametrize(
    "step",
    [
        FLAGGED,
        "data t; set s1(IN = In_S1) s2; run;",
        "data t; merge s1(in=in_s1) s2; by region; retain z; run;",
        "data t; merge s1(in=in_s1) s2; by region; if first.region; run;",
        "data t; merge s1(/* in=x */ in=in_s1) s2; by region; retain z; run;",
        "%let f=in_s1;\ndata t; set s1(in=&f) s2; run;",
        "data t; set s1(in=in_s1) s2; in_s1=in_s1; run;",
        # the lists of a step that is not translated
        "data t(drop=in_s1); set s1; link a; return; a: z=1; return; run;",
    ],
)
def test_a_later_read_of_an_in_name_draws_nothing(tmp_path, step):
    p = parse(tmp_path, {"j.sas": f"{step}\n{LATER}"})

    assert into_in(p) == set()
    assert gaps(p, "u", "in_s1") == ["in_s1 is not found in any source"]


@pytest.mark.parametrize("writer", [FLAGGED, "data t; set s1; drop in_s1;"])
@pytest.mark.parametrize(
    "later",
    [
        "data u; set t; by g; if first.in_s1; k=in_s1; run;",
        "data u; set t; retain k; k=in_s1; run;",
        "data u; set t(keep=in_s1); k=in_s1; run;",
        "proc sql; create table u as select a.in_s1 as k from t a; quit;",
    ],
)
def test_every_reader_of_the_name_says_it_is_not_there(
    tmp_path, writer, later
):
    p = parse(tmp_path, {"j.sas": f"{writer}\n{later}\n"})

    assert not [s for _, s in hops(p, every=True) if s.endswith(".in_s1")]
    (why,) = gaps(p, "u", "k")
    assert "in_s1 is not" in why


@pytest.mark.parametrize(
    "between",
    [
        "data v; set t; run;",
        "data v; set t; x=1; run;",
        "data w; set t; run;\ndata v; set w; run;",
        "proc sort data=t out=v; by id; run;",
    ],
)
def test_a_step_that_copies_the_table_does_not_bring_it_back(
    tmp_path, between
):
    later = "data u; set v; retain k; k=in_s1; run;"
    p = parse(tmp_path, {"j.sas": f"{FLAGGED}\n{between}\n{later}\n"})

    assert not [s for _, s in hops(p, every=True) if s.endswith(".in_s1")]
    assert gaps(p, "u", "k") == ["in_s1 is not found in any source"]


@pytest.mark.parametrize(
    "between",
    [
        # another input may hold a column of that name
        "data v; set t s3; run;",
        # the rows decide which columns this makes
        "proc transpose data=s3 out=w; by id; var x; run;\n"
        "data v; set w; run;",
        "data v; set t; output; in_s1=x; run;",
    ],
)
def test_a_column_that_may_come_in_later_is_still_drawn(tmp_path, between):
    later = "data u; set v; retain k; k=in_s1; run;"
    p = parse(tmp_path, {"j.sas": f"{FLAGGED}\n{between}\n{later}\n"})

    assert ("work.u.k", "work.v.in_s1") in hops(p)


def test_a_rename_of_the_name_says_it_is_not_there(tmp_path):
    later = "data u; set t(rename=(in_s1=z)); k=z; run;"
    p = parse(tmp_path, {"j.sas": f"{FLAGGED}\n{later}\n"})

    assert not {t for t, _ in hops(p)} & {"work.u.k", "work.u.z"}
    assert gaps(p, "u", "k") == ["in_s1 is not found in any source"]


def test_the_other_columns_of_the_expression_are_drawn(tmp_path):
    later = "data u; set t; retain k; k=in_s1+x; run;"
    p = parse(tmp_path, {"j.sas": f"{FLAGGED}\n{later}\n"})

    assert {s for t, s in hops(p) if t == "work.u.k"} == {"work.t.x"}


@pytest.mark.parametrize(
    "step",
    [
        # a copy of the flag is written under its own name
        "data t; set s1(in=a) s2; in_s1=a; run;",
        # a WHERE= compares columns, and names no IN= variable
        "data t; set s1(where=(in=in_s1)) s2; run;",
        "data t; set s1 s2; run;",
        # the `drop` may not run
        "data t; set s1; %if &unk = 1 %then %do; drop in_s1; %end; run;",
        "data t; %if &unk = 1 %then %do; set s1(in=in_s1) s2; %end;"
        " %else %do; set s3; %end; run;",
        # MODIFY keeps the columns the table had
        "data t; set s1; in_s1=q; run;\n"
        "data t; modify t s2; by id; drop in_s1; x=2; run;",
        "data t; set s1; in_s1=q; run;\n"
        "proc append base=t data=s2(drop=in_s1); run;",
    ],
)
def test_a_column_that_is_no_in_name_is_still_written(tmp_path, step):
    p = parse(tmp_path, {"j.sas": f"{step}\n{LATER}"})

    assert ("work.u.in_s1", "work.t.in_s1") in hops(p, every=True)


def test_a_rename_on_one_input_gives_another_no_column(tmp_path):
    """`t` only may hold `n`: the Gap says so, and `t` gains no column."""
    p = parse(
        tmp_path,
        {
            "j.sas": "data t; set raw; run;\n"
            "data r; merge s1(rename=(m=n)) t; by region; run;\n"
        },
    )

    assert {(t, s) for t, s in hops(p, every=True) if t.endswith(".n")} == {
        ("work.r.n", "work.s1.m")
    }
    (why,) = gaps(p, "r", "n")
    assert "n may also come from work.t" in why


def test_an_assigned_renamed_column_names_both_inputs_in_a_gap(tmp_path):
    step = (
        "data t; merge s1(rename=(amount=amt)) s2; by region; amt=amt*2; run;"
    )
    p = parse(tmp_path, {"j.sas": step})
    tables = {t["id"]: t["name"].lower() for t in p["tables"]}

    named = [
        {tables[i] for i in g["source_table_ids"]}
        for g in p["gaps"]
        if "amt could not be placed" in g["context"].lower()
    ]

    assert named == [{"s1", "s2"}]
