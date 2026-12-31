"""A DATA step's statements as items, in the order they are written.

This reads what SAS says and decides nothing about SQL; `data_step_sql` runs
the items. A statement or option that is not read raises `Refused`, naming
it, so the step becomes a Stub and nothing is dropped.

To teach it a statement, add its first word to `PARSERS`: a function from a
`Reader` and the statement's `Line` to an item. `data_step_sql.HANDLERS` says
what an item does.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field, is_dataclass

import sqlglot
from sqlglot import exp

from sas_lineage.parser.extractors.var_lists import expand_ranges
from sas_lineage.secrets import cut
from sas_lineage.translator import column_text, hash_objects, sas_sql_text
from sas_lineage.translator.dataset_options import (
    DataSet,
)
from sas_lineage.translator.dataset_options import (
    parse as read_data_set,
)
from sas_lineage.translator.refused import (
    Refused,
    for_columns,
    for_lineage,
    only_columns,
    refuse,
)
from sas_lineage.translator.sas_sql_text import LITERALS_READ, SPECIAL_LISTS
from sas_lineage.translator.statements import is_global
from sas_lineage.translator.steps import Statement
from sas_lineage.translator.tokens import Tok, lex

NAME = re.compile(r"[A-Za-z_]\w*")
LOOP_LIMIT = 100
BRACKETS = {"LCURLY": "[", "RCURLY": "]"}
OPENING = {"LPAREN", "LCURLY", "LBRACK"}
CLOSING = {"RPAREN", "RCURLY", "RBRACK"}
NOT_YET = {
    "modify": "the modify statement, which changes a table in place",
    "stop": "the stop statement",
    "return": "the return statement",
    "select": "the select statement",
    "when": "the when statement",
    "otherwise": "the otherwise statement",
    "attrib": "the attrib statement",
    "file": "the file statement",
    "link": "the link statement",
    "goto": "the goto statement",
}
SET_OPTIONS = {
    "point": "the set option point=, which reads rows by number",
    "end": "the set option end=",
    "key": "the set option key=",
    "indsname": "the set option indsname=",
    "open": "the set option open=",
}


@dataclass(frozen=True)
class Name:
    """A table as written: `library` and `name` lower case."""

    library: str
    name: str
    written: str


@dataclass
class Target:
    """A table as written in a `data` or `set` statement, and its options."""

    table: Name
    data: DataSet


@dataclass
class Set:
    """A SET statement that reads one or more source tables."""

    sources: list[Target]
    nobs: str | None = None
    typed: bool = False  # the rows of `datalines`, texts cut as SAS does
    end: str | None = None
    indsname: str | None = None
    statement: Statement | None = field(
        default=None, kw_only=True, compare=False, repr=False
    )


@dataclass
class Merge:
    """Kind of merge: `merge`, or `update` when `update` is true.

    `flags` holds each table's `in=` variable.
    """

    sources: list[Target]
    flags: list[str | None]
    update: bool = False
    statement: Statement | None = field(
        default=None, kw_only=True, compare=False, repr=False
    )


@dataclass
class By:
    """A BY statement that names the variables grouping rows."""

    names: list[str]


@dataclass
class Hash:
    """A hash object loaded once from `table`."""

    name: str
    table: Target
    keys: list[str]
    data: list[str]
    every: bool = False  # `definedata(all:'yes')`
    # the `if _n_ = 1` that guards it and its `defineDone`
    guard: Statement | None = field(
        default=None, kw_only=True, compare=False, repr=False
    )
    done: Statement | None = field(
        default=None, kw_only=True, compare=False, repr=False
    )


@dataclass
class Find:
    """The statement `rc = name.find();`."""

    name: str
    code: str | None
    statement: Statement | None = field(
        default=None, kw_only=True, compare=False, repr=False
    )


@dataclass
class Assign:
    """An assignment to a variable or one of its elements."""

    name: str
    value: exp.Expression
    index: exp.Expression | None = None
    # None only where a text that is no statement of the job was read
    statement: Statement | None = field(
        kw_only=True, compare=False, repr=False
    )


@dataclass
class If:
    """An IF statement and the branches it can take."""

    cond: exp.Expression
    then: list
    other: list
    # the statements that choose the branch
    statements: tuple[Statement | None, ...] = field(
        default=(), compare=False, repr=False
    )


@dataclass
class Subset:
    """A subsetting IF that keeps rows meeting a condition."""

    cond: exp.Expression


@dataclass
class Delete:
    """A DELETE statement that drops the current row."""

    pass


@dataclass
class Output:
    """An OUTPUT statement that writes the current row."""

    table: Name | None


@dataclass
class Group:
    """A DO group that runs its items as one block."""

    body: list


@dataclass
class MissingAll:
    """`call missing(of _all_)`: the step says which variables it has."""

    statement: Statement | None = field(
        kw_only=True, compare=False, repr=False
    )


@dataclass
class Loop:
    """An iterative DO loop over a range of values."""

    var: str
    start: exp.Expression
    stop: exp.Expression
    step: exp.Expression | None
    body: list
    statement: Statement | None = field(
        default=None, kw_only=True, compare=False, repr=False
    )


@dataclass
class Array:
    """An ARRAY declaration that names a list of variables."""

    name: str
    members: list[str]
    text: bool = False


@dataclass
class Length:
    """A LENGTH statement that sets the size of variables."""

    names: list[str]
    text: bool
    size: int


@dataclass
class Mention:
    """Names a `format` or other non-changing statement puts in the step.

    Their place among the columns is fixed by these names. A text format also
    gives its variable a length, if nothing did before. `sizes` has it by lower
    case name, or None where the format does not show it.
    """

    names: list[str]
    note: str = ""
    sizes: dict[str, int | None] = field(default_factory=dict)


@dataclass
class Keep:
    """A KEEP statement or clause naming the variables kept."""

    names: list[str]
    bare: bool = False  # the clause of a then, not in a block


@dataclass
class Drop:
    """A DROP statement or clause naming the variables dropped."""

    names: list[str]
    bare: bool = False  # the clause of a then, not in a block


@dataclass
class Rename:
    """A RENAME statement that maps old names to new names."""

    pairs: dict[str, str]


@dataclass
class Retain:
    """`retain a b 0;`: each name with the value it starts from, or None."""

    names: list[tuple[str, exp.Expression | None]]


@dataclass
class Sum:
    """The statement `name + value;`."""

    name: str
    value: exp.Expression
    statement: Statement | None = field(
        kw_only=True, compare=False, repr=False
    )


@dataclass
class Where:
    """A WHERE statement that keeps rows meeting a condition."""

    cond: exp.Expression


@dataclass
class Infile:
    """An `infile` source: `datalines` or a file path.

    `options` holds the options by lower case name.
    """

    source: str
    options: dict[str, str]


@dataclass
class Input:
    """Each variable, whether it is text, and `columns` if fixed-width.

    `columns` holds the first and the width of each one `@n name $charw.`
    reads. It is None for list input.
    """

    fields: list[tuple[str, bool]]
    columns: list[tuple[int, int]] | None = None


@dataclass
class Datalines:
    """The lines typed in after `datalines;`."""

    lines: list[str]


@dataclass
class Ignored:
    """A statement with no effect on any table."""

    note: str


@dataclass
class DataStep:
    """A DATA step with its output tables and its body."""

    outputs: list[Target]
    body: list


@dataclass
class Line:
    """A statement's significant tokens, without its semicolon.

    `every` holds all tokens, with white space and comments too, to cut text
    from.
    """

    toks: list[Tok]
    every: list[Tok]
    statement: Statement | None = field(
        default=None, compare=False, repr=False
    )

    @property
    def word(self) -> str:
        """The first token of the line, lowercased, or empty.

        Returns:
            the text of the first token in lower case, or an empty string when
            the line has no tokens
        """
        return self.toks[0].text.lower() if self.toks else ""

    @property
    def closes(self) -> bool:
        """`end;` closes a block; `end = '8';` sets a variable."""
        return self.word == "end" and len(self.toks) == 1

    def after(self, i: int) -> Line:
        """Returns the rest of this line from token i on.

        Args:
            i: index of the first token to keep

        Returns:
            a new line starting at token i, with the same statement and source
        """
        return Line(self.toks[i:], self.every, self.statement)

    def text(self, i: int = 0, j: int | None = None) -> str:
        """Source text of tokens i to j, with SAS braces as [].

        Hidden tokens inside the span are written as single spaces.

        Args:
            i: index of the first token in the span
            j: index after the last token in the span, or None for the end of
                the line

        Returns:
            the source text of the span, or an empty string when it has no
            tokens
        """
        toks = self.toks[i:j]
        if not toks:
            return ""
        first, last = toks[0].start, toks[-1].stop
        out = []
        for tok in self.every:
            if tok.start < first or tok.stop > last:
                continue
            out.append(" " if tok.hidden else BRACKETS.get(tok.kind, tok.text))
        return "".join(out)

    def source(self, i: int, j: int) -> str:
        """Source of tokens i to j as written, comments removed.

        Each comment in the span is replaced by a single space.

        Args:
            i: index of the first token in the span
            j: index after the last token in the span

        Returns:
            the source text of the span as it is written
        """
        first, last = self.toks[i].start, self.toks[j - 1].stop
        return "".join(
            " " if t.hidden and t.kind != "WS" else t.text
            for t in self.every
            if first <= t.start and t.stop <= last
        )


def make_line(statement: Statement) -> Line:
    """Lexes a Statement into a Line of meaningful tokens.

    Args:
        statement: The Statement to lex.

    Returns:
        The Line of the statement's tokens, without a final semicolon.
    """
    every = lex(statement.text)
    toks = [t for t in every if not t.hidden and t.kind != "WS"]
    if toks and toks[-1].is_semicolon:
        toks.pop()
    return Line(toks, every, statement)


def parse(statements: tuple[Statement, ...]) -> DataStep:
    """Parses a DATA step's statements into its items.

    Its data and run statements are not items. For lineage, global statements
    are skipped and last-row calls are dropped.

    Args:
        statements: The Statements of one DATA step, in order.

    Returns:
        The step's output tables and its items.

    Raises:
        Refused: The first statement is not a DATA step.
    """
    if for_lineage():
        statements = tuple(s for s in statements if not is_global(s.text))
    lines = [make_line(s) for s in statements]
    if not lines or lines[0].word != "data":
        raise Refused("not a DATA step")
    if for_lineage():
        lines = _without_last_row_calls(lines)
    reader = Reader(lines[1:], _unused_fills(lines))
    outputs = _header(lines[0])
    body = reader.block(top=True)
    return DataStep(outputs, body)


class Reader:
    """Turns the lines after `data` into items, with `do` and `if` nested."""

    def __init__(
        self, lines: list[Line], unused: frozenset[str] = frozenset()
    ) -> None:
        """Starts reading the step's lines from the first one.

        Reading begins at the first line and moves forward as lines are
        consumed.

        Args:
            lines: the lines of one step, in order
            unused: end= and indsname= variables that nothing in the step uses
        """
        self.lines = lines
        # `end=` and `indsname=` variables that nothing in the step uses
        self.unused = unused
        self.pos = 0

    def peek(self) -> Line | None:
        """The next unread line, or None at the end.

        Returns:
            the line at the current position, or None when no lines are left
        """
        return self.lines[self.pos] if self.pos < len(self.lines) else None

    def block(self, top: bool = False) -> list:
        """Reads items up to the end closing this block.

        The outermost block, at top level, reads to the last line. Any other
        block must find its end.

        Args:
            top: True for the outermost block, which has no end statement

        Returns:
            the items read, in order

        Raises:
            Refused: an end statement with no do, or a do statement that is
                never closed by end
        """
        items: list = []
        while (line := self.peek()) is not None:
            self.pos += 1
            if line.closes:
                if top:
                    raise Refused("an end statement with no do")
                return items
            if line.word == "run" and len(line.toks) == 1:
                continue
            item = self.statement(line)
            if item is not None:
                items.append(item)
        if not top:
            raise Refused("a do statement that is never closed by end")
        return items

    def statement(self, line: Line) -> object:
        """Reads one line as a step item, or refuses it.

        Args:
            line: the line to read as one statement

        Returns:
            the item the line stands for, or an Ignored item for an empty line

        Raises:
            Refused: an else with no if before it, or a statement that is not
                translated or not read
        """
        if not line.toks:
            return Ignored("an empty statement")
        found = _find(line)
        if found is not None:
            return found
        target = _assignment(line)
        if target is not None:
            return target
        word = line.word
        if word == "else":
            raise Refused("an else with no if before it")
        if len(line.toks) > 1 and line.toks[1].kind == "PLUS":
            if NAME.fullmatch(line.toks[0].text):
                return Sum(
                    line.toks[0].text,
                    expression(line, 2, len(line.toks)),
                    statement=line.statement,
                )
        parse = PARSERS.get(word)
        if parse is not None:
            return parse(self, line)
        if word in NOT_YET:
            raise Refused(f"{NOT_YET[word]} is not translated")
        raise Refused(f"the statement `{line.text(0, 3).strip()}` is not read")


_FILLS = re.compile(r"\b(?:end|indsname)\s*=\s*([A-Za-z_]\w*)", re.I)
# what can read a variable without writing its name: a list by type or by
# position, a name made at run time, and macro text not filled in
_UNNAMED_USE = re.compile(
    rf"\b(?:{'|'.join(sorted(SPECIAL_LISTS))}|vvaluex|vnamex)\b"
    r"|--|[&%][A-Za-z_]",
    re.I,
)


def _unused_fills(lines: list[Line]) -> frozenset[str]:
    """Lists end= and indsname= variables a step never uses.

    In doubt a variable is used.

    Args:
        lines: The lines of the step.

    Returns:
        The lower-case names of the unused end= and indsname= variables.
    """
    text = " ".join(t.text for line in lines for t in line.toks)
    if _UNNAMED_USE.search(text):
        return frozenset()
    named = [n.lower() for n in _FILLS.findall(text)]
    words = re.findall(r"\w+", expand_ranges(text).lower())
    prefixes = re.findall(r"(\w+)\s*:", text.lower())
    return frozenset(
        n
        for n in named
        if words.count(n) == named.count(n)
        and not any(n.startswith(p) for p in prefixes)
    )


def _without_last_row_calls(lines: list[Line]) -> list[Line]:
    """Drops end-variable checks that only call symput.

    Such a check changes no row, and no other use of the variable is left for
    lineage to refuse.

    Args:
        lines: The lines of the step.

    Returns:
        The lines without those last-row checks, in order.
    """
    ends = {
        n.lower()
        for line in lines
        if line.word == "set"
        for n in _FILLS.findall(line.text(0, len(line.toks)))
    }
    out: list[Line] = []
    i = 0
    while i < len(lines):
        toks = lines[i].toks
        words = [t.text.lower() for t in toks[:5]]
        if (
            len(words) > 3
            and words[0] == "if"
            and words[1] in ends
            and words[2] == "then"
        ):
            if _is_symput(words[3:]):
                i += 1
                continue
            if words[3:] == ["do"]:
                j = i + 1
                while j < len(lines) and _is_symput(
                    [t.text.lower() for t in lines[j].toks[:2]]
                ):
                    j += 1
                if j < len(lines) and lines[j].closes:
                    i = j + 1
                    continue
        out.append(lines[i])
        i += 1
    return out


def _is_symput(words: list[str]) -> bool:
    """Whether a split statement is a call to symput or symputx.

    Args:
        words: The words of one statement.

    Returns:
        True when the statement is a call to symput or symputx.
    """
    return words[:1] == ["call"] and words[1:2] in (["symput"], ["symputx"])


def _header(line: Line) -> list[Target]:
    """Reads the output tables named in a DATA statement.

    The null-dataset keyword is skipped.

    Args:
        line: The DATA statement, as one line of tokens.

    Returns:
        The tables the statement writes, in order.

    Raises:
        Refused: a DATA statement option that is not a table name.
    """
    toks, i, outputs = line.toks, 1, []
    while i < len(toks):
        if toks[i].kind == "KW_NULL_DATASET":
            i += 1
            continue
        if not NAME.fullmatch(toks[i].text):
            raise Refused(f"the data statement option {toks[i].text}")
        target, i = _target(line, i)
        outputs.append(target)
    return outputs


def _table(line: Line, i: int) -> tuple[Name, int]:
    """Reads one table name, with its libref if it has one.

    Args:
        line: The statement being read.
        i: Index of the first token of the table name.

    Returns:
        The table name and the index of the token after it.

    Raises:
        Refused: a list of tables with one prefix, a name that is not plain, or
            a name holding a macro variable.
    """
    toks = line.toks
    first = toks[i].text
    library, name = "", first
    if i + 2 < len(toks) and toks[i + 1].kind == "DOT":
        library, name = first, toks[i + 2].text
        i += 2
    if not NAME.fullmatch(name) or (library and not NAME.fullmatch(library)):
        if name == ":":
            raise Refused("a list of the tables with one prefix")
        if "&" not in library + name:
            raise Refused(f"the table name {first} is not a plain name")
        raise Refused(f"the table name {first} holds a macro variable")
    written = name
    return Name(library.lower(), name.lower(), written), i + 1


def _target(line: Line, i: int) -> tuple[Target, int]:
    """Reads a table and its bracketed options as one target.

    Args:
        line: The statement being read.
        i: Index of the table name in the line's tokens.

    Returns:
        The target and the index after its options.
    """
    toks = line.toks
    table, end = _table(line, i)
    if end < len(toks) and toks[end].kind == "LPAREN":
        end = _closing(toks, end) + 1
    return Target(table, read_data_set(line.text(i, end))), end


def _closing(toks: list[Tok], i: int) -> int:
    """Finds the token that closes the bracket opened at an index.

    Args:
        toks: The tokens of the statement.
        i: Index of the opening bracket to match.

    Returns:
        Index of the matching closing bracket.

    Raises:
        Refused: the bracket at the index is never closed.
    """
    depth = 0
    for k in range(i, len(toks)):
        if toks[k].kind in OPENING:
            depth += 1
        elif toks[k].kind in CLOSING:
            depth -= 1
            if depth == 0:
                return k
    raise Refused("a bracket that is never closed")


def _variable(tok: Tok) -> str:
    """Returns a variable name from a list item, if it is one.

    Args:
        tok: One token of a variable list.

    Returns:
        The variable name, as written.

    Raises:
        Refused: the list item is not a plain name.
    """
    if not NAME.fullmatch(tok.text):
        raise Refused(f"the variable list item {tok.text}")
    return tok.text


def _pairs(toks: list[Tok]) -> dict[str, str]:
    """Maps each old name in a rename list to its new name.

    Args:
        toks: Tokens of a rename list, as old = new triples.

    Returns:
        Lower-case old names mapped to their new names.

    Raises:
        Refused: the list is not made of old = new pairs.
    """
    if len(toks) % 3 or any(t.kind != "ASSIGN" for t in toks[1::3]):
        raise Refused("a rename that is not `old = new`")
    return {
        _variable(toks[k]).lower(): _variable(toks[k + 2])
        for k in range(0, len(toks), 3)
    }


def _parts(toks: list[Tok], i: int, j: int) -> list[tuple[int, int]]:
    """Splits a token range at its top-level commas.

    Commas inside brackets do not split.

    Args:
        toks: The tokens of the statement.
        i: Index where the range starts.
        j: Index where the range ends, exclusive.

    Returns:
        The start and end index of each part, end exclusive.
    """
    depth, start, spans = 0, i, []
    for k in range(i, j):
        if toks[k].kind in OPENING:
            depth += 1
        elif toks[k].kind in CLOSING:
            depth -= 1
        elif depth == 0 and toks[k].kind == "COMMA":
            spans.append((start, k))
            start = k + 1
    return [*spans, (start, j)]


# a variable a statement adds to: nothing to read while it has no value
HELD = "sas_held__"


def held(name: str) -> exp.Expression:
    """Builds a tree node holding a column's previous value.

    Args:
        name: Name of the column.

    Returns:
        An anonymous call to the held marker on that column.
    """
    return exp.Anonymous(this=HELD, expressions=[exp.column(name)])


def _substr_into(line: Line, close: int) -> Assign | None:
    """Reads a substr assignment as x keeping its old value.

    `substr(x, start, length) = y`: x keeps its old value and gets y.

    Args:
        line: The statement being read.
        close: Index of the bracket that closes the substr arguments.

    Returns:
        The assignment to x, or None when the first argument is not a single
        plain name.
    """
    toks = line.toks
    first, *places = _parts(toks, 2, close)
    if first[1] - first[0] != 1 or not NAME.fullmatch(toks[2].text):
        return None
    value = exp.Anonymous(
        this="substr_into",
        expressions=[
            held(toks[2].text),
            *(expression(line, *span) for span in places),
            expression(line, close + 2, len(toks)),
        ],
    )
    source = line.source(0, len(toks))
    value = column_text.written(value, source) or value
    return Assign(toks[2].text, value, statement=line.statement)


def _assignment(line: Line) -> Assign | None:
    """Reads a column assignment from one statement, if it is one.

    Args:
        line: The statement to read.

    Returns:
        The assignment, or None when the statement is not one.
    """
    toks = line.toks
    if len(toks) < 3 or not NAME.fullmatch(toks[0].text):
        return None
    if toks[1].kind == "ASSIGN":
        return Assign(
            toks[0].text,
            expression(line, 2, len(toks)),
            statement=line.statement,
        )
    if toks[1].kind in OPENING:
        close = _closing(toks, 1)
        if close + 1 < len(toks) and toks[close + 1].kind == "ASSIGN":
            if only_columns() and line.word == "substr":
                if found := _substr_into(line, close):
                    return found
            return Assign(
                toks[0].text,
                expression(line, close + 2, len(toks)),
                expression(line, 2, close),
                statement=line.statement,
            )
    return None


def expression(line: Line, i: int, j: int) -> exp.Expression:
    """Parses the SAS expression in a token range into a tree.

    One SAS expression as a tree.

    Args:
        line: The statement being read.
        i: Index of the first token of the expression.
        j: Index after the last token of the expression.

    Returns:
        The expression tree, with the row counter marked when only columns are
        read.

    Raises:
        Refused: the range is empty or is not one expression.
    """
    _check_names(line.toks[i:j])
    text = BY_EDGE.sub(_edge_name, line.text(i, j))
    if not text.strip():
        raise Refused("an expression with nothing in it")
    tree = _parse(column_text.to_sql(f"select {text}", in_sql=False), text)
    if (
        not isinstance(tree, exp.Select)
        or len(tree.expressions) != 1
        or {k for k, v in tree.args.items() if v} != {"expressions"}
    ):
        raise Refused(
            f"`{cut(' '.join(text.split()), 50)}` is not one expression"
        )
    value = tree.expressions[0]
    if only_columns():
        value = _counted(value)
        if not isinstance(value, exp.Column):
            column_text.written(value, line.source(i, j))
    return value


COUNTER = (
    "the row counter _n_ is generated, not a column of a source, and what "
    "uses it depends on the order of the rows"
)


def reads_as_element(name: str) -> bool:
    """Whether name(1) is left to an array of that name.

    The name of a SAS function is not left to an array.

    Args:
        name: Name to test, without brackets.

    Returns:
        True when the name is left for an array to claim.
    """
    line = make_line_of(f"{name}(1)")
    value = expression(line, 0, len(line.toks))
    return (
        isinstance(value, exp.Anonymous) and value.name.lower() == name.lower()
    )


def _counted(value: exp.Expression) -> exp.Expression:
    """Marks the row counter _n_ as a value no column gives.

    `value` with `_n_` marked as a value no source column gives.

    Args:
        value: The expression to mark.

    Returns:
        The expression, with each _n_ replaced by the marker.
    """
    for column in list(value.find_all(exp.Column)):
        if column.name.lower() != "_n_":
            continue
        counter = column_text.unsettled(COUNTER, by_row=True)
        if column is value:
            return column_text.written(counter, "_n_") or counter
        column.replace(counter)
    return value


def columns_read(text: str) -> tuple[list[str], str]:
    """Lists the column names a SAS expression reads.

    Names are in lower case and in order of first use, whatever functions the
    expression calls.

    Args:
        text: The SAS expression text.

    Returns:
        The names read, and the reason more may be read, or an empty string.

    Raises:
        Refused: the expression uses an automatic variable other than a row
            counter.
    """
    with for_columns():
        tree = _parse(
            column_text.to_sql(
                "select " + BY_EDGE.sub(_no_edge, text), in_sql=False
            ),
            text,
        )
    doubt = ""
    for node in tree.find_all(exp.Anonymous):
        doubt = doubt or column_text.why_unsettled(node) or ""
    names = [c.name.lower() for c in tree.find_all(exp.Column)]
    if used := OTHER_AUTOMATIC.intersection(names):
        raise Refused(f"the automatic variable {min(used)}")
    return [n for n in dict.fromkeys(names) if n not in ROW_COUNTERS], doubt


def _no_edge(found: re.Match) -> str:
    """Returns a regex match's first group, or 0 if empty.

    Args:
        found: A regex match for an edge reference.

    Returns:
        The first group, or 0 when that group is empty.
    """
    return found.group(1) or "0"


# a quoted text, or `first.x` / `last.x` outside one
BY_EDGE = re.compile(
    r"""('(?:[^']|'')*'|"(?:[^"]|"")*")"""
    r"""|\b(first|last)\s*\.\s*([A-Za-z_]\w*)""",
    re.I,
)
EDGE = "sasdot_"


