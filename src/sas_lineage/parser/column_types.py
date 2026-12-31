"""One settled type, format, length and label per column, from what was seen.

A reader says what it saw, and in which job, with `saw`; `settle` alone
sets the column's fields, at the end of a parse or of a harvest handed out
on its own. The order of evidence is `Source`, and nowhere else (ADR
0006). Nothing may rest on which job was read first: a job's name is that
of its file.
"""

import re
from collections.abc import Iterable, Mapping, MutableMapping
from enum import IntEnum
from typing import NamedTuple

from sas_lineage.flag_refs import column_ref
from sas_lineage.models import Column, Flag, FlagReason, Kind
from sas_lineage.parser.column_kinds import kind_of
from sas_lineage.parser.stored_attributes import Unworked


class Source(IntEnum):
    """Where a fact was seen, the surest first.

    Not every source has a reader yet.
    """

    PROC_CONTENTS = 1  # in a log, for that table
    DI_MACRO = 2  # DI column macros and generated code
    CODE_STATEMENT = 3  # hand-written code
    DI_DESCRIBES = 4  # DI column macros of a User Written step
    COLUMNS_EXPORT = 5  # the columns export, for that table
    LOG_BY_NAME = 6  # a log that names the column but not its table
    METADATA_RUN = 7
    COPY = 8  # inherited through a plain copy

    @property
    def evidence(self) -> str:
        """The name of the source shown beside a value.

        A DI_DESCRIBES fact is shown as DI_MACRO.
        """
        shown = Source.DI_MACRO if self is Source.DI_DESCRIBES else self
        return shown.name.lower()


FACTS = ("data_type", "format", "length", "label")


def saw(
    column: Column,
    source: Source,
    data_type: str | None = None,
    *,
    format: str | None = None,
    length: int | None = None,
    label: str | None = None,
    job: str = "",
) -> None:
    """Record what one source states about one column.

    A label that only repeats the column's name states nothing. An empty
    format or label says the column has none. From any source but PROC
    CONTENTS that empty statement is kept apart, so it stops a copy from
    bringing a format or label without overruling the other sources.

    Args:
        column: The column that the facts are about.
        source: Where the facts were seen.
        data_type: CHAR or NUM, or None when the source states none.
        format: The format as written, or None when the source states none.
        length: The length of the column, or None when the source states
            none.
        label: The label, or None when the source states none.
        job: The job that states the facts, or "" for a source that is no
            job's.
    """
    if label and _bare(label) == _bare(column.name):
        label = None
    values = (data_type, format, length, label)
    for fact, said in zip(FACTS, values, strict=True):
        if said is None:
            continue
        # A statement that takes a format away stops a copy from bringing
        # one, and no more: another source may still state it.
        emptied = said == "" and source != Source.PROC_CONTENTS
        seen = fact, Source.COPY if emptied else source
        _take(column.seen.setdefault(seen, {}), fact, job, said)


def _take(
    held: dict[str, str | int], fact: str, job: str, said: str | int
) -> None:
    """Store what a job states for a fact, keeping its first statement.

    A later statement replaces the first only where the first could not be
    worked out.

    Args:
        held: What each job states for the fact, keyed by job.
        fact: The fact stated, such as ``format``.
        job: The job that states it, or "" for a source that is no job's.
        said: The value stated.
    """
    before = held.get(job)
    if before is None or (_unknown(fact, before) and not _unknown(fact, said)):
        held[job] = said


def _bare(name: str) -> str:
    """The name without spaces or underscores, in case-folded form.

    So that a label which only repeats the name is found whatever its
    spacing or case.

    Args:
        name: The name or label to reduce.

    Returns:
        The reduced name, for comparison only.
    """
    return re.sub(r"[\s_]", "", name).casefold()


def _unknown(fact: str, said: str | int) -> bool:
    """Whether a stated value is one that nobody could work out.

    A macro variable nobody could work out is shown as written. In a label
    `&` is plain text unless the reader found it in double quotes.

    Args:
        fact: The fact the value is for, such as ``label``.
        said: The value stated.

    Returns:
        True when the value could not be worked out.
    """
    if fact == "label":
        return isinstance(said, Unworked)
    return "&" in str(said)


def keep(columns: MutableMapping[str, Column], column: Column) -> Column:
    """Register a column; the first object of an id stays.

    The kept column takes what was seen on this one.

    Args:
        columns: The columns by id.
        column: The column to register.

    Returns:
        The column that is kept under the id.
    """
    kept = columns.setdefault(column.id, column)
    if kept is not column:
        kept.family = kept.family or column.family
        for (fact, source), jobs in column.seen.items():
            held = kept.seen.setdefault((fact, source), {})
            for job, said in jobs.items():
                _take(held, fact, job, said)
    return kept


class Stated(NamedTuple):
    """What the surest source of one fact states.

    Attributes:
        source: The source the fact rests on.
        jobs: What each job states, or only those worked out, if any were.
        value: The one value the jobs agree on, or None where they do not.
    """

    source: Source
    jobs: dict[str, str | int]  # what could be worked out, where any could
    value: str | int | None  # None where the jobs do not agree


