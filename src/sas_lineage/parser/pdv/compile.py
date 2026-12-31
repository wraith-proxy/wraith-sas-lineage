"""A step's statements as a tree, and what SAS settles before row one.

The statements are a tree of nodes. Before the first row, SAS settles the
variables, their order and what each table read holds.
"""

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field

from sqlglot import exp

from sas_lineage.parser.extractors.var_lists import covers, written_out
from sas_lineage.parser.pdv.hashes import (
    MAKES_ONE,
    RETURNED,
    HashReader,
)
from sas_lineage.translator import column_text
from sas_lineage.translator import data_step_parse as lines
from sas_lineage.translator.column_text import CALL
from sas_lineage.translator.dataset_options import (
    PAIR,
    harmless,
    split_options,
)
from sas_lineage.translator.one_value import UNKNOWN
from sas_lineage.translator.refused import Refused
from sas_lineage.translator.sas_sql_text import (
    SPECIAL_LISTS,
    VARIABLE_RANGE,
    expand_table_ranges,
    name_range,
)
from sas_lineage.translator.statements import is_global
from sas_lineage.translator.steps import Statement, library_of
from sas_lineage.translator.sysfunc_text import BESIDE_HOPS

# _cmd_ and _msg_ belong to a window
AUTOMATIC = {"_n_", "_error_", "_cmd_", "_msg_"}
# the line INPUT read, in the expressions of a step that reads a file
BUFFER = "sas_input_buffer_"
# the elements the arrays of one step may have between them
ELEMENTS = 10_000
IGNORED = frozenset("label file error list lostcard infile".split())
QUOTED = re.compile(r"""'[^']*'|"[^"]*\"""")
DECLARES = re.compile(r"\s*(?:array|keep|drop|rename|label)\b", re.I)
DECLARED = frozenset("length format informat".split())
# what PUT names that is no variable
NOT_NAMED = SPECIAL_LISTS | {
    "_page_",
    "_blankpage_",
    "_infile_",
    "_odsfields_",
}
RANGE_BY_POSITION = re.compile(r"\b([A-Za-z_]\w*)\s*-\s*-\s*([A-Za-z_]\w*)\b")
# an `of` list with such a range, or a quoted text to pass over
POSITIONS = re.compile(
    rf"{QUOTED.pattern}|(\bof\b[^'\"()=;]*?--[^'\"()=;]*)", re.I
)
# what a statement may name that holds no column of a table
NO_COLUMN = re.compile(r"\b_(?:error|iorc|infile)_(?!\w)", re.I)
INPUT_BUFFER = re.compile(r"\b_infile_(?!\w)", re.I)
INFILE_VARIABLES = re.compile(
    r"\b(?:end|eov|length|column|col|line|filename)\s*=\s*([A-Za-z_]\w*)", re.I
)
# what stands beside the names in INPUT and PUT
BESIDE_NAMES = re.compile(
    r"""'[^']*'|"[^"]*"             # a text
    |\$?[A-Za-z_]\w*\.(?:\d+)?       # a format
    |\$\d+\.\d*
    |[@#+]\s*[A-Za-z_]\w*           # a pointer held in a variable
    |\b\d+\s*-\s*\d+              # columns
    |\b\d\w*|\.\d+|-[lrc]\b""",
    re.I | re.X,
)


@dataclass
class Options:
    """Dataset options that narrow a table as it is read."""

    keep: list[str] | None = None
    drop: list[str] = field(default_factory=list)
    rename: dict[str, str] = field(default_factory=dict)  # old: new
    where: list[str] = field(default_factory=list)
    in_name: str = ""


class InOrder(list):
    """Every column of a table, in the order SAS has them."""


@dataclass
class Read:
    """A table as one statement reads it, with `columns` mapping names.

    `columns` maps the name the step sees to the column of the table.
    """

    library: str
    name: str
    known: bool
    columns: dict[str, str]
    options: Options
    maybe: list[str] = field(default_factory=list)
    # `columns` are all there are, in SAS's order
    ordered: bool = False
    # under `if 0`: it gives the step columns, and no value
    silent: bool = False


@dataclass
class Out:
    """An output table a step writes, with its options."""

    library: str
    name: str
    options: Options


@dataclass
class Node:
    """Base for one translated statement in a step's body."""

    statement: Statement


@dataclass
class Assign(Node):
    """A node for an assignment to one variable."""

    name: str
    value: exp.Expression
    index: exp.Expression | None = None
    adds: bool = False  # a sum statement, or `substr(x, ...) =`


@dataclass
class If(Node):
    """A node for an IF statement and its two branches."""

    cond: exp.Expression
    then: list
    other: list
    # statements the condition is also written in: a SELECT with a value
    heads: tuple[Statement, ...] = ()


@dataclass
class Subset(Node):
    """A node for a condition that drops rows failing it."""

    cond: exp.Expression


@dataclass
class Jump(Node):
    """A node for a jump that skips or ends code."""

    kind: str


@dataclass
class Goto(Node):
    """A node for a GOTO to a label."""

    label: str


@dataclass
class Label(Node):
    """A node for a label that GOTO statements can name."""

    name: str


@dataclass
class Loop(Node):
    """A node for a DO loop and its controls."""

    index: str | None
    starts: list
    stop: exp.Expression | None
    by: exp.Expression | None
    check: list  # what runs before each test of the condition
    while_: exp.Expression | None
    until: exp.Expression | None
    body: list


@dataclass
class Table(Node):
    """A node for a SET, MERGE or similar table read."""

    how: str
    sources: list[Read]


@dataclass
class Output(Node):
    """A node for an OUTPUT statement and its tables."""

    tables: list[int] | None
    reads: list = field(default_factory=list)


@dataclass
class Input(Node):
    """A node for an INPUT statement and the names it reads."""

    names: list[str]
    # the (library, table) the values are read from, or each INFILE's
    source: tuple | dict | None


@dataclass
class Infile(Node):
    """A node for an INFILE statement and its source."""

    source: tuple  # the (library, table) later INPUT statements read


@dataclass
class Call(Node):
    """A node for a CALL routine that sets values."""

    routine: str
    targets: list[str]
    values: list


@dataclass
class Step:
    """Everything learned about one DATA step while it is read.

    A Step is built up while a DATA step's statements are read. Its body holds
    the translated nodes, and the other fields record names, arrays, hashes,
    retained variables and anything that limits what the translator can be sure
    of.
    """

    outputs: list[Out] = field(default_factory=list)
    body: list = field(default_factory=list)
    names: dict = field(default_factory=dict)  # lower: as first written
    exists: set = field(default_factory=set)
    automatic: set = field(default_factory=lambda: set(AUTOMATIC))
    assigned: set = field(default_factory=set)
    arrays: dict = field(default_factory=dict)
    hidden: set = field(default_factory=set)  # _temporary_ elements
    retained: set = field(default_factory=set)
    retain_all: bool = False
    initial: dict = field(default_factory=dict)
    by: set = field(default_factory=set)
    keep: list[str] | None = None
    drop: list[str] = field(default_factory=list)
    rename: dict = field(default_factory=dict)
    hashes: dict = field(default_factory=dict)
    iterators: dict = field(default_factory=dict)
    reads: list = field(default_factory=list)
    prefixed: bool = False
    # array over prefix lists: (prefixes, tables read by then)
    prefix_arrays: dict = field(default_factory=dict)
    open_prefixes: tuple = ()  # more columns may start so
    doubted: set = field(default_factory=set)  # such names, not elements
    input_from: tuple | None = None
    unread: tuple | None = None  # a WHERE whose names are not known
    wide: set = field(default_factory=set)  # arrays of several dimensions
    found: set = field(default_factory=set)  # what a hash hands back
    held: set = field(default_factory=set)  # names a listed table may give
    loose: set = field(default_factory=set)  # only RETAIN names them
    explicit: bool = False  # an OUTPUT, REPLACE or REMOVE statement
    partial: bool = False  # some row may leave the step early
    feeds_rows: bool = False  # it reads rows, so it runs more than once

    def mention(self, name: str, exists: bool = True) -> str:
        """Records a name as a step variable, lowercased.

        Automatic variables, special lists and arrays are not recorded. The
        name is marked as existing unless `exists` is false.

        Args:
            name: the variable name as written
            exists: whether the name is known to exist in the data

        Returns:
            the lowercased name.
        """
        low = name.lower()
        if (
            low not in self.automatic | SPECIAL_LISTS
            and low not in self.arrays
        ):
            self.names.setdefault(low, name)
            if exists:
                self.exists.add(low)
        return low


def _fits(elements: int, room: int) -> None:
    """Refuses array elements beyond the room left.

    Checked before the elements are made, since each one becomes a variable.

    Args:
        elements: number of array elements about to be made.
        room: number of variables still allowed.

    Raises:
        Refused: when there are more elements than room.
    """
    if elements > room:
        raise Refused("arrays too large to follow")


