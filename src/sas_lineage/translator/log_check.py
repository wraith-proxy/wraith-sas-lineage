"""A SAS log checked against the macro work, when there is one.

The log is read from the documented MPRINT, MLOGIC and SYMBOLGEN lines. It
never changes what a model says. A statement the log shows that the
worked-out code does not make, a variable the log resolved to another
value, or a log line that cannot be read becomes a flag on the program's
steps. A value the code cannot give (one that came from data) is added to
the Stub that needs it as evidence, never written into a model, since it
would be wrong on the next run.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import partial

from sas_lineage.secrets import (
    BLANK,
    KnownPasswords,
    blank,
    cut,
    secret_name,
)
from sas_lineage.translator import macros
from sas_lineage.translator.program import read_program
from sas_lineage.translator.steps import Flag, Program

SOURCE = re.compile(r"^\s*\d+\s")
MPRINT = re.compile(r"^MPRINT(?:\(([\w.]+)\))?:\s?(.*)$", re.IGNORECASE)
SYMBOLGEN = re.compile(r"^SYMBOLGEN\b(.*)$", re.IGNORECASE)
RESOLVES = re.compile(
    r"^:\s+Macro variable (\w+) resolves to(?: (.*))?$", re.IGNORECASE
)
MLOGIC = re.compile(r"^MLOGIC(?:\(([\w.]+)\))?:\s*(.*)$", re.IGNORECASE)
LET_NAME = re.compile(r"^%LET \(variable name is (\w+)\)", re.IGNORECASE)
LET_VALUE = re.compile(r"^%LET\s+(\w+)\s*=\s*(.*)$", re.IGNORECASE)
KNOWN_START = re.compile(r"^(?:NOTE|WARNING|ERROR|INFO)\b", re.IGNORECASE)
QUOTED = re.compile(r"""('(?:[^']|'')*'|"(?:[^"]|"")*")""")
COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
CLOSED = re.compile(f"{QUOTED.pattern}|{COMMENT.pattern}")
OPENER = re.compile(r"""['"]|/\*""")
MACRO_LOG = re.compile(r"^(?:MPRINT|MLOGIC|SYMBOLGEN)\b", re.IGNORECASE)
NOT_WORKED = re.compile(r"&(\w+)")
SHOWN = 60
STATEMENT = 160

Reader = Callable[[str, str], Program]


@dataclass
class Log:
    """What a log says: executed `statements` and lines it cannot read.

    `statements` are the executed statements from the MPRINT lines.
    `unreadable` is `(line number, text)` for each line of a documented form
    that does not fit it. `wrapped` is the line number of each MPRINT line the
    log cut off. Such a line does not end its statement, and what follows is
    not the next line of the macro log.
    """

    statements: tuple[str, ...] = ()
    variables: dict[str, list[str]] = field(default_factory=dict)
    lets: set[str] = field(default_factory=set)
    unreadable: tuple[tuple[int, str], ...] = ()
    wrapped: frozenset[int] = frozenset()


def numbered_lines(text: str) -> Iterator[tuple[int, str]]:
    """Yields each line of text with its line number.

    A page break (form feed) splits a line but does not number one.

    Args:
        text: The text to split into lines.

    Yields:
        Each line number and the text of that line.
    """
    for number, whole in enumerate(text.split("\n"), start=1):
        for line in whole.splitlines() or [""]:
            yield number, line


def read_log(text: str) -> Log:
    """Parses SAS log text into statements and macro values.

    Args:
        text: The full text of a SAS log.

    Returns:
        The parsed log: the statements run, the macro variable values seen, the
        %LET names, the lines that could not be read, and the numbers of
        wrapped lines.
    """
    pieces: list[str] = []
    variables: dict[str, list[str]] = {}
    lets: set[str] = set()
    bad: list[tuple[int, str]] = []
    wrapped: set[int] = set()
    after_mprint = False
    unended = None
    for number, line in numbered_lines(text):
        if unended and line.strip():
            if not MACRO_LOG.match(line):
                wrapped.add(unended)
            unended = None
        if (found := MPRINT.match(line)) and not _ended(found.group(2)):
            unended = number
        known = _known(line, pieces, variables, lets)
        if known is None:
            bad.append((number, line.strip()))
        elif known:
            after_mprint = bool(MPRINT.match(line))
            continue
        elif after_mprint and line.strip():
            bad.append((number, line.strip()))
        else:
            after_mprint = False
    return Log(
        tuple(_statements(" ".join(pieces))),
        variables,
        lets,
        tuple(bad),
        frozenset(wrapped),
    )


