"""The trail of a column, back to its ultimate sources.

The one place in Python that walks a trail. It reads a provenance document
(`provenance.json` as a dict) and nothing else:

    trail = Tracer(document).trail(column_id)

Hops are followed column by column. At a Gap the trail goes on table by
table where the Gap knows the table; where it does not, the end is unknown
and the trail has no percentage.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Hop:
    """One step of the trail; `row` is its `lineage_chain` row.

    The row includes the job, the expression and the Statement's id.
    """

    distance: int
    target_column_id: str
    source_column_id: str
    row: dict


@dataclass(frozen=True)
class TrailGap:
    """A Gap on the trail, `distance` hops from the column asked for."""

    distance: int
    gap: dict


@dataclass(frozen=True)
class TableHop:
    """A step past a Gap, where only the tables are known."""

    distance: int
    target_table_id: str
    source_table_id: str


@dataclass
class Trail:
    """What is behind one column, nearest first.

    `source_column_ids` are its ultimate sources; past a Gap only the
    `source_table_ids` are known. `generated_column_ids` are the columns
    made from nothing read, where a trail ends too; `confirmed_column_ids`
    are those of them that a person's answer says are made.
    """

    column_id: str
    hops: list[Hop] = field(default_factory=list)
    gaps: list[TrailGap] = field(default_factory=list)
    table_hops: list[TableHop] = field(default_factory=list)
    source_column_ids: list[str] = field(default_factory=list)
    source_table_ids: list[str] = field(default_factory=list)
    generated_column_ids: list[str] = field(default_factory=list)
    confirmed_column_ids: list[str] = field(default_factory=list)
    end_unknown: bool = False

    @property
    def _missed(self) -> int:
        """Count of places where a trail breaks or is unstated.

        Returns:
            Sum of hops with no Statement, gaps with a reason other than
            no_statement, and table hops.
        """
        unstated = sum(h.row["statement_id"] is None for h in self.hops)
        broken = sum(g.gap["reason"] != "no_statement" for g in self.gaps)
        return unstated + broken + len(self.table_hops)

    @property
    def complete(self) -> bool:
        """Every hop is known, with its Statement, to the very end."""
        return not (self.end_unknown or self.gaps or self._missed)

    @property
    def percent(self) -> int | None:
        """Hops found with their Statement, rounded down; None if unknown.

        They count the hops the trail is known to have. It is None when an end
        is unknown. Nobody can say how many hops are behind it.
        """
        if self.end_unknown:
            return None
        found = sum(h.row["statement_id"] is not None for h in self.hops)
        whole = found + self._missed
        return 100 * found // whole if whole else 100


class Tracer:
    """Every trail of one document; the document is indexed once."""

    def __init__(self, document: dict) -> None:
        """Indexes a lineage document for trail queries.

        Args:
            document: Parsed lineage document with columns, tables, jobs, gaps
                and lineage rows.
        """
        self._table_of = {c["id"]: c["table_id"] for c in document["columns"]}
        self._families = {
            c["id"] for c in document["columns"] if c.get("family")
        }
        self._working = {
            t["id"] for t in document["tables"] if t["is_intermediate"]
        }
        self._generated = {
            c["id"]: c["generated_in"]
            for c in document["columns"]
            if c.get("generated_in")
        }
        self._confirmed = {
            c["id"]: c["person_confirmed_in"]
            for c in document["columns"]
            if c.get("person_confirmed_in")
        }
        self._making = {self._table_of[c] for c in self._generated}
        self._feeders = _feeders(document["lineage_chain"])
        self._hops = {
            row["hop_id"]: row
            for rows in self._feeders.values()
            for row in rows
        }
        self._gaps: dict[str, list[dict]] = {}
        # Table to the tables behind it; None stands for an unknown one.
        self._behind: dict[str, dict[str | None, None]] = {}
        self._gap_tables = {g["table_id"] for g in document.get("gaps", ())}
        for gap in document.get("gaps", ()):
            self._gaps.setdefault(
                gap["column_id"] or gap["table_id"], []
            ).append(gap)
            if gap["reason"] != "no_statement":
                self._join(gap["table_id"], gap["source_table_ids"] or [None])
        for edge in document["table_lineage"]:
            self._join(edge["target_table_id"], [edge["source_table_id"]])
        for target, feeders in self._feeders.items():
            self._join(
                self._table_of[target],
                [self._table_of[row["source_column_id"]] for row in feeders],
            )
        for job in document["jobs"]:
            for table in job.get("outputs", ()):
                self._join(table, sorted(job.get("inputs", ())))

    def _join(self, target: str, sources: list) -> None:
        """Records that a target table is built from source tables.

        Args:
            target: Table that is written.
            sources: Tables it is built from; the target itself is left out.
        """
        behind = self._behind.setdefault(target, {})
        behind.update(dict.fromkeys(s for s in sources if s != target))

    def written_tables(self) -> set[str]:
        """Lists permanent tables that some step writes.

        Returns:
            Set of permanent table IDs that something writes.
        """
        written = self._behind.keys() | self._making | self._gap_tables
        return written - self._working

    def final_tables(self) -> set[str]:
        """Written permanent tables no other permanent table reads.

        A permanent table read only through temporary tables still counts as
        read.

        Returns:
            Set of permanent table IDs that no later step reads on.
        """
        read: set[str] = set()
        for table, behind in self._behind.items():
            if table in self._working:
                continue
            seen, stack = set(behind), list(behind)
            while stack:
                source = stack.pop()
                if source in self._working:
                    new = self._behind.get(source, {}).keys() - seen
                    seen |= new
                    stack += new
            read |= seen - {table}
        return self.written_tables() - read

    def last_working_tables(self) -> set[str]:
        """Temporary tables that nothing later is made from.

        A reader that feeds back into the table does not count as later use.

        Returns:
            Set of temporary table IDs that end their chain of use.
        """
        readers: dict[str | None, set[str]] = {}
        for target, behind in self._behind.items():
            for source in behind:
                readers.setdefault(source, set()).add(target)

        def made_from(table: str) -> set[str]:
            """Lists tables made, directly or not, from a table.

            Args:
                table: Table to start from.

            Returns:
                Set of tables made from it, directly or through others.
            """
            seen, stack = set(), [table]
            while stack:
                new = readers.get(stack.pop(), set())
                stack += new - seen
                seen |= new
            return seen

        later = {t: made_from(t) for t in self._behind if t in self._working}
        return {
            t
            for t, readers in later.items()
            if all(t in later.get(r, ()) for r in readers)
        }

    def trail(self, column_id: str, job_id: str | None = None) -> Trail:
        """Traces a column back to its ultimate sources.

        With a job ID, only what that job does is traced, so the trail ends at
        the first permanent column or table.

        Args:
            column_id: Column whose trail is traced.
            job_id: Job to restrict the trail to, or None for every job.

        Returns:
            Trail of hops, gaps, and the sources and tables it reaches.
        """

        def mine(row: dict) -> bool:
            """Whether a row belongs to the job being traced.

            Args:
                row: Lineage row to test.

            Returns:
                True when no job is chosen, or when the row belongs to the
                chosen job.
            """
            return job_id in (None, row["job_id"])

        def ends_here(table: str) -> bool:
            """Whether a single job's trail stops at this table.

            A permanent table ends a trail that is limited to one job.

            Args:
                table: Table to test.

            Returns:
                True when a job is chosen and the table is not temporary.
            """
            return job_id is not None and table not in self._working

        trail = Trail(column_id)
        # A column, with the writes of it in force where it is read; None
        # for all of them, at the start and where jobs meet.
        queue = deque([(column_id, None, 0)])
        seen = {(column_id, None)}
        shown: set[str] = set()
        tables: dict[str, int] = {}

        def add(found: list, item: str) -> None:
            """Appends an item to a list unless it is already there.

            Args:
                found: List to add the item to.
                item: Column ID to add.
            """
            if item not in found:
                found.append(item)

        while queue:
            column, writes, distance = queue.popleft()
            at = distance + 1
            if column != column_id and ends_here(self._table_of[column]):
                add(trail.source_column_ids, column)
                continue
            if writes is None:
                feeders = self._last_writes(column)
            else:
                feeders = [self._hops[hop] for hop in writes]
            feeders = list(filter(mine, feeders))
            for row in feeders:
                if row["hop_id"] in shown:
                    continue
                shown.add(row["hop_id"])
                source = row["source_column_id"]
                trail.hops.append(Hop(at, column, source, row))
                before = tuple(row["fed_by"])
                # A kept column may be written by another job too.
                if (
                    not before
                    and not row.get("fed_by_no_column")
                    and self._table_of[source] not in self._working
                ):
                    before = None
                if (source, before) not in seen:
                    seen.add((source, before))
                    queue.append((source, before, at))
            gaps = list(filter(mine, self._gaps.get(column, ())))
            of_table = self._gaps.get(self._table_of[column], ())
            if not (gaps or feeders):
                gaps = list(filter(mine, of_table))
            elif column in self._families:
                gaps += [
                    g
                    for g in filter(mine, of_table)
                    if g["reason"] == "dynamic_column_name"
                ]
            for gap in gaps:
                if any(g.gap is gap for g in trail.gaps):
                    continue
                trail.gaps.append(TrailGap(at, gap))
                if gap["reason"] == "no_statement":
                    continue
                for table in gap["source_table_ids"]:
                    tables.setdefault(table, at)
                if not gap["source_table_ids"]:
                    trail.end_unknown = True
            made_in = self._generated.get(column, ())
            if made_in and job_id in (None, *made_in):
                add(trail.generated_column_ids, column)
                by_person = self._confirmed.get(column, ())
                if by_person and job_id in (None, *by_person):
                    add(trail.confirmed_column_ids, column)
            elif gaps:
                continue
            elif self._feeds_itself(column):
                add(trail.source_column_ids, column)
            elif not feeders:
                trail.end_unknown = True
        self._by_table(trail, tables, ends_here)
        if not (
            trail.source_column_ids
            or trail.source_table_ids
            or trail.generated_column_ids
        ):
            trail.end_unknown = True
        return trail

    def _last_writes(self, column: str) -> list[dict]:
        """Lists the writes of a column that no other write reads.

        Args:
            column: Column whose writes are listed.

        Returns:
            Those writes, or all writes when every one is read by another.
        """
        rows = self._feeders.get(column, [])
        read = {hop for row in rows for hop in row["fed_by"]}
        return [r for r in rows if r["hop_id"] not in read] or rows

    def open_gaps(self, columns: list[str]) -> list[dict]:
        """Table Gaps that none of the given columns' trails show.

        Other columns of such a table are not known, so these Gaps are shown on
        their own.

        Args:
            columns: Columns whose tables are checked.

        Returns:
            Gaps on those tables that no listed column's trail shows.
        """
        shown = {
            g.gap["id"] for column in columns for g in self.trail(column).gaps
        }
        tables = dict.fromkeys(self._table_of[c] for c in columns)
        return [
            gap
            for table in tables
            for gap in self._gaps.get(table, ())
            if gap["id"] not in shown
        ]

    def past(self, gap: dict) -> tuple[list[str], bool]:
        """Finds the permanent tables a Gap's trail leads to.

        It also reports whether an end behind the Gap is unknown.

        Args:
            gap: Gap record whose trail is followed.

        Returns:
            Pair of the permanent table IDs reached and a flag for an unknown
            end.
        """
        trail = Trail(gap["column_id"] or gap["table_id"])
        self._by_table(
            trail,
            dict.fromkeys(gap["source_table_ids"], 0),
            lambda table: table not in self._working,
        )
        found = bool(gap["source_table_ids"]) and not trail.end_unknown
        return trail.source_table_ids, not found

    def _feeds_itself(self, column: str) -> bool:
        """Whether a column has nothing behind it but itself.

        It has no hop, or its hops only lead back to it through temporary
        tables.

        Args:
            column: Column to check.

        Returns:
            True when nothing but the column itself lies behind it.
        """
        if self._table_of[column] in self._working:
            return False
        seen, stack = {column}, [column]
        while stack:
            for row in self._feeders.get(stack.pop(), ()):
                source = row["source_column_id"]
                if source in seen:
                    continue
                if self._table_of[source] not in self._working:
                    return False
                if source not in self._feeders:
                    return False
                seen.add(source)
                stack.append(source)
        return True

    def _by_table(
        self, trail: Trail, tables: dict, ends_here: Callable[[str], bool]
    ) -> None:
        """Adds the table hops behind some tables to a trail.

        Args:
            trail: Trail to add table hops and sources to.
            tables: Tables to start from, mapped to the distance at which each
                was reached.
            ends_here: Function telling whether a table ends the walk at that
                table.
        """
        queue = deque(tables)
        while queue:
            table = queue.popleft()
            at = tables[table] + 1
            behind = {} if ends_here(table) else self._behind.get(table, {})
            for source in behind:
                if source is None:
                    trail.end_unknown = True
                    continue
                trail.table_hops.append(TableHop(at, table, source))
                if source not in tables:
                    tables[source] = at
                    queue.append(source)
            if behind:
                continue
            if table in self._working:
                trail.end_unknown |= table not in self._making
            else:
                trail.source_table_ids.append(table)


def _feeders(chain: list[dict]) -> dict[str, list[dict]]:
    """Maps each column to the rows that feed it, once each.

    A row names the column its chain ends at; a hop that others read feeds
    their source.

    Args:
        chain: Lineage rows, each naming one hop and the hops that feed it.

    Returns:
        Each target column mapped to the list of rows that feed it.
    """
    chains: dict[tuple[str, str], list[dict]] = {}
    for row in chain:
        key = (row["job_id"], row["mart_column_id"])
        chains.setdefault(key, []).append(row)
    feeders: dict[str, dict[str, dict]] = {}
    for (_, terminal), rows in chains.items():
        targets: dict[str, dict[str, None]] = {}
        for row in rows:
            for earlier in row["fed_by"]:
                targets.setdefault(earlier, {})[row["source_column_id"]] = None
        for row in rows:
            for target in targets.get(row["hop_id"], (terminal,)):
                feeders.setdefault(target, {})[row["hop_id"]] = row
    return {target: list(rows.values()) for target, rows in feeders.items()}
