"""What one row of a table stands for, as its code shows it.

The columns whose values no two rows share, and the evidence.

The evidence is a primary key, `proc sort nodupkey`, `group by`,
`select distinct` or the business key of a DI loader. It holds for the table
as last written: a later step that can add rows ends it, a plain copy or a
filter keeps it. A wrong grain is far worse than none, so a step gives or
keeps one only when all of its text is read: each statement, word and data
set option is of a form listed here, and whatever is left over ends the
grain of what the step can write. The same holds of a step that is not sure
to run. `read_job` follows one program; `settle` combines what each writer
of a table leaves.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import NamedTuple

from sas_lineage.models import LibrefAlias
from sas_lineage.parser.assembly import Assembly
from sas_lineage.parser.constraints import ConstraintReader
from sas_lineage.parser.failed_program import Failures
from sas_lineage.parser.gap_answers import JobCode
from sas_lineage.parser.sql_tokeniser import scan_tokens, split_top_level
from sas_lineage.parser.statement_walk import Walked, walk
from sas_lineage.parser.table_identity import table_named
from sas_lineage.parser.walker import relative_path
from sas_lineage.translator.sas_sql_text import SPECIAL_LISTS


class Grain(NamedTuple):
    """The columns that tell the rows of a table apart, and the evidence.

    The columns are the ones no two rows share, and evidence names the code
    that shows them.
    """

    columns: tuple[str, ...]  # lower case
    evidence: str


class Doubt(NamedTuple):
    """Why no grain can be told for a table.

    The reason is a short phrase that names what is not read.
    """

    reason: str  # why no grain can be told


Fact = Grain | Doubt
# No rows are in the table: what is appended next is all it holds.
EMPTY = Doubt("it is only emptied or made with no rows")
_UNREAD = Doubt("a step that is not read may write it")
# The surest first, for one set of columns that several jobs show.
_EVIDENCE = (
    "primary_key",
    "business_key",
    "nodupkey",
    "group_by",
    "select_distinct",
)

TableOf = Callable[[str], str | None]
# (table id, column in lower case) to its length, where one is stated.
LengthOf = Callable[[str, str], int | None]

_REF = r"(?:[\w&]+\.+)?[\w&]+"
_STRING = r"""'(?:[^']|'')*'[a-z]*|"(?:[^"]|"")*"[a-z]*"""
# `(...)`, holding quoted text and one level of brackets
_BRACKETS = rf"""\((?:{_STRING}|\((?:{_STRING}|[^()'"])*\)|[^()'"])*\)"""
_NAMES = r"[a-z_]\w*(?:\s+[a-z_]\w*)*"
# Statements outside any step that write no table.
_GLOBAL = re.compile(
    r"(libname|filename|options?|title\d*|footnote\d*|goptions|ods)\b", re.I
)
# Macros of DI Studio and of SAS that write no table.
_HARMLESS = frozenset(
    "put global local symdel rcset rcsetds log4sas perfinit perfstrt "
    "perfstop perfend return abort".split()
)
_AGGREGATES = frozenset(
    "count freq n nmiss sum mean avg min max std stderr var range css "
    "uss".split()
)
_WORDS = frozenset(
    "case when then else end between and or not is null in like missing eq "
    "ne gt lt ge le".split()
)


# A column a SELECT expression names: no function and no table alias.
_COLUMN_REF = re.compile(r"(?<![\w.])(?:(\w+)\.)?([A-Za-z_]\w*)\b(?!\s*[(.])")


class _Table(NamedTuple):
    """A data set as a statement writes it, with its options.

    The options are the columns kept, dropped and renamed by the statement.
    """

    ident: str | None  # None where the name cannot be told
    keep: frozenset[str] | None = None
    drop: frozenset[str] = frozenset()
    rename: dict[str, str] = {}
    unread: bool = False  # not all of the options are understood

    def shape(self, fact: Fact) -> Fact:
        """What the table keeps of a fact, given its data set options.

        Args:
            fact: What the statement that writes the table leaves.

        Returns:
            The fact of the rows the table holds.
        """
        if self.unread:
            return Doubt("it has data set options that are not read")
        return _renamed(_kept(fact, self.keep, self.drop), self.rename)


def _kept(
    fact: Fact, keep: frozenset[str] | None, drop: Iterable[str]
) -> Fact:
    """What is left of a fact once a table keeps and drops columns.

    Args:
        fact: The fact being shaped.
        keep: The columns the table keeps; None to keep all of them.
        drop: The columns the table drops.

    Returns:
        The fact, or a Doubt where a column of its grain is lost.
    """
    if isinstance(fact, Grain):
        lost = [
            c
            for c in fact.columns
            if c in drop or (keep is not None and c not in keep)
        ]
        if lost:
            return Doubt(f"the table does not keep {', '.join(lost)}")
    return fact


def _renamed(fact: Fact, new: dict[str, str]) -> Fact:
    """A fact with the columns of its grain given their new names.

    Args:
        fact: The fact being renamed.
        new: Each column's new name, by its old name.

    Returns:
        The fact with new names, or the fact unchanged if it is a Doubt.
    """
    if isinstance(fact, Grain):
        return fact._replace(
            columns=tuple(new.get(c, c) for c in fact.columns)
        )
    return fact


def _names(text: str) -> list[str] | None:
    """A plain list of names; None for any other form, such as `a:`.

    Args:
        text: The text to read as names.

    Returns:
        The names in lower case, or None if the text is another form.
    """
    words = text.lower().split()
    if re.fullmatch(_NAMES, " ".join(words)) and not SPECIAL_LISTS & set(
        words
    ):
        return words
    return None


def _pairs(text: str) -> dict[str, str] | None:
    """`a=b c=d`; None where anything else is in ``text``.

    Args:
        text: The text to read as pairs of names.

    Returns:
        Each left name mapped to its right name, in lower case, or None if
        the text is another form.
    """
    pair = r"(\w+)\s*=\s*(\w+)"
    if not re.fullmatch(rf"\s*(?:{pair}\s*)+", text):
        return None
    return dict(re.findall(pair, text.lower()))


_DS_OPTION = re.compile(
    rf"""\s*(?:
    (?P<names>keep|drop)\s*=\s*
        (?P<list>(?:(?!\w+\s*=)[a-z_]\w*(?:\s+|$))+)
    | rename\s*=\s*\((?P<pairs>[\w\s=]*)\)
    | (?:where|index|sortedby)\s*=\s*{_BRACKETS}
    | (?:label|alter|read|write|pw)\s*=\s*(?:{_STRING}|\w+)
    | (?:compress|encoding|in|obs|firstobs|sortedby|genmax|bufsize|reuse)
        \s*=\s*(?:{_STRING}|[\w$.-]+)
    )\s*""",
    re.I | re.X,
)


