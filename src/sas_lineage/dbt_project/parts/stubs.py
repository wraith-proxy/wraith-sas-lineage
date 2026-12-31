"""One model per Stub.

Its header says why and what it touches, then the SAS. Its only statement is
`select error(...)`, so a build fails it and skips whatever needs it.
"""

import re

import yaml

from sas_lineage.dbt_project.fold import Plan
from sas_lineage.dbt_project.join import WritersStub
from sas_lineage.dbt_project.text import fault, origin
from sas_lineage.secrets import cut
from sas_lineage.translator.steps import Step, Stub, TableRef

PREFIX = "Stub: "
LIMIT = 300


def files(plan: Plan) -> dict[str, str]:
    """Return the model and its YAML for every Stub in the plan.

    A Stub whose model cannot be written is still given a model that
    fails the build, and the fault is recorded in the plan for the report.

    Args:
        plan: The folded plan whose Stubs are written.

    Returns:
        A mapping from project path to the text of each model and its YAML.
    """
    if not plan.stubs:
        return {}
    found = {}
    for stub in plan.stubs:
        name = plan.names[stub]
        path = f"models/stubs/{name}.sql"
        try:
            text = _sql(stub, plan)
            description = (
                f"Stub for {stub.output.label}: {_plain(stub.reason)} "
                f"({origin(stub)})."
            )
        except Exception as error:
            plan.faults[path] = f"{stub.file}: {fault(error)}"
            text = _failed_sql(stub.file, error)
            description = "Stub that could not be written; see report.md."
        found[path] = text
        found[f"models/stubs/{name}.yml"] = yaml.safe_dump(
            {
                "version": 2,
                "models": [
                    {
                        "name": name,
                        "description": description,
                        "config": {"tags": ["stub"]},
                    }
                ],
            },
            sort_keys=False,
        )
    return found


def _failed_sql(file: str, error: Exception) -> str:
    """Return the model text for a Stub that could not be written.

    The model fails when it is built, and its message names the file and
    the error, so the failure shows in the build as well as in the report.

    Args:
        file: The SAS file the Stub comes from.
        error: The exception that stopped the Stub from being written.

    Returns:
        The SQL text of the failing model.
    """
    message = _plain(f"{PREFIX}could not be written ({file}; {fault(error)})")
    return (
        "{{ config(materialized='table', tags=['stub']) }}\n\n"
        f"select error('{message}') as stub\n"
    )


def needed_by(plan: Plan, stub: Stub) -> list[str]:
    """Models, Stubs and skipped steps that need what `stub` writes.

    The search also follows working tables and earlier versions of a table,
    which have no model of their own.

    Args:
        plan: The folded plan that holds the programs, models and Stubs.
        stub: The Stub whose output is followed downstream.

    Returns:
        The names of the models and Stubs that need the output, then the
        labels of the skipped steps that need it, each marked as skipped.
    """
    steps = [s for p in plan.programs for s in p.steps]
    readers: dict[Step | Stub, list[Step | Stub]] = {}
    for step in steps:
        for read in step.inputs:
            if read.writer is not None:
                readers.setdefault(read.writer, []).append(step)
    reached: set[Step | Stub] = set()
    seen: set[Step | Stub] = {stub}
    todo: list[Step | Stub] = [stub]
    while todo:
        for reader in readers.get(todo.pop(), []):
            if reader in seen:
                continue
            seen.add(reader)
            if isinstance(reader, Stub) or reader in plan.latest:
                reached.add(reader)
            else:
                todo.append(reader)
    models = [m.name for m in plan.models if m.step in reached]
    stubs = [plan.names[s] for s in plan.stubs if s in reached]
    skipped = [
        f"{step.output.label} (skipped)"
        for step, _ in plan.skipped
        if step in reached
    ]
    return [*models, *stubs, *skipped]


def waits_for(plan: Plan, step: Step | Stub) -> list[str]:
    """Return the Stubs nearest upstream of a step.

    The search follows every step between, models and working tables alike.

    Args:
        plan: The folded plan whose names give each Stub its model name.
        step: The step or Stub whose inputs are followed upstream.

    Returns:
        The sorted model names of the nearest Stubs upstream of the step.
    """
    found: list[Stub] = []
    seen: set[Step | Stub] = {step}
    todo: list[Step | Stub] = [step]
    while todo:
        for read in todo.pop().inputs:
            writer = read.writer
            if writer is None or writer in seen:
                continue
            seen.add(writer)
            if isinstance(writer, Stub):
                found.append(writer)
            else:
                todo.append(writer)
    return sorted(plan.names[s] for s in found if s in plan.names)


