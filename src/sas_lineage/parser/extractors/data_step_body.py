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
from dataclasses import dataclass, field
from typing import Protocol

from sas_lineage.parser import patterns
from sas_lineage.parser.extractors.data_step_statements import (
    Kind,
    Statement,
    split,
)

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
_STR_LITERAL = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"")
_FORMAT_REF = re.compile(r"\$?[A-Za-z]\w*\d*\.\d*")

# `first.X` / `last.X` flag a BY-group boundary: they read every BY
# variable up to and including X.
_FIRST_LAST = re.compile(r"\b(?:first|last)\.([A-Za-z_]\w*)", re.I)
_NAME = re.compile(r"[A-Za-z_]\w*")
_BY_OPTIONS = {"descending", "notsorted", "groupformat"}
# Names the step itself sets that no table holds: SET-family statement and
# data set options, and iterative DO indexes.
_STEP_LOCAL = re.compile(
    r"\b(?:end|in|nobs|point|indsname|curobs|key)\s*=\s*([A-Za-z_]\w*)",
    re.I,
)
_LOOP_WORDS = re.compile(r"\b(?:to|by|while|until)\b", re.I)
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
_AUTOMATIC = frozenset({"_N_", "_ERROR_", "_IORC_"})
# What a statement can read without writing a variable the walk tracks.
_READS = {Kind.SUBSET_IF, Kind.FILTER, Kind.IO, Kind.METHOD}
_READS |= {Kind.ELEMENT_ASSIGN, Kind.UNKNOWN}
# Block structure where only a plain statement can stand.
_MISPLACED = {Kind.ELSE, Kind.WHEN, Kind.OTHERWISE, Kind.END, Kind.SELECT}


class Origin(Protocol):
    def holds(self, column: str) -> bool:
        """An input or lookup is known to supply the column."""
        ...

    def lists_every_input(self) -> bool:
        """Every input's columns are known."""
        ...


@dataclass(frozen=True)
class Assignment:
    target: str
    logic: str
    reads: tuple[str, ...]
    guard: tuple[str, ...]
    at: int


@dataclass
class _Frame:
    """An open block. `joins` says how its certain writes reach the
    enclosing block when it closes; `chain` is the IF/ELSE chain open at
    this level: the writes every branch so far makes, and its conditions.
    """

    kind: str
    guard: tuple[str, ...]
    defined: set[str]
    joins: str = ""
    conds: tuple[str, ...] = ()
    chain: tuple[set[str], tuple[str, ...]] | None = field(default=None)


