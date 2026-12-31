"""The lineage `sas-parse` already gives a generated DI step.

It is held against what the translator read for that step.
"""

from __future__ import annotations

import tempfile
from dataclasses import replace
from pathlib import Path

from sas_lineage.translator.di_job import Prepared
from sas_lineage.translator.steps import Flag, Program, Step, Stub

CODE = "lineage-differs"


def parsed_sources(source: str) -> dict[str, set[str]]:
    """Maps each table a job writes to the tables it reads.

    Names are lower-cased as `library.name`. A failure sas-parse hit on the job
    is raised instead of returned.

    Args:
        source: the SAS source text of one job.

    Returns:
        a dict from each written table to the set of tables it is read from.

    Raises:
        Exception: the first error sas-parse recorded for the job.
    """
    from sas_lineage.parser.builder import ProvenanceBuilder

    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "job.sas").write_text(source)
        builder = ProvenanceBuilder.with_default_extractors(
            Path(folder), None, estate="check"
        )
        provenance = builder.build()
    for failure in builder.failures.values():
        raise failure.error
    names = {
        t.id: f"{t.libref or 'work'}.{t.name}".lower()
        for t in provenance.tables
    }
    found: dict[str, set[str]] = {}
    for edge in provenance.table_lineage:
        found.setdefault(names[edge.target_table_id], set()).add(
            names[edge.source_table_id]
        )
    return found


def flag_differences(
    program: Program, prepared: Prepared, source: str
) -> None:
    """Flags generated steps whose inputs differ from sas-parse.

    Steps in a User-written block are not compared, since that is the user
    reader's.

    Args:
        program: the generated program whose steps may receive flags.
        prepared: the prepared job, including its User-written block line
            ranges.
        source: the SAS source text of the job, read again by sas-parse.
    """
    try:
        parsed: dict[str, set[str]] | None = parsed_sources(source)
    except Exception as error:
        parsed = None
        failed = type(error).__name__
    for step in program.steps:
        if not isinstance(step, Step) or _in_user_block(step, prepared):
            continue
        if parsed is None:
            step.flags += (
                Flag(CODE, f"sas-parse could not read the job ({failed})"),
            )
            continue
        mine = {r.label.lower() for r in step.inputs}
        theirs = parsed.get(step.output.label.lower(), set())
        if mine != theirs:
            step.flags += (
                Flag(
                    CODE,
                    f"the translator reads {_names(mine)} into "
                    f"{step.output.label}; sas-parse reads {_names(theirs)}",
                ),
            )


def _in_user_block(step: Step, prepared: Prepared) -> bool:
    """Tells whether a step lies inside a User-written block.

    Args:
        step: the step to check.
        prepared: the prepared job giving the User-written line ranges.

    Returns:
        True when the step's first line falls inside a User-written block.
    """
    return any(
        first <= step.first_line <= last for first, last in prepared.user_lines
    )


def _names(tables: set[str]) -> str:
    """Joins table names into a sorted, readable list.

    Args:
        tables: the table names to join.

    Returns:
        the sorted names separated by commas, or the word nothing when empty.
    """
    return ", ".join(sorted(tables)) or "nothing"


def stub_bad_loaders(program: Program, prepared: Prepared) -> None:
    """Makes a Stub of each loader the cleaner could not read.

    The Stub carries the reason, whatever the translator would have said of the
    loader's pieces.

    Args:
        program: the program whose steps are replaced in place.
        prepared: the prepared job listing loader line ranges and their
            problems.
    """
    for first, last, reason in prepared.loader_problems:
        for i, step in enumerate(program.steps):
            if not first <= step.first_line <= last:
                continue
            if isinstance(step, Stub):
                program.steps[i] = replace(step, reason=reason)
            else:
                program.steps[i] = Stub(
                    step.output, step.inputs, reason, step.statements
                )