def _edge_name(found: re.Match) -> str:
    """Builds the internal name for a first. or last. flag.

    Args:
        found: A regex match; group 1 holds a name already.

    Returns:
        The name as written, or the internal name built from the flag.
    """
    if found.group(1):
        return found.group(1)
    return f"{EDGE}{found.group(2).lower()}_{found.group(3).lower()}"


def _parse(sql: str, text: str) -> exp.Expression:
    """Parses generated SQL, refusing text that SQL cannot hold.

    Args:
        sql: The SQL text to parse.
        text: The original SAS text, shown in any refusal.

    Returns:
        The parsed tree, unwrapped.

    Raises:
        Refused: the text is not valid SQL, or is only partly read.
    """
    logger = logging.getLogger("sqlglot")
    level, logger.level = logger.level, logging.CRITICAL
    shown = cut(" ".join(text.split()), 50)
    try:
        tree = sqlglot.parse_one(sql)
    except sqlglot.errors.SqlglotError:
        raise Refused(f"`{shown}` is not valid SQL") from None
    finally:
        logger.level = level
    if isinstance(tree, exp.Command):
        raise Refused(f"`{shown}` is only partly read")
    return column_text.unwrap(tree)


ROW_COUNTERS = {"_n_", "_error_"}
OTHER_AUTOMATIC = {"_infile_", "_iorc_"}


