"""What one job's User code says of the tables it could not translate.

These are tables it could not be translated to write. It says whether a reader
closes, lists, copies or traces each Stub, and the hops it draws.
"""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from sas_lineage.flag_refs import (
    StepRef,
    column_ref,
    mark_multi_source,
    step_ref,
)
from sas_lineage.ids import hop_id as make_hop_id
from sas_lineage.models import (
    Evidence,
    Flag,
    FlagReason,
    LineageChain,
    StatementDraft,
    StepType,
    Taking,
)
from sas_lineage.parser import patterns
from sas_lineage.parser.assembly import Assembly, ProgramText
from sas_lineage.parser.blocks import _split_into_blocks, _strip_comments
from sas_lineage.parser.extractor import StepExtractor, read_or_flag
from sas_lineage.parser.extractors._factory import forget_columns, new_column
from sas_lineage.parser.extractors.data_step import (
    modify_adds_rows,
    modify_keys,
    modify_master,
    modify_takes_unnamed,
)
from sas_lineage.parser.extractors.file_reader import calculating_read
from sas_lineage.parser.extractors.rsubmit import step_type_at
from sas_lineage.parser.gap_finder import JobTrail, placed_names
from sas_lineage.parser.gap_notes import stub_write
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.report_tables import ODS_CANCEL, hops, read_reports
from sas_lineage.parser.step_writes import (
    StepWrite,
    close_by_keep,
    held_variables,
    kept_lists,
    named_variables,
    reads_nothing,
    summary_names,
)
from sas_lineage.parser.stub_trace import (
    CARRIED,
    FILE,
    MANY_TABLES,
    Trace,
    kept_names,
    trace_data_step,
    without_ifs,
)
from sas_lineage.parser.user_reader import StubRead, flag_failure
from sas_lineage.translator.steps import Stub, TableRef

# what says only which rows a DATA step writes, and the same columns said
# in a way the trace follows
_ROWS_ONLY = (
    (
        re.compile(r"\bdo\s+(?:while|until)\s*(\(.*?\))\s*(?=;)", re.I | re.S),
        r"if \1 then do",
    ),
    (re.compile(r"\bstop\b(?=\s*;)", re.I), "delete"),
    (re.compile(r"(?<=;)\s*page\s*(?=;)", re.I), ""),
)

_ODS_STATEMENT = re.compile(r"\bods\s+output\b[^;]*;", re.I)


@dataclass(frozen=True)
class StubJob:
    """The job a Stub is read in, and where what is read goes.

    Attributes:
        resolver: The log resolver of the job.
        job_id: The job's id.
        source: The text its Statements are cut from; None for none.
        edge_sink: The job's hops, added to.
        flag_sink: The job's Flags, added to; None where none are kept.
        trail: What the job's run leaves for the Gaps.
    """

    resolver: LogResolver
    job_id: str
    source: ProgramText | None
    edge_sink: list[LineageChain]
    flag_sink: list[Flag] | None
    trail: JobTrail


