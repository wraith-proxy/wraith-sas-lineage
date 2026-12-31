"""One SAS file to a Program: runs the readers over its blocks."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sas_lineage.translator.statements import Statement

import importlib
import pkgutil
import re
from collections.abc import Callable
from dataclasses import replace

from sas_lineage.translator import (
    history_load,
    macros,
    readers,
    refused,
    run_time_names,
    sas_functions,
    shared,
)
from sas_lineage.translator.context import Context, Outside
from sas_lineage.translator.readers import proc_datasets
from sas_lineage.translator.sas_sql_text import expand_table_ranges
from sas_lineage.translator.statements import (
    Block,
    is_global,
    split_blocks,
    split_statements,
)
from sas_lineage.translator.steps import Flag, Program, Result, Stub
from sas_lineage.translator.sysfunc_text import (
    BLANKS_LEFT_OUT,
    TABLE_MAY_EXIST,
)
from sas_lineage.translator.tables import clean
from sas_lineage.translator.tokens import unclosed

Reader = Callable[[Block, Context], Result | None]


def find_readers() -> list[Reader]:
    """The read of every reader module, in name order.

    Returns:
        The read function of each module in readers, in name order.
    """
    names = sorted(m.name for m in pkgutil.iter_modules(readers.__path__))
    return [
        importlib.import_module(f"{readers.__name__}.{name}").read
        for name in names
    ]


def unclosed_text(source: str) -> str:
    """Describes a block left open at the end of the source.

    Args:
        source: The SAS source text to check for an unclosed block.

    Returns:
        A description of the unclosed block, or an empty string when none is
        open.
    """
    found = unclosed(source)
    if found is None:
        return ""
    kind, line = found
    return f"a {kind} opens at line {line} and never closes"


def read_program(
    file: str,
    source: str,
    library: shared.Library | None = None,
    for_lineage: bool = False,
    held: macros.Held | None = None,
    partial: bool = False,
    outside: Outside | None = None,
) -> Program:
    """Reads a SAS program into steps, never raising.

    A block no reader takes, or one that fails, is listed as untranslated with
    its reason. With a shared.Library, macros kept in other files are followed,
    and some are kept as dbt macros.

    Args:
        file: The name of the file the program comes from.
        source: The SAS source text of the program.
        library: The library of macros kept in other files, or None to follow
            none.
        for_lineage: Set when a reader wants columns and not SQL, so an
            uncertain step stays a Step where its columns are certain.
        held: Macro values already known for the program, or None.
        partial: Set when some code of the program is left out of the source.
        outside: The columns of tables that no step of the program wrote, or
            None.

    Returns:
        The program for the file, with dbt macros recorded when the library's
        macros were followed.
    """
    if library is None:
        return read_program_once(
            file,
            source,
            for_lineage=for_lineage,
            held=held,
            partial=partial,
            outside=outside,
        )
    own = library.for_program(file)
    program = read_program_once(
        file, source, own, for_lineage, held, partial, outside
    )
    marked = own.marking()
    macros.expand(source, marked)  # fills marked.used before registering
    if not marked.used:
        return program
    with shared.registered(marked.used):
        other = read_program_once(
            file, source, marked, for_lineage, held, partial, outside
        )
    if shared.same(program, other, marked.used):
        used = {n: t for n, t in marked.used.items()}
        other.dbt_macros = tuple((n, t.text) for n, t in used.items())
        return other
    return program


def _with_doubts(
    statements: list[Statement], worked: macros.Expansion
) -> list[Statement]:
    """Each doubt goes to the statement its value was filled into.

    Args:
        statements: The statements of the program, in source order.
        worked: The macro expansion of the source, with its doubts and
            decisions.

    Returns:
        The statements, each with the doubts that fall on it.
    """
    if not (
        worked.doubted or worked.decided or worked.absent or worked.listed
    ):
        return statements
    left = sorted(worked.doubted)
    found, end = [], 0
    for s in statements:
        start = worked.text.index(s.text, end)
        end = start + len(s.text)
        listed = tuple(
            (at - start, why) for at, why in worked.listed if start <= at < end
        )
        if listed:
            s = replace(s, listed=listed)
        here = [d for d in left if d[0] < end]
        left = left[len(here) :]
        if is_global(s.text):
            # no step: this one is for the step after it
            kept = [d for d in here if d[1] == macros.COMMENT_LEFT_OPEN]
            here, left = [d for d in here if d not in kept], kept + left
        if any(
            worked.text[max(a, start) : min(b, end)].strip()
            for a, b in worked.decided
        ):
            here.append((start, BLANKS_LEFT_OUT))
        if any(a < end and start < b for a, b in worked.absent):
            here.append((start, TABLE_MAY_EXIST))
        if here:
            s = replace(
                s,
                doubted=tuple((max(0, at - start), why) for at, why in here),
            )
        found.append(s)
    over = [d for d in left if d[1] == macros.COMMENT_LEFT_OPEN]
    if over and found:
        # no statement follows: the last one there is carries the doubt
        last = found[-1]
        found[-1] = replace(
            last, doubted=(*last.doubted, (0, macros.COMMENT_LEFT_OPEN))
        )
    return found


def _with_import_places(
    statements: list[Statement], worked: macros.Expansion
) -> list[Statement]:
    """Each PROC IMPORT with the place the expansion gives it.

    Args:
        statements: The statements of the program, in source order.
        worked: The macro expansion that gives each PROC IMPORT its place.

    Returns:
        The statements, each PROC IMPORT with its place.
    """
    if not worked.imports:
        return statements
    places, found, end = dict(worked.imports), [], 0
    for s in statements:
        start = worked.text.index(s.text, end)
        end = start + len(s.text)
        place = places.get(start)
        found.append(replace(s, import_place=place) if place else s)
    return found


def _ranges_written_out(statements: list[Statement]) -> list[Statement]:
    """Writes each SET or MERGE range out as its table names.

    Every reader of the step then takes the same tables. A doubted value and a
    range that runs backwards leave their statement as written.

    Args:
        statements: The statements of the program, in source order.

    Returns:
        The statements, with SET and MERGE ranges written out where that is
        certain.
    """
    return [
        replace(s, text=expand_table_ranges(s.text, backwards=False))
        if s.keyword in ("set", "merge") and not s.doubted
        else s
        for s in statements
    ]


def read_program_once(
    file: str,
    source: str,
    library: shared.Library | None = None,
    for_lineage: bool = False,
    held: macros.Held | None = None,
    partial: bool = False,
    outside: Outside | None = None,
) -> Program:
    """Reads one pass of a program into steps.

    read_program uses this to read the program once with the library's macros
    and once without them.

    Args:
        file: The name of the file the program comes from.
        source: The SAS source text of the program.
        library: The library of macros kept in other files, or None to follow
            none.
        for_lineage: Set when a reader wants columns and not SQL, so an
            uncertain step stays a Step where its columns are certain.
        held: Macro values already known for the program, or None.
        partial: Set when some code of the program is left out of the source.
        outside: The columns of tables that no step of the program wrote, or
            None.

    Returns:
        The Program for the file, read from the statements of the source.
    """
    worked = macros.expand(source, library, for_lineage, held)
    statements = _with_doubts(split_statements(file, worked.text), worked)
    if for_lineage:
        statements = _with_import_places(statements, worked)
        statements = _ranges_written_out(statements)
    reasons = _problem_reasons(statements, worked)
    unset = _problem_reasons(statements, worked, worked.reads)
    if worked.lines:
        statements = [
            replace(
                s,
                line=worked.lines[s.line - 1],
                end_line=worked.lines[s.end_line - 1],
            )
            for s in statements
        ]
    ctx = Context(for_lineage, outside)
    ctx.statements = tuple(statements)
    ctx.unseen = partial or bool(worked.problems) or _sets_user(statements)
    found = find_readers()
    program = Program(
        file,
        tuple(statements),
        [],
        [],
        unclosed=unclosed_text(source),
        variables=worked.variables,
        ran=worked.ran,
    )
    with (
        sas_functions.program_options(statements),
        refused.lineage_reading(for_lineage),
    ):
        blocks = split_blocks(statements)
        loads = {g.last: g for g in history_load.find(blocks)}
        folded = {i for g in loads.values() for i in g.blocks[:-1]}
        for i, block in enumerate(blocks):
            if i in folded:
                continue
            ctx.later = blocks[i + 1 :]
            if i in loads:
                result = history_load.read(loads[i], blocks, ctx)
            else:
                result = _read_block(block, ctx, found, reasons)
            program.steps.extend(result.steps)
            program.untranslated.extend(result.untranslated)
            ctx.unseen = ctx.unseen or not _all_listed(block, result)
    for step in program.steps:
        reason = next(
            (unset[s.index] for s in step.statements if s.index in unset),
            "",
        )
        if reason:
            step.flags += (Flag("empty-table-read", reason),)
    # A reader for lineage is given code with the library of each name
    # written in, for a setting that the code itself shows.
    written = split_statements(file, source) if for_lineage else []
    if _sets_user(statements) and not _sets_user(written):
        _flag_user(program)
    program.copied = frozenset(ctx.copied)
    program.hashed = run_time_names.may_be_hashed(statements)
    return program


# statements that make no table
GLOBAL = {
    "options",
    "libname",
    "filename",
    "title",
    "footnote",
    "run",
    "quit",
}
# a LIBNAME that cannot point at WORK, its literals emptied by `clean`. A
# literal that keeps a macro call, `sysfunc(pathname(work))`, may.
NOT_WORK = re.compile(
    r"\s*libname\s+\w+\s+(?:(?:\w+\s+)?''|clear\b)", re.IGNORECASE
)
# code that runs other code, or names a table as it runs
RUNS_CODE = re.compile(
    r"\bcall\s+execute\b|\bdosubl\b|\.\s*output\s*\(", re.IGNORECASE
)
NULL_DATA = re.compile(r"\s*data\s+_null_\s*;", re.IGNORECASE)


def _all_listed(block: Block, result: Result) -> bool:
    """Whether a block is sure to make only the tables it writes.

    Only global statements, DATA steps and PROC DATASETS can be; anything else
    may have made a table that no step lists.

    Args:
        block: The block of statements to check.
        result: The Result of reading the block.

    Returns:
        True when the block is certain to have made no table beyond those its
        steps write.
    """
    if any(
        s.keyword == "libname"
        and (not NOT_WORK.match(clean(s.text)) or re.search("[&%(]", s.text))
        for s in block.statements
    ):
        return False
    if all(s.keyword in GLOBAL for s in block.statements):
        return True
    if any(isinstance(s, Stub) for s in result.steps):
        return False
    if block.kind == "proc datasets":
        return all(
            u.reason in proc_datasets.WRITES_NOTHING
            for u in result.untranslated
        )
    if block.kind != "data" or any(
        RUNS_CODE.search(s.text) for s in block.statements
    ):
        return False
    # no reader takes a `data _null_` step, which makes no table
    if NULL_DATA.match(clean(block.statements[0].text)):
        return True
    return bool(result.steps) and not result.untranslated


USER_LIBRARY = re.compile(
    r"^\s*(?:options\b.*\buser\s*=|libname\s+user\b)",
    re.IGNORECASE | re.DOTALL,
)


def _sets_user(statements: list[Statement]) -> bool:
    """Whether any statement sets the user library.

    Args:
        statements: The statements to search.

    Returns:
        True when a statement sets the user library.
    """
    return any(USER_LIBRARY.search(clean(s.text)) for s in statements)


def _flag_user(program: Program) -> None:
    """Flags every step when the user library is set.

    With the user library set, a name with no library is no longer in WORK, so
    every step of the program is in doubt.

    Args:
        program: The program whose steps are flagged.
    """
    flag = Flag(
        "user-library",
        "the program sets the user library, so a name with no library may "
        "not be in work",
    )
    for step in program.steps:
        step.flags += (flag,)


def _problem_reasons(
    statements: list[Statement],
    worked: macros.Expansion,
    problems: list[macros.Problem] | None = None,
) -> dict[int, str]:
    """Maps each statement overlapping unworked macro code to why.

    Args:
        statements: The statements of the program, in source order.
        worked: The macro expansion whose problems are checked.
        problems: The macro problems to check, or None to use those of the
            expansion.

    Returns:
        A dict from statement index to the reason it overlaps macro code that
        was not worked out.
    """
    return {
        s.index: p.reason
        for p in (worked.problems if problems is None else problems)
        for s in statements
        if s.line <= p.last and s.end_line >= p.first
    }


def _read_block(
    block: Block, ctx: Context, found: list[Reader], reasons: dict[int, str]
) -> Result:
    """Reads one block with the first reader that takes it.

    A block with macro code not worked out is stubbed, except that a PROC SQL
    block keeps its good statements. A block whose reader fails, or that no
    reader takes, is stubbed too.

    Args:
        block: The block of statements to read.
        ctx: The context the readers share.
        found: The readers, tried in order.
        reasons: Reasons for each statement index with macro code not worked
            out.

    Returns:
        The Result of the first reader that takes the block, or a stub.
    """
    bad = [s for s in block.statements if s.index in reasons]
    if bad and block.kind == "proc sql":
        return _without_bad(block, bad, ctx, found, reasons)
    if bad:
        return _stubbed(block.statements, reasons[bad[0].index], ctx)
    for read in found:
        try:
            result = read(block, ctx)
        except Exception as error:
            reason = f"reader failed: {type(error).__name__}"
            return _stubbed(block.statements, reason, ctx)
        if result is not None:
            return _with_leftovers(block, result, ctx)
    return _stubbed(block.statements, no_reader_reason(block), ctx)


def _without_bad(
    block: Block,
    bad: list[Statement],
    ctx: Context,
    found: list[Reader],
    reasons: dict[int, str],
) -> Result:
    """Reads a PROC SQL block with its bad statements stubbed.

    Each PROC SQL statement stands alone, so only the ones with macro code that
    was not worked out are stubbed.

    Args:
        block: The PROC SQL block to read.
        bad: The statements with macro code that was not worked out.
        ctx: The context the readers share.
        found: The readers, tried in order.
        reasons: Reasons for each statement index with macro code not worked
            out.

    Returns:
        The Result for the good statements, plus a stub for each bad one, or a
        stub of the whole block when its first or last statement is bad.
    """
    frame = {s.index for s in block.statements[:1] + block.statements[-1:]}
    if any(s.index in frame for s in bad):
        return _stubbed(block.statements, reasons[bad[0].index], ctx)
    rest = tuple(s for s in block.statements if s not in bad)
    result = _read_block(Block(block.kind, rest), ctx, found, {})
    for statement in bad:
        more = _stubbed((statement,), reasons[statement.index], ctx)
        result.steps.extend(more.steps)
        result.untranslated.extend(more.untranslated)
    return result


def _stubbed(
    statements: Sequence[Statement], reason: str, ctx: Context
) -> Result:
    """Makes a Stub of the statements, with the reason it is one.

    Args:
        statements: The statements to stub.
        reason: Why the statements could not be translated.
        ctx: The context that records the stub.

    Returns:
        A Result holding the statements as a Stub.
    """
    return ctx.stubbed(tuple(statements), reason)


def _with_leftovers(block: Block, result: Result, ctx: Context) -> Result:
    """A statement a reader forgot is stubbed or listed, not lost.

    Args:
        block: The block that was read.
        result: The Result the reader gave for the block.
        ctx: The context that records the stub.

    Returns:
        The Result, with any statement the reader left out stubbed.
    """
    covered = {
        s.index
        for group in (*result.steps, *result.untranslated)
        for s in group.statements
    }
    left = tuple(s for s in block.statements if s.index not in covered)
    if left:
        more = _stubbed(left, "left out by its reader", ctx)
        result.steps.extend(more.steps)
        result.untranslated.extend(more.untranslated)
    return result


REPORT_PROCS = (
    "print",
    "report",
    "tabulate",
    "sgplot",
    "sgpanel",
    "sgscatter",
    "gplot",
    "gchart",
    "export",
    "contents",
)

KINDS = (
    ("email, no dbt equivalent", r"\bemail\b|sendmail|\bsmtp\b"),
    (
        "operating system command, no dbt equivalent",
        r"^\s*x\s|systask|%sysexec|call\s+system|\bpipe\b",
    ),
    (
        "file delete, no dbt equivalent",
        r"\bfdelete\b|\bproc\s+datasets\b.*\bdelete\b",
    ),
    (
        "report layout, no dbt equivalent",
        rf"^\s*proc\s+(?:{'|'.join(REPORT_PROCS)})\b|^\s*ods\b",
    ),
)


def no_reader_reason(block: Block) -> str:
    """Gives the reason no reader takes a block.

    A pattern in the block's text gives the reason when one matches; otherwise
    the block's kind does.

    Args:
        block: The block that no reader takes.

    Returns:
        The reason the block could not be read.
    """
    text = " ".join(clean(s.text) for s in block.statements)
    for reason, pattern in KINDS:
        if re.search(pattern, text, re.IGNORECASE | re.DOTALL):
            return reason
    if block.kind == "open":
        return f"no reader for the {block.statements[0].keyword} statement"
    return f"no reader for {block.kind}"
