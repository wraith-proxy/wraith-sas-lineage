"""The hash objects of a DATA step and what they hold as it runs.

Its `declare` and methods say what each is. What is in a hash is every
value ever put into it, by `dataset:`, `add`, `replace` or `ref`, so a
look-up in a later turn of the step gets it back. A key used to look up is
no source of what is found.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from sas_lineage.parser.pdv.values import (
    EMPTY,
    by,
    join,
    join_states,
    read_of,
)
from sas_lineage.translator import data_step_parse as lines
from sas_lineage.translator import hash_objects
from sas_lineage.translator.refused import Refused
from sas_lineage.translator.steps import library_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from sqlglot import exp

    from sas_lineage.parser.pdv.compile import Step
    from sas_lineage.parser.pdv.values import Value
    from sas_lineage.translator.steps import Statement

# what a method call of a hash object leaves in its statement
RETURNED = "sas_returned__"
# `h = _new_ hash(...)`, after a `declare hash h`
MAKES_ONE = re.compile(r"^(\w+)\s*=\s*_new_\s+hash\b", re.I)
# the methods that give the data variables the values the hash holds
RETRIEVING = frozenset(
    "find find_next find_prev first next last prev setcur".split()
)
# the others that are read; `definedone` and what defines apart
OTHER = frozenset("check has_next has_prev add replace ref output".split())


@dataclass
class Method:
    """A call of a method of a hash object, made by one statement.

    `data` holds the expressions of the `data:` arguments of `add`,
    `replace` and `ref`, in the order of the columns of the hash.
    """

    statement: Statement
    hash: str
    method: str
    args: str
    data: list  # the `data:` arguments of `add` and `replace`


@dataclass
class Hash:
    """A hash object of a DATA step, as its declare and definitions say.

    `args` is the text of the declare. `keys` and `data` are the arguments
    of each `definekey` and `definedata` call. `definedone` fills in
    `source`, `pairs` and `key_names`: the table the hash loads, the
    columns it holds and the ones that make its key.
    """

    name: str
    args: str
    keys: list[str] = field(default_factory=list)
    data: list[str] = field(default_factory=list)
    # filled by `done`
    source: tuple | None = None
    pairs: list = field(default_factory=list)  # (variable, column)
    key_names: list = field(default_factory=list)


class HashReader:
    """The part of the step's reader that reads hash objects.

    It reads the `declare` statements of hash objects and iterators, and
    the method calls made on them.
    """

    step: Step
    columns_of: Callable[[str, str], list[str] | None]
    _expression: Callable[[lines.Line, int, int], exp.Expression]

    # hash objects -------------------------------------------------------

    def _do_declare(self, statement: Statement, line: lines.Line) -> list:
        """Record a hash object or hash iterator declared in the step.

        An iterator walks a hash declared before it, so its hash must
        already be known.

        Args:
            statement: The statement that declares it.
            line: The statement's tokens. A `name = _new_ hash` line is read
                as the declare of that name.

        Returns:
            An empty list, since a declare has no effect on the values.

        Raises:
            Refused: If the statement is not a declare of a hash object, or
                an iterator walks a hash that is not known.
        """
        text = MAKES_ONE.sub(r"declare hash \1", line.text().strip())
        found = re.fullmatch(
            r"(?:declare|dcl)\s+(hash|hiter)\s+(\w+)\s*(?:\((.*)\))?",
            text,
            re.I | re.S,
        )
        if not found:
            raise Refused("a declare statement that is not of a hash object")
        kind, name, args = found.groups()
        if kind.lower() == "hiter":
            of = (args or "").strip().strip("'\"").lower()
            if of not in self.step.hashes:
                raise Refused("an iterator over an unknown hash object")
            self.step.iterators[name.lower()] = of
        else:
            self.step.hashes[name.lower()] = Hash(name, args or "")
        return []

    _do_dcl = _do_declare

    def _methods(
        self, statement: Statement, line: lines.Line
    ) -> tuple[lines.Line, list[Method]]:
        """Split the method calls of hash objects out of a statement.

        The calls are replaced in the line by a placeholder, so the rest of
        the statement reads as it did, and each call gives its effects
        through `_method`.

        Args:
            statement: The statement that holds `line`.
            line: The statement's tokens.

        Returns:
            The line without the calls of hash objects, and the effects of
            those calls. The line is returned as it was when it has none.
        """
        text = line.text()
        known = {*self.step.hashes, *self.step.iterators}
        masked = re.sub(
            r"'[^']*'|\"[^\"]*\"", lambda m: "_" * len(m.group()), text
        )
        effects, pieces, last = [], [], 0
        call = re.compile(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\s*(\()?")
        for found in call.finditer(masked):
            name = found.group(1).lower()
            if name not in known or found.start() < last:
                continue
            end = found.end()
            args = ""
            if found.group(3):
                depth = 1
                while end < len(masked) and depth:
                    depth += (masked[end] == "(") - (masked[end] == ")")
                    end += 1
                args = text[found.end() : end - 1]
            effects += self._method(
                statement, name, found.group(2).lower(), args
            )
            pieces += [text[last : found.start()], RETURNED]
            last = end
        if not pieces:
            return line, []
        self.step.automatic.add(RETURNED)
        pieces.append(text[last:])
        return lines.make_line_of("".join(pieces)), effects

    def _method(
        self, statement: Statement, name: str, method: str, args: str
    ) -> list[Method]:
        """Work out what one method call of a hash object does to the step.

        Args:
            statement: The statement that makes the call.
            name: The name of the hash, or of the iterator that walks it.
            method: The method called, in lower case.
            args: The text between the parentheses of the call, or empty.

        Returns:
            The calls that move values, as Method nodes. A call that defines
            a key or the data, or that only counts or removes rows, gives
            none.

        Raises:
            Refused: If the method is not one the reader knows, or the hash
                is used before its `definedone`.
        """
        of = self.step.iterators.get(name, name)
        one = self.step.hashes[of]
        if method in {"definekey", "definedata"}:
            (one.keys if method == "definekey" else one.data).append(args)
            return []
        if method == "definedone":
            self._done(one)
        elif method in {"num_items", "clear", "delete", "remove"}:
            return []
        elif method not in RETRIEVING | OTHER:
            raise Refused(f"the method {method} of a hash object")
        elif not one.pairs:
            raise Refused(f"hash {one.name} is used before definedone")
        if method in RETRIEVING:
            self.step.assigned.update(n for n, _ in one.pairs)
            self.step.found.update(n for n, _ in one.pairs)
        for named in re.findall(r"\b(?:key|data)\s*:\s*([A-Za-z_]\w*)", args):
            self.step.mention(named)
        if method in {"add", "replace", "ref", "find", "check"}:
            # with no `data:`, the row put in is of the variables themselves
            if method in {"add", "replace", "ref"} and not re.search(
                r"\bdata\s*:", args, re.I
            ):
                for name, _ in one.pairs:
                    self.step.mention(name)
            if "key:" not in args.replace(" ", ""):
                for key in one.key_names:
                    self.step.mention(key)
        data = []
        if method in {"add", "replace", "ref"} and args.strip():
            line = lines.make_line_of(args)
            for i, j in lines.parts(line.toks, 0, len(line.toks)):
                if line.toks[i].text.lower() == "data":
                    data.append(self._expression(line, i + 2, j))
        return [Method(statement, of, method, args, data)]

    def _done(self, one: Hash) -> None:
        """Work out the table a hash loads and the columns it holds.

        What the hash holds, once its definitions are complete. A hash
        given a `dataset:` holds the columns of that table it names.

        Args:
            one: The hash, whose key and data definitions are all made.

        Raises:
            Refused: If its columns are not listed, or it takes a column its
                table does not have.
        """
        said = hash_objects.HashObject(one.name, one.args)
        keys = [hash_objects.listed(a) for a in one.keys]
        data = [hash_objects.listed(a) for a in one.data or one.keys]
        if not data:
            raise Refused(f"the columns of hash {one.name} are not listed")
        if re.search(r"\bdataset\s*:", one.args, re.I):

            def columns_of(table: tuple[str | None, str]) -> list[str] | None:
                """Give the columns of a table the hash may read.

                Args:
                    table: The library, which may be None, and the name of
                        the table.

                Returns:
                    The columns, or None where they are not known.
                """
                found = self.columns_of(library_of(table[0] or ""),
                                        table[1].lower())  # fmt: skip
                return None if found is None else list(found)

            table, pairs = said.pairs(one.data or one.keys, str, columns_of)
            _, ds = said.loaded(str)
            one.source = (library_of(table[0] or ""), table[1].lower())
            renamed = {n.lower() for _, n in ds.rename}
            one.pairs = []
            given = columns_of(table) or []
            spelled = {c.lower(): c for c in given}
            for var, column in pairs:
                if given and column.lower() not in spelled:
                    if column.lower() not in renamed:
                        raise Refused(
                            f"hash {one.name} takes a column its table lacks"
                        )
                one.pairs.append(
                    (var.lower(), spelled.get(column.lower(), column))
                )
        elif any(said_.every for said_ in data):
            raise Refused(f"the columns of hash {one.name} are not listed")
        else:
            one.pairs = [
                (n.lower(), None) for said_ in data for n in said_.names
            ]
        if any(k.every for k in keys):
            one.key_names = [v for v, _ in one.pairs]
        else:
            one.key_names = [n.lower() for k in keys for n in k.names]


class HashRun:
    """The part of a run of the step that works hash objects.

    It gives the values of a hash to the variables that retrieve them, and
    keeps the values that are put into it.
    """

    step: Step
    hashed: dict
    content: dict
    grown: int
    write: Callable[..., None]
    value: Callable[[exp.Expression, dict[str, Value]], Value]
    chosen: Callable[[Value], Value]

    def do_method(
        self, node: Method, state: dict[str, Value]
    ) -> dict[str, Value]:
        """Run one method call of a hash object over the step's values.

        A `definedone` reads the table the hash loads. A method that
        retrieves joins what the hash holds into the variables. `add`,
        `replace` and `ref` put in the `data:` values, or the variables
        themselves, and `output` writes the hash to its table.

        Args:
            node: The method call.
            state: What each variable of the step holds at the call.

        Returns:
            The state after the call.

        Raises:
            Refused: If there are fewer `data:` arguments than columns, or
                the hash output names a table not named outright.
        """
        one = self.step.hashes[node.hash]
        if node.method == "definedone" and one.source:
            for name, column in one.pairs:
                read = read_of((*one.source, column))
                self.hold(node, name, read)
        elif node.method in RETRIEVING:
            held = self.content[node.hash]
            for name, _ in one.pairs:
                new = join(state.get(name, EMPTY), held.get(name, EMPTY))
                self.write(state, name, new, node.statement)
        elif node.method in {"add", "replace", "ref"}:
            for k, (name, _) in enumerate(one.pairs):
                if node.data:
                    if k >= len(node.data):
                        raise Refused("data: arguments short of the columns")
                    new = self.value(node.data[k], state)
                else:
                    new = state.get(name, EMPTY)
                self.hold(node, name, new._replace(copy=bool(new.copy)))
        elif node.method == "output":
            self.hash_output(node, one)
        return state

    def hold(self, node: Method, name: str, value: Value) -> None:
        """Keep a value that a method call puts into the hash.

        The hash holds every value ever put into it under a column, so the
        value is joined with what it already holds.

        Args:
            node: The method call that puts the value in.
            name: The column of the hash it goes into.
            value: The value, as the variable or the `data:` argument holds
                it.
        """
        held = self.content[node.hash]
        value = self.chosen(by(value, node.statement))
        old = held.get(name, EMPTY)
        held[name] = join(old, value)
        if held[name] != old:
            self.grown += 1

    def hash_output(self, node: Method, one: Hash) -> None:
        """Write the rows of a hash to the table named by its `output` call.

        Args:
            node: The `output` call.
            one: The hash that is output.

        Raises:
            Refused: If the table is not named outright.
        """
        text = hash_objects.output_name(node.args)
        if text is None:
            raise Refused("a hash output to a table not named outright")
        (library, name), ds = hash_objects.data_set(text, str)
        table = (library or "work").lower(), name.lower()
        row: dict = {}
        for var, _ in one.pairs:
            for new in ds.columns_after((var,)):
                value = self.content[node.hash].get(var, EMPTY)
                written = self.step.names.get(var, var)
                out: dict = {}
                self.write(out, new, value, node.statement)
                row[written if new == var else new] = out[new]
        self.hashed[table] = join_states(self.hashed.get(table), row)
