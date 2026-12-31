"""Writes whose table name does not settle, as the expander leaves them.

A reference or a function marker is still in the name. `unread_writes` reads
code that was not run, as it is written.

A read of a table such a name may be gets a Gap; a write no read takes up
is listed in the parse report. A name of which something is known also gets
a table row named by its pattern, with no columns or hops and a Gap for each
job that writes it: a target for those Gaps only, never matched against a
read.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import TYPE_CHECKING

from sas_lineage.parser.blocks import _mask_strings
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.parser.step_writes import (
    LIBRARY_OPTION,
    _outside_parentheses,
)
from sas_lineage.secrets import cut
from sas_lineage.translator import stand_in
from sas_lineage.translator.macros import (
    Held,
    expand,
    is_macro,
    run_time_calls,
)

if TYPE_CHECKING:
    from sas_lineage.translator.shared import Library

_REF = re.compile(r"&+[A-Za-z_]\w*\.?")
_WORD = r"(?:zq\d\dfn\w*|&+[A-Za-z_]\w*\.?|\w)+"
_NAME = rf"(?<![\w.&]){_WORD}(?:\.{_WORD})?"
# what a macro statement puts in front of the statement it runs
_LEADS = re.compile(
    r"^(?:\s*(?:%(?:if|else)\b.*?%then\b|%else\b|%do\b[^;]*?(?=$)|%end\b))+",
    re.I | re.S,
)
_DATA = re.compile(r"\s*data\b(?!\s*=)", re.I)
_SET = re.compile(r"\b(?:set|merge|update|modify)\s+(.*)", re.I | re.S)
_FROM = re.compile(rf"\b(?:from|join)\s+({_NAME})", re.I)
_CREATE = re.compile(
    rf"\s*(?:create\s+(?:table|view)|insert\s+into)\s+({_NAME})", re.I
)
_INPUT = re.compile(rf"\bdata\s*=\s*({_NAME})", re.I)
_OUTPUT = re.compile(rf"\b(?:out|base)\s*=\s*({_NAME})", re.I)
_DATASETS_LIBRARY = re.compile(
    rf"\s*proc\s+datasets\b.*?{LIBRARY_OPTION}({_WORD})", re.I | re.S
)
# A string, and the `n` that makes a name literal of it.
_STRING = re.compile(r"""('(?:[^']|'')*'|"(?:[^"]|"")*")(n\b)?""", re.I)
_CALL = re.compile(r"%([A-Za-z_]\w*)(\s*\([^;]*?\))?")
_MACRO = re.compile(r"%macro\b.*?%mend\b[^;]*;", re.I | re.S)


@dataclass(frozen=True)
class UnsettledWrite:
    """A write to a table name the code does not settle.

    `name` is `library.table` in lower case, with `*` where the code does not
    settle it. `counts` names the macro variables that set how often the
    enclosing `%do` runs, when the code does not set them. `loop` is the
    fingerprint of that loop. `rests_on` lists the macro variables written in
    the name.
    """

    job: str
    line: int
    call: str
    name: str
    """`library.table`, lower case, `*` where the code does not settle it."""
    inputs: tuple[str, ...]
    missing: str
    counts: tuple[str, ...] = ()
    """The names that say how often the `%do` around this write runs, when
    the code does not say them; `loop` is the fingerprint of that loop."""
    loop: str = ""
    rests_on: tuple[str, ...] = ()
    """The macro variables written in the name."""

    def may_be(self, library: str, table: str) -> bool:
        """Whether this write may land in library.table.

        A name of which nothing is known is no permanent table.

        Args:
            library: The library name to test against.
            table: The table name to test against.

        Returns:
            True when this write may land in library.table, read under this
            job; otherwise False.
        """
        own_library, _, own_table = self.name.partition(".")
        if own_table == "*" and library.lower() != "work":
            return False
        return fnmatchcase(library.lower(), own_library) and fnmatchcase(
            table.lower(), own_table
        )

    def report(self) -> dict:
        """The fields of this write as a plain dict.

        Returns:
            A dict with job, line, call, name, inputs as a list, and missing.
        """
        return {
            "job": self.job,
            "line": self.line,
            "call": self.call,
            "name": self.name,
            "inputs": list(self.inputs),
            "missing": self.missing,
        }


def unread_writes(
    job: str, line: int, call: str, texts: list[str]
) -> list[UnsettledWrite]:
    """Writes under an unsettled name, in code that was not read.

    Nothing is filled in. What the run knows may not hold where that code runs.

    Args:
        job: The job that holds the call.
        line: The line of the call.
        call: The statement as written.
        texts: The code of each candidate, as written.

    Returns:
        One write a name, told at `line`, with what any of the texts reads
        for it.
    """
    found: dict[tuple[str, str], dict[str, None]] = {}
    for text in texts:
        for _, name, inputs in _writes(text):
            pattern, missing = _pattern(name, _as_written)
            if missing:
                read = found.setdefault((pattern, missing), {})
                read.update(dict.fromkeys(_settled(inputs, _as_written)))
    said = cut(call, 100)
    return [
        UnsettledWrite(job, line, said, pattern, (*read,), missing)
        for (pattern, missing), read in found.items()
    ]


