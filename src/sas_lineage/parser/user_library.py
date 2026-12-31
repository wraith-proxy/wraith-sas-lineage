"""With a USER library set, a one-level name is in it and not in WORK.

The name is written out in the job's code, from the setting statement on,
so that every reader sees one `lib.table`. Lines do not move.
"""

import re
from collections.abc import Iterator

from sas_lineage.parser.as_written import Edits, edited
from sas_lineage.parser.blocks import (
    _mask_datalines,
    _mask_strings,
    _strip_comments,
)

_SETS = re.compile(
    r"\s*(?:options\b.*?\buser\s*=\s*|libname\s+(?=user\b))", re.I | re.S
)
_VALUE = re.compile(r"(['\"]?)([a-z_]\w*)\1(?![\w.&%/\\])", re.I)
# A name of one level, or the `&` that hides one.
_NAME = re.compile(r"(?<![\w.&%])(?:[a-z_]\w*|&+\w+\.?)+(?![\w.])", re.I)
_OPTION = re.compile(
    r"\b(?:data|out|outest|outstat|outsum|outmodel|base|new|compare|cntlin"
    r"|cntlout|view)\s*=\s*",
    re.I,
)
_READS = re.compile(
    r"(?:\A|\bthen\b|\belse\b|:)\s*(?:set|merge|update|modify)\b(?!\s*=)",
    re.I,
)
_SQL = re.compile(
    r"(?:\A\s*update|\bfrom|\bjoin|\binsert\s+into|\bdelete\s+from"
    r"|\b(?:drop|create)\s+(?:table|view)|\b(?:alter|describe)\s+table"
    r")\s+",
    re.I,
)
_LIKE = re.compile(r"\A\s*create\s+table\s+[\w.]+\s+like\s+", re.I)
# `, b` or ` as x, b`: the next table of a list.
_NEXT = re.compile(r"(?:\s+(?:as\s+)?[a-z_]\w*)?\s*,\s*", re.I)
_HASH = re.compile(r"\bdataset\s*:\s*(['\"])\s*", re.I)
_PASSED = re.compile(r"\b(?:connection\s+to\s+\w+|execute)\s*\(", re.I)
# Code made elsewhere, which nothing here rewrites.
_ELSEWHERE = re.compile(
    r"%(?!(?:let|put|global|local|if|then|else|do|end|macro|mend|return"
    r"|goto|str|nrstr|quote|bquote|nrbquote|superq|sysfunc|qsysfunc"
    r"|sysevalf|eval|scan|qscan|substr|qsubstr|upcase|lowcase|index|length"
    r"|symexist|sysget|unquote)\b)[a-z_]|\bproc\s+datasets\b"
    r"|\bcall\s+execute\b|\A\s*ods\s+output\b",
    re.I,
)
_NOT_TABLES = frozenset({"_null_", "_data_", "_last_", "_all_", "connection"})
_NO_TABLES = frozenset({"options", "connect", "disconnect"})


def qualify(code: str) -> tuple[str, bool]:
    """Qualifies one-level table names with their library.

    Args:
        code: The SAS code to qualify.

    Returns:
        The code with its one-level table names written out, and whether some
        name after a USER setting could not be read.
    """
    edits, unsure = qualifications(code)
    return edited(code, edits), unsure


