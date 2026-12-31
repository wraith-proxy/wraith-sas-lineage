"""PROC CONTENTS listings in a log: what SAS says of a table that exists."""

import re
from dataclasses import dataclass, field

from sas_lineage.parser import patterns
from sas_lineage.parser.blocks import _split_into_blocks
from sas_lineage.translator.log_check import (
    KNOWN_START,
    MACRO_LOG,
    numbered_lines,
    read_log,
)

_DATA_SET = re.compile(r"^\s*Data Set Name:?\s+(\S+)", re.IGNORECASE)
_MEMBER = re.compile(r"^([A-Za-z_]\w*)\.([A-Za-z_]\w*)$")
# The log has gone back to talking of something else.
_OVER = re.compile(r"^(?:NOTE|WARNING|ERROR)\b|^(?:MPRINT|MLOGIC|SYMBOLGEN)\b")
# A table written anew, so what was listed of it before is of the old one.
_MADE = re.compile(
    r"^NOTE: (?:The data set|Table) (\w+)\.(\w+) (?:has|created,)", re.I
)
# Rows added to a table leave its columns as they were.
_APPENDING = re.compile(r"^NOTE: Appending \S+ to (\w+)\.(\w+?)\.?$", re.I)
# "# Variable Type Len ...", as far as the listing prints them.
_HEADER = re.compile(r"^\s*(?:#\s+)?Variable\s+Type\s+(?:Len|Length)\b")
# The columns that did not fit beside those, under the same row numbers.
_WRAPPED = re.compile(
    r"^\s*#\s+(?:Variable\s+)?(?:Format|Informat|Label)\b(?!.*\bType\b)"
)
_NUMBERED = re.compile(r"^\s*(\d+)(?=\s|$)")
_ROW = re.compile(
    r"^\s*(?:(\d+)\s+)?([A-Za-z_]\w*)\s+(Char|Num)\s+(\d+)(?=\s|$)",
    re.IGNORECASE,
)
# A variable named after some other word, as dictionary.columns output is
# printed: it says nothing of a table, only of the name.
_NAMED = re.compile(r"\w+\s+(\w+)\s+(Char|Num)\s+\d+", re.IGNORECASE)
_FORMAT = re.compile(r"\$?[A-Za-z_]*\d*\.\d*(?=\s|$)")


@dataclass
class Listings:
    """Every table and column that the listings of a log describe.

    The listings of one log are read in turn and kept here, so that a
    table's facts can be read back once the whole log is seen.
    """

    # (libref, member, column), upper case -> data_type, length, format and
    # label as every listing of that table states them; None where they differ.
    tables: dict[tuple[str, str, str], list] = field(default_factory=dict)
    _types: dict[str, set[str]] = field(default_factory=dict)
    # (libref, member), upper case -> the data set label a listing prints
    labels: dict[tuple[str, str], str] = field(default_factory=dict)

    def type_by_name(self, column: str) -> str | None:
        """Gives the type that rows naming a column without a table state.

        CHAR or NUM where every row naming ``column`` and no table agrees.

        Args:
            column: The column name, in any case.

        Returns:
            CHAR or NUM, or None where the rows naming it disagree or none
            does.
        """
        said = self._types.get(column.upper(), set())
        return next(iter(said)) if len(said) == 1 else None

    def _named(self, column: str, data_type: str) -> None:
        """Records the type a row without a table gives a column name.

        Args:
            column: The column name, in any case.
            data_type: The type the row states, CHAR or NUM, in any case.
        """
        self._types.setdefault(column.upper(), set()).add(data_type.upper())

    def _listed(
        self, table: tuple[str, str] | None, rows: dict[str, list]
    ) -> None:
        """Takes in the rows of one listing of ``table``, then clears them.

        A fact that another listing of the same table states differently is
        kept as None.

        Args:
            table: The (libref, member) the listing is of, upper case, or
                None for rows that name no table.
            rows: The rows of the listing, by column name, each holding its
                data type, length, format and label.
        """
        for column, facts in rows.items():
            if table is None:
                self._named(column, facts[0])
            else:
                known = self.tables.setdefault((*table, column), list(facts))
                known[:] = [
                    a if a == b else None for a, b in zip(known, facts)
                ]
        rows.clear()

    def _forget(self, table: tuple[str, str]) -> None:
        """Drops what is known of a table that a log has written anew.

        What was listed of the old table is of no use for the new one, so
        its label and columns go.

        Args:
            table: The (libref, member) written anew, upper case.
        """
        self.labels.pop(table, None)
        for key in [k for k in self.tables if k[:2] == table]:
            del self.tables[key]


