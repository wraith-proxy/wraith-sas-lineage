"""Who reads which block of a job's code.

A User program, and the text between DI's User Written markers, belong to
the user reader. Every other block is DI-generated and belongs to the
extractors. A block has one owner, in the code and in the executed code
from the log alike.
"""

from __future__ import annotations

import re

from sas_lineage.models import Span
from sas_lineage.parser.di_headers import has_di_steps, user_spans
from sas_lineage.parser.macro_text import macro_end

_MACRO = re.compile(r"%macro\s+\w+[^;]*;", re.IGNORECASE)
_DI_IO = re.compile(r"%let\s+_(?:input|output)\d*\s*=[^;]*;", re.IGNORECASE)


def _squash(text: str) -> str:
    """Joins the words of `text` with single spaces.

    Args:
        text: The text to squash.

    Returns:
        The words of `text`, separated by one space each.
    """
    return " ".join(text.split())


class Ownership:
    """Which blocks of a job's code belong to the user reader.

    The user blocks are found once, from the code or from the spans given,
    and then answer for every block the readers meet, in the code and in
    the log.
    """

    def __init__(
        self,
        code: str = "",
        *,
        whole: bool = False,
        spans: list[tuple[Span, str]] | None = None,
    ) -> None:
        """Work out the user blocks of `code`, unless they are given.

        A code with no DI steps is user code all through. Otherwise its user
        blocks are found from its DI markers.

        Args:
            code: The code of the job.
            whole: True when all of the code is user code.
            spans: The user blocks, each with the name of its DI step; found
                from `code` when None.
        """
        if spans is None and not whole:
            whole = bool(code.strip()) and not has_di_steps(code)
            spans = [] if whole else user_spans(code)
        self.whole = whole
        self.spans = spans or []
        self.user_texts: set[str] = set()
        self.matching: set[str] = set()

    @classmethod
    def nothing(cls) -> Ownership:
        """An Ownership that gives no block to the user reader.

        Returns:
            An Ownership with no user code in it.
        """
        return cls(whole=False, spans=[])

    def owns(self, text: str, start: int) -> bool:
        """Whether the block `text`, found at offset `start`, is user code.

        A block is user code when all the code is, or when it starts inside a
        user span. Its text is then kept for the executed code.

        Args:
            text: The block of code.
            start: The offset of the block in the code.

        Returns:
            True when the user reader owns the block.
        """
        mine = self.whole or self.region(text, start) is not None
        if mine:
            self.user_texts.add(_squash(text))
        return mine

    def region(self, text: str, start: int) -> str | None:
        """The name of the DI step whose markers hold the block, if any.

        Args:
            text: The block of code.
            start: The offset of the block in the code.

        Returns:
            The name of the DI step, or None when no marker holds the block.
        """
        first = start + len(text) - len(text.lstrip())
        for span, name in self.spans:
            if span.start <= first < span.end:
                return name
        return None

    def for_executed(self) -> Ownership:
        """The rule for the log's executed code.

        A User program is all user code. In a DI job a block is user code
        only when its text is that of a user block of the code.

        Returns:
            An Ownership that matches the user blocks of this one by text.
        """
        found = Ownership(whole=self.whole, spans=[])
        found.matching = set(self.user_texts)
        return found

    def owns_executed(self, text: str) -> bool:
        """Whether the executed block `text` is user code.

        Args:
            text: The executed block of code.

        Returns:
            True when all the code is user code, or the text is that of a
            user block.
        """
        return self.whole or _squash(text) in self.matching

    def user_text(self, code: str) -> str:
        """The code with everything the user reader does not own blanked.

        Lines and offsets stay. DI's `_INPUT` and `_OUTPUT` assignments
        before each region stay, so the user code can name its tables, and
        so does each macro it may call.

        Args:
            code: The code of the job.

        Returns:
            The code, with the blocks the user reader does not own blanked.
        """
        if self.whole:
            return code
        out = [re.sub(r"[^\n]", " ", code)]
        text = list(out[0])
        for span, _ in self.spans:
            text[span.start : span.end] = code[span.start : span.end]
        before = 0
        for span, _ in sorted(self.spans, key=lambda s: s[0].start):
            for m in _DI_IO.finditer(code, before, span.start):
                text[m.start() : m.end()] = m.group(0)
            before = span.end
        for m in _MACRO.finditer(code):
            end = macro_end(code, m.end())
            if end and not any(
                m.start() < span.start < end[1] for span, _ in self.spans
            ):
                text[m.start() : end[1]] = code[m.start() : end[1]]
        return "".join(text)
