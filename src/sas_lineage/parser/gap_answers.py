"""Answers a person gave to Gaps: read, checked and put into the run.

An answer is pinned to the code it was given for by a fingerprint of three
parts: the text of the step (or macro call) where the Gap is, the macro
variables that code uses, and the code of the macros it calls. Where one of
those values is not known, a fourth part covers all macro code of the job and
of the shared files it uses, in program order. Comments and white space do
not count. No AI service is called here.

An answer may instead give the count of a `%do` that the code does not say,
pinned to the text of the loop, or what `given_answers` puts into the run: any
other macro value, and the columns of an imported table.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from itertools import zip_longest
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from sas_lineage.ids import column_id, table_id, table_lineage_id
from sas_lineage.models import (
    Column,
    Evidence,
    Gap,
    GapReason,
    Job,
    LineageChain,
    Span,
    StatementDraft,
    StepType,
    TableLineage,
)
from sas_lineage.parser import macro_text
from sas_lineage.parser.assembly import Assembly, ProgramText
from sas_lineage.parser.extractors._factory import new_column
from sas_lineage.parser.extractors.proc_sql import _bare_refs
from sas_lineage.parser.extractors.rsubmit import step_type_at
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.sql_tokeniser import (
    blank_comments,
    qualified_column_refs,
)
from sas_lineage.secrets import BLANK, blank, secret_name
from sas_lineage.translator.macros import Expander
from sas_lineage.translator.shared import DEFINITION, Library

if TYPE_CHECKING:
    from sas_lineage.parser.assembly import ProgramText
    from sas_lineage.parser.unsettled_names import UnsettledWrite

_KEYS = ("job", "table", "column", "reason", "macro")
_REQUIRED = {*_KEYS, "verdict", "fingerprint", "date"}
_VALUE = {
    "job",
    "macro_variable",
    "value",
    "source",
    "verdict",
    "fingerprint",
    "date",
}
_COLUMNS = {
    "job",
    "table",
    "columns",
    "source",
    "verdict",
    "fingerprint",
    "date",
}
_HOP = {"table", "column", "line"}
_MADE = {"made_in_step", "line"}
_TOKEN = re.compile(r"""'(?:[^']|'')*'|"(?:[^"]|"")*"|\w+|\S""")
_REFERENCE = re.compile(r"(?:\w|&+\w+\.?)*&+\w+\.?(?:\w|&+\w+\.?)*")
_STEP_END = re.compile(r"\b(?:run|quit)\s*;", re.IGNORECASE)
_CALL = re.compile(r"%(\w+)")
# A step that sets a macro variable, or runs code that may.
_SETTING = r"\bcall\s+(?:symput|execute|symdel)|\binto\s*:"
# What may set a variable and #247 does not follow: a call by a computed
# name, and code run from a string.
_UNFOLLOWED = re.compile(
    r"%&+\w|%(?:syscall|sysrput|input|window|goto|return|abort)\b"
    r"|\b(?:dosubl|resolve)\s*\(|\bcall\s+symdel\b",
    re.IGNORECASE,
)
_MACRO_CODE = re.compile(rf"{_SETTING}|%[\w&][\w&.]*", re.IGNORECASE)
_REST = re.compile(r"""(?:'[^']*'|"[^"]*"|[^;'"])*;?""")
_STEP_START = re.compile(
    r"(?<![\w.&%])(?:data|proc)\s+(?=[\w&])", re.IGNORECASE
)
_QUOTED = re.compile(r"""'[^']*'|"[^"]*\"""")
_BODY = re.compile(r"%macro\s+(\w+)|%mend\b[^;]*;?", re.IGNORECASE)
_CHANGED = (
    "the step where the Gap is",
    "a macro variable value it uses",
    "the code of a macro it calls",
    "the job's macro code",
)


class GapAnswerError(Exception):
    """The answers file, or the Gap asked for, cannot be used at all.

    Raised with the file and the reason when the file is not JSON or does
    not have the shape of the schema, and when the run has no such Gap.
    """


@dataclass
class Code:
    """A piece of SAS in one file: `source.code[start:end]`.

    The span is kept as offsets so that the code can be shown with its
    line numbers in the file it came from.
    """

    source: ProgramText
    start: int
    end: int

    @property
    def text(self) -> str:
        """Get the SAS text of the span.

        Returns:
            The code between the start and end offsets.
        """
        return self.source.code[self.start : self.end]

    def lines(self) -> list[tuple[int, str]]:
        """Split the span into lines, each with its number in the file.

        Returns:
            A tuple of the file line number and the text of each line of
            the span, in order.
        """
        first = self.source.code.count("\n", 0, self.start) + 1
        return list(enumerate(self.text.split("\n"), start=first))


@dataclass
class Pinned:
    """What one Gap's answer rests on.

    It holds the step where the Gap is and everything the step's code
    depends on, so that a change to any of it marks the answer stale.
    """

    step: Code
    macros: dict[str, list[Code]] = field(default_factory=dict)
    # NAME -> the value at the step, or None when it is not known.
    values: dict[str, str | None] = field(default_factory=dict)
    # The names whose value is not certain, and then all macro code of
    # the job.
    unsure: set[str] = field(default_factory=set)
    job_code: str | None = None
    # The names a macro that is not supplied may have changed.
    doubted: set[str] = field(default_factory=set)
    # A macro defined more than once -> its definitions in program order,
    # with the Gap's step among them.
    redefined: dict[str, list[str]] = field(default_factory=dict)

    @property
    def depends(self) -> str:
        """Say why the answer rests on the job's macro code.

        The sentence names the first uncertain macro variable and whether
        its value is known or merely not certain, for the report.
        """
        name = min(self.unsure)
        how = "known" if self.values[name] is None else "certain"
        return (
            "the answer depends on the job's macro code because "
            f"&{name} is not {how}"
        )

    @property
    def fingerprint(self) -> str:
        """A short hash for each part of the pinned code, joined with dashes.

        Each part is hashed on its own, so a change to one part cannot hide
        behind another. Comments and white space do not count.
        """
        parts = (
            _normal(self.step.text),
            json.dumps(self.values, sort_keys=True),
            json.dumps(
                {
                    name: self.redefined.get(name)
                    or sorted(_normal(c.text) for c in found)
                    for name, found in self.macros.items()
                },
                sort_keys=True,
            ),
        )
        if self.job_code is not None:
            parts += (self.job_code,)
        return "-".join(
            hashlib.sha256(blank(p).encode()).hexdigest()[:12] for p in parts
        )


def _normal(text: str) -> str:
    """Return `text` without its comments and white space.

    Args:
        text: SAS code.

    Returns:
        The tokens of the code, joined by single spaces.
    """
    return " ".join(_TOKEN.findall(blank_comments(text, statement_start=True)))


def _list_fault(answer: dict) -> str:
    """Say what is wrong with the shape of an answer that gives columns.

    Args:
        answer: An answer with a `columns` key.

    Returns:
        The fault in words, or an empty string when the answer is well
        formed.
    """
    names = answer["columns"]
    others = [v for k, v in answer.items() if k != "columns"]
    if (
        set(answer) != _COLUMNS
        or not (isinstance(names, list) and names)
        or not all(isinstance(v, str) for v in (*names, *others))
    ):
        listed = ", ".join(sorted(_COLUMNS))
        return f"a column list has {listed}, all text but the list"
    if answer["verdict"] not in ("accepted", "rejected"):
        return "verdict is accepted or rejected"
    return ""


