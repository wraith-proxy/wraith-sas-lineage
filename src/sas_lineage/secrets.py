"""Passwords are blanked: all writes and prints pass through `blank`.

It covers `sas-dbt` and `sas-parse`, so no file has to remember to.
"""

import re
from collections.abc import Callable, Hashable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from typing import Any, NamedTuple

BLANK = "XXXX"

WORD_IN_NAME = r"(?:password|passwd|pwd|pswd|passphrase)"
LONG = rf"\w*{WORD_IN_NAME}\w*"
PREFIX = (
    r"\w+_|email|ftp|smtp|proxy|web|meta|db|ora|syb|ldap|odbc|sql|sysacc|sys"
    r"|user|usr|app|admin|new|old"
)
SHORT = rf"(?:{PREFIX})?(?:pw|pass)\d*"
NAME = rf"(?:{LONG}|{SHORT})"

SECRET_NAME = re.compile(
    rf"{NAME}|\w*(?:secret|token|key|credential)\w*", re.IGNORECASE
)

PASSWORD_NAME = re.compile(NAME, re.IGNORECASE)

VALUE = (
    r"(?P<nest>(?P<q>['\"])(?P=q)(?=[^\s;'\"])(?:(?!(?P=q))[^\n])+)"
    r"|'(?:[^']|'')*'?"
    r'|"(?:[^"]|"")*"?'
    r"|\{[^}\n]*\}"
    r"|%\w+\([^)\n]*\)"
    r"|[^\s;'\"(){},]+"
)
LONG_VALUE = VALUE.removesuffix(r"|[^\s;'\"(){},]+") + r"|[^\s;'\"]+"

MACRO_LET = re.compile(
    rf"(%let\s+{NAME}\s*=\s*)[^;\n]*",
    re.IGNORECASE,
)
SHORT_WRITTEN = re.compile(VALUE, re.IGNORECASE)
WRITTEN = re.compile(LONG_VALUE, re.IGNORECASE)
ENCODED = re.compile(r"\{sas\w*\}[^\s'\";,)]*", re.IGNORECASE)
# A password word: any name `PASSWORD_NAME` takes, and the two keywords.
WORD_AT = re.compile(
    rf"(?<!\w)(identified\s+by(?!\w)|pwencode(?!\w)|{LONG}|{SHORT}(?!\w))",
    re.IGNORECASE,
)
URL = re.compile(r"\b[A-Za-z][\w+.-]*://[^\s:/@'\"]+:(?=([^\s@/'\"]+)@)")
# Bounded, or many unclosed ones take quadratic time.
COMMENT = r"/\*(?:[^*]|\*(?!/)){0,500}\*/"
GAP = rf"(?:\s|{COMMENT})*"
# A quote right after a word closes it, when more than the value follows.
CLOSE = r"(?:(?<=\w)\\?['\"](?=\s*[:=]|\s+['\"&%]))"
# What makes the next thing a written password.
SIGNED = re.compile(rf"({CLOSE})?{GAP}(=>|=|:(?!:))?{GAP}")
ENCODES = re.compile(rf"{GAP}(?:\(|in\s*=){GAP}", re.IGNORECASE)
# All that may stand before a password a macro reference holds.
BETWEEN = re.compile(
    rf"{CLOSE}?(?:\s|{COMMENT}|in\s*=|\{{sas\d*\}}|=>|[=:({{\\-])*",
    re.IGNORECASE,
)
QUERY_BEFORE = re.compile(r"\?(?:[^\s&?]*&)+$")
FLAG_BEFORE = re.compile(r"(?<![\w-])--?$")
MAX_ARGUMENT = 1000


class Place(NamedTuple):
    """Where a password stands in a text."""

    start: int
    end: int
    word: str
    sign: str | None
    # Written beside a name, not after a flag or keyword or in an address.
    named: bool
    # Written so that it is a password, not a word that happens to follow.
    stated: bool
    # The thing there, if it is or holds a macro reference or function.
    reference: str | None


def places(text: str) -> Iterator[Place]:
    """Yields each password place in text.

    Covers literal values and macro references alike. A name may also stand
    inside quoted text.

    Args:
        text: The text to search for password places.

    Yields:
        Each Place where a password stands in the text.
    """
    for found in URL.finditer(text):
        value = found.group(1)
        reference = value if "&" in value or "%" in value else None
        start, end = found.span(1)
        yield Place(start, end, "pw", None, False, True, reference)
    done = 0
    for found in WORD_AT.finditer(text):
        # A word inside a password is part of it.
        if found.start() >= done and (place := _place(text, found)):
            done = place.end if place.stated else done
            yield place


