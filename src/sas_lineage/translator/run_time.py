"""Macro calls and macro variables a DATA step makes from values.

They are `call execute`, `dosubl` and `call symputx`.

`written_out` puts them after the step, as macro text the expander can work
out. Where the code alone settles the values (a loop over constants, rows
typed in) each call and each `%let` is written. Where it does not, a call is
written once, with `&zqmade.` for what only data says, and the variables are
named, so that the expander can read what they feed once. A `%let` in the text
of a call runs as the step does, so it is written after the step as well;
where the code does not settle it, the names it can set are not known.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from sas_lineage.macro_words import is_sas_own
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.translator.stand_in import (
    FROM_DATA,
    PADDED,
    TOO_LONG,
    Unknown,
)
from sas_lineage.translator.statements import (
    MAX_LOOP,
    paren_end,
    split_blocks,
    split_commas,
    split_statements,
)
from sas_lineage.translator.tokens import lex

_HOLE = "\x01"
# the macro variable that stands for each thing the code does not say
_STANDS = {FROM_DATA: "zqmade", TOO_LONG: "zqlong", PADDED: "zqpad"}
# The variable a joined use reads in its place: one that was itself given
# the stand-in, so what is said of it reads as for any other.
_JOINED = "zqjoined"
_STAND_IN = f"&{_JOINED}."
# the length SAS gives a character variable that list input makes
_LENGTH = 8
# what the CAT functions give, and the longest text there is
_CAT, _LONGEST = 200, 32767
_NUMBER = 12

# a whole statement that is one call
_RUN = re.compile(
    r"(?:call\s+execute|(?:\w+\s*=\s*)?dosubl)"
    r"\s*\((?P<argument>.*)\)\s*;?$",
    re.I | re.S,
)
# a call wherever it stands, say behind `if ... then`
_CALL = re.compile(
    r"\b(?:call\s+(?P<how>execute|symputx?)|dosubl)\s*(?=\()", re.I
)
# a macro call that starts a statement, and the step that may follow it
_ALONE = re.compile(r"\s*%(?!(?:then|else)\b)[A-Za-z_]\w*[ \t]*", re.I)
_BEFORE_STEP = re.compile(r"\s+(?:data|proc)\b", re.I)
# the sides, before and after, whose blanks a function takes off a value
_STRIPS = {
    "left": (True, False),
    "trim": (False, True),
    "cmpres": (True, True),
    "strip": (True, True),
    "compress": (True, True),
}
_STRIPPED = re.compile(
    r"%(?:q?(left|trim|cmpres)|q?sysfunc\s*\(\s*(left|trim|strip|compress))"
    r"\s*\(\s*$",
    re.I,
)
_NRSTR = re.compile(r"%nrstr\(\s*%", re.I)
# a macro statement that sets or makes a variable, outside any string and any
# comment the macro processor skips: in `* ...;` it runs
_SETS = re.compile(
    r"'[^']*'|\"[^\"]*\"|/\*.*?(?:\*/|$)|%\*[^;]*;?"
    r"|(?P<made>%(?:let|global)\b(?:'[^']*'|\"[^\"]*\"|[^;'\"])*;?)",
    re.I | re.S,
)
_LET_NAME = re.compile(r"%let\s*(?P<name>[\w&.\x01]*)\s*(?P<equals>=?)", re.I)
# what may set a macro variable, so that a `%let` beside it is not the last
_SETS_TOO = re.compile(r"%|\bsymputx?\b|\binto\s*:", re.I)
_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")
_OPEN_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"?")
_HEAD = re.compile(r"data(?:\s+[\w.]+)*\s*;?$", re.I)
_LOOP = re.compile(
    r"do\s+(\w+)\s*=\s*(-?\d+)\s+to\s+(-?\d+)(?:\s+by\s+(-?\d+))?\s*;$",
    re.I,
)
_INPUT = re.compile(r"input((?:\s+[A-Za-z_]\w*(?:\s*\$)?)+)\s*;$", re.I)
_ROWS = re.compile(
    r"(?:datalines|cards|lines)(?:\s*;(.*);|4\s*;(.*);;;;)$", re.I | re.S
)
_PUT = re.compile(r"call\s+symput(x?)\s*\((.*)\)\s*;?$", re.I | re.S)
_SET = re.compile(r"set\s+(?:work\.)?([A-Za-z_]\w*)\s*;$", re.I)
_TABLE = re.compile(r"data\s+(?:work\.)?([A-Za-z_]\w*)\s*;$", re.I)
# what a `%let` would not give back as it is
_UNSAFE = re.compile(r"[&%;'\"\\\n]")
_ASSIGN = re.compile(r"([A-Za-z_]\w*)\s*=(?!=)(.*?);?$", re.S)
_TOKEN = re.compile(
    r"\s*(?:(?P<text>'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\")"
    r"|(?P<format>(?:best|z)?\d*\.)"
    r"|(?P<number>\d+)"
    r"|(?P<name>[A-Za-z_]\w*)"
    r"|(?P<join>\|\||!!)"
    r"|(?P<mark>.))",
    re.I | re.S,
)


class _Unsettled(Exception):
    """The code alone does not say what the step does."""

    why = FROM_DATA


class _TooLong(_Unsettled):
    """Unsettled step that is too long to work out.

    Its reason is TOO_LONG, one of the reasons a step is left unsettled.
    """

    why = TOO_LONG


@dataclass(frozen=True)
class Made:
    """The macro variables the code alone does not give a value, and why.

    Why: by name, or by how the name starts.
    """

    names: dict[str, Unknown] = field(
        default_factory=lambda: {v: k for k, v in _STANDS.items()}
    )
    prefixes: tuple[tuple[str, Unknown], ...] = ()


@dataclass(frozen=True)
class _Rows:
    """The rows a step runs over, and the names of their columns."""

    names: tuple[str, ...] = ()
    rows: tuple[dict, ...] = ({},)


@dataclass(frozen=True)
class WrittenOut:
    """Source with DATA-step macro calls written out.

    Returned by written_out. It keeps the line numbers, so each statement's
    position still holds.
    """

    text: str
    settled: tuple[tuple[int, int], ...] = ()
    """Where each statement is whose call has every run written out."""
    set_here: frozenset[str] = frozenset()
    """The macro variables a `%let` written here sets."""
    made: Made = field(default_factory=Made)
    built: tuple[tuple[int, str, str], ...] = ()
    """`(line, code, call)` of code a call makes from data and runs, other
    than calls of macros."""


def written_out(
    source: str,
    defined: Callable[[str], bool],
    ran_in_log: Callable[[str], bool],
    written_once: Callable[[str], bool],
    unsettled_from: int,
) -> WrittenOut:
    """Writes DATA-step macro calls into open code.

    Macro calls that run inside DATA steps cannot be read as they stand.
    Writing them out after each step lets later passes see what they do. Lines
    are kept so that positions still hold.

    Args:
        source: the SAS source text to write out
        defined: tells whether a macro name is one the tool knows
        ran_in_log: tells whether the run log shows that a macro ran
        written_once: tells whether one statement alone writes a WORK table
        unsettled_from: the position where the first write that may be to any
            table can run

    Returns:
        the source with its calls written out, and what they settle, set, make
        and build.
    """
    if not re.search(r"\bcall\s+(?:execute|symput)|\bdosubl\b", source, re.I):
        return WrittenOut(source)
    closed = _closed(source)
    shown = blank_comments(source, statement_start=True)
    built: list[tuple[int, str, str]] = []
    statements = split_statements("", closed)
    ends = _ends(closed)
    inside = [
        m.span() for m in re.finditer(r"%macro\b.*?%mend", source, re.I | re.S)
    ]
    added: list[tuple[int, str]] = []
    settled: list[tuple[int, int]] = []
    set_here: set[str] = set()
    made = Made()
    prefixes: dict[str, Unknown] = {}
    tables: dict[str, _Rows] = {}
    # each variable that holds blanks, and where its step ends
    padded: list[tuple[str, tuple[bool, bool], int]] = []
    for block in split_blocks(statements):
        if block.kind != "data":
            continue
        texts = [
            blank_comments(s.text, statement_start=True).strip()
            for s in block.statements
        ]
        end = ends[block.statements[-1].index]
        in_macro = any(lo <= end <= hi for lo, hi in inside)
        limited = _limited(shown, end)
        if (typed := _typed_table(texts)) and written_once(typed[0]):
            if not in_macro and not limited:
                tables[typed[0]] = typed[1]
        found = [
            (s, call)
            for s, text in zip(block.statements, texts)
            for call in _calls_in(text)
        ]
        if not found:
            continue
        # the text of each call, where the whole step is worked out
        ran: list[str] = []
        try:
            # a step in a macro may run after any write
            read_at = len(source) if in_macro else end
            step = _Step(tables if read_at < unsettled_from else {}, limited)
            step.run(texts)
            calls = [_unmasked(c) for c in step.calls]
            # a macro run by the step reads variables as they are then,
            # which a `%let` after the step cannot say
            if calls and step.variables:
                raise _Unsettled
            ran = calls
            if not all(_runs_whole(c, defined) for c in calls):
                raise _Unsettled
            calls = [_one_line(c) for c in calls]
            set_here.update(step.variables)
            padded += [(n, sides, end) for n, sides in step.padded.items()]
            calls += [f"%let {n}={v};" for n, v in step.variables.items()]
            if step.padded:
                calls.append(f"%let {_JOINED}=&{_STANDS[PADDED]}.;")
            settled += [
                (ends[s.index - 1] if s.index else 0, ends[s.index])
                for s, text in zip(block.statements, texts)
                if _RUN.match(text)
            ]
        except _Unsettled as doubt:
            stands = f"&{_STANDS[doubt.why]}."
            calls = [let for c in ran for let in _lets_beside(c, stands)]
            for statement, (how, argument) in found:
                if how.startswith("symput"):
                    name = _of_data(split_commas(argument)[0]).lower()
                    known, hole, _ = name.partition(_HOLE)
                    if hole:
                        prefixes[known] = doubt.why
                    else:
                        known = known.strip()
                        made.names[known] = doubt.why
                    # data takes over what a step before had set
                    calls += [
                        f"%let {n}={stands};"
                        for n in sorted(set_here)
                        if n == known or hole and n.startswith(known)
                    ]
                    continue
                if not ran:
                    calls += _lost(argument, stands)
                text = _unmasked(_of_data(argument))
                macros = _macros_of(text, defined)
                if macros and not all(map(ran_in_log, macros)):
                    calls.append(text.replace(_HOLE, stands))
                elif told := _calls_beside(argument, defined, ran_in_log):
                    calls.append(told)
                elif not macros and _HOLE in text:
                    line = source.count("\n", 0, ends[statement.index]) + 1
                    call = f"call {how}" if how == "execute" else how
                    said = f"{call}({argument.strip()})"
                    built.append((line, text.replace(_HOLE, stands), said))
        if calls:
            added.append((end, " ".join(["", *calls])))
    edits = [(at, at, text) for at, text in added]
    for name, sides, end in padded:
        edits = [
            (lo, hi, _doubted(text, name, sides) if lo >= end else text)
            for lo, hi, text in edits
        ]
        edits += [
            (lo, hi, _STAND_IN)
            for lo, hi in _joined(name, sides, source, end, inside)
        ]
    out, done = "", 0
    for lo, hi, text in sorted(edits):
        out += source[done:lo] + text
        done = hi
    return WrittenOut(
        out + source[done:],
        tuple(settled),
        frozenset(set_here - made.names.keys()),
        Made(made.names, tuple(sorted(prefixes.items()))),
        tuple(built),
    )


def _runs_at_compile(inner: str) -> bool:
    """Whether the macro processor runs a double-quoted string.

    Args:
        inner: the text inside double quotes.

    Returns:
        true when a % is left once the %nrstr parts are removed.
    """
    return "%" in _NRSTR.sub("", inner)


def _set_statements(text: str) -> list[str]:
    """The made parts of the %let and %global in text.

    Args:
        text: macro code to search.

    Returns:
        the made part of each %let or %global in text, in order.
    """
    return [m["made"] for m in _SETS.finditer(text) if m["made"]]


def _rest(text: str) -> str:
    """Text without comments, %let and %global.

    Args:
        text: macro code to strip.

    Returns:
        the code with its comments and its %let and %global blanked out.
    """
    code = blank_comments(text, statement_start=True)
    return _SETS.sub(lambda m: " " if m["made"] else m[0], code)


def _runs_whole(text: str, defined: Callable[[str], bool]) -> bool:
    """Whether all of text is macro code that can be written.

    Args:
        text: the macro code of one call to check.
        defined: tells whether a macro name is one the tool knows.

    Returns:
        true when all of text can be written after the step as it is.
    """
    rest = _rest(text)
    if _set_statements(text) and not rest.strip():
        return True
    return bool(_macros_of(rest, defined))


def _calls_beside(
    argument: str,
    defined: Callable[[str], bool],
    ran_in_log: Callable[[str], bool],
) -> str:
    """Calls beside %lets to write after the step.

    Written after the step, a call that is not supplied is told as it is in
    open code.

    Args:
        argument: the text of a call's arguments.
        defined: tells whether a macro name is one the tool knows.
        ran_in_log: tells whether the run log shows that a macro ran.

    Returns:
        the calls ending in a semicolon, or an empty string when none need
        writing.
    """
    text = _unmasked(_of_data(_left_to_run(argument)))
    if _HOLE in text:
        return ""
    rest = " ".join(_rest(text).split())
    macros = _macros_of(rest, lambda n: not is_sas_own(n, defined))
    if all(map(ran_in_log, macros)):
        return ""
    return f"{rest};"


def _one_line(text: str) -> str:
    """Text folded onto one line, with its last %let ended.

    The result is placed where a step ends, so it must not add lines.

    Args:
        text: a call or %let text that may span lines.

    Returns:
        the text on one line, with a semicolon added when it sets a macro
        variable.
    """
    text = " ".join(text.split("\n"))
    return f"{text};" if _set_statements(text) else text


def _lets_beside(text: str, stands: str) -> list[str]:
    """The %lets that a call which runs too much sets.

    The code it makes is not read, so what that code may set again is lost.

    Args:
        text: a call that runs more than can be written out.
        stands: the macro reference that stands for a value not known.

    Returns:
        one %let for each name the call sets, with an unknown value where it
        cannot be told.
    """
    if _SETS_TOO.search(_rest(text)):
        return _not_known(text, stands)
    return [_one_line(s) for s in _set_statements(text)]


def _left_to_run(argument: str) -> str:
    """Argument without the parts that run at compile.

    Double-quoted parts that run at compile are read where they stand.

    Args:
        argument: the text of a call's arguments.

    Returns:
        the argument with each double-quoted part that runs at compile replaced
        by an empty string.
    """
    # the statement may end at its `;`, before the quote closes
    return _OPEN_QUOTED.sub(
        lambda m: "' '" if m[0][0] == '"' and _runs_at_compile(m[0]) else m[0],
        argument,
    )


def _lost(argument: str, stands: str) -> list[str]:
    """%lets that leave names unknown after a call.

    Covers a call that may or may not run, or whose text only data says.

    Args:
        argument: the text of a call's arguments that may or may not run.
        stands: the macro reference that stands for an unknown value.

    Returns:
        %let statements that leave the names unknown.
    """
    argument = _left_to_run(argument)
    text = _unmasked(_of_data(argument))
    if text == _HOLE and re.search(r"%let\b", argument, re.I):
        return [f"%let {stands}={stands};"]
    return _not_known(text, stands)


def _not_known(text: str, stands: str) -> list[str]:
    """%lets giving unknown values to names text sets.

    A name that only data says, in whole or in part, is left to the expander,
    which loses every name that fits.

    Args:
        text: macro code whose %let names are not known.
        stands: the macro reference that stands for an unknown value.

    Returns:
        one %let of the unknown value for each name a %let in text can set.
    """
    out = []
    for statement in _set_statements(text):
        if found := _LET_NAME.match(statement):
            name = found["name"].replace(_HOLE, stands)
            if not found["equals"] and not name.endswith(stands):
                name += stands
            out.append(f"%let {name}={stands};")
    return out


def _calls_in(statement: str) -> list[tuple[str, str]]:
    """Run-time calls in a statement, with their brackets.

    Args:
        statement: a SAS statement that may hold run-time calls.

    Returns:
        each call as its kind, such as execute, symput or dosubl, with the text
        in its brackets.
    """
    shown = _QUOTED.sub(lambda m: "_" * len(m[0]), statement)
    out = []
    for found in _CALL.finditer(shown):
        close = paren_end(statement, found.end())
        inside = statement[found.end() + 1 : close if close > 0 else None]
        out.append(((found["how"] or "dosubl").lower(), inside))
    return out


def _limited(shown: str, end: int) -> bool:
    """Whether OBS or FIRSTOBS limits rows read before end.

    Args:
        shown: SAS code with its comments blanked.
        end: the position where the step ends.

    Returns:
        true when an OPTIONS statement before end sets OBS or FIRSTOBS away
        from the default.
    """
    held: dict[str, str] = {}
    for found in re.finditer(r"\boptions\b([^;]*)", shown[:end], re.I):
        held.update(
            (name.lower(), value.lower())
            for name, value in re.findall(
                r"\b(obs|firstobs)\s*=\s*([^\s;]+)", found[1], re.I
            )
        )
    return held.get("obs", "max") != "max" or held.get("firstobs", "1") != "1"


def _typed_table(statements: list[str]) -> tuple[str, _Rows] | None:
    """The table a step makes from typed-in rows, if any.

    Args:
        statements: the statements of one DATA step, in order.

    Returns:
        the table name in lower case with its rows, or None when the step is
        not only typed-in rows.
    """
    head = _TABLE.match(statements[0])
    body = [s for s in statements[1:] if not re.match(r"run\s*;?$", s, re.I)]
    if not head or len(body) != 2 or not _INPUT.match(body[0]):
        return None
    if not _ROWS.match(body[1]):
        return None
    try:
        rows = _read_rows(_INPUT.match(body[0])[1], _ROWS.match(body[1]))
    except _Unsettled:
        return None
    return head[1].lower(), rows


def _read_rows(listed: str, found: re.Match) -> _Rows:
    """Rows read from the typed-in lines of a step.

    Args:
        listed: the names in an INPUT statement, with $ marking text columns.
        found: the match of the rows block of a DATA step.

    Returns:
        the column names and the rows read from the block.

    Raises:
        _Unsettled: when a row has the wrong number of values, or a value
            cannot be typed.
    """
    names = re.findall(r"\$|\w+", listed)
    columns = [
        (name.lower(), names[n + 1 : n + 2] == ["$"])
        for n, name in enumerate(names)
        if name != "$"
    ]
    rows = []
    for line in (found[1] or found[2] or "").split("\n"):
        row = line.split()
        if not row:
            continue
        if len(row) != len(columns):
            raise _Unsettled
        values = {}
        for (name, is_text), value in zip(columns, row):
            if is_text:
                # a lone period is a blank, and input cuts a long value
                if value == "." or len(value) > _LENGTH:
                    raise _Unsettled
                values[name] = value.ljust(_LENGTH)
            elif value.isdigit():
                values[name] = int(value)
            else:
                raise _Unsettled
        rows.append(values)
    return _Rows(tuple(n for n, _ in columns), tuple(rows))


def _closed(source: str) -> str:
    """Source with a missing semicolon before steps added.

    The semicolon is written over a blank, so that nothing moves.

    Args:
        source: the SAS source text.

    Returns:
        the source with a semicolon put in where a macro call before a step
        lacks one, of the same length.
    """
    shown = blank_comments(source, statement_start=True)
    out = list(source)
    for at in [0, *_ends(source)]:
        while found := _ALONE.match(shown, at):
            at = found.end()
            if shown.startswith("(", at):
                at = paren_end(shown, at) + 1
                if not at:
                    break
            if _BEFORE_STEP.match(shown, at) and source[at].isspace():
                out[at] = ";"
                break
    return "".join(out)


def _ends(source: str) -> list[int]:
    """End offsets of each statement in SAS source.

    Args:
        source: the SAS source text.

    Returns:
        the offset where each statement ends, including the last one when it is
        not ended.
    """
    ends, last, open_ = [], 0, False
    for tok in lex(source):
        if tok.hidden:
            continue
        last, open_ = tok.stop, not tok.is_semicolon
        if tok.is_semicolon:
            ends.append(last)
    return [*ends, last] if open_ else ends


def _unmasked(text: str) -> str:
    """Text with %nrstr and %str wrappers removed.

    %nrstr only puts a call off to after the step, where it is written here
    anyway.

    Args:
        text: SAS text that may hold %str or %nrstr.

    Returns:
        the text with each %str or %nrstr wrapper replaced by what it holds.
    """
    while found := re.search(r"%(?:nr)?str\s*(?=\()", text, re.I):
        close = paren_end(text, found.end())
        if close < 0:
            break
        inner = text[found.end() + 1 : close]
        text = text[: found.start()] + inner + text[close + 1 :]
    return text


def _macros_of(text: str, defined: Callable[[str], bool]) -> list[str]:
    """Names the known macros a text calls, or none.

    Args:
        text: the text to check for macro calls
        defined: tells whether a macro name is one the tool knows

    Returns:
        the lower-case names of the macros called, or an empty list when the
        text holds anything else.
    """
    names, at = [], 0
    while at < len(text.rstrip()):
        found = re.compile(r"\s*%([A-Za-z_]\w*)\s*").match(text, at)
        if not found or not defined(found[1].lower()):
            return []
        names.append(found[1].lower())
        at = found.end()
        if text.startswith("(", at):
            at = paren_end(text, at) + 1
            if not at:
                return []
        at = re.compile(r"\s*;?").match(text, at).end()
    return names


class _Step:
    """A DATA step worked out statement by statement.

    Any statement it does not know in full leaves the whole step unsettled.
    """

    def __init__(self, tables: dict[str, _Rows], limited: bool) -> None:
        """Starts an empty record of one DATA step's run.

        It tracks the calls, variables, padding, lengths and values the step
        leaves, and how many loop runs it may still make.

        Args:
            tables: rows of each table the tool knows, by lower-case name
            limited: whether an option may leave the step with fewer rows than
                are typed
        """
        self.tables = tables
        # an option may leave the step fewer rows than are typed
        self.limited = limited
        # the text each call runs, in the order it is run
        self.calls: list[str] = []
        # the macro variables the step leaves set
        self.variables: dict[str, str] = {}
        # whether SAS holds blanks before and after each of those values
        self.padded: dict[str, tuple[bool, bool]] = {}
        # the length of each variable as first mentioned; None is a number
        self.lengths: dict[str, int | None] = {}
        self.values: dict[str, str | int] = {}
        self.runs_left = MAX_LOOP

    def run(self, statements: list[str]) -> None:
        """Runs a DATA step over its rows, recording what it leaves.

        Args:
            statements: the text of each statement in the step, the first being
                its DATA head

        Raises:
            _Unsettled: when the step has a form that is not modelled
            _TooLong: when it would read more rows than the loop limit allows
        """
        if not _HEAD.match(statements[0]):
            raise _Unsettled
        body = [
            text
            for text in statements[1:]
            if not re.fullmatch(r"(?:run\s*)?;?", text, re.I)
        ]
        typed = None
        if body and (found := _ROWS.match(body[-1])):
            typed, body = found, body[:-1]
        if self.limited and (typed or any(map(_SET.match, body))):
            raise _Unsettled
        # rows are only read by the first statement the step runs
        read = _Rows()
        if typed:
            listed = body and _INPUT.match(body[0])
            if not listed:
                raise _Unsettled
            read, body = _read_rows(listed[1], typed), body[1:]
        elif body and (found := _SET.match(body[0])):
            read, body = self.tables.get(found[1].lower()), body[1:]
            if read is None:
                raise _Unsettled
        if len(read.rows) > MAX_LOOP:
            raise _TooLong
        for name in read.names:
            text = isinstance(next((r[name] for r in read.rows), None), str)
            self.lengths[name] = _LENGTH if text else None
        for number, row in enumerate(read.rows, 1):
            self.values = {"_n_": number, **row}
            self.execute(body)

    def execute(self, body: list[str]) -> None:
        """Runs the statements of a step body in order.

        Args:
            body: the statements of the body, in order

        Raises:
            _Unsettled: when a statement is not one the tool can run
        """
        at = 0
        while at < len(body):
            text = body[at]
            at += 1
            if found := _LOOP.match(text):
                end = _end_of(body, at)
                self.loop(found, body[at:end])
                at = end + 1
            elif found := _RUN.match(text):
                self.calls.append(str(self.value(found["argument"])[0]))
            elif found := _PUT.match(text):
                self.symput(found[2], strips=bool(found[1]))
            elif found := _ASSIGN.match(text):
                self.assign(found[1].lower(), *self.value(found[2]))
            else:
                raise _Unsettled

    def loop(self, found: re.Match, body: list[str]) -> None:
        """Runs a DO loop's body once per index value.

        Args:
            found: the match of the DO statement, giving the index name and its
                bounds and step
            body: the statements the loop repeats

        Raises:
            _Unsettled: when the loop never runs, which still fixes lengths and
                is not followed, or when the body changes the index
            _TooLong: when the loop would exceed the run limit
        """
        name = found[1].lower()
        first, last, step = (int(n or 1) for n in found.group(2, 3, 4))
        runs = (last - first) // step + 1 if step else 0
        # a loop that never runs still fixes lengths, which is not followed
        if runs < 1:
            raise _Unsettled
        if runs > self.runs_left:
            raise _TooLong
        for n in range(runs):
            self.runs_left -= 1
            if self.runs_left < 0:
                raise _TooLong
            self.assign(name, first + n * step, _NUMBER)
            self.execute(body)
            if self.values[name] != first + n * step:
                raise _Unsettled
        self.assign(name, first + runs * step, _NUMBER)

    def symput(self, arguments: str, *, strips: bool) -> None:
        """Records a SYMPUT call's macro variable and value.

        Args:
            arguments: the call's arguments as text: name, value, and an
                optional scope
            strips: whether the value's blanks are removed, as SYMPUTX does

        Raises:
            _Unsettled: when the name is not a plain identifier, the value is
                unsafe, or the scope is not local
        """
        parts = split_commas(arguments)
        name, value, *table = parts if len(parts) > 1 else [*parts, ""]
        name = str(self.value(name)[0]).strip().lower()
        held = _plain(self.value(value)[0])
        value = held.strip()
        if not re.fullmatch(r"[a-z_]\w*", name) or _UNSAFE.search(value):
            raise _Unsettled
        if table and table[0].strip("'\" ").lower() != "l":
            raise _Unsettled
        self.variables[name] = value
        if strips:
            self.padded.pop(name, None)
        else:
            self.padded[name] = (held != held.lstrip(), held != held.rstrip())

    def value(self, expression: str) -> tuple[str | int, int | None]:
        """Works out an expression with the step's current values.

        Args:
            expression: the SAS expression text

        Returns:
            the value, and the length SAS gives it where known.
        """
        return _value(expression, self.values)

    def assign(self, name: str, value: str | int, length: int | None) -> None:
        """Sets a step variable, keeping its length fixed.

        Args:
            name: the variable name
            value: the new value, text or number
            length: the fixed length for text, or None for a number

        Raises:
            _Unsettled: when the value's type or length does not fit the
                variable's fixed length, or a new text value has no length
        """
        text = isinstance(value, str)
        if name not in self.lengths:
            if text and length is None:
                raise _Unsettled
            self.lengths[name] = length if text else None
        fixed = self.lengths[name]
        if text != (fixed is not None):
            raise _Unsettled
        if text:
            # SAS would cut it, which is not modelled
            if len(value.rstrip()) > fixed:
                raise _Unsettled
            value = value[:fixed].ljust(fixed)
        self.values[name] = value


def _end_of(body: list[str], at: int) -> int:
    """Finds the END statement that closes a DO block.

    Args:
        body: the statements of the enclosing code
        at: the position to search from, just past the DO statement

    Returns:
        the index of the END statement that closes the block.

    Raises:
        _Unsettled: when no END statement closes the block
    """
    depth = 1
    for n in range(at, len(body)):
        if re.match(r"do\b", body[n], re.I):
            depth += 1
        elif re.match(r"end\s*;?$", body[n], re.I):
            depth -= 1
            if not depth:
                return n
    raise _Unsettled


def _value(
    expression: str, values: dict | None
) -> tuple[str | int, int | None]:
    """Works out what an expression gives and its length.

    With no values, every part that is not written in it is a hole.

    Args:
        expression: the SAS expression text
        values: known macro variable values, or None to treat unwritten parts
            as holes

    Returns:
        the value, and the length SAS gives it where the code shows that.

    Raises:
        _Unsettled: when the expression cannot be worked out with certainty
    """
    tokens = [
        (m.lastgroup, m[m.lastgroup])
        for m in _TOKEN.finditer(expression.rstrip())
    ]
    found = _Expression(tokens, values)
    value = found.joined()
    if found.tokens:
        raise _Unsettled
    return value


def _of_data(expression: str) -> str:
    """Gives the text of an expression, or a hole if unknown.

    Args:
        expression: the SAS expression text

    Returns:
        its value as text, or the hole marker when it cannot be worked out.
    """
    try:
        return str(_value(expression, None)[0])
    except _Unsettled:
        return _HOLE


class _Expression:
    """Reads one SAS expression into its value.

    It takes the expression's tokens one at a time, against the macro values it
    may use, and stops when it meets something not modelled.
    """

    def __init__(self, tokens: list, values: dict | None) -> None:
        """Holds the tokens still to read, and the known values.

        Args:
            tokens: the (kind, text) pairs still to read
            values: known macro values, or None so that unwritten parts are
                holes
        """
        self.tokens = tokens
        self.values = values

    def take(self) -> tuple[str, str]:
        """Removes and returns the next token to read.

        Returns:
            the next (kind, text) pair.

        Raises:
            _Unsettled: when no tokens are left
        """
        if not self.tokens:
            raise _Unsettled
        return self.tokens.pop(0)

    def next_is(self, mark: str) -> bool:
        """Tells whether the next token is the given mark.

        Args:
            mark: the token text to look for

        Returns:
            True when a token is left and its text equals the mark, otherwise
            False.
        """
        return bool(self.tokens) and self.tokens[0][1] == mark

    def joined(self) -> tuple[str | int, int | None]:
        """Joins terms with the SAS concatenation operator.

        Each join adds the next term to the value and tracks the combined
        length. The value is refused once it grows past the limit.

        Returns:
            the joined value, and its length, or None when the length is not
            known.

        Raises:
            _Unsettled: when the joined value is longer than the limit.
        """
        value, length = self.term()
        while self.tokens and self.tokens[0][0] == "join":
            self.take()
            after, more = self.term()
            value = _plain(value) + _plain(after)
            length = None if None in (length, more) else length + more
            if len(value) > _LONGEST:
                raise _Unsettled
        return value, length

    def term(self) -> tuple[str | int, int | None]:
        """Reads one term and works out its value and length.

        A term is a quoted text, a number, or a name. A name is looked up in
        the known values, and a function call is worked out by the call reader.
        Anything the tool cannot settle with certainty is refused.

        Returns:
            the value, which is text or an integer, and its length, or None
            when the length is not known.

        Raises:
            _Unsettled: when the term is not text, a number or a name, a name
                has no known value, or quoted text is run when the step
                compiles.
        """
        kind, text = self.take()
        if kind == "text":
            quote = text[0]
            inner = text[1:-1].replace(quote * 2, quote)
            # run as the step compiles, not when the call is
            if quote == '"' and _runs_at_compile(inner):
                raise _Unsettled
            inner = inner or " "
            # a reference is filled in as the step compiles
            unsaid = quote == '"' and "&" in inner
            return inner, None if unsaid else len(inner)
        if kind == "number":
            return int(text), _NUMBER
        if kind != "name":
            raise _Unsettled
        if self.next_is("("):
            return self.call(text.lower())
        if self.values is None:
            return _HOLE, None
        value = self.values.get(text.lower())
        if value is None:
            raise _Unsettled
        return value, len(value) if isinstance(value, str) else _NUMBER

    def call(self, name: str) -> tuple[str | int, int | None]:
        """Works out a known SAS string or put function call.

        Only the functions cats, cat, catx, strip, trim and put are worked out.
        Any other function is skipped as unread, since its result cannot be
        known.

        Args:
            name: the function name, lower-cased

        Returns:
            the value and its length, where put's result comes from its own
            reader.

        Raises:
            _Unsettled: when the arguments are missing, of the wrong count or
                type, or the result is too long.
        """
        self.take()
        if name not in {"cats", "cat", "catx", "strip", "trim", "put"}:
            return self.unread()
        args, shape = [], ""
        while not self.next_is(")"):
            if self.tokens and self.tokens[0][0] == "format":
                shape = self.take()[1]
            else:
                args.append(self.joined())
            if self.next_is(","):
                self.take()
        self.take()
        if not args or bool(shape) != (name == "put"):
            raise _Unsettled
        if name == "put":
            if len(args) != 1:
                raise _Unsettled
            return _put(args[0][0], shape)
        texts = [str(value) for value, _ in args]
        if name in ("strip", "trim"):
            value, length = args[0]
            if len(args) != 1 or not isinstance(value, str):
                raise _Unsettled
            cut = value.strip() if name == "strip" else value.rstrip() or " "
            return cut, length
        if name == "cat":
            out = "".join(texts)
        elif name == "cats":
            out = "".join(t.strip() for t in texts)
        else:
            out = texts[0].join(t.strip() for t in texts[1:] if t.strip())
        if len(out) > _CAT:
            raise _Unsettled
        return out, _CAT

    def unread(self) -> tuple[str, None]:
        """Skips an unknown function call, leaving a hole.

        The call's tokens are read past without being worked out, and a hole
        marks the unknown value. This is only allowed when no values are known,
        since the call might change them.

        Returns:
            a hole marker and no length, once the call's tokens are skipped.

        Raises:
            _Unsettled: when values are known, since the unknown call could
                change them.
        """
        if self.values is not None:
            raise _Unsettled
        depth = 1
        while depth:
            mark = self.take()[1]
            depth += {"(": 1, ")": -1}.get(mark, 0)
        return _HOLE, None


def _joined(
    name: str,
    sides: tuple[bool, bool],
    source: str,
    end: int,
    macros: list[tuple[int, int]],
) -> list[tuple[int, int]]:
    """Finds uses of a padded variable that need a stand-in.

    Where `&name` puts other text against a blank that the value holds, the
    text does not read as the value alone and can name nothing, so it is not
    known. Each use is judged by itself: after the step that gives the value,
    up to the next that gives another, or in a macro.

    Args:
        name: the macro variable whose value holds blanks
        sides: whether the value holds blanks before and after it
        source: the SAS source text
        end: where the step that gives the value ends
        macros: spans of the macro definitions in the source

    Returns:
        the spans of uses that the value cannot settle, to be replaced.
    """
    shown = blank_comments(source, statement_start=True)
    again = re.compile(
        rf"%let\s+{name}\s*=|\bsymputx?\s*\(\s*['\"]{name}['\"]", re.I
    )
    found = again.search(shown, end)
    stop = found.start() if found else len(source)
    return [
        span
        for span in _uses(shown, name, sides)
        if end <= span[0] < stop or any(a <= span[0] < b for a, b in macros)
    ]


def _uses(
    text: str, name: str, sides: tuple[bool, bool]
) -> list[tuple[int, int]]:
    """Finds references to a padded name that join text.

    Args:
        text: the code to search
        name: the macro variable whose value holds blanks
        sides: whether the value holds blanks before and after it

    Returns:
        the spans of references to name that join text to a padded side, direct
        or by way of a variable that holds the name.
    """
    held = re.findall(rf"%let\s+(\w+)\s*=\s*{name}\s*;", text, re.I)
    refs = "|".join([rf"&+{name}", *(rf"&{{2,}}{h}" for h in held)])
    quoted = [m.span() for m in _QUOTED.finditer(text)]
    out = []
    for found in re.finditer(rf"(?:{refs})(?!\w)\.?", text, re.I):
        lo, hi = found.span()
        inside = next((a for a, b in quoted if a < lo < b), None)
        # nothing resolves in single quotes, but what a call writes out
        if inside is not None and text[inside] == "'":
            if not _CALL.search(text[text.rfind(";", 0, inside) + 1 : inside]):
                continue
        before, after = sides
        while (call := _STRIPPED.search(text, 0, lo)) and (
            close := re.compile(
                r"\s*\)" if call[1] else r"\s*(?:,[^()]*)?\)\s*(?:,[^()]*)?\)"
            ).match(text, hi)
        ):
            left, right = _STRIPS[(call[1] or call[2]).lower()]
            before, after = before and not left, after and not right
            lo, hi = call.start(), close.end()
        # in quotes, the parts of a path join as well
        path = "/\\-" if inside is not None else ""
        first, last = text[:lo][-1:], text[hi:][:1]
        if (
            before and first and (first in f"_.&{path}" or first.isalnum())
        ) or (after and last and (last in f"_.&%{path}" or last.isalnum())):
            out.append(found.span())
    return out


def _doubted(text: str, name: str, sides: tuple[bool, bool]) -> str:
    """Replaces joined uses of a padded name with a stand-in.

    Args:
        text: code a step writes out
        name: the macro variable whose value holds blanks
        sides: whether the value holds blanks before and after it

    Returns:
        the text with each joined use not known, replaced by the stand-in.
    """
    for lo, hi in reversed(_uses(text, name, sides)):
        text = text[:lo] + _STAND_IN + text[hi:]
    return text


def _plain(value: str | int) -> str:
    """Gives a value as text to sit beside a concatenation.

    Args:
        value: the text or number to join

    Returns:
        the text, with a number written as SAS writes it with BEST12.
    """
    return value if isinstance(value, str) else str(value).rjust(_NUMBER)


def _put(value: str | int, shape: str) -> tuple[str, int | None]:
    """Formats a number as PUT would with a width format.

    Args:
        value: the value to format, text or number
        shape: the format, such as best8. or z5.

    Returns:
        the text written, and its width, or None where the value is a hole.

    Raises:
        _Unsettled: when the value is not a number, the format is not
            understood, or the value does not fit the width
    """
    if value == _HOLE:
        return _HOLE, None
    found = re.fullmatch(r"(best|z)?(\d*)\.", shape, re.I)
    if not isinstance(value, int) or not found:
        raise _Unsettled
    kind, width = (found[1] or "").lower(), int(found[2] or _NUMBER)
    if len(str(value)) > width:
        raise _Unsettled
    text = str(value).zfill(width) if kind == "z" else str(value).rjust(width)
    return text, width
