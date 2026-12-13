"""Edge merge: reconcile code, log and metadata edges into one per hop.

Pure: no file I/O. Edges are keyed per job, so one source can only
confirm that job's own edges. `evidence` holds the winning source and
`confirmed_by` the other sources that agree; a source that derives the hop
differently is flagged (`step_disagreement`) instead of confirming it.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from sas_lineage.flag_refs import (
    StepRef,
    column_ref,
    edge_ref,
    step_ref,
)
from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.ids import lineage_chain_id
from sas_lineage.models import (
    Evidence,
    Flag,
    FlagReason,
    LineageChain,
    StepType,
)

_CUSTOM_TRANSFORMS = {"user written"}


@dataclass(frozen=True)
class CustomUse:
    """A custom transform step and the columns metadata says it writes."""

    job_id: str
    step: StepRef
    target_column_ids: set[str]


def mint_hop_ids(edges: list[LineageChain]) -> None:
    """Give every unminted edge the hop id of its merge key.

    A target written by more than one step is keyed by the writing step's
    position in write order, so each step's hop stays separate while the
    nth writer of one source still joins the nth writer of another.
    Declared (`_OUTPUT_col` macro) edges describe the same writer as their
    code twin and do not count as writers.
    """
    pending = [e for e in edges if not e.hop_id]
    writers: dict[tuple[str, str], list[str]] = {}
    for e in pending:
        if e.evidence == Evidence.METADATA_MACRO:
            continue
        names = writers.setdefault((e.job_id, e.mart_column_id), [])
        if e.step_name not in names:
            names.append(e.step_name)
    for e in pending:
        names = writers.get((e.job_id, e.mart_column_id), [])
        position = (
            names.index(e.step_name)
            if len(names) > 1 and e.step_name in names
            else None
        )
        e.hop_id = make_hop_id(
            e.job_id, e.mart_column_id, e.source_column_id, position
        )


def _norm(logic: str) -> str:
    return "".join(logic.split()).lower()


def _is_custom(edge: LineageChain) -> bool:
    kind = (edge.transform_type or "").casefold()
    return kind in _CUSTOM_TRANSFORMS or kind.startswith("%")


def _disagreement(
    winner: LineageChain, other: LineageChain, context: str
) -> Flag:
    return Flag(
        ref_id=edge_ref(winner.hop_id),
        reason=FlagReason.STEP_DISAGREEMENT,
        context=(
            f"{context}: step {other.step_name} ({other.evidence}) "
            f"derives this hop differently from step {winner.step_name} "
            f"({winner.evidence})"
        ),
        snippet=other.transformation_logic[:200],
    )


_QUALIFIER = re.compile(r"\b\w+\.(?=[A-Za-z_])")


def _same_substance(code: LineageChain, meta: LineageChain) -> bool:
    """Code and metadata spell one expression differently: table aliases
    (`t1.X` vs `X`) and a wrapping format call (`put(f(x), $hex32.)`)
    are not a disagreement."""
    a = _norm(_QUALIFIER.sub("", code.transformation_logic))
    b = _norm(_QUALIFIER.sub("", meta.transformation_logic))
    short, long_ = sorted((a, b), key=len)
    return short == long_ or f"({short}" in long_


def _is_passthrough(edge: LineageChain) -> bool:
    """A loader hop (PROC APPEND) only moves a column: its logic is the
    column name, so it has no expression to compare with metadata's."""
    return edge.transform_type is None and edge.step_type == StepType.OTHER


def _agrees(a: LineageChain, b: LineageChain) -> bool:
    return _norm(a.transformation_logic) == _norm(b.transformation_logic)


def _pair(e: LineageChain) -> tuple[str, str, str]:
    return e.job_id, e.mart_column_id, e.source_column_id