def _range_size(first: str, last: str) -> int:
    """Counts the names in a numbered variable range.

    Args:
        first: first variable name in the range, such as x1.
        last: last variable name in the range, such as x9.

    Returns:
        how many names the range covers, or 0 when the names are not a range.
    """
    a = VARIABLE_RANGE.fullmatch(first)
    b = VARIABLE_RANGE.fullmatch(last)
    return int(b[2]) - int(a[2]) + 1 if a and b else 0


_LEAVE = re.compile(r"\bleave\s*;?\s*$", re.I)
# a variable and what compares it, before the value that stands there
_COMPARED = re.compile(
    r"\b[a-z_]\w*\s*(?:[\^~]?=|[<>]=?|\b(?:eq|ne|lt|le|gt|ge)\b|\bin\s*\()"
    r"""\s*["']?$""",
    re.I,
)


def compile_step(
    statements: list[Statement],
    columns_of: Callable[[str, str], list[str] | None],
    at: list[Statement],
    input_from: tuple[str, str] | None = None,
    members: set[str] | None = None,
    proven: set[str] | None = None,
) -> Step:
    """Reads a DATA step's statements into a Step record.

    Refuses steps whose code the translator cannot follow exactly, such as a
    GOTO, a label that no GOTO names, or an assignment to the input buffer.

    Args:
        statements: the DATA step's statements, in order.
        columns_of: looks up the columns of a table given its library and name,
            or None when the table is unlisted.
        at: one-cell list that is set to the statement being read.
        input_from: the library and table the step reads, if known.
        members: names the step's members may reference, if known.
        proven: names already proven to exist, if known.

    Returns:
        the Step record built from the statements.

    Raises:
        Refused: when the step's code uses something the translator cannot
            follow.
    """
    reader = _Reader(statements, columns_of, at, members, proven)
    reader.step.input_from = input_from
    reader.header()
    reader.step.body = reader.block(top=True)
    if any(isinstance(n, Goto) for n in _nodes(reader.step.body)):
        raise Refused("the goto statement")
    # reached by something else, like `eof=`: not code a return ends
    if reader.labels - reader.targets:
        raise Refused("a label that no goto names")
    if BUFFER in reader.step.assigned:
        raise Refused("an assignment to the input buffer")
    _check_prefix_arrays(reader.step)
    reader.settle()
    return reader.step


