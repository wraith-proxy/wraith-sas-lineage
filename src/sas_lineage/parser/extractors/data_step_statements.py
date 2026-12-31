"""DATA step statements, split and typed.

A DATA step is a bounded grammar: `;`-ended statements from the DATA
statement to `run;`. Comments and quoted literals are masked first, with
positions kept so the original text can be sliced back; the masked text is
split on `;`, and each statement is typed by its leading keyword from one
closed table. A statement no row describes is UNKNOWN: reported, never
guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from sas_lineage.parser import patterns


class Kind(StrEnum):
    """The category of a DATA step statement.

    Each row of the closed table maps one leading keyword to one Kind.
    The structural words are typed by `_classify` itself.
    """

    ASSIGN = "assign"
    ELEMENT_ASSIGN = "element_assign"
    SUM = "sum"
    IF = "if"
    SUBSET_IF = "subset_if"
    ELSE = "else"
    DO = "do"
    LOOP = "loop"
    END = "end"
    SELECT = "select"
    WHEN = "when"
    OTHERWISE = "otherwise"
    READ_INPUT = "read_input"
    DECLARE = "declare"
    FILTER = "filter"
    IO = "io"
    METHOD = "method"
    CONTROL = "control"
    DATALINES = "datalines"
    MACRO = "macro"
    STEP = "step"
    RUN = "run"
    GLOBAL = "global"
    COMMENT = "comment"
    NULL = "null"
    UNKNOWN = "unknown"


# The closed table: leading keyword -> statement kind. IF, ELSE, DO, END,
# SELECT, WHEN, OTHERWISE and macro words carry structure and are typed
# by `_classify` itself.
_KIND_BY_WORD = {
    **dict.fromkeys(("set", "merge", "modify", "update"), Kind.READ_INPUT),
    **dict.fromkeys(
        (
            "retain keep drop rename length format informat label array "
            "attrib by declare dcl"
        ).split(),
        Kind.DECLARE,
    ),
    "where": Kind.FILTER,
    **dict.fromkeys(("put", "call", "abort"), Kind.IO),
    **dict.fromkeys(
        (
            "output delete stop return link goto leave continue input "
            "infile file error list lostcard missing replace remove"
        ).split(),
        Kind.CONTROL,
    ),
    **dict.fromkeys(("data", "proc"), Kind.STEP),
    **dict.fromkeys(("run", "quit"), Kind.RUN),
    **dict.fromkeys(
        (
            "options goptions libname filename ods endsas page skip "
            "dm x title footnote"
        ).split(),
        Kind.GLOBAL,
    ),
}
_NUMBERED_GLOBAL = re.compile(r"(?:title|footnote)\d+$")
_DATALINES = {"datalines", "cards", "lines"}
_MACRO_STATEMENTS = frozenset(
    "let put global local include inc sysexec abort goto return symdel "
    "syscall macro mend".split()
)

_LEAD = re.compile(r"\s*(%?)([A-Za-z_]\w*)")
_IF_THEN = re.compile(r"\s*%?if\b(.*?)%?\bthen\b(.*)", re.I | re.S)
_PARENS = patterns.BRACKETS
_WHEN = re.compile(rf"\s*when\s*({_PARENS})(.*)", re.I | re.S)
_ASSIGN = re.compile(r"\s*([A-Za-z_]\w*)\s*=(?!=)(.*)", re.S)
_ELEMENT = re.compile(
    rf"\s*[A-Za-z_]\w*\s*(?:{_PARENS}|\{{[^}}]*\}}|\[[^]]*\])\s*=(.*)", re.S
)
# `substr(z, ...) = x` changes part of z: z is read and written.
_SUBSTR = re.compile(
    r"\s*substr\s*\(\s*([A-Za-z_]\w*)\s*,(.*)\)\s*=(?!=)(.*)", re.I | re.S
)
_SUM = re.compile(r"\s*([A-Za-z_]\w*)\s*\+(.*)", re.S)
_METHOD = re.compile(r"\s*[A-Za-z_]\w*\.\w+\s*\(", re.S)
_LABEL = re.compile(r"\s*[A-Za-z_]\w*\s*:(?!=)", re.S)
_LOOP_CONDITION = re.compile(r"\s*(?:while|until)\b", re.I)
_DO_INDEX = re.compile(r"\s*([A-Za-z_]\w*)\s*=(.*)", re.S)
_CALL_ARGS = re.compile(rf"\s*{_PARENS}", re.S)


@dataclass(frozen=True)
class Statement:
    """One typed statement.

    `expr` is the masked text it reads (a right-hand side, condition, loop
    control or argument list); `logic` keeps an assignment's original text;
    `then` is the statement an IF, ELSE, WHEN or OTHERWISE guards.
    """

    kind: Kind
    at: int
    text: str
    word: str = ""
    target: str = ""
    expr: str = ""
    logic: str = ""
    then: Statement | None = None
    macro: bool = False
    # An array element assigned: the variables it can be.
    targets: tuple[str, ...] = ()
    # The array whose assigned element the code does not settle.
    unsettled: str = ""
    # The arrays it reads an unsettled element of.
    unread: tuple[str, ...] = ()
    # The array, its variables not listed, that it writes an element of.
    unnamed: str = ""


def split(code: str) -> list[Statement]:
    """Splits a step into its typed statements, in order.

    The lines after a DATALINES statement are not SAS code. They are kept
    as one DATALINES statement, up to the line that closes them.

    Args:
        code: The SAS code of one step.

    Returns:
        Every statement of the step, typed, with the inline data lines
        among them.
    """
    masked = _mask(code)
    found: list[Statement] = []
    start = 0
    while start < len(code):
        end = masked.find(";", start)
        if end < 0:
            end = len(code)
        s = _classify(code, masked, start, end, start)
        found.append(s)
        start = end + 1
        if s.kind == Kind.CONTROL and s.word.rstrip("4") in _DATALINES:
            close = ";;;;" if s.word.endswith("4") else ";"
            data_end = _data_lines_end(masked, start, close)
            found.append(
                Statement(Kind.DATALINES, start, code[start:data_end])
            )
            start = data_end + len(close)
    return found


def _data_lines_end(masked: str, start: int, close: str) -> int:
    """Finds where the inline data lines of a DATALINES statement end.

    Args:
        masked: The step with comments and strings blanked.
        start: The offset where the data lines begin.
        close: The text that closes them on a line of its own.

    Returns:
        The offset of that closing text, or the length of the step when
        no line closes them.
    """
    for m in re.finditer(r"^[ \t]*" + re.escape(close), masked[start:], re.M):
        return start + m.start() + m.group().index(close)
    return len(masked)


def _classify(code: str, masked: str, s: int, e: int, at: int) -> Statement:
    """Types the statement that spans one slice of the step.

    Args:
        code: The SAS code of the step, as written.
        masked: The step with comments and strings blanked, same offsets.
        s: The offset where the statement starts.
        e: The offset where the statement ends, at its `;`.
        at: The offset that the statement reports as its own position.

    Returns:
        The statement, typed by its leading keyword.
    """
    t = masked[s:e]
    text = code[s:e]
    if not t.strip():
        return Statement(Kind.NULL, at, text)
    if t.lstrip().startswith("*"):
        return Statement(Kind.COMMENT, at, text)
    lead = _LEAD.match(t)
    if not lead:
        return Statement(Kind.UNKNOWN, at, text)
    macro, word = bool(lead.group(1)), lead.group(2).lower()
    rest = s + lead.end()

    def part(start: int) -> Statement:
        """Types the rest of the statement from an offset on.

        Args:
            start: The offset where the rest begins.

        Returns:
            The statement that begins there, typed.
        """
        return _classify(code, masked, start, e, at)

    if macro and word not in ("if", "else", "do", "end"):
        if word in _MACRO_STATEMENTS:
            return Statement(Kind.MACRO, at, text, word, macro=True)
        args = _CALL_ARGS.match(masked, rest, e)
        after = args.end() if args else rest
        if not masked[after:e].strip():
            return Statement(Kind.MACRO, at, text, word, macro=True)
        return part(after)
    if word == "comment":
        return Statement(Kind.COMMENT, at, text, word)
    if word == "if":
        if m := _IF_THEN.match(t):
            return Statement(
                Kind.IF,
                at,
                text,
                word,
                expr=m.group(1),
                then=part(s + m.start(2)),
                macro=macro,
            )
        return Statement(Kind.SUBSET_IF, at, text, word, expr=masked[rest:e])
    if word == "else":
        return Statement(
            Kind.ELSE, at, text, word, then=part(rest), macro=macro
        )
    if word == "do":
        return _do(t, text, masked[rest:e], at, macro)
    if word == "end" and not masked[rest:e].strip():
        return Statement(Kind.END, at, text, word, macro=macro)
    if word == "select":
        return Statement(Kind.SELECT, at, text, word, expr=masked[rest:e])
    if word == "when" and (m := _WHEN.match(t)):
        return Statement(
            Kind.WHEN,
            at,
            text,
            word,
            expr=m.group(1),
            then=part(s + m.start(2)),
        )
    if word == "otherwise":
        return Statement(Kind.OTHERWISE, at, text, word, then=part(rest))
    if m := _ASSIGN.match(t):
        return Statement(
            Kind.ASSIGN,
            at,
            text,
            word,
            target=m.group(1).upper(),
            expr=m.group(2),
            logic=code[s + m.start(2) : e].strip(),
        )
    kind = _KIND_BY_WORD.get(word)
    if kind is None and _NUMBERED_GLOBAL.match(word):
        kind = Kind.GLOBAL
    if kind is None and word.rstrip("4") in _DATALINES:
        kind = Kind.CONTROL
    if kind is not None:
        return Statement(kind, at, text, word, expr=masked[rest:e])
    if m := _SUBSTR.match(t):
        return Statement(
            Kind.ASSIGN,
            at,
            text,
            word,
            target=m.group(1).upper(),
            expr=" , ".join(m.groups()),
            logic=text.strip(),
        )
    if m := _ELEMENT.match(t):
        return Statement(Kind.ELEMENT_ASSIGN, at, text, word, expr=t)
    if m := _SUM.match(t):
        return Statement(
            Kind.SUM,
            at,
            text,
            word,
            target=m.group(1).upper(),
            expr=m.group(2),
            logic=text.strip(),
        )
    if _METHOD.match(t):
        return Statement(Kind.METHOD, at, text, word, expr=t)
    if m := _LABEL.match(t):
        return part(s + m.end())
    return Statement(Kind.UNKNOWN, at, text, word, expr=t)


def _do(t: str, text: str, rest: str, at: int, macro: bool) -> Statement:
    """Types a DO statement as a block or as a loop.

    `do;` opens a block; `do i = ...`, `do while(...)` and `do until(...)`
    open a loop, whose control (bounds or whole condition) it reads.

    Args:
        t: The masked text of the statement.
        text: The statement as written.
        rest: The masked text after the word DO.
        at: The offset that the statement reports as its own position.
        macro: Whether the DO is a macro statement.

    Returns:
        A DO statement for a block, or a LOOP statement for a loop.
    """
    if macro:
        return Statement(Kind.DO, at, text, "do", macro=True)
    if not rest.strip():
        return Statement(Kind.DO, at, text, "do")
    if not _LOOP_CONDITION.match(rest) and (m := _DO_INDEX.match(rest)):
        return Statement(
            Kind.LOOP,
            at,
            text,
            "do",
            target=m.group(1).upper(),
            expr=m.group(2),
        )
    return Statement(Kind.LOOP, at, text, "do", expr=rest)


def _mask(code: str) -> str:
    """Blanks comment bodies and string contents, keeping every position.

    A `;`, `then` or `*` inside either cannot shape a statement.

    Args:
        code: The SAS code of one step, as written.

    Returns:
        The code with the same length, its comments and strings blanked.
    """
    out = list(code)
    i, n = 0, len(code)
    starts = True
    while i < n:
        c = code[i]
        if starts and (c == "*" or code.startswith("%*", i)):
            j = code.find(";", i)
            j = n if j < 0 else j
            for k in range(i, j):
                if out[k] != "\n":
                    out[k] = " "
            i = j
            starts = False
        elif c == ";":
            starts = True
            i += 1
        elif c.isspace():
            i += 1
        elif c in "'\"":
            starts = False
            j = i + 1
            while j < n:
                if code[j] == c:
                    if j + 1 < n and code[j + 1] == c:
                        j += 2
                        continue
                    break
                j += 1
            for k in range(i + 1, min(j, n)):
                if out[k] != "\n":
                    out[k] = " "
            i = j + 1
        elif code.startswith("/*", i):
            j = code.find("*/", i + 2)
            j = n if j < 0 else j + 2
            for k in range(i, j):
                if out[k] != "\n":
                    out[k] = " "
            i = j
        else:
            starts = False
            i += 1
    return "".join(out)
