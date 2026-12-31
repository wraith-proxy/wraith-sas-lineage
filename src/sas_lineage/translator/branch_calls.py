"""The macros called in the branches of a `%if` that cannot be decided."""

import re

from sas_lineage.translator import macros

_SET = re.compile(r"%(?:let|do)\s+([^=;]+?)\s*=", re.I)
_DEFINITION = re.compile(r"%macro\b.*?%mend\b", re.I | re.S)
# where a statement can start, so that what a call gives stands on its own
_STARTS = re.compile(r"(;|%then|%else)\s*$", re.I)


def copy(
    expander: macros.Expander,
    text: str,
    i: int,
    end: int,
    line0: int,
    why: str,
) -> bool:
    """Copies an %if construct with its macro calls expanded.

    It copies the construct at text[i:end], so a step it writes keeps the same
    problem as one written there.

    Args:
        expander: The expander that writes the output and tracks the program's
            macros.
        text: The program source text.
        i: Start position of the %if construct in text.
        end: End position of the construct in text.
        line0: Line number that text starts on.
        why: The reason recorded with the problem for the copied lines.

    Returns:
        True if the construct was copied. Otherwise False, with nothing
        written, when no branch calls a macro or a call ends after the
        construct.
    """
    code = macros._code_only(text)
    defined = [m.span() for m in _DEFINITION.finditer(code, i, end)]
    # the branch may or may not set these, before or after a call
    for found in _SET.finditer(code, i, end):
        if _within(found, defined):
            continue
        if re.fullmatch(macros.NAME, found[1]):
            expander.hold(found[1], None)
        else:
            expander.lose(found[1])
    calls = _calls(expander, text, code, i, end, defined)
    if not calls or any(_leaves(expander, text, c, end) for c in calls):
        return False
    first = len(expander.out.lines)
    done = i
    for call in calls:
        if call.start() < done:
            continue  # inside the arguments of the call before
        before = code[done : call.start()]
        if not (_STARTS.search(before) or done > i and not before.strip()):
            continue
        expander.copy_steps(text, done, call.start(), line0)
        if before.rstrip().lower().endswith(("%then", "%else")):
            # else the first step the macro writes is not read as one
            expander.copy(";", text, call.start(), line0)
        expander.follow()
        done = _expand(expander, text, call.start(), line0)
    expander.copy_steps(text, done, end, line0)
    if not text[i:end].rstrip().endswith(";"):
        expander.copy(";", text, end, line0)  # else the next step is lost
    expander.problems.append(
        macros.Problem(first, len(expander.out.lines), why)
    )
    return True


def _within(found: re.Match, spans: list[tuple[int, int]]) -> bool:
    """Tells whether a match starts inside any given span.

    Args:
        found: The match to test.
        spans: Start and end positions of the spans to check.

    Returns:
        True if the match starts inside one of the spans.
    """
    return any(a <= found.start() < b for a, b in spans)


def _leaves(
    expander: macros.Expander, text: str, call: re.Match, end: int
) -> bool:
    """Tells if a call's arguments run past the block's end.

    A quoted %end in the arguments was taken for the one that closes the block.

    Args:
        expander: The expander that reads the macro arguments.
        text: The program source text.
        call: The match of the macro call.
        end: The position where the construct ends.

    Returns:
        True when the call's arguments go on after end.
    """
    at = call.end()
    return text.startswith("(", at) and not (
        0 <= expander.paren_end(text, at) < end
    )


def _calls(
    expander: macros.Expander,
    text: str,
    code: str,
    i: int,
    end: int,
    defined: list,
) -> list:
    """Finds macro calls in an %if's branches, not its condition.

    Only macros the program defines and that are not already running are kept.

    Args:
        expander: The expander that holds the program's macros and state.
        text: The program source text.
        code: The program text with only its code kept.
        i: Start position of the %if construct.
        end: End position of the construct.
        defined: Spans of macro definitions, which are skipped.

    Returns:
        The matching calls, or an empty list if the branches cannot be read.
    """
    found = macros.CALL.match(text, i)
    try:
        _, yes, no, _ = expander.if_parts(text, found.end())
    except macros.Unsupported:
        return []
    return [
        call
        for start, stop, _ in filter(None, (yes, no))
        for call in macros.CALL.finditer(code, start, stop)
        if call[1].lower() in expander.macros
        and call[1].lower() not in expander.running
        and not _within(call, defined)
    ]


def _expand(expander: macros.Expander, text: str, at: int, line0: int) -> int:
    """Expands a call whose effect on later code is unknown.

    It may not run, so what it sets is not known to what comes after it, the
    next call of the branch too.

    Args:
        expander: The expander that expands the call and tracks the program's
            state.
        text: The program source text.
        at: Position of the call to expand in text.
        line0: Line number that text starts on.

    Returns:
        The end position of the expanded call.
    """
    scopes = [dict(scope) for scope in expander.scopes]
    defined, doubts = dict(expander.macros), dict(expander.doubts)
    jumped = expander.jumped
    end = expander.percent(text, at, line0)
    expander.follow()
    for scope, old in zip(expander.scopes, scopes):
        for name, value in scope.items():
            if old.get(name) != value:
                why = macros.NOT_FOLLOWED.format(name)
                scope[name] = macros.Value("", macros.Source(name, why=why))
    expander.macros, expander.doubts = defined, doubts
    expander.jumped = jumped
    return end