class _Reader(HashReader):
    """Walks a DATA step's statements one at a time.

    Holds the reading state that compile_step uses, such as labels, jump
    targets, and flags for loops and constant tests.
    """

    def __init__(
        self,
        statements: Iterable[Statement],
        columns_of: Callable[[str], list[str] | None],
        at: list[Statement | None],
        members: set[str] | None = None,
        proven: dict[str, str] | None = None,
    ) -> None:
        """Sets up a reader over one DATA step's statements.

        A LEAVE makes the translator refuse the step, so only the one-value
        reading may take it: a value compared with a variable is let in, and
        `doubts_of` flags the columns chosen by it. Elsewhere the value may
        name what is read, or decide what a constant test runs.

        Args:
            statements: the statements of the step, in code order
            columns_of: the lookup that gives a table's columns, if known
            at: a one-cell list where the current statement is kept
            members: the member names, if known
            proven: the values already proven, if any

        Returns:
            None.
        """
        self.members = members
        self.proven = proven
        self.statements = list(statements)
        self.columns_of = columns_of
        self.at = at
        self.pos = 0
        self.step = Step()
        self.labels: set[str] = set()
        self.targets: set[str] = set()  # the labels a GOTO names
        self.unsized: set[str] = set()  # arrays with no size stated
        self.over = False  # inside a `do over`
        self.never = False  # inside an `if 0`
        self.silent: set = set()  # the statements that name such a table
        # A LEAVE is what the translator refuses, so no other reader takes
        # the step: a value compared with a variable is let in, and
        # `doubts_of` flags the columns chosen by it. Elsewhere the value
        # may name what is read, or decide what a constant test runs.
        self.one_value = any(_LEAVE.search(s.text) for s in self.statements)

    def next(self) -> tuple[Statement, lines.Line] | None:
        """Gives the next statement and its line, or None.

        A statement whose macro value is in doubt is refused, except where the
        doubt is said beside the hops or the one-value reading allows it.

        Returns:
            the statement and its line, or None at the end of the statements.

        Raises:
            Refused: a statement's macro value is in doubt in a way that is not
                allowed.
        """
        if self.pos >= len(self.statements):
            return None
        statement = self.statements[self.pos]
        self.pos += 1
        self.at[0] = statement
        # an unconfirmed reading is said beside the hops, not instead
        if any(
            why not in BESIDE_HOPS
            and not (
                self.one_value
                and why.startswith(UNKNOWN)
                and _COMPARED.search(statement.text[:at])
            )
            for at, why in statement.doubted
        ):
            raise Refused("a macro value that is in doubt")
        return statement, lines.make_line(statement)

    def peek(self) -> str:
        """The first word of the next statement, lowercased.

        Returns:
            that word without its semicolon, or an empty string when there is
            none.
        """
        if self.pos >= len(self.statements):
            return ""
        words = self.statements[self.pos].text.split()
        return words[0].lower().rstrip(";") if words else ""

    def header(self) -> None:
        """Reads the DATA statement and its output tables.

        Consumes the DATA statement and records its output tables on the step.

        Raises:
            Refused: the step is not a DATA step, its DATA statement names no
                table, or it has an option that is not read.
        """
        _, line = self.next()
        if line.word != "data":
            raise Refused("not a DATA step")
        toks, i = line.toks, 1
        while i < len(toks):
            if toks[i].kind == "KW_NULL_DATASET":
                i += 1
                continue
            if toks[i].kind == "SLASH":
                if toks[i + 1].text.lower() != "view":
                    raise Refused("an option of the data statement")
                break
            tables, i, text = self._data_sets(line, i)
            self.step.outputs += [
                Out(library, name, self._options(text))
                for library, name in tables
            ]
        if len(toks) == 1:
            raise Refused("a data statement that names no table")

    def block(self, top: bool = False) -> list:
        """Reads one block of statements up to its closing END.

        Args:
            top: whether this is the outermost block of the step

        Returns:
            the nodes read, with GOTOs written as branches where they can be.

        Raises:
            Refused: an END with no DO at the top level, or a DO that is never
                closed by END.
        """
        nodes: list = []
        while (found := self.next()) is not None:
            statement, line = found
            if line.word == "end" and len(line.toks) == 1:
                if top:
                    raise Refused("an end statement with no do")
                return _without_gotos(nodes)
            if line.word in {"run", "quit"} and len(line.toks) == 1:
                continue
            if line.word in lines.DATA_LINES:
                self.pos = len(self.statements)
                break
            nodes += self.statement(statement, line)
        if not top:
            raise Refused("a do statement that is never closed by end")
        return _without_gotos(nodes)

    # one statement -----------------------------------------------------

    def statement(self, statement: Statement, line: lines.Line) -> list:
        """Turns one statement into the nodes it stands for.

        Handles labels and method calls on hash objects, then the statement
        itself.

        Args:
            statement: the statement being read
            line: the parsed line of the statement

        Returns:
            the nodes the statement stands for, which may be none.

        Raises:
            Refused: an INFILE or FILE statement that names a label by EOF or
                HEADER.
        """
        if not line.toks:
            return []
        if line.word in {"infile", "file"} and any(
            word.text.lower() in {"eof", "header"} and sign.text == "="
            for word, sign in zip(line.toks, line.toks[1:])
        ):
            raise Refused(f"a label named by the {line.word} statement")
        if len(line.toks) > 1 and line.toks[1].kind == "COLON":
            if re.fullmatch(r"[a-z_]\w*", line.word):
                self.labels.add(line.word)
                label = [Label(statement, line.word)]
                rest = line.after(2)
                if not rest.toks or rest.word in {"run", "quit"}:
                    return label
                return label + self.statement(statement, rest)
        effects: list = []
        if self.step.hashes and line.word not in {"declare", "dcl"}:
            line, effects = self._methods(statement, line)
            if line.text().strip() == RETURNED:
                return effects
        return effects + self._plain(statement, line)

    def _plain(self, statement: Statement, line: lines.Line) -> list:
        """Turns a plain statement into the nodes it stands for.

        Handles PUT and similar lines, INPUT, assignments and ignored
        statements, then dispatches by the statement word.

        Args:
            statement: the statement being read
            line: the parsed line of the statement

        Returns:
            the nodes the statement stands for.

        Raises:
            Refused: the statement word has no handler.
        """
        if line.word in {"put", "putlog", *DECLARED} and (
            len(line.toks) < 2 or line.toks[1].kind != "ASSIGN"
        ):
            text = line.text(1)
            if line.word == "length":
                text = re.sub(r"(?i)\bdefault\s*=\s*\d+", " ", text)
            for name in _names_in(text):
                self.step.mention(name)
            return []
        if line.word == "input":
            return self._do_input(statement, line)
        line = self._prefixes(line)
        toks, word = line.toks, line.word
        second = toks[1].kind if len(toks) > 1 else ""
        if len(toks) > 2 and toks[0].text.lower() == "substr":
            if second == "LPAREN":
                close = lines.closing(toks, 1)
                if close + 1 < len(toks) and toks[close + 1].kind == "ASSIGN":
                    name = self.step.mention(toks[2].text)
                    self.step.assigned.add(name)
                    value = self._expression(line, close + 2, len(toks))
                    return [Assign(statement, name, value, adds=True)]
        if second == "PLUS" or (
            second in lines.OPENING
            and (close := lines.closing(toks, 1)) + 1 < len(toks)
            and toks[close + 1].kind == "PLUS"
        ):
            return self._sum(statement, line)
        if (made := MAKES_ONE.match(line.text().strip())) and (
            made[1].lower() in self.step.hashes
        ):
            return self._do_declare(statement, line)
        if second == "ASSIGN" or second in lines.OPENING:
            found = self._assign(statement, line)
            if found:
                return found
        if word in IGNORED or is_global(line.text()):
            if word == "infile":
                for name in INFILE_VARIABLES.findall(line.text()):
                    self.step.automatic.add(name.lower())
                if isinstance(self.step.input_from, dict):
                    source = self.step.input_from[statement.index]
                    return [Infile(statement, source)]
            return []
        if word == "attrib":
            for one in lines.attrib_names(line):
                for name in one.names:
                    self.step.mention(name)
            return []
        handler = getattr(self, f"_do_{word}", None)
        if handler is not None:
            return handler(statement, line)
        raise Refused(f"the {word} statement")

    def _assign(self, statement: Statement, line: lines.Line) -> list:
        """Returns the Assign for one assignment statement.

        Args:
            statement: the Statement that holds the line
            line: the parsed line that assigns to a variable or array element

        Returns:
            a list with one Assign, or an empty list if the line is not an
            assignment

        Raises:
            Refused: an assignment to a name the tool cannot follow, such as an
                automatic variable or a whole array
        """
        if line.toks[0].text == RETURNED:
            if "_error_" not in statement.text.lower():
                raise Refused("an assignment to an automatic variable")
        mark = lines.assignment(line)
        if mark is None:
            return []
        name = line.toks[0].text
        index = None
        if mark.index is not None:
            if name.lower() not in self.step.arrays:
                raise Refused(f"{name}(...) = of no array")
            index = self._mentioned(mark.index)
            name = name.lower()
            self.step.assigned.update(self.step.arrays[name])
        elif name.lower() in self.step.arrays:
            raise Refused(f"an assignment to the array {name} as a whole")
        else:
            name = self.step.mention(name)
            self.step.assigned.add(name)
        value = self._mentioned(mark.value)
        return [Assign(statement, name.lower(), value, index)]

    def _sum(self, statement: Statement, line: lines.Line) -> list:
        """Returns the Assign for one sum statement.

        Args:
            statement: the Statement that holds the line
            line: the parsed line of the sum statement

        Returns:
            a list with one Assign that adds the value to its target

        Raises:
            Refused: a sum into an element of a name that is not an array
        """
        toks = line.toks
        name, at, index = toks[0].text.lower(), 2, None
        if toks[1].kind != "PLUS":
            close = lines.closing(toks, 1)
            if name not in self.step.arrays:
                raise Refused(f"{name}(...) + of no array")
            index = self._expression(line, 2, close)
            members = self.step.arrays[name]
            at = close + 2
        else:
            members = [self.step.mention(toks[0].text)]
        self.step.assigned.update(members)
        self.step.retained.update(members)
        value = self._expression(line, at, len(toks))
        return [Assign(statement, name, value, index, adds=True)]

    def _expression(self, line: lines.Line, i: int, j: int) -> exp.Expression:
        """Returns the expression in part of a line, noting its names.

        Args:
            line: the parsed line the expression is in
            i: index of the first token of the expression
            j: index just past its last token

        Returns:
            the expression, with each column name it uses noted in the step
        """
        found = lines.expression(line, i, j)
        return self._mentioned(found)

    def _prefixes(self, line: lines.Line) -> lines.Line:
        """Line with `of x:` lists and shorthand written out.

        Writes out `of x:` lists, unsized arrays, input buffers, return names,
        wide arrays and positional ranges before the statement is read.

        Args:
            line: the parsed line to rewrite

        Returns:
            the line with its `of x:` lists and other shorthand written out

        Raises:
            Refused: a variable list that names no known variable
        """
        text = line.text()
        if self.unsized and not DECLARES.match(text):
            for name in self.unsized:
                text = self._element(text, name)
            line = lines.make_line_of(text)
            text = line.text()
        if self.step.input_from and INPUT_BUFFER.search(text):
            self.step.automatic.add(BUFFER)
            text = INPUT_BUFFER.sub(BUFFER, text)
            line = lines.make_line_of(text)
        if NO_COLUMN.search(text):
            self.step.automatic.add(RETURNED)
            text = NO_COLUMN.sub(RETURNED, text)
            line = lines.make_line_of(text)
        for name in self.step.wide:
            found = re.compile(
                rf"\b({name})\s*[\[(]([^\[\]()]*,[^\[\]()]*)[\])]", re.I
            )
            if found.search(text):
                text = found.sub(r"\1[sum(\2)]", text)
                line = lines.make_line_of(text)
        if POSITIONS.search(text):
            text = POSITIONS.sub(self._positions, text)
            line = lines.make_line_of(text)
        if not re.search(r"\bof\b[^'\"]*?\w:", text, re.I):
            return line

        def listed(found: re.Match[str]) -> str:
            """Lists the known variables that start with a prefix.

            Marks the step as using a name prefix, so later checks allow for
            columns the tool does not know by name.

            Args:
                found: The match whose first group is the name prefix, as
                    written in the code.

            Returns:
                The existing variables that start with the prefix, joined by
                spaces.

            Raises:
                Refused: when no existing variable starts with the prefix.
            """
            start = found.group(1).lower()
            names = [n for n in self.step.names if n in self.step.exists]
            names = [n for n in names if n.startswith(start)]
            if not names:
                raise Refused(f"the variable list {found.group()}")
            self.step.prefixed = True
            return " ".join(names)

        return lines.make_line_of(re.sub(r"\b([A-Za-z_]\w*):", listed, text))

    def _positions(self, found: re.Match) -> str:
        """Writes out `a--c` in an `of` list when order is known.

        The step's first statement must read one table of known order, so
        nothing comes before its columns.

        Args:
            found: the match of one `a--c` range in the line

        Returns:
            the range written out as names, or the matched text unchanged
        """
        reads = self.step.reads
        if (
            found[1] is None
            or len(reads) != 1
            or not reads[0].ordered
            or self.statements[1].text.split()[0].lower() != "set"
        ):
            return found[0]
        return _written_between(list(reads[0].columns), found[0])

    def _ranges(self, text: str) -> str:
        """Writes out `a--c` ranges whose order is certain.

        Args:
            text: the line text to rewrite

        Returns:
            the text with each range written out where its order is certain
        """
        if not RANGE_BY_POSITION.search(text):
            return text
        return _written_between(self._order(), text)

    def _order(self) -> list[str]:
        """Variables of the step in the order SAS holds them.

        Reads the statements before this one, stopping at the first that may
        make its variables in an order not followed here.

        Returns:
            the variable names in the order SAS holds them, up to the first
            unsure statement
        """
        order: dict[str, None] = {}
        reads = self.step.reads
        for at, statement in enumerate(self.statements[1 : self.pos - 1]):
            line = lines.make_line(statement)
            second = line.toks[1].kind if len(line.toks) > 1 else ""
            if second == "ASSIGN":
                # names it makes on the right would follow the target
                mark = lines.assignment(line)
                if mark is None or mark.index is not None:
                    break
                used = {
                    c.name.lower() for c in mark.value.find_all(exp.Column)
                }
                if not used <= order.keys() | self.step.automatic:
                    break
                order[line.toks[0].text.lower()] = None
            elif line.word == "set" and at == 0 and reads[0].ordered:
                order.update(dict.fromkeys(reads[0].columns))
                if len(reads) > 1:
                    break
            elif line.word == "length":
                text = re.sub(r"(?i)\bdefault\s*=\s*\d+", " ", line.text(1))
                order.update(dict.fromkeys(map(str.lower, _names_in(text))))
            elif line.word == "input" and not re.search("[@#]", line.text()):
                read = _names_in(line.text(1))
                order.update(dict.fromkeys(map(str.lower, read)))
            elif line.word not in {"keep", "drop", "rename", "label"}:
                break
        return list(order)

    def _element(self, text: str, name: str) -> str:
        """Writes the element at _I_ for a bare unsized array name.

        SAS reads the bare name of an array with no size as that element at
        this point.

        Args:
            text: the line text to rewrite
            name: the name of an array with no size

        Returns:
            the text with the bare array name written as its element at _I_

        Raises:
            Refused: the name of an element of the array is read by vname or
                vlabel
        """
        bare = rf"(?<![\w.]){name}(?![\w.]|\s*[\[({{])"
        if re.search(rf"\b(?:vname|vlabel)\s*\(\s*{bare}", text, re.I):
            raise Refused(f"the name of an element of the array {name}")
        whole = rf"\b(?:do\s+over|of|(?:dim|hbound|lbound)\s*\()\s*{bare}"
        return re.sub(
            rf"({QUOTED.pattern}|{whole})|{bare}",
            lambda found: found[1] or f"{name}{{_i_}}",
            text,
            flags=re.I,
        )

    def _do_over(self, statement: Statement, line: lines.Line) -> list:
        """Returns the Loop for a do over statement over an array.

        Args:
            statement: the Statement that holds the do over line
            line: the parsed do over line

        Returns:
            a list with one Loop over the members of the array

        Raises:
            Refused: a do over statement that names no known array, or one
                inside another do over
        """
        name = line.toks[2].text.lower() if len(line.toks) == 3 else ""
        known = name in self.step.arrays and name not in self.step.wide
        if not known or self.over:
            raise Refused("a do over statement")
        unsized = self.unsized
        self.over, self.unsized = True, unsized | {name}
        self.step.automatic.add("_i_")
        body = self.block()
        self.over, self.unsized = False, unsized
        count = exp.Literal.number(len(self.step.arrays[name]))
        first = [exp.Literal.number(1)]
        return [
            Loop(statement, "_i_", first, count, None, [], None, None, body)
        ]

    def _mentioned(self, tree: exp.Expression) -> exp.Expression:
        """Notes each column named in an expression on the step.

        Args:
            tree: the expression whose columns are noted

        Returns:
            the same expression, unchanged
        """
        for column in tree.find_all(exp.Column):
            name = column.name
            if name.lower().startswith(lines.EDGE):
                name = name.split("_", 2)[2]
            if name.lower() != RETURNED:
                self.step.mention(name)
        return tree

    # words ---------------------------------------------------------------

    def _do_if(self, statement: Statement, line: lines.Line) -> list:
        """Returns the If chain for an if statement and its else.

        Args:
            statement: the Statement that holds the if line
            line: the parsed if line

        Returns:
            a list holding the If chain, or a Subset when the line has no then
        """
        then_at, rest = lines.condition_and_rest(line)
        if then_at is None:
            self.step.partial = True
            cond = self._expression(line, 1, len(line.toks))
            return [Subset(statement, cond)]
        # a chain of `else if` is read in a loop: it may be very long
        chain = []
        while True:
            cond = self._expression(line, 1, then_at)
            around, self.never = self.never, self.never or _is_zero(cond)
            then = self._branch(statement, line.after(rest))
            self.never = around
            chain.append((statement, cond, then))
            other: list = []
            if self.peek() != "else":
                break
            statement, line = self.next()
            line = line.after(1)
            # a hash method in a condition takes the ordinary way
            if line.word == "if" and not self.step.hashes:
                line = self._prefixes(line)
                then_at, rest = lines.condition_and_rest(line)
                if then_at is not None:
                    continue
            other = self._branch(statement, line)
            break
        for start, cond, then in reversed(chain):
            other = [If(start, cond, then, other)]
        return other

    def _branch(self, statement: Statement, line: lines.Line) -> list:
        """Returns the statements of one branch, or none if empty.

        Args:
            statement: the Statement that holds the branch
            line: the parsed branch line, empty if there is none

        Returns:
            the statements of the branch, or an empty list
        """
        if not line.toks:
            return []
        return self.statement(statement, line)

    def _do_select(self, statement: Statement, line: lines.Line) -> list:
        """Returns the If chain for a select statement.

        With no otherwise, a row that nothing matches ends the step.

        Args:
            statement: the Statement that holds the select line
            line: the parsed select line

        Returns:
            a list with the If chain for the when branches of the select

        Raises:
            Refused: a select statement with a clause other than when or
                otherwise, or one never closed by end
        """
        selector = None
        if len(line.toks) > 1:
            selector = self._expression(line, 1, len(line.toks))
        whens: list = []
        # with no `otherwise`, a row that nothing matches ends the step
        other: list = [Jump(statement, "stop")]
        while (found := self.next()) is not None:
            at, following = found
            toks = following.toks
            if following.word == "end" and len(toks) == 1:
                heads = () if selector is None else (statement,)
                for start, cond, body in reversed(whens):
                    other = [If(start, cond, body, other, heads)]
                return other
            if following.word == "otherwise":
                other = self._branch(at, following.after(1))
                continue
            if following.word != "when" or len(toks) < 2:
                raise Refused("a select statement with more than when")
            close = lines.closing(toks, 1)
            values = [
                self._expression(following, i, j)
                for i, j in lines.parts(toks, 2, close)
            ]
            if selector is not None:
                cond = exp.In(this=selector.copy(), expressions=values)
            else:
                cond = values[0]
                for value in values[1:]:
                    cond = exp.or_(cond, value)
            whens.append(
                (at, cond, self._branch(at, following.after(close + 1)))
            )
        raise Refused("a select statement that is never closed by end")

    def _do_do(self, statement: Statement, line: lines.Line) -> list:
        """Returns the Loop for a do statement, or its block.

        Args:
            statement: the Statement that holds the do line
            line: the parsed do line

        Returns:
            the statements of a bare do block, or a list with one Loop

        Raises:
            Refused: a do statement whose index the step does not read
        """
        toks = line.toks
        if len(toks) == 1:
            return self.block()
        if len(toks) > 1 and toks[1].text.lower() == "over":
            return self._do_over(statement, line)
        index, stop, by, while_, until = None, None, None, None, None
        check: list = []
        starts: list = []
        i = 1
        if len(toks) > 2 and toks[2].kind == "ASSIGN":
            index = toks[1].text.lower()
            if index not in self.step.automatic:
                self.step.mention(toks[1].text)
                self.step.assigned.add(index)
            i = 3
        depth, marks = 0, []
        for k in range(i, len(toks)):
            kind, word = toks[k].kind, toks[k].text.lower()
            if kind in lines.OPENING:
                depth += 1
            elif kind in lines.CLOSING:
                depth -= 1
            elif depth == 0 and (
                word in {"to", "by", "while", "until"} or kind == "COMMA"
            ):
                marks.append((k, word))
        pieces = [(i - 1, "start"), *marks, (len(toks), "")]
        for (k, word), (end, _) in zip(pieces, pieces[1:], strict=False):
            if k + 1 == end and word == "start":
                continue
            if word in {"while", "until"}:
                value, check = self._condition(statement, line, k + 1, end)
                if word == "while":
                    while_ = value
                else:
                    until = value
                continue
            if index is None:
                raise Refused("a do statement that is not read")
            value = self._expression(line, k + 1, end)
            if word in {"start", ","}:
                starts.append(value)
            elif word == "to":
                stop = value
            else:
                by = value
        if len(starts) > 1:
            stop = None  # a list of values: it runs, and no more is said
        body = self.block()
        return [
            Loop(
                statement, index, starts, stop, by, check, while_, until, body
            )
        ]

    def _condition(
        self, statement: Statement, line: lines.Line, i: int, j: int
    ) -> tuple[exp.Expression, list]:
        """Returns a condition from part of a line, and its effects.

        Hash methods in the condition are read apart, and their effects are
        returned with it.

        Args:
            statement: the Statement that holds the line
            line: the parsed line the condition is in
            i: index of the first token of the condition
            j: index just past its last token

        Returns:
            the condition expression, and the hash-method effects it needs
        """
        part = lines.make_line_of(line.text(i, j))
        effects: list = []
        if self.step.hashes:
            part, effects = self._methods(statement, part)
        return self._expression(part, 0, len(part.toks)), effects

    def _jump(self, statement: Statement, line: lines.Line) -> list:
        """Returns the Jump for a bare delete, return, stop or abort.

        Args:
            statement: the Statement that holds the jump line
            line: the parsed line, which is a bare jump

        Returns:
            a list with one Jump of the matching kind

        Raises:
            Refused: a jump statement with more after the keyword
        """
        if len(line.toks) != 1:
            raise Refused(f"a {line.word} statement with more after it")
        if line.word in {"delete", "return", "stop", "abort"}:
            self.step.partial = True
        kind = "stop" if line.word == "abort" else line.word
        return [Jump(statement, kind)]

    _do_delete = _do_return = _do_stop = _do_abort = _jump
    _do_leave = _do_continue = _jump

    def _do_goto(self, statement: Statement, line: lines.Line) -> list:
        """Returns the Goto to a label, and records its target.

        Args:
            statement: the Statement that holds the goto line
            line: the parsed goto line

        Returns:
            a list with one Goto naming the label

        Raises:
            Refused: a goto statement with more than a label after it
        """
        if len(line.toks) != 2:
            raise Refused("the goto statement")
        self.targets.add(line.toks[1].text.lower())
        return [Goto(statement, line.toks[1].text.lower())]

    def _do_go(self, statement: Statement, line: lines.Line) -> list:
        """Returns the Goto for a go to statement.

        Args:
            statement: the Statement that holds the go to line
            line: the parsed go to line

        Returns:
            a list with one Goto naming the label

        Raises:
            Refused: a go statement that is not a go to with one label
        """
        if len(line.toks) != 3 or line.toks[1].text.lower() != "to":
            raise Refused("the go statement")
        self.targets.add(line.toks[2].text.lower())
        return [Goto(statement, line.toks[2].text.lower())]

    def _do_output(
        self, statement: Statement, line: lines.Line, remove: bool = False
    ) -> list:
        """Returns the Output for an output statement.

        The step is marked explicit, and an output with no table named covers
        every output table of the step.

        Args:
            statement: the Statement that holds the output line
            line: the parsed output line
            remove: passed by the caller for a remove output; this method does
                not read it

        Returns:
            a list with one Output naming the tables it writes, or None for all
            of them

        Raises:
            Refused: an output to a table the step does not name
        """
        self.step.explicit = True
        toks, i, tables = line.toks, 1, []
        while i < len(toks):
            table, i = lines.take_table(line, i)
            wanted = (library_of(table.library), table.name)
            found = [
                k
                for k, o in enumerate(self.step.outputs)
                if (o.library, o.name) == wanted
            ]
            if not found:
                raise Refused("output to a table the step does not name")
            tables += found
        return [Output(statement, tables or None)]

    _do_replace = _do_output

    def _do_remove(self, statement: Statement, line: lines.Line) -> list:
        """Marks the step explicit and partial, and makes no hop.

        Args:
            statement: the Statement that holds the remove line
            line: the parsed remove line

        Returns:
            an empty list, since a remove makes no hop
        """
        self.step.explicit = self.step.partial = True
        return []

    def _do_by(self, statement: Statement, line: lines.Line) -> list:
        """Records the BY variables a DATA step sorts by.

        Names given with the words descending and notsorted are not recorded as
        variables.

        Args:
            statement: The statement the BY line belongs to.
            line: The BY line, as tokens.

        Returns:
            Always an empty list, since BY adds no hop.
        """
        for tok in line.toks[1:]:
            if tok.text.lower() not in {"descending", "notsorted"}:
                self.step.by.add(self.step.mention(tok.text, False))
        return []

    def _do_where(self, statement: Statement, line: lines.Line) -> list:
        """Notes a WHERE clause and the columns it reads.

        The step is partial, since its rows may be cut. An expression the
        parser cannot read is kept as unread, with the reason.

        Args:
            statement: The statement the WHERE line belongs to.
            line: The WHERE line, as tokens.

        Returns:
            Always an empty list, since WHERE adds no hop.
        """
        self.step.partial = True
        try:
            self._expression(line, 1, len(line.toks))
        except Refused as why:
            self.step.unread = statement, why
        return []

    def _do_keep(self, statement: Statement, line: lines.Line) -> list:
        """Records the variables a KEEP statement keeps.

        Names from several KEEP statements add up. KEEP _all_ changes nothing.

        Args:
            statement: The statement the KEEP line belongs to.
            line: The KEEP line, as tokens.

        Returns:
            Always an empty list, since KEEP adds no hop.
        """
        names = self._list(self._ranges(line.text(1)))
        if names is not None:
            self.step.keep = (self.step.keep or []) + names
        return []

    def _do_drop(self, statement: Statement, line: lines.Line) -> list:
        """Records the variables a DROP statement removes.

        Names from several DROP statements add up.

        Args:
            statement: The statement the DROP line belongs to.
            line: The DROP line, as tokens.

        Returns:
            Always an empty list, since DROP adds no hop.

        Raises:
            Refused: DROP _all_ is refused, since the columns it drops cannot
                be known.
        """
        names = self._list(self._ranges(line.text(1)))
        if names is None:
            raise Refused("drop _all_")
        self.step.drop += names
        return []

    def _do_rename(self, statement: Statement, line: lines.Line) -> list:
        """Records the new names a RENAME statement gives.

        Each old name maps to its new name in the step.

        Args:
            statement: The statement the RENAME line belongs to.
            line: The RENAME line, as tokens.

        Returns:
            Always an empty list, since RENAME adds no hop.
        """
        self.step.rename.update(_renames(line.text(1)))
        return []

    def _list(self, text: str) -> list[str] | None:
        """Turns a variable list into lowercase names.

        Args:
            text: The variable list as written in the code.

        Returns:
            The lowercase names, or None for _all_.

        Raises:
            Refused: The list cannot be written out as names.
        """
        if text.strip().lower() == "_all_":
            return None
        names = written_out(text)
        if names is None:
            raise Refused(f"the variable list {' '.join(text.split())}")
        return [n.lower() for n in names]

    def _do_retain(self, statement: Statement, line: lines.Line) -> list:
        """Records the variables a RETAIN statement keeps.

        A value written after names sets their starting value, which the trail
        must follow.

        Args:
            statement: The statement the RETAIN line belongs to.
            line: The RETAIN line, as tokens.

        Returns:
            Always an empty list, since RETAIN adds no hop.

        Raises:
            Refused: RETAIN over a special or prefix variable list, whose names
                are not known.
        """
        toks, i = line.toks, 1
        if len(toks) == 1:
            self.step.retain_all = True
        waiting: list = []
        while i < len(toks):
            tok = toks[i]
            if tok.kind == "DOT" or tok.text.startswith("."):
                self._initial(statement, waiting)
                waiting = []
                letter = toks[i + 1] if i + 1 < len(toks) else None
                special = letter and letter.start == tok.stop
                i += 2 if tok.text == "." and special else 1
                continue
            if tok.kind == "LPAREN":
                i = lines.closing(toks, i) + 1
                self._initial(statement, waiting)
                waiting = []
                continue
            if i + 2 < len(toks) and toks[i + 1].kind == "MINUS":
                if lines.NAME.fullmatch(tok.text):
                    waiting += name_range(tok.text, toks[i + 2].text)
                    i += 3
                    continue
            if tok.text.lower() in SPECIAL_LISTS:
                self.step.retain_all = True
                i += 1
                continue
            if tok.text.lower() in self.step.arrays:
                waiting += self.step.arrays[tok.text.lower()]
            elif lines.NAME.fullmatch(tok.text):
                waiting.append(tok.text)
            elif tok.text.lower().startswith("_") or tok.text.endswith(":"):
                raise Refused("a retain statement over a variable list")
            else:  # a value, for the names before it
                self._initial(statement, waiting)
                waiting = []
                i += 2 if tok.text in {"-", "+"} else 1
                continue
            low = self.step.mention(waiting[-1], False)
            self.step.retained.add(low)
            i += 1
        for name in waiting:
            self.step.retained.add(self.step.mention(name, False))
        return []

    def _initial(self, statement: Statement, names: list[str]) -> None:
        """Records starting values for retained variables.

        Each name is marked retained and is given the statement that sets its
        start.

        Args:
            statement: The statement that gives the starting value.
            names: The variables the starting value applies to.
        """
        for name in names:
            low = self.step.mention(name)
            self.step.retained.add(low)
            self.step.initial[low] = statement

    def _do_array(self, statement: Statement, line: lines.Line) -> list:
        """Records an ARRAY and the variables its elements name.

        Elements count against a fixed limit that the step must stay within.
        Temporary arrays are kept out of the output.

        Args:
            statement: The statement the ARRAY line belongs to.
            line: The ARRAY line, as tokens.

        Returns:
            Always an empty list, since ARRAY adds no hop.

        Raises:
            Refused: For an array the parser cannot follow, such as one with no
                elements or with an index variable of its own.
        """
        toks = line.toks
        if len(toks) < 3:
            raise Refused("an array statement with no elements")
        name = toks[1].text.lower()
        # without a size the elements listed are all there are
        sized = toks[2].kind in lines.OPENING
        close = lines.closing(toks, 2) if sized else 1
        i, count, initial = close + 1, int(sized), False
        sizes = [t for t in toks[3:close] if t.kind != "COMMA"]
        if not sized:
            self.unsized.add(name)
            self.step.automatic.add("_i_")
        elif len(sizes) == 1 and re.match(r"[A-Za-z_]", sizes[0].text):
            raise Refused("an array with an index variable of its own")
        if len(sizes) > 1:
            self.step.wide.add(name)
        for size in sizes:
            count *= int(size.text) if size.text.isdigit() else 0
        held = sum(map(len, self.step.arrays.values()))
        room = ELEMENTS - held
        _fits(count, room)
        if i < len(toks) and toks[i].kind == "DOLLAR":
            i += 1
        if i < len(toks) and toks[i].kind == "INTEGER_LITERAL":
            i += 1
        if any(t.kind == "COLON" for t in toks[i:]):
            self._mention_proven()
        members: list[str] = []
        temporary = False
        prefixes: list[str] = []
        while i < len(toks):
            tok = toks[i]
            word = tok.text.lower()
            if tok.kind == "LPAREN":
                i, initial = lines.closing(toks, i) + 1, True
            elif word == "_temporary_":
                temporary, i = True, i + 1
            elif word.startswith("_") and word.endswith("_"):
                raise Refused(f"an array over {word}")
            elif i + 2 < len(toks) and toks[i + 1].kind == "MINUS":
                first, last = tok.text, toks[i + 2].text
                _fits(len(members) + _range_size(first, last), room)
                members += name_range(first, last)
                i += 3
            elif i + 1 < len(toks) and toks[i + 1].kind == "COLON":
                members += [
                    n
                    for n in self.step.names
                    if n in self.step.exists and n.startswith(word)
                ]
                prefixes.append(word)
                i += 2
            else:
                members.append(lines.listed_names([tok])[0])
                i += 1
        if prefixes:
            members = list(dict.fromkeys(m.lower() for m in members))
            self.step.prefix_arrays[name] = prefixes, len(self.step.reads)
        _fits(len(members), room)
        if temporary:
            members = [f"{name}__{k}" for k in range(1, count + 1)]
        elif not members and not prefixes:
            members = [f"{toks[1].text}{k}" for k in range(1, count + 1)]
        if not (members or prefixes) or (count and count != len(members)):
            raise Refused("an array whose members are not listed")
        lows = [self.step.mention(m, not temporary) for m in members]
        self.step.arrays[name] = lows
        if temporary:
            self.step.hidden.update(lows)
            self.step.retained.update(lows)
        if initial:
            self.step.retained.update(lows)
            for low in lows:
                self.step.initial[low] = statement
        return []

    def _mention_proven(self) -> None:
        """Proven columns of a table with unlisted ones are step variables.

        So a name prefix takes those under it.
        """
        for read in self.step.reads:
            if read.known or not self.proven:
                continue
            options = read.options
            for name in sorted(self.proven(read.library, read.name)):
                if name in options.rename or covers(options.drop, name):
                    continue
                if options.keep is None or covers(options.keep, name):
                    self.step.mention(name)

    def _do_call(self, statement: Statement, line: lines.Line) -> list:
        """Records the variables a CALL routine writes.

        Only routines that write variables, or write nothing, are followed.

        Args:
            statement: The statement the CALL line belongs to.
            line: The CALL line, as tokens.

        Returns:
            A Call for the routine, with the variables it writes and the values
            it is given.

        Raises:
            Refused: For a routine the parser does not follow, or a writing
                call that names no variable.
        """
        toks = line.toks
        if len(toks) < 2:
            raise Refused("a call statement")
        routine = toks[1].text.lower()
        spans = []
        if len(toks) > 3 and toks[2].kind == "LPAREN":
            spans = lines.parts(toks, 3, lines.closing(toks, 2))
        writes = {"missing", "sortn", "sortc", "cats", "catt", "catx"}
        if routine not in writes | lines.CALLS_THAT_WRITE_NOTHING:
            raise Refused(f"call {routine}")
        targets: list[str] = []
        values: list = []
        first = 1 if routine == "catx" else 0
        for k, (i, j) in enumerate(spans):
            listed = None
            if j - i > 1 and toks[i].text.lower() == "of":
                listed = column_text.list_names(line.text(i + 1, j).strip())
            if listed is None:
                trees = [self._expression(line, i, j)]
            else:
                trees = [
                    self._mentioned(exp.column(n))
                    if n.lower() not in self.step.arrays
                    else exp.column(n)
                    for n in listed
                ]
            values += trees
            if routine not in writes:
                continue
            if routine in {"cats", "catt", "catx"} and k != first:
                continue
            found = [
                c.name.lower()
                for tree in trees
                for c in tree.find_all(exp.Column)
            ]
            if not found:
                raise Refused(f"call {routine} of no variable")
            for name in found:
                targets += self.step.arrays.get(name, [name])
        self.step.assigned.update(targets)
        return [Call(statement, routine, targets, values)]

    def _do_input(self, statement: Statement, line: lines.Line) -> list:
        """Records the variables an INPUT statement reads.

        Without a table to name, the names come from the text alone. The step
        is marked as one whose rows come from input.

        Args:
            statement: The statement the INPUT line belongs to.
            line: The INPUT line, as tokens.

        Returns:
            An Input for the variables read.
        """
        if self.step.input_from is None:  # no table to name: names only
            for name in re.findall(r"[@#+]\s*([A-Za-z_]\w*)", line.text(1)):
                self.step.mention(name)
            read = _names_in(line.text(1))
        else:
            read = _input_names(line.text(1))
        names = [self.step.mention(n) for n in read]
        self.step.assigned.update(names)
        self.step.feeds_rows = True
        return [Input(statement, names, self.step.input_from)]

    # the tables read ----------------------------------------------------

    def _do_set(self, statement: Statement, line: lines.Line) -> list:
        """Records the tables a SET statement reads.

        Args:
            statement: The statement the SET line belongs to.
            line: The SET line, as tokens.

        Returns:
            A Table for the tables read.
        """
        return self._table(statement, line, "set")

    def _do_merge(self, statement: Statement, line: lines.Line) -> list:
        """Records the tables a MERGE statement reads.

        Args:
            statement: The statement the MERGE line belongs to.
            line: The MERGE line, as tokens.

        Returns:
            A Table for the tables read.
        """
        return self._table(statement, line, "merge")

    def _do_update(self, statement: Statement, line: lines.Line) -> list:
        """Records the tables an UPDATE statement reads.

        Args:
            statement: The statement the UPDATE line belongs to.
            line: The UPDATE line, as tokens.

        Returns:
            A Table for the tables read.
        """
        return self._table(statement, line, "update")

    def _do_modify(self, statement: Statement, line: lines.Line) -> list:
        """Records the table a MODIFY statement changes.

        Its master table must have known columns and be the table the step
        names as output.

        Args:
            statement: The statement the MODIFY line belongs to.
            line: The MODIFY line, as tokens.

        Returns:
            A Table for the table modified.
        """
        return self._table(statement, line, "modify")

    def _table(self, statement: Statement, line: lines.Line, how: str) -> list:
        """Records the tables read by a SET, MERGE, UPDATE or MODIFY.

        Options that create variables, such as END= or IN=, add those names to
        the step.

        Args:
            statement: The statement the line belongs to.
            line: The line holding the statement, as tokens.
            how: The statement keyword: set, merge, update or modify.

        Returns:
            A Table for the statement's sources.

        Raises:
            Refused: For an option the parser does not know, a statement with
                no table, an update or modify of more than two tables, or a
                modify of a table whose columns are not known or that the step
                does not name.
        """
        toks, i, sources = line.toks, 1, []
        while i < len(toks):
            if i + 2 < len(toks) and toks[i + 1].kind == "ASSIGN":
                option = toks[i].text.lower()
                if option not in {
                    "end", "nobs", "point", "indsname", "curobs",
                }:  # fmt: skip
                    raise Refused(f"the {how} option {option}=")
                name = toks[i + 2].text.lower()
                self.step.automatic.add(name)
                self.step.names.pop(name, None)
                i += 3
                continue
            tables, i, text = self._data_sets(line, i, listed=True)
            sources += [
                self._read(library, name, self._options(text))
                for library, name in tables
            ]
        if not sources:
            raise Refused(f"a {how} statement with no table")
        if how in {"update", "modify"} and len(sources) > 2:
            raise Refused(f"a {how} statement of three tables")
        self.step.reads += sources
        self.step.feeds_rows = True
        if how == "modify":
            master = sources[0]
            if not master.known:
                raise Refused("modify of a table whose columns are not known")
            if any(
                (o.library, o.name) != (master.library, master.name)
                for o in self.step.outputs
            ):
                raise Refused("modify of a table the step does not name")
        return [Table(statement, how, sources)]

    def _data_sets(
        self, line: lines.Line, i: int, listed: bool = False
    ) -> tuple[list[tuple[str, str]], int, str]:
        """Reads the table names at a position in a line.

        Takes the tables at the position: one table, a numbered range or, where
        listed, the tables with one prefix.

        Args:
            line: The line being read.
            i: The token position of the first table name.
            listed: Whether a prefix may stand for several tables.

        Returns:
            The (library, name) pairs, the position after them, and the option
            text written after them.

        Raises:
            Refused: For a list of tables that cannot be read, or for a table
                named _last_ or _data_.
        """
        toks = line.toks
        table, end = lines.take_table(line, i)
        text = ""
        tables = [table]
        if end < len(toks) and toks[end].kind == "MINUS":
            _, end = lines.take_table(line, end + 1)
            written = line.text(i, end)
            names = expand_table_ranges(written).split()
            if names == written.split():
                raise Refused("a list of tables")
            tables = [
                lines.Name(library.lower(), name.lower(), name)
                for library, _, name in (n.rpartition(".") for n in names)
            ]
        if listed and end < len(toks) and toks[end].kind == "COLON":
            tables = self._with_prefix(table)
            end += 1
        if end < len(toks) and toks[end].kind in {"COLON", "MINUS"}:
            raise Refused("a list of tables")
        if end < len(toks) and toks[end].kind == "LPAREN":
            close = lines.closing(toks, end)
            text = line.text(end + 1, close)
            end = close + 1
        for table in tables:
            if table.name in {"_last_", "_data_"}:
                raise Refused(f"the table {table.name}")
        names = [(library_of(t.library), t.name) for t in tables]
        return names, end, text

    def _with_prefix(self, prefix: lines.Name) -> list:
        """Lists the tables that share a prefix in one library.

        Refused when the tables under the prefix cannot be known for certain.

        Args:
            prefix: The library and name stem a table is read under.

        Returns:
            Names for each table found under the prefix.

        Raises:
            Refused: The tables with one prefix are not certain.
        """
        library = library_of(prefix.library)
        found = self.members and self.members(library, prefix.name)
        if not found:
            raise Refused("the tables with one prefix, which are not certain")
        return [lines.Name(library, name, name) for name in found]

    def _options(self, text: str) -> Options:
        """Reads the data set options written on a table.

        Options that change nothing the trail depends on are accepted.

        Args:
            text: The text inside the parentheses after a table.

        Returns:
            The options found, with their keep, drop, rename, where and in
            values.

        Raises:
            Refused: For a data set option the parser does not know, or drop=
                of _all_.
        """
        found = Options()
        for option, value in split_options(text):
            low = option.lower()
            inner = value.strip()
            if inner.startswith("(") and inner.endswith(")"):
                inner = inner[1:-1]
            if low == "keep":
                found.keep = self._list(inner)
            elif low == "drop":
                names = self._list(inner)
                if names is None:
                    raise Refused("drop=_all_")
                found.drop += names
            elif low == "rename":
                found.rename.update(_renames(inner))
            elif low == "where":
                self.step.partial = True
                try:
                    found.where += lines.columns_read(inner)[0]
                except Refused as why:
                    self.step.unread = self.at[0], why
            elif low == "in":
                found.in_name = inner.lower()
                self.step.automatic.add(found.in_name)
                self.step.names.pop(found.in_name, None)
            elif low in {"obs", "firstobs"}:
                self.step.partial = True
            elif not harmless(low, value, True):
                raise Refused(f"the data set option {low}=")
        return found

    def _read(self, library: str, name: str, options: Options) -> Read:
        """Records one table read and the columns it has.

        Columns come from the columns export. Without one, a keep= list stands
        in for them, and renamed names are added for an unknown table.

        Args:
            library: The library the table is in.
            name: The table name.
            options: The data set options the table is read with.

        Returns:
            The Read of the table, with its columns after keep=, drop= and
            rename=.

        Raises:
            Refused: rename= gives a name that another column already has.
        """
        given = self.columns_of(library, name)
        known = given is not None
        if given is None and options.keep is not None:
            if not any(k.endswith(":") for k in options.keep):
                given, known = options.keep, True
        columns = {}
        for column in given or ():
            low = column.lower()
            if options.keep is not None and not covers(options.keep, low):
                continue
            if covers(options.drop, low):
                continue
            seen = options.rename.get(low, column)
            if seen.lower() in columns:
                raise Refused("rename= gives a name another column has")
            columns[seen.lower()] = column
            self.step.mention(seen)
        ordered = isinstance(given, InOrder)
        read = Read(
            library,
            name,
            known,
            columns,
            options,
            silent=self.never,
            ordered=ordered,
        )
        if self.never:
            self.silent.add(self.at[0])
        if not known:
            for old, new in options.rename.items():
                columns[self.step.mention(new)] = old
        return read

    # after the last statement -------------------------------------------

    def _only_declared(self) -> set[str]:
        """Lists columns under `if 0` that no other statement uses.

        A column the code uses has a value from somewhere, as any variable that
        no statement sets, so only the unused declared columns are left out of
        that set.

        Returns:
            The declared columns, under `if 0`, that no other statement names.
        """
        used = {
            word.lower()
            for s in self.statements
            if s not in self.silent
            for word in re.findall(r"[A-Za-z_]\w*", s.text)
        }
        declared = {n for r in self.step.reads if r.silent for n in r.columns}
        return declared - used

    def settle(self) -> None:
        """Works out what a table with unknown columns holds.

        A name the step names and no statement gives a value is held by the
        table only if the table may hold it. Where a statement gives the value,
        or another table read may hold it, the table is treated as possibly
        holding it.

        Raises:
            Refused: when a hash column has no defining statement, a name
                prefix covers columns that are not known, or a variable list
                cannot be resolved. An unread input's recorded error is also
                raised.
        """
        step = self.step
        giving = [r for r in step.reads if not r.silent]
        step.held = {n for r in giving if r.known for n in r.columns}
        step.held |= self._only_declared()
        unknown = [r for r in giving if not r.known]
        if all(r.known for r in step.reads):
            if step.found - step.exists:
                raise Refused("a hash column that no statement defines")
            return
        for name in step.found:
            step.mention(name)
        if step.unread:
            self.at[0] = step.unread[0]
            raise step.unread[1]
        if step.prefixed:
            raise Refused("a name prefix over columns that are not known")
        named = [*(step.keep or ()), *step.drop, *step.rename]
        for out in step.outputs:
            options = out.options
            named += [*(options.keep or ()), *options.drop, *options.rename]
        for read in unknown:
            named += [*(read.options.where), *(read.options.keep or ())]
        new_names = {v.lower() for v in step.rename.values()}
        for name in named:
            if not name.endswith(":") and name not in new_names:
                step.mention(name, False)
        no_column = step.exists | step.hidden | step.initial.keys()
        loose = step.retained - no_column - step.by
        loose -= {n.lower() for n in named}
        if len(giving) < len(step.reads):
            step.exists |= step.names.keys() - step.hidden
            step.loose |= loose
        prefixes = [p for of, _ in step.prefix_arrays.values() for p in of]
        step.open_prefixes = tuple(dict.fromkeys(prefixes))
        step.doubted = _not_elements(step, step.open_prefixes)
        tables = {(r.library, r.name) for r in unknown}
        for read in unknown:
            options = read.options
            renamed = {n.lower() for n in options.rename.values()}
            for name in list(step.names):
                if name in renamed or name in step.hidden:
                    continue
                if name in options.rename or covers(options.drop, name):
                    continue
                if options.keep is not None:
                    if not covers(options.keep, name):
                        continue
                if name in step.doubted:
                    read.maybe.append(name)
                elif name in step.by or (
                    len(tables) == 1
                    and name not in step.assigned
                    and name not in step.initial
                    and name not in step.held
                ):
                    read.columns[name] = step.names[name]
                else:
                    read.maybe.append(name)
                step.exists.add(name)
                step.loose |= loose & {name}