def _place(text: str, found: re.Match) -> Place | None:
    """Makes the password Place at a matched name, if any.

    Args:
        text: The full text the match was found in.
        found: The regex match of a password-like word in text.

    Returns:
        The Place for the word, or None when it holds no password.
    """
    at, after = found.span()
    word = found.group().lower()
    query = False
    if text[at - 1 : at] == "&":
        # `&pwd` is a reference, but for the field of a web address.
        query = QUERY_BEFORE.search(text[max(0, at - 200) : at]) is not None
        if not query:
            return None
    keyword = word.startswith(("identified", "pwencode"))
    flag = FLAG_BEFORE.search(text[max(0, at - 3) : at]) is not None
    signed = SIGNED.match(text, after)
    closed, sign = signed.group(1, 2)
    if word == "pwencode" and (encodes := ENCODES.match(text, after)):
        start, stated = encodes.end(), True
    else:
        start = signed.end()
        stated = (word.startswith("identified")) or (
            flag and text[after : after + 1].isspace()
        )
        if sign == ":":
            stated |= bool(closed) or re.fullmatch(LONG, word) is not None
        elif sign:
            stated = True
    short = keyword or query or bool(closed and sign == ":")
    value = (SHORT_WRITTEN if short else WRITTEN).match(text, start)
    stated = stated and value is not None
    begin = BETWEEN.match(text, after).end()
    written = text[begin : begin + MAX_ARGUMENT]
    if written[:2] in ('""', "''") and written[2:3].strip(" ;"):
        written = written[2:]
    thing = _written_at(written)
    reference = thing if "&" in thing or "%" in thing else None
    if not stated and not reference:
        return None
    start, end = _inside(value) if stated else (start, start)
    named = not (keyword or flag or query)
    return Place(start, end, word, sign, named, stated, reference)


def _inside(value: re.Match) -> tuple[int, int]:
    """Finds the part of a written value that holds the secret.

    The part of a written value to blank: quotes round it stay. A value that
    opens with a doubled quote is a quoted value inside a string.

    Args:
        value: The match of a written value to be blanked.

    Returns:
        The start and end of the part to blank.
    """
    start, end = value.span()
    text = value.group()
    if value.groupdict().get("nest"):
        return start + 2, end
    if text[0] in "'\"":
        closed = len(text) > 1 and text.endswith(text[0])
        return start + 1, end - closed
    return start, end


def secret_name(name: str) -> bool:
    """Tells whether a variable name suggests a password.

    Args:
        name: The variable name to check.

    Returns:
        True when the name holds a password or the like.
    """
    return SECRET_NAME.fullmatch(name) is not None


def blank(text: str) -> str:
    """Hides every password value in text as XXXX.

    Quotes round a value stay, so a blanked string is still a string.

    Args:
        text: The text that may hold password values.

    Returns:
        The text with each password value replaced by XXXX.
    """
    text = ENCODED.sub(BLANK, text)
    text = MACRO_LET.sub(rf"\g<1>{BLANK}", text)
    return _covered(text, [(p.start, p.end) for p in places(text) if p.stated])


WORD = re.compile(r"\w*")
SAS_NAME = re.compile(r"[A-Za-z_]\w*")
NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


def blank_all(value: Any) -> Any:  # noqa: ANN401 -- any JSON value
    """Hides passwords in every text of a JSON-like value.

    Repeated texts are blanked once, since a document repeats them across hops.
    Single-word texts are passed through, as no password pattern matches them.

    Args:
        value: The JSON-like value, with nested dicts and lists.

    Returns:
        A copy of the value with every text blanked.
    """
    # A document says the same texts over and over, in hop after hop.
    said: dict[str, str] = {}

    def walk(value: Any) -> Any:  # noqa: ANN401 -- any JSON value
        """Blanks every string in a nested value, reusing repeats.

        Most texts are one word (an id, a name), which no pattern matches:
        skipping them saves over half the time.

        Args:
            value: The value to blank; strings, dicts and lists are walked.

        Returns:
            The value with each string blanked.
        """
        if isinstance(value, str):
            # Most texts are one word (an id, a name), which no pattern
            # matches: skipping them saves over half the time.
            if WORD.fullmatch(value):
                return value
            if value not in said:
                said[value] = blank(value)
            return said[value]
        if isinstance(value, dict):
            return {k: walk(v) for k, v in value.items()}
        if isinstance(value, list):
            return [walk(v) for v in value]
        return value

    return walk(value)


