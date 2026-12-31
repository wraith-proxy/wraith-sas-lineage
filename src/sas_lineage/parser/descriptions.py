"""Describe a table by its SAS label, metadata description or job header.

A table is described by its SAS label, else its metadata description, else
the header of the job that writes it, and which of the three is recorded.

The sources rank as those of a column's label do, and jobs that differ are
settled the same way (`column_types.stated`): a writer wins over a reader,
and where the writers differ nothing is said.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from pathlib import Path

from sas_lineage.models import Column, Table
from sas_lineage.parser.assembly import Assembly
from sas_lineage.parser.column_types import Source, saw, stated
from sas_lineage.parser.failed_program import Failures
from sas_lineage.parser.gap_answers import JobCode
from sas_lineage.parser.statement_walk import Walked, walk
from sas_lineage.parser.stored_attributes import quoted_text
from sas_lineage.parser.table_identity import table_named
from sas_lineage.parser.walker import relative_path

_NAME = r"(?:[\w&]+\.+)?[\w&]+"
_LABEL = re.compile(r"""\blabel\s*=\s*('(?:[^']|'')*'|"(?:[^"]|"")*")""", re.I)
# `name(options)`, the options holding quoted text and one level of brackets
_WITH_OPTIONS = re.compile(
    rf"""({_NAME})\s*\(((?:'(?:[^']|'')*'|"(?:[^"]|"")*"|"""
    r"""\((?:[^()'"]|'[^']*'|"[^"]*")*\)|[^()'"])*)\)""",
)
_STARTS = re.compile(
    r"(data\s+(?!=)|create\s+(?:table|view)\s+|modify\s+)", re.I
)


def labelled(statements: Iterable[Walked]) -> Iterable[tuple[str, str]]:
    """Find the label that each statement gives a table.

    Each `data`, `create table` and PROC DATASETS `modify` that labels a
    table is reported in order. A `modify` takes the library of the last
    PROC DATASETS before it.

    Args:
        statements: The walked statements of a job, in order.

    Yields:
        The table as written, and its label.
    """
    library = "work"
    for statement in statements:
        text = statement.text
        if found := re.match(r"proc\s+datasets\b(.*)$", text, re.I | re.S):
            option = re.search(r"\blib(?:rary)?\s*=\s*(\w+)", found[1], re.I)
            library = option[1] if option else "work"
            continue
        if not (start := _STARTS.match(text)):
            continue
        word = start[1].lower()
        for found in _WITH_OPTIONS.finditer(text, start.end()):
            ref, options = found.groups()
            # Without a query after it, the brackets of `create table`
            # hold columns, whose labels are their own.
            rest = text[found.end() :].lstrip()
            if word.startswith("create") and not rest.lower().startswith("as"):
                break
            if said := _LABEL.search(options):
                if word.startswith("modify"):
                    ref = f"{library}.{ref}"
                yield ref, quoted_text(said[1])


def header(code: str) -> str:
    """Find what the comment at the top of a job says of the job.

    Of a DI Studio box only its Description is taken. Where the comment is
    in doubt, nothing is taken.

    Args:
        code: The text of the job.

    Returns:
        The text of the comment, or an empty string.
    """
    found = re.match(r"\s*/\*(.*?)\*/", code, re.S)
    if not found:
        return ""
    lines = [
        re.sub(r"^\s*\*+|\*+\s*$", "", line).strip()
        for line in found[1].splitlines()
    ]
    di = any(line.startswith("Job:") for line in lines)
    if di or any(_SAYS.match(line) for line in lines):
        said: list[str] = []
        for line in lines:
            if start := _SAYS.match(line):
                said = [line[start.end() :]]
            elif said and line and not re.match(r"[\w ]+:|\W+$", line):
                said.append(line)
            elif said:
                break
        lines = said
    else:
        # A comment just above a step is about that step.
        rest = code[found.end() :]
        above_step = re.match(
            r"(?:[ \t]*\n?[ \t]*/\*.*?\*/)*[ \t]*\n?[ \t]*(data|proc)\b",
            rest,
            re.I | re.S,
        )
        lines = [line for line in lines if re.search(r"[A-Za-z0-9]", line)]
        if above_step or any(_NOT_SAID.search(line) for line in lines):
            return ""
    text = " ".join(line for line in lines if line)
    return text if re.search(r"[A-Za-z]", text) else ""


