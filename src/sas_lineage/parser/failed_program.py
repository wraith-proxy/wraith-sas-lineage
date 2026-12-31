"""Keeps a failed program from stopping the run.

What was seen of the program is left out, and each table it writes has a Gap
that says so.
"""

from __future__ import annotations

import traceback
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import sas_lineage
from sas_lineage.flag_refs import job_ref
from sas_lineage.models import Flag, FlagReason, GapReason, Table
from sas_lineage.parser.blocks import _mask_strings
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.parser.step_writes import (
    _DATASETS,
    StepWrite,
    datasets_appends,
)
from sas_lineage.parser.table_identity import TableMint
from sas_lineage.translator.safe import failed_program
from sas_lineage.translator.steps import Stub

_TOOL = Path(sas_lineage.__file__).parent


@dataclass
class Failure:
    """One program the tool failed on.

    Holds the job, the program's name and the first error the tool raised
    while it was read.
    """

    job_id: str
    program: str
    error: Exception

    @property
    def what(self) -> str:
        """The error's type and the place in the tool.

        Never its message, which may quote the code, and so a password.
        """
        frames = traceback.extract_tb(self.error.__traceback__)
        ours = [f for f in frames if Path(f.filename).is_relative_to(_TOOL)]
        at = ours[-1]
        place = Path(at.filename).relative_to(_TOOL).as_posix()
        return f"{type(self.error).__name__} at {place}:{at.lineno}"

    def flag(self) -> Flag:
        """Makes the flag that says the program could not be read.

        Returns:
            A hand-written code flag on the job, naming the error and place.
        """
        return Flag(
            job_ref(self.job_id),
            FlagReason.HAND_WRITTEN_CODE,
            f"the program could not be read ({self.what})",
            "",
        )


class Failures(dict[str, Failure]):
    """The failed programs by job id, with the first error of each program.

    Each job keeps the first error, so a later error does not replace it.
    """

    @contextmanager
    def guard(self, job_id: str, program: str) -> Iterator[None]:
        """Keeps an error that one stage raises on one program, not the run.

        Args:
            job_id: The job the program belongs to.
            program: The name of the program.

        Yields:
            Nothing. An error the stage raises is kept as the job's failure.
        """
        try:
            yield
        except Exception as error:
            self.setdefault(job_id, Failure(job_id, program, error))


def lost_writes(
    failure: Failure, texts: list[str], mint: TableMint, outputs: set[str]
) -> tuple[list[Table], list[StepWrite]]:
    """Finds the tables a failed program writes, by a plain scan of its text.

    Each table, and each of `outputs`, gets a write that says nothing of it
    is traced.

    Args:
        failure: The program that could not be read.
        texts: The code of the program that was not read.
        mint: Mints the table identities.
        outputs: The tables the job is known to write.

    Returns:
        The tables found, and a write of each one that has a Gap.
    """
    why = (
        f"the program could not be read ({type(failure.error).__name__}), "
        "so what it writes is not traced"
    )
    return stubbed_writes(
        failure.job_id, failure.program, texts, mint, outputs, why
    )


def _without_appends(text: str) -> tuple[str, list[tuple[str, str]]]:
    """The code without its PROC DATASETS APPEND statements.

    A plain scan does not know their base table, and would take their
    `out=` for a table of WORK.

    Args:
        text: The code that was not read.

    Returns:
        The code with each such statement blanked, and the `(library,
        name)` of the base table of each.

    Raises:
        Nothing.
    """
    code = blank_comments(text, statement_start=True)
    masked = _mask_strings(code)
    bases, spans = [], set()
    for head in _DATASETS.finditer(masked):
        for statement, sides in datasets_appends(code, masked, head):
            spans.add(statement.span())
            if "base" in sides:
                bases.append(sides["base"])
    for start, end in sorted(spans, reverse=True):
        text = text[:start] + " " + text[end:]
    return text, bases


def stubbed_writes(
    job_id: str,
    program: str,
    texts: list[str],
    mint: TableMint,
    outputs: set[str],
    why: str,
) -> tuple[list[Table], list[StepWrite]]:
    """Finds the tables written by a program the tool could not read.

    This is `lost_writes`, for any reason the texts were not read.

    Args:
        job_id: The job the program belongs to.
        program: The name of the program.
        texts: The code of the program that was not read.
        mint: Mints the table identities.
        outputs: The tables the job is known to write.
        why: The reason that goes on each Gap.

    Returns:
        The tables found, and a write of each one, with the reason why.
    """
    tables: dict[str, Table] = {}
    for text in texts:
        text, appended = _without_appends(text)
        for library, name in appended:
            table = mint.table(library.upper(), name.upper())
            tables[table.id] = table
        for step in failed_program(program, text, "").steps:
            if not isinstance(step, Stub):
                continue
            for ref in (step.output, *step.siblings):
                name = ref.written or ref.name
                if "&" not in f"{ref.library}{name}":
                    table = mint.table(ref.library.upper(), name.upper())
                    tables[table.id] = table
    writes = [
        StepWrite(
            job_id,
            "program",
            ident,
            more=why,
            unlisted=why,
            reason=GapReason.STEP_NOT_READ,
        )
        for ident in sorted({*tables, *outputs})
    ]
    return list(tables.values()), writes
