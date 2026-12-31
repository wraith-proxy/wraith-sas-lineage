"""`_char_` is another spelling of `_character_` (#316)."""

import pytest

from tests.test_parser.test_gaps_cli import gaps, parse  # noqa: F401

_READ = "data work.a; infile '/f'; input id name $ amt; run;\n"


@pytest.mark.parametrize(
    "step",
    [
        "proc transpose data=work.a out=work.t; by id; var {}; run;",
        "proc means data=work.a noprint; class {}; var amt;\n"
        "  output out=work.t sum=s; run;",
    ],
)
def test_char_is_read_as_character_is(parse, step):  # noqa: F811
    def reasons(word):
        found = gaps(parse({"a": _READ + step.format(word)}))
        return {
            where.replace(word.upper(), "?"): [r for r, *_ in said]
            for where, said in found.items()
        }

    assert reasons("_char_") == reasons("_character_")
