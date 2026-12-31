"""A step that copies a table carries every column an earlier step named,
whether or not it names them again (SAS 9.4 SET statement; PROC SORT OUT=).
Invented program.
"""

import pytest

from tests.test_parser.test_user_program_lineage import (
    flags_about,
    hops,
    parse,
)

EARLIER = "data work.a; set raw.src; y = val + 1; run;\n"
COPIES = {
    "sort": "proc sort data=work.a out=mart.t; by key; run;",
    "set": "data mart.t; set work.a; by key; run;",
    "star": "proc sql; create table mart.t as\n"
    "  select t.* from work.a t order by key; quit;",
}


@pytest.mark.parametrize("copy", COPIES)
def test_the_columns_an_earlier_step_named_are_carried(tmp_path, copy):
    p = parse(tmp_path, {"j.sas": EARLIER + COPIES[copy]})

    assert hops(p) == {
        ("mart.t.y", "work.a.y"),
        ("mart.t.val", "work.a.val"),
        ("mart.t.key", "work.a.key"),
    }
    assert flags_about(p, "copies every column of")


def test_a_column_the_copy_drops_is_not_carried(tmp_path):
    step = "proc sort data=work.a out=mart.t(drop=val); by key; run;"
    p = parse(tmp_path, {"j.sas": EARLIER + step})

    # `val` ends its trail in WORK.A, which is kept
    assert {target for target, _ in hops(p)} == {
        "mart.t.y",
        "mart.t.key",
        "work.a.val",
    }


def sources_of(p: dict, column: str) -> set:
    return {
        source for target, source in hops(p, every=True) if target == column
    }


ASSIGNING = {
    "constant": "r = 1;",
    "expression": "r = k + 1;",
    "several": "r = 1; s = 'a'; t = k;",
    "if blocks": "if k > 0 then do; r = 1; end; else r = 2;",
    "subsetting if": "if k > 0; r = 1;",
}


@pytest.mark.parametrize("body", ASSIGNING.values(), ids=ASSIGNING)
def test_a_copy_that_assigns_carries_the_columns_too(tmp_path, body):
    step = f"data mart.t; set work.a; {body} run;"
    p = parse(tmp_path, {"j.sas": EARLIER + step})

    assert {
        ("mart.t.y", "work.a.y"),
        ("mart.t.val", "work.a.val"),
    } <= hops(p)
    assert flags_about(p, "copies every column of")


@pytest.mark.parametrize(
    "body, carried",
    [
        ("r = 1; drop val;", {"y": "y"}),
        ("r = 1; keep y r;", {"y": "y"}),
        ("r = 1; rename val=v;", {"y": "y", "v": "val"}),
        ("y = 1;", {"val": "val"}),
    ],
    ids=["drop", "keep", "rename", "assigned"],
)
def test_a_copy_that_assigns_follows_its_own_statements(
    tmp_path, body, carried
):
    step = f"data mart.t; set work.a; {body} run;"
    p = parse(tmp_path, {"j.sas": EARLIER + step})

    assert {h for h in hops(p) if h[0].startswith("mart.")} == {
        (f"mart.t.{new}", f"work.a.{old}") for new, old in carried.items()
    }


def test_a_rename_read_in_is_followed_by_a_copy_that_assigns(tmp_path):
    step = "data mart.t; set work.a(rename=(val=v)); r = 1; run;"
    p = parse(tmp_path, {"j.sas": EARLIER + step})

    assert {h for h in hops(p) if h[0].startswith("mart.")} == {
        ("mart.t.y", "work.a.y"),
        ("mart.t.v", "work.a.val"),
    }


@pytest.mark.parametrize(
    "option, kept",
    [
        ("drop=val", {"mart.t.y"}),
        ("keep=y", {"mart.t.y"}),
        # a list that names no column: none is surely there
        ("drop=_numeric_", set()),
    ],
)
def test_a_list_on_the_input_of_a_copy_that_assigns_is_kept(
    tmp_path, option, kept
):
    step = f"data mart.t; set work.a({option}); r = 1; run;"
    p = parse(tmp_path, {"j.sas": EARLIER + step})

    assert {t for t, _ in hops(p) if t.startswith("mart.")} == kept