def _check_names(toks: list[Tok]) -> None:
    """Refuses automatic variables this reading cannot follow.

    Args:
        toks: Tokens to check.

    Raises:
        Refused: a row counter, or an automatic variable this mode does not
            allow.
    """
    for tok in toks:
        word = tok.text.lower()
        if word in ROW_COUNTERS and (word != "_n_" or not only_columns()):
            raise Refused(f"the automatic variable {word}, which counts rows")
        if word in OTHER_AUTOMATIC and only_columns():
            raise Refused(f"the automatic variable {word}")


def _condition_and_rest(line: Line) -> tuple[int | None, int]:
    """Finds the top-level then in an if statement.

    Brackets are skipped so a then inside them does not count.

    Args:
        line: The if statement, as one line of tokens.

    Returns:
        The index of then and the index after it, or None and 0.
    """
    depth = 0
    for k, tok in enumerate(line.toks):
        if tok.kind in OPENING:
            depth += 1
        elif tok.kind in CLOSING:
            depth -= 1
        elif depth == 0 and tok.kind == "KW_THEN":
            return k, k + 1
    return None, 0


FIND = re.compile(
    r"(?:([A-Za-z_]\w*)\s*=\s*)?([A-Za-z_]\w*)\.find\(\s*\)", re.I
)


