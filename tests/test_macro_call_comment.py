"""A comment in a macro call changes no value."""

import pytest

from sas_lineage.translator.macros import expand

_MACRO = """%macro m(type=, f=);
  data out.tgt; set out.&f; y = &type; keep y; run;
%mend;
"""


@pytest.mark.parametrize(
    "call",
    [
        "%m(/* note */ f = src, type=a)",
        "%m(type=a, /* note */ f = src)",
        "%m(type=a, f /* note */ = src)",
        "%m(type=a /* one, two */, f=src)",
        "%m(type=a, /* isn't ) */ f=src)",
        "%m(type=a, f=src\n  /* note */\n)",
    ],
)
def test_a_comment_in_a_call_changes_no_value(call):
    text = expand(f"{_MACRO}{call};\n", for_columns=True).text
    assert "set out.src;" in text
    assert "y = a;" in text


def test_a_comment_mark_in_a_string_is_part_of_the_value():
    code = f'{_MACRO}%m(type="/* kept */", f=src);\n'
    assert 'y = "/* kept */";' in expand(code, for_columns=True).text


def test_a_comment_in_the_parameter_list_loses_no_parameter():
    code = (
        "%macro m(type=, /* a, b */ f=);\n"
        "  data out.tgt; set out.&f; run;\n%mend;\n%m(f=src);\n"
    )
    assert "set out.src;" in expand(code, for_columns=True).text