def _ended(statement: str) -> bool:
    """Tells whether an MPRINT line ends a statement.

    Outside any string or comment, a `;` of its own ends the statement. MPRINT
    puts nothing after one but on the same line.

    Args:
        statement: The statement text of an MPRINT line.

    Returns:
        True when the text ends in a `;` of its own, outside any string or
        comment.
    """
    rest = CLOSED.sub("", statement).rstrip()
    return rest.endswith(";") and not OPENER.search(rest)


def _known(
    line: str,
    pieces: list[str],
    variables: dict[str, list[str]],
    lets: set[str],
) -> bool | None:
    """Classifies a log line against the documented forms.

    Appends to pieces, variables and lets as it finds them.

    Args:
        line: The log line to classify.
        pieces: The MPRINT text collected so far, updated in place.
        variables: The macro variable values collected so far, updated in
            place.
        lets: The names set by %LET so far, updated in place.

    Returns:
        True for a line of a documented form, None for one that has the form's
        name but not its shape, False for any other line.
    """
    if SOURCE.match(line):
        return True
    if found := MPRINT.match(line):
        pieces.append(found.group(2))
        return True
    if found := SYMBOLGEN.match(line):
        resolved = RESOLVES.match(found.group(1))
        if resolved:
            name = resolved.group(1).upper()
            variables.setdefault(name, []).append(
                (resolved.group(2) or "").strip()
            )
            return True
        if "Macro variable" in found.group(1):
            return None
        return True if found.group(1).startswith(":") else None
    if found := MLOGIC.match(line):
        body = found.group(2)
        if named := LET_NAME.match(body):
            lets.add(named.group(1).upper())
        elif valued := LET_VALUE.match(body):
            name = valued.group(1).upper()
            variables.setdefault(name, []).append(valued.group(2).strip())
        return True
    if KNOWN_START.match(line):
        return True
    if re.match(r"^(?:MPRINT|MLOGIC|SYMBOLGEN)", line, re.IGNORECASE):
        return None
    return False


def _spans(text: str) -> list[tuple[str, int]]:
    """Splits SAS text into statements with their start offsets.

    Args:
        text: The SAS text to split at each `;` outside quotes.

    Returns:
        Each statement, stripped, with the offset in text where it starts.
    """
    cuts, start = [], 0
    for m in re.finditer(r"""'(?:[^']|'')*'|"(?:[^"]|"")*"|;""", text):
        if m.group() == ";":
            cuts.append((start, m.end()))
            start = m.end()
    cuts.append((start, len(text)))
    return [
        (text[a:b].strip(), a + len(text[a:b]) - len(text[a:b].lstrip()))
        for a, b in cuts
        if text[a:b].strip()
    ]


def _statements(text: str) -> list[str]:
    """Returns the SAS statements in text, without offsets.

    Args:
        text: The SAS text to split.

    Returns:
        The statements of text, stripped, in order.
    """
    return [s for s, _ in _spans(text)]


def _normal(statement: str) -> str:
    """Normalises a statement, keeping case and spacing in quotes.

    Case and spacing outside quotes do not matter; inside they do. The trailing
    `;` is dropped.

    Args:
        statement: A SAS statement to normalise.

    Returns:
        The statement with case and spaces removed outside quotes and no
        trailing `;`.
    """
    parts = QUOTED.split(statement)
    return "".join(
        p if i % 2 else re.sub(r"\s+", "", p.casefold())
        for i, p in enumerate(parts)
    ).rstrip(";")


STRFTIME = {
    "%d": r"\d{2}",
    "%m": r"\d{2}",
    "%Y": r"\d{4}",
    "%y": r"\d{2}",
    "%b": "[a-z]{3}",
    "%H": r"\d{2}",
    "%M": r"\d{2}",
    "%S": r"\d{2}",
}
CLOCK = re.compile(r"run_date\((.*)\)$")


def _clock_shape(expression: str) -> str:
    """Pattern for the text a run clock expression produces.

    What the run clock's text looks like, as a pattern.

    Args:
        expression: The run clock expression to describe.

    Returns:
        A regular expression that matches the clock's text.
    """
    kind, _ops, fmt, _upper = ast.literal_eval(
        f"({CLOCK.match(expression).group(1)},)"
    )
    if not fmt:
        return r"-?\d+" if kind == "date" else r"-?\d+(?:\.\d+)?"
    return "".join(
        STRFTIME.get(
            t, ".+?" if t.startswith("%") else re.escape(t.casefold())
        )
        for t in re.split(r"(%[a-zA-Z])", fmt)
    )


