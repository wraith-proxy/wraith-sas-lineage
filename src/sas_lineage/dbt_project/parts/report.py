"""report.md: what was built and what is left to do, counts first."""

from collections import Counter, defaultdict

from sqlglot import exp

from sas_lineage.dbt_project.fold import MODEL_KINDS, STUB_KINDS, Plan
from sas_lineage.dbt_project.parts.stubs import needed_by, waits_for
from sas_lineage.dbt_project.rerun import (
    OLD_RECORD,
    RECORD,
    REPORT,
    REPORT_TITLE,
    Kept,
    Settled,
)
from sas_lineage.dbt_project.text import origin
from sas_lineage.translator.program import REPORT_PROCS
from sas_lineage.translator.sas_functions import IS_DATE
from sas_lineage.translator.steps import Program, Step

SHOWN = 8


def counts(plan: Plan) -> dict[str, int]:
    """Count what the report shows at its top and on the screen.

    Args:
        plan: The plan whose programs, steps and notes are counted.

    Returns:
        Each count by its name, from the number of programs to the number of
        sources to load.
    """
    programs = plan.programs
    placed = Counter(b for p in programs for b in _buckets(p, plan).values())
    return {
        "programs": len(programs),
        "failed": sum(1 for p in programs if p.failure),
        "statements": sum(len(p.statements) for p in programs),
        "in_steps": placed["model"],
        "steps": sum(
            plan.fates[s].kind in MODEL_KINDS
            for p in programs
            for s in p.steps
            if isinstance(s, Step)
        ),
        "in_stubs": placed["stub"],
        "stubs": len(plan.stubs),
        "left": placed["left"],
        "flags": (
            len(_flags(plan))
            + len(plan.blanked)
            + len(plan.unformatted)
            + len(plan.faults)
            + sum(1 for p in programs if p.unclosed)
            + len(_log_only(plan))
        ),
        "models": len(plan.models),
        "skipped": len(plan.skipped),
        "sources": len(plan.staging),
    }


def _buckets(program: Program, plan: Plan) -> dict[int, str]:
    """Sort each statement of a program into one bucket.

    A statement in a Stub (a writer in the Stub of a table with several
    writers, or in a loop, counts as a Stub's) is `stub`. One in a step a
    model holds is `model`. Any other, including one only listed as not
    translated, is `left`. A statement is in one bucket only.

    Args:
        program: The program whose statements are sorted.
        plan: The plan with the fate of each step.

    Returns:
        The bucket of each statement, by the statement's index.
    """
    found = {
        s.index: "left" for u in program.untranslated for s in u.statements
    }
    for step in program.steps:
        kind = plan.fates[step].kind
        bucket = (
            "stub"
            if kind in STUB_KINDS
            else "model"
            if kind in MODEL_KINDS
            else "left"
        )
        for statement in step.statements:
            if (
                found.get(statement.index, "left") == "left"
                or bucket == "stub"
            ):
                found[statement.index] = bucket
    return found


def _flags(plan: Plan) -> list[tuple[str, str]]:
    """List every flag of every step, with where it is.

    Args:
        plan: The plan whose programs hold the flags.

    Returns:
        Each flag as a pair of where it is and what it says.
    """
    return [
        (f"{step.output.label} ({origin(step)})", f"{f.code}: {f.message}")
        for p in plan.programs
        for step in p.steps
        for f in step.flags
    ]


def files(plan: Plan) -> dict[str, str]:
    """Write the report file.

    Args:
        plan: The plan to report on.

    Returns:
        The report, as the only file.
    """
    return {"report.md": render(plan)}


