"""Build and parse every Flag `ref_id`; the one home of the ref format.

A ref is `<kind>:<id>`, split on the first colon and matched exactly.
Producers pass facts (an id, a `StepRef`) and get the string back;
consumers parse it back to facts. Nothing else writes or slices a ref.
"""

from __future__ import annotations

from dataclasses import dataclass

from sas_lineage.models import FlagReason

__all__ = [
    "FlagReason",
    "ParsedRef",
    "StepRef",
    "column_ref",
    "edge_ref",
    "flow_ref",
    "job_ref",
    "parse_ref",
    "step_ref",
    "table_ref",
]

_KINDS = frozenset({"column", "table", "job", "step", "flow", "edge"})


@dataclass(frozen=True)
class StepRef:
    """A step of a job: a code step by position, or a metadata step by Id.

    The two never alias: DI steps and code blocks are not 1:1.
    """

    job_id: str
    position: int | None = None
    meta_id: str | None = None

    def __post_init__(self) -> None:
        if (self.position is None) == (self.meta_id is None):
            raise ValueError("StepRef needs exactly one of position/meta_id")


@dataclass(frozen=True)
class ParsedRef:
    kind: str
    id: str
    step: StepRef | None = None


def _ref(kind: str, ident: str) -> str:
    return f"{kind}:{ident}"


def column_ref(column_id: str) -> str:
    return _ref("column", column_id)


def table_ref(table_id: str) -> str:
    return _ref("table", table_id)


def job_ref(job_id: str) -> str:
    return _ref("job", job_id)


def flow_ref(flow_id: str) -> str:
    return _ref("flow", flow_id)


def edge_ref(hop_id: str) -> str:
    return _ref("edge", hop_id)


def step_ref(step: StepRef) -> str:
    if step.position is not None:
        return _ref("step", f"{step.job_id}#{step.position}")
    return _ref("step", f"{step.job_id}@{step.meta_id}")


def parse_ref(ref: str) -> ParsedRef:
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
