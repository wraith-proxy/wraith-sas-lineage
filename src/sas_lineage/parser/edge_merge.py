"""Edge merge: reconcile code, log and metadata edges into one per hop.

Pure: no file I/O. Edges are keyed per job, so one source can only
confirm that job's own edges. `evidence` holds the winning source and
`confirmed_by` the other sources that agree; a source that derives the hop
differently is flagged (`step_disagreement`) instead of confirming it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field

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
    Taking,
    UnmappableReason,
)
from sas_lineage.parser.write_order import distances, link
from sas_lineage.secrets import cut

_CUSTOM_TRANSFORMS = {"user written"}
_SNIPPET = 200


@dataclass(frozen=True)
class CustomUse:
    """A custom transform step and the columns metadata says it writes.

    Attributes:
        job_id: The job that runs the custom transform.
        step: The step that runs it.
        target_column_ids: The mart columns metadata says it writes.
    """

    job_id: str
    step: StepRef
    target_column_ids: set[str]


def mint_hop_ids(edges: list[LineageChain]) -> None:
    """Give every unminted edge the hop id of its merge key.

    A target written by more than one step is keyed by the writing step's
    position in write order, so each step's hop stays separate while the
    nth writer of one source still joins the nth writer of another. Each
    run of a step is a writer: a macro called three times writes thrice.
    Declared (`_OUTPUT_col` macro) edges describe the same writer as their
    code twin and do not count as writers.

    Args:
        edges: The edges to mint hop ids for, changed in place.
    """
    pending = [e for e in edges if not e.hop_id]
    writers: dict[tuple[str, str], list[tuple]] = {}
    for e in pending:
        if e.evidence == Evidence.METADATA_MACRO:
            continue
        names = writers.setdefault((e.job_id, e.mart_column_id), [])
        if (e.step_name, e.run) not in names:
            names.append((e.step_name, e.run))
    for e in pending:
        names = writers.get((e.job_id, e.mart_column_id), [])
        position = None
        if len(names) > 1:
            position = next(
                (
                    i
                    for i, (name, run) in enumerate(names)
                    if name == e.step_name and e.run in (None, run)
                ),
                None,
            )
        e.hop_id = make_hop_id(
            e.job_id, e.mart_column_id, e.source_column_id, position
        )


def _adopt_statement(into: LineageChain, other: LineageChain) -> None:
    """Hand one edge the Statement of another edge.

    `into` takes `other`'s Statement, or its reason for having none,
    and what `other` knows of the order of writes.

    Args:
        into: The edge that takes the Statement, changed in place.
        other: The edge that gives the Statement.
    """
    if into.run is None:
        into.run, into.fed = other.run, other.fed
    if into.statement_id is None:
        into.statement_id = other.statement_id
        into.no_statement_reason = (
            into.no_statement_reason or other.no_statement_reason
        )
    if into.statement_id is not None:
        into.no_statement_reason = None


def _norm(logic: str) -> str:
    """Strip the blanks from a logic text and lower its case.

    Args:
        logic: The logic text to normalise.

    Returns:
        The text without whitespace, in lower case.
    """
    return "".join(logic.split()).lower()


_ASSIGNMENT = re.compile(r"\w+=([^;]*);")


def _expression(logic: str) -> str:
    """Give the value's expression of a logic text.

    Args:
        logic: An expression, or the one SAS statement that assigns it.

    Returns:
        The expression, without blanks and in lower case.
    """
    text = _norm(logic)
    assigned = _ASSIGNMENT.fullmatch(text)
    return assigned[1] if assigned else text


def _untold(edge: LineageChain) -> bool:
    """Tell whether an edge is a hop whose code says no expression.

    Such a hop cannot be compared with the expression another source gives,
    so the other source takes precedence.

    Args:
        edge: The edge to check.

    Returns:
        True when the edge is an untold hop from parsed SQL.
    """
    return edge.how is Taking.UNTOLD and edge.evidence == Evidence.PARSED_SQL


def _is_custom(edge: LineageChain) -> bool:
    """Tell whether an edge runs a custom transform.

    Custom transforms make the code edge primary, so the check decides
    which source wins a hop.

    Args:
        edge: The edge to check.

    Returns:
        True when the transform type is a user written or macro transform.
    """
    kind = (edge.transform_type or "").casefold()
    return kind in _CUSTOM_TRANSFORMS or kind.startswith("%")


def _disagreement(
    winner: LineageChain, other: LineageChain, context: str
) -> Flag:
    """Flag a hop whose sources derive it differently.

    Args:
        winner: The edge that keeps its hop id on the flag.
        other: The edge that derives the hop differently.
        context: The comparison in its own words.

    Returns:
        A step disagreement flag on the winner's hop.
    """
    return Flag(
        ref_id=edge_ref(winner.hop_id),
        reason=FlagReason.STEP_DISAGREEMENT,
        context=(
            f"{context}: step {other.step_name} ({other.evidence}) "
            f"derives this hop differently from step {winner.step_name} "
            f"({winner.evidence})"
        ),
        snippet=cut(other.transformation_logic, _SNIPPET),
    )


def fold_flags(flags: Sequence[Flag]) -> list[Flag]:
    """Fold the flags raised on one ref and reason into one flag.

    One flag per (ref, reason): the identity a flag id is hashed from.

    Separate passes can raise the same finding on one ref (a hop that
    disagrees with both the mapping macros and the metadata query).
    Their contexts are joined, each comparison in its own words, and
    their distinct snippets joined within the snippet limit, all in
    the order the flags were raised.

    Args:
        flags: The flags raised, in the order they were raised.

    Returns:
        One flag for each (ref, reason) pair.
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
            snippet=cut(
                " | ".join(
                    dict.fromkeys(f.snippet for f in group if f.snippet)
                ),
                _SNIPPET,
            ),
        )
        for group in folded.values()
    ]