def _table(ref: str, options: str, of: TableOf) -> _Table:
    """The data set a reference names, with its data set options read.

    Args:
        ref: The reference as the statement writes it.
        options: The text inside the brackets after the reference.
        of: Gives the table id of a reference.

    Returns:
        The data set, marked unread where an option is not of a known form.
    """
    keep: frozenset[str] | None = None
    drop: frozenset[str] = frozenset()
    rename: dict[str, str] = {}
    at = 0
    while at < len(options.rstrip()):
        found = _DS_OPTION.match(options, at)
        if not found:
            return _Table(of(ref), unread=True)
        at = found.end()
        if found["pairs"] is not None:
            pairs = _pairs(found["pairs"])
            if pairs is None:
                return _Table(of(ref), unread=True)
            rename.update(pairs)
        elif found["names"]:
            names = _names(found["list"])
            if names is None:
                return _Table(of(ref), unread=True)
            if found["names"].lower() == "keep":
                keep = frozenset(names)
            else:
                drop = frozenset(names)
    return _Table(of(ref), keep, drop, rename)


_WITH_OPTIONS = re.compile(rf"\s*({_REF})(\s*{_BRACKETS})?")


def _tables(text: str, of: TableOf) -> list[_Table] | None:
    """The data sets of a list such as `a(keep=x) lib.b`.

    Args:
        text: The list of data sets, as a statement writes it.
        of: Gives the table id of a reference.

    Returns:
        The data sets in order, or None where the text holds anything else.
    """
    found, at = [], 0
    while at < len(text.rstrip()):
        one = _WITH_OPTIONS.match(text, at)
        if not one or text[one.end() :][:1] not in ("", " ", "\n", "\t"):
            return None
        found.append(_table(one[1], (one[2] or "").strip()[1:-1], of))
        at = one.end()
    return found


_PROC_OPTION = re.compile(
    rf"\s*(\w+)(?:\s*=\s*({_STRING}|[\w&.]+|(?=\()))?(\s*{_BRACKETS})?"
)


def _options(head: str) -> list[tuple[str, str, str]] | None:
    """The options of a PROC statement, as (option, value, data set options).

    The PROC's name is left out; None where not all of it can be read so.

    Args:
        head: The text of the PROC statement.

    Returns:
        One tuple for each option, or None if not all of it can be read.
    """
    start = re.match(r"proc\s+\w+", head, re.I).end()
    found, at = [], start
    while at < len(head.rstrip()):
        one = _PROC_OPTION.match(head, at)
        if not one:
            return None
        found.append(
            (one[1].lower(), one[2] or "", (one[3] or "").strip()[1:-1])
        )
        at = one.end()
    return found


_SINGLE = r"'(?:[^']|'')*'"


# A reason names the kind of code, and never quotes it: the text has the
# values of macro variables in it, and one may be a password.
_UNFILLED = "a macro call or variable that is not filled in"
_UNREAD_PART = "a statement that is not read"
_STATEMENTS = frozenset(
    "abort array call cards continue datalines display do error file go goto "
    "infile input leave link list lostcard modify otherwise put remove "
    "replace select update when window".split()
)


def _unfilled(text: str) -> bool:
    """Whether a macro call or variable is left in the text.

    Args:
        text: The code to look in.

    Returns:
        True where the text is not all read, because a macro is not filled.
    """
    return bool(re.search(r"[%&][A-Za-z_]", re.sub(_SINGLE, "''", text)))


_SORT_OPTIONS = frozenset(
    "data out dupout nodupkey nodup noduprecs nodups equals noequals force "
    "tagsort threads nothreads sortsize overwrite presorted".split()
)
_APPEND_OPTIONS = frozenset(
    "base out data new force nowarn appendver getsort".split()
)
_SQL_OPTIONS = frozenset(
    "noprint print nowarn nolist feedback number stimer nostimer errorstop "
    "noerrorstop undo_policy inobs outobs loops threads nothreads remerge "
    "noremerge sortseq flow noflow double nodouble sortmsg warnrecurs "
    "reduceput constdatetime noconstdatetime buffersize".split()
)