class StubReader:
    """Reads the Stubs of one job's User code, once each."""

    def __init__(
        self,
        job: StubJob,
        code: str,
        assembly: Assembly,
        extractors: list[StepExtractor],
    ) -> None:
        """Start with nothing read.

        Args:
            job: The job the Stubs are in.
            code: The job's code, which the Stubs' spans point into.
            assembly: Where tables, columns and Statements are added.
            extractors: The step readers, in dispatch order.
        """
        self._job = job
        self._code = code
        self._assembly = assembly
        self._extractors = extractors
        # block -> the columns it gave each table it writes
        self._noted: dict[int, dict[tuple[str, str], list[str]]] = {}
        self._followed: set[int] = set()
        # not followed, yet a reader listed every column of the table
        self._complete: set[int] = set()
        # not followed, and a reader knows every name, listed or not
        self._shaped: set[int] = set()
        self._copied: set[str] = set()
        # block -> `_closes`, as first asked: the shapes of its inputs are
        # the ones in force at the step
        self._closed: dict[int, bool] = {}
        # table id -> why a reader cannot say which columns it has
        self._unsure: dict[str, str] = {}

    def stops(self, stub: Stub) -> str:
        """Why SAS stops a step, which then makes no table, else empty.

        Args:
            stub: A table of the step.

        Returns:
            The reason SAS stops it, or an empty string.
        """
        text = " ".join(s.text for s in stub.statements)
        if not re.match(r"\s*proc\s+(?:score|compare)\b", text, re.I):
            return ""
        resolver = self._job.resolver
        reports = read_reports(
            resolver.resolve(text)[0], shape=resolver.shape_of
        ).values()
        return next((r.stops for r in reports if r.stops), "")

    def read(self, read: StubRead) -> list[str] | None:
        """A Stub still gives its plain column copies, each flagged.

        The extractors run on its text. Only hops that copy a column under its
        own name are kept.

        Macro variables beside the tables are filled as the macro reader
        ran them. Other macro code is left alone: the extractors would name
        its tables from the log, or the last `%let` of the file, which may
        not be the one in force.

        Args:
            read: The Stub, at its place in the program.

        Returns:
            The columns of its table, None when this reading did not say
            them all: a table whose write stays unlisted has no known shape
            for any reader.
        """
        job = self._job
        out = read.stub.output
        key = _step_key(read)
        if key not in self._noted:
            tables = [
                (ref.library.upper(), ref.name.upper())
                for ref in (out, *read.stub.siblings)
            ]
            before = {t: job.resolver.full_write(t) for t in tables}
            written = len(job.trail.writes)
            self._follow(read)
            if made := job.trail.writes[written:]:
                closed = not any(write.unlisted for write in made)
            else:
                write = stub_write(read, job.job_id, job.resolver, None)
                closed = self._closes(write, read)
            # a reader may know every name and still list only some
            if not closed and key not in self._shaped:
                for table in tables:
                    forget_columns(job.resolver, table)
            self._noted[key] = {
                t: list(after.names)
                for t in tables
                if (closed or key in self._shaped)
                and (after := job.resolver.full_write(t)) is not before[t]
            }
        table = (out.library.upper(), out.name.upper())
        return self._noted[key].get(table) or None

    def close_unfollowed(self, reads: Iterable[StubRead]) -> None:
        """Leave the write of each Stub no reading followed, for its Gap.

        This covers each Stub that no reading followed on the job's trail.

        Args:
            reads: Every Stub of the job.
        """
        job = self._job
        for read in reads:
            key = _step_key(read)
            if key not in self._followed:
                write = stub_write(
                    read,
                    job.job_id,
                    job.resolver,
                    job.source and job.source.location,
                )
                write.traced = self._copied
                if self._closes(write, read):
                    write.unlisted = ""
                if why := self._unsure.get(write.table_id):
                    write.more += f"; {why}"
                    write.unlisted = write.more
                unknown = _unknown_variables(read.filled)
                if unknown and "not known" not in read.stub.reason:
                    write.more += f"; the value of {unknown} is not known"
                job.trail.writes.append(write)

    def _follow(self, read: StubRead) -> None:
        """List, trace or copy what the step of a Stub says for sure.

        Args:
            read: The Stub, at its place in the program.
        """
        key = _step_key(read)
        if self._list_report(read):
            self._followed.add(key)
            return
        block = _strip_comments(self._code[read.span.start : read.span.end])
        filled = False
        if "&" in block or "%" in block:
            # A block that calls a macro may hold more than this step.
            called = re.search(r"%[A-Za-z_*]", block)
            if called or _has_macro_code(read.filled):
                # A DATA step whose only other macro code is a `%if` is
                # traced; no extractor reads it.
                block = _strip_comments(read.filled)
                rest = without_ifs(block)
                if (
                    rest is not None
                    and _is_data_step(block)
                    and not _has_macro_code(rest)
                    and self._trace(read, block)
                ):
                    self._followed.add(key)
                return
            block, filled = _strip_comments(read.filled), True
        with flag_failure(
            self._job.flag_sink,
            step_ref(StepRef(self._job.job_id, position=read.position or 0)),
            read.stub.output.label,
        ):
            if self._copy(read, block, filled):
                self._followed.add(key)

    def _closes(self, write: StepWrite, read: StubRead) -> bool:
        """Whether a Stub nothing followed shows no column is missing.

        The check is whether the reading shows that no column of its table is
        missing. It lists the columns its code names.

        Args:
            write: The write of the Stub's table, filled in.
            read: The Stub, at its place in the program.

        Returns:
            True when no column is missing.
        """
        resolver = self._job.resolver
        key = _step_key(read)
        text = _strip_comments(self._code[read.span.start : read.span.end])
        is_data = _is_data_step(text)
        write.makes_all = is_data and reads_nothing(text, resolver.supplied)
        # Columns this reading lists do not show there are no others. A
        # MODIFY gives its table no new column; a `keep` list listed in
        # full leaves none out.
        every = self._list_named(write, read)
        every |= self._list_summary(write, read)
        out = read.stub.output
        if is_data and modify_master(text, resolver) == (
            out.library.upper(),
            out.name.upper(),
        ):
            for name in modify_keys(text):
                column = new_column(write.table_id, name)
                self._assembly.add_column(column)
                adds = modify_adds_rows(text, resolver)
                write.modify_key(column.id, adds, sources=[])
        # each sibling table has lists of its own
        if is_data and not read.stub.siblings:
            for name in held_variables(text, resolver):
                column = new_column(write.table_id, name)
                self._assembly.add_column(column)
                if column.id not in write.traced | write.made:
                    write.lose(column.id, write.more, sources=[])
        step = StepRef(write.job_id, position=read.position or 0)
        if key not in self._closed:
            self._closed[key] = not modify_takes_unnamed(
                text, resolver, step
            ) and bool(
                every
                or key in self._complete
                or is_data
                and (
                    modify_master(text, resolver)
                    or self._lists_all(write.table_id, read.filled)
                    or self._traces_all(write.table_id, read)
                )
            )
        if not is_data and self._closes_by_keep(write, read):
            return True
        return self._closed[key]

    def _closes_by_keep(self, write: StepWrite, read: StubRead) -> bool:
        """Whether a KEEP= on a procedure's output says every column.

        The answer lists them.

        Args:
            write: The write of the procedure's table, filled in.
            read: The Stub, at its place in the program.

        Returns:
            True when a KEEP= list is there.
        """
        resolver = self._job.resolver
        out = read.stub.output
        table = (out.library.upper(), out.name.upper())
        names = kept_lists(read.filled, resolver).get(table)
        if not names:
            return False

        def listed(name: str) -> str:
            """Add a kept column to the table.

            Args:
                name: The column's name.

            Returns:
                The id of the column.
            """
            column = new_column(write.table_id, name)
            return self._assembly.add_column(column).id

        close_by_keep(write, names, listed)
        resolver.note_columns(table, names)
        return True

    def _traces_all(self, table_id: str, read: StubRead) -> bool:
        """Whether every column of a DATA step is listed.

        This is where what stops its translation only says which rows it
        writes.

        Args:
            table_id: The table the step writes.
            read: The Stub, at its place in the program.

        Returns:
            True when the trace shows no column is missing.
        """
        resolver = self._job.resolver
        block, found = _strip_comments(read.filled), 0
        for pattern, same_columns in _ROWS_ONLY:
            block, n = pattern.subn(same_columns, block)
            found += n
        if not found or read.stub.siblings:
            return False
        out = read.stub.output
        trace = trace_data_step(
            block, (out.library, out.name), resolver.shape_of
        )
        if trace is None or not trace.whole:
            return False
        listed = self._listed(table_id)
        if not {n.lower() for n in trace.columns} <= listed:
            return False
        resolver.note_columns(
            (out.library.upper(), out.name.upper()), list(trace.columns)
        )
        return True

    def _list_named(self, write: StepWrite, read: StubRead) -> bool:
        """List the columns the code of a DATA step not translated names.

        Args:
            write: The write of the step's table, filled in.
            read: The Stub, at its place in the program.

        Returns:
            True when they are all the table has.
        """
        # each sibling table has lists of its own
        if not write.makes_all or read.stub.siblings:
            return False
        resolver = self._job.resolver
        block = _strip_comments(read.filled)
        names, every = named_variables(block, resolver)
        for name in names:
            column = new_column(write.table_id, name)
            self._assembly.add_column(column)
            write.made.add(column.id)
        if every:
            out = read.stub.output
            resolver.note_columns(
                (out.library.upper(), out.name.upper()), names
            )
        return every

    def _list_summary(self, write: StepWrite, read: StubRead) -> bool:
        """List columns of a PROC MEANS or SUMMARY table that OUTPUT names.

        `_TYPE_` and `_FREQ_` read nothing.

        Args:
            write: The write of the step's table, filled in.
            read: The Stub, at its place in the program.

        Returns:
            True when OUTPUT names columns.
        """
        block = _strip_comments(read.filled)
        if not re.match(r"\s*proc\s+(means|summary)\b", block, re.I):
            return False
        names = sorted(summary_names(block) or ())
        for name in names:
            column = new_column(write.table_id, name)
            self._assembly.add_column(column)
            if name in ("_TYPE_", "_FREQ_"):
                write.made.add(column.id)
        if names:
            out = read.stub.output
            self._job.resolver.note_columns(
                (out.library.upper(), out.name.upper()), names
            )
        return bool(names)

    def _listed(self, table_id: str) -> set[str]:
        """The names of the columns listed for a table.

        Args:
            table_id: The table.

        Returns:
            The names in lower case.
        """
        return {
            c.name.lower()
            for c in self._assembly.columns.values()
            if c.table_id == table_id
        }

    def _lists_all(self, table_id: str, block: str) -> bool:
        """Whether every column the step keeps is listed for the table.

        Args:
            table_id: The table the step writes.
            block: The step's text.

        Returns:
            True when the step keeps columns and all are listed.
        """
        kept = kept_names(_strip_comments(block))
        return bool(kept) and set(kept) <= self._listed(table_id)

    def _list_report(self, read: StubRead) -> bool:
        """List and trace procedure tables whose columns the step states.

        These are the tables a procedure reports to. The others keep their Gap.

        Args:
            read: The Stub, at its place in the program.

        Returns:
            True when the procedure reports to a table of the Stub.
        """
        job = self._job
        text = read.filled
        if re.match(r"\s*ods\s+output\b", read.stub.statements[0].text, re.I):
            text += _step_after(self._code, read.span.end)
        reports = read_reports(
            job.resolver.resolve(text)[0],
            self._code[: read.span.start],
            job.resolver.shape_of,
        )
        outputs = (read.stub.output, *read.stub.siblings)
        names = [(o.library.upper(), o.name.upper()) for o in outputs]
        if not reports.keys() & set(names):
            return False
        mint = job.resolver.mint.table
        # The tables the procedure writes itself, as in `output`.
        own: list[tuple[TableRef, StepWrite]] = []
        for out, name in zip(outputs, names):
            write = stub_write(
                replace(read, stub=replace(read.stub, output=out)),
                job.job_id,
                job.resolver,
                job.source and job.source.location,
            )
            job.trail.writes.append(write)
            if (report := reports.get(name)) is None:
                own.append((out, write))
                continue
            target = mint(name[0], (out.written or out.name).upper())
            sources, columns, lineage = hops(
                report, target, mint, job.job_id, read.step_name
            )
            for table in (*sources, target):
                self._assembly.add_table(table)
            for column in columns:
                self._assembly.keep_column(column)
            write.more = write.unlisted = report.more
            write.traced = {e.mart_column_id for e in lineage}
            listed = {new_column(target.id, c).id for c in report.columns}
            write.made = listed - write.traced
            job.resolver.note_columns(name, list(report.columns))
            if write.unlisted:
                own_read = replace(read, stub=replace(read.stub, output=out))
                self._closes_by_keep(write, own_read)
            job.edge_sink.extend(lineage)
            if job.source is not None and lineage:
                self._assembly.mint_statements(
                    [StatementDraft(read.span, lineage, {})], 0, job.source
                )
            self._assembly.mark_written([target.id])
        if own and re.match(r"\s*proc\s+(?:means|summary)\b", text, re.I):
            self._read_own(read, own)
        return True

    def _read_own(
        self, read: StubRead, own: list[tuple[TableRef, StepWrite]]
    ) -> None:
        """A PROC MEANS step's own `output` tables, read as they are.

        They are read without the `ods output` statements beside them.

        Args:
            read: The Stub, at its place in the program.
            own: Each such table with its write.
        """
        block = _ODS_STATEMENT.sub(" ", _strip_comments(read.filled))
        self._copy(read, block, True)
        for out, write in own:
            alone = replace(read, stub=replace(read.stub, output=out))
            write.traced = self._copied
            if self._closes(write, alone):
                write.unlisted = ""

    def _copy(self, read: StubRead, block: str, filled: bool) -> bool:
        """Trace the step, or else keep the plain copies its readers draw.

        Note what they say of the step's columns.

        Args:
            read: The Stub, at its place in the program.
            block: The step's text, without comments.
            filled: Whether `block` has the macro variables filled in.

        Returns:
            True when `_trace` followed the step.
        """
        job = self._job
        is_data = _is_data_step(block)
        if is_data and self._trace(read, block):
            return True
        step = StepRef(job.job_id, position=read.position or 0)
        for extractor in self._extractors:
            if not extractor.can_extract(block):
                continue
            result = read_or_flag(
                extractor, block, job.resolver, step, read.step_name
            )
            for t in result.tables:
                self._assembly.add_table(t)
            for c in result.columns:
                self._assembly.keep_column(c)
            if result.complete:
                self._complete.add(_step_key(read))
            if result.shaped:
                self._shaped.add(_step_key(read))
            self._unsure.update(result.unsure)
            modifies = is_data and modify_master(block, job.resolver)
            copies = [
                e
                for e in result.lineage
                # MODIFY has no SQL form; its hops are read as DI's are
                if (modifies or self._is_copy(e, block, bool(is_data)))
                and not self._assembly.touches_scd2_scratch(e, job.resolver)
                and e.mart_column_id not in result.doubted
            ]
            self._assembly.mark_written(t.id for t in result.outputs)
            mark_multi_source(copies, result.flags)
            for e in copies:
                e.step_type = step_type_at(e.step_name, e.step_type)
            for draft in result.statements:
                draft.edges = [e for e in draft.edges if e in copies]
            drafts = [d for d in result.statements if d.edges]
            if filled:  # its offsets are not the source's
                drafts = [replace(d, span=read.span) for d in drafts]
            if job.source is not None:
                self._assembly.mint_statements(
                    drafts, 0 if filled else read.span.start, job.source
                )
            job.edge_sink.extend(copies)
            self._copied |= {e.mart_column_id for e in copies}
            if job.flag_sink is not None:
                job.flag_sink.extend(
                    Flag(
                        ref_id=column_ref(e.mart_column_id),
                        reason=FlagReason.HAND_WRITTEN_CODE,
                        context=(
                            "a plain copy in code that could not be "
                            f"translated ({read.stub.reason})"
                        ),
                        snippet="",
                    )
                    for e in copies
                )
        return False

    def _trace(self, read: StubRead, block: str) -> bool:
        """What an unread DATA step still says for sure, from `stub_trace`.

        Every hop is flagged.

        Args:
            read: The Stub, at its place in the program.
            block: The step's text.

        Returns:
            False when the step has a statement the trace does not follow.
        """
        job = self._job
        fields, path, made = None, "", set()
        if file_read := calculating_read(block):
            path, resolved = job.resolver.resolve(file_read[0])
            if not resolved:
                return False
            fields, made = file_read[1:]

        def known(key: tuple[str, str]) -> list[str] | None:
            """The columns of an input of the step.

            Args:
                key: Libref and name of the input, or `FILE`.

            Returns:
                The names in the order SAS lists them; None if not known.
            """
            if key == FILE:
                return fields
            return job.resolver.shape_of(key)

        traces = [
            (out, trace_data_step(block, (out.library, out.name), known))
            for out in (read.stub.output, *read.stub.siblings)
        ]
        # with no value made from a field, the file reader says it all
        if any(
            trace is None or made and not any(map(trace.columns.get, made))
            for _, trace in traces
        ):
            return False
        for out, trace in traces:
            assert trace is not None  # checked above
            stub = replace(read.stub, output=out)
            self._draw_trace(replace(read, stub=stub), trace, path, known)
        return True

    def _draw_trace(
        self,
        read: StubRead,
        trace: Trace,
        path: str,
        known: Callable[[tuple[str, str]], list[str] | None],
    ) -> None:
        """The hops, flags and write of one table a traced step writes.

        Args:
            read: The Stub, with that table as its output.
            trace: The trace of the step for that table.
            path: The path of the file the step reads; empty for none.
            known: The columns of an input of the step.
        """
        job = self._job
        out = read.stub.output
        mint = job.resolver.mint.table
        target = mint(out.library.upper(), (out.written or out.name).upper())
        self._assembly.add_table(target)
        job.trail.placed |= placed_names(
            target.id,
            [
                (mint(lib.upper(), name.upper()).id, known((lib, name)))
                for lib, name in trace.inputs
            ],
            {c for found in trace.columns.values() for _, c in found},
        )
        edges: list[LineageChain] = []
        flags: list[Flag] = []
        write = stub_write(
            read, job.job_id, job.resolver, job.source and job.source.location
        )
        if trace.whole:
            write.more = write.unlisted = ""
            job.resolver.note_columns(
                (target.libref, target.name), list(trace.columns)
            )
        else:
            forget_columns(job.resolver, (target.libref, target.name))
        job.trail.writes.append(write)
        why = (
            "traced in a step that could not be translated "
            f"({read.stub.reason})"
        )
        for name, origins in trace.columns.items():
            out_col = new_column(target.id, name)
            self._assembly.keep_column(out_col)
            for (library, table), column in sorted(origins):
                src_table = (
                    job.resolver.mint.file(path)
                    if (library, table) == FILE
                    else mint(library.upper(), table.upper())
                )
                self._assembly.add_table(src_table)
                src_col = new_column(src_table.id, column)
                self._assembly.keep_column(src_col)
                edges.append(
                    LineageChain(
                        id=make_hop_id(job.job_id, out_col.id, src_col.id),
                        mart_column_id=out_col.id,
                        source_column_id=src_col.id,
                        chain_order=1,
                        job_id=job.job_id,
                        step_name=read.step_name,
                        step_type=step_type_at(read.step_name, StepType.DATA),
                        transformation_logic=column,
                        evidence=Evidence.PARSED_SQL,
                        how=Taking.UNTOLD,
                    )
                )
            if origins:
                flags.append(_flag_column(out_col.id, why))
            doubts = sorted(trace.loose.get(name, ()))
            if not origins and not doubts:
                write.made.add(out_col.id)
            for doubt in doubts:
                if doubt == MANY_TABLES:
                    reason = FlagReason.MULTI_SOURCE
                    write.lose(
                        out_col.id,
                        "the column may come from more than one input table",
                    )
                else:
                    reason = FlagReason.HAND_WRITTEN_CODE
                    write.lose(out_col.id, doubt)
                    if doubt == CARRIED:
                        # though the step's text shows it being written
                        write.broken[out_col.id] = doubt
                flags.append(
                    Flag(
                        ref_id=column_ref(out_col.id),
                        reason=reason,
                        context=doubt,
                        snippet="",
                    )
                )
        if not trace.whole:
            flags.append(
                Flag(
                    ref_id=step_ref(
                        StepRef(job.job_id, position=read.position or 0)
                    ),
                    reason=FlagReason.HAND_WRITTEN_CODE,
                    context=(
                        f"{out.label}: only columns the step names are "
                        "traced; the others of its inputs pass through "
                        "untraced"
                    ),
                    snippet="",
                )
            )
        self._assembly.mark_written([target.id])
        write.traced = {e.mart_column_id for e in edges}
        write.lost = {
            c: v for c, v in write.lost.items() if c not in write.traced
        }
        mark_multi_source(edges, flags)
        job.edge_sink.extend(edges)
        if job.source is not None and edges:
            self._assembly.mint_statements(
                [StatementDraft(read.span, edges, {})], 0, job.source
            )
        if job.flag_sink is not None:
            job.flag_sink.extend(flags)

    def _is_copy(self, edge: LineageChain, block: str, is_data: bool) -> bool:
        """A column taken under its own name, never assigned in DATA steps.

        A later assignment could have replaced what the extractor saw.

        Args:
            edge: A hop an extractor drew.
            block: The step's text.
            is_data: Whether the step is a DATA step.

        Returns:
            True for a plain copy.
        """
        columns = self._assembly.columns
        source = columns[edge.source_column_id].name.lower()
        if edge.transformation_logic.strip().lower() != source:
            return False
        if not is_data:
            return True
        target = columns[edge.mart_column_id].name.lower()
        return target == source and not re.search(
            rf"\b{re.escape(target)}\s*[+=]", block, re.IGNORECASE
        )