def _not_elements(step: Step, prefixes: Iterable[str]) -> set:
    """Names under the prefixes that are no array element.

    Args:
        step: the step whose names and prefix arrays are checked
        prefixes: the name prefixes to look under

    Returns:
        the names under those prefixes that are elements of no prefix array.
    """
    elements = {m for n in step.prefix_arrays for m in step.arrays[n]}
    return {
        n
        for n in step.names
        if n.startswith(tuple(prefixes)) and n not in elements
    }


def _check_prefix_arrays(step: Step) -> None:
    """Refuses prefix arrays the tool cannot follow safely.

    How many elements a prefix array has, and in which order, is not known. So
    it is followed only where each element is set from itself in a `do i = 1 to
    dim(v)`, and nothing else looks at the array.

    Args:
        step: the step whose prefix arrays are checked

    Raises:
        Refused: the array is read before use, looped over in another form,
            used outside its loops, or its possible names are read or set.
    """
    for name, (prefixes, reads) in step.prefix_arrays.items():
        if not reads or len(step.reads) != reads:
            raise Refused("an array over a name prefix before a read")
        inside: list = []
        indices: set = set()
        for loop in _nodes(step.body):
            if not (isinstance(loop, Loop) and _over(loop, name)):
                continue
            body = list(_nodes(loop.body))
            inside += [loop, *body]
            indices.add(loop.index)
            for node in body:
                if isinstance(node, If):
                    ok = _element_wise(step, [node.cond], name, loop.index)
                else:
                    ok = (
                        isinstance(node, Assign)
                        and node.name == name
                        and not node.adds
                        and getattr(node.index, "name", "") == loop.index
                        and _element_wise(step, [node.value], name, loop.index)
                    )
                if not ok:
                    raise Refused(f"the loop over the prefix array {name}")
        for node in _nodes(step.body):
            if node in inside:
                continue
            used = {
                str(getattr(one, "name", "") or one.this)
                .removeprefix(CALL)
                .lower()
                for part in _parts(node)
                for one in part.walk()
                if isinstance(one, (exp.Column, exp.Bracket, exp.Anonymous))
            }
            if isinstance(node, Assign):
                used.add(node.name)
            if used & {name, *indices}:
                raise Refused(f"a use of the prefix array {name}")
        read = {
            one.name.lower()
            for node in _nodes(step.body)
            for part in _parts(node)
            for one in part.find_all(exp.Column)
        }
        if _not_elements(step, prefixes) & (read | step.assigned):
            raise Refused(f"a name the prefix array {name} may hold")


