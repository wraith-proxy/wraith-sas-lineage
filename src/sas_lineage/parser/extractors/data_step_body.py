"""What a DATA step's own statements do to its variables.

The body is walked statement by statement, keeping the IF/ELSE, DO,
SELECT and %IF structure: each assignment is recorded with the conditions
it runs under, and each read with whether an earlier write on every path
has already replaced the input's value.

A created variable is one the step makes itself: RETAIN'd or summed, or
written before any statement can see an input value, or absent from an
input whose columns are all listed. It is never a source column; a column
built from it traces through it to the input columns that built it. When
unsure, a name is an input column.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from typing import Protocol

from sas_lineage.parser import patterns
from sas_lineage.parser.extractors.data_step_arrays import (
    declared,
    settle,
    unsettled,
)
from sas_lineage.parser.extractors.data_step_statements import (
    Kind,
    Statement,
    split,
)
from sas_lineage.parser.extractors.var_lists import expand_ranges
from sas_lineage.parser.sql_tokeniser import closing_paren

_JUMP = re.compile(r"\s*(?:return|go\s*to|link)\b", re.I)

# SAS functions/keywords that BARE_IDENT leaks as if they were source
# columns. Filtered out before building lineage edges (F4).
_NON_REF = frozenset(
    {
        "dt",
        "case",
        "when",
        "then",
        "else",
        "end",
        "and",
        "or",
        "not",
        "in",
        "like",
        "intnx",
        "intck",
        "input",
        "put",
        "today",
        "datepart",
        "mdy",
        "year",
        "month",
        "day",
        "sum",
        "mean",
        "min",
        "max",
        "coalesce",
        "ne",
        "eq",
        "gt",
        "lt",
        "ge",
        "le",
        "_n_",
        "_error_",
        "_iorc_",
    }
)

# Strip string literals ('...'/"...") so words inside them aren't read as
# columns; then strip format/informat refs (BEST12., $CHAR10.).
# Doubled-quote escapes inside strings ('it''s', "he""said") are valid SAS;
# the inner '' / "" must not end the match early (F-str-escape).
_FORMAT_REF = re.compile(r"\$?[A-Za-z]\w*\d*\.\d*")

# The key of a look-up chooses the row found, as a join's ON does: it is
# no source, nor is it one of the code the look-up gives back.
_LOOKS_UP = re.compile(
    r"\b\w+\.(?:find|check|find_next|has_next)\s*(?=\()", re.I
)
_MAKES_OBJECT = re.compile(r"\s*_new_\b", re.I)
# `first.X` / `last.X` flag a BY-group boundary: they count as X.
_FIRST_LAST = re.compile(r"\b(?:first|last)\.([A-Za-z_]\w*)", re.I)
_NAME = re.compile(r"[A-Za-z_]\w*")
# `n(of a b)`, `max(x, of y)`: the word opens a list and is no name.
_OF_WORD = re.compile(r"(?<=[(,])\s*of\b(?!\s*[=<>+\-*/,])", re.I)
# `sev:` names every column that starts so, none of which is known here.
# `eq:` and its like compare the start of a text.
_PREFIX_LIST = re.compile(r"\b(?!(?:eq|ne|gt|lt|ge|le|in)\b)\w+:", re.I)
_OF_LIST = re.compile(r"\bof\s+[^()]*", re.I)
_BY_OPTIONS = {"descending", "notsorted", "groupformat"}
# Names the step itself sets that no table holds: SET-family statement and
# data set options, and iterative DO indexes.
_STEP_LOCAL = re.compile(
    r"\b(?:end|nobs|point|indsname|curobs|key)\s*=\s*([A-Za-z_]\w*)",
    re.I,
)
_IN_FLAG = re.compile(r"\bin\s*=\s*([A-Za-z_]\w*)", re.I)
_BRACKETS = re.compile(r"\([^()]*\)")
_LOOP_WORDS = re.compile(r"\b(?:to|by|while|until)\b|^\s*over\b", re.I)
_TESTED_EACH_TURN = re.compile(r"\b(?:while|until)\b", re.I)
# Each block opener and the statement that closes it. A closer pops only
# the block on top when it is that block's closer.
_CLOSED_BY = {
    "step": "run",
    "do": "end",
    "loop": "end",
    "select": "end",
    "%do": "%end",
}
# Automatic variables the step sets for itself; never output columns.
AUTOMATIC = frozenset(
    {"_N_", "_ERROR_", "_IORC_", "_INFILE_", "_CMD_", "_MSG_"}
)
# What a statement can read without writing a variable the walk tracks.
_READS = {Kind.SUBSET_IF, Kind.FILTER, Kind.IO, Kind.METHOD}
_READS |= {Kind.ELEMENT_ASSIGN, Kind.UNKNOWN}
# Block structure where only a plain statement can stand.
_MISPLACED = {Kind.ELSE, Kind.WHEN, Kind.OTHERWISE, Kind.END, Kind.SELECT}


class Origin(Protocol):
    """Where the step's columns come from, as far as the walk needs.

    The step's inputs and look-ups answer for the columns they supply.
    """

    def holds(self, column: str) -> bool:
        """Tells whether an input or look-up is known to supply a column.

        Args:
            column: The name of the column asked about.

        Returns:
            True when an input or look-up is known to supply it.
        """
        ...

    def lists_every_input(self) -> bool:
        """Tells whether the columns of every input are known.

        Returns:
            True when every input's columns are listed.
        """
        ...


# The branches a statement stands in: the chain and which of its ways.
_Path = tuple[tuple[int, int], ...]
# A name certainly written; with a loop's position, in its current turn
# (an empty name: a data set was read in it).
_Written = str | tuple[int, str]


@dataclass(frozen=True)
class _Read:
    """Where a statement reads its names.

    It holds the place in the code, the branches and loops it stands in, and
    the names an earlier write has already replaced.
    """

    at: int = 0
    path: _Path = ()
    # The names certainly written before it: no input value is left.
    replaced: frozenset[_Written] = frozenset()
    # The loops it stands in, outermost first.
    loops: tuple[int, ...] = ()

    def reached_by(self, write: Assignment) -> bool:
        """Tells whether a write comes before this read on its own path.

        A write in another way of the same IF or SELECT chain does not reach
        the read.

        Args:
            write: The assignment that may have set the value read.

        Returns:
            True when the write comes earlier and is on a path to the read.
        """
        ways = dict(self.path)
        return write.at < self.at and all(
            ways.get(chain, way) == way for chain, way in write.read.path
        )

    def comes_round_to(
        self, name: str, write: Assignment, held: set[str | tuple[int, str]]
    ) -> bool:
        """Tells whether a later turn of a loop carries a write to this read.

        A later turn of a loop around both the read and the write reads what
        the write set, unless this turn has replaced the name before the read.

        Args:
            name: The name the read takes.
            write: The assignment that may set it.
            held: The names an input is known to supply.

        Returns:
            True when a later loop turn can read the value the write set.
        """
        shared = [at for at in self.loops if at in write.read.loops]
        if not shared or write.at < self.at:
            return False
        if (shared[-1], name) in self.replaced:
            return False
        return name not in held or (shared[-1], "") not in self.replaced


@dataclass(frozen=True)
class Assignment:
    """One assignment of the step, with the conditions it runs under.

    `read` says where its inputs are read; `tests` says where each condition
    it stands under reads its own names.
    """

    target: str
    logic: str
    reads: tuple[str, ...]
    guard: tuple[str, ...]
    at: int
    # Where it reads, and where each test it stands under does.
    read: _Read
    tests: tuple[_Test, ...] = ()
    # The array, where which of its elements takes the value is not known.
    unsettled: str = ""
    # The arrays it reads an element of that is not known.
    unread: tuple[str, ...] = ()
    # Every row makes it: it stands under no test and in no loop.
    always: bool = False


@dataclass(eq=False)
class _Test:
    """A condition's reads.

    `rows` is set once the condition is found to choose no value, only which
    rows go on.
    """

    reads: tuple[str, ...]
    read: _Read = _Read()
    rows: bool = False


@dataclass(eq=False)
class _Branch:
    """One way through an IF or SELECT chain.

    `deletes` marks a way that leaves the row out, so no output keeps it.
    """

    test: _Test | None
    deletes: bool = False


@dataclass
class _Frame:
    """An open block.

    `joins` says how its certain writes reach the enclosing block when it
    closes; `chain` is the IF/ELSE chain open at this level: the writes every
    branch so far makes, and its conditions.
    """

    kind: str
    guard: tuple[_Test, ...]
    defined: set[_Written]
    joins: str = ""
    conds: tuple[_Test, ...] = ()
    chain: tuple[set[str | tuple[int, str]], tuple[_Test, ...]] | None = field(
        default=None
    )
    # The branch a block is, and the chain open at this level.
    branch: _Branch | None = None
    branches: list[_Branch] = field(default_factory=list)
    path: _Path = ()
    loops: tuple[int, ...] = ()


# What keeps a value from row to row, or leaves a turn or a row early.
_KEEPS = re.compile(
    r"\b(?:lag|dif)\d*\s*\(|\bdeclare\b|\bretain\s*;"
    # a list whose names are not written out
    r"|\bretain\b[^;]*(?:\b_(?:all|numeric|char(?:acter)?)_|:|-\s*-|-\s*[a-z])"
    r"|(?:^|;|\bthen\b|\belse\b)\s*(?:continue|leave|return|stop)\s*;",
    re.I,
)


class StepBody:
    """The assignments of one DATA step and what each one reads.

    The walk runs when the object is built. Its results are the attributes
    the caller reads afterwards.
    """

    def __init__(
        self,
        code: str,
        as_read: Callable[[str], str] = lambda text: text,
    ) -> None:
        """Walks the statements of one DATA step.

        Args:
            code: The SAS code of the step.
            as_read: Resolves the macro references in a statement's text into
                the text the step reads.
        """
        typed = split(code)
        self._code = code
        self._jumps = any(_JUMP.match(st.text) for st in _flat(typed))
        self._as_read = as_read
        self._by: list[str] = []
        self._retained: set[str | tuple[int, str]] = set()
        self._local: set[str | tuple[int, str]] = set()
        self._targets: set[str | tuple[int, str]] = set()
        arrays = {}
        for st in _flat(typed):
            self._declare(st)
            arrays.update(declared(st, as_read))
        typed = settle(typed, arrays)
        self.unsettled = unsettled(typed)
        # Arrays written to whose variables are not listed.
        self.unnamed = dict.fromkeys(
            s.unnamed for s in _flat(typed) if s.unnamed
        )
        self._first_output = next(
            (s.at for s in _flat(typed) if s.word == "output"), len(code)
        )
        self.assignments: list[Assignment] = []
        self.unclassified: list[str] = []
        self.cut_after_run = False
        self._writes: dict[str, list[Assignment]] = {}
        self._summed: set[str | tuple[int, str]] = set()
        self._held: set[str | tuple[int, str]] = (
            set()
        )  # names an input is known to supply
        self._undominated: set[str | tuple[int, str]] = set()
        # Per OUTPUT, the tables it names (none: all) and the targets it
        # writes before any certain write of them.
        self._written_old: list[
            tuple[set[str | tuple[int, str]], set[str]]
        ] = []
        # Each OUTPUT's place, the tests it stands under, and the blocks.
        self._outputs: list[tuple[int, tuple[_Test, ...], set[str]]] = []
        # whether what one row sets may reach the values of a later one
        self._carries = bool(_KEEPS.search(patterns.without_literals(code)))
        self._frames = [_Frame("step", (), set())]
        # Every chain, with the SELECT expression it stands under.
        self._chains: list[tuple[list[_Branch], tuple[_Test, ...]]] = []
        for i, st in enumerate(typed):
            if st.kind == Kind.STEP and i:
                break
            if st.kind == Kind.RUN:
                in_macro_do = self._frames[-1].kind == "%do"
                self._close("run", st)
                # Whether the %if fires is unknown: the later statements
                # may or may not belong to this step.
                rest = []
                for t in typed[i + 1 :]:
                    if t.kind == Kind.STEP:
                        break
                    rest.append(t)
                self.cut_after_run = in_macro_do and any(
                    t.kind != Kind.NULL and not (t.macro and t.word == "end")
                    for t in rest
                )
                break
            self._statement(st)
        self._settle_guards()

    def _picked(self) -> set[tuple[int, str]]:
        """Finds the tests that choose no value of a target.

        A test chooses no value when every row written has run what it
        guards, so the target takes its value from no test.

        Returns:
            The (id of the test, target) pairs where that holds.
        """
        if self._carries or self._jumps or not self._outputs:
            return set()
        if len(self._outputs) > 1:
            return self._picked_by_blocks()
        at, guard, blocks = self._outputs[0]
        targets = {a.target for a in self.assignments}
        if "%do" in blocks or targets & (self._retained | self._summed):
            return set()
        tests = [b.test for branches, _ in self._chains for b in branches]
        picked = [t for t in guard if t in tests]
        if "loop" not in blocks:
            return {(id(t), n) for t in picked for n in targets}
        # a later turn may find what an earlier one left
        read = {w for a in self.assignments for w in a.reads}
        read |= {w for t in (*tests, *guard) if t for w in t.reads}
        return {
            (id(t), n)
            for t in picked
            if all(
                a.at < at and a.tests == guard and a.target not in read
                for a in self.assignments
                if t in a.tests
            )
            for n in targets
        }

    def _picked_by_blocks(self) -> set[tuple[int, str]]:
        """Finds the tests that choose no value when each OUTPUT has its block.

        This applies when every OUTPUT sits in its own top-level IF block. A
        column that every block sets before it writes takes its value from no
        test.

        Returns:
            The (id of the block's test, target) pairs where that holds.
        """
        alone = {id(c[0].test) for c, _ in self._chains if len(c) == 1}
        blocks: dict[int, tuple[_Test, int]] = {}
        for at, guard, kinds in self._outputs:
            if kinds != {"step", "do"} or len(guard) != 1:
                return set()
            if id(guard[0]) not in alone:
                return set()
            blocks.setdefault(id(guard[0]), (guard[0], at))
        if any(a.unsettled or a.unread for a in self.assignments):
            return set()
        names = {a.target for a in self.assignments}
        names -= self._retained | self._summed
        own: dict[int, list[Assignment]] = {}
        for key, (test, at) in blocks.items():
            own[key] = [
                a
                for a in self.assignments
                if len(a.tests) == 1 and a.tests[0] is test
                if a.at < at and not a.read.loops
            ]
            names &= {a.target for a in own[key]}
        for a in self.assignments:
            before = own.get(id(a.tests[0]), []) if a.tests else []
            names -= set(a.reads) - {b.target for b in before if b.at < a.at}
        for chain, _ in self._chains:
            for branch in chain:
                if branch.test:
                    names -= set(branch.test.reads)
        return {(key, n) for key in blocks for n in names}

    def _settle_guards(self) -> None:
        """Turns each guard into the columns that choose the value.

        A branch that deletes its rows chooses rows for the ones after it,
        and where one way only keeps its rows the whole chain does. Sets
        `chose_rows` and replaces each assignment with its settled guard.
        """
        for branches, under in self._chains:
            tests = [b.test for b in branches if b.test]
            ways = sum(not b.deletes for b in branches)
            # With no ELSE or OTHERWISE there is one way more.
            ways += all(b.test for b in branches)
            if ways > 1:
                tests = [b.test for b in branches if b.test and b.deletes]
            elif any(b.deletes for b in branches):
                tests += under
            else:
                continue
            for test in tests:
                test.rows = True
        picked = self._picked()
        # What only chooses rows is read all the same.
        self.chose_rows = {
            name
            for branches, _ in self._chains
            for b in branches
            if b.test and any(id(b.test) == test for test, _ in picked)
            for name in b.test.reads
        }
        settled = []
        for a in self.assignments:
            tests = tuple(
                t
                for t in a.tests
                if not (t.rows or (id(t), a.target) in picked)
            )
            guard = _union(*(t.reads for t in tests))
            settled.append(replace(a, guard=guard, tests=tests))
        self.assignments = settled
        for a in self.assignments:
            self._writes.setdefault(a.target, []).append(a)

    def _declare(self, st: Statement) -> None:
        """Records the names a statement declares before anything runs.

        The BY and RETAIN lists, the data set options that name step-local
        variables, and the names of assignments and sums are kept.

        Args:
            st: The statement to read.
        """
        if st.kind == Kind.DECLARE and st.word == "by":
            self._by = [
                w.upper()
                for w in _NAME.findall(st.expr)
                if w.lower() not in _BY_OPTIONS
            ]
        elif st.kind == Kind.DECLARE and st.word == "retain":
            names = _NAME.findall(expand_ranges(st.expr))
            self._retained |= {w.upper() for w in names}
        elif st.kind == Kind.READ_INPUT:
            # `rename=(end=stop)` of a data set is no `end=` of the step,
            # and `in=` stands nowhere but in those brackets
            self._local |= {w.upper() for w in _IN_FLAG.findall(st.expr)}
            bare, found = st.expr, 1
            while found:
                bare, found = _BRACKETS.subn(" ", bare)
            self._local |= {w.upper() for w in _STEP_LOCAL.findall(bare)}
        elif st.kind == Kind.LOOP and st.target:
            self._local.add(st.target)
        elif st.kind in (Kind.ASSIGN, Kind.SUM):
            self._targets.add(st.target)

    def created(self, origin: Origin) -> set[str | tuple[int, str]]:
        """Finds the variables the step makes itself.

        See the module docstring for what counts as created. Each assigned
        name is also recorded as held when an input or look-up supplies it.

        Args:
            origin: Where the step's columns come from.

        Returns:
            The names the step creates.
        """
        names = dict.fromkeys(a.target for a in self.assignments)
        self._held = {name for name in names if origin.holds(name)}
        return {
            name
            for name in names
            if name not in self._held
            and (
                name in self._retained
                or name in self._summed
                or name not in self._undominated
                or origin.lists_every_input()
            )
        }

    @property
    def by(self) -> list[str]:
        """The BY variables of the step.

        The names are upper-cased, in the order written.
        """
        return self._by

    def retains(self, name: str) -> bool:
        """Tells whether the step retains a variable across rows.

        Args:
            name: The variable asked about.

        Returns:
            True when the variable is in a RETAIN statement.
        """
        return name in self._retained

    def carries(self, name: str) -> bool:
        """Tells whether a variable keeps its value from one row to the next.

        Args:
            name: The variable asked about.

        Returns:
            True when the variable is retained or summed.
        """
        return name in self._retained or name in self._summed

    def may_keep(
        self, name: str, table: set[str] | set[str | tuple[int, str]]
    ) -> bool:
        """Tells whether a row can leave the step with a variable's input.

        Args:
            name: The variable asked about, as it was read.
            table: The names of the table the row leaves for.

        Returns:
            True when the variable is not yet set on entry to a row, or an
            OUTPUT for the table writes it before it is set.
        """
        unset = name not in self._frames[0].defined
        return unset or self.output_before_set(name, table)

    def output_before_set(
        self, name: str, table: set[str] | set[str | tuple[int, str]]
    ) -> bool:
        """Tells whether an OUTPUT writes a variable before it is set.

        Args:
            name: The variable asked about.
            table: The names of the table the OUTPUT writes to.

        Returns:
            True when an OUTPUT to the table, or to any table when none is
            named, writes the variable before a certain write of it.
        """
        return any(
            name in old and (not named or named & table)
            for named, old in self._written_old
        )

    def is_row_count(
        self, a: Assignment, created: set[str | tuple[int, str]]
    ) -> bool:
        """Tells whether an assignment copies a counter the step counts up.

        Args:
            a: The assignment to check.
            created: The variables the step makes itself.

        Returns:
            True when the assignment copies such a counter.
        """
        counter = a.logic.strip().upper()
        if a.reads != (counter,) or counter not in created:
            return False
        step = re.compile(rf"{counter}\s*\+\s*\d+|\d+\s*\+\s*{counter}", re.I)
        counts = False
        for w in self._writes.get(counter, ()):
            summed = counter in self._summed and not w.reads
            if summed or step.fullmatch(w.logic.strip()):
                counts = True
            elif w.reads:
                return False
        return counts

    def sources(
        self, a: Assignment, created: set[str | tuple[int, str]]
    ) -> tuple[str, ...]:
        """Lists the input columns an assignment draws on.

        They come from its expression or from a condition that chooses whether
        it runs. A created variable's own previous value is never one of them.

        Args:
            a: The assignment to read.
            created: The variables the step makes itself.

        Returns:
            The input column names, in the order found.
        """
        if a.unsettled:
            return ()
        found: dict[str, None] = {}
        seen: set[tuple[str, int | None]] = set()
        for r, read in _reads_of(a):
            if not (r == a.target and r in created):
                self._collect(r, read, created, seen, found)
        return tuple(found)

    def _collect(
        self,
        name: str,
        read: _Read,
        created: set[str | tuple[int, str]],
        seen: set[tuple[str, int | None]],
        found: dict[str, None],
    ) -> None:
        """Adds the input columns a variable stands for where it is read.

        These are the variable itself, unless the step has certainly replaced
        it, and what each write that reaches the read was set from, with the
        conditions it was set under, transitively. A helper holds no input
        value to fall back on, so when it changes is part of what it carries.
        Only a retained value outlives its row; any other helper carries only
        the writes before the read.

        Args:
            name: The variable read.
            read: Where the variable is read.
            created: The variables the step makes itself.
            seen: The (variable, read offset) pairs already visited.
            found: The input columns found so far, updated in place.
        """
        # a chain of assignments may be longer than Python recurses
        waiting = [(name, read)]
        while waiting:
            name, read = waiting.pop()
            made = name in created
            writes = self._writes.get(name, ())
            later = [
                w for w in writes if read.comes_round_to(name, w, self._held)
            ]
            if not made:
                writes = [
                    w for w in writes if read.reached_by(w) or w in later
                ]
                # `x + 1;` adds to what the input gave.
                summed = name in self._summed
                if not writes or summed or name not in read.replaced:
                    found.setdefault(name)
            carried = name in self._retained or name in self._summed
            if not carried and (sure := self._sure_before(name, read.at)):
                writes = [w for w in writes if w.at >= sure.at]
            node = (name, None if carried else read.at)
            if node in seen:
                continue
            seen.add(node)
            drawn = [
                read_of
                for a in writes
                if carried or a.at < read.at or a in later
                for read_of in _reads_of(a)
            ]
            waiting += reversed(drawn)

    def _sure_before(self, name: str, at: int) -> Assignment | None:
        """Finds the last write of a variable that every row makes before.

        A write that every row makes replaces what an earlier one set. A
        `return` or a `goto` may pass by it, so none is found in that case.

        Args:
            name: The variable written.
            at: The offset in the step to look before.

        Returns:
            The last such write, or None when there is none.
        """
        if self._jumps:
            return None
        sure = None
        for w in self._writes.get(name, ()):
            if w.at < at and w.always:
                sure = w
        return sure

    def overwritten(self, a: Assignment, outputs: list[int]) -> bool:
        """Tells whether no row is written with the value of an assignment.

        This holds when a later write that every row makes, and that does not
        read it, comes first.

        Args:
            a: The assignment asked about.
            outputs: The offsets of the OUTPUT statements of the step.

        Returns:
            True when the value of `a` is overwritten before any row keeps it.
        """
        later = self._sure_before(a.target, len(self._code))
        return (
            later is not None
            and later.at > a.at
            and a.target not in later.reads
            and a.target not in self._summed
            and not any(a.at < at < later.at for at in outputs)
        )

    def _statement(self, st: Statement) -> None:
        """Applies one statement to the open blocks.

        Args:
            st: The statement to apply.
        """
        f = self._frames[-1]
        if st.kind == Kind.IF:
            assert st.then is not None
            self._branch(st.then, "if", self._cond(st, f.defined))
        elif st.kind == Kind.ELSE and st.then.kind == Kind.IF:
            inner = st.then
            assert inner is not None
            assert inner.then is not None
            self._branch(inner.then, "elif", self._cond(inner, f.defined))
        elif st.kind == Kind.ELSE:
            assert st.then is not None
            self._branch(st.then, "else", ())
        elif st.kind == Kind.WHEN and f.kind == "select":
            joins = "if" if f.chain is None else "elif"
            assert st.then is not None
            self._branch(st.then, joins, self._tested(st.expr, f.defined))
        elif st.kind == Kind.OTHERWISE and f.kind == "select":
            assert st.then is not None
            self._branch(st.then, "else", ())
        elif st.kind == Kind.END:
            self._close("%end" if st.macro else "end", st)
        else:
            f.chain = None
            if st.kind in (Kind.DO, Kind.LOOP):
                self._open(st, f.guard, set(f.defined), "", ())
            elif st.kind == Kind.SELECT:
                refs = self._tested(st.expr, f.defined)
                read = self._where(st.at, f.path, f.defined)
                guard = (*f.guard, _Test(refs, read))
                self._frames.append(
                    _Frame(
                        "select",
                        guard,
                        set(f.defined),
                        path=f.path,
                        loops=f.loops,
                    )
                )
            else:
                self._simple(st, f.guard, f.defined, f.path)

    def _cond(
        self, st: Statement, defined: set[str | tuple[int, str]]
    ) -> tuple[str, ...]:
        """Reads the names an IF condition tests.

        A %IF tests macro values, not columns, so it reads none.

        Args:
            st: The IF statement.
            defined: The names certainly written before the statement.

        Returns:
            The names the condition reads, or none for a %IF.
        """
        return () if st.macro else self._tested(st.expr, defined)

    def _tested(
        self, text: str, defined: set[str | tuple[int, str]]
    ) -> tuple[str, ...]:
        """Reads the names a condition tests.

        `first.k` counts as `k` alone.

        Args:
            text: The masked text of the condition.
            defined: The names certainly written before the condition.

        Returns:
            The names the condition reads.
        """
        return self._read(_FIRST_LAST.sub(r" \1 ", text), defined)

    def _branch(
        self, st: Statement, joins: str, cond: tuple[str, ...]
    ) -> None:
        """Opens one way of an IF, ELSE, WHEN or OTHERWISE chain.

        Args:
            st: The statement the way guards.
            joins: How the way joins its chain: "if", "elif" or "else".
            cond: The names its condition reads.
        """
        f = self._frames[-1]
        earlier = f.chain[1] if f.chain and joins != "if" else ()
        if joins == "if":
            f.branches = []
            under = f.guard[-1:] if f.kind == "select" else ()
            self._chains.append((f.branches, under))
        path = (*f.path, (id(f.branches), len(f.branches)))
        test = None
        if joins != "else":
            test = _Test(cond, self._where(st.at, path, f.defined))
        conds = (*earlier, test) if test else earlier
        guard = (*f.guard, *conds)
        branch = _Branch(test)
        f.branches.append(branch)
        if st.kind in (Kind.DO, Kind.LOOP):
            self._open(st, guard, set(f.defined), joins, conds, path)
            self._frames[-1].branch = branch
            return
        branch.deletes = st.word == "delete"
        defined = set(f.defined)
        self._simple(st, guard, defined, path)
        self._join(f, joins, defined, conds)

    def _open(
        self,
        st: Statement,
        guard: tuple[_Test, ...],
        defined: set[str | tuple[int, str]],
        joins: str,
        conds: tuple[_Test, ...],
        path: _Path | None = None,
    ) -> None:
        """Opens a DO block or a loop and pushes it onto the open blocks.

        A loop's control is read here and its turns may take any way, so
        its path is empty.

        Args:
            st: The DO or loop statement.
            guard: The tests the block stands under.
            defined: The names certainly written before the block.
            joins: How the block joins its IF or SELECT chain, if any.
            conds: The tests of the chain the block belongs to.
            path: The branches the block stands in. None takes the enclosing
                block's path.
        """
        if path is None:
            path = self._frames[-1].path
        loops = self._frames[-1].loops
        if st.macro:
            kind = "%do"
        elif st.kind == Kind.DO:
            kind = "do"
        else:
            kind = "loop"
            control = self._read(_LOOP_WORDS.sub(" ", st.expr), defined)
            read = self._where(st.at, path, defined)
            loops = (*loops, st.at)
            if _TESTED_EACH_TURN.search(st.expr):
                read = replace(read, loops=loops)
            guard = (*guard, _Test(control, read))
            # A later turn may take another way: nothing is shut out.
            path = ()
        self._frames.append(
            _Frame(kind, guard, defined, joins, conds, path=path, loops=loops)
        )

    def _where(self, at: int, path: _Path, defined: set[_Written]) -> _Read:
        """Records where a statement reads its names.

        Args:
            at: The offset of the statement.
            path: The branches the statement stands in.
            defined: The names certainly written before it.

        Returns:
            The read, with the loops of the open block.
        """
        loops = self._frames[-1].loops
        return _Read(at, path, frozenset(defined), loops)

    def _write(self, name: str, defined: set[_Written]) -> None:
        """Records that a name is certainly written.

        The write also counts for every loop the step is in, per turn.

        Args:
            name: The name written.
            defined: The names certainly written so far, updated in place.
        """
        defined.add(name)
        defined.update((at, name) for at in self._frames[-1].loops)

    def _close(self, closer: str, st: Statement) -> None:
        """Pops the block on top if `closer` closes it.

        Otherwise the statement closes nothing and is reported. A RUN first
        pops any open macro DO blocks.

        Args:
            closer: The word that closes a block, such as "end" or "run".
            st: The statement itself.
        """
        if closer == "run":
            while self._frames[-1].kind == "%do":
                self._frames.pop()
        frame = self._frames[-1]
        if _CLOSED_BY[frame.kind] != closer:
            self.unclassified.append(st.text.strip())
            return
        if len(self._frames) == 1:
            return
        self._frames.pop()
        parent = self._frames[-1]
        # A loop body may never run: nothing it writes is certain.
        defined = parent.defined if frame.kind == "loop" else frame.defined
        if frame.joins:
            self._join(parent, frame.joins, defined, frame.conds)
        else:
            parent.chain = None
            parent.defined |= defined

    @staticmethod
    def _join(
        f: _Frame,
        joins: str,
        defined: set[str | tuple[int, str]],
        conds: tuple[_Test, ...],
    ) -> None:
        """Adds one branch's writes to its IF/ELSE chain.

        A write is certain after an IF/ELSE chain only if every branch, a
        final ELSE included, makes it. The last branch settles the chain.

        Args:
            f: The open block that holds the chain.
            joins: How the branch joins the chain: "if", "elif" or "else".
            defined: The names the branch certainly writes.
            conds: The tests the branch stands under.
        """
        if joins == "if":
            f.chain = (defined, conds)
        elif f.chain is None:
            return
        elif joins == "elif":
            f.chain = (f.chain[0] & defined, conds)
        else:
            f.defined |= f.chain[0] & defined
            f.chain = None

    def _skips(self, guard: tuple[_Test, ...]) -> None:
        """Adds the tests of a `continue` or `leave` to the open blocks.

        What decides it also decides whether the statements after it in the
        loop run.

        Args:
            guard: The tests the `continue` or `leave` stands under.
        """
        for frame in reversed(self._frames):
            frame.guard = (
                *frame.guard,
                *(t for t in guard if t not in frame.guard),
            )
            if frame.kind == "loop":
                break

    def _simple(
        self,
        st: Statement,
        guard: tuple[_Test, ...],
        defined: set[str | tuple[int, str]],
        path: _Path,
    ) -> None:
        """Applies a statement that opens no block, under a guard.

        An assignment is recorded with the reads it makes and the tests it
        stands under. An OUTPUT, a DELETE and a CONTINUE or LEAVE each
        change what later statements can keep or skip.

        Args:
            st: The statement to apply.
            guard: The tests the statement stands under.
            defined: The names certainly written before it, updated in place.
            path: The branches the statement stands in.
        """
        if st.word == "output":
            named = set(re.findall(r"[\w.]+", st.expr.upper()))
            if "&" in st.expr:
                named = set()
            self._written_old.append((named, self._targets - defined))
            blocks = {f.kind for f in self._frames}
            self._outputs.append((st.at, guard, blocks))
        if st.word in ("continue", "leave"):
            self._skips(guard)
        frame = self._frames[-1]
        if st.word == "delete" and frame.branch and guard == frame.guard:
            frame.branch.deletes = True
        if st.kind == Kind.IF:
            cond = self._cond(st, defined)
            test = _Test(cond, self._where(st.at, path, defined))
            branch = _Branch(test, st.then.word == "delete")
            self._chains.append(([branch], ()))
            assert st.then is not None
            self._simple(st.then, (*guard, test), set(defined), path)
        elif st.kind in (Kind.ASSIGN, Kind.SUM):
            if st.target in AUTOMATIC:
                return
            made = _MAKES_OBJECT.match(st.expr)
            reads = () if made else self._read(st.expr, defined)
            read = self._where(st.at, path, defined)
            if st.kind == Kind.SUM:
                self._summed.add(st.target)
            for target in st.targets or (st.target,):
                a = Assignment(
                    target,
                    st.logic,
                    reads,
                    (),
                    st.at,
                    read,
                    guard,
                    st.unsettled,
                    st.unread,
                    not guard and not st.unsettled and len(st.targets) < 2,
                )
                self.assignments.append(a)
                # Which element an unsettled subscript sets is not known.
                if len(st.targets) < 2:
                    self._write(target, defined)
        elif st.kind == Kind.READ_INPUT:
            looped = any(f.kind == "loop" for f in self._frames)
            self._carries |= st.word != "set" or looped or bool(guard)
            # What this turn wrote before a `set` it has still written.
            defined.difference_update(
                [w for w in defined if isinstance(w, str)]
            )
            self._write("", defined)
        elif st.word == "delete" and st.at < self._first_output:
            # No row leaves this path, so it keeps no input value.
            defined |= self._targets
        elif st.kind in _READS:
            self._read(st.expr, defined)
            if st.kind == Kind.UNKNOWN:
                self.unclassified.append(st.text.strip())
        elif st.kind in _MISPLACED:
            self.unclassified.append(st.text.strip())

    def _read(
        self, text: str, defined: set[str | tuple[int, str]]
    ) -> tuple[str, ...]:
        """Finds the names an expression reads.

        A name read where no earlier write certainly replaced it may still
        hold its input value, so it is recorded as undominated.

        Args:
            text: The masked text of the expression.
            defined: The names certainly written before it.

        Returns:
            The distinct names read, in the order found.
        """
        # Elsewhere than after OF, `-` is a minus.
        text = _OF_LIST.sub(lambda m: expand_ranges(m[0]), text)
        cleaned = self._as_read(patterns.without_literals(text))
        # A macro value can be a string of its own.
        cleaned = patterns.without_literals(cleaned)
        cleaned = _FIRST_LAST.sub(
            r" \1 ",
            cleaned,
        )
        cleaned = _without_look_ups(cleaned)
        cleaned = _OF_WORD.sub(" ", cleaned)
        # A prefix list keeps its `:`, so that no one takes it for a column.
        prefixes = [p.upper() for p in _PREFIX_LIST.findall(cleaned)]
        cleaned = _PREFIX_LIST.sub(" ", cleaned)
        cleaned = _FORMAT_REF.sub(" ", cleaned)
        cleaned = re.sub(r"%\w+", " ", cleaned)  # a macro word is no column
        refs = tuple(
            dict.fromkeys(
                r.upper()
                for r in patterns.BARE_IDENT.findall(cleaned)
                if r.lower() not in _NON_REF and r.upper() not in self._local
            )
        )
        refs = tuple(dict.fromkeys((*refs, *prefixes)))
        self._undominated.update(r for r in refs if r not in defined)
        return refs


def _reads_of(a: Assignment) -> Iterator[tuple[str, _Read]]:
    """Lists each name an assignment draws on, with where it is read.

    Args:
        a: The assignment to read.

    Yields:
        Each name read by the assignment or by its tests, with the read.
    """
    yield from ((r, a.read) for r in a.reads)
    yield from ((r, t.read) for t in a.tests for r in t.reads)


def _without_look_ups(text: str) -> str:
    """Removes the look-up calls from an expression.

    The key of a look-up chooses the row found, so its arguments are not
    read as columns.

    Args:
        text: The masked text of the expression.

    Returns:
        The text with each look-up call, its arguments included, removed.
    """
    while found := _LOOKS_UP.search(text):
        close = closing_paren(text, found.end())
        rest = text[close + 1 :] if close is not None else ""
        text = f"{text[: found.start()]} {rest}"
    return text


def _flat(typed: list[Statement]) -> Iterator[Statement]:
    """Lists each statement with the statements it guards, in order.

    Args:
        typed: The statements of a step.

    Yields:
        Each statement, then the statement its `then` holds, and so on.
    """
    for st in typed:
        while st is not None:
            yield st
            st = st.then


def _union(*parts: tuple[str, ...]) -> tuple[str, ...]:
    """Joins name tuples into one, dropping repeats.

    Args:
        *parts: The name tuples to join.

    Returns:
        The distinct names, in the order first seen.
    """
    return tuple(dict.fromkeys(r for part in parts for r in part))