def _sql(stub: Stub, plan: Plan) -> str:
    """Return the model text for a Stub, with its header as SQL comments.

    The header says why the Stub exists, where it comes from, what it
    writes and reads, what needs it, and the SAS it holds.

    Args:
        stub: The Stub to write.
        plan: The folded plan, for the names of the models it reads.

    Returns:
        The SQL text of the model.
    """
    message = _plain(
        f"{PREFIX}{stub.reason} ({origin(stub)}; writes {stub.output.label})"
    )
    header = [
        f"Stub: {stub.reason}",
        f"From: {origin(stub)}",
        f"Writes: {_labels([stub.output, *stub.siblings])}",
        f"Reads: {_reads(stub, plan)}",
        f"Needed by: {', '.join(needed_by(plan, stub)) or 'nothing'}",
        "",
        "SAS:",
        *_sas(stub),
    ]
    comment = "\n".join(_comment(line) for line in header)
    return (
        "{{ config(materialized='table', tags=['stub']) }}\n\n"
        f"{comment}\n\n"
        f"select error('{message}') as stub\n"
    )


def _sas(stub: Stub) -> list[str]:
    """Return the SAS lines of a Stub, grouped by writer when there are many.

    When several programs write the table, each writer's lines sit under
    the place they are from.

    Args:
        stub: The Stub whose SAS lines are wanted.

    Returns:
        The lines of SAS, with a line naming each writer's place before its
        lines when several programs write the table.
    """
    if not isinstance(stub, WritersStub):
        return [x for s in stub.statements for x in s.text.splitlines()]
    return [
        line
        for w in stub.writers
        for line in (
            f"From {w.place}:",
            *(x for s in w.statements for x in s.text.splitlines()),
        )
    ]


def _labels(tables: list[TableRef]) -> str:
    """Return the labels of tables as one comma-separated line.

    Args:
        tables: The tables to name.

    Returns:
        The labels joined by commas, or `nothing` when there are none.
    """
    return ", ".join(t.label for t in tables) or "nothing"


def _reads(stub: Stub, plan: Plan) -> str:
    """Return what a Stub reads, each input with where it comes from.

    Args:
        stub: The Stub whose inputs are described.
        plan: The folded plan, for the models and the names they have.

    Returns:
        One comma-separated line that says, for each input, whether it is a
        source, a model, a skipped step, or a table with no model of its
        own.
    """
    models = {m.step for m in plan.models}
    parts = []
    for read in stub.inputs:
        writer = read.writer
        if writer is None:
            parts.append(f"{read.label} (source)")
        elif isinstance(writer, Stub) or writer in models:
            parts.append(f"{read.label} (model {plan.names[writer]})")
        elif writer in plan.latest:
            parts.append(
                f"{read.label} (made by a step that was skipped, "
                f"{origin(writer)})"
            )
        else:
            what = (
                "a working table"
                if read.working
                else "an earlier version of a table written again later"
            )
            parts.append(
                f"{read.label} ({what} with no model of its own, "
                f"made by {origin(writer)})"
            )
    parts += [
        f"{u.text} (name depends on {u.macro})" for u in stub.unknown_reads
    ]
    return ", ".join(parts) or "nothing"


def _comment(line: str) -> str:
    """Return a line as a SQL comment that Jinja leaves alone.

    Every `{` that could open a tag is written as a Jinja string. A line
    break cannot end the comment early, because each line gets its own `--`.

    Args:
        line: One line of the header, without its comment marker.

    Returns:
        The line as a SQL comment, with any control character shown as `?`.
    """
    line = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "?", line)
    safe = re.sub(r"\{(?=[{%#])", "{{ '{' }}", line)
    return f"-- {safe}".rstrip()


def _plain(text: str) -> str:
    """Return text that is safe inside a SQL string and in Jinja.

    The text is one line with no quote, backslash or brace, which DuckDB and
    BigQuery both accept inside a string.

    Args:
        text: The text to make safe, possibly with a password in it.

    Returns:
        The text on one line, cut to at most `LIMIT` characters, with
        passwords blanked first.
    """
    # Blanked before the quotes that show a password are taken out.
    one = " ".join(cut(text, None).split())
    one = re.sub(r"[^\x20-\x7e]", "?", one)
    one = re.sub(r"['\"\\`]", "", one)
    one = one.replace("{", "(").replace("}", ")")
    return one if len(one) <= LIMIT else cut(one, LIMIT - 3) + "..."