FOUND = re.compile(
    r"if\s+([A-Za-z_]\w*)\.find\(\s*\)\s*(=|eq\b|\^=|~=|ne\b)\s*0\s*then\b",
    re.I,
)
# the return code of a look-up that is only tested; no column of the step
FOUND_CODE = "_find_code"


def _find(line: Line) -> Find | None:
    """Parses a look-up line into a Find when it matches.

    The name is lowercased so later steps match it regardless of case.

    Args:
        line: The source line to match against the find pattern.

    Returns:
        The Find for the line, or None if the line is not a find statement.
    """
    found = FIND.fullmatch(line.text().strip())
    if not found:
        return None
    name, code = found.group(2).lower(), found.group(1)
    return Find(name, code, statement=line.statement)


ONCE = re.compile(r"if\s+_n_\s*(?:=|eq)\s*1\s+then\s+do", re.I)
NEVER_SET = re.compile(r"\s*if\s+0\s+then\s+set\b", re.I)
DECLARE = re.compile(
    r"declare\s+hash\s+([A-Za-z_]\w*)\s*\((.*)\)", re.I | re.S
)
DEFINE = re.compile(
    r"([A-Za-z_]\w*)\.define(key|data|done)\s*\((.*)\)", re.I | re.S
)
# `dataset:` and nothing else: another argument may change the rows.
ONLY_DATASET = re.compile(r"\s*dataset\s*:\s*(['\"]).*\1\s*", re.I | re.S)


def _parse_hashes(reader: Reader, guard: Statement | None) -> Group:
    """Reads the block that loads hash objects from tables.

    Runs from the `if _n_ = 1` line to its matching end. Each hash object is
    declared from a dataset, given its keys and data, and marked done. Refuses
    a block with another kind of statement, or a hash with no defineDone.

    Args:
        reader: Reader positioned just after the `if` line of the block.
        guard: The statement of the `if _n_ = 1` line, attached to each hash so
            it is known to be guarded.

    Returns:
        A Group of the Hash objects the block loads.

    Raises:
        Refused: when the block holds a statement other than a hash load, a
            hash has no defineDone, or the do is never closed.
    """
    found: dict[str, Hash] = {}
    done: set[str] = set()
    while (line := reader.peek()) is not None:
        reader.pos += 1
        if line.closes:
            if not found or done != set(found):
                raise Refused("a hash object with no defineDone")
            return Group([*found.values()])
        text = line.text().strip()
        declared = DECLARE.fullmatch(text)
        if declared and ONLY_DATASET.fullmatch(declared.group(2)):
            source = hash_objects.dataset_text(declared.group(2))
            if source is None:
                raise Refused("a hash dataset that is not one quoted text")
            target = _data_set_target(source)
            name = declared.group(1).lower()
            found[name] = Hash(name, target, [], [], guard=guard)
            continue
        defined = DEFINE.fullmatch(text)
        if not defined or defined.group(1).lower() not in found:
            raise Refused(
                "a statement under `if _n_ = 1` that does not load a hash "
                f"object from a table: `{cut(' '.join(text.split()), 40)}`"
            )
        this = found[defined.group(1).lower()]
        what = defined.group(2).lower()
        if what == "done":
            done.add(this.name)
            this.done = line.statement
            continue
        try:
            said = hash_objects.listed(defined.group(3))
        except Refused:
            raise Refused(
                f"define{what} that does not list quoted names"
            ) from None
        into = this.keys if what == "key" else this.data
        into += said.names
        if said.every:
            if what == "key":
                raise Refused("definekey of every column")
            this.every = True
    raise Refused("a do statement that is never closed by end")


def _data_set_target(text: str) -> Target:
    """Turns a hash dataset's text into the table it reads.

    Args:
        text: The quoted dataset name given in the hash declaration.

    Returns:
        The Target for the table the hash reads.

    Raises:
        Refused: when the text is not a single table reference that is read in
            full.
    """
    line = make_line_of(text)
    target, end = _target(line, 0)
    if end != len(line.toks):
        raise Refused(f"the hash dataset {text} is not read")
    return target


def make_line_of(text: str) -> Line:
    """Lexes text into a Line, leaving out hidden and blank tokens.

    Args:
        text: SAS text of one statement.

    Returns:
        A Line holding the visible tokens and all of the tokens of the text.
    """
    every = lex(text)
    toks = [t for t in every if not t.hidden and t.kind != "WS"]
    return Line(toks, every)


def _parse_call(
    reader: Reader, line: Line
) -> MissingAll | Group | Ignored | Assign:
    """Parses call missing and supported routines into assignments.

    The reader is not used here; it is kept to match the parser signature.

    Args:
        reader: The reader the statement came from; not used by this function.
        line: The call statement being parsed.

    Returns:
        The assignments or statement that the call stands for.

    Raises:
        Refused: when the call is neither `call missing(names)` nor a supported
            routine.
    """
    found = re.fullmatch(
        r"call\s+missing\s*\((.*)\)", line.text().strip(), re.I | re.S
    )
    names = [n.strip() for n in found.group(1).split(",")] if found else []
    every = len(names) == 1 and re.fullmatch(r"of\s+_all_", names[0], re.I)
    if every and only_columns():
        return MissingAll(statement=line.statement)
    if names and all(NAME.fullmatch(n) for n in names):
        return Group(
            [Assign(n, exp.Null(), statement=line.statement) for n in names]
        )
    if only_columns() and (read := _call_routine(line)) is not None:
        return read
    raise Refused("a call statement that is not `call missing(names)`")


# routines that hand nothing back to a variable of the step
CALLS_THAT_WRITE_NOTHING = frozenset(
    "symput symputx execute sleep streaminit pause".split()
)