def _macro_lines(source: str) -> set[int]:
    """Gets the line numbers of a SAS source inside %macro.

    Args:
        source: The SAS source text.

    Returns:
        The numbers of the lines inside a %macro definition, from %macro
        through %mend.
    """
    inside: set[int] = set()
    opened = None
    for number, line in enumerate(source.splitlines(), 1):
        if opened is None and re.match(r"\s*%macro\b", line, re.I):
            opened = number
        if opened is not None:
            inside.add(number)
            if re.match(r"\s*%mend\b", line, re.I):
                opened = None
    return inside


@dataclass
class Made:
    """A worked-out statement: its text, its source and what to show.

    Its normal text is a pattern when it holds the run clock.
    """

    text: str
    pattern: re.Pattern | None
    from_macro: bool
    shown: str

    def matches(self, normal: str) -> bool:
        """Tells whether a normalised statement matches this one.

        Args:
            normal: The normalised statement to test.

        Returns:
            True when normal fully matches the pattern, or equals the text when
            there is no pattern.
        """
        if self.pattern is not None:
            return bool(self.pattern.fullmatch(normal))
        return self.text == normal


def _worked(worked: macros.Expansion, source: str) -> list[Made]:
    """Turns a worked-out macro expansion into statement patterns.

    A dbt variable's number is its hand-set text, or the shape of the run
    clock's text.

    Args:
        worked: The worked-out expansion of the source's macros.
        source: The SAS source the expansion came from.

    Returns:
        One Made per statement, with its normalised text, its pattern if it has
        one, whether it comes from a macro, and its statement text.
    """
    inside = _macro_lines(source)
    text = COMMENT.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), worked.text)
    made = []
    for statement, offset in _spans(text):
        normal = _normal(statement)
        shapes = {}
        for variable in worked.variables:
            sentinel = str(variable.sentinel)
            if sentinel not in normal:
                continue
            if variable.default is None:
                shapes[sentinel] = _clock_shape(variable.expression)
            else:
                normal = normal.replace(sentinel, _normal(variable.default))
        pattern = None
        if shapes:
            parts = re.split(f"({'|'.join(shapes)})", normal)
            pattern = re.compile(
                "".join(shapes.get(t) or re.escape(t) for t in parts),
                re.IGNORECASE,
            )
        row = text.count("\n", 0, offset)
        line = worked.lines[row] if worked.lines else 0
        made.append(Made(normal, pattern, line in inside, statement))
    return made


def _shown(name: str, value: str) -> str:
    """Returns a log value as text, with a password blanked.

    A password is blanked by its name.

    Args:
        name: The macro variable's name.
        value: The value the log shows for it.

    Returns:
        The value as text, blanked when the name is a password's.
    """
    if secret_name(name):
        return BLANK
    return blank(f"{name}={value}").partition("=")[2]


LET = re.compile(r"%let\s+(\w+)\s*=\s*([^;]*);", re.IGNORECASE)


def _secrets(source: str, log: Log) -> list[str]:
    """Lists the texts that are secret values in code or log.

    Args:
        source: The SAS source text.
        log: The parsed log of the run.

    Returns:
        The non-empty secret values, longest first.
    """
    found = {
        v.strip().strip("'\"")
        for n, v in LET.findall(source)
        if secret_name(n)
    }
    for name, values in log.variables.items():
        if secret_name(name):
            found.update(values)
    return sorted((v for v in found if v), key=lambda v: (-len(v), v))


def _cut(text: str, scrub: Callable[[str], str], length: int) -> str:
    """Cuts text to length after blanking its passwords.

    The start of `text` is blanked first: a cut through a password would leave
    a part that nothing finds.

    Args:
        text: The text to cut.
        scrub: Removes any remaining secret values from text.
        length: The maximum length of the result.

    Returns:
        The start of text, up to length, blanked and scrubbed.
    """
    return cut(text, length, lambda t: scrub(blank(t)))


