"""The trails that end in a temporary column, which the events leave out.

They are the ones `sas-trace` shows, taken from provenance.json and shaped
as JobEvents so the viewer data reads them like any other.
"""

from __future__ import annotations

from collections import Counter

from sas_lineage.openlineage.column_lineage import build_facets
from sas_lineage.openlineage.wraith_facets import (
    PRODUCER,
    DatasetFacets,
    FlagRouter,
    statements_facet,
)
from sas_lineage.trace import Tracer


class WorkTrails:
    """What the temporary tables of one provenance document add.

    A temporary table is shown when a trail ends in it, or it has a Gap, or
    a trail shown starts in it. Where two share a name, each is named with
    its job.
    """

    def __init__(self, provenance: dict) -> None:
        """Builds a view of provenance with temporaries as permanent.

        Temporary tables are shaped like permanent ones, so their trails match
        the rest.

        Args:
            provenance: The provenance record of one extract run.
        """
        self._temporary = {
            t["id"] for t in provenance["tables"] if t["is_intermediate"]
        }
        self._table_of = {
            c["id"]: c["table_id"] for c in provenance["columns"]
        }
        self._jobs = {j["id"]: j["name"] for j in provenance["jobs"]}
        self._gaps = provenance.get("gaps", [])
        names = _names(provenance, self._temporary, self._jobs)
        rows = [
            row
            for row in provenance["lineage_chain"]
            if self._table_of[row["mart_column_id"]] in self._temporary
        ]
        # As if permanent, so their trails are shaped like any other.
        self._view = provenance | {
            "tables": [
                t | {"name": names[t["id"]], "is_intermediate": False}
                if t["id"] in self._temporary
                else t
                for t in provenance["tables"]
            ],
            "lineage_chain": rows,
        }
        self._tables = {
            t["id"]: f"{t['libref']}.{t['name']}" for t in self._view["tables"]
        }
        #: The names of the temporary tables shown, as datasets.
        self.names: set[str] = set()
        #: Plain names that stand for several tables, each shown apart.
        self.shared = {
            f"{t['libref']}.{t['name']}"
            for t in provenance["tables"]
            if t["id"] in self._temporary and names[t["id"]] != t["name"]
        }
        self._tracer = Tracer(provenance)
        #: The JobEvents to read beside the others.
        self.events = self._events(rows)
        #: (Gap id, table, column); the column is None for the table's own.
        self.gaps = self._placed_gaps()
        #: The name shown for the table of each Gap on a temporary one.
        self.gap_tables = {
            g["id"]: self._tables[g["table_id"]]
            for g in self._gaps
            if g["table_id"] in self._temporary
        }

    def _events(self, rows: list[dict]) -> list[dict]:
        """Builds JobEvents for the jobs that write the shown tables.

        Each event lists the datasets a job reads and writes, with their
        facets.

        Args:
            rows: The lineage_chain rows whose target column is in a temporary
                table.

        Returns:
            One JobEvent dict per job that writes a shown table.
        """
        facets = build_facets(self._view, "", PRODUCER)
        router = FlagRouter(self._view)
        written: dict[str, set[str]] = {}
        read: dict[str, set[str]] = {}
        for row in rows:
            job = row["job_id"]
            written.setdefault(job, set()).add(
                self._table_of[row["mart_column_id"]]
            )
        for column in self._view["columns"]:
            if column["table_id"] in self._temporary:
                for job in column.get("generated_in", ()):
                    written.setdefault(job, set()).add(column["table_id"])
        by_name = {name: t for t, name in self._tables.items()}
        for job, datasets in facets.items():
            for fields in datasets.values():
                for field in fields["fields"].values():
                    for source in field["inputFields"]:
                        table = by_name[source["name"]]
                        read.setdefault(job, set()).add(table)
                        # A trail starts in it, so its columns are shown.
                        if table in self._temporary:
                            written.setdefault(job, set()).add(table)

        events = []
        for job in self._view["jobs"]:
            outputs = written.get(job["id"], set())
            if not outputs:
                continue
            made, confirmed = self._made(job["id"], outputs)
            dataset = DatasetFacets(
                self._view, job["id"], router, made, confirmed
            )
            statements = statements_facet(self._view, job)
            lineage = facets.get(job["id"], {})
            self.names |= {self._tables[t] for t in outputs}
            events.append(
                {
                    "job": {
                        "name": job["name"],
                        "facets": {"wraith_statements": statements}
                        if statements
                        else {},
                    },
                    "inputs": [
                        {"name": self._tables[t]}
                        for t in sorted(read.get(job["id"], ()))
                    ],
                    "outputs": [
                        {
                            "name": self._tables[t],
                            "facets": {
                                "wraith_dataset": dataset.for_table(t, True)
                            }
                            | (
                                {"columnLineage": lineage[self._tables[t]]}
                                if self._tables[t] in lineage
                                else {}
                            ),
                        }
                        for t in sorted(outputs, key=self._tables.__getitem__)
                    ],
                }
            )
        return events

    def _made(self, job_id: str, tables: set) -> tuple[set, set]:
        """Finds columns a job makes outright, and confirmed ones.

        Of the columns in `tables`, those the job makes from nothing it reads,
        and those resting on a person's answer.

        Args:
            job_id: The job whose trails are traced.
            tables: The tables whose columns are checked.

        Returns:
            A pair of sets: the columns made from nothing read, and those
            confirmed by a person.
        """
        made, confirmed = set(), set()
        for column, table in self._table_of.items():
            if table in tables:
                trail = self._tracer.trail(column, job_id)
                if trail.complete and not trail.source_column_ids:
                    made.add(column)
                if trail.confirmed_column_ids:
                    confirmed.add(column)
        return made, confirmed

    def _placed_gaps(self) -> list[tuple[str, str, str | None]]:
        """Lists where Gaps sit on temporary tables and their columns.

        The Gaps on the temporary tables themselves, and those on the trail of
        each temporary column shown.

        Returns:
            Tuples of Gap id, table name and column name, where the column is
            None for the table's own Gap.
        """
        found = [
            (g["id"], self._tables[g["table_id"]], None)
            for g in self._gaps
            if g["table_id"] in self._temporary and g["column_id"] is None
        ]
        self.names |= {table for _, table, _ in found}
        with_own = {g["column_id"] for g in self._gaps}
        columns = [
            c
            for c in self._view["columns"]
            if c["table_id"] in self._temporary
        ]
        self.names |= {
            self._tables[c["table_id"]] for c in columns if c["id"] in with_own
        }
        for column in columns:
            table = self._tables[column["table_id"]]
            if table in self.names:
                trail = self._tracer.trail(column["id"])
                found += [
                    (g.gap["id"], table, column["name"]) for g in trail.gaps
                ]
        return found


