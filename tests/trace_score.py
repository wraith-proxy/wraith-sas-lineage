"""The score of a trace against the answer key (`test_trace_score.py`).

A hop is (job, source column, target column), both columns in permanent
tables or files. The trail of a mart column is every hop behind it in the
ANSWER KEY, back to the ultimate sources, so a break in the tool's output
cannot hide the hops past it: each counts on its own. Mart columns are those
the MART jobs write.

- hops: the distinct hops on all the trails that the tool has, with a
  Statement. A hop through WORK tables needs one on every step.
- invented: the tool's hops into a column on a trail that the key lacks.
- fully traced: the output has the column, every hop on its trail is found,
  none into the trail is invented, and the tool shows a Gap on it exactly
  where the key's `gaps` say one is right. A column
  with no source has no hops. The hops are checked against the key first, so
  a Gap the tool fails to show cannot raise the number.
- right source: walking the tool's own hops back, Statement or not, ends at
  the same columns as walking the key's. A trail ends at a column nothing
  but itself feeds, so a generated column or a literal is its own end. The
  output must have the column.
"""

import re
import warnings
from typing import NamedTuple

from sas_lineage.ids import hop_id
from sas_lineage.trace import Tracer

Hop = tuple[str, str, str]

# The key names a file by its logical name; the tool by the path read, whose
# date is only resolved with a log.
_UNRESOLVED = re.escape("%sysfunc(today(), yymmddn8.)")
FILES = {
    rf"naptan_stops_(\d{{8}}|{_UNRESOLVED})\.csv": "FILE:STOPS",
    r"noc_operators\.csv": "FILE:OPERATORS",
}


class Trace(NamedTuple):
    """What the tool says: its hops, each with whether it has a Statement,
    its permanent columns, and those whose trail it says is broken."""

    hops: dict[Hop, bool]
    columns: set[str]
    gaps: set[str] = frozenset()
    # tables a macro that was not supplied stands before
    unsupplied: set[str] = frozenset()


def file_ref(path: str) -> str | None:
    """The key's name for the file at `path`."""
    base = path.rsplit("/", 1)[-1]
    return next(
        (ref for name, ref in FILES.items() if re.fullmatch(name, base)),
        None,
    )


def score(key: dict, trace: Trace, only: set[str] | None = None) -> dict:
    """Each number as (found, out of), and the count of invented hops."""
    tool = trace.hops
    truth = [
        (job, source, column["to"])
        for job, spec in key["jobs"].items()
        for column in spec["columns"]
        for source in column["from"]
    ]
    marts = sorted(
        {
            column["to"]
            for job, spec in key["jobs"].items()
            if job.startswith("MART_")
            for column in spec["columns"]
            if only is None or column["to"] in only
        }
    )
    right_gaps = {
        gap["to"]
        for spec in key["jobs"].values()
        for gap in spec.get("gaps", ())
    }
    key_feeders, tool_feeders = _feeders(truth), _feeders(tool)
    found = {hop for hop, stated in tool.items() if stated}
    trails = {mart: _walk(mart, key_feeders) for mart in marts}
    on_trails = set().union(*(reached for reached, _ in trails.values()))
    invented = {hop for hop in tool.keys() - set(truth) if hop[2] in on_trails}
    hops: set[Hop] = set()
    traced = sourced = 0
    for mart, (reached, ends) in trails.items():
        trail = {hop for hop in truth if hop[2] in reached}
        hops |= trail
        if mart not in trace.columns:
            continue
        # Fully traced: all of the trail found, nothing invented into it,
        # and the Gaps along it those the key says are right.
        traced += (
            trail <= found
            and not any(h[2] in reached for h in invented)
            and reached & trace.gaps == reached & right_gaps
        )
        sourced += _walk(mart, tool_feeders)[1] == ends
    return {
        "hops": (len(hops & found), len(hops)),
        "fully traced": (traced, len(marts)),
        "right source": (sourced, len(marts)),
        "invented": len(invented),
    }


def _feeders(hops) -> dict[str, set[str]]:
    feeders: dict[str, set[str]] = {}
    for _job, source, target in hops:
        feeders.setdefault(target, set()).add(source)
    return feeders


def _walk(column: str, feeders: dict) -> tuple[set[str], set[str]]:
    """Every column behind `column`, itself included, and the trail's ends."""
    reached, stack = {column}, [column]
    while stack:
        new = feeders.get(stack.pop(), set()) - reached
        reached |= new
        stack += new
    return reached, {c for c in reached if feeders.get(c, set()) <= {c}}