# Shorter values ('Y', '2') are too common in code to be blanked by value.
MIN_KNOWN = 4
# A name to learn a value from ends in the password word: what
# `password_status` holds is no password.
ENDING = rf"\w*{WORD_IN_NAME}\d*"
QUOTED = r"'(?:[^'\n]|'')*'|\"(?:[^\"\n]|\"\")*\""
# In a statement that connects, the short names and bare values count too.
# An unclosed comment runs to the end, or many of them take quadratic time.
CONNECTING = re.compile(
    r"(?:\A|;|\*/)\s*(?:libname|filename|connect|signon|rsubmit)\b"
    rf"(?:{QUOTED}|/\*.*?(?:\*/|\Z)|[^;'\"])*",
    re.IGNORECASE | re.DOTALL,
)
BARE = re.compile(rf"{QUOTED}|[^\s;'\"(){{}},]+")
# The word a password is learned by: what `password_status` holds is none.
LEARNED = re.compile(
    rf"{ENDING}|{SHORT}|identified\s+by|pwencode", re.IGNORECASE
)
QUOTES = "'\""
# A word, or the opening of a macro function or call.
PART = re.compile(r"""%\w+\s*\(|(?:[^\s;'"(){},%]|%(?!\w+\s*\())+""")
ANY_LET = re.compile(
    rf"%let\s+(\w+)\s*=[ \t]*({QUOTED}|[^;\n]*)", re.IGNORECASE
)
REFERENCE = re.compile(r"&+(\w+)\.?")
# `&&stem&i` is one of the variables that start with `stem`; `&&&name` is
# the variable that `name` names.
INDIRECT = re.compile(r"(?<!&)&&(?!&)(\w+?)\.?(?:&+\w+\.?)+")
THROUGH = re.compile(r"&&&+(\w+)")
MACRO_BOUND = re.compile(r"%macro\s+(\w+)|%mend\b", re.IGNORECASE)
# A variable is also reached by its name alone.
BY_NAME = re.compile(r"%(?:superq|symget)\s*\(\s*(\w+)", re.IGNORECASE)
# What stands round the text in a macro value.
SYNTAX = re.compile(r"%?\w+\s*\(|%\w+|&+\w+\.?|[(),]")
# A macro statement or call, where a value stands without quotes.
MACRO_CODE = re.compile(r"%(?:let\b|\w+\s*\()[^;\n]*", re.IGNORECASE)


LET = re.compile(
    rf"%let\s+({NAME})\s*=[ \t]*({QUOTED}|[^;\n]*)", re.IGNORECASE
)
# A macro argument list is read by hand, as its values hold brackets. A
# string ends with its line, so that a lone quote cannot hide what follows.
STRING = r"'[^'\n]*'|\"[^\"\n]*\""
COMMENTED = re.compile(rf"({STRING})|/\*.*?(?:\*/|\Z)", re.DOTALL)
# `%name(` or `%macro name(`.
CALL = r"%(?:macro\s+)?(\w+)\s*\("
MACRO_CALL = re.compile(CALL, re.IGNORECASE)
ARGUMENT_TOKEN = re.compile(rf"{STRING}|%['\"()]|{CALL}|[(),;]", re.IGNORECASE)
NAMED = re.compile(r"\s*(\w+)\s*=\s*")
# `%str(x)` and the like hold x as it is, semicolons too.
QUOTING = {"str", "nrstr", "quote", "nrquote", "bquote", "nrbquote"}
MASKED = re.compile(
    rf"%(?:{'|'.join(QUOTING)})\((.*)\)", re.IGNORECASE | re.DOTALL
)
# `%if(pass=FAIL)` compares, and states nothing.
COMPARING = {"if", "eval", "sysevalf", "while", "until"}


class Argument(NamedTuple):
    """An argument of a macro call, or a parameter of a definition."""

    defining: bool
    macro: str
    place: int
    name: str | None
    value: str


