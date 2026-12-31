"""`sas-dbt`: a folder of SAS in, a dbt project out."""

import logging
import re
import warnings
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from functools import partial
from pathlib import Path

import click

from sas_lineage.dbt_project import passwords, rerun, targets
from sas_lineage.dbt_project.fold import Plan, fold
from sas_lineage.dbt_project.formatting import format_models
from sas_lineage.dbt_project.parts import report
from sas_lineage.dbt_project.writer import write_project
from sas_lineage.parser.walker import find_log
from sas_lineage.secrets import (
    KnownPasswords,
    blank,
    blanked_in_code,
    passwords_in_force,
)
from sas_lineage.translator import di_job, macros
from sas_lineage.translator.di_job import Prepared
from sas_lineage.translator.di_lineage import (
    flag_differences,
    stub_bad_loaders,
)
from sas_lineage.translator.log_check import WithLogs
from sas_lineage.translator.program import read_program
from sas_lineage.translator.safe import (
    DEFAULT_TIME_LIMIT,
    Reader,
    read_programs,
)
from sas_lineage.translator.shared import Library
from sas_lineage.translator.steps import Program


@click.command()
@click.option(
    "--code-dir",
    required=True,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Folder of SAS programs; one folder makes one dbt project.",
)
@click.option(
    "--output",
    required=True,
    type=click.Path(file_okay=False, path_type=Path),
    help="Folder to write the dbt project to.",
)
@click.option(
    "--time-limit",
    default=DEFAULT_TIME_LIMIT,
    show_default=True,
    type=click.FloatRange(min=0, min_open=True),
    help="Seconds one program may take to read; a program that passes it "
    "becomes a Stub for each table it writes.",
)
@click.option(
    "--macro-dir",
    "macro_dirs",
    multiple=True,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Folder of shared macros, searched in the order given; repeatable.",
)
@click.option(
    "--log-dir",
    default=None,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Folder of SAS logs, laid out like the code; a log run with "
    "MPRINT, MLOGIC and SYMBOLGEN is checked against the macro work. It "
    "adds flags and evidence in Stubs, and never changes a model.",
)
@click.option(
    "--metadata-run",
    default=None,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="A promoted metadata run folder. Its output tables say which "
    "tables a DI job has as targets; the report lists each job whose "
    "code disagrees. No model is dropped for it.",
)
def main(
    code_dir: Path,
    output: Path,
    time_limit: float,
    macro_dirs: tuple[Path, ...],
    log_dir: Path | None,
    metadata_run: Path | None,
) -> None:
    """Write a dbt project from the SAS programs in CODE_DIR.

    \f

    A run rewrites the generated files and keeps any that were edited by
    hand, so a second run over the same output does not lose work.

    Args:
        code_dir: Folder of SAS programs; one folder makes one project.
        output: Folder to write the dbt project to.
        time_limit: Seconds one program may take to read.
        macro_dirs: Folders of shared macros, searched in the order given.
        log_dir: Folder of SAS logs laid out like the code, or None.
        metadata_run: A promoted metadata run folder, or None.
    """  # noqa: D301
    with quiet():
        convert(
            code_dir,
            output,
            time_limit,
            say,
            macro_dirs=macro_dirs,
            log_dir=log_dir,
            metadata_run=metadata_run,
        )


def say(text: str) -> None:
    """Print a line to the screen with passwords blanked.

    This is the output the command line uses, so a password found by name
    does not show on the terminal.

    Args:
        text: The line to show.
    """
    click.echo(blank(text))


