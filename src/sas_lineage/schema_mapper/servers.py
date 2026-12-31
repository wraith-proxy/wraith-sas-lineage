"""Where each library lives: the `--servers` CSV file.

A row maps a libref to one ODCS `servers` entry, and the row with libref `*`
to the entry of every other library. No SAS source states any of this.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from sas_lineage.models import Kind

_COLUMNS = (
    "libref",
    "server",
    "type",
    "project",
    "dataset",
    "database",
    "schema",
)
_DEFAULT = "*"


@dataclass(frozen=True)
class _ServerType:
    """One supported ODCS server type."""

    # The columns of an entry of this type, after `server` and `type`
    fields: tuple[str, ...]
    # The one that the `*` row may leave blank, to mean the libref
    per_library: str
    # A column's `physicalType` by kind. SAS numbers are 8-byte floats.
    physical: dict[Kind, str]


_TYPES = {
    "bigquery": _ServerType(
        fields=("project", "dataset"),
        per_library="dataset",
        physical={
            Kind.TEXT: "STRING",
            Kind.NUMBER: "FLOAT64",
            Kind.DATE: "DATE",
            # A SAS datetime has no time zone, so never TIMESTAMP
            Kind.DATETIME: "DATETIME",
            Kind.TIME: "TIME",
        },
    ),
    "duckdb": _ServerType(
        fields=("database", "schema"),
        per_library="schema",
        physical={
            Kind.TEXT: "VARCHAR",
            Kind.NUMBER: "DOUBLE",
            Kind.DATE: "DATE",
            Kind.DATETIME: "TIMESTAMP",
            Kind.TIME: "TIME",
        },
    ),
}


class ServersError(ValueError):
    """Why the servers file cannot be used, in words for its writer."""


@dataclass(frozen=True)
class Server:
    """Where one library lives."""

    entry: dict[str, str]
    physical_types: dict[Kind, str]


@dataclass(frozen=True)
class Servers:
    """The rows of a servers file, by upper-cased libref."""

    rows: dict[str, dict[str, str]]

    def of(self, libref: str) -> Server | None:
        """Returns the server for a libref, or None if it has none.

        A library's own row takes precedence over the default row.

        Args:
            libref: The libref to find the server for; matched
                case-insensitively.

        Returns:
            The server for the library from its own row or the default row, or
            None when neither exists.
        """
        row = self.rows.get(libref.upper()) or self.rows.get(_DEFAULT)
        if row is None:
            return None
        kind = _TYPES[row["type"]]
        entry = {"server": row["server"], "type": row["type"]}
        for name in kind.fields:
            entry[name] = row[name] or libref
        return Server(entry, kind.physical)


def load_servers(path: Path, librefs: set[str]) -> Servers:
    """Reads and checks the whole server file before use.

    Every row is checked before anything is written from the file, so a partly
    valid file yields no result.

    Args:
        path: The server CSV file to read.
        librefs: The librefs the run uses; the file may name only these and the
            default row.

    Returns:
        The checked server rows, keyed by upper-case libref.

    Raises:
        ServersError: A row has no libref or repeats one, the file has no rows,
            or a libref is not in the run.
    """
    rows: dict[str, dict[str, str]] = {}
    for line, row in _read(path):
        libref = row["libref"].upper()
        where = f"row {line}"
        if not libref:
            raise ServersError(f"{where} has no libref")
        where += f" (libref {libref})"
        if libref in rows:
            raise ServersError(f"{where}: a second row for one libref")
        rows[libref] = _checked(row, libref, where)
    if not rows:
        raise ServersError("the file has no rows")
    unknown = sorted(set(rows) - {_DEFAULT} - {x.upper() for x in librefs})
    if unknown:
        raise ServersError(f"libref not in the run: {', '.join(unknown)}")
    return Servers(rows)


def _checked(row: dict[str, str], libref: str, where: str) -> dict[str, str]:
    """Checks one server row against its server type.

    The default row needs no per-library field, since it stands for every
    library that has no row of its own.

    Args:
        row: The cells of one row, keyed by column name.
        libref: The upper-case libref the row is for.
        where: The row's place in the file, for error messages.

    Returns:
        The row with its server type lower-cased.

    Raises:
        ServersError: The type is not supported, a required field is blank, or
            a field is filled that the type does not use.
    """
    name = row["type"].lower()
    kind = _TYPES.get(name)
    if kind is None:
        raise ServersError(
            f"{where}: server type {row['type']!r} is not supported; "
            f"use {' or '.join(_TYPES)}"
        )
    needed = ["server", *kind.fields]
    if libref == _DEFAULT:
        needed.remove(kind.per_library)
    for column in needed:
        if not row[column]:
            raise ServersError(f"{where}: {column} is blank")
    for column in _COLUMNS[3:]:
        if column not in kind.fields and row[column]:
            raise ServersError(
                f"{where}: {column} is filled, but a {name} server has none"
            )
    return {**row, "type": name}


def _read(path: Path) -> list[tuple[int, dict[str, str]]]:
    """Reads the server CSV into rows keyed by known columns.

    Args:
        path: The server CSV file to read.

    Returns:
        A list of (row number as a spreadsheet shows it, cells) for each filled
        row.

    Raises:
        ServersError: The file is not UTF-8 or cannot be read, uses semicolons,
            lacks a required column or repeats one, or has a row with more
            cells than the header.
    """
    try:
        # utf-8-sig: Excel starts its "CSV UTF-8" with a byte order mark
        with path.open(newline="", encoding="utf-8-sig") as fh:
            lines = list(csv.reader(fh))
    except UnicodeDecodeError:
        raise ServersError(
            "the file is not UTF-8 text: save it as CSV UTF-8"
        ) from None
    except (OSError, csv.Error) as error:
        raise ServersError(f"the file cannot be read: {error}") from None
    header = [cell.strip().lower() for cell in lines[0]] if lines else []
    if len(header) == 1 and ";" in header[0]:
        raise ServersError(
            "the cells are separated by semicolons: save the file with commas"
        )
    for column in _COLUMNS:
        if header.count(column) != 1:
            how = "missing" if column not in header else "there twice"
            raise ServersError(f"column {column!r} is {how}")
    found = []
    for number, cells in enumerate(lines[1:], start=2):
        cells = [cell.strip() for cell in cells]
        if any(cells[len(header) :]):
            raise ServersError(
                f"row {number} has more cells than the header: quote a "
                "value that holds a comma"
            )
        if any(cells):
            row = dict(zip(header, cells, strict=False))
            found.append((number, {c: row.get(c, "") for c in _COLUMNS}))
    return found
