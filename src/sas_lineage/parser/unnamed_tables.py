"""SAS picks the output table of `data;`, `_last_`, or a bare report PROC.

Here a report PROC means one with no `data=` name. Where the code shows which
table SAS picks, its name is written out, so every reader sees it.

The last table made is known only after a step whose outputs are all shown:
a DATA step with one output, PROC SQL that ends in CREATE TABLE, PROC SORT;
PROC PRINT makes none. A wrong table would be a wrong hop on every column,
so anything else, and any doubt, leaves it unknown.

Lines do not move, and a Statement is still cut from the text as written
(see `as_written`). Where the code does not show it, `set _last_` becomes a
bare `set`, which has a Gap: `_last_` is not a table to trace back to.
"""

import re
from collections.abc import Iterable

from sas_lineage.parser.as_written import Edits
from sas_lineage.parser.blocks import (
    _mask_datalines,
    _mask_strings,
    _strip_comments,
)
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.parser.user_library import _outside_brackets

_TABLE = r"(?<![\w.&%])[a-z_&][\w&]*(?:\.[\w&]+)*"
_DATA = re.compile(r"\s*data\b(?!\s*=)", re.I)
_READ = re.compile(
    r"(?:\A|\bthen\b|\belse\b|:)\s*(set|merge|update)\b(?!\s*=)", re.I
)
_LAST = re.compile(r"(?<![\w.&%])_last_\b", re.I)
_PROC = re.compile(r"\s*proc\s+(\w+)", re.I)
# a whole plain name: not a name literal, nor built by the macro language
_PLAIN = r"\b{}\s*=\s*([a-z_]\w*(?:\.\w+)?)(?![\w.&'\"])"
_OUT = r"\bout\s*="
# PROC SIMNORMAL has a second spelling of OUT=.
_NAMES_OUTPUT = dict.fromkeys(("simnorm", "simnormal"), r"\bout(?:sim)?\s*=")
_CREATE = re.compile(
    rf"\s*create\s+table\s+({_TABLE})(?=\s*\(|\s+(?:as|like)\b)", re.I
)
# Code that may make tables this reading does not see.
_UNSEEN = re.compile(
    r"%(?!(?:let|put|global|local)\b)[a-z_]|\bcall\s+execute\b|\bdosubl\b"
    r"|\A\s*(?:end)?rsubmit\b|\A\s*options\b.*\b_last_\s*=",
    re.I | re.S,
)
# A step that may not run, or may make a table that no statement of it names.
_DOUBT = re.compile(
    r"\.\s*output\s*\(|\bnoexec\b|\A\s*(?:run|quit)\s+cancel\b|\A\s*&",
    re.I,
)
_ODS_OUTPUT = re.compile(r"\s*ods\s+output\b(\s+close\b)?", re.I)
# The statements between steps that make, drop and rename no table.
_GLOBAL = re.compile(
    r"\s*(?:\Z|(?:title|footnote|symbol|axis|legend|pattern)\d*\b"
    r"|(?:libname|filename|options|goptions|ods|run|quit)\b"
    r"|%(?:let|put|global|local|mend)\b)",
    re.I,
)
# In PROC SQL, what makes or takes away a table.
_SQL_MOVES_LAST = re.compile(r"\s*(?:create|drop)\s+(?:table|view)\b", re.I)
# Procedures read as taking the last table when they name no input.
_TAKES_LAST = frozenset("corr freq means summary tabulate univariate".split())
# Procedures that make no DATAn table.
_MAKES_NONE = frozenset({"print", "sql"})
# Procedures that make a DATAn table when they name no output: the name is
# written in, so that the step is read as one that names its output.
_WRITTEN_OUT = frozenset(
    "distance prinqual rank score simnorm simnormal standard stdize "
    "surveyselect transpose".split()
)
_NULL_OUT = re.compile(
    r"""=\s*(?:_null_(?![\w.&%])|(["'])_null_\1n\b)""", re.I
)