# The data set label, in the left column of a listing's header.
_LABEL = re.compile(r"Label\s{3,}(\S.*)$")


# A line of source as SAS echoes it: its number, padded to eleven columns.
# `!` marks the rest of a line, under the number it already had.
_ECHO = re.compile(r"^(\d+)([ +!]+|$)")
_PAGE_HEAD = re.compile(r"^\d*\s+The SAS System(\s+\d\d:\d\d\s.*)?\s*$")
_OBS = re.compile(r"\bobs\s*=\s*(\w+)", re.IGNORECASE)
_STOPPED = re.compile(r"^ERROR\b|stopped processing this step")
_ENDED = re.compile(
    r"(?:\b(?:run|quit|endrsubmit)|%mend\b[^;]*)\s*;\s*$", re.I
)


@dataclass
class Echo:
    """The source a log shows.

    What SAS echoes, and the MPRINT lines of what macros ran.
    """

    shown: str  # every line of it, for what is learned from the text
    code: str  # the same with each step blanked that is not shown whole
    numbers: list[int]  # the log line of each line
    unrun: set[int]  # log lines of the steps the log does not say ran


def echoed_source(log_text: str) -> Echo:
    """Reads the source a log echoes, and which of its steps ran whole.

    A step is whole where SAS's line numbers follow each other through it
    and no line stands there that is not known: a line too long for the
    log goes on without a number, and nothing says where it belongs.
    MPRINT lines are left out where the log cut one off, as what follows it
    is lost.

    Args:
        log_text: The full text of the SAS log.

    Returns:
        An Echo holding the source shown, the same source with each step
        that is not whole blanked, and the log lines of the steps the log
        does not say ran.
    """
    wrapped = read_log(log_text).wrapped
    lines: list[str] = []
    numbers: list[int] = []
    breaks: list[int] = []  # something is lost after this line of `lines`
    stopped: list[int] = []  # said when this many lines had been shown
    idle: set[int] = set()  # lines echoed while OBS=0
    last = echoed = None  # the echo number, and its line of `lines`
    obs_0 = message = False
    for number, whole in enumerate(log_text.split("\n"), start=1):
        for chunk in whole.split("\f"):
            for line in chunk.splitlines() or [""]:
                if not line.strip() or _PAGE_HEAD.match(line):
                    continue
                echo = _ECHO.match(line)
                if echo and (len(echo[0]) >= 11 or echo[0] == line):
                    now = int(echo[1])
                    if last is not None and now != last + ("!" not in echo[2]):
                        breaks += range(echoed, len(lines))
                    last, echoed, message = now, len(lines), False
                    text = line[11:]
                elif ran := patterns.LOG_MPRINT.match(line):
                    message = False
                    if wrapped:
                        continue
                    text = ran[2]
                else:
                    if KNOWN_START.match(line):
                        message = True
                        if _STOPPED.search(line):
                            stopped.append(len(lines))
                        if "OBS=0" in line:
                            obs_0 = True
                    elif not (
                        MACRO_LOG.match(line) or message and line[0].isspace()
                    ):
                        breaks.append(len(lines) - 1)
                    continue
                if found := _OBS.search(text):
                    obs_0 = found[1] == "0"
                if obs_0:
                    idle.add(len(lines))
                lines.append(text)
                numbers.append(number)
    shown = "\n".join(lines)
    code = list(shown)
    unrun: set[int] = set()
    steps = []  # first line, last line, offsets, whether RUN; or the like
    for block in _split_into_blocks(shown):
        if block.name.startswith("globals"):
            continue
        start = block.start + len(block.text) - len(block.text.lstrip())
        end = block.start + len(block.text.rstrip())
        steps.append(
            (
                shown.count("\n", 0, start),
                shown.count("\n", 0, end),
                (start, end),
                bool(_ENDED.search(block.text)),
            )
        )
    for i, (first, final, (start, end), ended) in enumerate(steps):
        after = steps[i + 1][0] if i + 1 < len(steps) else len(lines)
        limit = final if ended else after
        if any(first <= at < limit for at in breaks):
            code[start:end] = re.sub(r"[^\n]", " ", shown[start:end])
        # A step with no RUN; reports once the next one's first line is read.
        said = after if ended else after + 1
        if first in idle or any(first < at <= said for at in stopped):
            unrun.update(numbers[first : final + 1])
    return Echo(shown, "".join(code), numbers, unrun)


