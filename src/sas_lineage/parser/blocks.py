"""A job's code cut into its steps, and the text rules that takes."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import NamedTuple

from sas_lineage.parser import patterns
from sas_lineage.parser.sql_tokeniser import blank_comments


def _is_user_macro(name: str, block: str) -> bool:
    """Tells whether a macro block is a user's own %macro definition.

    DI's own etls_ plumbing macros are not user macros, and keep their
    Statements.

    Args:
        name: The block name, which starts with macro_ for a macro.
        block: The code of the block.

    Returns:
        True for a user's %macro definition, else False.
    """
    if not name.startswith("macro_"):
        return False
    head = patterns.MACRO_DEF.search(block)
    return head is not None and not head.group(1).lower().startswith("etls_")


def _strip_comments(code: str) -> str:
    """Blanks every SAS comment before the code is split into blocks.

    It follows the one rule the SQL scanner enforces, which is aware of
    strings and of statement positions. Offsets and line numbers are
    unchanged.

    Args:
        code: The SAS source.

    Returns:
        The source with each comment blanked.
    """
    return blank_comments(
        code, statement_start=True, macro_call_ends_statement=True
    )


def _mask_strings(code: str) -> str:
    """Blanks out string-literal contents, preserving length and newlines.

    Offsets in the masked text align 1:1 with the input, so matches found
    on the mask can slice the original. Doubled quotes ('' / "") are the
    SAS escape and stay inside the literal.

    Args:
        code: The SAS source.

    Returns:
        The source with the contents of each string literal blanked.
    """
    out = list(code)
    i, n = 0, len(code)
    while i < n:
        quote = code[i]
        if quote in "'\"":
            i += 1
            while i < n:
                if code[i] == quote:
                    if i + 1 < n and code[i + 1] == quote:
                        out[i] = out[i + 1] = "x"
                        i += 2
                        continue
                    break
                if code[i] not in "\r\n":
                    out[i] = "x"
                i += 1
        i += 1
    return "".join(out)


_DATALINES_STMT = re.compile(
    r"(?:^|;)\s*(datalines4|cards4|lines4|datalines|cards|lines)\s*;"
    r"(?P<rest>[^\r\n]*)",
    re.IGNORECASE,
)


def _mask_datalines(code: str) -> str:
    """Blanks out datalines and cards bodies, preserving length and newlines.

    A *4 block ends at the ';;;;' line; the others end at the first line
    containing a semicolon (SAS's own rule — a missing terminator means
    the next 'run;' line closes the block). Terminator lines stay
    unmasked so block-terminator regexes still see them.

    Args:
        code: The SAS source.

    Returns:
        The source with the body of each datalines or cards block blanked.
    """
    lines = code.splitlines(keepends=True)
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        m = _DATALINES_STMT.search(line)
        four = bool(m) and m.group(1).lower().endswith("4")
        if m and not four and m.group("rest").strip():
            m = None
        if m and four:
            keep = m.start("rest")
            line = line[:keep] + "".join(
                c if c in "\r\n" else " " for c in line[keep:]
            )
        out.append(line)
        if m:
            i += 1
            while i < len(lines):
                body = lines[i]
                if (four and body.lstrip().startswith(";;;;")) or (
                    not four and ";" in body
                ):
                    out.append(body)
                    break
                out.append("".join(c if c in "\r\n" else " " for c in body))
                i += 1
        i += 1
    return "".join(out)


# The statement that opens the rows, with nothing else on its line.
_ROWS_OPEN = re.compile(
    r"(?:^|(?<=;))\s*(?:datalines|cards|lines)(?P<four>4)?[ \t]*;[ \t\r]*$",
    re.IGNORECASE | re.MULTILINE,
)
_FOUR_END = re.compile(r"^[ \t]*;;;;", re.MULTILINE)
_NULL_RUN = re.compile(r"\s*run\s*;", re.IGNORECASE)


def _rows_end(masked: str, start: int, stop: int) -> int | None:
    """Finds where a DATA step that types its rows in ends.

    SAS takes DATALINES as its last statement, so the step ends with the
    rows. A `run;` right after them stays with it.

    Args:
        masked: The masked source, as `_mask_datalines` leaves it.
        start: The offset where the DATA step starts.
        stop: The offset where the search must end.

    Returns:
        The offset where the step ends, or None for any other step.
    """
    opened = _ROWS_OPEN.search(masked, start, stop)
    if opened is None:
        return None
    if opened["four"]:
        close = _FOUR_END.search(masked, opened.end())
        end = close and close.end()
    else:
        end = masked.find(";", opened.end()) + 1
    if not end:
        return None
    run = _NULL_RUN.match(masked, end)
    return run.end() if run else end


class Block(NamedTuple):
    """One step's code, and where it starts in the source it was cut from.

    `text` has comments blanked, so `source[start : start + len(text)]` is
    the same span in the original, comments intact.
    """

    name: str
    text: str
    start: int


def _split_into_blocks(code: str) -> list[Block]:
    """Cuts SAS source into its blocks, one for each step.

    Args:
        code: The SAS source.

    Returns:
        The blocks, in the order they stand in the source.
    """
    return list(_blocks_of(code))


# Several passes cut the same job into its steps.
@lru_cache(maxsize=64)
def _blocks_of(code: str) -> tuple[Block, ...]:
    """Splits SAS source into Blocks, each with a step name, text and start.

    DATA/PROC terminate at RUN/QUIT. RSUBMIT terminates at ENDRSUBMIT.
    %MACRO terminates at %MEND. Global statements (LIBNAME, %LET, OPTIONS)
    are collected into globals_N blocks so extractors still see them.

    Starters/terminators are matched on a masked copy (string literals and
    datalines bodies blanked) so quoted 'run;' or SAS keywords inside data
    rows cannot open or close a block; slices come from the clean text.

    Args:
        code: The SAS source of one job.

    Returns:
        The blocks in order. When the source has no step, one block holds
        the whole of it.
    """
    import re as _re

    clean = _strip_comments(code)
    masked = _mask_datalines(_mask_strings(clean))

    # (?<=;) lets a statement open/close mid-line after a semicolon; safe
    # only because strings and datalines are masked. `data\s+(?!=)` keeps
    # assignments to a variable named `data` from opening a step.
    _STARTERS = _re.compile(
        r"(?:^|(?<=;))\s*"
        r"(?:data\s+(?!=)\S|\bproc\s+\w+|\brsubmit\b|%macro\s+\w+)",
        _re.IGNORECASE | _re.MULTILINE,
    )
    _TERM_RUNQUIT = _re.compile(
        r"(?:^|(?<=;))\s*(?:run|quit)\s*;",
        _re.IGNORECASE | _re.MULTILINE,
    )
    _TERM_ENDRSUBMIT = _re.compile(
        r"^\s*endrsubmit\s*;", _re.IGNORECASE | _re.MULTILINE
    )
    _TERM_MEND = _re.compile(r"%mend\b[^;]*;", _re.IGNORECASE)

    blocks: list[Block] = []
    pos = 0
    global_start = 0
    step_num = 0
    n = len(clean)

    while pos < n:
        m_start = _STARTERS.search(masked, pos)
        if m_start is None:
            tail = clean[pos:].strip()
            if tail:
                blocks.append(Block(f"globals_{step_num}", clean[pos:], pos))
            break

        start_pos = m_start.start()
        globals_text = clean[global_start:start_pos].strip()
        if globals_text:
            blocks.append(
                Block(
                    f"globals_{step_num}",
                    clean[global_start:start_pos],
                    global_start,
                )
            )
            step_num += 1

        raw = m_start.group(0).strip().lower()
        # DATA/PROC also end implicitly at the next step boundary;
        # RSUBMIT/%MACRO have explicit end tokens and legally nest steps.
        implicit_end = True
        if raw.startswith("data"):
            step_name = f"data_{step_num}"
            terminator = _TERM_RUNQUIT
        elif raw.startswith("rsubmit"):
            step_name = f"rsubmit_{step_num}"
            terminator = _TERM_ENDRSUBMIT
            implicit_end = False
        elif raw.startswith("%macro"):
            m_mac = patterns.MACRO_DEF.match(raw)
            mac = m_mac.group(1) if m_mac else "anon"
            step_name = f"macro_{mac}_{step_num}"
            terminator = _TERM_MEND
            implicit_end = False
        else:
            m_proc = _re.match(r"proc\s+(\w+)", raw, _re.IGNORECASE)
            ptype = m_proc.group(1).upper() if m_proc else "UNKNOWN"
            step_name = f"{ptype}_{step_num}"
            # PROC SQL ends with QUIT; other PROCs end with RUN; accept both
            terminator = _TERM_RUNQUIT

        m_end = terminator.search(masked, start_pos)
        m_next = (
            _STARTERS.search(masked, m_start.end()) if implicit_end else None
        )
        rows_end = None
        if raw.startswith("data"):
            stop = min((m.start() for m in (m_end, m_next) if m), default=n)
            rows_end = _rows_end(masked, start_pos, stop)

        if rows_end is None and (
            m_next is not None
            and (m_end is None or m_next.start() < m_end.start())
        ):
            end_pos = m_next.start()
            blocks.append(
                Block(step_name, clean[start_pos:end_pos], start_pos)
            )
            pos = end_pos
            global_start = end_pos
            step_num += 1
        elif rows_end is None and m_end is None:
            blocks.append(Block(step_name, clean[start_pos:], start_pos))
            pos = n
            global_start = n
        else:
            end_pos = rows_end or m_end.end()
            blocks.append(
                Block(step_name, clean[start_pos:end_pos], start_pos)
            )
            pos = end_pos
            global_start = end_pos
            step_num += 1

    return tuple(blocks) or (Block("step_1", code, 0),)