def _scan(code: str) -> Iterator[Argument]:
    """Yields each argument of each macro call and definition.

    Args:
        code: The SAS code to scan.

    Yields:
        Each Argument of each macro call and definition.
    """
    code = COMMENTED.sub(lambda m: m.group(1) or " ", code)
    pos = 0
    while call := MACRO_CALL.search(code, pos):
        # The open brackets: the macro's name, or None for a bare one, where
        # its current argument starts, and that argument's place.
        frames = [_frame(call, call.group(1))]
        quoting = int(frames[0][1] in QUOTING)
        pos = len(code)
        for token in ARGUMENT_TOKEN.finditer(code, call.end()):
            text = token.group()
            if token.group(1) or text == "(":
                frame = _frame(token, token.group(1))
                quoting += frame[1] in QUOTING
                frames.append(frame)
            elif text in (",", ")"):
                defining, name, start, place = frames.pop()
                # A quoting function has no named arguments.
                if name and name not in COMPARING | QUOTING:
                    yield from _argument(
                        code, (start, token.start()), defining, name, place
                    )
                if text == ",":
                    frames.append((defining, name, token.end(), place + 1))
                    continue
                quoting -= name in QUOTING
                if not frames:
                    pos = token.end()
                    break
            elif text == ";" and not quoting:
                # The call was never closed: it ends with its statement.
                pos = token.end()
                break
            elif text[0] == '"' and "%" in text:
                yield from _scan(text[1:-1])


def _frame(token: re.Match, name: str | None) -> tuple:
    """Builds the open-bracket record for a macro call.

    Args:
        token: The match that opens the call or definition.
        name: The macro's name, or None for a bare one.

    Returns:
        A tuple of whether it defines a macro, its lower-case name, where its
        argument starts, and place 0.
    """
    defining = token.group().lower().startswith("%macro")
    return defining, name and name.lower(), token.end(), 0


def _argument(
    code: str,
    span: tuple[int, int],
    defining: bool,
    macro: str,
    place: int,
) -> Iterator[Argument]:
    """Yields the argument in a span, if it is short enough.

    No password is this long, and nested calls would copy their whole length at
    each level.

    Args:
        code: The SAS code the span is read from.
        span: The start and end of the argument in code.
        defining: Whether the enclosing call is a macro definition.
        macro: The lower-case name of the macro.
        place: The argument's position in the macro's parameter list.

    Yields:
        The Argument, with its name when it is named.
    """
    start, end = span
    # No password is this long, and nested calls would copy their whole
    # length at each level.
    if end - start > MAX_ARGUMENT:
        return
    named = NAMED.match(code, start, end)
    name = named.group(1) if named else None
    value = code[named.end() if named else start : end]
    yield Argument(defining, macro, place, name, value)


def _arguments(code: str) -> Iterator[str]:
    """Yields values of password-named macro arguments.

    Covers the arguments of macro calls and the defaults of macro definitions.

    Args:
        code: The SAS code to scan.

    Yields:
        The value of each password-named argument or default.
    """
    for argument in _scan(code):
        if argument.name and PASSWORD_NAME.fullmatch(argument.name):
            yield argument.value


def _bound(found: list[Argument]) -> Iterator[tuple[str, str, str]]:
    """Pairs each macro argument with its parameter name.

    Args:
        found: The arguments found by the scan, from calls and definitions.

    Yields:
        Each (macro, parameter, value) triple, with the parameter in upper
        case.
    """
    parameters: dict[tuple[str, int], str] = {}
    for a in found:
        if a.defining:
            parameters[a.macro, a.place] = a.name or a.value.strip()
    for a in found:
        if a.name:
            yield a.macro, a.name.upper(), a.value
        elif not a.defining and (a.macro, a.place) in parameters:
            yield a.macro, parameters[a.macro, a.place].upper(), a.value


def _bodies(code: str) -> list[tuple[int, int, str]]:
    """Finds where each macro definition starts and ends.

    Args:
        code: The SAS code to scan.

    Returns:
        A list of (start, end, name) for each definition, inner ones first.
    """
    found, open_ = [], []
    for m in MACRO_BOUND.finditer(code):
        if m.group(1):
            open_.append((m.start(), m.group(1).lower()))
        elif open_:
            start, name = open_.pop()
            found.append((start, m.end(), name))
    return found + [(start, len(code), name) for start, name in open_]


def closing(text: str, start: int) -> int:
    """Finds where a bracket opened before start closes.

    Args:
        text: The text holding the bracket.
        start: The position just after the opening bracket.

    Returns:
        The index of the matching closing bracket, or the text length if none.
    """
    depth = 1
    for i in range(start, len(text)):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        if not depth:
            return i
    return len(text)


def _written_at(text: str) -> str:
    """Gets the value a written text opens with.

    A quoted text gives its quoted part. Otherwise macro functions are kept
    whole.

    Args:
        text: The written text to read from its start.

    Returns:
        The leading value of the text, or an empty string when a quoted text
        does not match its pattern.
    """
    if text[:1] and text[0] in QUOTES:
        found = re.match(QUOTED, text)
        return found.group() if found else ""
    end = 0
    while part := PART.match(text, end):
        end = part.end()
        if part.group().endswith("("):
            end = closing(text, end) + 1
    return text[:end]


