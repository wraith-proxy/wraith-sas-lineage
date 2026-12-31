"""An old `%let` value is not used once `into :` has refilled the variable."""

import pytest

from sas_lineage.translator.macros import expand


@pytest.mark.parametrize(
    "into",
    [
        "select max(x) into :col from src.t;",
        "select max(x), min(y) into :col, :d from src.t;",
        "select x into :col separated by ' ' from src.t;",
    ],
)
def test_an_old_let_value_is_not_used_after_into(into):
    worked = expand(
        f"%let col = amt;\nproc sql; {into} quit;\n"
        "data mart.x; set src.one; z = &col; run;\n"
    )
    assert "z = &col;" in worked.text