def read_trace(provenance: dict) -> Trace:
    """The trace in a `provenance.json`: its hops between permanent columns,
    each with whether every step of it has a Statement, those columns, and
    the ones whose trail is not complete."""
    tables = {t["id"]: t for t in provenance["tables"]}
    jobs = {j["id"]: j["name"] for j in provenance["jobs"]}
    names = {}
    for column in provenance["columns"]:
        table = tables[column["table_id"]]
        if table["is_intermediate"]:
            continue
        owner = f"{table['libref']}.{table['name']}"
        if table["libref"] == "FILE":
            owner = file_ref(table["name"]) or owner
        names[column["id"]] = f"{owner}.{column['name']}".upper()
    permanent = names.__contains__

    chains: dict[tuple[str, str], list[dict]] = {}
    for row in provenance["lineage_chain"]:
        chains.setdefault((row["job_id"], row["mart_column_id"]), []).append(
            row
        )
    hops: dict[Hop, bool] = {}
    for (job, terminal), rows in chains.items():
        if not permanent(terminal):
            continue
        steps = _steps(job, terminal, rows)
        stated = {
            target: {(src, ok) for src, ok in pairs if ok}
            for target, pairs in steps.items()
        }
        for graph, has_statement in ((steps, False), (stated, True)):
            for source in _sources(terminal, graph, permanent):
                hop = (jobs[job], names[source], names[terminal])
                hops[hop] = hops.get(hop, False) or has_statement
    tracer = Tracer(provenance)
    gaps = set()
    for ident, name in names.items():
        trail = tracer.trail(ident)
        answered = trail.confirmed_column_ids or any(
            hop.row["evidence"] == "person_confirmed" for hop in trail.hops
        )
        if answered or not trail.complete:
            gaps.add(name)
    unsupplied = {
        f"{table['libref']}.{table['name']}".upper()
        for gap in provenance["gaps"]
        if gap["reason"] == "macro_not_supplied"
        for table in [tables[gap["table_id"]]]
    }
    return Trace(hops, set(names.values()), gaps, unsupplied)


def _steps(job: str, terminal: str, rows: list[dict]) -> dict:
    """Target column to its (source column, has a Statement) pairs. A row
    names no target; its hop id says which of the chain's columns it is."""
    targets = {terminal} | {row["source_column_id"] for row in rows}
    steps: dict[str, set[tuple[str, bool]]] = {}
    for row in rows:
        source = row["source_column_id"]
        matched = [
            target
            for target in targets
            if row["hop_id"]
            in {
                hop_id(job, target, source, writer)
                for writer in (None, *range(len(rows)))
            }
        ]
        assert matched, f"no target for {row['hop_id']}"
        for target in matched:
            pair = (source, row["statement_id"] is not None)
            # A hop a person's answer gave was not found by the tool.
            if row["evidence"] != "person_confirmed":
                steps.setdefault(target, set()).add(pair)
    return steps


def _sources(terminal: str, steps: dict, permanent) -> set[str]:
    """The permanent columns a job reads to fill `terminal`."""
    found: set[str] = set()
    seen: set[str] = set()
    stack = [terminal]
    while stack:
        for source, _ in steps.get(stack.pop(), ()):
            if permanent(source):
                found.add(source)
            elif source not in seen:
                seen.add(source)
                stack.append(source)
    return found


def behind_macro(key: dict, trace: Trace) -> int:
    """The mart columns not fully traced whose trail, in the answer key,
    goes through a table a macro that was not supplied stands before."""
    truth = [
        (job, source, column["to"])
        for job, spec in key["jobs"].items()
        for column in spec["columns"]
        for source in column["from"]
    ]
    feeders = _feeders(truth)
    marts = {
        column["to"]
        for job, spec in key["jobs"].items()
        if job.startswith("MART_")
        for column in spec["columns"]
    }
    return sum(
        any(
            ref.rsplit(".", 1)[0] in trace.unsupplied
            for ref in _walk(mart, feeders)[0]
        )
        # scored alone, the column says whether it is fully traced
        and not score(key, trace, {mart})["fully traced"][0]
        for mart in marts
    )


def describe(inputs: str, now: dict, behind: int | None = None) -> str:
    """The score as one line."""
    numbers = ", ".join(
        f"{what} {found} of {total} ({100 * found / total:.1f}%)"
        for what, (found, total) in _counts(now).items()
    )
    line = f"{inputs}: {numbers}, invented hops {now['invented']}"
    if behind is None:
        return line
    found, total = now["fully traced"]
    return (
        f"{line}, untraced behind a macro not supplied "
        f"{behind} of {total - found}"
    )


def _counts(now: dict) -> dict[str, tuple[int, int]]:
    return {what: n for what, n in now.items() if what != "invented"}


def check(inputs: str, now: dict, recorded: dict) -> None:
    """Fail on a fall from `recorded`, warn on a rise."""
    # How much better each recorded number is now.
    gains = [recorded["invented"] - now["invented"]]
    for what, (found, total) in _counts(now).items():
        was_found, was_missed = recorded[what]
        gains += [found - was_found, was_missed - (total - found)]
    report = describe(inputs, now)
    assert min(gains) >= 0, f"worse than recorded {recorded}. Now {report}"
    if max(gains) > 0:
        warnings.warn(f"risen, record it in trace_score.json. Now {report}")