@contextmanager
def quiet() -> Iterator[None]:
    """Keep warnings and library logging off the screen while it runs.

    Logging is switched back on when the block ends, even when it fails,
    so only this command's own output is shown.

    Yields:
        Nothing; the block runs with the warnings and logging off.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        logging.disable(logging.WARNING)
        try:
            yield
        finally:
            logging.disable(logging.NOTSET)


def convert(
    code_dir: Path,
    output: Path,
    time_limit: float = DEFAULT_TIME_LIMIT,
    echo: Callable[[str], None] = say,
    reader: Reader = read_program,
    macro_dirs: tuple[Path, ...] = (),
    log_dir: Path | None = None,
    metadata_run: Path | None = None,
) -> Plan:
    """Write the dbt project for the SAS programs in `code_dir`.

    Read every program, write the project and `report.md`, and report
    the counts through `echo`. Passwords are learned first and blanked
    from everything shown or written, so a known value never reaches the
    report or a model.

    Args:
        code_dir: Folder of SAS programs; one folder makes one project.
        output: Folder to write the dbt project to.
        time_limit: Seconds one program may take to read.
        echo: Receives each line of the screen report.
        reader: Reads one program from its file name and source text.
        macro_dirs: Folders of shared macros, searched in the order given.
        log_dir: Folder of SAS logs laid out like the code, or None.
        metadata_run: A promoted metadata run folder, or None.

    Returns:
        The plan the project was written from.
    """
    originals = {
        path.relative_to(code_dir).as_posix(): _read(path)
        for path in sorted(code_dir.rglob("*"))
        if path.is_file() and path.suffix.lower() == ".sas"
    }
    known = passwords.learn(originals, code_dir, macro_dirs, log_dir)

    def tell(text: str) -> None:
        """Print a line through `echo` with the known passwords blanked.

        Args:
            text: The line to show.
        """
        echo(known.blank(text))

    listed = _listed(metadata_run)
    sources, prepared, skipped = _prepare(originals)
    library = None
    if reader is read_program:
        library = Library(code_dir, macro_dirs)
        reader = partial(read_program, library=library)
    if log_dir is not None:
        logs = _logs(code_dir, log_dir, sources)
        reader = WithLogs(logs, reader, library, known)
    with passwords_in_force(known):
        programs = read_programs(sources, time_limit, reader)
        blanked = _blank_variables(programs, known)
        for program in programs:
            if program.file in prepared and not program.failure:
                stub_bad_loaders(program, prepared[program.file])
                flag_differences(
                    program, prepared[program.file], originals[program.file]
                )
        plan = fold(_project_name(output), programs)
        plan.skipped_jobs = skipped
        plan.job_notes = _job_notes(programs, prepared, listed)
        plan.job_forms = [
            (file, job.skipped_forms())
            for file, job in prepared.items()
            if job.skipped_forms()
        ]
        files, plan.unformatted = format_models(write_project(plan))
        plan.blanked = _blanked_models(files, known, blanked)
        settled = rerun.settle(output, files, known)
        if settled.report_name:
            rerun.put(
                output / settled.report_name,
                known.blank(report.render(plan, settled)).encode(),
            )
    n = report.counts(plan)
    tell(
        f"{n['programs']} programs, {n['statements']} statements: "
        f"{n['in_steps']} in {n['steps']} steps, {n['in_stubs']} in "
        f"{n['stubs']} Stubs, {n['left']} not translated; {n['flags']} "
        f"flags; {n['models']} models in the project, {n['skipped']} steps "
        f"skipped; this run wrote {settled.written} files, kept "
        f"{settled.kept}, removed {len(settled.removed)} (to {output}); "
        f"see {settled.report_name or 'no report'}"
    )
    if settled.report_name != rerun.REPORT:
        tell(
            f"{rerun.REPORT} is not sas-dbt's own, so it was left alone; "
            + (
                f"the report is {settled.report_name}"
                if settled.report_name
                else f"{rerun.OTHER_REPORT} is taken too, no report written"
            )
        )
    for file, why in plan.skipped_jobs:
        tell(f"skipped {file}: {why}")
    for step, reason in plan.skipped:
        tell(
            f"skipped {step.output.label} ({step.file}, lines "
            f"{step.first_line} to {step.last_line}): {reason}"
        )
    for note in plan.notes:
        tell(f"{note.table}: {note.text}")
    for program in programs:
        if program.failure:
            tell(f"{program.file}: program {program.failure}")
    for program in programs:
        if program.unclosed:
            tell(f"{program.file}: {program.unclosed}; the rest was not read")
    for path, why in plan.faults.items():
        tell(f"could not write {path}, wrote a failing model: {why}")
    for path, names in plan.blanked.items():
        what = ", ".join(names) or "a known password"
        tell(f"password blanking changed the SQL of {path}: {what}")
    for path, error in plan.unformatted.items():
        tell(f"not formatted: {path} ({error})")
    for line in report.rerun_lines(settled):
        tell(line)
    return plan


def _blank_variables(
    programs: list[Program], known: KnownPasswords
) -> set[str]:
    """Blank the passwords in each variable's value.

    This runs before the YAML and the SQL are made from the values, so a
    known password never reaches them.

    Args:
        programs: The programs whose variables are blanked in place.
        known: The passwords learned for the run.

    Returns:
        The hand-set expressions whose value changed.
    """
    changed = set()
    for program in programs:
        variables = []
        for v in program.variables:
            default = v.default and known.blank_value(v.default)
            if default != v.default:
                expression = macros.hand_set(v.name, default)
                v = replace(v, default=default, expression=expression)
                changed.add(expression)
            variables.append(v)
        program.variables = tuple(variables)
    return changed


def _prepare(
    originals: dict[str, str],
) -> tuple[dict[str, str], dict[str, Prepared], list[tuple[str, str]]]:
    """Pick the text to read for each file.

    A DI job with a User-written step is cleaned of DI scaffolding, and a
    fully generated DI job is left out.

    Args:
        originals: The text of each SAS file, keyed by its relative path.

    Returns:
        The text to read for each kept file, the DI jobs that have a
        User-written step, and each skipped file with its reason.
    """
    sources, prepared, skipped = {}, {}, []
    for file, text in originals.items():
        job = di_job.prepare(text)
        if job.skipped:
            skipped.append((file, job.skipped))
            continue
        sources[file] = job.text
        if job.kind == di_job.USER:
            prepared[file] = job
    return sources, prepared, skipped


def _listed(
    metadata_run: Path | None,
) -> dict[str, set[tuple[str, str]]] | None:
    """Read the outputs each job lists in a metadata run.

    Args:
        metadata_run: The run folder, or None when no run was given.

    Returns:
        `{job name: {(library, table)}}`, or None when no run was given.

    Raises:
        click.ClickException: The run folder cannot be read.
    """
    if metadata_run is None:
        return None
    try:
        return targets.run_outputs(metadata_run)
    except Exception as error:
        raise click.ClickException(
            blank(
                f"the metadata run {metadata_run} cannot be read: "
                f"{_why(error)}"
            )
        ) from None


def _why(error: Exception) -> str:
    """Say briefly why a metadata run could not be read.

    Args:
        error: The error raised while reading the run.

    Returns:
        A short reason that names the missing file or column when it can.
    """
    if isinstance(error, FileNotFoundError):
        return f"{Path(error.filename or '').name or error} is missing"
    if isinstance(error, KeyError):
        return f"a column {error} is missing from a file"
    return str(error) or type(error).__name__


def _job_notes(
    programs: list[Program],
    prepared: dict[str, Prepared],
    listed: dict[str, set[tuple[str, str]]] | None,
) -> list[str]:
    """Collect where each DI job's code and the metadata run disagree.

    Args:
        programs: The programs read for the run.
        prepared: The DI jobs that have a User-written step, by file.
        listed: The outputs each job lists in the run, or None.

    Returns:
        One note per disagreement; empty when no run was given.
    """
    if listed is None:
        return []
    return [
        note
        for program in programs
        if program.file in prepared
        for note in targets.notes(program, listed)
    ]


def _read(path: Path) -> str:
    """Read a file as text, UTF-8 or else Latin-1.

    Each line end is made a plain newline, so the text reads the same on
    every system.

    Args:
        path: The file to read.

    Returns:
        The text of the file.
    """
    data = path.read_bytes()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _logs(
    code_dir: Path, log_dir: Path, sources: dict[str, str]
) -> dict[str, str]:
    """Find the log of each source program that has one.

    A log sits in `log_dir` under the same relative path as its program,
    with a `.log` suffix.

    Args:
        code_dir: Folder of SAS programs. The function does not read it.
        log_dir: Folder of SAS logs laid out like the code.
        sources: The text to read for each program, keyed by its path.

    Returns:
        The text of each log that was found, keyed by program path.
    """
    found = {}
    for file in sources:
        path = find_log((log_dir / file).with_suffix(".log"))
        if path is not None:
            found[file] = _read(path)
    return found


def _blanked_models(
    files: dict[str, str], known: KnownPasswords, variables: set[str]
) -> dict[str, list[str]]:
    """Find each model or macro whose SQL blanking changes.

    Each one is listed with the password names it changes; none is listed
    when only a known value is blanked.

    Args:
        files: The project files, keyed by their path.
        known: The passwords learned for the run.
        variables: The hand-set expressions whose value changed.

    Returns:
        `{path: password names}` for each model or macro that changes.
    """
    found = {}
    for path, text in files.items():
        if not path.startswith(("models/", "macros/")):
            continue
        if not path.endswith(".sql") or path.startswith("models/stubs/"):
            continue
        names = blanked_in_code(text) if path.startswith("models/") else []
        held = any(expression in text for expression in variables)
        if names or held or known.changes_code(text):
            found[path] = names
    return found


def _project_name(output: Path) -> str:
    """Make the dbt project name from the output folder's name.

    The name is lower-cased, with each run of other characters made `_`,
    and is prefixed `sas_` when it would start with a digit.

    Args:
        output: The folder the project is written to.

    Returns:
        A valid dbt project name.
    """
    name = re.sub(r"\W+", "_", output.resolve().name.lower()).strip("_")
    return name if name and not name[0].isdigit() else f"sas_{name}"
