"""Every column of each table one job reads: its known shape."""

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, replace
from enum import Enum

from sas_lineage.temporary import is_temporary

Table = tuple[str, str]


class ShapeSource(Enum):
    """Who gave a shape.

    Not the ranks of a column's facts.
    """

    CODE = "code"
    ANSWER = "answer"
    OTHER_JOB = "other job"
    EXPORT = "columns export"


@dataclass(frozen=True)
class Shape:
    """A table's columns as they can be relied on at one read of it.

    Attributes:
        names: The columns in order; empty where nothing is known.
        source: Who gave them; None where nobody did.
        partial: Whether they rest only on INSERT lists.
    """

    names: tuple[str, ...] = ()
    source: ShapeSource | None = None
    partial: bool = False

    @property
    def certain(self) -> list[str] | None:
        """Every column of the table.

        Returns:
            The names, or None where they are partial or not known.
        """
        if self.partial or not self.names:
            return None
        return list(self.names)


@dataclass(frozen=True)
class ShapeReport:
    """What one job's run said of shapes, and what it could not answer.

    Attributes:
        differences: Per table, what the code and the columns export say
            differently of its columns.
        declared: The shapes this job's code or a person's answer gave.
        unknown: The tables read before this job wrote them.
    """

    declared: dict[Table, Shape]
    unknown: set[Table]
    differences: dict[Table, str]