def render(plan: Plan, settled: Settled | None = None) -> str:
    """Write the whole report as Markdown.

    Args:
        plan: The plan to report on.
        settled: What the earlier run left on disk, when there was one.

    Returns:
        The report, ending in a newline.
    """
    n = counts(plan)
    out = [
        REPORT_TITLE,
        "",
        f"- Programs: {n['programs']} ({n['failed']} could not be read)",
        f"- Statements: {n['statements']}: {n['in_steps']} translated, "
        f"{n['in_stubs']} in Stubs, {n['left']} not translated",
        f"- Models in the project: {n['models']}",
        f"- Stubs: {n['stubs']}",
        f"- Steps skipped: {n['skipped']}",
        f"- Flags: {n['flags']}",
        f"- Sources to load: {n['sources']}",
    ]
    out += _section("Targets", _targets(plan))
    out += _section("Targets and the metadata run", plan.job_notes)
    out += _section(
        "DI scaffolding skipped",
        [
            f"{file}: "
            + ", ".join(f"{kind} ({n})" for kind, n in forms.items())
            for file, forms in plan.job_forms
        ],
    )
    out += _section(
        "DI jobs skipped",
        [f"{file}: {why}" for file, why in plan.skipped_jobs],
    )
    out += _section("Stubs", _stubs(plan))
    out += _section(
        "Tables with several writers, and loops between programs",
        _joins(plan),
    )
    out += _section("Programs that could not be read", _failed(plan))
    out += _section(
        "Programs that end inside a comment or quote", _unclosed(plan)
    )
    out += _section("Programs with no target and no report", _empty(plan))
    out += _section(
        "Flags", [f"{where}: {what}" for where, what in _flags(plan)]
    )
    out += _section(
        "Programs whose log disagrees, with no step", _log_only(plan)
    )
    out += _section("Steps skipped", _skipped(plan))
    out += _section("Working tables nothing reads", _unread(plan))
    out += _section("Sources to load", _sources(plan))
    out += _section(
        "Seeds",
        [
            f"seeds/{name}.csv: rows typed into {origin(step)}, read by "
            "more than one model"
            for step, name in plan.seeds.items()
        ],
    )
    out += _section("Source columns treated as dates", date_columns(plan))
    out += _section("Not translated", _not_translated(plan))
    out += _section(
        "Models changed by password blanking",
        [_blanked(path, names) for path, names in plan.blanked.items()],
    )
    out += _section(
        "Files that could not be written, replaced by a failing model",
        [f"{path}: {why}" for path, why in plan.faults.items()],
    )
    out += _section(
        "Models not formatted",
        [f"{path}: {why}" for path, why in plan.unformatted.items()],
    )
    out += _earlier_run(plan, settled or Settled())
    return "\n".join(out) + "\n"


def _blanked(path: str, names: list[str]) -> str:
    """Say why a model was changed by password blanking.

    Args:
        path: The model's file.
        names: The column or name that looks like a password, or none when a
            quoted string holds it.

    Returns:
        The line for the report, asking a person to check the model.
    """
    why = (
        f"column or name {', '.join(names)} looks like a password, so its "
        "value was blanked"
        if names
        else "a quoted string holds a password that the code or a log "
        "states, so it was blanked"
    )
    return f"{path}: {why}; check the model"


def date_columns(plan: Plan) -> list[str]:
    """List the columns of outside tables that a step treats as dates.

    These are the arguments of a date function or a date format. The
    warehouse's own type is not changed; this is for a person to check it is
    one.

    Args:
        plan: The plan whose steps are searched.

    Returns:
        Each column as its table's label and the column name, sorted without
        regard to case.
    """
    found: dict[str, None] = {}
    for program in plan.programs:
        for step in program.steps:
            if not isinstance(step, Step):
                continue
            outside = {
                (r.library, r.name): r
                for r in step.inputs
                if r.writer is None and not r.working
            }
            for column in step.tree.find_all(exp.Column):
                if not column.meta.get(IS_DATE):
                    continue
                table = _table_of(column)
                ref = (
                    outside.get((table.db.lower(), table.name.lower()))
                    if table
                    else None
                )
                if ref is not None:
                    found[f"{ref.label}.{column.name}"] = None
    return sorted(found, key=str.lower)


def _table_of(column: exp.Column) -> exp.Table | None:
    """Find the table a column comes from, when the code settles which.

    Args:
        column: The column to look up, in its own query.

    Returns:
        The table in the column's query, or None when it is not settled.
    """
    select = column.find_ancestor(exp.Select)
    if select is None:
        return None
    tables = [
        t
        for t in select.find_all(exp.Table)
        if t.find_ancestor(exp.Select) is select
    ]
    if column.table:
        named = [
            t
            for t in tables
            if column.table.lower()
            in (t.alias_or_name.lower(), t.name.lower())
        ]
        return named[0] if len(named) == 1 else None
    return tables[0] if len(tables) == 1 else None


def _section(title: str, lines: list[str]) -> list[str]:
    """Write a section of the report, or nothing when it has no lines.

    Args:
        title: The section's heading.
        lines: The lines of the section, each shown as a list item.

    Returns:
        The heading and its items, each line preceded by a blank line, or an
        empty list.
    """
    if not lines:
        return []
    return ["", f"## {title}", "", *(f"- {line}" for line in lines)]


def _targets(plan: Plan) -> list[str]:
    """List each model, with the Stubs it waits for.

    Args:
        plan: The plan with the models.

    Returns:
        One line per model.
    """
    return [
        f"{m.step.output.label} as model {m.name} ({origin(m.step)})"
        + _waits(waits_for(plan, m.step))
        for m in plan.models
    ]