def _over(loop: Loop, name: str) -> bool:
    """Whether a loop is exactly `do i = 1 to dim(name)`.

    Args:
        loop: the loop statement to test
        name: the array the loop is meant to cover

    Returns:
        True when the loop runs over the array's elements and no more.
    """
    stop = loop.stop
    return (
        isinstance(stop, exp.Anonymous)
        and str(stop.this).removeprefix(CALL).lower() in {"dim", "hbound"}
        and [getattr(e, "name", "").lower() for e in stop.expressions]
        == [name]
        and [e.sql() for e in loop.starts] == ["1"]
        and loop.by is None
        and loop.while_ is None
        and loop.until is None
        and not loop.check
    )


def _element_wise(
    step: Step, trees: Iterable[exp.Expression], name: str, index: str
) -> bool:
    """Whether the array is read only at the loop index.

    Any lag or dif call makes it false.

    Args:
        step: the step whose arrays are checked
        trees: the expressions to check
        name: the array being looped over
        index: the loop index variable

    Returns:
        True when the array is read at the index only, and the index and other
        arrays are not read.
    """
    allowed: list = []
    for tree_ in trees:
        for one in tree_.walk():
            if isinstance(one, exp.Bracket):
                of, at = one.this.name.lower(), one.expressions
            elif isinstance(one, exp.Anonymous):
                of = str(one.this).removeprefix(CALL).lower()
                at = one.expressions
                if re.fullmatch(r"(lag|dif)\d*", of):
                    return False
            else:
                if isinstance(one, exp.Column) and one not in allowed:
                    used = one.name.lower()
                    if used == index or used in step.arrays:
                        parent = one.parent
                        if not (
                            used == name and isinstance(parent, exp.Bracket)
                        ):
                            return False
                continue
            if of in step.arrays:
                if of != name or [getattr(a, "name", "") for a in at] != [
                    index
                ]:
                    return False
                allowed += at
    return True


