"""Read a delimited or XLSX file as numbered rows of stripped text."""

from __future__ import annotations

import csv
import datetime
import io
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from openpyxl import load_workbook

if TYPE_CHECKING:
    from openpyxl.cell.read_only import ReadOnlyCell

Row = tuple[int, list[str]]


class Unusable(str):
    """The text of an XLSX cell that holds a date, a time or an error.

    A caller refuses such a cell, so the type tells it apart from plain
    text.
    """


class GridError(Exception):
    """The file cannot be read whole; the message says why.

    The message names the file and the line, and says what to do about
    it, so the user can fix the export and run again.
    """


def read_delimited(
    path: Path, delimiter: str = ",", strict: bool = False
) -> list[Row]:
    """The rows of a delimited file, each under its last line's number.

    A row that spans several lines is numbered by the line it ends on,
    so a message can point at the place where the reader stopped.

    Args:
        path: The file to read. UTF-8, UTF-16 with a byte order mark,
            or else cp1252.
        delimiter: What separates the cells.
        strict: Refuse broken quoting, such as a quote never closed.

    Returns:
        One pair per row: its last line's number and its stripped cells.

    Raises:
        GridError: The bytes or the quoting cannot be read.
    """
    text = _decode(path)
    reader = csv.reader(
        io.StringIO(text, newline=""), delimiter=delimiter, strict=strict
    )
    try:
        return [(reader.line_num, _text(row)) for row in reader]
    except csv.Error as exc:
        raise GridError(
            f"{path.name}: line {reader.line_num}: {exc}; export it again"
        ) from None


def _decode(path: Path) -> str:
    """Decode the bytes of a file, trying the encodings it may be in.

    The byte order mark decides first, so a UTF-16 or UTF-8 file with a
    mark is never read as cp1252.

    Args:
        path: The file whose bytes to decode.

    Returns:
        The whole file as text.

    Raises:
        GridError: No candidate encoding reads the bytes.
    """
    data = path.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encodings = ["utf-16"]
    elif data.startswith(b"\xef\xbb\xbf"):
        encodings = ["utf-8-sig"]
    else:
        # a wlatin1 SAS session writes cp1252
        encodings = ["utf-8", "cp1252"]
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except UnicodeError:
            pass
    raise GridError(f"{path.name}: cannot be read as text; save it as UTF-8")


def read_xlsx(path: Path) -> list[Row]:
    """The first sheet's rows, each padded to the first row's width.

    Padding keeps every row the same length, so a column index means the
    same thing on every row.

    Args:
        path: The XLSX workbook to read.

    Returns:
        One pair per row: its 1-based sheet row number and its cells.

    Raises:
        GridError: The workbook is broken or is not one.
    """
    try:
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            sheet = book.worksheets[0]
            # a wrong stored size would cut rows off without a word
            sheet.reset_dimensions()
            grid = [_text(r) for r in sheet.iter_rows()]
        finally:
            book.close()
    except Exception as exc:  # openpyxl raises many kinds on a bad file
        raise GridError(
            f"{path.name}: cannot be opened as .xlsx; save it again"
        ) from exc
    width = len(grid[0]) if grid else 0
    return [
        (number, row + [""] * (width - len(row)))
        for number, row in enumerate(grid, 1)
    ]


def _text(cells: Iterable[str | ReadOnlyCell]) -> list[str]:
    """The stripped text of each cell in one row.

    Args:
        cells: The cells of one row, as delimited text or XLSX cells.

    Returns:
        The text of each cell, in order, with dates and errors marked.
    """
    return [_marked(c, _cell(c).strip()) for c in cells]


def _marked(cell: str | ReadOnlyCell, text: str) -> str:
    """Mark the text of a cell that holds a date, a time or an error.

    Args:
        cell: The cell the text came from.
        text: The stripped text of that cell.

    Returns:
        The text as an Unusable when the cell is not a plain value,
        otherwise the text unchanged.
    """
    dates = (datetime.date, datetime.time, datetime.timedelta)
    error = getattr(cell, "data_type", "") == "e"
    if error or isinstance(getattr(cell, "value", None), dates):
        return Unusable(text)
    return text


def _cell(cell: str | ReadOnlyCell) -> str:
    """The text of one cell, before it is stripped.

    Args:
        cell: A delimited cell, which is its own value, or an XLSX cell.

    Returns:
        The cell's value as text, with an empty string for a blank cell.
    """
    # a delimited cell is its own value
    value = getattr(cell, "value", cell)
    if value is None:
        return ""
    # Excel may store a whole number as 1.0
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)
