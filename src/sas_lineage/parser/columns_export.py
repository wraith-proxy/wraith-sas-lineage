"""The columns export: ``dictionary.columns`` of a SAS session."""

from pathlib import Path
from typing import NamedTuple

from sas_lineage.parser.grid import (
    GridError,
    Row,
    Unusable,
    read_delimited,
    read_xlsx,
)
from sas_lineage.parser.known_shape import Table
from sas_lineage.secrets import cut

_HEADERS = (
    "libname",
    "memname",
    "memtype",
    "name",
    "type",
    "length",
    "varnum",
    "format",
    "label",
)


class ColumnsExportError(Exception):
    """The columns export cannot be used.

    The message says why, and names the file.
    """


class ExportedColumn(NamedTuple):
    """What SAS held of one column.

    Each field is None where the export says nothing.

    Attributes:
        data_type: The SAS type, CHAR or NUM.
        length: The length in bytes, or None.
        format: The SAS format as written, or None.
        label: The label, or None.
    """

    data_type: str
    length: int | None
    format: str | None
    label: str | None


class Export(NamedTuple):
    """Both keyed by libref and name in upper case.

    Attributes:
        names: Each table's columns, in the order SAS holds them.
        columns: Each table's columns under their names in upper case.
    """

    names: dict[Table, list[str]]
    columns: dict[Table, dict[str, ExportedColumn]]


def load(path: Path) -> Export:
    """Each exported table's columns, in the order SAS holds them.

    Args:
        path: A .csv, tab separated (.tsv, .txt) or .xlsx file, read by
            its header names.

    Returns:
        The columns of each data set and view.

    Raises:
        ColumnsExportError: The file cannot be read whole, a required
            header is missing or given twice, a row is short or holds an
            unusable value, a table has a hole in its ``varnum`` values,
            a table is listed twice, or the file has no rows.
    """
    rows = _rows(path)
    if not rows or not any(rows[0][1]):
        raise ColumnsExportError(f"{path.name} is empty")
    header = [h.lower() for h in rows[0][1]]
    missing = [h for h in _HEADERS if h not in header]
    if missing:
        raise ColumnsExportError(
            f"{path.name}: missing header: {', '.join(missing)}"
        )
    twice = sorted({h for h in header if h and header.count(h) > 1})
    if twice:
        raise ColumnsExportError(
            f"{path.name}: header given twice: {', '.join(twice)}"
        )
    if not any(any(cells) for _, cells in rows[1:]):
        raise ColumnsExportError(
            f"{path.name}: no rows under the header; export "
            "dictionary.columns for the source libraries"
        )
    found: dict[Table, dict[int, str]] = {}
    facts: dict[Table, dict[str, ExportedColumn]] = {}
    for line, cells in rows[1:]:
        if not any(cells):
            continue
        where = f"{path.name}: line {line}"
        # Excel may pad a row with empty cells past the header
        if len(cells) < len(header) or any(cells[len(header) :]):
            raise ColumnsExportError(
                f"{where}: {len(cells)} cells where the header has "
                f"{len(header)}; export the whole table again"
            )
        row = dict(zip(header, cells, strict=False))
        memtype = _filled(row, "memtype", where).upper()
        if memtype not in ("DATA", "VIEW"):
            continue
        table = (
            _filled(row, "libname", where).upper(),
            _filled(row, "memname", where).upper(),
        )
        name = _filled(row, "name", where)
        if row["type"].lower() not in ("num", "char"):
            raise ColumnsExportError(
                f"{where}: type {row['type']!r} is not num or char"
            )
        varnum = row["varnum"]
        # the length test keeps int() under its limit on digits
        if not varnum.isdecimal() or len(varnum) > 9 or int(varnum) < 1:
            raise ColumnsExportError(
                f"{where}: varnum {cut(varnum, 20)!r} is not a column number"
            )
        position = int(varnum)
        columns = found.setdefault(table, {})
        if position in columns or name.upper() in facts.get(table, {}):
            raise ColumnsExportError(
                f"{path.name}: {'.'.join(table)} is listed twice"
            )
        columns[position] = name
        length = row["length"]
        facts.setdefault(table, {})[name.upper()] = ExportedColumn(
            row["type"].upper(),
            int(length) if length.isdecimal() and len(length) < 10 else None,
            row["format"] or None,
            row["label"] or None,
        )
    for table, columns in found.items():
        if max(columns) != len(columns):
            raise ColumnsExportError(
                f"{path.name}: {'.'.join(table)}: varnum is not 1 to "
                f"{len(columns)}, so columns are missing; export the whole "
                "table again"
            )
    names = {t: [n for _, n in sorted(c.items())] for t, c in found.items()}
    return Export(names, facts)


def _rows(path: Path) -> list[Row]:
    """The rows of an export file, each under its line number.

    Args:
        path: A .csv, .tsv, .txt or .xlsx export.

    Returns:
        The rows of the first sheet, or of the whole file.

    Raises:
        ColumnsExportError: The file type is not supported, or the file
            cannot be read whole.
    """
    suffix = path.suffix.lower()
    if suffix not in (".csv", ".tsv", ".txt", ".xlsx"):
        raise ColumnsExportError(
            f"{path.name}: read a .csv, .tsv, .txt or .xlsx export, not "
            f"{suffix or 'a file with no extension'}"
        )
    try:
        if suffix == ".xlsx":
            return read_xlsx(path)
        delimiter = "," if suffix == ".csv" else "\t"
        return read_delimited(path, delimiter, strict=True)
    except GridError as exc:
        raise ColumnsExportError(str(exc)) from exc


def _filled(row: dict[str, str], header: str, where: str) -> str:
    """The text of a cell that must hold a value.

    Args:
        row: The cells of one export row, keyed by lower case header.
        header: The header of the cell to read.
        where: The file and line, for the error message.

    Returns:
        The text of the cell.

    Raises:
        ColumnsExportError: The cell is empty, or holds a date, a time or
            an Excel error.
    """
    if not row[header]:
        raise ColumnsExportError(f"{where}: {header} is empty")
    if isinstance(row[header], Unusable):
        raise ColumnsExportError(
            f"{where}: {header} is a date, a time or an Excel error "
            f"({row[header]}); format the column as text and export again"
        )
    return row[header]
