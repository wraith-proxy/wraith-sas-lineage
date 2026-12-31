"""The macro values at each step of a program are read on from the place
last reached, so the cost of a program grows with its length, not with the
square of it. The values are those a reading of the whole would give."""

import pytest

from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.macro_text import Replay, replay


def program(steps: int) -> list[str]:
    return [
        f"/* step {i}; */\n%let t{i} = tab{i};\n"
        f"data work.&t{i}; set work.src; x = 'a;b'; run;\n"
        for i in range(steps)
    ]


def characters_read(steps: int) -> int:
    """What the macro reading of a program of `steps` steps goes over,
    asked for the values at each step as the builder asks."""
    blocks = program(steps)
    code = "".join(blocks)
    resolver = LogResolver(None)
    resolver.load_code_macros(code)
    at = 0
    for i, block in enumerate(blocks):
        resolver.enter(code[:at], block)
        assert resolver.value_here(f"t{i}") == f"tab{i}"
        at += len(block)
    return resolver.reading.read


def test_the_cost_grows_in_line_with_the_number_of_steps():
    # four times the steps: about four times the work, not sixteen
    assert characters_read(160) < 6 * characters_read(40)


def reading_of(code: str, value_of=lambda name: None):
    """The values a kept reading gives at each prefix of `code` asked for."""
    reading = Replay()
    return lambda end: reading(code[: code.index(end)], value_of, {})[0]


def test_a_mend_further_down_takes_back_what_was_read_as_running():
    code = "%macro never;\n%let a = 1;\nx = 1;\n%mend;\n%let b = 2;\n|"
    at = reading_of(code)
    # inside the macro the reader is in it; after it, nothing called it
    assert at("x = 1") == {"A": "1"}
    assert at("|") == {"B": "2"}


def test_a_value_from_outside_that_changes_is_read_again():
    outside = {"E": "1"}
    reading = Replay()
    code = "%if &e = 1 %then %let a = yes;\ndata x; run;\n"
    assert reading(code, outside.get, {})[0] == {"A": "yes"}
    outside["E"] = "0"
    assert reading(code + "y = 1;\n", outside.get, {})[0] == {}


def test_a_semicolon_in_a_comment_or_string_ends_no_statement():
    code = "%let a = 1;\n/* x; %let a = 2; | */\ny = 'z; %let a = 3; ^';\n"
    at = reading_of(code + "%let b = &a;\n$")
    # asked for inside the comment and inside the string first
    at("|")
    at("^")
    assert at("$") == {"A": "1", "B": "1"}


def test_an_earlier_place_still_reads_as_it_did():
    code = "%let a = 1;\n|data x; run;\n%let a = 2;\n$"
    at = reading_of(code)
    assert at("$") == {"A": "2"}
    assert at("|") == {"A": "1"}
    assert at("$") == {"A": "2"}


@pytest.mark.parametrize(
    "code, first",
    [
        ("%macro m(sep=;)%let a = 1;\n", ")"),
        ("%macro m(sep=;\n%mend;\n%let a = 1;\nx = f(1);\n", "%let"),
    ],
)
def test_a_semicolon_in_an_open_macro_header_ends_nothing(code, first):
    at = reading_of(code + "$")
    at(first)
    assert at("$") == Replay()(code, lambda name: None, {})[0]


def test_a_let_of_a_built_name_may_set_any_name():
    code = "%let old=a; %let o&sfx=b;"

    assert replay(code, {}.get, {}, ["OLD"])["OLD"] is None


@pytest.mark.parametrize(
    "statement, kept",
    [("%let cnt_&sfx=b;", "a"), ("%let &s;", None)],
)
def test_a_let_of_a_built_name_sets_only_a_name_that_fits(statement, kept):
    code = f"%let old=a; {statement}"

    assert replay(code, {}.get, {}, ["OLD"])["OLD"] == kept