def stated(
    column: Column,
    fact: str = "data_type",
    writers: frozenset[str] = frozenset(),
) -> Stated | None:
    """The surest source's statement of one fact.

    A statement by a job of ``writers``, those that write the table, wins
    over one by a job that only reads it.

    Args:
        column: The column whose fact is stated.
        fact: The fact to settle, such as ``format``.
        writers: The jobs that write the table of the column.

    Returns:
        What the surest source states, or None when nobody stated the fact.
    """
    sources = [source for seen, source in column.seen if seen == fact]
    if not sources:
        return None

    def unworked(source: Source) -> bool:
        """Whether no value that the source states could be worked out.

        Args:
            source: The source whose values are checked.

        Returns:
            True when every value of the source is unworked.
        """
        return all(
            _unknown(fact, v) for v in column.seen[fact, source].values()
        )

    source = min(sources, key=lambda s: (unworked(s), s))
    said = column.seen[fact, source]
    jobs = {j: v for j, v in said.items() if not _unknown(fact, v)} or said
    # SAS takes no notice of the case of a format; of two spellings the
    # same one is shown whatever the jobs are called.
    wrote = [v for j, v in jobs.items() if j in writers]
    values = {
        v.upper() if fact == "format" else v: v
        for v in sorted(wrote or jobs.values(), reverse=True)
    }
    value = next(iter(values.values())) if len(values) == 1 else None
    return Stated(source, jobs, value)


def settled(
    column: Column, fact: str = "data_type"
) -> tuple[str | int | None, Source] | None:
    """The settled value of one fact, and the source it rests on.

    Unlike ``stated``, the value is None where the jobs do not agree.

    Args:
        column: The column whose fact is settled.
        fact: The fact to settle, such as ``format``.

    Returns:
        The value and its source, or None when nobody stated the fact.
    """
    answer = stated(column, fact)
    return (answer.value, answer.source) if answer else None


def settle(
    columns: Iterable[Column],
    writers: Iterable[tuple[str, str]] = (),
    job_names: Mapping[str, str] | None = None,
    table_names: Mapping[str, str] | None = None,
    shown: frozenset[str] | set[str] = frozenset(),
) -> list[Flag]:
    """Settle the type, format, length and label of each column.

    A column that jobs state to be of two kinds gets a Flag. The columns of
    ``shown`` have a format that gives no kind, so it is not weighed.

    Args:
        columns: The columns to settle.
        writers: The (job id, table id) pairs: which job writes which table.
        job_names: The job names by job id, for the flag text, or None.
        table_names: The table names by table id, for the flag text, or
            None.
        shown: The ids of the columns whose format gives no kind.

    Returns:
        The Flags raised: kind conflicts, and facts that the code, the log
        or the columns export state apart.
    """
    wrote: dict[str, set[str]] = {}
    for job, table in writers:
        wrote.setdefault(table, set()).add(job)
    flags = []
    for column in columns:
        jobs = frozenset(wrote.get(column.table_id, ()))
        said = {fact: stated(column, fact, jobs) for fact in FACTS}
        formats = None if column.id in shown else said["format"]
        claims = _claims(said["data_type"], formats)
        if len(claims) > 1:
            # Two kinds are no matter of width: no writer settles them.
            for fact in ("data_type", "format"):
                if said[fact]:
                    said[fact] = stated(column, fact)
            name = column.name
            if table := (table_names or {}).get(column.table_id):
                name = f"{table}.{name}"
            flags.append(_conflict(column, name, claims, job_names or {}))
        flags.extend(_listed_apart(column, (table_names or {})))
        _set(column, said, claims)
    return flags


def _listed_apart(
    column: Column, table_names: Mapping[str, str]
) -> list[Flag]:
    """The Flags for facts that the sources of a column disagree on.

    A Flag is raised for each type, format and length where PROC CONTENTS
    in the log disagrees with the code or the columns export, or where the
    code disagrees with the columns export.

    Args:
        column: The column to check.
        table_names: The table names by table id, for the flag text.

    Returns:
        The Flags raised for the column, possibly none.
    """
    name = column.name
    if table := table_names.get(column.table_id):
        name = f"{table}.{name}"
    flags = []
    for fact in ("data_type", "format", "length"):

        def said(source: Source) -> dict[str, str | int]:
            """The values one source states for the fact, keyed by text.

            Args:
                source: The source whose values are read.

            Returns:
                The values, keyed by their upper case text without a
                trailing dot.
            """
            return {
                str(v).upper().rstrip("."): v
                for v in column.seen.get((fact, source), {}).values()
                if v != "" and not _unknown(fact, v)
            }

        listed = said(Source.PROC_CONTENTS)
        code = said(Source.DI_MACRO) | said(Source.CODE_STATEMENT)
        export = said(Source.COLUMNS_EXPORT)
        log = "PROC CONTENTS in the log"
        for shown, other, first, second, reason in (
            (listed, code, "the code", log, FlagReason.CODE_LOG_DISAGREEMENT),
            (
                listed,
                export,
                "the columns export",
                log,
                FlagReason.CODE_LOG_DISAGREEMENT,
            ),
            (
                code,
                export,
                "the columns export",
                "the code",
                FlagReason.COLUMNS_EXPORT_DISAGREEMENT,
            ),
        ):
            if not shown or not other.keys() - shown.keys():
                continue
            wrote = ", ".join(str(other[k]) for k in sorted(other))
            held = ", ".join(str(shown[k]) for k in sorted(shown))
            flags.append(
                Flag(
                    ref_id=column_ref(column.id),
                    reason=reason,
                    context=f"{name}: {first} states {fact} {wrote}, "
                    f"{second} {held}",
                    snippet="",
                )
            )
    return flags


