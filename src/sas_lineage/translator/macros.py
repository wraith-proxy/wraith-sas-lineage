"""Macro code worked out into the SAS text it makes.

`expand(source)` runs a closed list of the macro language: `%let`,
`%macro` with parameters and defaults, `&var` and `&&var&i`, `%if`, `%do i =
a %to b`, nested calls, `%index` and `%sysfunc` with `today date
datetime time intnx mdy putn inputn indexw findw`. Anything else is left in
the text as written and listed as a problem with its reason, so the
statements it touches become Stubs.

Each value remembers where it came from. A number or word set by a top-level
`%let` and used only as a value in the SQL becomes a dbt variable, and so
does the run clock. Such a value is written into the text as a sentinel
number that the dbt writer replaces with `{{ var(...) }}`. A value that is
used to decide something (a condition, a loop end, a name) is frozen: a
second pass treats it as the plain text it holds, since no variable could
change that.
"""

from __future__ import annotations

import datetime
import re
import zlib
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fnmatch import fnmatchcase
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, NamedTuple

from sas_lineage.macro_words import FUNCTIONS
from sas_lineage.parser import macro_text
from sas_lineage.secrets import blank, in_force, secret_name
from sas_lineage.translator import (
    one_value,
    run_time,
    sas_functions,
    stand_in,
    sysfunc_text,
    written_names,
)
from sas_lineage.translator.refused import Refused
from sas_lineage.translator.stand_in import SAME_TEXT, Unknown, unknown
from sas_lineage.translator.statements import (
    MAX_LOOP,
    paren_end,
    split_commas,
    without_comments,
    without_strings,
)

if TYPE_CHECKING:
    from sas_lineage.translator.shared import Library

COMMENT_LEFT_OPEN = "a /* in a macro value may comment out what follows"
BREAKING_COMMENT = re.compile(r"""/\*(?:(?!\*/).)*?[;'"&%]""", re.S)
CLOSED_COMMENT = re.compile(r""""[^"]*"|'[^']*'|(/\*.*?\*/)""", re.S)
NAME = r"[A-Za-z_]\w*"
REF = re.compile(rf"(?:&+{NAME}\.?)+")
ONE_REF = re.compile(rf"&({NAME})(\.?)")
WORD = re.compile(NAME)
# the left of a `%let`: a name, or text that may produce one
BUILT_NAME = re.compile(rf"\s*((?:&+{NAME}\.?|\w)+)\s*=")
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
_TYPED = re.compile(r"\s*(?:datalines|cards|lines)(4?)\s*;", re.I)
SPECIAL = re.compile(r"&|%|/\*|'|\"|;|\*")
SENTINEL = 5_000_000_000_000_000
EPOCH = datetime.date(1960, 1, 1)
NUMERIC_INFORMAT = re.compile(r"([0-9]{1,2})\.([0-9]{0,2})")
MAX_DEPTH = 20

FORMATS = {
    "date9": ("%d%b%Y", True, False),
    "yymmdd10": ("%Y-%m-%d", False, False),
    "yymmddn8": ("%Y%m%d", False, True),
    "yymmn6": ("%Y%m", False, True),
    "monyy7": ("%b%Y", True, False),
    "year4": ("%Y", False, True),
    "mmddyy10": ("%m/%d/%Y", False, False),
    "ddmmyy10": ("%d/%m/%Y", False, False),
}
INFORMATS = {
    "date9": "%d%b%Y",
    "yymmdd10": "%Y-%m-%d",
    "yymmdd8": "%Y%m%d",
    "mmddyy10": "%m/%d/%Y",
    "ddmmyy10": "%d/%m/%Y",
}
RUN_FUNCTIONS = {
    "today": "date",
    "date": "date",
    "datetime": "datetime",
    "time": "time",
}


# A reference SAS resolves, and the places around it: a comment and single
# quotes resolve nothing, and an apostrophe in double quotes quotes nothing.
_REFERENCE = rf"(?<!&)&(?P<name>{NAME})(?!\w)\.?"
_REFERENCE_IN = re.compile(_REFERENCE)
_PLACES = re.compile(
    rf"""/\*.*?\*/|(?:(?<=;)|\A)\s*%?\*[^;]*;|(?P<double>"[^"]*")|'[^']*'"""
    rf"|{_REFERENCE}",
    re.S,
)


class Unsupported(Exception):
    """Something outside the closed list; the message is the reason."""


class _Returned(BaseException):
    """A `%return` that runs: it ends the macro past every handler.

    It goes past every handler that keeps an unread construct.
    """


class _Goto(BaseException):
    """A `%goto` that runs: what stands before its label is left out."""

    def __init__(self, to: int) -> None:
        """Stores the target value.

        Args:
            to: Target value to store.
        """
        self.to = to


# may skip code further down the macro, where the reader cannot say
JUMPS = re.compile(r"%(return|goto)\b", re.I)
_LEAVES = re.compile(r"%(return|goto|abort)\b", re.I)
_UNSURE = "what runs rests on an unconfirmed reading"
_IMPORT = re.compile(r"\bproc\s+import\b", re.I)


@dataclass(frozen=True)
class Run:
    """A run-clock value, described by `ops` and `fmt`.

    `ops` are `intnx` steps as `(interval, count, align)`. `fmt` is `(strftime,
    upper)` once the value has been written out as text.
    """

    kind: str
    ops: tuple[tuple[str, int, str], ...] = ()
    fmt: tuple[str, bool] | None = None
    numeric: bool = True


@dataclass(frozen=True)
class Source:
    """Where a value came from: a variable set by hand, or the run clock."""

    name: str
    default: str = ""
    run: Run | None = None
    query: str = ""
    many: bool = False
    why: str = ""


@dataclass(frozen=True)
class Value:
    """A macro variable value, with where it came from."""

    text: str
    source: Source | None = None
    date: bool = False
    unknown: Unknown | None = None
    """The call that made it, when the reading for lineage cannot say what
    it gives (`stand_in`)."""
    unsettled: bool = False
    """It rests on `sysfunc_text.BLANKS_LEFT_OUT`."""
    may_be_set: bool = False
    """Empty, but code that was not read ran since and may have set it."""


@dataclass(frozen=True)
class Variable:
    """A dbt variable, with its `sentinel`, `expression` and `default`.

    `sentinel` is the number that stands for it in the worked-out text.
    `expression` is what replaces it inside `{{ }}`. `default` is the text of a
    hand-set value, or None for the run clock.
    """

    sentinel: int
    name: str
    default: str | None
    expression: str


def hand_set(name: str, default: str) -> str:
    """Expression of a hand-set macro variable.

    Args:
        name: Macro variable name.
        default: Value set by hand, as text.

    Returns:
        The var expression, with a number unquoted and text quoted.
    """
    shown = default if NUMBER.fullmatch(default) else repr(default)
    return f"var({name!r}, {shown})"


@dataclass(frozen=True)
class Problem:
    """A 1-based line range of worked-out text that is left untranslated.

    The reason it is not translated is given with the range.
    """

    first: int
    last: int
    reason: str


@dataclass(frozen=True)
class Expansion:
    """`lines[k]` gives the source line of worked-out line `k + 1`.

    `lines` is empty when the text is the source.
    """

    text: str
    lines: tuple[int, ...] = ()
    problems: tuple[Problem, ...] = ()
    variables: tuple[Variable, ...] = ()
    reads: tuple[Problem, ...] = ()
    values: tuple[tuple[str, str], ...] = ()
    doubted: tuple[tuple[int, str], ...] = ()
    """(offset in `text`, why) of each doubtful value filled into it."""
    ran: frozenset[tuple[str, int]] = frozenset()
    """(macro, line) where every call of the macro that the program's own
    text makes on the line ran whole, and all that it calls."""
    decided: tuple[tuple[int, int], ...] = ()
    """Stretches of `text` made because of an unsettled value."""
    uncounted: tuple = ()
    imports: tuple[tuple[int, int], ...] = ()
    """(offset in `text`, place) of each `proc import`. The place is one
    number for all the turns of a loop, and another for each other call of
    the macro, or `%include` of the file, that holds the statement."""
    listed: tuple[tuple[int, str], ...] = ()
    """As `doubted`, where a list read from a table was filled in."""
    absent: tuple[tuple[int, int], ...] = ()
    """Stretches of `text` that run only where their table is not there."""


@dataclass
class Macro:
    """A macro definition with its parameters and body."""

    params: list[tuple[str, str | None]]
    body: str
    line: int
    origin: str = ""
    elsewhere: bool = False
    """Read from another file: its lines are not lines of the program."""
    minoperator: bool = False
    """`IN` and `#` are operators in the conditions it works out."""


class PastedLine(int):
    """The line of an `%include`, and where the code it brings in stands."""

    path: Path
    own: int

    def __new__(cls, line: int, path: Path, own: int) -> PastedLine:
        """Makes a line number that also remembers its file.

        Args:
            line: the line number in the combined text.
            path: the file the line was read from.
            own: the line number within that file.

        Returns:
            the new line, carrying its file and its own line number.
        """
        found = super().__new__(cls, line)
        found.path, found.own = path, own
        return found

    def __add__(self, lines: int) -> PastedLine:
        """Moves a pasted line on by some lines in its file.

        Args:
            lines: how many lines to move on.

        Returns:
            a PastedLine at the same file, moved on by the given lines.
        """
        return PastedLine(int(self), self.path, self.own + lines)


@dataclass
class Out:
    """Output text that tracks the source line of each line."""

    parts: list[str] = field(default_factory=list)
    lines: list[int | None] = field(default_factory=lambda: [None])
    last: str = ""
    followed: int = 0
    """How many parts `Expander.follow` has read."""
    size: int = 0

    def add(self, text: str, line: int, still: bool = False) -> None:
        """Appends text, recording the source line of each line.

        Args:
            text: the text to append.
            line: the line number where the text starts.
            still: whether every line of the text comes from that one line.
        """
        if not text:
            return
        self.parts.append(text)
        self.size += len(text)
        self.last = text[-1]
        for j, _piece in enumerate(text.split("\n")):
            if j:
                self.lines.append(None)
            if self.lines[-1] is None:
                self.lines[-1] = line if still else line + j

    def cut(self) -> None:
        """Goes on in a new line, from the line of what is added next."""
        self.parts.append("\n")
        self.size += 1
        self.last = "\n"
        self.lines.append(None)

    def whole_statements(self) -> bool:
        """Tells whether the last line ends a finished statement.

        Returns:
            True when the last line holds statements and the last one ended.
        """
        line = ""
        for part in reversed(self.parts):
            if not part.startswith("/*"):
                line = part.rpartition("\n")[2] + line
            if "\n" in part:
                break
        return line.rstrip().endswith(";")

    def tail(self, size: int = 4000) -> str:
        """Returns the end of the text, for checks on recent code.

        Args:
            size: about how many characters to return, counted from the end.

        Returns:
            about the last size characters of the text.
        """
        first = len(self.parts)
        while first and size > 0:
            first -= 1
            size -= len(self.parts[first])
        return "".join(self.parts[first:])


# a step, or a statement of PROC SQL, that starts with no `;` before it
ENDS_UNSAID = re.compile(
    r"\s*(?=(?:data|proc|create\s+(?:table|view)|insert\s+into)\s)", re.I
)
_SINGLE = re.compile(r"'[^']*'")
# what decides where a `%goto` can go
_FLOW = re.compile(
    r"%(?P<word>\w+)(?:(?<=%goto)\s+(?P<to>\w+)|(?P<colon>\s*:))?", re.I
)
# A DATA statement straight after %then or %else. SAS ends the clause at its
# `;`, so only this statement hangs on the condition.
BARE_DATA = re.compile(
    r"(%(?:then|else)\b)(\s*data(?=\s*;|\s+[^=\s])"
    r"(?:'[^']*'|\"[^\"]*\"|[^;'\"])+;)",
    re.I,
)
# where a statement can start: a call before it may leave out its `;`
_STATEMENT_STARTS = re.compile(
    r"(?:^|;)\s*(?:%(?!(?:then|else)\b)\w+\s*(?:\([^;]*\)|:)?\s*)?$", re.I
)
NOT_FOLLOWED = (
    "the macro variable &{} is set by code the reader does not run, so its "
    "value is not known"
)
# macro statements that touch no table of the step they sit in
SAYS_NOTHING = frozenset(
    "put symdel sysrput syslput window display list sysexec syscall "
    "abort".split()
)
# of those, the ones that may set a macro variable
MAY_SET = frozenset(("display", "sysrput"))
# macro functions that give back the text they are given, but for its case,
# its blanks and how it is quoted. None is stood in for: its text may end
# a statement or open a string
# would end the statement, or escapes a quote or a bracket
UNSAFE_TEXT = re.compile(r"""[;]|%['"()%]""")
SUM_OF_NUMBERS = re.compile(r"[\d\s.+\-*/()]+")
# macro functions whose result on known text is worked out in a %let value
EXACT = re.compile(
    r"%(str|upcase|lowcase|trim|left|length|substr|eval|scan|qscan|index)"
    r"\s*(?=\()",
    re.I,
)
# those a condition, a loop bound or a `%sysfunc` argument may also call
IN_A_TEST = frozenset({"eval", "index", "scan", "upcase"})
# what ends a word for `indexw`, and for `findw` on ASCII with two arguments
WORD_DELIMITERS = {"indexw": " ", "findw": " !$%&()*+,-./;<^|"}
# a delimiter of `findw` only on a machine with no `^`
UNSURE_DELIMITERS = {"indexw": "", "findw": "~\u00ac"}
# `%scan` of words apart by blanks has no other delimiter to think of
PLAIN_WORDS = re.compile(r"[\w ]*")
# a word cut at delimiters that may be stood in for as it is
PLAIN_WORD = re.compile(r"[\w. ]*")
# functions of `%sysfunc` worked out on whole numbers
OF_WHOLE_NUMBERS = {"max": max, "min": min}
# %str masks an operator or mnemonic, which a later %if would read as one
PLAIN_TEXT = re.compile(r"""(?:[\w\s.,$]|'[^'&%]*'|"[^"&%]*")*""")
MNEMONIC = re.compile(r"\b(?:and|or|not|eq|ne|lt|le|gt|ge|in)\b", re.I)
# %quote on constant text masks what %str does
QUOTED = re.compile(r"%quote\s*\(([\w\s.=$]*)\)", re.I)
# statements that would take a masked `=` in a value for an operator
_COMPARES = r"%(?:if|let|eval|sysevalf|while|until)\b[^;]*&{}(?!\w)"
WHOLE_SUM = re.compile(r"[\d\s+\-*()=<>]+")


CALL = re.compile(rf"%({NAME})")
_IF = re.compile(r"%if\b", re.I)
_ELSE = re.compile(r"\s*%else\b", re.I)
# `%if not %sysfunc(exist(t))` around the download that makes `t`, with at
# most a `%else` that writes to the log: the one branch under an open `%if`
# that is read
_NOT_THERE = re.compile(
    r"\s*not\s+%sysfunc\s*\(\s*exist\s*\(\s*([&\w.]+)\s*\)\s*\)\s*", re.I
)
_DOWNLOAD_ONLY = re.compile(
    r"\s*(?:rsubmit\b[^;%]*;\s*)?proc\s+download\b([^;%]*);\s*"
    r"(?:run\s*;\s*)?(?:endrsubmit\s*;\s*)?",
    re.I,
)
_LOG_ONLY = re.compile(r"\s*(?:%put\b[^;]*;\s*)+", re.I)
_OUT = re.compile(r"\bout\s*=\s*([&\w.]+)", re.I)
EITHER_IF = (
    "a %else after a %if that is the whole of a %then or %else, where it "
    "could belong to either %if"
)
_BARE_END = re.compile(r"\s*;")
# the end of a %macro statement, with the one option that is read
_GAP = r"(?:\s|/\*.*?\*/)*"
_HEAD_END = re.compile(
    rf"(?:{_GAP}/{_GAP}(?P<option>(?:no)?minoperator)\b)?{_GAP};",
    re.I | re.S,
)
# a string, or a comment the macro processor drops
_DROPPED = re.compile(r"""('[^']*'|"[^"]*")|/\*.*?\*/|%\*[^;]*;""", re.S)


@lru_cache(maxsize=64)
def _starts_statement(before: str) -> bool:
    """Whether a %if starts a statement and is not part of one.

    The %if is the one whose branch comes after `before`.

    Args:
        before: Text that comes before the %if's branch.

    Returns:
        Whether the %if starts a statement.
    """
    while (at := before.lower().rfind("%if")) >= 0:
        before = before[:at].rstrip()
        if not before.lower().endswith(("%then", "%else")):
            break
    return bool(_STATEMENT_STARTS.search(before))


def _code_only(text: str) -> str:
    """Text with comments blanked, each place kept.

    What pairs a %if, %do, %end and %else is read from this.

    Args:
        text: SAS text to blank comments in.

    Returns:
        The text with each comment blanked in its place.
    """
    return _DROPPED.sub(lambda m: m[1] or " " * len(m[0]), text)


class Held(NamedTuple):
    """What following a program's values needs besides its text.

    It needs what the log gives, and which macros are SAS's own.
    """

    logged: Mapping[str, str] = MappingProxyType({})
    supplied: Callable[[str], bool] = lambda name: False
    at: tuple[tuple[int, Mapping, Mapping], ...] = ()
    """(line, values, doubts) left by code that is not in the text, to
    take as that line is reached."""
    ran: frozenset[str] = frozenset()
    """The macros the log shows run."""
    answered: Mapping[str, str] = MappingProxyType({})
    """Macro values a person gave, for names the code does not set."""