_QUALIFIER = re.compile(r"\b\w+\.(?=[A-Za-z_])")


def _same_substance(code: LineageChain, meta: LineageChain) -> bool:
    """Tell whether code and metadata spell one expression differently.

    Query aliases (`t1.X` vs `X`) and a wrapping format call
    (`put(f(x), $hex32.)`) are not a disagreement.

    Args:
        code: The edge derived from the step code.
        meta: The edge derived from metadata.

    Returns:
        True when both spell the same expression.
    """
    a = _expression(_QUALIFIER.sub("", code.transformation_logic))
    b = _expression(_QUALIFIER.sub("", meta.transformation_logic))
    short, long_ = sorted((a, b), key=len)
    return short == long_ or f"({short}" in long_


def _is_passthrough(edge: LineageChain) -> bool:
    """Tell whether an edge is a loader hop that only moves a column.

    A loader hop (PROC APPEND) only moves a column: its logic is the
    column name, so it has no expression to compare with metadata's.

    Args:
        edge: The edge to check.

    Returns:
        True when the edge has no transform type and is an other step.
    """
    return edge.transform_type is None and edge.step_type == StepType.OTHER


def _agrees(a: LineageChain, b: LineageChain) -> bool:
    """Tell whether two edges give the same expression.

    Args:
        a: The first edge.
        b: The second edge.

    Returns:
        True when both expressions are equal ignoring blanks and case.
    """
    return _expression(a.transformation_logic) == _expression(
        b.transformation_logic
    )


def _pair(e: LineageChain) -> tuple[str, str, str]:
    """Key an edge by its job, mart column and source column.

    Args:
        e: The edge to key.

    Returns:
        The job id, mart column id and source column id.
    """
    return e.job_id, e.mart_column_id, e.source_column_id


_DESCRIBED = (Evidence.METADATA_MACRO, Evidence.METADATA_QUERY)


