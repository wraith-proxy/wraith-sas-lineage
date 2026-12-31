"""What the macro processor makes of code before SAS reads it.

As far as the parser can tell, the names left in it may be columns.
"""

import re
from bisect import bisect_right
from collections.abc import Callable, Collection, Iterator, Mapping
from fnmatch import fnmatchcase
from typing import NamedTuple

from sas_lineage.macro_words import (
    COUNTING_FUNCTIONS,
    PASSING_FUNCTIONS,
    TEXT_FUNCTIONS,
    is_sas_own,
)
from sas_lineage.secrets import closing, cut

_LET = re.compile(r"%let\s+(\w+)\s*=\s*([^;]*);", re.IGNORECASE)
_CALL = re.compile(r"%(\w+)\s*\(")
_CALL_NAME = re.compile(r"%(\w+)")
_OPENED = re.compile(r"\s*\(")
_SINGLE = re.compile(r"'(?:[^']|'')*'")
# A name that a macro reference is, or is a part of: `&k`, `col&i`.
_WORD = re.compile(r"(?:\w|&+\w+\.?)*&+\w+\.?(?:\w|&+\w+\.?)*")
_REFERENCE = re.compile(r"&&|&(\w+)\.?")
# What stands in a double-quoted string resolves, in a single-quoted one
# it does not.
_QUOTED = re.compile(r"""("(?:[^"]|"")*")|'(?:[^']|'')*'""")
_USED = re.compile(r"&(\w+)")
# DI Studio's own run variables can be very long lists.
_LONGEST_VALUE = 200
# The value of a reference that is a password.
PASSWORD = "\1"

Lookup = Callable[[str], str | None]


def lets(code: str) -> list[tuple[str, str]]:
    """Lists the %let statements in code, in order.

    Args:
        code: SAS source text to scan for %let statements.

    Returns:
        Each %let as a pair of its upper-cased name and its value as written.
    """
    return [
        (m.group(1).upper(), m.group(2).strip()) for m in _LET.finditer(code)
    ]


_SELECTS_TEXT = re.compile(
    r"\bselect\s+(?:distinct\s+)?(\x00\d+\x00)\s*$", re.IGNORECASE
)
# The name of a `%let` that a reference or a call gives, or gives part of. A
# `%let` straight after `%let` is a slip, not a name.
BUILT = r"\w*(?:&|%(?!let\b))[^;=]*"
_NAME_CALL = re.compile(r"%\w+\s*(?:\([^()]*\))?")
_NAME_REFERENCES = re.compile(r"(?:&+[A-Za-z_]\w*\.?)+")


def name_pattern(
    written: str, resolve: Callable[[str], str | None] = lambda ref: None
) -> str:
    """Gives the fnmatch pattern for a name written in a %let.

    Each macro call, and each reference that resolve does not give the text of,
    becomes *.

    Args:
        written: The name as written in a %let, which may hold macro calls or
            references.
        resolve: Gives the text of a macro reference, or None when it is not
            known.

    Returns:
        The fnmatch pattern the name may match, with * where the text is not
        known.
    """
    calls = 1
    while calls:
        written, calls = _NAME_CALL.subn("*", written)

    def part(found: re.Match) -> str:
        """Gives the text a reference resolves to, or * when unknown.

        Args:
            found: The match of one reference in the name.

        Returns:
            The resolved text, or * when it is unknown or not a plain word.
        """
        text = resolve(found[0])
        return "*" if text is None or not re.fullmatch(r"\w*", text) else text

    pattern = _NAME_REFERENCES.sub(part, written.strip())
    return pattern if re.fullmatch(r"[\w*]+", pattern) else "*"