class Uncounted(NamedTuple):
    """A counted `%do` whose bounds name values the code does not say."""

    first: int
    last: int
    names: tuple[str, ...]
    text: str


def is_macro(source: str, library: object | None, name: str) -> bool:
    """Whether a name is a macro in the source or library.

    Args:
        source: SAS text to search for a macro definition.
        library: Library to look for a macro file in, or None.
        name: Name of the macro.

    Returns:
        Whether the name is a macro.
    """
    return bool(
        re.search(rf"%macro\s+{name}\b", source, re.I)
        or library is not None
        and library.macro_file(name) is not None
    )


def run_time_calls(
    source: str, library: object | None, ran: frozenset[str] = frozenset()
) -> run_time.WrittenOut:
    """Macro calls and variables the source makes at run time.

    Args:
        source: SAS text to read.
        library: Library to look for macro files in, or None.
        ran: Names of macros already run.

    Returns:
        The calls and variables found, as WrittenOut.
    """
    names = [name.lower() for _, name in written_tables(source)]
    return run_time.written_out(
        source,
        lambda name: is_macro(source, library, name),
        ran.__contains__,
        lambda table: names.count(table) == 1,
        _unsettled_from(source),
    )


def _unsettled_from(source: str) -> int:
    """Where the first unsettled write can run.

    A write inside a macro can run from where the macro is defined.

    Args:
        source: SAS text to scan.

    Returns:
        Position where the first unsettled write can run.
    """
    inside = [
        m.span() for m in re.finditer(r"%macro\b.*?%mend", source, re.I | re.S)
    ]
    return min(
        (
            next((lo for lo, hi in inside if lo <= at < hi), at)
            for _, at, name in _writes(source)
            if name == EVERYTHING or re.search(r"[&%]", name)
        ),
        default=len(source) + 1,
    )


def expand(
    source: str,
    library: object | None = None,
    for_columns: bool = False,
    held: Held | None = None,
) -> Expansion:
    """Source text with its macro code worked out.

    Never raises: a failure is returned as a problem on the expansion.

    Args:
        source: SAS text whose macro code is to be worked out.
        library: Library to find macro files in, or None.
        for_columns: Whether to read run-time calls, for column lineage.
        held: Held answers and macros already run, or None.

    Returns:
        The expanded source, with any problems found.
    """
    known: dict[str, Value] = {}
    made = run_time.Made()
    if INTO.search(source) or SYMPUT.search(source):
        source, known = data_values(source)
    if for_columns:
        out = run_time_calls(source, library, (held or Held()).ran)
        source, made = out.text, out.made
        for name in out.set_here:
            known.pop(name, None)
    for name, value in (held or Held()).answered.items():
        # one with a `source` is filled from data: the code gives no value
        if name not in known or known[name].source:
            known[name] = Value(value)
    if "%" not in source and "&" not in source:
        return Expansion(source)
    frozen: set[str] = set()
    while True:
        found = Expander(source, frozen, known)
        found.library = library
        found.for_columns = found.follows_goto = for_columns
        found.held = held or Held()
        found.made = made
        try:
            found.run()
        except Exception as why:
            lines = source.count("\n") + 1
            reason = (
                f"macro code could not be worked out ({type(why).__name__})"
            )
            return Expansion(source, (), (Problem(1, lines, reason),))
        if found.froze <= frozen:
            return found.result()
        frozen |= found.froze