def _as_written(name: str) -> tuple[str]:
    """A `resolve` that fills in nothing.

    Args:
        name: A name with its references.

    Returns:
        The name, in the shape `resolve` answers in.
    """
    return (name,)


def unsettled_writes(
    job: str,
    code: str,
    library: Library,
    resolve: Callable[[str], tuple[str, bool]],
    given: Mapping[str, str] | None = None,
) -> list[UnsettledWrite]:
    """Lists the writes of code whose table name does not settle.

    Only writes whose name stays unsettled are returned, each once.

    Args:
        job: The name of the job the code belongs to.
        code: The SAS code to scan.
        library: The library the code runs under, passed to macro expansion.
        resolve: Function giving the value of a macro reference the run knows.
        given: Macro values known beforehand, keyed by name.

    Returns:
        The unsettled writes found, in the order they were first seen.
    """
    written = code.split("\n")
    found: dict[UnsettledWrite, None] = {}
    for text, lines, call, loops in _expanded(code, library, given):
        for line, name, inputs in _writes(text):
            pattern, missing = _pattern(name, resolve)
            if not missing:
                continue
            at = lines[min(line, len(lines) - 1)]
            said = call or " ".join(written[at - 1].split(";")[0].split())
            inner = [u for u in loops if u.first <= at <= u.last]
            found[
                UnsettledWrite(
                    job,
                    at,
                    cut(said, 100),
                    pattern,
                    tuple(dict.fromkeys(_settled(inputs, resolve))),
                    missing,
                    tuple(dict.fromkeys(n for u in inner for n in u.names)),
                    fingerprint(inner[0].text) if inner else "",
                    tuple(
                        r.strip("&.").lower()
                        for r in _REF.findall(name)
                        if not r.startswith("&zq")
                    ),
                )
            ] = None
    return list(found)


def fingerprint(loop: str) -> str:
    """Hash of a loop's code, without comments or white space.

    Args:
        loop: The code of one loop, comments and white space included.

    Returns:
        The first 12 hex digits of the SHA-256 of the loop's code, in lower
        case.
    """
    said = " ".join(blank_comments(loop, statement_start=True).split())
    return hashlib.sha256(said.lower().encode()).hexdigest()[:12]


def settled_names(
    code: str,
    library: Library,
    resolve: Callable[[str], tuple[str, bool]],
    given: Mapping[str, str] | None = None,
) -> dict[int, set[str]]:
    """Maps each source line to the names the code settles there.

    A name counts as settled when the code and the given macro values fix it
    with no unknown reference.

    Args:
        code: The SAS code to read.
        library: The library the code runs under, passed to macro expansion.
        resolve: Function giving the value of a macro reference the run knows.
        given: Macro values known beforehand, keyed by name.

    Returns:
        A dict from source line number to the set of settled library.table
        names written at that line.
    """
    found: dict[int, set[str]] = {}
    for text, lines, _, _ in _expanded(code, library, given):
        for line, name, _ in _writes(text):
            pattern, missing = _pattern(name, resolve)
            if not missing:
                at = lines[min(line, len(lines) - 1)]
                found.setdefault(at, set()).add(pattern)
    return found


def _expanded(
    code: str,
    library: Library,
    given: Mapping[str, str] | None = None,
) -> Iterator[tuple[str, tuple, str, tuple]]:
    """Yields the code expanded, then each macro call it reached.

    Each macro call the expander could not reach is expanded on its own, under
    the conditions it still holds.

    Args:
        code: The SAS code to expand.
        library: The library the code runs under, passed to macro expansion.
        given: Macro values known beforehand, keyed by name.

    Yields:
        Tuples of (text, lines, call, loops): the expanded text, the source
        line of each of its lines, the call that produced it (empty for the
        main code), and the loops the expander could not count (empty for a
        call).
    """
    held = Held(answered=given) if given else None
    made = expand(code, library, for_columns=True, held=held)
    yield made.text, made.lines, "", made.uncounted
    for line, text, call in run_time_calls(code, library).built:
        yield text, (line,) * (text.count("\n") + 1), call, ()
    definitions = "".join(m[0] + "\n" for m in _MACRO.finditer(code))
    done: set[str] = set()
    unreached = [
        (problem.first, statement, "")
        for problem in made.problems
        for statement in code.split("\n")[problem.first - 1 : problem.last]
    ]
    while unreached:
        at, statement, outer = unreached.pop()
        for call in _CALL.finditer(_MACRO.sub("", statement)):
            name = call[1].lower()
            if name in done or not is_macro(code, library, name):
                continue
            done.add(name)
            text = expand(
                f"{definitions}{call[0]}\n", library, for_columns=True
            ).text
            said = outer or call[0].strip()
            yield text, (at,) * (text.count("\n") + 1), said, ()
            # the calls that one still holds under its own conditions
            unreached.append((at, text, said))