def _call_routine(line: Line) -> Ignored | Assign | Group | None:
    """Works out what a call routine does to the step's variables.

    Returns None when the call is not one this reads, so the caller can refuse
    it.

    Args:
        line: The call statement, whose routine and arguments are read.

    Returns:
        The Ignored, Assign or Group the call's effect becomes, or None when it
        cannot be read.
    """
    toks = line.toks
    if len(toks) < 4 or toks[2].kind != "LPAREN":
        return None
    if _closing(toks, 2) != len(toks) - 1:
        return None
    routine = toks[1].text.lower()
    if routine in CALLS_THAT_WRITE_NOTHING:
        return Ignored(f"call {routine} changes no variable of the step")
    spans = _parts(toks, 3, len(toks) - 1)
    listed = [_of_list(line, i, j) for i, j in spans]

    def built(function: str, of: list) -> exp.Expression:
        """Builds a function call, keeping its SAS source when known.

        The call takes the SAS source text of the line when that text can be
        found.

        Args:
            function: name of the function to call
            of: the arguments of the call

        Returns:
            the call expression, carrying its source text when known
        """
        value = exp.Anonymous(this=function, expressions=of)
        return column_text.written(value, line.source(0, len(toks))) or value

    if routine in {"cats", "catt", "catx"}:
        at = 1 if routine == "catx" else 0
        if len(spans) > at + 1 and (name := _name(toks, *spans[at])):
            values = []
            for k, (span, many) in enumerate(zip(spans, listed, strict=True)):
                # the text is added to what the result holds already
                if k == at:
                    values.append(held(name))
                elif many is None:
                    values.append(expression(line, *span))
                else:
                    values += [held(n) for n in many]
            value = built(f"call_{routine}", values)
            return Assign(name, value, statement=line.statement)
        return None
    if routine == "scan" and len(spans) >= 4:
        results = [_name(toks, *x) for x in spans[2:4]]
        if all(results):
            value = built(
                "call_scan", [expression(line, *x) for x in spans[:2]]
            )
            return _assigned(line, results, value)
    names: list[str] = []
    for (i, j), many in zip(spans, listed, strict=True):
        if many is not None:
            # an array written as a whole would be taken for a variable
            if any(t.text in "[{(" for t in toks[i:j]):
                return None
            names += many
        elif name := _name(toks, i, j):
            names.append(name)
        elif not (j - i == 1 and toks[i].kind in LITERALS_READ):
            names.append("")
    if not all(names):
        return None
    if routine in {"sortn", "sortc"}:
        value = built(f"call_{routine}", [held(n) for n in names])
        return _assigned(line, names, value)
    why = f"call {routine} {column_text.UNKNOWN_CALL}"
    return Group(
        [
            Assign(
                n,
                column_text.unsettled(why, held(n)),
                statement=line.statement,
            )
            for n in names
        ]
    )


def _assigned(line: Line, names: list[str], value: exp.Expression) -> Group:
    """Sets each of several variables to a copy of one value.

    Args:
        line: The statement the assignments come from.
        names: The variables to set, one each.
        value: The expression each variable takes a copy of.

    Returns:
        A Group of one Assign per name.
    """
    return Group(
        [Assign(n, value.copy(), statement=line.statement) for n in names]
    )


def _name(toks: list[Tok], i: int, j: int) -> str:
    """Gives a one-token span's text when it is a plain name.

    Args:
        toks: Tokens of the line.
        i: Index of the first token of the span.
        j: Index just past the last token of the span.

    Returns:
        The token's text if the span is a single name, else an empty string.
    """
    return toks[i].text if j - i == 1 and NAME.fullmatch(toks[i].text) else ""


def _of_list(line: Line, i: int, j: int) -> list[str] | None:
    """Reads an `of a b` argument into the variables it names.

    Args:
        line: The statement the argument belongs to.
        i: Index of the first token of the argument.
        j: Index just past the last token of the argument.

    Returns:
        The names listed after `of`, or None when the argument is not an `of`
        list.
    """
    if j - i < 2 or line.toks[i].text.lower() != "of":
        return None
    return column_text.list_names(line.text(i + 1, j).strip())


def _parse_by(reader: Reader, line: Line) -> By:
    """Parses a by statement into the variables it groups on.

    Descending and notsorted orders are refused, since the group order they
    give is not read.

    Args:
        reader: Unused by this parser; kept for the parser signature.
        line: The by statement.

    Returns:
        The By statement naming the variables it groups on.

    Raises:
        Refused: when the statement uses descending or notsorted.
    """
    words = [t.text for t in line.toks[1:]]
    order_words = {"descending", "notsorted"}
    if any(w.lower() in order_words for w in words):
        refuse("descending or notsorted in a by statement")
    return By(
        _names([t for t in line.toks[1:] if t.text.lower() not in order_words])
    )


def _parse_merge(reader: Reader, line: Line) -> Merge:
    """Parses a merge or update statement into its source tables.

    Args:
        reader: Unused by this parser; kept for the parser signature.
        line: The merge or update statement.

    Returns:
        The Merge of the source tables, with the flag each table sets.

    Raises:
        Refused: when a merge option is set, there are fewer than two tables,
            or an update does not have exactly two.
    """
    toks, i = line.toks, 1
    sources: list[Target] = []
    flags: list[str | None] = []
    while i < len(toks):
        if i + 1 < len(toks) and toks[i + 1].kind == "ASSIGN":
            raise Refused(f"the merge option {toks[i].text.lower()}=")
        table, end = _table(line, i)
        text, flag = "", None
        if end < len(toks) and toks[end].kind == "LPAREN":
            close = _closing(toks, end)
            end += 1
            text = line.text(i, close + 1)
            found = re.search(r"\bin\s*=\s*([A-Za-z_]\w*)", text, re.I)
            if found:
                flag = found.group(1)
                text = text[: found.start()] + text[found.end() :]
                text = re.sub(r"\(\s*\)\s*$", "", text)
            end = close + 1
        plain = line.text(i, _table(line, i)[1])
        sources.append(Target(table, read_data_set(text or plain)))
        flags.append(flag)
        i = end
    update = line.word == "update"
    if len(sources) < 2 or (update and len(sources) != 2):
        raise Refused(f"a {line.word} statement of one table")
    return Merge(sources, flags, update, statement=line.statement)


def _parse_if(reader: Reader, line: Line) -> Subset | Group | If:
    """Parses an if statement, a hash load block, or a look-up.

    A block that loads hash objects is read as the hash load. A look-up is read
    as a Find followed by the test of what it returned.

    Args:
        reader: Reader positioned just after the if line, used to read its
            branches.
        line: The if statement being parsed.

    Returns:
        The Subset, the hash Group or look-up Group, or the If statement.

    Raises:
        Refused: when `if 0 then set` appears in the block that loads hash
            objects.
    """
    following = reader.peek()
    # for the columns alone, a block that loads no hash is an ordinary `if`
    loads = not only_columns() or (
        following is not None and following.word in {"declare", "dcl"}
    )
    once = ONCE.fullmatch(line.text().strip())
    if once and not loads and following and NEVER_SET.match(following.text()):
        raise Refused(
            "`if 0 then set` in the block that loads the hash objects is "
            "not read: the columns of its table are not listed"
        )
    if once and loads:
        return _parse_hashes(reader, line.statement)
    then_at, rest = _condition_and_rest(line)
    if then_at is None:
        return Subset(expression(line, 1, len(line.toks)))
    found = FOUND.match(line.text().strip())
    if found:  # the look-up, then a test of what it gave back
        kind = exp.EQ if found.group(2) in ("=", "eq") else exp.NEQ
        cond = kind(
            this=exp.column(FOUND_CODE), expression=exp.Literal.number(0)
        )
    else:
        cond = expression(line, 1, then_at)
    then = _branch(reader, line.after(rest))
    other: list = []
    following = reader.peek()
    if following is not None and following.word == "else":
        reader.pos += 1
        other = _branch(reader, following.after(1))
    item = If(cond, then, other, (line.statement,))
    if found:
        return Group(
            [
                Find(
                    found.group(1).lower(),
                    FOUND_CODE,
                    statement=line.statement,
                ),
                item,
            ]
        )
    return item


def _branch(reader: Reader, line: Line) -> list:
    """Reads the statement after then or else as a list.

    A bare keep or drop inside a branch is marked as bare.

    Args:
        reader: Reader used to read the statement.
        line: The line holding the branch statement.

    Returns:
        The statements the branch holds, as a list.

    Raises:
        Refused: when nothing follows then or else.
    """
    if not line.toks:
        raise Refused("an if with nothing after then")
    item = reader.statement(line)
    if isinstance(item, (Keep, Drop)):
        item.bare = True
    return item.body if isinstance(item, Group) else [item]