def load(path: Path) -> list[dict]:
    """Read the answers of a file that has the shape of the schema.

    The shape is `docs/schemas/gap_answers.json`. Every answer is checked
    before any is used, so a bad answer stops the whole file.

    Args:
        path: The answers file.

    Returns:
        The answers, each one a dict, in file order.

    Raises:
        GapAnswerError: The file is not JSON, or an answer has the wrong
            shape.
    """

    def bad(why: str) -> GapAnswerError:
        """Make the error for a file or answer that is not usable.

        Args:
            why: What is wrong, in words.

        Returns:
            The error, with the file and the reason in its message.
        """
        return GapAnswerError(f"{path}: {why}")

    try:
        document = json.loads(path.read_text())
    except ValueError as error:
        raise bad(f"not JSON ({error})") from error
    if not isinstance(document, dict) or set(document) != {"answers"}:
        raise bad('the file is one object with one key, "answers"')
    if not isinstance(document["answers"], list):
        raise bad('"answers" is a list')
    for number, answer in enumerate(document["answers"], start=1):
        where = f"answer {number}"
        if not isinstance(answer, dict):
            raise bad(f"{where} is not an object")
        if "macro_variable" in answer:
            if set(answer) != _VALUE or not all(
                isinstance(v, str) for v in answer.values()
            ):
                raise bad(
                    f"{where}: a macro value has "
                    f"{', '.join(sorted(_VALUE))}, all text"
                )
            if answer["verdict"] not in ("accepted", "rejected"):
                raise bad(f"{where}: verdict is accepted or rejected")
            continue
        if "columns" in answer:
            if why := _list_fault(answer):
                raise bad(f"{where}: {why}")
            continue
        accepted = answer.get("verdict") == "accepted"
        if answer.get("verdict") not in ("accepted", "rejected"):
            raise bad(f"{where}: verdict is accepted or rejected")
        wanted = _REQUIRED | ({"hops"} if accepted else set())
        if missing := wanted - set(answer):
            raise bad(f"{where} has no {', '.join(sorted(missing))}")
        if unknown := set(answer) - _REQUIRED - {"hops"}:
            raise bad(f"{where}: unknown key {', '.join(sorted(unknown))}")
        for key in (*_KEYS, "fingerprint", "date"):
            value = answer[key]
            if not isinstance(value, str) and not (
                value is None and key in ("column", "macro")
            ):
                raise bad(f"{where}: {key} is text")
        if not accepted:
            continue
        hops = answer["hops"]
        if not isinstance(hops, list) or not hops:
            raise bad(f"{where}: an accepted answer has at least one hop")
        for hop in hops:
            if not (
                isinstance(hop, dict)
                and set(hop) - {"to"} in (_HOP, _MADE)
                and hop.get("made_in_step", True) is True
                and all(
                    isinstance(hop[k], str) for k in set(hop) & (_HOP | {"to"})
                )
            ):
                raise bad(
                    f"{where}: a hop is table, column and line, or "
                    "made_in_step (true) and line"
                )
    return document["answers"]


def supply(
    answers: list[dict], job: str, loops: list[UnsettledWrite]
) -> tuple[dict[str, str], list[dict]]:
    """Find the macro values the answers give `job`, and what became of each.

    An answer is applied only to a loop that writes tables and whose
    fingerprint still matches the loop. Any other answer is reported with
    the reason it was not used.

    Args:
        answers: Every answer in the answers file.
        job: The name of the job.
        loops: The unsettled writes of the job that have a loop count.

    Returns:
        The values to apply, by macro name, and one report row for each
        answer for the job, with its state and the reason.
    """
    values: dict[str, str] = {}
    told = []
    for number, answer in enumerate(answers, start=1):
        if "macro_variable" not in answer or "-" in answer["fingerprint"]:
            continue
        if answer["job"].upper() != job.upper():
            continue
        name = answer["macro_variable"].lstrip("&").lower()
        named = {w.loop for w in loops if name in w.counts}
        state, why = "applied", ""
        if not named:
            state = "not_needed"
            why = "no loop that writes tables waits for this value"
        elif answer["fingerprint"] not in named:
            state, why = "stale", "the loop has changed"
        elif answer["verdict"] == "rejected":
            state = "rejected"
        elif not re.fullmatch(r"\s*\d+\s*", answer["value"]):
            state, why = "refused", "a count is a whole number"
        else:
            values[name] = answer["value"]
        told.append(
            {
                "answer": number,
                "job": answer["job"],
                "macro_variable": name,
                "state": state,
                "why": why,
            }
        )
    return values, told


class JobCode(NamedTuple):
    """The code one job of a run was read from.

    Attributes:
        source: The job's own program, as the Statements are cut from it.
        resolver: The job's macro values.
        shared: The texts of the shared files the program uses.
        path: The path of the program's file.
    """

    source: ProgramText
    resolver: LogResolver
    shared: list[str]
    path: Path


@dataclass(frozen=True)
class RunCode:
    """The jobs of one run and the code behind them.

    Attributes:
        jobs: Each job by id.
        job_code: The code of each job that was read, by job id.
        resolvers: The log resolver of each job, by job id.
        code_dir: The folder of the programs, if code was given.
        macro_dirs: The folders of the shared macros.
    """

    jobs: Mapping[str, Job]
    job_code: Mapping[str, JobCode]
    resolvers: Mapping[str, LogResolver]
    code_dir: Path | None
    macro_dirs: tuple[Path, ...]