def _plain(value: str) -> str:
    """Strips macro quoting and quotes from a macro value.

    Args:
        value: The macro value to clean.

    Returns:
        The value, without masking and surrounding quotes.
    """
    value = value.strip()
    if masked := MASKED.fullmatch(value):
        value = masked.group(1).strip()
    if len(value) > 1 and value[0] in "'\"" and value.endswith(value[0]):
        return _unquoted(value)
    return value


def _quoted(
    text: str, spans: Iterable[tuple[int, int]]
) -> Iterator[tuple[int, int]]:
    """Yields spans that may sit inside a quoted string.

    Which quote opens which cannot be told (comments, prose), so a quote of one
    kind on both sides is enough. A text cut out of a string shows one side
    only: there a quote next to the value, or one with no partner, is enough.

    Args:
        text: The text the spans are read from.
        spans: The start and end of each candidate value in text.

    Yields:
        Each span that may be inside a quoted string.
    """
    if any(text.count(quote) % 2 for quote in QUOTES):
        yield from spans
        return
    # The first and last of each kind: the text is read once, not per span.
    outer = [(text.find(q), text.rfind(q)) for q in QUOTES if q in text]
    for start, end in spans:
        beside = text[start - 1 : start], text[end : end + 1]
        if any(quote in beside for quote in QUOTES) or any(
            first < start and last >= end for first, last in outer
        ):
            yield start, end


def _covered(text: str, spans: Iterable[tuple[int, int]]) -> str:
    """Replaces each span of text, merged, with XXXX.

    Overlapping spans are blanked as one run.

    Args:
        text: The text to blank.
        spans: The start and end of each span to blank.

    Returns:
        The text with each span and overlapping run replaced by XXXX.
    """
    merged: list[list[int]] = []
    for start, end in sorted(spans):
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    parts, done = [], 0
    for start, end in merged:
        parts += [text[done:start], BLANK]
        done = end
    return "".join(parts) + text[done:]


def _pattern(value: str) -> re.Pattern[str]:
    """Compiles a case-insensitive match for a known value.

    A number does not match inside a longer number.

    Args:
        value: The known value to match.

    Returns:
        A compiled pattern that matches the value in either case.
    """
    found = re.escape(value)
    if value.isdigit():
        found = rf"(?<!\d){found}(?!\d)"
    return re.compile(found, re.IGNORECASE)


def _inner(bodies: list[tuple[int, int, str]], at: int) -> str | None:
    """Names the innermost macro whose definition holds a position.

    Args:
        bodies: The definitions from _bodies, inner ones first.
        at: The position to look up.

    Returns:
        The name of the innermost containing macro, or None.
    """
    return next((name for a, b, name in bodies if a <= at < b), None)


