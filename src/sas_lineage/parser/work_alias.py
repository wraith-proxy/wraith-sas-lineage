"""A libref assigned to the WORK directory is WORK under another name.

The name is changed where tables are minted, never in the code, so a SQL
table alias that is spelled like the libref is left alone. It holds for a
whole job, so a libref counts only when nothing in the job, or in the text
it includes or calls, could give it or its variable another value.
"""

import re

from sas_lineage.macro_words import is_sas_own, nothing_supplied
from sas_lineage.parser.blocks import (
    _mask_datalines,
    _mask_strings,
    _strip_comments,
)

_WORK_PATH = re.compile(r"%q?sysfunc\(\s*getoption\(\s*work\s*\)\s*\)", re.I)
# The whole path, in the quotes that resolve a macro reference, or none.
_PATH = re.compile(
    r'\s*(?:(?:base|v9)\s+)?("?)([&%][^"\';]*?)\1\s*(?=;|\Z)', re.I
)
_REFERENCE = re.compile(r"&(\w+)\.?")
_LIBNAME = re.compile(r"\blibname\s+([&%]*[\w&%]+)", re.I)
_LET = re.compile(r"%let\s+(\w+)\s*=([^;]*)", re.I)
_OPENS = re.compile(r"%(?:macro|do)\b", re.I)
_CLOSES = re.compile(r"%(?:mend|end)\b", re.I)
_MAY_NOT_RUN = re.compile(r"%(?:then|else)\b", re.I)
_CALLED = re.compile(r"%([a-z_]\w*)", re.I)
_DEFINED = re.compile(r"%macro\s+(\w+)", re.I)
# What may run code that is not written here.
_UNSEEN = re.compile(
    r"%inc(?:lude)?\b|%goto\b|%syscall\b|\bcall\s+execute\b|\bdosubl\b"
    r"|\blibname\s*\(|%let\s+\w*[&%]"
    # a LIBNAME statement a macro variable writes, `&c s "/d";`
    r"|%let\s+\w+\s*=[^;]*\blibname\b",
    re.I,
)
# Words of an iterative `%do`, which call no macro.
_DO_WORDS = frozenset({"to", "by"})
# CALL SYMPUT whose first argument does not spell the name out.
_UNNAMED_PUT = re.compile(
    r"\bsymput[xn]?\b(?!\s*\(\s*(['\"])\s*\w+\s*\1\s*,)", re.I
)


def work_librefs(code: str, others: list[str]) -> set[str]:
    """Librefs of the code that point at WORK.

    A libref counts only when every LIBNAME naming it points at WORK, and no
    earlier LIBNAME in the job names it as another library.

    Args:
        code: The SAS source of the job being read.
        others: Text the job includes or calls, read along with it.

    Returns:
        The WORK librefs, leaving out WORK and USER, or an empty set when the
        code cannot be read fully.
    """
    texts = [_Text(t) for t in (code, *others)]
    if _unseen(texts):
        return set()
    job = texts[0]
    found: dict[str, list[bool]] = {}
    first: dict[str, int] = {}
    for text in texts:
        for named in _LIBNAME.finditer(text.masked):
            libref = named[1].upper()
            # A made-up name, or all of them, may be any libref.
            if libref == "_ALL_" or "&" in libref or "%" in libref:
                return set()
            first.setdefault(libref, named.start())
            path = _PATH.match(text.plain, named.end())
            found.setdefault(libref, []).append(
                text is job
                and text.runs(named.start())
                and text.starts_statement(named.start())
                and bool(path)
                and _is_work(path[2], texts, named.start(), set())
            )
    return {
        libref
        for libref, all_work in found.items()
        if libref not in ("WORK", "USER")
        and all(all_work)
        # Before its LIBNAME the name is some other library.
        and not re.search(
            rf"(?<![\w.&%]){libref}\.[a-z_&]",
            job.masked[: first[libref]],
            re.I,
        )
    }


class _Text:
    """Source text with comments and data lines blanked.

    Keeps a plain copy for matching and a masked copy where quoted strings are
    blanked too, so searches cannot match inside quotes.
    """

    def __init__(self, code: str) -> None:
        # Comments and data lines blanked; `masked` blanks quotes too.
        """Prepares SAS source for pattern matching.

        Args:
            code: The SAS source text to prepare.
        """
        self.plain = _mask_datalines(_strip_comments(code))
        self.masked = _mask_strings(self.plain)

    def starts_statement(self, at: int) -> bool:
        """Whether a position begins a SAS statement.

        Args:
            at: Index into the masked text to test.

        Returns:
            True when only blanks lie between the last semicolon before `at`
            and `at`.
        """
        return not self.masked[:at].rpartition(";")[2].strip()

    def runs(self, at: int) -> bool:
        """Whether code at a position surely runs there.

        Code inside an open block, or after a statement that may be skipped,
        does not surely run.

        Args:
            at: Index into the masked text to test.

        Returns:
            True when the position surely runs and is not skipped.
        """
        before = self.masked[:at]
        return len(_OPENS.findall(before)) == len(
            _CLOSES.findall(before)
        ) and not _MAY_NOT_RUN.search(before.rpartition(";")[2])


def _unseen(texts: list[_Text]) -> bool:
    """Whether the code has parts the tool cannot read.

    Args:
        texts: The code texts to check.

    Returns:
        True when some text has an unrecognised construct or calls a macro that
        the texts do not define.
    """
    defined = {n.lower() for t in texts for n in _DEFINED.findall(t.masked)}
    return any(
        _UNSEEN.search(t.plain)
        or any(
            n.lower() not in defined
            and n.lower() not in _DO_WORDS
            and not is_sas_own(n, nothing_supplied)
            for n in _CALLED.findall(t.masked)
        )
        for t in texts
    )


def _is_work(
    value: str, texts: list[_Text], before: int, seen: set[str]
) -> bool:
    """Whether a path value names a WORK location.

    A macro variable counts only when every assignment to it is a plain %let
    that comes before use and is itself WORK. Any other way of setting it makes
    the value unknown.

    Args:
        value: The path text to check, possibly a macro reference.
        texts: The code texts to search for the variable's settings.
        before: Position in the first text where the path is used.
        seen: Macro names already followed, to stop cycles.

    Returns:
        True when the path surely names a WORK location.
    """
    value = value.strip()
    if _WORK_PATH.fullmatch(value):
        return True
    found = _REFERENCE.fullmatch(value)
    if not found or found[1].upper() in seen:
        return False
    name = found[1]
    seen = seen | {name.upper()}
    # What sets a macro variable other than %let.
    other = (
        rf"\bsymput[xn]?\s*\(\s*['\"]\s*{name}\b"
        rf"|\binto\b[^;]*:\s*(?:{name}\b|\w+\s*-)"
        rf"|%(?:do|input|window|symdel)\s+[^;]*\b{name}\b"
        rf"|%macro\s+\w+\s*\([^;]*\b{name}\b"
    )
    if any(
        re.search(other, t.plain, re.I) or _UNNAMED_PUT.search(t.plain)
        for t in texts
    ):
        return False
    set_first = False
    for text in texts:
        for let in _LET.finditer(text.plain):
            if let[1].upper() != name.upper():
                continue
            if (
                text is not texts[0]
                or not text.runs(let.start())
                or not _is_work(let[2], texts, let.start(), seen)
            ):
                return False
            set_first = set_first or let.start() < before
    return set_first
