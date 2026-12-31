"""Runs a DATA step's items, in order, to one query per table it writes.

The step is run the way SAS runs it for one row: `values` holds, for each
variable, its value at this point as an expression over the input's
columns, so an assignment sees what is set above it, and nothing is a
column of the input twice. A condition (`if`, `delete`, a subsetting `if`)
adds to `filters`, which every later `output` carries; an `output` takes a
snapshot of `values` and `filters`. A `do i = 1 to n` loop is run once for
each `i`. What SAS does with missing values and blanks is left to
`sas_rows.apply`, which every query goes through at the end.

Extending: a statement that needs more than this (`merge`, `retain`,
`first.`) is an item class in `data_step_parse` and a function in `HANDLERS`
here that changes `values`, `filters`, `order`, or adds snapshots.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from functools import cached_property
from itertools import islice

from sqlglot import exp

from sas_lineage.translator import columns as column_rules
from sas_lineage.translator import (
    data_step_join,
    data_step_order,
    data_step_totals,
    dataset_options,
    hash_objects,
    sas_rows,
    value_chain,
)
from sas_lineage.translator import data_step_parse as p
from sas_lineage.translator.column_text import (
    CALL,
    called,
    keep_text,
    only_orders,
    unsettled,
    why_unsettled,
)
from sas_lineage.translator.column_text import WRITTEN as AS_WRITTEN
from sas_lineage.translator.context import Context
from sas_lineage.translator.refused import Refused, only_columns, refuse
from sas_lineage.translator.sas_sql_text import RESERVED, SPECIAL_LISTS
from sas_lineage.translator.stand_in import unknown_call
from sas_lineage.translator.steps import Flag, Statement, library_of

STAR = "*"
ALIAS = dataset_options.ALIAS
WRITTEN = "written_rows"
ROWS_PAIRED = "rows-paired-by-position"
INDSNAME_LENGTH = 41  # what SAS gives the variable
# the most nodes a variable's value may have before it is looked at for growth
HELD_LIMIT = 5_000
TOO_LONG = "sas_value_too_long_to_write"
HELD_NUMBER = "sas_held_number"
HELD_KIND = "sas_held_kind"
SMALL_CONSTANT = 32  # nodes
_UNSEEN = (
    "rows are dropped before a statement that looks at other rows, so it "
    "would not see them"
)
_WHOLE_GROUPS = (
    "; only a condition on a by variable, which drops whole groups, can be "
    "carried"
)
UNREAD_INPUT = (
    "unread_input"  # a column added that nothing reads from the input
)
PLAIN = r"[a-z_][a-z0-9_]*"
TEXT_CALLS = {
    "upcase",
    "lowcase",
    "compress",
    "strip",
    "trim",
    "cats",
    "catx",
    "cat",
    "left",
    "right",
    "coalescec",
    "propcase",
}
ARITHMETIC = (exp.Add, exp.Sub, exp.Mul, exp.Div, exp.Mod, exp.Pow, exp.Neg)
COMPARISONS = (exp.EQ, exp.NEQ, exp.LT, exp.LTE, exp.GT, exp.GTE)
CONDITIONS = (exp.Connector, exp.Not, exp.Predicate)


@dataclass
class Snapshot:
    """The row at one `output`: values and conditions of that moment."""

    table: p.Name | None
    values: dict[str, exp.Expression]
    filters: list[exp.Expression]


@dataclass
class Source:
    """What a `set` table gives: its qualifier, columns and conditions.

    The name is used to qualify its columns. The columns are listed when known.
    The conditions apply as the table is read. With options, `table` stands for
    `relation`. `relation` is put in once the query has been through
    `sas_rows.apply`. Its `where=` is SAS's rows already. `hidden` are names
    the options take away from the step.
    """

    table: exp.Table
    qualifier: str
    columns: list[str] | None
    where: list[exp.Expression] = field(default_factory=list)
    hidden: list[str] = field(default_factory=list)
    relation: exp.Expression | None = None
    counted: exp.Table | None = None
    # the `indsname=` variable and this table's name, for a union
    named: tuple[exp.Identifier, exp.Expression] | None = None
    of: p.Name | None = None  # the table a `set` statement names


@dataclass
class Made:
    """A query for one table, and what a reader should tell about it."""

    table: p.Name
    tree: exp.Select
    flags: list[Flag]
    unique: list = field(default_factory=list)
    apart: list = field(default_factory=list)
    order: list[tuple[str, bool]] | None = None


def ident(name: str) -> exp.Identifier:
    """Builds an SQL identifier, quoted when the name needs it.

    A name that is reserved or not plain SQL is quoted, so the output still
    parses.

    Args:
        name: The SAS name to write as an identifier.

    Returns:
        An identifier, quoted unless the name is plain and not reserved.
    """
    plain = name.lower() not in RESERVED and bool(_plain(name))
    return exp.to_identifier(name, quoted=not plain)


def _plain(name: str) -> bool:
    """Tells whether a name is a plain, unquoted SQL identifier.

    Args:
        name: The name to check.

    Returns:
        True when the lower-case name fully matches the plain identifier
        pattern.
    """
    return re.fullmatch(PLAIN, name.lower()) is not None


def stage(node: exp.Expression, name: str) -> exp.Expression:
    """Marks a subquery to be written as a named CTE.

    The subquery is written as a CTE of the model, called by the given name.

    Args:
        node: The subquery to mark.
        name: The CTE name, stored in lower case.

    Returns:
        The same node, so the call can be chained.
    """
    node.meta["stage"] = name.lower()
    return node


def table_node(name: p.Name) -> exp.Table:
    """Builds a table node from a SAS name and its library.

    Args:
        name: The SAS table name, with its library when it has one.

    Returns:
        A table expression for the written name, with the library as its
        database when set.
    """
    return exp.Table(
        this=ident(name.written),
        db=ident(name.library) if name.library else None,
    )


class Run:
    """One DATA step run over one row."""

    step_source: exp.Table
    step_data: dataset_options.DataSet

    def __init__(
        self, step: p.DataStep, ctx: Context, by_row: bool = False
    ) -> None:
        # the last reading for lineage: a kept value is just "the row
        # before", whatever way the step sets it
        """Sets up the empty state a data step is walked with.

        The by_row flag selects the last reading for lineage, where a kept
        value is just the row before. Later statements fill in the state this
        builds.

        Args:
            step: the data step being walked.
            ctx: the context the step is translated in.
            by_row: whether to take the last reading for lineage.
        """
        self.by_row = by_row
        self.step = step
        self.ctx = ctx
        self.values: dict[str, exp.Expression] = {}
        # the size of the expressions as the program wrote them
        self.written = 0
        # a dict, as a step may name 100,000 elements of an array
        self.order: dict[str, None] = {}
        self.filters: list[exp.Expression] = []
        self.names: dict[str, str] = {}
        self.kinds: dict[str, str] = {}
        self.lengths: dict[str, int] = {}
        self.declared: set[str] = set()
        # text whose first statement gives a length it does not show
        self.unsized: set[str] = set()
        # columns the input may have that a statement ahead of it puts first
        self.leading: list[str] = []
        self.arrays: dict[str, list[str]] = {}
        self.hidden: set[str] = set()
        self.from_input: set[str] = set()
        self.snapshots: list[Snapshot] = []
        self.flags: list[Flag] = []
        self.source: Source | None = None
        self.sources: list[Source] = []
        self.has_set = False
        self.where: list[p.Where] = []
        self.by: list[str] = []
        self.merge: p.Merge | None = None
        self.hashes: dict[str, p.Hash] = {}
        # tables whose rows must not repeat these columns, and columns a
        # table must not have: each becomes a dbt test
        self.unique: list[tuple[p.Name, tuple[str, ...]]] = []
        self.apart: list[tuple[p.Name, p.Name | None, tuple[str, ...]]] = []
        self.order_kept: list[tuple[str, bool]] | None = None
        # variables a merge holds from row to row
        self.retained: set[str] = set()
        self.unseen: list[p.Name] = []
        self.required: list[str] = []
        self.keep: list[str] | None = None
        self.drop: list[str] = []
        self.rename: dict[str, str] = {}
        self.explicit_output = False
        self.evidence: dict[str, str] = {}
        self.maybe: dict[str, str] = {}
        self.declared_only: dict[str, str] = {}
        self.assigned: set[str] = set()
        self.proven: set[str] = set()
        self.replaced: set[str] = set()
        self.late_rename: dict[str, str] = {}
        # variables SAS keeps from row to row, and the value each starts from
        self.kept: dict[str, exp.Expression | None] = {}
        self.summed: dict[str, None] = {}
        self.constants: dict[str, exp.Expression] = {}
        self.running: set[str] = set()
        self.resets: dict[str, tuple[str, exp.Expression]] = {}
        # the condition of each branch being run, None for an else
        self.guards: list[exp.Expression | None] = []
        # what each open branch began with, and how long its path is
        self.entered: list[tuple[dict, int]] = []
        self.loops = 0
        self.rows: data_step_order.Rows | None = None
        # by variables of conditions that dropped groups ahead of a window
        self.dropped_on: set[str] = set()
        self.totals = data_step_totals.Totals()
        self.numbers = itertools.count()
        # the set or merge statement that reads the input columns
        self.read_by: Statement | None = None

    @property
    def stacked(self) -> bool:
        """True when the step reads more than one source.

        Returns:
            whether the step has more than one source.
        """
        return len(self.sources) > 1

    @property
    def known(self) -> bool:
        """Whether every column of the input is named."""
        if not self.has_set:
            return True
        return all(s.columns is not None for s in self.sources)

    @property
    def qualifier(self) -> str:
        """The name the step's columns are qualified by.

        Several sources share the name 'stacked', and a step with no source has
        an empty name.

        Returns:
            'stacked' when several sources are read, else the source's
            qualifier, or an empty string.
        """
        if self.stacked:
            return "stacked"
        return self.source.qualifier if self.source else ""

    def flag(self, code: str, message: str) -> None:
        """Records a flag for a translation issue, once per message.

        Args:
            code: short name of the kind of issue.
            message: text the reader sees, used to skip a repeat of the same
                flag.
        """
        if not any(f.message == message for f in self.flags):
            self.flags.append(Flag(code, message))

    def column(self, name: str) -> exp.Column:
        """Builds a column reference qualified by the step's source.

        When a read statement is set, the column is stamped with it, so its
        lineage traces back to that read.

        Args:
            name: name of the column as the program wrote it.

        Returns:
            a column expression for name, qualified when the step has a source.
        """
        column = exp.Column(
            this=ident(name),
            table=ident(self.qualifier) if self.qualifier else None,
        )
        if self.read_by is not None:
            value_chain.stamp(column, deciding=[self.read_by])
        return column

    def mention(self, name: str) -> None:
        """Records where a name first appears among the columns.

        Its place is kept only when the table's columns are known or the step
        sets no column.

        Args:
            name: The column name as the code writes it, in its original case.
        """
        key = name.lower()
        self.names.setdefault(key, name)
        if self.known or not self.has_set:
            self.order.setdefault(key)

    def declare(self, name: str) -> None:
        """Marks a kept or sized, never-set name as an output column.

        The column is taken from the input only if the input has it, otherwise
        it is missing.

        Args:
            name: The name the statement declares, as written.
        """
        key = name.lower()
        if (
            self.has_set
            and key not in self.constants
            and key not in self.kept
            and self.could_be_input(key)
        ):
            self.declared_only.setdefault(key, name)

    def size(self, name: str, size: int | None) -> None:
        """Records the length a statement gives a text column.

        The first statement to size a text decides its length. A length of None
        marks it unsized.

        Args:
            name: The column name, in lowercase or as written.
            size: The length the statement gives, or None if it gives none.
        """
        key = name.lower()
        if key in self.lengths or key in self.values or key in self.unsized:
            return
        self.kinds.setdefault(key, "text")
        if size is None:
            self.unsized.add(key)
            return
        self.lengths[key] = size
        self.declared.add(key)

    def named_before(self, early: list[str], cut: bool = True) -> None:
        """Settles names that a statement before SET sets.

        A length given there holds, and a value comes from the table only where
        that table has the column.

        Args:
            early: The lowercased names set by statements ahead of the SET
                statement.
            cut: Whether text values are cut to their declared length. Defaults
                to True.
        """
        for key in early:
            constant = self.constants.get(key)
            if key in self.kept or (
                constant is not None and self.values.get(key) == constant
            ):
                continue
            name = self.names[key]
            if self.could_be_input(key):
                if key in self.values:  # set before each row is read
                    self.not_in_input(key)
                    continue
                self.read(name)
                self.declare(name)
                self.leading.append(key)
            value = self.values.get(key)
            if cut and value is not None and self.kinds.get(key) == "text":
                self.values[key] = self.cut_text(name, value, new=False)

    def run(self) -> list[Made]:
        """Builds the output tables this data step writes.

        Walks the step's body and makes one table for each listed output.

        Returns:
            One made table for each output of the data statement, in order.
        """
        self.prepare()
        body = self.step.body
        if self.ctx.for_lineage:
            body = _declared_after_read(body)
        self.walk(body, [])
        for key, value in self.constants.items():
            if self.values.get(key) == value:
                self.not_in_input(key)
        self.check_rows()
        if not self.explicit_output:
            self.snapshot(None, [])
        self.totals.check(self.snapshots, self.by)
        made = [self.make(target) for target in self.step.outputs]
        self.totals.drop_unneeded_test(self.unique)
        self.keep_assigned_apart()
        return made

    def check_rows(self) -> None:
        """Refuses other-row values that rely on unknown columns.

        Values taken from other rows are read before the step runs, so they may
        use only what the table is known to hold.

        Raises:
            Refused: A window partition misses a column the rows were dropped
                on, or a value reads a column the step sets that the table may
                not have.
        """
        for value in self.rows.columns.values() if self.rows else ():
            for window in value.find_all(exp.Window):
                partition = window.args.get("partition_by") or ()
                if not self.dropped_on <= {c.name.lower() for c in partition}:
                    raise Refused(_UNSEEN + _WHOLE_GROUPS)
            for column in value.find_all(exp.Column):
                if column.name.lower() in self.maybe:
                    raise Refused(
                        f"{column.name} is set by the step and read from "
                        "other rows, and the code does not show that the "
                        "table has it"
                    )

    def keep_assigned_apart(self) -> None:
        """Set variables must not be non-repeating merged table columns.

        SAS would keep the value set from row to row.
        """
        names = sorted(self.assigned)
        for table in self.unseen:
            if not names:
                break
            for i, (at, other, columns) in enumerate(self.apart):
                if at is table and other is None:
                    merged = tuple(dict.fromkeys([*columns, *names]))
                    self.apart[i] = (at, None, merged)
                    break
            else:
                self.apart.append((table, None, tuple(names)))

    # -- reading what the step declares, ahead of running it -------------

    def prepare(self) -> None:
        """Checks the data step's statements before it is walked.

        Refuses step shapes whose rows it cannot model, such as more than one
        set or a merge with no by.

        Raises:
            Refused: The step has a shape the model cannot follow, such as two
                sets or a merge with no by statement.
        """
        sets = []
        for item, top in _flat(self.step.body):
            if isinstance(
                item,
                (p.Set, p.Merge, p.By, p.Where, p.Keep, p.Drop, p.Rename),
            ):
                # in a block they declare for the whole step; a model
                # is still not made from that
                declares = (
                    self.ctx.for_lineage
                    and isinstance(item, (p.Keep, p.Drop))
                    and not item.bare
                )
                if not top and not declares:
                    word = type(item).__name__.lower()
                    raise Refused(
                        f"a {word} statement inside a condition or loop"
                    )
            if isinstance(item, (p.Set, p.Merge)):
                sets.append(item)
            if isinstance(item, p.Merge):
                self.merge = item
            elif isinstance(item, p.By):
                self.by = [n.lower() for n in item.names]
            elif isinstance(item, p.Where):
                self.where.append(item)
            elif isinstance(item, p.Keep):
                self.keep = (self.keep or []) + [n.lower() for n in item.names]
            elif isinstance(item, p.Drop):
                self.drop += [n.lower() for n in item.names]
            elif isinstance(item, p.Rename):
                self.rename.update(item.pairs)
            elif isinstance(item, p.Output):
                self.explicit_output = True
                self.check_output(item.table)
        if len(sets) > 1:
            raise Refused("more than one set or merge statement")
        if self.merge and not self.by:
            raise Refused(
                "a merge with no by statement pairs the rows by position"
            )
        if self.by and not self.merge:
            if not sets or len(sets[0].sources) > 1:
                raise Refused(
                    "a by statement that does not follow one table's set"
                )
        if self.merge and self.where:
            raise Refused("a where statement with merge")
        # `if a;` at the top keeps only rows that table has
        self.required = [
            item.cond.name.lower()
            for item in self.step.body
            if isinstance(item, p.Subset) and isinstance(item.cond, exp.Column)
        ]
        conditions = []
        for item, _top in _flat(self.step.body):
            if isinstance(item, p.Set):
                for t in item.sources:
                    if t.data.where is not None:
                        conditions.append(t.data.where)
                    else:
                        conditions += [w.cond for w in self.where]
        self.proven = {
            c.name.lower()
            for tree in conditions
            for c in tree.find_all(exp.Column)
        }
        self.prepare_kept()
        self.evidence = _evidence(self.step, self.where)
        self.kinds.update(self.evidence)
        listed = {_key(t.table) for t in self.step.outputs}
        if len(listed) != len(self.step.outputs):
            raise Refused("a table listed twice in the data statement")

    def prepare_kept(self) -> None:
        """Works out which variables carry a value from row to row.

        A variable the step never changes is treated as a constant, not
        carried.

        Raises:
            Refused: A sum name is given twice, or a kept value is used beside
                a merge.
        """
        assigned = set()
        for item, _top in _flat(self.step.body):
            if isinstance(item, p.Retain):
                for name, value in item.names:
                    self.kept[name.lower()] = value
            elif isinstance(item, p.Sum):
                key = item.name.lower()
                if key in self.summed:
                    raise Refused(f"two sum statements for {item.name}")
                self.summed[key] = None
            elif isinstance(item, p.Assign):
                assigned.add(item.name.lower())
        if self.by_row:
            self.check_running()
        if self.merge and (self.kept or self.summed):
            raise Refused("a value kept from row to row beside a merge")
        for key in self.summed:
            self.kept.setdefault(key, None)
        # a variable the step never changes is not carried from row to row
        for key in list(self.kept):
            if key not in assigned | self.summed.keys():
                value = self.kept.pop(key)
                if value is not None:
                    self.constants[key] = value
        if self.by_row:
            # before any branch, so an `if` that leaves it keeps this value
            for key in self.kept:
                self.values[key] = self.row_before(key)

    def check_running(self) -> None:
        """Checks running values read by row are written.

        Each running value must be made from itself or set to a constant.

        Raises:
            Refused: A value is carried to the next row without being made from
                itself, or no running value is written.
        """
        kept = set()
        for item, _top in _flat(self.step.body):
            if isinstance(item, p.Sum):
                self.running.add(item.name.lower())
            elif isinstance(item, p.Retain):
                kept.update(name.lower() for name, _ in item.names)
        for item, _top in _flat(self.step.body):
            if not isinstance(item, p.Assign):
                continue
            key = item.name.lower()
            read = {c.name.lower() for c in item.value.find_all(exp.Column)}
            if key in read:
                self.running.add(key)
            elif read and key in kept:
                raise Refused(f"{item.name} carries a value to the next row")
        if not any(self.is_written(k) for k in self.running):
            raise Refused("no running value is written")

    def is_written(self, key: str) -> bool:
        """Tells whether an output takes the named variable.

        The answer takes the step's keep and drop statements into account.

        Args:
            key: The lowercased name of the variable.

        Returns:
            True when an output table takes the variable, after keep and drop.
        """
        if key in self.drop or (
            self.keep is not None and key not in self.keep
        ):
            return False
        return any(
            key not in {d.lower() for d in t.data.drop or ()}
            and (
                t.data.keep is None or key in {k.lower() for k in t.data.keep}
            )
            for t in self.step.outputs
        )

    # -- what comes from other rows --------------------------------------

    def ordered_rows(self) -> data_step_order.Rows:
        """Gives the order rows are read in, settled by the code.

        The order comes from a sort ahead of the step, or is not needed for the
        last row of the whole table.

        Returns:
            The rows in their read order.

        Raises:
            Refused: The order is not settled, is not the by order, or a set
                drops a sort key.
        """
        if self.filters:
            self.drop_whole_groups()
        if self.merge:
            raise Refused("looking at other rows of a merge")
        if self.rows:
            return self.rows
        # tables set one after another have a last row, and no other order
        last_only = bool(self.totals.end) and not self.by
        if not self.sources or (
            self.stacked and (self.ctx.for_lineage or not last_only)
        ):
            raise Refused("looking at other rows with no one table set")
        table = self.step_source
        order = None
        if not self.stacked:
            order = self.ctx.order_of(library_of(table.library), table.name)
        # the last row of the whole table needs no order, if nothing
        # else written depends on which row it is
        unordered = not order and last_only
        if not order and not unordered:
            refuse(
                "the order of the rows is not settled: no sort in the "
                f"program before this step orders {table.written}"
            )
            order = [(k, False) for k in self.by]
        order = [(n.lower(), bool(d)) for n, d in order or ()]
        # which way a key is sorted changes no column that is read
        if [(n, d and not only_columns()) for n, d in order][
            : len(self.by)
        ] != [(k, False) for k in self.by]:
            raise Refused(
                f"{table.written} is sorted by another order than "
                f"{' '.join(self.by)}, which SAS does not accept"
            )
        data = self.step_data
        kept = data.known_columns()
        for n, _ in order:
            if n in data.hidden() or (
                kept is not None and n not in {k.lower() for k in kept}
            ):
                raise Refused(
                    f"the set statement drops or renames {n}, which orders "
                    "the rows"
                )
        if unordered:
            self.totals.unordered = True
        else:
            self.totals.claim = (table, tuple(n for n, _ in order))
            self.unique.append(self.totals.claim)
        self.rows = data_step_order.Rows(order, self.by)
        return self.rows

    def drop_whole_groups(self) -> None:
        """Allows drops ahead of other-row reads only by whole group.

        Rows dropped before a look at other rows are unseen by it, unless a
        condition on by variables drops each group whole.

        Raises:
            Refused: The drop is not a condition on by variables, or the code
                is for lineage.
        """
        read = {
            c.name.lower()
            for f in self.filters
            for c in f.find_all(exp.Column)
        }
        if self.ctx.for_lineage:
            raise Refused(_UNSEEN)
        if not read or not read <= set(self.by):
            raise Refused(_UNSEEN + _WHOLE_GROUPS)
        self.dropped_on |= read

    def edge(self, key: str) -> exp.Expression:
        """Gives the first or last value of a by variable.

        Args:
            key: The internal key naming the first or last edge of a by
                variable.

        Returns:
            A column standing for the edge value, which is added to the helper
            columns.

        Raises:
            Refused: The variable is not in the by statement.
        """
        word, _, name = key.removeprefix(p.EDGE).partition("_")
        if name not in self.by:
            raise Refused(
                f"{word}.{name}, and {name} is not in a by statement"
            )
        column = self.ordered_rows().edge(name, word == "last")
        self.helper(column)
        return column

    def temporary(self, name: str, kind: str) -> str:
        """Records a variable a set option fills, read only.

        SAS allows no by or where statement on such a variable.

        Args:
            name: The variable's name as written.
            kind: The kind of the variable, such as text or number.

        Returns:
            The lowercased key of the variable.

        Raises:
            Refused: The variable is used by a by or where statement.
        """
        key = name.lower()
        read = {
            c.name.lower()
            for w in self.where
            for c in w.cond.find_all(exp.Column)
        }
        if key in self.by or key in read:
            raise Refused(f"{name} is filled by the set and used by by/where")
        self.not_in_input(key)
        self.hidden.add(key)
        self.names[key] = name
        self.kinds[key] = kind
        return key

    def helper(self, column: exp.Column) -> None:
        """Marks a helper column as not part of the output.

        Helper columns are numeric and are dropped from the tables written.

        Args:
            column: The helper column expression, named as it is in the step.
        """
        self.kinds[column.name] = "num"
        if column.name not in self.drop:
            self.drop.append(column.name)

    def over_rows(self, value: exp.Expression) -> exp.Expression:
        """Copies a value so it can sit inside a window.

        A value built on a column taken from other rows cannot be used.

        Args:
            value: The expression to place inside a window.

        Returns:
            A copy of the value.

        Raises:
            Refused: The value is built on a column taken from other rows.
        """
        for column in value.find_all(exp.Column):
            if self.rows and column.name in self.rows.columns:
                raise Refused(
                    "a value taken from other rows is built on another one"
                )
        return value.copy()

    def lag(self, node: exp.Expression) -> exp.Expression:
        """Builds a lag or dif of an argument from earlier rows.

        Args:
            node: The lag or dif call expression, taking one argument.

        Returns:
            The lagged column, or for dif the value less its lag.

        Raises:
            Refused: The call has other than one argument, or sits in a
                condition or loop.
        """
        name = "lag" if isinstance(node, exp.Lag) else called(node)
        args = [node.this] if isinstance(node, exp.Lag) else node.expressions
        if len(args) != 1 or (
            isinstance(node, exp.Lag) and len(node.args) > 1
        ):
            raise Refused(f"{name} with other than one argument")
        if self.guards or self.loops:
            raise Refused(
                f"{name} inside a condition or loop: it then holds the "
                "value from the last time it ran, not the row before"
            )
        value = args[0]
        rows = self.ordered_rows()
        shown = value.name if isinstance(value, exp.Column) else "value"
        back = int(name.lstrip("lagdif") or 1)
        before = rows.lag(self.over_rows(value), back, shown.lower())
        self.helper(before)
        self.kinds[before.name] = self.kind_of(value) or "num"
        if not name.startswith("dif"):
            return before
        return exp.Paren(this=exp.Sub(this=value.copy(), expression=before))

    def reset(self, name: str, value: exp.Expression) -> None:
        """Records a kept variable set only on a group's first row.

        Only a first-row reset is something a window can give, so other
        settings are refused.

        Args:
            name: The variable's name as written.
            value: The expression the variable is set to.

        Raises:
            Refused: The variable is set other than once, on the first row of a
                by group, or after its running total, or a summed variable is
                reset to other than a number.
        """
        key = name.lower()
        flag = self.guards[0] if len(self.guards) == 1 else None
        prefix = f"{p.EDGE}first_"
        if (
            not (isinstance(flag, exp.Column) and flag.name.startswith(prefix))
            or key in self.resets
            or self.totals.holds(key)
        ):
            raise Refused(
                f"{name} is kept from row to row and set other than once, "
                "on the first row of a by group"
            )
        if key in self.values:
            raise Refused(f"{name} is set after its running total")
        group = flag.name.removeprefix(prefix)
        self.resets[key] = (group, value)
        self.names.setdefault(key, name)
        if key in self.summed:
            number = value.this if isinstance(value, exp.Neg) else value
            if not (isinstance(number, exp.Literal) and not number.is_string):
                raise Refused(f"{name} is totalled from other than a number")
            return
        rows = self.ordered_rows()
        kind = self.kind_given(key, value)
        if kind == "text":
            value = self.cut_text(name, value, new=True)
        column = rows.carried(self.over_rows(value), group, key)
        self.helper(column)
        if kind:
            self.kinds[column.name] = kind
        self.keep_value(name, column)

    def row_before(self, name: str) -> exp.Expression:
        """Gives what a kept variable holds as a row starts.

        For lineage only. It reads no column, and it depends on the order of
        the rows.

        Args:
            name: The kept variable's name.

        Returns:
            An unsettled expression for the variable's value at the start of a
            row.
        """
        return unsettled(
            f"the running value {name} is kept from row to row, so it "
            "depends on the order of the rows",
            by_row=True,
        )

    def total(self, name: str, value: exp.Expression, path: list) -> None:
        """Adds a value into a sum statement's running total.

        Under a condition path the value counts only when that path holds. A
        total of a text is refused, since SAS converts it silently. For
        lineage, a total reads what is added, not the sort order.

        Args:
            name: The name the sum statement adds to.
            value: The expression added on each row.
            path: The conditions above the sum statement, or an empty list.

        Raises:
            Refused: A sum statement sits inside a loop, or a total starts from
                a missing value.
        """
        key = name.lower()
        if self.by_row:
            if path:
                value = exp.Case(
                    ifs=[exp.If(this=self.path_condition(path), true=value)]
                )
            running = unsettled(
                f"the running value {name} depends on the order of the rows",
                self.read(name),
                value,
                by_row=True,
            )
            self.values[key] = self.hold(name, running)
            self.names.setdefault(key, name)
            self.order.setdefault(key)
            return
        if self.loops:
            raise Refused("a sum statement inside a loop")
        rows = self.ordered_rows()
        self.check(value)
        if self.kind_of(value) == "text":
            refuse("a text added up: SAS converts it silently")
        if path:
            value = exp.Case(
                ifs=[exp.If(this=self.path_condition(path), true=value)]
            )
        group, start = self.resets.get(key, (None, None))
        if start is None:
            start = self.kept.get(key)
        if start is None:
            start = exp.Literal.number(0)
        if isinstance(start, exp.Null):
            raise Refused(f"{name} is totalled from a missing value")
        if self.totals.end:
            data_step_totals.summed(self, name, value, start, group)
            return
        column = rows.total(self.over_rows(value), start.copy(), group, key)
        # a start of 0 is not written, and its statement is one of the hop
        value_chain.add(column, *value_chain.chain_of(start))
        if self.ctx.for_lineage:
            # a total reads what is added, not what the rows were sorted by
            rows.columns[column.name].find(exp.Window).set("order", None)
        self.helper(column)
        self.keep_value(name, column)

    def keep_value(self, name: str, column: exp.Column) -> None:
        """Records a value kept from row to row under a name.

        The name is also marked as not read from any input table.

        Args:
            name: The variable name as the code wrote it.
            column: The column expression that holds the kept value.
        """
        key = name.lower()
        self.names.setdefault(key, name)
        self.order.setdefault(key)
        self.values[key] = column
        self.kinds[key] = self.kinds.get(column.name, "num")
        self.not_in_input(key)

    def not_in_input(self, key: str) -> None:
        """Refuses a kept variable that a table read also supplies.

        A table read must not have this column, since SAS would take the value
        from each row instead. Where a source's columns are not known, the name
        is recorded as apart instead.

        Args:
            key: The lowercased variable name.

        Raises:
            Refused: when a read table has a column of this name.
        """
        for source in self.sources:
            if source.columns is None:
                table = source.of or self.step_source
                self.apart.append((table, None, (key,)))
            elif key in {c.lower() for c in source.columns}:
                raise Refused(
                    f"{key} is kept from row to row and also read from the "
                    "table"
                )

    def check_output(self, table: p.Name | None) -> None:
        """Checks that an output table is listed by the data statement.

        Args:
            table: The output table named in the code, or None when no table is
                named.

        Raises:
            Refused: when the table is not among the outputs the data statement
                lists.
        """
        listed = {_key(t.table) for t in self.step.outputs}
        if table is not None and _key(table) not in listed:
            raise Refused(
                f"output to {table.written}, which the data statement "
                "does not list"
            )

    # -- running ---------------------------------------------------------

    def walk(self, items: list, path: list[exp.Expression]) -> None:
        """Applies the matching handler to each item in order.

        Args:
            items: The parsed items of the step, in code order.
            path: The conditions that enclose the items.
        """
        for item in items:
            HANDLERS[type(item)](self, item, path)

    def path_condition(
        self, path: list[exp.Expression]
    ) -> exp.Expression | None:
        """Joins the enclosing conditions into one expression.

        Args:
            path: The conditions that enclose a statement.

        Returns:
            A copy of all the conditions combined with AND, or None when there
            are none.
        """
        return exp.and_(*[c.copy() for c in path]) if path else None

    def read(self, name: str) -> exp.Expression:
        """Gives the expression that holds a variable's value now.

        Args:
            name: The variable name as the code wrote it.

        Returns:
            A copy of the expression holding the variable's value at this
            point.

        Raises:
            Refused: when the variable is read before this row sets it, or
                before any value exists for it.
        """
        key = name.lower()
        if key.startswith(p.EDGE):
            return self.edge(key)
        if key in self.values:
            return self.use(name, self.values[key])
        if (
            self.by_row
            and key in self.running
            and not self.could_be_input(key)
        ):
            self.values[key] = self.row_before(name)
            self.names.setdefault(key, name)
            return self.values[key].copy()
        if key in self.kept:
            raise Refused(
                f"{name} is read before this row sets it, so it feeds on the "
                "row before"
            )
        if self.could_be_input(key):
            column = self.column(name)
            self.values[key] = column
            self.from_input.add(key)
            self.names.setdefault(key, name)
            return column.copy()
        raise Refused(
            f"{name} is read before the step gives it a value, and no "
            "table read provides it"
        )

    @property
    def points(self) -> bool:
        """Say whether a use points to a value held once, not a copy.

        Returns:
            True where nothing reads the SQL of the reading.
        """
        return self.ctx.for_lineage or only_columns()

    def use(self, name: str, held: exp.Expression) -> exp.Expression:
        """Give what stands where a variable is read.

        Args:
            name: The variable, as the code writes it.
            held: The value the variable holds.

        Returns:
            A copy of the value, its constant, or a reference to it.
        """
        if not self.points or isinstance(
            held, (exp.Column, exp.Literal, exp.Null)
        ):
            return held.copy()
        ref = _reads_only(held)
        if not ref.expressions:
            constant = _constant(held)
            if constant is not None:
                return constant
        # two values of the same columns are still two values
        number = held.meta.setdefault(HELD_NUMBER, next(self.numbers))
        ref.append("expressions", exp.Literal.number(number))
        ref.meta[HELD_KIND] = self.kind_of(held)
        ref.meta[AS_WRITTEN] = name
        value_chain.stamp(ref, *value_chain.chain_of(held))
        return ref

    def could_be_input(self, key: str) -> bool:
        """Tells whether an input table may supply this column.

        This holds only while the input's columns are not all named and no
        hiding or dropping removes this column.

        Args:
            key: The lowercased variable name.

        Returns:
            True while an input table may supply the column, else False.
        """
        return (
            not self.known
            and key not in self.hidden
            and not any(key in s.hidden for s in self.sources)
        )

    def fill_held(self, node: exp.Anonymous) -> None:
        """Replaces a held value with the variable or with null.

        A variable with no value and no possible input column becomes null.

        Args:
            node: The held-value call in the expression, which is replaced.
        """
        column = node.expressions[0]
        key = column.name.lower()
        if key in self.values or self.could_be_input(key):
            node.replace(column)
        else:
            node.replace(exp.Null())

    def substitute(self, tree: exp.Expression) -> exp.Expression:
        """Returns an expression with variables replaced by their values.

        Array elements are named as well, using the values they hold now.

        Args:
            tree: The expression to substitute into; it is not changed.

        Returns:
            A copy of the expression with each variable and array element
            replaced.
        """
        self.written += _size(tree)
        holder = exp.Paren(this=tree.copy())
        for node in list(holder.find_all(exp.Anonymous)):
            if node.this == p.HELD:
                self.fill_held(node)
        nodes = list(
            holder.find_all(exp.Column, exp.Bracket, exp.Anonymous, exp.Lag)
        )
        for node in reversed(nodes):
            if _is_lag(node) and not (
                isinstance(node, exp.Anonymous) and called(node) in self.arrays
            ):
                before = _bracketed(self.lag(node), node)
                node.replace(keep_text(before, node))
            elif isinstance(node, exp.Column):
                if self.is_array_name(node):
                    continue
                if only_columns() and node.name.lower() in self.arrays:
                    node.replace(self.whole_array(node))
                    continue
                node.replace(_bracketed(self.read(node.name), node))
            elif isinstance(node, exp.Bracket):
                self.replace_element(node, node.this, node.expressions)
            elif called(node) in self.arrays and len(node.expressions) == 1:
                self.replace_element(node, node, node.expressions)
            elif called(node) == "dim" and self.is_dim_of_array(node):
                size = len(self.arrays[node.expressions[0].name.lower()])
                node.replace(exp.Literal.number(size))
        return holder.this

    def is_array_name(self, node: exp.Column) -> bool:
        """Tells whether a column node names an array, not a value.

        Args:
            node: The column node to check.

        Returns:
            True when the node names a known array used as a bracket base or an
            array call argument.
        """
        parent = node.parent
        if node.name.lower() not in self.arrays:
            return False
        if isinstance(parent, exp.Bracket) and parent.this is node:
            return True
        return isinstance(parent, exp.Anonymous) and (
            called(parent) in self.arrays
            and called(parent) == node.name.lower()
            or called(parent) == "dim"
        )

    def whole_array(self, node: exp.Column) -> exp.Expression:
        """Gives the size or every member of an array named bare.

        An array named with no element: hbound and lbound ask only for its
        size, and any other call reads every member.

        Args:
            node: The column node naming the array with no element.

        Returns:
            Null for a size request, otherwise a tuple of reads of the array's
            members.
        """
        if called(node.parent) in {"hbound", "lbound"}:
            return exp.Null()
        members = self.arrays[node.name.lower()]
        self.written += len(members)
        return exp.Tuple(expressions=[self.read(m) for m in members])

    def is_dim_of_array(self, node: exp.Anonymous) -> bool:
        """Tells whether a dim call names a known array.

        Args:
            node: The anonymous call node to check.

        Returns:
            True when the call has one argument, a column naming a known array.
        """
        args = node.expressions
        return (
            len(args) == 1
            and isinstance(args[0], exp.Column)
            and args[0].name.lower() in self.arrays
        )

    def replace_element(
        self,
        node: exp.Expression,
        array: exp.Expression,
        indexes: list[exp.Expression],
    ) -> None:
        """Replaces an array element reference with its value.

        An index the code does not settle gives an unsettled value that lists
        every member.

        Args:
            node: The node holding the element reference, which is replaced.
            array: The node naming the array.
            indexes: The index expressions of the reference.

        Raises:
            Refused: when the name is not an array, the reference has other
                than one index, or the index is outside the array's bounds.
        """
        name = array.name.removeprefix(CALL)
        members = self.arrays.get(name.lower())
        if members is None or len(indexes) != 1:
            raise Refused(f"{name}[...] where {name} is not an array")
        at = _whole(indexes[0])
        if at is None:
            reason = (
                f"array {name} indexed by a value the code does not settle"
            )
            refuse(reason)
            read = [self.read(m) for m in members]
            value = unsettled(reason, indexes[0].copy(), *read)
            node.replace(keep_text(value, node))
            return
        if not 1 <= at <= len(members):
            raise Refused(f"array {name} indexed outside 1 to {len(members)}")
        node.replace(_bracketed(self.read(members[at - 1]), node))

    def element_name(self, item: p.Assign) -> str:
        """Gives the variable name that an assignment sets.

        Args:
            item: The assignment, whose index picks an array member when it has
                one.

        Returns:
            The variable name, or the name of the array member it sets.

        Raises:
            Refused: when the item indexes a name that is not an array, or its
                index does not settle to a member of the array.
        """
        if item.index is None:
            return item.name
        members = self.arrays.get(item.name.lower())
        if members is None:
            raise Refused(f"{item.name}[...] where it is not an array")
        at = _whole(self.substitute(item.index))
        if at is None or not 1 <= at <= len(members):
            raise Refused(
                f"array {item.name} indexed by a value the code does not "
                "settle"
            )
        return members[at - 1]

    def kind_given(self, key: str, value: exp.Expression) -> str | None:
        """Gives the kind a value takes for a variable.

        The kind of a value for a variable: text where it does not show and a
        statement made the variable a text.

        Args:
            key: The lowercased variable name.
            value: The expression assigned to the variable.

        Returns:
            The kind of the value, text when the variable is sized text with no
            shown kind, or None when no kind shows.
        """
        sized = key in self.lengths or key in self.unsized
        if sized and self.kinds.get(key) == "text":
            return self.kind_of(value) or "text"
        return self.kind_of(value)

    def hold(self, name: str, value: exp.Expression) -> exp.Expression:
        """Keeps a value for a variable, refusing runaway growth.

        A line that uses a variable twice doubles the tree that stands for it,
        so every value made from earlier ones is stored through here.

        Args:
            name: The variable name the value is kept under.
            value: The expression built for the variable.

        Returns:
            The value, to be stored as the variable's value.

        Raises:
            Refused: when the value is built from earlier values too many times
                over to write as SQL.
        """
        if next(islice(value.walk(), HELD_LIMIT, None), None) is None:
            return value
        if self.points:
            return value
        # SQL is refused only for growth: what the program itself wrote,
        # used a few times over, is still written
        if _size(value) > HELD_LIMIT + 4 * self.written:
            raise Refused(
                f"{name} is built from earlier values so many times over "
                "that it is too long to write as SQL"
            )
        return value

    def assign(
        self,
        name: str,
        value: exp.Expression,
        statement: Statement | None = None,
    ) -> None:
        """Set a variable to a value.

        Args:
            name: The variable, as the code writes it.
            value: What it is set to.
            statement: The SAS statement that sets it, added to the chain.

        Returns:
            Nothing.

        Raises:
            Refused: The variable is one a merge keeps.
        """
        key = name.lower()
        if statement is not None:
            value_chain.add(value, making=[statement])
        if key in self.kept:
            if not self.by_row:
                self.reset(name, self.hold(name, value))
                return
        if key in self.retained:
            raise Refused(
                f"{name} is changed, and SAS keeps a variable a merge read "
                "from one row of a group to the next"
            )
        new = key not in self.values and key not in self.assigned
        self.assigned.add(key)
        fresh = key not in self.values or key in self.from_input
        if fresh and self.could_be_input(key):
            self.read(name)
            if key not in self.proven:
                self.maybe.setdefault(key, name)
        self.check(value)
        kind = self.kind_given(key, value)
        had = self.kinds.get(key)
        if kind and had and kind != had:
            refuse(
                f"{name} holds a {had} and is given a {kind}: SAS converts "
                "it silently"
            )
        if kind and not had:
            self.kinds[key] = kind
        if kind == "text":
            value = self.cut_text(name, value, new=new)
            if key in self.maybe:
                self.flag(
                    "text-length",
                    f"{name} is text: if the table already has {name}, SAS "
                    "cuts the new value to that column's length, which the "
                    "code does not show; here it is cut to "
                    + (
                        "the length the step gives it"
                        if key in self.declared
                        else "the length of the first value"
                    ),
                )
        self.names.setdefault(key, name)
        if key not in self.from_input:
            self.order.setdefault(key)
        self.values[key] = self.hold(name, value)

    def cut_text(
        self, name: str, value: exp.Expression, new: bool
    ) -> exp.Expression:
        """Cuts a text value to the variable's length, as SAS does.

        A text longer than the variable holds is cut, as SAS does. Where the
        length is not known, a flag is recorded instead.

        Args:
            name: The variable name as the code wrote it.
            value: The expression assigned to the variable.
            new: True when the assignment is the first to set the variable.

        Returns:
            The value, cut to the variable's length where that length is known,
            otherwise unchanged.

        Raises:
            Refused: when the variable takes its length from a format that does
                not show it.
        """
        if only_columns():
            return value
        key = name.lower()
        if key in self.unsized:
            raise Refused(
                f"{name} takes its length from a format that does not show it"
            )
        size = self.lengths.get(key)
        if size is None and new and _is_text_literal(value):
            size = self.lengths[key] = max(1, len(value.name))
        if size is None:
            self.flag(
                "text-length",
                f"{name} is text with the length it has in its table or "
                "its first value; a longer text assigned to it would be "
                "cut in SAS and is not here",
            )
            return value
        if _is_text_literal(value):
            if len(value.name) <= size:
                return value
            return exp.Literal.string(value.name[:size].rstrip())
        cut = exp.Substring(
            this=value,
            start=exp.Literal.number(1),
            length=exp.Literal.number(size),
        )
        sas_rows.note(cut, f"SAS: {name} holds {size} characters")
        return cut

    def condition(self, tree: exp.Expression) -> exp.Expression:
        """Turns a SAS condition into a SQL boolean expression.

        A condition as SAS reads it: true for a number that is neither 0 nor
        missing.

        Args:
            tree: The condition expression as the code wrote it.

        Returns:
            A boolean expression, comparing a number with zero where the
            condition is numeric.

        Raises:
            Refused: when the condition is text, which SAS does not allow.
        """
        value = self.substitute(tree)
        self.check(value)
        if only_columns():
            return value
        if self.kind_of(value) == "text":
            raise Refused("a text used as a condition: SAS does not allow it")
        inner = value
        while isinstance(inner, exp.Paren):
            inner = inner.this
        if isinstance(inner, CONDITIONS):
            return value
        return exp.NEQ(
            this=exp.Coalesce(this=value, expressions=[exp.Literal.number(0)]),
            expression=exp.Literal.number(0),
        )

    @cached_property
    def one_output(self) -> bool:
        """Whether one OUTPUT writes every row, nothing kept between rows.

        The conditions around it then choose rows only.
        """
        body = [item for item, _ in _flat(self.step.body)]
        # `retain _numeric_` may keep a name set here
        listed = any(
            name.lower() in SPECIAL_LISTS
            for item in body
            if isinstance(item, p.Retain)
            for name, _ in item.names
        )
        written = sum(isinstance(item, p.Output) for item in body)
        return written == 1 and not (listed or self._keeps)

    @property
    def _keeps(self) -> bool:
        """Tells whether the step keeps any value from row to row.

        Returns:
            True when the step has kept, row or merge state.
        """
        return bool(self.kept or self.rows or self.merge)

    @cached_property
    def set_apart(self) -> set[str]:
        """The columns each block with its own OUTPUT sets."""
        nodes = p.set_in_every_block(self.step.body)
        return set() if self._keeps else {n.name.lower() for n in nodes}

    def _shown(self, key: str, path: list) -> exp.Expression:
        """The value a row is written with, under its conditions.

        For lineage, a value set in an open branch is shown under the
        conditions that chose it. The SQL has them as the row filter.

        Args:
            key: The lowercased variable name.
            path: The conditions that enclose the current statement.

        Returns:
            A copy of the value, wrapped in a CASE on the choosing conditions
            when lineage needs it.
        """
        value = self.values[key].copy()
        # A branch entered after it was set only chooses the row.
        chosen = [n for old, n in self.entered if old.get(key) != value]
        only_rows = self.one_output or key in self.set_apart
        if not (self.ctx.for_lineage and chosen) or only_rows:
            return value
        path = path[: max(chosen)]
        return exp.Case(
            ifs=[exp.If(this=self.path_condition(path), true=value)]
        )

    def snapshot(
        self, table: p.Name | None, path: list[exp.Expression]
    ) -> None:
        """Records one output row's values, refusing unsafe rows.

        Args:
            table: The table the row is written to, or None for a row with no
                table.
            path: The conditions under which this row is written.

        Raises:
            Refused: a kept column is not yet set, or too many rows are written
                by one read.
        """
        for key in self.kept:
            if key not in self.values:
                raise Refused(
                    f"a row is written before {self.names.get(key, key)} is "
                    "set, so it holds the value from the row before"
                )
        filters = [f.copy() for f in self.filters]
        if path:
            filters.append(self.path_condition(path))
        self.snapshots.append(
            Snapshot(
                table,
                {k: self._shown(k, path) for k in self.values},
                filters,
            )
        )
        if len(self.snapshots) > p.LOOP_LIMIT:
            raise Refused(
                f"more than {p.LOOP_LIMIT} rows written by one row read"
            )

    # -- what a text and a number are -----------------------------------

    def kind_of(self, node: exp.Expression) -> str | None:
        """Works out the Kind of an expression, or None if unknown.

        Args:
            node: The expression to classify.

        Returns:
            The Kind of the expression, text or num, or None when it is not
            known.
        """
        if isinstance(node, exp.Paren):
            return self.kind_of(node.this)
        if HELD_KIND in node.meta:
            return node.meta[HELD_KIND]
        if isinstance(node, exp.Literal):
            return "text" if node.is_string else "num"
        if isinstance(node, (*ARITHMETIC, *CONDITIONS, exp.Subquery)):
            return "num"
        if isinstance(node, (exp.DPipe, exp.Upper, exp.Lower, exp.Substring)):
            return "text"
        if isinstance(node, exp.Trim):
            return "text"
        if isinstance(node, exp.Anonymous):
            return "text" if node.name.lower() in TEXT_CALLS else None
        if isinstance(node, exp.Column):
            return self.kinds.get(node.name.lower())
        if isinstance(node, exp.Case):
            parts = [i.args["true"] for i in node.args["ifs"]]
            parts.append(node.args.get("default"))
            return _first(self.kind_of(x) for x in parts if x is not None)
        if isinstance(node, exp.Coalesce):
            return _first(
                self.kind_of(x) for x in (node.this, *node.expressions)
            )
        return None

    def check(self, value: exp.Expression) -> None:
        """Refuses text and number mixes SAS would convert silently.

        Nothing is checked when only columns are asked for.

        Args:
            value: The expression whose operators are checked.

        Raises:
            Refused: an operator joins or compares text and numbers, or does
                arithmetic on text.
        """
        if only_columns():
            return
        for node in value.find_all(*ARITHMETIC, *COMPARISONS, exp.DPipe):
            parts = [x for x in (node.this, node.args.get("expression")) if x]
            kinds = [self.kind_of(x) for x in parts]
            if isinstance(node, exp.DPipe):
                if "num" in kinds:
                    raise Refused(
                        "a number joined to a text with ||: SAS converts "
                        "it silently"
                    )
            elif isinstance(node, COMPARISONS):
                if "num" in kinds and "text" in kinds:
                    raise Refused(
                        "a text compared with a number: SAS converts one "
                        "of them silently"
                    )
            elif "text" in kinds:
                raise Refused(
                    "a text used in arithmetic: SAS converts it to a "
                    "number silently"
                )

    # -- writing the queries --------------------------------------------

    def make(self, target: p.Target) -> Made:
        """Builds the select for a step's output table.

        Options that cannot fold into the select are kept as a separate shaping
        stage.

        Args:
            target: The output table of the step, with its options.

        Returns:
            The output of the step, with its table, select tree and flags.

        Raises:
            Refused: a rename statement and a rename= option are used together.
        """
        mine = [
            s
            for s in self.snapshots
            if s.table is None or _key(s.table) == _key(target.table)
        ]
        empty = not mine
        if empty:
            mine = [
                Snapshot(
                    None,
                    {k: v.copy() for k, v in self.values.items()},
                    [exp.false()],
                )
            ]
        flags = list(self.flags)
        data = target.data
        if self.rename and data.rename:
            raise Refused("a rename statement and a rename= option together")
        # keep=, drop= and rename= of the output table go into the step's
        # own select, unless a where= or a rename statement sits between
        folded = data.where is None and not (
            self.rename and (data.keep is not None or data.drop)
        )
        statements = self.keep, self.drop, self.rename
        if folded:
            self.apply_options(data)
        selects = [self.select(s, flags) for s in mine]
        self.keep, self.drop, self.rename = statements
        tree = self.assemble(selects, target.table.name)
        if not folded:
            tree = data.shape(tree)
            stage(tree.args["from_"].this, f"{target.table.name}_unshaped")
        if not folded and data.keep is not None and _has_star(tree):
            flags.append(
                Flag(
                    "column-order",
                    "the columns of the input are not all named in the "
                    "code, so their order follows the keep list",
                )
            )
        _unqualify(tree)
        tree.meta["data_step"] = True
        for name in self.drop:
            self.retained.discard(name)
        return Made(
            target.table,
            tree,
            flags,
            self.unique,
            self.apart,
            self.order_kept,
        )

    def apply_options(self, data: dataset_options.DataSet) -> None:
        """Applies a table's keep, drop and rename options to a step.

        Args:
            data: The dataset options to apply, such as keep= or rename=.

        Raises:
            Refused: a named column is not in the table.
        """
        named = [*(data.keep or ()), *data.drop, *(o for o, _ in data.rename)]
        if self.known:
            visible = [k for k in self.visible() if k != STAR]
            for name in named:
                if name.lower() not in visible and not unknown_call(name):
                    raise Refused(
                        f"{name} in {data.text} is no column of the table"
                    )
            data.columns_after(tuple(self.names.get(k, k) for k in visible))
        for name in named:
            self.names.setdefault(name.lower(), name)
        if data.keep is not None:
            self.keep = [
                n.lower()
                for n in data.keep
                if self.keep is None or n.lower() in self.keep
            ]
        self.drop = self.drop + [n.lower() for n in data.drop]
        if data.rename:
            self.rename = dict(data.rename)

    def visible(self) -> list[str]:
        """Lists the names a table keeps, in order.

        A name left out by a keep or drop of the statements or options is not
        listed, nor is a hidden one.

        Returns:
            The kept names in order, with STAR where the input's own columns
            come.
        """
        keep = self.keep and {k.lower() for k in self.keep}
        drop = {d.lower() for d in self.drop}
        return [
            key
            for key in self.order
            if key not in self.hidden
            and (
                key == STAR
                or key not in drop
                and (keep is None or key in keep)
            )
        ]

    def select(self, snap: Snapshot, flags: list[Flag]) -> exp.Select:
        """Builds the select for one snapshot of a step.

        Args:
            snap: The snapshot of values and filters to select from.
            flags: The list to which this select adds its warnings.

        Returns:
            The select query for the snapshot.

        Raises:
            Refused: a step with no set statement filters rows.
        """
        rename = {k.lower(): v for k, v in self.rename.items()}
        entries = self.visible()
        self.replaced = set()
        self.late_rename = {}
        items: list[exp.Expression] = []
        order_unknown = False
        for key in entries:
            if key == STAR:
                star, loose = self.star(snap, rename)
                if loose:
                    order_unknown = True
                items.extend(star)
                continue
            items.append(self.item(key, snap, rename))
        if order_unknown:
            flags.append(
                Flag(
                    "column-order",
                    "the columns of the input are not all named in the "
                    "code, so their order follows the keep list",
                )
            )
        flags.extend(self.stack_flags())
        query = exp.Select(expressions=items)
        source = self.from_clause()
        where = self.input_where()
        if self.rows:
            table = self.step.outputs[0].table.name
            source = stage(
                self.rows.stage(source, where).subquery("sas_rows_in_order"),
                f"{table}_in_order",
            )
            where = []
        if source is not None:
            query.set("from_", exp.From(this=source))
        where += snap.filters
        if where:
            if source is None:
                raise Refused("a step with no set statement that filters rows")
            query.set("where", exp.Where(this=exp.and_(*where)))
        self.totals.look_at(query)
        for flag in self.after_apply(query):
            flags.append(flag)
        ensure = self.columns_to_ensure(query)
        query = sas_rows.apply(query)
        self.put_in_relations(query)
        if ensure:
            self.ensure_columns(query, ensure)
        if self.late_rename:
            query = _renamed_after(query, self.late_rename)
            stage(query.args["from_"].this, "before_rename")
        return query

    def put_in_relations(self, query: exp.Select) -> None:
        """Puts tables read with options into the query where named.

        Each such table is its relation, the read with its options, placed
        where the query held its name.

        Args:
            query: The select whose table names are replaced.
        """
        found = {s.table.name: s.relation for s in self.sources if s.relation}
        for table in list(query.find_all(exp.Table)):
            if not table.db and table.name in found:
                table.replace(found[table.name].copy())

    def columns_to_ensure(self, query: exp.Select) -> list[str]:
        """Names columns the step may set that the input may lack.

        Each such column is replaced by `*` or has its old value kept in a
        branch.

        Args:
            query: The select of the step, before ensuring columns are present.

        Returns:
            The column names to ensure, as the table spells them.
        """
        read = {
            c.name.lower()
            for c in query.find_all(exp.Column)
            if c.table.lower() == self.qualifier.lower()
        }
        named = [
            name
            for key, name in self.maybe.items()
            if key in self.replaced or key in read
        ]
        return named + [
            name
            for key, name in self.declared_only.items()
            if key not in self.maybe
        ]

    def ensure_columns(self, query: exp.Select, names: list[str]) -> None:
        """Makes sure the input holds each named column.

        SAS replaces a column the table has, and adds the others last.

        Args:
            query: The select whose source is the input to change.
            names: The column names to make sure the input holds.
        """
        nothing = (
            exp.Select(expressions=[self._nothing(query, n) for n in names])
            .from_(
                stage(exp.select("1 as one").subquery("one_row"), "one_row")
            )
            .where(exp.false())
        )
        sas_rows.note(
            nothing,
            f"SAS: {', '.join(names)}: added where {self.input_label()} has "
            "no such column",
        )
        source = query.args["from_"].this
        added = "_".join(names) if len(names) < 3 else "new_columns"
        if self.stacked:
            union = source.this
            source.set(
                "this",
                exp.Union(
                    this=union,
                    expression=nothing,
                    distinct=False,
                    by_name=True,
                ),
            )
            return
        alias = f"{self.qualifier}_with_set_columns"
        union = exp.Union(
            this=exp.Select(expressions=[exp.Star()]).from_(source.copy()),
            expression=nothing,
            distinct=False,
            by_name=True,
        )
        table = self.sources[0].counted or self.sources[0].table
        held = stage(union.subquery(alias), f"{table.name}_with_{added}")
        query.set("from_", exp.From(this=held))
        for _, column in list(sas_rows.all_columns(query)):
            if column.table.lower() == self.qualifier.lower():
                column.set("table", None)

    def _nothing(self, query: exp.Select, name: str) -> exp.Alias:
        """Makes a null stand-in for a column the input may lack.

        The column is marked when the query does not read it from the input, so
        no hop may ask the input for it.

        Args:
            query: The select being built, used to find what it reads.
            name: The column name.

        Returns:
            The null alias for the name, marked unread if the query does not
            read it.
        """
        column = exp.Alias(this=exp.Null(), alias=ident(name))
        column.meta[UNREAD_INPUT] = not any(
            c.name.lower() == name.lower()
            and c.table.lower() == self.qualifier.lower()
            for c in query.find_all(exp.Column)
        )
        return column

    def stack_flags(self) -> list[Flag]:
        """Flags stacked tables whose columns the code does not name.

        The flag warns that text lengths follow the first table that has a
        column, as in SAS.

        Returns:
            A stack-lengths flag when the stacked tables leave columns unnamed,
            else an empty list.
        """
        if not (self.stacked and not self.known):
            return []
        return [
            Flag(
                "stack-lengths",
                "the tables stacked have columns that the code does not "
                "name: a text column takes its length from the first table "
                "that has it, as in SAS, but a longer text from a later "
                "table is not cut here",
            )
        ]

    def after_apply(self, query: exp.Select) -> list[Flag]:
        """Flags a query that mixes dates and datetimes.

        Args:
            query: The select to check for mixed dates and datetimes.

        Returns:
            A date-and-datetime flag when the query mixes them, else an empty
            list.
        """
        found = []
        if sas_rows.mixes_dates_and_datetimes(query):
            found.append(Flag("date-and-datetime", sas_rows.DATE_AND_DATETIME))
        return found

    def input_label(self) -> str:
        """Names the input in messages, or the set tables if stacked.

        Returns:
            The name of the input table, or the phrase for the set tables.
        """
        if self.stacked or not self.sources:
            return "the set tables"
        source = self.sources[0]
        return (source.counted or source.table).name

    def item(
        self, key: str, snap: Snapshot, rename: dict[str, str]
    ) -> exp.Expression:
        """Builds the select item that shows one column's value.

        Args:
            key: The lowercased name of the column.
            snap: The snapshot whose value the column takes.
            rename: The renames the statements give, by lowercased name.

        Returns:
            The value under the shown name, or the bare column when unchanged.
        """
        shown = rename.get(key, self.names.get(key, key))
        value = snap.values.get(key)
        if value is None:
            value = _missing()
        elif (
            isinstance(value, exp.Column)
            and value.name.lower() == shown.lower()
        ):
            return value.copy()
        return exp.Alias(this=value.copy(), alias=ident(shown))

    def star(
        self, snap: Snapshot, rename: dict[str, str]
    ) -> tuple[list[exp.Expression], bool]:
        """Gives the input's own columns not named in the code.

        Where the keep list names columns, they are listed; otherwise a star
        with except, replace and rename options is used.

        Args:
            snap: The snapshot whose values are replaced.
            rename: The renames to apply, by lowercased name.

        Returns:
            The star or named items, and whether the column order is unknown.
        """
        explicit = {k for k in self.order if k != STAR}
        renamed = {k: v for k, v in rename.items() if k not in explicit}
        keep = self.keep
        if keep is not None:
            named = [k for k in keep if k not in explicit]
            return [self.input_item(k, snap, rename) for k in named], True
        dropped = [d for d in self.drop if d not in explicit] + self.leading
        replaced = [
            exp.Alias(this=snap.values[k].copy(), alias=ident(self.names[k]))
            for k in self.order_from_input()
            if k not in explicit
            and k in snap.values
            and not _is_same_column(snap.values[k], k)
            and k not in dropped
        ]
        self.replaced = {r.alias.lower() for r in replaced}
        # `except` names a column, so the table has to hold it
        for d in dropped:
            if self.could_be_input(d) and d not in self.maybe:
                self.declared_only.setdefault(d, self.names.get(d, d))
        self.replaced.update(d for d in dropped if d in self.maybe)
        args: dict = {}
        if dropped:
            args["except_"] = [ident(self.names.get(d, d)) for d in dropped]
        if replaced:
            args["replace"] = replaced
        if renamed:
            if replaced:
                self.late_rename = renamed
            else:
                args["rename"] = _rename_items(renamed)
        star = exp.Star(**args)
        if self.read_by is not None:
            value_chain.stamp(star, deciding=[self.read_by])
        return [star], False

    def input_item(
        self, key: str, snap: Snapshot, rename: dict[str, str]
    ) -> exp.Expression:
        """Builds the item for an input column named in a keep list.

        Args:
            key: The lowercased name of the column.
            snap: The snapshot whose value the column may take.
            rename: The renames, by lowercased name, to apply to the column.

        Returns:
            The item for the column, aliased when the code renames it.
        """
        if key in snap.values:
            return self.item(key, snap, rename)
        column = self.column(self.names.get(key, key))
        if key in rename:
            return exp.Alias(this=column, alias=ident(rename[key]))
        return column

    def order_from_input(self) -> list[str]:
        """Lists the columns read from the input, sorted by name.

        Returns:
            The names the input supplies, in sorted order.
        """
        return sorted(self.from_input)

    def from_clause(self) -> exp.Expression | None:
        """Gives the FROM source of the select, stacking if needed.

        Returns:
            The table or stacked subquery to read, or None when there is no
            input.
        """
        if not self.sources:
            return None
        if not self.stacked:
            return self.sources[0].table.copy()
        return stage(stack(self.sources).subquery("stacked"), "stacked")

    def input_where(self) -> list[exp.Expression]:
        """Returns copies of the first source's WHERE conditions.

        The copies let callers use the conditions without changing the source's
        own list. An empty list is returned when the step is stacked or has no
        sources.

        Returns:
            Copies of the first source's WHERE conditions, or an empty list
            when the step is stacked or has no sources.
        """
        if self.stacked or not self.sources:
            return []
        return [w.copy() for w in self.sources[0].where]

    def assemble(self, selects: list[exp.Select], name: str) -> exp.Select:
        """Combines the selects into one query under the given name.

        A single select is returned unchanged. Several selects are joined with
        UNION ALL and staged under the name, and the outer select names its
        columns after the first select.

        Args:
            selects: The selects to combine, in order; the first one sets the
                column names.
            name: Name used to label the staged union.

        Returns:
            A select that reads the combined rows, or the only select given.
        """
        if len(selects) == 1:
            return selects[0]
        union = selects[0]
        for nxt in selects[1:]:
            union = exp.Union(this=union, expression=nxt, distinct=False)
        names = [e.alias_or_name for e in selects[0].expressions]
        if any(isinstance(e, exp.Star) for e in selects[0].expressions):
            outer: list[exp.Expression] = [exp.Star()]
        else:
            outer = [
                exp.Column(this=ident(n), table=ident(WRITTEN)) for n in names
            ]
        rows = stage(union.subquery(WRITTEN), f"{name}_{WRITTEN}")
        return exp.Select(expressions=outer).from_(rows)


def _rename_items(renamed: dict[str, str]) -> list[exp.Expression]:
    """Builds alias expressions that rename columns.

    Args:
        renamed: Maps each old column name to its new name.

    Returns:
        One aliased column expression per rename, in the mapping's order.
    """
    return [
        exp.Alias(this=exp.Column(this=ident(old)), alias=ident(new))
        for old, new in renamed.items()
    ]


def _renamed_after(query: exp.Select, renamed: dict[str, str]) -> exp.Select:
    """Wraps a query in a select that renames its columns.

    SAS renames after the step. DuckDB takes REPLACE and RENAME of one column
    apart, so the rename is a layer over the step.

    Args:
        query: The select for the step whose columns are renamed.
        renamed: Maps each old column name to its new name.

    Returns:
        A select of all columns from the step, with the renames applied.
    """
    star = exp.Star(rename=_rename_items(renamed))
    return exp.Select(expressions=[star]).from_(query.subquery("step"))


def stack(sources: list[Source]) -> exp.Expression:
    """Builds a UNION that stacks the rows of several tables.

    Mirrors `set a b`: each table's rows, with a column one table lacks missing
    there. Falls back to stacking by name when any table's columns are unknown.

    Args:
        sources: The tables to stack, in the order SAS reads them.

    Returns:
        A union of one select per table, with missing columns as NULL.
    """
    if any(source.columns is None for source in sources):
        return _stack_by_name(sources)
    names: dict[str, str] = {}
    for source in sources:
        for column in source.columns or []:
            names.setdefault(column.lower(), column)
    branches = []
    for source in sources:
        have = {c.lower() for c in source.columns or []}
        items = [
            exp.Column(this=ident(shown), table=ident(source.qualifier))
            if key in have
            else exp.Alias(this=exp.Null(), alias=ident(shown))
            for key, shown in names.items()
        ]
        branches.append(_branch(source, items))
    union = branches[0]
    for nxt in branches[1:]:
        union = exp.Union(this=union, expression=nxt, distinct=False)
    return union


def _stack_by_name(sources: list[Source]) -> exp.Expression:
    """Stacks tables by column name when columns are unknown.

    The tables' columns are not all named in the code. The first table's
    columns come first, then each new one, as in SAS.

    Args:
        sources: The tables to stack, in the order SAS reads them.

    Returns:
        A union of one select per table, matched by column name.
    """
    branches = []
    for source in sources:
        if source.columns is None:
            items: list[exp.Expression] = [exp.Star()]
        else:
            items = [
                exp.Column(this=ident(c), table=ident(source.qualifier))
                for c in source.columns
            ]
        branches.append(_branch(source, items))
    union = branches[0]
    for nxt in branches[1:]:
        union = exp.Union(
            this=union, expression=nxt, distinct=False, by_name=True
        )
    return union


def _branch(source: Source, items: list[exp.Expression]) -> exp.Select:
    """Builds one select that reads a source table.

    Args:
        source: The table to read, with its filter and any named value.
        items: The select items to put in the select.

    Returns:
        A select of the items, plus the named value when there is one, from the
        source table, filtered by its where conditions.
    """
    if source.named:
        name, value = source.named
        items = [*items, exp.alias_(value.copy(), name.copy())]
    query = exp.Select(expressions=items).from_(source.table.copy())
    if source.where:
        query.set("where", exp.Where(this=exp.and_(*source.where)))
    return query


# -- helpers -----------------------------------------------------------------


def _flat(items: list, top: bool = True) -> Iterator[tuple[object, bool]]:
    """Yields each item, flagging whether it is top level.

    Items inside a branch or loop are flagged False, and so are the items
    inside a group's or loop's body.

    Args:
        items: The list of parsed items to walk.
        top: Whether these items sit at the top level, not inside a branch or
            loop.

    Yields:
        Each item with True when it is top level, otherwise False.
    """
    for item in items:
        yield item, top
        if isinstance(item, p.If):
            yield from _flat(item.then, False)
            yield from _flat(item.other, False)
        elif isinstance(item, (p.Group, p.Loop)):
            yield from _flat(item.body, False)


def _key(name: p.Name) -> tuple[str, str]:
    """Gives the key that names a table by library and name.

    Args:
        name: The SAS name whose library and table name form the key.

    Returns:
        A pair of the normalised library and the table name.
    """
    return library_of(name.library), name.name


def _unqualify(tree: exp.Select) -> None:
    """Drops table prefixes from a select that reads one table.

    A select that reads one table needs no prefix on its columns, so table
    qualifiers and aliases are cleared, except in selects with joins.

    Args:
        tree: The select to change in place.
    """
    for column in tree.find_all(exp.Column):
        select = column.find_ancestor(exp.Select)
        if select is None or not select.args.get("joins"):
            column.set("table", None)
    for table in tree.find_all(exp.Table):
        select = table.find_ancestor(exp.Select)
        if select is None or not select.args.get("joins"):
            table.set("alias", None)


def _has_star(tree: exp.Select) -> bool:
    """Tells whether a select lists all columns with a star.

    Args:
        tree: The select to check.

    Returns:
        True when one of the select's expressions is a star.
    """
    return any(isinstance(e, exp.Star) for e in tree.expressions)


def _size(tree: exp.Expression) -> int:
    """Counts the nodes in an expression tree.

    Args:
        tree: The expression to measure.

    Returns:
        The number of nodes in the tree, including the root.
    """
    return sum(1 for _ in tree.walk())


def _reads_only(value: exp.Expression) -> exp.Expression:
    """Reduces a value to what lineage reads from it.

    Keeps one of each column, doubt and window. Once a window is seen, columns
    that only order rows are left out, since tracing each column to its root is
    quadratic.

    Args:
        value: The expression to reduce.

    Returns:
        A placeholder holding one copy of each column, doubt and window that
        the value reads.
    """
    read: dict[tuple, exp.Expression] = {}
    windowed = False
    for node in value.walk():
        if isinstance(node, exp.Column):
            # outside a window nothing only orders: not asked, as the
            # climb to the root from each column is quadratic
            if not (windowed and only_orders(node)):
                same = tuple(node.meta.get(data_step_join.SAME_KEY, ()))
                # not `node.sql()`: a long value holds thousands of columns
                parts = tuple((part.name, part.quoted) for part in node.parts)
                read[(parts, same)] = node
        elif (why := why_unsettled(node)) is not None:
            read[(node.name, why)] = exp.Anonymous(
                this=node.name, expressions=[node.expressions[0].copy()]
            )
        elif isinstance(node, exp.Subquery):
            read[(node.sql(),)] = node
        elif isinstance(node, exp.Window):
            windowed = True
            read[("over",)] = exp.Window(this=exp.Anonymous(this=TOO_LONG))
    return exp.Anonymous(
        this=TOO_LONG, expressions=[n.copy() for n in read.values()]
    )


def _constant(held: exp.Expression) -> exp.Expression | None:
    """A held value that reads nothing, but whose shape can still be read.

    Array indexes and loop bounds are worked out from it.

    Args:
        held: The value held, which reads no column.

    Returns:
        The whole number it comes to, a copy of it where it is small, or
        None where a copy could grow without end.
    """
    number = _whole(held)
    # past this a float no longer holds every whole number
    if number is not None and abs(number) < 2**53:
        literal = exp.Literal.number(number)
        value_chain.stamp(literal, *value_chain.chain_of(held))
        return literal
    return held.copy() if _size(held) <= SMALL_CONSTANT else None


def _bracketed(value: exp.Expression, at: exp.Expression) -> exp.Expression:
    """Brackets an expression where its place would bind wrongly.

    `value` takes the place of `at`, in brackets where it would otherwise bind
    to its neighbours.

    Args:
        value: The expression to place.
        at: The node that the value will take the place of, in the tree.

    Returns:
        The value itself, or a parenthesised version of it when it needs
        brackets.
    """
    if isinstance(value, (exp.Binary, exp.Unary, exp.Predicate)) and (
        isinstance(at.parent, (exp.Binary, exp.Unary, exp.Between, exp.In))
    ):
        return exp.Paren(this=value)
    return value


def _missing() -> exp.Expression:
    """Gives the expression for a missing value, NULL.

    Returns:
        A NULL expression.
    """
    return exp.Null()


def _first(kinds: Iterable[str | None]) -> str | None:
    """Gives the first kind that is set, or None.

    Args:
        kinds: The kinds to pick from, in order.

    Returns:
        The first kind that is not empty or None, otherwise None.
    """
    return next((k for k in kinds if k), None)


def _is_text_literal(node: exp.Expression) -> bool:
    """Tells whether a node is a string literal.

    Args:
        node: The expression to check.

    Returns:
        True when the node is a literal holding a string.
    """
    return isinstance(node, exp.Literal) and node.is_string


def _is_lag(node: exp.Expression) -> bool:
    """Tells whether a node is a lag or dif call.

    Matches the SQL lag function, and anonymous lag or dif calls with an
    optional number suffix.

    Args:
        node: The expression to check.

    Returns:
        True for a Lag node, or an anonymous lag or dif call such as lag2 or
        dif1.
    """
    if isinstance(node, exp.Lag):
        return True
    return isinstance(node, exp.Anonymous) and bool(
        re.fullmatch(r"(lag|dif)\d*", called(node))
    )


def _is_same_column(node: exp.Expression, key: str) -> bool:
    """Tells whether a node is a column with the given name.

    Args:
        node: expression to check.
        key: lowercase column name to match against.

    Returns:
        True when node is a column whose name matches key, ignoring case.
    """
    return isinstance(node, exp.Column) and node.name.lower() == key


def _whole(node: exp.Expression) -> int | None:
    """The whole number a literal arithmetic expression comes to.

    Args:
        node: expression made of literals and arithmetic.

    Returns:
        the whole number the expression equals, or None if it is not literal
        arithmetic or not whole.
    """
    if isinstance(node, exp.Paren):
        return _whole(node.this)
    if isinstance(node, exp.Literal) and not node.is_string:
        try:
            return int(node.name)
        except ValueError:
            return None
    if isinstance(node, exp.Neg):
        inner = _whole(node.this)
        return None if inner is None else -inner
    if isinstance(node, (exp.Add, exp.Sub, exp.Mul)):
        a, b = _whole(node.this), _whole(node.expression)
        if a is None or b is None:
            return None
        return {exp.Add: a + b, exp.Sub: a - b, exp.Mul: a * b}[type(node)]
    return None


def _evidence(step: p.DataStep, wheres: list[p.Where]) -> dict[str, str]:
    """Which input columns a step proves as text or as a number.

    A column used as both text and number is refused, since SAS converts it
    silently.

    Args:
        step: DATA step whose body and outputs are checked.
        wheres: where conditions applied to the step's sources.

    Returns:
        a mapping from each column name to text or num, for the columns the
        code proves.

    Raises:
        Refused: a column is used as both a text and a number.
    """
    trees = [w.cond for w in wheres]
    trees += [t.data.where for t in step.outputs if t.data.where]
    for item, _top in _flat(step.body):
        for attribute in ("value", "cond", "start", "stop", "step", "index"):
            tree = getattr(item, attribute, None)
            if isinstance(tree, exp.Expression):
                trees.append(tree)
        if isinstance(item, (p.Set, p.Merge)):
            trees += [s.data.where for s in item.sources if s.data.where]
    texts: set[str] = set()
    numbers: set[str] = set()
    for tree in trees:
        for column in tree.find_all(exp.Column):
            if column_rules.proves_text(column):
                texts.add(column.name.lower())
            if _proves_number(column):
                numbers.add(column.name.lower())
    both = texts & numbers
    if both:
        refuse(
            f"{sorted(both)[0]} is used as a text and as a number: SAS "
            "converts silently"
        )
    return {**{n: "text" for n in texts}, **{n: "num" for n in numbers}}


def _proves_number(column: exp.Column) -> bool:
    """Tells whether context makes a column a number, not text.

    Concatenation with || does not prove a number, since it takes text.

    Args:
        column: column node to check against its parent expression.

    Returns:
        True when the column is in arithmetic or compared with a number
        literal.
    """
    parent = column.parent
    if isinstance(parent, exp.DPipe):
        return False
    if isinstance(parent, ARITHMETIC):
        return True
    if isinstance(parent, COMPARISONS):
        other = parent.right if parent.left is column else parent.left
        return isinstance(other, exp.Literal) and not other.is_string
    return False


# -- what each item does -----------------------------------------------------


def _set(run: Run, item: p.Set, path: list) -> None:
    """Reads a SET statement's sources into the step's run state.

    Each source keeps its own qualifier, so columns of several tables stay
    apart.

    Args:
        run: state the step is built in, updated in place.
        item: parsed SET statement.
        path: conditions enclosing the statement, empty at top level.
    """
    early = list(run.order)
    run.read_by = item.statement
    run.has_set = True
    wheres = [w.cond for w in run.where]
    many = len(item.sources) > 1
    taken: dict[str, int] = {}
    for target in item.sources:
        table = table_node(target.table)
        qualifier = target.table.written
        taken[qualifier.lower()] = taken.get(qualifier.lower(), 0) + 1
        if taken[qualifier.lower()] > 1:
            qualifier = f"{qualifier}_{taken[qualifier.lower()]}"
            table.set("alias", exp.TableAlias(this=ident(qualifier)))
        source = _source(run, target, table, qualifier, wheres)
        source.of = target.table
        if item.indsname:
            name = _table_name(target.table)
            source.named = (ident(item.indsname), name)
        run.sources.append(source)
    run.source = run.sources[0]
    run.step_source = item.sources[0].table
    run.step_data = item.sources[0].data
    unknown = [s for s in run.sources if s.columns is None]
    if many and unknown:
        run.order.setdefault(STAR)
    elif many:
        columns = {}
        for source in run.sources:
            for c in source.columns or []:
                columns.setdefault(c.lower(), c)
        for key, shown in columns.items():
            run.names.setdefault(key, shown)
            run.values[key] = run.column(shown)
            run.order.setdefault(key)
        run.names.update({k: v for k, v in columns.items()})
    elif run.source.columns is not None:
        for c in run.source.columns:
            run.names.setdefault(c.lower(), c)
            run.values[c.lower()] = run.column(c)
            run.order.setdefault(c.lower())
    else:
        run.order.setdefault(STAR)
    if item.nobs:
        key = item.nobs.lower()
        run.hidden.add(key)
        run.names[key] = item.nobs
        run.kinds[key] = "num"
        run.values[key] = _count(run.sources)
    if item.indsname:
        _indsname(run, item.indsname)
    if item.end:
        data_step_totals.last_row(run, item.end)
    run.named_before(early, cut=not item.typed)


def _table_name(name: p.Name) -> exp.Expression:
    """The name a SET indsname= variable holds for a table.

    WORK is written out too, since the code may leave the library off.

    Args:
        name: table name as parsed from the code.

    Returns:
        an upper-case string literal of library and table name, with WORK when
        none is given.
    """
    library = name.library or "work"
    return exp.Literal.string(f"{library}.{name.name}".upper())


def _indsname(run: Run, name: str) -> None:
    """Keeps a SET indsname= variable as a text column.

    With several tables the column holds each branch's table name; with one it
    is that table's name.

    Args:
        run: state the step is built in, updated in place.
        name: name of the indsname= variable.
    """
    key = run.temporary(name, "text")
    run.lengths[key] = INDSNAME_LENGTH
    if run.stacked:
        run.drop.append(key)
        run.values[key] = run.column(name)
    else:
        assert run.source is not None
        assert run.source.named is not None
        run.values[key] = run.source.named[1].copy()


def _count(sources: list[Source]) -> exp.Expression | None:
    """Counts the rows of each source for a NOBS variable.

    Args:
        sources: sources whose rows are counted.

    Returns:
        an expression that adds the row counts of the sources, or None when
        there are none.
    """
    total = None
    for source in sources:
        count = exp.Subquery(
            this=exp.Select(expressions=[exp.Count(this=exp.Star())]).from_(
                source.counted.copy()
            )
        )
        total = (
            count if total is None else exp.Add(this=total, expression=count)
        )
    return total


def _source(
    run: Run,
    target: p.Target,
    table: exp.Table,
    qualifier: str,
    wheres: list[exp.Expression],
) -> Source:
    """Stands in for one SET source with the columns it keeps.

    A source that filters, renames or selects columns gets its own staged
    relation; any other is read directly.

    Args:
        run: state the source is added to.
        target: parsed SET target with its data options.
        table: table node for the source.
        qualifier: name the source's columns are qualified by.
        wheres: where conditions of the step that apply to the source.

    Returns:
        the source, with its known columns and any staged relation.
    """
    data = target.data
    known = run.ctx.columns_of(
        library_of(target.table.library), target.table.name
    )
    if known is not None:
        columns: list[str] | None = list(data.columns_after(known))
    else:
        columns = list(data.known_columns() or ()) if data.keep else None
    if data.where is not None and wheres:
        run.flag(
            "where-ignored",
            f"a where statement is ignored for {target.table.written}: "
            "SAS uses the where= option on the table instead",
        )
        wheres = []
    changed = bool(data.keep is not None or data.drop or data.rename)
    if not changed and data.where is None:
        source = Source(table, qualifier, columns, [], [], None, table)
        source.where = [_qualify(cond, qualifier) for cond in wheres]
        return source
    statement = None
    if wheres:
        statement = _applied(exp.and_(*[w.copy() for w in wheres]))
    relation = data.relation(columns, statement, data_step=True)
    if data.where is not None or statement is not None:
        done = "filtered"
    else:
        done = "renamed" if data.rename else "selected"
    stage(relation, f"{target.table.name}_{done}")
    name = f"sas_source_{len(run.sources) + 1}"
    stand_in = exp.Table(
        this=ident(name), alias=exp.TableAlias(this=ident(ALIAS))
    )
    return Source(
        stand_in,
        ALIAS,
        columns,
        [],
        sorted(data.hidden()),
        relation,
        table.copy(),
    )


def _applied(cond: exp.Expression) -> exp.Expression:
    """Turns a step condition into the rows SAS keeps.

    Args:
        cond: condition as the step writes it.

    Returns:
        the condition as SAS applies it to the rows of a table.
    """
    return sas_rows.apply(exp.select("1").where(cond)).args["where"].this


def _qualify(cond: exp.Expression, qualifier: str) -> exp.Expression:
    """Gives every column in a condition a table qualifier.

    Args:
        cond: condition to qualify; it is not changed.
        qualifier: table name each column is given.

    Returns:
        a copy of the condition with every column qualified by the table name.
    """
    cond = cond.copy()
    for column in cond.find_all(exp.Column):
        column.set("table", ident(qualifier))
    return cond


def _merge(run: Run, item: p.Merge, path: list) -> None:
    """Reads a MERGE or UPDATE statement into lineage state.

    Many-to-many merges are refused, since SAS pairs their rows by position.

    Args:
        run: state the merge is built in, updated in place.
        item: parsed MERGE or UPDATE statement.
        path: conditions enclosing the statement, empty at top level.

    Raises:
        Refused: two tables share a name, a flag names a merged column, a merge
            is many-to-many, or an update's columns are not all named.
    """
    run.read_by = item.statement
    early = list(run.order)
    run.has_set = True
    keys = run.by
    sides, orders = [], []
    for i, (target, flag) in enumerate(
        zip(item.sources, item.flags, strict=True)
    ):
        side, order = _side(run, target, flag, keys)
        sides.append(side)
        orders.append(order)
    if len({s.alias.lower() for s in sides}) < len(sides):
        raise Refused("two tables of one name in a merge")
    for flag in item.flags:
        if flag and any(flag.lower() in (s.columns or {}) for s in sides):
            raise Refused(f"in={flag} names a column of a merged table")
    repeats = [
        i
        for i, order in enumerate(orders)
        if order and {n for n, _ in order} - set(keys)
    ]
    if len(repeats) > 1:
        names = " and ".join(sides[i].alias for i in repeats)
        why = (
            f"many-to-many merge: {names} are each sorted within "
            f"{' '.join(keys)}, so both repeat a key, and SAS pairs the rows "
            "by position"
        )
        refuse(why)
        run.flag(ROWS_PAIRED, why)
    required = [
        i
        for i, side in enumerate(sides)
        if side.flag and side.flag.lower() in run.required
    ]
    if item.update:
        many = -1
    else:
        many = repeats[0] if repeats else (required[0] if required else 0)
    for i, target in enumerate(item.sources):
        if i != many:
            run.unique.append((target.table, tuple(keys)))
    order = orders[many] if repeats else None
    query, columns = data_step_join.merged(
        sides,
        keys,
        many,
        order[len(keys) :] if order else None,
        required,
        item.update,
        stage,
    )
    if item.update and columns is None:
        raise Refused(
            "update needs both tables' columns named, to tell which of them "
            "the transaction changes"
        )
    _keep_apart(run, item, sides, keys)
    _read_as(run, query, columns, "updated" if item.update else "merged")
    if order:
        run.order_kept = order
    for i, side in enumerate(sides):
        if i != many:
            run.retained.update(set(side.columns or {}) - set(keys))
            if side.columns is None:
                run.unseen.append(item.sources[i].table)
    run.retained.update(keys)
    for flag in item.flags:
        if flag:
            key = flag.lower()
            run.hidden.add(key)
            run.names[key] = flag
            run.kinds[key] = "num"
            run.values[key] = run.column(flag)
            run.drop.append(key)
    run.named_before(early)


def _side(
    run: Run, target: p.Target, flag: str | None, keys: list[str]
) -> tuple[data_step_join.Side, list[tuple[str, str]] | None]:
    """One table of a merge, with the order a sort left it.

    Args:
        run: state the merge is built in.
        target: merged table as parsed from the code.
        flag: in= variable that marks the table's contribution, or None.
        keys: BY variables of the merge.

    Returns:
        the merge side for the table, and the sort order it was left in, if
        any.

    Raises:
        Refused: a BY key is not in the table, or the table is sorted in
            another order than the BY keys.
    """
    source = _source(run, target, table_node(target.table), "", [])
    alias = target.table.written
    relation = source.relation or source.table
    columns = None
    if source.columns is not None:
        columns = {c.lower(): c for c in source.columns}
        for key in keys:
            if key not in columns:
                raise Refused(f"{key} is not in {alias}")
    library, name = library_of(target.table.library), target.table.name
    order = run.ctx.order_of(library, name)
    if order:
        order = [(n.lower(), d) for n, d in order]
        if [n for n, _ in order[: len(keys)]] != keys[: len(order)]:
            raise Refused(
                f"{alias} is sorted by another order than "
                f"{' '.join(keys)}, which SAS does not accept"
            )
    return data_step_join.Side(alias, relation, columns, flag), order


def _keep_apart(
    run: Run, item: p.Merge, sides: list[data_step_join.Side], keys: list[str]
) -> None:
    """Limits what tables with unnamed columns may share.

    A table whose columns are not all named must share no named column but the
    keys. A flag is raised so a test can catch a shared column the code does
    not name.

    Args:
        run: state the merge is built in, updated in place.
        item: parsed MERGE statement.
        sides: merge sides of the tables, in statement order.
        keys: BY variables of the merge.
    """
    named = dict.fromkeys(
        name
        for side in sides
        for name in side.columns or {}
        if name not in keys
    )
    unknown = [
        target.table
        for target, side in zip(item.sources, sides, strict=True)
        if side.columns is None
    ]
    for i, table in enumerate(unknown):
        if named:
            run.apart.append((table, None, tuple(named)))
        for other in unknown[i + 1 :]:
            run.apart.append((table, other, tuple(keys)))
    if unknown:
        run.flag(
            "merge-columns",
            "the columns of a merged table are not all named in the code; a "
            "test fails if the tables share one the code does not name",
        )


def _read_as(
    run: Run, query: exp.Select, columns: dict[str, str] | None, what: str
) -> None:
    """Reads a merge result as the table of a SET statement.

    A result with unnamed columns is read as a table with no known columns.

    Args:
        run: state the step is built in, updated in place.
        query: merge query whose result is read as a table.
        columns: named columns of the result, or None when not all are named.
        what: word added to the staged table's name, such as merged or updated.
    """
    name = f"{run.step.outputs[0].table.name}_{what}"
    stand_in = exp.Table(this=ident(name))
    source = Source(
        stand_in,
        "",
        None if columns is None else list(columns.values()),
        [],
        [],
        stage(query.subquery(name), name),
    )
    run.sources = [source]
    run.source = source
    if columns is None:
        run.order.setdefault(STAR)
        return
    for key, shown in columns.items():
        run.names.setdefault(key, shown)
        run.values[key] = run.column(shown)
        run.order.setdefault(key)


def _hash(run: Run, item: p.Hash, path: list) -> None:
    """Records a hash object declared by the step.

    Args:
        run: state the step is built in, updated in place.
        item: parsed hash object declaration.
        path: conditions enclosing the statement, empty at top level.
    """
    run.hashes[item.name] = item


def _find(run: Run, item: p.Find, path: list) -> None:
    """Joins a hash object's data in at its find() call.

    The look-up is a left join, so a key that is not found leaves the looked-up
    columns missing, as SAS does.

    Args:
        run: state the step is built in, updated in place.
        item: parsed find() call on the hash object.
        path: conditions enclosing the call; a look-up inside one is refused.

    Raises:
        Refused: the hash is never declared, has no key or data, sits in a
            condition, has no one table to look up from, or a look-up key is
            changed before the call.
    """
    table = run.hashes.get(item.name)
    if table is None:
        raise Refused(f"{item.name}.find() of a hash object never declared")
    if path:
        raise Refused("a hash look-up inside a condition")
    data = table.data
    if table.every:
        loaded = table.table.table
        data = hash_objects.loaded_columns(
            table.table.data,
            run.ctx.columns_of(library_of(loaded.library), loaded.name),
        )
    if not table.keys or not data:
        raise Refused(f"the hash {item.name} has no key or no data")
    if run.stacked or not run.sources:
        raise Refused("a hash look-up with no one table to look up from")
    keys = [k.lower() for k in table.keys]
    for key in keys:
        value = run.read(key)
        if not _is_same_column(value, key):
            raise Refused(
                f"the look-up key {key} is changed before the hash look-up"
            )
    side, _order = _side(run, table.table, None, [])
    run.unique.append((table.table.table, tuple(keys)))
    name = table.name
    matched = f"{name}_matched"
    looked = data_step_join.side_query(side.relation, matched)
    looked = stage(looked.subquery(name), f"{side.alias}_marked")
    looked.meta["keep_alias"] = True
    before = run.sources[0]
    base = (before.relation or before.table).copy()
    base.set("alias", exp.TableAlias(this=ident("current_rows")))
    base.meta["keep_alias"] = True
    found = [f"{name}_{d.lower()}" for d in data]
    items: list[exp.Expression] = [
        exp.Column(this=exp.Star(), table="current_rows")
    ]
    items += [
        exp.alias_(exp.column(d, table=name), alias)
        for d, alias in zip(data, found, strict=True)
    ]
    items.append(exp.column(matched, table=name))
    query = exp.Select(expressions=items).from_(base)
    conditions, comments = [], []
    for key in keys:
        condition, comment = sas_rows.equal_with_missing(
            exp.column(key, table="current_rows"),
            exp.column(key, table=name),
            join_key=True,
        )
        conditions.append(condition)
        comments.append(comment)
    join = exp.Join(this=looked, on=exp.and_(*conditions), side="LEFT")
    join.add_comments(list(dict.fromkeys(comments)))
    query.append("joins", join)
    stand_in = exp.Table(this=ident(f"sas_{name}"))
    relation = stage(
        query.subquery(f"sas_{name}"),
        f"{run.step.outputs[0].table.name}_looked_up",
    )
    run.sources = [
        Source(
            stand_in,
            "",
            before.columns,
            [],
            before.hidden,
            relation,
            before.counted or before.table,
        )
    ]
    run.source = run.sources[0]
    missed = exp.Is(this=run.column(matched), expression=exp.Null())
    for d, alias in zip(data, found, strict=True):
        key = d.lower()
        old = run.values.get(key)
        if old is None and run.could_be_input(key):
            old = run.read(d)
            # the table may lack it: then SAS leaves it missing
            run.maybe.setdefault(key, d)
        value: exp.Expression = run.column(alias)
        if old is not None and not isinstance(old, exp.Null):
            value = exp.Case(
                ifs=[exp.If(this=exp.not_(missed.copy()), true=value)],
                default=old,
            )
        if run.kind_given(key, value) == "text":
            value = run.cut_text(d, value, new=False)
        value_chain.add(
            value,
            making=[table.done, item.statement],
            deciding=[table.guard],
        )
        run.names.setdefault(key, d)
        if key not in run.from_input:
            run.order.setdefault(key)
        run.values[key] = run.hold(d, value)
        run.assigned.add(key)
    for extra in [*found, matched]:
        run.drop.append(extra.lower())
    if item.code == p.FOUND_CODE:
        run.drop.append(item.code)
    if item.code:
        run.assign(
            item.code,
            exp.Case(
                ifs=[exp.If(this=missed, true=exp.Literal.number(1))],
                default=exp.Literal.number(0),
            ),
            item.statement,
        )
        if item.code != p.FOUND_CODE:  # a test against 0 is exact
            run.flag(
                "hash-code",
                f"{item.code} is 1 when the look-up fails; SAS gives another "
                "number that is not 0",
            )


def _retain(run: Run, item: p.Retain, path: list) -> None:
    """Records a RETAIN statement's sizes and initial values.

    A retain before SET moves a column in SAS, so the column order is flagged
    as the table's order rather than SAS's.

    Args:
        run: state the step is built in, updated in place.
        item: parsed RETAIN statement.
        path: conditions enclosing the statement, empty at top level.
    """
    for key, size in p.retained_sizes(item).items():
        run.size(key, size)
    for name, value in item.names:
        key = name.lower()
        run.declare(name)
        if key in run.kept:
            run.mention(name)
        elif key in run.constants:
            if key not in run.values:
                run.names.setdefault(key, name)
                run.values[key] = value.copy()
                run.kinds.setdefault(key, run.kind_of(value) or "num")
                run.order.setdefault(key)
        elif not run.has_set:
            run.flag(
                "column-order",
                "a retain statement before set moves a column in SAS; the "
                "order here is the table's",
            )
        elif run.known:
            run.mention(name)


def _sum(run: Run, item: p.Sum, path: list) -> None:
    """Records a SUM statement's amount into a running total.

    Args:
        run: state the step is built in, updated in place.
        item: parsed SUM statement with its target and value.
        path: conditions enclosing the statement, empty at top level.
    """
    amount = run.substitute(item.value)
    value_chain.add(amount, making=[item.statement])
    run.total(item.name, amount, path)


def _assign(run: Run, item: p.Assign, path: list) -> None:
    """Records an assignment as a column's new value.

    Assignments that add to a total or pick a value are handled there first, so
    they are not recorded twice.

    Args:
        run: state the step is built in, updated in place.
        item: parsed assignment statement.
        path: conditions enclosing the statement, empty at top level.
    """
    if data_step_totals.added(run, item):
        return
    if data_step_totals.picked(run, item):
        return
    name = run.element_name(item)
    run.assign(name, run.substitute(item.value), item.statement)


def _if(run: Run, item: p.If, path: list) -> None:
    """Walks an if chain, giving each differing column one case.

    Each branch starts from the values held before the chain. A column the
    branches set differently is written once as a case expression.

    Args:
        run: the step run the chain is walked in.
        item: the if statement that starts the chain.
        path: conditions that already surround the chain.
    """
    if data_step_totals.held(run, item):
        return
    conditions, bodies, raw = [], [], []
    while True:
        # an `else if` runs only when the ones before it did not
        raw.append(None if raw else item.cond)
        if len(raw) > 1:
            run.guards.append(None)
        cond = run.condition(item.cond)
        value_chain.add(cond, deciding=item.statements, only_decides=True)
        conditions.append(cond)
        if len(raw) > 1:
            run.guards.pop()
        bodies.append(item.then)
        if len(item.other) != 1 or not isinstance(item.other[0], p.If):
            break
        item = item.other[0]
    bodies.append(item.other)
    before = dict(run.values)
    reset_before = set(run.resets)
    decided = frozenset().union(
        *(value_chain.chain_of(c).deciding for c in conditions)
    )
    results = []
    for i, body in enumerate(bodies):
        guard = [exp.not_(c.copy()) for c in conditions[:i]]
        guard += [c.copy() for c in conditions[i : i + 1]]
        run.values = dict(before)
        run.guards.append(raw[i] if i < len(raw) else None)
        run.entered.append((before, len(path) + len(guard)))
        run.walk(body, [*path, *guard])
        run.entered.pop()
        run.guards.pop()
        results.append(run.values)
    run.values = dict(before)
    for key in run.resets.keys() - reset_before:
        value_chain.add(run.resets[key][1], deciding=decided)
    # A branch that deletes its rows gives no value: its condition only
    # chooses rows, so no `case` asks it.
    live = [
        i
        for i, body in enumerate(bodies)
        if not any(isinstance(x, p.Delete) for x in body)
    ]
    if live:
        results = [results[i] for i in live]
        conditions = [conditions[i] for i in live if i < len(conditions)]
    for key in dict.fromkeys(k for r in results for k in r):
        if key in run.kept and not run.by_row:
            # one window over every row, whichever branch set it
            run.values[key] = next(r[key] for r in results if key in r)
            if run.values[key] is not before.get(key):
                value_chain.add(run.values[key], deciding=decided)
            continue
        base = before.get(key)
        if base is None:
            base = (
                run.column(run.names[key])
                if key in run.from_input
                else _missing()
            )
        values = [r.get(key, base) for r in results]
        # equal branches fold into one, and each still made the value
        chains = [value_chain.chain_of(v) for v in [*values, *conditions]]
        making = frozenset().union(*(c.making for c in chains[: len(values)]))
        deciding = frozenset().union(*(c.deciding for c in chains))
        changed = any(r.get(key) is not before.get(key) for r in results)
        default = values.pop()
        whens = list(zip(conditions, values))
        while whens and whens[-1][1] == default:
            whens.pop()
        if whens:
            default = exp.Case(
                ifs=[exp.If(this=c.copy(), true=v.copy()) for c, v in whens],
                default=default.copy(),
            )
        if changed:
            if not whens:  # a held value, which others read as it is
                default = default.copy()
            value_chain.stamp(default, making, deciding)
        if key in before or key in run.from_input or default != base:
            run.values[key] = run.hold(run.names.get(key, key), default)


def _subset(run: Run, item: p.Subset, path: list) -> None:
    """Records a subset condition as a filter on the step's rows.

    Inside a branch, the condition keeps rows that take the other path as well
    as those it selects.

    Args:
        run: the step run the subset is recorded in.
        item: the subset statement.
        path: conditions that surround the statement.
    """
    cond = run.condition(item.cond)
    if path:
        cond = exp.or_(exp.not_(run.path_condition(path)), cond)
    run.filters.append(cond)


def _delete(run: Run, item: p.Delete, path: list) -> None:
    """Records a delete as a filter dropping the rows it reaches.

    A delete with no condition around it drops every row, so the filter is
    false.

    Args:
        run: the step run the delete is recorded in.
        item: the delete statement.
        path: conditions that surround the statement.
    """
    here = run.path_condition(path)
    run.filters.append(exp.not_(here) if here is not None else exp.false())


def _output(run: Run, item: p.Output, path: list) -> None:
    """Takes a snapshot of the columns for an output table.

    Args:
        run: the step run the output is taken in.
        item: the output statement naming the table.
        path: conditions that surround the output.
    """
    run.snapshot(item.table, path)


def _group(run: Run, item: p.Group, path: list) -> None:
    """Walks the statements of a do group in order.

    Args:
        run: the step run the group is walked in.
        item: the do group whose body is walked.
        path: conditions that surround the group.
    """
    run.walk(item.body, path)


def _missing_all(run: Run, item: p.MissingAll, path: list) -> None:
    """Sets every variable to missing for call missing of _all_.

    A retained name set twice is not read, and a set missing counts once, so a
    retain statement beside it is refused.

    Args:
        run: the step run the missing call is walked in.
        item: the call missing of _all_ statement.
        path: conditions that surround the call.

    Raises:
        Refused: when the code does not list every variable, or a retain
            statement stands in the step.
    """
    if not run.known:
        raise Refused(
            "`call missing(of _all_)` where the code does not list every "
            "variable"
        )
    # a retained name set twice is not read, and set missing counts once
    if any(isinstance(i, p.Retain) for i, _ in _flat(run.step.body)):
        raise Refused("`call missing(of _all_)` beside a retain statement")
    keys = [*run.order, *(k for k in run.values if k not in run.order)]
    for key in keys:
        if key != STAR and key not in run.hidden:
            name = run.names.get(key, key)
            made = p.Assign(name, exp.Null(), statement=item.statement)
            run.walk([made], path)


def _loop(run: Run, item: p.Loop, path: list) -> None:
    """Unrolls a do loop with settled bounds, one turn at a time.

    A loop whose count comes from data cannot be unrolled, so it is refused.

    Args:
        run: the step run the loop is walked in.
        item: the do loop statement.
        path: conditions that surround the loop.

    Raises:
        Refused: for a do loop inside a condition, one whose bounds the code
            does not settle, or one with more turns than the loop limit.
    """
    if path:
        raise Refused("a do loop inside a condition")
    start, stop, step = (
        _whole(run.substitute(item.start)),
        _whole(run.substitute(item.stop)),
        1 if item.step is None else _whole(run.substitute(item.step)),
    )
    if start is None or stop is None or not step:
        raise Refused(
            "a do loop whose bounds the code does not settle (the count "
            "comes from data)"
        )
    values = list(range(start, stop + (1 if step > 0 else -1), step))
    if len(values) > p.LOOP_LIMIT:
        raise Refused(f"a do loop of {len(values)} turns")
    run.kinds[item.var.lower()] = "num"
    for value in values:
        turn = exp.Literal.number(value)
        value_chain.add(turn, deciding=[item.statement])
        run.assign(item.var, turn)
        run.loops += 1
        run.walk(item.body, path)
        run.loops -= 1
    after = exp.Literal.number(start + len(values) * step)
    value_chain.add(after, deciding=[item.statement])
    run.assign(item.var, after)


def _array(run: Run, item: p.Array, path: list) -> None:
    """Records an array and its members as known step columns.

    Members of a text array get the text kind, and each member keeps its
    written case.

    Args:
        run: the step run the array is declared in.
        item: the array statement and its members.
        path: conditions that surround the statement.

    Raises:
        Refused: when the array has the name of a function and is not read as
            an element.
    """
    if (
        run.ctx.for_lineage
        and not only_columns()
        and not p.reads_as_element(item.name)
    ):
        raise Refused(f"the array {item.name} has the name of a function")
    run.arrays[item.name.lower()] = list(item.members)
    for member in item.members:
        if item.text:
            run.kinds.setdefault(member.lower(), "text")
        run.names.setdefault(member.lower(), member)
        if run.known:
            run.order.setdefault(member.lower())


def _length(run: Run, item: p.Length, path: list) -> None:
    """Records each length-declared variable with its size or kind.

    Text gets its size. A numeric variable gets the num kind unless the code
    already set one.

    Args:
        run: the step run the length is declared in.
        item: the length statement and its variables.
        path: conditions that surround the statement.
    """
    for name in item.names:
        run.mention(name)
        run.declare(name)
        if item.text:
            run.size(name, item.size)
        else:
            run.kinds.setdefault(name.lower(), "num")


def _mention(run: Run, item: p.Mention, path: list) -> None:
    """Records variables and sizes, and flags a format statement.

    Formats are not carried, since SQL columns have no display formats, so a
    format statement is flagged rather than kept.

    Args:
        run: the step run the mention is recorded in.
        item: the statement naming variables, sizes or formats.
        path: conditions that surround the statement.
    """
    for name in item.names:
        run.mention(name)
    for name, size in item.sizes.items():
        run.size(name, size)
    run.flag(
        "format",
        f"a {item.note or 'format'} statement is not carried: SQL columns "
        "have no display formats",
    )


def _declares(item: object) -> bool:
    """True when a node only declares variables, with no read.

    A group counts as a declaration when every statement in it does.

    Args:
        item: the statement or group to check.

    Returns:
        True when the node is a declaration, or a group of only declarations.
    """
    if isinstance(item, p.Group):
        return all(_declares(i) for i in item.body)
    return isinstance(item, (p.Length, p.Mention))


def _declared_after_read(body: list) -> list:
    """Moves declarations ahead of a set after it in the body.

    The variable then reads the table's column where it has one. Only the order
    of the columns differs, which lineage does not use.

    Args:
        body: the statements of the data step, in order.

    Returns:
        the body, with the declarations ahead of the set put after it.
    """
    for at, item in enumerate(body):
        if isinstance(item, (p.Set, p.Merge)):
            early = [i for i in body[:at] if _declares(i)]
            rest = [i for i in body[:at] if not _declares(i)]
            return [*rest, item, *early, *body[at + 1 :]]
    return body


def _ignored(run: Run, item: p.Ignored, path: list) -> None:
    """Flags a statement the translator skips, with its note.

    The note explains why the statement is skipped, and it is carried into the
    flags.

    Args:
        run: the step run the statement is flagged in.
        item: the ignored statement and its note.
        path: conditions that surround the statement.
    """
    run.flag("ignored", item.note)


def _nothing(run: Run, item: object, path: list) -> None:
    """Does nothing during the walk: the reading is in prepare.

    The statement is read ahead of the run, in prepare, so the walk has nothing
    left to do.

    Args:
        run: the step run the statement would be walked in.
        item: the statement read ahead of the run.
        path: conditions that surround the statement.
    """


HANDLERS: dict[type, Callable[[Run, object, list], None]] = {
    p.Set: _set,
    p.Merge: _merge,
    p.By: _nothing,
    p.Hash: _hash,
    p.Find: _find,
    p.Assign: _assign,
    p.Retain: _retain,
    p.Sum: _sum,
    p.If: _if,
    p.Subset: _subset,
    p.Delete: _delete,
    p.Output: _output,
    p.Group: _group,
    p.MissingAll: _missing_all,
    p.Loop: _loop,
    p.Array: _array,
    p.Length: _length,
    p.Mention: _mention,
    p.Ignored: _ignored,
    p.Keep: _nothing,
    p.Drop: _nothing,
    p.Rename: _nothing,
    p.Where: _nothing,
}
