"""A `/* */` comment in a `%let` value is no word of the list it holds."""

import pytest

from tests.test_parser.conftest import column_sources

STOCK = "data work.stock; input apples pears plums figs; datalines;\n" + (
    "1 2 3 4\n;\n"
)
SPLIT = (
    "%macro split;\n"
    "  %do j = 1 %to %sysfunc(countw(&fruit,-));\n"
    "    %let one = %scan(&fruit,&j,-);\n"
    "    data work.part&j; set work.stock; keep &one; run;\n"
    "  %end;\n"
    "%mend;\n"
    "%split\n"
)


def _two_parts(parsed: dict) -> None:
    for target, column in [("WORK.PART1", "apples"), ("WORK.PART2", "pears")]:
        found = column_sources(parsed, target, column.upper())
        assert f"WORK.STOCK.{column.upper()}" in found
        assert {s.rsplit(".")[-1] for s in found} == {column.upper()}
    names = {t["name"].upper() for t in parsed["tables"]}
    assert {n for n in names if n.startswith("PART")} == {"PART1", "PART2"}


@pytest.mark.parametrize(
    "value",
    [
        "/* sold by weight */\n    apples - /* plums - figs - */\n"
        "    pears - ",
        "apples /* plums - figs */ - pears",
        "apples - /* plums\n - figs */\r\n pears",
        "/* a */ APPLES - PEARS /* b - c */",
    ],
)
def test_a_comment_in_a_let_value_is_no_word(parse_jobs, value):
    parsed = parse_jobs({"JOB_A": f"{STOCK}%let fruit = {value};\n{SPLIT}"})
    _two_parts(parsed)
    assert not parsed["gaps"]


def test_a_comment_in_a_let_inside_a_macro_is_no_word(parse_jobs):
    code = (
        f"{STOCK}%macro set(kind);\n"
        "  %global fruit;\n"
        "  %if &kind = a %then %let fruit = apples /* - figs */ - pears;\n"
        "%mend;\n"
        f"%set(a)\n{SPLIT}"
    )
    _two_parts(parse_jobs({"JOB_A": code}))


def test_a_comment_mark_in_a_quoted_text_is_kept(parse_jobs):
    code = (
        f"{STOCK}%let note = '/* apples */';\n"
        "data work.out; set work.stock; label = &note; run;\n"
    )
    parsed = parse_jobs({"JOB_A": code})
    assert column_sources(parsed, "WORK.OUT", "LABEL") == set()
    assert not parsed["gaps"]


@pytest.mark.parametrize(
    "comment",
    ["/* it's */", '/* "x &plums - %figs */', "/* plums; figs */"],
)
def test_a_comment_with_any_text_is_no_part_of_the_value(parse_jobs, comment):
    code = f"{STOCK}%let fruit = apples - {comment} pears;\n{SPLIT}"
    parsed = parse_jobs({"JOB_A": code})
    _two_parts(parsed)
    assert not parsed["gaps"]


KEEP = "data work.out; set work.stock; keep &k; run;\n"
LET_K = "%let k=apples;\n"
PATH = "%let p=/data/*.csv;\n"


@pytest.mark.parametrize(
    "code",
    [
        PATH + LET_K + KEEP,
        PATH + LET_K + KEEP + "/* c */\n",
        "%let p=/data/*.csv; " + LET_K + KEEP,
        f"%macro m;\n{PATH}{LET_K}{KEEP}%mend;\n%m\n",
        "%let v=apples /* x ;\n" + LET_K + KEEP,
        f"%macro m;\n%put a/*b;\n%let k=apples; /* c */\n{KEEP}%mend;\n%m\n",
        PATH + 'title "x";\n' + LET_K + KEEP,
        LET_K + KEEP.replace("keep", "%let v=a/*b;\nkeep"),
    ],
)
def test_a_comment_left_open_in_a_macro_value_leaves_a_gap(parse_jobs, code):
    """SAS may not run what follows: what is drawn is said to be in doubt."""
    parsed = parse_jobs({"JOB_A": STOCK + code})
    assert "WORK.STOCK.APPLES" in column_sources(parsed, "WORK.OUT", "APPLES")
    assert any("/*" in gap["context"] for gap in parsed["gaps"])


@pytest.mark.parametrize("value", ['"a/*b"', "'a/*b'", '%str("a/*b")'])
def test_a_comment_mark_in_quotes_leaves_no_gap(parse_jobs, value):
    code = f"{STOCK}%let v={value};\n{LET_K}{KEEP}"
    parsed = parse_jobs({"JOB_A": code})
    assert column_sources(parsed, "WORK.OUT", "APPLES")
    assert not parsed["gaps"]


PUT_PATH = "%put reading /in/*.csv;\n"
NEXT = "data work.next; set work.stock; run;\n"


@pytest.mark.parametrize("opener", [PUT_PATH, PATH])
def test_a_path_closed_by_a_later_comment_end_leaves_a_gap(parse_jobs, opener):
    """The steps between are a comment to SAS, and that is said."""
    code = STOCK + LET_K + opener + KEEP + "/* c */\n" + NEXT
    parsed = parse_jobs({"JOB_A": code})
    assert column_sources(parsed, "WORK.NEXT", "APPLES")
    assert any("/*" in gap["context"] for gap in parsed["gaps"])


@pytest.mark.parametrize(
    "closer", ['filename f "/data/*/x.csv";\n', "title 'a*/b';\n"]
)
def test_a_comment_end_in_a_quote_leaves_a_gap(parse_jobs, closer):
    """No step is left after it, and the loss is still said."""
    code = STOCK + LET_K + PUT_PATH + KEEP + closer + NEXT
    parsed = parse_jobs({"JOB_A": code})
    assert any("/*" in gap["context"] for gap in parsed["gaps"])
