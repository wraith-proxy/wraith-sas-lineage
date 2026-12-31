"""The Provenance under construction: its stores and their add rules.

The tables, columns, Statements, hops, table lineage, written tables and
Flags of a parse are added to and taken from through an Assembly. The
builder still sets `is_exported` on rows it gets back.
"""

from collections import ChainMap
from collections.abc import (
    Collection,
    Iterable,
    Iterator,
    Mapping,
    MutableMapping,
    Sequence,
    Set,
)
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import NamedTuple, cast

from sas_lineage.flag_refs import column_ref
from sas_lineage.ids import statement_id
from sas_lineage.ids import table_id as make_table_id
from sas_lineage.models import (
    Column,
    Flag,
    Layer,
    LineageChain,
    Statement,
    StatementDraft,
    StatementLocation,
    Table,
    TableLineage,
)
from sas_lineage.parser import macro_text
from sas_lineage.parser.as_written import Edits, place_before
from sas_lineage.parser.blocks import _strip_comments
from sas_lineage.parser.column_types import Source, keep, saw
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.metadata_steps import MetaTable
from sas_lineage.parser.sql_tokeniser import blank_comments
from sas_lineage.parser.stored_attributes import Stored
from sas_lineage.parser.table_identity import LibrefScope
from sas_lineage.secrets import BLANK, KnownPasswords, secret_name
from sas_lineage.temporary import TEMPORARY_LIBRARIES

# A temporary library is session scratch; code names a flat file by path,
# an inventory by object name. Neither is flagged or diffed.
NOT_COMPARED = TEMPORARY_LIBRARIES | {"FILE"}


@dataclass
class ProgramText:
    """Text a Statement is cut from: the job's code or the code its log shows.

    Either is kept with its path, relative to the code dir or the log dir.
    A log also keeps the log line of each line of its code.

    Attributes:
        code: The text the Statements are cut from.
        path: The path of the code file or the log, relative to its dir.
        passwords: The passwords to blank in what is cut.
        log_lines: The log line of each line of `code`; None for a file.
        macros: The job's macro values, to list beside each Statement.
        written: The text as written, where `edits` made `code` from it.
        edits: What put table names into `written`, in the order applied.
    """

    code: str
    path: str
    passwords: KnownPasswords
    log_lines: list[int] | None = None
    macros: LogResolver | None = None
    written: str = ""
    edits: tuple[Edits, ...] = ()

    def text(self, start: int, end: int) -> str:
        """`code[start:end]` as it was written.

        Places are mapped back through each set of edits, so the slice comes
        from the text the job was written with, not from the code readers see.

        Args:
            start: Where the slice starts in `code`.
            end: Where the slice ends in `code`.

        Returns:
            The same stretch of the text as written.
        """
        if not self.edits:
            return self.code[start:end]
        for edits in reversed(self.edits):
            start, end = (place_before(at, edits) for at in (start, end))
        return self.written[start:end]

    def location(self, start: int, end: int) -> StatementLocation:
        """Where `code[start:end]` sits, in file or log line numbers.

        A log's text is placed by the log line that each of its lines came
        from.

        Args:
            start: Where the slice starts in `code`.
            end: Where the slice ends in `code`.

        Returns:
            The file or log location of the slice.
        """
        # A block may open with the blank end of the line before its step.
        shown = blank_comments(self.code[start:end])
        start += len(shown) - len(shown.lstrip())
        first = self.code.count("\n", 0, start)
        last = self.code.count("\n", 0, end - 1)
        if self.log_lines is None:
            return StatementLocation("file", first + 1, last + 1, self.path)
        return StatementLocation(
            "log", self.log_lines[first], self.log_lines[last], self.path
        )


def alias_rows(aliases: dict[str, str]) -> list[dict]:
    """The Query alias rows of a Statement, none resolved yet.

    Each alias keeps the table it names. Resolving it to the real tables
    comes later, once the Statement's tables are known.

    Args:
        aliases: Table id per alias.

    Returns:
        One row per alias, in the given order.
    """
    return [
        {"alias": alias, "table_id": table_id, "resolves_to": []}
        for alias, table_id in aliases.items()
    ]


def _macro_values(source: ProgramText, start: int, end: int) -> list[dict]:
    """The value of each macro variable in `code[start:end]`, at its place.

    The resolver is first moved to the Statement's place, so that each
    macro reads the value it has there. Secrets are blanked.

    Args:
        source: The text the Statement is cut from.
        start: Where the Statement starts in `source.code`.
        end: Where the Statement ends in `source.code`.

    Returns:
        The values used, with secrets blanked.
    """
    resolver = source.macros
    if resolver is None or "&" not in source.code[start:end]:
        return []
    clean = _strip_comments(source.code)
    resolver.enter(clean[:start], clean[start:end])
    passwords = source.passwords
    return macro_text.used_values(
        clean[start:end],
        resolver.value_here,
        lambda name, value: (
            BLANK if secret_name(name) else passwords.blank_value(value)
        ),
    )


