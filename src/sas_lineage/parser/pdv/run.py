"""The step run over what feeds each variable, not over values.

A state maps a variable to the columns its present value comes from. Where
the code may take two ways, the states join. A loop, the step itself being
one, runs until nothing changes: the sets only grow, so it ends.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from typing import TYPE_CHECKING

from sqlglot import exp

from sas_lineage.parser.extractors.var_lists import covers
from sas_lineage.parser.pdv import compile as tree
from sas_lineage.parser.pdv.hashes import HashRun
from sas_lineage.parser.pdv.values import (
    EMPTY,
    Value,
    by,
    join,
    join_states,
    read_of,
    union,
)
from sas_lineage.translator.column_text import BY_ROW, CALL, UNSETTLED
from sas_lineage.translator.data_step_parse import EDGE, set_in_every_block
from sas_lineage.translator.refused import Refused

if TYPE_CHECKING:
    from sas_lineage.translator.steps import Statement

    # what `written` gives for each output: its columns, whether they are
    # all known, whether it is written, and the names it only may keep
    Written = tuple[
        tree.Out, list[tuple[str, Value, str]], bool, bool, tuple[str, ...]
    ]

# a table read that only may hold a column: no library is called this
MAYBE = "?"
# the same once a sum statement has set the variable: reading it after that
# says nothing about the table
SUMMED = "??"
# a value kept from row to row, which depends on the order of the rows
KEPT = ()
# How much running a step may take before it is given up: a statement is
# one, so is an array element it may touch, and so are STATE variables that
# a condition copies and joins, and SEEN statements a written value has
# come through. About 2 seconds and 200 MB.
LIMIT = 100_000
STATE = 100
SEEN = 32
UNROLLED = 100
NO_VALUE = frozenset(
    "dim hbound lbound vname vnamex vlabel vtype vlength vformat "
    "vinformat".split()
)
ELSEWHERE = frozenset(
    "open fetch fetchobs getvarc getvarn dosubl resolve symget symgetc "
    "symgetn vvaluex".split()
)


def summed(value: Value) -> Value:
    """The value with its sources marked as summed, as a sum statement leaves.

    Args:
        value: The value that a sum statement adds to.

    Returns:
        The value, with its sources and direct sources marked as summed.
    """

    def marked(
        sources: Iterable[tuple[str, str, str]],
    ) -> frozenset[tuple[str, str, str]]:
        """The sources, with one that only may be there marked as summed.

        Args:
            sources: The (library, table, column) sources to mark.

        Returns:
            The sources, marked where their library is only maybe.
        """
        return frozenset(
            (SUMMED if lib == MAYBE else lib, table, column)
            for lib, table, column in sources
        )

    return value._replace(
        sources=marked(value.sources), direct=marked(value.direct)
    )


# the state's name for the file INPUT reads, which no variable can have
_FILE = " infile"
_NO_FILE = ("", "")


class Turns:
    """What one loop's `leave` and `continue` statements leave behind."""

    def __init__(self, control: Value) -> None:
        """Start a loop with what decides how often it runs.

        Args:
            control: What decides how often the loop runs.
        """
        self.control = control  # what decides how often the loop runs
        self.skipped = EMPTY  # what decides if the rest of this turn runs
        self.leaves: list = []
        self.continues: list = []


