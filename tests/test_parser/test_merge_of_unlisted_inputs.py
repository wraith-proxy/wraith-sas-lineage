"""A MERGE or SET of two unlisted inputs traces a column that another step
reads from one of them: SAS gives the program data vector every variable of
every input (SAS 9.4 MERGE statement). Invented program.
"""

import pytest

from tests.test_parser.test_user_program_lineage import (
    flags_about,
    hops,
    parse,
)

MADE = "data a; set lib.one; run;\ndata b; set lib.two; run;\n"
READ_A = "data other; set a; keep x; run;\n"
READ_B = "data more; set b; keep x; run;\n"
MERGE = "data c; merge a b; by k; run;\n"
LAST = "data d; set c; keep x; run;\n"
ALSO = "x may also come from work.b, whose columns are not known"
ANY_OF = "the column may come from any of work.a, work.b"
FROM_A = {"work.a.x", "lib.one.x"}


def into_x(p: dict) -> set:
    """The sources of `d.x`: every table on the way to it."""
    return {s for t, s in hops(p, every=True) if t == "work.d.x"}


@pytest.mark.parametrize(
    "sas",
    [
        MADE + READ_A + MERGE + LAST,
        MADE + MERGE + LAST + READ_A,
        # read before the whole copy that makes `a`
        "data other; set lib.one; keep x; run;\n" + MADE + MERGE + LAST,
    ],
)
def test_a_name_read_from_one_input_comes_from_it(tmp_path, sas):
    p = parse(tmp_path, {"j.sas": sas})

    assert into_x(p) == {"work.c.x", *FROM_A}
    assert flags_about(p, ALSO)


def test_a_name_known_in_both_has_both_as_sources(tmp_path):
    sas = MADE + READ_A + READ_B + MERGE + LAST
    p = parse(tmp_path, {"j.sas": sas})

    assert into_x(p) == {"work.c.x", *FROM_A, "work.b.x", "lib.two.x"}
    assert not flags_about(p, "may also come from")


def test_the_name_is_the_one_before_a_rename(tmp_path):
    merge = "data c; merge a(rename=(y=x)) b; by k; run;\n"
    reader = "data other; set a; keep y; run;\n"
    p = parse(tmp_path, {"j.sas": MADE + reader + merge + LAST})

    assert into_x(p) == {"work.c.x", "work.a.y", "lib.one.y"}


@pytest.mark.parametrize(
    "reader",
    [
        "",
        # the step may make the name itself
        "data other; set a; x = 1; keep x; run;\n",
        # read from a version of `a` that is replaced before the MERGE
        READ_A + "data a; set lib.three; run;\n",
    ],
)
def test_a_name_known_in_neither_stays_open(tmp_path, reader):
    p = parse(tmp_path, {"j.sas": MADE + reader + MERGE + LAST})

    assert into_x(p) == {"work.c.x"}
    assert flags_about(p, ANY_OF)


RENAMED = "(rename=(amount=amt))"
OUT = "data outr; set t; keep region amt; run;\n"


def of_amt(tmp_path, step: str) -> tuple[set, dict]:
    p = parse(tmp_path, {"j.sas": step + "\n" + OUT})
    found = {s for t, s in hops(p, every=True) if t == "work.outr.amt"}
    return found - {"work.t.amt"}, p


def asked(p: dict) -> str:
    """Every doubt and Gap the user is shown."""
    said = [f["context"] for f in p["flags"]]
    return " ".join(said + [g["context"] for g in p["gaps"]])


@pytest.mark.parametrize(
    "tables",
    [
        f"s1{RENAMED} s2{RENAMED} s3{RENAMED}",
        "S1(RENAME=(AMOUNT=AMT)) s2(rename=(/* a */ amount=amt))"
        " s3(rename=(amount = amt))",
        f"s1-s3{RENAMED}",
    ],
)
@pytest.mark.parametrize("verb", ["merge", "set"])
def test_each_input_that_renames_to_it_is_a_source(tmp_path, verb, tables):
    by = "by region; " if verb == "merge" else ""
    found, p = of_amt(tmp_path, f"data t; {verb} {tables}; {by}run;")

    assert found == {f"work.s{n}.amount" for n in (1, 2, 3)}
    assert "may also come from" not in asked(p)


@pytest.mark.parametrize(
    "last", ["s3(rename=(amount=amt))", "s3(keep=region amt)"]
)
def test_one_input_alone_leaves_the_others_shown(tmp_path, last):
    step = f"data t; merge s1 s2 {last}; by region; run;"
    found, p = of_amt(tmp_path, step)

    assert found in ({"work.s3.amt"}, {"work.s3.amount"})
    assert "amt may also come from work.s1, work.s2" in asked(p)


def test_a_listed_input_leaves_an_unlisted_one_shown(tmp_path):
    made = "data s3; set lib.x; keep region amt; run;\n"
    step = made + "data t; merge s1 s3; by region; run;"
    found, p = of_amt(tmp_path, step)

    assert found == {"work.s3.amt", "lib.x.amt"}
    assert "amt may also come from work.s1" in asked(p)