class Answering:
    """The Gaps of one run, seen by name, and the code behind each.

    An answer names its Gap by job, table, column, reason and macro, not by
    id, so this class turns those names into the ids of the run and back.
    """

    def __init__(self, assembly: Assembly, run_code: RunCode) -> None:
        """Index the jobs of the run by name.

        Args:
            assembly: The Provenance of the run.
            run_code: The jobs of the run and their code.
        """
        self.assembly = assembly
        self.code = run_code
        self.job_ids = {j.name.upper(): j.id for j in run_code.jobs.values()}

    def table_name(self, ident: str) -> str:
        """Give the name of a table as an answer writes it.

        Args:
            ident: The id of the table in the Provenance.

        Returns:
            The library and member name, in upper case, joined by a dot.
        """
        table = self.assembly.tables[ident]
        return f"{table.libref}.{table.name}".upper()

    def key(self, gap: Gap) -> tuple[str, ...]:
        """Build the key that identifies a Gap across runs.

        Args:
            gap: The Gap to key.

        Returns:
            The key of the job, table, column, reason and macro of the Gap.
        """
        column = self.assembly.columns.get(gap.column_id)
        return _key(
            {
                "job": self.code.jobs[gap.job_id].name,
                "table": self.table_name(gap.table_id),
                "column": column.name if column else None,
                "reason": gap.reason.value,
                "macro": gap.macro,
            }
        )

    def table(self, name: str, job_id: str) -> str | None:
        """Find the id of a table that an answer names.

        A temporary table of the job is looked for before a permanent one.

        Args:
            name: The library and member name, joined by a dot.
            job_id: The id of the job the answer is for.

        Returns:
            The id of the table, or None when the run has no such table.
        """
        libref, _, member = name.rpartition(".")
        for ident in (
            table_id(libref or "WORK", member, job_id, temporary=True),
            table_id(libref or "WORK", member),
        ):
            if ident in self.assembly.tables:
                return ident
        return None

    def column(self, table: str, name: str) -> str | None:
        """Find the id of a column of a table that an answer names.

        Args:
            table: The id of the table.
            name: The name of the column.

        Returns:
            The id of the column, or None when the run has no such column.
        """
        ident = column_id(table, name)
        return ident if ident in self.assembly.columns else None

    def pinned(self, gap: Gap, told: bool = False) -> Pinned | None:
        """Read the code that the Gap's step rests on.

        With `told`, the macro variables the Gap's own text names are taken
        in too, as those of a `%if` around the step: what an answer that
        gives a value rests on.

        Args:
            gap: The Gap whose step is read.
            told: Whether to take in the variables the Gap's text names.

        Returns:
            The step and what it rests on, or None when the run has no code
            for the Gap's step.
        """
        context = self.code.job_code.get(gap.job_id)
        place = gap.location
        if (
            context is None
            or place is None
            or place.path is None
            or place.kind != "file"
        ):
            return None
        source, resolver, shared, path = context
        if place.path != source.path:
            other = (self.code.code_dir or path.parent) / place.path
            if not other.is_file():
                return None
            source = type(source)(
                other.read_text(errors="replace"),
                place.path,
                source.passwords,
            )
        step = _region(source, place.start_line, place.end_line)
        found = Pinned(step)
        library = Library(
            self.code.code_dir, self.code.macro_dirs
        ).for_program(context.source.path)
        job_code = context.source.code
        files = [job_code, *shared]
        found.macros = _called([step.text], files, context.source, library)
        if source.path == context.source.path:
            before = job_code[: step.start]
        else:
            included = job_code.find(Path(source.path).name)
            before = job_code[: included if included >= 0 else None]
            before += "\n" + source.code[: step.start]
        shown_job = blank_comments(job_code, statement_start=True)
        every = sorted(_bodies(shown_job), key=lambda body: body[1])
        for name in found.macros:
            own = [(at, job_code[at:end]) for n, at, end in every if n == name]
            if len(own) > 1:
                earlier = sum(at < len(before) for at, _ in own)
                texts = [_normal(text) for _, text in own]
                texts.insert(earlier, "<step>")
                found.redefined[name] = texts
        # Values as the step finds them: a call in it cannot doubt itself.
        resolver.enter(blank_comments(before, statement_start=True))
        texts = [step.text] + [
            c.text for defined in found.macros.values() for c in defined
        ]
        shown = [blank_comments(c, statement_start=True) for c in files]
        unfollowed = any(_UNFOLLOWED.search(c) for c in shown)
        names = _variables(texts, resolver.value_here)
        if told:
            named = re.findall(r"&(\w+)", gap.context)
            names = sorted({*names, *(n.upper() for n in named)})
        for name in names:
            value = resolver.value_here(name)
            if value is not None and resolver.doubted(f"&{name}"):
                found.doubted.add(name)
            if (
                value is None
                or unfollowed
                or resolver.doubted(f"&{name}")
                or resolver.rests_on_log(name)
            ):
                found.unsure.add(name)
            if value is not None:
                value = (
                    BLANK
                    if secret_name(name)
                    else source.passwords.blank_value(value)
                )
            found.values[name] = value
        if found.unsure:
            # A name made at run time may be any macro of the folders.
            if any(re.search(r"%\w*&", c) for c in shown):
                library.macro_file("", True)
                for other in sorted(set(library.index.values())):
                    text = other.read_text(errors="replace")
                    shown.append(blank_comments(text, statement_start=True))
            found.job_code = "\n".join(
                _normal(source.passwords.blank(piece))
                for code in shown
                for piece in _macro_code(code)
            )
        return found


def _called(
    texts: list[str],
    files: list[str],
    job_source: ProgramText,
    library: Library,
) -> dict[str, list[Code]]:
    """Find the definitions of the macros that `texts` call, and of those.

    The search follows the calls inside each macro found, so a macro that
    is only reached through another is found too.

    Args:
        texts: The SAS code to start from.
        files: The code of the job and of its shared files.
        job_source: The program of the job, that the definitions are cut
            from.
        library: The macro folders to search for a definition.

    Returns:
        The definitions of each macro called, by its lower case name.
    """
    found: dict[str, list[Code]] = {}
    pending = list(texts)
    while pending:
        text = blank_comments(pending.pop(), statement_start=True)
        for name in (n.lower() for n in _CALL.findall(text)):
            if name in found:
                continue
            if defined := _definitions(name, files, job_source, library):
                found[name] = defined
                pending += [c.text for c in defined]
    return found


def _variables(
    texts: list[str], value_of: Callable[[str], str | None]
) -> list[str]:
    """Name each macro variable that `texts` resolve.

    Args:
        texts: The SAS code to read.
        value_of: Gives the value of a macro variable, or None when it is
            not known.

    Returns:
        The upper case name of each macro variable the code resolves, sorted.
    """
    asked: set[str] = set()

    def recorded(name: str) -> str | None:
        """Record a macro variable the code asks for, then give its value.

        Args:
            name: The name of the macro variable.

        Returns:
            The value of the macro variable, or None when it is not known.
        """
        asked.add(name.upper())
        return value_of(name)

    for text in texts:
        text = blank_comments(text, statement_start=True)
        for word in _REFERENCE.findall(text):
            macro_text.substitute(word, recorded)
    return sorted(asked)


def _macro_code(code: str) -> list[str]:
    """Pick out the macro code of `code`, in order.

    Each macro definition is taken whole. Outside them, each macro statement
    and call is taken, and each step that sets a macro variable.

    Args:
        code: SAS code, with its comments blanked.

    Returns:
        The pieces of macro code, in the order they appear in `code`.
    """
    bodies = _bodies(code)
    bare = _QUOTED.sub(lambda m: " " * len(m.group()), code)
    found = [(start, code[start:end]) for _, start, end in bodies]
    for m in _MACRO_CODE.finditer(code):
        start, end = m.start(), m.end()
        if any(first <= start < last for _, first, last in bodies):
            continue
        if m.group().startswith("%"):
            opened = re.compile(r"\s*\(").match(code, end)
            if opened:
                end = max(end, Expander.paren_end(code, opened.end() - 1) + 1)
            end = _REST.match(code, end).end()
        else:
            # From the step's own first word to its `run` or `quit`.
            own = [s.start() for s in _STEP_START.finditer(bare, 0, start)]
            stop = _STEP_END.search(bare, end)
            start = own[-1] if own else 0
            end = stop.end() if stop else len(code)
        found.append((start, code[start:end]))
    return [text for _, text in sorted(found)]


