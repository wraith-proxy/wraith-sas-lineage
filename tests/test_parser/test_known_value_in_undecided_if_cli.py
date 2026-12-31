"""A value the branch of an undecided %if cannot change is filled into it
(#430)."""

import pytest

from .test_macro_known_values_cli import _hops, _parse


def _job(branch: str, call: str = "%make(north);") -> str:
    return (
        "%macro make(area);\n%if &again = Y %then %do;\n"
        f"{branch}\n%end;\n%mend;\n{call}\n"
    )


STEP = "data mart.rand_&area.; set work.seed; keep key_a; run;"


@pytest.mark.parametrize(
    ("branch", "table"),
    [
        (STEP, "MART.RAND_NORTH"),
        ("data mart.&area; set work.seed; keep key_a; run;", "MART.NORTH"),
        # a comment's apostrophe quotes nothing
        ("/* the owner's table */\n" + STEP, "MART.RAND_NORTH"),
    ],
)
def test_the_value_is_filled_in(tmp_path, branch, table):
    doc, _ = _parse(tmp_path, _job(branch))
    assert ("WORK.SEED.KEY_A", f"{table}.KEY_A") in _hops(doc)
    assert doc["flags"], "the condition is still told"


@pytest.mark.parametrize(
    "branch",
    [
        "%let area = south;\n" + STEP,
        "data _null_; call symputx('area', 'south'); run;\n" + STEP,
        # any macro call may set it
        "%elsewhere;\n" + STEP,
    ],
)
def test_a_value_the_branch_may_change_is_not(tmp_path, branch):
    doc, _ = _parse(tmp_path, _job(branch))
    assert not {t["name"].lower() for t in doc["tables"]} & {
        "rand_north",
        "rand_south",
    }


def test_single_quotes_keep_the_reference(tmp_path):
    step = "data mart.x; set work.seed; z = '&area'; keep z; run;"
    doc, written = _parse(tmp_path, _job(step))
    assert "z = '&area'" in written and "z = 'north'" not in written


def test_a_name_made_local_in_the_branch_is_not_filled_in(tmp_path):
    # SAS makes an empty local `area`, so the table is not `rand_north`
    job = (
        "%let area = north;\n%macro make(n);\n%if &again = Y %then %do;\n"
        f"%local &n;\n{STEP}\n%end;\n%mend;\n%make(area);\n"
    )
    doc, _ = _parse(tmp_path, job)
    assert "rand_north" not in {t["name"].lower() for t in doc["tables"]}


@pytest.mark.parametrize(
    "before",
    ['title "it\'s";', "* the owner's table;"],
    ids=["double quotes", "comment statement"],
)
def test_an_apostrophe_that_quotes_nothing(tmp_path, before):
    branch = f"{before}\n{STEP}\ndata mart.x; z = 'a'; run;"
    doc, _ = _parse(tmp_path, _job(branch))
    assert ("WORK.SEED.KEY_A", "MART.RAND_NORTH.KEY_A") in _hops(doc)
