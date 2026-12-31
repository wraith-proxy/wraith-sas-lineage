"""Each `ods output` name that its PROC never makes is dropped first.

These are the PROC FREQ, MEANS, SUMMARY, UNIVARIATE and CORR, as the SAS
documentation has it. SAS writes no such table, so the name is taken out before
the program is read. A table of that name made earlier stays as it was. What
cannot be told stays in.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from sas_lineage.parser.blocks import _mask_strings
from sas_lineage.parser.report_columns import (
    CURVES,
    FREQ_NAMES,
    ODS_HISTOGRAM,
    ODS_UNIVARIATE,
)
from sas_lineage.parser.sql_tokeniser import blank_comments

_ODS = re.compile(r"ods\s+output\b", re.I)
_BRACKETS = r"\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)"
_PAIR = re.compile(
    rf"(\w+)\s*(?:{_BRACKETS})?\s*=\s*[\w.&]+(?:\s*{_BRACKETS})?"
)
# a macro statement may give or keep back an option
_CONDITIONAL = re.compile(r"%(?:if|then|else|do)\b", re.I)
# a macro statement that brings in no step
_NO_STEP = re.compile(r"%(?:let|put|global|local|if|else|do|end)\b", re.I)
_CURVE = re.compile(rf"\b([a-z]+)\b\s*({_BRACKETS})?", re.I)

Why = Callable[[str, bool], str]
"""Why the step makes no table of this ODS name, empty where it may.
The flag tells that the name was read whole."""

# every ODS table of these procedures; other procedures are not judged by name
_MADE = {
    "FREQ": FREQ_NAMES,
    "MEANS": frozenset({"summary"}),
    "SUMMARY": frozenset({"summary"}),
}


def without_unmade(code: str) -> tuple[str, list[str]]:
    """Blanks ods output pairs for tables a step does not make.

    Each ods output statement that names a table the PROC step will not write
    is blanked, so lineage does not count a table that is never made.
    Statements that persist a table are kept, since later steps may write it.

    Args:
        code: The SAS code to check, possibly with several steps and macro
            calls.

    Returns:
        The code with the unwritten ods output pairs blanked in place, and one
        reason for each pair blanked.
    """
    bare = _mask_strings(blank_comments(code, statement_start=True))
    if not re.search(r"\bods\s+output\b", bare, re.I):
        return code, []
    out = list(code)
    said: list[str] = []
    sent: list[tuple[int, str]] = []  # `ods output` statements and where
    step: list[str] = []
    # a macro call, %include or macro border, after which the PROC that is
    # seen next need not be the one that runs next
    called = False

    def close() -> None:
        """Blanks the pending ods output statements of the step.

        Only a PROC step with no conditional statement is checked. The pending
        statements are cleared afterwards either way.
        """
        if not step or not re.match(r"proc\b", step[0], re.I):
            return
        if not any(map(_CONDITIONAL.search, step)):
            why = _reasons(step, named=not called)
            for start, statement in sent:
                said.extend(_blank(out, code, start, statement, why))
        sent.clear()

    for found in re.finditer(r"[^;]+", bare):
        statement = found[0].strip()
        if not statement:
            continue
        word = re.match(r"\w*", statement)[0].lower()
        if word in ("proc", "data", "run", "quit"):
            close()
            step = [statement] if word in ("proc", "data") else []
            called = called and bool(sent)
        elif _ODS.match(statement):
            start = found.start() + len(found[0]) - len(found[0].lstrip())
            called = called and bool(step or sent)
            sent.append((start, statement))
        else:
            if statement[0] == "%" and not _NO_STEP.match(statement):
                called = True
            if step:
                step.append(statement)
    close()
    return "".join(out), said


def _blank(
    out: list[str], code: str, start: int, statement: str, why: Why
) -> list[str]:
    """Blanks the unwritten pairs of one ods output statement.

    A PERSIST statement is left alone because a later step may write the table.
    A pair that cannot be read keeps its whole statement, so no table is
    dropped by mistake.

    Args:
        out: Characters of the whole code, changed in place.
        code: The whole code that out was made from.
        start: Where the ods output statement begins in code.
        statement: The ods output statement, without its closing semicolon.
        why: Gives the reason a table name writes nothing, or an empty string.

    Returns:
        One message for each pair blanked, giving its name and the reason.
    """
    head = _ODS.match(statement).end()
    pairs = list(_PAIR.finditer(statement, head))
    # PERSIST keeps the pair for later steps, which may make the table
    if re.search(r"\bpersist\b", statement, re.I):
        return []
    judged = [(p, why(p[1].lower(), _is_whole(statement, p))) for p in pairs]
    dropped = [(p, reason) for p, reason in judged if reason]
    said = [
        f"`ods output {code[start + p.start() : start + p.end()]}` writes "
        f"nothing: {reason}"
        for p, reason in dropped
    ]
    spans = [p.span() for p, _ in dropped]
    rest = statement
    for first, end in reversed(spans):
        rest = rest[:first] + rest[end:]
    # a pair that was not read, such as a quoted name, keeps the statement
    if dropped and "=" not in rest:
        spans = [(0, len(statement))]
    for first, end in spans:
        for i in range(start + first, start + end):
            if out[i] != "\n":
                out[i] = " "
    return said


def _is_whole(statement: str, pair: re.Match[str]) -> bool:
    """Whether a name starts a whole word in a statement.

    A name that is the tail of a path, a name literal or a macro name is not a
    table name of its own.

    Args:
        statement: The ods output statement that holds the pair.
        pair: The match of the table name within the statement.

    Returns:
        True when the name stands alone as a word, not after a dot or inside a
        longer token.
    """
    before = statement[: pair.start()]
    return before[-1:].isspace() and not before.rstrip().endswith(".")


def _words(text: str) -> set[str]:
    """The lowercase words of text outside brackets.

    Text inside parentheses is removed first, so option values do not count as
    option names. Names followed by an equals sign or part of a dotted path are
    left out.

    Args:
        text: The option text of a SAS statement or PROC step.

    Returns:
        The set of lowercase names found outside brackets.
    """
    while text != (text := re.sub(r"\([^()]*\)", " ", text)):
        pass
    return set(re.findall(r"(?<![=\w.&])[a-z_]\w*(?!\s*=|\w)", text.lower()))


def _reasons(step: list[str], *, named: bool) -> Why:
    """Reasons a PROC step writes no table of a given name.

    The checker is built from the PROC's options, and from its known ODS tables
    when the step is certain to be the one that runs.

    Args:
        step: The PROC statement followed by the statements of its step.
        named: Whether the PROC is known to be the step that runs next, not one
            reached after a macro call.

    Returns:
        A function that gives the reason a table name writes nothing, or an
        empty string.
    """
    proc = re.match(r"proc\s+(\w+)", step[0], re.I)
    proc = proc[1].upper() if proc else ""
    options = _option_reasons(step, proc)
    made = _MADE.get(proc) if named else None

    def why(name: str, whole: bool) -> str:
        """Reason a table name writes nothing, given PROC options.

        A whole-word name that the PROC does not make is reported when no
        option has already given a reason.

        Args:
            name: The table name in lowercase.
            whole: Whether the name stands alone as a word in the statement.

        Returns:
            The reason the name writes nothing, or an empty string.
        """
        reason = options(name)
        if not reason and whole and made and name not in made:
            return f"PROC {proc} makes no ODS table of this name"
        return reason

    return why


def _option_reasons(step: list[str], proc: str) -> Callable[[str], str]:
    """Reasons from the options of one PROC step.

    Options that stop a PROC printing, such as NOPRINT, or that a statement
    needs before it makes a table are checked here.

    Args:
        step: The PROC statement followed by the statements of its step.
        proc: The PROC name in upper case, or an empty string when it is not
            known.

    Returns:
        A function that gives the reason a table name writes nothing, or an
        empty string.
    """
    head = step[0]
    asked = _words(head)
    quiet = "noprint" in asked
    if quiet and proc in ("FREQ", "CORR", "MEANS", "SUMMARY"):
        return lambda name: f"PROC {proc} NOPRINT turns ODS off"
    if proc == "SUMMARY" and "print" not in asked:
        return lambda name: "PROC SUMMARY prints no table without PRINT"
    if proc == "CORR":
        partial = any(re.match(r"partial\b", s, re.I) for s in step)
        return lambda name: (
            "PROC CORR has no PARTIAL statement"
            if "partial" in name and not partial
            else ""
        )
    if proc == "UNIVARIATE":
        return _univariate(step, quiet)
    return lambda name: ""


def _univariate(step: list[str], quiet: bool) -> Callable[[str], str]:
    """Reasons UNIVARIATE tables are not written.

    NOPRINT of the PROC statement keeps back the tables of its own statistics,
    not those of HISTOGRAM. Bins, HistogramBins and fitted-curve tables each
    depend on their own options.

    Args:
        step: The PROC UNIVARIATE statement followed by the statements of its
            step.
        quiet: Whether the PROC statement has NOPRINT.

    Returns:
        A function that gives the reason a table name writes nothing, or an
        empty string.
    """
    fitted: list[bool] = []  # per curve: are its tables printed
    binned = counted = False  # MIDPERCENTS after a curve, and by itself
    for statement in step[1:]:
        if not re.match(r"histogram\b", statement, re.I):
            continue
        options = statement.partition("/")[2]
        own = _words(options)
        counted = counted or "midpercents" in own
        for name, given in _CURVE.findall(options):
            if name.lower() not in CURVES:
                continue
            given = set(re.findall(r"[a-z_]\w*", given.lower()))
            printed = "noprint" not in own | given
            fitted.append(printed)
            binned = binned or (printed and "midpercents" in given)

    def why(name: str) -> str:
        """Reason a UNIVARIATE table name writes nothing.

        The reason depends on NOPRINT, on MIDPERCENTS, and on whether any
        fitted curve prints its table.

        Args:
            name: The table name in lowercase.

        Returns:
            The reason the name writes nothing, or an empty string.
        """
        if quiet and name in ODS_UNIVARIATE:
            return "PROC UNIVARIATE NOPRINT prints no table of statistics"
        if name == "bins" and not binned:
            return (
                "SAS makes Bins only with MIDPERCENTS in brackets after a "
                "curve of HISTOGRAM that has no NOPRINT"
            )
        if name == "histogrambins" and not counted:
            return "SAS makes HistogramBins only with MIDPERCENTS"
        if name in ODS_HISTOGRAM and fitted and not any(fitted):
            return "NOPRINT of HISTOGRAM prints no table of a fitted curve"
        return ""

    return why