class _Variables:
    """Describes what each `texts` macro variable holds, and its scope.

    A parameter holds what its own macro is given. A scope is that macro's
    name, or None.
    """

    def __init__(
        self, texts: list[str], macros: list[tuple[str, str]]
    ) -> None:
        # name -> the (value, scope it is written in) it is given
        """Reads the macro variables and parameters the texts give.

        Args:
            texts: The SAS texts to scan.
            macros: Pairs of macro name and value given from outside the texts.
        """
        self.shared: dict[str, dict[tuple[str, str | None], None]] = {}
        self.local: dict[tuple[str, str], dict[tuple, None]] = {}
        self.parameters: set[tuple[str, str]] = set()
        arguments = []
        for name, value in macros:
            self._give(self.shared, name.upper(), value, None)
        for text in texts:
            bodies = _bodies(text)
            for m in ANY_LET.finditer(text):
                scope = _inner(bodies, m.start())
                self._give(self.shared, m[1].upper(), m[2], scope)
            arguments += _scan(text)
        self.parameters = {
            (a.macro, (a.name or a.value.strip()).upper())
            for a in arguments
            if a.defining
        }
        for macro, name, value in _bound(arguments):
            self._give(self.local, (macro, name), value, None)

    @staticmethod
    def _give(
        into: dict, key: Hashable, value: str, scope: str | None
    ) -> None:
        """Records a value that a name is given in a scope.

        Args:
            into: The mapping to add the value to.
            key: The name or macro-parameter key.
            value: The value written, stored plain.
            scope: The scope the value is written in, or None for global.
        """
        into.setdefault(key, {})[_plain(value), scope] = None

    def values(self, name: str, scope: str | None) -> list[tuple]:
        """The values a name can hold in a scope.

        Args:
            name: The variable name, in upper case.
            scope: The scope the name is read in, or None.

        Returns:
            Pairs of value and the scope it was written in.
        """
        if (scope, name) in self.parameters:
            found = self.local.get((scope, name))
            return list(found or self.shared.get(name, ()))
        if name in self.shared:
            return list(self.shared[name])
        # A parameter of a macro that calls this one.
        return [
            v
            for (_, n), found in self.local.items()
            if n == name
            for v in found
        ]

    def starting(self, stem: str) -> set[str]:
        """Names of variables that begin with a stem.

        Args:
            stem: The start of the names to find, in upper case.

        Returns:
            The known names beginning with `stem`.
        """
        names = [*self.shared, *(name for _, name in self.local)]
        return {n for n in names if n.startswith(stem)}

    def named(self, value: str, scope: str | None) -> set[str]:
        """The variables a value can read.

        The variables `value` can read.

        Args:
            value: The text that may read variables.
            scope: The scope the text is in, or None.

        Returns:
            The upper-case names the value can read, found by reference,
            indirection or pointer.
        """
        names = set()
        for stem in INDIRECT.findall(value):
            names |= self.starting(stem.upper())
        value = INDIRECT.sub(" ", value)
        for pointer in THROUGH.findall(value):
            names |= {
                v.upper() for v, _ in self.values(pointer.upper(), scope)
            }
        found = REFERENCE.findall(value) + BY_NAME.findall(value)
        return names | {n.upper() for n in found}


# `pass = &col;` by itself sets a column called PASS.
ASSIGNED = re.compile(
    rf"(?:\A|;|\bthen\b|\belse\b)\s*(?:{SHORT})\s*=\s*"
    r"(?=&(\w+)\.?\s*;)",
    re.IGNORECASE,
)


def _column_names(texts: list[str]) -> set[tuple[int, int]]:
    """Finds short names that only ever hold bare column names.

    A short name is assigned a variable that only ever holds a bare name, a
    column, since a password would need quotes.

    Args:
        texts: The texts to scan for assignments.

    Returns:
        The (text index, end) position of each such assignment.
    """
    lets: dict[str, list[str]] = {}
    for text in texts:
        for m in ANY_LET.finditer(text):
            lets.setdefault(m[1].upper(), []).append(m[2].strip())
    return {
        (i, found.end())
        for i, text in enumerate(texts)
        for found in ASSIGNED.finditer(text)
        if (values := lets.get(found[1].upper()))
        and all(SAS_NAME.fullmatch(v) for v in values)
    }


def _held(texts: list[str], macros: list[tuple[str, str]]) -> set[str]:
    """Passwords held by macro-language text and its variables.

    What stands where a password is written by way of the macro language, and
    all that a variable or macro parameter used there can hold.

    Args:
        texts: The SAS texts to read; comments are ignored.
        macros: Pairs of macro name and value given from outside the texts.

    Returns:
        The password values the texts and macros can state.
    """
    texts = [COMMENTED.sub(lambda m: m.group(1) or " ", t) for t in texts]
    variables = _Variables(texts, macros)
    todo = []
    columns = _column_names(texts)
    for i, text in enumerate(texts):
        bodies = _bodies(text)
        for m in ANY_LET.finditer(text):
            if PASSWORD_NAME.fullmatch(m[1]):
                todo.append((_plain(m[2]), _inner(bodies, m.start())))
        for place in places(text):
            if (i, place.start) in columns:
                continue
            if place.reference and LEARNED.fullmatch(place.word):
                scope = _inner(bodies, place.start)
                todo.append((_plain(place.reference), scope))
    seen: set[tuple[str, str | None]] = set()
    found: set[str] = set()
    while todo:
        value, scope = todo.pop()
        # A value written out is learned by the other rules, or not at all.
        if "&" not in value and "%" not in value:
            found.add(value)
            continue
        for name in variables.named(value, scope):
            if (name, scope) not in seen:
                seen.add((name, scope))
                todo += variables.values(name, scope)

        def latest(reference: re.Match) -> str:
            """Returns the latest value of a referenced macro variable.

            Looks up the upper-cased name from the reference within the given
            scope.

            Args:
                reference: The regex match whose group 1 names the macro
                    variable.

            Returns:
                The latest value of the variable in scope, or the whole
                reference text when it is unset.
            """
            values = variables.values(reference[1].upper(), scope)
            return values[-1][0] if values else reference[0]

        found.add(REFERENCE.sub(latest, value))
        found.update(piece.strip(" '\"") for piece in SYNTAX.split(value))
    return found


