"""A hand-written DATA step, as `pdv` follows it.

It follows the step in the shapes the user reader works with. A step it
cannot follow is left to the readers of the translated steps, whole, and
the reason is counted.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from sqlglot import exp

from sas_lineage.parser.pdv import Column, Table, Unknown, follow
from sas_lineage.parser.pdv.compile import InOrder
from sas_lineage.parser.stub_trace import trace_data_step
from sas_lineage.parser.user_lineage import AMBIGUOUS, Col, Frame, Walker
from sas_lineage.translator.data_step_input import hidden_name
from sas_lineage.translator.formats import BUILT_IN, read_catalogue
from sas_lineage.translator.sas_sql_text import SPECIAL_LISTS
from sas_lineage.translator.stand_in import unknown_call
from sas_lineage.translator.steps import Step, Stub, TableRef

if TYPE_CHECKING:
    from sas_lineage.translator.steps import Program, Statement

_READS = frozenset({"set", "merge", "update", "modify"})
_TYPED = frozenset("datalines datalines4 cards cards4 lines lines4".split())
# the library of an origin that is a file, named by its path
FILE_INPUT = "file:"
# of an INFILE whose fileref no quoted path settles: its columns have no hop
UNKNOWN_FILE = "fileref:"
_FILEREF = re.compile(r"[a-z_]\w{0,7}\Z", re.I)
# `input(` is the function
_INPUT = re.compile(r"\binput\b(?!\s*\()", re.I)
_INFILE = re.compile(r"""\binfile\s+("[^"]*"|'[^']*'|[^\s;]+)""", re.I)
# a file a variable names, or a variable the line is held in
_UNREAD = re.compile(r"\b(?:filevar|_infile_)\s*=(?!=)", re.I)
# the line as it was read
_BUFFER = re.compile(r"\b_infile_\b", re.I)
# what may make or remove a table where no step shows it
_UNSEEN = re.compile(
    r"[&%][a-z_]|\.\s*output\s*\(|\bcall\s+execute\b|\bdosubl\b"
    r"|\bdrop\s+(?:table|view)\b|^\s*ods\s+output\b|\buser\s*="
    r"|^\s*proc\s+"
    r"(?!(?:sort|sql|print|contents|format(?![^;]*\bcntlout))\b)",
    re.I,
)
# `filename f "path" options;`: an engine would stand before the path
_FILENAME = re.compile(
    r"""^\s*filename\s+([a-z_]\w*)\s+("[^"]*"|'[^']*')?""", re.I
)
_QUOTED = re.compile(r"""'[^']*'|"[^"]*\"""")
_SINGLE_QUOTED = re.compile(r"'[^']*'")
_MACRO = re.compile(r"[&%][A-Za-z_]")
_LOOP = re.compile(
    r"""^((?:(?:'[^']*'|"[^"]*"|[^'"])*\b(?:then|else)\s+)?)"""
    r"do\b(?!\s*[=+]).*$",
    re.I | re.S,
)
NOT_LISTED = "it copies every column of its input, and they are not listed"
_IN_DOUBT = (
    "an array over a name prefix may change it, and the columns of the input "
    "are not known"
)
_LOOKS_UP = re.compile(
    r"\s*(?:(?:declare|dcl)\s+hash\b|if\s+\(?\s*0\s*\)?\s+then\b)", re.I
)
_ROW_TO_ROW = (
    "its value is kept from row to row, so it depends on the order of the rows"
)
# `put(x, name8.)` and `input(x, name.)`; `putc` and `putn` take any name
_FORMAT_NAMED = re.compile(
    r"\b(?:put|input)[cn]?\s*\(.*?,\s*\$?([a-z_](?:\w*[a-z_])?)\d*\.", re.I
)


@dataclass(eq=False)
class Followed:
    """One table of a followed step.

    `step` stands for it where the reader wants a translated step; `original`
    is what the program holds.
    """

    original: Step | Stub
    step: Step
    table: Table
    # the rows typed into a step the translator made no working table of;
    # empty where the step holds its input or reads no single table
    rows: TableRef | tuple[()] | None = None
    today: Frame = field(default_factory=Frame)
    cols: dict[str, Col] = field(default_factory=dict)