class Expander:
    """Works out macro code over one pass of a source.

    Holds the output, problems and state of that pass.
    """

    library: Library | None = None
    loading: tuple[Path, ...]
    dirs: list[Path]
    for_columns = False
    held: Held | None = None
    made = run_time.Made()

    def __init__(
        self,
        source: str,
        frozen: set[str],
        known: dict[str, Value] | None = None,
    ) -> None:
        """Sets up an expansion of one piece of SAS code.

        Args:
            source: the SAS text to expand.
            frozen: names of macro variables fixed for this expansion.
            known: values already set before the text is expanded; none by
                default.
        """
        self.source = source
        self.frozen = frozen
        self.froze: set[str] = set()
        self.out = Out()
        self.problems: list[Problem] = []
        self.reads: list[Problem] = []
        self.variables: dict[int, Variable] = {}
        self.scopes: list[dict[str, Value]] = [dict(known or {})]
        self.macros: dict[str, Macro] = {}
        self.lets: set[str] = set()
        self.uncounted: list[Uncounted] = []
        self.quote = False
        self.in_argument = False
        # argument values with a quoted `=`, which no condition may read
        self.masked: set[str] = set()
        self.called_at: int | None = None
        # the `%include`d file that is read, and its text
        self.pasted: tuple[Path | None, str | None] = None, None
        self.doubts: dict[str, str] = {}
        self.doubted: list[tuple[int, str]] = []
        self.listed: list[tuple[int, str]] = []
        # how often an unconfirmed reading was made or read so far
        self.unsettled = 0
        # over 0 where an unsettled value chose what runs, and where
        self.deciding = 0
        self.decided: list[tuple[int, int]] = []
        self.absent: list[tuple[int, int]] = []
        # where a `%if` nobody decides starts, if it read such a value
        self.undecided: int | None = None
        self.taken = 0
        # to tell which calls ran whole: the macros run, those defined
        # twice, the failures, and each call of the program's own text
        self.called: list[str] = []
        self.redefined: set[str] = set()
        self.minoperator = False  # that of the macro now running
        self.failed = 0
        self.tried: list[tuple[tuple[str, int], set[str], bool]] = []
        self.running: list[str] = []
        # where each macro and `%include` now running stands, for `places`:
        # two of them read the same text, and are no loop
        self.sites: list[tuple[int, int, str]] = []
        self.places: dict[tuple, int] = {}
        self.imports: list[tuple[int, int]] = []
        self.jumped = False  # what follows in this macro may not run
        self.body = ""  # of the macro that is running
        self.follows_goto = False
        self.lost = ""  # why a `%goto` that ran leaves the rest unread

    def run(self) -> None:
        """Expands the whole source text from its first line."""
        self.stream(self.source, 1)

    def result(self) -> Expansion:
        """Packs the finished expansion into one result.

        Returns:
            the expanded text with its line map, problems, and the record of
            what ran and was decided.
        """
        lines = [n or 1 for n in self.out.lines]
        text = "".join(self.out.parts)
        kept = tuple(
            v for v in self.variables.values() if str(v.sentinel) in text
        )
        values = tuple(
            (name, v.text)
            for name, v in self.scopes[0].items()
            if v.source is None or v.source.run is None
        )
        return Expansion(
            text,
            tuple(lines),
            tuple(self.problems),
            kept,
            tuple(self.reads),
            values,
            tuple(self.doubted),
            self.ran(),
            tuple(self.decided),
            tuple(self.uncounted),
            tuple(self.imports),
            tuple(self.listed),
            tuple(self.absent),
        )

    def ran(self) -> frozenset[tuple[str, int]]:
        """Lists the macro calls that ran whole and without doubt.

        Returns:
            the (name, line) pairs of calls that ran whole, with no doubt about
            a redefinition.
        """
        ran, not_ran = set(), set()
        for at, run, whole in self.tried:
            # which of two definitions ran is in doubt
            (ran if whole and not run & self.redefined else not_ran).add(at)
        return frozenset(ran - not_ran)

    def traced(self, text: str, i: int, line0: int) -> int:
        """Expands a call in the program's own text and notes it.

        The call is expanded as percent does, and noted with whether it and
        every macro it calls ran whole.

        Args:
            text: the text holding the call.
            i: the position of the percent sign in text.
            line0: the line number where text starts.

        Returns:
            the position just past the expanded call.
        """
        word = CALL.match(text, i)
        before, failures = len(self.called), self._failures()
        end = self.percent(text, i, line0)
        # an `%include` says for itself whether it ran
        if word and word[1].lower() not in ("include", "inc"):
            name = word[1].lower()
            run = set(self.called[before:])
            self.tried.append(
                (
                    (name, line0 + text.count("\n", 0, i)),
                    run,
                    name in run and self._failures() == failures,
                )
            )
        return end

    def _failures(self) -> int:
        # `failed` too: a call with no `;` can leave no problem behind
        """Counts the failures and doubts seen so far.

        A call with no semicolon can leave no problem behind, so the failure
        count is kept too. Blanks left out are not counted as doubts.

        Returns:
            the count of failures, problems, and doubts so far.
        """
        doubts = sum(
            why != sysfunc_text.BLANKS_LEFT_OUT for _, why in self.doubted
        )
        return self.failed + len(self.problems) + doubts

    def stream(self, text: str, line0: int) -> None:
        """Walks text, expanding each macro and reference token.

        Args:
            text: the SAS text to walk.
            line0: the line number where text starts.
        """
        i = 0
        at_start = True
        n = len(text)
        while i < n:
            found = SPECIAL.search(text, i)
            j = found.start() if found else n
            self.copy(text[i:j], text, i, line0)
            at_start = at_start and not text[i:j].strip()
            if not found:
                return
            i = j
            if self.held and text is self.source and self.called_at is None:
                self.take(line0 + text.count("\n", 0, i))
            token = found.group()
            if token == "&":
                try:
                    i = self.noted(self.reference, text, i, line0)
                except Exception as why:
                    stop = REF.match(text, i).end()
                    reason = (
                        str(why)
                        if isinstance(why, Unsupported)
                        else f"&reference failed on {type(why).__name__}"
                    )
                    i = self.raw(text, i, stop, line0, reason)
            elif token == "%":
                own = text is self.source
                read = self.traced if own else self.percent
                word = CALL.match(text, i)
                name = word[1].lower() if word else ""
                # a macro of the program says it where its own text goes
                if name in FUNCTIONS and not self.supplied(name):
                    i = self.noted(read, text, i, line0)
                else:
                    i = read(text, i, line0)
                # the branches are copied, and drawn beside the doubt
                if self.undecided is not None:
                    self.decided.append((self.undecided, self.out.size))
                    self.undecided = None
                self.leave_problem(text, i)
                if self.lost and text[i:].strip():
                    self.raw(text, i, n, line0, self.lost)
                    return
            elif token == "/*":
                end = text.find("*/", i + 2)
                end = n if end < 0 else end + 2
                self.copy(text[i:end], text, i, line0)
                i = end
            elif token == "*" and at_start:
                end = text.find(";", i)
                end = n if end < 0 else end + 1
                if re.search(r"[%&]", text[i:end]):
                    self.copy("*", text, i, line0)
                    i, at_start = i + 1, False
                    continue
                self.copy(text[i:end], text, i, line0)
                i, at_start = end, True
            elif token == "'" and not self.quote:
                end = self.single_quote_end(text, i)
                self.copy(text[i:end], text, i, line0)
                i = end
                at_start = False
            elif token == '"':
                self.quote = not self.quote
                self.copy(token, text, i, line0)
                i, at_start = i + 1, False
            else:
                self.copy(token, text, i, line0)
                i += 1
                at_start = token == ";"
                if at_start and not self.quote:
                    self.follow()
                    i = self.rows(text, i, line0)
                    self.leave_problem(text, i)

    def rows(self, text: str, end: int, line0: int) -> int:
        """Copies typed-in datalines rows unchanged.

        SAS does not resolve anything in these rows, so they are copied as they
        are.

        Args:
            text: the SAS text holding the datalines statement.
            end: the position just past the datalines statement's semicolon.
            line0: the line number where text starts.

        Returns:
            the position where the copied rows stop, or end when no rows
            follow.
        """
        found = _TYPED.fullmatch(text, text.rfind(";", 0, end - 1) + 1, end)
        if not found:
            return end
        last = text.find("\n;;;;" if found[1] else ";", end)
        last = len(text) if last < 0 else last
        self.copy(text[end:last], text, end, line0)
        self.out.followed = len(self.out.parts)
        return last

    def take(self, line: int) -> None:
        """Applies the held values for lines reached so far.

        Args:
            line: the line number now reached.
        """
        at = self.held.at
        while self.taken < len(at) and at[self.taken][0] <= line:
            _, values, doubts = at[self.taken]
            self.taken += 1
            for name, text in values.items():
                # DI's own table names stay in the text before the region
                if not name.startswith(("_INPUT", "_OUTPUT")):
                    self.hold(name, text)
            self.doubts.update(doubts)

    def hold(self, name: str, text: str | None) -> None:
        """Sets a name to a value, or marks it as not known.

        A password is never put into the text.

        Args:
            name: the macro variable name.
            text: its value, or None when that is not known.
        """
        key = name.lower()
        if text is not None and not (
            secret_name(name) or in_force().blank_value(text) != text
        ):
            self.assign(key, Value(text))
            return
        old = self.find(key)
        if not (old and old.source and old.source.why):
            why = NOT_FOLLOWED.format(key)
            self.assign(key, Value("", Source(key, why=why)))

    def follow(self, statement: str | None = None) -> None:
        """Drops values that a statement may have changed.

        The macro processor does not run the statement, so each value it may
        change is taken away, by the one rule of macro_text.

        Args:
            statement: the SAS text just written; when None, the text written
                since the last step.
        """
        if self.held is None:
            return
        before = self.unsettled
        if statement is None:
            statement = "".join(self.out.parts[self.out.followed :])
            start = self.out.size - len(statement)
            self.unsettled += any(
                at >= start and why == sysfunc_text.BLANKS_LEFT_OUT
                for at, why in self.doubted
            )
            self.out.followed = len(self.out.parts)
        # a `%let` still in the text holds a password, and sets nothing
        if "%let" in statement.lower():
            return

        def now(name: str) -> str | None:
            """Returns a macro variable's text, or None when not plain.

            None is returned when the variable is unset, when its value came
            from a query, or when it has a stated reason to be uncertain.
            Callers then do not treat it as a fixed value.

            Args:
                name: Macro variable name, matched case-insensitively.

            Returns:
                The variable's text, or None when it is unset or not a plain
                value.
            """
            value = self.find(name.lower())
            source = value.source if value else None
            if value is None or source and (source.why or source.query):
                return None
            return value.text

        changed = macro_text.replay(
            statement,
            now,
            self.held.logged,
            {n.upper() for scope in self.scopes for n in scope},
            macro_text.Shared(supplied=self.held.supplied),
            self.doubts,
        )
        with self.chosen(before):
            for name, text in changed.items():
                self.hold(name, text)

    def doubt(self, token: str) -> None:
        """Records doubt for values a token's references fill.

        The doubt is recorded at the place where the next text is written.

        Args:
            token: the text whose references may be doubtful.
        """
        for found in ONE_REF.finditer(token):
            name = found.group(1)
            if self.find(name.lower()):
                self.doubted += [
                    (self.out.size, why)
                    for why in macro_text.doubted(f"&{name}", self.doubts)
                ]

    def doubt_in(self, raw: str) -> str | None:
        """Returns the doubt a value built from raw carries.

        Args:
            raw: the raw text the value is built from.

        Returns:
            the doubt of the first referenced name that has one, or None.
        """
        return next(
            (
                self.doubts[m.upper()]
                for m in re.findall(rf"&({NAME})", raw)
                if m.upper() in self.doubts
            ),
            None,
        )

    def copy(self, piece: str, text: str, at: int, line0: int) -> None:
        """Writes a piece of text with the source line it came from.

        Args:
            piece: the text to write.
            text: the whole text the piece was taken from.
            at: where the piece starts within text.
            line0: the line number where text starts.
        """
        own = line0 + text.count("\n", 0, at)
        for found in _IMPORT.finditer(piece) if self.for_columns else ():
            key = (*self.sites, (own, at + found.start(), text))
            place = self.places.setdefault(key, len(self.places) + 1)
            self.imports.append((self.out.size + found.start(), place))
        if self.called_at is None:
            self.out.add(piece, own)
        elif text is self.pasted[1]:
            path = self.pasted[0]
            self.out.add(piece, PastedLine(self.called_at, path, own))
        else:
            self.out.add(piece, self.called_at, still=True)

    @staticmethod
    def single_quote_end(text: str, i: int) -> int:
        """Finds where a single-quoted SAS string ends.

        Args:
            text: the SAS text.
            i: the position of the opening quote.

        Returns:
            the position just past the closing quote, or i + 1 when it is never
            closed.
        """
        j = i + 1
        while j < len(text):
            if text[j] == "'":
                if text[j + 1 : j + 2] == "'":
                    j += 2
                    continue
                return j + 1
            j += 1
        return i + 1

    def leave_problem(self, text: str, i: int) -> None:
        """Gives the statement at `i` a line free of any problem.

        A problem covers whole lines, but SAS reads statements and not lines.

        Args:
            text: The macro text being read.
            i: Position in text of the statement that must have no problem
                line.
        """
        if (
            self.for_columns
            and not self.quote
            and self.problems
            and self.problems[-1].last == len(self.out.lines)
            and text[i:].partition("\n")[0].strip()
            and self.out.whole_statements()
        ):
            self.out.cut()

    def raw(
        self,
        text: str,
        start: int,
        end: int,
        line0: int,
        why: str,
        branch: str = "",
    ) -> int:
        """Copies a construct as written, flagged as a problem.

        The construct's lines are marked as a problem, with the reason given.

        Args:
            text: The macro text being read.
            start: Start of the construct in text.
            end: End of the construct in text.
            line0: Line number of the first line of text in the source.
            why: The reason the construct is a problem.
            branch: The `%if` this construct is, which is not worked out; empty
                if none.

        Returns:
            The position where the construct ends, which is end.
        """
        if self.for_columns and not self.quote and self.out.whole_statements():
            self.out.cut()
        first = len(self.out.lines)
        self.copy_steps(text, start, end, line0, branch)
        self.problems.append(Problem(first, len(self.out.lines), why))
        return end

    def copy_steps(
        self, text: str, start: int, end: int, line0: int, branch: str = ""
    ) -> None:
        """Copies code as written, bracketing DATA branches.

        A DATA statement that is a whole branch gets the %do and %end that mean
        the same, since without them it is not read as the start of a step. In
        an %if construct, the values it cannot change are filled in.

        Args:
            text: The macro text being read.
            start: Start of the span in text.
            end: End of the span in text.
            line0: Line number of the first line of text in the source.
            branch: The `%if` construct the span belongs to; empty if none.
        """

        def left(a: int, b: int) -> str:
            """Returns a text slice with named symbols resolved.

            Used where a span of text is known, so the slice is resolved the
            same way as the rest of the text.

            Args:
                a: Start index of the slice in text.
                b: End index of the slice in text, exclusive.

            Returns:
                The resolved slice, filled through the branch when one is
                given.
            """
            piece = self.named_symdel(text[a:b], text)
            return self.filled(piece, branch) if branch else piece

        if self.for_columns and not self.quote:
            first, code = start, _code_only(text[start:end])
            shown = ""
            for bare in BARE_DATA.finditer(code):
                shown = shown or _code_only(self.out.tail())
                if not _starts_statement(shown + code[: bare.end(1)]):
                    continue
                then, data = first + bare.end(1), first + bare.end()
                self.copy(left(start, then) + " %do;", text, start, line0)
                self.copy(left(then, data) + " %end;", text, then, line0)
                start = data
        self.copy(left(start, end), text, start, line0)

    def filled(self, piece: str, branch: str) -> str:
        """Fills in known macro values that the branch may not change.

        A value is filled in only when it is plain and known, and the macro
        that knows it is not there when the text is read again.

        Args:
            piece: The text, left as written, to fill in.
            branch: The `%if` construct that may change values; empty if none.

        Returns:
            The piece with the known values filled in.
        """
        # ponytail: `keeps_value` is wide (any macro call, or the name as a
        # plain word, keeps every `&name`); follow the branch if it costs

        def value_in(found: re.Match) -> str:
            """Substitutes a macro reference's value when it is certain.

            Double-quoted references are resolved inside their quotes. Secret
            names, doubtful text, branch-dependent names, unsettled values,
            values from queries or runs, and non-plain text are left as
            written.

            Args:
                found: The regex match of one macro reference, or of a
                    double-quoted group containing them.

            Returns:
                The reference's text value when it is certain, otherwise the
                matched text unchanged.
            """
            if found.groupdict().get("double"):
                return _REFERENCE_IN.sub(value_in, found[0])
            name = found["name"]
            if not name or secret_name(name) or self.doubt_in(found[0]):
                return found[0]
            if not macro_text.keeps_value(name, branch):
                return found[0]
            before = self.unsettled
            value = self.find(name.lower())
            source = value.source if value else None
            if (
                value is None
                or value.unknown
                or self.unsettled != before
                or source
                and (source.why or source.query or source.run)
                or not PLAIN_WORD.fullmatch(value.text)
            ):
                return found[0]
            return value.text

        # a name made at run time may delete any variable, or hide it
        if re.search(r"(?i)%(?:symdel|local|global)\s[^;]*&", branch):
            return piece
        return _PLACES.sub(value_in, piece)

    def named_symdel(self, piece: str, body: str) -> str:
        """Fills in known values of names that %symdel deletes.

        The macro that knows the value is not there when the text is read
        again.

        Args:
            piece: The part of body to fill in, left as written.
            body: The whole macro text the piece belongs to.

        Returns:
            The piece with the known values of %symdel names filled in.
        """

        def filled(found: re.Match) -> str:
            """Resolves a macro reference to a single word, if certain.

            The reference is left alone when it is doubtful or when a name it
            refers to does not keep its value in this body.

            Args:
                found: The regex match of a macro reference, with its full
                    text.

            Returns:
                The resolved word when one is certain, otherwise the matched
                text unchanged.
            """
            name = found[0]
            refs = ONE_REF.findall(name)
            if self.doubt_in(name) or not all(
                macro_text.keeps_value(ref, body) for ref, _ in refs
            ):
                return name
            value = self.resolved(name)
            return value if value and re.fullmatch(r"\w+", value) else name

        if not self.for_columns:
            return piece
        return re.sub(
            r"(?i)(?<=%symdel)\s[^;/]*",
            lambda m: re.sub(r"\S*&\S*", filled, m[0]),
            piece,
        )

    def unknown_argument(self, word: str, text: str, after: int) -> str | None:
        """Says why a macro function call cannot be worked out.

        Only an argument that no value is given for is reported.

        Args:
            word: Name of the macro function, without the %.
            text: The macro text the call is in.
            after: Position in text just after the function name.

        Returns:
            The reason the call cannot be worked out, or None.
        """
        call = re.compile(r"\s*\(").match(text, after)
        if word not in FUNCTIONS or self.supplied(word) or not call:
            return None
        close = self.paren_end(text, call.end() - 1)
        inner = text[call.end() : close]
        if close < 0 or "&&" in inner:  # `&&a&i` names a third variable
            return None
        for name, _ in ONE_REF.findall(inner):
            value = self.find(name.lower())
            if value is None:
                return f"%{word} is not worked out: &{name} is not known"
            try:
                self.plain(value)
            except Unsupported as why:
                return f"%{word} is not worked out: {why}"
        return None

    def percent(self, text: str, i: int, line0: int) -> int:
        """Handles one %-construct in macro text.

        A %* comment runs to its `;`. A construct that cannot be worked out is
        copied as a problem.

        Args:
            text: The macro text being read.
            i: Position of the `%` in text.
            line0: Line number of the first line of text in the source.

        Returns:
            The position where the construct ends.

        Raises:
            _Returned: A `%return` ran in a running macro.
        """
        if text.startswith("%*", i):
            end = text.find(";", i)
            return len(text) if end < 0 else end + 1
        found = CALL.match(text, i)
        if not found:
            self.copy("%", text, i, line0)
            return i + 1
        word = found.group(1).lower()
        after = found.end()
        line = line0 + text.count("\n", 0, i)
        label = self.label_end(word, text, i, after)
        if label:
            return label
        try:
            if word == "return" and self.running:
                raise _Returned
            if word == "goto" and self.follows_goto and self.running:
                return self.goto(text, i, after, line0)
            if word == "let":
                return self.let(text, i, after, line0)
            if word == "macro":
                return self.define(text, i, after, line0)
            if word in {"global", "local"}:
                return self.declare(word, text, after)
            if word == "if":
                return self.if_(text, i, after, line0)
            if word == "else" and self.for_columns:
                # anything but a comment since the `%if` ended loses it
                raise Unsupported(
                    "%else does not follow a %if, so SAS refuses the macro"
                )
            if word == "do":
                return self.do(text, i, after, line0)
            if word == "sysfunc":
                return self.stream_sysfunc(text, i, after, line0)
            if word in self.macros:
                return self.call(word, text, i, after, line0)
            return self.unknown(word, text, i, after, line0)
        except Exception as why:
            self.failed += 1
            if self.for_columns:
                stood = self.stand_in(word, text, i, after, line0)
                if stood is not None:
                    return stood
            self.may_set_empty()
            end = self.construct_end(word, text, i, after)
            if self.for_columns and word in {"if", "do"} and self.library:
                from sas_lineage.translator import shared

                shared.note_unread_includes(self, text, i, end, line0)
            reason = (
                str(why)
                if isinstance(why, Unsupported)
                else (f"failed on {type(why).__name__}")
            )
            if f"%{word}" not in reason:
                reason = f"%{word}: {reason}"
            if not self.for_columns:
                reason = self.unknown_argument(word, text, after) or reason
            if self.for_columns and word == "if":
                from sas_lineage.translator import branch_calls

                why = f"{reason} (line {line})"
                if branch_calls.copy(self, text, i, end, line0, why):
                    self.jumped |= bool(
                        self.running and JUMPS.search(text[i:end])
                    )
                    return end
            if self.for_columns and ENDS_UNSAID.match(text, end):
                # A call of SAS needs no `;`: the step after it stands.
                self.copy(text[i:end], text, i, line0)
                self.copy(";", text, i, line0)
                self.follow()
                if "\n" not in ENDS_UNSAID.match(text, end).group():
                    return end
                self.problems.append(
                    Problem(len(self.out.lines), len(self.out.lines), reason)
                )
                return end
            self.jumped |= bool(self.running and JUMPS.search(text[i:end]))
            unread = "".join(self.out.parts[self.out.followed :]).strip()
            if word == "else" and ENDS_UNSAID.match(text, after):
                # else the step it opens would not be read as one
                self.copy(text[i:after] + ";", text, i, line0)
                i = after
            branch = text[i:end] if self.for_columns and word == "if" else ""
            why = f"{reason} (line {line})"
            end = self.raw(text, i, end, line0, why, branch)
            # What the file may change, it changes here, not at the next
            # `;`, which may stand inside a macro with names of its own.
            if word == "include" and (not unread or unread.endswith(";")):
                self.follow()
            return end

    def label_end(
        self, word: str, text: str, i: int, after: int
    ) -> int | None:
        """Finds where a `%name:` statement label ends.

        A label takes no `;` and makes no text.

        Args:
            word: Lower-case macro name before the colon.
            text: The macro text being read.
            i: Position of the `%` in text.
            after: Position just after the name.

        Returns:
            The position where the label ends, or None when it is not a label.
        """
        colon = re.compile(r"\s*:").match(text, after)
        if not (colon and self.for_columns and self.running):
            return None
        # a macro of the same name does not make a statement a call of it
        if self.quote or word in FUNCTIONS:
            return None
        # `keep %prefix:;` is a list of names, inside a statement
        if not _STATEMENT_STARTS.search(_code_only(text[:i])):
            return None
        return colon.end()

    def goto(self, text: str, i: int, after: int, line0: int) -> int:
        """Jumps to the label %goto names, when that is worked out.

        Where the target is not worked out, the statement is stepped over and
        what follows it is not read.

        Args:
            text: The macro text being read.
            i: Position of the `%` of the goto in text.
            after: Position just after the word goto.
            line0: Line number of the first line of text in the source.

        Returns:
            The position to continue at: the end of the statement when no jump
            is made.

        Raises:
            _Goto: Carries the jump target when the label is found.
        """
        end = self.statement_end(_code_only(text), after)
        written = _code_only(text[after : max(end, after)]).strip()
        before = self.unsettled
        name = self.resolved(written)
        line = line0 + text.count("\n", 0, i)
        if end >= 0 and name and self.unsettled == before:
            to = self.jump(name.strip().lower())
            if to is not None and to >= 0:
                raise _Goto(to)
        self.lost = (
            "%goto: where it goes is not worked out, so what follows it may "
            f"not run (line {line})"
        )
        return len(text) if end < 0 else end + 1

    def jump(self, label: str) -> int | None:
        """Finds the body position to go on at after a %goto label.

        A body that jumps back is not followed at all, since a jump ahead may
        have passed over what the jump back runs.

        Args:
            label: The label to jump to, in lower case.

        Returns:
            The position in the body to continue at, or None when it is not
            known.
        """
        code = _SINGLE.sub(lambda m: " " * len(m[0]), _code_only(self.body))
        depth, labels, gotos, found = 0, [], [], []
        for m in _FLOW.finditer(code):
            word = m["word"].lower()
            if word in {"do", "macro"}:
                depth += 1
            elif word in {"end", "mend"}:
                depth -= 1
            elif word == "goto":
                gotos.append((m.start(), (m["to"] or "").lower()))
            elif m["colon"] and _STATEMENT_STARTS.search(code[: m.start()]):
                labels.append((m.start(), word))
                if word == label:
                    found.append((m.end(), depth, m.start()))
        if len(found) != 1 or found[0][1]:
            return None
        # a computed target may be any label before it
        back = any(
            at < p and name in {word, ""}
            for p, name in gotos
            for at, word in labels
        )
        # an earlier jump in doubt may have gone to another label
        if back or (self.jumped and len(labels) > 1):
            return None
        return found[0][0]

    def unknown(
        self, word: str, text: str, i: int, after: int, line0: int
    ) -> int:
        """Handles a macro call that is not known in this program.

        Tries the built-in words, then the sum call, then the library's macro
        files, and otherwise refuses the macro.

        Args:
            word: Macro name, in lower case, without the %.
            text: The macro text being read.
            i: Position of the `%` in text.
            after: Position just after the macro name.
            line0: Line number of the first line of text in the source.

        Returns:
            The position where the call ends.

        Raises:
            Unsupported: When the macro is not in the closed list and no
                library holds it.
        """
        if self.for_columns and (
            self.library is None or self.library.macro_file(word) is None
        ):
            end = self.built_in(word, text, i, after, line0)
            if end is not None:
                return end
        end = self.sum_call(word, text, i, after, line0)
        if end is not None:
            return end
        if self.library is not None:
            from sas_lineage.translator import shared

            return shared.follow(self, word, text, i, after, line0)
        raise Unsupported(
            f"%{word} is not worked out: it is not in the closed list of "
            "macro code, and not a macro this program defines"
        )

    def sum_call(
        self, word: str, text: str, i: int, after: int, line0: int
    ) -> int | None:
        """Writes what %eval gives for whole numbers in open code.

        Left alone when it is a statement of its own, when its value is
        negative, or when it is longer than nine digits.

        Args:
            word: Macro name, which must be `eval`.
            text: The macro text being read.
            i: Position of the `%` in text.
            after: Position just after the macro name.
            line0: Line number of the first line of text in the source.

        Returns:
            The position where the call ends, or None when it is left alone.
        """
        call = re.compile(r"\s*\(").match(text, after)
        if word != "eval" or not call:
            return None
        close = self.paren_end(text, call.end() - 1)
        # a statement of its own makes code of the result: left alone
        if close < 0 or self.own_statement(text, close + 1):
            return None
        inner = text[call.end() : close]
        try:
            value = self.exact(word, inner, line0 + text.count("\n", 0, i))
        except Unsupported:
            return None
        # `5-%eval(-3)` would turn into a `--` comment, and a long number is
        # past what SAS counts with.
        if value is None or value.startswith("-") or len(value) > 9:
            return None
        self.doubt(inner)
        self.copy(value, text, i, line0)
        return close + 1

    def stand_in(
        self, word: str, text: str, i: int, after: int, line0: int
    ) -> int | None:
        """Writes a stand-in for a built-in macro call not worked out.

        Args:
            word: Name of the built-in macro function, in lower case.
            text: The macro text being read.
            i: Position of the `%` in text.
            after: Position just after the function name.
            line0: Line number of the first line of text in the source.

        Returns:
            The position where the call ends, or None when word is no such
            call.
        """
        if word not in FUNCTIONS - SAME_TEXT or self.supplied(word):
            return None
        end, args = after, []
        at = re.compile(r"\s*").match(text, after).end()
        if text.startswith("(", at):
            close = self.paren_end(text, at)
            if close < 0:
                return None
            end, args = close + 1, self.split_commas(text[at + 1 : close])
        if self.own_statement(text, end):
            return None
        head = "".join(self.out.parts[-200:])
        call = unknown(word, text[i:end], args)
        written = self.written(call, head, stand_in.ahead(text, end))
        self.copy(written, text, i, line0)
        return end

    def own_statement(self, text: str, end: int) -> bool:
        """Tells whether a call ends a statement of its own.

        Args:
            text: The macro text being read.
            end: Position just after the call in text.

        Returns:
            True when the call is a statement of its own, which gives the step
            no value.
        """
        head = "".join(self.out.parts[-200:])
        if head.rsplit(";", 1)[-1].strip():
            return False
        return not re.match(r"\s*=", text[end:])

    def written(self, call: Unknown, head: str, tail: str) -> str:
        """The text that stands for a call's result at this place.

        In a quote the call text is shown without % and &. A name keeps its
        marker; otherwise the call becomes a quoted string.

        Args:
            call: The unknown call to stand in for.
            head: The output text just before this place.
            tail: The source text just after the call.

        Returns:
            The text that stands for the call's result in this place.
        """
        if self.quote:
            # a reader would take the call for code still to work out
            return re.sub("[%&]", "", call.call).replace('"', '""')
        if stand_in.is_name(head, tail):
            if stand_in.is_dropped(head):  # it may leave any column out
                why = f"{stand_in.unknown_call(call.marker)}: a column may"
                self.doubted.append((self.out.size, f"{why} be left out"))
            return call.marker
        if call.may_name:
            self.doubted.append((self.out.size, call.doubt))
        else:
            self.doubt_unsaid(call.call)
        quoted = call.call.replace("'", "''")
        return f"'{quoted}'"

    def doubt_unsaid(self, call: str) -> None:
        """Records a call's doubt when a value it uses is unknown.

        A number worked out from a value the code does not say is as unknown as
        that value.

        Args:
            call: The text of the call whose values are checked.
        """
        for name, _ in ONE_REF.findall(call):
            value = self.find(name.lower())
            source = value.source if value else None
            if (
                value is None
                and not name.lower().startswith("sys")
                or value
                and value.unknown
                or source
                and (source.why or source.query)
                or self.data_made(f"&{name}")
            ):
                said = f"{one_value.UNKNOWN}{name} is not known"
                self.doubted.append((self.out.size, said))

    def built_in(
        self, word: str, text: str, i: int, after: int, line0: int
    ) -> int | None:
        """Works out a SAS macro word for reading the column names.

        Used only to learn which columns a statement names, so a value that is
        not known gives None.

        Args:
            word: Name of the macro word, in lower case.
            text: The macro text being read.
            i: Position of the `%` in text.
            after: Position just after the word.
            line0: Line number of the first line of text in the source.

        Returns:
            The position where the word ends, or None when its value is not
            known.
        """
        if word in SAYS_NOTHING:
            end = self.statement_end(text, after)
            stop = len(text) if end < 0 else end
            self.comment_left_open(text[after:stop])
            if word in MAY_SET:
                self.may_set_empty()
            if word in {"symdel", "syscall"}:
                ran = text[i : len(text) if end < 0 else end + 1]
                if word == "symdel" and not self.doubt_in(ran):
                    ran = self.resolved(ran) or ran
                self.follow(ran)
            return len(text) if end < 0 else end + 1
        at = re.compile(r"\s*").match(text, after).end()
        if not text.startswith("(", at):
            return None
        close = self.paren_end(text, at)
        if close < 0:
            return None
        inner = text[at + 1 : close]
        line = line0 + text.count("\n", 0, at)
        if word in SAME_TEXT:
            if UNSAFE_TEXT.search(inner):
                return None
            if word != "nrstr":
                self.stream(inner, line)
            elif "&" in inner or "%" in inner:
                return None
            else:
                self.copy(inner, text, i, line0)
            return close + 1
        worked = self.text_function(word, inner, line)
        if worked is None or (
            word in {"scan", "qscan", "qsubstr"}
            and self.own_statement(text, close + 1)
        ):
            return None
        self.doubt(inner)
        self.copy(worked, text, i, line0)
        return close + 1

    def text_function(self, word: str, inner: str, line: int) -> str | None:
        """Works out the text a few SAS text macro functions give.

        Covers eval, sysevalf, length, substr, index, scan and their q forms;
        None when the result is not certain.

        Args:
            word: Macro function name, in lower case.
            inner: The text between the function's parentheses.
            line: Line number of the call in the source.

        Returns:
            The text the function gives, or None when that is not certain.
        """
        worked = {"eval", "sysevalf", "length", "substr", "index", "scan"}
        if word not in worked | {"qscan", "qsubstr"}:
            return None
        value = self.literal(inner, line)
        if "&" in value or word in {"scan", "qscan"} and "%" in value:
            return None
        if word in {"eval", "sysevalf"}:
            # a sum of constants names no column, whatever it comes to
            return f"({value})" if SUM_OF_NUMBERS.fullmatch(value) else None
        args = self.split_commas(value)
        if word in {"scan", "qscan"}:
            return self.scanned(args)
        if word == "length":
            return str(len(value))
        if word == "index" and len(args) == 2:
            return str(args[0].find(args[1]) + 1)
        if word in {"substr", "qsubstr"} and len(args) in (2, 3):
            places = [self.position(a) for a in args[1:]]
            if all(places):
                start = places[0] - 1
                stop = start + places[1] if len(places) == 2 else None
                return args[0][start:stop]
        return None

    def scanned(self, args: list[str], trimmed: bool = False) -> str | None:
        """Gives the word %scan picks, when that is certain.

        Args:
            args: The arguments of the %scan call, as strings.
            trimmed: Whether the trimmed form of the function is wanted.

        Returns:
            The word, or None where it is not certain.
        """
        if len(args) not in (2, 3):
            return None
        place = self.position(args[1])
        if place is None:
            return None
        # every character of the argument delimits, quotes too
        given = args[2] if len(args) == 3 else None
        # `sas-dbt` takes only plain words where no delimiter is named
        lineage = self.for_columns
        plain = given is not None or PLAIN_WORDS.fullmatch(args[0])
        if not (lineage or plain):
            return None
        word = sysfunc_text.nth_word(args[0], given, place, trimmed, lineage)
        if not word or not PLAIN_WORD.fullmatch(word):
            return None
        return word

    def position(self, text: str) -> int | None:
        """Gives the position number of %scan or %substr, or None.

        Digits are read directly; an arithmetic sum is evaluated only during
        lineage reading.

        Args:
            text: The position or length argument as written.

        Returns:
            The whole number above 0, or None when it is not known.
        """
        text = text.strip()
        if not text.isdigit():
            # SAS applies %EVAL here; `sas-dbt` takes digits only
            if not (self.for_columns and WHOLE_SUM.fullmatch(text)):
                return None
            try:
                text = str(int(Condition(text).run()))
            except Unsupported:
                return None
        return int(text) if text.isdigit() and int(text) else None

    def construct_end(self, word: str, text: str, i: int, after: int) -> int:
        """Finds where a macro construct ends, for copying it whole.

        Args:
            word: The keyword that opens the construct, such as let or if.
            text: The macro text being read.
            i: Position of the `%` that opens the construct.
            after: Position just after the keyword.

        Returns:
            The position after the construct, or the keyword's end when its
            block cannot be read.
        """
        if word in {"let", "put", "global", "local", "include", "macro"}:
            end = self.statement_end(text, after)
            return len(text) if end < 0 else end + 1
        if word in {"if", "do"} or (word == "else" and self.for_columns):
            try:
                return self.block_end(word, text, i, after)
            except Unsupported:
                return after
        if text.startswith("(", after):
            close = self.paren_end(text, after)
            return after if close < 0 else close + 1
        return after

    def comment_left_open(self, body: str) -> None:
        """Notes a doubt when a macro statement's comment may run on.

        Checks the code after a macro statement whose body has a /* that SAS
        may read as a comment running on, or a comment that runs over
        statements, as a /* in a path does. Does nothing unless translating for
        columns.

        Args:
            body: The raw text of the macro statement.
        """
        if not self.for_columns:
            return
        runs_on = any(
            comment and ";" in comment and "\n" in comment
            for comment in CLOSED_COMMENT.findall(body)
        )
        if not runs_on and "/*" not in without_strings(body):
            return
        self.doubted.append((self.out.size, COMMENT_LEFT_OPEN))

    def statement_end(self, text: str, start: int) -> int:
        """Finds the `;` that ends a macro statement.

        Quotes and a `;` inside a comment do not count. In column translation,
        a comment that holds both a `;` and another /* is read as text, as is
        an unclosed one, with a Gap.

        Args:
            text: The macro text being read.
            start: Position at which to begin looking for the end.

        Returns:
            Index of the `;`, or -1 when there is none or a quote never closes.
        """
        i = start
        while i < len(text):
            c = text[i]
            # a quote or `;` in a comment is no part of the statement
            # one that takes in a `;` and another `/*` may be no comment,
            # and it and an unclosed one are read as text, with a Gap
            if self.for_columns and text.startswith("/*", i):
                j = text.find("*/", i + 2)
                body = text[i + 2 : max(j, 0)]
                if j >= 0 and not (";" in body and "/*" in body):
                    i = j + 2
                    continue
            if c in "'\"":
                j = text.find(c, i + 1)
                if j < 0:
                    return -1
                i = j + 1
                continue
            if c == ";":
                return i
            i += 1
        return -1

    paren_end = staticmethod(paren_end)
    split_commas = staticmethod(split_commas)

    def find(self, name: str) -> Value | None:
        """Looks up a macro variable in the scopes, innermost first.

        Finding a value also carries its unsettled mark into the running count.

        Args:
            name: The macro variable name to look up.

        Returns:
            The value found, or None when no scope holds the name.
        """
        for scope in reversed(self.scopes):
            if name in scope:
                self.unsettled += scope[name].unsettled
                return scope[name]
        return None

    def marked(self, before: int, value: Value) -> Value:
        """Flags a value unsettled if made after unsettled reads.

        The count is compared with `before`, the count taken before the value
        was made.

        Args:
            before: The unsettled count taken before the value was made.
            value: The value that may be unsettled.

        Returns:
            The value itself, or a copy marked unsettled.
        """
        if self.unsettled == before:
            return value
        return replace(value, unsettled=True)

    @contextmanager
    def chosen(self, before: int) -> Iterator[None]:
        """Tracks the span of output that rests on unsettled values.

        Around what runs because of values read since `unsettled` stood at
        `before`: all it makes and sets rests on them.

        Args:
            before: The unsettled count taken before the decision.

        Yields:
            Nothing; control passes to the block it wraps.
        """
        if self.unsettled == before:
            yield
            return
        at = self.out.size
        self.deciding += 1
        try:
            yield
        finally:
            self.deciding -= 1
            self.decided.append((at, self.out.size))

    def noted(
        self,
        read: Callable[[str, int, int], int],
        text: str,
        i: int,
        line0: int,
    ) -> int:
        """Runs a read and notes any text it leaves unsettled.

        The doubt is placed at the output position where the read began.

        Args:
            read: The reader to run, given text, i and line0.
            text: The macro text being read.
            i: Position in text at which the read starts.
            line0: Line number of the first line of text in the source.

        Returns:
            The position where the read ends.
        """
        before, at = self.unsettled, self.out.size
        end = read(text, i, line0)
        if self.unsettled != before:
            self.doubted.append((at, sysfunc_text.BLANKS_LEFT_OUT))
        return end

    def assign(self, name: str, value: Value, sure: bool = False) -> None:
        """Sets a macro variable in the scope that already holds it.

        A value made under a decision is unsettled unless `sure`. After an
        unfollowed jump, or where a person's answer to a Gap applies, the value
        is replaced to match.

        Args:
            name: The macro variable name the value is stored under.
            value: The value to store.
            sure: True when the value is certain, even under a decision.
        """
        if self.deciding and not sure:
            value = replace(value, unsettled=True)
        if self.jumped:
            why = NOT_FOLLOWED.format(name)
            value = Value("", Source(name, why=why))
        answered = self.held.answered if self.held else {}
        if name in answered and (
            value.unknown or value.source and value.source.why
        ):
            value = Value(answered[name])
        for scope in reversed(self.scopes):
            if name in scope:
                scope[name] = value
                return
        self.scopes[-1][name] = value

    def may_set_empty(self) -> None:
        """Code that is not read may have set any macro variable.

        An empty value is no longer one to compare.
        """
        for scope in self.scopes:
            for name, value in scope.items():
                if not value.text:
                    scope[name] = replace(value, may_be_set=True)

    def lose(self, written: str) -> None:
        """Marks variables an unsettled name may have set as lost.

        The name is matched as a pattern, with references resolved where they
        settle.

        Args:
            written: The name as written in the code, not yet settled.
        """
        pattern = macro_text.name_pattern(written, self.resolved).lower()
        for scope in self.scopes:
            for name in scope:
                if fnmatchcase(name, pattern):
                    why = NOT_FOLLOWED.format(name)
                    scope[name] = Value("", Source(name, why=why))

    def resolved(self, written: str) -> str | None:
        """Replaces references in a written name where they settle.

        Gives None rather than a guess when a referenced value is unknown.

        Args:
            written: The name as written, which may hold references.

        Returns:
            The name with references replaced, or None when a value is not
            worked out.
        """
        try:
            for _ in range(5):
                if "&" in written:
                    written = self.collapse(written, 0)
        except Unsupported:
            return None
        return written

    def macro_name(self, written: str) -> str | None:
        """Gives the lower-case macro name a written name stands for.

        A name that is not a single plain word, or does not settle, gives None.

        Args:
            written: The name as written, which may hold references.

        Returns:
            The lower-case name, or None when it does not settle to one word.
        """
        name = self.resolved(written)
        return name.lower() if name and WORD.fullmatch(name) else None

    def let(self, text: str, i: int, after: int, line0: int) -> int:
        """Reads a %let statement and sets the variable it names.

        Comments are taken out of the value when SAS would read them as part of
        the statement. A value that cannot be worked out is recorded as
        unsettled.

        Args:
            text: The macro text being read.
            i: Position of the `%` that opens the statement.
            after: Position just after the `%let` keyword.
            line0: Line number of the first line of text in the source.

        Returns:
            The position just after the statement's `;`.

        Raises:
            Unsupported: When the name is not plain, the statement has no end,
                or its value cannot be worked out.
        """
        head = BUILT_NAME.match(text, after)
        end = self.statement_end(text, after)
        name = None
        # `sas-dbt` reads a plain name only
        if head and end >= 0:
            written = head.group(1)
            if self.for_columns or WORD.fullmatch(written):
                name = self.macro_name(written)
        if name is None:
            built = re.compile(rf"\s*({macro_text.BUILT})=", re.I)
            if self.for_columns and (found := built.match(text, after)):
                self.lose(found[1])
            raise Unsupported("%let without a plain name and an end")
        statement = text[i : end + 1]
        resolved = f"%let {name}={text[head.end() : end]};"
        if any(blank(s) != s for s in (statement, resolved)):
            self.copy(statement, text, i, line0)
            return end + 1
        raw = text[head.end() : end]
        if self.for_columns:
            self.comment_left_open(raw)
            # SAS keeps no comment in a value; one with any of these
            # would be read as part of the statement it is filled into
            if BREAKING_COMMENT.search(raw):
                raw = without_comments(raw)
        raw = raw.strip()
        line = line0 + text.count("\n", 0, i)
        try:
            before = self.unsettled
            value = self.value_of(raw, line, trimmed=True)
        except Unsupported:
            self.scopes[-1].pop(name, None)
            raise
        if value.source is not None and value.source.run is not None:
            value = Value("", value.source, unknown=value.unknown)
        elif not value.unknown and self.settable(name, raw, value):
            self.lets.add(name)
            value = Value(raw, Source(name, raw))
        self.assign(name, self.marked(before, value))
        taken = self.doubt_in(raw) or self.doubt_in(written)
        self.doubts.pop(name.upper(), None)
        if taken:
            self.doubts[name.upper()] = taken
        return end + 1

    def declare(self, word: str, text: str, after: int) -> int:
        """Creates the names of a %global or %local, empty until set.

        A %let inside a macro then sets the global one, which is why the names
        are made here.

        Args:
            word: Either global or local, the keyword that opened the
                statement.
            text: The macro text being read.
            after: Position just after the keyword.

        Returns:
            The position just after the statement's `;`.

        Raises:
            Unsupported: When the statement never ends or lists something
                besides plain names.
        """
        end = self.statement_end(text, after)
        if end < 0:
            raise Unsupported(f"%{word} never ends")
        names = text[after:end].split()
        if self.for_columns:
            # a reference may give a list of names
            texts = ((n, self.resolved(n)) for n in names)
            names = [
                w for n, t in texts for w in (n if t is None else t).split()
            ]
            # an unknown local may hide any value outside it
            if word == "local":
                for name in names:
                    if re.search("[&%]", name):
                        self.lose(name)
        if not names or not all(WORD.fullmatch(n) for n in names):
            raise Unsupported(f"%{word} with something besides names")
        scope = self.scopes[0 if word == "global" else -1]
        for name in names:
            scope.setdefault(name.lower(), Value(""))
        return end + 1

    def settable(self, name: str, raw: str, value: Value) -> bool:
        """Says whether a %let value may be kept as plain text.

        Only a plain value set outside any macro is kept. A name that is set a
        second time is frozen, so its value is not kept again.

        Args:
            name: The macro variable name being set.
            raw: The value's text, trimmed.
            value: The value worked out for the name.

        Returns:
            True when the value may be kept as plain text.
        """
        if len(self.scopes) != 1 or value.source or name in self.frozen:
            return False
        if name in self.lets:
            self.froze.add(name)
            return False
        return bool(raw) and not re.search(r"[&%'\"\\{}\n]", raw)

    def define(self, text: str, i: int, after: int, line0: int) -> int:
        """Records a %macro definition so later calls can run it.

        A redefined name is noted. The body is kept as text and read at each
        call.

        Args:
            text: The macro text being read.
            i: Position of the `%` that opens the definition.
            after: Position just after the `%macro` keyword.
            line0: Line number of the first line of text in the source.

        Returns:
            The position just after the `%mend` statement's `;`, or the end of
            the text.

        Raises:
            Unsupported: When the name is missing, the parameter list or
                options cannot be read, or the macro never closes.
        """
        head = re.compile(rf"\s*({NAME})\s*").match(text, after)
        if not head:
            raise Unsupported("%macro without a name")
        name = head.group(1).lower()
        at = head.end()
        params: list[tuple[str, str | None]] = []
        if text.startswith("(", at):
            close = self.paren_end(text, at)
            if close < 0:
                raise Unsupported("%macro parameter list never closes")
            listed = without_comments(text[at + 1 : close])
            for part in self.split_commas(listed):
                if not part.strip():
                    continue
                key, eq, default = part.partition("=")
                params.append(
                    (key.strip().lower(), default.strip() if eq else None)
                )
            at = close + 1
        semi = (_HEAD_END if self.for_columns else _BARE_END).match(text, at)
        if not semi:
            raise Unsupported("%macro with options is not worked out")
        start = semi.end()
        depth, pos = 1, start
        for found in re.finditer(r"%(macro|mend)\b", text[start:], re.I):
            depth += 1 if found.group(1).lower() == "macro" else -1
            if depth == 0:
                pos = start + found.start()
                break
        else:
            raise Unsupported(f"%macro {name} never closes with %mend")
        end = self.statement_end(text, pos)
        body_line = line0 + text.count("\n", 0, start)
        if name in self.macros:
            self.redefined.add(name)
        option = semi.groupdict().get("option")
        self.macros[name] = Macro(
            params,
            text[start:pos],
            body_line,
            minoperator=(option or "").lower() == "minoperator",
        )
        return len(text) if end < 0 else end + 1

    def call_args(
        self, name: str, macro: Macro, text: str, after: int
    ) -> tuple[list[str], int]:
        """Reads a macro call's arguments and where the call ends.

        A call takes its argument list in parentheses, which may follow spaces
        only when the macro has parameters.

        Args:
            name: Name of the macro being called.
            macro: The macro definition being called.
            text: The macro text being read.
            after: Position just after the macro name.

        Returns:
            The argument texts, and the position just after the call.

        Raises:
            Unsupported: When the argument list never closes.
        """
        args: list[str] = []
        at = after
        probe = re.compile(r"\s*").match(text, after).end()
        if text.startswith("(", after) or (
            macro.params and text.startswith("(", probe)
        ):
            at = after if text.startswith("(", after) else probe
            close = self.paren_end(text, at)
            if close < 0:
                raise Unsupported(f"call of %{name} never closes")
            args = self.split_commas(without_comments(text[at + 1 : close]))
            at = close + 1
        return args, at

    def call(
        self, name: str, text: str, i: int, after: int, line0: int
    ) -> int:
        """Runs a macro call, binding arguments to its parameters.

        The call is kept on the running and site stacks while its body runs.

        Args:
            name: Name of the macro to call.
            text: The macro text being read.
            i: Position of the `%` that opens the call.
            after: Position just after the macro name.
            line0: Line number of the first line of text in the source.

        Returns:
            The position just after the call.
        """
        macro = self.macros[name]
        args, at = self.call_args(name, macro, text, after)
        line = line0 + text.count("\n", 0, i)
        carried: dict[str, str | None] = {}
        self.running.append(name)
        self.sites.append((line, i, text))
        try:
            scope = self.bind(name, macro, args, line, carried)
            return self.run_body(name, macro, scope, carried, line, at)
        finally:
            self.running.pop()
            self.sites.pop()

    def run_body(
        self,
        name: str,
        macro: Macro,
        scope: dict[str, Value],
        carried: dict[str, str | None],
        line: int,
        at: int,
    ) -> int:
        """Runs a macro body in its own scope, restoring state after.

        Caller state such as doubts, jumps and the operator setting is restored
        afterwards. A macro marked by a shared library is added as text and not
        run.

        Args:
            name: Name of the macro being run.
            macro: The definition whose body runs.
            scope: Macro variables bound to this call's parameters.
            carried: Doubts that came with each argument, by parameter name.
            line: Line number of the call in the source.
            at: Position just after the call, returned as the result.

        Returns:
            The position just after the call.

        Raises:
            Unsupported: When the macro calls itself too deeply.
        """
        if self.library is not None:
            from sas_lineage.translator import shared

            marked = shared.mark(self, name, macro, scope)
            if marked:
                self.out.add(marked, line)
                # not run here: what the macro itself reads is not seen
                self.failed += 1
                return at
        if len(self.scopes) > MAX_DEPTH:
            raise Unsupported(f"%{name} calls itself too deeply")
        self.scopes.append(scope)
        hidden = {k.upper(): self.doubts.pop(k.upper(), None) for k in scope}
        self.doubts.update(
            (k.upper(), why) for k, why in carried.items() if why
        )
        outer = self.called_at
        if macro.elsewhere:
            self.called_at = outer or line
        jumped = self.jumped
        operator, self.minoperator = self.minoperator, macro.minoperator
        lost, self.lost = self.lost, ""
        try:
            try:
                self.run_from(macro.body, macro.line)
            except _Returned:
                pass
            self.called.append(name)
        finally:
            self.jumped = jumped
            self.lost = lost
            self.minoperator = operator
            self.scopes.pop()
            self.called_at = outer
            for key, why in hidden.items():
                self.doubts.pop(key, None)
                if why:
                    self.doubts[key] = why
        return at

    def bind(
        self,
        name: str,
        macro: Macro,
        args: list[str],
        line: int,
        carried: dict[str, str | None] | None = None,
    ) -> dict[str, Value]:
        """Builds the macro variables a call binds to its parameters.

        Named arguments bind by name and the others by position. An empty
        argument is skipped by position. A parameter with no argument takes its
        default, or is empty. Each argument's doubt is kept in carried.

        Args:
            name: Name of the macro being called.
            macro: The definition the arguments are bound to.
            args: The argument texts, in the order written.
            line: Line number of the call in the source.
            carried: Map that receives each parameter's doubt; a new one is
                made when None.

        Returns:
            Macro variables by name, as set for the call.

        Raises:
            Unsupported: When an argument names no parameter, or there are too
                many arguments.
        """
        carried = {} if carried is None else carried
        scope: dict[str, Value] = {}
        names = [p for p, _ in macro.params]
        position = 0
        for arg in args:
            if not arg.strip():
                position += 1
                continue
            key, eq, rest = arg.partition("=")
            if eq and WORD.fullmatch(key.strip()):
                if key.strip().lower() not in names:
                    raise Unsupported(
                        f"%{name} has no parameter {key.strip()}"
                    )
                before = self.unsettled
                value = self.bound_value(
                    macro, key.strip(), rest.strip(), line
                )
                scope[key.strip().lower()] = self.marked(before, value)
                carried[key.strip().lower()] = self.doubt_in(rest)
                continue
            if position >= len(names):
                raise Unsupported(f"%{name} called with too many arguments")
            before = self.unsettled
            value = self.bound_value(macro, names[position], arg.strip(), line)
            scope[names[position]] = self.marked(before, value)
            carried[names[position]] = self.doubt_in(arg)
            position += 1
        for key, default in macro.params:
            if key not in scope:
                carried[key] = self.doubt_in(default or "")
                before = self.unsettled
                value = Value(self.literal(default, line) if default else "")
                scope[key] = self.marked(before, value)
        return scope

    def run_from(self, body: str, line0: int) -> None:
        """Streams a macro body, resuming at each %goto label.

        Args:
            body: The macro body text to stream.
            line0: Line number of the first line of body in the source.
        """
        outer, self.body = self.body, body
        start = 0
        try:
            while True:
                try:
                    line = line0 + body.count("\n", 0, start)
                    self.stream(body[start:], line)
                    return
                except _Goto as gone:
                    start = gone.to
        finally:
            self.body = outer

    def block_end(self, word: str, text: str, i: int, after: int) -> int:
        """Index after the construct that starts at i.

        Works out where a %do, %else or %if construct ends.

        Args:
            word: Keyword that opens the construct: do, else or if.
            text: The macro text the construct is in.
            i: Position of the construct's % in text.
            after: Position just past the keyword in text.

        Returns:
            Index after the construct.
        """
        if word == "do":
            return self.do_parts(text, after)[3]
        if word == "else":
            return self.action(text, after)[2]
        cond = self.if_parts(text, after)
        return cond[-1]

    def do_parts(self, text: str, after: int) -> tuple[str, int, int, int]:
        """Splits a %do block into header, body and end positions.

        Args:
            text: The macro text the %do is in.
            after: Position just past the %do keyword in text.

        Returns:
            The header text, body start, body end and index after %end;.

        Raises:
            Unsupported: when the %do has no semicolon or never closes with
                %end.
        """
        code = _code_only(text)
        semi = self.statement_end(code, after)
        if semi < 0:
            raise Unsupported("%do without a semicolon")
        depth, pos = 1, semi + 1
        for found in re.finditer(r"%(do|end)\b", code[semi + 1 :], re.I):
            depth += 1 if found.group(1).lower() == "do" else -1
            if depth == 0:
                pos = semi + 1 + found.start()
                break
        else:
            raise Unsupported("%do never closes with %end")
        tail = re.compile(r"%end\s*;?", re.I).match(code, pos)
        return code[after:semi], semi + 1, pos, tail.end()

    def action(self, text: str, at: int) -> tuple[int, int, int]:
        """Finds the start and stop of what a %then or %else runs.

        The end can lie past the stop, as it does for a %do block.

        Args:
            text: The macro text the %then or %else is in.
            at: Position just past the %then or %else keyword in text.

        Returns:
            The start and stop of the text run, and where the action ends.

        Raises:
            Unsupported: when the action has no statement, or an %if in it
                could take the %else.
        """
        code = _code_only(text)
        start = re.compile(r"\s*").match(code, at).end()
        if re.compile(r"%do\b", re.I).match(code, start):
            _, body, stop, end = self.do_parts(text, start + 3)
            return body, stop, end
        if self.for_columns and _IF.match(code, start):
            # a whole %if, with its blocks and its own %else
            end = self.if_parts(text, start + 3)[3]
            return start, end, end
        end = self.statement_end(code, start)
        if end < 0:
            raise Unsupported("%then without a statement")
        if _IF.match(code, start) and _ELSE.match(code, end + 1):
            raise Unsupported(EITHER_IF)
        return start, end + 1, end + 1

    def if_parts(
        self, text: str, after: int
    ) -> tuple[str, tuple[int, int, int], tuple[int, int, int] | None, int]:
        """Splits a %if into its condition, branches and end.

        Args:
            text: The macro text the %if is in.
            after: Position just past the %if keyword in text.

        Returns:
            The condition text, the %then action, the %else action or None, and
            the end index.

        Raises:
            Unsupported: when the %if has no %then, or its branches cannot be
                read.
        """
        code = _code_only(text)
        found = re.compile(r"%then\b", re.I).search(code, after)
        if not found:
            raise Unsupported("%if without %then")
        yes = self.action(text, found.end())
        end, no = yes[2], None
        other = _ELSE.match(code, end)
        if other:
            no = self.action(text, other.end())
            end = no[2]
        return code[after : found.start()], yes, no, end

    def either_if(self, text: str, then: tuple[int, int, int]) -> bool:
        """Whether a %else could pair with this %if or its %then.

        A %else could belong to this %if or to the %if that is the whole of its
        %then.

        Args:
            text: The macro text the %if is in.
            then: Start, stop and end of the %then action.

        Returns:
            True when a %else could belong to either %if.
        """
        start, _, end = then
        code = _code_only(text)
        if not _IF.match(code, start):
            return False
        inner = self.if_parts(text, start + 3)[2]
        return inner is not None or bool(_ELSE.match(code, end))

    def if_(self, text: str, i: int, after: int, line0: int) -> int:
        """Streams the branch of a %if that its condition picks.

        Args:
            text: The macro text the %if is in.
            i: Position of the % of the %if in text.
            after: Position just past the %if keyword in text.
            line0: Line number of the first line of text in the source.

        Returns:
            Index after the %if construct.

        Raises:
            Unsupported: when the condition or branch cannot be settled, or a
                %else could belong to either %if.
        """
        cond, yes, no, end = self.if_parts(text, after)
        if self.for_columns and self.either_if(text, yes):
            # refused here, not in `action`: the whole construct is left
            raise Unsupported(EITHER_IF)
        line = line0 + text.count("\n", 0, i)
        before = self.unsettled
        try:
            chosen = yes if self.truth(cond, line) else no
            if self.unsettled != before:
                # what the other branch would do is nowhere to be told
                raise Unsupported(_UNSURE)
        except Unsupported:
            if self.unsettled != before:
                self.undecided = self.out.size
            elif self.for_columns and self.fetches(cond, text, yes, no):
                at = self.out.size
                start, stop, _ = yes
                self.stream(
                    text[start:stop], line0 + text.count("\n", 0, start)
                )
                self.absent.append((at, self.out.size))
                return end
            raise
        if chosen:
            start, stop, _ = chosen
            self.stream(text[start:stop], line0 + text.count("\n", 0, start))
        return end

    def fetches(
        self,
        cond: str,
        text: str,
        yes: tuple[int, int, int],
        no: tuple[int, int, int] | None,
    ) -> bool:
        """Whether the %if only downloads a table that is not there.

        Args:
            cond: Condition text of the %if.
            text: The macro text the %if is in.
            yes: Start, stop and end of the %then action.
            no: Start, stop and end of the %else action, or None.

        Returns:
            True when the %if only downloads a table that is not there.
        """
        if no and not _LOG_ONLY.fullmatch(_code_only(text)[no[0] : no[1]]):
            return False
        asked = _NOT_THERE.fullmatch(cond)
        body = _DOWNLOAD_ONLY.fullmatch(_code_only(text)[yes[0] : yes[1]])
        out = body and _OUT.search(body[1])
        return bool(asked and out) and asked[1].lower() == out[1].lower()

    def do(self, text: str, i: int, after: int, line0: int) -> int:
        """Streams a %do block, unrolling a counted loop when it can.

        A loop whose count is data's to say is read once.

        Args:
            text: The macro text the %do is in.
            i: Position of the % of the %do in text.
            after: Position just past the %do keyword in text.
            line0: Line number of the first line of text in the source.

        Returns:
            Index after the %do block.

        Raises:
            Unsupported: when the %do is not a counted loop, has a zero step,
                runs more than 1000 times, or its count cannot be settled.
        """
        header, body, stop, end = self.do_parts(text, after)
        line = line0 + text.count("\n", 0, i)
        body_line = line0 + text.count("\n", 0, body)
        header = header.strip()
        if not header:
            self.stream(text[body:stop], body_line)
            return end
        loop = re.fullmatch(
            rf"({NAME})\s*=\s*(.*?)\s+%to\s+(.*?)(?:\s+%by\s+(.*?))?",
            header,
            re.I | re.S,
        )
        if not loop:
            raise Unsupported("%do that is not a counted loop")
        key = loop.group(1).lower()
        bounds = " ".join(filter(None, loop.group(2, 3, 4)))
        before = self.unsettled
        unsaid_names = tuple(
            dict.fromkeys(
                name.lower()
                for name, _ in ONE_REF.findall(bounds)
                if self.find(name.lower()) is None
                or self.data_made(f"&{name}")
            )
        )
        if self.for_columns and unsaid_names:
            last = line0 + text.count("\n", 0, end)
            self.uncounted.append(
                Uncounted(line, last, unsaid_names, text[i:end])
            )
        why = self.for_columns and self.data_made(bounds)
        if why:
            # how often it runs is data's to say: read it once
            unsaid = Value(bounds, unknown=why)
            self.assign(key, unsaid)
            self.stream(text[body:stop], body_line)
            self.assign(key, unsaid)
            return end
        rows = self.rows_counted(loop, text[body:stop])
        if rows:
            self.stream(rows, body_line)
            self.assign(
                key, Value("", Source(key, why=AFTER_COUNTED_LOOP.format(key)))
            )
            return end
        first, last = (self.whole(loop.group(k), line) for k in (2, 3))
        step = self.whole(loop.group(4), line) if loop.group(4) else 1
        if step == 0 or (last - first) // step >= MAX_LOOP:
            raise Unsupported("%do loop is empty-stepped or longer than 1000")
        runs = first <= last if step > 0 else first >= last
        if self.unsettled != before and (
            not runs or _LEAVES.search(_code_only(text[body:stop]))
        ):
            raise Unsupported(_UNSURE)
        k = first
        with self.chosen(before):
            while (k <= last) if step > 0 else (k >= last):
                # in the pass itself its number is sure
                self.assign(key, Value(str(k)), sure=True)
                self.stream(text[body:stop], body_line)
                k += step
            self.assign(key, Value(str(k)))
        return end

    def whole(self, text: str, line: int) -> int:
        """Evaluates a %do bound that must be a whole number.

        Args:
            text: The bound text to evaluate.
            line: Line number of the text in the source.

        Returns:
            The bound as a whole number.

        Raises:
            Unsupported: when the bound is not a whole number.
        """
        value = self.evaluate(text, line)
        if not isinstance(value, int):
            raise Unsupported(
                f"%do bound {text.strip()} is not a whole number"
            )
        return value

    def truth(self, text: str, line: int) -> bool:
        """Evaluates an %if condition as true or false.

        Args:
            text: The condition text to evaluate.
            line: Line number of the text in the source.

        Returns:
            True when the condition holds.

        Raises:
            Unsupported: when the condition is not a number.
        """
        value = self.evaluate(text, line)
        if isinstance(value, bool):
            return value
        if isinstance(value, int):
            return value != 0
        raise Unsupported(f"%if condition {text.strip()} is not a number")

    def reference(self, text: str, i: int, line0: int) -> int:
        """Copies one &-reference as the text its value stands for.

        Args:
            text: The macro text the reference is in.
            i: Position of the & in text.
            line0: Line number of the first line of text in the source.

        Returns:
            Index after the reference.

        Raises:
            Unsupported: when the value cannot be worked out and no stand-in
                applies.
        """
        found = REF.match(text, i)
        if not found:
            self.copy("&", text, i, line0)
            return i + 1
        token = found.group()
        line = line0 + text.count("\n", 0, i)
        if self.doubts:
            self.doubt(token)
        # which variable an indirect reference names is data's to say
        why = (
            self.for_columns
            and token.startswith("&&")
            and self.data_made(token)
        )
        if why:
            head = "".join(self.out.parts[-200:])
            tail = text[found.end() :]
            written = self.written(why, head, tail)
            self.copy(written, text, i, line0)
            return found.end()
        token, end = self.rescanned(token, text, found.end(), line)
        done: list[str] = []
        pos = 0
        for one in ONE_REF.finditer(token):
            done.append(token[pos : one.start()])
            before = "".join(self.out.parts[-200:]) + "".join(done)
            tail = token[one.end() :] + stand_in.ahead(text, end)
            name = one.group(1).lower()
            value = self.find(name)
            if value is None:
                stood = self.for_columns and self.one_value(
                    name, before, tail, "nothing in the program sets it"
                )
                done.append(stood or one.group())
            else:
                try:
                    worked = self.emit(value, before, tail, text, end)
                except Unsupported as why:
                    worked = self.for_columns and self.one_value(
                        name, before, tail, str(why)
                    )
                    if not worked:
                        raise
                done.append(worked)
            pos = one.end()
        done.append(token[pos:])
        self.copy("".join(done), text, i, line0)
        return end

    def one_value(
        self, name: str, head: str, tail: str, why: str
    ) -> str | None:
        """Stands in for an &name whose value is not known.

        Records a doubt on what the value reaches, since it can only be one
        value.

        Args:
            name: Name of the macro variable, without &.
            head: Text written before the reference.
            tail: Text written after the reference.
            why: Reason the value is not known.

        Returns:
            Stand-in text for &name, or None when none applies.
        """
        stood = one_value.stand_for(name, head, tail, self.quote)
        if stood is not None:
            said = f"{one_value.UNKNOWN}{name} is not known ({why})"
            self.doubted.append((self.out.size, said))
        return stood

    def rescanned(
        self, token: str, text: str, end: int, line: int
    ) -> tuple[str, int]:
        """Passes every && in a reference token, and where it ends.

        The reference a pass leaves takes its own period from the text, as
        `&&name&i..` does.

        Args:
            token: The reference token to pass.
            text: The macro text the token is in.
            end: Position in text where the token ends.
            line: Line number of the token in the source.

        Returns:
            The token with && passed, and the position where it then ends.
        """
        for _ in range(5):
            if "&&" not in token:
                break
            token = self.collapse(token, line)
            if (
                "&" in token
                and token[-1] != "."
                and text[end : end + 1] == "."
            ):
                token, end = token + ".", end + 1
        return token, end

    def collapse(self, token: str, line: int) -> str:
        """One pass: && becomes &, a lone &name is replaced.

        Args:
            token: The token to collapse.
            line: Line number of the token in the source.

        Returns:
            The token after one pass.
        """
        out, i = [], 0
        while i < len(token):
            if token[i] != "&":
                out.append(token[i])
                i += 1
                continue
            j = i
            while j < len(token) and token[j] == "&":
                j += 1
            k = j - i
            name = WORD.match(token, j)
            out.append("&" * (k // 2))
            if not name:
                out.append("&" * (k % 2))
                i = j
                continue
            if k % 2 == 0:
                out.append(name.group())
                i = name.end()
                continue
            self.doubt("&" + name.group())
            value = self.find(name.group().lower())
            if value is None:
                out.append("&" + name.group())
                i = name.end()
            else:
                out.append(self.plain(value))
                i = name.end() + (token[name.end() : name.end() + 1] == ".")
        return "".join(out)

    def plain(self, value: Value) -> str:
        """Text of a value used to decide, not as a value.

        Used where a fixed text is needed, such as a name, a condition or a
        loop.

        Args:
            value: The Value to read as fixed text.

        Returns:
            The text of the value.

        Raises:
            Unsupported: when the value is made by data, is not worked out, or
                is a query or run date.
        """
        source = value.source
        if value.unknown and value.unknown.is_data:
            raise Unsupported(f"the value is made {value.unknown.call}")
        if value.unknown and source is None:
            raise Unsupported(f"%{value.unknown.word} is not worked out")
        if source is not None:
            if source.why or source.query:
                raise Unsupported(table_value_reason(source))
            if source.run is not None:
                raise Unsupported(
                    "the run date is used where a fixed text is needed "
                    "(a name, a condition or a loop)"
                )
            self.froze.add(source.name)
        return value.text

    def emit(
        self, value: Value, before: str, tail: str, text: str, end: int
    ) -> str:
        """Returns the text a reference to value stands for.

        Args:
            value: The Value the reference resolves to.
            before: Text written before the reference.
            tail: Text written after the reference.
            text: The macro text the reference is in.
            end: Position in text just after the reference.

        Returns:
            Text to write in place of the reference.

        Raises:
            Unsupported: when the value cannot be written as fixed text.
        """
        source = value.source
        if self.for_columns and value.unknown:
            return self.written(value.unknown, before, tail)
        if source is not None and (source.why or source.query):
            return self.query_text(source, before, tail)
        if source is None or (
            source.name in self.frozen and source.run is None
        ):
            return self.dated(value)
        numeric = (
            source.run.numeric
            if source.run
            else bool(NUMBER.fullmatch(source.default))
        )
        near = re.compile(r"[\w.]")
        beside = bool(near.match(before[-1:]) or near.match(tail))
        if self.quote:
            ok = not re.compile(r"[^\"]*\"(?:d|dt|t|n)\b", re.I).match(
                text, end
            )
        else:
            # `-3**2` is -9, and `-3` as a number of its own gives 9
            power = value.text.startswith("-") and re.match(r"\s*\*\*", tail)
            ok = numeric and not beside and not power
        # lineage quotes the text to a reader, who knows no code number
        if ok and not self.for_columns:
            return str(self.variable(source).sentinel)
        return self.plain(value)

    def query_text(self, source: Source, before: str, tail: str) -> str:
        """A value read from a table, as the query that reads it.

        Args:
            source: The Source that reads the value from a table.
            before: Text written before the value.
            tail: Text written after the value.

        Returns:
            The query text, in parentheses unless it is a list.

        Raises:
            Unsupported: when the value cannot stand where a query can, or a
                list of values is not inside an IN list.
        """
        beside = re.compile(r"[\w.]")
        before, tail = before[-1:], tail[:1]
        if (
            source.why
            or self.quote
            or beside.match(before)
            or beside.match(tail)
        ):
            raise Unsupported(table_value_reason(source))
        if source.many:
            tail_in = re.search(
                r"\bin\s*\(\s*$", "".join(self.out.parts)[-40:], re.I
            )
            if not (tail_in and tail == ")"):
                raise Unsupported(table_value_reason(source))
            self.note_read(source)
            self.listed.append(
                (self.out.size, LIST_CHOOSES.format(source.name))
            )
            return source.query
        if not COUNT_ALL.match(source.query):
            self.note_read(source)
        return f"({source.query})"

    def note_read(self, source: Source) -> None:
        """Notes a read of a table that may find it empty.

        Args:
            source: The Source whose table is read.
        """
        here = len(self.out.lines)
        self.reads.append(Problem(here, here, EMPTY_READ.format(source.name)))

    def rows_counted(self, loop: re.Match, body: str) -> str:
        """Folds a counted %do loop of one insert into one insert.

        The loop must count the rows of a table, and its body must be one
        insert ... select that never uses the loop variable.

        Args:
            loop: The regex match of the %do header, with the loop variable,
                start, bound and any extra clause.
            body: The text of the loop body.

        Returns:
            The single insert over the rows, or an empty string when the loop
            does not fit.
        """
        key = loop.group(1)
        bound = re.fullmatch(rf"&({NAME})\.?", loop.group(3).strip())
        value = self.find(bound.group(1).lower()) if bound else None
        counted = (
            COUNT_ALL.match(value.source.query)
            if value and (value.source)
            else None
        )
        step = INSERT_BODY.fullmatch(body)
        if (
            not counted
            or not step
            or loop.group(2).strip() != "1"
            or loop.group(4)
            or "%" in body
            or re.search(rf"&+{key}\b", body, re.I)
        ):
            return ""
        rows = f"select 1 as pass_ {counted.group(1)}"
        return (
            f"proc sql;\ninsert into {step['table']}\n"
            f"select b.* from ({step['select']}) as b, ({rows}) as r;\n"
            "quit;\n"
        )

    def variable(self, source: Source) -> Variable:
        """Makes the macro variable that stands for a source's value.

        A run date gets its value from its run expression; any other name keeps
        its default. Each distinct expression gets one stable sentinel number,
        so the same source reuses its variable.

        Args:
            source: The source to make a variable for: a run date, or a named
                variable with its default.

        Returns:
            The variable, reused when one already has the same expression.

        Raises:
            Unsupported: two variables got the same code number.
        """
        if source.run is not None:
            run = source.run
            ops = [list(op) for op in run.ops]
            fmt, upper = run.fmt or ("", False)
            name = "run_date" if run.kind == "date" else "run_datetime"
            expression = f"run_date({run.kind!r}, {ops!r}, {fmt!r}, {upper})"
            default = None
        else:
            name, default = source.name, source.default
            expression = hand_set(name, default)
        sentinel = SENTINEL + zlib.crc32(expression.encode())
        while str(sentinel) in self.source:
            sentinel += 1
        known = self.variables.setdefault(
            sentinel, Variable(sentinel, name, default, expression)
        )
        if known.expression != expression:
            raise Unsupported("two variables got the same code number")
        return known

    def bound_value(
        self, macro: Macro, key: str, raw: str, line: int
    ) -> Value:
        """Works out a macro call argument, keeping a quoted = as text.

        Lineage reads a quoted = as text like any other, so it is kept, and the
        call is refused when the macro compares or copies it.

        Args:
            macro: The macro the argument is passed to.
            key: The name of the macro parameter the argument binds.
            raw: The argument text as written in the call.
            line: The line of the call in the source.

        Returns:
            The value of the argument.

        Raises:
            Unsupported: the quoted = in the key is compared or copied by the
                macro.
        """
        if not self.for_columns:
            return self.value_of(raw, line)
        if not self.supplied("quote"):
            raw = QUOTED.sub(r"%str(\1)", raw)
        outer, self.in_argument = self.in_argument, True
        try:
            value = self.value_of(raw, line)
        finally:
            self.in_argument = outer
        compared = re.compile(_COMPARES.format(re.escape(key)), re.I)
        if "%str" in raw.lower() and "=" in value.text:
            self.masked.add(value.text.strip())
            if compared.search(macro.body):
                raise Unsupported(
                    f"the quoted = in {key} is compared or copied by the macro"
                )
        return value

    def value_of(self, raw: str, line: int, trimmed: bool = False) -> Value:
        """Works out the value of macro text, keeping where it came from.

        A whole &name or %sysfunc(...) keeps its source; anything else is plain
        text.

        Args:
            raw: The macro text to work out.
            line: The line of the source the text sits on.
            trimmed: Whether the text is a value whose ends are stripped.

        Returns:
            The worked-out value, keeping its source where it has one.

        Raises:
            Unsupported: the text holds a macro function that is not worked
                out, and no call of a built-in macro function explains it.
        """
        raw = raw.strip()
        why = self.for_columns and self.data_made(raw)
        if why:
            return Value(raw, unknown=why)
        one = re.fullmatch(rf"&({NAME})\.?", raw)
        if one and self.find(one.group(1).lower()) is not None:
            return self.find(one.group(1).lower())
        try:
            if re.match(r"%sysfunc\s*\(", raw, re.I):
                open_at = raw.index("(")
                close = self.paren_end(raw, open_at)
                if close == len(raw) - 1:
                    inner = raw[open_at + 1 : close]
                    return self.sysfunc(inner, line, trimmed)
            words = self.for_columns
            return Value(self.literal(raw, line, words, trimmed=trimmed))
        except Unsupported:
            call = self.whole_call(raw) if self.for_columns else None
            if call is None:
                raise
            return Value(raw, unknown=call)

    def data_made(self, raw: str) -> Unknown | None:
        """Says why macro text depends on data the code does not give.

        A macro that ran, according to the log, is not held back, since its log
        says more than reading it once.

        Args:
            raw: The macro text to check for references.

        Returns:
            The reason the text is unknown, or None when it is known.
        """
        # the log of a run of a macro says more than reading it once
        ran = self.held.ran if self.held else ()
        if any(name in ran for name in self.running):
            return None
        for name, _ in ONE_REF.findall(raw):
            name = name.lower()
            value = self.find(name)
            if value and value.unknown and value.unknown.is_data:
                return value.unknown
            source = value.source if value else None
            if name in self.made.names and (
                not value or source and source.why
            ):
                return self.made.names[name]
            if not value and not name.startswith("sys"):
                for prefix, why in self.made.prefixes:
                    if name.startswith(prefix):
                        return why
        return None

    def whole_call(self, raw: str) -> Unknown | None:
        """Finds the built-in macro function that is all of the text.

        Args:
            raw: The macro text to check for one call.

        Returns:
            The unknown the call makes, or None when the text is not one such
            call.
        """
        found = re.match(rf"%({NAME})\s*\(", raw)
        if not found or found.group(1).lower() not in FUNCTIONS - SAME_TEXT:
            return None
        word = found.group(1).lower()
        if self.supplied(word):
            return None
        close = self.paren_end(raw, found.end() - 1)
        if close != len(raw) - 1:
            return None
        return unknown(word, raw, self.split_commas(raw[found.end() : close]))

    def supplied(self, word: str) -> bool:
        """Whether a macro we were given has this name.

        Args:
            word: The lower case name of the macro.

        Returns:
            True when a macro we were given, or one in the library, has the
            name.
        """
        return word in self.macros or (
            self.library is not None
            and self.library.macro_file(word) is not None
        )

    def exact(
        self, word: str, inner: str, line: int, trimmed: bool = False
    ) -> str | None:
        """Works out a macro function of SAS on known text, or None.

        Args:
            word: The lower case name of the macro function.
            inner: The text between the function's parentheses.
            line: The line of the source the call sits on.
            trimmed: Whether the blanks at the ends of the result do not count.

        Returns:
            The text the function gives, or None when it is not sure.
        """
        if self.supplied(word):
            return None
        if UNSAFE_TEXT.search(inner):
            return None
        args = self.split_commas(inner)
        # whether SAS counts blanks written around an argument is not settled
        # `%scan` tries both readings itself, for lineage
        scans = word in {"scan", "qscan"} and self.for_columns
        if not (scans or word == "str") and args[0] != args[0].strip():
            return None
        value = self.literal(inner, line, words=True)
        if "&" in value or "%" in value:
            return None
        if word == "str":
            text = value.replace("=", " ") if self.in_argument else value
            plain = PLAIN_TEXT.fullmatch(text) and not MNEMONIC.search(text)
            return value if plain else None
        if word == "eval":
            if not WHOLE_SUM.fullmatch(value):
                return None
            return str(int(Condition(value).run()))
        args = self.split_commas(value)
        if word in {"scan", "qscan"}:
            # SAS masks what `%qscan` gives, so its blanks may stay
            return self.scanned(args, trimmed and word == "scan")
        if word == "index":
            if len(args) != 2 or len(self.split_commas(inner)) != 2:
                return None
            if not all(a.strip() for a in args):
                return None
            args = searched(args)
            if args is None:
                return None
            # blanks written around them must not decide the answer
            found = args[0].find(args[1])
            if found != args[0].strip().find(args[1].strip()):
                return None
            return str(found + 1)
        if word == "substr":
            if len(args) not in (2, 3):
                return None
            places = [self.position(a) for a in args[1:]]
            if not all(places):
                return None
            start = places[0] - 1
            stop = start + places[1] if len(places) == 2 else None
            if start >= len(args[0]) or (stop or 0) > len(args[0]):
                return None
            return args[0][start:stop]
        if len(args) != 1:
            return None
        if word == "length":
            return str(len(value))
        return {
            "upcase": value.upper(),
            "lowcase": value.lower(),
            "trim": value.rstrip(),
            "left": value.lstrip(),
        }[word]

    def literal(
        self,
        raw: str,
        line: int,
        words: bool = False,
        test: bool = False,
        trimmed: bool = False,
    ) -> str:
        """Works out every &name and %sysfunc in text as its text.

        The words flag works out every function of EXACT, and the test flag
        those of IN_A_TEST.

        Args:
            raw: The macro text to work out.
            line: The line of the source the text sits on.
            words: Whether to work out every exact function in the text.
            test: Whether to work out the functions allowed in a test.
            trimmed: Whether the text is a value whose ends are stripped, so a
                function that is all of it is too.

        Returns:
            The text with every reference and function worked out.

        Raises:
            Unsupported: a macro function in the text is not worked out, or a
                %sysfunc never closes.
        """
        out, i = [], 0
        while i < len(raw):
            c = raw[i]
            if c == "&":
                found = REF.match(raw, i)
                if not found:
                    out.append(c)
                    i += 1
                    continue
                token, i = self.rescanned(
                    found.group(), raw, found.end(), line
                )
                out.append(ONE_REF.sub(lambda m: self.one_plain(m), token))
            elif re.match(r"%sysfunc\s*\(", raw[i:], re.I):
                open_at = raw.index("(", i)
                close = self.paren_end(raw, open_at)
                if close < 0:
                    raise Unsupported("%sysfunc never closes")
                value = self.sysfunc(raw[open_at + 1 : close], line)
                out.append(self.plain(value))
                i = close + 1
            elif (found := EXACT.match(raw, i)) and (
                words or (test and found.group(1).lower() in IN_A_TEST)
            ):
                close = self.paren_end(raw, found.end())
                value = None
                if close >= 0:
                    inner = raw[found.end() + 1 : close]
                    word = found.group(1).lower()
                    whole = trimmed and i == 0 and close == len(raw) - 1
                    value = self.exact(word, inner, line, whole)
                if value is None:
                    raise Unsupported(f"%{found.group(1)} is not worked out")
                out.append(value)
                i = close + 1
            elif c == "%":
                word = re.compile(rf"%({NAME})").match(raw, i)
                raise Unsupported(
                    f"%{word.group(1) if word else ''} is not worked out"
                )
            else:
                out.append(c)
                i += 1
        return "".join(out)

    def one_plain(self, found: re.Match) -> str:
        """Works out one &name match as its plain text.

        Args:
            found: The match of one &name reference in the text.

        Returns:
            The plain text of the reference, or the match as written when the
            name is unknown.
        """
        value = self.find(found.group(1).lower())
        if value is None:
            return found.group()
        return self.plain(value)

    def stream_sysfunc(self, text: str, i: int, after: int, line0: int) -> int:
        """Writes one %sysfunc into the stream and gives its end.

        The value replaces the call where it can be given; otherwise the call's
        text is copied.

        Args:
            text: The text of the stream holding the call.
            i: The position in the text where the call starts.
            after: The position just after the function name, before its
                parentheses.
            line0: The line of the source that the text starts on.

        Returns:
            The position of the closing parenthesis of the call.

        Raises:
            Unsupported: the call has no parentheses, or its parentheses never
                close.
        """
        at = re.compile(r"\s*").match(text, after).end()
        if not text.startswith("(", at):
            raise Unsupported("%sysfunc without parentheses")
        close = self.paren_end(text, at)
        if close < 0:
            raise Unsupported("%sysfunc never closes")
        line = line0 + text.count("\n", 0, i)
        value = self.sysfunc(text[at + 1 : close], line)
        before = "".join(self.out.parts[-200:])
        tail = stand_in.ahead(text, close + 1)
        self.copy(
            self.emit(value, before, tail, text, close + 1)
            if value.source
            else value.text,
            text,
            i,
            line0,
        )
        return close + 1

    def sysfunc(self, inner: str, line: int, trimmed: bool = False) -> Value:
        """Works out the value of a %sysfunc call's inner text.

        Args:
            inner: The text inside the %sysfunc parentheses: the function and
                its format.
            line: The line of the source the call sits on.
            trimmed: Whether the blanks at the ends of the result do not count.

        Returns:
            The value, with its source when it is a run date.

        Raises:
            Unsupported: the function gives no value in SAS, such as a date or
                number out of range.
        """
        call, *fmt = self.split_commas(inner)
        try:
            whole = trimmed and not fmt
            result = self.function(call.strip(), line, whole)
            if fmt:
                result = self.put(result, fmt[0].strip().strip("'\""))
        except (ValueError, OverflowError):
            raise Unsupported(
                f"%sysfunc({inner.strip()}) has no value in SAS: a date or "
                "number out of range"
            )
        if isinstance(result, Run):
            named = None
            if self.for_columns:
                args = self.split_commas(inner)
                named = unknown("sysfunc", f"%sysfunc({inner})", args)
            return Value("", Source("", run=result), unknown=named)
        dated = not fmt and re.match(r"(?:mdy|intnx|inputn)\s*\(", call, re.I)
        # a number read by `inputn` comes back as text, a date as a number
        return Value(str(result), date=bool(dated) and isinstance(result, int))

    def dated(self, value: Value) -> str:
        """Writes a macro date as a SAS date in a date comparison.

        A bare day number carries no type into SQL, so the date is written out
        where a date column is compared with it.

        Args:
            value: The macro value to write, with its text and whether it is a
                date.

        Returns:
            The date as a quoted SAS date literal, or the value's text when no
            date comparison is near.
        """
        tail = "".join(self.out.parts)[-60:]
        if not value.date or not DATE_CONTEXT.search(tail):
            return value.text
        day = EPOCH + datetime.timedelta(days=int(value.text))
        return '"' + day.strftime("%d%b%Y").upper() + '"d'

    def function(
        self, text: str, line: int, trimmed: bool = False
    ) -> int | str | Run:
        """Works out a function called in %sysfunc to its value.

        Args:
            text: The function call text, with its name and arguments.
            line: The line of the source the call sits on.
            trimmed: Whether the blanks at the ends of the result do not count.

        Returns:
            The value the call gives, or a run for functions that depend on the
            run.

        Raises:
            Unsupported: the text is not a function call, or the call is not
                worked out.
        """
        found = re.fullmatch(rf"({NAME})\s*\((.*)\)", text, re.S)
        if not found:
            raise Unsupported(f"%sysfunc({text}) is not a function call")
        name = found.group(1).lower()
        args = [a.strip() for a in self.split_commas(found.group(2))]
        if args == [""]:
            args = []
        whole = self.for_columns and name in OF_WHOLE_NUMBERS
        if whole and args and all(re.fullmatch(r"-?\d+", a) for a in args):
            return OF_WHOLE_NUMBERS[name](map(int, args))
        if self.for_columns and name in sysfunc_text.ARITY:
            written = self.split_commas(found.group(2))
            worked = self.of_text(name, written, line, trimmed)
            if worked is not None:
                return worked
        if name in RUN_FUNCTIONS:
            return Run(RUN_FUNCTIONS[name])
        if name in WORD_DELIMITERS and len(args) == 2:
            place = self.word_place(name, args, line)
            if place is not None:
                return place
        if name == "mdy" and len(args) == 3:
            m, d, y = (self.number(a, line) for a in args)
            y = self.year(y)
            return (datetime.date(y, m, d) - EPOCH).days
        if name == "intnx" and len(args) in (3, 4):
            return self.intnx(args, line)
        if name == "putn" and len(args) == 2:
            return self.put(self.argument(args[0], line), self.word(args[1]))
        if name == "inputn" and len(args) == 2:
            informat = self.word(args[1])
            numeric = self.for_columns and NUMERIC_INFORMAT.fullmatch(informat)
            if numeric:
                # not `word`: in %sysfunc a quote is a character of the text
                text = self.literal(args[0], 0, test=True)
                return self.number_read(text, *numeric.groups())
            return self.inputn(self.word(args[0]), informat)
        raise Unsupported(
            f"%sysfunc({name}) with {len(args)} arguments is not worked out"
        )

    def of_text(
        self, name: str, written: list[str], line: int, trimmed: bool
    ) -> str | None:
        """Works out a character function of %sysfunc on known text.

        The blanks written round a list and its delimiters may count, so they
        are kept as written.

        Args:
            name: The name of the character function, in lower case.
            written: The argument texts as written in the call, before any
                work.
            line: The line of the source the call sits on.
            trimmed: Whether the text is a value whose ends are stripped.

        Returns:
            The text the function gives, or None when it is not sure.
        """
        args = [self.literal(a.strip(), line, words=True) for a in written]
        if name == "compress":
            made, unsure = sysfunc_text.compressed(args, written, trimmed)
            self.unsettled += unsure
            return made
        # the blanks written round a list and its delimiters may count
        place = sysfunc_text.DELIMITED_BY.get(name)
        for at in () if place is None else (0, place):
            if at < len(args) and args[at]:
                head = written[at][: -len(written[at].lstrip())]
                tail = written[at][len(written[at].rstrip()) :]
                args[at] = head + args[at] + tail
        return sysfunc_text.worked(name, args)

    def word_place(self, name: str, args: list[str], line: int) -> int | None:
        """Works out where a word sits in a source, as indexw does.

        Args:
            name: The function name, indexw or findw.
            args: The two argument texts: the source and the word.
            line: The line of the source the call sits on.

        Returns:
            The position of the word, 0 when it is absent, or None when not
            sure.
        """
        texts = searched([self.literal(a, line, test=True) for a in args])
        if texts is None:
            return None
        source, word = texts
        ends = WORD_DELIMITERS[name]
        # a quote is part of the text here, and a comma makes an argument
        if not source or not word or re.search("[&%'\",]", source + word):
            return None
        if set(word) & set(ends) or set(source) & set(UNSURE_DELIMITERS[name]):
            return None
        other = f"[^{re.escape(ends)}]"
        found = re.search(f"(?<!{other}){re.escape(word)}(?!{other})", source)
        return found.start() + 1 if found else 0

    def year(self, year: int) -> int:
        """Gives the full four-digit year for a two-digit year.

        Years of 100 or more are already full. A two-digit year is not read
        when the program sets yearcutoff, since that would change its meaning.

        Args:
            year: The year as written, two-digit or already full.

        Returns:
            The full year.

        Raises:
            Unsupported: a two-digit year is given in a program that sets
                yearcutoff=, or the year is refused.
        """
        if year >= 100:
            return year
        if re.search(r"yearcutoff\s*=", self.source, re.I):
            raise Unsupported(
                f"the two-digit year {year:02d} in a program that sets "
                "yearcutoff="
            )
        try:
            return sas_functions.full_year(year)
        except Refused as error:
            raise Unsupported(str(error)) from error

    def word(self, text: str) -> str:
        """Works out a function's word argument as plain text.

        Args:
            text: The argument text, with any quotes around it.

        Returns:
            The plain text of the word.
        """
        return self.literal(text.strip().strip("'\""), 0, test=True)

    def argument(self, text: str, line: int) -> int | str | Run:
        """Works out a numeric or text argument of a function call.

        Args:
            text: The argument text as written.
            line: The line of the source the argument sits on.

        Returns:
            The number, text or run the argument gives.
        """
        text = text.strip()
        if re.match(rf"{NAME}\s*\(", text):
            return self.function(text, line)
        if re.match(r"%sysfunc\s*\(", text, re.I):
            value = self.value_of(text, line)
            if value.source and value.source.run:
                return value.source.run
            return self.coerce(value.text)
        return self.coerce(self.literal(text.strip("'\""), line, test=True))

    @staticmethod
    def coerce(text: str) -> int | str:
        """Turns whole-number text into an int, other text unchanged.

        Args:
            text: The text to convert.

        Returns:
            The int, or the text unchanged when it is not a whole number.
        """
        return int(text) if re.fullmatch(r"-?\d+", text) else text

    def number(self, text: str, line: int) -> int:
        """Reads an argument that must be a whole number.

        Args:
            text: The text of the argument to read.
            line: The source line the text is on.

        Returns:
            The whole number the argument stands for.

        Raises:
            Unsupported: The argument is not a whole number.
        """
        value = self.argument(text, line)
        if not isinstance(value, int):
            raise Unsupported(f"{text} is not a whole number")
        return value

    def intnx(self, args: list[str], line: int) -> int | Run:
        """Works out SAS INTNX of a date or a date value.

        Only the day, month and year intervals are worked out, and only on
        dates, not on times or text.

        Args:
            args: The interval, the start, the count and the optional
                alignment, as written.
            line: The source line of the call, for looking up names.

        Returns:
            The shifted date as a day count, or the date value with the shift
            recorded on it.

        Raises:
            Unsupported: The interval, the alignment or the start is not one
                that is worked out.
        """
        interval = self.word(args[0]).lower()
        if interval not in {"day", "month", "year"}:
            raise Unsupported(f"intnx interval {interval} is not worked out")
        start = self.argument(args[1], line)
        count = self.number(args[2], line)
        align = self.word(args[3]).lower()[:1] if len(args) == 4 else "b"
        if align not in {"b", "e", "s"}:
            raise Unsupported(f"intnx alignment {align} is not worked out")
        if isinstance(start, Run):
            if start.kind != "date" or start.fmt is not None:
                raise Unsupported("intnx on a time or on text")
            return replace(start, ops=(*start.ops, (interval, count, align)))
        if not isinstance(start, int):
            raise Unsupported("intnx on something that is not a date")
        day = EPOCH + datetime.timedelta(days=start)
        return (shift(day, interval, count, align) - EPOCH).days

    def put(self, value: Run | int, fmt: str) -> Run | str:
        """Works out SAS PUT of a date with a known format.

        Args:
            value: The date to format, as a day count or a date value.
            fmt: The SAS format name as written in the code.

        Returns:
            The formatted text, or the date value with the format set on it.

        Raises:
            Unsupported: The format is not worked out, or the value is not a
                plain date.
        """
        key = fmt.lower().rstrip(".")
        if key not in FORMATS:
            raise Unsupported(f"format {fmt} is not worked out")
        strftime, upper, numeric = FORMATS[key]
        if isinstance(value, Run):
            if value.kind != "date" or value.fmt is not None:
                raise Unsupported(f"format {fmt} on a time or on text")
            return replace(value, fmt=(strftime, upper), numeric=numeric)
        if not isinstance(value, int):
            raise Unsupported(f"format {fmt} on something that is not a date")
        shown = (EPOCH + datetime.timedelta(days=value)).strftime(strftime)
        return shown.upper() if upper else shown

    @staticmethod
    def number_read(text: str, width: str, places: str) -> str:
        """Reads a w.d informat value into BEST12 text.

        The result is text, so that it is never taken for a date.

        Args:
            text: The text read from the source, to be turned into a number.
            width: The width w of the w.d informat.
            places: The number of decimal places d, or empty for none.

        Returns:
            The whole number as text, when it can be worked out exactly.

        Raises:
            Unsupported: The text does not read as a whole number that can be
                worked out exactly.
        """
        text = text.strip()
        found = re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", text)
        if found and len(text) <= int(width) <= 32:
            number = Decimal(text)
            if not found.group(1):
                number = number.scaleb(-int(places or 0))
            whole = int(number)
            if number == whole and len(str(whole)) <= 12:
                return str(whole)
        read = f"{width}.{places}"
        raise Unsupported(f"{text} read with {read} is not worked out")

    @staticmethod
    def inputn(text: str, informat: str) -> int:
        """Reads a date text with an informat as a day count.

        Args:
            text: The date text to read.
            informat: The SAS informat name the text is written in.

        Returns:
            The day count of the date, from the epoch the module uses.

        Raises:
            Unsupported: The informat is not worked out, or the text is not a
                date in it.
        """
        key = informat.lower().rstrip(".")
        if key not in INFORMATS:
            raise Unsupported(f"informat {informat} is not worked out")
        try:
            day = datetime.datetime.strptime(text, INFORMATS[key]).date()
        except ValueError:
            raise Unsupported(f"{text} is not a date in {informat}")
        return (day - EPOCH).days

    def evaluate(self, text: str, line: int) -> int | bool | str:
        """Works out a %eval condition or sum over numbers and words.

        The result is an int, a bool or a str, as %eval gives it.

        Args:
            text: The condition or sum text, as written in the code.
            line: The source line of the text, for looking up macro values.

        Returns:
            The value of the condition or sum: an int, a bool or a str.

        Raises:
            Unsupported: A quoted = is compared, or IN is used with
                MINDELIMITER=.
        """
        worked_out = self.literal(text, line, test=True)
        if any(value in worked_out for value in self.masked):
            raise Unsupported(f"a quoted = is compared in {text.strip()}")
        delimiter = re.search(r"\bmindelimiter\b", self.source, re.I)
        if self.minoperator and delimiter:
            raise Unsupported("IN with a MINDELIMITER= is not worked out")
        read = (self.find(n.lower()) for n, _ in ONE_REF.findall(text))
        empty = not any(value and value.may_be_set for value in read)
        return Condition(worked_out, self.minoperator, empty).run()


def searched(texts: list[str]) -> list[str] | None:
    """Texts of a word search as SAS holds them.

    Line breaks become blanks. None is returned when a text has a tab or a
    comment, which SAS would drop.

    Args:
        texts: Texts of the word search.

    Returns:
        The texts with line breaks as blanks, or None.
    """
    if any("/*" in text or "\t" in text for text in texts):
        return None
    return [re.sub(r"\r\n?|\n", " ", text) for text in texts]


def shift(
    day: datetime.date, interval: str, count: int, align: str
) -> datetime.date:
    """Date moved by an interval, as SAS intnx does.

    Works on a date for day, month and year.

    Args:
        day: Date to shift.
        interval: Unit to shift by: day, month or year.
        count: Number of units to shift by.
        align: Where to land: s keeps the day, e the last day of the period,
            else the first.

    Returns:
        The shifted date, placed as align says.
    """
    if interval == "day":
        return day + datetime.timedelta(days=count)
    months = count * 12 if interval == "year" else count
    if interval == "year" and align != "s":
        start = datetime.date(day.year + count, 1, 1)
        stop = datetime.date(day.year + count + 1, 1, 1)
    else:
        total = day.year * 12 + day.month - 1 + months
        start = datetime.date(total // 12, total % 12 + 1, 1)
        after = total + 1
        stop = datetime.date(after // 12, after % 12 + 1, 1)
    if align == "e":
        return stop - datetime.timedelta(days=1)
    if align == "s":
        last = (stop - start).days
        return start + datetime.timedelta(days=min(day.day, last) - 1)
    return start


TOKEN = re.compile(
    r"\s*(?:(?P<num>\d+)|(?P<str>'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\")"
    r"|(?P<op><=|>=|\^=|~=|<>|=|<|>|\+|-|\*|\(|\)|&|\||\^|~)"
    r"|(?P<word>[A-Za-z_][\w.]*)|(?P<bad>\S))"
)
WORD_OPS = {
    "eq": "=",
    "ne": "^=",
    "lt": "<",
    "gt": ">",
    "le": "<=",
    "ge": ">=",
    "and": "&",
    "or": "|",
    "not": "^",
}


class Condition:
    """`%if` expressions: or, and, not, comparisons and + - * on numbers.

    The operators work on whole numbers. Numbers compare as numbers when both
    are, otherwise as text.
    """

    def __init__(
        self, text: str, minoperator: bool = False, empty: bool = False
    ) -> None:
        """Prepares a condition text for evaluation.

        A `&name` still in the text is unknown, not empty, so `empty` does not
        apply to it.

        Args:
            text: The condition text, as written in the code.
            minoperator: Whether IN is read as an operator, and # as an infix
                IN.
            empty: A side of = or ^= with nothing in it is the value of an
                empty macro variable.

        Raises:
            Unsupported: The condition text is not understood.
        """
        self.text = text.strip()
        # a `&name` still there is unknown, not empty
        self.empty = empty and not REF.search(self.text)
        self.tokens: list[tuple[str, object]] = []
        # per token: the text as written, and whether a blank is before it
        self.written: list[tuple[str, bool]] = []
        pos = 0
        while pos < len(self.text):
            found = TOKEN.match(self.text, pos)
            infix = found and minoperator and found.group("bad") == "#"
            if not found or (found.group("bad") and not infix):
                raise Unsupported(f"condition {self.text} is not understood")
            pos = found.end()
            kind = found.lastgroup
            value = found.group(kind)
            start = found.start(kind)
            self.written.append((value, self.text[:start][-1:].isspace()))
            if infix or (
                minoperator and kind == "word" and value.lower() == "in"
            ):
                self.tokens.append(("op", "in"))
            elif kind == "num":
                self.tokens.append(("v", int(value)))
            elif kind == "str":
                self.tokens.append(("v", value[1:-1]))
            elif kind == "word" and value.lower() in WORD_OPS:
                self.tokens.append(("op", WORD_OPS[value.lower()]))
            elif kind == "word":
                self.tokens.append(("v", value))
            else:
                self.tokens.append(("op", value.replace("~", "^")))
        self.at = 0

    def run(self) -> int | bool | str:
        """Works out the whole condition as one value.

        Returns:
            The value of the condition: an int, a bool or a str.

        Raises:
            Unsupported: The condition is empty, or tokens are left over after
                it.
        """
        if not self.tokens:
            raise Unsupported("an empty condition")
        value = self.or_()
        if self.at != len(self.tokens):
            raise Unsupported(f"condition {self.text} is not understood")
        return value

    def peek(self, *ops: str) -> str | None:
        """Looks at the next token for one of the given operators.

        Args:
            *ops: The operators to look for.

        Returns:
            The next operator if it is one of ops, otherwise None.
        """
        if self.at < len(self.tokens):
            kind, value = self.tokens[self.at]
            if kind == "op" and value in ops:
                return value
        return None

    def take(self) -> None:
        """Moves on past the current token."""
        self.at += 1

    def or_(self) -> int | bool | str:
        """Works out an OR of conditions, left to right.

        Returns:
            The value of the chain, joined by OR where one appears.
        """
        left = self.and_()
        while self.peek("|"):
            self.take()
            left = bool(self.number(left)) | bool(self.number(self.and_()))
        return left

    def and_(self) -> int | bool | str:
        """Works out an AND of conditions, left to right.

        Returns:
            The value of the chain, joined by AND where one appears.
        """
        left = self.not_()
        while self.peek("&"):
            self.take()
            left = bool(self.number(left)) & bool(self.number(self.not_()))
        return left

    def not_(self) -> int | bool | str:
        """Passes the level of a condition down to compare.

        It holds no NOT of its own; the caret is handled under atom.

        Returns:
            The value of the comparison.
        """
        return self.compare()

    def compare(self) -> int | bool | str:
        """Works out a comparison such as = or < on two values.

        Numbers are compared as numbers when both sides are, otherwise as text.
        An empty side is compared as an empty value.

        Returns:
            The comparison result, or the left value when no operator follows.
        """
        left = "" if self.empty and self.peek("=", "^=") else self.sum()
        ops = ("=", "^=", "<>", "<", ">", "<=", ">=")
        while op := self.peek(*ops, "in"):
            if op == "in":
                left = self.among(left)
                continue
            self.take()
            nothing = (
                self.empty
                and op in ("=", "^=")
                and (self.at == len(self.tokens) or self.peek(")", "|", "&"))
            )
            right = "" if nothing else self.sum()
            both = isinstance(left, int) and isinstance(right, int)
            a, b = (left, right) if both else (str(left), str(right))
            left = {
                "=": a == b,
                "^=": a != b,
                "<>": a != b,
                "<": a < b,
                ">": a > b,
                "<=": a <= b,
                ">=": a >= b,
            }[op]
        return left

    def among(self, left: int | bool | str) -> bool:
        """Works out whether a value is one of an IN list.

        The list is the words, parted by blanks, up to the end, a `)`, an AND
        or an OR.

        Args:
            left: The value to look for in the list.

        Returns:
            Whether left matches any item in the list.

        Raises:
            Unsupported: The list is empty, the left side is empty, or the list
                does not end correctly.
        """
        before = self.written[self.at - 1]
        self.take()
        items = []
        while self.at < len(self.tokens) and self.tokens[self.at][0] == "v":
            text, blank = self.written[self.at]
            value = self.tokens[self.at][1]
            quoted = text[0] in "'\""
            if not blank or (quoted and len(text.split()) > 1):
                raise Unsupported(f"condition {self.text} is not understood")
            # a quote is part of the value here
            items.append(text if quoted else value)
            self.take()
        first, _ = before
        if first[0] in "'\"":
            left = first
        ended = self.at == len(self.tokens) or self.peek(")", "&", "|")
        # an empty operand is an error in SAS
        if not items or str(left) == "" or not ended:
            raise Unsupported(f"condition {self.text} is not understood")
        return any(
            left == item
            if isinstance(left, int) and isinstance(item, int)
            else str(left) == str(item)
            for item in items
        )

    def sum(self) -> int | bool | str:
        """Works out a sum or difference of values, left to right.

        Returns:
            The sum or difference, or the single value when there is none.
        """
        left = self.product()
        while op := self.peek("+", "-"):
            self.take()
            right = self.product()
            left = self.number(left) + self.number(right) * (
                1 if op == "+" else -1
            )
        return left

    def product(self) -> int | bool | str:
        """Works out a product of values, left to right.

        Returns:
            The product, or the single value when there is no *.
        """
        left = self.atom()
        while self.peek("*"):
            self.take()
            left = self.number(left) * self.number(self.atom())
        return left

    def atom(self) -> int | bool | str:
        """Reads one value, with any unary minus, NOT or brackets.

        Returns:
            The value read, or the value of the bracketed part.

        Raises:
            Unsupported: The condition ends early, a bracket is not closed, or
                a token is not a value.
        """
        if self.at >= len(self.tokens):
            raise Unsupported(f"condition {self.text} is not understood")
        if self.peek("-"):
            self.take()
            return -self.number(self.atom())
        if self.peek("^"):
            self.take()
            return int(not self.number(self.atom()))
        if self.peek("("):
            self.take()
            value = self.or_()
            if not self.peek(")"):
                raise Unsupported(f"condition {self.text} is not understood")
            self.take()
            return value
        kind, value = self.tokens[self.at]
        if kind != "v":
            raise Unsupported(f"condition {self.text} is not understood")
        self.take()
        return value

    @staticmethod
    def number(value: int | bool | str) -> int:
        """Checks a value is a whole number and returns it.

        Args:
            value: The value to check.

        Returns:
            The value as an int; a bool is taken as 0 or 1.

        Raises:
            Unsupported: The value is text where a number is needed.
        """
        if isinstance(value, bool):
            return int(value)
        if not isinstance(value, int):
            raise Unsupported(f"{value} is text where a number is needed")
        return value


INTO = re.compile(r"\binto\s*:", re.I)
SYMPUT = re.compile(r"\bcall\s+symput", re.I)
STATEMENT = re.compile(
    r"(?:(?<=;)|\A)((?:\s|/\*(?:(?!\*/)[\s\S])*\*/)*)(select\b[^;]*);", re.I
)
EMPTY_SQL = re.compile(r"\bproc\s+sql\b[^;]*;\s*quit\s*;", re.I)
SELECT_INTO = re.compile(
    r"select\s+(?P<item>.*?)\s+into\s*:\s*(?P<name>\w+)"
    r"(?:\s+separated\s+by\s+(?P<sep>'[,\s]'|\"[,\s]\"))?"
    r"\s+(?P<rest>from\b.*)",
    re.I | re.S,
)
ONE_ROW = re.compile(
    r"(?:count|sum|min|max|avg|mean)\s*\([^()]*(?:\([^()]*\)[^()]*)*\)"
    r"(?:\s+as\s+\w+)?",
    re.I,
)
WRITES = re.compile(
    r"\b(?:create\s+table|insert\s+into|delete\s+from|update|alter\s+table"
    r"|drop\s+table|modify|proc\s+sort\s+data\s*=|proc\s+append\s+"
    r"base\s*=|base\s*=|out\s*=)\s*([\w.&%]+)",
    re.I,
)
DATA_STATEMENT = re.compile(r"(?:^|;)\s*data\s+([^;]*);", re.I)
EVERYTHING = written_names.EVERYTHING


DATE_CONTEXT = re.compile(
    r"\bbetween\s+$|\bbetween\s+\S+\s+and\s+$|[<>]=?\s*$", re.I
)
COUNT_ALL = re.compile(r"select\s+count\(\*\)\s+(from\b.*)", re.I | re.S)
INSERT_BODY = re.compile(
    r"\s*proc\s+sql\s*;\s*insert\s+into\s+(?P<table>[\w.]+)\s+"
    r"(?P<select>select\b[^;]*);\s*quit\s*;\s*",
    re.I,
)
EMPTY_READ = (
    "&{0} is read from a table: if the table has no rows SAS leaves it "
    "unset, while the query gives null"
)
LIST_CHOOSES = (
    "&{0} is a list read from a table, so the data chooses which values "
    "are in it"
)
AFTER_COUNTED_LOOP = "&{0} after a loop counted from a table is not worked out"


def table_value_reason(source: Source) -> str:
    """Why a table-read macro variable is only a value.

    Uses the reason recorded on the source when there is one.

    Args:
        source: Source of the macro variable.

    Returns:
        Why the variable cannot be used beyond a value, as text.
    """
    if source.why:
        return source.why
    return (
        f"&{source.name} is read from a table when the program runs, so "
        "it can only be used as a value, not to decide a condition, a "
        "loop or a name"
    )


def data_values(source: str) -> tuple[str, dict[str, Value]]:
    """Takes macro values read from tables out as queries.

    Macro variables SAS reads from a table. A single select ... into :name from
    ... statement giving one value, or a list, is taken out of the text and
    becomes a query where the value is used. Every other way of filling a
    variable from data is remembered with its reason, so that using it makes a
    Stub.

    Args:
        source: SAS text to read.

    Returns:
        The text with those statements removed, and the values by name.
    """
    written = [
        (at, one.lower())
        for at, place, name in _writes(source)
        for one in written_names.filled(name, place, source)
    ]
    lets = [
        m.group(1).lower()
        for m in re.finditer(r"%let\s+(\w+)\s*=", source, re.I)
    ]
    known: dict[str, Value] = {}
    seen: list[str] = []

    def opaque(name: str, why: str) -> None:
        """Records a name as holding a value that is not known.

        The value is empty, and its source records the reason.

        Args:
            name: The name whose value is not known.
            why: The reason the value cannot be worked out.
        """
        known[name] = Value("", Source(name, why=why))

    def take(found: re.Match) -> str:
        """Records a SELECT INTO match and blanks its query text.

        Each SELECT INTO name is noted as seen. Its value becomes a query
        source unless a later write or a let makes it unsafe, in which case the
        name is marked opaque. Line breaks are kept so positions in the file
        stay true.

        Args:
            found: The regex match whose group 2 holds the SQL text of one
                SELECT INTO.

        Returns:
            The match text unchanged when it is left alone, otherwise the group
            1 prefix followed by the SQL with only its line breaks kept.
        """
        sql = found.group(2)
        head = SELECT_INTO.fullmatch(sql)
        if not head:
            return found.group()
        name = head["name"].lower()
        # left in the text, so `Expander.follow` meets it where it runs
        if name in lets:
            return found.group()
        seen.append(name)
        later = {n for at, n in written if at > found.start()}
        why = query_refusal(head, later)
        if why:
            opaque(name, f"&{name} is read from a table, but {why}")
            return found.group()
        item = re.sub(r"\s+as\s+\w+$", "", head["item"].strip(), flags=re.I)
        item = re.sub(r"\bmean\s*\(", "avg(", item, flags=re.I)
        query = f"select {item} {head['rest'].strip()}"
        known[name] = Value(
            "", Source(name, query=query, many=bool(head["sep"]))
        )
        return found.group(1) + re.sub(r"[^\n]", "", sql)

    out = EMPTY_SQL.sub(
        lambda m: re.sub(r"[^\n]", "", m.group()), STATEMENT.sub(take, source)
    )
    for name in dict.fromkeys(
        m.group(1).lower()
        for m in re.finditer(r"\binto\s*:\s*(\w+)", out, re.I)
        if m.group(1).lower() not in known
    ):
        opaque(
            name,
            f"&{name} is read from a table in a form that is not "
            "turned into a query",
        )
    for m in re.finditer(
        r"\bcall\s+symput\w*\s*\(\s*['\"](\w+)['\"]", out, re.I
    ):
        opaque(
            m.group(1).lower(),
            f"&{m.group(1).lower()} is set by call "
            "symput in a data step, which is not turned into a query",
        )
    for name in dict.fromkeys(
        [*lets, *(n for n in seen if seen.count(n) > 1)]
    ):
        if name in known:
            opaque(
                name,
                f"&{name} is set more than once, so which "
                "value is used where is not worked out",
            )
    return out, known


def _may_write(written: str, read: str) -> bool:
    """Whether a write may change the table that is read.

    Args:
        written: Table name or pattern the program writes.
        read: Table name the program reads, with its library if it has one.

    Returns:
        Whether the write may change the table read.
    """
    library, _, table = read.rpartition(".")
    if written == EVERYTHING:
        return True
    if re.search(r"[&%]", written):
        return written_names.may_be(written, library or "work", table)
    return written.rsplit(".", 1)[-1] == table


def written_tables(source: str) -> list[tuple[int, str]]:
    """Positions and names of the tables a program may change.

    A name that cannot be known is EVERYTHING; names have no library.

    Args:
        source: SAS text to read.

    Returns:
        List of (position, name) for each table the program may change.
    """
    return [
        (
            at,
            EVERYTHING
            if re.search(r"[&%]", name)
            else name.lower().rsplit(".", 1)[-1],
        )
        for at, _, name in _writes(source)
    ]


def _writes(source: str) -> list[tuple[int, int, str]]:
    """Writes the program may make, with their positions.

    A write inside a macro definition may run at any time, so it counts as
    last.

    Args:
        source: SAS text to read.

    Returns:
        Each write as (sort position, text position, name as written).
    """
    late = len(source) + 1
    inside = [
        m.span() for m in re.finditer(r"%macro\b.*?%mend", source, re.I | re.S)
    ]
    found = [(m.start(1), m.group(1)) for m in WRITES.finditer(source)]
    for m in DATA_STATEMENT.finditer(source):
        listed = re.sub(r"\([^)]*\)", " ", m.group(1).split("/")[0])
        found += [(m.start(1), n) for n in listed.split()]
    found += [
        (m.start(), EVERYTHING)
        for m in re.finditer(r"\bproc\s+datasets\b", source, re.I)
    ]
    return [
        (late if any(lo <= at < hi for lo, hi in inside) else at, at, name)
        for at, name in found
    ]


def query_refusal(head: re.Match, written: set[str]) -> str:
    """Reason a select query cannot be made a value query.

    Args:
        head: Match of a select ... into statement, with its parts.
        written: Names of the tables the program writes.

    Returns:
        Reason the query cannot be used, or an empty string.
    """
    rest = head["rest"]
    if re.search(r"[&%]", head["item"] + rest):
        return "its query holds macro code"
    if not head["sep"] and not ONE_ROW.fullmatch(head["item"].strip()):
        return (
            "its query may give more than one row, and SAS keeps only "
            "the first"
        )
    if head["sep"] and re.search(r"\b(?:order|group)\s+by\b", rest, re.I):
        return "the order of its rows matters to the list"
    if not head["sep"] and re.search(r"\bgroup\s+by\b", rest, re.I):
        return "its query may give more than one row"
    tables = re.findall(r"\b(?:from|join)\s+([\w.]+)", rest, re.I)
    clause = re.split(
        r"\b(?:where|group|order|having)\b", rest[4:], maxsplit=1, flags=re.I
    )[0]
    if (
        len(tables) > 1
        or "," in clause
        or re.search(r"\bselect\b", rest, re.I)
    ):
        return "its query reads more than one table"
    if any(_may_write(w, t.lower()) for w in written for t in tables):
        return "the program writes a table it reads, which SAS reads once"
    return ""