def _bodies(code: str) -> list[tuple[str, int, int]]:
    """Find each macro defined in `code`, with where its definition is.

    A macro that is opened but never closed runs to the end of `code`.

    Args:
        code: SAS code, with its comments blanked.

    Returns:
        The lower case name, the start and the end of each macro, in the
        order each one is closed.
    """
    opened: list[tuple[str, int]] = []
    found = []
    for m in _BODY.finditer(code):
        if m[1]:
            opened.append((m[1].lower(), m.start()))
        elif opened:
            found.append((*opened.pop(), m.end()))
    return found + [(name, start, len(code)) for name, start in opened]


def _key(answer: dict) -> tuple[str, ...]:
    """Make the key of an answer, or of a Gap, in upper case.

    Args:
        answer: A dict with the keys of an answer, such as job and table.

    Returns:
        The values of the keys, in the order of the answer keys, with each
        value in upper case and an empty text for a missing value.
    """
    return tuple((answer[k] or "").upper() for k in _KEYS)


def _region(source: ProgramText, first: int, last: int) -> Code:
    """Find the code of the lines of a step.

    A call that goes on past its first line is taken to its end.

    Args:
        source: The program the step is in.
        first: The first line of the step, counted from 1.
        last: The last line of the step, counted from 1.

    Returns:
        The span of the step in the program, without its surrounding white
        space.
    """
    starts = [0] + [m.end() for m in re.finditer("\n", source.code)]
    start = starts[first - 1]
    end = starts[last] - 1 if last < len(starts) else len(source.code)
    shown = blank_comments(source.code, statement_start=True)
    if first == last and not shown[start:end].rstrip().endswith(";"):
        call = re.compile(r"%\w+\s*(?=\()").search(shown, start, end)
        close = Expander.paren_end(shown, call.end()) if call else -1
        after = shown.find(";", close + 1 if close > 0 else end)
        if close > 0:
            tail = re.compile(r"\s*;").match(shown, close + 1)
            end = max(end, tail.end() if tail else close + 1)
        elif after > 0:
            end = after + 1
    start += len(source.code[start:end]) - len(source.code[start:end].lstrip())
    return Code(source, start, start + len(source.code[start:end].rstrip()))


def _definitions(
    name: str,
    files: list[str],
    job_source: ProgramText,
    library: Library,
) -> list[Code]:
    """Find every `%macro name ... %mend` the program may run.

    The definition is looked for in the job's own code, in its shared files
    and in the macro folders, with the same text kept once.

    Args:
        name: The lower case name of the macro.
        files: The code of the job, then of its shared files.
        job_source: The program of the job.
        library: The macro folders to search.

    Returns:
        Each definition found, cut from the code it is in.
    """
    others = []
    path = library.macro_file(name, True)
    if path is not None:
        others.append((path.read_text(errors="replace"), path.name))
    others += [(text, "included code") for text in files[1:]]
    found: list[Code] = []
    seen: set[str] = set()
    for code, where in [(files[0], job_source.path), *others]:
        shown = blank_comments(code, statement_start=True)
        for m in DEFINITION.finditer(shown):
            if m.group(1).lower() != name:
                continue
            mend = re.compile(r"%mend\b[^;]*;?", re.I).search(shown, m.end())
            source = type(job_source)(code, where, job_source.passwords)
            made = Code(source, m.start(), mend.end() if mend else len(code))
            if made.text not in seen:
                seen.add(made.text)
                found.append(made)
    return found


@dataclass
class Settled:
    """What the answers change.

    It holds the hops and Gaps that the answers leave in the run, and the
    report of each answer, so that the caller can show what was done.
    """

    edges: list[LineageChain] = field(default_factory=list)
    table_edges: list[TableLineage] = field(default_factory=list)
    gaps: list[Gap] = field(default_factory=list)
    made_statements: set[str] = field(default_factory=set)
    report: list[dict] = field(default_factory=list)
    # The hops a person's answer takes the place of, or turns down.
    dropped: list[LineageChain] = field(default_factory=list)


def apply(
    assembly: Assembly,
    run_code: RunCode,
    answers: list[dict],
    gaps: list[Gap],
) -> Settled:
    """The hops of the accepted answers and the Gaps that are left.

    Args:
        assembly: The Provenance of the run; takes the columns and
            Statements the answers make.
        run_code: The jobs of the run and their code.
        answers: The answers as loaded.
        gaps: The Gaps of the run; the context of some is added to.

    Returns:
        What the answers settle. `report` says of each answer whether it
        was applied, rejected, stale, not_needed or refused, and why.
    """
    run = Answering(assembly, run_code)
    settled = Settled()
    # An answer is about a step, however the tool writes its Gap today.
    by_step: dict[tuple, list[Gap]] = {}
    for gap in gaps:
        by_step.setdefault(_step_of(run.key(gap)), []).append(gap)
    states: dict[int, tuple[str, str]] = {}

    def tell(number: int, state: str, why: str = "") -> None:
        """Record the state of an answer, and why it has that state.

        Args:
            number: The answer's place in the answers file, counted from 1.
            state: The state the answer ends in, such as applied.
            why: The reason, when there is one.
        """
        states[number] = (state, why)

    asked: list[Asked] = []
    for number, answer in enumerate(answers, start=1):
        if "macro_variable" in answer or "columns" in answer:
            continue
        found = _read(run, by_step, number, answer)
        if isinstance(found, Asked):
            asked.append(found)
        else:
            tell(number, *found)
    for number, state, why in _clashes(asked):
        tell(number, state, why)
    pending = [a for a in asked if a.number not in states]
    closed: set[str] = set()
    answered: dict[str, dict[str, None]] = {}
    # An answer may build on another one: again until nothing more applies.
    again = True
    while again:
        again = False
        for one in list(pending):
            problems = _try(run, settled, one, closed, answered)
            if problems:
                tell(one.number, "refused", _said(run, one, problems))
            else:
                pending.remove(one)
                tell(one.number, one.state)
                again = True
    for one in pending:
        for other in asked:
            state = states[other.number][0]
            if state != "applied" and other.gives & one.missing:
                tell(
                    one.number,
                    "refused",
                    f"waits for answer {other.number}, which no longer "
                    "applies",
                )
    for gap in gaps:
        if gap.id in answered:
            gap.context += (
                f". A person answered for {', '.join(answered[gap.id])}; "
                "the other columns are not known"
            )
    settled.report = [
        {
            "answer": number,
            **{k: answers[number - 1][k] for k in _KEYS},
            "state": state,
            "why": why,
        }
        for number, (state, why) in sorted(states.items())
    ]
    settled.gaps = [g for g in gaps if g.id not in closed]
    return settled


@dataclass
class Asked:
    """An answer and where it lands in this run.

    It is made once the answer's job, table and Gap are found, and is
    checked against the other answers before any of them is applied.
    """

    number: int
    answer: dict
    job: str
    table: str
    # Column name, upper case -> (name as written, its hops, the Gap). A
    # rejected answer has no hops, and None stands for the whole step.
    claims: dict
    state: str
    # The columns it gives, and the source columns it did not find.
    gives: set = field(default_factory=set)
    missing: set = field(default_factory=set)


def _step_of(key: tuple[str, ...]) -> tuple[str, ...]:
    """Drop the column from a Gap's key, leaving the step it is in.

    Args:
        key: The key of a Gap, as `Answering.key` makes it.

    Returns:
        The job, table, reason and macro of the Gap, without its column.
    """
    return (key[0], key[1], *key[3:])


