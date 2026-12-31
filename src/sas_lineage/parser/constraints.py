"""`not null` and primary key constraints, as SAS statements state them.

A `ConstraintReader` takes one program's statements in order, from PROC
SQL (`create table`, `alter table`) and PROC DATASETS (`ic create`, `ic
delete`), and holds what each table is left with: a later statement wins,
and a table made again has lost its constraints. `apply` puts what every
program declared on the columns. A unique constraint or an index is no
primary key and is not read.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from typing import NamedTuple

from sas_lineage.ids import column_id
from sas_lineage.parser.assembly import Assembly
from sas_lineage.parser.sql_tokeniser import blank_comments, split_top_level

_QUOTE = r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\""
_QUOTED = re.compile(_QUOTE)
_KIND = r"\b(not\s+null|primary\s+key)\b"
_NAMED = r"(?:\bconstraint\s+(\w+)\s+)?"
_OF_TABLE = re.compile(rf"\s*{_NAMED}{_KIND}\s*\(([^)]*)\)", re.I)
_OF_COLUMN = re.compile(rf"{_NAMED}{_KIND}", re.I)
_WITHIN = re.compile(rf"({_QUOTE})|\s*{_NAMED}{_KIND}", re.I)
_IC = re.compile(
    rf"(?:ic|integrity\s+constraint)\s+create\s+(?:(\w+)\s*=\s*)?{_KIND}\s*\(([^)]*)\)",
    re.I,
)
# No column definition starts so: these state a constraint we do not read.
_OTHER_CONSTRAINTS = frozenset(
    ("constraint", "primary", "not", "unique", "check", "foreign", "distinct")
)
_REF = r"((?:[\w&]+\.+)?[\w&]+)"
_TABLE = re.compile(
    rf"(create\s+(?:table|view)|alter\s+table)\s+{_REF}\s*(.*)$", re.I | re.S
)
_OUT = re.compile(rf"\bout\s*=\s*{_REF}", re.I)


class Constraint(NamedTuple):
    """A `not null` or primary key constraint, as one statement states it.

    Attributes:
        name: The constraint's name in lower case, or None when none is
            given.
        kind: "key" for a primary key, "required" for a `not null`.
        columns: The column names in lower case, in the order stated.
    """

    name: str | None  # None where the program gives none
    kind: str  # "key" or "required"
    columns: tuple[str, ...]  # lower case, in the order stated


@dataclass(frozen=True)
class Declared:
    """What one program leaves declared on one table.

    Attributes:
        table_id: The metadata object ID of the table.
        required: The columns left with a not-null constraint, in lower case.
        key: The columns of the primary key, in order.
    """

    table_id: str
    required: frozenset[str]
    key: tuple[str, ...]  # empty when no primary key is left
    # The program makes the table anew, so what another one declared is gone
    # if this one runs after it.
    made: bool = False
    job: str = ""  # one job may be read by two readers, each its own part


# A table as written, such as `mart.fare`, to its id; None when the name
# cannot be told.
TableOf = Callable[[str], str | None]


def _constraint(name: str | None, kind: str, columns: str) -> Constraint:
    """Build a constraint from the parts of its statement.

    Args:
        name: The constraint's name, or None when none is given.
        kind: The words naming the kind, such as `primary key`.
        columns: The column names, as written in a comma list.

    Returns:
        The constraint, with its name and column names in lower case.
    """
    return Constraint(
        name and name.lower(),
        "key" if kind.lower().startswith("primary") else "required",
        tuple(re.findall(r"\w+", columns.lower())),
    )


def _definitions(text: str) -> Iterable[Constraint]:
    """The constraints that the entries of a list declare.

    An entry is a table constraint, or a column definition whose words may
    name a `not null` or a primary key.

    Args:
        text: The comma list of `create table (...)`, or of an
            `alter table ... add`.

    Yields:
        Each constraint that an entry declares.
    """
    for part in split_top_level(text):
        if found := _OF_TABLE.match(part):
            yield _constraint(*found.groups())
            continue
        words = _QUOTED.sub("''", part)
        while words != (words := re.sub(r"\([^()]*\)", " ", words)):
            pass
        column = words.split()
        if len(column) < 2 or column[0].lower() in _OTHER_CONSTRAINTS:
            continue
        for name, kind in _OF_COLUMN.findall(words):
            yield _constraint(name, kind, column[0])


def _column_list(rest: str) -> str:
    """The column list in the brackets after the name of a new table.

    Brackets that a query follows hold options such as compress=, so they
    give "".

    Args:
        rest: The text after the table's name.

    Returns:
        The text inside the brackets, or "" when there is no column list.
    """
    if not rest.startswith("("):
        return ""
    plain = _QUOTED.sub(lambda m: "x" * len(m[0]), rest)
    depth = 0
    for at, char in enumerate(plain):
        depth += (char == "(") - (char == ")")
        if depth == 0:
            return "" if plain[at + 1 :].strip() else rest[1:at]
    return ""


def may_constrain(statement: str) -> bool:
    """Whether a statement can declare a constraint at all.

    A statement with no `not null` or `primary key` in its text declares
    none, so it need not be read.

    Args:
        statement: The statement to check.

    Returns:
        True when the text holds a `not null` or `primary key`.
    """
    return bool(re.search(_KIND, statement, re.I))


def without_constraints(definition: str) -> str:
    """One entry of a list without its `not null` and `primary key`.

    A table constraint of either kind is removed whole. Any other words of
    a column definition are kept.

    Args:
        definition: One entry of the list, as written.

    Returns:
        The entry without the constraints, or "" when the entry is a table
        constraint of one of those kinds.
    """
    if _OF_TABLE.match(definition):
        return ""
    return _WITHIN.sub(lambda m: m.group(1) or "", definition).strip()


def only_constrains(statement: str) -> bool:
    """Whether an `alter table` only adds or drops such constraints.

    Such a statement changes no column.

    Args:
        statement: The statement to check.

    Returns:
        True when the statement adds or drops only `not null` or primary key
        constraints.
    """
    text = blank_comments(statement, statement_start=True)
    found = re.match(
        rf"\s*alter\s+table\s+{_REF}\s+(add|drop)\s+(.*?);?\s*$",
        text,
        re.I | re.S,
    )
    if not found:
        return False
    parts = split_top_level(found.group(3))
    if re.search(r"\b(add|drop|modify)\b", found.group(3), re.I):
        return False
    if found.group(2).lower() == "add":
        return bool(parts) and all(_OF_TABLE.match(p) for p in parts)
    return bool(re.match(r"(constraint|primary\s+key)\b", parts[0], re.I))


class ConstraintReader:
    """Holds the constraints that each table is left with.

    One program's statements are taken in order with ``read``, and
    ``declared`` gives what they leave. A macro is kept as text and read
    again where it is called.
    """

    def __init__(self) -> None:
        """Start a program with no constraints declared.

        Nothing is open yet: no PROC, DATA step, macro or `%do` block.
        """
        self._tables: dict[str, list[Constraint]] = {}
        self._in = ""  # "sql", "data", "datasets" or another proc
        self._library = "work"
        self._modified: str | None = None
        # What a DATA step's tables had, for a `modify` to give back.
        self._remade: dict[str, list[Constraint]] = {}
        self._made: set[str] = set()
        self._first_made: set[str] = set()  # by the open DATA step
        self._macros: dict[str, list[str]] = {}
        self._defining: list[str] = []  # the open `%macro`s
        self._blocks = 0  # open `%do`s

    def read(
        self, statement: str, table: TableOf, *, sure: bool = True
    ) -> None:
        """Take the next statement of the program.

        One that is not sure to run (under `%if` or `%do`, or in a macro
        that is not called) states nothing, though it can still take a
        constraint away.

        Args:
            statement: The statement's text, as written.
            table: Resolves a table as written to its id.
            sure: False where the statement may not run.
        """
        text = blank_comments(statement, statement_start=True)
        text = text.strip().rstrip(";").strip()
        words = text.lower().split()
        if not words:
            return
        if found := re.match(r"%macro\s+(\w+)", text, re.I):
            self._defining.append(found[1].lower())
            self._macros[self._defining[-1]] = []
            return
        if self._defining:
            if words[0].startswith("%mend"):
                self._defining.pop()
            else:
                self._macros[self._defining[-1]].append(text)
            return
        if conditional := re.match(r"%(?:if|else)\b", text, re.I):
            then = re.search(r"%(?:then|else)\b\s*", text, re.I)
            text = text[then.end() :] if then else ""
            words = text.lower().split()
            if not words:
                return
        if words[0].startswith(("%do", "%end")):
            opens = words[0].startswith("%do")
            self._blocks = max(self._blocks + (1 if opens else -1), 0)
            return
        sure = sure and not conditional and not self._blocks
        if call := re.match(r"%(\w+)", text):
            # Taken out while it runs, so it cannot call itself for ever.
            name = call[1].lower()
            if (body := self._macros.pop(name, None)) is not None:
                for inner in body:
                    self.read(inner, table, sure=sure)
                self._macros[name] = body
            return
        if sure:
            self._apply(text, words, table)
            return
        before = {i: list(held) for i, held in self._tables.items()}
        self._apply(text, words, table)
        self._tables = {
            i: [c for c in held if c in self._tables.get(i, [])]
            for i, held in before.items()
        }

    def _apply(self, text: str, words: list[str], table: TableOf) -> None:
        """Apply one statement to the block that is open, if any.

        A `modify` in a DATA step gives back what the table had before the
        step remade it. A table that another procedure writes is remade.

        Args:
            text: The statement's text, without comments.
            words: The statement's lower case words.
            table: Resolves a table as written to its id.
        """
        if words[0] == "proc":
            self._proc(text, words)
        elif words[0] == "data" and not re.match(r"data\s*=", text, re.I):
            self._data(text, table)
            return
        elif words[0] == "quit" or words[0] == "run" and self._in == "data":
            self._in = ""
            return
        if self._in == "sql":
            self._sql(text, table)
        elif self._in == "datasets":
            self._datasets(text, words[0], table)
        elif self._in == "data":
            if words[0] == "modify" and len(words) > 1:
                ident = table(words[1].split("(")[0])
                if ident in self._remade:
                    self._tables[ident] = self._remade[ident]
                self._made -= self._first_made & {ident}
        elif self._in and (found := _OUT.search(_QUOTED.sub("''", text))):
            self._make(table(found.group(1)))

    def _make(self, ident: str | None) -> None:
        """Forget the constraints of a table that a program makes anew.

        Args:
            ident: The id of the table, or None when its name cannot be told.
        """
        self._tables.pop(ident, None)
        if ident:
            self._made.add(ident)

    def _proc(self, text: str, words: list[str]) -> None:
        """Open the PROC that a statement starts.

        A PROC DATASETS takes its `lib=` option as the library of the
        statements that follow, or else the work library.

        Args:
            text: The statement's text, without comments.
            words: The statement's lower case words.
        """
        self._in = words[1] if len(words) > 1 else "other"
        self._modified = None
        if self._in == "datasets":
            option = re.search(r"\blib(?:rary)?\s*=\s*([\w&]+)", text, re.I)
            self._library = option.group(1) if option else "work"

    def _data(self, text: str, table: TableOf) -> None:
        """Open a DATA step, and mark the tables that it makes anew.

        What the tables had is kept, so that a later `modify` in the step
        can give it back.

        Args:
            text: The statement's text, without comments.
            table: Resolves a table as written to its id.
        """
        self._in = "data"
        names = _QUOTED.sub(" ", text)
        while names != (names := re.sub(r"\([^()]*\)", " ", names)):
            pass
        self._remade = {}
        made = set(self._made)
        for ref in names.split("/")[0].split()[1:]:
            ident = table(ref)
            if ident in self._tables:
                self._remade[ident] = self._tables[ident]
            self._make(ident)
        self._first_made = self._made - made

    def _sql(self, text: str, table: TableOf) -> None:
        """Take a statement of PROC SQL that declares or drops constraints.

        A `create` makes its table anew, and its column list declares the
        constraints of the table. An `alter table` adds, drops or modifies
        them.

        Args:
            text: The statement's text, without comments.
            table: Resolves a table as written to its id.
        """
        if found := re.match(r"drop\s+(?:table|view)\s+(.*)$", text, re.I):
            for ref in found.group(1).split(","):
                self._tables.pop(table(ref.strip()), None)
            return
        if not (found := _TABLE.match(text)):
            return
        what, ref, rest = found.groups()
        if not (ident := table(ref)):
            return
        if what.lower().startswith("create"):
            self._make(ident)
            for new in _definitions(_column_list(rest)):
                self._add(ident, new)
        elif clause := re.match(
            r"(add|drop|modify)\s+(.*)$", rest, re.I | re.S
        ):
            word, body = clause.groups()
            if word.lower() != "drop":
                for new in _definitions(body):
                    self._add(ident, new)
            elif re.match(r"primary\s+key\b", body, re.I):
                self._delete(ident, lambda c: c.kind == "key")
            elif named := re.match(r"constraint\s+(.*)$", body, re.I | re.S):
                for name in re.findall(r"\w+", named.group(1)):
                    self._delete_named(ident, name.lower())

    def _datasets(self, text: str, word: str, table: TableOf) -> None:
        """Take a statement of PROC DATASETS that changes constraints.

        `modify` picks the table that the `ic` statements after it change,
        `change` moves a table's constraints to its new name, and `rename`
        renames the columns that they name.

        Args:
            text: The statement's text, without comments.
            word: The statement's first lower case word.
            table: Resolves a table as written to its id.
        """
        if word == "modify":
            name = re.match(r"modify\s+([\w&]+)", text, re.I)
            self._modified = name and table(f"{self._library}.{name[1]}")
            return
        if word == "change":
            for pair in re.findall(r"(\w+)\s*=\s*(\w+)", text):
                old, new = (table(f"{self._library}.{name}") for name in pair)
                held = self._tables.pop(old, [])
                self._make(new)
                if new:
                    self._tables[new] = held
            return
        if not (ident := self._modified):
            return
        if found := _IC.match(text):
            self._add(ident, _constraint(*found.groups()))
        elif found := re.match(r"ic\s+delete\s+(.*)$", text, re.I | re.S):
            for name in re.findall(r"\w+", found.group(1).lower()):
                self._delete_named(ident, name)
        elif word == "rename":
            new = {
                a.lower(): b.lower()
                for a, b in re.findall(r"(\w+)\s*=\s*(\w+)", text)
            }
            self._tables[ident] = [
                c._replace(columns=tuple(new.get(n, n) for n in c.columns))
                for c in self._tables.get(ident, [])
            ]

    def _add(self, ident: str, new: Constraint) -> None:
        """Add a constraint to a table, replacing its key if it has one.

        A table has one primary key, so a new key takes the place of the old.

        Args:
            ident: Id of the table.
            new: The constraint to add.
        """
        if new.kind == "key":
            self._delete(ident, lambda c: c.kind == "key")
        self._tables.setdefault(ident, []).append(new)

    def _delete(self, ident: str, gone: Callable[[Constraint], bool]) -> None:
        """Remove the constraints of a table that a test marks as gone.

        Args:
            ident: Id of the table.
            gone: Returns True for a constraint to remove.
        """
        self._tables[ident] = [
            c for c in self._tables.get(ident, []) if not gone(c)
        ]

    def _delete_named(self, ident: str, name: str) -> None:
        """Remove the constraints of a table that a name drops.

        Args:
            ident: Id of the table.
            name: Name of the constraint, or `_all_` for every one.
        """
        # SAS names the unnamed `_PK0001_` and `_NM0001_`. Which `not null`
        # such a number means is not known, so every unnamed one goes.
        made = re.fullmatch(r"_(pk|nm)\d+_", name)
        kind = made and {"pk": "key", "nm": "required"}[made[1]]
        self._delete(
            ident,
            lambda c: (
                name in ("_all_", c.name)
                or (c.name is None and c.kind == kind)
            ),
        )

    def declared(self) -> list[Declared]:
        """List what the programs declare on each table they touch.

        Returns:
            One entry for each table with a key, a `not null` or a table
            that a program makes anew.
        """
        found = []
        for ident in dict.fromkeys([*self._tables, *sorted(self._made)]):
            held = self._tables.get(ident, [])
            key = next((c.columns for c in held if c.kind == "key"), ())
            required = {
                n for c in held if c.kind == "required" for n in c.columns
            }
            made = ident in self._made
            if key or required or made:
                found.append(Declared(ident, frozenset(required), key, made))
        return found


def apply(assembly: Assembly, declared: Iterable[Declared]) -> None:
    """Put the constraints that the programs declare on the columns.

    A `not null` or a key of a program holds, but where several make the
    table anew each of them has to state it. A key column is also not null.
    Where programs state different keys for a table, none is stated, and a
    key naming a column that is not known gets no positions.

    Args:
        assembly: Holds the columns, and takes the changed ones.
        declared: What each program states of each table.
    """
    columns = assembly.columns
    keys: dict[str, set[tuple[str, ...]]] = {}
    declared = list(declared)
    makers: dict[str, set[str]] = {}
    said: dict[tuple[str, str], set[str]] = {}
    keyed: set[tuple[str, str]] = set()
    for one in declared:
        if one.made:
            makers.setdefault(one.table_id, set()).add(one.job)
        names = said.setdefault((one.table_id, one.job), set())
        names |= one.required | set(one.key)
        if one.key:
            keyed.add((one.table_id, one.job))
    for one in declared:
        jobs = makers.get(one.table_id, set())
        others = {(one.table_id, j) for j in jobs} if one.job in jobs else ()
        for name in one.required:
            if all(name in said[other] for other in others):
                _require(assembly, column_id(one.table_id, name))
        if one.key and all(other in keyed for other in others):
            keys.setdefault(one.table_id, set()).add(one.key)
    for table_id, stated in keys.items():
        if len(stated) > 1:
            continue
        ids = [column_id(table_id, name) for name in next(iter(stated))]
        for ident in ids:
            _require(assembly, ident)
        if all(ident in columns for ident in ids):
            for position, ident in enumerate(ids, 1):
                assembly.replace_column(
                    replace(columns[ident], primary_key_position=position)
                )


def _require(assembly: Assembly, ident: str) -> None:
    """Make a column not null, where it is known.

    Args:
        assembly: Holds the columns.
        ident: Id of the column.
    """
    if ident in assembly.columns:
        assembly.replace_column(
            replace(assembly.columns[ident], nullable=False)
        )
