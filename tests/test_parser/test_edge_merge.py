"""Edge merge: pure reconciliation of code edges against log edges."""

import pytest

from sas_lineage.flag_refs import (
    StepRef,
    column_ref,
    edge_ref,
    step_ref,
)
from sas_lineage.ids import hop_id, lineage_chain_id
from sas_lineage.models import (
    Evidence,
    FlagReason,
    LineageChain,
    StepType,
    UnmappableReason,
)
from sas_lineage.parser.edge_merge import (
    CustomUse,
    fold_flags,
    merge_log_edges,
    merge_metadata_edges,
    reconcile_declared_edges,
    stitch_chains,
)


def _edge(job: str, mart: str = "m", src: str = "s") -> LineageChain:
    return LineageChain(
        id=f"{job}-{mart}-{src}",
        mart_column_id=mart,
        source_column_id=src,
        chain_order=1,
        job_id=job,
        step_name="DATA_1",
        step_type=StepType.DATA,
        transformation_logic="x = y",
        evidence=Evidence.PARSED_SQL,
    )


def test_log_edge_in_job_a_never_confirms_job_b_edge():
    code = [_edge("A"), _edge("B")]

    merged, flags = merge_log_edges(code, [_edge("A")])

    by_job = {e.job_id: (e.evidence, e.confirmed_by) for e in merged}
    assert by_job == {
        "A": (Evidence.PARSED_SQL, {Evidence.LOG_CONFIRMED}),
        "B": (Evidence.PARSED_SQL, set()),
    }
    assert flags == []


def test_log_only_edge_is_added_and_flagged():
    merged, flags = merge_log_edges([_edge("A")], [_edge("A", src="t")])

    assert {(e.source_column_id, e.evidence) for e in merged} == {
        ("s", Evidence.PARSED_SQL),
        ("t", Evidence.LOG_CONFIRMED),
    }
    assert [f.reason for f in flags] == [
        UnmappableReason.HAND_WRITTEN_CODE,
        FlagReason.LOG_ONLY_PROVENANCE,
    ]


def _hop(job: str, mart: str, src: str) -> LineageChain:
    return _edge(job, mart=mart, src=src)


def test_hop_id_is_minted_from_the_merge_key():
    a, b = _edge("A"), _edge("B")
    merged, _ = merge_log_edges([a, b], [])
    assert a.hop_id.startswith("hop_")
    assert a.hop_id != b.hop_id
    assert a.hop_id == hop_id("A", "m", "s")
    assert merged == [a, b]


def test_log_only_flag_points_at_the_hop_id():
    merged, flags = merge_log_edges([_edge("A")], [_edge("A", src="t")])
    log_only = next(e for e in merged if e.source_column_id == "t")
    assert flags[0].ref_id == edge_ref(log_only.hop_id)


def test_stitch_walks_work_columns_and_stops_at_persistent_ones():
    # P.src -> W.mid -> P.out (one job); P.out -> Q.next (another job)
    edges = [
        _hop("A", "W.mid", "P.src"),
        _hop("A", "P.out", "W.mid"),
        _hop("B", "Q.next", "P.out"),
    ]
    merge_log_edges(edges, [])
    rows, _ = stitch_chains(edges, intermediate={"W.mid"})

    by_job = {
        (r.job_id, r.mart_column_id, r.source_column_id, r.chain_order)
        for r in rows
    }
    assert by_job == {
        ("A", "P.out", "W.mid", 1),
        ("A", "P.out", "P.src", 2),
        ("B", "Q.next", "P.out", 1),
    }


def test_stitched_rows_carry_hop_id_and_job_scoped_ids():
    edges = [_hop("A", "P.out", "P.src"), _hop("B", "P.out", "P.src")]
    merge_log_edges(edges, [])
    rows, _ = stitch_chains(edges, intermediate=set())

    assert len({r.id for r in rows}) == 2
    assert {r.hop_id for r in rows} == {e.hop_id for e in edges}
    assert all(r.id == lineage_chain_id(r.hop_id, "P.out", 1) for r in rows)


def _declared(logic: str) -> LineageChain:
    e = _edge("A")
    e.evidence = Evidence.METADATA_MACRO
    e.transformation_logic = logic
    return e


