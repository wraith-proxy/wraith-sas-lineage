"""Build and parse every Flag `ref_id`; the one home of the ref format.

A ref is `<kind>:<id>`, split on the first colon and matched exactly.
Producers pass facts (an id, a `StepRef`) and get the string back;
consumers parse it back to facts. Nothing else writes or slices a ref.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from sas_lineage.models import (
    Flag,
    FlagReason,
    LineageChain,
    Statement,
    UnmappableReason,
)

__all__ = [
    "FlagReason",
    "ParsedRef",
    "StepRef",
    "by_name_flags",
    "column_ref",
    "edge_ref",
    "flow_ref",
    "job_ref",
    "mark_multi_source",
    "parse_ref",
    "step_ref",
    "table_ref",
]

_KINDS = frozenset({"column", "table", "job", "step", "flow", "edge"})


@dataclass(frozen=True)
class StepRef:
    """A step of a job: a code step by position, or a metadata step by Id.

    The two never alias: DI steps and code blocks are not 1:1.

    Attributes:
        job_id: The id of the job that holds the step.
        position: The position of a code step in the job, or None.
        meta_id: The Id of a metadata step, or None.
    """

    job_id: str
    position: int | None = None
    meta_id: str | None = None

    def __post_init__(self) -> None:
        """Check that a step has exactly one of a position or a Id.

        Raises:
            ValueError: When both or neither of position and meta_id are set.
        """
        if (self.position is None) == (self.meta_id is None):
            raise ValueError("StepRef needs exactly one of position/meta_id")


@dataclass(frozen=True)
class ParsedRef:
    """A flag ref taken apart into its kind, its id and its step.

    Attributes:
        kind: The kind of the ref, such as `column` or `step`.
        id: The id text after the colon.
        step: The step the ref names, when the kind is `step`.
    """

    kind: str
    id: str
    step: StepRef | None = None


def _ref(kind: str, ident: str) -> str:
    """Join a kind and an id into a ref.

    Args:
        kind: The kind of the ref.
        ident: The id after the colon.

    Returns:
        The ref as `<kind>:<id>`.
    """
    return f"{kind}:{ident}"


def column_ref(column_id: str) -> str:
    """Return the ref of a column.

    Args:
        column_id: The id of the column.

    Returns:
        The ref of the column.
    """
    return _ref("column", column_id)


def table_ref(table_id: str) -> str:
    """Return the ref of a table.

    Args:
        table_id: The id of the table.

    Returns:
        The ref of the table.
    """
    return _ref("table", table_id)


def job_ref(job_id: str) -> str:
    """Return the ref of a job.

    Args:
        job_id: The id of the job.

    Returns:
        The ref of the job.
    """
    return _ref("job", job_id)


def flow_ref(flow_id: str) -> str:
    """Return the ref of a flow.

    Args:
        flow_id: The id of the flow.

    Returns:
        The ref of the flow.
    """
    return _ref("flow", flow_id)


def edge_ref(hop_id: str) -> str:
    """Return the ref of a hop.

    Args:
        hop_id: The id of the hop.

    Returns:
        The ref of the hop.
    """
    return _ref("edge", hop_id)


def mark_multi_source(
    edges: Iterable[LineageChain], flags: Iterable[Flag]
) -> None:
    """Mark each hop into a column that may come from more than one table.

    Say on each hop into a column that its column Flag says could come
    from more than one table.

    Args:
        edges: The hops to mark. Those into a doubted column are changed.
        flags: The Flags, among which the multi-source column Flags are.
    """
    doubted = {
        flag.ref_id for flag in flags if flag.reason == FlagReason.MULTI_SOURCE
    }
    for edge in edges:
        if column_ref(edge.mart_column_id) in doubted:
            edge.unmappable_reason = UnmappableReason.MULTI_SOURCE


def by_name_flags(
    edges: Iterable[LineageChain],
    matches: Iterable[tuple[str, int, str]],
    statements: Mapping[str, Statement],
) -> list[Flag]:
    """Flag each hop from a step that read an `%include`d file by its name.

    A Flag on each hop from a step that read an `%include`d file found
    by its name, or from a later one. `matches` are the program, line and
    file of each. A hop of a macro, or one placed elsewhere, is flagged.

    Args:
        edges: The hops to check.
        matches: The program, line and file of each `%include` found by name.
        statements: The statements of the program, by id.

    Returns:
        One Flag per hop that reads a file found by its name.
    """
    matches = list(matches)
    flags: dict[str, Flag] = {}
    for edge in edges:
        statement = statements.get(edge.statement_id or "")
        place = statement and statement.location
        names = sorted(
            {
                name
                for file, line, name in matches
                if not place
                or place.path != file
                or place.end_line >= line
                # a macro written above may be called below
                or "macro_" in edge.step_name
            }
        )
        if not names:
            continue
        ident = edge.hop_id or edge.id
        why = (
            f"the job reads {', '.join(names)}, matched by its name in the "
            "macro folders, not by its path"
        )
        flags[ident] = Flag(
            edge_ref(ident), FlagReason.INCLUDE_BY_NAME, why, ""
        )
    return list(flags.values())


def step_ref(step: StepRef) -> str:
    """Return the ref of a step, by position or by metadata Id.

    Args:
        step: The step to name.

    Returns:
        The ref as `step:<job>#<position>` or `step:<job>@<meta id>`.
    """
    if step.position is not None:
        return _ref("step", f"{step.job_id}#{step.position}")
    return _ref("step", f"{step.job_id}@{step.meta_id}")


def parse_ref(ref: str) -> ParsedRef:
    """Take a flag ref apart into its kind, its id and its step.

    Args:
        ref: The ref to parse, as `<kind>:<id>`.

    Returns:
        The kind and id of the ref, and its step when it is a step ref.

    Raises:
        ValueError: When the ref or its step is malformed.
    """
    kind, sep, ident = ref.partition(":")
    if not sep or kind not in _KINDS or not ident:
        raise ValueError(f"malformed flag ref: {ref!r}")
    if kind != "step":
        return ParsedRef(kind, ident)
    job_id, hash_sep, position = ident.partition("#")
    if hash_sep and position.isdigit():
        return ParsedRef(kind, ident, StepRef(job_id, position=int(position)))
    job_id, at_sep, meta_id = ident.partition("@")
    if at_sep and job_id and meta_id:
        return ParsedRef(kind, ident, StepRef(job_id, meta_id=meta_id))
    raise ValueError(f"malformed step ref: {ref!r}")