@pytest.mark.parametrize("outputs", (2, 3))
def test_every_output_copies_the_columns_of_the_unlisted_input(
    tmp_path, outputs
):
    """OUTPUT writes the current observation, which holds what SET read
    unless assigned since (SAS 9.4 OUTPUT statement)."""
    written = "k = 1; output; " * outputs
    step = f"data work.t; set raw.src; a = 1; {written}k = 2; output; run;\n"
    later = "data mart.u; set work.t; keep a b k; run;"
    p = parse(tmp_path, {"j.sas": step + later})

    assert sources_of(p, "mart.u.a") == {"work.t.a"}
    assert sources_of(p, "mart.u.k") == {"work.t.k"}
    assert sources_of(p, "mart.u.b") == {"work.t.b", "raw.src.b"}


def test_a_column_assigned_before_a_later_output_has_both_sources(tmp_path):
    step = (
        "data work.t; set raw.src;\n"
        "  if x > 0 then output; b = y; output; run;\n"
    )
    later = "data mart.u; set work.t; keep b; run;"
    p = parse(tmp_path, {"j.sas": step + later})

    assert sources_of(p, "mart.u.b") == {"work.t.b", "raw.src.b", "raw.src.y"}


def test_outputs_over_two_unlisted_inputs_guess_neither(tmp_path):
    step = "data work.t; set raw.a raw.b; output; k = 2; output; run;\n"
    later = "data mart.u; set work.t; keep v k; run;"
    p = parse(tmp_path, {"j.sas": step + later})

    assert sources_of(p, "mart.u.v") == {"work.t.v"}
    assert any("may come from any of" in g["context"] for g in p["gaps"])


HOLDERS = (
    "data work.a; set raw.a; y = 1; run;\n"
    "data work.b; set raw.b; y = 2; run;\n"
)
TOGETHER = {
    "set": "set work.a work.b;",
    "merge": "merge work.a work.b; by id;",
}
LATER = "data mart.u; set work.t; keep y z; run;"


def gaps_saying(p: dict, words: str) -> list[dict]:
    return [g for g in p["gaps"] if words in g["context"]]


@pytest.mark.parametrize("read", TOGETHER.values(), ids=TOGETHER)
def test_every_input_known_to_hold_a_column_is_its_source(tmp_path, read):
    """SET copies the observations of each data set, and MERGE joins
    them, so each input with the variable gives it values (SAS 9.4)."""
    step = f"data work.t; {read} run;\n"
    later = "data mart.u; set work.t; keep y; run;"
    p = parse(tmp_path, {"j.sas": HOLDERS + step + later})

    assert sources_of(p, "mart.u.y") == {"work.t.y", "work.a.y", "work.b.y"}
    assert not gaps_saying(p, "come from")


@pytest.mark.parametrize("read", TOGETHER.values(), ids=TOGETHER)
def test_the_step_that_reads_them_uses_every_holder(tmp_path, read):
    step = f"data work.t; {read} z = y + 1; run;\n"
    p = parse(tmp_path, {"j.sas": HOLDERS + step + LATER})

    assert sources_of(p, "mart.u.z") == {"work.t.z", "work.a.y", "work.b.y"}


@pytest.mark.parametrize("read", TOGETHER.values(), ids=TOGETHER)
def test_an_input_not_known_to_hold_it_keeps_the_gap(tmp_path, read):
    steps = (
        "data work.a; set raw.a; y = 1; run;\n"
        "data work.b; set raw.b; run;\n"
        f"data work.t; {read} run;\n"
    )
    p = parse(tmp_path, {"j.sas": steps + LATER})

    assert sources_of(p, "mart.u.y") == {"work.t.y", "work.a.y"}
    assert gaps_saying(p, "y may also come from work.b")


def test_a_holder_that_drops_the_column_is_no_source(tmp_path):
    steps = (
        "data work.a; set raw.a; y = 1; run;\n"
        "data work.b(drop=y); set raw.b; y = 2; run;\n"
        "data work.c; set raw.c; y = 3; run;\n"
        "data work.t; set work.a work.b work.c; run;\n"
    )
    p = parse(tmp_path, {"j.sas": steps + LATER})

    assert sources_of(p, "mart.u.y") == {"work.t.y", "work.a.y", "work.c.y"}


