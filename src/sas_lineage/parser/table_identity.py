"""Table identity: libref scope and the single place table ids are minted.

Local tables keep `table_id(libref, name)`. A table behind a remote libref
hashes its physical identity instead, `server.remote_libref` (the remote
libref after `slibref=` alias resolution, ADR 0001), so one `libref.name`
on two servers gets two ids. Ids are minted here once, at extraction, and
never re-keyed: column ids and typed Flag refs embed them.

Lookup order for a libref: the job's own LIBNAME, then any job's LIBNAME
(estate-wide), then metadata library rows.
"""

from __future__ import annotations

import posixpath
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import combinations

from sas_lineage.flag_refs import table_ref
from sas_lineage.ids import table_id
from sas_lineage.models import (
    Flag,
    FlagReason,
    Layer,
    LibrefAlias,
    Table,
)
from sas_lineage.secrets import blank
from sas_lineage.temporary import is_temporary


@dataclass(frozen=True)
class Library:
    """A libref definition (not a dataset)."""

    libref: str
    engine: str = "BASE"
    path: str = ""
    layer: Layer = Layer.RAW
    is_remote: bool = False
    server: str | None = None
    remote_libref: str | None = None
    # (dbms, location options, schema) of a database library.
    database: tuple[str, frozenset, str] | None = None
    temporary: bool = False

    @property
    def path_resolved(self) -> str:
        """The table's path, normalised unless it is remote.

        Returns:
            The normalised local path, or the raw path for a remote table.
        """
        if self.path and not self.is_remote:
            return posixpath.normpath(self.path)
        return self.path

    @property
    def physical_libref(self) -> str:
        """The libref as the physical server reaches it.

        Returns:
            SERVER.REMOTE_LIBREF in upper case for a remote libref, else the
            libref.
        """
        if self.is_remote and self.server and self.remote_libref:
            return f"{self.server}.{self.remote_libref}".upper()
        return self.libref


@dataclass(frozen=True)
class LibrefConflict:
    """A libref that two jobs bind to different libraries.

    Holds the libref, the job that first assigned it, and the job that clashed
    with it.
    """

    libref: str
    first_job_id: str
    other_job_id: str


class MetaIdLedger:
    """Metadata object ids are attributes; a name and an id pair once.

    One table with two object ids, or one object id on two tables, is a
    `meta_id_conflict` Flag on the table seen second. The first id wins.
    """

    def __init__(self) -> None:
        """Starts with empty id maps and no flags.

        Nothing is recorded until metadata object IDs are noted.
        """
        self._id_of: dict[str, str] = {}
        self._table_of: dict[str, str] = {}
        self._seen: set[tuple[str, str]] = set()
        self.flags: list[Flag] = []

    def note(self, tid: str, meta_id: str | None) -> None:
        """Records a table's metadata object ID and flags clashes.

        A missing ID is ignored. A flag is raised when a table has two IDs, or
        when an ID names two tables.

        Args:
            tid: Id of the table the metadata object belongs to.
            meta_id: Metadata object ID read for the table. Empty or None is
                skipped.
        """
        if not meta_id:
            return
        known_id = self._id_of.setdefault(tid, meta_id)
        known_tid = self._table_of.setdefault(meta_id, tid)
        if known_id != meta_id:
            self._flag(
                tid, meta_id, f"table has object ids {known_id} and {meta_id}"
            )
        if known_tid != tid:
            self._flag(tid, meta_id, f"object id {meta_id} names two tables")

    def _flag(self, tid: str, meta_id: str, context: str) -> None:
        """Adds a META_ID_CONFLICT flag once per table and ID.

        A repeat report for the same table and ID is dropped.

        Args:
            tid: Id of the table the conflict concerns.
            meta_id: Metadata object ID in the conflict.
            context: Text saying what clashed.
        """
        if (tid, meta_id) in self._seen:
            return
        self._seen.add((tid, meta_id))
        self.flags.append(
            Flag(
                ref_id=table_ref(tid),
                reason=FlagReason.META_ID_CONFLICT,
                context=context,
                snippet="",
            )
        )