# Every match of the two below opens with one of the characters looked for
# first, which saves trying each alternative at each place.
_FLOW = re.compile(
    r"(?=[%;cidr])(?:"
    r"%macro\s+(?P<macro>\w+)\s*(?P<params>\([^)]*\))?[^;]*;"
    r"|(?P<mend>%mend\b[^;]*;)"
    r"|%if\b(?P<cond>[^;]*?)%then\b"
    r"|(?P<else>%else\b)"
    r"|(?P<do>%do\b[^;]*;)"
    r"|(?P<end>%end\b[^;]*;)"
    r"|%let\s+(?P<let>\w+)\s*=(?P<value>[^;]*);"
    # a name that is built, or a `%let` that opens with a reference
    rf"|%let\s+(?P<made>(?=&)[^;=]*|{BUILT}(?==))[^;]*;"
    r"|%local\s+(?P<local>[^;]*);"
    r"|%symdel\s+(?P<symdel>[^;]*);"
    r"|%inc(?:lude)?\b(?P<include>[^;]*);"
    r"|\bcall\s+symputx?\s*\(\s*(?P<symput>\x00\d+\x00(?=\s*,))?"
    r"|\bcall\s+execute\s*\(\s*(?P<execute>\x00\d+\x00(?=\s*\)))?"
    r"|\binto\s*(?P<into>:[^;]*?)(?=\bfrom\b|;)"
    # What runs code the reader cannot see, like a macro not supplied.
    r"|(?P<unseen>%&+\w+\.?|%syscall\b|(?<![%&.\w])(?:dosubl|resolve)(?=\s*\())"
    r"|%(?P<call>\w+)\b(?!\s*:)"
    r"|(?P<semi>;))",
    re.IGNORECASE,
)
# Read as SAS does: a comment is gone, and a quote inside a string of the
# other kind opens nothing.
_HELD = re.compile(
    r"""(?=[/'"%*\s])(?:"""
    r"/\*.*?\*/|(?:\A|(?<=;))\s*%?\*[^;]*;"
    r"""|("(?:[^"]|"")*"|'(?:[^']|'')*'))""",
    re.DOTALL,
)
_MARK = re.compile(r"\x00(\d+)\x00")
_COMPARISON = re.compile(
    r"\s*(\w*)\s*(=|\beq\b|\^=|~=|\bne\b)\s*(\w*)\s*", re.IGNORECASE
)
_DEEPEST_CALL = 5
# What a comment or string leaves when the code that closes it is missing.
_UNCLOSED = re.compile(r"""['"]|/\*""")
_MEND = re.compile(r"%mend\b", re.IGNORECASE)


def _holds(condition: str, value_of: Lookup) -> bool | None:
    """Tells whether a %if condition is true, if it can be known.

    Args:
        condition: The %if condition as written.
        value_of: Gives the value of a macro variable, or None when it is not
            known.

    Returns:
        True or False for the condition, or None when it cannot be told.
    """
    text = substitute(condition, value_of).strip()
    if "&" in text or "%" in text:
        return None
    if re.fullmatch(r"\d+", text):
        return int(text) != 0
    found = _COMPARISON.fullmatch(text)
    if not found:
        return None
    left, operator, right = found.groups()
    equal = left == right
    return equal if operator.lower() in ("=", "eq") else not equal


# The macro words that cannot set a macro variable that is not named.
_SETS_UNNAMED = frozenset(
    "do else end global if let local mend put return symdel symexist then "
    "upcase".split()
)


def keeps_value(name: str, code: str) -> bool:
    """Tells whether running code keeps a macro variable's value.

    Code that names the variable other than as &name, or sets variables
    indirectly by name, may change it, so it is not kept.

    Args:
        name: The macro variable name to check.
        code: The SAS code that may run.

    Returns:
        True when running the code leaves the variable with its value.
    """
    words = {w.lower() for w in re.findall(r"%(\w+)", code)}
    # named other than as `&name`, it may be given another value
    renamed = rf"(?<![&\w]){re.escape(name)}(?!\w)"
    return words <= _SETS_UNNAMED and not re.search(
        rf"\b(?:call|into|dosubl|resolve)\b|%&|%let\s+[^;=]*[&%]|{renamed}",
        code,
        re.IGNORECASE,
    )


def _bound(
    header: str, body: str, arguments: str, value_of: Lookup
) -> dict[str, str]:
    """Finds the parameters a macro call holds to plain words.

    Args:
        header: The macro's declared parameter list, with its parentheses.
        body: The code of the macro after its header.
        arguments: The arguments as written in the call, without brackets.
        value_of: Gives the value of a macro variable, or None when it is not
            known.

    Returns:
        Maps each such parameter name to the plain word its call gives it.
    """
    if not re.fullmatch(r"[\w&.=,\s]*", arguments):
        return {}
    names, given = [], {}
    for item in header.strip("() \t\n").split(","):
        name, _, default = item.partition("=")
        names.append(name.strip().upper())
        given[names[-1]] = default
    for at, item in enumerate(arguments.split(",")):
        name, equals, value = item.partition("=")
        if equals:
            given[name.strip().upper()] = value
        elif item.strip() and at < len(names):
            given[names[at]] = item
    bound = {}
    for name in names:
        value = substitute(given[name].strip(), value_of)
        if re.fullmatch(r"\w+", value) and keeps_value(name, body):
            bound[name] = value
    return bound


