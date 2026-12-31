"""Which writes of a column each hop's step reads.

A column can be written many times: a table made again, a macro that runs
once per month, a step that rewrites its own table. Only a reader of the
code knows the order they run in; this records it and turns it into hop ids.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from sas_lineage.models import LineageChain

_READS = itertools.count()
# In force beside the runs of a column this reading has not replaced: what
# the table held before is still there.
_BEFORE = (-1, -1)
# In force where the last write of the column took no column.
_NO_COLUMN = (-2, -2)


@dataclass(frozen=True)
class Written:
    """What one run of a step wrote: its table's columns and their hops.

    Each column says whether its earlier value may be left in it.
    """

    table_id: str
    adds_rows: bool
    columns: dict[str, bool]
    edges: Sequence[LineageChain]


def is_same_value(logic: str, column: str) -> bool:
    """Whether a hop passes the column's value on unchanged.

    A blank logic string counts as unchanged.

    Args:
        logic: The SAS expression that sets the column.
        column: The column name the value must match.

    Returns:
        True if logic is blank or only names the column.
    """
    return not logic.strip() or is_copy_of(logic, column)


def is_copy_of(logic: str, column: str) -> bool:
    """Whether logic is the column itself, maybe qualified.

    Args:
        logic: The expression text, possibly with a table prefix.
        column: The column name to compare against, ignoring case.

    Returns:
        True if the bare name equals column, ignoring case.
    """
    bare = re.sub(r"^(?:\w+\.)+", "", logic.strip())
    return bare.casefold() == column.casefold()


def is_replaced(
    column: str,
    logic: str,
    origins: Collection,
    renames: bool,
    reads: Collection[str] = (),
) -> bool:
    """Whether a self-reading step drops the old column.

    A bare name in a step that renames may be the rename, which leaves the old
    value in rows the step does not reach.

    Args:
        column: The column whose old value is in question.
        logic: The expression that writes the column in the step.
        origins: The columns the step reads to make the column, if any.
        renames: Whether the step renames columns.
        reads: Further column names the step reads, if any.

    Returns:
        True if no old value of the column is left.
    """
    if not origins:
        return True
    words = re.findall(r"\w+", logic.casefold())
    if not words or column.casefold() in {*words, *reads}:
        return False
    return not (renames and is_same_value(logic, words[-1]))


def record(steps: Sequence[Sequence[Written]]) -> None:
    """Stamps each hop with its run and the runs in force.

    Each hop is stamped so that a later pass can tell which writes it read.

    Args:
        steps: One reading's steps, in run order, each with its writes per
            table.
    """
    read = next(_READS)
    live: dict[str, set[tuple[int, int]]] = {}
    held: dict[str, set[str]] = {}
    for index, outputs in enumerate(steps):
        # All the tables of one step are read as they were before it.
        for written in outputs:
            for edge in written.edges:
                edge.run = (read, index)
                edge.fed = frozenset(live.get(edge.source_column_id, ()))
        for written in outputs:
            hopped = {e.mart_column_id for e in written.edges}
            rewritten = {
                e.mart_column_id
                for e in written.edges
                if e.source_column_id == e.mart_column_id
            }
            table = held.setdefault(written.table_id, set())
            if not written.adds_rows:
                for column in table - written.columns.keys():
                    live[column] = set()
            table.update(written.columns)
            for column, carried in written.columns.items():
                mine = {(read, index)} if column in hopped else set()
                if written.adds_rows or (carried and column not in rewritten):
                    live[column] = live.get(column, {_BEFORE}) | mine
                else:
                    live[column] = mine or {_NO_COLUMN}


def link(edges: Sequence[LineageChain], intermediate: set[str]) -> set[str]:
    """Sets fed_by on each hop of one job from its writers.

    A kept source not yet written by its step, or only added to, stands for no
    earlier write, so a trail reads every write of it.

    Args:
        edges: The hops of one job, in order, each with its step timing.
        intermediate: Column ids of intermediate tables, followed back through.

    Returns:
        The hop ids whose writer in force cannot be told.
    """
    writers: dict[str, list[LineageChain]] = {}
    for edge in edges:
        writers.setdefault(edge.mart_column_id, []).append(edge)
    fed: dict[str, dict[str, None]] = {}
    unsure: set[str] = set()
    for edge in edges:
        named = fed.setdefault(edge.hop_id, {})
        source = edge.source_column_id
        if source not in intermediate:
            itself = source == edge.mart_column_id
            if edge.fed is None or not (edge.fed or itself):
                continue
            if _BEFORE in edge.fed:
                # A rewrite of added rows has no place after the writes
                # other jobs made.
                if itself and len(edge.fed) > 1:
                    unsure.add(edge.hop_id)
                continue
        found = writers.get(source, [])
        # A hop from elsewhere has no place in this order, so it stays.
        foreign = [
            w
            for w in found
            if edge.fed is None or w.run is None or w.run[0] != edge.run[0]
        ]
        if edge.fed is not None:
            found = [w for w in found if w.run in edge.fed] + foreign
        found = [w for w in found if w.hop_id != edge.hop_id]
        named.update(dict.fromkeys(w.hop_id for w in found))
        edge.fed_by_no_column = not found and _NO_COLUMN in (edge.fed or ())
        if foreign and len({w.run or w.step_name for w in found}) > 1:
            unsure.add(edge.hop_id)
    for edge in edges:
        edge.fed_by = list(fed[edge.hop_id])
    return unsure


def distances(
    terminal: str,
    last: Sequence[LineageChain],
    by_hop: dict[str, LineageChain],
    intermediate: set[str],
) -> tuple[dict[str, int], set[str]]:
    """Ranks hops by their longest distance from the last hops.

    A chain stops at a kept column, so writes behind one are followed only for
    the terminal and for a table that rewrites itself. Cycles among writes are
    cut and reported.

    Args:
        terminal: The column id the trail ends at.
        last: The hops at the end of the trail, where distance starts.
        by_hop: Every hop of the job, keyed by its id.
        intermediate: Column ids of intermediate tables, followed back through.

    Returns:
        The distance of each hop, and the hop ids where a cycle was cut.
    """

    def behind(hop: str) -> Sequence[str]:
        """Lists the earlier hops whose writes a hop depends on.

        Only the terminal and rewriting tables are followed back; other kept
        columns stop the trail.

        Args:
            hop: The hop id whose earlier writes are wanted.

        Returns:
            The fed_by hop ids when followed, otherwise an empty sequence.
        """
        edge = by_hop[hop]
        source = edge.source_column_id
        if source in intermediate or source in (terminal, edge.mart_column_id):
            return edge.fed_by
        return ()

    state: dict[str, bool] = {}  # hop id -> still being walked
    done: list[str] = []
    cut: set[tuple[str, str]] = set()
    for start in last:
        if start.hop_id in state:
            continue
        state[start.hop_id] = True
        stack = [(start.hop_id, iter(behind(start.hop_id)))]
        while stack:
            hop, rest = stack[-1]
            earlier = next(rest, None)
            if earlier is None:
                stack.pop()
                state[hop] = False
                done.append(hop)
            elif earlier not in state:
                state[earlier] = True
                stack.append((earlier, iter(behind(earlier))))
            elif state[earlier]:
                cut.add((hop, earlier))
    order = {e.hop_id: 1 for e in last}
    for hop in reversed(done):
        for earlier in behind(hop):
            if (hop, earlier) not in cut:
                order[earlier] = max(order.get(earlier, 1), order[hop] + 1)
    return order, {hop for hop, _ in cut}
