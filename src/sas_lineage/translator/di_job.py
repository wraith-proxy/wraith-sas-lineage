"""A DI job that holds a User-written step, cleaned for the translator.

DI wraps every step in generated scaffolding: performance statistics,
return codes, record counts, library statements and deletes of working
tables. Those lines are blanked here (lines stay where they are). A form
that is not in the lists below stays in the text, so the translator
stubs it with its own reason. Generated joins and mappings stay too, with
DI's column `length`, `format` and `label` clauses cut off, and a replace
load becomes one `create table`.

A DI job with no User-written step is out of scope: `prepare` says so.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sas_lineage.parser.di_headers import Span

import re
from dataclasses import dataclass, field

from sas_lineage.parser.di_headers import has_di_steps, user_spans

BROKEN = "broken"
PLAIN = "plain"
USER = "user"
GENERATED = "generated"

SKIPPED_REASON = (
    "a DI job with no User-written step: it is fully generated, and its "
    "lineage is already known from the metadata"
)

PERF = "performance statistics"
RC = "return codes"
REC = "record counts"
LIB = "library statements"
DEL = "deletes of working tables"
BOOK = "other DI bookkeeping"
COLS = "column length, format and label clauses (a text length can cut values)"
CATEGORIES = (PERF, RC, REC, LIB, DEL, BOOK, COLS)

_NAME = r"[A-Za-z_]\w*"
_CALL_ARGS = r"\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)"

_MACRO_NAMES = (
    "etls_startPerformanceStats",
    "rcSet",
    "rcSetDS",
    "etls_setDebug",
    "etls_recordCheck",
    "etls_createTarget",
)

_ALWAYS = (
    (
        PERF,
        r"data\s+_null_\s*;\s*if\s+\"&_perfinit\"\s+eq\s+\"1\"\s+then\s+"
        r"call\s+execute\('%perfend;'\)\s*;\s*run\s*;",
    ),
    (BOOK, r"%put\s+Process\s+ID:[^;]*;"),
    (
        PERF,
        rf"%(?:etls_setPerfInit|perf(?:strt|stop|init|end)(?:{_CALL_ARGS})?)"
        r"\s*;",
    ),
    (PERF, r"%etls_startPerformanceStats\s*;"),
    (REC, r"%etls_recordCheck\s*;"),
    (BOOK, r"%(?:etls_setDebug|etls_createTarget)\s*;"),
    (RC, rf"%rcSet(?:DS)?{_CALL_ARGS}\s*;"),
    (
        BOOK,
        r"data\s+_null_\s*;\s*applName\s*=[^;]*;"
        r"\s*call\s+symput\([^;]*;\s*run\s*;",
    ),
    (RC, r"data\s+_null_\s*;\s*run\s*;"),
    (LIB, r"libname\s+(?!user\b)\w+\s+[^;]*;"),
    (
        DEL,
        r"proc\s+datasets\s+lib\s*=\s*work\b[^;]*;\s*"
        rf"delete\s+{_NAME}(?:\s+{_NAME})*\s*;\s*quit\s*;",
    ),
    (
        REC,
        r"proc\s+sql\s+noprint\s*;\s*select\s+count\(\*\)\s+into\s+"
        r":etls_(?:recnt|records\w+)\s+from\s+[\w.&]+\s*;"
        r"\s*quit\s*;",
    ),
)

_SCAFFOLD_LETS = (
    r"jobID|etls_\w+|IOMServer|metaPort|metaServer|sysrc|job_rc|trans_rc|"
    r"sqlrc|syscc|transformID|SYSLAST|_(?:INPUT|OUTPUT)\d*(?:_\w+)?"
)
_GLOBALS = r"applName|job_rc|trans_rc|sqlrc|etls_stepStartTime|etls_debug"

_LET = re.compile(
    rf"%let\s+(?P<name>{_SCAFFOLD_LETS})\s*=(?:[^;%]|%\w+\([^)]*\)|%\w+)*;",
    re.IGNORECASE,
)
_GLOBAL = re.compile(
    rf"%global\s+(?P<names>(?:\s*(?:{_GLOBALS}))+)\s*;", re.IGNORECASE
)
_MACRO = re.compile(
    rf"%macro\s+(?P<name>{'|'.join(_MACRO_NAMES)})\b[^;]*;"
    r".*?%mend\b[^;]*;",
    re.IGNORECASE | re.DOTALL,
)
_ALWAYS_RES = tuple(
    (label, re.compile(pattern, re.IGNORECASE | re.DOTALL))
    for label, pattern in _ALWAYS
)

_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_SQL_BLOCK = re.compile(
    r"\bproc\s+sql\s*;(?P<body>.*?)\bquit\s*;", re.IGNORECASE | re.DOTALL
)
_COLUMN_CLAUSES = re.compile(
    r"\s+length\s*=\s*\$?\d+"
    r"(?:\s+format\s*=\s*\$?\w*\.?\w*)?"
    r"(?:\s+label\s*=\s*'[^']*')?",
    re.IGNORECASE,
)
_ATTRIB = re.compile(r"\battrib\s+(?P<name>\w+)\s+length\s*=", re.IGNORECASE)
_REPLACE_LOAD = re.compile(
    r"proc\s+sql\s*;\s*delete\s+from\s+(?P<table>[\w.]+)\s*;\s*quit\s*;\s*"
    r"proc\s+append\s+base\s*=\s*(?P=table)\s+"
    r"data\s*=\s*&etls_lastTable\s*\(\s*keep\s*=\s*(?P<keep>[^)]*)\)\s*"
    r"force\s*;\s*run\s*;",
    re.IGNORECASE,
)
_CREATE_TARGET = re.compile(
    r"%macro\s+etls_createTarget\b.*?%mend\b[^;]*;",
    re.IGNORECASE | re.DOTALL,
)
_SYSLAST = re.compile(
    r"%let\s+SYSLAST\s*=\s*(?:%nrquote\()?\s*(?P<table>[\w.]+)\s*\)?\s*;",
    re.IGNORECASE,
)


_QUOTED_SYSLAST = re.compile(
    r"%let\s+SYSLAST\s*=\s*%nrquote\(\s*(?P<table>[\w.]+)\s*\)\s*;",
    re.IGNORECASE,
)


def _category(names: set[str]) -> str:
    """Sorts a name set into RC, REC, PERF or BOOK.

    The first name in sorted order decides, so the result does not depend on
    set order.

    Args:
        names: The variable names found in one place, to be sorted into a
            category.

    Returns:
        The category constant that the first sorted name falls under.
    """
    name = sorted(names)[0].lower()
    if name in {
        "job_rc",
        "trans_rc",
        "sqlrc",
        "sysrc",
        "syscc",
        "rcset",
        "rcsetds",
    }:
        return RC
    if name.startswith("etls_record") or name == "etls_recnt":
        return REC
    if "perf" in name:
        return PERF
    return BOOK


@dataclass
class Prepared:
    """What `prepare` made of one file: its `text` and `kind`.

    `text` is what the translator reads. `kind` is plain (not a DI job), user
    (a DI job with a User-written step) or generated (skipped). `user_lines`
    are the (first, last) lines of each User-written block.
    """

    kind: str
    text: str
    removed: dict[str, int] = field(default_factory=dict)
    user_lines: list[tuple[int, int]] = field(default_factory=list)
    loader_problems: list[tuple[int, int, str]] = field(default_factory=list)

    def skipped_forms(self) -> dict[str, int]:
        """Counts removed forms that belong to known categories.

        Only categories listed in CATEGORIES are reported.

        Returns:
            The count of removed forms, keyed by category name.
        """
        return {k: v for k, v in self.removed.items() if k in CATEGORIES}

    reason: str = ""

    @property
    def skipped(self) -> str:
        """Gives the reason a job was not converted, or ''.

        Broken jobs give their own reason. Generated jobs give the shared skip
        reason.

        Returns:
            The reason the job was skipped, or an empty string.
        """
        if self.kind == BROKEN:
            return self.reason
        return SKIPPED_REASON if self.kind == GENERATED else ""


_START = re.compile(r"/\*-+\s*Start of User Written Code\s*-+\*/", re.I)
_END = re.compile(r"/\*-+\s*End of User Written Code\s*-+\*/", re.I)
_USER_BANNER = re.compile(r"Transform:\s+User Written\b", re.I)


def _unbalanced(source: str) -> str:
    """Gives the reason User Written markers cannot be used, or ''.

    An empty string means nothing is wrong with the markers.

    Args:
        source: The job's SAS source text.

    Returns:
        The reason the markers cannot be used, or an empty string.
    """
    starts = len(_START.findall(source))
    ends = len(_END.findall(source))
    if starts or ends:
        return (
            f"the User Written markers are unbalanced ({starts} start, "
            f"{ends} end), so the user code cannot be told from DI's; not "
            "converted"
        )
    if _USER_BANNER.search(source):
        return (
            "a step is typed User Written but its code has no User Written "
            "markers, so the user code cannot be told from DI's; not "
            "converted"
        )
    return ""


def prepare(source: str) -> Prepared:
    """Prepares a job's SAS source for conversion.

    Plain and generated jobs pass through. Jobs with User Written steps are
    cleaned to their user code, and broken markers are reported.

    Args:
        source: The job's SAS source text.

    Returns:
        The Prepared result, holding the source and what was removed or
        skipped.
    """
    if not has_di_steps(source):
        return Prepared(PLAIN, source)
    spans = [span for span, _ in user_spans(source)]
    if not spans:
        why = _unbalanced(source)
        if why:
            return Prepared(BROKEN, source, reason=why)
        return Prepared(GENERATED, source)
    cleaned = _Cleaner(source, spans)
    cleaned.run()
    lines = [
        (
            source.count("\n", 0, span.start) + 1,
            source.count("\n", 0, span.end) + 1,
        )
        for span in spans
    ]
    return Prepared(
        USER,
        "".join(cleaned.chars),
        cleaned.removed,
        lines,
        cleaned.problems,
    )


class _Cleaner:
    """Blanks non-user SAS code in a job, keeping user spans.

    It works on a copy of the source, so line numbers stay the same.
    """

    def __init__(self, source: str, spans: list[Span]) -> None:
        """Keeps the source as characters and records the user spans.

        Removed counts and problems start empty and fill as the cleaner runs.

        Args:
            source: The job's SAS source text.
            spans: The user-written spans of the source, each with start and
                end offsets.
        """
        self.source = source
        self.chars = list(source)
        self.spans = [(s.start, s.end) for s in spans]
        self.removed: dict[str, int] = {}
        self.problems: list[tuple[int, int, str]] = []

    def text(self) -> str:
        """Joins the current characters into the cleaned source.

        Returns:
            The source as it stands after the cleaning so far.
        """
        return "".join(self.chars)

    def run(self) -> None:
        """Runs every cleaning pass over the source in order.

        Loads are rewritten first, then the blanking and column passes run.
        """
        self._replace_loads()
        for label, pattern in _ALWAYS_RES:
            self._blank_all(label, pattern)
        self._columns()
        self._conditional()
        self._comments()
        self._unquote_syslast()

    def _protected(
        self, start: int, end: int, comments: list[tuple[int, int]]
    ) -> bool:
        """Tells if a match starts inside user or comment code.

        Matches inside user spans or comments are left alone.

        Args:
            start: Where the match starts in the source.
            end: Where the match ends in the source.
            comments: The comment spans, each as a start and end pair.

        Returns:
            True when the match must not be blanked.
        """
        return any(a <= start < b for a, b in self.spans) or any(
            a <= start < b for a, b in comments
        )

    def _found(self, pattern: re.Pattern[str]) -> Iterator[re.Match[str]]:
        """Yields pattern matches outside user code and comments.

        Matches are read from the text as cleaned so far.

        Args:
            pattern: The regular expression to search for.

        Yields:
            Each match that is not protected, in source order.
        """
        text = self.text()
        comments = [m.span() for m in _COMMENT.finditer(text)]
        for m in pattern.finditer(text):
            if not self._protected(m.start(), m.end(), comments):
                yield m

    def _blank(self, start: int, end: int, label: str) -> None:
        """Blanks a span of text, keeping its line breaks.

        Counts the blank under its label for the removed report.

        Args:
            start: Where the blanked text starts.
            end: Where the blanked text ends.
            label: The name of the form that was removed, for the count.
        """
        for i in range(start, end):
            if self.chars[i] != "\n":
                self.chars[i] = " "
        self.removed[label] = self.removed.get(label, 0) + 1

    def _blank_all(self, label: str, pattern: re.Pattern[str]) -> None:
        """Blanks every unprotected match of a pattern.

        Args:
            label: The name of the form that was removed, for the count.
            pattern: The regular expression whose matches are blanked.
        """
        for m in list(self._found(pattern)):
            self._blank(m.start(), m.end(), label)

    def _replace_loads(self) -> None:
        """Turns replace loads into plain create-table steps.

        Loads that cannot be matched safely are recorded as problems instead of
        changed.
        """
        targets = self._created_targets()
        for m in list(self._found(_REPLACE_LOAD)):
            table = m.group("table").lower()
            keep = m.group("keep").split()
            last = self._last_table(m.start())
            problem = self._load_problem(
                targets.get(table), {k.lower() for k in keep}, keep, last
            )
            if problem:
                self.problems.append(
                    (
                        self.source.count("\n", 0, m.start()) + 1,
                        self.source.count("\n", 0, m.end()) + 1,
                        problem,
                    )
                )
                continue
            made = (
                f"proc sql; create table {m.group('table')} as select "
                f"{', '.join(keep)} from {last}; quit;"
            )
            span = m.end() - m.start()
            lines = m.group(0).count("\n")
            put = made + "\n" * lines
            if len(put) > span:
                continue
            self.chars[m.start() : m.end()] = list(put.ljust(span))
            self.removed["replace load"] = (
                self.removed.get("replace load", 0) + 1
            )

    @staticmethod
    def _load_problem(
        columns: set[str] | None,
        keep_set: set[str],
        keep: list[str],
        last: str | None,
    ) -> str:
        """Says why a replace load cannot become a create table.

        An empty string means the load keeps exactly the target's columns and
        has a known source.

        Args:
            columns: The target's own column names, or None if they are not
                listed.
            keep_set: The lowercased names the replace load keeps.
            keep: The keep names as written in the code.
            last: The table the load reads, or None if it is not known.

        Returns:
            The reason the load cannot be rewritten, or an empty string.
        """
        if columns is None:
            return (
                "the replace load keeps some columns, but the target's own "
                "columns are not listed in the job, so the keep list "
                "cannot be compared with them"
            )
        if keep_set != columns:
            left_out = sorted(columns - keep_set)
            extra = sorted(keep_set - columns)
            said = []
            if left_out:
                said.append(f"leaves out {', '.join(left_out)}")
            if extra:
                said.append(f"adds {', '.join(extra)}")
            return (
                "the keep list differs from the target's columns ("
                + " and ".join(said)
                + "), so the rows are not those of a plain create table"
            )
        if last is None:
            return "the table the load reads is not known"
        return ""

    def _created_targets(self) -> dict[str, set[str]]:
        """Maps created DATA step targets to their attribute columns.

        Only targets with a DATA step followed by an attrib list are recorded.

        Returns:
            Lowercased table names mapped to their lowercased attrib column
            names.
        """
        found: dict[str, set[str]] = {}
        for macro in self._found(_CREATE_TARGET):
            body = macro.group(0)
            table = re.search(
                r"data\s+([\w.]+)\s*;\s*attrib", body, re.IGNORECASE
            )
            if table:
                found[table.group(1).lower()] = {
                    m.group("name").lower() for m in _ATTRIB.finditer(body)
                }
        return found

    def _last_table(self, before: int) -> str | None:
        """Names the table last set by SYSLAST before a position.

        The search covers the text as cleaned so far.

        Args:
            before: The source offset to search up to.

        Returns:
            The table named by the last SYSLAST reference before that point, or
            None.
        """
        found = [m for m in self._found(_SYSLAST) if m.start() < before]
        return found[-1].group("table") if found else None

    def _columns(self) -> None:
        """Blanks column clauses from create statements in SQL blocks.

        Only SQL blocks containing create are changed, and each change is
        counted as a column removal.
        """
        for block in list(self._found(_SQL_BLOCK)):
            body = block.group("body")
            if "create" not in body.lower():
                continue
            start = block.start("body")
            cut = _COLUMN_CLAUSES.sub(
                lambda m: re.sub(r"[^\n]", " ", m.group(0)), body
            )
            if cut != body:
                self.chars[start : start + len(body)] = list(cut)
                self.removed[COLS] = self.removed.get(COLS, 0) + 1

    def _unquote_syslast(self) -> None:
        """`%let SYSLAST = %nrquote(t);` becomes `%let SYSLAST = t;`.

        The simpler form is one the macro reader can follow.
        """
        for m in list(self._found(_QUOTED_SYSLAST)):
            plain = f"%let SYSLAST = {m.group('table')};"
            self.chars[m.start() : m.end()] = list(
                plain.ljust(m.end() - m.start())
            )

    def _comments(self) -> None:
        """Outside User-written blocks, comments are DI's, e.g. banners.

        Examples are the step banner, `Runtime statistics macros`, and the
        like.
        """
        for m in list(_COMMENT.finditer(self.text())):
            if not any(a <= m.start() < b for a, b in self.spans):
                self._blank(m.start(), m.end(), "comment")

    def _conditional(self) -> None:
        """Scaffolding that stays when something left in the text uses it.

        It is found by repeating until nothing more is used.
        """
        candidates = []
        for m in self._found(_LET):
            candidates.append((m, {m.group("name")}, "&"))
        for m in self._found(_GLOBAL):
            candidates.append((m, set(m.group("names").split()), "&"))
        for m in self._found(_MACRO):
            candidates.append((m, {m.group("name")}, "%"))
        names_of = [names for _, names, _ in candidates]
        kept: set[int] = set()
        while True:
            view = list(self.chars)
            for i, (m, _, _) in enumerate(candidates):
                if i not in kept:
                    for j in range(m.start(), m.end()):
                        view[j] = " "
            text = "".join(view)
            grew = False
            for i, (m, names, sigil) in enumerate(candidates):
                if i in kept:
                    continue
                if any(
                    re.search(
                        rf"{'&+' if sigil == '&' else '%'}{re.escape(n)}\b",
                        text,
                        re.IGNORECASE,
                    )
                    for n in names
                ):
                    kept.add(i)
                    grew = True
            if not grew:
                break
        for i, (m, _, _) in enumerate(candidates):
            if i not in kept:
                self._blank(m.start(), m.end(), _category(names_of[i]))