class Shared(NamedTuple):
    """The code outside a program that running it can reach."""

    included: Callable[[str], str | None] = lambda written: None
    macro: Callable[[str], str | None] = lambda name: None
    supplied: Callable[[str], bool] = lambda name: False


class _Reached(NamedTuple):
    """What the reader is under at `end`, where code can be read on from."""

    end: int = 0
    macros: Mapping[str, tuple[set[str], str, str]] = {}
    own: frozenset[str] = frozenset()
    blocks: tuple = ()
    pending: tuple[bool | None] | None = None
    answered: bool | None = None
    open_macro: bool = False


def lets_run(
    code: str,
    value_of: Lookup,
    shared: Shared = Shared(),
    start: _Reached = _Reached(),
    keep: Callable[[_Reached], None] | None = None,
) -> Iterator[tuple[str, str | None]]:
    """Yields the %lets that running code reaches, in run order.

    A %let in a macro runs where the macro is called, and one in an included
    file runs where the file is included; none runs under a false %if. The
    value is None when it cannot be told what the name holds. The name * stands
    for every name, and ? stands for a macro whose code is not supplied, which
    may set any name. A macro or block that code leaves open is one the reader
    is inside. Only the code after start is read.

    Args:
        code: The SAS code to read.
        value_of: Gives the value of a macro variable, or None when it is not
            known.
        shared: Included files, macros and names supplied from elsewhere.
        start: The point to resume reading from, with the state left open
            there.
        keep: Called with the state at each statement end, to record a point to
            resume from.

    Yields:
        Each (NAME, value as written), with the value None when it is not
        known.
    """
    macros: dict[str, tuple[set[str], str]] = dict(start.macros)
    strings: list[str] = []

    def held(text: str) -> tuple[str, list[tuple[int, int]]]:
        """Strips comments from text and sets strings aside.

        Records how much shorter the text is from each place on, so positions
        can be mapped back to the original.

        Args:
            text: The SAS code to hold.

        Returns:
            The shortened text, and the shifts that map positions back to the
            original.
        """
        shifts = [(0, 0)]
        lost = 0

        def hold(found: re.Match) -> str:
            """Sets a match aside, noting how far positions have shifted.

            Quoted text is moved out of the way so the code's patterns do not
            match inside it. Each later position is mapped back through the
            recorded shifts.

            Args:
                found: A match of one piece of code, whose first group is a
                    string literal, if any.

            Returns:
                The text that stands in for the match.
            """
            nonlocal lost
            new = " "
            if found[1] is not None:
                strings.append(found[1])
                new = f"\0{len(strings) - 1}\0"
            lost += len(found[0]) - len(new)
            shifts.append((found.end() - lost, lost))
            return new

        return _HELD.sub(hold, text), shifts

    def restore(text: str) -> str:
        """Puts back the strings that were set aside in text.

        Args:
            text: Text holding marks for set-aside strings.

        Returns:
            The text with each mark replaced by its string.
        """
        return _MARK.sub(lambda m: strings[int(m[1])], text)

    def literal(mark: str) -> str:
        """Gives the inside of a set-aside string, without its quotes.

        Args:
            mark: The mark of one set-aside string.

        Returns:
            The string's text between its first and last character.
        """
        return restore(mark)[1:-1]

    def walk(
        text: str,
        unsure: bool,
        own: frozenset[str],
        params: set[str],
        depth: int,
        bound: Mapping[str, str] = {},
    ) -> Iterator[tuple[str, str | None]]:
        """Reads macro code, yielding each name it sets and its value.

        A name set in a branch that may not run gets no value, and one in a
        branch known not to run is skipped. Calls nested past the deepest
        allowed yield a wildcard, so a chain of calls cannot run on without
        end.

        Args:
            text: The SAS code to read.
            unsure: True when the code read so far already sits under a
                doubtful condition.
            own: Names local to the macro being read.
            params: Parameter names of the macro being read; a value that uses
                one is not kept.
            depth: How many calls deep the reading is.
            bound: Values of the macro's local names, as bound by the call.

        Yields:
            Each name a statement sets, with its value or None when not known.
            A ? marks a call whose effect is unknown.
        """
        if depth > _DEEPEST_CALL:
            yield "*", None
            return
        text, shifts = held(text)
        # What each open `%do`, and the statement after a `%then` or
        # `%else`, are under: the answer of their `%if`.
        under_of = start if depth == 0 else _Reached()
        blocks: list[tuple[bool | None]] = list(under_of.blocks)
        pending = under_of.pending
        answered = under_of.answered
        open_macro = under_of.open_macro
        keeps = keep if depth == 0 else None
        unclosed = _UNCLOSED.search(text) if keeps else None
        clean = unclosed.start() if unclosed else len(text)
        # where the brackets of the last call close
        reach = 0
        position = 0
        while True:
            # Code read on from here reads as it does after what is above:
            # a statement has ended, outside every comment, string and call.
            if (
                keeps
                and reach < position <= clean
                and text[position - 1] == ";"
            ):
                shift = shifts[bisect_right(shifts, (position, len(code))) - 1]
                keeps(
                    _Reached(
                        start.end + position + shift[1],
                        dict(macros),
                        own,
                        tuple(blocks),
                        pending,
                        answered,
                        open_macro,
                    )
                )
            if not (found := _FLOW.search(text, position)):
                return
            position = found.end()
            under = [b[0] for b in blocks] + ([pending[0]] if pending else [])
            dead = False in under
            doubtful = unsure or None in under
            if found["macro"]:
                header = found.end("macro")
                if not found["params"] and _OPENED.match(text, header):
                    # The `)` may still come: a `;` before it ends nothing.
                    reach = len(text)
                end = macro_end(text, position)
                if end is None:
                    open_macro = True
                    continue
                named = found["params"] or ""
                names = re.findall(r"(\w+)\s*(?==|,|\))", named.upper())
                macros[found["macro"].upper()] = (
                    set(names),
                    restore(text[position : end[0]]),
                    restore(named),
                )
                position = end[1]
            elif found["cond"] is not None:
                condition = restore(found["cond"])
                # after an `%else` whose own `%if` was not decided, or
                # in such a block's `%then`, no answer is sure
                untold = dead or (pending is not None and pending[0] is None)
                answer = None if untold else _holds(condition, value_of)
                pending = (answer,)
                continue
            elif found["else"]:
                pending = (None if answered is None else not answered,)
                continue
            elif found["do"]:
                blocks.append(pending or (True,))
                pending = None
                continue
            elif found["end"]:
                if blocks:
                    answered = blocks.pop()[0]
                continue
            elif found["let"]:
                name = found["let"].upper()
                value = restore(found["value"].strip())
                if not dead:
                    calls = _SINGLE.sub(" ", value)
                    for m in _CALL_NAME.finditer(calls):
                        arguments = _arguments(calls, m.end())
                        yield from invoke(
                            m[1], arguments, doubtful, own, depth
                        )
                if not dead and name not in own:
                    taken = any(
                        m.upper() in params
                        for m in re.findall(r"&(\w+)", value)
                    )
                    yield name, None if doubtful or taken else value
            elif found["local"]:
                own = own | set(found["local"].upper().split())
                continue
            elif dead:
                pass
            elif found["unseen"]:
                ran = found["unseen"]
                yield "?", ran if ran.startswith("%") else f"{ran}()"
            elif found["made"] is not None:
                yield name_pattern(found["made"]).upper(), None
            elif found["symdel"] is not None:
                for name in found["symdel"].split("/")[0].split():
                    pattern = name_pattern(
                        restore(name), lambda ref: known(ref, own, bound)
                    )
                    yield pattern.upper(), None
            elif found["include"] is not None:
                written = restore(found["include"]).split("/")[0].strip()
                body = None
                if written[:1] in ("'", '"') and written[-1:] == written[:1]:
                    path = written[1:-1]
                    if written[:1] == '"':
                        path = substitute(path, value_of)
                    if "&" not in path and "%" not in path:
                        body = shared.included(path)
                if body is None:
                    yield "*", None
                else:
                    yield from walk(body, doubtful, own, params, depth + 1)
            elif found["into"]:
                into = found["into"]
                names = re.findall(r":\s*(\w+)", into)
                if re.search(r"-\s*:", into):
                    names = ["*"]
                # A quoted text is the same on every row.
                same = _SELECTS_TEXT.search(text[: found.start()])
                value = literal(same[1]) if same and not doubtful else None
                if len(names) != 1 or re.search("[&%]", value or "&"):
                    value = None
                for name in names:
                    yield name.upper(), value
            elif found[0].lower().startswith("call"):
                if "symput" in found[0].lower():
                    name = ""
                    if mark := found["symput"]:
                        name = literal(mark).strip()
                    yield (name.upper() if name.isidentifier() else "*"), None
                elif mark := found["execute"]:
                    yield from walk(
                        literal(mark), doubtful, own, params, depth + 1
                    )
                else:
                    yield "*", None
            elif found["call"]:
                opened = _OPENED.match(text, position)
                arguments = ""
                if opened:
                    end = closing(text, opened.end())
                    reach = max(reach, end)
                    arguments = restore(text[opened.end() : end])
                yield from invoke(
                    found["call"], arguments, doubtful, own, depth
                )
                continue
            # A statement ended.
            if pending:
                answered, pending = pending[0], None

    def known(
        ref: str, own: frozenset[str], bound: Mapping[str, str]
    ) -> str | None:
        """Gives the value a reference resolves to, if it is known.

        A global value is never used for a name that is local to the macro
        being read.

        Args:
            ref: The text to resolve, which may hold macro references.
            own: Names local to the macro being read.
            bound: Values of those local names, as bound by the call.

        Returns:
            The text with its references resolved, or None if one is still
            unresolved.
        """

        def look(name: str) -> str | None:
            """Gives a name's value, using local bindings for local names.

            A local name takes its value from the call's bindings, never from a
            global value.

            Args:
                name: The macro variable name to look up.

            Returns:
                The value of the name, or None if it is not known.
            """
            key = name.upper()
            return bound.get(key) if key in own else value_of(key)

        text = substitute(ref, look)
        return None if "&" in text else text

    def invoke(
        name: str, arguments: str, unsure: bool, own: set[str], depth: int
    ) -> Iterator[tuple[str, str | None]]:
        """Reads a macro call, yielding what the call may set.

        A SAS built-in is skipped, since it sets no macro variable. A macro
        whose code is not found may set any name given to it, so those names
        are yielded with no value.

        Args:
            name: Name of the macro being called.
            arguments: The text of the call's arguments.
            unsure: True when the call sits under a doubtful condition.
            own: Names local to the caller.
            depth: How many calls deep the call is.

        Yields:
            Each name the call may set, with its value or None, and a ? for a
            call whose effect is unknown.
        """
        key = name.upper()
        if key not in macros:
            if is_sas_own(name, shared.supplied):
                return
            body = shared.macro(name.lower())
            if body is not None:
                yield from walk(body, unsure, own, set(), depth + 1)
            if key not in macros:
                # It may set what it is given the name of.
                named = re.sub(r"\w+\s*=|&+\w+\.?", " ", arguments)
                for word in re.findall(r"\b[A-Za-z_]\w*", named):
                    yield word.upper(), None
                yield "?", f"%{name}"
                return
        params, body, header = macros[key]
        bound = _bound(
            header, body, arguments, lambda n: known(f"&{n}", own, {})
        )
        yield from walk(body, unsure, own | params, params, depth + 1, bound)

    rest = code[start.end :]
    lower = rest.lower()
    if any(m in lower for m in ("%", "call", ":", "dosubl", "resolve")):
        yield from walk(rest, False, start.own, set(), 0)


