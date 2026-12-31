"""What a metadata run says about the tables each job writes."""

from __future__ import annotations

from pathlib import Path

from sas_lineage.parser.metadata_run import load_run
from sas_lineage.translator.steps import Program


def run_outputs(folder: Path) -> dict[str, set[tuple[str, str]]]:
    """Return the output tables the metadata run lists for each job.

    Names are lower-cased so that a job is matched to its program by stem
    whatever the case of either.

    Args:
        folder: The folder that holds the metadata run.

    Returns:
        A mapping from lower-cased job name to the set of
        (library, table) pairs that the job writes.
    """
    run = load_run(folder)
    names = {job.id: job.name for job in run.jobs}
    return {
        names[ident].lower(): {
            (lib.lower(), name.lower()) for lib, name in job.outputs
        }
        for ident, job in run.existing.items()
        if ident in names
    }


def notes(
    program: Program, listed: dict[str, set[tuple[str, str]]] | None
) -> list[str]:
    """Where the code and the metadata run disagree on a job's targets.

    A table the run lists is a target; the code decides how it is built,
    so a difference is reported and no model is dropped.

    Args:
        program: The translated program of one job.
        listed: The run's outputs from `run_outputs`, or None when the run
            was not read.

    Returns:
        One note for each disagreement, or a single note when the run does
        not list the job at all.
    """
    stem = program.file.rsplit("/", 1)[-1].removesuffix(".sas").lower()
    mine = {
        (s.output.library, s.output.name): s.output.label
        for s in program.steps
        if not s.output.working
    }
    if listed is None or stem not in listed:
        return [
            f"{program.file}: the metadata run does not list this job, so "
            "its targets are read from the code"
        ]
    out = []
    for key, label in sorted(mine.items()):
        if key not in listed[stem]:
            out.append(
                f"{program.file}: the code writes {label}, which the "
                "metadata run does not list as an output of the job"
            )
    for lib, name in sorted(listed[stem] - mine.keys()):
        out.append(
            f"{program.file}: the metadata run lists {lib}.{name} as an "
            "output, but the code writes no step for it"
        )
    return out