def test_proc_sql_keeps_the_first_table_s_column(tmp_path):
    step = (
        "proc sql; create table work.t as\n"
        "  select * from work.a, work.b; quit;\n"
    )
    p = parse(tmp_path, {"j.sas": HOLDERS + step + LATER})

    assert sources_of(p, "mart.u.y") == {"work.t.y", "work.a.y"}


# A name any step reads from the same version of an unlisted input is a
# column of it, so a whole copy carries it (#419).
READER = "data work.r; set {src}; keep p q; run;\n"
COPY = "data mart.b; set {src}; run;\n"
WRITTEN = "data work.t; set raw.src; run;\n"
SOURCES = {"outside": ("", "raw.src"), "work": (WRITTEN, "work.t")}


def into_b(p: dict) -> set:
    return {(t, s) for t, s in hops(p) if t.startswith("mart.b.")}


@pytest.mark.parametrize("order", ["before", "after"])
@pytest.mark.parametrize("source", SOURCES)
def test_a_name_read_from_the_input_is_copied(tmp_path, source, order):
    first, src = SOURCES[source]
    steps = [READER.format(src=src), COPY.format(src=src)]
    if order == "after":
        steps.reverse()
    p = parse(tmp_path, {"j.sas": first + "".join(steps)})

    assert into_b(p) == {
        ("mart.b.p", f"{src}.p"),
        ("mart.b.q", f"{src}.q"),
    }
    assert flags_about(p, "copies every column of")


def test_a_copy_of_the_copy_and_a_query_carry_them(tmp_path):
    sas = (
        READER.format(src="raw.src")
        + "data work.c; set raw.src; run;\n"
        + "data mart.b; set work.c; run;\n"
        + "proc sql; create table mart.s as select * from raw.src; quit;\n"
    )
    p = parse(tmp_path, {"j.sas": sas})

    assert ("mart.b.p", "work.c.p") in hops(p)
    assert ("mart.b.p", "raw.src.p") in hops(p, every=True)
    assert ("mart.s.q", "raw.src.q") in hops(p)


@pytest.mark.parametrize(
    "step, columns",
    [
        ("data mart.b; set raw.src(drop=p); run;", {"q": "q"}),
        ("data mart.b(drop=p); set raw.src; run;", {"q": "q"}),
        ("data mart.b; set raw.src; drop p; run;", {"q": "q"}),
        ("data mart.b(keep=q); set raw.src; run;", {"q": "q"}),
        ("data mart.b; set raw.src(keep=q); run;", {"q": "q"}),
        ("data mart.b; set raw.src(rename=(p=n)); run;", {"n": "p", "q": "q"}),
        ("data mart.b; set raw.src; rename p=n; run;", {"n": "p", "q": "q"}),
        ("data mart.b; set raw.src; p = 1; run;", {"q": "q"}),
    ],
)
def test_the_lists_and_assignments_of_the_copy_hold(tmp_path, step, columns):
    p = parse(tmp_path, {"j.sas": READER.format(src="raw.src") + step})

    assert into_b(p) == {
        (f"mart.b.{new}", f"raw.src.{old}") for new, old in columns.items()
    }


@pytest.mark.parametrize(
    "sas",
    [
        # the input is made again between the reader and the copy
        WRITTEN
        + READER.format(src="work.t")
        + "data work.t; set raw.other; run;\n"
        + COPY.format(src="work.t"),
        # made again after the copy, then read
        COPY.format(src="work.t").join([WRITTEN, ""])
        + "data work.t; set raw.other; run;\n"
        + READER.format(src="work.t"),
        # the other step only makes the name
        "data work.r; set raw.src; p = 1; q = p + 1; run;\n"
        + COPY.format(src="raw.src"),
        # it may come from the other input
        "data work.r; merge raw.src raw.other; x = p; run;\n"
        + COPY.format(src="raw.src"),
        # KEEP of one of two inputs: either may hold it
        "data work.r; set raw.src raw.other; keep p; run;\n"
        + COPY.format(src="raw.src"),
    ],
)
def test_a_name_not_known_in_the_input_is_not_copied(tmp_path, sas):
    p = parse(tmp_path, {"j.sas": sas})

    assert into_b(p) == set()


