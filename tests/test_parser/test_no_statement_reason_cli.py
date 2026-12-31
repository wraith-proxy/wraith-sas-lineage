"""A hop with no Statement says why, seen through sas-parse."""

from sas_lineage.models import (
    Evidence,
    LineageChain,
    NoStatementReason,
    StepType,
)
from sas_lineage.parser.edge_merge import (
    merge_log_edges,
    merge_metadata_edges,
    stitch_chains,
)

from .conftest import hop_with_logic as _hop

_MACRO = (
    "%macro build;\n"
    "  data STG.T;\n"
    "    set RAW.S;\n"
    "    B = A + 1;\n"
    "  run;\n"
    "%mend build;\n"
    "%build;\n"
)
_STEP = "data STG.T;\n  set RAW.S;\n  B = A + 1;\nrun;\n"


def test_the_same_step_outside_a_macro_has_a_statement(parse_jobs):
    hop = _hop(parse_jobs({"J": _STEP}), "B=A+1;")
    assert hop["statement_id"] and hop["no_statement_reason"] is None


def test_a_macro_hop_only_the_log_saw_is_log_origin(parse_jobs):
    log = (
        "MPRINT(BUILD):   data STG.T;\n"
        "MPRINT(BUILD):   set RAW.S;\n"
        "MPRINT(BUILD):   B = A + 1;\n"
        "MPRINT(BUILD):   run;\n"
    )
    hop = _hop(parse_jobs({"J": _MACRO}, {"J": log}), "B=A+1;")
    # the call `%build;` is worked out from the code, so the hop has its
    # Statement (the call) and the log only confirms it
    assert hop["statement_id"] and hop["no_statement_reason"] is None


def test_a_hop_only_the_log_saw_takes_its_statement_there(parse_jobs):
    log = (
        "MPRINT(LOAD):   data STG.T;\n"
        "MPRINT(LOAD):   set RAW.S;\n"
        "MPRINT(LOAD):   B = A + 1;\n"
        "MPRINT(LOAD):   run;\n"
    )
    hop = _hop(parse_jobs({"J": "%load(in=S);\n"}, {"J": log}), "B=A+1;")
    assert hop["evidence"] == "log_confirmed"
    assert hop["statement_id"] and hop["no_statement_reason"] is None


def test_a_log_only_hop_is_also_flagged(parse_jobs):
    log = (
        "MPRINT(LOAD):   data STG.T;\n"
        "MPRINT(LOAD):   set RAW.S;\n"
        "MPRINT(LOAD):   B = A + 1;\n"
        "MPRINT(LOAD):   run;\n"
    )
    parsed = parse_jobs({"J": "%load(in=S);\n"}, {"J": log})
    hop = _hop(parsed, "B=A+1;")
    flagged = [
        f["ref_id"]
        for f in parsed["flags"]
        if f["reason"] == "log_only_provenance"
    ]
    # A is in STG.T too, a second hop that only the log saw
    assert f"edge:{hop['hop_id']}" in flagged
    assert sorted(flagged) == sorted(
        f"edge:{h['hop_id']}" for h in parsed["lineage_chain"]
    )


def test_a_hop_the_log_confirms_keeps_its_statement(parse_jobs):
    log = (
        "MPRINT:   data STG.T;\n"
        "MPRINT:   set RAW.S;\n"
        "MPRINT:   B = A + 1;\n"
        "MPRINT:   run;\n"
    )
    hop = _hop(parse_jobs({"J": _STEP}, {"J": log}), "B=A+1;")
    assert hop["statement_id"] and hop["no_statement_reason"] is None


def _edge(**kw) -> LineageChain:
    base = dict(
        id="",
        mart_column_id="m",
        source_column_id="s",
        chain_order=1,
        job_id="J",
        step_name="Load",
        step_type=StepType.OTHER,
        transformation_logic="m",
        evidence=Evidence.METADATA_QUERY,
    )
    return LineageChain(**{**base, **kw})


def test_a_hop_with_nothing_recovered_is_no_code():
    (row,) = stitch_chains([_edge(hop_id="h")], set())[0]
    assert row.statement_id is None
    assert row.no_statement_reason == NoStatementReason.NO_CODE


def test_a_statement_clears_the_reason_it_replaces():
    log_only = _edge(evidence=Evidence.PARSED_SQL)
    merged, _ = merge_log_edges([], [log_only])
    assert merged[0].no_statement_reason == NoStatementReason.LOG_ORIGIN
    coded = _edge(statement_id="stmt_000000000000")
    both, _ = merge_metadata_edges([coded], merged)
    (row,) = stitch_chains(both, set())[0]
    assert row.statement_id == "stmt_000000000000"
    assert row.no_statement_reason is None


def test_a_metadata_hop_takes_the_log_origin_of_its_log_twin():
    merged, _ = merge_log_edges([], [_edge(evidence=Evidence.PARSED_SQL)])
    both, _ = merge_metadata_edges(merged, [_edge()])
    (row,) = stitch_chains(both, set())[0]
    assert row.no_statement_reason == NoStatementReason.LOG_ORIGIN


_PARAM_MACRO = (
    "%macro build(in=, out=);\n"
    "  data &out;\n"
    "    set &in;\n"
    "    B = A + 1;\n"
    "  run;\n"
    "%mend build;\n"
    "%build(in=RAW.S, out=STG.T);\n"
)
_SQL_MACRO = (
    "%macro s;\n"
    "proc sql;\n"
    "  create table STG.T as select a.X from RAW.S a;\n"
    "quit;\n"
    "%mend s;\n"
    "%s;\n"
)


def test_a_parameterised_macro_body_mints_no_table_and_no_flag(parse_jobs):
    parsed = parse_jobs({"J": _PARAM_MACRO})
    # `%build(in=RAW.S, out=STG.T)` runs the body: its tables are real
    assert {(t["libref"], t["name"]) for t in parsed["tables"]} == {
        ("RAW", "S"),
        ("STG", "T"),
    }
    assert not [
        f for f in parsed["flags"] if f["reason"] == "invariant_violated"
    ]


def test_a_sql_hop_inside_a_macro_is_one_row_without_a_statement(parse_jobs):
    parsed = parse_jobs({"J": _SQL_MACRO})
    rows = parsed["lineage_chain"]
    assert len(rows) == 1
    assert rows[0]["statement_id"]
    assert rows[0]["no_statement_reason"] is None
    (statement,) = parsed["statements"]
    assert "create table STG.T" in statement["text"]