def _sql_order(writer: Step | Stub | None) -> bool:
    """Whether the column list of the table `writer` left is in SAS's order.

    That is a PROC SQL `create table` that names every column.

    Args:
        writer: The step that wrote the table, or None.

    Returns:
        True where the column list is in SAS's own order.
    """
    if not isinstance(writer, Step) or writer.appends or writer.existing:
        return False
    tree = writer.tree
    return (
        writer.statements[0].keyword != "data"
        and isinstance(tree, exp.Select)
        and not any(item.is_star for item in tree.selects)
    )


class Follower:
    """The DATA steps of one program, each followed to the columns it writes.

    A step that cannot be followed is counted in `left`, by its reason.
    """

    def __init__(self, walker: Walker, program: Program) -> None:
        """Index the DATA steps of the program by the tables they write.

        Args:
            walker: The walker that knows the columns of the tables.
            program: The program whose DATA steps are followed.
        """
        self.walker = walker
        self.formats = read_catalogue(program.statements)
        program_steps = program.steps
        self.statements = program.statements
        self.steps = program.steps
        # what each FILENAME gives a fileref, in the order of the program
        self.filerefs = [
            (s.index, found[1].lower(), found[2])
            for s in program.statements
            if (found := _FILENAME.match(s.text))
        ]
        # the tables the translator says each DATA step writes
        self.outputs: dict[int, set[tuple[str, str]]] = {}
        # the first of them as it is written, and the working table the
        # translator made for what INPUT reads
        self.first: dict[int, str] = {}
        self.holds: dict[int, tuple[str, str]] = {}
        for s in program_steps:
            own = (s.output.library, s.output.name)
            if isinstance(s, Step) and s.holds_input:
                self.holds[id(s.statements)] = own
                continue
            self.first.setdefault(
                id(s.statements), s.output.written or s.output.name
            )
            self.outputs.setdefault(id(s.statements), set()).add(own)
        self.written = set().union(*self.outputs.values())
        # the step that wrote each table last, of those met so far
        self.writers: dict[tuple[str, str], Step | Stub] = {}
        self.count = 0
        self.left: Counter[str] = Counter()
        # known even where the step is then left to the other readers
        self.only_retained: dict[tuple, tuple[str, ...]] = {}
        # one step that writes several tables is followed once
        self._answers: dict[int, list[Table] | Unknown] = {}

    def answer(self, step: Step | Stub) -> Followed | None:
        """The followed table that `step` stands for, or None.

        The step is recorded as the writer of its table, for the steps that
        read that table after it. A step that holds its input is not followed
        here.

        Args:
            step: A step of the program.

        Returns:
            The followed table, or None where the step is not followed.
        """
        held = isinstance(step, Step) and step.holds_input
        found = None if held else self._answer(step)
        self.writers[step.output.library, step.output.name] = step
        return found

    def _answer(self, step: Step | Stub) -> Followed | None:
        """Follow a DATA step once, and count it if it cannot be followed.

        The first time a step is met it is followed; the answer is kept for
        the later times it is asked for.

        Args:
            step: The step to follow.

        Returns:
            The followed table, or None where the step is not a DATA step or
            cannot be followed.
        """
        statements = step.statements
        if not statements or statements[0].keyword != "data":
            return None
        key = id(statements)
        first = key not in self._answers
        found = self._answers[key] if not first else self._follow(step)
        self._answers[key] = found
        if isinstance(found, Unknown):
            if first:
                self.left[found.why] += 1
            return None
        own = (step.output.library, step.output.name)
        table = next(t for t in found if (t.library, t.name) == own)
        self.count += first
        return Followed(
            step, self._as_step(step, found), table, self._rows(step)
        )

    def _looks_up(self, step: Step | Stub) -> bool:
        """Whether the step reads a format made from a table, or may.

        Its labels are columns of that table, which `pdv` does not see.

        Args:
            step: The step to look at.

        Returns:
            True where a format made from a table is read or may be.
        """
        formats = self.formats
        if not (formats.cntlin or formats.unread):
            return False
        defined = {name for name, _ in formats.defined}
        return any(
            name.lower() not in BUILT_IN and name.upper() not in defined
            for s in _code(step.statements)
            for name in _FORMAT_NAMED.findall(_QUOTED.sub(" ", s.text))
        )

    def _rows(self, step: Step | Stub) -> TableRef | tuple[()] | None:
        """The working table that a step reads its rows from.

        Empty where the step holds its input or has no single table to read;
        None where that table is outside the WORK library.

        Args:
            step: The step whose rows are read.

        Returns:
            The table reference, an empty tuple, or None.
        """
        source = self._input_from(step)
        key = id(step.statements)
        if not isinstance(source, tuple) or key in self.holds:
            return ()
        if source[0] != "work":
            return None
        return TableRef(*source)

    def _follow(self, step: Step | Stub) -> list[Table] | Unknown:
        """The tables a step writes, followed through its statements.

        Where the code may change what the step reads or writes in a way that
        is not worked out, the result is an Unknown with the reason.

        Args:
            step: The step to follow.

        Returns:
            The tables the step writes, or why they cannot be followed.
        """
        statements = step.statements

        def left(why: str) -> Unknown:
            """The Unknown for this step, with the reason it is left.

            Args:
                why: The reason the step cannot be followed.

            Returns:
                The Unknown, which stands at the step's first statement.
            """
            return Unknown(statements[0], why)

        code = _code(statements)
        if any(
            _MACRO.search(_SINGLE_QUOTED.sub(" ", s.text)) for s in code
        ) or (isinstance(step, Stub) and "macro" in step.reason):
            return left("macro code that is not worked out")
        if isinstance(step, Stub) and step.unknown_reads:
            return left("a table whose name is not known")
        if isinstance(step, Step) and (step.appends or step.existing):
            return left("rows added to what a table holds")
        if self._looks_up(step):
            return left("a look-up through a format made from a table")
        input_from = self._input_from(step)
        if isinstance(input_from, str):
            return left(input_from)
        if not input_from and any(
            _BUFFER.search(_QUOTED.sub(" ", s.text)) for s in code
        ):
            return left("the line of an input, with no input statement")
        labels = [step.output.label, *(r.label for r in step.inputs)]
        if any(unknown_call(x) for x in labels):
            return left("a table named at run time")
        words = (w for s in code for w in re.findall(r"\w+", s.text))
        if any(unknown_call(w) for w in words):
            return left("macro code that is not worked out")
        inputs = {(r.library, r.name): r for r in step.inputs}

        def columns_of(library: str, name: str) -> list[str] | InOrder | None:
            """The columns of a table the step reads, in order.

            The order is SAS's own where the table's writer is a PROC SQL step
            that names every column.

            Args:
                library: The library of the table.
                name: The name of the table.

            Returns:
                The columns, or None where they are not all known.
            """
            ref = inputs.get((library, name))
            writer = self.writers.get((library, name))
            if ref is None and (writer or (library, name) not in self.written):
                ref = TableRef(library, name, writer=writer)
            names = None if ref is None else self.walker.known(ref)
            if names is None or any(unknown_call(n) for n in names):
                return None
            made = None if ref is None else ref.writer
            return InOrder(names) if _sql_order(made) else names

        def members(library: str, prefix: str) -> list[str] | None:
            """The WORK tables with a name prefix that stand before the step.

            Args:
                library: The library of the tables.
                prefix: The start of the table names wanted.

            Returns:
                The names, or None where they are not all known.
            """
            return self._members(statements[0].index, library, prefix)

        def proven(library: str, name: str) -> set[str]:
            """The columns the walker knows an input to have, or none.

            Args:
                library: The library of the input.
                name: The name of the input.

            Returns:
                The column names; empty where the input is not known.
            """
            ref = inputs.get((library, name))
            return self.walker.names_in(ref) if ref else set()

        try:
            found = follow(statements, columns_of, input_from, members, proven)
        except Exception as error:
            return left(f"reader failed: {type(error).__name__}")
        if isinstance(found, Unknown):
            return found
        # what such a table passes on, and may hold, the other readers trace
        for t in found:
            own = (id(statements), t.library, t.name)
            self.only_retained[own] = t.only_retained
        # and flag, but not for a look-up in a hash object
        if (
            not all(t.complete and t.inputs_listed for t in found)
            and not isinstance(step, Stub)
            and not any(_LOOKS_UP.match(s.text) for s in code)
        ):
            return left("an input table whose columns are not known")
        if any(unknown_call(c.name) for t in found for c in t.columns):
            return left("a column named at run time")
        # a table of no rows has a shape and no lineage: the readers of
        # the translated step follow it, and where there is none the shape
        # is all there is to say
        if isinstance(step, Step) and not all(t.rows for t in found):
            return left("it writes no row")
        if self.outputs[id(statements)] - {(t.library, t.name) for t in found}:
            return left("a table it does not give")
        return found

    def _members(
        self, before: int, library: str, prefix: str
    ) -> list[str] | None:
        """The WORK tables with `prefix` that stand at the statement `before`.

        They are all made by a step of the program. None where code may have
        made or removed one that no step shows.

        Args:
            before: The index of the statement the tables stand before.
            library: The library of the tables; only WORK has any.
            prefix: The start of the names wanted.

        Returns:
            The names, sorted; None where they are not all known.
        """
        if library != "work" or any(
            _UNSEEN.search(_SINGLE_QUOTED.sub(" ", s.text))
            for s in _code(self.statements)
            if s.index < before
        ):
            return None
        made = {
            s.output.name: None
            for s in self.steps
            if s.statements[0].index < before
            and s.output.library == "work"
            and not (isinstance(s, Step) and s.holds_input)
        }
        if any(unknown_call(n) for n in made):
            return None
        return sorted(n for n in made if n.startswith(prefix))

    def _input_from(
        self, step: Step | Stub
    ) -> tuple[str, str] | dict[int, tuple[str, str] | str] | str | None:
        """The (library, table) INPUT reads from, or why that is not known.

        None for a step with no INPUT. The translator's working table where it
        made one, else the name it would give it, or the file. With several
        files, that of each INFILE by its statement's index.

        Args:
            step: The step whose INPUT is read.

        Returns:
            The table, the file of each INFILE by statement index, the reason
            it is not known, or None.
        """
        code = _code(step.statements)
        texts = [_QUOTED.sub(" ", s.text) for s in code]
        files = [found[1] for s in code if (found := _INFILE.search(s.text))]
        typed = len(code) < len(step.statements)
        if not any(map(_INPUT.search, texts)):
            return "rows that no input reads" if typed or files else None
        if any(map(_UNREAD.search, texts)):
            return "it reads a line or a file a variable holds"
        named = {f for f in files if f.lower() not in _TYPED}
        if not named:
            if not typed:
                return "an input statement with no rows in the code"
        elif typed or len(named) != len(set(files)):
            return "more than one file or rows typed beside one"
        buffer = any(map(_BUFFER.search, texts))
        if len(named) > 1:
            if buffer or id(step.statements) in self.holds:
                return "the line of one of several files"
            sources = {
                s.index: self._file(found[1], step)
                for s in code
                if (found := _INFILE.search(s.text))
            }
            whys = [s for s in sources.values() if isinstance(s, str)]
            return whys[0] if whys else sources
        if buffer and (typed or not named):
            return "the line of rows typed into the step"
        if held := self.holds.get(id(step.statements)):
            return "the line of a file held apart" if buffer else held
        if not named:
            name = hidden_name(self.first[id(step.statements)], True)
            return "work", name.lower()
        return self._file(named.pop(), step)

    def _file(self, path: str, step: Step | Stub) -> tuple[str, str] | str:
        """The table an INFILE of `path` reads, or why that is not known.

        Args:
            path: The quoted path, or the fileref, that the INFILE names.
            step: The step the INFILE is in.

        Returns:
            The library and the file, or the reason it is not known.
        """
        if path[0] not in "\"'":
            path = self._path_of(path, step.statements[0].index)
        if _FILEREF.match(path):
            return UNKNOWN_FILE, path.lower()
        if path[0] not in "\"'" or path[0] == '"' and _MACRO.search(path):
            return "a file that is not named by its path"
        return FILE_INPUT, path[1:-1]

    def _path_of(self, fileref: str, before: int) -> str:
        """The quoted path of `fileref` where the step stands.

        Without a FILENAME before the step that gives one, the fileref itself.

        Args:
            fileref: The fileref an INFILE names.
            before: The index of the statement where the step stands.

        Returns:
            The path, or the fileref.
        """
        path = None
        for index, name, given in self.filerefs:
            if index < before and name == fileref.lower():
                path = given
        return path or fileref

    def _as_step(self, step: Step | Stub, tables: list[Table]) -> Step:
        """`step`, reading every table the followed step takes values from.

        A Stub may not list them all, so the sources are added to its inputs.

        Args:
            step: The step, a Step or a Stub.
            tables: The followed tables, whose columns name their sources.

        Returns:
            A Step that reads the inputs of `step` and each of those sources.
        """
        inputs = list(step.inputs)
        held = {(r.library, r.name) for r in inputs}
        for table in tables:
            for column in table.columns:
                for s in column.sources:
                    if s.library == UNKNOWN_FILE:
                        continue
                    if (s.library, s.table) not in held:
                        held.add((s.library, s.table))
                        inputs.append(TableRef(s.library, s.table))
        if isinstance(step, Step):
            return replace(step, inputs=tuple(inputs))
        return Step(
            step.output,
            tuple(inputs),
            exp.Select(),
            step.statements,
            step.flags,
        )

    def apply(self, followed: Followed, today: Frame) -> Frame:
        """What the steps after this one see of its table.

        `today` is the frame of the translated step, empty for a Stub.

        Args:
            followed: The followed table, whose columns are set here.
            today: The frame of the translated step.

        Returns:
            The frame that the later steps read.
        """
        followed.today = today
        statements = _code(followed.original.statements)
        # a table's own columns may be known in another case than the
        # code writes them in
        spelled: dict[str, str] = {}
        for s in statements:
            for word in re.findall(r"\w+", _QUOTED.sub(" ", s.text)):
                spelled.setdefault(word.lower(), word)
        writers = _writers(followed)
        for column in followed.table.columns:
            name = column.name.lower()
            col = self._col(column, today.cols.get(name), spelled)
            followed.cols[name] = self._less_left_out(col, writers)
        if today.opens and not followed.table.complete:
            # the translated step may know more of its inputs
            for name, col in today.cols.items():
                mine = followed.cols.get(name, col)
                followed.cols[name] = (
                    replace(col, origins=col.origins | mine.origins)
                    if mine.doubt
                    else mine
                )
            return replace(today, cols=dict(followed.cols))
        return Frame(
            cols=dict(followed.cols),
            unlisted="" if followed.table.complete else NOT_LISTED,
        )

    def _less_left_out(
        self, col: Col, writers: dict[tuple[str, str], Step | Stub]
    ) -> Col:
        """`col` without the sources that its writing step surely left out.

        The reason is added to the doubt of the column.

        Args:
            col: The column, with its sources.
            writers: The step that wrote each table, by library and name.

        Returns:
            The column with those sources removed.
        """
        gone = {
            (library, table, column)
            for library, table, column in col.origins
            if (writer := writers.get((library, table)))
            and self.walker.left_out(writer, column)
        }
        if not gone:
            return col
        names = ", ".join(sorted({column for _, _, column in gone}))
        why = f"{names} is not found in any source"
        return replace(
            col,
            origins=col.origins - gone,
            choosing=col.choosing - gone,
            doubt="; ".join(filter(None, (col.doubt, why))),
        )

    def _col(
        self, column: Column, before: Col | None, spelled: dict[str, str]
    ) -> Col:
        """The column of the followed step, with its logic and origins.

        The logic is kept from `before` where its origins are the same. The
        walker records how each source column is spelled, so later steps
        agree with it.

        Args:
            column: The column of the followed step.
            before: The column of the translated step, where it has one.
            spelled: The spellings the step writes, by lower case name.

        Returns:
            The column as a Col.
        """
        for s in column.sources:
            low = s.column.lower()
            if self.walker.written.get(low, low) == low:
                self.walker.written[low] = _spelling(s.column, spelled)
        origins = frozenset(
            (s.library, s.table, s.column.lower()) for s in column.sources
        )
        if (
            before
            and before.logic
            and not before.doubt
            and before.origins == origins
        ):
            logic = before.logic
        else:
            logic = " ".join(
                s.text
                for s in column.statements
                if s.keyword not in _READS | {"input"}
            )
            if not logic and len(origins) == 1:
                logic = column.sources[0].column
            # one bare name would say the column only keeps its own value
            elif not logic:
                logic = " ".join(s.text for s in column.statements)
                logic = logic or column.name
        by_row = before.by_row if before else ""
        if column.either:
            by_row = AMBIGUOUS + "; ".join(
                f"which of {' or '.join(tables)} gives the value depends "
                "on the rows"
                for tables in column.either
            )
        if column.by_row and origins and not by_row:
            by_row = _ROW_TO_ROW
        shown = _spelling(column.name, spelled)
        choosing = frozenset(
            (s.library, s.table, s.column.lower()) for s in column.choosing
        )
        return Col(
            shown,
            origins,
            column.gap,
            by_row,
            logic,
            choosing,
            tuple(
                sorted(
                    {*column.statements, *column.deciding},
                    key=lambda s: s.index,
                )
            ),
        )

    def columns(self, followed: Followed) -> list[Col]:
        """What the step writes.

        A column a translated step only passes on is listed, as for any such
        step, where it is named or a later step asks for it.

        Args:
            followed: The followed table of the step.

        Returns:
            The columns the step writes.
        """
        key = id(followed.original)
        today = self.walker.columns(followed.original, followed.today)
        asked = {c.name.lower() for c in today}
        asked |= self.walker.demand.get(key, set())
        # a Stub has no translated step to say what it names, and the one
        # of a step that renames may hide a column behind a new name
        every = isinstance(followed.original, Stub) or any(
            "rename" in _QUOTED.sub(" ", s.text).lower()
            for s in _code(followed.original.statements)
        )
        out = [
            followed.cols[c.name.lower()]
            for c in followed.table.columns
            if every or not _passed_on(c) or c.name.lower() in asked
        ]
        if not followed.table.complete:
            given = {c.name.lower() for c in followed.table.columns}
            prefixes = followed.table.open_prefixes
            doubted = {n for n in asked - given if _under(n, prefixes)}
            named = given | doubted
            out += [c for c in today if c.name.lower() not in named]
            out += [
                Col(n, frozenset(), _IN_DOUBT, "") for n in sorted(doubted)
            ]
            given |= doubted
            found = self._asked(followed, asked - given, given)
            out = [c for c in out if c.name.lower() not in found]
            out += found.values()
        writers = _writers(followed)
        for col in out:
            for library, table, column in col.origins:
                if writer := writers.get((library, table)):
                    self.walker.demand[id(writer)].add(column)
        return out

    def _asked(
        self, followed: Followed, asked: set[str], given: set[str]
    ) -> dict[str, Col]:
        """The columns the step does not name that a later step asks for.

        Or that an earlier one proves an input to have, where the trace of its
        statements says which input gives them.

        Args:
            followed: The followed table of the step.
            asked: The columns that later steps ask for.
            given: The columns the step names.

        Returns:
            The columns found, by name.
        """
        refs = {
            (r.library.lower(), r.name.lower()): r
            for r in followed.step.inputs
        }
        proven = {k: self.walker.names_in(r) for k, r in refs.items()}
        names = asked.union(*proven.values()) - given - SPECIAL_LISTS
        prefixes = followed.table.open_prefixes
        names = {n for n in names if not _under(n, prefixes)}
        if not names:
            return {}

        def known(key: tuple[str, str]) -> list[str] | None:
            """The columns that the walker knows of an input of the step.

            Args:
                key: The library and name of the input, in any case.

            Returns:
                The column names, or None where they are not known.
            """
            ref = refs.get(tuple(part.lower() for part in key))
            return self.walker.known(ref) if ref else None

        out = followed.original.output
        trace = trace_data_step(
            # how often a loop runs changes no column the step does not name
            "; ".join(
                _LOOP.sub(r"\1do", s.text.strip().rstrip(";"))
                for s in _code(followed.original.statements)
            ),
            (out.library.lower(), out.name.lower()),
            known,
            frozenset(names),
        )
        found = {}
        for name, origins in trace.columns.items() if trace else ():
            if name not in names or name in trace.loose or not origins:
                continue
            sources = frozenset(
                (ref.library, ref.name, column)
                for (library, table), column in origins
                if (ref := refs.get((library.lower(), table.lower())))
            )
            # not asked for: every input it comes from must have it
            if name not in asked and not all(
                column in proven.get((library.lower(), table.lower()), ())
                for (library, table), column in origins
            ):
                continue
            if len(sources) == len(origins):
                found[name] = Col(name, sources, "", "")
        # one the step only passes on is where the inputs known to have it
        # put it, as for a translated step
        stub = followed.original
        under_if = isinstance(stub, Stub) and stub.reason.startswith("%if:")
        frame = self.walker.overlay(stub, followed.step.inputs)
        passed = trace.passed if trace and under_if else {}
        for shown, name in passed.items():
            # never on the word of the other inputs lacking it
            proven_in = shown in names and any(
                o.has(name) or o.was_read(name) for o in frame.opens
            )
            col = frame.lookup(name) if proven_in else None
            if col and col[0]:
                found[shown] = Col(shown, *col)
        return found


