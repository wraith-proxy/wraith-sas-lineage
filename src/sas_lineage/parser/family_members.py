"""Names the columns a Column family stands for.

A later step or a log listing gives those names, and this module adds them.
"""

import dataclasses
from collections.abc import Sequence
from typing import cast

from sas_lineage.ids import hop_id
from sas_lineage.models import Column, LineageChain
from sas_lineage.parser.assembly import Assembly
from sas_lineage.parser.extractors._factory import new_column
from sas_lineage.parser.gap_finder import JobTrail

# PROC TRANSPOSE's own columns: the rows never name one of these
_OWN = {"_name_", "_label_"}


def join(
    assembly: Assembly,
    listed: set[tuple[str, str]],
    trails: dict[str, JobTrail],
) -> None:
    """Marks each column only a family can be the origin of as a member.

    Such a column also gets copies of the family's hops.

    Args:
        assembly: Holds the columns and hops, and takes the new ones.
        listed: (table id, name) for each column a log lists.
        trails: The trail of each job.
    """
    columns = assembly.columns
    into: dict[str, list[LineageChain]] = {}
    for edge in assembly.hops:
        into.setdefault(edge.mart_column_id, []).append(edge)
    made: set[str] = set()
    for trail in trails.values():
        made |= trail.dropped
        for write in trail.writes:
            made |= write.made | write.kept | set(write.lost)
            made |= set(write.broken)
    for family in [c for c in columns.values() if c.family]:
        hops = into.get(family.id)
        if not hops or not _alone(family.table_id, hops, trails):
            continue
        for table_id, name in listed:
            if table_id == family.table_id and _fits(name, family):
                column = new_column(table_id, name)
                assembly.add_column(column)
        for column in list(columns.values()):
            if (
                column.table_id != family.table_id
                or column.family
                or column.id in into
                or column.id in made
                or not _fits(column.name, family)
            ):
                continue
            column.member = True
            assembly.add_hops(
                [
                    dataclasses.replace(
                        hop,
                        id=hop_id(hop.job_id, column.id, hop.source_column_id),
                        mart_column_id=column.id,
                    )
                    for hop in hops
                ]
            )
            _feed(column.id, hops, assembly.hops)


def _feed(
    member: str,
    hops: list[LineageChain],
    edges: Sequence[LineageChain],
) -> None:
    """Names the family's write in force for each read of its member.

    The order of the writes was recorded before the member was known.

    Args:
        member: Id of the member column.
        hops: The hops of its family.
        edges: Every hop; those that read the member are filled in.
    """
    for edge in edges:
        if edge.source_column_id != member or edge.fed is None or edge.fed:
            continue
        read = cast("tuple", edge.run)  # a hop that records fed has a run
        earlier = [
            hop.run
            for hop in hops
            if hop.run and hop.run[0] == read[0] and hop.run[1] < read[1]
        ]
        if earlier:
            edge.fed = frozenset({max(earlier)})


def _fits(name: str, family: Column) -> bool:
    """Tells whether a column name belongs to a family.

    A name belongs when it has the family's prefix and suffix, and is not one
    of the columns PROC TRANSPOSE makes itself.

    Args:
        name: The column name.
        family: The Column family, with its prefix and suffix.

    Returns:
        True when the name belongs to the family.
    """
    name = name.lower()
    prefix = family.family["prefix"].lower()
    suffix = family.family["suffix"].lower()
    return (
        name not in _OWN and name.startswith(prefix) and name.endswith(suffix)
    )


def _alone(
    table_id: str,
    hops: list[LineageChain],
    trails: dict[str, JobTrail],
) -> bool:
    """Tells whether only the family's steps write a table.

    Args:
        table_id: The id of the table the family's column is in.
        hops: The hops into the family's column.
        trails: The trail of each job.

    Returns:
        True when no step but the family's writes the table from anywhere
        else.
    """
    steps = {(h.job_id, h.step_name) for h in hops}
    return all(
        (w.job_id, w.step_name) in steps or set(w.sources) == {table_id}
        for trail in trails.values()
        for w in trail.writes
        if w.table_id == table_id
    )