def test_an_input_that_drops_it_is_not_asked_about(tmp_path):
    step = "data t; merge s1(drop=amt) s3(keep=region amt); by region; run;"
    found, p = of_amt(tmp_path, step)

    assert found == {"work.s3.amt"}
    assert "amt may also" not in asked(p)


@pytest.mark.parametrize(
    "options",
    [
        "where=(amt>0)",
        "where=(AMT > 0 /* in_s1 */)",
        "rename=(amount=amt)",
        "keep=region amt where=(amt>0)",
    ],
)
@pytest.mark.parametrize("flags", [("a", "b"), ("", "")])
def test_an_in_marker_is_not_a_column(tmp_path, options, flags):
    one, two = (f"in={f} " if f else "" for f in flags)
    sas = (
        f"data t; merge s1({one}{options}) s2({two}{options}); by region;"
        " run;\ndata u; set t; run;\n"
    )
    p = parse(tmp_path, {"j.sas": sas})

    assert not {s for s, _ in hops(p, every=True) if ".in_" in s}
    assert not {t for _, t in hops(p, every=True) if ".in_" in t}


@pytest.mark.parametrize(
    "options", ["rename=(amount=amt)", "where=(k>0)", "in=a where=(k>0)"]
)
def test_an_input_with_options_is_named(tmp_path, options):
    sas = (
        f"data t; merge s1({options}) s2(rename=(amt=old)); by region; run;\n"
        "data o; set t; keep region old; run;\n"
    )
    p = parse(tmp_path, {"j.sas": sas})

    assert "old may also come from work.s1" in asked(p)
    assert "a subquery" not in asked(p)


# #451: `a` holds `fare` only because another step read it from its input
FARE = "data rates; set r.trips; fee = fare * 2; run;\n"
COPIES = "data a; set r.trips; run;\ndata b; set r.zones; run;\n"


def into_c(tmp_path, sas: str, made: str = FARE + COPIES) -> tuple:
    p = parse(tmp_path, {"j.sas": made + sas})
    return {(s, t) for t, s in hops(p, every=True) if ".c." in t}, p


@pytest.mark.parametrize("verb", ["merge", "set"])
def test_a_column_an_input_holds_reaches_the_output(tmp_path, verb):
    by = "by zone; " if verb == "merge" else ""
    found, p = into_c(tmp_path, f"data c; {verb} a b; {by}run;\n")

    assert ("work.a.fare", "work.c.fare") in found
    assert ("work.b.fare", "work.c.fare") not in found
    assert flags_about(p, "fare may also come from work.b")


def test_and_is_carried_on_by_a_copy_of_the_output(tmp_path):
    sas = "data c; merge a b; by zone; run;\ndata d; set c; run;\n"
    p = parse(tmp_path, {"j.sas": FARE + COPIES + sas})

    assert ("work.d.fare", "work.c.fare") in hops(p, every=True)


def test_under_the_name_the_input_renames_it_to(tmp_path):
    sas = "data c; merge a(rename=(fare=cost)) b; by zone; run;\n"
    found, _ = into_c(tmp_path, sas)

    assert ("work.a.fare", "work.c.cost") in found
    assert not {t for _, t in found if t.endswith(".fare")}


@pytest.mark.parametrize(
    "sas",
    [
        "data c; merge a(drop=fare) b; by zone; run;\n",
        "data c; merge a(keep=zone) b; by zone; run;\n",
        "data c; merge a(keep=_character_) b; by zone; run;\n",
        "data c; merge a b; by zone; drop fare; run;\n",
        "data c; merge a b; by zone; keep zone; run;\n",
        "data c(drop=fare); merge a b; by zone; run;\n",
        "data c; merge a b; by zone; drop fa:; run;\n",
        "data c; merge a b; by zone; rename fare=cost; run;\n",
        "data c(rename=(fare=cost)); merge a b; by zone; run;\n",
        # the step gives the value itself
        "data c; merge a b; by zone; fare = 0; run;\n",
        # MODIFY writes the master's variables only
        "data b; modify b a; by zone; run;\ndata c; set b; run;\n",
        # no row or column of `data=` is added to what `base=` lacks
        "proc append base=b data=a; run;\ndata c; set b; run;\n",
        "proc sql; create table c as select * from b "
        "union select * from b; quit;\n",
    ],
)
def test_no_fare_where_the_output_cannot_get_it_from_a(tmp_path, sas):
    found, _ = into_c(tmp_path, sas)

    assert ("work.a.fare", "work.c.fare") not in found


@pytest.mark.parametrize(
    "made",
    [
        FARE + "data a; set r.trips(drop=fare); run;\n",
        # read from the input after `a` was copied from another version
        "data a; set r.trips; run;\ndata r.trips; set r.x; run;\n" + FARE,
        # the reader may make the name itself
        "data o; set r.trips; fare = 1; run;\ndata a; set r.trips; run;\n",
    ],
)
def test_no_fare_where_a_does_not_surely_hold_it(tmp_path, made):
    made += "data b; set r.zones; run;\n"
    found, _ = into_c(tmp_path, "data c; merge a b; by zone; run;\n", made)

    assert ("work.a.fare", "work.c.fare") not in found