def _coded(logic: str) -> LineageChain:
    e = _edge("A")
    e.transformation_logic = logic
    return e


def test_declared_and_coded_edge_for_one_hop_collapse_when_they_agree():
    merged, flags = reconcile_declared_edges(
        [_declared("upcase(X)"), _coded("upcase( X )")]
    )

    assert [(e.evidence, e.confirmed_by) for e in merged] == [
        (Evidence.METADATA_MACRO, {Evidence.PARSED_SQL})
    ]
    assert flags == []


def test_declared_and_coded_edge_that_differ_are_flagged_on_the_hop():
    merged, flags = reconcile_declared_edges(
        [_declared("upcase(X)"), _coded("lowcase(X)")]
    )

    assert [e.transformation_logic for e in merged] == ["upcase(X)"]
    assert [(f.reason, f.ref_id) for f in flags] == [
        (
            FlagReason.STEP_DISAGREEMENT,
            edge_ref(hop_id("A", "m", "s")),
        )
    ]
    assert "lowcase(X)" in flags[0].snippet


def test_coded_edges_without_a_declared_twin_are_untouched():
    merged, flags = reconcile_declared_edges([_coded("a"), _coded("b")])

    assert len(merged) == 2
    assert flags == []


def _meta(
    job: str = "A",
    mart: str = "m",
    src: str = "s",
    transform: str | None = "Extract",
    logic: str = "x = y",
    step: str = "Step one",
) -> LineageChain:
    e = _edge(job, mart=mart, src=src)
    e.evidence = Evidence.METADATA_QUERY
    e.transform_type = transform
    e.transformation_logic = logic
    e.step_name = step
    return e


def test_standard_transform_makes_metadata_primary_and_code_confirms():
    code = _edge("A")
    code.transform_type = "Extract"

    merged, flags = merge_metadata_edges([code], [_meta()])

    assert [(e.evidence, e.confirmed_by) for e in merged] == [
        (Evidence.METADATA_QUERY, {Evidence.PARSED_SQL})
    ]
    assert merged[0].step_name == "Step one"
    assert flags == []


def test_log_confirmation_survives_the_metadata_merge():
    code = _edge("A")
    merge_log_edges([code], [_edge("A")])

    merged, _ = merge_metadata_edges([code], [_meta()])

    assert merged[0].confirmed_by == {
        Evidence.PARSED_SQL,
        Evidence.LOG_CONFIRMED,
    }


def test_edge_without_transform_defers_to_a_standard_metadata_edge():
    code = _edge("A")
    code.transformation_logic = "t1.x"

    merged, flags = merge_metadata_edges([code], [_meta(logic="X")])

    assert merged[0].evidence == Evidence.METADATA_QUERY
    assert merged[0].confirmed_by == {Evidence.PARSED_SQL}
    assert flags == []


def test_custom_transform_makes_code_primary_and_metadata_a_check():
    code = _edge("A")

    merged, flags = merge_metadata_edges(
        [code], [_meta(transform="User Written")]
    )

    assert [(e.evidence, e.confirmed_by) for e in merged] == [
        (Evidence.PARSED_SQL, {Evidence.METADATA_QUERY})
    ]
    assert flags == []


def test_disagreeing_standard_edge_is_flagged_once_on_the_hop():
    code = _edge("A")
    code.transform_type = "Extract"
    code.transformation_logic = "upcase(x)"

    merged, flags = merge_metadata_edges([code], [_meta(logic="lowcase(x)")])

    assert merged[0].evidence == Evidence.METADATA_QUERY
    assert merged[0].confirmed_by == set()
    assert [(f.reason, f.ref_id) for f in flags] == [
        (FlagReason.STEP_DISAGREEMENT, edge_ref(hop_id("A", "m", "s")))
    ]
    assert "parsed_sql" in flags[0].context
    assert "DATA_1" in flags[0].context


def test_disagreeing_log_edge_is_flagged_not_confirmed():
    code = _edge("A")
    log = _edge("A")
    log.transformation_logic = "other"

    merged, flags = merge_log_edges([code], [log])

    assert merged[0].confirmed_by == set()
    assert [f.reason for f in flags] == [FlagReason.STEP_DISAGREEMENT]