_SAYS = re.compile(r"(?:Description|Purpose)\s*:\s*", re.I)
# A licence, a ruled banner or a `Name: value` field.
_NOT_SAID = re.compile(
    r"copyright|licen[cs]|all rights reserved|\(c\)|[=#*_~-]{3}|^[\w ]{1,20}:",
    re.I,
)


def describe(
    tables: Iterable[Table],
    said: dict[str, list[tuple[Source, str, str]]],
    writers: dict[str, set[str]],
    headers: dict[str, str],
) -> None:
    """Set the description of each table that has a stated one.

    A label that the sources state settles the description. Otherwise the
    header of the writing jobs does, but only where they all give the same
    text.

    Args:
        tables: The tables to describe; each is changed in place.
        said: Table id to (source, job id or "", text) of each label.
        writers: Table id to the ids of the jobs that write it.
        headers: Job id to the header of the job.
    """
    for table in tables:
        seen = Column(
            table.id, table.id, table.name, table.layer, "UNKNOWN", True
        )
        for source, job, text in said.get(table.id, []):
            saw(seen, source, label=text, job=job)
        wrote = frozenset(writers.get(table.id, ()))
        if answer := stated(seen, "label", wrote):
            if answer.value:
                table.description = str(answer.value)
                table.description_evidence = answer.source.evidence
            continue
        texts = {headers[job] for job in wrote if headers.get(job)}
        if len(texts) == 1:
            table.description = texts.pop()
            table.description_evidence = "job_header"


def describe_tables(
    assembly: Assembly,
    writers: set[tuple[str, str]],
    metadata: dict[tuple[str, str], str],
    job_code: Mapping[str, JobCode],
    failures: Failures,
    code_dir: Path | None,
) -> None:
    """Describe each table of the Assembly from what the run says of it.

    Args:
        assembly: The Provenance under construction.
        writers: (job id, table id) of every table that a job writes.
        metadata: The metadata run's description by (libref, name).
        job_code: The code each job was read from.
        failures: Takes a job whose program cannot be read.
        code_dir: The folder of the code; None where there is none.
    """
    said: dict[str, list[tuple[Source, str, str]]] = {}
    headers: dict[str, str] = {}
    for job_id, (source, resolver, _, path) in job_code.items():
        mint = resolver.mint
        with failures.guard(job_id, relative_path(path, code_dir)):
            headers[job_id] = source.passwords.blank(header(source.code))
            # A later label of one job replaces its earlier one.
            labels: dict[str, str] = {}
            for ref, label in labelled(walk(source.code)):
                if ident := table_named(ref, mint):
                    labels[ident] = source.passwords.blank(label)
            for ident, label in labels.items():
                said.setdefault(ident, []).append(
                    (Source.CODE_STATEMENT, job_id, label)
                )
            for key, label in resolver.listings.labels.items():
                said.setdefault(mint.id_of(*key), []).append(
                    (Source.PROC_CONTENTS, job_id, label)
                )
    for table in assembly.tables.values():
        key = (table.libref.upper(), table.name.upper())
        if key in metadata:
            said.setdefault(table.id, []).append(
                (Source.METADATA_RUN, "", metadata[key])
            )
    wrote: dict[str, set[str]] = {}
    for job_id, table_id in writers:
        wrote.setdefault(table_id, set()).add(job_id)
    describe(assembly.tables.values(), said, wrote, headers)