def _parts(node: object) -> Iterator[exp.Expression]:
    """The SQL expressions held directly by a node.

    Args:
        node: the node whose direct expression fields are listed

    Yields:
        each expression held directly by the node.
    """
    for part in vars(node).values():
        for one in part if isinstance(part, list) else [part]:
            if isinstance(one, exp.Expression):
                yield one


def _written_between(order: list[str], text: str) -> str:
    """Writes each `a--c` range as the variables it spans.

    A range whose ends are not both in `order` is left as written.

    Args:
        order: the variables in their order in the step
        text: the text holding the ranges to write out

    Returns:
        the text with each range whose ends are in the order written as its
        names.
    """

    def written(ends: tuple[str, str, str]) -> str:
        """Expands a range of names into the names it spans.

        Used so a range such as a to b is written out in column order. The
        original text is kept where either end is not a known column, so no
        name is invented.

        Args:
            ends: The matched text, then the first and last names of the range,
                as written.

        Returns:
            The names from the first to the last in column order, joined by
            spaces, or the matched text when an end is unknown or the range is
            empty.
        """
        first, last = ends[1].lower(), ends[2].lower()
        if first not in order or last not in order:
            return ends[0]
        names = order[order.index(first) : order.index(last) + 1]
        return " ".join(names) or ends[0]

    return RANGE_BY_POSITION.sub(written, text)