class _Job:
    """What one program leaves of each table it writes.

    The job reads the statements in order, and keeps the fact of each table
    it has written.
    """

    def __init__(
        self,
        of: TableOf,
        is_work: Callable[[str], bool],
        known: dict[str, Grain],
        length_of: LengthOf,
        bodies: dict[str, list[Walked]],
    ) -> None:
        """Start a job that has read no statement yet.

        Args:
            of: Gives the table id of a reference.
            is_work: Whether a table id is one that no later session reads.
            known: The grain of tables that other programs write.
            length_of: Gives the stated length of a column, where one is.
            bodies: The statements of each macro, by macro name.
        """
        self.of = of
        self.is_work = is_work
        self.known = known
        self.length_of = length_of
        self.bodies = bodies  # macro name to its statements
        self.called: set[str] = set()
        self.in_macro = False
        self.constraints = ConstraintReader()
        self.state: dict[str, Fact] = {}
        self.written: set[str] = set()
        self.tainted = False
        self.ods: set[str | None] = set()  # written by a later procedure
        self.transform = ""
        # target -> (source, key) of an `update ... where exists` by key
        self.updated: dict[str, tuple[str, frozenset[str]]] = {}

    def source(self, ident: str | None) -> Fact:
        """The fact of a table as the statements read so far leave it.

        Args:
            ident: The table id, or None where the name cannot be told.

        Returns:
            The fact of the table, or a Doubt where it is not known.
        """
        if ident in self.state:
            return self.state[ident]
        if ident and not self.is_work(ident) and ident in self.known:
            return self.known[ident]
        return Doubt("it is copied from a table whose grain is not known")

    def write(self, ident: str | None, fact: Fact) -> None:
        """Record the fact a statement leaves of a table.

        Args:
            ident: The table id written, or None where it cannot be told.
            fact: What the statement leaves of the table.
        """
        if ident is None:
            self.taint()
        else:
            self.state[ident] = fact
            self.written.add(ident)

    def taint(self) -> None:
        """Mark the job as tainted, and every table it has read as unread.

        A tainted job leaves no table with a grain it can trust.
        """
        self.tainted = True
        for ident in self.state:
            self.state[ident] = _UNREAD

    def unsurely(self, run: Callable[[], None]) -> None:
        """Run what may not run: nothing it writes has a grain.

        Args:
            run: The code that may or may not run.
        """
        before, self.written = self.written, set()
        run()
        for ident in self.written:
            if ident in self.state:
                self.state[ident] = _MAYBE
        self.written |= before

    def macro_writes(self, name: str) -> tuple[set[str | None], bool]:
        """What the macro may write, and whether that is not all of it.

        Args:
            name: The name of the macro.

        Returns:
            The table ids the macro may write, and whether it may write more
            than these.
        """
        body = self.bodies[name]
        others = {n: b for n, b in self.bodies.items() if n != name}
        inside = _Job(
            self.of, self.is_work, self.known, self.length_of, others
        )
        inside.in_macro = True
        inside.transform = self.transform
        _follow(inside, body)
        # A fragment for a step or a query the caller has open.
        fragments = {
            self.of(ref)
            for walked in body
            for ref in _CHANGES.findall(walked.text)
            if ref.lower() != "_null_"
        }
        return inside.written | inside.ods | fragments, inside.tainted

    def call(self, name: str, sure: bool) -> None:
        """Read a macro call, and what the macro writes.

        Args:
            name: The name of the macro called.
            sure: Whether the call is certain to run.
        """
        if name not in self.bodies:
            self.taint()
            return
        self.called.add(name)
        for walked in self.bodies[name]:
            self.constraints.read(
                walked.text, self.of, sure=sure and walked.sure
            )
        written, unknown = self.macro_writes(name)
        for ident in written:
            self.write(ident, Doubt("a macro writes it"))
        if unknown:
            self.taint()

    # One step, `steps` being its statements, the first of them `data` or
    # `proc`.

    def data(self, steps: list[str]) -> None:
        """Read a DATA step, and the tables it writes.

        Args:
            steps: The statements of the step, the first of them `data`.
        """
        head = steps[0][4:]
        option = re.search(r"/(?![^(]*\))(.*)$", head, re.S)
        if option:
            head = head[: option.start()]
        listed = _tables(head, self.of_or_null)
        if listed is None:
            self.taint()
            return
        targets = [t for t in listed if t.ident != "_null_"]
        body = steps[1:]
        words = [s.split(None, 1)[0].lower() for s in body]
        text = ";".join(body).lower()
        ran = re.findall(r"call execute\s*\(\s*(?:'%(\w+);'\s*\))?", text)
        if not all(map(_harmless, ran)):
            self.taint()
        # A hash object writes the data set its `output` names.
        hashed = re.findall(
            r"""\.output\s*\(\s*(?:dataset\s*:\s*["']([\w.]+)["']\s*\))?""",
            text,
        )
        for name in hashed:
            doubt = Doubt("a hash object writes it")
            self.write(self.of(name) if name else None, doubt)
        unread = _UNFILLED if any(map(_unfilled, body)) else ""
        if option and not re.fullmatch(rf"\s*view\s*=\s*{_REF}\s*", option[1]):
            unread = "an option after `/`"
        reads = {"set", "merge", "modify", "update", "input", "infile"}
        fact: Fact | Callable[[_Table], Fact]
        if unread:
            fact = Doubt(f"a DATA step with {unread} writes it")
        elif "stop" in words and not reads.intersection(words):
            if "output" not in words:
                fact = EMPTY
            else:
                fact = Doubt("a DATA step that reads nothing writes it")
        else:
            fact = self._data_fact(targets, body)
        for target in targets:
            made = fact(target) if callable(fact) else fact
            self.write(target.ident, target.shape(made))

    def of_or_null(self, ref: str) -> str | None:
        """The table id of a reference, or `_null_` for the null data set.

        Args:
            ref: The reference as the statement writes it.

        Returns:
            The table id, or None where the name cannot be told.
        """
        return "_null_" if ref.lower() == "_null_" else self.of(ref)

    def _data_fact(
        self, targets: list[_Table], body: list[str]
    ) -> Fact | Callable[[_Table], Fact]:
        """The fact of every target, or why there is none.

        Args:
            targets: The data sets the DATA step writes.
            body: The statements of the step after its first.

        Returns:
            The fact of the targets, or a function that gives the fact of
            each target.
        """
        scd = "scd type 1" in self.transform
        doubt = "a DATA step with {} writes it"
        sets: list[str] = []
        merges: list[str] = []
        by: list[str] = []
        keep: set[str] | None = None
        drop: set[str] = set()
        rename: dict[str, str] = {}
        changed: set[str] = set()
        outputs: list[list[str]] = []
        for statement in body:
            action = re.sub(_STRING, "''", statement).strip()
            while found := re.match(
                r"(?:if\b.*?\bthen\b|else\b)", action, re.I
            ):
                action = action[found.end() :].strip()
            word = action.split(None, 1)[0].lower() if action else ""
            rest = action[len(word) :].strip()
            if assigned := re.match(
                r"(\w+)\s*(?:\{[^}]*\}\s*)?(?:=(?!=)|\+)", action
            ):
                changed.add(assigned[1].lower())
            elif word in ("", "if", "where", "format", "informat", "label"):
                continue
            elif word in ("retain", "end", "delete", "stop", "return"):
                continue
            elif word == "do" and not rest:
                continue
            elif word == "by":
                by += rest.lower().split()
            elif word == "set":
                sets.append(rest)
            elif word == "merge":
                merges.append(rest)
            elif word in ("keep", "drop"):
                names = _names(rest)
                if names is None:
                    return Doubt(
                        doubt.format(f"a `{word}` that is no list of names")
                    )
                if word == "keep":
                    keep = (keep or set()) | set(names)
                else:
                    drop |= set(names)
            elif word == "rename" and (pairs := _pairs(rest)):
                rename.update(pairs)
            elif word in ("length", "attrib"):
                # A shorter length can make two values one.
                changed |= set(re.findall(r"[a-z_]\w*", rest.lower()))
            elif word == "output":
                outputs.append(rest.lower().split())
            else:
                said = f"`{word}`" if word in _STATEMENTS else _UNREAD_PART
                return Doubt(doubt.format(said))
        if scd:
            if sets or outputs or len(merges) != 1:
                return Doubt("a merge writes it")
            return self._merged(merges[0], by, changed)
        if len(sets) != 1 or merges:
            return Doubt("a DATA step that does not read one table writes it")
        written: list[str | None] = []
        for names in outputs:
            written += (
                [self.of(n) for n in names]
                if names
                else [t.ident for t in targets]
            )
        if len(written) != len(set(written)):
            return Doubt("a DATA step can write a row of it more than once")
        if re.search(r"\b(point|nobs)\s*=", sets[0], re.I):
            return Doubt("a DATA step reads rows of it by number")
        if not sets[0].strip():
            return Doubt("a `set` that names no table writes it")
        # The strings were blanked to find the words; take `set` whole.
        whole = next(s for s in body if re.search(r"(?:^|\s)set\s", s, re.I))
        whole = re.split(r"(?:^|\s)set\s", whole, maxsplit=1, flags=re.I)[1]
        read = _tables(re.sub(r"\s(end|key)\s*=\s*\w+", "", whole), self.of)
        if read is None:
            return Doubt(doubt.format("a `set` that is not all read"))
        if len(read) != 1:
            return Doubt("a DATA step that stacks tables writes it")
        fact = read[0].shape(self.source(read[0].ident))
        if isinstance(fact, Grain) and changed.intersection(fact.columns):
            return Doubt("a DATA step changes a column of the grain")
        return _renamed(_kept(fact, keep, drop), rename)

    def _merged(
        self, merge: str, by: list[str], changed: set[str]
    ) -> Fact | Callable[[_Table], Fact]:
        """The fact of an SCD Type 1 Loader merge, or the doubt of it.

        The SCD Type 1 Loader merges the new rows into the target by the
        business key, and makes surrogate keys beside it.

        Args:
            merge: The text after `merge`, naming the two data sets.
            by: The columns of the `by` statement.
            changed: The columns the step assigns or changes.

        Returns:
            The doubt if the merge is not read, or a function that gives the
            fact of each target.
        """
        doubt = Doubt("a merge writes it")
        listed = _tables(merge, self.of)
        key = tuple(w for w in by if w != "descending")
        if listed is None or any(t.unread for t in listed):
            return doubt
        read = {t.ident for t in listed}
        if not key or len(read) != 2 or changed.intersection(key):
            return doubt

        def fact(target: _Table) -> Fact:
            """The fact of one target: a grain by the business key, or doubt.

            Args:
                target: The data set the merge writes.

            Returns:
                The grain by the business key, or the doubt of the merge.
            """
            if target.ident not in read:
                return doubt
            return Grain(key, "business_key")

        return fact

    def _named(self, head: str, names: str) -> _Table | None:
        """The data set after `data=`, `out=` and the like.

        Args:
            head: The text of the statement.
            names: The option names, as a regular expression alternation.

        Returns:
            The data set, or None where the statement has no such option.
        """
        found = re.search(rf"\b(?:{names})\s*=\s*", head, re.I)
        if not found:
            return None
        one = _WITH_OPTIONS.match(head, found.end())
        if not one:
            return _Table(None)
        return _table(one[1], (one[2] or "").strip()[1:-1], self.of)

    def _leftover(
        self, steps: list[str], options: frozenset[str], words: str
    ) -> str | None:
        """What kind of thing in a step is not of the forms read, if any.

        Args:
            steps: The statements of the step, the first of them the PROC.
            options: The options the procedure reads.
            words: The statements the procedure reads, space separated.

        Returns:
            A reason naming the kind of code not read, or None if all is read.
        """
        listed = _options(steps[0])
        if any(map(_unfilled, steps)):
            return _UNFILLED
        if listed is None:
            return "options that are not read"
        for name, _, _ in listed:
            if name not in options:
                return "an option that is not read"
        for statement in steps[1:]:
            word = statement.split(None, 1)[0].lower()
            if word not in words.split():
                return _UNREAD_PART
        return None

    def sort(self, steps: list[str]) -> None:
        """Read a PROC SORT, and the table it sorts into.

        Args:
            steps: The statements of the step, the first of them the PROC.
        """
        head = steps[0]
        read = self._named(head, "data")
        if read is None:
            self.taint()
            return
        out = self._named(head, "out")
        made = out or read
        dup = self._named(head, "dupout")
        if dup:
            self.write(dup.ident, Doubt("it holds rows a sort took out"))
        if unread := self._leftover(steps, _SORT_OPTIONS, "by where"):
            self.write(made.ident, Doubt(f"PROC SORT with {unread}"))
            return
        by = next(
            (s for s in steps[1:] if s.lower().startswith("by ")), "by"
        ).lower()
        key = tuple(w for w in by.split()[1:] if w != "descending")
        if any(name == "nodupkey" for name, _, _ in _options(head)):
            fact: Fact = Doubt("`nodupkey` is by a list of names")
            if _names(" ".join(key)) is not None:
                fact = Grain(key, "nodupkey")
            fact = read.shape(fact)
        else:
            fact = read.shape(self.source(read.ident))
        self.write(made.ident, made.shape(fact) if out else fact)

    def append(self, steps: list[str]) -> None:
        """Read a PROC APPEND, and the table it adds rows to.

        Args:
            steps: The statements of the step, the first of them the PROC.
        """
        head = steps[0]
        into = self._named(head, "base|out")
        read = self._named(head, "data|new")
        if into is None or into.ident is None:
            self.taint()
            return
        unread = self._leftover(steps, _APPEND_OPTIONS, "where")
        if unread:
            self.write(into.ident, Doubt(f"PROC APPEND with {unread}"))
        elif self.state.get(into.ident) is EMPTY and read and not into.unread:
            self.write(into.ident, read.shape(self.source(read.ident)))
        else:
            self.write(into.ident, Doubt("PROC APPEND adds rows to it"))

    def datasets(self, steps: list[str]) -> None:
        """Read a PROC DATASETS step, and the tables it changes.

        Args:
            steps: The statements of the step, the first of them the PROC.
        """
        listed = _options(steps[0])
        kept = {"lib", "library", "nolist", "nowarn", "memtype", "nodetails"}
        if listed is None or any(name not in kept for name, _, _ in listed):
            self.taint()
        found = re.search(r"\blib(?:rary)?\s*=\s*([\w&]+)", steps[0], re.I)
        library = found[1] if found else "work"
        modified = None
        for statement in steps[1:]:
            word, _, rest = statement.partition(" ")
            word = word.lower()
            if _unfilled(statement):
                self.taint()
            elif word == "modify":
                modified = self.of(f"{library}.{re.match(r'[\w&]*', rest)[0]}")
            elif word == "delete":
                for name in rest.split("(")[0].split("/")[0].split():
                    self.state.pop(self.of(f"{library}.{name}"), None)
            elif word == "rename":
                pairs = _pairs(rest)
                if pairs is None or modified not in self.state:
                    self.write(modified, Doubt("`rename` changes it"))
                else:
                    self.write(modified, _renamed(self.state[modified], pairs))
            elif word not in (
                "label format informat attrib index ic contents".split()
            ) or re.search(r"\bout\w*\s*=", statement, re.I):
                self.taint()

    def other(self, steps: list[str]) -> None:
        """Read a PROC that is not one of the others, and what it writes.

        Args:
            steps: The statements of the step, the first of them the PROC.
        """
        proc = steps[0].split()[1].lower()
        if proc in (
            "copy ds2 fedsql iml cimport download upload dbload".split()
        ):
            self.taint()
        for statement in steps:
            for name in re.findall(
                rf"\b\w*out\w*\s*=\s*({_REF})", statement, re.I
            ):
                self.write(
                    self.of(name), Doubt(f"PROC {proc.upper()} writes it")
                )

    # PROC SQL, a statement at a time.

    def sql(self, text: str) -> None:
        """Read one statement of PROC SQL, and the table it changes.

        Args:
            text: The statement, without its end `;`.
        """
        word = text.split(None, 1)[0].lower()
        if _unfilled(text):
            found = _CHANGES.findall(text)
            for ref in found:
                self.write(
                    self.of(ref), Doubt(f"PROC SQL with {_UNFILLED} writes it")
                )
            if not found and word != "select":
                self.taint()
        elif found := re.match(
            rf"create\s+(?:table|view)\s+({_REF})", text, re.I
        ):
            self.write(self.of(found[1]), self._created(text[found.end() :]))
        elif found := re.match(
            rf"delete\s+from\s+({_REF})(.*)$", text, re.I | re.S
        ):
            ident = self.of(found[1])
            rest = re.fullmatch(
                r"(?:\s+(?:as\s+)?(?!where\b)\w+)?(\s+where\b.*)?",
                found[2],
                re.I | re.S,
            )
            if not rest:
                self.write(ident, Doubt("a `delete from` that is not read"))
            elif not rest[1]:
                self.write(ident, EMPTY)
            else:
                self.write(ident, self.source(ident))
        elif found := re.match(rf"insert\s+into\s+({_REF})", text, re.I):
            self._inserted(self.of(found[1]), text)
        elif found := re.match(rf"update\s+({_REF})", text, re.I):
            self._updated(self.of(found[1]), text, text[found.end() :])
        elif found := re.match(r"drop\s+(?:table|view)\s+(.*)$", text, re.I):
            for name in found[1].split(","):
                self.state.pop(self.of(name.strip()), None)
        elif found := re.match(
            rf"alter\s+table\s+({_REF})\s+(.*)$", text, re.I | re.S
        ):
            ident = self.of(found[1])
            if not re.match(r"(add|drop)\b", found[2], re.I) or re.search(
                r"\b(drop\s+(?!constraint|primary)|modify)\b", text, re.I
            ):
                if ident in self.state:
                    self.write(ident, Doubt("`alter table` changes it"))
        elif word not in ("select", "title", "reset", "validate", "describe"):
            if not re.match(r"create\s+(?:unique\s+)?index\b", text, re.I):
                self.taint()

    def _created(self, rest: str) -> Fact:
        """The fact of the table that a `create table` statement makes.

        Args:
            rest: The text after the table's name.

        Returns:
            The fact of the new table, or a Doubt where it is not all read.
        """
        words = [t for t in scan_tokens(rest) if t.kind == "ident"]
        select = next((t for t in words if t.value == "select"), None)
        if select is None:
            return EMPTY
        if select.depth:
            return Doubt("a query in brackets makes it")
        # What stands between the name and the query: the table's options.
        before = re.fullmatch(
            rf"\s*({_BRACKETS})?\s*as\s*", rest[: select.start], re.I
        )
        if not before:
            return Doubt("a `create table` that is not all read makes it")
        table = _table("", (before[1] or "")[1:-1], lambda _: None)
        at: dict[str, tuple[int, int]] = {}
        for token in words:
            if token.depth or token.start < select.start:
                continue
            if token.value in ("union", "except", "intersect", "outer"):
                if token.value != "outer" or "from" in at:
                    return Doubt("a set operator or outer join makes it")
            elif token.value in ("from", "where", "group", "having", "order"):
                at.setdefault(token.value, (token.start, token.end))

        def clause(name: str) -> str:
            """The text of a clause of the query, or "" where there is none.

            Args:
                name: The keyword of the clause, in lower case.

            Returns:
                The clause's text, stripped of spaces.
            """
            if name not in at:
                return ""
            end = min(
                (start for start, _ in at.values() if start > at[name][0]),
                default=len(rest),
            )
            return rest[at[name][1] : end].strip()

        listed = rest[select.end : at.get("from", (len(rest),))[0]].strip()
        distinct = re.match(r"(distinct|unique)\b", listed, re.I)
        if distinct:
            listed = listed[distinct.end() :]
        written = split_top_level(listed)
        items = [_item(i) for i in written]
        fact = self._queried(items, clause, bool(distinct))
        if isinstance(fact, Grain):
            for (name, expr), item in zip(items, written, strict=True):
                if name in fact.columns and self._cut(
                    expr, item, clause("from")
                ):
                    fact = Doubt(f"`length=` may cut {name}, of the grain")
                    break
        return table.shape(fact)

    def _queried(
        self,
        items: list[tuple[str | None, str]],
        clause: Callable[[str], str],
        distinct: bool,
    ) -> Fact:
        """The fact of a query, from its SELECT items and clauses.

        Args:
            items: The (column name, expression) of each SELECT item.
            clause: Gives the text of a clause of the query by its keyword.
            distinct: Whether the query selects distinct rows.

        Returns:
            The fact of the query's rows, or why there is none.
        """
        if group := re.sub(r"^by\b", "", clause("group"), flags=re.I).strip():
            return _grouped(items, split_top_level(group), clause("having"))
        if distinct:
            names = tuple(name for name, _ in items)
            if all(names):
                return Grain(names, "select_distinct")
            return Doubt("`select distinct` of columns that are not all named")
        if any(_has_aggregate(expr) for _, expr in items):
            return Doubt("a summary with no `group by` makes it")
        read = re.fullmatch(
            rf"({_REF})(?:\s+(?:as\s+)?(?!\()\w+)?(?:\s*\((.*)\))?",
            clause("from"),
            re.I | re.S,
        )
        if not read:
            return Doubt("a query that reads more than one table makes it")
        source = _table(read[1], read[2] or "", self.of)
        fact = source.shape(self.source(source.ident))
        if not isinstance(fact, Grain):
            return fact
        if any(re.fullmatch(r"(?:\w+\.)?\*", expr) for _, expr in items):
            return fact
        names: dict[str, str] = {}
        for name, expr in items:
            if column := re.fullmatch(r"(?:\w+\.)?(\w+)", expr):
                names.setdefault(column[1].lower(), name)
        lost = [c for c in fact.columns if c not in names]
        if lost:
            return Doubt(f"the table does not keep {', '.join(lost)}")
        return _renamed(fact, names)

    def _cut(self, expr: str, item: str, sources: str) -> bool:
        """Whether a `length=` on the SELECT item can cut two values into one.

        That is so unless the column read is stated to be no longer.

        Args:
            expr: The expression of the SELECT item.
            item: The whole SELECT item, with its modifiers.
            sources: The text of the FROM clause.

        Returns:
            True where the length may cut values of the column.
        """
        bare = re.sub(_STRING, "''", item)
        length = re.search(r"\blength\s*=\s*(\d+)", bare, re.I)
        if not length:
            return False
        column = re.fullmatch(r"(?:(\w+)\.)?(\w+)", expr)
        if not column or re.search(r"\brename\s*=", sources, re.I):
            return True
        read = re.findall(
            rf"(?:^|\bjoin\s|,)\s*({_REF})(?:\s+(?:as\s+)?(\w+))?",
            sources,
            re.I,
        )
        if column[1]:
            read = [
                (ref, alias)
                for ref, alias in read
                if column[1].lower()
                in (alias.lower(), ref.lower().rpartition(".")[2])
            ]
        if len(read) != 1:
            return True
        known = self.length_of(self.of(read[0][0]), column[2].lower())
        return known is None or known > int(length[1])

    def _inserted(self, ident: str | None, text: str) -> None:
        """Read an `insert into` statement, and the table it adds rows to.

        Args:
            ident: The table id the rows are inserted into.
            text: The whole statement.
        """
        source, key = self.updated.pop(ident, (None, frozenset()))
        found = re.match(
            rf"insert\s+into\s+{_REF}\s*(?:\([\w\s,]*\))?\s*select\b"
            r"(?:(?!\b(?:from|select|union|except|intersect)\b).)*"
            rf"\bfrom\s+({_REF})(?:\s+(?:as\s+)?\w+)?\s+where\s+"
            rf"not\s+exists\s*\(\s*select\b.*?\bfrom\s+({_REF})"
            r"(?:\s+(?:as\s+)?\w+)?\s+where\s+(.*)\)\s*$",
            text,
            re.I | re.S,
        )
        if (
            found
            and "loader" in self.transform
            and self.of(found[1]) == source
            and self.of(found[2]) == ident
            and _matched(found[3]) == key
        ):
            before = self.known.get(source) or self.state.get(source)
            if isinstance(before, Grain) and set(before.columns) != key:
                self.write(
                    ident,
                    Doubt(
                        "the key of the loader and the "
                        "grain of its input disagree"
                    ),
                )
            else:
                columns = tuple(c for c in _ordered(found[3]) if c in key)
                self.write(ident, Grain(columns, "business_key"))
        else:
            self.write(ident, Doubt("`insert into` adds rows to it"))

    def _updated(self, ident: str | None, text: str, rest: str) -> None:
        """Read an `update` statement, and the table it changes.

        Args:
            ident: The table id that is updated.
            text: The whole statement.
            rest: The text after the table's name.
        """
        found = re.search(
            rf"\bwhere\s+exists\s*\(\s*select\b.*?\bfrom\s+({_REF})"
            r"(?:\s+(?:as\s+)?\w+)?\s+where\s+(.*)\)\s*$",
            text,
            re.I | re.S,
        )
        if found and (key := _matched(found[2])):
            self.updated[ident] = self.of(found[1]), key
        fact = self.source(ident)
        if isinstance(fact, Grain):
            changed = _set_columns(rest)
            if changed is None:
                fact = Doubt("an `update` that is not read")
            elif changed.intersection(fact.columns):
                fact = Doubt("`update` changes a column of the grain")
        self.write(ident, fact)


