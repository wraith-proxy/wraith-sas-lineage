"""Column lineage read off the tree of a translated step.

A step's tree names, for each column it writes, the columns it reads. A
`*` hides names: where the columns of the table it reads are known they are
listed, and where they are not, only the columns the step names itself and
the ones a later step reads from the result are traced. Anything the tree
does not settle comes back with a `doubt` saying why, never as a guess.
A value whose sources are all known, but which the order of the rows
decides, carries that in `by_row` instead.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import lru_cache

from sqlglot import exp

from sas_lineage.parser.extractors.var_lists import listed, written_out
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.parser.stub_trace import BY_WORDS, columns_read, names_read
from sas_lineage.translator.column_text import (
    CALL,
    NOT_READ,
    by_row_order,
    only_orders,
    shown,
    why_unsettled,
)
from sas_lineage.translator.data_step_join import SAME_KEY
from sas_lineage.translator.data_step_sql import (
    HELD_KIND,
    ROWS_PAIRED,
    UNREAD_INPUT,
)
from sas_lineage.translator.dataset_options import (
    split_options,
    take_dataset,
)
from sas_lineage.translator.readers.proc_sort import NODUPKEY_TIE
from sas_lineage.translator.refused import Refused
from sas_lineage.translator.sas_rows import all_columns
from sas_lineage.translator.sas_sql_text import SPECIAL_LISTS
from sas_lineage.translator.stand_in import unknown_call
from sas_lineage.translator.steps import (
    Statement,
    Step,
    Stub,
    TableRef,
    library_of,
)
from sas_lineage.translator.value_chain import chain_of

Origin = tuple[str, str, str]
Found = tuple[frozenset[Origin], str, str]  # origins, doubt, by_row
AMBIGUOUS = "ambiguous: "
MAY_ALSO = " may also come from "  # one source known, and another not
ONE_IMPORT = "one proc import statement in a loop makes them"
READS = ("set", "merge", "update", "modify")
ON_ROWS = "the value depends on the order of the rows or on the row before"
WHICH_ROW = (
    "which row it comes from depends on the order of the rows: the step "
    "keeps rows by what other rows hold, or by their count"
)

# every name in one of these may be a variable the step makes
_DECLARES = re.compile(
    r"(?:length|attrib|format|informat|retain|array|input)\b|.*\bcall\s+\w"
)
_SET_MAKES = re.compile(
    r"\b(?:in|end|nobs|point|curobs|indsname|key)\s*=\s*([a-z_]\w*)"
)
# `x =`, `x +` and `do x =`, wherever a statement may start
_TARGET = re.compile(
    r"(?:^|\bthen\b|\belse\b|\botherwise\b|[):])\s*(?:do\s+)?([a-z_]\w*)"
    r"\s*(?:[\[{(]([^=]*?)[\]})]\s*)?[=+]"
)
_QUOTED = re.compile(r"/\*.*?\*/|'[^']*'|\"[^\"]*\"", re.DOTALL)


def _bare(text: str) -> str:
    """Text without comments, with quoted strings as 0.

    Args:
        text: The SAS code to reduce.

    Returns:
        The text with comments blanked and each quoted string replaced by 0.
    """
    return _QUOTED.sub(
        lambda m: " " if m[0].startswith("/*") else " 0 ", text
    ).strip()


def _in_order(statements: Iterable[Statement]) -> tuple[Statement, ...]:
    """Put statements in the order the code holds them.

    Args:
        statements: The statements of one chain, in any order.

    Returns:
        The same statements, first in the code first.
    """
    return tuple(sorted(statements, key=lambda s: s.index))


def _read_by(opens: Iterable[Open]) -> tuple[Statement, ...]:
    """The statements that read what a step's `*`s copy.

    Args:
        opens: The `*`s of one query.

    Returns:
        Their reading statements in code order, each once.
    """
    return _in_order({s for item in opens for s in item.read})


def _written(statements: Iterable[Statement]) -> str:
    """The logic of a value: the text of the statements that make it.

    Args:
        statements: The statements that make the value, in any order.

    Returns:
        Their texts in code order, joined by one space.
    """
    return " ".join(s.text for s in _in_order(statements))


@dataclass
class Col:
    """A column a step writes, with where its value comes from."""

    name: str
    origins: frozenset[Origin] = frozenset()
    doubt: str = ""
    by_row: str = ""
    logic: str = ""
    # the origins that only choose the value, where the step was followed
    choosing: frozenset[Origin] = frozenset()
    # The SAS statements of its own step the value rests on.
    chain: tuple[Statement, ...] = ()
    # The value as an expression, where `logic` is its statements' text:
    # what tells a plain copy from a computed value. `logic` if not given.
    formula: str = ""
    # The columns a computed value reads, lower case: `formula` names a
    # value held by its variable, not by what that was made from.
    reads: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        """Sets the formula from logic when none is given."""
        self.formula = self.formula or self.logic


@dataclass(frozen=True)
class Lists:
    """`keep`, `drop`, `rename`, `in` written at one place, lower case."""

    keep: str | None = None
    drop: str = ""
    rename: str = ""
    in_name: str = ""

    def before(self, name: str) -> tuple[str, bool] | None:
        """Finds what a column was called before a rename or drop.

        Says whether it is sure the step leaves the column. None means the step
        surely does not leave it.

        Args:
            name: The column name as it stands after the step.

        Returns:
            The old name and whether it is sure the step leaves it, or None if
            surely not.
        """
        olds, pairs = "", {}
        for old, new in re.findall(r"([^\s=]+)\s*=\s*([^\s=]+)", self.rename):
            olds += f" {old}"
            a, b = written_out(old), written_out(new)
            if a and b and len(a) == len(b):
                pairs.update(zip(b, a))
            elif listed(new, name) is not False:
                return name, False
        old = pairs.get(name, name)
        moved = False if name in pairs else listed(olds, name)
        if self.rename.strip() and not olds:
            moved = None
        gone = listed(self.drop, old)
        kept = True if self.keep is None else listed(self.keep, old)
        if moved or (moved is False and (gone or kept is False)):
            return None
        return old, (moved, gone, kept) == (False, False, True)


UNREAD = Lists(drop="&")
NOTHING: Found = (frozenset(), "", "")
_MAY_NOT_DROP = re.compile(r"%(?:if|else|do)\b|modify\b")


class Base:
    """A stored table a step reads."""

    def __init__(self, ref: TableRef, walker: Walker) -> None:
        """Pairs a table reference with the walker that reads it.

        Args:
            ref: The table reference this frame stands for.
            walker: The walker that resolves columns for the reference.
        """
        self.ref = ref
        self.walker = walker
        self.label = ref.label

    def tables(self) -> list[str]:
        """Lists the label of this frame's table.

        Returns:
            A list holding only the frame's label.
        """
        return [self.label]

    def names(self) -> list[str] | None:
        """Lists the columns known for this frame's table.

        Returns:
            The known column names, or None when they are not known.
        """
        return self.walker.known(self.ref)

    def has(self, name: str) -> bool | None:
        """Tells whether a table has a column, if it is known.

        An unlisted table surely has what its writing step wrote.

        Args:
            name: The column name to look for.

        Returns:
            True or False when known, or None when it cannot be told.
        """
        names = self.names()
        if names is None:
            # an unlisted table still surely has what its step wrote
            return self.walker.wrote(self.ref.writer, name)
        return name in {n.lower() for n in names}

    def named(self) -> list[str]:
        """Lists the columns surely there when a list hides the rest.

        Returns:
            The columns the writing step surely gave, or an empty list.
        """
        frame = self.walker.frames.get(id(self.ref.writer))
        return self.earlier() if frame and frame.partly else []

    def earlier(self) -> list[str]:
        """Lists the columns the writing step surely gave the table.

        This holds whether or not the step lists them all.

        Returns:
            The names of the columns the writing step surely gave, if known.
        """
        frame = self.walker.frames.get(id(self.ref.writer))
        if frame is None:
            return []
        return [c.name for key, c in frame.cols.items() if frame.has(key)]

    def was_read(self, name: str) -> bool:
        """Whether this view's walker surely reads a column.

        Args:
            name: Column name to check.

        Returns:
            Whether the walker surely reads the column from the source.
        """
        return self.walker.was_read(self.ref, name)

    def left_out(self, name: str) -> bool:
        """Whether the writer leaves the named column out.

        Args:
            name: Column name to check.

        Returns:
            True when the writer exists and the walker leaves the column out.
        """
        writer = self.ref.writer
        return writer is not None and self.walker.left_out(writer, name)

    def lookup(self, name: str) -> Found | None:
        """Finds where a column comes from, or None if left out.

        A name the columns export does not list is flagged as lacked from the
        write.

        Args:
            name: Column name to look up.

        Returns:
            A frozenset holding the (library, table, column) origin, then two
            empty strings; None when left out.
        """
        writer = self.ref.writer
        if self.left_out(name):
            return None
        # the one place a name the columns export lacks is asked of a write
        listed = {n.lower() for n in self.walker.widening(self.ref)}
        if listed and name not in listed:
            self.walker.lacked(self.ref, name)
        if writer is not None:
            self.walker.demand[id(writer)].add(name)
        origin = (self.ref.library, self.ref.name, name)
        return frozenset({origin}), "", ""


class Open:
    """The columns a `*` copies from a source, less `gone`, some renamed.

    `renamed` maps the new name to the old one. `picked`: only the ones a list
    such as `_numeric_` holds.
    """

    def __init__(
        self,
        base: Base | Frame,
        gone: Iterable[str] = (),
        renamed: dict[str, str] | None = None,
        picked: bool = False,
        read: tuple[Statement, ...] = (),
    ) -> None:
        """Creates a view of a source with columns dropped or renamed.

        The base may be a Frame or another source with the same methods.

        Args:
            base: The source being narrowed.
            gone: Names of the columns to drop.
            renamed: Maps each new name to the old name it replaces.
            picked: Whether only some of the base's columns were picked.
            read: Statements that read the input the star copies, found from
                the base when not given.
        """
        self.base = base
        # the statements that read the input the `*` copies
        self.read: tuple[Statement, ...] = read or _read_by(
            getattr(base, "opens", ())
        )
        self.picked = picked
        self.renamed = renamed or {}
        pairs = " ".join(f"{old}={n}" for n, old in self.renamed.items())
        self.lists = Lists(drop=" ".join(gone), rename=pairs.lower())

    @property
    def label(self) -> str:
        """Name of the source, taken from its base.

        Returns:
            The label of the base source.
        """
        return self.base.label

    @property
    def partly(self) -> bool:
        """Whether only some of the source's columns are in play.

        Returns:
            True when columns were picked, or the base frame is partly known.
        """
        return self.picked or (
            isinstance(self.base, Frame) and self.base.partly
        )

    def tables(self) -> list[str]:
        """Names of the tables the base source reads.

        Returns:
            The tables the base source reads.
        """
        return self.base.tables()

    def _old(self, name: str) -> tuple[str, bool] | None:
        """Maps a column name to its name in the base, if any.

        Args:
            name: Column name in the view.

        Returns:
            The base name and whether it is surely read, or None when absent.
        """
        found = self.lists.before(name)
        return found and (found[0], found[1] and not self.picked)

    def names(self) -> list[str] | None:
        """Column names of the source after renames and drops.

        Returns:
            The names in the view, or None when they cannot be known.
        """
        names = self.base.names()
        if names is None:
            return None
        new = {old: n for n, old in self.renamed.items()}
        out = []
        for name in names:
            shown = new.get(name.lower(), name)
            found = self._old(shown.lower())
            if found and not found[1]:
                return None
            if found and found[0] == name.lower():
                out.append(shown)
        return out

    def has(self, name: str) -> bool | None:
        """Whether the source has the named column, if known.

        Args:
            name: Column name to check.

        Returns:
            True or False when known, None when unsure.
        """
        old = self._old(name)
        if old is None:
            return False
        return self.base.has(old[0]) and (old[1] or None)

    def left_out(self, name: str) -> bool:
        """Whether the named column is left out of the source.

        Args:
            name: Column name to check.

        Returns:
            True when the column is dropped or missing from the base.
        """
        old = self._old(name)
        return old is None or self.base.left_out(old[0])

    def was_read(self, name: str) -> bool:
        """Whether a step surely reads the column from the source.

        Args:
            name: Column name to check.

        Returns:
            True when the column is surely read from the base.
        """
        old = self._old(name)
        return bool(old and old[1]) and self.base.was_read(old[0])

    def lookup(
        self, name: str
    ) -> tuple[frozenset[tuple[str, str, str]], str, str] | None:
        """Finds a column's origin through the base, if present.

        Args:
            name: Column name to look up.

        Returns:
            The base's origin, marked unsure when not surely read; None if
            absent.
        """
        old = self._old(name)
        if old is None:
            return None
        found = self.base.lookup(old[0])
        return (
            found if old[1] or not found else (frozenset(), _unsure(name), "")
        )


_BLOCK_TEST = re.compile(r"(?:else\s+)?if\b(.*?)\bthen\s+do\b", re.S | re.I)


def _tested(step: Step | Stub) -> dict[str, str]:
    """Variables read by the if-then-do conditions of a step.

    Args:
        step: The DATA step or stub to scan.

    Returns:
        Lower-case variable names mapped to each as the step writes it, leaving
        out the step's own underscore names.
    """
    found: dict[str, str] = {}
    for statement in step.statements:
        if m := _BLOCK_TEST.match(statement.text.strip()):
            try:
                names = columns_read(m[1])[0]
            except Refused:
                continue
            words = {w.lower(): w for w in re.findall(r"\w+", m[1])}
            for name in map(str.lower, names):
                found.setdefault(name, words.get(name, name))
    # `_n_`, `_error_` and their like are the step's own
    return {n: w for n, w in found.items() if not re.fullmatch("_.*_", n)}


def _may_make(step: Step | Stub) -> tuple[set[str], set[str]]:
    """Names a DATA step may create, and numbered name stems.

    More than it does create is safe.

    Args:
        step: The DATA step or stub whose statements are scanned.

    Returns:
        The names the step may create, and the stems of its numbered names.
    """
    names: set[str] = set()
    numbered: set[str] = set()
    for text in _texts(step)[1:]:
        if re.search(r"\.\s*define\w*\s*\(", text):
            names.update(re.findall(r"['\"](\w+)['\"]", text))
        text = _bare(text)
        if _DECLARES.match(text):
            names.update(re.findall(r"[a-z_]\w*", text))
            numbered.update(re.findall(r"([a-z_]+)\d+\s*-", text))
            numbered.update(re.findall(r"^array\s+([a-z_]+)", text))
        elif re.match(r"infile\b", text):
            names.update(re.findall(r"=\s*([a-z_]\w*)", text))
        elif re.match(r"(set|merge|update|modify)\b", text):
            names.update(_SET_MAKES.findall(text))
        else:
            for name, inside in _TARGET.findall(text):
                # `substr(p, 1, 1) =` makes p
                names.update([name, *re.findall(r"[a-z_]\w*", inside)])
    return names, numbered


def _earlier(source: Base | Frame) -> list[str]:
    """Tables a source copies, minus any a list may drop.

    A step that assigns reads them through a subquery.

    Args:
        source: The base table or frame being traced.

    Returns:
        The names of the earlier tables that the source copies.
    """
    if isinstance(source, Base):
        return source.earlier()
    names = []
    for item in source.opens:
        new = {old: n for n, old in item.renamed.items()}
        if not item.picked:
            held = [new.get(n.lower(), n) for n in _earlier(item.base)]
            names += [n for n in held if item.has(n.lower())]
    return names


@dataclass
class Frame:
    """The columns a query writes: the ones it names, and the `*`s.

    `passes` answers for the lists of the step itself.
    """

    cols: dict[str, Col] = field(default_factory=dict)
    opens: list[Open] = field(default_factory=list)
    doubt: str = ""
    passes: Callable[[str], bool | None] = lambda name: True
    # why the table may have columns beyond these, when nothing else says
    unlisted: str = ""
    # and that is only because a table it copies has
    unlisted_input: bool = False
    # a DATA step lays its inputs' rows over one another or one after
    # another, so each `*` that surely has a column is a source of it
    overlaid: bool = False
    # a SET of several tables, and not a MERGE
    stacked: bool = False
    # the columns the translator added to tell rows apart
    markers: set[str] = field(default_factory=set)

    @property
    def label(self) -> str:
        """Label for a subquery source.

        Returns:
            The fixed label, a subquery.
        """
        return "a subquery"

    def cols_named(self) -> list[str]:
        """Names of the columns this source declares itself.

        Returns:
            The declared column names, in their stored order.
        """
        return [c.name for c in self.cols.values()]

    def tables(self) -> list[str]:
        """Tables read by the items this source opens.

        Returns:
            The tables of every opened item, in order.
        """
        return [t for item in self.opens for t in item.tables()]

    @property
    def partly(self) -> bool:
        """Whether any opened item is only partly known.

        Returns:
            True when any opened item is partly known.
        """
        return any(item.partly for item in self.opens)

    def names(self) -> list[str] | None:
        """Known column names of the table, or None if unknown.

        Returns:
            The names that pass the filter, or None when the table cannot be
            listed.
        """
        if self.doubt or self.unlisted:
            return None
        out = [c.name for c in self.cols.values()]
        for item in self.opens:
            names = item.names()
            if names is None:
                return None
            out += [n for n in names if n.lower() not in self.cols]
        passes = {n: self.passes(n.lower()) for n in out}
        if None in passes.values():
            return None
        return [n for n in out if passes[n]]

    def has(self, name: str) -> bool | None:
        """Whether the table has the named column, if known.

        Args:
            name: Column name to check.

        Returns:
            True or False when known, None when unsure, after the filter.
        """
        passes = self.passes(name)
        return False if passes is False else self._has(name) and passes

    def _has(self, name: str) -> bool | None:
        """Whether the name is in this table or any opened item.

        Args:
            name: Column name to check.

        Returns:
            True if found, None if any item is unsure, else False.
        """
        if name in self.cols:
            return True
        found: bool | None = False
        for item in self.opens:
            answer = item.has(name)
            if answer:
                return True
            if answer is None:
                found = None
        return found

    def left_out(self, name: str) -> bool:
        """Whether a list surely leaves a column out of the step.

        Here or in every table copied. A step that makes columns not listed may
        give it.

        Args:
            name: Column name, in lower case.

        Returns:
            True when the lists surely leave the column out, otherwise False.
        """
        if self.passes(name) is False:
            return True
        makes_more = self.unlisted and not self.unlisted_input
        if name in self.cols or makes_more or self.doubt:
            return False
        return bool(self.opens) and all(o.left_out(name) for o in self.opens)

    def was_read(self, name: str) -> bool:
        """Whether an input read the column by name.

        Args:
            name: Column name, in lower case.

        Returns:
            True when the name passes the lists and an input read it, otherwise
            False.
        """
        return bool(self.passes(name)) and any(
            item.was_read(name) for item in self.opens
        )

    def lookup(
        self, name: str
    ) -> tuple[frozenset[tuple[str, str, str]], str, str] | None:
        """Gives where a column comes from and how sure that is.

        Args:
            name: Column name, in lower case.

        Returns:
            The origins, doubt and by-row text of the column, or None when no
            input has it.
        """
        passes = self.passes(name)
        found = None if passes is False else self._lookup(name)
        return (
            found if passes or not found else (frozenset(), _unsure(name), "")
        )

    def _labels(self, item: Open) -> list[str]:
        # the subquery a DATA step reads a table's options through is not
        # in the SAS, so the table is named
        """Names the tables an input stands for in a message.

        The subquery a DATA step reads a table's options through is not in the
        SAS, so the table is named.

        Args:
            item: The open input to name.

        Returns:
            The labels of the tables to name, or the input's own label when
            none are named.
        """
        return (self.overlaid and item.tables()) or [item.label]

    def _lookup(
        self, name: str
    ) -> tuple[frozenset[tuple[str, str, str]], str, str] | None:
        """Finds a column across the inputs and notes any doubt.

        Args:
            name: Column name, in lower case.

        Returns:
            The origins, doubt and by-row text of the column, or None when no
            input has it.
        """
        if name in self.cols:
            col = self.cols[name]
            return col.origins, col.doubt, col.by_row
        found = [i for i in self.opens if i.has(name) is not False]
        if not found:
            return None
        if len(found) == 1:
            return found[0].lookup(name)
        held = [bool(item.has(name)) for item in found]
        if self.overlaid:  # a name another step reads is there too
            held = [
                has or item.was_read(name) for has, item in zip(held, found)
            ]
        assumed = ""
        if self.stacked and not all(held) and _one_import(found, name):
            held = [True] * len(found)
            labels = [n for i in found for n in self._labels(i)]
            assumed = AMBIGUOUS + (
                f"{name} is taken to come from each of {', '.join(labels)}: "
                f"{ONE_IMPORT}, and the files are not read, so one may lack it"
            )
        # a look-up gives the table the column, so where one surely has it
        # the others, which only may, are not asked
        asked = [i for has, i in zip(held, found) if has or not any(held)]
        answers = [r for i in asked if (r := i.lookup(name))]
        sure = answers if any(held) else []
        unsure = [
            label
            for has, i in zip(held, found)
            if not has
            for label in self._labels(i)
        ]
        if sure and (unsure or self.overlaid):
            origins = frozenset().union(*(origin for origin, _, _ in sure))
            doubts = [doubt for _, doubt, _ in sure]
            doubts.append(_also(name, unsure) if unsure else assumed)
            return (
                origins,
                _joined_up(doubts),
                _joined_up(by_row for _, _, by_row in sure),
            )
        why = AMBIGUOUS + (
            "the column may come from any of "
            + ", ".join(
                sorted({n for i in self.opens for n in self._labels(i)})
            )
        )
        return frozenset(), why, ""


class Walker:
    """Reads the tree of every step of a program, in order."""

    def __init__(
        self,
        known_outside: Callable[[TableRef], list[str] | None],
        known_partly: Callable[[TableRef, list[str]], list[str]],
        lacked: Callable[[TableRef, str], None],
    ) -> None:
        """Sets up the column tracker with its lookup callbacks.

        Args:
            known_outside: Gives the columns of a table outside the job, or
                None when they are not known.
            known_partly: Gives the names of a table's columns that are surely
                in it, from the names already known to be there.
            lacked: Called with a table and a column name when the table is
                found to lack that column.
        """
        self.known_outside = known_outside
        self.known_partly = known_partly
        self.lacked = lacked
        self.frames: dict[int, Frame] = {}
        self.demand: dict[int, set[str]] = defaultdict(set)
        # the columns read by name from one version of a stored table,
        # or from a copy of it
        self.seen: dict[tuple[str, str, int], set[str]] = defaultdict(set)
        self.carried: dict[int, set[str]] | None = None
        self.inputs: dict[tuple[str, str], TableRef] = {}
        self.outer: list[dict] = []
        self.written: dict[str, str] = {}
        self.ctes: dict = {}
        self.held: dict[tuple[int, str], bool | None] = {}
        self.absent: dict[tuple[int, str], bool] = {}
        self.listed: dict[int, tuple[Frame, list[str] | None]] = {}
        self.stubbed: dict[int, list[str]] = {}

    def known(self, ref: TableRef) -> list[str] | None:
        """Returns a table's known columns, or None when unknown.

        Args:
            ref: Table reference to find the columns of.

        Returns:
            The column names of the table in order, or None when they are not
            known.
        """
        writer = ref.writer
        if writer is None:
            return self.known_outside(ref)
        if isinstance(writer, Stub):
            names = self.stubbed.get(id(writer))
            return names
        frame = self.frames.get(id(writer))
        if frame is None:
            return None
        # once, or each column of a long chain walks the whole chain again;
        # the frame is kept so that its id is not used again
        if id(frame) not in self.listed:
            self.listed[id(frame)] = frame, frame.names()
        return self.listed[id(frame)][1]

    def widening(self, ref: TableRef) -> list[str]:
        """Lists columns a * copies that cannot be listed in full.

        Some of its columns, never all of them.

        Args:
            ref: Table reference of a written table.

        Returns:
            The names of the columns a * carries that are not known in full, or
            an empty list when the columns are known.
        """
        if self.known(ref) is not None:
            return []
        writer = ref.writer
        frame = self.frames.get(id(writer))
        sure = [
            n
            for n in (frame.cols_named() if frame else ())
            if frame.passes(n.lower()) is True
        ]
        names = self.known_partly(ref, sure)
        if writer is None:
            return names
        return [n for n in names if not self.left_out(writer, n.lower())]

    def note_stub(self, stub: Stub, names: list[str]) -> None:
        """Records the columns a step not translated leaves.

        A list that does not name its columns (`o--q`, `p:`) leaves them not
        known: `_carried` then answers column by column.

        Args:
            stub: The step that was not translated.
            names: Column names the step leaves.
        """
        lists = [*_own_lists(stub), *(found for _, found in _reads(stub))]
        for one in lists:
            text = f"{one.keep or ''} {one.drop} {one.rename}"
            words = written_out(text.replace("=", " "))
            if words is None or any(w.endswith(":") for w in words):
                return
        self.stubbed[id(stub)] = names

    def overlay(
        self, step: Step | Stub, inputs: tuple[TableRef, ...]
    ) -> Frame:
        """Passes on the columns of an untranslated step's inputs.

        What a DATA step that is not translated passes on from the tables it
        reads, through the options each is read with.

        Args:
            step: The step not translated, or a stub for it.
            inputs: The tables the step reads.

        Returns:
            A frame that passes on the columns of the inputs, read through
            their options.
        """
        lists = dict(_reads(step))
        opens = [Open(Base(ref, self)) for ref in inputs]
        for item in opens:
            item.lists = lists.get(_label(item.base.ref), Lists())
        return Frame(opens=opens, overlaid=True)

    def wrote(self, writer: Step | Stub | None, name: str) -> bool | None:
        """Whether the table a writer left has a column, if known.

        The table is of unknown shape.

        Args:
            writer: The step or stub that wrote the table, or None.
            name: Column name, in lower case.

        Returns:
            True if the table has the column, False if it does not, or None
            when unsure.
        """
        key = (id(writer), name)
        if key not in self.held:  # once, or a diamond of steps explodes
            if isinstance(writer, Stub):
                self.held[key] = self._carried(writer, name)
            else:
                frame = self.frames.get(id(writer))
                self.held[key] = frame.has(name) if frame else None
        return self.held[key]

    def left_out(self, writer: Step | Stub, name: str) -> bool:
        """Whether a writer's lists surely leave a column out.

        Covers the lists of the step that wrote a table and of those before it.

        Args:
            writer: The step or stub that wrote the table.
            name: Column name, in lower case.

        Returns:
            True when the lists surely leave the column out, otherwise False.
        """
        if isinstance(writer, Stub):
            return self.wrote(writer, name) is False
        frame = self.frames.get(id(writer))
        key = (id(frame), name)
        if key not in self.absent:  # once, as in `wrote`
            self.absent[key] = frame is not None and frame.left_out(name)
        return self.absent[key]

    def _carried(self, stub: Stub, name: str) -> bool | None:
        """Whether an untranslated step writes a column, if known.

        True for a DATA step or a sort that assigns it, or reads a table that
        surely has it, and whose lists surely leave it in. False where they
        surely leave it out.

        Args:
            stub: The step not translated.
            name: Column name, in lower case.

        Returns:
            True if the step writes the column, False if it surely does not, or
            None when unsure.
        """
        if not stub.statements:
            return None
        texts = _texts(stub)
        data = stub.statements[0].keyword == "data"
        if not data and not re.match(r"proc\s+sort\b", texts[0]):
            return None
        if re.search(r"\b(declare|_new_)\b", "; ".join(texts)):
            return None
        left = _left(stub, name)
        if left is None:
            # a `drop` under a `%if` may not run, and MODIFY keeps the
            # columns its table had
            unsure = any(_MAY_NOT_DROP.match(x) for x in texts)
            return None if unsure else False
        if not left[1]:
            return None
        old = left[0]
        assigns = rf"(?:^|\bthen\s+|^else\s+){re.escape(old)}\s*=[^=]"
        if data and any(re.search(assigns, x) for x in texts[1:]):
            return True
        for ref in stub.inputs:
            for label, lists in _reads(stub):
                read = lists.before(old) if label == _label(ref) else None
                if read and read[1] and Base(ref, self).has(read[0]):
                    return True
        return None

    def read(self, step: Step) -> Frame:
        """Works out the output columns of a step from its code.

        Args:
            step: The step to read, with its tree and statements.

        Returns:
            A frame describing the output columns of the step.
        """
        self.inputs = {(r.library, r.name): r for r in step.inputs}
        self.data_step = step.statements[0].keyword == "data"
        first = step.statements[0].text.lstrip()
        self.ranking = bool(re.match(r"proc\s+rank\b", first, re.I))
        frame = self.query(step.tree, {})
        if step.tree.meta.get("listed"):  # the query names every column
            self.frames[id(step)] = frame
            self._note_reads(step, frame)
            return frame
        names = names_read(step.statements)
        # declared and not assigned: the `*` copies it from the input
        names += [
            c.alias
            for c in step.tree.find_all(exp.Alias)
            if c.meta.get(UNREAD_INPUT)
        ]
        if self.data_step:  # and what earlier steps gave a copied table
            names += [
                n
                for o in frame.opens
                if not o.picked
                for n in _earlier(o.base)
            ]
        self._pass_through(frame, names)
        _by_row(step, frame)
        first = step.statements[0].text
        if re.match(r"proc\s+transpose\b", first, re.I):
            frame.unlisted = "PROC TRANSPOSE makes columns the data decides"
        elif not step.inputs and any(
            _TYPE_KEEP.match(s.text) for s in step.statements
        ):
            frame.unlisted = "which of its columns a list by type keeps"
        else:
            frame.unlisted = self._copied_unlisted(step)
            frame.unlisted_input = bool(frame.unlisted)

        loose = self._loose(step, frame)

        def passes(name: str) -> bool | None:
            """Says if a column passes through the step, None if unknown.

            A name listed as loose is left undecided, so its answer is None.

            Args:
                name: The column name to test against the step.

            Returns:
                False if the step has no such column, None if undecided, else
                whether it passes.
            """
            left = _left(step, name)
            if left is None:
                return False
            return None if name in loose else left[1] or None

        frame.passes = passes
        own = step.tree.meta.get("unlisted")
        unseen = self._unseen(step, frame)
        frame.unlisted = own or frame.unlisted or unseen
        if own or unseen:
            frame.unlisted_input = False
        for key, name in {
            **{k: c.name for k, c in frame.cols.items()},
            **loose,
        }.items():
            if passes(key) is False:
                frame.cols.pop(key, None)
            elif not passes(key):
                frame.cols[key] = Col(name, doubt=_unsure(name))
        listed = frame.cols or frame.opens
        if not listed and any(
            _TYPE_KEEP.match(s.text) for s in step.statements
        ):
            frame.unlisted = "which of its columns a list by type keeps"
        self.frames[id(step)] = frame
        self._note_reads(step, frame)
        return frame

    def _note_reads(self, step: Step, frame: Frame) -> None:
        """Records which input columns a step reads by name.

        A name is in an input when the step reads it and cannot have made it
        itself, or has it in its BY.

        Args:
            step: The step whose reads are recorded.
            frame: The frame the step produced.
        """
        read = {(r.library, r.name): r.writer for r in step.inputs}
        made, numbered = _may_make(step) if self.data_step else (set(), set())
        new: dict[str, set[str]] = defaultdict(set)
        for item in frame.opens:
            for name, old in item.renamed.items():
                new[old].add(name)
        by = {
            name.lower()
            for s in step.statements
            if self.data_step and s.keyword == "by"
            for name in _bare(s.text).rstrip(";").split()[1:]
            if name.lower() not in BY_WORDS
        }
        for col in frame.cols.values():
            if ONE_IMPORT in col.doubt:  # taken so, not sure
                continue
            for library, table, column in col.origins:
                if (library, table) not in read:
                    continue
                names = new.get(column.lower(), set()) | {column.lower()}
                if names & by or not any(
                    _may_have_made(n, made, numbered) for n in names
                ):
                    writer = read[library, table]
                    self._see(library, table, writer, column.lower())
        self.note_tested(step)
        # BY names are in the input even where the step assigns them after
        if len(read) == 1:
            ((library, table), writer), old = *read.items(), {}
            for item in frame.opens:
                old.update(item.renamed)
            if any("rename" in text for text in _texts(step)):
                # the old name of one the step assigns is not kept
                by -= made - old.keys()
            for name in by:
                self._see(library, table, writer, old.get(name, name))
        self.carried = None

    def _see(
        self, library: str, table: str, writer: Step | Stub | None, name: str
    ) -> None:
        """Records a read column of a table and each table it copies.

        Records a name of one version of a table, and of each table it is a
        copy of: a column of the copy it did not make is theirs.

        Args:
            library: Library of the table read.
            table: Name of the table read.
            writer: The step or stub that wrote this version of the table, or
                None.
            name: Column name, in lower case.
        """
        self.seen[library, table, id(writer)].add(name)
        while isinstance(writer, Step):
            frame = self.frames.get(id(writer))
            if frame is None:
                return
            found = self._copied_from(writer, frame, name)
            if found is None:
                return
            ref, name = found
            writer = ref.writer
            self.seen[ref.library, ref.name, id(writer)].add(name)

    def _copied_from(
        self, step: Step, frame: Frame, name: str
    ) -> tuple[TableRef, str] | None:
        """Finds the stored table a step's column is surely copied from.

        The stored table a column of the step's output surely is a copy from,
        and its name there.

        Args:
            step: The step whose output column is traced.
            frame: The frame the step produced.
            name: Column name of the step's output, in lower case.

        Returns:
            The stored table reference and the column's name there, or None
            when the copy cannot be surely traced.
        """
        if frame.unlisted and not frame.unlisted_input:
            return None
        if step.statements[0].keyword == "data":
            if _may_have_made(name, *_may_make(step)):
                return None
        while True:
            unlisted = [o for o in frame.opens if o.names() is None]
            # another input may hold it, or the step gave it itself
            if (
                len(unlisted) != 1
                or unlisted[0].picked
                or name in frame.cols
                or frame.passes(name) is not True
                or any(
                    o.has(name) is not False
                    for o in frame.opens
                    if o is not unlisted[0]
                )
            ):
                return None
            old = unlisted[0]._old(name)
            if not old or not old[1]:
                return None
            name, base = old[0], unlisted[0].base
            if isinstance(base, Base):
                return base.ref, name
            frame = base

    def note_tested(self, step: Step | Stub) -> None:
        """Records columns a DATA step's conditions read as inputs.

        A condition may choose rows only and give no column an origin, yet what
        it reads is in the input all the same.

        Args:
            step: The step whose conditions are checked.
        """
        if step.statements[0].keyword != "data" or len(step.inputs) != 1:
            return
        made, numbered = _may_make(step)
        (ref,) = step.inputs
        lists = dict(_reads(step)).get(_label(ref), Lists())
        for name, spelled in _tested(step).items():
            if _may_have_made(name, made, numbered):
                continue
            left = lists.before(name)
            if left and left[1]:
                if left[0] == name:
                    self.written.setdefault(name, spelled)
                self._see(ref.library, ref.name, ref.writer, left[0])
                if ref.writer is not None:
                    self.demand[id(ref.writer)].add(left[0])

    def _copied_names(self, step: Step) -> set[str]:
        """Gives the names a step's * is known to copy.

        The names a `*` of the step is known to copy, because a step reads them
        from the same version of its input.

        Args:
            step: The step whose `*` is checked.

        Returns:
            The names the step's * is known to copy, or an empty set when none
            are known.
        """
        if self.carried is None:
            # in program order, so a long chain of copies does not recurse
            self.carried = {}
            for key, frame in self.frames.items():
                self.carried[key] = self._carry(frame)
        return self.carried.get(id(step), set())

    def was_read(self, ref: TableRef, name: str) -> bool:
        """Whether a column of a table version has been read.

        False until every step is read, so that the order of the reader and the
        MERGE does not matter.

        Args:
            ref: Table reference to the version of the table.
            name: Column name, in lower case.

        Returns:
            True if the column of that version was read by name or carried,
            otherwise False.
        """
        if self.carried is None:
            return False
        writer = id(ref.writer)
        version = ref.library, ref.name, writer
        return name in self.seen.get(version, ()) or name in self.carried.get(
            writer, ()
        )

    def names_in(self, ref: TableRef) -> set[str]:
        """Names a step is known to read from a table version.

        Includes names the step that wrote the table is known to copy.

        Args:
            ref: The table version to look up, with the step that wrote it.

        Returns:
            The names read from this version and those its writer copies.
        """
        self._copied_names(ref.writer)  # works out `carried`
        writer = id(ref.writer)
        seen = self.seen.get((ref.library, ref.name, writer), set())
        return seen | self.carried.get(writer, set())

    def _carry(self, frame: Frame) -> set[str]:
        """Names an unlisted input carries into a frame's output.

        Gives nothing when several inputs are unlisted outside a DATA step,
        since it is not known which one holds a name.

        Args:
            frame: The frame whose unlisted inputs are searched.

        Returns:
            The output names those inputs surely pass on to the frame.
        """
        unlisted = [o for o in frame.opens if o.names() is None]
        # a DATA step holds every input's variables; elsewhere, which of
        # two has the name is not known
        if len(unlisted) > 1 and not frame.overlaid:
            return set()
        out: set[str] = set()
        for item in unlisted:
            if item.picked:
                continue
            if isinstance(item.base, Frame):
                names = self._carry(item.base)
            else:
                names = self.names_in(item.base.ref)
            new = {old: n for n, old in item.renamed.items()}
            out |= {
                shown
                for name in names
                for shown in [new.get(name, name)]
                if item._old(shown) == (name, True) and frame.passes(shown)
            }
        return out

    def _unseen(self, step: Step, frame: Frame) -> str:
        """A variable set after a DATA step's last output.

        Only DATA steps are checked; other steps give an empty string.

        Args:
            step: The step whose statements are read.
            frame: The frame of columns the tree holds for the step.

        Returns:
            A sentence naming the variable, or an empty string.
        """
        if not self.data_step:
            return ""
        texts = [s.text for s in step.statements[1:]]
        outputs = [
            n for n, t in enumerate(texts) if re.search(r"\boutput\b", t, re.I)
        ]
        for text in texts[outputs[-1] + 1 :] if outputs else ():
            found = re.match(r"([A-Za-z]\w*)\s*=", text)
            name = found[1].lower() if found else ""
            if name and frame.passes(name) and not frame._has(name):
                return f"it sets {name} after the last row it writes"
        return ""

    def _copied_unlisted(self, step: Step) -> str:
        """Why a whole-table copy lists too few columns.

        The translator wrote out names that an input only surely has.

        Args:
            step: The step that copies whole tables.

        Returns:
            The reason the list is short, or an empty string.
        """
        first = step.statements[0].text
        copies = self.data_step or re.match(r"proc\s+sort\b", first, re.I)
        outside, inside = _own_lists(step)
        if not copies or (outside.keep, inside.keep) != (None, None):
            return ""
        reads = _reads(step)
        for ref in step.inputs:
            kept = [x.keep for label, x in reads if label == _label(ref)]
            if kept and None not in kept:  # its own list says which
                continue
            frame = self.frames.get(id(ref.writer))
            if frame and frame.unlisted:
                return frame.unlisted
        return ""

    def _loose(self, step: Step, frame: Frame) -> dict[str, str]:
        """Columns surely in an input that a list may leave out.

        The tree has read the list as names, so it is sure of them.

        Args:
            step: The step whose input lists are read.
            frame: The frame of columns the step writes.

        Returns:
            Found columns keyed by lowercase name, with their written names.
        """
        found: dict[str, str] = {}
        for label, lists in _reads(step):
            for ref in step.inputs:
                if label != _label(ref):
                    continue
                known = Base(ref, self).names()
                if known is None:  # it holds at least what `keep=` names
                    known = written_out(lists.keep or "") or []
                    known = [n for n in known if not n.endswith(":")]
                names = {
                    n.lower(): (n, lists.before(n.lower())) for n in known
                }
                self._doubted(ref, names, frame)
                for key, (name, read) in names.items():
                    left, col = _left(step, key), frame.cols.get(key)
                    if not read or not left or (col and col.origins):
                        continue
                    if not (read[1] and left[1]):
                        found[key] = name
        return found

    def _doubted(self, ref: TableRef, names: dict, frame: Frame) -> None:
        """Removes origins a list may leave out from columns.

        Each affected column keeps its other origins and records why it is
        unsure.

        Args:
            ref: The input table whose columns were read.
            names: Columns read from ref, each with its written name and how
                its list placed it.
            frame: The frame whose columns are changed in place.
        """
        doubted = {
            (ref.library, ref.name, read[0])
            for _, read in names.values()
            if read and not read[1]
        }
        for key, col in frame.cols.items():
            if col.origins & doubted:
                frame.cols[key] = Col(
                    col.name,
                    col.origins - doubted,
                    _unsure(
                        ", ".join(
                            sorted(n for _, _, n in col.origins & doubted)
                        )
                    ),
                    col.by_row,
                    col.logic,
                    formula=col.formula,
                    reads=col.reads,
                )

    def _pass_through(self, frame: Frame, names: list[str]) -> None:
        """Keeps names the SAS reads that the tree has lost.

        Covers a BY variable, or a value assigned over before anything used it.

        Args:
            frame: The frame that the names are added to.
            names: Names the SAS code reads, as written.
        """
        moved = {
            old: new
            for item in frame.opens
            for new, old in item.renamed.items()
        }
        for name in names:
            self._hold(frame, frame.opens, moved.get(name.lower(), name))

    def _hold(self, frame: Frame, opens: list[Open], name: str) -> None:
        """Records a column a `*` copies and the step names.

        Does nothing if the frame already holds the column or it is a special
        list.

        Args:
            frame: The frame whose columns are extended.
            opens: The copies of inputs the frame reads through.
            name: The column name as the step writes it.
        """
        key = name.lower()
        if key in frame.cols or key in SPECIAL_LISTS:
            return
        found = Frame(
            opens=opens, overlaid=self.data_step, stacked=frame.stacked
        ).lookup(key)
        if found:
            self.written.setdefault(key, name)
            frame.cols[key] = Col(name, *found, chain=_read_by(opens))

    def columns(self, step: Step, frame: Frame) -> list[Col]:
        """Columns a step writes: named, then asked for later.

        Call in reverse program order, so every later step has asked.

        Args:
            step: The step whose written columns are listed.
            frame: The frame the step built.

        Returns:
            Named columns first, then those later steps asked for from its `*`.
        """
        out = list(frame.cols.values())
        asked = self.demand.get(id(step), set())
        for name in sorted(asked | self._copied_names(step)):
            if name in frame.cols or name in SPECIAL_LISTS:
                continue
            found = frame.lookup(name)
            if found is not None:
                out.append(Col(name, *found, chain=_read_by(frame.opens)))
        return out

    def query(self, q: exp.Expression, ctes: dict) -> Frame:
        """Builds the frame of columns a query writes.

        A set operation merges both sides; EXCEPT keeps only the first side's
        columns. Anything other than a plain SELECT gives a frame with a doubt.

        Args:
            q: The query expression to read.
            ctes: Frames of the CTEs in scope, keyed by name.

        Returns:
            The frame of columns the query writes.
        """
        ctes = {**ctes, **self._ctes(q, ctes)}
        self.ctes = ctes
        if isinstance(q, (exp.Union, exp.Intersect)):
            return self._union(q, ctes)  # a row of both has both values
        if isinstance(q, exp.Except):  # the second only takes rows away
            return self.query(q.this, ctes)
        if isinstance(q, exp.Subquery):
            return self.query(q.this, ctes)
        if not isinstance(q, exp.Select):
            return Frame(doubt="the query is not a plain SELECT")
        return self._select(q, ctes)

    def _ctes(self, q: exp.Expression, ctes: dict[str, Frame]) -> dict:
        """Frames for the common table expressions of a query.

        Each CTE is built with the CTEs before it in scope.

        Args:
            q: The query whose WITH clause is read.
            ctes: Frames of the CTEs already in scope, keyed by name.

        Returns:
            Frames of this query's CTEs, keyed by lowercase alias.
        """
        found: dict = {}
        with_ = q.args.get("with_") or q.args.get("with")
        for cte in with_.expressions if with_ else ():
            found[cte.alias.lower()] = self.query(cte.this, {**ctes, **found})
        return found

    def _union(self, q: exp.SetOperation, ctes: dict) -> Frame:
        """Combines the columns of both sides of a set operation.

        A name a list may hold, shown as NULL on one side, is dropped from that
        side. Columns whose lists are unknown are marked doubtful.

        Args:
            q: The set operation to combine.
            ctes: Frames of the CTEs in scope, keyed by name.

        Returns:
            The frame of columns from both sides, combined by name or by
            position.
        """
        left = self.query(q.this, ctes)
        right = self.query(q.expression, ctes)
        out = Frame(doubt=left.doubt or right.doubt, overlaid=self.data_step)
        # the tree says NULL for a name that a list may hold
        lists = any(
            item.alias_or_name.lower() in SPECIAL_LISTS for item in q.selects
        )
        for side in (left, right) if lists else ():
            held = Frame(opens=side.opens)
            for name, col in list(side.cols.items()):
                if not (col.origins or col.doubt) and held.lookup(name):
                    del side.cols[name]
        # in a DATA step only the rows of each OUTPUT are a `*` set by place:
        # one layout, over one input
        by_name = q.args.get("by_name")
        outputs = not by_name and self.data_step
        outputs = outputs and any(item.is_star for item in q.selects)
        if by_name or lists or outputs:
            pairs = {
                n: (left.cols.get(n), right.cols.get(n))
                for n in dict.fromkeys([*left.cols, *right.cols])
            }
            out.opens = left.opens if outputs else left.opens + right.opens
            out.stacked = left.stacked if outputs else self.data_step
        else:
            ln, rn = left.names(), right.names()
            if ln is None or rn is None or len(ln) != len(rn):
                out.doubt = out.doubt or (
                    "a set operation whose columns are not known"
                )
                # the names either query says it gives, at least
                for key, col in {**right.cols, **left.cols}.items():
                    sides = [c.cols.get(key) for c in (left, right)]
                    read = any(c and (c.origins or c.doubt) for c in sides)
                    out.cols[key] = (
                        Col(col.name, doubt=out.doubt) if read else col
                    )
                return out
            pairs = {}
            for a, b in zip(ln, rn):
                pairs[a.lower()] = (
                    _col(left, a.lower(), a),
                    _col(right, b.lower(), b),
                )
        nothing = q.expression
        unread = (
            {
                c.alias.lower()
                for c in nothing.selects
                if c.meta.get(UNREAD_INPUT)
            }
            if isinstance(nothing, exp.Select)
            else set()
        )
        for key, (a, b) in pairs.items():
            if key in unread:  # replaced later: the input is not asked
                if unknown_call(key):  # kept for the Gap that names it
                    out.cols[key] = Col(key)
                continue
            a = a or _col(left, key, key)
            b = b or _col(right, key, key)
            if not outputs:  # one input: a row of either holds what it has
                a, b = self._held(key, a, b), self._held(key, b, a)
                a, b = _sure(left, key, a, b), _sure(right, key, b, a)
            out.cols[key] = Col(
                (a or b).name,
                (a.origins if a else frozenset())
                | (b.origins if b else frozenset()),
                a.doubt if a and a.doubt else (b.doubt if b else ""),
                _joined_up(c.by_row for c in (a, b) if c),
            )
        return out

    def _held(
        self, key: str, col: Col | None, other: Col | None
    ) -> Col | None:
        """One union side's column, doubted if a list may omit it.

        Returned unchanged unless the other side reads the column and the
        writing step's list may leave it out.

        Args:
            key: The lowercase column name being combined.
            col: This side's column, or None.
            other: The other side's column, or None.

        Returns:
            This side's column, or a copy marked doubtful.
        """
        if not (col and other and col.origins and other.origins):
            return col
        for library, table, name in sorted(col.origins):
            ref = self.inputs.get((library, table))
            frame = self.frames.get(id(ref.writer)) if ref else None
            if frame and frame.passes(name) is None:
                return Col(col.name, doubt=_also(key, [ref.label]))
        return col

    def _source(self, node: exp.Expression, ctes: dict) -> Base | Frame | None:
        """The frame or base a FROM or JOIN node reads.

        An unqualified name that is a CTE is read as that CTE, not as a table.

        Args:
            node: A table or subquery node from a FROM or JOIN.
            ctes: Frames of the CTEs in scope, keyed by name.

        Returns:
            The base for a table, the frame for a subquery, or None.
        """
        if isinstance(node, exp.Table):
            name = node.name.lower()
            if not node.db and name in ctes:
                return ctes[name]
            ref = self.inputs.get((library_of(node.db), name))
            return Base(ref, self) if ref else None
        if isinstance(node, exp.Subquery):
            return self.query(node.this, ctes)
        return None

    def _sources(self, sel: exp.Select, ctes: dict) -> dict:
        """Maps the FROM and JOIN sources of a SELECT by alias.

        A source with no alias gets a positional key, and a table is also found
        by its name.

        Args:
            sel: The SELECT whose sources are mapped.
            ctes: Frames of the CTEs in scope, keyed by name.

        Returns:
            Sources keyed by alias, and by table name where a table has one.
        """
        found: dict = {}
        start = sel.args.get("from_") or sel.args.get("from")
        nodes = [start.this] if start is not None else []
        nodes += [j.this for j in sel.args.get("joins") or ()]
        flat: list = []
        for node in nodes:
            flat += _joined(node)
        for i, node in enumerate(flat):
            source = self._source(node, ctes)
            if source is None:
                source = Frame(doubt="a source that is not a table")
            alias = (node.alias_or_name or f"#{i}").lower()
            found[alias] = source
            if isinstance(node, exp.Table):
                found.setdefault(node.name.lower(), source)
        return found

    def _select(self, sel: exp.Select, ctes: dict) -> Frame:
        """Builds the frame of columns one SELECT writes.

        PROC SQL keeps the first copy of a name a `*` gives, not a later alias
        of it. In a DATA step, names read by clauses are held once every input
        is open.

        Args:
            sel: The SELECT to build the columns of.
            ctes: Frames of the CTEs in scope, keyed by name.

        Returns:
            The frame of columns the SELECT writes.
        """
        sources = self._sources(sel, ctes)
        frame = Frame(overlaid=self.data_step)
        copied: set[str] = set()  # the names a `*` gave
        for item in sel.expressions:
            star = item if isinstance(item, exp.Star) else None
            qualifier = ""
            if isinstance(item, exp.Column) and isinstance(
                item.this, exp.Star
            ):
                star, qualifier = item.this, item.table.lower()
            if star is not None:
                before = set(frame.cols)
                self._star(star, qualifier, sources, frame, sel)
                copied |= set(frame.cols) - before
                continue
            if item.alias_or_name.lower() in SPECIAL_LISTS:
                self._picked(item, sources, frame, sel)
                continue
            # PROC SQL keeps the column a `*` gave, not a later alias of it
            name = item.alias_or_name.lower()
            if not self.data_step and (
                name in copied or _read_of_copy(name, sel, sources, frame)
            ):
                continue
            col = self._expression(item, sources, frame.cols, sel)
            frame.cols[col.name.lower()] = col
            if item.meta.get("marker"):
                frame.markers.add(col.name.lower())
        if frame.opens:
            if self.data_step:
                # once every input is open: any of them may hold the name
                for item in list(frame.opens):
                    if isinstance(item.base, Frame):
                        new = {old: n for n, old in item.renamed.items()}
                        for col in list(item.base.cols.values()):
                            name = new.get(col.name.lower(), col.name)
                            if item.has(name.lower()):
                                self._hold(frame, frame.opens, name)
                if sel.args.get("joins"):
                    self._others(sel, sources, frame)
            self._named(sel, sources, frame)
        return frame

    def _others(self, sel: exp.Select, sources: dict, frame: Frame) -> None:
        """Doubts a merged name that another `*` input may hold.

        A merge takes a name its listed inputs hold from them, and the `*` of
        another input may hold it too, so it gives that name no source.

        Args:
            sel: The SELECT holding the merge.
            sources: Sources of the SELECT, keyed by alias.
            frame: The frame whose columns are changed in place.
        """
        stars: dict[str, Open] = {}
        for item in sel.expressions:
            if isinstance(item, exp.Column) and isinstance(
                item.this, exp.Star
            ):
                alias = item.table.lower()
                for one in frame.opens:
                    if one.base is sources.get(alias):
                        stars[alias] = one
        keys = {
            c.name.lower()
            for join in sel.args.get("joins") or ()
            for c in join.args["on"].find_all(exp.Column)
        }
        for item in sel.expressions:
            key = item.alias_or_name.lower()
            tables = {
                c.table.lower()
                for c in item.find_all(exp.Column)
                if c.name.lower() == key and c.table
            }
            # a marker is ours, so no table of the SAS may hold it too
            if any(
                isinstance(sources.get(t), Frame) and key in sources[t].markers
                for t in tables
            ):
                continue
            if not tables or key in keys or key not in frame.cols:
                continue
            col, unsure = frame.cols[key], []
            for alias, one in stars.items():
                old = one.renamed.get(key, key)
                has = one.base.has(old)
                if alias in tables or has is False:
                    continue
                if has or key in one.renamed or one.base.was_read(old):
                    origins, doubt, _ = one.base.lookup(old) or NOTHING
                    col.origins |= origins
                    col.doubt = _joined_up((col.doubt, doubt))
                else:
                    unsure += one.tables()
            if unsure:
                col.doubt = _joined_up((col.doubt, _also(key, unsure)))

    def _named(self, sel: exp.Select, sources: dict, frame: Frame) -> None:
        """Keeps columns a SELECT names that its `*` copies.

        Covers names used in a WHERE, a join, or a test of a row, not only the
        select list.

        Args:
            sel: The SELECT whose names are kept.
            sources: Sources of the SELECT, keyed by alias.
            frame: The frame whose columns are extended.
        """
        held: dict[str, list[Open]] = {}
        for place, column in all_columns(sel):
            if isinstance(column.this, exp.Star):
                continue
            name = column.name.lower()
            qualifier = column.table.lower()
            inner = place.find_ancestor(exp.Select)
            if inner is not sel and (
                qualifier not in sources
                or any(
                    t.alias_or_name.lower() == qualifier
                    for t in inner.find_all(exp.Table)
                )
            ):
                continue
            if qualifier:
                owners = [s for s in [sources.get(qualifier)] if s]
            else:
                owners = _owners(sources, name)
            copies = [o for o in frame.opens if o.base in owners]
            if any(all(o.base is not s for o in copies) for s in owners):
                continue  # one of its owners is not copied whole
            moved = {
                old: new for o in copies for new, old in o.renamed.items()
            }
            kept = moved.get(name, column.name)
            held.setdefault(kept, []).extend(copies)
        for name, found in held.items():
            copies = list(dict.fromkeys(found))
            if not self.data_step:  # the first table's, as for a `*`
                copies = sorted(copies, key=frame.opens.index)[:1]
            self._hold(frame, copies, name)

    def _picked(
        self,
        item: exp.Expression,
        sources: dict[str, Base | Frame],
        frame: Frame,
        sel: exp.Select,
    ) -> None:
        """Records a SAS column list such as `_numeric_`.

        `_all_` is handled as a star copy; any other list adds each chosen
        source as picked.

        Args:
            item: The select item holding the list.
            sources: Sources of the SELECT, keyed by alias.
            frame: The frame that gets the picked sources.
            sel: The SELECT that holds the item.
        """
        for column in item.find_all(exp.Column):
            alias = column.table.lower()
            if column.name.lower() == "_all_":
                self._star(exp.Star(), alias, sources, frame, sel)
                continue
            chosen = [sources[alias]] if alias in sources else sources.values()
            for source in {id(s): s for s in chosen}.values():
                frame.opens.append(Open(source, picked=True))

    def _star(
        self,
        star: exp.Star,
        qualifier: str,
        sources: dict[str, Base | Frame],
        frame: Frame,
        sel: exp.Select,
    ) -> None:
        # PROC SQL keeps the first column of a name; NATURAL JOIN lays the
        # two over each other
        """Copies the columns a `*` gives from its source tables.

        PROC SQL keeps the first column of a name, but NATURAL JOIN lays the
        two over each other. EXCEPT, RENAME and REPLACE change the copied
        columns.

        Args:
            star: The star, with any EXCEPT, RENAME or REPLACE.
            qualifier: The table alias the star is qualified with, or empty.
            sources: Sources of the SELECT, keyed by alias.
            frame: The frame to add the copied columns to.
            sel: The SELECT that holds the star.
        """
        natural = any(
            j.args.get("method") == "NATURAL"
            for j in sel.args.get("joins") or ()
        )
        chosen = [sources[qualifier]] if qualifier in sources else []
        if not qualifier:
            chosen = list({id(s): s for s in sources.values()}.values())
        gone = {c.name.lower() for c in star.args.get("except_") or ()}
        renamed = {
            r.this.name.lower(): r.alias for r in star.args.get("rename") or ()
        }
        replaced = star.args.get("replace") or ()
        gone |= {r.alias.lower() for r in replaced}
        back = {new.lower(): old for old, new in renamed.items()}
        read = _in_order(chain_of(star).deciding)
        for source in chosen:
            names = source.names()
            copied = Open(source, gone, back, read=read)
            if names is None or copied.names() is None:
                frame.opens.append(copied)
                # what a subquery names is known, whatever else it holds
                names = (
                    # a DATA step's are held once every input is open
                    ([] if self.data_step else source.cols_named())
                    if isinstance(source, Frame)
                    else source.named()
                    if self.data_step
                    else source.earlier()
                )
                if isinstance(source, Base):
                    listed = set(map(str.lower, names))
                    names += [
                        n
                        for n in self.widening(source.ref)
                        if n.lower() not in listed
                    ]
                # a column renamed is named, so it is there to rename
                names += [n for n in renamed if n not in map(str.lower, names)]
            if not self.data_step and renamed:
                # the code renames them, so they are there, and under
                # their new names not yet: a shape of a later state
                listed = {n.lower() for n in names}
                lacked = [old for old in renamed if old not in listed]
                new = {renamed[old].lower() for old in lacked}
                names = [n for n in names if n.lower() not in new] + lacked
            for name in names:
                key = name.lower()
                shown = renamed.get(key, name)
                left = copied.lists.before(shown.lower())
                if key in SPECIAL_LISTS or left != (key, True):
                    continue
                first = None
                if not self.data_step:
                    first = frame.cols.get(shown.lower())
                if first and not natural:
                    continue
                origins, doubt, by_row = source.lookup(key) or (
                    frozenset(),
                    f"{name} is not found in any source",
                    "",
                )
                if first:
                    origins |= first.origins
                    doubt = first.doubt or doubt
                    by_row = first.by_row or by_row
                frame.cols[shown.lower()] = Col(
                    shown, origins, doubt, by_row, name, chain=read
                )
        for item in replaced:
            col = self._expression(item.this, sources, frame.cols, sel)
            col.name = item.alias
            frame.cols[item.alias.lower()] = col

    def _expression(
        self,
        item: exp.Expression,
        sources: dict[str, Base | Open | Frame],
        local: dict[str, Col],
        sel: exp.Select,
    ) -> Col:
        """Builds the column for one select item and its sources.

        Gathers the origins, doubts and row rules of the item, including its
        subqueries, and records the statement chain that makes its value.

        Args:
            item: The select item, possibly aliased, whose value is traced.
            sources: The tables the enclosing select reads, keyed by query
                alias.
            local: Columns already resolved in this query, keyed by name.
            sel: The select statement that the item belongs to.

        Returns:
            The column with its origins, doubts, row rules, formula and
            statement chain.
        """
        name = item.alias_or_name
        if name.startswith(CALL):
            name = ""  # SAS names it itself
        expression = item.this if isinstance(item, exp.Alias) else item
        origins: set[Origin] = set()
        doubts: list[str] = []
        rows: list[str] = []
        for inner in _subqueries(expression, sel):
            self.outer.append(sources)
            try:
                frame = self.query(inner, self.ctes)
            finally:
                self.outer.pop()
            for col in frame.cols.values():
                origins |= col.origins
                rows.append(col.by_row)
                if col.doubt:
                    doubts.append(col.doubt)
            if frame.opens or frame.doubt:
                doubts.append(
                    frame.doubt or "a subquery whose columns are not known"
                )
        for place, column in all_columns(expression):
            if column.meta.get(NOT_READ):
                continue
            if self.data_step and only_orders(column):
                continue
            # BY of proc rank only says which rows are ranked together
            if self.ranking and column.arg_key == "partition_by":
                continue
            if place.find_ancestor(exp.Select) is not sel:
                continue
            if isinstance(column.this, exp.Star):
                continue
            self.written.setdefault(column.name.lower(), column.name)
            found, doubt, by_row = self._column(column, sources, local)
            origins |= found
            rows.append(by_row)
            if doubt:
                doubts.append(doubt)
            for other in column.meta.get(SAME_KEY, ()):
                key = exp.column(column.name, table=other)
                origins |= self._column(key, sources, local)[0]
        # in a DATA step only what other rows give is read over a window
        if self.data_step and expression.find(exp.Window):
            rows.append(ON_ROWS)
        for call in expression.find_all(exp.Anonymous):
            if call.find_ancestor(exp.Select) is sel:
                into = rows if by_row_order(call) else doubts
                into.append(why_unsettled(call) or "")
        making, deciding = chain_of(expression)
        logic = _written(making)
        # a value held once is shown by the name that holds it, which
        # must not pass for a copy of the input of that name
        held = logic and HELD_KIND in expression.meta
        formula = logic if held else shown(expression)
        return Col(
            name,
            frozenset(origins),
            _joined_up(doubts),
            _joined_up(rows),
            logic or formula,
            chain=_in_order(making | deciding),
            formula=formula,
            reads=frozenset(
                c.name.lower() for c in expression.find_all(exp.Column)
            ),
        )

    def _column(
        self,
        column: exp.Column,
        sources: dict[str, Base | Open | Frame],
        local: dict[str, Col],
    ) -> Found:
        """Resolves one column reference to its origins and doubts.

        Looks the reference up in the named or matching source, then in the
        local columns and enclosing queries, and records why it cannot be
        settled.

        Args:
            column: The column reference to resolve, with an optional table
                qualifier.
            sources: The tables the query reads, keyed by query alias.
            local: Columns already resolved in this query, keyed by name.

        Returns:
            The origins found, the doubt if the column is unsettled, and the
            row rule that applies.
        """
        name = column.name.lower()
        qualifier = column.table.lower()
        if qualifier:
            source = sources.get(qualifier) or next(
                (o[qualifier] for o in reversed(self.outer) if qualifier in o),
                None,
            )
            if source is None:
                return frozenset(), f"{qualifier}.{name} names no source", ""
            found = source.lookup(name)
            if found is None:
                return frozenset(), f"{qualifier}.{name} is not a column", ""
            return found
        owners = _owners(sources, name)
        if len(owners) == 1:
            found = owners[0].lookup(name)
            if found is not None:
                return found
        if not owners:
            if name in local:
                col = local[name]
                return col.origins, col.doubt, col.by_row
            for outer in reversed(self.outer):
                held = [x for x in outer.values() if x.has(name)]
                if held:
                    return held[0].lookup(name)
            return frozenset(), f"{name} is not found in any source", ""
        why = AMBIGUOUS + (
            f"{name} may come from any of "
            + ", ".join(sorted({s.label for s in owners}))
        )
        return frozenset(), why, ""


def _by_row(step: Step, frame: Frame) -> None:
    """Flags plain copies whose rows depend on order.

    The columns that say which group a row is in are certain.

    Args:
        step: The step whose rows are chosen or paired by their order.
        frame: The frame whose columns are flagged in place.
    """
    ties = [f.message for f in step.flags if f.code == NODUPKEY_TIE]
    if step.statements[0].keyword != "data" and not ties:
        return
    paired = [f.message for f in step.flags if f.code == ROWS_PAIRED]
    chosen = _chosen_by(step.tree)
    why = (paired or ties or ([WHICH_ROW] if chosen else []))[:1]
    if not why:
        return
    certain = list(chosen)
    if paired:
        certain.append({k.lower() for k in step.key})
    keys = set.intersection(*certain)
    # a key may be renamed on input, and its origins have the name before
    before = {
        (label, old[0].lower())
        for label, lists in _reads(step)
        for k in keys
        if (old := lists.before(k))
    }
    for key, col in frame.cols.items():
        copied = {(f"{lib}.{t}", name.lower()) for lib, t, name in col.origins}
        if not (copied <= before if copied else key in keys):
            col.by_row = _joined_up((col.by_row, *why))


def _chosen_by(tree: exp.Expression) -> list[set[str]]:
    """Columns naming the group each row-order filter reads.

    Args:
        tree: The parsed SQL expression to search.

    Returns:
        One set of group column names for each filter value over other rows,
        with an empty set for a row counter.
    """
    groups = {}
    for alias in tree.find_all(exp.Alias):
        if window := alias.this.find(exp.Window):
            groups[alias.alias.lower()] = {
                c.name.lower() for c in window.args.get("partition_by") or ()
            }
    found = []
    for where in tree.find_all(exp.Where):
        found += [
            groups[c.name.lower()]
            for c in where.find_all(exp.Column)
            if c.name.lower() in groups
        ]
        if _counts_rows(where):
            found.append(set())
    return found


def _counts_rows(tree: exp.Expression) -> bool:
    """Whether a parsed expression counts rows by their order.

    Args:
        tree: The parsed expression to search for row-order calls.

    Returns:
        True if it calls a function that counts rows in order.
    """
    return any(by_row_order(call) for call in tree.find_all(exp.Anonymous))


def _may_have_made(name: str, made: set[str], numbered: set[str]) -> bool:
    """Whether a step may have made a given column name.

    Args:
        name: The column name to check, in lower case.
        made: The names the step may create.
        numbered: The stems of the numbered names the step may create.

    Returns:
        True if the name, or its stem without trailing digits, may have been
        made.
    """
    return name in made or name.rstrip("0123456789") in numbered


def _texts(step: Step | Stub) -> list[str]:
    """Each statement of a step, lower-cased with comments blanked.

    Args:
        step: The step whose statements are read.

    Returns:
        The statement texts, with comments blanked, lower-cased, stripped of
        surrounding space and of a trailing semicolon.
    """
    return [
        _QUOTED.sub(lambda m: " " if m[0].startswith("/*") else m[0], s.text)
        .strip()
        .rstrip(";")
        .lower()
        for s in step.statements
    ]


def _label(ref: TableRef) -> str:
    """The lower-case library.table label of a table reference.

    Args:
        ref: The table reference to label.

    Returns:
        The reference written as library.name in lower case.
    """
    return f"{ref.library}.{ref.name}".lower()


# `create table t (a num, ...)`: column definitions, not data set options
# a `keep` statement that lists by type keeps what the types are
_TYPE_KEEP = re.compile(r"keep\b.*\b_(?:numeric|character)_", re.I | re.S)
_DEFINES = re.compile(
    r"\s*create\s+table\s+[\w&.]+\s*\(\s*[a-z_]\w*\s+[a-z]"
    r"[\s\S]*\)\s*;?\s*\Z",
    re.I,
)


def _left(step: Step | Stub, name: str) -> tuple[str, bool] | None:
    """Name a column is left under inside a step, if kept.

    None means the lists do not leave the column, or it is an IN= variable that
    SAS writes to no table.

    Args:
        step: The step whose lists are checked.
        name: The column's name as the step leaves it.

    Returns:
        The name the column has inside the step with whether the lists surely
        leave it, or None.
    """
    if not step.statements:
        return name, True
    outside, inside = _own_lists(step)
    left = outside.before(name)
    if left and left[1]:
        left = inside.before(left[0])
    return None if left and left[0] in _in_names(step) else left


@lru_cache(maxsize=256)
def _in_names(step: Step | Stub) -> set[str]:
    """IN= variable names of a DATA step.

    Args:
        step: The DATA step or stub whose read options are checked.

    Returns:
        The set of IN= variable names, without the empty name.
    """
    return {lists.in_name for _, lists in _reads(step)} - {""}


@lru_cache(maxsize=256)
def _own_lists(step: Step | Stub) -> tuple[Lists, Lists]:
    """Lists on the table a step writes, and its own statement lists.

    Args:
        step: The step whose written table and statements are read.

    Returns:
        The lists on the table the step writes, and the lists from the step's
        own statements.
    """
    texts = _texts(step)
    inside = Lists()
    if step.statements[0].keyword == "data":
        written = _data_sets(texts[0])
        missing = UNREAD if "(" in texts[0] else Lists()
        said = {
            word: " ".join(
                text[len(word) :]
                for s, text in zip(step.statements, texts)
                if s.keyword == word
            )
            for word in ("keep", "drop", "rename")
        }
        inside = Lists(said["keep"] or None, said["drop"], said["rename"])
    else:
        written = _named_after(
            r"\bout\s*=|\btable\s",
            "; ".join(t for t in texts if not _DEFINES.match(t)),
        )
        missing = Lists()
    return dict(written).get(_label(step.output), missing), inside


def _reads(step: Step | Stub) -> list[tuple[str, Lists]]:
    """Tables a DATA step or sort reads, with their options.

    Args:
        step: The DATA step, sort or stub whose reads are found.

    Returns:
        Each table read with the lists of its options, or an empty list if
        there are none.
    """
    if not step.statements:
        return []
    texts = _texts(step)
    if step.statements[0].keyword != "data":
        sort = re.match(r"proc\s+sort\b", texts[0])
        return _named_after(r"\bdata\s*=", texts[0]) if sort else []
    return [
        read
        for s, text in zip(step.statements, texts)
        if s.keyword in READS
        for read in _data_sets(text)
    ]


# These write the columns their statements name, never all of an input's.
_SUMMARISING = {"means", "summary", "freq", "univariate", "transpose"} | {
    "tabulate"
}
_SELECT_STAR = re.compile(
    r"(?:\bselect|\bdistinct|,)\s*(?:([a-z_]\w*)\s*\.\s*)?\*"
    r"\s*(?=,|\bfrom\b|\binto\b|$)"
)


def copies_all(
    statement: Statement, source: str, target: str, names: set[str]
) -> bool:
    """Whether a statement copies unnamed source columns to target.

    In doubt, the answer is True.

    Args:
        statement: The statement that makes the hop.
        source: The source table label.
        target: The table the statement writes into.
        names: The columns the statement has a hop from.

    Returns:
        True if the statement may take source columns that it does not name.
    """
    text = blank_comments(statement.text).lower()
    for value in statement.macro_values:
        ref = rf"&{re.escape(value['name'].lower())}\b\.?"
        meant = str(value["value"]).lower()
        text = re.sub(ref, lambda _: meant, text)
    text = re.sub(r"'[^']*'|\"[^\"]*\"", "''", text).strip()
    source, target = source.lower(), target.lower()
    words = set(re.findall(r"\w+", text))
    if any(n.lower() not in words for n in names):
        return True
    parts = [p.strip() for p in text.split(";") if p.strip()]
    proc = re.match(r"proc\s+(\w+)", text)
    if parts and parts[0].split()[0] == "data":
        kept = any(p.split()[0] == "keep" and _explicit(p[4:]) for p in parts)
        made = dict(_data_sets(parts[0])).get(target, Lists())
        if kept or _explicit(made.keep):
            return False
        read = [
            lists
            for p in parts[1:]
            if p.split()[0] in READS
            for label, lists in _data_sets(p)
            if label == source
        ]
        return not read or not all(_explicit(x.keep) for x in read)
    if proc and proc[1] == "sort":
        options = _named_after(r"\b(?:data|out)\s*=", parts[0])
        return not any(
            label in (source, target) and _explicit(lists.keep)
            for label, lists in options
        )
    if proc and proc[1] != "sql":
        return proc[1] not in _SUMMARISING
    return _selects_all(text, source)


def _selects_all(text: str, source: str) -> bool:
    """Whether an SQL statement copies all of the source's columns.

    Args:
        text: The lower-case SQL statement text.
        source: The source table label in lower case.

    Returns:
        True if the statement may select every column of the source, including
        when it has no SELECT.
    """
    if not re.search(r"\bselect\b", text):
        return True  # `like`
    member = source.partition(".")[2]
    for star in _SELECT_STAR.finditer(text):
        alias = star[1]
        if alias is None or alias == member:
            return True
        bound = re.findall(
            rf"([a-z_][\w.]*)\s*(?:\([^()]*\))?\s+(?:as\s+)?{alias}\b"
            r"(?!\s*\.)",
            text,
        )
        # an alias of no two-level table may be a subquery's
        if source in bound or not all("." in b for b in bound) or not bound:
            return True
    return False


def _explicit(keep: str | None) -> bool:
    """Whether a KEEP list names each column it keeps.

    Args:
        keep: The KEEP list text, or None if there is none.

    Returns:
        True if keep is set and holds no pattern or macro list.
    """
    return keep is not None and not re.search(
        r"[:&%-]|_(?:all|numeric|character|char)_", keep
    )


def _data_sets(text: str) -> list[tuple[str, Lists]]:
    """Tables a DATA, SET or MERGE statement names, with options.

    Args:
        text: The DATA, SET or MERGE statement text.

    Returns:
        Each table found, in order, with the lists of its options.
    """
    found = []
    position = len(text.split(None, 1)[0])
    while text[position:].strip():
        if text[position:].lstrip().startswith("="):  # `end=last`
            del found[-1:]
            position = text.index("=", position) + 1
            value = re.compile(r"\s*\S*").match(text, position)
            position = value.end() if value else len(text)
            continue
        try:
            written, position = take_dataset(text, position)
        except Refused:
            position += 1
            continue
        found.append(_data_set(written))
    return found


def _named_after(lead: str, text: str) -> list[tuple[str, Lists]]:
    """Tables named right after each match of a lead pattern.

    Args:
        lead: The regular expression that matches the text just before each
            table name.
        text: The statement text to search.

    Returns:
        Each table that could be read after a match, with the lists of its
        options.
    """
    found = []
    for place in re.finditer(lead, text):
        try:
            found.append(_data_set(take_dataset(text, place.end())[0]))
        except Refused:
            continue
    return found


def _data_set(written: str) -> tuple[str, Lists]:
    """Splits a written dataset name and its options into lists.

    Options that cannot be read give the unread lists, so callers do not trust
    them.

    Args:
        written: The dataset name, with any parenthesised options as written.

    Returns:
        The table label, qualified with work. when no library is given, and its
        option lists.
    """
    label, _, options = written.partition("(")
    label = label.strip()
    label = label if "." in label else f"work.{label}"
    try:
        said = dict(split_options(options.rstrip().removesuffix(")")))
    except Refused:
        return label, UNREAD
    keep, drop, rename = (
        re.sub(r"^\s*\(|\)\s*$", "", said[word]) if word in said else None
        for word in ("keep", "drop", "rename")
    )
    in_name = said.get("in", "").strip()
    return label, Lists(keep, drop or "", rename or "", in_name)


def _unsure(name: str) -> str:
    """Explains why a column may be left out by an option.

    Args:
        name: The column name that a keep, drop or rename may not cover.

    Returns:
        A message saying the column may be left out.
    """
    return (
        f"{name} may be left out: a keep, drop or rename does not say by "
        "name which columns it means"
    )


def _read_of_copy(
    name: str, sel: exp.Select, sources: dict, frame: Frame
) -> bool:
    """Checks whether a star surely supplies the named column.

    The SELECT must read the column, and CALCULATED is already swapped out.

    Args:
        name: The column name to look for.
        sel: The SELECT whose expressions and WHERE clause are searched.
        sources: Mapping of aliases to the sources they name.
        frame: The frame holding the open sources of the query.

    Returns:
        True when the star surely gives the name, else False.
    """
    bases = [o.base for o in frame.opens if not o.picked]
    if not bases:
        return False
    for place in (*sel.expressions, sel.args.get("where")):
        for at, column in all_columns(place) if place else ():
            if at.find_ancestor(exp.Select) is not sel:
                continue
            if column.name.lower() != name:
                continue
            qualifier = column.table.lower()
            if qualifier:
                owners = [s for s in [sources.get(qualifier)] if s]
            else:
                owners = _owners(sources, name)
            if owners and all(any(s is b for b in bases) for s in owners):
                return True
    return False


def _one_import(items: list[Open], name: str) -> bool:
    """Checks that one PROC IMPORT made every table in a loop.

    Each table gets the name as a copy of one column of its file.

    Args:
        items: The opens of the loop's tables, one per table.
        name: The column name to check.

    Returns:
        True when every table copies the name from the same import, else False.
    """
    first = _imported(items[0], name)
    return bool(first) and all(_imported(i, name) == first for i in items[1:])


def _imported(
    source: Open | Base | Frame | None, name: str
) -> tuple[int, str] | None:
    """Finds the PROC IMPORT that a column was copied from.

    Returns None where the column may come from somewhere else.

    Args:
        source: The open, base table or frame to start from.
        name: The column name at that source.

    Returns:
        The place of the PROC IMPORT and the column's name there, or None.
    """
    origins = None  # as the last step that names the column says
    while source is not None:
        if isinstance(source, Open):
            old = source._old(name)
            if not (old and old[1]):
                return None
            name, source = old[0], source.base
        elif isinstance(source, Base):
            ref = source.ref
            if origins not in (None, {(ref.library, ref.name, name)}):
                return None
            if ref.writer is None:
                return None
            if place := ref.writer.statements[0].import_place:
                return place, name
            origins = None
            source = source.walker.frames.get(id(ref.writer))
        else:
            if len(source.opens) != 1 or not source.passes(name):
                return None
            if origins is None and name in source.cols:
                origins = source.cols[name].origins
            source = source.opens[0]
    return None


def _owners(sources: dict, name: str) -> list:
    """Lists the sources that may hold a column.

    If exactly one source surely holds the name, only that one is returned.

    Args:
        sources: Mapping of names to sources, possibly with repeats.
        name: The column name to look for.

    Returns:
        The sources that may hold the name, or only the sure one.
    """
    owners = [
        s
        for s in {id(s): s for s in sources.values()}.values()
        if s.has(name) is not False
    ]
    sure = [s for s in owners if s.has(name)]
    return sure if len(sure) == 1 else owners


def _sure(
    side: Frame, key: str, col: Col | None, other: Col | None
) -> Col | None:
    """Returns the column unless its side only guesses at it.

    The other side reads the name from somewhere, and this side is a star over
    columns that are not known, so the column is doubtful here.

    Args:
        side: The frame on one side of the union.
        key: The column key to check on that side.
        col: The column from this side, or None.
        other: The column from the other side, or None.

    Returns:
        The column, or a copy of it marked as doubtful, or None.
    """
    if not (col and other and other.origins and col.origins):
        return col
    if key in side.cols or side.has(key) is not None:
        return col
    return Col(col.name, doubt=_also(key, side.tables()))


def _joined_up(reasons: Iterable[str | None]) -> str:
    """Joins distinct non-empty reasons into one message.

    Args:
        reasons: The reasons, possibly empty or repeated.

    Returns:
        The distinct non-empty reasons joined by semicolons.
    """
    return "; ".join(filter(None, dict.fromkeys(reasons)))


def _also(name: str, tables: list[str]) -> str:
    """Says a name may also be in tables of unknown columns.

    Args:
        name: The column name that is doubtful.
        tables: The tables that may hold it, repeats allowed.

    Returns:
        A message naming the tables that may also hold the name.
    """
    held = ", ".join(dict.fromkeys(tables))
    return f"{AMBIGUOUS}{name}{MAY_ALSO}{held}, whose columns are not known"


def _col(frame: Frame, key: str, name: str) -> Col | None:
    """Builds a Col for a key found in a frame, else None.

    Args:
        frame: The frame to look the key up in.
        key: The key to look up in the frame.
        name: The column name to give the Col.

    Returns:
        A Col of the name built from what the frame found, or None.
    """
    found = frame.lookup(key)
    return Col(name, *found) if found else None


def _subqueries(expression: exp.Expression, sel: exp.Select) -> list:
    """Lists the outermost queries written inside an expression.

    Args:
        expression: The expression to search.
        sel: The enclosing SELECT, which is left out of the result.

    Returns:
        The nested SELECT and UNION nodes, not descending into them.
    """
    found = []
    for node in expression.walk(
        prune=lambda n: isinstance(n, (exp.Select, exp.Union))
    ):
        node = node[0] if isinstance(node, tuple) else node
        if isinstance(node, (exp.Select, exp.Union)) and node is not sel:
            found.append(node)
    return found


def _joined(node: exp.Expression) -> list[exp.Expression]:
    """Lists a table and the tables a parenthesised join brings.

    Args:
        node: The table or parenthesised join to expand.

    Returns:
        The table followed by the tables its joins bring, in order.
    """
    if isinstance(node, exp.Subquery) and isinstance(node.this, exp.Table):
        node = node.this
    out = [node]
    if isinstance(node, exp.Table):
        for join in node.args.get("joins") or ():
            out += _joined(join.this)
    return out