def null_output(
    library: str, name: str, resolver: LogResolver, step: Iterable[str]
) -> bool:
    """Whether a table is a procedure's _NULL_ output in WORK.

    Excludes libref._NULL_ and PROC SQL output. The step text is expanded and
    read only when the name is _NULL_ in WORK.

    Args:
        library: Libref the table is read from.
        name: Table name, checked against _NULL_.
        resolver: Resolver that expands macro references in the step text.
        step: Lines of the step, read only when the table is _NULL_ in WORK.

    Returns:
        True when the table is a procedure's _NULL_ output, not SQL's.
    """
    if name.upper() != "_NULL_" or library.upper() != "WORK":
        return False
    filled = resolver.resolve(";".join(step))[0]
    text = blank_comments(filled, statement_start=True)
    head = _PROC.search(text)
    return bool(head and head[1].upper() != "SQL" and _NULL_OUT.search(text))


def unnamed_table_edits(code: str) -> Edits:
    """Edits that name unnamed tables in SAS code.

    Gives unnamed step outputs work.dataN names and fills in the input a step
    reads from the last table. Only cases the code settles are edited; the rest
    stay as written.

    Args:
        code: SAS source text, read as written with no macro expansion.

    Returns:
        Offset edits as (start, end, text) to apply to code, in order.
    """
    masked = _mask_datalines(_mask_strings(_strip_comments(code)))
    # the last table made, and how many `data;` has made; None: not shown
    last: str | None = None
    made: int | None = 0
    # what the step being read makes, the last table only once it has run
    step, making, in_macro = "", None, 0
    # the step, or ODS OUTPUT over it, hides what it makes
    doubted = ods = False
    edits: list[tuple[int, int, str]] = []
    start = 0
    for end in [m.start() for m in re.finditer(";", masked)] + [len(code)]:
        text = masked[start:end]
        flat = _outside_brackets(text)
        if re.match(r"\s*%macro\b", text, re.I):
            in_macro += 1
        if in_macro or _UNSEEN.search(text):
            last, making, made = None, None, None
            if re.match(r"\s*%mend\b", text, re.I):
                in_macro -= 1
        proc, head = _PROC.match(text), _DATA.match(flat)
        # RUN does not end a PROC SQL step
        run = re.match(r"\s*run\b", text, re.I)
        ends = re.match(r"\s*quit\b", text, re.I) or run and step != "sql"
        if step and (proc or head or ends):
            step, last = "", None if doubted else making
        if proc or head:
            doubted = False
        if output := _ODS_OUTPUT.match(text):
            ods = not output[1]
        if (
            _UNSEEN.search(text)
            or _DOUBT.search(text)
            or (output and ods)
            or not (step or proc or head or _GLOBAL.match(text))
        ):
            last, doubted = None, True
        if proc:
            step = proc[1].lower()
            if last and not in_macro and _reads_last(step, flat):
                at = start + proc.end()
                edits.append((at, at, f" data={last}"))
            making = _after_proc(step, flat, last)
            doubted |= ods
            if step in _WRITTEN_OUT:
                if (
                    not re.search(_NAMES_OUTPUT.get(step, _OUT), text, re.I)
                    and made is not None
                ):
                    made += 1
                    if not in_macro:
                        at = start + proc.end()
                        edits.append((at, at, f" out=work.data{made}"))
            elif step not in _MAKES_NONE | {"sort"}:
                made = None
        elif head:
            step, making = "data", last
            names = _listed(flat, head.end())
            if not in_macro and names in ([], ["_data_"]):
                if made is not None:
                    made += 1
                    name = f"work.data{made}"
                    at = re.compile(r"\s*data\b(\s*_data_\b)?", re.I).match(
                        text
                    )
                    edits.append(
                        (start + at.start(1), start + at.end(1), f" {name}")
                        if at[1]
                        else (start + at.end(), start + at.end(), f" {name}")
                    )
                    making = name
                else:
                    making = None
            elif names != ["_null_"]:
                # which of several is the last is not relied on, nor a
                # view, a stored program or a name that is not plain
                single = len(names) == 1 and not re.search(
                    r"[&'\"]|\b(?:view|pgm)\s*=", flat, re.I
                )
                making = names[0] if single else None
        elif step == "sql" and not run:
            create = _CREATE.match(text)
            if create and "&" not in create[1]:
                making = create[1]
            elif _SQL_MOVES_LAST.match(text):
                making = None
        elif step == "data" and not in_macro and (read := _READ.search(flat)):
            edits += _named_read(text, flat, read, start, last)
        start = end + 1
    return edits