def reconcile_declared_edges(
    edges: list[LineageChain],
) -> tuple[list[LineageChain], list[Flag]]:
    """Collapse a declared (`_OUTPUT_col` macro) edge and its code twin.

    A user-written step is described twice: by the DI mapping macros and
    by its own DATA-step code. Same hop, one edge: the declared one is
    kept and the twin, when it agrees, joins `confirmed_by`. If the two
    expressions differ (ignoring blanks and case) the hop is flagged,
    because one of them is wrong.
    """
    mint_hop_ids(edges)
    declared = {
        _pair(e): e for e in edges if e.evidence == Evidence.METADATA_MACRO
    }
    coded: dict[tuple, list[LineageChain]] = {}
    for e in edges:
        if e.evidence != Evidence.METADATA_MACRO:
            coded.setdefault(_pair(e), []).append(e)
    kept: list[LineageChain] = []
    flags: list[Flag] = []
    for e in edges:
        twin = declared.get(_pair(e))
        if twin is None or e.evidence == Evidence.METADATA_MACRO:
            kept.append(e)
        elif _agrees(e, twin):
            if e.evidence is not None:
                twin.confirmed_by.add(e.evidence)
        elif any(_agrees(o, twin) for o in coded[_pair(e)]):
            kept.append(e)
        else:
            flags.append(
                _disagreement(twin, e, "mapping macros and step code disagree")
            )
    return kept, flags


def merge_log_edges(
    edges: list[LineageChain], log_edges: list[LineageChain]
) -> tuple[list[LineageChain], list[Flag]]:
    """Reconcile MPRINT-derived hops against code-derived ones.

    A hop seen in both is confirmed executed (`confirmed_by`, the static
    evidence stays); a hop only the log saw (code inside user-written
    macros the static parse cannot open) is appended as a log-only edge.
    Code-only hops keep their static evidence; the intended-vs-executed
    report surfaces them.
    """
    mint_hop_ids(edges)
    mint_hop_ids(log_edges)
    merged = list(edges)
    flags: list[Flag] = []
    by_hop = {e.hop_id: e for e in merged}
    for le in log_edges:
        found = by_hop.get(le.hop_id)
        if found is not None:
            if _agrees(found, le):
                found.confirmed_by.add(Evidence.LOG_CONFIRMED)
            else:
                le.evidence = Evidence.LOG_CONFIRMED
                flags.append(
                    _disagreement(
                        found, le, "executed code differs from static parse"
                    )
                )
            continue
        le.evidence = Evidence.LOG_CONFIRMED
        by_hop[le.hop_id] = le
        merged.append(le)
        flags.append(
            Flag(
                ref_id=edge_ref(le.hop_id),
                reason=FlagReason.HAND_WRITTEN_CODE,
                context=(
                    "log-only edge: executed but absent from static parse"
                ),
                snippet=le.transformation_logic[:200],
            )
        )
    return merged, flags


def _writer_steps(edges: Sequence[LineageChain]) -> dict[tuple, set[str]]:
    steps: dict[tuple, set[str]] = {}
    for e in edges:
        if e.evidence not in (Evidence.METADATA_MACRO, Evidence.LOG_CONFIRMED):
            steps.setdefault((e.job_id, e.mart_column_id), set()).add(
                e.step_name
            )
    return steps


def merge_metadata_edges(
    edges: list[LineageChain],
    metadata_edges: list[LineageChain],
    custom_uses: Sequence[CustomUse] = (),
) -> tuple[list[LineageChain], list[Flag]]:
    """Reconcile metadata-derived hops against code- and log-derived ones.

    Precedence per hop follows its own transform: a standard transform
    makes metadata primary, a custom one (either edge's) makes the code
    edge primary and metadata a check. The primary keeps
    `evidence`; sources that agree join `confirmed_by`, a source that
    derives the hop differently is flagged. A metadata-only hop is added
    as is.
    """
    mint_hop_ids(edges)
    mint_hop_ids(metadata_edges)
    flags = _step_count_flags(edges, metadata_edges)
    flags += _unmapped_custom_flags(edges, metadata_edges, custom_uses)
    merged = list(edges)
    at = {e.hop_id: i for i, e in enumerate(merged)}
    for me in metadata_edges:
        i = at.get(me.hop_id)
        if i is None:
            at[me.hop_id] = len(merged)
            merged.append(me)
            continue
        found = merged[i]
        agree = (
            _is_passthrough(found)
            or _agrees(found, me)
            or _same_substance(found, me)
        )
        if _is_custom(found) or _is_custom(me):
            primary, other = found, me
        else:
            primary, other = me, found
            me.confirmed_by = set(found.confirmed_by)
            merged[i] = me
        if not agree:
            primary.confirmed_by.clear()
            flags.append(
                _disagreement(primary, other, "metadata and code disagree")
            )
        elif other.evidence not in (None, primary.evidence):
            primary.confirmed_by.add(other.evidence)
    return merged, flags