class Mark(NamedTuple):
    """The hops and the number of Flags at one point of a parse."""

    hops: list[LineageChain]
    flag_count: int


class Earlier(NamedTuple):
    """What a job sees of what was read before it. None of it can mint.

    Attributes:
        tables: The tables by id.
        columns: The columns by id.
        statements: The Statements by id.
    """

    tables: Mapping[str, Table]
    columns: Mapping[str, Column]
    statements: Mapping[str, Statement]


def _copy[T: (Table, Column, Statement)](row: T) -> T:
    """A copy of a row that may be changed without changing the row.

    Rows of earlier jobs are shared and never written to, so a change is
    made on a copy.

    Args:
        row: The table, column or Statement.

    Returns:
        The copy, with its own of what the add rules change in place.
    """
    if isinstance(row, Column):
        return replace(
            row, seen={fact: dict(jobs) for fact, jobs in row.seen.items()}
        )
    if isinstance(row, Statement):
        return replace(row, writes=list(row.writes))
    return replace(row)


class _Layered[Row: (Table, Column, Statement)](MutableMapping[str, Row]):
    """Rows of one job laid over earlier rows, which are never written to.

    Iterates as one dict would that had taken the same adds and pops.
    """

    def __init__(self, below: Mapping[str, Row]) -> None:
        """Start with no rows of its own.

        Args:
            below: The earlier rows by id.
        """
        self._below = below
        self._own: dict[str, Row] = {}
        self._gone: set[str] = set()

    def __getitem__(self, key: str) -> Row:
        """The row under an id, the job's own first.

        Args:
            key: The id.

        Returns:
            The row.

        Raises:
            KeyError: No row stands under the id.
        """
        if key in self._own:
            return self._own[key]
        if key in self._gone:
            raise KeyError(key)
        return self._below[key]

    def __setitem__(self, key: str, row: Row) -> None:
        """Put a row under an id, in this layer.

        Args:
            key: The id.
            row: The row.
        """
        self._own[key] = row

    def __delitem__(self, key: str) -> None:
        """Take out the row under an id.

        Args:
            key: The id.

        Raises:
            KeyError: No row stands under the id.
        """
        if key not in self:
            raise KeyError(key)
        self._own.pop(key, None)
        if key in self._below:
            self._gone.add(key)

    def __contains__(self, key: object) -> bool:
        """Whether a row stands under an id.

        Args:
            key: The id.

        Returns:
            True when one does.
        """
        if key in self._own:
            return True
        return key not in self._gone and key in self._below

    def __iter__(self) -> Iterator[str]:
        """The ids: the earlier ones in their order, then those added.

        Yields:
            Each id.
        """
        yield from (k for k in self._below if k not in self._gone)
        yield from (
            k for k in self._own if k in self._gone or k not in self._below
        )

    def __len__(self) -> int:
        """The number of rows.

        Returns:
            The count.
        """
        added = sum(
            1 for k in self._own if k in self._gone or k not in self._below
        )
        return len(self._below) - len(self._gone) + added

    def own(self, key: str) -> Row:
        """The row under an id, copied into this layer to be changed.

        Args:
            key: The id.

        Returns:
            The row of this layer.

        Raises:
            KeyError: No row stands under the id.
        """
        if key not in self._own:
            self._own[key] = _copy(self[key])
        return self._own[key]

    def merge_into(self, rows: MutableMapping[str, Row]) -> None:
        """Do to other rows what was done in this layer.

        Args:
            rows: The rows this layer was laid over.
        """
        for key in self._gone:
            rows.pop(key, None)
        rows.update(self._own)


