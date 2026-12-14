"""Edge merge: reconcile code, log and metadata edges into one per hop.

Pure: no file I/O. Edges are keyed per job, so one source can only
confirm that job's own edges. `evidence` holds the winning source and
`confirmed_by` the other sources that agree; a source that derives the hop
differently is flagged (`step_disagreement`) instead of confirming it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from sas_lineage.flag_refs import (
    StepRef,
    column_ref,
    edge_ref,
    step_ref,
    table_ref,
)
from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.ids import lineage_chain_id
from sas_lineage.models import (
    Evidence,
    Flag,
    FlagReason,
    LineageChain,
    NoStatementReason,
    StepType,
)

_CUSTOM_TRANSFORMS = {"user written"}
_SNIPPET = 200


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


def _adopt_statement(into: LineageChain, other: LineageChain) -> None:
    """`into` takes `other`'s Statement, or its reason for having none."""
    if into.statement_id is None:
        into.statement_id = other.statement_id
        into.no_statement_reason = (
            into.no_statement_reason or other.no_statement_reason
        )
    if into.statement_id is not None:
        into.no_statement_reason = None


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
        snippet=other.transformation_logic[:_SNIPPET],
    )


def fold_flags(flags: Sequence[Flag]) -> list[Flag]:
    """One flag per (ref, reason): the identity a flag id is hashed from.

    Separate passes can raise the same finding on one ref (a hop that
    disagrees with both the mapping macros and the metadata query).
    Their contexts are joined, each comparison in its own words, and
    their distinct snippets joined within the snippet limit, all in
    the order the flags were raised.
    """
    folded: dict[tuple[str, str], list[Flag]] = {}
    for f in flags:
        folded.setdefault((f.ref_id, f.reason), []).append(f)
    return [
        group[0]
        if len(group) == 1
        else Flag(
            ref_id=group[0].ref_id,
            reason=group[0].reason,
            context="; ".join(dict.fromkeys(f.context for f in group)),
            snippet=" | ".join(
                dict.fromkeys(f.snippet for f in group if f.snippet)
            )[:_SNIPPET],
        )
        for group in folded.values()
    ]


_QUALIFIER = re.compile(r"\b\w+\.(?=[A-Za-z_])")


def _same_substance(code: LineageChain, meta: LineageChain) -> bool:
    """Code and metadata spell one expression differently: Query aliases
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
            _adopt_statement(twin, e)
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
        le.no_statement_reason = NoStatementReason.LOG_ORIGIN
        by_hop[le.hop_id] = le
        merged.append(le)
        flags.append(
            Flag(
                ref_id=edge_ref(le.hop_id),
                reason=FlagReason.HAND_WRITTEN_CODE,
                context=(
                    "log-only edge: executed but absent from static parse"
                ),
                snippet=le.transformation_logic[:_SNIPPET],
            )
        )
        flags.append(
            Flag(
                ref_id=edge_ref(le.hop_id),
                reason=FlagReason.LOG_ONLY_PROVENANCE,
                context="this hop has no stored code, only the executed log",
                snippet=le.transformation_logic[:_SNIPPET],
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
        _adopt_statement(primary, other)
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
            snippet=e.transformation_logic[:_SNIPPET],
        )
        for e in edges
        if e.hop_id not in stitched
    ]
    return list(chains.values()), flags


def _producers(edges: list[LineageChain]) -> dict[str, list[LineageChain]]:
    producers: dict[str, list[LineageChain]] = {}
    for e in edges:
        producers.setdefault(e.mart_column_id, []).append(e)
    return producers


def _walk_upstream(
    producers: dict[str, list[LineageChain]],
    start: str,
    intermediate: set[str],
) -> Iterator[tuple[LineageChain, int]]:
    """Every hop behind `start` within one job, with its distance from it.

    Walks only through intermediate (WORK) columns, so it stops at the
    persistent columns the job reads. The one upstream walk: stitching and
    temporary-table resolution both call it.
    """
    seen: set[str] = set()
    stack: list[tuple[str, int]] = [(start, 1)]
    while stack:
        col, order = stack.pop()
        if col in seen:
            continue
        seen.add(col)
        for e in producers.get(col, []):
            yield e, order
            if e.source_column_id in intermediate:
                stack.append((e.source_column_id, order + 1))


def _stitch_job(
    edges: list[LineageChain],
    intermediate: set[str],
    chains: dict[str, LineageChain],
) -> None:
    producers = _producers(edges)
    for terminal in set(producers) - intermediate:
        for e, order in _walk_upstream(producers, terminal, intermediate):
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
                statement_id=e.statement_id,
                no_statement_reason=(
                    None
                    if e.statement_id
                    else e.no_statement_reason or NoStatementReason.NO_CODE
                ),
            )


def resolve_temporary_tables(
    edges: list[LineageChain],
    intermediate: set[str],
    table_of: dict[str, str],
    wanted: set[str],
    written_by_step: set[str],
) -> tuple[dict[str, list[str]], list[Flag]]:
    """The real tables behind each temporary table in `wanted`.

    Each temporary table's columns are walked upstream within their own
    job; the persistent tables the walk reads are its real sources, sorted.
    A column several steps write gives the union of their sources and is
    Flagged. A table that resolves to nothing is always Flagged, never
    guessed: `literal_only_temp_table` when a step writes it (an edge
    targets it, or `written_by_step` names it) yet reaches no real table;
    `unreached_temp_table` when nothing in the run writes it.
    """
    by_job: dict[str, dict[str, list[LineageChain]]] = {}
    for e in edges:
        by_job.setdefault(e.job_id, {}).setdefault(
            e.mart_column_id, []
        ).append(e)
    real: dict[str, set[str]] = {t: set() for t in wanted}
    written = set(written_by_step)
    flags: list[Flag] = []
    multi: set[str] = set()
    for producers in by_job.values():
        for col in producers:
            table = table_of.get(col)
            if table not in wanted:
                continue
            written.add(table)
            for e, _ in _walk_upstream(producers, col, intermediate):
                if e.source_column_id not in intermediate:
                    real[table].add(table_of[e.source_column_id])
                writers = {w.step_name for w in producers[e.mart_column_id]}
                if len(writers) > 1:
                    multi.add(e.mart_column_id)
    flags += [
        Flag(
            ref_id=column_ref(col),
            reason=FlagReason.MULTI_WRITER_TEMP_COLUMN,
            context=(
                "several steps write this temporary column; the real "
                "sources behind it are their union"
            ),
            snippet="",
        )
        for col in sorted(multi)
    ]
    flags += [
        Flag(
            ref_id=table_ref(table),
            reason=FlagReason.LITERAL_ONLY_TEMP_TABLE,
            context=(
                "the steps writing this temporary table read no real "
                "table: it holds literals only"
            ),
            snippet="",
        )
        for table in sorted(t for t in wanted if not real[t] and t in written)
    ]
    flags += [
        Flag(
            ref_id=table_ref(table),
            reason=FlagReason.UNREACHED_TEMP_TABLE,
            context=(
                "no step in the run writes this temporary table: its "
                "real sources are unknown"
            ),
            snippet="",
        )
        for table in sorted(t for t in wanted if t not in written)
    ]
    return {t: sorted(r) for t, r in real.items()}, flags