def _step_count_flags(
    edges: Sequence[LineageChain], metadata_edges: Sequence[LineageChain]
) -> list[Flag]:
    code = _writer_steps(edges)
    meta = _writer_steps(metadata_edges)
    flags = []
    for key in sorted(code.keys() & meta.keys()):
        if (
            len(code[key]) != len(meta[key])
            and max(len(code[key]), len(meta[key])) > 1
        ):
            flags.append(
                Flag(
                    ref_id=column_ref(key[1]),
                    reason=FlagReason.STEP_COUNT_MISMATCH,
                    context=(
                        f"column {key[1]} has {len(code[key])} writing "
                        f"steps in code and {len(meta[key])} in metadata"
                    ),
                    snippet="",
                )
            )
    return flags


def _unmapped_custom_flags(
    edges: Sequence[LineageChain],
    metadata_edges: Sequence[LineageChain],
    custom_uses: Sequence[CustomUse],
) -> list[Flag]:
    """A custom transform no code or log edge reaches cannot be traced."""
    written = {
        (e.job_id, e.mart_column_id)
        for e in [*edges, *metadata_edges]
        if e.evidence != Evidence.METADATA_QUERY
    }
    return [
        Flag(
            ref_id=step_ref(use.step),
            reason=FlagReason.CUSTOM_TRANSFORM_UNMAPPED,
            context=(
                "no code or log edge writes the columns this custom "
                "transform declares"
            ),
            snippet="",
        )
        for use in custom_uses
        if not any((use.job_id, c) in written for c in use.target_column_ids)
    ]


def stitch_chains(
    edges: list[LineageChain], intermediate: set[str]
) -> tuple[list[LineageChain], list[Flag]]:
    """Turn step hops into per-job provenance chains.

    Within each job, every column the job writes that is not intermediate
    is a terminal. From it we walk upstream through intermediate (WORK)
    columns only, stopping at the persistent columns the job reads, and
    emit one row per hop with `mart_column_id` fixed to the terminal and
    `chain_order` the distance from it (1 = the hop producing it). Chains
    never cross jobs: a table one job writes and another reads is where
    they meet. A hop that reaches no terminal (a WORK column nothing
    persists, or a self-loop column) gets no row and is Flagged on its
    target column with the hop id in `context`.
    """
    by_job: dict[str, list[LineageChain]] = {}
    for e in edges:
        by_job.setdefault(e.job_id, []).append(e)
    chains: dict[str, LineageChain] = {}
    for job_edges in by_job.values():
        _stitch_job(job_edges, intermediate, chains)
    stitched = {c.hop_id for c in chains.values()}
    flags = [
        Flag(
            ref_id=edge_ref(e.hop_id),
            reason=FlagReason.UNSTITCHED_HOP,
            context=f"hop {e.hop_id} reaches no stitched row",
            snippet=e.transformation_logic[:200],
        )
        for e in edges
        if e.hop_id not in stitched
    ]
    return list(chains.values()), flags


def _stitch_job(
    edges: list[LineageChain],
    intermediate: set[str],
    chains: dict[str, LineageChain],
) -> None:
    producers: dict[str, list[LineageChain]] = {}
    for e in edges:
        producers.setdefault(e.mart_column_id, []).append(e)

    for terminal in set(producers) - intermediate:
        seen: set[str] = set()
        stack: list[tuple[str, int]] = [(terminal, 1)]
        while stack:
            col, order = stack.pop()
            if col in seen:
                continue
            seen.add(col)
            for e in producers.get(col, []):
                cid = lineage_chain_id(e.hop_id, terminal, order)
                chains[cid] = LineageChain(
                    id=cid,
                    mart_column_id=terminal,
                    source_column_id=e.source_column_id,
                    chain_order=order,
                    job_id=e.job_id,
                    step_name=e.step_name,
                    step_type=e.step_type,
                    transformation_logic=e.transformation_logic,
                    unmappable_reason=e.unmappable_reason,
                    evidence=e.evidence,
                    hop_id=e.hop_id,
                    transform_type=e.transform_type,
                    confirmed_by=set(e.confirmed_by),
                )
                if e.source_column_id in intermediate:
                    stack.append((e.source_column_id, order + 1))
