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

_WORK = "WORK"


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

    @property
    def path_resolved(self) -> str:
        if self.path and not self.is_remote:
            return posixpath.normpath(self.path)
        return self.path

    @property
    def physical_libref(self) -> str:
        if self.is_remote and self.server and self.remote_libref:
            return f"{self.server}.{self.remote_libref}".upper()
        return self.libref


@dataclass(frozen=True)
class LibrefConflict:
    libref: str
    first_job_id: str
    other_job_id: str


class MetaIdLedger:
    """Metadata object ids are attributes; a name and an id pair once.

    One table with two object ids, or one object id on two tables, is a
    `meta_id_conflict` Flag on the table seen second. The first id wins.
    """

    def __init__(self) -> None:
        self._id_of: dict[str, str] = {}
        self._table_of: dict[str, str] = {}
        self._seen: set[tuple[str, str]] = set()
        self.flags: list[Flag] = []

    def note(self, tid: str, meta_id: str | None) -> None:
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
    """Same dataset name on one local path under different librefs."""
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

    def add_job_library(self, job_id: str, lib: Library) -> None:
        self._per_job.setdefault(job_id, {})[lib.libref] = lib
        first = self._estate.setdefault(lib.libref, (job_id, lib))
        first_job, first_lib = first
        if first_job != job_id and first_lib != lib:
            conflict = LibrefConflict(lib.libref, first_job, job_id)
            if conflict not in self.conflicts:
                self.conflicts.append(conflict)

    def add_metadata_library(self, lib: Library) -> None:
        self._metadata.setdefault(lib.libref, lib)

    def lookup(self, libref: str, job_id: str) -> Library | None:
        libref = libref.upper()
        own = self._per_job.get(job_id, {}).get(libref)
        if own:
            return own
        if libref in self._estate:
            return self._estate[libref][1]
        return self._metadata.get(libref)

    def mint_for(self, job_id: str) -> TableMint:
        return TableMint(self, job_id)


class TableMint:
    """Mints Tables for one job, resolving librefs through the scope."""

    def __init__(
        self, scope: LibrefScope | None = None, job_id: str = ""
    ) -> None:
        self._scope = scope
        self._job_id = job_id

    def file(self, path: str) -> Table:
        """A flat file read by INFILE: libref FILE, name = resolved path."""
        return Table(
            id=table_id("FILE", path),
            name=path,
            libref="FILE",
            engine="FILE",
            path=path,
            layer=Layer.RAW,
            is_remote=False,
        )

    def table(
        self, libref: str, name: str, meta_id: str | None = None
    ) -> Table:
        tbl = self._mint(libref, name)
        tbl.meta_id = meta_id
        if self._scope:
            self._scope.meta_ids.note(tbl.id, meta_id)
        return tbl

    def _mint(self, libref: str, name: str) -> Table:
        lib = self._scope.lookup(libref, self._job_id) if self._scope else None
        if lib is None:
            tid = table_id(libref, name, self._job_id)
            if self._scope and libref.upper() != _WORK:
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
            id=table_id(physical, name, self._job_id),
            name=name,
            libref=physical,
            engine=lib.engine,
            path=lib.path,
            layer=lib.layer,
            is_remote=lib.is_remote,
            path_resolved=lib.path_resolved,
        )