def _set_columns(rest: str) -> set[str] | None:
    """The columns that `[as t] set a=..., b=... [where ...]` writes.

    Args:
        rest: The text after the table's name in an `update` statement.

    Returns:
        The column names in lower case, or None where not all can be read.
    """
    found = re.match(r"(?:\s+(?:as\s+)?(?!set\b)\w+)?\s+set\b", rest, re.I)
    if not found:
        return None
    rest = rest[found.end() :]
    end = next(
        (
            t.start
            for t in scan_tokens(rest)
            if t.kind == "ident" and t.value == "where" and not t.depth
        ),
        len(rest),
    )
    columns = set()
    for part in split_top_level(rest[:end]):
        one = re.match(r"\s*(?:\w+\.)?(\w+)\s*=", part)
        if not one:
            return None
        columns.add(one[1].lower())
    return columns


def _ordered(condition: str) -> list[str]:
    """The columns that `s.a = t.a` names, in the order written.

    Args:
        condition: The text of a merge condition.

    Returns:
        The column names, in lower case.
    """
    return [c.lower() for c in re.findall(r"\.(\w+)\s*=", condition)]


def _matched(condition: str) -> frozenset[str]:
    """The columns of `s.a = t.a and s.b = t.b`; none for another form.

    Args:
        condition: The text of a merge or join condition.

    Returns:
        The columns that both sides name alike, or an empty set.
    """
    keys = set()
    for part in re.split(r"\band\b", condition.strip(), flags=re.I):
        found = re.fullmatch(r"\s*\w+\.(\w+)\s*=\s*\w+\.(\w+)\s*", part)
        if not found or found[1].lower() != found[2].lower():
            return frozenset()
        keys.add(found[1].lower())
    return frozenset(keys)