def _waits(names: list[str]) -> str:
    """Write the Stubs a model waits for.

    Args:
        names: The names of the Stubs.

    Returns:
        The waiting text, or "" when there are no Stubs.
    """
    if not names:
        return ""
    return f", waits for the Stub{'s' if len(names) > 1 else ''} " + ", ".join(
        names
    )


def _stubs(plan: Plan) -> list[str]:
    """List each Stub, with the models that need it.

    Args:
        plan: The plan with the Stubs.

    Returns:
        One line per Stub.
    """
    return [
        f"{s.output.label} as stubs/{plan.names[s]}.sql, {s.reason} "  # ty: ignore[unresolved-attribute]
        f"({origin(s)}); needed by "
        f"{', '.join(needed_by(plan, s)) or 'nothing'}"  # ty: ignore[invalid-argument-type]
        for s in plan.stubs
    ]


def _joins(plan: Plan) -> list[str]:
    """List the notes on tables with several writers and on loops.

    Args:
        plan: The plan with the notes.

    Returns:
        One line per note.
    """
    return [f"{note.table}: {note.text}" for note in plan.notes]


def _failed(plan: Plan) -> list[str]:
    """List the programs that could not be read.

    Args:
        plan: The plan with the programs.

    Returns:
        One line per program that failed, with the reason.
    """
    return [f"{p.file}: {p.failure}" for p in plan.programs if p.failure]


def _log_only(plan: Plan) -> list[str]:
    """List the log flags of programs that have no step.

    Args:
        plan: The plan with the programs.

    Returns:
        One line per log flag.
    """
    return [
        f"{p.file}: {f.code}: {f.message}"
        for p in plan.programs
        if not p.steps
        for f in p.log_flags
    ]


def _unclosed(plan: Plan) -> list[str]:
    """List the programs that end inside a comment or quote.

    Args:
        plan: The plan with the programs.

    Returns:
        One line per program, saying where it stops being read.
    """
    return [
        f"{p.file}: {p.unclosed}; everything after it was not read"
        for p in plan.programs
        if p.unclosed
    ]


def _empty(plan: Plan) -> list[str]:
    """List the programs with no target and no report.

    Args:
        plan: The plan with the programs.

    Returns:
        One line per program that writes nothing and has no report.
    """
    return [
        f"{p.file}: nothing it writes and no report"
        for p in plan.programs
        if not p.failure
        and not any(not s.output.working for s in p.steps)
        and not _has_report(p)
    ]


def _has_report(program: Program) -> bool:
    """Tell whether a program prints a report.

    Args:
        program: The program to check.

    Returns:
        True when one of its untranslated statements is a report procedure.
    """
    for entry in program.untranslated:
        for statement in entry.statements:
            words = statement.text.lower().split()
            if words[:1] == ["proc"] and words[1:2]:
                if words[1].rstrip(";") in REPORT_PROCS:
                    return True
    return False


def _unread(plan: Plan) -> list[str]:
    """List the working tables that nothing reads.

    Args:
        plan: The plan with the unread steps.

    Returns:
        One line per unread step.
    """
    return [
        f"{s.output.label} ({origin(s)}): left out of every model"
        for s in plan.unread
    ]


def _skipped(plan: Plan) -> list[str]:
    """List the steps that were skipped, with why.

    Args:
        plan: The plan with the skipped steps.

    Returns:
        One line per skipped step.
    """
    return [
        f"{s.output.label} ({origin(s)}): {why}" for s, why in plan.skipped
    ]


def _sources(plan: Plan) -> list[str]:
    """List the sources to load, with their columns.

    Args:
        plan: The plan with the staging tables.

    Returns:
        One line per source, saying which need loading by hand.
    """
    return [
        f"{s.library}.{s.written}"
        + ("" if s.columns is None else f" ({', '.join(s.columns)})")
        + (" needs loading" if s.library == "manual" else "")
        for s in plan.staging.values()
    ]


def _not_translated(plan: Plan) -> list[str]:
    """Group the statements not translated by the reason they were left.

    Args:
        plan: The plan with the programs.

    Returns:
        One line per reason, with the first places it is seen.
    """
    by_reason: dict[str, list[str]] = defaultdict(list)
    for p in plan.programs:
        for entry in p.untranslated:
            first = min(s.line for s in entry.statements)
            last = max(s.end_line for s in entry.statements)
            where = f"{p.file} line {first}"
            if last != first:
                where += f" to {last}"
            by_reason[entry.reason].append(where)
    lines = []
    for reason, places in by_reason.items():
        shown = ", ".join(places[:SHOWN])
        more = len(places) - SHOWN
        if more > 0:
            shown += f" and {more} more"
        lines.append(f"{reason}: {shown}")
    return lines


