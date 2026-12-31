"""One program's statements in order, with its `%let` values filled in.

Macro variables its own `%let`s give are filled in. Each statement says whether
it is sure to run. For what a table is and what a row of it stands for:
`descriptions`, `grain`.

A name that cannot be filled in stays as written. A macro body is read
where it stands, and marked: nobody knows from there that it runs.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import NamedTuple

from sas_lineage.parser.log_resolver import unquote_macro
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.translator.statements import split_statements


class Walked(NamedTuple):
    """One statement of walked code, with its comments and scope.

    text is the statement without comments or its closing semicolon. comment
    holds the comments just above it, joined on one line. macro names the
    enclosing macro, or is empty in open code. sure is false under %if, %else
    or %do, where the statement may not run.
    """

    text: str  # no comments, no closing `;`
    comment: str  # the comments just above it, on one line
    macro: str  # the macro whose body it is in; "" in open code
    sure: bool  # false under `%if` or `%do`


_VARIABLE = re.compile(r"&(\w+)\.?")
_LET = re.compile(r"%let\s+(\w+)\s*=(.*)$", re.I | re.S)
_THEN = re.compile(r"%(?:then|else)\b\s*", re.I)
_WRITES = re.compile(
    r"(?:data\s+(?!=)|create\s+(?:table|view)\s+|.*?\bout\s*=\s*)"
    r"((?:\w+\.)?\w+)",
    re.I | re.S,
)


def walk(code: str) -> Iterator[Walked]:
    """Yields SAS statements with their macro values applied.

    Tracks %let values, %macro scopes and %do blocks so that macro-driven code
    can be followed. Statements under conditional or loop code are marked as
    not certain. A data step that writes a table sets SYSLAST, unless it is
    inside a macro or writes to _NULL_.

    Args:
        code: the SAS source to walk.

    Yields:
        each statement in source order, as a Walked.
    """
    values: dict[str, str] = {}
    macros: list[str] = []
    blocks = 0  # open `%do`s
    above = ""  # comments of the statements not yet given

    def filled(text: str) -> str:
        """Replaces macro variable references with their known values.

        A value may refer to another macro variable, so substitution repeats up
        to three times, as far as SAS would follow it. References with no known
        value are left as written.

        Args:
            text: the code that may contain macro variable references.

        Returns:
            the text with known macro values substituted.
        """

        def value(found: re.Match) -> str:
            """Gives a macro reference's known value, or the reference.

            Args:
                found: the match of a macro variable reference; group 1 is its
                    name, which is looked up in upper case.

            Returns:
                the value stored under that name, or the matched text
                unchanged.
            """
            return values.get(found[1].upper(), found[0])

        # A value can name another, as far as SAS would follow it.
        for _ in range(3):
            text = _VARIABLE.sub(value, text)
        return text

    for statement in split_statements("", code):
        above = f"{above} {statement.comment}".strip()
        text = blank_comments(statement.text, statement_start=True)
        text = text.strip().rstrip(";").strip()
        lower = text.lower()
        if not text:
            continue
        if found := re.match(r"%macro\s+(\w+)", lower):
            macros.append(found[1])
            continue
        if lower.startswith("%mend"):
            macros = macros[:-1]
            continue
        conditional = bool(re.match(r"%(if|else)\b", lower))
        if conditional and (then := _THEN.search(text)):
            text = text[then.end() :]
            lower = text.lower()
        if lower.startswith("%do"):
            blocks += 1
            continue
        if lower.startswith("%end"):
            blocks = max(blocks - 1, 0)
            continue
        sure = not blocks and not conditional
        if found := _LET.match(text):
            name = found[1].upper()
            if sure and not macros:
                values[name] = filled(unquote_macro(found[2].strip()))
            else:
                values.pop(name, None)
            continue
        text = filled(text).strip()
        if not text:  # `%else;`, or a variable that holds nothing
            continue
        if not macros and (made := _WRITES.match(text)):
            if made[1].lower() != "_null_":
                values["SYSLAST"] = made[1]
        yield Walked(text, above, macros[-1] if macros else "", sure)
        above = ""