@dataclass
class _Sources:
    """The sources of one column in one job.

    Attributes:
        step_reads: What the code reads, for any column of the job.
        described: The sources metadata lists for the column.
        valued: The sources that give a value, not only a choice.
    """

    step_reads: set[str]  # what the code reads, for any column of the job

    described: set[str] = field(default_factory=set)  # by metadata
    valued: set[str] = field(default_factory=set)  # that give a value


def _sources(
    edges: Sequence[LineageChain],
) -> dict[tuple[str, str], _Sources]:
    """Collect the sources of every column of every job.

    Args:
        edges: The edges of all sources.

    Returns:
        The sources, keyed by job id and mart column id.
    """
    found: dict[tuple, _Sources] = {}
    reads: dict[str, set[str]] = {}
    for e in edges:
        read = reads.setdefault(e.job_id, set())
        one = found.setdefault((e.job_id, e.mart_column_id), _Sources(read))
        if e.evidence in _DESCRIBED:
            one.described.add(e.source_column_id)
            continue
        read.add(e.source_column_id)
        if not e.choosing:
            one.valued.add(e.source_column_id)
    return found


def _only_chooses_more(
    code: LineageChain,
    described: LineageChain,
    sources: dict[tuple[str, str], _Sources],
) -> bool:
    """Tell whether a followed step says what metadata describes.

    A followed step says its statements and not one expression. It assigns
    that expression, takes a value from no source metadata does not list,
    and reads every one it does. What it reads more only chooses the value,
    which a mapping leaves out. The read may be for another column: metadata
    lists the earlier BY variables of a `first.K`, which counts as K.

    Args:
        code: The edge from the followed step.
        described: The edge metadata gives for the same column.
        sources: The sources of every column, from `_sources`.

    Returns:
        True when the step assigns the described expression within its
        own sources.
    """
    found = sources[code.job_id, code.mart_column_id]
    return (
        found.valued <= found.described <= found.step_reads
        and f"={_norm(described.transformation_logic)};"
        in _norm(code.transformation_logic)
    )