def _set(
    column: Column,
    said: dict[str, Stated | None],
    claims: dict[Kind, dict[str, str]],
) -> None:
    """Write the settled facts of a column, with their evidence.

    A fact that the jobs disagree on has no value, and each job's statement
    of it goes to ``stated_by_job`` instead.

    Args:
        column: The column to write to.
        said: The settled statement of each fact, or None where unstated.
        claims: The kinds that each job claims, as from ``_claims``.
    """
    if types := said["data_type"]:
        column.data_type = types.value or "UNKNOWN"
    for fact in ("format", "length", "label"):
        if answer := said[fact]:
            value = answer.value
            if fact != "length":
                value = str(value or "") or None
            setattr(column, fact, value)
            evidence = None if value is None else answer.source.evidence
            setattr(column, f"{fact}_evidence", evidence)
    column.stated_by_job = [
        {"job_id": job, "fact": fact, "value": str(value)}
        if fact != "length"
        else {"job_id": job, "fact": fact, "value": value}
        for fact, answer in said.items()
        if answer and answer.value is None
        for job, value in sorted(answer.jobs.items())
    ]
    _settle_kind(column, types, said["format"], claims)


def _conflict(
    column: Column,
    name: str,
    claims: dict[Kind, dict[str, str]],
    job_names: Mapping[str, str],
) -> Flag:
    """The Flag for a column that jobs state to be of two kinds.

    Args:
        column: The column in conflict.
        name: The column's name, qualified by its table when known.
        claims: Each kind, with the jobs that state it and what they wrote.
        job_names: The job names by job id, for the flag text.

    Returns:
        The Flag naming each kind and who states it.
    """

    def who(job: str) -> str:
        """The name of the job, or the metadata run for no job.

        Args:
            job: The job id, or "" for a statement that no job made.

        Returns:
            Text naming the job or the metadata run.
        """
        return f"job {job_names.get(job, job)}" if job else "the metadata run"

    kinds = " and ".join(
        f"as {kind.value} ("
        + ", ".join(
            sorted(f"{who(job)}: {how}" for job, how in claims[kind].items())
        )
        + ")"
        for kind in sorted(claims)
    )
    return Flag(
        ref_id=column_ref(column.id),
        reason=FlagReason.KIND_CONFLICT,
        context=f"{name} is stated {kinds}",
        snippet="",
    )


def _claims(
    types: Stated | None, formats: Stated | None
) -> dict[Kind, dict[str, str]]:
    """The kinds that the type and format of a column claim, by job.

    A type and a format of different sources are not weighed against each
    other: CHAR is text.

    Args:
        types: The settled type of the column, or None.
        formats: The settled format of the column, or None.

    Returns:
        Each kind, with the jobs that state it and what they wrote. Kinds
        that no job states are left out.
    """
    same = types and formats and types.source == formats.source
    text = (
        {j: "type CHAR" for j, v in types.jobs.items() if v == "CHAR"}
        if (types)
        else {}
    )
    if types and types.value == "CHAR" and not same:
        return {Kind.TEXT: text}
    claims: dict[Kind, dict[str, str]] = {Kind.TEXT: dict(text)}
    for job, said in formats.jobs.items() if formats else ():
        if same and job in text:
            continue
        if kind := kind_of("UNKNOWN", said):
            claims.setdefault(kind, {})[job] = f"format {said}"
    return {kind: jobs for kind, jobs in claims.items() if jobs}


def _settle_kind(
    column: Column,
    types: Stated | None,
    formats: Stated | None,
    claims: dict[Kind, dict[str, str]],
) -> None:
    """Set the kind of a column, and the source that the kind rests on.

    A column with more than one claimed kind has no kind. A text kind that
    the type does not confirm as CHAR is dropped.

    Args:
        column: The column to set.
        types: The settled type of the column, or None.
        formats: The settled format of the column, or None.
        claims: The kinds that each job claims, as from ``_claims``.
    """
    column.kind = next(iter(claims)) if len(claims) == 1 else None
    # A NUM elsewhere leaves it open whether the column is text.
    if column.kind is Kind.TEXT and types.value != "CHAR":
        column.kind = None
    if column.kind is None:
        column.kind_evidence = None
    elif column.kind is Kind.TEXT:
        column.kind_evidence = types.source.evidence
    else:
        column.kind_evidence = formats.source.evidence