def find_libref_aliases(
    tables: Iterable[Table],
) -> tuple[list[LibrefAlias], list[Flag]]:
    """Finds datasets reached under two librefs on one path.

    Groups local BASE tables by name and resolved path. Each pair in a group is
    an alias, and each table in a pair gets a flag saying it is not merged.

    Args:
        tables: The tables to compare. Remote and non-BASE tables are skipped.

    Returns:
        The alias pairs, and the flags for the tables in them.
    """
    groups: dict[tuple[str, str], list[str]] = {}
    for t in tables:
        if t.path_resolved and not t.is_remote and t.engine == "BASE":
            groups.setdefault((t.name, t.path_resolved), []).append(t.id)
    aliases: list[LibrefAlias] = []
    flags: list[Flag] = []
    for (_, path), ids in sorted(groups.items()):
        for a, b in combinations(sorted(ids), 2):
            aliases.append(LibrefAlias(a, b, path))
            for side, other in ((a, b), (b, a)):
                flags.append(
                    Flag(
                        ref_id=table_ref(side),
                        reason=FlagReason.LIBREF_ALIAS,
                        context=f"same path as {other}; not merged",
                        snippet="",
                    )
                )
    return aliases, flags


@dataclass
class LibrefScope:
    """Every libref definition the run knows, by source."""

    _per_job: dict[str, dict[str, Library]] = field(default_factory=dict)
    _estate: dict[str, tuple[str, Library]] = field(default_factory=dict)
    _metadata: dict[str, Library] = field(default_factory=dict)
    conflicts: list[LibrefConflict] = field(default_factory=list)
    meta_ids: MetaIdLedger = field(default_factory=MetaIdLedger)
    unresolved: dict[str, str] = field(default_factory=dict)
    # Per job, the librefs that are WORK under another name.
    work_librefs: dict[str, set[str]] = field(default_factory=dict)

    def real(self, libref: str, job_id: str) -> str:
        """Returns WORK for a libref the job maps to WORK.

        Args:
            libref: Libref as written in the code.
            job_id: Job whose WORK librefs decide the result.

        Returns:
            WORK if the job maps the libref to WORK, otherwise the libref
            unchanged.
        """
        if libref.upper() in self.work_librefs.get(job_id, ()):
            return "WORK"
        return libref

    def add_job_library(self, job_id: str, lib: Library) -> None:
        """Records a job's LIBNAME and notes any estate-wide clash.

        A clash is the same libref bound to a different library by another job.
        Each clash is kept once.

        Args:
            job_id: Job whose LIBNAME this is.
            lib: The library the job's LIBNAME defines.
        """
        self._per_job.setdefault(job_id, {})[lib.libref] = lib
        first = self._estate.setdefault(lib.libref, (job_id, lib))
        first_job, first_lib = first
        if first_job != job_id and first_lib != lib:
            conflict = LibrefConflict(lib.libref, first_job, job_id)
            if conflict not in self.conflicts:
                self.conflicts.append(conflict)

    def job_libraries(self, job_id: str) -> dict[str, Library]:
        """Libraries one job's LIBNAMEs define, keyed by libref.

        Args:
            job_id: Job to look up.

        Returns:
            Map from libref to library. Empty for an unknown job.
        """
        return self._per_job.get(job_id, {})

    def add_metadata_library(self, lib: Library) -> None:
        """Records a metadata library, keeping the first per libref.

        Args:
            lib: The library read from metadata.
        """
        self._metadata.setdefault(lib.libref, lib)

    def lookup(self, libref: str, job_id: str) -> Library | None:
        """Finds the library a libref means for one job.

        The job's own LIBNAME wins, then the estate's first definition, then
        metadata.

        Args:
            libref: Libref in any case.
            job_id: Job the lookup is for.

        Returns:
            The library, or None if none is known.
        """
        libref = libref.upper()
        own = self._per_job.get(job_id, {}).get(libref)
        if own:
            return own
        if libref in self._estate:
            return self._estate[libref][1]
        return self._metadata.get(libref)

    def mint_for(self, job_id: str) -> TableMint:
        """Creates a table minter bound to one job.

        Args:
            job_id: Job the minted tables belong to.

        Returns:
            A TableMint for this scope and job.
        """
        return TableMint(self, job_id)