def _arguments(text: str, at: int) -> str:
    """Gives the text in the brackets after a macro call's name.

    Args:
        text: The code holding the call.
        at: The position just after the name of the call.

    Returns:
        The text inside the call's brackets, or empty when it has none.
    """
    opened = _OPENED.match(text, at)
    if not opened:
        return ""
    return text[opened.end() : closing(text, opened.end())]


def macro_end(text: str, start: int) -> tuple[int, int] | None:
    """Finds where the %mend closing a macro begins and ends.

    Args:
        text: The code holding the macro.
        start: The position just after the macro's %macro statement.

    Returns:
        The start and end offsets of the %mend statement, or None when the
        macro is not closed.
    """
    depth = 1
    for m in re.finditer(r"%(macro|mend)\b[^;]*;", text[start:], re.I):
        depth += 1 if m.group(1).lower() == "macro" else -1
        if not depth:
            return start + m.start(), start + m.end()
    return None


def substitute(text: str, value_of: Lookup) -> str:
    """Replaces each known macro reference in text with its value.

    Unknown references stay as written. Each && pair halves to one &, and what
    is left is read again, up to five passes.

    Args:
        text: The text holding macro references.
        value_of: Gives the value of a macro variable, or None when it is not
            known.

    Returns:
        The text with each known reference replaced by its value.
    """

    def replace(match: re.Match) -> str:
        """Expands a macro reference to its value, else keeps it.

        Args:
            match: A match of one macro reference, whose first group is the
                name.

        Returns:
            The text to put in place of the reference: its value, the reference
            as written, or a lone ampersand where the match has no name.
        """
        if match.group(1) is None:
            return "&"
        value = value_of(match.group(1))
        return match.group(0) if value is None else value

    for _ in range(5):
        changed = _REFERENCE.sub(replace, text)
        if changed == text:
            break
        text = changed
    return text