def _read(
    run: Answering, by_step: dict, number: int, answer: dict
) -> tuple[str, str] | Asked:
    """Read one answer as Asked, or stop with its state and why.

    Args:
        run: The run the answer is for.
        by_step: The Gaps of the run, grouped by their step.
        number: The answer's place in the answers file, counted from 1.
        answer: The answer as loaded.

    Returns:
        The Asked when the answer names a job, table and Gap of the run,
        or else a tuple of its state and the reason it goes no further.
    """
    if answer["reason"] not in {r.value for r in GapReason}:
        known = ", ".join(r.value for r in GapReason)
        return (
            "refused",
            f"{answer['reason']} is not a known reason: {known}",
        )
    accepted = answer["verdict"] == "accepted"
    if not accepted and "hops" in answer:
        return "refused", "a rejected answer has no hops"
    job = run.job_ids.get(answer["job"].upper())
    if job is None:
        return "refused", f"there is no job {answer['job']}"
    table = run.table(answer["table"], job)
    if table is None:
        return "refused", f"there is no table {answer['table']}"
    hops = answer.get("hops", [])
    column = answer["column"]
    if column and any("to" in hop for hop in hops):
        return "refused", "`to` is only for a Gap with no column"
    wanted: dict = {}
    for hop in hops:
        name = column or hop.get("to", "")
        if not re.fullmatch(r"[A-Za-z_]\w{0,31}", name):
            return (
                "refused",
                "no column of the Gap's table is known: each hop names "
                "one in `to`",
            )
        wanted.setdefault(name.upper(), (name, []))[1].append(hop)
    if not accepted:
        wanted = {column.upper() if column else None: (column, [])}

    here = by_step.get(_step_of(_key(answer)), [])
    at: dict = {}
    for key, (name, _) in wanted.items():
        ident = name and column_id(table, name)
        own = [g for g in here if g.column_id == ident] if ident else here
        at[key] = own or [g for g in here if g.column_id is None]
    if accepted:
        # A hop the tool finds itself needs no answer, unless in doubt.
        unfound = {
            key: (
                name,
                [h for h in found if not _found(run, job, table, name, h)],
            )
            for key, (name, found) in wanted.items()
        }
        doubted = {
            key
            for key, (name, _) in wanted.items()
            if any(g.column_id == column_id(table, name) for g in at[key])
        }
        if not doubted and not any(h for _, h in unfound.values()):
            return "not_needed", "the run finds every hop it gives"
        wanted = {
            key: value
            for key, value in wanted.items()
            if key in doubted or unfound[key][1]
        }
    claims: dict = {}
    for key, (name, found) in wanted.items():
        if not at[key]:
            if not accepted:
                return "not_needed", "the run has no such Gap any more"
            if column and not run.column(table, column):
                return (
                    "refused",
                    f"there is no column {answer['table']}.{column}",
                )
            return (
                "stale",
                "the run has no Gap there any more, and does not find "
                "every hop it gives",
            )
        pinned = [(g, run.pinned(g)) for g in at[key]]
        matching = [
            (g, p)
            for g, p in pinned
            if p and p.fingerprint == answer["fingerprint"]
        ]
        if not matching:
            why = _why_stale(answer, [p for _, p in pinned if p])
            return "stale", f"{why}; {_again(at[key][0])}"
        # A value in doubt at one Gap only does not tell two apart.
        alike = [
            (g, p)
            for g, p in pinned
            if p and _code_of(p.fingerprint) == _code_of(answer["fingerprint"])
        ]
        if len(alike) > 1:
            matching = alike
        if len(matching) > 1 and key is not None:
            return (
                "refused",
                f"{len(matching)} Gaps have this code and these values and "
                "cannot be told apart: it is applied to none",
            )
        claims[key] = (name, found, matching)
    if accepted and answer["reason"] == "no_statement":
        return "refused", "this Gap has its hop, only its code is unknown"
    asked = Asked(
        number,
        answer,
        job,
        table,
        claims,
        "applied" if accepted else "rejected",
    )
    asked.gives = {(table, key) for key in claims} if accepted else set()
    return asked


def _clashes(asked: list[Asked]) -> Iterator[tuple[int, str, str]]:
    """Find the answers that clash with another, or repeat it.

    Two answers clash when they say something else about one column of one
    step. An answer that says the same thing again is a repeat.

    Args:
        asked: The answers that name a Gap of the run.

    Yields:
        For each answer that is refused, its place in the answers file, its
        state, which is refused, and the reason.
    """

    def said(one: Asked, key: str | None) -> str:
        """Give what an answer says about one column, as comparable text.

        Args:
            one: The answer.
            key: The upper case column name, or None for the whole step.

        Returns:
            The verdict and the hops of the answer for that column, as JSON
            text, without the `to` names.
        """
        hops = one.claims[key][1]
        return json.dumps(
            [one.answer["verdict"]]
            + sorted(
                json.dumps(
                    {k: v for k, v in h.items() if k != "to"}, sort_keys=True
                )
                for h in hops
            )
        )

    def about(one: Asked, other: Asked) -> set[str | None]:
        """Find the columns that two answers both say something about.

        Args:
            one: The first answer.
            other: The second answer.

        Returns:
            The upper case column names both answers claim, and None when
            one of them rejects the whole step against hops given for it.
        """
        same = one.claims.keys() & other.claims.keys()
        # A rejection of the whole step against hops given for it.
        for a, b in ((one, other), (other, one)):
            if None in a.claims and b.answer["column"] is None:
                same.add(None)
        return same

    refused: dict[int, set[int]] = {}
    repeated = []
    for i, one in enumerate(asked):
        for other in asked[i + 1 :]:
            step = (_step_of(_key(one.answer)), one.answer["fingerprint"])
            if step != (
                _step_of(_key(other.answer)),
                other.answer["fingerprint"],
            ):
                continue
            same = about(one, other)
            if any(
                None in same or said(one, k) != said(other, k) for k in same
            ) and not (
                one.claims.keys() == other.claims.keys()
                and all(said(one, k) == said(other, k) for k in one.claims)
            ):
                group = refused.get(one.number, set()) | {
                    one.number,
                    other.number,
                }
                for number in group:
                    refused[number] = group
            elif one.claims.keys() == other.claims.keys() and same:
                repeated.append(other.number)
    # Each group is said once, at its first answer.
    first = {min(group) for group in refused.values()}
    for number, group in refused.items():
        if number in first:
            listed = ", ".join(map(str, sorted(group)))
            why = f"answers {listed} disagree: none is applied"
        else:
            why = "an earlier answer is for the same Gap"
        yield number, "refused", why
    for number in repeated:
        if number not in refused:
            yield number, "refused", "an earlier answer is for the same Gap"


def _again(gap: Gap) -> str:
    """Say how to see a Gap again in the report.

    Args:
        gap: The Gap to point at.

    Returns:
        The words that name the command showing the Gap.
    """
    return f"see it again with --show-gap {gap.id}"


