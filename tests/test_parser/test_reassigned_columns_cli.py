"""A column the step has already set stands for what it was set from."""

import pytest

from tests.test_parser.test_condition_sources_cli import _into_z

SET = "set src.t(keep=amt c x y)"


@pytest.mark.parametrize("reader", ["di", "hand"])
@pytest.mark.parametrize(
    ("body", "sources"),
    [
        (
            "if x then amt = 0; else amt = amt * 2; z = amt;",
            ["AMT", "X"],
        ),
        ("amt = c; z = amt;", ["C"]),
        ("amt = c; amt = amt + 1; z = amt;", ["C"]),
        ("if x then amt = c; z = amt;", ["AMT", "C", "X"]),
        ("if x then amt = c; else z = amt;", ["AMT", "X"]),
        ("amt = c; if amt > 0 then z = y;", ["C", "Y"]),
        ("amt + c; z = amt;", ["AMT", "C"]),
        ("if amt > 0 then amt = c; z = amt;", ["AMT", "C"]),
    ],
)
def test_a_read_of_an_input_column_the_step_set(
    tmp_path, reader, body, sources
):
    assert _into_z(tmp_path, reader, body, SET) == sources