def _names(provenance: dict, temporary: set, jobs: dict) -> dict[str, str]:
    """Temporary table names, suffixed with @job when shared.

    Each temporary table's name, with `@job` where another table of the same
    name has it too.

    Args:
        provenance: The provenance record of one extract run.
        temporary: The ids of the temporary tables.
        jobs: Job ids mapped to job names.

    Returns:
        Table id mapped to its name, with `@job` added where it is shared.
    """
    tables = [t for t in provenance["tables"] if t["id"] in temporary]
    shared = Counter(f"{t['libref']}.{t['name']}".upper() for t in tables)
    users: dict[str, set[str]] = {}
    table_of = {c["id"]: c["table_id"] for c in provenance["columns"]}
    for row in provenance["lineage_chain"]:
        for column in (row["source_column_id"], row["mart_column_id"]):
            users.setdefault(table_of[column], set()).add(row["job_id"])
    for gap in provenance.get("gaps", ()):
        users.setdefault(gap["table_id"], set()).add(gap["job_id"])
    for edge in provenance["table_lineage"]:
        for end in ("source_table_id", "target_table_id"):
            users.setdefault(edge[end], set()).add(edge["job_id"])
    for column in provenance["columns"]:
        for job in column.get("generated_in", ()):
            users.setdefault(column["table_id"], set()).add(job)
    names = {}
    for table in tables:
        names[table["id"]] = table["name"]
        mine = sorted(jobs[j] for j in users.get(table["id"], ()))
        if shared[f"{table['libref']}.{table['name']}".upper()] > 1 and mine:
            names[table["id"]] = f"{table['name']}@{'+'.join(mine)}"
    return names