def test_one_of_two_unlisted_inputs_passes_on_what_it_holds(tmp_path):
    sas = READER.format(src="raw.src")
    sas += "data mart.b; set raw.src raw.other; run;\n"
    p = parse(tmp_path, {"j.sas": sas})

    assert into_b(p) == {
        ("mart.b.p", "raw.src.p"),
        ("mart.b.q", "raw.src.q"),
    }
    assert flags_about(p, "p may also come from raw.other")


@pytest.mark.parametrize(
    "body",
    [
        "y = later; later = 1;",
        "length ch $3; o = ch;",
        "array arr{2} a1 a2; n = a1;",
        "if _n_ = 1 then n = 0; n = n + 1;",
        "y = tot; tot + 1;",
        "y = i; do i = 1 to 3; end;",
        "y = z; call missing(z);",
        "y = kept; retain kept;",
        "y = f; format f 8.;",
        "array t{2}; y = t2;",
        "length a1-a3 8; y = a2;",
        "y = w; select; when (val > 0) w = 1; otherwise; end;",
    ],
)
def test_a_name_the_reader_may_create_is_not_copied(tmp_path, body):
    sas = f"data work.r; set raw.src; {body} run;\n" + COPY.format(
        src="raw.src"
    )
    p = parse(tmp_path, {"j.sas": sas})
    made = {"later", "ch", "a1", "n", "tot", "i", "z", "kept", "f", "t2"}
    made |= {"a2", "w"}

    assert not {t for t, _ in into_b(p)} & {f"mart.b.{n}" for n in made}
    assert flags_about(p, "copies every column of")


@pytest.mark.parametrize(
    "body",
    [
        "y = p;",
        "if p > 0; y = 1;",
        "if p = 1 then y = 1;",
        "keep p;",
        "by p; y = 1;",
        "by p; p = 2;",
        "y = p; label y = 'p = 1';",
    ],
)
def test_a_name_the_reader_cannot_create_is_copied(tmp_path, body):
    sas = f"data work.r; set raw.src; {body} run;\n" + COPY.format(
        src="raw.src"
    )
    p = parse(tmp_path, {"j.sas": sas})

    assert ("mart.b.p", "raw.src.p") in into_b(p)


def test_a_column_proc_sql_takes_from_one_table_is_copied(tmp_path):
    sas = (
        "proc sql; create table work.r as select p from raw.src; quit;\n"
        + COPY.format(src="raw.src")
    )
    p = parse(tmp_path, {"j.sas": sas})

    assert into_b(p) == {("mart.b.p", "raw.src.p")}


@pytest.mark.parametrize(
    "body",
    [
        "y = p; if k then /* c */ p = 1;",
        "y = p; p /* c */ = 1;",
        "y = p; /* it's */ p = 1;",
        "substr(p, 1, 1) = 'A'; y = p;",
        "/* c */ length p 8; y = p;",
    ],
)
def test_a_target_the_text_hides_may_be_created(tmp_path, body):
    sas = f"data work.r; set raw.src; {body} run;\n" + COPY.format(
        src="raw.src"
    )
    p = parse(tmp_path, {"j.sas": sas})

    assert "mart.b.p" not in {t for t, _ in into_b(p)}


@pytest.mark.parametrize("body", ["n = 2;", "if k then n = 2;"])
def test_a_key_renamed_on_input_is_never_copied_by_its_new_name(
    tmp_path, body
):
    sas = (
        f"data work.r; set raw.src(rename=(p=n)); by n; {body} run;\n"
        + COPY.format(src="raw.src")
    )
    p = parse(tmp_path, {"j.sas": sas})

    assert "mart.b.n" not in {t for t, _ in into_b(p)}


def test_a_comment_in_a_by_statement_names_no_column(tmp_path):
    sas = "data work.r; set raw.src; by /* c */ p; run;\n" + COPY.format(
        src="raw.src"
    )
    p = parse(tmp_path, {"j.sas": sas})

    assert into_b(p) == {("mart.b.p", "raw.src.p")}


VISITS = "proc sort data=raw.visits(where=(site>0)) out=b; by pid; run;\n"
PREVIOUS = "retain prev; lag = prev; prev = weight;"


def previous_row(body: str = PREVIOUS, source: str = "set b") -> str:
    return f"data t; {source}; by pid; {body} run;\n"