def _differences(
    log: Log,
    worked: macros.Expansion,
    source: str,
    scrub: Callable[[str], str],
) -> list[str]:
    """Lists where the log and the worked-out code disagree.

    Compares the statements the log ran with those the code makes, and the
    macro values the log resolved.

    Args:
        log: The parsed log of the run.
        worked: The worked-out macro expansion.
        source: The SAS source text.
        scrub: Removes secret values from text.

    Returns:
        One line per difference found, with secret values blanked.
    """
    made = _worked(worked, source)
    found = [
        blank(
            f"the log ran `{_cut(s, scrub, STATEMENT)}`, which the "
            "worked-out code "
            "does not make"
        )
        for s in log.statements
        if not any(m.matches(_normal(s)) for m in made)
    ]
    if log.statements:
        ran = [_normal(s) for s in log.statements]
        found += [
            blank(
                f"the code makes `{_cut(m.shown, scrub, STATEMENT)}` "
                "in a macro, "
                "which the log never ran"
            )
            for m in made
            if m.from_macro and not any(m.matches(n) for n in ran)
        ]
    for name, value in worked.values:
        seen = log.variables.get(name.upper())
        if seen and value not in seen:
            found.append(
                f"the log resolved {name.upper()} to "
                f"{_shown(name, seen[-1])}, the code works out "
                f"{_shown(name, value)}"
            )
    return found


def check(
    program: Program,
    source: str,
    log: Log,
    library: object | None = None,
    known: KnownPasswords | None = None,
) -> Program:
    """Flags program's steps where the log and code disagree.

    Also adds what the log knows of a value from data to its Stubs.

    Args:
        program: The program whose steps are checked.
        source: The SAS source text.
        log: The parsed log of the run.
        library: The library the program belongs to, if any.
        known: The known passwords, used to blank secrets.

    Returns:
        The program, with its steps and log flags updated.
    """
    flags = []
    secrets = _secrets(source, log)
    # Log text shows a value bare, where quotes cannot find it.
    scrub = partial((known or KnownPasswords("")).scrub, also=secrets)
    worked = macros.expand(source, library)
    differences = _differences(log, worked, source, scrub)
    if differences:
        flags.append(
            Flag(
                "log-differs",
                scrub(
                    f"the log and the worked-out code differ "
                    f"({len(differences)} found); first: {differences[0]}"
                ),
            )
        )
    if log.unreadable:
        number, text = log.unreadable[0]
        flags.append(
            Flag(
                "log-unreadable",
                scrub(
                    f"the log has {len(log.unreadable)} lines that could "
                    f"not be read; first: line {number}: "
                    f"{_cut(text, scrub, SHOWN)}"
                ),
            )
        )
    program.log_flags = tuple(flags)
    for step in program.steps:
        step.flags = (*step.flags, *flags)
        if hasattr(step, "reason"):
            step.reason += _evidence(step.reason, log, scrub)
    return program


def _evidence(reason: str, log: Log, scrub: Callable[[str], str]) -> str:
    """Gives the log's value for a name in a Stub's reason.

    The value is noted as evidence only and is never written into a model.

    Args:
        reason: The reason text of a Stub.
        log: The parsed log of the run.
        scrub: Removes secret values from text.

    Returns:
        A note that the value is evidence only, or an empty string.
    """
    found = NOT_WORKED.search(reason)
    values = log.variables.get(found.group(1).upper()) if found else None
    if not values or not values[-1]:
        return ""
    value = scrub(values[-1])
    shown = cut(_shown(found.group(1), value), SHOWN)
    return (
        f" (evidence only: the log shows &{found.group(1)} resolved to "
        f"{shown}; not written into any model)"
    )


class WithLogs:
    """A reader that checks each program against its log, when it has one.

    It is a class, so it can be sent to the reading process.
    """

    def __init__(
        self,
        logs: dict[str, str],
        reader: Reader = read_program,
        library: object | None = None,
        known: KnownPasswords | None = None,
    ) -> None:
        """Sets up the checker's logs, reader, library and passwords.

        Args:
            logs: The log text for each file, by file name.
            reader: Reads a program from its file name and source.
            library: The library used to find each program's own macros.
            known: The known passwords, used to blank secrets.
        """
        self.known = known
        self.logs = logs
        self.reader = reader
        self.library = library

    def __call__(self, file: str, source: str) -> Program:
        """Reads a program and checks it against its log, if any.

        A program with no log, or one that failed to read, is returned as read.

        Args:
            file: The file name of the program.
            source: The SAS source text of the program.

        Returns:
            The program as read, checked against its log when there is one.
        """
        program = self.reader(file, source)
        if file not in self.logs or program.failure:
            return program
        own = self.library.for_program(file) if self.library else None
        log = read_log(self.logs[file])
        return check(program, source, log, own, self.known)
