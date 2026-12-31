"""`%RETURN` and `%GOTO` skip code: what is skipped sets no value."""

import pytest

from sas_lineage.translator.macros import expand

_STEP = "data out.tgt; set &raw; y = val; keep y; run;"
_LET = "%let raw = out.src;\n"


def _text(source):
    return expand(source, for_columns=True).text


@pytest.mark.parametrize(
    "leave",
    [
        "%return;",
        "%if 1 %then %return;",
        "%do i=1 %to 2; %return; %end;",
    ],
)
def test_nothing_after_a_return_is_run(leave):
    source = (
        f"{_LET}%macro m; {leave} %let raw = out.other; %mend;\n%m;\n{_STEP}"
    )
    assert "set out.src;" in _text(source)


def test_nothing_a_goto_passes_is_run():
    source = (
        f"{_LET}%macro m; %goto done; %let raw = out.other; "
        f"%done: %mend;\n%m;\n{_STEP}"
    )
    assert "set out.src;" in _text(source)


def test_the_text_before_a_return_stands():
    source = f"{_LET}%macro m; {_STEP} %return; %mend;\n%m;\n"
    assert "set out.src;" in _text(source)


@pytest.mark.parametrize(
    "jump",
    [
        "%if &sysparm = 1 %then %return;",
        "%if &sysparm = 1 %then %goto done;",
    ],
)
def test_a_value_set_after_a_jump_in_doubt_is_not_known(jump):
    source = (
        f"{_LET}%macro m; {jump} %let raw = out.other; "
        f"%done: %mend;\n%m;\n{_STEP}"
    )
    text = _text(source)
    assert "set out.other;" not in text
    assert "set &raw;" in text