def _item(text: str) -> tuple[str | None, str]:
    """(column name, expression) of one SELECT item.

    Args:
        text: The SELECT item as written, with its modifiers.

    Returns:
        The column name in lower case, or None where it cannot be told, and
        the expression.
    """
    text = text.strip()
    modifier = (
        rf"\s+(?:length|format|informat|label)\s*=\s*(?:{_STRING}|[\w$.]+)$"
    )
    while text != (text := re.sub(modifier, "", text, flags=re.I).strip()):
        pass
    if found := re.fullmatch(r"(.*?)\s+as\s+(\w+)", text, re.I | re.S):
        return found[2].lower(), found[1].strip()
    if found := re.fullmatch(r"(?:\w+\.)?(\w+)", text):
        return found[1].lower(), text
    if found := re.fullmatch(r"((?:\w+\.)?\w+|.*\))\s+(\w+)", text, re.S):
        return found[2].lower(), found[1].strip()
    return None, text


def _without_aggregates(expr: str) -> tuple[str, bool]:
    """``expr`` with each summary function taken out, and whether any was.

    With two arguments `sum` or `max` works along a row, and stays.

    Args:
        expr: The expression to strip.

    Returns:
        The expression with each summary call replaced by 0, and whether one
        was replaced.
    """
    text = re.sub(_STRING, "''", expr)
    found_any = False
    for found in reversed(list(re.finditer(r"\b(\w+)\s*\(", text))):
        if found[1].lower() not in _AGGREGATES:
            continue
        depth, at = 1, found.end()
        commas = False
        while at < len(text) and depth:
            depth += (text[at] == "(") - (text[at] == ")")
            commas |= text[at] == "," and depth == 1
            at += 1
        if not commas:
            text = f"{text[: found.start()]} 0 {text[at:]}"
            found_any = True
    return text, found_any


