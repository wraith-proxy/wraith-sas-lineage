"""What the builder files about a job's code, for the Gaps.

`gap_finder` reads it once every job is done: the tables each step writes,
the macro calls no reader could follow, and what the log says of both.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from sas_lineage.flag_refs import StepRef
from sas_lineage.macro_words import is_sas_own
from sas_lineage.models import (
    GapReason,
    Span,
    StatementLocation,
)
from sas_lineage.parser import patterns
from sas_lineage.parser.assembly import Assembly
from sas_lineage.parser.blocks import (
    Block,
    _is_user_macro,
    _split_into_blocks,
    _strip_comments,
)
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.extractors.proc_sql import _bare_refs
from sas_lineage.parser.gap_finder import JobTrail, run_text, unread_calls
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.ownership import Ownership
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.parser.step_writes import (
    Hidden,
    StepWrite,
    di_writes,
    hidden_code,
)
from sas_lineage.parser.user_reader import StubRead
from sas_lineage.temporary import is_temporary
from sas_lineage.translator import macros
from sas_lineage.translator.shared import (
    DEFINITION,
    Ambiguous,
    Library,
    as_written,
)

if TYPE_CHECKING:
    from sas_lineage.translator.steps import TableRef

_INCLUDE_BODY = re.compile(r"%inc(?:lude)?\s+([^;]*)", re.I)

# Where the text between two offsets sits, in file or log lines.
Locate = Callable[[int, int], StatementLocation]
# A macro call that is a statement, with its arguments and its `;`.
_MACRO_STATEMENT = re.compile(
    r"(?:^|;)\s*%(\w+)\s*"
    r"(?:\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))?[ \t]*;?",
    re.MULTILINE,
)
# A statement, code still to be worked out, or a read by a name in a string.
_BEYOND_TEXT = re.compile(
    r"[;%&]|\b(?:vvaluex|symget\w*|getvar[cn]|resolve)\s*\(", re.I
)
# A macro statement that writes no SAS into the step that calls it.
_SILENT = re.compile(
    r"\s*(?:;|%\*[^;]*;"
    r"|%(?:put|let|global|local|return|goto|abort|symdel|syscall|sysexec)\b"
    r"(?:%['\"]?+|'[^']*'|\"[^\"]*\"|[^;%'\"])*(?:;|$)"
    r"|%if\b.*?%then\b|%else\b|%do\b[^;]*;|%end\b\s*;?|%\w+:)",
    re.IGNORECASE | re.DOTALL,
)
_CALLED = re.compile(r"\s*%(\w+)[ \t]*")
_MISSING_MACRO = re.compile(r"the macro %(\w+) is found nowhere")


def note_writes(
    block: Block,
    found: ExtractResult,
    resolver: LogResolver,
    step: StepRef,
    trail: JobTrail,
    locate: Locate | None,
    assembly: Assembly,
    code: str,
) -> None:
    """File the writes that a DI block makes.

    A table or column only the block names joins the known ones.

    Args:
        block: The DI block.
        found: What the reader of the block found.
        resolver: Resolves the names in the block.
        step: The step the block belongs to.
        trail: The trail of the job, which takes the writes.
        locate: Gives the location of a span of the code, if it is known.
        assembly: Holds the known tables and columns, and takes the new ones.
        code: The code the block was cut from.
    """
    placed, tables, columns = di_writes(
        block.text,
        found,
        resolver,
        step,
        block.name,
        [
            assembly.tables[w.table_id]
            for w in trail.writes
            if w.table_id in assembly.tables
        ],
        code[block.start + len(block.text) :],
    )
    for write, span in placed:
        if locate is not None:
            write.location = locate(
                block.start + span.start, block.start + span.end
            )
        trail.writes.append(write)
    for t in tables:
        assembly.add_table(t)
    for c in columns:
        assembly.add_column(c)
    target = resolver.scd2_target()
    if target:
        trail.scd2_targets.add(resolver.mint.table(*target).id)
        trail.scd2_unsourced |= resolver.scd2_unsourced


def note_hidden(
    block: Block,
    resolver: LogResolver,
    step: StepRef,
    trail: JobTrail,
    locate: Locate | None,
    assembly: Assembly,
) -> None:
    """File the code inside a step that its reader does not see.

    Args:
        block: The step's block.
        resolver: Resolves the names in the block.
        step: The step the block belongs to.
        trail: The trail of the job, which takes the hidden code.
        locate: Gives the location of a span of the code, if it is known.
        assembly: Takes the tables and columns only the hidden code names.
    """
    unseen = hidden_code(block.text, resolver, step, block.name)
    for hidden, span in unseen.hidden:
        if locate is not None:
            hidden.location = locate(
                block.start + span.start, block.start + span.end
            )
        hidden.at += block.start + span.start
        hidden.block = block
        trail.hidden.append(hidden)
    for t in unseen.tables:
        assembly.add_table(t)
    for c in unseen.columns:
        assembly.add_column(c)
    for table, made in unseen.made.items():
        trail.made.setdefault(table, set()).update(made)


def readable_dropped(
    texts: list[str], folder: Path, library: Library, trail: JobTrail
) -> None:
    """Drop the hidden code that hides nothing.

    That is an `%include` of a file that is there, and a macro we have
    whose code adds no name to the step's own.

    Args:
        texts: The program, then the files it uses.
        folder: The folder the program is in.
        library: Where the files and macros are looked for.
        trail: The trail of the job; its hidden code is filtered in place.
    """
    supplied = library.supplied(texts)
    unread = {c.name for c in trail.calls}
    definitions = "\n".join(
        b.text
        for text in reversed(texts)
        for b in _split_into_blocks(text)
        if b.name.startswith("macro_")
    )

    ran = _run_where_read(texts[0], trail)

    def found(hidden: Hidden) -> bool:
        """Whether the hidden code hides nothing, so it is dropped.

        Args:
            hidden: The hidden code to test.

        Returns:
            True when the code is read or adds no name to the step.
        """
        if hidden.why:
            return False
        if hidden.name in ("include", "inc"):
            line = texts[0].count("\n", 0, hidden.at) + 1
            body = _INCLUDE_BODY.search(texts[0], hidden.at)
            path = as_written(body[1]) if body else ""
            said = library.not_read.get((line, path))
            hidden.said = str(said or "")
            try:
                there = hidden.written and library.include_file(
                    hidden.written, folder
                )
            except Ambiguous as error:
                hidden.said = str(error)
                return False
            except Exception:  # outside the program folder
                return False
            return bool(there) or ran(hidden)
        have = supplied(hidden.name)
        if have:
            trail.supplied.add(hidden.name)
        if ran(hidden):
            return True
        return (
            have
            and hidden.name not in unread
            and _adds_no_name(hidden, definitions, library)
        )

    trail.hidden = [h for h in trail.hidden if not found(h)]


def _run_where_read(code: str, trail: JobTrail) -> Callable[[Hidden], bool]:
    """Tell whether the reading that made the step's hops ran a macro.

    Whether the reading that made the step's hops ran the macro a Hidden
    names. Only the user reader works macro code out: DI's own steps are
    read as written. A step it could not put into SQL is not read whole,
    whatever ran.

    Args:
        code: The code of the step's program.
        trail: The trail of the job, which records what ran.

    Returns:
        A test of one Hidden: whether the macro it names ran where read.
    """

    def ran(hidden: Hidden) -> bool:
        """Whether the macro a Hidden names ran where it was read.

        Args:
            hidden: The hidden code, with its block and location.

        Returns:
            True when the macro ran and no part of its lines was partly read.
        """
        block, location = hidden.block, hidden.location
        if (
            block is None
            or location is None
            # a block of an `%include`d file is not of this code
            or not code.startswith(block.text, block.start)
        ):
            return False
        lines = range(location.start_line, location.end_line + 1)
        line = code.count("\n", 0, hidden.at) + 1
        return (hidden.name, line) in trail.ran and trail.partly.isdisjoint(
            lines
        )

    return ran


def _adds_no_name(hidden: Hidden, definitions: str, library: Library) -> bool:
    """Tell whether the step's text already says all the call reads.

    The hops come from that text, so the call must work out to nothing, or
    to a piece of an expression over the names in its own arguments.

    Args:
        hidden: The macro call that is hidden in the step.
        definitions: The macro definitions of the program and its files.
        library: Where the macros are looked for.

    Returns:
        True when the call adds no name the step does not already have.
    """
    if _writes_nothing(hidden.name, definitions, library):
        return True
    worked = macros.expand(f"{definitions}\n{hidden.written}", library)
    if worked.problems:
        return False
    text = blank_comments(worked.text, statement_start=True)
    text = text.strip()
    if not text:
        return True
    if hidden.columns is None or _BEYOND_TEXT.search(text):
        return False
    arguments = hidden.written.partition("(")[2]
    return set(_bare_refs(text)) <= set(_bare_refs(arguments))


def _writes_nothing(
    name: str,
    definitions: str,
    library: Library,
    inside: tuple[str, ...] = (),
) -> bool:
    """Tell whether a macro only logs and sets macro variables.

    That holds whatever its conditions say, both for the macro itself and
    for the macros it calls.

    Args:
        name: The name of the macro to test.
        definitions: The macro definitions of the program and its files.
        library: Where the macros are looked for.
        inside: The macros already being tested, so a cycle stops.

    Returns:
        True when the macro writes no SAS and changes no table.
    """
    path = library.macro_file(name, True)
    source = definitions
    if path is not None:
        source = f"{path.read_text(errors='replace')}\n{definitions}"
    read = macros.Expander(source, set())
    try:
        read.run()
    except Exception:  # not read: say nothing about it
        return False
    macro = read.macros.get(name)
    if macro is None or name in inside:
        return False
    body = blank_comments(macro.body, statement_start=True).rstrip()
    if re.search(r"\bdosubl\b", body, re.I):
        return False  # runs code, which may change any table
    at = 0
    while at < len(body):
        silent = _SILENT.match(body, at)
        if silent:
            at = silent.end()
            continue
        call = _CALLED.match(body, at)
        if not call:
            return False
        if not _writes_nothing(
            call[1].lower(), definitions, library, (*inside, name)
        ):
            return False
        at = call.end()
        if body.startswith("(", at):
            close = macros.Expander.paren_end(body, at)
            if close < 0:
                return False
            at = close + 1
    return True


_INCLUDE = re.compile(r"%inc(?:lude)?\b[^;]*;", re.I)


_INCLUDED = re.compile(r"""%\w+\s+(['"])([^'"]+)\1""")


def missing_includes(
    code: str,
    user_text: str,
    folder: Path,
    library: Library,
    resolve: Callable[[str], tuple[str, bool]],
) -> list[str]:
    """List what to say of each `%include` whose file cannot be read.

    What to say of each `%include` in DI's own code whose file cannot be
    read. The user reader tells of those in `user_text`.

    Args:
        code: The code of the DI step's program.
        user_text: The code the user reader reads, for the same lines.
        folder: The folder the program is in.
        library: Where the included files are looked for.
        resolve: Turns the written name into a path, and tells whether it
            resolves.

    Returns:
        One sentence per unread include, each once, in order.
    """
    told = []
    for found in _INCLUDE.finditer(_strip_comments(code)):
        written = _INCLUDED.search(found.group())
        if written is None or user_text[found.start()].strip():
            continue
        path, resolved = resolve(written.group(2))
        try:
            there = resolved and library.include_file(path, folder)
        except Exception:  # outside the program folder
            there = None
        if not there:
            told.append(
                f"the file of %include '{written.group(2)}' was not read, "
                "so what it does is not traced"
            )
    return list(dict.fromkeys(told))


def macro_call_steps(
    code: str,
    owner: Ownership,
    hopped: set[str],
    shared: Library,
    texts: list[str],
) -> tuple[list[tuple[Block, int, str]], Ownership]:
    """Cut the calls of given macros out of DI's own steps.

    The calls become steps for the user reader, with the text it needs:
    such a macro is code a person wrote. One whose definition in the job
    already gave hops (its block is in `hopped`) is left as it is.

    Args:
        code: The code of the DI step's program.
        owner: Tells which parts of the code are already owned.
        hopped: The names of the macro blocks that already gave hops.
        shared: Where the shared macros are looked for.
        texts: The program, then the files it uses.

    Returns:
        The new macro steps, each with its block, position and name, and
        the ownership with the spans of those calls and their definitions.
    """
    blocks = _split_into_blocks(code)
    hopped = set(hopped)
    shown = _strip_comments(code)
    # A `%include` is read with the calls that follow it.
    includes = [Span(m.start(), m.end()) for m in _INCLUDE.finditer(shown)]
    elsewhere = {
        m.group(1).lower()
        for text in texts
        for m in patterns.MACRO_DEF.finditer(_strip_comments(text))
    }
    defined: dict[str, Span] = {}
    for blk in blocks:
        if _is_user_macro(blk.name, blk.text):
            name = patterns.MACRO_DEF.search(blk.text).group(1).lower()
            defined[name] = Span(blk.start, blk.start + len(blk.text))
            if blk.name in hopped:
                hopped.add(name)

    def given(name: str) -> bool:
        """Whether the macro's definition is in reach of this program.

        Args:
            name: The name of the macro.

        Returns:
            True when it is defined here, in a text, or in the shared files.
        """
        return (
            name in defined
            or name in elsewhere
            or shared.macro_file(name, True) is not None
        )

    mine: list[tuple[Block, int, str]] = []
    spans = [(span, "") for span in defined.values()]
    for position, blk in enumerate(blocks, start=1):
        if not blk.name.startswith("globals_") or owner.region(
            blk.text, blk.start
        ):
            continue
        for m in _MACRO_STATEMENT.finditer(blk.text):
            name = m.group(1).lower()
            if is_sas_own(name, given) or name in hopped or not given(name):
                continue
            start = blk.start + m.start(1) - 1
            end = blk.start + m.end()
            step = f"macro_{name}"
            mine.append((Block(step, code[start:end], start), position, step))
            spans.append((Span(start, end), step))
            if name in elsewhere:
                spans += [(i, "") for i in includes if i.start < start]
            for var in patterns.MACRO_VAR_REF.findall(m.group(0)):
                spans += [
                    (Span(let.start(), let.end()), "")
                    for let in patterns.MACRO_LET.finditer(shown, 0, start)
                    if let.group(1).lower() == var.lower()
                ]
    return mine, Ownership(spans=spans)


def find_unread_calls(
    code: str,
    path: str,
    library: Library,
    resolver: LogResolver,
    is_libref: Callable[[str], bool],
    trail: JobTrail,
) -> list[tuple[str, str]]:
    """File the calls no reader followed, and the code run from a string.

    Args:
        code: The code of the program.
        path: The path of the program, for locations.
        library: Where the shared macros are looked for.
        resolver: Resolves the names and mints the table ids.
        is_libref: Tells whether a name is a libref.
        trail: The trail of the job, which takes the calls and the named
            tables.

    Returns:
        What cannot be seen: each as a pair of what to flag it with and its
        text.
    """

    def table_of(
        library: str, name: str, holds_table: bool, written: bool = False
    ) -> str:
        """Mint the id of a table, and file it when it is one.

        `a.b` may be a file name too, and a bare name anything: only a table
        of a libref, or in a parameter for one, is added.

        Args:
            library: The libref of the table.
            name: The name of the table.
            holds_table: Whether the parameter it came from holds a table.
            written: Whether the code writes the table.

        Returns:
            The id of the table.
        """
        table = resolver.mint.table(library.upper(), name.upper())
        listed = not is_temporary(library) and (
            holds_table or is_libref(library)
        )
        if written or listed:
            trail.named.append(table)
        return table.id

    def place(line: int) -> StatementLocation:
        """The location of one line of the program file.

        Args:
            line: The line number, from 1.

        Returns:
            The location of that line in the program's file.
        """
        return StatementLocation("file", line, line, path)

    shared = (code, library, resolver.resolve, table_of, place, is_libref)
    ran, unseen = run_text(*shared)
    calls, loops = unread_calls(*shared)
    # a call written out after its step is in both
    told = {(c.name, *c.tables) for c in calls}
    trail.calls = calls + [c for c in ran if (c.name, *c.tables) not in told]
    return unseen + loops


def add_log_writes(
    ran: JobTrail, trail: JobTrail, lines: dict[int, str], texts: list[str]
) -> None:
    """File the steps only the log shows, and the calls it explains.

    The log also repeats the steps of macros whose code was read: those are
    left out, or one break would count twice.

    Args:
        ran: The trail that the log reading left.
        trail: The trail of the job, which takes the log's writes.
        lines: Names the macro behind each log line.
        texts: All the code that was read.
    """
    read = {n.lower() for t in texts for n in DEFINITION.findall(t)}
    read -= {c.name for c in trail.calls}
    shown = {n for name in lines.values() for n in name.split(".")}
    explained = {
        (c.name, t) for c in trail.calls if c.name in shown for t in c.tables
    }
    trail.writes = [
        w
        for w in [*trail.writes, *ran.writes]
        if (w.macro, w.table_id) not in explained
        and (
            w.location is None
            or w.location.kind != "log"
            or not read.issuperset(lines[w.location.start_line].split("."))
        )
    ]
    # A step the log shows whole closes the Gap of what was hidden in it.
    whole = {w.table_id for w in ran.writes if not w.wrapped}
    whole -= {h.table_id for h in ran.hidden if h.name}
    trail.hidden = [
        h
        for h in trail.hidden
        if h.table_id not in whole
        or not (h.name in shown or h.name in ("include", "inc"))
    ] + ran.hidden
    trail.scd2_targets |= ran.scd2_targets
    trail.scd2_unsourced |= ran.scd2_unsourced
    wrapped = {w.table_id for w in trail.writes if w.wrapped}
    for call in trail.calls:
        if call.name in shown:
            call.tables = [t for t in call.tables if t in wrapped]


def stub_write(
    read: StubRead,
    job_id: str,
    resolver: LogResolver,
    locate: Locate | None,
) -> StepWrite:
    """Make the write of a step that could not be translated.

    Args:
        read: The stub with the block its statements sit in.
        job_id: The id of the job that holds the step.
        resolver: Resolves the names and mints the table ids.
        locate: Gives the location of a span of the code, if it is known.

    Returns:
        The write, marked as a stub with the reason it was not read.
    """

    def mint(ref: TableRef) -> str:
        """The id of the table that a reference names.

        Args:
            ref: The table reference to mint an id for.

        Returns:
            The id of the table.
        """
        name = ref.written or ref.name
        return resolver.mint.table(ref.library.upper(), name.upper()).id

    missing = _MISSING_MACRO.search(read.stub.reason)
    target = mint(read.stub.output)
    return StepWrite(
        job_id,
        read.step_name,
        target,
        [t for r in read.stub.inputs if (t := mint(r)) != target],
        more=f"the step could not be read: {read.stub.reason}",
        stub=True,
        reason=GapReason.MACRO_NOT_SUPPLIED
        if missing
        else GapReason.STEP_NOT_READ,
        macro=missing.group(1).lower() if missing else None,
        location=locate(read.span.start, read.span.end)
        if locate is not None
        else None,
    )