def _said(run: Answering, one: Asked, problems: list[str]) -> str:
    """Join the problems of a refused answer, with how to see its Gap.

    Args:
        run: The run the answer is for.
        one: The answer that is refused.
        problems: What is wrong with it, in words.

    Returns:
        The problems, joined by semicolons, and the pointer to the Gap.
    """
    gap = next(iter(one.claims.values()))[2][0][0]
    return f"{'; '.join(problems)}; {_again(gap)}"


def _found(
    run: Answering, job: str, table: str, name: str, hop: dict[str, str]
) -> bool:
    """Check whether the tool itself finds a hop, without an answer.

    Args:
        run: The run the hop is in.
        job: The id of the job.
        table: The id of the table the hop writes.
        name: The name of the column the hop writes.
        hop: The hop as the answer gives it.

    Returns:
        True when the run has the column and the hop, so no answer is needed.
    """
    target = run.assembly.columns.get(column_id(table, name))
    if target is None:
        return False
    if "table" not in hop:
        return job in target.generated_in
    source = run.table(hop["table"], job)
    ident = source and column_id(source, hop["column"])
    return any(
        (e.job_id, e.mart_column_id, e.source_column_id)
        == (job, target.id, ident)
        for e in run.assembly.hops
    )


def _try(
    run: Answering,
    settled: Settled,
    one: Asked,
    closed: set[str],
    answered: dict,
) -> list[str]:
    """Apply the answer, or say what is wrong with it.

    Args:
        run: The run the answer is put into.
        settled: Takes what the answer settles.
        one: The answer and where it lands.
        closed: Takes the ids of the Gaps the answer closes.
        answered: Takes the columns answered of Gaps with no column.

    Returns:
        A line for each thing wrong with it; empty when it was applied.
    """
    assembly = run.assembly
    if one.state == "rejected":
        for _, _, matching in one.claims.values():
            for gap, pinned in matching:
                settled.dropped += _doubtful_hops(assembly, gap, pinned)
                gap.context += (
                    ". A proposed answer was turned down on "
                    f"{one.answer['date']}"
                )
        return []
    problems: list[str] = []
    landed = []
    one.missing = set()
    for name, hops, matching in one.claims.values():
        ((gap, pinned),) = matching
        made, wrong = _hops(run, one, pinned, hops)
        problems += wrong + _targets(run, one, gap, pinned, name, hops)
        landed.append((name, hops, made, gap, pinned))
    if problems:
        return list(dict.fromkeys(problems))
    for name, hops, made, gap, pinned in landed:
        if gap.column_id:
            settled.dropped += _doubtful_hops(assembly, gap, pinned)
            closed.add(gap.id)
        else:
            answered.setdefault(gap.id, {})[name] = None
        _add(assembly, settled, gap, name, hops, made)
    return []


def _code_of(fingerprint: str) -> list[str]:
    """Take the parts of a fingerprint that name the code.

    The later parts are the values and the macros, which change without the
    code changing, so a stale answer is judged on the first three.

    Args:
        fingerprint: The fingerprint, its parts joined by hyphens.

    Returns:
        The first three parts of the fingerprint.
    """
    return fingerprint.split("-")[:3]


def _why_stale(answer: dict, found: list[Pinned]) -> str:
    """Say in words what has changed since an answer was given.

    Args:
        answer: The answer as the file gives it, with its date and
            fingerprint.
        found: The pinned code of the steps the Gap may be in.

    Returns:
        The reason the answer no longer fits the code, in words.
    """
    if not found:
        return "the run has no code for the Gap's step"
    old = answer["fingerprint"].split("-")
    # Of several Gaps, the one the answer is nearest to.
    nearest = max(
        found,
        key=lambda p: sum(
            a == b for a, b in zip(old, p.fingerprint.split("-"), strict=False)
        ),
    )
    new = nearest.fingerprint.split("-")
    if len(old) not in (3, 4):
        return "its fingerprint is not one this tool writes"
    changed = [
        what for what, a, b in zip_longest(_CHANGED, old, new) if a != b
    ]
    why = f"{' and '.join(changed)} changed since {answer['date']}"
    if nearest.job_code is not None:
        why += f" ({nearest.depends})"
    return why


def _hops(
    run: Answering, one: Asked, pinned: Pinned, hops: list[dict[str, str]]
) -> tuple[list[tuple[tuple[str, str] | None, Code | None]], list[str]]:
    """Match each hop of an answer to its source column and its code line.

    A hop that names no table has no source, so it only needs its line in
    the code.

    Args:
        run: The run the answer is checked against.
        one: The answer and where it lands.
        pinned: The code of the Gap's step.
        hops: The hops the answer gives, each with its table, column and
            line.

    Returns:
        The source and code line of each hop, and a line for each thing
        wrong with the hops.
    """
    made, problems = [], []
    codes = [pinned.step] + [c for d in pinned.macros.values() for c in d]
    for hop in hops:
        source = None
        if "table" in hop:
            table = run.table(hop["table"], one.job)
            name = hop["column"]
            if table is None:
                problems.append(f"there is no table {hop['table']}")
            elif not (
                run.column(table, name)
                or _on_line(run, pinned, table, name, blank(hop["line"]))
            ):
                one.missing.add((table, name.upper()))
                problems.append(f"there is no column {hop['table']}.{name}")
            else:
                source = (table, name)
        cited = _normal(blank(hop["line"]))
        code = next(
            (
                c
                for c in codes
                for _, line in c.lines()
                if cited and _normal(c.source.passwords.blank(line)) == cited
            ),
            None,
        )
        if code is None:
            problems.append(
                f"the line is not in the code: {blank(hop['line']).strip()}"
            )
        made.append((source, code))
    return made, problems


# Words of a statement that `_bare_refs`, made for expressions, lets through.
_CLAUSES = frozenset(
    "SELECT FROM WHERE GROUP BY ORDER HAVING ON JOIN LEFT RIGHT INNER OUTER "
    "FULL CROSS UNION EXCEPT INTERSECT INTO VALUES INSERT CREATE TABLE VIEW "
    "SET MERGE UPDATE MODIFY DATA IF DO TO OUTPUT KEEP DROP RENAME RETAIN "
    "LENGTH RUN QUIT PROC SQL".split()
)


def _reads(line: str, name: str) -> bool:
    """Check whether a line reads a column, not just names it.

    A function, a word of the language, a comment or the new name after `as`
    does not count as a read.

    Args:
        line: The line of code.
        name: The name of the column.

    Returns:
        True when the line reads a column of that name.
    """
    line = blank_comments(line, statement_start=True)
    line = re.sub(r"\bas\s+\w+", " ", line, flags=re.IGNORECASE)
    if name.lower() in qualified_column_refs(line):
        return True
    return name.upper() in _bare_refs(line) and name.upper() not in _CLAUSES


def _on_line(
    run: Answering, pinned: Pinned, table: str, name: str, line: str
) -> bool:
    """Check whether a cited line reads a column that no metadata lists.

    Such a column may still belong to the table, so the line is taken as
    evidence for it unless a qualifier in the step points at another table.

    Args:
        run: The run the answer is checked against.
        pinned: The code of the Gap's step.
        table: The id of the table the column may belong to.
        name: The name of the column.
        line: The cited line of code, with its passwords blanked.

    Returns:
        True when the line is evidence that the table has the column.
    """
    if not re.fullmatch(r"[A-Za-z_]\w{0,31}", name):
        return False
    if not (_named(run, line, name) and _reads(line, name)):
        return False
    listed = any(
        Evidence.METADATA_QUERY in c.evidence
        for c in run.assembly.columns.values()
        if c.table_id == table
    )
    if listed:
        return False
    before = re.findall(
        rf"(?:(?<![\w.&])(\w+)\.|(?<![\w.&%]))\b{name}(?![\w.])",
        line,
        re.IGNORECASE,
    )
    if not before or "" in before:
        return True
    step = blank_comments(pinned.step.text, statement_start=True)
    return any(_means(run, step, q, table) for q in before)


