"""Which tables a name the program writes, as it is written, can be."""

import re

from sas_lineage.translator.steps import library_of

EVERYTHING = "*"
_NAME = r"[A-Za-z_]\w*"
_REFS = re.compile(rf"(?:&+{_NAME}\.?)+")
_DEFINED = re.compile(rf"%macro\s+({_NAME})\s*\(([^;]*)\)", re.I)
# code that may call a macro in a way the text does not show
_HIDDEN_CALLS = re.compile(r"\bcall\s+execute\b|\bdosubl\b|%&", re.I)


def filled(written: str, at: int, source: str) -> list[str]:
    """Lists the values a macro parameter reference can take.

    A parameter's default, or the value each call passes, is used where the
    text shows every value it can take. Otherwise `written` is returned
    unchanged.

    Args:
        written: The text to expand; only a bare macro parameter reference
            changes.
        at: Offset in `source` where `written` occurs.
        source: The SAS code holding the macro definition and its calls.

    Returns:
        The values in lower case, or `written` alone when they cannot all be
        known.
    """
    found = re.fullmatch(rf"&({_NAME})\.?", written)
    macro = found and _enclosing(source, at)
    if not macro:
        return [written]
    name, param = macro[1], found[1]
    default = re.search(
        rf"(?:^|,)\s*{param}\s*=([^,]*)", macro[2].strip(), re.I
    )
    set_again = re.search(
        rf"%let\s+{param}\s*=|\binto\s*:\s*{param}\b"
        rf"|symputx?\s*\(\s*['\"]{param}['\"]",
        source,
        re.I,
    )
    if not default or set_again or _HIDDEN_CALLS.search(source):
        return [written]
    values = []
    for call in re.finditer(rf"%{name}\b", source, re.I):
        if re.search(r"%macro\s*$|%mend\s*$", source[: call.start()], re.I):
            continue
        given = re.compile(r"\s*\(([^()]*)\)").match(source, call.end())
        if not given and source[call.end() :].lstrip().startswith("("):
            return [written]
        args = given[1] if given else ""
        if re.search(r"['\"]|\|\|", args):
            return [written]
        value = re.search(rf"(?:^|,)\s*{param}\s*=([^,]*)", args, re.I)
        values.append((value or default)[1].strip() or written)
    return [v.lower() for v in values] or [written]


def _enclosing(source: str, at: int) -> re.Match | None:
    """Finds the %macro statement whose body holds an offset.

    Args:
        source: The SAS code to search.
        at: Offset whose enclosing macro is wanted.

    Returns:
        The match of the enclosing %macro statement, or None when the offset
        lies outside any macro.
    """
    inside = None
    for found in re.finditer(r"%macro\b|%mend\b", source[:at], re.I):
        opens = found.group().lower() == "%macro"
        inside = _DEFINED.match(source, found.start()) if opens else None
    return inside


def may_be(written: str, library: str, table: str) -> bool:
    """Tells whether macro code can name the given library table.

    Any macro reference counts as a match. A part the code writes out must
    agree with the table name.

    Args:
        written: SAS code that may hold macro references and names.
        library: Library name, in lower case.
        table: Table name, in lower case.

    Returns:
        True when the code can name that table, False otherwise.
    """
    if "%" in written:
        return True
    parts = _REFS.split(written)
    first, last = parts[0], parts[-1]
    if "." in first:
        known, _, first = first.partition(".")
        if library_of(known) != library_of(library):
            return False
    elif "." in last:
        first = ""
    return table.startswith(first) and table.endswith(last.rpartition(".")[2])