def _under(name: str, prefixes: tuple[str, ...]) -> bool:
    """Whether a column name starts with one of the open prefixes of a table.

    Args:
        name: The column name.
        prefixes: The prefixes of the columns a table lists open; none where
            it lists none.

    Returns:
        True where the name has one of those prefixes.
    """
    return bool(prefixes) and name.startswith(prefixes)


def _writers(followed: Followed) -> dict[tuple[str, str], Step | Stub]:
    """The step that wrote each table the followed step reads, where known.

    Args:
        followed: The followed table, with the step that reads it.

    Returns:
        The writers, by library and name, of the inputs that have one.
    """
    return {
        (r.library, r.name): r.writer
        for r in followed.step.inputs
        if r.writer is not None
    }


def _code(statements: Sequence[Statement]) -> list[Statement]:
    """The statements that are code: not the rows typed in.

    Args:
        statements: The statements of a step.

    Returns:
        The statements that are not rows typed in.
    """
    return [s for s in statements if not s.types_rows]


def _spelling(name: str, spelled: dict[str, str]) -> str:
    """`name`, or as the step writes it where it came in lower case.

    Args:
        name: The column name.
        spelled: The spellings the step writes, by lower case name.

    Returns:
        The name as the step spells it, else `name` itself.
    """
    return name if name != name.lower() else spelled.get(name, name)


def _passed_on(column: Column) -> bool:
    """Whether a column is only passed on, under its own name.

    Args:
        column: The column of the followed step.

    Returns:
        True where the column is copied from a column of the same name, by
        statements that only read it (set, merge, update or modify).
    """
    return (
        column.copy
        and len(column.sources) == 1
        and column.sources[0].column.lower() == column.name.lower()
        and all(s.keyword in _READS for s in column.statements)
    )