def read_text(
    text: str, value_of: Lookup, supplied: Callable[[str], bool]
) -> tuple[str, list[str]]:
    """Gives text as SAS reads it, and the parts not known.

    A function that gives its argument back leaves the argument; one that
    computes a value leaves nothing; so does a name holding a reference to an
    unknown value. None of the text so removed can be taken for a column.

    Args:
        text: The text to read.
        value_of: Gives the value of a macro variable, or None when it is not
            known.
        supplied: Tells whether a function name is one that SAS supplies.

    Returns:
        The text as SAS reads it, and the unknown parts found in it.
    """
    unknown: list[str] = []
    # A string is no name: it stays as written.
    strings: list[str] = []

    def hold(match: re.Match) -> str:
        """Stores a string literal and leaves a marker for it.

        Quoted text is set aside so that the patterns applied after it do not
        match inside strings.

        Args:
            match: A match of a string literal.

        Returns:
            A marker that stands in for the string in the text.
        """
        strings.append(match.group())
        return f"\0{len(strings) - 1}\0"

    text = _functions(_QUOTED.sub(hold, text), supplied, unknown)

    def word(match: re.Match) -> str:
        """Expands a word, noting one that cannot be resolved.

        A password reference is blanked. A word that cannot be resolved is
        recorded in the unknown list so that the gap is reported.

        Args:
            match: A match of one word in the code.

        Returns:
            The word's value, or a space when it cannot be known.
        """
        value = substitute(match.group(0), value_of)
        if value == PASSWORD and _REFERENCE.fullmatch(match.group(0)):
            return " "
        if "&" not in value and PASSWORD not in value:
            return value
        unknown.append(match.group(0).rstrip("."))
        return " "

    text = _WORD.sub(word, text)
    return re.sub(r"\0(\d+)\0", lambda m: strings[int(m[1])], text), unknown


