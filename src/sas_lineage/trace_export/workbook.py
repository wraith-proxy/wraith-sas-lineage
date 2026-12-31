"""Rows to an .xlsx that is safe to open: every string is text."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from openpyxl.worksheet._write_only import WriteOnlyWorksheet

import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

# Excel's limit for one cell, in UTF-16 units.
CELL_LIMIT = 32767
CUT_MARK = " [cut: too long for an Excel cell]"
# Excel's rows in a sheet, less the headings.
ROW_LIMIT = 1_048_575
CODE_COLUMNS = (
    "Expression",
    "Statement",
    "Statement chain",
    "Macro values",
)
_NOT_XML = re.compile("[\ud800-\udfff\ufffe\uffff]")
# The underscore that would make Excel read `_x000D_` as one character.
_ESCAPE = re.compile("_(?=x[0-9A-Fa-f]{4}_)")
TOP = Alignment(vertical="top", wrap_text=True)
BOLD = Font(bold=True)
CODE = Font(name="Consolas")


def write_workbook(path: Path, sheets: dict[str, tuple[tuple, list]]) -> None:
    """Saves sheets of headings and rows as one Excel workbook.

    Args:
        path: Where to write the workbook; parent folders are created if
            missing.
        sheets: Maps each sheet title to its (headings, rows) pair.
    """
    book = Workbook(write_only=True)
    for title, (headings, rows) in sheets.items():
        _fill(book.create_sheet(title), headings, rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)


def _fill(sheet: WriteOnlyWorksheet, headings: tuple, rows: list) -> None:
    """Writes headings and rows into a write-only sheet.

    Column widths and the frozen heading row are set before any row is written,
    as a write-only sheet requires. Text is never read as a formula, whatever
    it starts with. Columns in CODE_COLUMNS get the code font.

    Args:
        sheet: The write-only sheet to fill.
        headings: Column titles, written as the first row.
        rows: Data rows written under the headings.
    """
    code = {i for i, h in enumerate(headings) if h in CODE_COLUMNS}
    table = [
        [_text(v) if isinstance(v, str) else v for v in row]
        for row in (headings, *rows)
    ]
    # A write-only sheet takes widths and the frozen row before any row.
    for x, column in enumerate(zip(*table)):
        width = max(map(_width, column))
        limit = 80 if x in code else 50
        sheet.column_dimensions[get_column_letter(x + 1)].width = min(
            width + 3, limit
        )
    sheet.freeze_panes = "A2"
    last = get_column_letter(len(headings))
    sheet.auto_filter.ref = f"A1:{last}{len(table)}"
    for y, row in enumerate(table):
        cells = []
        for x, value in enumerate(row):
            cell = WriteOnlyCell(sheet)
            if isinstance(value, str):
                if value:
                    cell.value = value
                    # Never a formula, whatever it starts with.
                    cell.data_type = "s"
                    cell.quotePrefix = value[0] in "=+-@\t\r\n"
            else:
                cell.value = value
            cell.alignment = TOP
            if y == 0:
                cell.font = BOLD
            elif x in code:
                cell.font = CODE
            cells.append(cell)
        sheet.append(cells)


def _width(value: object) -> int:
    """Length of the longest line in a text cell value.

    Args:
        value: A cell value; only text has a width.

    Returns:
        Length of the longest line, or 0 for a non-text value.
    """
    if not isinstance(value, str):
        return 0
    return max(map(len, value.split("\n")))


def _text(value: str) -> str:
    """Makes a string storable in an Excel cell as shown.

    Line endings are normalised, characters Excel rejects become U+FFFD, and
    text that looks like an Excel escape code is escaped so it shows as
    written. Text over the cell limit is cut and marked.

    Args:
        value: The text to make safe for one cell.

    Returns:
        The cell text, cut and marked if it was over the limit.
    """
    value = value.replace("\r\n", "\n")
    value = _NOT_XML.sub("\ufffd", ILLEGAL_CHARACTERS_RE.sub("\ufffd", value))
    written = _ESCAPE.sub("_x005F_", value)
    over = _units(written) - CELL_LIMIT
    mark = ""
    while over > 0:
        mark = CUT_MARK
        kept = value.encode("utf-16-le")[: 2 * (_units(value) - over)]
        value = kept.decode("utf-16-le", errors="ignore")
        written = _ESCAPE.sub("_x005F_", value)
        over = _units(written) + len(CUT_MARK) - CELL_LIMIT
    return written + mark


def _units(value: str) -> int:
    """Counts UTF-16 code units in a string.

    This is the measure the cell limit is checked against.

    Args:
        value: The string to measure.

    Returns:
        Number of UTF-16 code units in value.
    """
    return len(value.encode("utf-16-le")) // 2