def _flag_column(column_id: str, context: str) -> Flag:
    """A Flag that a column comes from code not translated.

    Args:
        column_id: The column.
        context: What the Flag says.

    Returns:
        The Flag.
    """
    return Flag(
        ref_id=column_ref(column_id),
        reason=FlagReason.HAND_WRITTEN_CODE,
        context=context,
        snippet="",
    )


def _step_key(read: StubRead) -> int:
    """The step a Stub was read from, shared by the tables one step writes.

    Two steps never share it, though they may share their lines.

    Args:
        read: The Stub.

    Returns:
        A key of its step.
    """
    return id(read.stub.statements)


def _without_literals(text: str) -> str:
    """`text` without what SAS does not resolve: the single-quoted.

    Args:
        text: SAS code.

    Returns:
        The text with each single-quoted string taken out.
    """
    return re.sub(r"'[^']*'", "", text)


def _is_data_step(block: str) -> bool:
    """Whether a step is a DATA step.

    Args:
        block: The step's text.

    Returns:
        True when it opens with `data`.
    """
    return bool(re.match(r"\s*data\b", block, re.IGNORECASE))


def _has_macro_code(text: str) -> bool:
    """Whether macro code is left where SAS would work it out.

    Args:
        text: SAS code.

    Returns:
        True when macro code is left, or nothing but literals.
    """
    bare = _without_literals(text)
    return not bare or bool(patterns.MACRO_CODE.search(bare))


def _unknown_variables(filled: str) -> str:
    """The macro variables the macro reader could not fill, as written.

    Args:
        filled: A step's text as the macro reader ran it.

    Returns:
        The names, comma separated; empty for none.
    """
    bare = _without_literals(filled)
    found = (m.group(1) for m in patterns.MACRO_VAR_REF.finditer(bare))
    return ", ".join(dict.fromkeys(f"&{n.lower()}" for n in found))


def _step_after(code: str, end: int) -> str:
    """The PROC step an outside `ods output` statement is for.

    That is the next step of the program, unless the request is cancelled
    before it.

    Args:
        code: The program.
        end: Where the statement's block ends in `code`.

    Returns:
        The text of that step, or an empty string.
    """
    for block in _split_into_blocks(code[end:]):
        if block.name.startswith("globals_"):
            if ODS_CANCEL.search(_strip_comments(block.text)):
                return ""
            continue
        return block.text if re.match(r"\s*proc\b", block.text, re.I) else ""
    return ""