DELETE = "delete the file and run sas-dbt again"
TAKE = f"To take the new version, {DELETE}."


def _earlier_run(plan: Plan, settled: Settled) -> list[str]:
    """Files already on disk that this run left alone, and why.

    Args:
        plan: The plan, which says where each model file comes from.
        settled: What the earlier run left on disk.

    Returns:
        The report lines for each kind of file left alone.
    """
    what = _origins(plan)
    changed = [k for k in settled.edited if k.sas_changed]
    out = _section(
        "SAS changed behind files you edited",
        [
            f"{k.path} ({what.get(k.path, 'a model')}): the SAS behind it "
            "has changed since sas-dbt last wrote it, so your copy was kept "
            f"but may be out of date. This stays here until you {DELETE} "
            "(move your copy aside first to compare)."
            for k in changed
        ],
    )
    out += _section(
        "Files you edited, left alone",
        [
            _kept(k, "edited since sas-dbt wrote it", tail=TAKE)
            for k in settled.edited
        ],
    )
    out += _section(
        "Files already there, not written",
        [
            _kept(
                k,
                "was there before sas-dbt's first run and is not its own",
                "would have written",
            )
            for k in settled.foreign
        ],
    )
    out += _section(
        "Files an earlier run wrote, no longer needed",
        [
            f"{k.path}: no longer needed, but edited since sas-dbt wrote "
            "it, so it stays; delete it if you do not want it"
            for k in settled.orphans
        ],
    )
    out += _section(
        "Models not written because yours has the same name",
        [
            f"{ours}: not written; {theirs} is a model of the same name, "
            "and two models of one name stop dbt"
            + (
                "; the unchanged copy of an earlier run was removed"
                if ours in settled.removed
                else ""
            )
            for ours, theirs in settled.shadowed
        ],
    )
    out += _section(
        "Paths left alone",
        [
            f"{path}: outside the project, behind a symbolic link, in a "
            "folder sas-dbt never touches, or a file where a folder is "
            "needed (or the other way round)"
            for path in settled.unsafe
        ],
    )
    out += _section(
        "Record of written files",
        [
            f"{RECORD} was unreadable or from a later version; it was "
            f"kept as {OLD_RECORD} and every file that differs from what "
            "sas-dbt would write was treated as yours"
        ]
        if settled.record_unusable
        else [],
    )
    out += _section(
        "Report",
        [
            f"{REPORT} is not sas-dbt's own and was left alone; this "
            f"report is {settled.report_name}"
        ]
        if settled.report_name not in (REPORT, None)
        else [],
    )
    return out


def _kept(
    kept: Kept, why: str, verb: str = "would change", tail: str = ""
) -> str:
    """Describe a file that was kept, and what would change it.

    Args:
        kept: The file that was kept, and its diff when there is one.
        why: Why the file was kept.
        verb: What sas-dbt would have done to the file, in the diff's text.
        tail: A sentence added after the reason.

    Returns:
        The line for the file, with the diff in a code block when there is
        one.
    """
    line = f"{kept.path}: {why}, kept. {tail}".rstrip()
    if not kept.diff:
        return line
    line = line.removesuffix(".")
    shown = "\n".join(f"      {t}" for t in kept.diff.splitlines())
    return (
        f"{line}. What sas-dbt {verb} now, as a change to yours:\n\n"
        f"      ```diff\n{shown}\n      ```"
    )


def _origins(plan: Plan) -> dict[str, str]:
    """Name the model or Stub that each model file comes from.

    Args:
        plan: The plan with the models and Stubs.

    Returns:
        The description of each model and Stub file, by its path.
    """
    found = {
        f"models/marts/{m.name}.sql": f"model {m.name}, {origin(m.step)}"
        for m in plan.models
    }
    for stub in plan.stubs:
        name = plan.names[stub]
        found[f"models/stubs/{name}.sql"] = f"Stub {name}, {origin(stub)}"
    return found


def rerun_lines(settled: Settled) -> list[str]:
    """Write the screen's version of the section above.

    Args:
        settled: What the earlier run left on disk.

    Returns:
        One line per file that was left alone.
    """
    return [
        *(f"edited, kept: {k.path}" for k in settled.edited),
        *(
            f"SAS changed behind {k.path}: {DELETE} to take it"
            for k in settled.edited
            if k.sas_changed
        ),
        *(f"already there, not written: {k.path}" for k in settled.foreign),
        *(
            f"no longer needed, but edited, kept: {k.path}"
            for k in settled.orphans
        ),
        *(
            f"not written, {theirs} has the same name: {ours}"
            for ours, theirs in settled.shadowed
        ),
    ]