class Assembly:
    """The stores of one parse, and the rules by which they grow."""

    def __init__(
        self, scope: LibrefScope, resolvers: Mapping[str, LogResolver]
    ) -> None:
        """Start with empty stores.

        Args:
            scope: Decides which Table a libref and a name stand for.
            resolvers: The log resolver of each job, filled by the caller.
        """
        self._scope = scope
        self._resolvers = resolvers
        self._tables: MutableMapping[str, Table] = {}
        self._columns: MutableMapping[str, Column] = {}
        self._statements: MutableMapping[str, Statement] = {}
        self._hops: list[LineageChain] = []
        self._table_lineage: list[TableLineage] = []
        self._written: set[str] = set()
        self._reads: dict[str, set[str]] = {}
        self._flags: list[Flag] = []

    @property
    def tables(self) -> Mapping[str, Table]:
        """Read-only view of the tables by id.

        Returns:
            The live view.
        """
        return MappingProxyType(self._tables)

    @property
    def columns(self) -> Mapping[str, Column]:
        """Read-only view of the columns by id.

        Returns:
            The live view.
        """
        return MappingProxyType(self._columns)

    @property
    def statements(self) -> Mapping[str, Statement]:
        """Read-only view of the Statements by id.

        Returns:
            The live view.
        """
        return MappingProxyType(self._statements)

    @property
    def hops(self) -> Sequence[LineageChain]:
        """The hops, not to be changed by the reader.

        Returns:
            The list in force; a later replacement makes a new one.
        """
        return self._hops

    @property
    def table_lineage(self) -> Sequence[TableLineage]:
        """The table lineage, not to be changed by the reader.

        Returns:
            The list in force.
        """
        return self._table_lineage

    @property
    def written(self) -> Set[str]:
        """Ids of the tables a step writes, not to be changed.

        Returns:
            The live set.
        """
        return self._written

    @property
    def flags(self) -> Sequence[Flag]:
        """The Flags, not to be changed by the reader.

        Returns:
            The list in force; a drop or rollback may make a new one.
        """
        return self._flags

    def earlier(self) -> Earlier:
        """What a job read from here on sees of what is held.

        Returns:
            Read-only views, which show later merges too.
        """
        return Earlier(self.tables, self.columns, self.statements)

    def merge(self, rows: "JobRows") -> None:
        """Take in what was added to and taken from one job's rows.

        The job saw what is held, so the first mint of an id has already
        won in its rows.

        Args:
            rows: Rows laid over `earlier()`, with no merge since.
        """
        rows._tables.merge_into(self._tables)
        rows._columns.merge_into(self._columns)
        rows._statements.merge_into(self._statements)
        self._written.update(rows.written)
        for ident, tables in rows._reads.items():
            self._reads.setdefault(ident, set()).update(tables)

    def _own[Row: (Table, Column, Statement)](
        self, rows: MutableMapping[str, Row], ident: str
    ) -> Row:
        """A held row that is about to be changed.

        Args:
            rows: The store it is in.
            ident: Its id.

        Returns:
            The row to change.
        """
        return rows[ident]

    def note_meta_id(self, table_id: str, meta_id: str | None) -> None:
        """Give a held table a metadata id where it has none.

        Args:
            table_id: Id of the table.
            meta_id: The metadata id.
        """
        if self._tables[table_id].meta_id is None:
            self._own(self._tables, table_id).meta_id = meta_id

    def overlaid(
        self, tables: Iterable[Table], columns: Iterable[Column]
    ) -> tuple[Mapping[str, Table], Mapping[str, Column]]:
        """Lays the finds of a step, not yet added, over what is held.

        Args:
            tables: Tables to see in front of the held ones.
            columns: Columns to see in front of the held ones.

        Returns:
            The tables and the columns by id. Reads only; nothing is added
            and nothing is copied from the stores.
        """
        return (
            ChainMap({t.id: t for t in tables}, self._tables),
            ChainMap({c.id: c for c in columns}, self._columns),
        )

    def add_table(self, table: Table) -> Table:
        """Add a table; the first of an id stays.

        Args:
            table: The table to add.

        Returns:
            The table that stands under the id.
        """
        return self._tables.setdefault(table.id, table)

    def add_column(self, column: Column) -> Column:
        """Add a column; the first of an id stays, and takes nothing.

        Args:
            column: The column to add.

        Returns:
            The column that stands under the id.
        """
        return self._columns.setdefault(column.id, column)

    def keep_column(self, column: Column) -> Column:
        """Add a column; the first stays and takes what this one saw.

        Args:
            column: The column to add.

        Returns:
            The column that stands under the id.
        """
        if column.id in self._columns:
            # `keep` changes the held column in place
            self._own(self._columns, column.id)
        return keep(self._columns, column)

    def state_stored(self, stored: dict[str, Stored], job_id: str) -> None:
        """What hand-written code states, on the columns already known.

        Args:
            stored: What the code states, by column id.
            job_id: The job whose code states it.
        """
        for ident, said in stored.items():
            if ident in self._columns:
                saw(
                    self._own(self._columns, ident),
                    Source.CODE_STATEMENT,
                    said.data_type,
                    format=said.format,
                    length=said.length,
                    label=said.label,
                    job=job_id,
                )

    def replace_column(self, column: Column) -> None:
        """Put a column in place of the one with its id.

        Args:
            column: The column that now stands under the id.
        """
        self._columns[column.id] = column

    def add_statement(self, statement: Statement) -> Statement:
        """Add a Statement; the first of an id stays.

        Args:
            statement: The Statement to add.

        Returns:
            The Statement that stands under the id.
        """
        return self._statements.setdefault(statement.id, statement)

    def reads_of(self, ident: str) -> Set[str]:
        """Ids of the tables a Statement reads, kept or not.

        Args:
            ident: Id of the Statement.

        Returns:
            The ids, empty where no reader told them.
        """
        return self._reads.get(ident, set())

    def mint_statements(
        self,
        drafts: list[StatementDraft],
        base: int,
        source: ProgramText,
        reads: Sequence[str] = (),
    ) -> None:
        """Mint each draft's Statement and link its hops to it.

        Draft spans are relative to `base`, where its block starts in the
        source text. The block holds blanked comments but keeps the
        original's offsets, so the Statement text is sliced from the
        untouched source; only its passwords are blanked, before the id is
        made.

        Args:
            drafts: The Statements a block asks for.
            base: Where the block starts in the source text.
            source: The text the Statements are cut from.
            reads: Ids of the tables the block reads, for a draft that
                does not tell its own.
        """
        for draft in drafts:
            start = base + draft.span.start
            end = base + draft.span.end
            text = source.passwords.blank(source.text(start, end))
            location = source.location(start, end)
            # A later run writes a new log, with the step on other lines:
            # a log Statement's id rests on its text alone.
            place = (
                (source.path, location.start_line)
                if location.kind == "file"
                else ("log", 0)
            )
            values = _macro_values(source, start, end)

            def mint(job_id: str) -> Statement:
                """Add this draft's Statement for one job.

                Args:
                    job_id: The job the Statement belongs to.

                Returns:
                    The Statement that stands under its id.
                """
                sid = statement_id(job_id, *place, text)
                self._reads.setdefault(sid, set()).update(
                    reads if draft.reads is None else draft.reads
                )
                return self.add_statement(
                    Statement(
                        id=sid,
                        job_id=job_id,
                        text=text,
                        location=location,
                        query_aliases=alias_rows(draft.query_aliases),
                        macro_values=values,
                    )
                )

            for edge in draft.edges:
                edge.statement_id = mint(edge.job_id).id
            if draft.writes:
                job_id, table_id = draft.writes
                minted = mint(job_id).id
                statement = self._own(self._statements, minted)
                # A Stub's copies, read later, know its Query aliases.
                statement.query_aliases = statement.query_aliases or (
                    alias_rows(draft.query_aliases)
                )
                if table_id not in statement.writes:
                    statement.writes.append(table_id)

    def table_row(
        self,
        libref: str,
        name: str,
        job_id: str,
        flag_unresolved: bool = False,
    ) -> Table:
        """The Table row for a metadata table, minted like any other.

        A libref the scope cannot resolve is the normal case for a
        metadata-only run, so it is not flagged as unresolved; an
        inventory row names the libref itself, so there it is.

        Args:
            libref: The libref as named.
            name: The table name.
            job_id: The job that names the table.
            flag_unresolved: Whether to record a libref left unresolved.

        Returns:
            The table that stands under the id.
        """
        if libref and self._scope.lookup(libref, job_id) is not None:
            table = self._scope.mint_for(job_id).table(libref, name)
        else:
            table = Table(
                id=make_table_id(libref, name, job_id),
                name=name,
                libref=libref,
                engine="BASE",
                path="",
                layer=Layer.RAW,
                is_remote=False,
            )
            if flag_unresolved and libref.upper() not in NOT_COMPARED:
                self._scope.unresolved.setdefault(table.id, libref.upper())
        return self.add_table(table)

    def file_row(self, meta: MetaTable, job_id: str) -> Table:
        """A flat file, named by its path as the job's log resolves it.

        Code names the file by its resolved path, metadata by an object
        name; keying both on the path keeps them one table.

        Args:
            meta: The file as metadata has it.
            job_id: The job that names the file.

        Returns:
            The table that stands for the file.
        """
        resolver = self._resolvers.get(job_id)
        path, resolved = (
            resolver.resolve(meta.file_name) if resolver else ("", False)
        )
        if not (resolved and path):
            return self.table_row("FILE", meta.name, job_id)
        table = self.add_table(self._scope.mint_for(job_id).file(path))
        table.meta_id = table.meta_id or meta.meta_id
        return table

    def add_hops(self, hops: Iterable[LineageChain]) -> None:
        """Add hops in the given order.

        Args:
            hops: The hops to add.
        """
        self._hops.extend(hops)

    def replace_hops(self, hops: list[LineageChain]) -> None:
        """Take a merged or reconciled list in place of the hops.

        Args:
            hops: Every hop that now stands.
        """
        self._hops = hops

    def touches_scd2_scratch(
        self, edge: LineageChain, resolver: LogResolver
    ) -> bool:
        """Whether a hop starts or ends in a scratch table of an SCD2 load.

        Args:
            edge: The hop; its columns and their tables are held.
            resolver: The log resolver of the hop's job.

        Returns:
            True when one of its two tables is such scratch.
        """
        for col_id in (edge.mart_column_id, edge.source_column_id):
            table = self._tables[self._columns[col_id].table_id]
            if resolver.is_scd2_scratch(table.libref, table.name):
                return True
        return False

    def add_table_lineage(self, edges: Iterable[TableLineage]) -> None:
        """Add table lineage in the given order.

        Args:
            edges: The table lineage to add.
        """
        self._table_lineage.extend(edges)

    def mark_written(self, table_ids: Iterable[str]) -> None:
        """Note that a step writes these tables.

        Args:
            table_ids: Ids of the tables written.
        """
        self._written.update(table_ids)

    def add_flag(self, flag: Flag) -> None:
        """Add one Flag, after those there.

        Args:
            flag: The Flag to add.
        """
        self._flags.append(flag)

    def add_flags(self, flags: Iterable[Flag]) -> None:
        """Add Flags in the given order.

        Args:
            flags: The Flags to add.
        """
        self._flags.extend(flags)

    def drop_columns(self, column_ids: Collection[str]) -> None:
        """Take out columns, with the hops into them and their Flags.

        Args:
            column_ids: Ids of the columns to take out.
        """
        self._hops = [
            h for h in self._hops if h.mart_column_id not in column_ids
        ]
        refs = {column_ref(c) for c in column_ids}
        self._flags = [f for f in self._flags if f.ref_id not in refs]
        self.discard(columns=column_ids)

    def discard(
        self,
        columns: Iterable[str] = (),
        tables: Iterable[str] = (),
        statements: Iterable[str] = (),
    ) -> None:
        """Take back rows that a reading added for its own use.

        A Statement that stays no longer names a table taken out.

        Args:
            columns: Ids of columns to take out; hops and Flags stay.
            tables: Ids of tables to take out.
            statements: Ids of Statements to take out.
        """
        for ident in columns:
            self._columns.pop(ident, None)
        gone = set(tables)
        for ident in gone:
            self._tables.pop(ident, None)
        for ident in statements:
            self._statements.pop(ident, None)
        if not gone:
            return
        for statement in self._statements.values():
            statement.query_aliases = [
                a for a in statement.query_aliases if a["table_id"] not in gone
            ]
            statement.writes = [t for t in statement.writes if t not in gone]

    def mark(self) -> Mark:
        """Remember the hops and Flags before the hops are stitched.

        Returns:
            What `rollback` needs.
        """
        return Mark(list(self._hops), len(self._flags))

    def rollback(self, mark: Mark, dropped: Collection[LineageChain]) -> None:
        """Go back to a mark, to stitch again.

        Args:
            mark: What `mark` returned.
            dropped: Hops of the mark that are not to come back.
        """
        self._hops = [h for h in mark.hops if h not in dropped]
        del self._flags[mark.flag_count :]


class JobRows(Assembly):
    """The rows one job yields, laid over those read before it.

    Reading sees both; only `Assembly.merge` changes the earlier ones.
    """

    _tables: _Layered[Table]
    _columns: _Layered[Column]
    _statements: _Layered[Statement]

    def __init__(
        self,
        scope: LibrefScope,
        resolvers: Mapping[str, LogResolver],
        earlier: Earlier,
    ) -> None:
        """Start with no rows of the job's own.

        Args:
            scope: Decides which Table a libref and a name stand for.
            resolvers: The log resolver of each job, filled by the caller.
            earlier: What the job sees of the jobs before it.
        """
        super().__init__(scope, resolvers)
        self._tables = _Layered(earlier.tables)
        self._columns = _Layered(earlier.columns)
        self._statements = _Layered(earlier.statements)

    def _own[Row: (Table, Column, Statement)](
        self, rows: MutableMapping[str, Row], ident: str
    ) -> Row:
        """The job's copy of a row that is about to be changed.

        Args:
            rows: The store it is in.
            ident: Its id.

        Returns:
            The row to change.
        """
        return cast("_Layered[Row]", rows).own(ident)