def _functions(
    text: str, supplied: Callable[[str], bool], unknown: list[str]
) -> str:
    """Strips SAS function calls that do not leave a column name.

    Args:
        text: The text holding the function calls.
        supplied: Tells whether a function name is one that SAS supplies.
        unknown: List to which the text of each unknown function call is
            appended.

    Returns:
        The text with those function calls removed or replaced by their
        argument.
    """
    start = 0
    while call := _CALL.search(text, start):
        name = call.group(1).lower()
        end = closing(text, call.end())
        passing = name in PASSING_FUNCTIONS
        computed = name in COUNTING_FUNCTIONS or name in TEXT_FUNCTIONS
        if not (passing or computed) or not is_sas_own(name, supplied):
            start = call.end()
            continue
        if name in TEXT_FUNCTIONS:
            unknown.append(text[call.start() : end + 1])
        inner = text[call.end() : end] if passing else ""
        text = f"{text[: call.start()]} {inner} {text[end + 1 :]}"
        start = call.start()
    return text


def doubted(text: str, doubts: Mapping[str, str]) -> list[str]:
    """Lists the uncertain macro values that text reads.

    Args:
        text: The code whose macro references are read.
        doubts: Maps each variable name in doubt to the macro that may change
            it.

    Returns:
        One message for each uncertain variable that the text reads.
    """
    code = _QUOTED.sub(lambda m: m.group(1) or " ", text)
    found = {
        m.upper(): f"&{m} may have been changed by {doubts[m.upper()]}, "
        "whose code is not supplied"
        for m in _USED.findall(code)
        if m.upper() in doubts
    }
    return list(found.values())