def _stated(code: str) -> Iterator[tuple[str, str]]:
    """Yields passwords written beside a name and `=`.

    Each (value, word) of the passwords written beside a name and `=`.

    Args:
        code: The SAS code to search.

    Yields:
        Pairs of the password value and the name it is written under.
    """
    for place in places(code):
        if not (place.named and place.stated and place.sign in ("=", "=>")):
            continue
        if LEARNED.fullmatch(place.word):
            start = place.start
            start -= code[start - 1 : start] in ("'", '"')
            if value := BARE.match(code, start):
                yield value.group(), place.word


class KnownPasswords:
    """The passwords a job or project states, which `blank` also blanks.

    Translated or macro-resolved code can hold a value without the name that
    gives it away. Here `blank` also blanks each known value inside a quoted
    string.
    """

    def __init__(
        self, code: str, macros: Iterable[tuple[str, str]] = ()
    ) -> None:
        # Quoted, and by a long name: `first_pass = 'FAIL'` must not blank
        # every other 'FAIL'.
        """Collects the passwords that code and macros state.

        Only quoted values and long names are kept, so `first_pass = 'FAIL'`
        does not blank every other 'FAIL'. Each value is kept in doubled-quote
        forms too, since translated code may hold it either way.

        Args:
            code: The SAS code to read.
            macros: Pairs of macro name and value to read too.
        """
        stated = [
            v
            for v, word in _stated(code)
            if v[0] in QUOTES and re.fullmatch(ENDING, word)
        ]
        for statement in CONNECTING.finditer(code):
            stated += [v for v, _ in _stated(statement.group())]
        texts = {_unquoted(s) for s in stated}
        texts |= {_plain(m.group(2)) for m in LET.finditer(code)}
        texts |= {_plain(a) for a in _arguments(code)}
        texts |= {
            v.strip("'\"") for n, v in macros if PASSWORD_NAME.fullmatch(n)
        }
        # A quoted string doubles its own quote, so translated code can
        # hold the value either way.
        self.values = _longest_first(
            form
            for t in texts
            if len(t) >= MIN_KNOWN and t[0] not in "&%"
            for form in (t, t.replace("'", "''"), t.replace('"', '""'))
        )

    @classmethod
    def learn(
        cls, texts: Iterable[str], macros: Iterable[tuple[str, str]] = ()
    ) -> "KnownPasswords":
        """Learns the passwords that texts and macro values state.

        The passwords `texts` and the macro values state. One text is read at a
        time: an unclosed comment must not hide the next.

        Args:
            texts: The SAS texts to read, one at a time.
            macros: Pairs of macro name and value to read too.

        Returns:
            A KnownPasswords holding the passwords found.
        """
        texts, macros = list(dict.fromkeys(texts)), list(macros)
        held = [("password", v) for v in _held(texts, macros)]
        return cls.together([cls("", macros + held), *map(cls, texts)])

    @classmethod
    def together(cls, known: Iterable["KnownPasswords"]) -> "KnownPasswords":
        """Combines the passwords of several KnownPasswords.

        The passwords of all of `known`.

        Args:
            known: The KnownPasswords objects to combine.

        Returns:
            A KnownPasswords holding the passwords of all of them.
        """
        found = cls("")
        found.values = _longest_first(v for k in known for v in k.values)
        return found

    def blank(self, text: str) -> str:
        """Blanks text, then each known password that may be inside.

        `blank`, then each known value that may be inside a quoted string, or
        stands in a macro statement or call.

        Args:
            text: The text to blank.

        Returns:
            The text with the passwords blanked.
        """
        text = blank(text)
        spans = list(self._occurrences(text))
        code = [m.span() for m in MACRO_CODE.finditer(text)]
        written = [
            (start, end)
            for start, end in spans
            if any(first <= start < last for first, last in code)
        ]
        return _covered(text, [*_quoted(text, spans), *written])

    def scrub(self, text: str, also: Iterable[str] = ()) -> str:
        """Blanks every known password in text, quoted or not.

        `text` with every known value blanked, quoted or not, and each of
        `also` as it is written.

        Args:
            text: The text to blank.
            also: Extra strings to blank exactly as written.

        Returns:
            The text with the known values and `also` blanked.
        """
        spans = list(self._occurrences(text))
        for value in also:
            found = re.finditer(re.escape(value), text)
            spans += [m.span() for m in found]
        return _covered(text, spans)

    def _occurrences(self, text: str) -> Iterator[tuple[int, int]]:
        """Yields spans where any known value occurs in text.

        Args:
            text: The text to search for known values.

        Yields:
            The start and end index of each match of a known value.
        """
        for value in self.values:
            yield from (m.span() for m in _pattern(value).finditer(text))

    def blank_value(self, value: str) -> str:
        """Returns a variable's value with known values blanked.

        Blanks each known value in the value, quotes or none. A number that
        holds one goes whole, as a part of a number is not SQL.

        Args:
            value: The variable's value to blank.

        Returns:
            The value with known values blanked, or BLANK when a number holds
            one.
        """
        found = self.scrub(value)
        if found != value and NUMBER.fullmatch(value):
            return BLANK
        return found

    def changes_code(self, sql: str) -> bool:
        """Whether known values alter SQL beyond name-based blanking.

        Comments are left out of the check.

        Args:
            sql: The SQL text to check.

        Returns:
            True if a known value is blanked in the SQL beyond what `blank`
            blanks by name.
        """
        known, plain = (
            CODE_COMMENTS.sub(" ", t) for t in (self.blank(sql), blank(sql))
        )
        return known != plain