def _has_aggregate(expr: str) -> bool:
    """Whether an expression sums rows, outside a scalar subquery.

    Args:
        expr: The expression of a SELECT item.

    Returns:
        True where a summary function takes the rows of the query.
    """
    # A scalar subquery sums its own rows.
    if re.match(r"\(\s*select\b", expr, re.I):
        return False
    return _without_aggregates(expr)[1]


def _refs(expr: str) -> set[tuple[str, str]]:
    """(table alias or "", column) of each column ``expr`` names.

    Args:
        expr: The expression to read.

    Returns:
        The lower case (alias, column) pairs, skipping SQL words.
    """
    found = _COLUMN_REF.findall(expr.lower())
    return {(q, name) for q, name in found if name not in _WORDS}


def _one_of(ref: tuple[str, str], refs: Iterable[tuple[str, str]]) -> bool:
    """Whether ``ref`` is surely one of ``refs``.

    It must be of the same name, and of no other table.

    Args:
        ref: The (alias, column) pair to look for.
        refs: The (alias, column) pairs that are known to be in the query.

    Returns:
        True where ``ref`` is surely one of ``refs``.
    """
    return any(
        ref[1] == name and (not ref[0] or not q or ref[0] == q)
        for q, name in refs
    )


def _named_by(
    written: str, items: list[tuple[str | None, str]]
) -> list[tuple[str | None, str]]:
    """The SELECT items that a `group by` column stands for.

    An alias of an expression over the same name does not: SAS groups by the
    column read.

    Args:
        written: The `group by` column, in lower case.
        items: The (column name, expression) of each SELECT item.

    Returns:
        The SELECT items the column stands for, possibly none.
    """
    if same := [i for i in items if i[1].lower() == written]:
        return same
    ref = next(iter(_refs(written)), ("", written))
    # Nor does a new name for another column: the table may hold one of
    # that name, and SAS groups by it.
    aliased = [
        (name, expr)
        for name, expr in items
        if name == written
        and not re.fullmatch(r"(?:\w+\.)?\w+", expr)
        and written not in {n for _, n in _refs(expr)}
    ]
    return aliased or [
        (name, expr)
        for name, expr in items
        if re.fullmatch(r"(?:\w+\.)?\w+", expr) and _one_of(ref, _refs(expr))
    ]