def test_metadata_only_hop_is_added_untouched():
    merged, flags = merge_metadata_edges([_edge("A")], [_meta(src="t")])

    assert {(e.source_column_id, e.evidence) for e in merged} == {
        ("s", Evidence.PARSED_SQL),
        ("t", Evidence.METADATA_QUERY),
    }
    assert flags == []


def test_hop_id_adds_the_writing_step_only_for_multi_writer_targets():
    first, second = _edge("A"), _edge("A")
    second.step_name = "DATA_2"
    single = _edge("A", mart="n")
    merge_log_edges([first, second, single], [])

    assert first.hop_id == hop_id("A", "m", "s", 0)
    assert second.hop_id == hop_id("A", "m", "s", 1)
    assert single.hop_id == hop_id("A", "n", "s")


def test_multi_writer_steps_pair_by_write_order_across_sources():
    c1, c2 = _edge("A"), _edge("A")
    c2.step_name = "DATA_2"
    c2.transformation_logic = "z"
    m1 = _meta(step="First", transform="Extract")
    m2 = _meta(step="Second", transform="Extract", logic="z")

    merged, flags = merge_metadata_edges([c1, c2], [m1, m2])

    assert [(e.step_name, e.confirmed_by) for e in merged] == [
        ("First", {Evidence.PARSED_SQL}),
        ("Second", {Evidence.PARSED_SQL}),
    ]
    assert flags == []


def test_writer_count_difference_is_a_step_count_mismatch_on_the_job():
    c1 = _edge("A")
    m1 = _meta(step="First")
    m2 = _meta(step="Second", src="t")
    m3 = _meta(step="Second")

    _, flags = merge_metadata_edges([c1], [m1, m2, m3])

    mismatch = [f for f in flags if f.reason == FlagReason.STEP_COUNT_MISMATCH]
    assert [f.ref_id for f in mismatch] == [column_ref("m")]


def test_custom_transform_with_no_code_edge_is_unmapped():
    use = CustomUse("A", StepRef("A", meta_id="BZ1"), {"m"})

    _, flags = merge_metadata_edges([_edge("A", mart="other")], [], [use])

    assert [(f.reason, f.ref_id) for f in flags] == [
        (
            FlagReason.CUSTOM_TRANSFORM_UNMAPPED,
            step_ref(StepRef("A", meta_id="BZ1")),
        )
    ]


def test_custom_transform_with_a_code_edge_on_its_target_is_mapped():
    use = CustomUse("A", StepRef("A", meta_id="BZ1"), {"m"})

    _, flags = merge_metadata_edges([_edge("A")], [], [use])

    assert flags == []


def test_a_trail_ends_at_the_last_temporary_column_nothing_persists():
    # W.a -> W.b, and nothing persists W.b
    edges = [
        _hop("A", "W.a", "P.src"),
        _hop("A", "W.b", "W.a"),
        _hop("A", "P.out", "P.src"),
    ]
    merge_log_edges(edges, [])

    rows, flags = stitch_chains(edges, intermediate={"W.a", "W.b"})

    assert sorted(
        (r.mart_column_id, r.chain_order, r.source_column_id) for r in rows
    ) == [
        ("P.out", 1, "P.src"),
        ("W.b", 1, "W.a"),
        ("W.b", 2, "P.src"),
    ]
    assert flags == []


def test_temporary_columns_that_feed_each_other_still_give_their_hops():
    edges = [_hop("A", "W.a", "W.b"), _hop("A", "W.b", "W.a")]
    merge_log_edges(edges, [])

    rows, _ = stitch_chains(edges, intermediate={"W.a", "W.b"})

    assert {r.hop_id for r in rows} == {e.hop_id for e in edges}


def test_untyped_code_edge_that_differs_from_metadata_is_flagged():
    code = _edge("A")
    code.transformation_logic = "t1.a + t1.b"

    _, flags = merge_metadata_edges([code], [_meta(logic="X")])

    assert [f.reason for f in flags] == ["step_disagreement"]


def test_declared_edge_collapses_with_its_twin_among_several_writers():
    first, second = _coded("a"), _coded("upcase(X)")
    second.step_name = "DATA_2"

    merged, flags = reconcile_declared_edges(
        [_declared("upcase(X)"), first, second]
    )

    assert [(e.evidence, e.transformation_logic) for e in merged] == [
        (Evidence.METADATA_MACRO, "upcase(X)"),
        (Evidence.PARSED_SQL, "a"),
    ]
    assert merged[0].confirmed_by == {Evidence.PARSED_SQL}
    assert flags == []