def _parse_select(reader: Reader, line: Line) -> Group:
    """Reads a select block as the if chain it stands for.

    Refused unless only columns are read, since select is not yet translated in
    the other mode.

    Args:
        reader: Reader used to read the when and otherwise lines.
        line: The select statement being parsed.

    Returns:
        A Group of the If chain built from the when branches and otherwise.

    Raises:
        Refused: when a statement other than when, otherwise or end appears in
            the select block.
    """
    if not only_columns():
        raise Refused(f"{NOT_YET['select']} is not translated")
    selector = expression(line, 1, len(line.toks)) if line.toks[1:] else None
    branches: list[tuple[exp.Expression, list, Statement | None]] = []
    other: list = []
    while (following := reader.peek()) is not None:
        reader.pos += 1
        toks = following.toks
        if following.closes:
            for cond, then, when in reversed(branches):
                other = [If(cond, then, other, (line.statement, when))]
            return Group(other)
        if following.word == "otherwise":
            if toks[1:]:
                other = _branch(reader, following.after(1))
            continue
        if following.word != "when" or len(toks) < 2:
            break
        close = _closing(toks, 1)
        values = [
            expression(following, *span) for span in _parts(toks, 2, close)
        ]
        if selector is not None:
            cond = exp.In(this=selector.copy(), expressions=values)
        else:
            cond = values[0]
            for value in values[1:]:
                cond = exp.or_(cond, value)
        rest = following.after(close + 1)
        then = _branch(reader, rest) if rest.toks else []
        branches.append((cond, then, following.statement))
    raise Refused("a select statement that is not `when`, `otherwise`, `end`")


def _parse_do(reader: Reader, line: Line) -> Group | Loop:
    """Reads a do block or a do i = a to b loop.

    Args:
        reader: Reader used to read the block body.
        line: The do statement being parsed.

    Returns:
        A Group of the block for a bare do, or a Loop for a counted do.

    Raises:
        Refused: for do while, do until, a list of values, a loop with no to,
            or any other form of do.
    """
    toks = line.toks
    if len(toks) == 1:
        return Group(reader.block())
    word = toks[1].text.lower()
    if word in {"while", "until"}:
        raise Refused(f"a do {word} loop")
    if (
        len(toks) < 5
        or toks[2].kind != "ASSIGN"
        or not NAME.fullmatch(toks[1].text)
    ):
        raise Refused("a do statement that is not `do i = a to b`")
    depth, to_at, by_at = 0, None, None
    for k in range(3, len(toks)):
        kind = toks[k].kind
        if kind in OPENING:
            depth += 1
        elif kind in CLOSING:
            depth -= 1
        elif depth == 0 and kind == "KW_TO" and to_at is None:
            to_at = k
        elif depth == 0 and kind == "KW_BY":
            by_at = k
        elif depth == 0 and toks[k].text.lower() in {"while", "until"}:
            raise Refused(f"a do loop with {toks[k].text.lower()}")
        elif depth == 0 and kind == "COMMA":
            raise Refused("a do loop over a list of values")
    if to_at is None:
        raise Refused("a do loop with no `to`")
    stop_end = by_at if by_at is not None else len(toks)
    return Loop(
        toks[1].text,
        expression(line, 3, to_at),
        expression(line, to_at + 1, stop_end),
        expression(line, by_at + 1, len(toks)) if by_at else None,
        reader.block(),
        statement=line.statement,
    )


def _parse_set(reader: Reader, line: Line) -> Set:
    """Reads a set statement into the tables it reads.

    An option whose value the reader marks unused is skipped. The indsname=
    option is recorded, and end= is recorded outside lineage.

    Args:
        reader: Reader used to find which option values are unused.
        line: The set statement being parsed.

    Returns:
        The Set of the tables read, with its nobs and the options recorded.

    Raises:
        Refused: a set statement with no table, or an option that is not
            supported.
    """
    toks, i = line.toks, 1
    sources: list[Target] = []
    nobs = None
    filled: dict[str, str] = {}
    while i < len(toks):
        name = toks[i].text.lower()
        if i + 1 < len(toks) and toks[i + 1].kind == "ASSIGN":
            if name == "nobs":
                nobs = _variable(toks[i + 2])
                i += 3
                continue
            value = toks[i + 2].text.lower() if i + 2 < len(toks) else ""
            if value in reader.unused:
                i += 3
                continue
            # lineage traces such a step statement by statement instead
            if name == "indsname" or name == "end" and not for_lineage():
                filled[name] = _variable(toks[i + 2])
                i += 3
                continue
            raise Refused(SET_OPTIONS.get(name, f"the set option {name}="))
        target, i = _target(line, i)
        sources.append(target)
    if not sources:
        raise Refused("a set statement with no table")
    return Set(sources, nobs, **filled, statement=line.statement)


def _parse_output(reader: Reader, line: Line) -> Output:
    """Reads an output statement into the table it writes.

    Args:
        reader: Unused by this parser; kept for the parser signature.
        line: The output statement.

    Returns:
        An Output of the named table, or of None for a bare output.

    Raises:
        Refused: when the statement is not `output` or `output name`.
    """
    if len(line.toks) == 1:
        return Output(None)
    table, end = _table(line, 1)
    if end != len(line.toks):
        raise Refused("an output statement that is not `output name`")
    return Output(table)


def _parse_delete(reader: Reader, line: Line) -> Delete:
    """Reads a bare delete statement.

    Args:
        reader: Unused by this parser; kept for the parser signature.
        line: The delete statement.

    Returns:
        A Delete statement.

    Raises:
        Refused: when anything follows delete.
    """
    if len(line.toks) != 1:
        raise Refused("a delete statement with more after it")
    return Delete()


def _names(toks: list[Tok]) -> list[str]:
    """Lists the variables of a list, expanding numbered ranges.

    Args:
        toks: Tokens of a variable list, possibly with numbered ranges such as
            x1-x3.

    Returns:
        The variables named, with each range expanded to its members.

    Raises:
        Refused: when a range ends in a dash and cannot be worked out.
    """
    names, i = [], 0
    while i < len(toks):
        if i + 2 < len(toks) and toks[i + 1].kind == "MINUS":
            first, last = _variable(toks[i]), toks[i + 2].text
            if last == "-":
                last = "".join(t.text for t in toks[i + 3 : i + 4])
                raise Refused(
                    f"the variable list {first}--{last} cannot be worked out"
                )
            names += sas_sql_text.name_range(first, last)
            i += 3
        else:
            names.append(_variable(toks[i]))
            i += 1
    return names


def _parse_keep(reader: Reader, line: Line) -> Ignored | Keep:
    """Reads a keep statement into the variables it keeps.

    A keep _all_ leaves no variable out, so it is ignored.

    Args:
        reader: Unused by this parser; kept for the parser signature.
        line: The keep statement.

    Returns:
        An Ignored for keep _all_, otherwise a Keep of the named variables.
    """
    if any(t.text.lower() == "_all_" for t in line.toks[1:]):
        return Ignored("keep _all_ leaves no variable out")
    return Keep(_names(line.toks[1:]))


def _parse_drop(reader: Reader, line: Line) -> Drop:
    """Reads a drop statement into the names it drops.

    Args:
        reader: Reader of the program; unused, since a drop needs only its
            names.
        line: The drop statement being parsed.

    Returns:
        A Drop of the variable names listed.
    """
    return Drop(_names(line.toks[1:]))


def _parse_rename(reader: Reader, line: Line) -> Rename:
    """Reads a rename statement into its old and new names.

    Args:
        reader: Reader of the program; unused for a rename.
        line: The rename statement being parsed.

    Returns:
        A Rename of the old and new name pairs.
    """
    return Rename(_pairs(line.toks[1:]))


def _parse_where(reader: Reader, line: Line) -> Where:
    """Reads a where statement into its condition.

    Args:
        reader: Reader of the program; unused for a where statement.
        line: The where statement being parsed.

    Returns:
        A Where holding the condition expression.
    """
    return Where(expression(line, 1, len(line.toks)))


def _parse_length(reader: Reader, line: Line) -> Length:
    """Reads a length statement into its variables and sizes.

    Args:
        reader: Reader of the program; unused for a length statement.
        line: The length statement being parsed.

    Returns:
        A Group of several lengths, or the single Length.

    Raises:
        Refused: a length statement with no variable, a size that is not a
            whole number, or a numeric length under 8.
    """
    toks, names = line.toks, []
    groups: list[Length] = []
    i = 1
    while i < len(toks):
        text = toks[i].kind == "DOLLAR"
        if text or toks[i].kind == "INTEGER_LITERAL":
            if not names:
                raise Refused("a length statement with no variable")
            size = toks[i + 1 if text else i]
            if size.kind != "INTEGER_LITERAL":
                raise Refused("a length that is not a whole number")
            if not text and int(size.text) < 8:
                refuse(
                    f"length {size.text} for a number, which cuts its digits"
                )
            groups.append(Length(names, text, int(size.text)))
            names, i = [], i + (2 if text else 1)
            continue
        names.append(_variable(toks[i]))
        i += 1
    if names or not groups:
        raise Refused("a length statement that is not `length x $ n`")
    if len(groups) > 1:
        return Group([*groups])
    return groups[0]