class TableMint:
    """Mints Tables for one job, resolving librefs through the scope."""

    def __init__(
        self, scope: LibrefScope | None = None, job_id: str = ""
    ) -> None:
        """Binds the minter to a library scope and a job.

        The scope may be None, in which case no library is known.

        Args:
            scope: Library scope to resolve against, or None.
            job_id: Job the tables belong to. Empty if none.
        """
        self._scope = scope
        self._job_id = job_id

    def file(self, path: str) -> Table:
        """Table for a flat file read by INFILE.

        A password in the address is blanked first, so the id is not made from
        it.

        Args:
            path: Address of the file as read.

        Returns:
            A table with libref FILE, named by the resolved path.
        """
        path = blank(path)
        return Table(
            id=table_id("FILE", path),
            name=path,
            libref="FILE",
            engine="FILE",
            path=path,
            layer=Layer.RAW,
            is_remote=False,
        )

    def database_of(self, libref: str) -> tuple | None:
        """The database this job's own LIBNAME gives a libref.

        Args:
            libref: Libref to look up, in any case.

        Returns:
            The database of that LIBNAME, or None if the job does not assign
            it.
        """
        lib = self._job_libraries().get(libref.upper())
        return lib.database if lib else None

    def database_librefs(self, database: tuple) -> list[str]:
        """This job's librefs that point at one database schema.

        Args:
            database: Database identity to match.

        Returns:
            List of this job's librefs whose database equals the given one.
        """
        return [
            lib.libref
            for lib in self._job_libraries().values()
            if lib.database == database
        ]

    def _job_libraries(self) -> dict[str, Library]:
        """This job's own LIBNAMEs, or none without a scope.

        Returns:
            Map from libref to library. Empty if there is no scope.
        """
        if not self._scope:
            return {}
        return self._scope.job_libraries(self._job_id)

    def assigns(self, libref: str) -> bool:
        """Whether this job's own LIBNAME defines a libref.

        Args:
            libref: Libref to check, in any case.

        Returns:
            True if the job's own LIBNAME defines it, otherwise False.
        """
        return libref.upper() in self._job_libraries()

    def id_of(self, libref: str, name: str) -> str:
        """The id `table` would mint, recording nothing.

        Args:
            libref: Libref as written in the code.
            name: Table name.

        Returns:
            The table id the minter would make, without recording it.
        """
        libref = self.real(libref)
        lib = self._scope.lookup(libref, self._job_id) if self._scope else None
        return table_id(
            lib.physical_libref if lib else libref,
            name,
            self._job_id,
            bool(lib and lib.temporary),
        )

    def table(
        self, libref: str, name: str, meta_id: str | None = None
    ) -> Table:
        """Makes a table with its metadata object ID recorded.

        Args:
            libref: Libref the table is read or written through, as written in
                the code.
            name: Name of the table within the libref.
            meta_id: Metadata object ID of the table, if the metadata gives
                one.

        Returns:
            The table, with its metadata object ID noted in the scope when one
            is set.
        """
        tbl = self._mint(libref, name)
        tbl.meta_id = meta_id
        if self._scope:
            self._scope.meta_ids.note(tbl.id, meta_id)
        return tbl

    def real(self, libref: str) -> str:
        """Resolves a libref to its physical libref.

        Args:
            libref: Libref as written in the job's code.

        Returns:
            The physical libref the name resolves to, or the input libref when
            there is no scope.
        """
        if not self._scope:
            return libref
        return self._scope.real(libref, self._job_id)

    def _mint(self, libref: str, name: str) -> Table:
        """Builds a Table for a libref and name.

        The library is looked up in the scope for this job. When it is unknown,
        the table is treated as a raw BASE table, and the library is noted as
        unresolved unless it is temporary.

        Args:
            libref: Libref as written in the code, resolved to its real name
                first.
            name: Name of the table within the libref.

        Returns:
            The table, with its ID, engine, path and layer set from the library
            when known.
        """
        libref = self.real(libref)
        lib = self._scope.lookup(libref, self._job_id) if self._scope else None
        if lib is None:
            tid = table_id(libref, name, self._job_id)
            if self._scope and not is_temporary(libref):
                self._scope.unresolved.setdefault(tid, libref.upper())
            return Table(
                id=tid,
                name=name,
                libref=libref,
                engine="BASE",
                path="",
                layer=Layer.RAW,
                is_remote=False,
            )
        physical = lib.physical_libref
        return Table(
            id=table_id(physical, name, self._job_id, lib.temporary),
            is_intermediate=lib.temporary,
            name=name,
            libref=physical,
            engine=lib.engine,
            path=lib.path,
            layer=lib.layer,
            is_remote=lib.is_remote,
            path_resolved=lib.path_resolved,
        )


def table_named(ref: str, mint: TableMint) -> str | None:
    """The id of a table as a statement writes it.

    Args:
        ref: The name as written, with or without a libref.
        mint: The job's table mint.

    Returns:
        The id; None where a macro variable is left in the name.
    """
    if "&" in ref:
        return None
    library, _, name = ref.rpartition(".")
    return mint.id_of((library or "work").upper(), name.upper())