class Run(HashRun):
    """The run of one step, over the columns that feed each variable.

    Each state maps a variable to the columns its value comes from. The run
    keeps the states of the output tables as it goes.
    """

    def __init__(self, step: tree.Step, at: list[Statement]) -> None:
        """Prepare the run of a step.

        Args:
            step: The compiled step to run.
            at: The statement the run is at, kept up to date by the run.
        """
        self.step = step
        self.at = at
        self.count = 0
        self.ctrl = EMPTY  # what the conditions in force feed
        # what a `return` met so far chooses, for the rest of this row
        self.returned = EMPTY
        # reading one of these says the value depends on the order
        replaced = {n for r in step.reads for n in (*r.columns, *r.maybe)}
        self.kept = step.retained - replaced
        pairing = [
            n.how for n in _walk(step.body) if isinstance(n, tree.Table)
        ]
        # rows of two tables meet in one row of the step
        self.pairs = pairing.count("set") > 1 or bool(
            {"merge", "update", "modify"} & set(pairing)
        )
        self.consts: dict[str, int] = {}
        self.ends: list = []
        self.jumps: list[Turns] = []  # one for each open loop
        self.walking: set = set()  # loop indices that stay inside an array
        self.tables: list = [None for _ in step.outputs]
        self.hashed: dict = {}  # (library, name): {column: Value}
        self.lags: dict = {}
        self.content: dict = {name: {} for name in step.hashes}
        self.grown = 0  # counts what was added to `lags` and `content`
        unknown = {
            (r.library, r.name)
            for r in step.reads
            if not (r.known or r.silent)
        }
        # reading one of these before it is set proves the one table has it
        self.one_table = len(unknown) == 1
        self.held = step.held
        # a value that RETAIN or a sum statement keeps may be what a read
        # before the step sets it sees, so that read proves no table has it
        kept = step.assigned if step.retain_all else step.retained
        self.unproven = step.held | (step.assigned & kept) | set(step.initial)
        self.unproven |= step.doubted
        # set on some rows only, then read: it may be new, not the input's
        if step.prefix_arrays:
            elements = {m for n in step.prefix_arrays for m in step.arrays[n]}
            self.unproven |= step.assigned - elements
        self.carried = kept | set(step.initial)
        # the statements of the step that every row runs
        self.each_row = {id(node) for node in step.body}
        nodes = list(_walk(step.body))
        self.outputs = sum(isinstance(n, tree.Output) for n in nodes)
        # whether what one row sets may reach the values of a later one
        self.carries = bool(
            step.retain_all
            or step.assigned & step.retained
            or step.hashes
            or any(
                isinstance(n, tree.Table)
                and (n.how != "set" or id(n) not in self.each_row)
                for n in nodes
            )
            or any(re.fullmatch(r"(lag|dif)\d*", c) for c in _calls(nodes))
        )
        # assignments their IF .. THEN DO block chooses no value of
        members = {m for of in step.arrays.values() for m in of}
        self.spared = (
            set()
            if self.carries
            else {
                id(n)
                for n in set_in_every_block(step.body)
                if n.name not in members
            }
        )
        self.began: dict = {}  # the state the present row began with
        self.proven: set = set()  # ("lib.table", column)

    # the step ------------------------------------------------------------

    def step_loop(self) -> None:
        """Run the step over rows until the states it carries stop growing.

        A step that reads no rows runs once.
        """
        step = self.step
        carried = set(step.retained)
        for read in step.reads:
            carried |= {*read.columns, *read.maybe}
        carry = {
            name: Value(frozenset(), frozenset({statement}), False)
            for name, statement in step.initial.items()
        }
        while True:
            self.ends = []
            self.returned = EMPTY
            self.began = carry
            grown = self.grown
            # which INFILE ran last is not kept from row to row
            start = {**carry, _FILE: read_of(_NO_FILE)}
            end = self.block(step.body, start)
            if end is not None:
                if not step.explicit:
                    self.emit(None, end)
                self.ends.append(end)
            # a STOP on every way ends the step: no row follows this one
            if not step.feeds_rows or not self.ends:
                return
            new = carry
            for state in self.ends:
                new = join_states(
                    new,
                    {
                        n: v
                        for n, v in state.items()
                        if step.retain_all or n in carried
                    },
                )
            if new == carry and grown == self.grown:
                return
            carry = new

    def emit(self, tables: list[int] | None, state: dict[str, Value]) -> None:
        """Join a state into the output tables it is written to.

        Args:
            tables: The indices of the output tables, or None for all of them.
            state: The state written to those tables.
        """
        for i in range(len(self.tables)) if tables is None else tables:
            self.tables[i] = join_states(self.tables[i], dict(state))

    def block(
        self, nodes: list[tree.Node], state: dict[str, Value] | None
    ) -> dict[str, Value] | None:
        """Run a block of statements over a state, in order.

        Args:
            nodes: The statements of the block.
            state: The state the block starts with, or None where no row
                reaches it.

        Returns:
            The state the block leaves, or None where no row leaves it.
        """
        for node in nodes:
            if state is None:
                return None
            self.spend(1)
            self.at[0] = node.statement
            state = getattr(self, f"do_{type(node).__name__.lower()}")(
                node, state
            )
        return state

    def spend(self, work: int) -> None:
        """Count work done, and give the step up once it is too much.

        Args:
            work: The amount of work just done.

        Raises:
            Refused: When the work done is over the limit.
        """
        self.count += work
        if self.count > LIMIT:
            raise Refused("the step is too long to follow")

    def members(self, name: str) -> list[str]:
        """The elements of an array, all of which are to be touched.

        Args:
            name: The name of the array.

        Returns:
            The names of its elements.
        """
        found = self.step.arrays[name]
        self.spend(len(found))
        return found

    def under(self, value: Value, statement: Statement) -> Value:
        """The conditions in force once `value`, read at `statement`, chooses.

        Args:
            value: The value that chooses between ways.
            statement: The statement that reads the value.

        Returns:
            The conditions in force, with the value added where it chooses.
        """
        if not value.sources and not value.rows:
            deciding = self.ctrl.deciding | value.deciding
            return self.ctrl._replace(deciding=deciding)
        return union([self.ctrl, by(value, statement)], self.ctrl.copy)

    def write(
        self,
        state: dict[str, Value],
        name: str,
        value: Value,
        statement: Statement,
    ) -> None:
        """Set a variable in a state, under the conditions in force.

        Args:
            state: The state the variable is set in.
            name: The name of the variable.
            value: The value it is set to.
            statement: The statement that sets it.
        """
        state[name] = value = self.chosen(by(value, statement))
        self.spend(len(value.statements) // SEEN)

    def chosen(self, value: Value) -> Value:
        """`value` as written under the conditions in force.

        Args:
            value: The value written.

        Returns:
            The value, with the sources and statements of the conditions.
        """
        for held in (self.ctrl, self.returned):
            if held.sources or held.rows:
                value = value._replace(
                    sources=value.sources | held.sources,
                    statements=value.statements | held.statements,
                    rows=value.rows | held.rows,
                )
            value = value._replace(deciding=value.deciding | held.deciding)
        return value

    # expressions -----------------------------------------------------------

    def value(self, node: exp.Expression, state: dict[str, Value]) -> Value:
        """The columns an expression's value comes from, in a state.

        Args:
            node: The expression to read.
            state: The state the expression is read in.

        Returns:
            The value the expression takes.

        Raises:
            Refused: When an element is taken of a name that is no array.
        """
        if isinstance(node, exp.Column):
            name = node.name.lower()
            if name.startswith(EDGE):
                return union([self.named(name.split("_", 2)[2], state)])
            return self.named(name, state)
        if isinstance(node, exp.Paren):
            return self.value(node.this, state)
        if isinstance(node, exp.Bracket):
            name = node.this.name.lower()
            if name not in self.step.arrays:
                raise Refused(f"{name}[...] of no array")
            return self.element(name, node.expressions, state)
        if isinstance(node, exp.Anonymous):
            return self.call(node, state)
        parts = [self.value(c, state) for c in node.iter_expressions()]
        return union(parts)

    def named(self, name: str, state: dict[str, Value]) -> Value:
        """A name read in an expression: a variable, or every element of one.

        Args:
            name: The name read.
            state: The state the name is read in.

        Returns:
            The value of the name, joined over its elements where it is one.
        """
        if name in self.step.arrays:
            return union([self.got(m, state) for m in self.members(name)])
        return self.got(name, state)

    def got(self, name: str, state: dict[str, Value]) -> Value:
        """A variable as an expression reads it.

        Args:
            name: The name of the variable.
            state: The state it is read in.

        Returns:
            The value of the variable, with the rows that may choose it.
        """
        value = state.get(name, EMPTY)
        why = self.of_the_rows(name, value)
        if why:
            value = value._replace(rows=value.rows | why)
        if self.one_table:
            self.proven.update(
                (table, column)
                for library, table, column in value.sources
                if library == MAYBE and column not in self.unproven
            )
        return value

    def of_the_rows(
        self, name: str, value: Value
    ) -> frozenset[tuple[str, ...]]:
        """Why the value of the variable `name` depends on the rows.

        Args:
            name: The name of the variable.
            value: The value of the variable.

        Returns:
            The reasons: KEPT, or the tables that may give the value.
        """
        found = {KEPT} if name in self.kept else set()
        tables = {(library, table) for library, table, _ in value.sources}
        if (
            self.pairs
            and value.copy
            and len(tables) > 1
            and name not in self.step.by
            and all(column.lower() == name for *_, column in value.sources)
        ):
            found.add(tuple(sorted(f"{a}.{b}" for a, b in tables)))
        return frozenset(found)

    def call(self, node: exp.Anonymous, state: dict[str, Value]) -> Value:
        """The value of a function call, or of an array element it names.

        Args:
            node: The call.
            state: The state the call is read in.

        Returns:
            The value the call takes.

        Raises:
            Refused: When the function may read values this run cannot follow.
        """
        name = str(node.this)
        if name == UNSETTLED:
            raise Refused(node.expressions[0].name)
        if name == BY_ROW:
            return Value(copy=False)
        name = name.removeprefix(CALL).lower()
        if name in self.step.arrays:
            return self.element(name, node.expressions, state)
        if name in NO_VALUE:
            return Value(copy=False)
        if name in ELSEWHERE:
            raise Refused(f"the function {name}")
        parts = [self.value(c, state) for c in node.expressions]
        if re.fullmatch(r"(lag|dif)\d*", name):
            # what the queue holds came from any earlier call
            old = self.lags.get(id(node), EMPTY)
            new = join(old, union(parts, name.startswith("lag")))
            if new != old:
                self.lags[id(node)] = new
                self.grown += 1
            return new
        return union(parts)

    def element(
        self, name: str, indices: list[exp.Expression], state: dict[str, Value]
    ) -> Value:
        """The value of an array element, or of every element it may be.

        Args:
            name: The name of the array.
            indices: The subscripts the element is read at.
            state: The state it is read in.

        Returns:
            The value of the element.
        """
        members = self.step.arrays[name]
        at = self.const(indices[0]) if len(indices) == 1 else None
        if isinstance(at, int) and 0 < at <= len(members):
            return self.got(members[at - 1], state)
        if self.outside(indices[0]):
            return EMPTY
        parts = [self.got(m, state) for m in self.members(name)]
        parts += [self.value(i, state) for i in indices]
        return union(parts)

    def outside(self, index: exp.Expression | None) -> bool:
        """True for a subscript that no turn of a walked loop reaches.

        Args:
            index: The subscript, or None.

        Returns:
            True where the subscript is a walked loop index with a known value.
        """
        return (
            isinstance(index, exp.Column)
            and index.name.lower() in self.walking
            and index.name.lower() in self.consts
        )

    def const(self, node: exp.Expression | None) -> int | str | None:
        """The value of `node` where the code alone gives it.

        Args:
            node: The expression, or None.

        Returns:
            The value as an int or a string, or None where the code does not
            give it.
        """
        if isinstance(node, exp.Literal):
            if node.is_string:
                return node.this
            return int(node.this) if node.this.isdigit() else None
        if isinstance(node, exp.Column):
            return self.consts.get(node.name.lower())
        if isinstance(node, exp.Paren):
            return self.const(node.this)
        if isinstance(node, exp.Anonymous):
            of = str(node.this).removeprefix(CALL).lower()
            if of in {"dim", "hbound"} and len(node.expressions) == 1:
                members = self.step.arrays.get(
                    getattr(node.expressions[0], "name", "").lower()
                )
                return len(members) if members else None
            return None
        if isinstance(node, (exp.Neg, exp.Not)):
            found = self.const(node.this)
            if not isinstance(found, int):
                return None
            return -found if isinstance(node, exp.Neg) else int(not found)
        ops = {
            exp.Add: lambda a, b: a + b,
            exp.Sub: lambda a, b: a - b,
            exp.Mul: lambda a, b: a * b,
            exp.EQ: lambda a, b: int(a == b),
            exp.NEQ: lambda a, b: int(a != b),
            exp.LT: lambda a, b: int(a < b),
            exp.GT: lambda a, b: int(a > b),
            exp.LTE: lambda a, b: int(a <= b),
            exp.GTE: lambda a, b: int(a >= b),
            exp.And: lambda a, b: int(bool(a and b)),
            exp.Or: lambda a, b: int(bool(a or b)),
        }
        op = ops.get(type(node))
        if op is None:
            return None
        a, b = self.const(node.this), self.const(node.expression)
        if not isinstance(a, int) or not isinstance(b, int):
            return None
        return op(a, b)

    def condition(
        self,
        node: exp.Expression,
        state: dict[str, Value],
        statements: tuple[Statement, ...],
    ) -> Value:
        """What `node` reads, where the code alone does not give it.

        `statements` then decide whether what is under it is set.

        Args:
            node: The condition.
            state: The state the condition is read in.
            statements: The statements that decide the condition.

        Returns:
            The value of the condition, with those statements deciding.
        """
        value = self.value(node, state)
        said = {*statements, *value.statements}
        return value._replace(deciding=value.deciding | said)

    # statements ------------------------------------------------------------

    def do_assign(
        self, node: tree.Assign, state: dict[str, Value]
    ) -> dict[str, Value]:
        """Run an assignment, to a variable or to an array element.

        Args:
            node: The assignment.
            state: The state it is run in.

        Returns:
            The state after the assignment.
        """
        value = self.value(node.value, state)
        value = value._replace(copy=bool(value.copy))
        members = self.step.arrays.get(node.name)
        if members is None:
            if node.adds:
                value = summed(union([state.get(node.name, EMPTY), value]))
            held = self.ctrl
            if id(node) in self.spared:
                self.ctrl = EMPTY
            self.write(state, node.name, value, node.statement)
            self.ctrl = held
            return state
        at = self.const(node.index)
        if isinstance(at, int) and 0 < at <= len(members):
            if node.adds:
                old = state.get(members[at - 1], EMPTY)
                value = summed(union([old, value]))
            self.write(state, members[at - 1], value, node.statement)
            return state
        if self.outside(node.index):
            return state
        index = self.value(node.index, state)
        for name in self.members(node.name):
            old = state.get(name, EMPTY)
            new = join(old, join(value, index._replace(copy=None)))
            if node.adds:
                new = summed(new._replace(copy=False))
            self.write(state, name, new, node.statement)
        return state

    def do_if(
        self, node: tree.If, state: dict[str, Value]
    ) -> dict[str, Value] | None:
        """One `if`, or a chain of `else if`, in a loop: it may be long.

        Args:
            node: The first `if` of the chain.
            state: The state the chain is run in.

        Returns:
            The state the chain leaves, or None where no row leaves it.
        """
        before = self.ctrl
        ends = []  # the states the branches taken so far leave
        rest = [node]
        while len(rest) == 1 and isinstance(rest[0], tree.If):
            node = rest[0]
            self.at[0] = node.statement
            chosen = self.const(node.cond)
            if chosen is not None:
                rest = node.then if chosen else node.other
                continue
            said = (node.statement, *node.heads)
            cond = self.condition(node.cond, state, said)
            held = self.ctrl
            chosen = self.under(cond, node.statement)
            rest = node.other
            self.spend(len(state) // STATE)
            # where one arm only drops the row, the condition chooses no
            # value of the rows the other one keeps
            picks = self.drops(rest) or self.only_writes(node.then)
            self.ctrl = held if picks else chosen
            if self.step.explicit:
                # a return after an OUTPUT leaves a row the rest does not
                for arm in (node.then, rest):
                    if _returns(arm) and _outputs(arm):
                        self.returned = join(self.returned, chosen)
            ends.append(self.block(node.then, dict(state)))
            picks = self.drops(node.then) or self.only_writes(rest)
            self.ctrl = held if picks else chosen
        state = self.block(rest, state)
        self.ctrl = before
        for end in ends:
            state = join_states(state, end)
        skipped = self.jumps[-1].skipped if self.jumps else EMPTY
        if skipped.sources or skipped.deciding:
            self.ctrl = self.under(skipped, node.statement)
        return state

    def drops(self, nodes: list[tree.Node]) -> bool:
        """Whether no row that runs `nodes` is written afterwards or by them.

        A condition that leads here chooses rows, not a value.

        Args:
            nodes: The statements of the arm.

        Returns:
            True where the arm drops every row it runs.
        """
        kinds = {"delete"}
        if self.step.explicit:
            kinds.add("return")
        return any(
            isinstance(node, tree.Jump) and node.kind in kinds
            for node in nodes
        ) and not _outputs(nodes)

    def only_writes(self, arm: list[tree.Node]) -> bool:
        """Whether every row written has run `arm`, with its values there.

        The condition that leads there chooses the rows.

        Args:
            arm: The statements of the arm.

        Returns:
            True where every row written is written from the arm.
        """
        inside = list(_walk(arm))
        written = sum(isinstance(n, tree.Output) for n in inside)
        if not written or written < self.outputs:
            return False
        if any(isinstance(n, tree.Jump) for n in inside) or self.carries:
            return False
        # a later turn of a loop may find what an earlier one left
        return not self.jumps or self.sets_before_use(arm)

    def sets_before_use(self, arm: list[tree.Node]) -> bool:
        """Whether `arm` sets all it sets before it writes a row.

        Nothing reads one of those names before that.

        Args:
            arm: The statements of the arm.

        Returns:
            True where the arm sets its names before any use of them.
        """
        if not all(isinstance(n, (tree.Assign, tree.Output)) for n in arm):
            return False
        names = {n.name for n in arm if isinstance(n, tree.Assign)}
        if names & {m for of in self.step.arrays.values() for m in of}:
            return False
        early = [n for n in _walk(self.step.body) if n not in arm]
        unset = set(names)
        for node in arm:
            if isinstance(node, tree.Output):
                break
            if node.index is not None or _read([node]) & unset:
                return False
            unset.discard(node.name)
        written = False
        for node in arm:
            written = written or isinstance(node, tree.Output)
            if written and isinstance(node, tree.Assign):
                if node.name in unset:
                    return False
        return not _read(early) & names

    def do_subset(
        self, node: tree.Subset, state: dict[str, Value]
    ) -> dict[str, Value] | None:
        """Run a subsetting IF, which ends the row where its condition fails.

        Args:
            node: The subsetting IF.
            state: The state it is run in.

        Returns:
            The state where the row goes on, or None where it ends.
        """
        chosen = self.const(node.cond)
        self.value(node.cond, state)
        if not chosen:
            self.ends.append(dict(state))
        return None if chosen == 0 else state

    def do_jump(self, node: tree.Jump, state: dict[str, Value]) -> None:
        """Run a jump: a return, delete, leave or continue.

        Args:
            node: The jump.
            state: The state the jump leaves.

        Raises:
            Refused: When a leave or continue is met outside a loop.
        """
        if node.kind == "return" and not self.step.explicit:
            self.emit(None, state)
            self.returned = join(self.returned, self.ctrl)
        if node.kind in {"delete", "return"}:
            self.ends.append(state)
        elif node.kind in {"leave", "continue"}:
            if not self.jumps:
                raise Refused(f"{node.kind} outside a loop")
            turns = self.jumps[-1]
            if node.kind == "leave":
                turns.control = join(turns.control, self.ctrl)
                turns.leaves.append(state)
            else:
                turns.skipped = join(turns.skipped, self.ctrl)
                turns.continues.append(state)
        return None

    def do_output(
        self, node: tree.Output, state: dict[str, Value]
    ) -> dict[str, Value]:
        """Run an OUTPUT, which writes the state to its tables.

        Args:
            node: The OUTPUT statement.
            state: The state written.

        Returns:
            The state, which the row goes on with.
        """
        self.emit(node.tables, state)
        return state

    def do_infile(
        self, node: tree.Infile, state: dict[str, Value]
    ) -> dict[str, Value]:
        """Run an INFILE, which sets the file that later INPUTs read.

        Args:
            node: The INFILE statement.
            state: The state it is run in.

        Returns:
            The state after the INFILE.
        """
        files = frozenset({node.source})
        value = Value(files, copy=True, direct=files)
        self.write(state, _FILE, value, node.statement)
        return state

    def do_input(
        self, node: tree.Input, state: dict[str, Value]
    ) -> dict[str, Value]:
        """Run an INPUT, which sets its names from the file or table it reads.

        Args:
            node: The INPUT statement.
            state: The state it is run in.

        Returns:
            The state after the INPUT.

        Raises:
            Refused: When an input may run before any INFILE has run.
        """
        several = isinstance(node.source, dict)
        current = state[_FILE] if several else EMPTY
        if _NO_FILE in current.direct:
            raise Refused("an input that no infile may have run before")
        for name in node.names:
            value = Value(copy=False)
            if several:
                column = self.step.names.get(name, name)
                value = _from_files(current, column)
            elif node.source:
                column = self.step.names.get(name, name)
                value = read_of((*node.source, column))
            self.write(state, name, value, node.statement)
        if node.source and tree.BUFFER in self.step.automatic:
            line = read_of((*node.source, "_infile_"))
            self.write(state, tree.BUFFER, line, node.statement)
        return state

    def do_call(
        self, node: tree.Call, state: dict[str, Value]
    ) -> dict[str, Value]:
        """Run a CALL routine, which sets its targets from its values.

        Args:
            node: The CALL statement.
            state: The state it is run in.

        Returns:
            The state after the CALL.
        """
        if node.routine == "missing":
            value = Value(copy=False)
        else:
            value = union([self.value(v, state) for v in node.values])
        for name in node.targets:
            self.write(state, name, value, node.statement)
        return state

    def do_table(
        self, node: tree.Table, state: dict[str, Value]
    ) -> dict[str, Value]:
        """Run a SET, MERGE, UPDATE or MODIFY, which reads its input tables.

        Args:
            node: The statement that reads the tables.
            state: The state it is run in.

        Returns:
            The state after the tables are read.
        """
        found: dict = {}
        maybe: dict = {}
        for read in node.sources:
            table = (read.library, read.name)
            for name, column in read.columns.items():
                one = read_of((*table, column))
                found[name] = join(found.get(name, EMPTY), one)
            for name in read.maybe:
                label = ".".join(table)
                one = read_of((MAYBE, label, name))
                maybe[name] = join(maybe.get(name, EMPTY), one)
        for name in {**found, **maybe}:
            # SAS sets a name it does not retain to missing before a row,
            # so only this table can hold what the row before left in it; a
            # MERGE keeps that for the next row of the group
            if (
                node.how != "merge"
                and id(node) in self.each_row
                and name not in found
                and name not in self.carried
                and name in state
                and state[name] is self.began.get(name)
            ):
                del state[name]
            new = join(found.get(name, EMPTY), maybe.get(name, EMPTY))
            # a MERGE may leave a value in place: a table runs out in a
            # group; so may a table that only may hold the name, and a SET
            # between the rows of a table that lacks it
            if (
                node.how == "merge"
                or name not in found
                or node.how == "set"
                and any(name not in r.columns for r in node.sources)
            ):
                new = join(state.get(name, EMPTY), new)
            self.write(state, name, new, node.statement)
        return state

    def do_loop(
        self, node: tree.Loop, state: dict[str, Value]
    ) -> dict[str, Value] | None:
        """Run a DO loop.

        What decides how often a loop runs chooses the value of its index and
        of all that is set in it, as the condition of an IF does.

        Args:
            node: The loop.
            state: The state the loop starts with.

        Returns:
            The state the loop leaves, or None where no row leaves it.
        """
        index = node.index
        value = EMPTY
        if index is not None:
            parts = [self.value(v, state) for v in node.starts]
            if node.by is not None:
                parts.append(self.value(node.by, state))
            copied = node.stop is None and all(p.copy for p in parts)
            value = union(parts, copied)
        outer = self.ctrl
        rounds = self.rounds(node)
        walked = None if rounds is not None else self.walk_rounds(node)
        saved = self.consts.pop(index, None) if index else None
        if rounds is not None:
            state = self.unrolled(node, state, value, rounds)
        elif walked is not None:
            state = self.walk(node, state, value, walked)
        else:
            state = self.repeated(node, state, value)
        self.ctrl = outer
        if saved is not None:
            self.consts[index] = saved
        return state

    def counts(self, node: tree.Loop, state: dict[str, Value]) -> Value:
        """What the bounds of a counted loop are fed by.

        Args:
            node: The loop.
            state: The state the bounds are read in.

        Returns:
            The value of the bounds, EMPTY where the loop has no stop.
        """
        if node.stop is None:
            return EMPTY
        trees = [*node.starts, node.stop, node.by]
        return union([self.value(t, state) for t in trees if t is not None])

    def turn(
        self,
        node: tree.Loop,
        state: dict[str, Value],
        value: Value,
        turns: Turns,
    ) -> dict[str, Value] | None:
        """The body of a loop, once.

        Args:
            node: The loop.
            state: The state the turn starts with.
            value: The value the index takes in this turn.
            turns: What the loop's leave and continue statements leave.

        Returns:
            The state the turn leaves, or None where no row leaves it.
        """
        before = self.ctrl
        self.ctrl = self.under(turns.control, node.statement)
        turns.skipped = EMPTY
        if node.index is not None:
            self.write(state, node.index, value, node.statement)
        self.jumps.append(turns)
        state = self.block(node.body, state)
        self.jumps.pop()
        for one in turns.continues:
            state = join_states(state, one)
        turns.continues = []
        self.ctrl = before
        return state

    def rounds(self, node: tree.Loop) -> range | None:
        """The values of the index, where the code gives each of them.

        Args:
            node: The loop.

        Returns:
            The values, when there are few enough to run each; else None.
        """
        if (
            node.index is None
            or node.stop is None
            or node.while_ is not None
            or node.until is not None
            or _writes(node.body, node.index)
        ):
            return None
        start = self.const(node.starts[0])
        stop = self.const(node.stop)
        step = 1 if node.by is None else self.const(node.by)
        if not all(isinstance(v, int) for v in (start, stop, step)):
            return None
        if not step:
            return None
        found = range(start, stop + (1 if step > 0 else -1), step)
        return found if len(found) <= UNROLLED else None

    def walk_rounds(self, node: tree.Loop) -> range | None:
        """The values of an index that is not known to stop.

        It subscripts an array in every turn, so it stays inside the array.

        Args:
            node: The loop.

        Returns:
            The values to walk, when there are few enough; else None.
        """
        if (
            node.index is None
            or node.stop is None
            or _writes(node.body, node.index)
        ):
            return None
        sizes = [
            len(self.step.arrays[name])
            for name in _subscripted(node.body, node.index, self.step.arrays)
        ]
        start = self.const(node.starts[0])
        step = 1 if node.by is None else self.const(node.by)
        if not sizes or not isinstance(start, int) or step != 1:
            return None
        found = range(start, max(sizes) + 1)
        return found if len(found) <= UNROLLED else None

    def unrolled(
        self,
        node: tree.Loop,
        state: dict[str, Value],
        value: Value,
        rounds: range,
    ) -> dict[str, Value] | None:
        """One turn for each value.

        Only `leave` can end it early; what chooses that is known once it was
        met, so it is run again.

        Args:
            node: The loop.
            state: The state the loop starts with.
            value: The value the index takes.
            rounds: The values of the index, one turn each.

        Returns:
            The state the loop leaves, or None where no row leaves it.
        """
        control = EMPTY
        while True:
            turns = Turns(control)
            end = dict(state)
            self.ctrl = self.under(control, node.statement)
            self.write(end, node.index, value, node.statement)
            for k in rounds:
                self.consts[node.index] = k
                end = self.turn(node, end, value, turns)
                if end is None:
                    break
            self.consts.pop(node.index, None)
            for one in turns.leaves:
                end = join_states(end, one)
            if turns.control == control:
                return end
            control = turns.control

    def walk(
        self,
        node: tree.Loop,
        state: dict[str, Value],
        value: Value,
        rounds: range,
    ) -> dict[str, Value] | None:
        """A loop that may end after any turn, one element at a time.

        Args:
            node: The loop.
            state: The state the loop starts with.
            value: The value the index takes.
            rounds: The values of the index to walk.

        Returns:
            The state the loop leaves, or None where no row leaves it.
        """
        control = self.counts(node, state)
        if node.while_ is not None:
            said = (node.statement,)
            cond = self.condition(node.while_, state, said)
            control = join(control, cond)
        while True:
            grown = self.grown
            turns = Turns(control)
            self.ctrl = self.under(control, node.statement)
            self.write(state, node.index, value, node.statement)
            body, ends = dict(state), [state]
            self.walking.add(node.index)
            for k in rounds:
                self.consts[node.index] = k
                body = self.turn(node, body, value, turns)
                if body is None:
                    break
                body = self.block(node.check, body)
                for cond in (node.while_, node.until):
                    if cond is not None:
                        turns.control = join(
                            turns.control, self.value(cond, body)
                        )
                ends.append(body)
                body = dict(body)
            self.walking.discard(node.index)
            self.consts.pop(node.index, None)
            if turns.control == control and grown == self.grown:
                break
            control = turns.control
        found = None
        for one in [*ends, *turns.leaves]:
            found = join_states(found, one)
        return found

    def repeated(
        self, node: tree.Loop, state: dict[str, Value], value: Value
    ) -> dict[str, Value] | None:
        """A loop run until its state stops changing.

        Args:
            node: The loop.
            state: The state the loop starts with.
            value: The value the index takes.

        Returns:
            The state the loop leaves, or None where no row leaves it.
        """
        control = self.counts(node, state)
        self.ctrl = self.under(control, node.statement)
        if node.index is not None:
            self.write(state, node.index, value, node.statement)
        state = self.block(node.check, state)
        if node.while_ is not None:
            said = (node.statement,)
            cond = self.condition(node.while_, state, said)
            control = join(control, cond)
            if self.const(node.while_) == 0:
                return state
        at_least_once = node.while_ is None and (
            node.stop is None or self.literal_rounds(node)
        )
        head = state
        turns = Turns(control)
        while True:
            grown = self.grown
            control = turns.control
            turns.leaves = []
            body = self.turn(node, dict(head), value, turns)
            if body is not None:
                body = self.block(node.check, body)
                turns.control = join(turns.control, self.counts(node, body))
                for cond in (node.while_, node.until):
                    if cond is not None:
                        turns.control = join(
                            turns.control, self.value(cond, body)
                        )
            new = join_states(head, body)
            if (
                new == head
                and grown == self.grown
                and control == turns.control
            ):
                break
            head = new
        for one in turns.leaves:
            body = join_states(body, one)
        return body if at_least_once else join_states(state, body)

    def literal_rounds(self, node: tree.Loop) -> bool:
        """Whether a loop with literal bounds runs at least once.

        Args:
            node: The loop.

        Returns:
            True where the start is past the stop in the direction of the step.
        """
        start = self.const(node.starts[0]) if node.starts else None
        stop = self.const(node.stop)
        down = node.by is not None and isinstance(node.by, exp.Neg)
        if not isinstance(start, int) or not isinstance(stop, int):
            return False
        return start >= stop if down else start <= stop

    # hash objects ----------------------------------------------------------

    # what each table gets ----------------------------------------------

    def written(self) -> list[Written]:
        """What each output table gets, column by column.

        Returns:
            One entry for each output table, and for each hash written to one.

        Raises:
            Refused: When two columns of a table have one name, or a hash and
                the step write the same table.
        """
        step = self.step
        unknown = any(not r.known for r in step.reads)
        found = []
        for out, state in zip(step.outputs, self.tables, strict=True):
            master = self.master(out)
            if master:
                found.append(
                    (
                        out,
                        self.settled(self.modified(master, state)),
                        True,
                        True,
                        (),
                    )
                )
                continue
            options = out.options
            kept = {
                name: step.names[name]
                for name in step.names
                if name in step.exists
                and name not in step.hidden
                and name not in step.automatic
                and (step.keep is None or covers(step.keep, name))
                and not covers(step.drop, name)
            }
            # the statements rename first, then the options of the table,
            # which name the columns as they are by then
            first = _renamed(kept, step.rename)
            origin = {shown.lower(): name for name, shown in first.items()}
            if len(origin) < len(first):
                raise Refused("two columns of one name in a table")
            table = {
                low: first[name]
                for low, name in origin.items()
                if (options.keep is None or covers(options.keep, low))
                and not covers(options.drop, low)
            }
            columns: dict = {}
            for low, shown in _renamed(table, options.rename).items():
                if shown.lower() in columns:
                    raise Refused("two columns of one name in a table")
                value = (state or {}).get(origin[low], EMPTY)
                why = self.of_the_rows(origin[low], value)
                if why:
                    value = value._replace(rows=value.rows | why)
                columns[shown.lower()] = (shown, value)
                # a name set on some rows only: the others keep what the
                # one table that is not listed holds
                by_step = self.unproven | self.step.found  # or by find()
                if (
                    self.one_table
                    and not step.prefix_arrays
                    and origin[low] not in by_step
                ):
                    self.proven.update(
                        (table, column)
                        for library, table, column in value.sources
                        if library == MAYBE and column == origin[low]
                    )
            listed = self.settled(columns.values())
            limits = [k for k in (step.keep, options.keep) if k is not None]
            complete = not unknown or any(
                all(not n.endswith(":") for n in kept)
                and len(columns) <= len(kept)
                and all(n in step.exists for n in kept)
                for kept in limits
            )
            loose = self.only_retained(options)
            found.append((out, listed, complete, state is not None, loose))
        for (library, name), row in self.hashed.items():
            if any((o.library, o.name) == (library, name)
                   for o in step.outputs):  # fmt: skip
                raise Refused("a hash and the step write one table")
            out = tree.Out(library, name, tree.Options())
            listed = self.settled(row.items())
            sure = not any(gap for *_, gap in listed)
            found.append((out, listed, sure, True, ()))
        return found

    def only_retained(self, options: tree.Options) -> tuple[str, ...]:
        """The names only a RETAIN with no first value writes.

        SAS writes one to the table only where an input holds it.

        Args:
            options: The dataset options of the output table.

        Returns:
            The names the table keeps only where an input holds them.
        """
        step = self.step
        kept = {
            name: step.names[name]
            for name in step.names
            if name in step.loose
            and (step.keep is None or covers(step.keep, name))
            and not covers(step.drop, name)
        }
        table = {
            shown.lower(): shown
            for shown in _renamed(kept, step.rename).values()
            if (options.keep is None or covers(options.keep, shown.lower()))
            and not covers(options.drop, shown.lower())
        }
        return tuple(_renamed(table, options.rename).values())

    def master(self, out: tree.Out) -> tree.Table | None:
        """The MODIFY statement that writes the output table, if one does.

        Args:
            out: The output table.

        Returns:
            The MODIFY statement whose master is the table, or None.
        """
        for node in _tables(self.step.body, "modify"):
            table = node.sources[0]
            if (table.library, table.name) == (out.library, out.name):
                return node
        return None

    def modified(
        self, node: tree.Table, state: dict[str, Value] | None
    ) -> list[tuple[str, Value]]:
        """What a MODIFY writes to its master, column by column.

        MODIFY adds, drops and renames no column, and a row it does not write
        stays.

        Args:
            node: The MODIFY statement.
            state: The state the table is written from, or None.

        Returns:
            Each column of the master with its value.
        """
        master = node.sources[0]
        state = state or {}
        stays = self.step.partial or self.step.explicit
        # a row it replaces already holds the BY values it was matched on;
        # only OUTPUT adds a row that takes them from the transaction
        adds = any(
            isinstance(n, tree.Output)
            and re.search(r"\boutput\b", n.statement.text, re.I)
            for n in _walk(self.step.body)
        )
        found = []
        for name, column in master.columns.items():
            value = state.get(name, EMPTY)
            matched = name in self.step.by and not adds
            if matched:
                value = EMPTY
            if matched or stays or len(node.sources) > 1:
                old = Value(
                    frozenset({(master.library, master.name, column)}),
                    frozenset({node.statement}),
                    True,
                )
                value = join(value, old)
            why = self.of_the_rows(name, value)
            if why:
                value = value._replace(rows=value.rows | why)
            found.append((column, value))
        return found

    def settled(
        self, columns: Iterable[tuple[str, Value]]
    ) -> list[tuple[str, Value, str]]:
        """The sources of each column that are sure, and why there may be more.

        Args:
            columns: The name and value of each column.

        Returns:
            `(name, value, gap)` for each column, where gap says why there may
            be more sources; empty where there are none.
        """
        found = []
        for name, value in columns:
            sources, direct, gap = set(), set(), ""
            for source in value.sources:
                library, table, column = source
                if library not in {MAYBE, SUMMED}:
                    sure = source
                elif (table, column) in self.proven:
                    sure = (*table.split(".", 1), column)
                    # a read after `find()` does not show the table has it
                    if column in self.step.found:
                        gap = (
                            f"find() may fail, and whether {table} holds "
                            f"{column} is not known"
                        )
                elif not self.one_table or column in self.held:
                    gap = "may come from more than one input table"
                    continue
                else:
                    gap = (
                        f"the columns of {table} are not known, so it may "
                        "come from there or be new"
                    )
                    continue
                sources.add(sure)
                if source in value.direct:
                    direct.add(sure)
            value = value._replace(
                sources=frozenset(sources), direct=frozenset(direct)
            )
            found.append((name, value, gap))
        return found


def _renamed(shown: dict[str, str], rename: dict[str, str]) -> dict[str, str]:
    """`{name: as written}` with `rename` applied.

    A rename to a name that another column of the table keeps does not take
    place.

    Args:
        shown: The columns, by name, as they are written.
        rename: The renames, by old name to new name.

    Returns:
        The columns, by name, as they are written after the renames.
    """
    applied = {old: new for old, new in rename.items() if old in shown}
    while blocked := [
        old
        for old, new in applied.items()
        if new.lower() in shown and new.lower() not in applied
    ]:
        for old in blocked:
            del applied[old]
    return {name: applied.get(name, was) for name, was in shown.items()}


def _walk(nodes: Iterable[tree.Node]) -> Iterator[tree.Node]:
    """Every node, at any depth.

    Args:
        nodes: The statements to walk.

    Yields:
        Each statement, then the statements under it.
    """
    waiting = list(nodes)
    while waiting:
        node = waiting.pop(0)
        yield node
        if isinstance(node, tree.If):
            waiting += [*node.then, *node.other]
        elif isinstance(node, tree.Loop):
            waiting += node.body


def _expressions(nodes: Iterable[tree.Node]) -> Iterator[exp.Expression]:
    """What the nodes themselves compute, not the nodes under them.

    Args:
        nodes: The statements to read.

    Yields:
        Each expression of the statements, and the parts of each.
    """
    for node in nodes:
        for part in vars(node).values():
            for one in part if isinstance(part, list) else [part]:
                if isinstance(one, exp.Expression):
                    yield from one.walk()


def _read(nodes: Iterable[tree.Node]) -> set[str]:
    """The lower case names that the statements read.

    Args:
        nodes: The statements to read.

    Returns:
        The names of the columns the expressions of the statements read.
    """
    return {
        one.name.lower()
        for one in _expressions(nodes)
        if isinstance(one, exp.Column)
    }


def _calls(nodes: Iterable[tree.Node]) -> Iterator[str]:
    """The lower case names of the functions that the statements call.

    Args:
        nodes: The statements to read.

    Yields:
        Each function name, without the prefix that marks a call.
    """
    for one in _expressions(nodes):
        if isinstance(one, exp.Anonymous):
            yield str(one.this).removeprefix(CALL).lower()


def _outputs(nodes: Iterable[tree.Node]) -> bool:
    """Whether the statements write a row with an OUTPUT.

    Args:
        nodes: The statements to read.

    Returns:
        True where an OUTPUT stands in the statements, at any depth.
    """
    return any(isinstance(n, tree.Output) for n in _walk(nodes))


def _returns(nodes: Iterable[tree.Node]) -> bool:
    """Whether the statements return from the step.

    Args:
        nodes: The statements to read.

    Returns:
        True where a RETURN stands in the statements, at any depth.
    """
    return any(
        isinstance(n, tree.Jump) and n.kind == "return" for n in _walk(nodes)
    )


def _writes(nodes: Iterable[tree.Node], name: str) -> bool:
    """Whether the statements set a variable, or a loop index of that name.

    Args:
        nodes: The statements to read.
        name: The name of the variable.

    Returns:
        True where a statement sets the name, at any depth.
    """
    return any(
        isinstance(node, tree.Assign)
        and node.name == name
        or isinstance(node, tree.Loop)
        and node.index == name
        for node in _walk(nodes)
    )


def _tables(nodes: Iterable[tree.Node], how: str) -> Iterator[tree.Table]:
    """The SET, MERGE, UPDATE or MODIFY statements of one kind.

    Args:
        nodes: The statements to read.
        how: The kind of statement wanted.

    Yields:
        Each statement of that kind, at any depth.
    """
    for node in _walk(nodes):
        if isinstance(node, tree.Table) and node.how == how:
            yield node


def _from_files(current: Value, column: str) -> Value:
    """`column` of whichever file is current.

    What chose the file chooses the value too.

    Args:
        current: The value that says which file is current.
        column: The column read.

    Returns:
        The value of the column in the current file.
    """
    found = frozenset((*file, column) for file in current.direct)
    chose = current.sources - current.direct
    return Value(
        found | chose,
        current.statements,
        True,
        found,
        deciding=current.deciding,
    )


def run(step: tree.Step, at: list[Statement]) -> list[Written]:
    """Run a compiled step, and say what each output table gets.

    Args:
        step: The compiled step.
        at: The statement the run is at, kept up to date by the run.

    Returns:
        What each output table gets, column by column.
    """
    running = Run(step, at)
    running.step_loop()
    return running.written()


def _subscripted(
    nodes: Iterable[tree.Node], index: str, arrays: dict[str, list[str]]
) -> Iterator[str]:
    """The arrays that every turn of the body reads or writes at `index`.

    Only what stands in the body itself, under no condition.

    Args:
        nodes: The statements of the body.
        index: The name of the loop index.
        arrays: The elements of each array, by name.

    Yields:
        The name of each array subscripted at the index.
    """
    for node in nodes:
        if not isinstance(node, tree.Assign):
            continue
        if node.name in arrays and _is(node.index, index):
            yield node.name
        for one in node.value.walk():
            if isinstance(one, exp.Bracket):
                name, of = one.this.name.lower(), one.expressions
            elif isinstance(one, exp.Anonymous):
                name = str(one.this).removeprefix(CALL).lower()
                of = one.expressions
            else:
                continue
            if name in arrays and len(of) == 1 and _is(of[0], index):
                yield name


def _is(node: exp.Expression | None, name: str) -> bool:
    """Whether an expression is the column of a name.

    Args:
        node: The expression, or None.
        name: The lower case name wanted.

    Returns:
        True where the expression is a column of that name.
    """
    return isinstance(node, exp.Column) and node.name.lower() == name
