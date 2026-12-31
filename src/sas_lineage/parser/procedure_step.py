"""A parsed procedure step and the table it reports.

It also says how the options that name that table are read. Both readers
of procedure output use it.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import NamedTuple

from sas_lineage.parser.blocks import _mask_strings
from sas_lineage.parser.extractors.proc_reshape import Options, options_after
from sas_lineage.parser.typed_values import Typed, typed_table
from sas_lineage.parser.user_library import _outside_brackets
from sas_lineage.translator.steps import library_of

Name = tuple[str, str]  # (LIBRARY, NAME)

Shape = Callable[[Name], list[str] | None]
"""Every column of a table, None where they are not all known."""

PROC = re.compile(r"proc\s+(\w+)", re.I)


@dataclass
class Report:
    """One output table, with what each of its columns is computed from.

    Each column of `columns` maps to the `(input column, what is done to it)`
    it is computed from, none of them where the step makes it up. `more` says
    which columns may be there besides.
    `beside` holds the other inputs a step reads the same columns from.
    `stops` says why SAS stops the step, which then makes no table.

    Args:
        source: The table the columns are read from.
        columns: Each column of the output, with what it is computed from.
        more: Why the columns may not be all, empty where they are.
        beside: The other inputs, each with its own reading of the columns.
        stops: Why SAS stops the step, empty where it does not.
    """

    source: Name
    columns: dict[str, list[tuple[str, str]]] = field(default_factory=dict)
    more: str = ""
    beside: list[tuple[Name, dict[str, list[tuple[str, str]]]]] = field(
        default_factory=list
    )
    stops: str = ""


def stops_at_by(proc: str, lacking: str) -> str:
    """Why SAS makes no table where a data set lacks some BY variables.

    Args:
        proc: The procedure, in capitals.
        lacking: What names the data set that lacks them.

    Returns:
        The reason, as a Gap says it.
    """
    return (
        f"PROC {proc} stops: the {lacking} data set has some of the BY "
        "variables and not all, so SAS makes no table"
    )


class ProcStep(NamedTuple):
    """A procedure step, parsed as far as every reader needs.

    Args:
        proc: The procedure, in capitals.
        statements: The statements of the step, the PROC statement first.
        source: The table `data=` names.
        given: The data set options of `data=`.
        ods: ODS table to the text of the table it goes to.
        qualified: ODS table to the options in its brackets.
        before: The program up to the step, where that is at hand.
        shape: Every column of a table.
    """

    proc: str
    statements: list[str]
    source: Name
    given: Options
    ods: dict[str, str]
    qualified: dict[str, str]
    before: str
    shape: Shape


def first_word(statement: str) -> str:
    """The word a statement starts with.

    Args:
        statement: A statement that is not empty.

    Returns:
        The word, in lower case.
    """
    return statement.split(None, 1)[0].lower()


def table_name(ref: str) -> Name:
    """The library and name of a table reference.

    Args:
        ref: `name` or `lib.name`.

    Returns:
        Both in capitals, with the library SAS takes where none is written.
    """
    library, _, name = ref.upper().rstrip(".").rpartition(".")
    return library_of(library).upper(), name


def option_at(text: str, option: str) -> re.Match[str] | None:
    """Where ``text`` gives the option, not inside brackets or quotes.

    Args:
        text: The text of a statement, or of a part of one.
        option: A pattern of the name of the option.

    Returns:
        The match of the name and its `=`, or None.
    """
    outside = _outside_brackets(_mask_strings(text))
    return re.search(rf"\b(?:{option})\s*=", outside, re.I)


def option_names(text: str) -> list[str]:
    """The options and keywords of ``text``, in lower case.

    Of `name=value` only the name is kept, and nothing that is in brackets or
    quotes.

    Args:
        text: The options part of a statement.

    Returns:
        The names, in the order written.
    """
    text = re.sub(r"'[^']*'|\"[^\"]*\"", " 0 ", text)
    while text != (text := re.sub(r"\([^()]*\)", " 0 ", text)):
        pass
    return re.findall(
        r"(?<![\w.])([a-z_]\w*)(?:\s*=\s*[\w.$&-]+)?", text.lower()
    )


def head_options(step: ProcStep) -> list[str]:
    """The options of the PROC statement.

    Args:
        step: The procedure step.

    Returns:
        Their names, in lower case.
    """
    head = step.statements[0]
    proc = PROC.match(head)
    assert proc, "a step starts with its PROC statement"
    return option_names(head[proc.end() :])


def output_table(text: str) -> tuple[Name, Options, str] | None:
    """``lib.name(options)`` at the start of ``text``.

    Args:
        text: What follows the `=` of an option that names a table.

    Returns:
        The table, its options, and what follows; None where no table or no
        readable options are there.
    """
    found = re.match(r"\s*([A-Za-z_][\w.]*)\s*", text)
    if found is None:
        return None
    rest = text[found.end() :]
    options = options_after(rest)
    if options is None:
        return None
    if rest.startswith("("):
        depth = 0
        for i, c in enumerate(rest):
            depth += (c == "(") - (c == ")")
            if not depth:
                rest = rest[i + 1 :]
                break
    return table_name(found[1]), options, rest


def report_of(
    step: ProcStep,
    columns: dict[str, list[tuple[str, str]]],
    options: Options,
    known: frozenset[str],
    request: str = "",
    more: str = "",
) -> Report | None:
    """The report that the options of the input and the output give.

    An option of the PROC statement or of ``request`` that is not in
    ``known`` may change the columns, so the Gap names it.

    Args:
        step: The procedure step.
        columns: Each column of the output, with what it is computed from.
        options: The data set options of the output table.
        known: The options whose effect on the columns is accounted for.
        request: The options of the statement that asks for the table.
        more: Why the columns may not be all, as far as it is known.

    Returns:
        The report; None where the options leave a column it reads out of the
        input.
    """
    found: dict[str, list[tuple[str, str]]] = {}
    for name, reads in columns.items():
        read = [
            (held, logic)
            for column, logic in reads
            if (held := step.given.read(column)) is not None
        ]
        if len(read) != len(reads):
            return None
        if written := options.written(name):
            found[written] = list(dict.fromkeys(read))
    asked = [*head_options(step), *option_names(request)]
    if unknown := [w for w in dict.fromkeys(asked) if w not in known]:
        unread = (
            f"what {' '.join(unknown).upper()} of PROC {step.proc} does to "
            "the columns is not known; the tables listed may be incomplete"
        )
        more = f"{more}; {unread}" if more else unread
    return Report(step.source, found, more)


def typed_input(step: ProcStep) -> Typed | None:
    """The input of the step, where its values are typed and no row is lost.

    The program types in the values of the input only where the step leaves
    no row out.

    Args:
        step: The procedure step.

    Returns:
        The typed table, or None.
    """
    if (
        step.source[0] != "WORK"
        # options of the input may leave rows out
        or re.search(r"\bdata\s*=\s*[\w.]+\s*\(", step.statements[0], re.I)
        or {"where", "options"} & {first_word(s) for s in step.statements[1:]}
    ):
        return None
    return typed_table(step.before, step.source[1])