def test_two_declared_edges_for_one_hop_without_code_are_both_kept():
    first, second = _declared("upcase(X)"), _declared("lowcase(X)")
    second.id = "second"

    merged, flags = reconcile_declared_edges([first, second])

    assert {e.transformation_logic for e in merged} == {
        "upcase(X)",
        "lowcase(X)",
    }
    assert flags == []


def _macro_vs_code_flags():
    return reconcile_declared_edges(
        [_declared("upcase(X)"), _coded("lowcase(X)")]
    )[1]


def _metadata_vs_code_flags():
    code = _coded("lowcase(X)")
    code.transform_type = "Extract"
    return merge_metadata_edges([code], [_meta(logic="trim(X)")])[1]


def test_two_disagreements_on_one_hop_fold_into_one_flag():
    flags = fold_flags(_metadata_vs_code_flags() + _macro_vs_code_flags())

    assert [(f.reason, f.ref_id) for f in flags] == [
        (FlagReason.STEP_DISAGREEMENT, edge_ref(hop_id("A", "m", "s")))
    ]
    assert "metadata and code disagree" in flags[0].context
    assert "mapping macros and step code disagree" in flags[0].context


def test_three_disagreements_on_one_hop_name_every_comparison_once():
    log = _coded("substr(X, 1)")
    log_flags = merge_log_edges([_coded("lowcase(X)")], [log])[1]

    flags = fold_flags(
        log_flags + _metadata_vs_code_flags() + _macro_vs_code_flags()
    )

    assert len(flags) == 1
    context = flags[0].context
    for wording in (
        "executed code differs from static parse",
        "metadata and code disagree",
        "mapping macros and step code disagree",
    ):
        assert context.count(wording) == 1
    assert "substr(X, 1)" in flags[0].snippet
    assert len(flags[0].snippet) <= 200


def test_a_lone_flag_and_flags_on_other_refs_pass_through_unchanged():
    on_hop = _macro_vs_code_flags()
    elsewhere = reconcile_declared_edges(
        [_declared("upcase(X)"), _coded("lowcase(X)")]
    )[1]
    elsewhere[0].ref_id = edge_ref(hop_id("B", "m", "s"))

    assert fold_flags(on_hop + elsewhere) == on_hop + elsewhere


def test_declared_hop_keeps_the_statement_of_its_dropped_code_twin():
    declared = _edge("A")
    declared.evidence = Evidence.METADATA_MACRO
    code = _edge("A")
    code.statement_id = "stmt_1"

    kept, _ = reconcile_declared_edges([declared, code])

    assert [e.statement_id for e in kept] == ["stmt_1"]


def test_hops_of_a_column_with_a_writer_count_difference_say_so():
    c1 = _edge("A")
    m1 = _meta(step="First")
    m2 = _meta(step="Second", src="t")
    m3 = _meta(step="Second")
    other = _edge("A", mart="other")

    merged, _ = merge_metadata_edges([c1, other], [m1, m2, m3])

    reasons = {(e.mart_column_id, e.unmappable_reason) for e in merged}
    assert reasons == {("m", "step_count_mismatch"), ("other", None)}


def test_two_writing_steps_do_not_double_a_metadata_hop():
    first, second = _edge("A"), _edge("A", src="t")
    second.step_name = "APPEND_2"
    declared = [_meta(), _meta(src="t")]

    merged, _ = merge_metadata_edges([first, second], declared)

    assert [e.source_column_id for e in merged] == ["s", "t"]
    assert len({e.hop_id for e in merged}) == 2


@pytest.mark.parametrize(
    "written, flagged", [("x = a + b;", 0), ("x = a - b;", 1)]
)
def test_statement_text_is_compared_as_its_expression(written, flagged):
    declared, coded = _edge("A"), _edge("A")
    declared.evidence = Evidence.METADATA_MACRO
    declared.transformation_logic = "a + b"
    coded.transformation_logic = written

    _, flags = reconcile_declared_edges([declared, coded])

    assert len(flags) == flagged