def used_values(
    statement: str, value_of: Lookup, shown: Callable[[str, str], str]
) -> list[dict]:
    """Lists the known macro values a Statement resolves.

    Each variable is listed once, under the name first written. A long value is
    cut short.

    Args:
        statement: The Statement text to read the references in.
        value_of: Gives the value of a macro variable, or None when it is not
            known.
        shown: Gives the value to show for a name, with anything that must stay
            hidden blanked.

    Returns:
        A dict holding the name first written and its value, cut when long, for
        each variable resolved.
    """
    code = _QUOTED.sub(lambda m: m.group(1) or " ", statement)
    found: dict[str, dict] = {}
    for m in _USED.finditer(code):
        name = m.group(1)
        value = value_of(name)
        if value is None or name.upper() in found:
            continue
        # `shown` blanks the whole value, so the cut goes through no
        # password.
        whole = shown(name, value)
        value = cut(whole, _LONGEST_VALUE, blanking=str)
        if len(whole) > _LONGEST_VALUE:
            value += "..."
        found[name.upper()] = {"name": name, "value": value}
    return list(found.values())


def replay(
    code: str,
    value_of: Lookup,
    logged: Mapping[str, str],
    names: Collection[str] = (),
    shared: Shared = Shared(),
    doubts: dict[str, str] | None = None,
) -> dict[str, str | None]:
    """Gives the value each name code sets is left with.

    A name the parser cannot work out takes the value the log gives, or is
    unknown. Names are those the program %lets anywhere. A name whose value a
    macro not supplied may have changed is marked in doubts.

    Args:
        code: The SAS code to replay.
        value_of: Gives the value of a macro variable, or None when it is not
            known.
        logged: The values the log gives for each name.
        names: Names the program %lets anywhere.
        shared: Included files, macros and names supplied from elsewhere.
        doubts: Filled with each name whose value a macro not supplied may have
            changed, mapped to that macro. None starts empty.

    Returns:
        Maps each name the code sets, or may set, to its value, or None when
        unknown.
    """
    values: dict[str, str | None] = {}
    doubts = {} if doubts is None else doubts

    def now(name: str) -> str | None:
        """Gives the value of a macro name, from values first.

        A name not yet set in values is looked up outside the code.

        Args:
            name: The macro variable name to look up.

        Returns:
            The value of the name, or None if it is not known.
        """
        key = name.upper()
        return values[key] if key in values else value_of(key)

    events = lets_run(code, now, shared)
    _leave(events, values, doubts, now, logged, names)
    return values


class _Kept(NamedTuple):
    """What the code up to a place leaves, and what `value_of` answered.

    The `value_of` answers came on the way there.
    """

    reached: _Reached = _Reached()
    values: Mapping[str, str | None] = {}
    doubts: Mapping[str, str] = {}
    asked: Mapping[str, str | None] = {}


def _same(now: Mapping, before: Mapping) -> Mapping:
    """Gives a copy of now, or before when nothing changed.

    Most statements set no macro variable, so the old mapping is kept.

    Args:
        now: The current mapping.
        before: The mapping as it was before.

    Returns:
        A mapping equal to now, sharing before's object when the two match.
    """
    return before if now == before else dict(now)