def _grouped(
    items: list[tuple[str | None, str]], group: list[str], having: str
) -> Fact:
    """The fact of a query with `group by`: the grouped columns, or a doubt.

    Args:
        items: The (column name, expression) of each SELECT item.
        group: The `group by` items, as written.
        having: The text of the `having` clause, or "".

    Returns:
        The grain of the grouped columns, or why none can be told.
    """
    columns: list[str] = []
    grouped: set[tuple[str, str]] = set()
    for written in group:
        written = written.strip().lower()
        if written.isdigit() and 0 < int(written) <= len(items):
            found = [items[int(written) - 1]]
        else:
            written = re.sub(r"^calculated\s+", "", written)
            if not re.fullmatch(r"(?:\w+\.)?\w+", written):
                return Doubt("`group by` an expression that is not a column")
            found = _named_by(written, items)
        if not found or not found[0][0] or _has_aggregate(found[0][1]):
            return Doubt(f"the table does not keep {written} of `group by`")
        name, expr = found[0]
        columns.append(name)
        plain = re.fullmatch(r"(?:\w+\.)?\w+", expr)
        grouped |= _refs(expr) if plain else {("", name)}
    # A column outside `group by` in `having` gives many rows a group.
    rest, summed = _without_aggregates(having)
    rest = re.sub(r"\bcalculated\s+\w+", " ", rest, flags=re.I)
    if re.search(r"\bselect\b", rest, re.I) or not all(
        _one_of(ref, grouped) for ref in _refs(rest)
    ):
        return Doubt("`having` can give many rows a group")
    for name, expr in items:
        if name in columns:
            continue
        rest, has = _without_aggregates(expr)
        summed |= has
        rest = re.sub(r"\bcalculated\s+\w+", " ", rest, flags=re.I)
        if rest.strip() == "*" or rest.strip().endswith(".*"):
            return Doubt("`group by` with `*` can give many rows a group")
        if not all(_one_of(ref, grouped) for ref in _refs(rest)):
            return Doubt("a column outside `group by` gives many rows a group")
    if not summed:
        return Doubt("`group by` with no summary only orders the rows")
    return Grain(tuple(columns), "group_by")


def read_job(
    statements: Sequence[Walked],
    of: TableOf,
    is_work: Callable[[str], bool],
    known: dict[str, Grain],
    length_of: LengthOf,
) -> dict[str, Fact]:
    """Table id to what the program leaves of each table it writes.

    ``known`` is the grain of tables that other programs write.

    Args:
        statements: The walked statements of the program, macros included.
        of: Gives the table id of a reference.
        is_work: Whether a table id is one that no later session reads.
        known: The grain of tables that other programs write.
        length_of: Gives the stated length of a column, where one is.

    Returns:
        The fact of each table the program writes that is not WORK.
    """
    bodies: dict[str, list[Walked]] = {}
    for walked in statements:
        if walked.macro:
            bodies.setdefault(walked.macro, []).append(
                walked._replace(macro="")
            )
    job = _Job(of, is_work, known, length_of, bodies)
    _follow(job, [w for w in statements if not w.macro])
    for name in bodies.keys() - job.called:
        for ident in job.macro_writes(name)[0] - {None}:
            job.write(ident, _MAYBE)
    for ident in job.ods:
        job.write(ident, Doubt("`ods output` writes it"))
    for declared in job.constraints.declared():
        held = job.state.get(declared.table_id)
        if not declared.key or held is _UNREAD:
            continue
        fact: Fact = Grain(declared.key, "primary_key")
        if isinstance(held, Grain) and set(held.columns) != set(declared.key):
            fact = _disagreement([held, fact])
        job.state[declared.table_id] = fact
    return {i: f for i, f in job.state.items() if not is_work(i)}