def _is_zero(cond: exp.Expression) -> bool:
    """Whether a condition is a literal zero, parentheses aside.

    Args:
        cond: the condition expression to test

    Returns:
        True when the condition is the literal 0.
    """
    while isinstance(cond, exp.Paren):
        cond = cond.this
    return isinstance(cond, exp.Literal) and cond.name == "0"


def _names_in(text: str) -> list[str]:
    """The variables an INPUT or PUT statement names.

    Args:
        text: the text of the statement, without its keyword

    Returns:
        the names listed, with ranges like `a-b` expanded.
    """
    text = BESIDE_NAMES.sub(" ", text)
    found: list[str] = []
    for first, last in re.findall(
        r"([A-Za-z_]\w*)(?:\s*-\s*([A-Za-z_]\w*))?", text
    ):
        if last:
            found += name_range(first, last)
        elif first.lower() not in NOT_NAMED:
            found.append(first)
    return found


# one item of an INPUT statement: what is read, or where and how it is read
INPUT_ITEM = re.compile(
    r"""\s+
    |\$?(?!\$?varying)[A-Za-z_]\w*\.\d*  # an informat
    |\$\d*\.\d*|\d+\.\d*
    |(?P<first>[A-Za-z_]\w*)\s*-\s*(?P<last>[A-Za-z_]\w*)
    |(?P<name>[A-Za-z_]\w*)(?![\w.]|\s*=)
    |[@+]\s*\d+|@@?(?=\s*$)|/                  # where the next value is
    |\d+(?:\s*-\s*\d+)?|\.\d+          # columns and decimals
    |[$:&~?]""",
    re.I | re.X,
)