def into_t(tmp_path, program: str, column: str) -> set:
    p = parse(tmp_path, {"j.sas": program})
    return sources_of(p, f"work.t.{column}")


def through(column: str, *tables: str) -> set:
    return {f"{t}.{column}" for t in ("raw.visits", "work.b", *tables)}


def test_a_retaining_step_carries_an_earlier_column(tmp_path):
    program = VISITS + previous_row()

    assert into_t(tmp_path, program, "site") == through("site")


@pytest.mark.parametrize("column", ["site", "arm"])
def test_a_retaining_step_carries_what_a_later_step_names(tmp_path, column):
    later = f"data u; set t; keep {column}; run;"
    p = parse(tmp_path, {"j.sas": VISITS + previous_row() + later})

    assert sources_of(p, f"work.u.{column}") == through(column, "work.t")


@pytest.mark.parametrize(
    "step",
    [
        previous_row(source="set b(drop=site)"),
        previous_row(source="set b(keep=pid weight)"),
        previous_row(PREVIOUS + " drop site;"),
        previous_row(PREVIOUS + " keep pid lag;"),
        previous_row(PREVIOUS + " site = 1;"),
    ],
)
def test_a_column_the_retaining_step_leaves_out_or_makes(tmp_path, step):
    assert not into_t(tmp_path, VISITS + step, "site")


def test_the_retained_column_is_not_taken_from_the_input(tmp_path):
    first = VISITS.replace("site>0", "prev>0")

    assert "work.b.prev" not in into_t(
        tmp_path, first + previous_row(), "prev"
    )


def test_a_listed_input_without_the_column_gives_none(tmp_path):
    listed = "data c; input pid weight; datalines;\n1 2\n;\nrun;\n"
    program = VISITS + listed + previous_row(source="set c")

    assert not into_t(tmp_path, program, "site")


def test_an_input_nothing_proves_to_have_the_column(tmp_path):
    program = VISITS + previous_row(source="set b raw.other")

    assert not into_t(tmp_path, program, "site")


# A name read from a copy of an unlisted input is a column of the input,
# so every other copy of the input has it (#450).
FARES = "data out.fares; set work.copy; total = fare + tip; run;\n"
ALL = "data out.all; set r.trips; run;\n"


def into_all(p: dict) -> set:
    return {(t, s) for t, s in hops(p) if t.startswith("out.all.")}


@pytest.mark.parametrize(
    "copy",
    [
        "data work.copy; set r.trips; run;\n",
        "proc sort data=r.trips out=work.copy; by zone; run;\n",
        "data work.one; set r.trips; run;\n"
        "data work.copy; set work.one; run;\n",
        "proc sql; create table work.copy as\n"
        "  select * from r.trips; quit;\n",
    ],
)
def test_a_name_read_through_a_copy_reaches_a_second_copy(tmp_path, copy):
    p = parse(tmp_path, {"j.sas": copy + FARES + ALL})

    assert {
        ("out.all.fare", "r.trips.fare"),
        ("out.all.tip", "r.trips.tip"),
    } <= into_all(p)


def test_it_is_known_by_its_old_name_in_the_input(tmp_path):
    copy = "data work.copy; set r.trips(rename=(price=fare)); run;\n"
    p = parse(tmp_path, {"j.sas": copy + FARES + ALL})

    assert ("out.all.price", "r.trips.price") in into_all(p)
    assert ("out.all.fare", "r.trips.fare") not in into_all(p)


@pytest.mark.parametrize(
    "copy",
    [
        # the copy may make the name itself
        "data work.copy; set r.trips; fare = 1; tip = 2; run;\n",
        "data work.copy; set r.trips; array a{*} fare tip; run;\n",
        "data work.copy; set r.trips; length fare tip 8; run;\n",
        # it may come from the other input
        "data work.copy; merge r.trips r.zones; by zone; run;\n",
        "data work.other; set raw.src; fare = 1; tip = 2; run;\n"
        "data work.copy; set r.trips work.other; run;\n",
        # the copy is not of this version of the input
        "data work.copy; set r.zones; run;\n",
    ],
)
def test_a_name_the_copy_may_not_take_from_the_input(tmp_path, copy):
    p = parse(tmp_path, {"j.sas": copy + FARES + ALL})

    assert not {t for t, _ in into_all(p)} & {"out.all.fare", "out.all.tip"}