def _listed(flat: str, at: int) -> list[str]:
    """Lists the tables a DATA statement names, lower-cased.

    Args:
        flat: Statement text with brackets blanked, as the DATA statement
            reads.
        at: Offset in flat just past the DATA keyword, where names begin.

    Returns:
        Lower-cased table names, taken from the part before any slash.
    """
    stop = flat.find("/", at)
    listed = flat[at : stop if stop >= 0 else None]
    words = re.sub(r"\w+\s*=\s*\S+", " ", listed)
    return [n.lower() for n in re.findall(_TABLE, words, re.I)]


def _reads_last(proc: str, head: str) -> bool:
    """Whether a PROC statement leaves SAS to pick its input.

    A macro variable or call in the statement may name the input, so such a
    statement does not count.

    Args:
        proc: Lower-cased PROC name.
        head: Text of the PROC statement, brackets blanked.

    Returns:
        True when the PROC takes the last table and the statement names no
        data= input.
    """
    return proc in _TAKES_LAST and not re.search(
        r"\bdata\s*=|[&%]", head, re.I
    )


def _after_proc(proc: str, head: str, last: str | None) -> str | None:
    """The last table a PROC step leaves behind, or None.

    PROC SQL is not read here; it is tracked statement by statement elsewhere.
    Brackets in the statement are expected to be blanked.

    Args:
        proc: Lower-cased PROC name.
        head: Text of the PROC statement, brackets blanked.
        last: Last table made before this step, or None when not known.

    Returns:
        The table the step leaves last, or None when it is not known.
    """
    if proc in _MAKES_NONE:
        return last
    if proc != "sort" or re.search(r"\b(?:dup|unique)out\s*=", head, re.I):
        return None
    for option in ("out", "data"):
        if re.search(rf"\b{option}\s*=", head, re.I):
            found = re.search(_PLAIN.format(option), head, re.I)
            name = found[1] if found else None
            if option == "out" and name and name.lower() == "_null_":
                # SORT writes nothing there, so what was last still is
                return last
            special = {"_null_", "_data_", "_last_"}
            return name if name and name.lower() not in special else None
    return last


def _named_read(
    text: str, flat: str, read: re.Match, start: int, last: str | None
) -> list[tuple[int, int, str]]:
    """Edits a DATA step's read of the last table or _LAST_.

    A SET with no table after it reads the last table. _LAST_ is replaced by
    the last table when one is known, and removed when the read is only _LAST_
    and none is known.

    Args:
        text: Statement text as written, masked of strings and comments.
        flat: Statement text with brackets blanked.
        read: Match of the read keyword that starts the input list in flat.
        start: Offset of the statement in code, added to match offsets.
        last: Last table made before this step, or None when not known.

    Returns:
        Edits as (start, end, text) offsets into code; empty when none apply.
    """
    if last and read[1].lower() == "set" and not flat[read.end() :].strip():
        return [(start + read.end(), start + read.end(), f" {last}")]
    named = list(_LAST.finditer(flat, read.end()))
    if last:
        return [(start + m.start(), start + m.end(), last) for m in named]
    if named and text[read.end() :].strip().lower() == "_last_":
        return [(start + named[0].start(), start + named[0].end(), "")]
    return []