class StepBody:
    """The assignments of one DATA step and what each one reads."""

    def __init__(self, code: str) -> None:
        typed = split(code)
        self._by: list[str] = []
        self._retained: set[str] = set()
        self._local: set[str] = set()
        for st in _flat(typed):
            self._declare(st)
        self.assignments: list[Assignment] = []
        self.unclassified: list[str] = []
        self.cut_after_run = False
        self._writes: dict[str, list[Assignment]] = {}
        self._summed: set[str] = set()
        self._undominated: set[str] = set()
        self._frames = [_Frame("step", (), set())]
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

    def _declare(self, st: Statement) -> None:
        """What a statement says about names before anything runs."""
        if st.kind == Kind.DECLARE and st.word == "by":
            self._by = [
                w.upper()
                for w in _NAME.findall(st.expr)
                if w.lower() not in _BY_OPTIONS
            ]
        elif st.kind == Kind.DECLARE and st.word == "retain":
            self._retained |= {w.upper() for w in _NAME.findall(st.expr)}
        elif st.kind == Kind.READ_INPUT:
            self._local |= {w.upper() for w in _STEP_LOCAL.findall(st.expr)}
        elif st.kind == Kind.LOOP and st.target:
            self._local.add(st.target)

    def created(self, origin: Origin) -> set[str]:
        """Variables the step makes itself; see the module docstring."""
        return {
            name
            for name in dict.fromkeys(a.target for a in self.assignments)
            if not origin.holds(name)
            and (
                name in self._retained
                or name in self._summed
                or name not in self._undominated
                or origin.lists_every_input()
            )
        }

    def sources(self, a: Assignment, created: set[str]) -> tuple[str, ...]:
        """The input columns an assignment's expression draws on. A
        created variable's own previous value is never one of them."""
        found: dict[str, None] = {}
        seen: set[tuple[str, int | None]] = set()
        for r in a.reads:
            if not (r == a.target and r in created):
                self._collect(r, a.at, created, seen, found)
        return tuple(found)

    def _collect(
        self,
        name: str,
        at: int,
        created: set[str],
        seen: set[tuple[str, int | None]],
        found: dict[str, None],
    ) -> None:
        """Add the input columns a variable read at `at` stands for: itself,
        or for a created helper what it was set from and the conditions it
        was set under, transitively. A helper holds no input value to fall
        back on, so when it changes is part of what it carries. Only a
        retained value outlives its row; any other helper carries only
        the writes before the read. `seen` visits each helper once."""
        if name not in created:
            found.setdefault(name)
            return
        carried = name in self._retained or name in self._summed
        node = (name, None if carried else at)
        if node in seen:
            return
        seen.add(node)
        for a in self._writes.get(name, ()):
            if carried or a.at < at:
                for r in (*a.reads, *a.guard):
                    self._collect(r, a.at, created, seen, found)

    def _statement(self, st: Statement) -> None:
        f = self._frames[-1]
        if st.kind == Kind.IF:
            self._branch(st.then, "if", self._cond(st, f.defined))
        elif st.kind == Kind.ELSE and st.then.kind == Kind.IF:
            inner = st.then
            self._branch(inner.then, "elif", self._cond(inner, f.defined))
        elif st.kind == Kind.ELSE:
            self._branch(st.then, "else", ())
        elif st.kind == Kind.WHEN and f.kind == "select":
            joins = "if" if f.chain is None else "elif"
            self._branch(st.then, joins, self._read(st.expr, f.defined))
        elif st.kind == Kind.OTHERWISE and f.kind == "select":
            self._branch(st.then, "else", ())
        elif st.kind == Kind.END:
            self._close("%end" if st.macro else "end", st)
        else:
            f.chain = None
            if st.kind in (Kind.DO, Kind.LOOP):
                self._open(st, f.guard, set(f.defined), "", ())
            elif st.kind == Kind.SELECT:
                refs = self._read(st.expr, f.defined)
                self._frames.append(
                    _Frame("select", _union(f.guard, refs), set(f.defined))
                )
            else:
                self._simple(st, f.guard, f.defined)

    def _cond(self, st: Statement, defined: set[str]) -> tuple[str, ...]:
        """An IF condition's reads; a %IF tests macro values, not columns."""
        return () if st.macro else self._read(st.expr, defined)

    def _branch(
        self, st: Statement, joins: str, cond: tuple[str, ...]
    ) -> None:
        f = self._frames[-1]
        earlier = f.chain[1] if f.chain and joins != "if" else ()
        conds = _union(earlier, cond)
        guard = _union(f.guard, conds)
        if st.kind in (Kind.DO, Kind.LOOP):
            self._open(st, guard, set(f.defined), joins, conds)
            return
        defined = set(f.defined)
        self._simple(st, guard, defined)
        self._join(f, joins, defined, conds)

    def _open(
        self,
        st: Statement,
        guard: tuple[str, ...],
        defined: set[str],
        joins: str,
        conds: tuple[str, ...],
    ) -> None:
        if st.macro:
            kind = "%do"
        elif st.kind == Kind.DO:
            kind = "do"
        else:
            kind = "loop"
            control = self._read(_LOOP_WORDS.sub(" ", st.expr), defined)
            guard = _union(guard, control)
        self._frames.append(_Frame(kind, guard, defined, joins, conds))

    def _close(self, closer: str, st: Statement) -> None:
        """Pop the block on top if `closer` closes it; otherwise the
        statement closes nothing and is reported."""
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
        f: _Frame, joins: str, defined: set[str], conds: tuple[str, ...]
    ) -> None:
        """A write is certain after an IF/ELSE chain only if every branch,
        a final ELSE included, makes it."""
        if joins == "if":
            f.chain = (defined, conds)
        elif f.chain is None:
            return
        elif joins == "elif":
            f.chain = (f.chain[0] & defined, conds)
        else:
            f.defined |= f.chain[0] & defined
            f.chain = None

    def _simple(
        self, st: Statement, guard: tuple[str, ...], defined: set[str]
    ) -> None:
        """A statement that opens no block, under `guard`."""
        if st.kind == Kind.IF:
            cond = self._cond(st, defined)
            self._simple(st.then, _union(guard, cond), set(defined))
        elif st.kind in (Kind.ASSIGN, Kind.SUM):
            if st.target in _AUTOMATIC:
                return
            reads = self._read(st.expr, defined)
            if st.kind == Kind.SUM:
                self._summed.add(st.target)
            a = Assignment(st.target, st.logic, reads, guard, st.at)
            self.assignments.append(a)
            self._writes.setdefault(a.target, []).append(a)
            defined.add(a.target)
        elif st.kind == Kind.READ_INPUT:
            defined.clear()
        elif st.kind in _READS:
            self._read(st.expr, defined)
            if st.kind == Kind.UNKNOWN:
                self.unclassified.append(st.text.strip())
        elif st.kind in _MISPLACED:
            self.unclassified.append(st.text.strip())

    def _read(self, text: str, defined: set[str]) -> tuple[str, ...]:
        """The names an expression reads. A name read where no earlier
        write certainly replaced it may still hold its input value."""
        cleaned = _STR_LITERAL.sub(" ", text)
        cleaned = _FIRST_LAST.sub(
            lambda m: " ".join(self._by_through(m.group(1).upper())),
            cleaned,
        )
        cleaned = _FORMAT_REF.sub(" ", cleaned)
        refs = tuple(
            dict.fromkeys(
                r.upper()
                for r in patterns.BARE_IDENT.findall(cleaned)
                if r.lower() not in _NON_REF and r.upper() not in self._local
            )
        )
        self._undominated.update(r for r in refs if r not in defined)
        return refs

    def _by_through(self, name: str) -> list[str]:
        if name in self._by:
            return self._by[: self._by.index(name) + 1]
        return [name]


def _flat(typed: list[Statement]):
    for st in typed:
        while st is not None:
            yield st
            st = st.then


def _union(*parts: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(r for part in parts for r in part))
