"""A variable called `end`, as the control table of a format has one, is no
`end` statement."""

import pytest

from tests.test_parser.test_small_di_forms import job
from tests.test_parser.test_user_program_lineage import hops, parse

BODIES = {
    "alone": "start = low; end = high; label = zone;",
    "in a block": (
        "if low then do; start = low; end = high; label = zone; end;"
    ),
    "in a select": (
        "select (zone); when ('A') do; start = low; end = high;\n"
        "  label = zone; end; otherwise; end;"
    ),
    "by a condition": (
        "start = low; if zone = 'A' then end = high; label = zone;"
    ),
}


@pytest.mark.parametrize("wrap", [str, job], ids=["by hand", "etl tool"])
@pytest.mark.parametrize("body", BODIES.values(), ids=BODIES)
def test_a_variable_called_end_is_traced(tmp_path, body, wrap):
    step = (
        "data mart.fares; set stage.bands(keep=low high zone);\n"
        f"  {body}\n  keep start end label;\nrun;\n"
    )

    found = parse(tmp_path, {"j.sas": wrap(step)})

    assert {
        ("mart.fares.start", "stage.bands.low"),
        ("mart.fares.end", "stage.bands.high"),
        ("mart.fares.label", "stage.bands.zone"),
    } <= set(hops(found))
    assert found["gaps"] == []