def _means(run: Answering, step: str, qualifier: str, table: str) -> bool:
    """Check whether a qualifier in the step may stand for a table.

    A qualifier stands for the table when it is the table's name, or when no
    other table the run knows is written with that alias.

    Args:
        run: The run the answer is checked against.
        step: The text of the step.
        qualifier: The word before the dot in a column reference.
        table: The id of the table.

    Returns:
        True when the qualifier may refer to the table.
    """
    name = run.table_name(table)
    if qualifier.upper() == name.rpartition(".")[2]:
        return True
    others = []
    for ident in run.assembly.tables:
        other = run.table_name(ident)
        written = re.escape(other)
        if other.startswith("WORK."):
            written = rf"(?:WORK\.)?{re.escape(other[5:])}"
        if re.search(
            rf"(?<![\w.]){written}\s+(?:as\s+)?{qualifier}(?![\w.])",
            step,
            re.IGNORECASE,
        ):
            others.append(other)
    return not others or name in others


def _targets(
    run: Answering,
    one: Asked,
    gap: Gap,
    pinned: Pinned,
    column: str,
    hops: list[dict[str, str]],
) -> list[str]:
    """Say what is wrong with the column the hops fill, if the Gap has none.

    The column must be named by the code: by a hop's line, by a step that
    copies its source, or by a later step that reads the table.

    Args:
        run: The run the answer is checked against.
        one: The answer and where it lands.
        gap: The Gap the answer is for.
        pinned: The code of the Gap's step.
        column: The name of the column the hops fill.
        hops: The hops the answer gives.

    Returns:
        A line for each thing wrong, empty when the column is named.
    """
    if gap.column_id or run.column(one.table, column):
        return []
    later = None
    for hop in hops:
        if _named(run, blank(hop["line"]), column) or _copied(
            run, one, gap, pinned, column, hop
        ):
            continue
        if later is None:
            later = _later_readers(run, gap, pinned)
        texts = later + ([pinned.step.text] if one.answer["column"] else [])
        if any(_named(run, step, column) for step in texts):
            continue
        if one.answer["column"]:
            return [f"there is no column {one.answer['table']}.{column}"]
        return [
            "no column of the Gap's table is known, and neither the "
            f"line nor a later step that reads it names {column}"
        ]
    return []


def _copied(
    run: Answering,
    one: Asked,
    gap: Gap,
    pinned: Pinned,
    column: str,
    hop: dict[str, str],
) -> bool:
    """Check whether the step copies the hop's source table whole.

    A column copied with the whole table needs no line of its own in the
    code. The source column must exist, or it is recorded as missing.

    Args:
        run: The run the answer is checked against.
        one: The answer and where it lands.
        gap: The Gap the answer is for.
        pinned: The code of the Gap's step.
        column: The name of the column the hops fill.
        hop: The hop, with its source table and column.

    Returns:
        True when the step copies the source table, so the column comes too.
    """
    source = "table" in hop and run.table(hop["table"], one.job)
    if source not in gap.source_table_ids:
        return False
    if hop["column"].upper() != column.upper():
        return False
    if not run.column(source, column):
        one.missing.add((source, column.upper()))
        return False
    name = run.table_name(source)
    written = re.escape(name)
    if name.startswith("WORK."):
        written = rf"(?:WORK\.)?{re.escape(name[5:])}"
    step = blank_comments(pinned.step.text, statement_start=True)
    return bool(
        re.search(
            rf"\b(?:set|merge)\b[^;]*?(?<![\w.]){written}(?![\w.])",
            step,
            re.IGNORECASE,
        )
        or re.search(r"(?i)\bselect\s+(?:\w+\.)?\*", step)
    )


def _named(run: Answering, text: str, column: str) -> bool:
    """Check whether code names a column, ignoring quoted text and tables.

    Args:
        run: The run the answer is checked against.
        text: The code to search.
        column: The name of the column.

    Returns:
        True when the code names the column.
    """
    text = re.sub(r"'[^']*'|\"[^\"]*\"", "''", text)
    for table in run.assembly.tables:
        text = re.sub(
            rf"(?<![\w.]){re.escape(run.table_name(table))}(?!\w)",
            " ",
            text,
            flags=re.IGNORECASE,
        )
    return bool(
        re.search(rf"(?<![\w&%]){column}(?![\w.])", text, re.IGNORECASE)
    )


def _later_readers(run: Answering, gap: Gap, pinned: Pinned) -> list[str]:
    """Find the steps after the Gap's step that read its table.

    A WORK table is local to its job, so only the job of the Gap is searched
    for it. Any other table may be read by steps in other jobs too.

    Args:
        run: The run the answer is checked against.
        gap: The Gap whose table is read.
        pinned: The code of the Gap's step.

    Returns:
        The text of each step that reads the table.
    """
    name = run.table_name(gap.table_id)
    short = name.removeprefix("WORK.")
    table = re.escape(name)
    if short != name:
        table = rf"(?:WORK\.)?{re.escape(short)}"
    reads = re.compile(
        r"(?:\b(?:set|merge)\b[^;]*?|\b(?:from|join)\s+|\bdata\s*=\s*)"
        rf"(?<![\w.]){table}(?![\w.])",
        re.IGNORECASE,
    )
    found = []
    for job, (source, *_) in run.code.job_code.items():
        start = 0
        if job == gap.job_id:
            if pinned.step.source.path != source.path:
                continue
            start = pinned.step.end
        elif short != name:
            continue
        code = blank_comments(source.code, statement_start=True)[start:]
        steps = re.split(r"(?i)\b(?:run|quit)\s*;", code)
        found += [step for step in steps if reads.search(step)]
    return found


def _doubtful_hops(
    assembly: Assembly, gap: Gap, pinned: Pinned
) -> list[LineageChain]:
    """Find the hops drawn beside the Gap from a value that is in doubt.

    A column the step also names in its own text keeps its hop.

    Args:
        assembly: The Provenance of the run.
        gap: The Gap the hops are beside.
        pinned: The code of the Gap's step.

    Returns:
        The hops in doubt.
    """
    found = []
    for edge in assembly.hops:
        column = assembly.columns.get(edge.source_column_id)
        if column is None or (
            edge.job_id,
            edge.step_name,
            edge.mart_column_id,
        ) != (gap.job_id, gap.step_name, gap.column_id):
            continue
        name = column.name.upper()
        logic = edge.transformation_logic
        own = _QUOTED.sub(" ", _REFERENCE.sub(" ", logic))
        read = " ".join(
            macro_text.substitute(word, lambda n: pinned.values.get(n.upper()))
            for word in _REFERENCE.findall(logic)
            if pinned.doubted
            & {n.upper() for n in re.findall(r"&+(\w+)", word)}
        )
        if name in re.findall(r"\w+", read.upper()) and name not in (
            re.findall(r"\w+", own.upper())
        ):
            found.append(edge)
    return found