def read_listings(log_text: str) -> Listings:
    """Reads every variable row of a log's PROC CONTENTS listings.

    A row belongs to the table of the last "Data Set Name" line, until the
    log says something else. A format is placed by the column its header is
    in: an informat looks the same. So is a label, which is last and may run
    on to further lines.

    Args:
        log_text: The full text of the SAS log.

    Returns:
        What the listings state of each table, and of the rows that name no
        table.
    """
    listings = Listings()
    table = None
    format_at = label_at = None
    wrapped = False
    labelled = None  # the column whose label the next line may continue
    rows: dict[str, list] = {}  # of the listing now being read
    numbers: dict[str, str] = {}  # row number -> column, of that listing
    appended: set[tuple[str, ...]] = set()
    for _, line in numbered_lines(log_text):
        if (found := _DATA_SET.match(line)) or _OVER.match(line):
            listings._listed(table, rows)
            if into := _APPENDING.match(line):
                appended.add(tuple(part.upper() for part in into.groups()))
            elif made := _MADE.match(line):
                written = tuple(part.upper() for part in made.groups())
                if written not in appended:
                    listings._forget(written)
                appended.discard(written)
            member = found and _MEMBER.match(found.group(1))
            table = member and tuple(part.upper() for part in member.groups())
            format_at, label_at, labelled = None, None, None
            wrapped, numbers = False, {}
        elif _HEADER.match(line) or _WRAPPED.match(line):
            at = line.find("Format")
            format_at = at if at >= 0 else None
            at = line.find("Label")
            label_at, labelled = (at if at >= 0 else None), None
            wrapped = not _HEADER.match(line)
        elif found := _ROW.match(line):
            number, name, data_type, length = found.groups()
            said = None
            if format_at is not None and format_at >= found.end():
                said = _cell(line, format_at)
            label = None
            if label_at is not None and label_at >= found.end():
                label, labelled = line[label_at:].strip(), name.upper()
            rows[name.upper()] = [data_type.upper(), int(length), said, label]
            if number:
                numbers[number] = name.upper()
        elif table and label_at is None and (found := _LABEL.match(line)):
            listings.labels[table] = found.group(1).strip()
        elif wrapped and (found := _NUMBERED.match(line)):
            name = numbers.get(found.group(1))
            if name and format_at is not None:
                rows[name][2] = _cell(line, format_at)
            if name and label_at is not None:
                rows[name][3], labelled = line[label_at:].strip(), name
        elif (
            labelled in rows
            and line[label_at : label_at + 1].strip()
            and not line[:label_at].strip()
        ):
            rows[labelled][3] += f" {line[label_at:].strip()}"
        elif not line.strip():
            labelled = None  # what comes next is a heading, not a label
        elif found := _NAMED.search(line):
            listings._named(*found.groups())
    listings._listed(table, rows)
    return listings


def _cell(line: str, at: int) -> str | None:
    """Reads the format printed in one column of a listing line.

    The format printed at ``at``; "" where the cell is blank, None where
    what is there is not read.

    Args:
        line: The listing line.
        at: The column the format is printed in.

    Returns:
        The format, "" where the cell is blank, or None where what is there
        is not read.
    """
    if not line[at : at + 1].strip():
        return ""
    found = _FORMAT.match(line, at)
    return found.group() if found else None