def qualifications(code: str) -> tuple[Edits, bool]:
    """Lists the library prefixes qualify writes into code.

    Args:
        code: The SAS code to inspect.

    Returns:
        The insertions to make in code, and whether some name after a USER
        setting could not be read.
    """
    masked = _mask_datalines(_mask_strings(_strip_comments(code)))
    library, unsure, step = "", False, ""
    inserts: dict[int, str] = {}
    start = 0
    for end in [m.start() for m in re.finditer(";", masked)] + [len(code)]:
        text = masked[start:end]
        words = text.lower().split(None, 2) + ["", ""]
        sets = _SETS.match(text)
        if sets:
            library, known = _setting(code[start + sets.end() : end])
            unsure |= not known
        elif words[0] == "proc":
            step = words[1]
        elif words[0] in ("data", "quit", "run"):
            step = "data" if words[0] == "data" else ""
        if library and not sets and words[0] not in _NO_TABLES:
            unsure |= bool(_ELSEWHERE.search(text))
            # A macro statement's `out=x` is a value, not a table.
            found = [] if words[0].startswith("%") else _names(text, step)
            for at, name in found:
                if "&" in name:
                    unsure = True
                elif name.lower() not in _NOT_TABLES:
                    inserts[start + at] = f"{library}."
            for hashed in _HASH.finditer(code, start, end):
                name = _NAME.match(code, hashed.end())
                if name and masked[hashed.start()] != " ":
                    inserts[name.start()] = f"{library}."
        start = end + 1
    return [(at, at, inserts[at]) for at in sorted(inserts)], unsure


def _setting(value: str) -> tuple[str, bool]:
    """Reads the library a LIBNAME setting points to.

    Args:
        value: The text after the setting keyword, up to the statement end.

    Returns:
        The library, empty for WORK and USER CLEAR, and whether the setting was
        read.
    """
    if re.match(r"user\b", value, re.I):  # a LIBNAME for USER
        clear = re.match(r"user\s+(?:clear\b|_all_)", value, re.I)
        return ("" if clear else "USER"), True
    found = _VALUE.match(value)
    if not found:
        return "", False
    name = found[2].upper()
    return ("" if name == "WORK" else name), True


def _names(text: str, step: str) -> Iterator[tuple[int, str]]:
    """Yields the one-level table names in one statement.

    Args:
        text: The statement text, with comments and strings masked.
        step: The kind of step the statement is in, such as data, sql or copy.

    Yields:
        (offset, name) of each one-level table name of the statement.
    """
    flat = _outside_brackets(text)
    head = re.match(r"\s*data\b(?!\s*=)", flat, re.I)
    verb = head or (step == "data" and _READS.search(flat))
    if verb:
        stop = flat.find("/", verb.end()) if head else -1
        stop = stop if stop >= 0 else len(flat)
        for found in _NAME.finditer(flat, verb.end(), stop):
            before = flat[: found.start()].rstrip()
            after = flat[found.end() :].lstrip()
            if not before.endswith("=") and not after.startswith("="):
                yield found.start(), found[0]
    if step != "copy":  # its `out=` is a library
        for option in _OPTION.finditer(text):
            if name := _NAME.match(text, option.end()):
                yield name.start(), name[0]
    if step != "sql":
        return
    text = _without_passed(text)
    like = _LIKE.match(text)
    for clause in [*([like] if like else []), *_SQL.finditer(text)]:
        at = clause.end()
        while name := _NAME.match(text, at):
            yield name.start(), name[0]
            at = name.end()
            more = _NEXT.match(_outside_brackets(text[at:]))
            if not more:
                break
            at += more.end()


def _outside_brackets(text: str) -> str:
    """Blanks text inside parentheses, keeping line breaks.

    Args:
        text: The statement text to blank.

    Returns:
        The text with bracketed parts blanked, line breaks kept.
    """
    out, depth = [], 0
    for char in text:
        depth += char == "("
        out.append(" " if depth and char != "\n" else char)
        depth -= char == ")"
    return "".join(out)


def _without_passed(text: str) -> str:
    """Blanks SQL that a database runs itself.

    A database runs what it is passed, so its names are not SAS's.

    Args:
        text: The statement text to blank in.

    Returns:
        The text with what a database runs blanked.
    """
    for found in _PASSED.finditer(text):
        depth, at = 1, found.end()
        while at < len(text) and depth:
            depth += (text[at] == "(") - (text[at] == ")")
            at += 1
        text = text[: found.end()] + " " * (at - found.end()) + text[at:]
    return text
