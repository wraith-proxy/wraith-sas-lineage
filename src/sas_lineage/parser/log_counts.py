"""The column counts a SAS log states, against the columns listed.

SAS writes one count each time it makes or appends to a table. The counts
of a table are tied to its writes in the order both come in. Where their
numbers differ, a count cannot be tied to one write.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from sas_lineage.parser import patterns


@dataclass(frozen=True)
class ColumnNote:
    """One column count the log states for a table.

    Attributes:
        table: LIBREF.NAME, as the log writes it.
        columns: The number of columns the log says the table has.
        appended: Whether the count is of the table appended to.
    """

    table: str  # LIBREF.NAME, as the log writes it
    columns: int
    appended: bool  # the count is of the table appended to


def column_notes(log_text: str) -> list[ColumnNote]:
    """Reads every column count of a SAS log, in log order.

    Args:
        log_text: The full text of the SAS log.

    Returns:
        One note per count, marked as appended where the log announced an
        append to that table just before it.
    """
    notes, appended = [], set()
    for found in patterns.LOG_COLUMNS_OR_APPEND.finditer(log_text):
        if base := found["base"]:
            appended.add(base.upper())
            continue
        table = (found["data"] or found["sql"]).upper()
        notes.append(ColumnNote(table, int(found["n"]), table in appended))
        appended.discard(table)
    return notes


@dataclass(frozen=True)
class Differs:
    """A column count from the log that the listed columns do not match.

    Attributes:
        table_id: The table the count is of.
        write: The position of the write, when one can be named.
        wrote: The number of columns the log says SAS wrote.
        listed: The number of columns the tool has listed for it.
    """

    table_id: str
    write: int | None  # the position of the write, when one can be named
    wrote: int
    listed: int

    def __str__(self) -> str:
        """Describes the mismatch in words.

        Returns:
            The log's count set against the columns listed.
        """
        return (
            f"the log says SAS wrote {self.wrote} columns to it, and "
            f"{self.listed} are listed"
        )


def check(
    counts: Sequence[tuple[str, int, bool]],
    tables: Sequence[str],
    listed: Callable[[int], int],
    total: Callable[[str], int],
    hopped: set[str],
) -> tuple[list[Differs], set[int]]:
    """Finds the logged column counts that differ from the columns listed.

    Counts are tied to the writes of a table in order, where their numbers
    agree. A count is compared with the whole table when it is of an append,
    and with one write otherwise. Where the numbers of counts and writes of a
    table differ, a count cannot be tied to one write, so only the last
    write or the whole table is compared.

    Args:
        counts: The (table id, columns, appended) of each count, in log
            order.
        tables: The table of each write of the job, in run order.
        listed: The number of columns listed for the write at a position.
        total: The number of columns listed for the whole table.
        hopped: The tables the job gives a hop.

    Returns:
        The counts that differ, and the positions of the writes whose count
        is the same.
    """
    by_table: dict[str, list[tuple[int, bool]]] = {}
    for table, wrote, appended in counts:
        by_table.setdefault(table, []).append((wrote, appended))
    differs: list[Differs] = []
    same: set[int] = set()
    for table, noted in by_table.items():
        writes = [i for i, t in enumerate(tables) if t == table]
        if len(writes) == len(noted):
            for write, (wrote, appended) in zip(writes, noted):
                have = total(table) if appended else listed(write)
                if wrote == have:
                    same.add(write)
                else:
                    differs.append(Differs(table, write, wrote, have))
            continue
        if not writes:
            # hops and no write seen: only the whole table can be compared.
            # A table the job gives no hop, such as DI's own staging
            # tables, has no trail that could look complete.
            if table in hopped:
                have = total(table)
                differs += [
                    Differs(table, None, wrote, have)
                    for wrote, _ in noted
                    if wrote != have
                ]
            continue
        sizes = {listed(i) for i in writes}
        last = writes[-1]
        for wrote, appended in noted:
            have = total(table) if appended else listed(last)
            if wrote != have and (appended or wrote not in sizes):
                differs.append(Differs(table, last, wrote, have))
    return differs, same
