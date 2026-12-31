"""A step's statements with each array element written as its variable.

Where the code settles which elements a statement touches, the array's
name is replaced by their names, a loop over constant bounds being
written out once for each turn. An element the code does not settle is
taken out of what the statement reads, and its array named in `unread`.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import replace

from sas_lineage.parser.extractors.data_step_statements import (
    Kind,
    Statement,
)
from sas_lineage.translator.data_step_parse import make_line_of, parse_array
from sas_lineage.translator.refused import Refused

_DECLARED = re.compile(r"\barray\s+([A-Za-z_]\w*)", re.I)
# A character length and initial values say nothing of the members.
_TEXT_LENGTH = re.compile(r"\$\s*\d*")
_TEMPORARY = re.compile(r"\b_temporary_\b", re.I)
_INITIAL = re.compile(r"(?<=[\w\]})*])\s+\([^()]*\)\s*$")
_SUBSCRIPT = r"\s*(?:\{([^{}]*)\}|\[([^][]*)\]|\(((?:[^()]|\([^()]*\))*)\))"
_CONSTANT = re.compile(r"\s*\d+(?:\s*[-+]\s*\d+)*\s*")
_BOUNDS = re.compile(r"\s*(.+?)\s+to\s+(.+?)(?:\s+by\s+(.+?))?\s*", re.I)

Arrays = dict[str, list[str] | None]


def declared(st: Statement, as_read: Callable[[str], str]) -> Arrays:
    """The array a statement declares.

    None stands for members not listed, and an empty list for a
    `_temporary_` array, whose elements are no columns.

    Args:
        st: The statement to read.
        as_read: Turns the statement's text into the text as it is read.

    Returns:
        The array name, mapped to its members, or nothing when the
        statement declares no array.
    """
    text = as_read(st.text)
    found = _DECLARED.search(text)
    if st.kind != Kind.DECLARE or st.word != "array" or not found:
        return {}
    if _TEMPORARY.search(text):
        return {found[1].upper(): []}
    text = _INITIAL.sub("", _TEXT_LENGTH.sub(" ", text[found.start() :]))
    try:
        array = parse_array(make_line_of(text))
    except Refused:
        return {found[1].upper(): None}
    return {array.name.upper(): [m.upper() for m in array.members]}


def settle(typed: list[Statement], arrays: Arrays) -> list[Statement]:
    """Name the array elements that the statements touch.

    Args:
        typed: The statements of the step, with their kinds known.
        arrays: The arrays declared in the step, with their members.

    Returns:
        The statements with the elements named, or `typed` itself when
        there are no arrays.
    """
    return _Settler(arrays).statements(typed, {}) if arrays else typed


class _Settler:
    """Writes each array element as its variable, turn by turn.

    Holds the arrays of one step and the patterns that find their use.
    """

    def __init__(self, arrays: Arrays) -> None:
        """Compile the patterns that find the arrays in the code.

        Args:
            arrays: The arrays declared in the step, with their members.
        """
        self.arrays = arrays
        names = "|".join(map(re.escape, arrays))
        self._element = re.compile(
            rf"(?<![\w.])({names})\b(?:{_SUBSCRIPT})?", re.I
        )
        self._dim = re.compile(
            rf"\b([hl]bound|dim)\s*\(\s*({names})\s*\)", re.I
        )
        self._target = re.compile(
            rf"\s*({names}){_SUBSCRIPT}\s*=(.*)", re.I | re.S
        )

    def statements(
        self, typed: list[Statement], values: dict[str, int]
    ) -> list[Statement]:
        """Name the elements in a run of statements, unrolling constant loops.

        Args:
            typed: The statements to name.
            values: The loop indexes known so far, with their values.

        Returns:
            The statements, with each loop over constant bounds written out
            once for each turn.
        """
        out: list[Statement] = []
        i = 0
        while i < len(typed):
            st = typed[i]
            end = self._end_of(typed, i) if st.kind == Kind.LOOP else None
            turns = self._turns(st, typed[i + 1 : end]) if end else None
            if turns is None:
                out.append(self.statement(st, values))
                i += 1
                continue
            out.append(replace(st, kind=Kind.DO, target="", expr=""))
            written: dict[str, int | None] = {}
            jumps = any(
                s.word in ("continue", "leave")
                or (
                    s.then is not None and s.then.word in ("continue", "leave")
                )
                for s in typed[i + 1 : end]
            )
            for k in turns:
                inner = {**values, st.target: k}
                turn = self.statements(typed[i + 1 : end], inner)
                out += [
                    self._after(s, at, written) for at, s in enumerate(turn)
                ]
                _note_setters(turn, written, jumps)
            out.append(typed[end])
            i = end + 1
        return out

    def _after(
        self, st: Statement, at: int, written: dict[str, int | None]
    ) -> Statement:
        """Give a turn the elements that an earlier turn set.

        A turn that reads an element an earlier turn set takes what that
        turn gave it. The turns stand at one place in the code, so that
        order is followed only where the element was set by a plain
        statement that stands before this one: else which value it is
        stays unsettled.

        Args:
            st: The statement of the turn.
            at: Its place in the turn.
            written: Where each element was last set, by earlier turns.

        Returns:
            The statement, with the elements it reads left unsettled where
            their value is not known.
        """
        if st.then is not None:
            return replace(st, then=self._after(st.then, at, written))
        read = {w.upper() for w in re.findall(r"\w+", st.expr)}
        earlier = {
            name
            for name in read & (written.keys() - set(st.targets))
            if written[name] is None or written[name] >= at
        }
        if not st.targets or not earlier:
            return st
        names = [
            name
            for name, members in self.arrays.items()
            if earlier & set(members or ())
        ]
        return replace(st, unsettled=", ".join(names))

    def statement(self, st: Statement, values: dict[str, int]) -> Statement:
        """Name the elements in one statement and the ones after it.

        Args:
            st: The statement, with any statement chained after it.
            values: The loop indexes known, with their values.

        Returns:
            The statement with its elements named.
        """
        then = st.then and self.statement(st.then, values)
        if st.kind == Kind.ELEMENT_ASSIGN:
            return self._assigned(st, values)
        if st.kind == Kind.DECLARE:
            return st
        expr, unread = self._reads(st.expr, values)
        st = replace(st, expr=expr, then=then, unread=unread)
        name = st.target.upper() if st.target else ""
        if st.kind in (Kind.ASSIGN, Kind.SUM) and name in self.arrays:
            # `v = x`, as in `do over v`, writes an element of V
            return self._written(st, name, None)
        return st

    def _assigned(self, st: Statement, values: dict[str, int]) -> Statement:
        """Name the element that an assignment writes, and what it reads.

        Args:
            st: The assignment statement.
            values: The loop indexes known, with their values.

        Returns:
            The statement, as an assignment to the element it writes.
        """
        found = self._target.match(st.expr)
        if not found:
            expr, unread = self._reads(st.expr, values)
            return replace(st, expr=expr, unread=unread)
        name = found[1].upper()
        expr, unread = self._reads(found[5], values)
        start = len(st.text) - len(found[5])
        st = replace(
            st,
            kind=Kind.ASSIGN,
            expr=expr,
            logic=st.text[start:].strip(),
            unread=unread,
        )
        return self._written(
            st, name, self._picked(found, self.arrays[name], values)
        )

    def _written(
        self, st: Statement, name: str, picked: list[str] | None
    ) -> Statement:
        """Record the write of an element, or of an array not known.

        Args:
            st: The statement that writes.
            name: The name of the array written.
            picked: The element written, or None when it is not known.

        Returns:
            The statement, with its targets set to the element written.
        """
        members = self.arrays[name]
        if not members:
            # No variable to name: the statement makes no column.
            return replace(
                st,
                kind=Kind.CONTROL,
                unnamed=name if members is None else "",
            )
        return replace(
            st,
            targets=tuple(picked or members),
            unsettled="" if picked else name,
        )

    def _picked(
        self,
        found: re.Match[str],
        members: list[str] | None,
        values: dict[str, int],
    ) -> list[str] | None:
        """Find the one element a subscript names.

        Args:
            found: The match of the assignment, with its subscript.
            members: The members of the array, or None if not listed.
            values: The loop indexes known, with their values.

        Returns:
            The element as a one-item list, or None when the subscript does
            not settle which element it is.
        """
        index = next(g for g in found.groups()[1:4] if g is not None)
        at = _value(index, values)
        if members is None or at is None or not 0 < at <= len(members):
            return None
        return [members[at - 1]]

    def _reads(
        self, text: str, values: dict[str, int]
    ) -> tuple[str, tuple[str, ...]]:
        """Name the elements in text that it reads.

        Args:
            text: The text to name the elements in.
            values: The loop indexes known, with their values.

        Returns:
            The text with its elements named, and the arrays of those that
            could not be.
        """
        lost: dict[str, None] = {}

        def size(m: re.Match[str]) -> str:
            """The bound or size of an array, as a number.

            Args:
                m: The match of the bound or dimension function.

            Returns:
                The number, or a blank when the array has no members.
            """
            members = self.arrays[m[2].upper()]
            if not members:
                return " "
            return "1" if m[1].lower() == "lbound" else str(len(members))

        def named(m: re.Match[str]) -> str:
            """The element that an array reference names.

            Args:
                m: The match of the array reference, with its subscript.

            Returns:
                The element's name, all the members, or a blank when the
                element is not known.
            """
            members = self.arrays[m[1].upper()]
            index = next((g for g in m.groups()[1:] if g is not None), "*")
            if members == []:
                return " "
            if members is not None and index.strip() == "*":
                return " " + " , ".join(members) + " "
            at = _value(index, values)
            if members is None or at is None or not 0 < at <= len(members):
                lost[m[1].upper()] = None
                return " "
            return f" {members[at - 1]} "

        read = self._element.sub(named, self._dim.sub(size, text))
        return read, tuple(lost)

    def _turns(self, st: Statement, body: list[Statement]) -> range | None:
        """The values of a loop's index, where they are constants.

        The loop is written out only where an array is read by its index.

        Args:
            st: The loop statement.
            body: The statements inside the loop.

        Returns:
            The values the index takes, or None when the loop is not written
            out turn by turn.
        """
        found = st.target and _BOUNDS.fullmatch(self._reads(st.expr, {})[0])
        if not found or st.macro:
            return None
        first, last, by = (_value(g or "1", {}) for g in found.groups())
        if first is None or last is None or not by or last - first > 1000:
            return None
        by_index = re.compile(rf"\b{st.target}\b", re.I)
        uses = False
        for s in body:
            while s is not None:
                if s.word in ("leave", "continue") or s.target == st.target:
                    return None
                uses = uses or any(
                    by_index.search(g)
                    for m in self._element.finditer(s.text)
                    for g in m.groups()[1:]
                    if g
                )
                s = s.then
        return range(first, last + 1, by) if uses else None

    def _end_of(self, typed: list[Statement], start: int) -> int | None:
        """Find the END that closes the block opened at a statement.

        Args:
            typed: The statements of the step.
            start: The place of the statement that opens the block.

        Returns:
            The place of the closing END, or None when the block is not
            closed in the statements.
        """
        depth = 0
        for i in range(start, len(typed)):
            st = typed[i]
            if st.kind in (Kind.RUN, Kind.STEP) and i:
                return None
            while st.then is not None:
                st = st.then
            if st.macro:
                continue
            if st.kind in (Kind.DO, Kind.LOOP, Kind.SELECT):
                depth += 1
            elif st.kind == Kind.END:
                depth -= 1
                if not depth:
                    return i
        return None


def _note_setters(
    turn: list[Statement], written: dict[str, int | None], jumps: bool
) -> None:
    """Record where one turn sets each element.

    Each element is recorded at the place of the statement, or as None
    where it may not run.

    Args:
        turn: The statements of the turn.
        written: Where each element was last set; updated in place.
        jumps: Whether the turn may leave or continue its loop early.
    """
    depth = 0
    for at, st in enumerate(turn):
        plain = not (jumps or depth or st.then)
        depth += st.kind in (Kind.DO, Kind.LOOP, Kind.SELECT)
        depth -= st.kind == Kind.END
        one: Statement | None = st
        while one is not None:
            for name in one.targets:
                old = written.get(name, -1)
                held = None if old is None or not plain else max(old, at)
                written[name] = held
            one = one.then


def _value(text: str, values: dict[str, int]) -> int | None:
    """The value of an index expression, where it is a constant.

    Args:
        text: The expression, such as `3` or `i + 1`.
        values: The loop indexes known, with their values.

    Returns:
        The value of the expression, or None when it is not a constant.
    """
    text = re.sub(
        r"[A-Za-z_]\w*",
        lambda m: str(values.get(m[0].upper(), m[0])),
        text,
    )
    if not _CONSTANT.fullmatch(text):
        return None
    terms = re.findall(r"[-+]?\d+", re.sub(r"\s", "", text))
    return sum(map(int, terms))


def unsettled(typed: list[Statement]) -> list[tuple[str, str]]:
    """List the elements that are not known, with the statement that has them.

    Args:
        typed: The statements of the step, with any chained after them.

    Returns:
        Each pair of the arrays not settled and the statement as written,
        once each.
    """
    found = []
    for st in typed:
        while st is not None:
            arrays = dict.fromkeys([*st.unread, st.unsettled, st.unnamed])
            arrays.pop("", None)
            if arrays:
                found.append((", ".join(arrays), st.text.strip()))
            st = st.then
    return list(dict.fromkeys(found))