def _nodes(nodes: Iterable[object]) -> Iterator[object]:
    """Every node in a block, nested blocks included.

    Args:
        nodes: the nodes to walk

    Yields:
        each node, followed by the nodes nested inside it.
    """
    for node in nodes:
        yield node
        for name in ("then", "other", "body", "check"):
            yield from _nodes(getattr(node, name, ()))


def _without_gotos(nodes: list) -> list:
    """Writes forward GOTOs as branches and drops labels.

    A GOTO that cannot be written as a branch is left in place for
    `compile_step` to refuse.

    Args:
        nodes: the statement nodes of one block

    Returns:
        the nodes with branchable GOTOs written as branches and labels removed.
    """
    for i in reversed(range(len(nodes))):
        node, goto, arm = nodes[i], nodes[i], ""
        if isinstance(node, If):
            ends = [
                name
                for name in ("then", "other")
                if getattr(node, name)
                and isinstance(getattr(node, name)[-1], Goto)
            ]
            if len(ends) != 1:
                continue
            arm = ends[0]
            goto = getattr(node, arm)[-1]
        if not isinstance(goto, Goto):
            continue
        labels = (
            j
            for j in range(i + 1, len(nodes))
            if isinstance(nodes[j], Label) and nodes[j].name == goto.label
        )
        j = next(labels, None)
        if j is None:
            continue
        skipped = nodes[i + 1 : j]
        # an earlier GOTO may land among what is skipped
        wanted = {n.label for n in _nodes(nodes[:i]) if isinstance(n, Goto)}
        if any(isinstance(n, Label) and n.name in wanted for n in skipped):
            continue
        if not arm:
            nodes[i:j] = []
            continue
        other = "other" if arm == "then" else "then"
        setattr(node, arm, getattr(node, arm)[:-1])
        setattr(node, other, getattr(node, other) + skipped)
        nodes[i + 1 : j] = []
    return [n for n in nodes if not isinstance(n, Label)]


def _input_names(text: str) -> list[str]:
    """The variables an INPUT statement reads.

    Any item not in a plainly readable form stops the step. A name may be read
    from text, from a place a variable holds, or by a length a variable holds.

    Args:
        text: the text of the INPUT statement

    Returns:
        the names the statement reads, with ranges expanded.

    Raises:
        Refused: an item of the statement is not in a form that is read.
    """
    found: list[str] = []
    at = 0
    while at < len(text):
        item = INPUT_ITEM.match(text, at)
        if item is None:
            raise Refused("an input statement in a form that is not read")
        if item["name"]:
            found.append(item["name"])
        elif item["first"]:
            found += name_range(item["first"], item["last"])
        at = item.end()
    return found


def _renames(text: str) -> dict[str, str]:
    """Parses a rename list of old=new pairs, else refuses.

    Args:
        text: the text of a rename list

    Returns:
        the old names, lowercased, mapped to their new names.

    Raises:
        Refused: the text is not a list of old=new pairs, or a rename is by
            type.
    """
    pairs = PAIR.findall(text)
    if re.sub(r"\s", "", text) != "".join(f"{a}={b}" for a, b in pairs):
        raise Refused("a rename that is not a list of old=new")
    if any(word.lower() in SPECIAL_LISTS for pair in pairs for word in pair):
        raise Refused("a rename by type")
    return {old.lower(): new for old, new in pairs}
