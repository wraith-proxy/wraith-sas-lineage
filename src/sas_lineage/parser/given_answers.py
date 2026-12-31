"""Answers that give what the code cannot say.

What the code cannot say is the value of a macro variable or the columns of
an imported table. Each has a source and a person's yes.

Such an answer changes how the program reads, so it is put in before a run
and not after one. The estate is read without them, each is matched to its
Gap by the fingerprint `--show-gap` prints, and the estate is read again with
those that fit, until no more do: one answer may open the Gap of another. A
hop that only a run with answers has is the person's.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, NamedTuple

from sas_lineage.macro_words import is_sas_own, nothing_supplied
from sas_lineage.models import Evidence, Gap
from sas_lineage.parser.assembly import Assembly
from sas_lineage.parser.gap_answers import (
    _CALL,
    _QUOTED,
    _UNFOLLOWED,
    Answering,
    Pinned,
    RunCode,
    _bodies,
    _why_stale,
)
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.secrets import secret_name

if TYPE_CHECKING:
    from sas_lineage.parser.macro_text import Shared

_NAME = re.compile(r"[A-Za-z_]\w{0,31}")
_Hop = tuple[str, str, str]


@dataclass
class Given:
    """What the answers put into a run.

    The values, columns, hops and made columns are kept by job id.
    """

    values: dict[str, dict[str, str]] = field(default_factory=dict)
    columns: dict[str, dict[tuple[str, str], list[str]]] = field(
        default_factory=dict
    )
    # (job, column, source column) of each hop that rests on an answer, and
    # (job, column) of each column made so -> what the answer says
    hops: dict[_Hop, str] = field(default_factory=dict)
    made: dict[tuple[str, str], str] = field(default_factory=dict)
    report: list[dict] = field(default_factory=list)


class Reading(NamedTuple):
    """One finished read of the estate.

    Attributes:
        assembly: Its Provenance.
        code: Its jobs and their code.
        gaps: Its Gaps.
    """

    assembly: Assembly
    code: RunCode
    gaps: list[Gap]


def given_before(answer: dict) -> bool:
    """Tell whether an answer is one that goes into a run before it.

    The count of a loop has the fingerprint of that loop, which is one part.

    Args:
        answer: The answer as loaded.

    Returns:
        True for an answer of columns or of a macro variable's value that
        names a loop's fingerprint.
    """
    return "columns" in answer or (
        "macro_variable" in answer and "-" in answer["fingerprint"]
    )


def give(answers: list[dict], read: Callable[[Given], Reading]) -> Given:
    """What the accepted answers that fit put into the run.

    Args:
        answers: The answers as loaded.
        read: Reads the estate with what it is given.

    Returns:
        What to put into the run, with what was said of each answer.
    """
    pending = {n: a for n, a in enumerate(answers, 1) if given_before(a)}
    told: dict[int, tuple[str, str]] = {}
    taken: dict[int, dict] = {}
    given = Given()
    if not pending:
        return given
    for number, why in _clashes(pending):
        told[number] = "refused", why
        del pending[number]
    before = read(given)
    while pending:
        run = _Fitting(before)
        states = {n: run.fits(a) for n, a in pending.items()}
        told |= {n: s for n, s in states.items() if s[0] != "applied"}
        new = {n: a for n, a in pending.items() if states[n][0] == "applied"}
        if not new:
            break
        pending = {n: a for n, a in pending.items() if n not in new}
        told |= {n: states[n] for n in new}
        taken |= new
        jobs = run.job_ids
        trial = Given(hops=given.hops, made=given.made)
        for answer in taken.values():
            job = jobs[answer["job"].upper()]
            if "columns" in answer:
                table = _table(answer)
                trial.columns.setdefault(job, {})[table] = answer["columns"]
            else:
                name, value = _variable(answer), answer["value"].strip()
                trial.values.setdefault(job, {})[name] = value
        after = read(trial)
        if _drawn(after) == _drawn(before):
            why = "with it the run finds no more"
            told |= dict.fromkeys(new, ("refused", why))
            break
        _mark(trial, new.values(), jobs, before, after)
        given, before = trial, after
    given.report = [
        {
            "answer": number,
            "job": answers[number - 1]["job"],
            **(
                {"table": ".".join(_table(answers[number - 1]))}
                if "columns" in answers[number - 1]
                else {"macro_variable": _variable(answers[number - 1])}
            ),
            "state": state,
            "why": why,
        }
        for number, (state, why) in sorted(told.items())
    ]
    return given


def columns_for(answers: list[dict]) -> set[tuple[str, tuple[str, str]]]:
    """Find the job and table of each accepted answer of columns.

    Args:
        answers: The answers as loaded.

    Returns:
        The job and table, as (library, name), of each accepted answer.
    """
    return {
        (a["job"].upper(), _table(a))
        for a in answers
        if "columns" in a and a["verdict"] == "accepted"
    }


def _table(answer: dict) -> tuple[str, str]:
    """Read the table an answer of columns names.

    Args:
        answer: An answer of columns.

    Returns:
        The library, upper case, and the name; WORK when none is given.
    """
    library, _, name = answer["table"].upper().rpartition(".")
    return library or "WORK", name


def _variable(answer: dict) -> str:
    """Read the macro variable an answer gives a value for.

    Args:
        answer: An answer of a macro variable's value.

    Returns:
        The name, lower case and without its ampersand.
    """
    return answer["macro_variable"].lstrip("&").lower()


def said(answer: dict) -> str:
    """What a hop shows of the answer it rests on.

    Args:
        answer: The answer the hop rests on.

    Returns:
        The table or variable it gives, with its source.
    """
    if "columns" in answer:
        return f"columns of {'.'.join(_table(answer))}: {answer['source']}"
    value = answer["value"].strip()
    return f"&{_variable(answer)} = {value}: {answer['source']}"


def _clashes(pending: dict[int, dict]) -> Iterator[tuple[int, str]]:
    """Find the accepted answers that give one thing twice.

    Two answers for one thing: none is applied, for which is right is not
    said.

    Args:
        pending: The answers still to be given, by number.

    Yields:
        The number of each clashing answer, and why it is not applied.
    """

    def about(answer: dict) -> tuple[str, str | tuple[str, str]]:
        """The job and the table or variable an answer is about.

        Args:
            answer: The answer.

        Returns:
            The upper case job and what the answer gives.
        """
        what = _table(answer) if "columns" in answer else _variable(answer)
        return answer["job"].upper(), what

    yes = {n: a for n, a in pending.items() if a["verdict"] == "accepted"}
    counts = Counter(about(a) for a in yes.values())
    for number, answer in yes.items():
        if counts[about(answer)] > 1:
            yield number, "more than one answer gives this: none is applied"


def _mark(
    given: Given,
    new: Iterable[dict],
    jobs: dict[str, str],
    before: Reading,
    after: Reading,
) -> None:
    """Which hops and made columns `after` has and `before` lacks.

    Args:
        given: Takes what each of them rests on.
        new: The answers that `after` was read with and `before` not.
        jobs: Job id by job name, upper case.
        before: The read without them.
        after: The read with them.
    """
    by_job: dict[str, list[dict]] = {}
    for answer in new:
        by_job.setdefault(jobs[answer["job"].upper()], []).append(answer)
    every = [a for found in by_job.values() for a in found]

    def source(job: str, table: str = "") -> str:
        """Say what the new answers of a job show for a hop or made column.

        Args:
            job: The job id of the hop or made column.
            table: The table the hop goes into, if any.

        Returns:
            The answers that show it, joined by semicolons.
        """
        # ponytail: a hop that rests on one of several answers of its job
        # shows them all; a run for each answer would tell them apart.
        found = by_job.get(job, every)
        own = [a for a in found if "columns" in a and _is(a, table)]
        return "; ".join(dict.fromkeys(map(said, own or found)))

    def _is(answer: dict, table: str) -> bool:
        """Whether an answer of columns gives the table.

        Args:
            answer: The answer.
            table: The table, as library.name.

        Returns:
            True when the answer names that table.
        """
        return ".".join(_table(answer)) == table

    names = Answering(after.assembly, after.code)
    for hop in _hops(after) - _hops(before):
        column = after.assembly.columns.get(hop[2])
        table = names.table_name(column.table_id) if column else ""
        given.hops[hop] = source(hop[0], table)
    for made in _made(after) - _made(before):
        given.made[made] = source(made[0])


def _drawn(run: Reading) -> tuple[set, set, set[tuple[str, str]]]:
    """All that a read draws, to tell two reads apart.

    Args:
        run: The read.

    Returns:
        Its hops, its made columns and its Gaps.
    """
    gaps = {(g.id, g.context) for g in run.gaps}
    return _hops(run), _made(run), gaps


def _hops(run: Reading) -> set[_Hop]:
    """The hops of a read.

    Args:
        run: The read.

    Returns:
        (job, column, source column) of each.
    """
    return {
        (e.job_id, e.mart_column_id, e.source_column_id)
        for e in run.assembly.hops
    }


def _made(run: Reading) -> set[tuple[str, str]]:
    """The columns a read says the code makes.

    Args:
        run: The read.

    Returns:
        (job, column) of each.
    """
    columns = run.assembly.columns.values()
    return {(j, c.id) for c in columns for j in c.generated_in}


class _Fitting(Answering):
    """The Gaps of one run, and whether an answer fits one of them.

    It reads each Gap's step once, and keeps what it reads.
    """

    def __init__(self, run: Reading) -> None:
        """Take the Gaps of one read.

        Args:
            run: The read the answers are tried against.
        """
        super().__init__(run.assembly, run.code)
        self.gaps = run.gaps
        self.pins: dict[tuple, Pinned | None] = {}

    def pin(self, gap: Gap, told: bool = False) -> Pinned | None:
        """`pinned`, once for each step and what its Gaps name.

        Args:
            gap: The Gap whose step is read.
            told: Whether the macro variables the Gap's text names count too.

        Returns:
            What the Gap's answer rests on, or None where nothing is read.
        """
        at = gap.location
        key = at and (gap.job_id, at.kind, at.path, at.start_line, at.end_line)
        if told:
            key = key, *sorted({*re.findall(r"&\w+", gap.context)})
        if key not in self.pins:
            self.pins[key] = self.pinned(gap, told)
        return self.pins[key]

    def fits(self, answer: dict) -> tuple[str, str]:
        """The state of the answer in this run, and why.

        Args:
            answer: The answer to try.

        Returns:
            Its state, such as applied or refused, and the reason in words.
        """
        job = self.job_ids.get(answer["job"].upper())
        if job is None:
            return "refused", f"there is no job {answer['job']}"
        gaps = [g for g in self.gaps if g.job_id == job]
        if "columns" in answer:
            return self._columns_fit(answer, job, gaps)
        return self._value_fits(answer, job, gaps)

    def _matched(
        self, answer: dict, pins: list[Pinned]
    ) -> tuple[str, str] | Pinned:
        """Find the Pinned the answer was given for.

        Args:
            answer: The answer to match.
            pins: The Pinned of the Gaps it may match.

        Returns:
            The Pinned it was given for, or its state and why.
        """
        found = next(
            (p for p in pins if p.fingerprint == answer["fingerprint"]), None
        )
        if found is None:
            return "stale", _why_stale(answer, pins)
        if answer["verdict"] == "rejected":
            return "rejected", ""
        return found

    def _columns_fit(
        self, answer: dict, job: str, gaps: list[Gap]
    ) -> tuple[str, str]:
        """Tell whether an answer of columns fits a table's Gap in this run.

        Args:
            answer: The answer of columns.
            job: The id of the job it is for.
            gaps: The Gaps of that job.

        Returns:
            Its state, such as applied or refused, and the reason in words.
        """
        library, name = _table(answer)
        ident = self.table(f"{library}.{name}", job)
        if ident is None:
            return "refused", f"there is no table {library}.{name}"
        seen = self.code.resolvers[job].imports.get((library, name), [])
        if not seen:
            return "refused", "no PROC IMPORT that was read makes this table"
        pins = [
            p
            for g in gaps
            if g.table_id == ident
            and g.column_id is None
            and (p := self.pin(g))
        ]
        if not pins:
            return "not_needed", "the run has no Gap for its columns"
        found = self._matched(answer, pins)
        if isinstance(found, tuple):
            return found
        names = [n.lower() for n in answer["columns"]]
        if not all(map(_NAME.fullmatch, names)) or len({*names}) < len(names):
            return "refused", "the columns are SAS names, each given once"
        if len(seen) > 1:
            return "refused", "more than one PROC IMPORT makes this table"
        if seen[0] is None:
            return "refused", "the PROC IMPORT renames columns of its file"
        if lacks := sorted(seen[0] - {*names}):
            said = ", ".join(lacks)
            return "refused", f"the code reads {said}, which the list lacks"
        return "applied", ""

    def _value_fits(
        self, answer: dict, job: str, gaps: list[Gap]
    ) -> tuple[str, str]:
        """Tell whether an answer of a value fits a macro variable in a Gap.

        Args:
            answer: The answer of a macro variable's value.
            job: The id of the job it is for.
            gaps: The Gaps of that job.

        Returns:
            Its state, such as applied or refused, and the reason in words.
        """
        name = _variable(answer)
        if not _NAME.fullmatch(name) or secret_name(name):
            return "refused", "it is no macro variable an answer may give"
        found = (self.pin(g, told=True) for g in gaps)
        pins = {id(p): p for p in found if p}.values()
        waiting = [p for p in pins if p.values.get(name.upper(), "") is None]
        if not waiting:
            return "not_needed", f"no Gap waits for the value of &{name}"
        found = self._matched(answer, waiting)
        if isinstance(found, tuple):
            return found
        if not _plain(answer["value"]):
            return "refused", "a value is text with no macro code in it"
        source, resolver, shared, _ = self.code.job_code[job]
        if why := _Order(source.code, shared, resolver.shared).many(name):
            return "refused", why
        return "applied", ""


def _plain(value: str) -> bool:
    """Whether the value can be filled in and change no more than itself.

    Args:
        value: The value the answer gives.

    Returns:
        True when the value holds no macro code and balanced brackets only.
    """
    bare = _QUOTED.sub("", value)
    if not value.strip() or re.search(r"[;&%\n]|/\*|\*/", value):
        return False
    depth = 0
    for sign in re.findall(r"[()]", bare):
        depth += 1 if sign == "(" else -1
        if depth < 0:
            return False
    return not depth and not re.search(r"['\"]", bare)


_LET = re.compile(r"%(?:let|sysrput|syslput)\s+([\w&.]+)\s*=", re.IGNORECASE)
_SYMPUT = re.compile(
    r"\bcall\s+symputx?\s*\((?P<before>(?:\s*\w+\s*\()*)\s*"
    r"(?:(['\"])\s*(?P<name>[\w&.]*)\s*\2\s*(?P<next>,)?)?",
    re.IGNORECASE,
)
_INTO = re.compile(r"\binto\b\s*(:[^;]*)", re.IGNORECASE)
_HOST = re.compile(r":\s*([\w&.]+)(\s*(?:-|through\b|thru\b))?", re.IGNORECASE)
_INCLUDE = re.compile(r"%inc(?:lude)?\b([^;]*)", re.IGNORECASE)
_DO = re.compile(r"%do\b([^;]*)|%end\b", re.IGNORECASE)


class _Order:
    """When the code of a job runs, as far as its text tells.

    A place in a macro runs where the macro is called. SAS runs the macro
    code in a `* ...;` comment too, so that is in `text`.
    """

    def __init__(self, code: str, shared: list[str], reached: Shared) -> None:
        """Read the job's code and the shared files it uses.

        Args:
            code: The job's own program.
            shared: The texts of the shared files the program uses.
            reached: What the shared files reach, by name.
        """
        self.own = len(code)
        self.reached = reached
        self.text = "\n".join(blank_comments(c) for c in (code, *shared))
        shown = "\n".join(
            blank_comments(c, statement_start=True) for c in (code, *shared)
        )
        self.bare = _QUOTED.sub(lambda m: " " * len(m.group()), shown)
        self.bodies = _bodies(shown)
        self.known: dict[str, tuple | None] = {}

    def many(self, name: str) -> str:
        """Say why one value of `name` may not be its value everywhere.

        The job reads the value wherever it reads `name`; "" where the value
        is sure.

        Args:
            name: The macro variable, without its ampersand.

        Returns:
            The reason in words, or an empty string where the value is sure.
        """
        word = re.escape(name)
        if re.search(
            rf"%macro\s+\w+\s*\((?:[^;]*,)?\s*{word}\s*[=,)]"
            rf"|%local\b[^;]*\b{word}\b|%do\s+{word}\s*=",
            self.text,
            re.IGNORECASE,
        ):
            return (
                f"&{name} is also a parameter, a local variable or an index "
                "of a macro: give the variable it takes its value from"
            )
        reads = [
            run
            for m in re.finditer(
                rf"&{word}\b|\bsymgetn?\s*\(\s*['\"]{word}\b",
                self.text,
                re.IGNORECASE,
            )
            if (run := self._run(m.start()))
        ]
        first = min((r[0] for r in reads), default=())
        last = max((r[0] for r in reads), default=())
        looped = any(r[1] for r in reads)
        for at in self._unseen():
            run = self._run(at)
            if run and (first < run[0] < last or run[1] and looped):
                return (
                    f"code that is not supplied runs between two reads of "
                    f"&{name} and may set it"
                )
        sets = [(at, run) for at in self._sets(name) if (run := self._run(at))]
        if not sets:
            return ""
        at, (place, again) = sets[0]
        if len(sets) > 1 or again:
            return f"the code may set &{name} more than once"
        # What the statement that sets it reads is the value before.
        after = (*place[:-1], self.text.find(";", at))
        if any(r[0] < after for r in reads):
            return f"the code reads &{name} before it sets it"
        if not re.search(
            rf"%global\b[^;]*\b{word}\b", self.text, re.IGNORECASE
        ) and any(r[0][: len(place) - 1] != place[:-1] for r in reads):
            return f"&{name} may be local to the macro that sets it"
        return ""

    def _unseen(self) -> Iterator[int]:
        """Find each place that runs code the job does not have.

        Yields:
            The position in the text of each such place.
        """
        own = {name for name, _, _ in self.bodies}
        for m in _CALL.finditer(self.text):
            name = m[1].lower()
            if name not in own and not is_sas_own(name, nothing_supplied):
                yield m.start()
        for m in _INCLUDE.finditer(self.text):
            if self.reached.included(m[1].strip().strip("'\"")) is None:
                yield m.start()
        for m in _UNFOLLOWED.finditer(self.text):
            yield m.start()

    def _sets(self, name: str) -> Iterator[int]:
        """Find each place that sets `name`, or may.

        Args:
            name: The macro variable, without its ampersand.

        Yields:
            The position in the text of each such place.
        """

        def may_be(written: str, more: str = "") -> bool:
            """Whether a written target may be the variable.

            Args:
                written: The target as written, with its ampersands.
                more: A pattern for the part the written text leaves open.

            Returns:
                True when the target may be the variable.
            """
            parts = re.split(r"&+\w+\.?", written)
            pattern = r"\w*".join(map(re.escape, parts)) + more
            return bool(re.fullmatch(pattern, name, re.IGNORECASE))

        for m in _LET.finditer(self.text):
            if may_be(m[1]):
                yield m.start()
        for m in _SYMPUT.finditer(self.text):
            whole = m["next"] and not m["before"].strip()
            if may_be(m["name"] or "", "" if whole else r"\w*"):
                yield m.start()
        for m in _INTO.finditer(self.text):
            for host in _HOST.finditer(m[1]):
                many = bool(host[2])
                written = host[1].rstrip("0123456789") if many else host[1]
                if may_be(written, r"\d+" if many else ""):
                    yield m.start()

    def _run(self, at: int) -> tuple[tuple[int, ...], bool] | None:
        """Find where the code at `at` first runs.

        The places are those of the calls that lead to it, and it may run
        again. None where nothing runs it.

        Args:
            at: The position in the text.

        Returns:
            The places of the calls that lead to it and whether it may run
            again, or None where nothing runs it.
        """
        inside = [b for b in self.bodies if b[1] <= at < b[2]]
        start = max((b[1] for b in inside), default=0)
        again = self._in_loop(start, at) or self.bare[at] != self.text[at]
        if not inside:
            # Open code of another file runs where it is included.
            return ((at if at < self.own else -1,), again or at >= self.own)
        name = max(inside, key=lambda body: body[1])[0]
        called = self._called(name)
        if called is None:
            return None
        return (*called[0], at), again or called[1]

    def _called(self, name: str) -> tuple[tuple[int, ...], bool] | None:
        """Where a macro first runs, and whether it may run again.

        Args:
            name: The name of the macro.

        Returns:
            The places of the calls that lead to it and whether it may run
            again, or None where no call runs it.
        """
        if name not in self.known:
            # A macro that calls itself runs again.
            self.known[name] = (), True
            calls = re.finditer(rf"%{name}\b", self.text, re.IGNORECASE)
            runs = [r for m in calls if (r := self._run(m.start()))]
            unseen = _UNFOLLOWED.search(self.text) is not None
            self.known[name] = (
                (min(r[0] for r in runs), len(runs) > 1 or runs[0][1])
                if runs
                else ((), True)
                if unseen
                else None
            )
        return self.known[name]

    def _in_loop(self, start: int, at: int) -> bool:
        """Whether the position `at` sits inside a loop of its macro.

        Args:
            start: The position where the macro's definition starts.
            at: The position in the text.

        Returns:
            True when a %do loop opened before `at` is still open.
        """
        loops: list[bool] = []
        for m in _DO.finditer(self.bare, start, at):
            if m[1] is None:
                del loops[-1:]
            else:
                loops.append(bool(m[1].strip()))
        return any(loops)


def value_told(
    value_report: Mapping[str, list[dict]], answers: list[dict]
) -> list[dict]:
    """What became of each answer that gives a loop's count.

    Args:
        value_report: What reading made of each count, by job.
        answers: The answers as loaded.

    Returns:
        A row per answer that gives a loop's count.
    """
    said = [t for each in value_report.values() for t in each]
    told = {t["answer"] for t in said}
    return said + [
        {
            "answer": number,
            "job": answer["job"],
            "macro_variable": answer["macro_variable"],
            "state": "refused",
            "why": f"there is no job {answer['job']}",
        }
        for number, answer in enumerate(answers, start=1)
        if "macro_variable" in answer
        and not given_before(answer)
        and number not in told
    ]


def mark_supplied(
    assembly: Assembly,
    supplied: Mapping[str, tuple[list, set[str], str]],
) -> None:
    """Mark the hops into a table that a person's loop count names.

    A table is named only because a person gave a loop's count.

    Args:
        assembly: The Provenance under construction.
        supplied: By job, the writes a given count settles, the names written
            only because of it and what the answers say.
    """

    def rests(job_id: str, ident: str) -> bool:
        """Whether a job names a table only because of a given count.

        Args:
            job_id: The job.
            ident: The table's id.

        Returns:
            True where the count alone adds the name.
        """
        _, added, _ = supplied.get(job_id, ([], set(), ""))
        table = assembly.tables[ident]
        return f"{table.libref}.{table.name}".lower() in added

    for e in assembly.hops:
        if rests(e.job_id, assembly.columns[e.mart_column_id].table_id):
            e.evidence = Evidence.PERSON_CONFIRMED
            e.answer_source = supplied[e.job_id][2]
    for e in assembly.table_lineage:
        if rests(e.job_id, e.target_table_id):
            e.evidence = Evidence.PERSON_CONFIRMED


def mark_given(assembly: Assembly, given: Given) -> None:
    """Mark each hop and made column that rests on a person's answer.

    Args:
        assembly: The Provenance under construction.
        given: What the answers put into the run.
    """
    for e in assembly.hops:
        hop = (e.job_id, e.mart_column_id, e.source_column_id)
        if hop in given.hops:
            e.evidence = Evidence.PERSON_CONFIRMED
            e.answer_source = given.hops[hop]
    for job_id, ident in given.made:
        column = assembly.columns.get(ident)
        if column and job_id in column.generated_in:
            column.person_confirmed_in.append(job_id)
