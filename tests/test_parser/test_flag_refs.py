import pytest

from sas_lineage.flag_refs import (
    FlagReason,
    ParsedRef,
    StepRef,
    column_ref,
    edge_ref,
    flow_ref,
    job_ref,
    parse_ref,
    step_ref,
    table_ref,
)
from sas_lineage.models import UnmappableReason


def test_every_ref_kind_round_trips():
    cases = [
        (column_ref("col_abc"), ParsedRef("column", "col_abc")),
        (table_ref("tbl_abc"), ParsedRef("table", "tbl_abc")),
        (job_ref("job_abc"), ParsedRef("job", "job_abc")),
        (flow_ref("FLOW 1"), ParsedRef("flow", "FLOW 1")),
        (edge_ref("hop_abc"), ParsedRef("edge", "hop_abc")),
    ]
    for ref, expected in cases:
        assert parse_ref(ref) == expected


def test_literal_formats():
    assert column_ref("col_a") == "column:col_a"
    assert step_ref(StepRef("job_a", position=3)) == "step:job_a#3"
    assert step_ref(StepRef("job_a", meta_id="A5.B1")) == "step:job_a@A5.B1"


def test_step_refs_round_trip_and_never_alias():
    code = StepRef("job_a", position=3)
    meta = StepRef("job_a", meta_id="3")
    assert parse_ref(step_ref(code)) == ParsedRef("step", "job_a#3", code)
    assert parse_ref(step_ref(meta)) == ParsedRef("step", "job_a@3", meta)
    assert step_ref(code) != step_ref(meta)


def test_id_may_contain_colons_split_is_on_first():
    assert parse_ref("flow:a:b") == ParsedRef("flow", "a:b")


@pytest.mark.parametrize("bad", ["job_abc", "nope:x", "column:", ""])
def test_malformed_refs_raise(bad):
    with pytest.raises(ValueError):
        parse_ref(bad)


def test_step_ref_needs_exactly_one_locator():
    with pytest.raises(ValueError):
        StepRef("job_a")
    with pytest.raises(ValueError):
        StepRef("job_a", position=1, meta_id="x")


def test_flag_reason_is_superset_of_unmappable():
    assert {r.value for r in UnmappableReason} <= {r.value for r in FlagReason}
    assert "source_stale" in {r.value for r in FlagReason}