def _longest_first(values: Iterable[str]) -> list[str]:
    """Sorts values unique, longest first, for blanking.

    So that a value that holds another is blanked whole.

    Args:
        values: The strings to order.

    Returns:
        The distinct values, longest first and then alphabetical.
    """
    return sorted(set(values), key=lambda v: (-len(v), v))


_IN_FORCE: ContextVar[KnownPasswords] = ContextVar(
    "known_passwords", default=KnownPasswords("")
)


def in_force() -> KnownPasswords:
    """Returns the passwords in force in this context.

    Returns:
        The known passwords set by the enclosing passwords_in_force.
    """
    return _IN_FORCE.get()


@contextmanager
def passwords_in_force(known: KnownPasswords) -> Iterator[None]:
    """Applies known passwords to cut calls within a block.

    Inside the block, `cut` also blanks the values of `known`. The setting is
    reset on exit, even if the block raises.

    Args:
        known: The passwords that `cut` blanks while inside the block.

    Yields:
        Nothing; the block runs while the passwords are in force.
    """
    token = _IN_FORCE.set(known)
    try:
        yield
    finally:
        _IN_FORCE.reset(token)


# One block is cut once for each Flag it raises.
@lru_cache(maxsize=32)
def _blank_whole(known: KnownPasswords, text: str) -> str:
    """Blanks known passwords in text, with results cached.

    Cached so that repeated cuts of one text reuse the blanking.

    Args:
        known: The passwords to blank.
        text: The text to blank.

    Returns:
        The text with the known passwords blanked.
    """
    return known.blank(text)


def cut(
    text: str,
    length: int | None,
    blanking: Callable[[str], str] | None = None,
) -> str:
    """The first `length` characters of `text`, blanked first.

    A cut through a password, or through the quote that shows it is one, leaves
    a part that nothing finds. Every cut of a text for an output goes through
    here.

    Args:
        text: The text to cut.
        length: How many characters to keep, or None to keep all.
        blanking: Blanks the text; defaults to the passwords in force.

    Returns:
        The blanked text, cut to `length` characters.
    """
    if blanking:
        return blanking(text)[:length]
    return _blank_whole(in_force(), text)[:length]


def _unquoted(value: str) -> str:
    """Removes SAS quotes from a value, undoubling its quote.

    Args:
        value: A value that may be wrapped in single or double quotes.

    Returns:
        The value without its outer quotes, with doubled quotes made single.
    """
    quote = value[0]
    if quote not in "'\"":
        return value
    return value[1:-1].replace(quote * 2, quote)


CODE_COMMENTS = re.compile(r"\{#.*?#\}|/\*.*?\*/|--[^\n]*", re.DOTALL)


def blanked_in_code(sql: str) -> list[str]:
    """Names in the SQL whose value blanking would change.

    Comments are left out: a real column called `pass` would be hit the same
    way.

    Args:
        sql: The SQL text to check.

    Returns:
        The sorted names whose value would be blanked in the code.
    """
    code = CODE_COMMENTS.sub(" ", sql)
    return sorted(
        {
            p.word
            for p in places(code)
            if p.named and p.stated and code[p.start : p.end] != BLANK
        }
    )