_ATTRIB_SHOWN = re.compile(
    r"""\b(?:format|informat|label|transcode)\s*=\s*"""
    r"""(?:'(?:[^']|'')*'|"(?:[^"]|"")*"|\$?\w*\.\w*|\w+)""",
    re.I,
)
_ATTRIB_LENGTH = re.compile(r"\blength\s*=\s*(\$?)\s*(\d+)\.?", re.I)


def _parse_attrib(reader: Reader, line: Line) -> Group:
    """Reads an attrib statement for lineage, keeping only names.

    attrib only declares, so only its names matter for lineage. With no table
    read there is no source for a declared name to keep, so it is refused.

    Args:
        reader: Reader whose lines show whether a set or merge reads a table.
        line: The attrib statement being parsed.

    Returns:
        A Group of the names attrib declares.

    Raises:
        Refused: attrib when not in column-only lineage, or when no set or
            merge reads a table.
    """
    # with no table read there is no source for a declared name to keep
    reads = any(one.word in {"set", "merge"} for one in reader.lines)
    if not only_columns() or not reads:
        raise Refused(f"{NOT_YET['attrib']} is not translated")
    return Group(attrib_names(line))


def attrib_names(line: Line) -> list[Length | Mention]:
    """Lists the names an attrib statement declares.

    With a length the names make variables; without one they only describe
    them.

    Args:
        line: The attrib statement, without its keyword.

    Returns:
        Length items for names with a size, and Mention items for bare names.

    Raises:
        Refused: an attrib statement with a name that is not plain.
    """
    text = _ATTRIB_SHOWN.sub(" ", line.text(1))
    parts = _ATTRIB_LENGTH.split(text)
    items: list = []
    for i in range(0, len(parts), 3):
        names = parts[i].split()
        if not all(NAME.fullmatch(n) for n in names):
            raise Refused("an attrib statement that is not read")
        if i + 2 < len(parts):
            size = int(parts[i + 2])
            items.append(Length(names, bool(parts[i + 1]), size))
        elif names:
            items.append(Mention(names, "attrib"))
    return items


def _parse_format(reader: Reader, line: Line) -> Mention:
    """Reads a format statement into the variables it names.

    Args:
        reader: Reader of the program; unused for a format statement.
        line: The format statement being parsed.

    Returns:
        A Mention of the variables named, with their text sizes.
    """
    toks, names = line.toks, []
    for k in range(1, len(toks)):
        after = toks[k + 1].kind if k + 1 < len(toks) else ""
        before = toks[k - 1].kind
        # `comma12.2` is one format, lexed as a name and `.2`.
        decimals = after == "FLOAT_LITERAL" and toks[k + 1].text[0] == "."
        if (
            NAME.fullmatch(toks[k].text)
            and not decimals
            and after != "DOT"
            and before != "DOLLAR"
            and toks[k].kind not in {"FLOAT_LITERAL"}
        ):
            names.append(toks[k].text)
    return Mention(names, line.word, _text_sizes(line))


_FORMAT = re.compile(
    r"(?<![\w.])(\$\s*)?((?:[a-z_](?:\w*[a-z_])?)?)(\d*)\.\d*", re.I
)


def _text_sizes(line: Line) -> dict[str, int | None]:
    """Gives the text length each variable of a format gets.

    The length format a b $5. gives to a and b. None too for an informat that
    changes the text, such as $upcase5.

    Args:
        line: The format or informat statement to read.

    Returns:
        Each variable name to its text length, None where the informat changes
        the text.
    """
    sizes: dict[str, int | None] = {}
    text = line.source(1, len(line.toks))
    at = 0
    for found in _FORMAT.finditer(text):
        dollar, kind, width = found.groups()
        names, at = text[at : found.start()], found.end()
        if not dollar:
            continue
        plain = line.word == "format" or kind.lower() in ("", "char")
        for name in re.findall(r"[a-z_]\w*", names, re.I):
            sizes[name.lower()] = int(width) if width and plain else None
    return sizes


def parse_array(line: Line) -> Array:
    """Reads an array statement into its members, or refuses it.

    An array is refused where its members are not listed.

    Args:
        line: The array statement, with its keyword.

    Returns:
        The Array of its name, members, and whether it holds text.

    Raises:
        Refused: an array with initial values, a special list, several
            dimensions, a text length, a size that is not a whole number or
            star, or a count that differs from its members.
    """
    toks = line.toks
    if len(toks) < 5 or toks[2].kind not in {"LCURLY", "LBRACK", "LPAREN"}:
        raise Refused("an array statement that is not `array a{n} ...`")
    name = _variable(toks[1])
    close = _closing(toks, 2)
    size_toks = toks[3:close]
    i = close + 1
    text = i < len(toks) and toks[i].kind == "DOLLAR"
    if text:
        i += 1
        if i < len(toks) and toks[i].kind == "INTEGER_LITERAL":
            raise Refused(
                f"array {name} with a length of {toks[i].text} for its "
                "text elements"
            )
    members: list[str] = []
    while i < len(toks):
        tok = toks[i]
        if tok.text.lower() in SPECIAL_LISTS | {"_temporary_"}:
            raise Refused(f"an array over {tok.text.lower()}")
        if tok.kind in OPENING:
            raise Refused("an array with initial values")
        if i + 2 < len(toks) and toks[i + 1].kind == "MINUS":
            members += sas_sql_text.name_range(tok.text, toks[i + 2].text)
            i += 3
            continue
        members.append(_variable(tok))
        i += 1
    if len(size_toks) != 1:
        raise Refused("an array with more than one dimension")
    size = size_toks[0]
    if size.kind == "INTEGER_LITERAL":
        count = int(size.text)
        if not members:
            members = [f"{name}{k}" for k in range(1, count + 1)]
        elif len(members) != count:
            raise Refused(
                f"array {name} with {count} places and "
                f"{len(members)} variables"
            )
    elif size.text != "*" or not members:
        raise Refused("an array whose size is not a whole number")
    return Array(name, members, text)


def _parse_put(reader: Reader, line: Line) -> Ignored:
    """Ignores a put statement, which writes to the log.

    Args:
        reader: Reader of the program; unused for a put statement.
        line: The put statement being parsed.

    Returns:
        An Ignored item saying the statement writes to the log.
    """
    return Ignored(f"{line.word} writes to the log, not to a table")


def _parse_label(reader: Reader, line: Line) -> Ignored:
    """Ignores a label statement, which changes no row.

    Args:
        reader: Reader of the program; unused for a label statement.
        line: The label statement being parsed.

    Returns:
        An Ignored item saying the statement names no value.
    """
    return Ignored(f"{line.word} names no value and changes no row")


def retained_sizes(item: Retain) -> dict[str, int]:
    """Gives the text length a retain statement sets.

    Only a string literal value sets a length; other values give none.

    Args:
        item: The Retain item read from a retain statement.

    Returns:
        Each retained name in lower case to its text length, at least 1.
    """
    return {
        name.lower(): max(1, len(value.name))
        for name, value in item.names
        if isinstance(value, exp.Literal) and value.is_string
    }


def _parse_retain(reader: Reader, line: Line) -> Retain:
    """Reads a retain statement into names and their values.

    Args:
        reader: Reader of the program; unused for a retain statement.
        line: The retain statement being parsed.

    Returns:
        A Retain of the names, each with its value or none.

    Raises:
        Refused: a retain statement that keeps every variable, or whose values
            are not literals placed after their names.
    """
    toks, i = line.toks, 1
    names: list[tuple[str, exp.Expression | None]] = []
    unset = 0
    while i < len(toks):
        if NAME.fullmatch(toks[i].text):
            first = toks[i].text
            last = toks[i + 2].text if i + 2 < len(toks) else ""
            if last and toks[i + 1].text == "-" and NAME.fullmatch(last):
                numbered = sas_sql_text.name_range(first, last)
                names += [(n, None) for n in numbered]
                i += 3
                continue
            names.append((first, None))
            i += 1
            continue
        end = i + 2 if toks[i].text in {"-", "+"} else i + 1
        value = expression(line, i, end)
        inner = value.this if isinstance(value, exp.Neg) else value
        if unset == len(names) or not isinstance(
            inner, (exp.Literal, exp.Null)
        ):
            raise Refused("a retain statement that is not names and values")
        names[unset:] = [(n, value) for n, _ in names[unset:]]
        unset, i = len(names), end
    if not names:
        raise Refused("a retain statement that keeps every variable")
    return Retain(names)


INFILE_OPTIONS = {
    "dsd",
    "dlm",
    "delimiter",
    "missover",
    "truncover",
    "firstobs",
    "flowover",
}