class Replay:
    """`replay` of one program keeps what reading to a clean place leaves.

    It is asked about one prefix at a time. Only what follows the clean place
    is read. `read` counts the characters read.
    """

    def __init__(self) -> None:
        """Starts an empty cache, with no code read yet.

        The cache keeps the longest code read so far and the places in it, in
        order, so that a later read can start partway in.
        """
        self.read = 0
        self._of: tuple | None = None
        # The longest code read, and the places in it, in order.
        self._code = ""
        self._kept: list[_Kept] = []

    def __call__(
        self,
        code: str,
        value_of: Lookup,
        logged: Mapping[str, str],
        names: Collection[str] = (),
        shared: Shared = Shared(),
    ) -> tuple[dict[str, str | None], dict[str, str]]:
        """Replays code, giving the values it sets and their doubts.

        An earlier kept point is reused when the inputs it relied on still
        hold, so only code after that point is read again.

        Args:
            code: The SAS code to replay.
            value_of: Looks up a macro variable's value outside the code.
            logged: Macro variable values from the run log.
            names: Names local to the macro the code belongs to.
            shared: Shared code and macros that the code may include or call.

        Returns:
            A pair: the map of names to the values the code sets, None where
            unknown, and the map of names to their doubts.
        """
        of = (dict(logged), frozenset(names), shared)
        if of != self._of:
            self._of, self._kept = of, []
        if not self._code.startswith(code):
            while self._kept and not code.startswith(
                self._code[: self._kept[-1].reached.end]
            ):
                self._kept.pop()
            self._code = code
        start = self._last(code, value_of)
        last = start.reached.end
        self.read += len(code) - last
        values = dict(start.values)
        doubts = dict(start.doubts)
        asked = dict(start.asked)

        def now(name: str) -> str | None:
            """Gives a macro name's value, recording any looked up outside.

            A name already set by the code is answered from there. One looked
            up outside is kept with its value, so a later replay can check that
            it still holds.

            Args:
                name: The macro variable name to look up.

            Returns:
                The value of the name, or None if it is not known.
            """
            key = name.upper()
            if key in values:
                return values[key]
            asked[key] = value_of(key)
            return asked[key]

        def keep(reached: _Reached) -> None:
            """Stores a reached point and what held there, for reuse.

            A point that does not go past the last one kept is ignored. Later
            kept points are dropped, and this one takes their place.

            Args:
                reached: The place reading reached, with the state held there.
            """
            nonlocal last
            if reached.end <= last:
                return
            while self._kept and self._kept[-1].reached.end > last:
                self._kept.pop()
            last = reached.end
            before = self._kept[-1] if self._kept else _Kept()
            macros = _same(reached.macros, before.reached.macros)
            self._kept.append(
                _Kept(
                    reached._replace(macros=macros),
                    _same(values, before.values),
                    _same(doubts, before.doubts),
                    _same(asked, before.asked),
                )
            )

        events = lets_run(code, now, shared, start.reached, keep)
        _leave(events, values, doubts, now, logged, names)
        return values, doubts

    def _last(self, code: str, value_of: Lookup) -> _Kept:
        """Finds the furthest kept point that reading code can start at.

        A kept point is not used when a later %mend would close a macro over
        what was read as running, or when a value it relied on has changed.

        Args:
            code: The SAS code about to be read.
            value_of: Looks up a macro variable's current value.

        Returns:
            The kept point to start from, or an empty one at the start of the
            code.
        """
        for kept in reversed(self._kept):
            reached = kept.reached
            if (
                reached.end <= len(code)
                # A %mend further down would close the macro over what
                # was read as running.
                and not (
                    reached.open_macro and _MEND.search(code, reached.end)
                )
                and all(value_of(k) == v for k, v in kept.asked.items())
            ):
                return kept
        return _Kept()


def _leave(
    events: Iterator[tuple[str, str | None]],
    values: dict[str, str | None],
    doubts: dict[str, str],
    now: Lookup,
    logged: Mapping[str, str],
    names: Collection[str],
) -> None:
    """Brings values and doubts to what the running %lets leave.

    A ? event marks each name whose value differs from the log as doubtful.

    Args:
        events: The (NAME, value as written) pairs that run, from lets_run.
        values: Filled with each name's value, updated in place.
        doubts: Filled with each doubtful name and the macro that may change
            it, updated in place.
        now: Gives the value of a name at this point.
        logged: The values the log gives for each name.
        names: Names the program %lets anywhere.
    """
    for name, written in events:
        if name == "?":
            for key in [*names, *values]:
                value = now(key)
                if value is not None and value != logged.get(key):
                    doubts[key] = written
            continue
        taken = [
            doubts[m.upper()]
            for m in _USED.findall(written or "")
            if m.upper() in doubts
        ]
        doubts.pop(name, None)
        if taken:
            doubts[name] = taken[0]
        if written is None:
            lost = [name]
            if "*" in name:
                lost = [n for n in [*names, *values] if fnmatchcase(n, name)]
            values.update((n, logged.get(n)) for n in lost)
            continue
        value = substitute(written, now)
        computed = any(
            f.lower() not in PASSING_FUNCTIONS
            for f in _CALL_NAME.findall(_SINGLE.sub(" ", value))
        )
        value, unknown = read_text(value, now, lambda _: False)
        worked_out = not (computed or unknown)
        worked_out = worked_out and "%" not in value and "&" not in value
        values[name] = value.strip() if worked_out else logged.get(name)