def _qualifier(library: str) -> str:
    """A library as written in front of a table's name.

    Args:
        library: The libref or the reference that names it.

    Returns:
        `library` and its period; two after a reference, which takes the
        first as its own end.
    """
    library = library.rstrip(".")
    return library + (".." if re.search(r"&\w+$", library) else ".")


def _qualified(name: str, library: str) -> str:
    """A name of PROC DATASETS APPEND with the procedure's library.

    Args:
        name: The name as written.
        library: What `_qualifier` gave, or nothing.

    Returns:
        `name` behind `library`, unless it writes a libref of its own. A
        reference alone is taken for a member name.
    """
    return name if "." in _REF.sub("", name) else library + name


def _unquoted(found: re.Match) -> str:
    """A string of `_STRING`, or its name if a name literal has references.

    SAS resolves the references.

    Args:
        found: The match.

    Returns:
        The string as it is, or the name. Of a literal that is no plain name
        only its references are kept.
    """
    inner = found[1][1:-1]
    refs = _REF.findall(inner)
    if not (found[2] and found[1][0] == '"' and refs):
        return found[0]
    return inner if re.fullmatch(_WORD, inner) else "".join(refs)


def _writes(text: str) -> Iterator[tuple[int, str, list[str]]]:
    """Yields the table each step writes, with the names it reads.

    Writes to `_null_` are left out.

    Args:
        text: The SAS code to scan, comments included.

    Yields:
        Tuples of (line, name as written, names the step reads), one for each
        table a step writes.
    """
    text = _STRING.sub(_unquoted, blank_comments(text, statement_start=True))
    masked = _mask_strings(text)
    steps: list[tuple[list[tuple[int, str]], list[str]]] = [([], [])]
    at = 0
    library = ""
    for statement in masked.split(";"):
        body = _LEADS.sub("", statement)
        line = text.count("\n", 0, at + len(statement) - len(body.lstrip()))
        at += len(statement) + 1
        word = re.match(r"\s*(\w*)", body)[1].lower()
        if word in ("data", "proc", "create", "insert", "run", "quit"):
            steps.append(([], []))
            # RUN does not end PROC DATASETS
            if word != "run":
                own = _DATASETS_LIBRARY.match(body)
                library = _qualifier(own[1]) if own else ""
        writes, reads = steps[-1]
        if _DATA.match(body):
            listed = re.sub(r"\([^()]*(?:\([^()]*\))*[^()]*\)", " ", body)
            listed = _DATA.sub("", listed, count=1).split("/")[0]
            writes += [(line, n) for n in re.findall(_NAME, listed)]
        elif read := _SET.match(body.lstrip()):
            listed = re.sub(r"\([^()]*(?:\([^()]*\))*[^()]*\)", " ", read[1])
            reads += [
                n
                for n in re.findall(rf"{_NAME}(?!\s*=)(?![\w.&])", listed)
                if not n.isdigit()
            ]
        elif create := _CREATE.match(body):
            writes.append((line, create[1]))
        else:
            options = _outside_parentheses(body, body)
            outputs = _OUTPUT.findall(options)
            inputs = _INPUT.findall(options)
            if word == "append":
                outputs = [_qualified(n, library) for n in outputs]
                inputs = [_qualified(n, library) for n in inputs]
            writes += [(line, n) for n in outputs]
            reads += inputs
        reads += _FROM.findall(body)
    for writes, reads in steps:
        for line, name in writes:
            if name.lower() != "_null_":
                yield line, name, reads


def _pattern(
    name: str, resolve: Callable[[str], tuple[str, ...]]
) -> tuple[str, str]:
    """Turns a name into library.table with * for the unknown.

    Args:
        name: The table name as written, possibly with macro references.
        resolve: Function giving the value of a macro reference the run knows.

    Returns:
        A pair: the library.table pattern, and the text saying what is unknown
        in it (empty if nothing is).
    """
    if "&" in name:
        name = resolve(name)[0].rstrip(".")
    missing = [
        "a value made from data"
        if r.startswith("&zq")
        else f"the value of {r.rstrip('.')}"
        for r in _REF.findall(name)
    ]
    if why := stand_in.unknown_call(name):
        missing.append(why)
    parts = _REF.sub("*", stand_in._MARKER.sub("*", name)).lower()
    library, _, table = parts.rpartition(".")
    # a value with a libref of its own wins over the procedure's
    library = library.rpartition(".")[2]
    table = re.sub(r"\*+", "*", table)
    return f"{library or 'work'}.{table}", "; ".join(dict.fromkeys(missing))


def _settled(
    names: list[str], resolve: Callable[[str], tuple[str, ...]]
) -> Iterator[str]:
    """Yields each name the code settles, as library.table.

    Names with an unknown part are skipped.

    Args:
        names: The names a step reads, as written.
        resolve: Function giving the value of a macro reference the run knows.

    Yields:
        Each settled name as a library.table pattern.
    """
    for name in names:
        pattern, missing = _pattern(name, resolve)
        if not missing:
            yield pattern