def reconcile_declared_edges(
    edges: list[LineageChain],
) -> tuple[list[LineageChain], list[Flag]]:
    """Collapse a declared (`_OUTPUT_col` macro) edge and its code twin.

    A user-written step is described twice: by the DI mapping macros and
    by its own DATA-step code. Same hop, one edge: the declared one is
    kept and the twin, when it agrees, joins `confirmed_by`. If the two
    expressions differ (ignoring blanks and case) the hop is flagged,
    because one of them is wrong. See `_only_chooses_more` for a step
    that was followed.

    Args:
        edges: The declared and code edges of one run.

    Returns:
        The kept edges, and the flags for hops whose twins disagree.
    """
    mint_hop_ids(edges)
    declared = {
        _pair(e): e for e in edges if e.evidence == Evidence.METADATA_MACRO
    }
    coded: dict[tuple, list[LineageChain]] = {}
    for e in edges:
        if e.evidence != Evidence.METADATA_MACRO:
            coded.setdefault(_pair(e), []).append(e)
    sources = _sources(edges)
    kept: list[LineageChain] = []
    flags: list[Flag] = []
    for e in edges:
        twin = declared.get(_pair(e))
        if twin is None or e.evidence == Evidence.METADATA_MACRO:
            kept.append(e)
        elif _agrees(e, twin) and twin.run in (None, e.run):
            if e.evidence is not None:
                twin.confirmed_by.add(e.evidence)
            _adopt_statement(twin, e)
        elif _untold(e):  # it says no expression to compare
            _adopt_statement(twin, e)
        elif _only_chooses_more(e, twin, sources):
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

    Args:
        edges: The edges from static parsing of the code.
        log_edges: The edges derived from the executed log.

    Returns:
        The merged edges, and the flags raised while merging.
    """
    mint_hop_ids(edges)
    mint_hop_ids(log_edges)
    merged = list(edges)
    flags: list[Flag] = []
    by_hop = {e.hop_id: e for e in merged}
    # The log does not number the runs of a step as the code does.
    by_logic = {(_pair(e), _norm(e.transformation_logic)): e for e in edges}
    for le in log_edges:
        found = by_logic.get((_pair(le), _norm(le.transformation_logic)))
        found = found or by_hop.get(le.hop_id)
        if found is not None:
            if _agrees(found, le):
                found.confirmed_by.add(Evidence.LOG_CONFIRMED)
                _adopt_statement(found, le)
            else:
                le.evidence = Evidence.LOG_CONFIRMED
                flags.append(
                    _disagreement(
                        found, le, "executed code differs from static parse"
                    )
                )
            continue
        le.evidence = Evidence.LOG_CONFIRMED
        if le.statement_id is None:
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
                snippet=cut(le.transformation_logic, _SNIPPET),
            )
        )
        flags.append(
            Flag(
                ref_id=edge_ref(le.hop_id),
                reason=FlagReason.LOG_ONLY_PROVENANCE,
                context="this hop has no stored code, only the executed log",
                snippet=cut(le.transformation_logic, _SNIPPET),
            )
        )
    return merged, flags


def _writer_steps(
    edges: Sequence[LineageChain],
) -> dict[tuple[str, str], set[str]]:
    """Collect the steps that write each column.

    Declared metadata macros and log-confirmed edges are left out.

    Args:
        edges: The edges to read the writing steps from.

    Returns:
        The step names, keyed by job id and mart column id.
    """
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
    work: frozenset[str] = frozenset(),
) -> tuple[list[LineageChain], list[Flag]]:
    """Reconcile metadata-derived hops against code- and log-derived ones.

    Precedence per hop follows its own transform: a standard transform
    makes metadata primary, a custom one (either edge's) makes the code
    edge primary and metadata a check. The primary keeps
    `evidence`; sources that agree join `confirmed_by`, a source that
    derives the hop differently is flagged. A metadata-only hop is added
    as is, unless the code takes the same source to the same target
    through columns of `work` tables the metadata never names.

    Args:
        edges: The edges from code and log.
        metadata_edges: The edges derived from metadata.
        custom_uses: The custom transform steps and the columns they write.
        work: The names of the columns of temporary (WORK) tables.

    Returns:
        The merged edges, and the flags raised while merging.
    """
    mint_hop_ids(edges)
    mint_hop_ids(metadata_edges)
    flags = _step_count_flags(edges, metadata_edges)
    flags += _unmapped_custom_flags(edges, metadata_edges, custom_uses)
    sources = _sources([*edges, *metadata_edges])
    merged = list(edges)
    at = {e.hop_id: i for i, e in enumerate(merged)}
    # Metadata does not say which of a column's writing steps gives a
    # source, so a hop it keys differently is met by its two columns.
    paired: dict[tuple, int] = {}
    for i, e in enumerate(merged):
        paired.setdefault(_pair(e), i)
    named = {
        column
        for e in metadata_edges
        for column in (e.source_column_id, e.mart_column_id)
    }
    unnamed = work - named
    relayed: dict[tuple[str, str], list[LineageChain]] = {}
    for e in edges:
        if e.statement_id is not None:
            relayed.setdefault((e.job_id, e.mart_column_id), []).append(e)
    for me in metadata_edges:
        i = at.get(me.hop_id)
        if i is None and (i := paired.get(_pair(me))) is not None:
            me.hop_id = merged[i].hop_id
        if i is None:
            if last := _by_way_of(relayed, unnamed, me):
                last.confirmed_by.add(me.evidence)
                continue
            at[me.hop_id] = len(merged)
            merged.append(me)
            continue
        found = merged[i]
        if _untold(found):  # metadata says the expression, the code none
            _adopt_statement(me, found)
            merged[i] = me
            continue
        agree = (
            _is_passthrough(found)
            or _agrees(found, me)
            or _same_substance(found, me)
            or _only_chooses_more(found, me, sources)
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


def _by_way_of(
    written: dict[tuple[str, str], list[LineageChain]],
    through: frozenset[str],
    hop: LineageChain,
) -> LineageChain | None:
    """Find the code's last hop into the target of a metadata hop.

    The last code hop leads there only when its hops run from `hop`'s source
    by way of `through` columns and no other.

    Args:
        written: The code's edges, keyed by job id and mart column id.
        through: The columns the code may pass through.
        hop: The metadata hop to match.

    Returns:
        The code's last hop into the target, or None when none leads there.
    """
    for last in written.get((hop.job_id, hop.mart_column_id), ()):
        stack, seen = [last.source_column_id], set()
        while stack:
            column = stack.pop()
            if column in seen or column not in through:
                continue
            seen.add(column)
            for e in written.get((hop.job_id, column), ()):
                if e.source_column_id == hop.source_column_id:
                    return last
                stack.append(e.source_column_id)
    return None


def _step_count_flags(
    edges: Sequence[LineageChain], metadata_edges: Sequence[LineageChain]
) -> list[Flag]:
    """Flag the columns whose writing steps differ in code and metadata.

    Args:
        edges: The edges from code and log.
        metadata_edges: The edges derived from metadata.

    Returns:
        One step count mismatch flag for each such column.
    """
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
            for hop in (*edges, *metadata_edges):
                if (hop.job_id, hop.mart_column_id) == key:
                    hop.unmappable_reason = (
                        hop.unmappable_reason
                        or UnmappableReason.STEP_COUNT_MISMATCH
                    )
    return flags


def _unmapped_custom_flags(
    edges: Sequence[LineageChain],
    metadata_edges: Sequence[LineageChain],
    custom_uses: Sequence[CustomUse],
) -> list[Flag]:
    """Flag the custom transforms that no code or log edge reaches.

    Such a transform cannot be traced.

    Args:
        edges: The edges from code and log.
        metadata_edges: The edges derived from metadata.
        custom_uses: The custom transform steps and the columns they write.

    Returns:
        One unmapped custom transform flag for each such step.
    """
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
    edges: Sequence[LineageChain], intermediate: set[str]
) -> tuple[list[LineageChain], list[Flag]]:
    """Turn step hops into per-job provenance chains.

    Within each job, every column the job writes that is not intermediate
    is a terminal, and so is the last state of each intermediate (WORK)
    column that no such terminal reaches. From it we walk upstream through
    intermediate columns only, stopping at the persistent columns the job
    reads, and emit one row per hop with `mart_column_id` fixed to the
    terminal and `chain_order` the longest distance from it (1 = a hop
    producing it).
    The walk goes from a hop to the writes it reads (`fed_by`). Chains
    never cross jobs: a table one job writes and another reads is where
    they meet. Every hop gets a row: none is dropped for where its trail
    ends.

    Args:
        edges: The step hops to stitch.
        intermediate: The names of the intermediate (WORK) columns.

    Returns:
        The provenance chains, and the write order flags.
    """
    by_job: dict[str, list[LineageChain]] = {}
    for e in edges:
        by_job.setdefault(e.job_id, []).append(e)
    chains: dict[str, LineageChain] = {}
    unsure: set[str] = set()
    for job_edges in by_job.values():
        unsure |= link(job_edges, intermediate)
        unsure |= _stitch_job(job_edges, intermediate, chains)
    flags = [
        Flag(
            ref_id=edge_ref(hop),
            reason=FlagReason.WRITE_ORDER_UNKNOWN,
            context=(
                "several writes of its source, and which is in force "
                "cannot be told; all are listed"
            ),
            snippet="",
        )
        for hop in sorted(
            unsure
            & {
                c.hop_id
                for c in chains.values()
                if c.mart_column_id not in intermediate
            }
        )
    ]
    return list(chains.values()), flags


def _producers(edges: list[LineageChain]) -> dict[str, list[LineageChain]]:
    """Group the edges by the mart column they write.

    Args:
        edges: The edges to group.

    Returns:
        The edges, keyed by mart column id.
    """
    producers: dict[str, list[LineageChain]] = {}
    for e in edges:
        producers.setdefault(e.mart_column_id, []).append(e)
    return producers


def _walk_upstream(
    producers: dict[str, list[LineageChain]],
    start: str,
    intermediate: set[str],
) -> Iterator[tuple[LineageChain, int]]:
    """Walk every hop behind a column within one job.

    Walks only through intermediate (WORK) columns, so it stops at the
    persistent columns the job reads. The one upstream walk: stitching and
    temporary-table resolution both call it.

    Args:
        producers: The edges of one job, keyed by mart column id.
        start: The column to walk upstream from.
        intermediate: The names of the intermediate (WORK) columns.

    Yields:
        Each hop behind `start`, with its distance from it.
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
) -> set[str]:
    """Stitch the hops of one job into provenance chains.

    Each chain is stored in `chains` under its id. The hops are walked from
    each terminal column, and any that are left over are stitched last.

    Args:
        edges: The hops of one job.
        intermediate: The names of the intermediate (WORK) columns.
        chains: The chains stitched so far, keyed by chain id; changed in
            place.

    Returns:
        The hops whose writes feed each other in a circle.
    """
    producers = _producers(edges)
    by_hop = {e.hop_id: e for e in edges}
    circular: set[str] = set()
    covered: set[str] = set()

    def stitch(terminal: str) -> None:
        """Add the chains that lead to one terminal column.

        Args:
            terminal: The column the chains end in.
        """
        order_of, cut_at = distances(
            terminal, producers[terminal], by_hop, intermediate
        )
        circular.update(cut_at)
        covered.update(order_of)
        for hop, order in order_of.items():
            e = by_hop[hop]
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
                fed_by=list(e.fed_by),
                fed_by_no_column=e.fed_by_no_column,
                transform_type=e.transform_type,
                choosing=e.choosing,
                statement_chain=e.statement_chain,
                plain_copy=e.plain_copy,
                answer_source=e.answer_source,
                confirmed_by=set(e.confirmed_by),
                statement_id=e.statement_id,
                no_statement_reason=(
                    None
                    if e.statement_id
                    else e.no_statement_reason or NoStatementReason.NO_CODE
                ),
            )

    for terminal in producers:
        if terminal not in intermediate:
            stitch(terminal)
    read = {
        e.source_column_id
        for e in edges
        if e.hop_id not in covered and e.source_column_id != e.mart_column_id
    }
    last = [
        t
        for t, writes in producers.items()
        if t not in read and any(e.hop_id not in covered for e in writes)
    ]
    for terminal in last:
        stitch(terminal)
    # What is left feeds itself round, and no column of it is the last.
    for e in reversed(edges):
        if e.hop_id not in covered:
            stitch(e.mart_column_id)
    return circular


def resolve_temporary_tables(
    edges: Sequence[LineageChain],
    intermediate: set[str],
    table_of: dict[str, str],
    wanted: set[str],
    written_by_step: AbstractSet[str],
) -> tuple[dict[str, list[str]], list[Flag]]:
    """Resolve the real tables behind each temporary table in `wanted`.

    Each temporary table's columns are walked upstream within their own
    job; the persistent tables the walk reads are its real sources, sorted.
    A column several steps write gives the union of their sources and is
    Flagged. A table that resolves to nothing is always Flagged, never
    guessed: `literal_only_temp_table` when a step writes it (an edge
    targets it, or `written_by_step` names it) yet reaches no real table;
    `unreached_temp_table` when nothing in the run writes it.

    Args:
        edges: The hops of every job.
        intermediate: The names of the intermediate (WORK) columns.
        table_of: The table name of each column id.
        wanted: The temporary tables to resolve.
        written_by_step: The tables a step writes.

    Returns:
        The sorted real source tables of each wanted table, and the flags
        raised while resolving them.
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
