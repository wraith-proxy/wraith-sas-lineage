"""Where ENDSAS stops a program."""

from __future__ import annotations

import re
from typing import NamedTuple

from sas_lineage.parser.step_writes import StepWrite
from sas_lineage.translator import macros
from sas_lineage.translator.shared import Library
from sas_lineage.translator.statements import (
    split_blocks,
    split_statements,
    without_comments,
)

MAY_STOP = "ENDSAS may have stopped SAS before this step"
_STATEMENT = re.compile(r"endsas\s*;?", re.I)
# at the end of a statement, so after any `if ... then` or macro call
_ENDS = re.compile(r"(?<![\w.&%])endsas\s*;?$", re.I)
_STRING = re.compile(r"""'[^']*'|"[^"]*\"""")
_OPENS = re.compile(r"%(?:do|macro)\b", re.I)
# the text it is given runs as SAS once the step ends
_EXECUTED = re.compile(r"\bcall\s+execute\b.*\bendsas\b", re.I | re.S)
_CLOSES = re.compile(r"%m?end\b", re.I)
# an ENDSAS between these goes to the server session of SAS/CONNECT
_REMOTE = re.compile(r"(end)?rsubmit\b", re.I)
_DEFINED = re.compile(r"%(macro|mend)\b", re.I)
# what may run steps that are written elsewhere
_CALLS = re.compile(
    r"%(?!(?:let|put|if|then|else|do|to|by|while|until|end|macro|mend|global"
    r"|local|goto|return|abort|sysfunc|qsysfunc|sysevalf|eval|str|nrstr"
    r"|quote|bquote|nrbquote|superq|unquote|upcase|lowcase|scan|qscan|substr"
    r"|qsubstr|index|length|trim|left)\b)[a-z_]\w*",
    re.I,
)


class Stop(NamedTuple):
    """Where a program stops under ENDSAS, and where that is in doubt.

    Attributes:
        code: What SAS runs: blank after an ENDSAS that is certain.
        doubted_after: The line from which it is not known whether SAS goes
            on, or None when it is certain.
    """

    code: str
    doubted_after: int | None


def _code_of(text: str) -> str:
    """The text with comments and string contents removed.

    Args:
        text: The SAS text to clean.

    Returns:
        The stripped text, with each string literal emptied.
    """
    return _STRING.sub("''", without_comments(text)).strip()


def apply(code: str, library: Library) -> Stop:
    """Cut a program at the ENDSAS that stops it, if one is certain.

    Macros and includes may bring an ENDSAS in, so the drawn texts are
    checked too. The result says where the program is still in doubt.

    Args:
        code: The program's code.
        library: The shared macros and folder the program is read from.

    Returns:
        The code SAS runs, and the line from which it is in doubt.
    """
    # an %include or a called macro may bring one in
    drawn = library.texts_used(code, library.here)
    if not any("endsas" in t.lower() for t in [code, *drawn]):
        return Stop(code, None)
    statements = split_statements("", code)
    between = {
        b.statements[0].index
        for b in split_blocks(statements)
        if b.kind == "open"
    }
    depth = at = 0
    remote = False
    for s in statements:
        at = code.index(s.text, at) + len(s.text)
        text = _code_of(s.text)
        if sent := _REMOTE.match(text):
            remote = not sent[1]
        ends = _STATEMENT.fullmatch(text)
        if ends and not depth and not remote and s.index in between:
            code = code[:at] + re.sub(r"[^\r\n]", " ", code[at:])
            statements = statements[: s.index]
            break
        depth += len(_OPENS.findall(text)) - len(_CLOSES.findall(text))
    written = [s for s in statements if _mentions(s.text)]
    # where it is written here, or else the whole program
    first = written[0].line if written else None
    if any(_mentions(t) for t in drawn):
        first = 1
    return Stop(code, _doubted(code, first, library))


def _mentions(text: str) -> bool:
    """Whether the text names ENDSAS or runs code that does.

    Args:
        text: The SAS text to check.

    Returns:
        True when ENDSAS appears outside strings or in a CALL EXECUTE.
    """
    return "endsas" in _code_of(text).lower() or _executes(text)


def _executes(text: str) -> bool:
    """Whether the text hands ENDSAS to CALL EXECUTE.

    Args:
        text: The SAS text to check.

    Returns:
        True when a CALL EXECUTE statement is followed by an ENDSAS.
    """
    return any(
        _EXECUTED.search(without_comments(s.text))
        for s in split_statements("", text)
    )


def _doubted(code: str, first: int | None, library: Library) -> int | None:
    """Where the macro language may leave an ENDSAS out or bring one in.

    A definition brings one in at lines that are not where it runs.

    Args:
        code: The program's code.
        first: The first line where ENDSAS is written, or None.
        library: The shared macros and folder the program is read from.

    Returns:
        The earliest line from which it is not known whether SAS goes on,
        or None when that is certain.
    """
    found = []
    worked = macros.expand(code, library, for_columns=True)
    if worked.problems and first is not None:
        found.append(first)
    line = 0
    for s in split_statements("", worked.text):
        line = max(line, worked.lines[s.line - 1] if worked.lines else s.line)
        if _ENDS.search(_code_of(s.text)) or _executes(s.text):
            found.append(line)
            break
    return min(found, default=None)


def doubt(writes: list[StepWrite], path: str, code: str, after: int) -> None:
    """A Gap on all that may be written once line `after` has run.

    A step written in a macro or another file runs where it is called.

    Args:
        writes: The tables the steps write. Their columns get the Gap.
        path: The file the program is read from.
        code: The program's code.
        after: The line from which SAS may have stopped.
    """
    rest = "\n".join(code.splitlines()[after - 1 :])
    called_later = bool(_CALLS.search(without_comments(rest)))
    defined = _definitions(code)
    for write in writes:
        place = write.location
        elsewhere = (
            place is None
            or place.path != path
            or any(place.start_line in lines for lines in defined)
        )
        if not (called_later if elsewhere else place.start_line >= after):
            continue
        columns = write.traced | write.made | write.kept
        write.broken.update(dict.fromkeys(columns, MAY_STOP))
        if not columns:
            write.unlisted = MAY_STOP


def _definitions(code: str) -> list[range]:
    """The lines of each macro definition.

    A definition never closed goes on to the end of the code.

    Args:
        code: The program's code.

    Returns:
        The line ranges of the macro definitions.
    """
    found, opened = [], []
    for s in split_statements("", code):
        for word in _DEFINED.findall(_code_of(s.text)):
            if word.lower() == "macro":
                opened.append(s.line)
            elif opened:
                found.append(range(opened.pop(), s.line + 1))
    end = len(code.splitlines()) + 1
    return found + [range(line, end) for line in opened]