def _follow(job: _Job, statements: Iterable[Walked]) -> None:
    """Read each statement of a program in order, into the job.

    Args:
        job: The job that collects the facts of the tables.
        statements: The statements of the program, outside macros.
    """
    step: list[str] = []
    unsure = in_sql = sql_unsure = False

    def close() -> None:
        """Read the step being collected, and start the next one.

        The step is read as one unit, unless it is unsure, and then it is
        read as unsure. Nothing is read where no step is collected.
        """
        nonlocal step, unsure
        if step:
            words = step[0].split()
            name = "data" if words[0].lower() == "data" else words[1].lower()
            run = partial(getattr(job, _STEPS.get(name, "other")), step)
            if unsure:
                job.unsurely(run)
            else:
                run()
        step, unsure = [], False

    for walked in statements:
        text = walked.text
        lower = text.lower()
        if said := re.findall(r"Transform:\s*([^*]+)", walked.comment):
            job.transform = said[-1].strip().lower()
        job.constraints.read(text, job.of, sure=walked.sure)
        word = lower.split(None, 1)[0]
        if lower.startswith("%"):
            name = re.match(r"%(\w*)", lower)[1]
            if name in job.bodies or not _harmless(name):
                # Code of an unknown kind, in a step as well.
                if step:
                    step.append(text)
                job.call(name, walked.sure)
        elif re.match(r"ods\s+output\b", lower):
            job.ods |= {
                job.of(ref) for ref in re.findall(rf"=\s*({_REF})", text)
            }
        elif (
            word == "data"
            and not re.match(r"data\s*=", lower)
            or word == "proc"
            and lower != word
        ):
            close()
            in_sql = lower.split()[1:2] == ["sql"]
            if in_sql:
                options = _options(text)
                sql_unsure = not walked.sure or options is None
                sql_unsure |= any(
                    name not in _SQL_OPTIONS for name, _, _ in options or ()
                )
            else:
                step, unsure = [text], not walked.sure
        elif word in ("run", "quit"):
            unsure |= lower.split()[1:] == ["cancel"]
            # `run` does not end PROC SQL.
            if not (in_sql and word == "run"):
                close()
                in_sql = False
        elif in_sql:
            run = partial(job.sql, text)
            if sql_unsure or not walked.sure:
                job.unsurely(run)
            else:
                run()
        elif step:
            step.append(text)
            unsure |= not walked.sure
        elif not job.in_macro and not _GLOBAL.match(text):
            job.taint()
    close()


_STEPS = {
    "data": "data",
    "sort": "sort",
    "append": "append",
    "datasets": "datasets",
}
_MAYBE = Doubt("a step under `%if`, `%do` or a macro writes it")
_CHANGES = re.compile(
    r"(?:^data\s+(?!=)|create\s+(?:table|view)\s+|insert\s+into\s+|"
    r"delete\s+from\s+|^update\s+|\b(?:out|base)\s*=\s*)"
    rf"({_REF})",
    re.I,
)


def _harmless(name: str) -> bool:
    """Whether a macro call needs no body to be read.

    DI Studio's own `etls_` helpers that a job does not define time it.

    Args:
        name: The name of the macro called, in lower case.

    Returns:
        True for a macro that writes no table the job reads.
    """
    return name in _HARMLESS or name.startswith("etls_")


def _disagreement(grains: Iterable[Grain]) -> Doubt:
    """The doubt that several grains of one table disagree.

    Args:
        grains: The grains the code shows for the table.

    Returns:
        A Doubt that names what each piece of evidence says.
    """
    said = sorted(
        {f"{g.evidence} says {', '.join(g.columns)}" for g in grains}
    )
    return Doubt(f"the evidence disagrees: {'; '.join(said)}")


def settle(facts: Sequence[Fact]) -> Fact:
    """One answer for a table, from what each writer of it leaves.

    Args:
        facts: What each writer of the table leaves.

    Returns:
        The one grain the code agrees on, or the doubt that it cannot be told.
    """
    grains = [f for f in facts if isinstance(f, Grain)]
    if len({frozenset(g.columns) for g in grains}) > 1:
        return _disagreement(grains)
    doubts = sorted(
        f.reason for f in facts if isinstance(f, Doubt) and f is not EMPTY
    )
    if doubts:
        return Doubt(doubts[0])
    if not grains:
        return (
            EMPTY if facts else Doubt("no code that writes it shows its grain")
        )
    return min(grains, key=lambda g: (_EVIDENCE.index(g.evidence), g.columns))


def grain_tables(
    assembly: Assembly,
    writers: set[tuple[str, str]],
    aliases: list[LibrefAlias],
    job_code: Mapping[str, JobCode],
    failures: Failures,
    code_dir: Path | None,
) -> None:
    """Give each lasting table of the Assembly its grain, or the doubt.

    Args:
        assembly: The Provenance under construction.
        writers: (job id, table id) of every table that a job writes.
        aliases: The librefs that name one library.
        job_code: The code each job was read from.
        failures: Takes a job whose program cannot be read.
        code_dir: The folder of the code; None where there is none.
    """

    def is_work(ident: str) -> bool:
        """Whether a table is one that no later session reads.

        Args:
            ident: The table's id.

        Returns:
            True for a WORK table and for one not held.
        """
        table = assembly.tables.get(ident)
        return table is None or table.is_intermediate

    programs = {}
    for job_id, (source, resolver, _, path) in job_code.items():
        name = relative_path(path, code_dir)
        with failures.guard(job_id, name):
            statements = list(walk(source.code))
            programs[job_id] = (name, statements, resolver.mint)
    lengths = {
        (column.table_id, column.name.lower()): column.length
        for column in assembly.columns.values()
    }
    columns: dict[str, dict[str, str]] = {}
    for column in assembly.columns.values():
        names = columns.setdefault(column.table_id, {})
        names[column.name.lower()] = column.name
    wrote: dict[str, set[str]] = {}
    for job_id, table_id in writers:
        wrote.setdefault(table_id, set()).add(job_id)
    aliased = {i for a in aliases for i in (a.table_id_a, a.table_id_b)}
    products = [
        t
        for t in assembly.tables.values()
        if not t.is_intermediate and t.libref != "FILE"
    ]
    known: dict[str, Grain] = {}
    answers: dict[str, Fact] = {}
    # A copy takes its grain from a table another job writes, so read
    # again until no answer changes; a long chain of copies ends bare.
    for _ in range(5):
        left = {}
        for job_id, (name, statements, mint) in programs.items():
            with failures.guard(job_id, name):
                left[job_id] = read_job(
                    statements,
                    partial(table_named, mint=mint),
                    is_work,
                    known,
                    lambda ident, column: lengths.get((ident, column)),
                )
        for table in products:
            jobs = wrote.get(table.id, set()) | {
                j for j, facts in left.items() if table.id in facts
            }
            facts = [
                left.get(j, {}).get(
                    table.id,
                    Doubt("a job writes it in a way not read"),
                )
                for j in sorted(jobs)
            ]
            answer = settle(facts)
            if table.id in aliased:
                answer = Doubt("another libref names the same table")
            if isinstance(answer, Grain):
                names = columns.get(table.id, {})
                lost = [c for c in answer.columns if c not in names]
                if lost:
                    answer = Doubt(
                        f"the table has no column {', '.join(lost)}"
                    )
            answers[table.id] = answer
        found = {i: a for i, a in answers.items() if isinstance(a, Grain)}
        if found == known:
            break
        known = found
    for table in products:
        answer = answers[table.id]
        if isinstance(answer, Grain):
            names = columns[table.id]
            table.grain = [names[c] for c in answer.columns]
            table.grain_evidence = answer.evidence
        else:
            table.grain_doubt = answer.reason