def _parse_infile(reader: Reader, line: Line) -> Infile:
    """Reads an infile statement into its source and options.

    The statement is refused unless an input statement reads the data.

    Args:
        reader: Reader whose lines show whether an input statement exists.
        line: The infile statement being parsed.

    Returns:
        An Infile of the source path and its options.

    Raises:
        Refused: no input statement in the program, a missing file, a file that
            is not quoted, an unknown option, or an option whose value is not a
            literal.
    """
    toks = line.toks
    if not any(other.word == "input" for other in reader.lines):
        raise Refused("the infile statement is not translated")
    if len(toks) < 2:
        raise Refused("an infile statement with no file")
    first = toks[1]
    if first.kind == "STRING_LITERAL":
        source = first.text[1:-1]
    elif first.text.lower() in ("datalines", "cards"):
        source = "datalines"
    else:
        raise Refused(f"the infile {first.text}, which is not a quoted path")
    options: dict[str, str] = {}
    i = 2
    while i < len(toks):
        name = toks[i].text.lower()
        if name not in INFILE_OPTIONS:
            raise Refused(f"the infile option {toks[i].text}")
        if i + 1 < len(toks) and toks[i + 1].kind == "ASSIGN":
            if i + 2 >= len(toks):
                raise Refused(f"the infile option {name}= with no value")
            value = toks[i + 2]
            if value.kind not in ("STRING_LITERAL", "INTEGER_LITERAL"):
                raise Refused(f"the infile option {name}={value.text}")
            options[name] = value.text.strip("'\"")
            i += 3
        else:
            options[name] = ""
            i += 1
    return Infile(source, options)


# instream data lines are padded to this many columns
CARD = 80
CHAR_INFORMAT = re.compile(r"\$char(\d+)\.", re.I)


def _column_input(toks: list) -> Input | None:
    """Reads column-pointer input, or None for other input.

    Each item is an @ column, a name and a $ informat with a width, repeated.

    Args:
        toks: The tokens of the input statement, with its keyword.

    Returns:
        An Input of the fields and their columns, or None when not column
        input.
    """
    fields, columns = [], []
    for i in range(1, len(toks), 4):
        item = toks[i : i + 4]
        if len(item) != 4 or item[0].text != "@":
            return None
        at, name, informat = (t.text for t in item[1:])
        width = CHAR_INFORMAT.fullmatch(informat)
        if not at.isdigit() or not NAME.fullmatch(name) or not width:
            return None
        start, size = int(at), int(width.group(1))
        if not (start > 0 and size > 0 and start + size - 1 <= CARD):
            return None
        fields.append((name, True))
        columns.append((start, size))
    return Input(fields, columns) if fields else None


def _parse_input(reader: Reader, line: Line) -> Input:
    """Reads a list or column input statement into its fields.

    Only list input of names, with $ for text, and column input are read.

    Args:
        reader: Reader of the program; unused for an input statement.
        line: The input statement being parsed.

    Returns:
        An Input of the fields, each with whether it is text.

    Raises:
        Refused: an item that is not a plain name, an input statement with no
            variable, or a variable named twice.
    """
    toks, fields, i = line.toks, [], 1
    by_column = _column_input(toks)
    if by_column:
        return _checked(by_column)
    while i < len(toks):
        if not NAME.fullmatch(toks[i].text):
            raise Refused(
                f"the input statement item {toks[i].text}: only list input "
                "of names, with $ for text, is read"
            )
        text = i + 1 < len(toks) and toks[i + 1].kind == "DOLLAR"
        fields.append((toks[i].text, text))
        i += 2 if text else 1
    if not fields:
        raise Refused("an input statement with no variable")
    return _checked(Input(fields))


def _checked(found: Input) -> Input:
    """Refuses an input statement that names a variable twice.

    Args:
        found: The Input to check.

    Returns:
        The same Input, once no variable is named twice.

    Raises:
        Refused: an input statement that names a variable twice.
    """
    names = [n.lower() for n, _ in found.fields]
    if len(set(names)) != len(names):
        raise Refused("an input statement that names a variable twice")
    return found


# the `4` forms differ only in ending at `;;;;`, which the lexer sees to
DATA_LINES = tuple(
    f"{word}{four};"
    for word in ("datalines", "cards", "lines")
    for four in ("", "4")
)


def _parse_datalines(reader: Reader, line: Line) -> Datalines:
    """Reads the data lines that follow a datalines statement.

    Args:
        reader: Reader of the program; unused for data lines.
        line: The datalines statement and the lines after it.

    Returns:
        A Datalines of the lines between the statement and its end.

    Raises:
        Refused: a statement that is not datalines or cards.
    """
    toks = line.toks
    if toks[0].text.lower() not in DATA_LINES:
        raise Refused(f"{toks[0].text.rstrip(';')} data lines")
    # with no data lines the next token is the closing semicolons
    body = toks[1].text if len(toks) > 1 else ""
    if not body.strip(";"):
        body = ""
    return Datalines(body.split("\n")[1:-1] if body else [])


PARSERS: dict[str, Callable[[Reader, Line], object]] = {
    "infile": _parse_infile,
    "input": _parse_input,
    **dict.fromkeys(DATA_LINES, _parse_datalines),
    "retain": _parse_retain,
    "set": _parse_set,
    "merge": _parse_merge,
    "update": _parse_merge,
    "by": _parse_by,
    "call": _parse_call,
    "if": _parse_if,
    "do": _parse_do,
    "select": _parse_select,
    "output": _parse_output,
    "delete": _parse_delete,
    "keep": _parse_keep,
    "drop": _parse_drop,
    "rename": _parse_rename,
    "where": _parse_where,
    "length": _parse_length,
    "attrib": _parse_attrib,
    "format": _parse_format,
    "array": lambda _, line: parse_array(line),
    "put": _parse_put,
    "putlog": _parse_put,
    "label": _parse_label,
    "informat": _parse_format,
}


# for `parser/pdv`, which reads the same lines in its own way
assignment = _assignment
closing = _closing
condition_and_rest = _condition_and_rest
listed_names = _names
parts = _parts
take_table = _table


def set_in_every_block(body: list) -> list:
    """Finds column assignments that every output block repeats.

    Where every OUTPUT stands in its own top-level IF .. THEN DO block, these
    are the assignments of the columns each block sets before it writes and
    nothing reads earlier. There the conditions choose rows only. Takes the
    nodes of either reader, which share their names.

    Args:
        body: The nodes of one program body, from either reader.

    Returns:
        The Assign nodes whose conditions only choose rows, or an empty list
        when the shape does not hold.
    """

    def kind(node: object) -> str:
        """The class name of a node, for telling node kinds apart.

        Args:
            node: the node whose kind is wanted

        Returns:
            the name of the node's class
        """
        return type(node).__name__

    blocks = [
        node
        for node in body
        if kind(node) == "If"
        and not node.other
        and any(kind(n) == "Output" for n in node.then)
    ]
    nodes = list(_nodes(body))
    inside = [n for block in blocks for n in block.then]
    written = sum(kind(n) == "Output" for n in nodes)
    if written < 2 or written != sum(kind(n) == "Output" for n in inside):
        return []
    if any(kind(n) == "Jump" for n in nodes):
        return []
    names: set | None = None
    for block in blocks:
        first = [kind(n) for n in block.then].index("Output")
        here = {
            n.name.lower()
            for n in block.then[:first]
            if kind(n) == "Assign"
            and n.index is None
            and not getattr(n, "adds", False)
        }
        names = here if names is None else names & here
    ids = {id(n) for n in inside}
    names -= _names_read(n for n in nodes if id(n) not in ids)
    for block in blocks:
        unset = set(names)
        for node in block.then:
            names -= _names_read(_nodes([node])) & unset
            if kind(node) == "Assign":
                unset.discard(node.name.lower())
    return [
        n for n in inside if kind(n) == "Assign" and n.name.lower() in names
    ]


def _nodes(body: list) -> Iterator[object]:
    """Yields every node in body, then the nodes nested in it.

    Descends into list-valued fields of dataclass nodes, so each statement is
    seen once.

    Args:
        body: the statements to walk, in order

    Yields:
        each node in body, followed by the nodes inside it
    """
    for node in body:
        yield node
        for part in vars(node).values():
            if isinstance(part, list):
                yield from _nodes([n for n in part if is_dataclass(n)])


def _names_read(nodes: Iterable[object]) -> set[str]:
    """Collects the lowercased column names that the nodes read.

    Args:
        nodes: the statement nodes whose expressions are searched

    Returns:
        the lowercased names of every column referenced by the nodes
    """
    return {
        column.name.lower()
        for node in nodes
        for part in vars(node).values()
        for one in (part if isinstance(part, list) else [part])
        if isinstance(one, exp.Expression)
        for column in one.find_all(exp.Column)
    }