class KnownShapes:
    """The shapes of one job run.

    The order of known shapes (ADR 0006) lives only here.
    """

    def __init__(
        self,
        key: Callable[[Table], Table],
        answers: Mapping[Table, list[str]] | None = None,
        others: Mapping[Table, tuple[list[str], bool]] | None = None,
        export: Mapping[Table, list[str]] | None = None,
        rewritten: Collection[Table] = (),
        answered: Collection[Table] = (),
        staged: Collection[Table] = (),
    ) -> None:
        """Hold what is fixed for the run.

        Args:
            key: Gives a table its name in upper case, under its real
                libref.
            answers: The columns a person gave imported tables.
            others: Other jobs' columns of tables, each with whether they
                are partial.
            export: The columns SAS held of tables, from a columns export.
            rewritten: The tables this job's own writes declared when it
                was last run, which `others` then holds too.
            answered: The tables a person has an answer of columns for,
                which the export then does not answer: its names are no
                reads of the code, to refuse the answer by.
            staged: The keys of SCD2 loader targets, whose writes name
                only what the loader stages. Read as it grows.
        """
        self._key = key
        self._answers = {key(t): n for t, n in (answers or {}).items()}
        self._others = {
            key(t): Shape(tuple(names), ShapeSource.OTHER_JOB, partial)
            for t, (names, partial) in (others or {}).items()
            if names
        }
        # with those whose write lists no column
        self._written_elsewhere = {key(t) for t in others or ()}
        self._export = {
            key(t): Shape(tuple(names), ShapeSource.EXPORT)
            for t, names in (export or {}).items()
        }
        self._rewritten = {key(t) for t in rewritten}
        self._answered = {key(t) for t in answered}
        self._staged = staged
        self._set_by_loader: dict[Table, list[str]] = {}
        self._exported: set[Table] = set()
        self._own: dict[Table, Shape] = {}
        self._unknown: set[Table] = set()
        self._lacked: dict[Table, set[str]] = {}

    def read(self, table: Table) -> Shape:
        """The shape of a table at this place in the job.

        A read this job's own writes cannot answer is remembered, so the
        job can be run again with what other jobs declared.

        Args:
            table: The libref and name.

        Returns:
            This job's write, else another job's, else the export's, else
            an empty shape. Columns known only from INSERT lists give way
            to an export that holds them all, as do an SCD2 loader
            target's, of which the job stages only some. The export's
            are partial for a table some job writes, but not for a
            loader target.
        """
        key = self._key(table)
        shape = self._own.get(key)
        if shape is None:
            self._unknown.add(key)
            shape = self._others.get(key, Shape())
        exported = self._exported_shape(key)
        if exported is None:
            return shape
        listed = {n.upper() for n in exported.names}
        staged = key in self._staged
        if shape.names and not (
            (shape.partial or staged)
            and listed >= {n.upper() for n in shape.names}
        ):
            return shape
        # a writer's code must still win on the next run
        self._unknown.add(key)
        self._exported.add(key)
        written = key in self._own or key in self._written_elsewhere
        return replace(exported, partial=written and not staged)

    def widening(self, table: Table) -> Shape:
        """The export's partial columns of a table some job writes.

        Where nothing surer lists them, they widen a `*`, and are not all.

        Args:
            table: The libref and name.

        Returns:
            The export's partial shape, else an empty one.
        """
        shape = self.read(table)
        widens = shape.partial and shape.source is ShapeSource.EXPORT
        return shape if widens else Shape()

    def _exported_shape(self, key: Table) -> Shape | None:
        """The export's shape where it may answer.

        Never of a temporary table, nor of one a person answers for.

        Args:
            key: The table's key.

        Returns:
            The export's shape, else None where it may not answer.
        """
        return None if key in self._answered else self._listed_by_export(key)

    def _listed_by_export(self, key: Table) -> Shape | None:
        """The export's shape of a table, unless the table is temporary.

        Args:
            key: The table's key.

        Returns:
            The export's shape, else None where it does not list the table.
        """
        return None if is_temporary(key[0]) else self._export.get(key)

    def export_lacks(self, table: Table, name: str) -> bool:
        """Whether the export lists the table and not this column of it.

        Args:
            table: The libref and name.
            name: The column.

        Returns:
            True where the export lists the table without the column.
        """
        exported = self._listed_by_export(self._key(table))
        return exported is not None and name.upper() not in {
            n.upper() for n in exported.names
        }

    def listed(self, table: Table) -> Shape:
        """The shape of an exported table, read in full.

        Used where a reader must name every column.

        Args:
            table: The libref and name.

        Returns:
            This job's write before this place, else the export's own,
            but what other jobs' code gives where that differs. Empty
            where the export does not list the table, and where this job's
            later write replaces it: lineage then follows the read itself.
        """
        key = self._key(table)
        exported = self._exported_shape(key)
        if exported is None:
            return Shape()
        own = self._own.get(key)
        staged = key in self._staged
        if own is not None and not staged:
            return Shape() if own.partial else own
        # a writer's code must still be seen on the next run
        self._unknown.add(key)
        code = own or self._others.get(key, exported)
        names = {n.upper() for n in code.names}
        listed = {n.upper() for n in exported.names}
        if key in self._rewritten:
            # a write sharing no column replaces the table and outranks
            # the export; any other is a change to the table it lists
            if not names & listed:
                return Shape()
        elif not (names <= listed if staged else names == listed):
            return Shape() if code.partial else code
        self._exported.add(key)
        return exported

    def read_unlisted(self, table: Table, sure: list[str]) -> Shape:
        """The shape of a table a step of this job wrote.

        Used where that write cannot list its columns.

        Args:
            table: The libref and name.
            sure: Columns the write surely gives it.

        Returns:
            The export's, partial, where it holds every one of `sure` and
            of this job's INSERT names, else an empty shape.
        """
        exported = self._exported_shape(self._key(table))
        own = self._own.get(self._key(table), Shape())
        needed = [*sure, *(own.names if own.partial else ())]
        if exported is None or not {n.upper() for n in needed} <= {
            n.upper() for n in exported.names
        }:
            return Shape()
        self._exported.add(self._key(table))
        return replace(exported, partial=True)

    def lacked(self, table: Table, name: str) -> None:
        """Record a column the code reads that the export does not list.

        Args:
            table: The libref and name.
            name: The column.
        """
        self._lacked.setdefault(self._key(table), set()).add(name.upper())

    def _differences(self) -> dict[Table, str]:
        """Say how each table's columns in this job differ from the export's.

        Returns:
            Per table, what the code reads or gives that the columns export
            does not list, or the other way round, as one sentence.
        """
        found = {}
        for table in sorted({*self._own, *self._lacked}):
            exported = self._listed_by_export(table)
            if exported is None:
                continue
            listed = {n.upper() for n in exported.names}
            said = []
            if lacked := self._lacked.get(table):
                said.append(
                    f"the code reads {', '.join(sorted(lacked))}, which the "
                    "columns export does not list"
                )
            own = self._own.get(table, Shape())
            names = {n.upper() for n in own.names}
            some = own.partial or table in self._staged
            if names and (names - listed if some else names != listed):
                who = (
                    "a person's answer"
                    if own.source is ShapeSource.ANSWER
                    else "the code"
                )
                said.append(
                    f"{who} gives it the columns {', '.join(sorted(names))}; "
                    f"the columns export lists {', '.join(sorted(listed))}"
                )
            if said:
                found[table] = f"{'.'.join(table)}: " + "; ".join(said)
        return found

    @property
    def exported(self) -> frozenset[Table]:
        """The tables the export has answered.

        So the hops read from them there can be marked.
        """
        return frozenset(self._exported)

    def wrote(
        self,
        table: Table,
        names: list[str] | None = None,
        *,
        partial: bool = False,
        imported: bool = False,
        staging: bool = False,
    ) -> Shape:
        """Record that a step of this job wrote a table.

        Args:
            table: The libref and name.
            names: Its columns in order; empty where the write cannot list
                them; None only to stop borrowing other jobs' columns.
            partial: The names are an INSERT's list: they add to what is
                known, and never shrink a full write.
            imported: PROC IMPORT wrote it, so a person's answer gives the
                names; without one nothing is recorded.
            staging: The step only stages an SCD2 loader's target. Any
                other full write replaces what the loader set.

        Returns:
            The shape this job's writes now give the table, empty where
            they give none.
        """
        key = self._key(table)
        source = ShapeSource.CODE
        if imported:
            names, source = self._answers.get(key), ShapeSource.ANSWER
            if names is None:
                return Shape()
        if names and not (partial or staging):
            self._set_by_loader.pop(key, None)
        if names:
            names = self._with_loader_set(key, names)
        if names is None:
            self._others.pop(key, None)
        elif not partial:
            self._own[key] = Shape(tuple(names), source)
        elif key not in self._own or self._own[key].partial:
            known = list(self._own.get(key, Shape()).names)
            known += [n for n in names if n not in known]
            self._own[key] = Shape(tuple(known), source, partial=True)
        return self._own.get(key, Shape())

    def set_by_loader(self, table: Table, names: list[str]) -> None:
        """Record columns an SCD2 loader sets on its target in staging.

        They stay in every later shape this job's writes give the table,
        as a staging step that lists the target's columns does not list
        them.

        Args:
            table: The libref and name of the loader target.
            names: The columns the loader sets.
        """
        if not names:
            return
        key = self._key(table)
        known = self._set_by_loader.setdefault(key, [])
        seen = {n.upper() for n in known}
        known += [n for n in names if n.upper() not in seen]
        own = self._own.get(key)
        if own is None or not own.names:
            self._own[key] = Shape(tuple(known), ShapeSource.CODE, True)
        else:
            held = self._with_loader_set(key, list(own.names))
            self._own[key] = replace(own, names=tuple(held))

    def _with_loader_set(self, key: Table, names: list[str]) -> list[str]:
        """Add the columns the loader sets on a table to a list of them.

        Args:
            key: The table's key.
            names: The columns a write lists.

        Returns:
            `names`, then each loader column they lack in any case.
        """
        held = {n.upper() for n in names}
        return [*names] + [
            n
            for n in self._set_by_loader.get(key, ())
            if n.upper() not in held
        ]

    def full_write(self, table: Table) -> Shape | None:
        """The shape the last full write of a table left.

        Args:
            table: The libref and name.

        Returns:
            The very object that write made, so a caller can tell whether
            another has come since; None where no full write has.
        """
        shape = self._own.get(self._key(table))
        return None if shape is None or shape.partial else shape

    def report(self) -> ShapeReport:
        """What the run said of shapes so far.

        Returns:
            The job's own shapes, never borrowed ones, and its unknown
            reads.
        """
        return ShapeReport(
            dict(self._own), set(self._unknown), self._differences()
        )