def _column(assembly: Assembly, table: str, name: str) -> Column:
    """Get the column of a table, adding it to the Provenance if new.

    Args:
        assembly: The Provenance of the run.
        table: The id of the table.
        name: The name of the column.

    Returns:
        The column, as it is in the Provenance.
    """
    found = assembly.columns.get(column_id(table, name))
    if found is None:
        found = new_column(table, name)
        assembly.add_column(found)
    return found


def _add(
    assembly: Assembly,
    settled: Settled,
    gap: Gap,
    name: str,
    hops: list[dict[str, str]],
    made: list[tuple[tuple[str, str] | None, Code]],
) -> None:
    """Record the hops of an answer as statements and edges of the run.

    A hop with no source column adds its column to the Gap's job as
    generated and person confirmed instead of an edge.

    Args:
        assembly: The Provenance of the run.
        settled: Takes the edges and statements the answer settles.
        gap: The Gap the answer is for.
        name: The name of the column the hops fill.
        hops: The hops the answer gives.
        made: The source and code line of each hop, from `_hops`.
    """
    for hop, (at, code) in zip(hops, made, strict=True):
        target = _column(assembly, gap.table_id, name)
        source = at and _column(assembly, *at).id
        if any(
            (e.job_id, e.mart_column_id, e.source_column_id)
            == (gap.job_id, target.id, source or "")
            for e in settled.edges
        ):
            continue
        line = code.source.passwords.blank(hop["line"]).strip()
        edge = LineageChain(
            id="",
            mart_column_id=target.id,
            source_column_id=source or "",
            chain_order=1,
            job_id=gap.job_id,
            step_name=gap.step_name,
            step_type=step_type_at(gap.step_name, _step_type(code.text)),
            transformation_logic=line,
            evidence=Evidence.PERSON_CONFIRMED,
        )
        assembly.mint_statements(
            [StatementDraft(Span(code.start, code.end), [edge])],
            0,
            code.source,
        )
        if source is None:
            if gap.job_id not in target.generated_in:
                target.generated_in.append(gap.job_id)
            if gap.job_id not in target.person_confirmed_in:
                target.person_confirmed_in.append(gap.job_id)
            settled.made_statements.add(edge.statement_id)
            continue
        settled.edges.append(edge)
        from_table = assembly.columns[source].table_id
        if from_table != target.table_id:
            settled.table_edges.append(
                TableLineage(
                    id=table_lineage_id(
                        from_table, target.table_id, gap.step_name
                    ),
                    source_table_id=from_table,
                    target_table_id=target.table_id,
                    job_id=gap.job_id,
                    step_name=gap.step_name,
                    transform_type="",
                    evidence=Evidence.PERSON_CONFIRMED,
                )
            )


def _step_type(text: str) -> StepType:
    """Name the kind of a step from the words that start its code.

    Args:
        text: The code of the step.

    Returns:
        The kind of step, or `StepType.OTHER` when none of the known
        starts match.
    """
    words = _normal(text).lower()
    for start, kind in (
        ("data ", StepType.DATA),
        ("proc sql", StepType.PROC_SQL),
        ("create ", StepType.PROC_SQL),
        ("insert ", StepType.PROC_SQL),
        ("proc sort", StepType.PROC_SORT),
        ("proc format", StepType.PROC_FORMAT),
    ):
        if words.startswith(start):
            return kind
    return StepType.OTHER


def show(
    assembly: Assembly, run_code: RunCode, gaps: list[Gap], ident: str
) -> str:
    """What an agent needs to propose an answer to one Gap.

    Args:
        assembly: The Provenance of the run.
        run_code: The jobs of the run and their code.
        gaps: The Gaps of the run.
        ident: The id of the Gap to show.

    Returns:
        The text to show.

    Raises:
        GapAnswerError: The run has no Gap of that id.
    """
    gap = next((g for g in gaps if g.id == ident), None)
    if gap is None:
        raise GapAnswerError(f"the run has no Gap {ident}")
    run = Answering(assembly, run_code)
    column = assembly.columns.get(gap.column_id)
    pinned = run.pinned(gap)
    out = [
        f"Gap {gap.id}",
        f"context: {gap.context}",
    ]
    wanted = {
        "job": run_code.jobs[gap.job_id].name,
        "table": run.table_name(gap.table_id),
        "column": column.name if column else None,
        "reason": gap.reason.value,
        "macro": gap.macro,
        "fingerprint": pinned.fingerprint if pinned else None,
    }
    out.append("answer keys (copy them):")
    out.append(json.dumps(wanted, indent=2))
    if column is None:
        out.append(
            "No column of the table is known: each hop names the column it "
            'fills in "to".'
        )
    if gap.step_name == "%do":
        out.append(
            "This Gap takes no hops: answer it with a macro value, as the "
            "settle-gap skill says, with the fingerprint in the context."
        )
        return "\n".join(out)
    if pinned is None:
        out.append("No code for this Gap's step: it cannot be answered.")
        return "\n".join(out)
    waits = run.pinned(gap, told=True) or pinned
    unknown = [f"&{n}" for n, v in sorted(waits.values.items()) if v is None]
    if unknown:
        out.append(
            f"An answer may give a macro value: {', '.join(unknown)}, with "
            f"the fingerprint {waits.fingerprint}"
        )
    table = run.table_name(gap.table_id)
    if column is None and (
        tuple(table.split(".")) in run_code.resolvers[gap.job_id].imports
    ):
        out.append(f"An answer may give the columns of {table}.")
    passwords = pinned.step.source.passwords
    codes = [("step", pinned.step)] + [
        (f"macro %{name}", code)
        for name, found in sorted(pinned.macros.items())
        for code in found
    ]
    for title, code in codes:
        out.append(f"\n{title} ({code.source.path}):")
        shown = passwords.blank(code.text).split("\n")
        out += [
            f"{number:>5}  {text}"
            for (number, _), text in zip(code.lines(), shown, strict=False)
        ]
    out.append("\nmacro values:")
    out += [
        f"  &{name} = {'not known' if value is None else value}"
        for name, value in sorted(pinned.values.items())
    ]
    if pinned.job_code is not None:
        out.append(f"{pinned.depends[0].upper()}{pinned.depends[1:]}.")
    around = dict.fromkeys([gap.table_id, *gap.source_table_ids])
    words = " ".join(passwords.blank(c.text) for _, c in codes).upper()
    for table, found in assembly.tables.items():
        name = run.table_name(table)
        short = name.removeprefix("WORK.")
        if table == run.table(name, gap.job_id) and re.search(
            rf"(?<![\w.])({re.escape(name)}|{re.escape(short)})(?![\w.])",
            words,
        ):
            around[table] = None
    out.append("\ncolumns of the tables around it:")
    for table in around:
        names = [
            c.name for c in assembly.columns.values() if c.table_id == table
        ]
        out.append(
            f"  {run.table_name(table)}: {', '.join(names) or 'none known'}"
        )
    return "\n".join(out)
