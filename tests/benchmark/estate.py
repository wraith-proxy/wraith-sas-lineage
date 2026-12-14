"""Synthetic estates for timing the parser, built from the bus jobs.

Each job is a renamed copy of one bus job template. A copy keeps its
lineage self-consistent: its job name, and every LIBREF.TABLE it touches,
get one suffix. Neighbouring copy groups share a table suffix, so tables
are reused across flows. Flows are consecutive slices of the job list.
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook, load_workbook

BUS = Path(__file__).parent.parent / "fixtures" / "bus"
LIBREFS = ("VEHSRC", "TTSRC", "RAW", "STG", "ODS", "MART")
_TABLE = re.compile(r"\b(" + "|".join(LIBREFS) + r")\.([A-Za-z_]\w*)")
_OBJECT_ID = re.compile(r"\bA5BUSCO1\.([A-Z0-9]{8})\b")
_MAPPING_HEADER = ("source", "target", "job", "layer", "rule", "step_path")


def _templates() -> list[str]:
    return sorted(p.stem for p in (BUS / "jobs").glob("*.sas"))


def _inventory_rows() -> dict[str, list[tuple[str, str]]]:
    rows = defaultdict(list)
    with (BUS / "flow_inventory" / "flow_inventory.csv").open() as fh:
        for row in csv.DictReader(fh):
            rows[row["JobName"]].append((row["TableName"], row["Usage"]))
    return rows


def _mapping_rows() -> dict[str, list[tuple]]:
    sheet = load_workbook(BUS / "bus_column_lineage.xlsx")["Mapping"]
    rows = defaultdict(list)
    for row in sheet.iter_rows(min_row=2, values_only=True):
        rows[row[2]].append(row)
    return rows


def _rename(text: str | None, suffix: str) -> str | None:
    if text is None:
        return None
    return _TABLE.sub(lambda m: f"{m[1]}.{m[2]}{suffix}", text)


def _reid(text: str, copy: int, suffix: str) -> str:
    """Make ids unique per job copy (job, step, work table) or table tag."""

    def tag(m: re.Match) -> str:
        kind = m[1][:2]
        if kind == "AS":
            return m[0]
        if kind in ("BY", "BZ", "C4"):
            return f"A5J{copy:05d}.{m[1]}"
        return f"A5T{int(suffix[1:]):05d}.{m[1]}"

    return _OBJECT_ID.sub(tag, text)


def generate(root: Path, jobs: int, flows: int) -> dict[str, Path]:
    """Write code, a flow inventory and one workbook per flow under root."""
    templates = _templates()
    inventory = _inventory_rows()
    mapping = _mapping_rows()
    code_dir = root / "jobs"
    excel_dir = root / "excel"
    code_dir.mkdir(parents=True)
    excel_dir.mkdir()
    per_flow, extra = divmod(jobs, flows)
    flow_of = [f for f in range(flows) for _ in range(per_flow + (f < extra))]
    sources = {t: (BUS / "jobs" / f"{t}.sas").read_text() for t in templates}
    inv_rows = [("FlowName", "JobName", "TableName", "Usage")]
    sheets: dict[int, list[tuple]] = defaultdict(list)
    for i, flow in enumerate(flow_of):
        template = templates[i % len(templates)]
        copy = i // len(templates)
        name = f"{template}_{copy:04d}"
        suffix = f"_{copy // 2:03d}"
        flow_name = f"FL_{flow:04d}"
        text = re.sub(rf"\b{template}\b", name, sources[template])
        text = _reid(_rename(text, suffix), copy, suffix)
        (code_dir / f"{name}.sas").write_text(text)
        for table, usage in inventory[template]:
            inv_rows.append((flow_name, name, _rename(table, suffix), usage))
        for src, tgt, _, layer, rule, path in mapping[template]:
            sheets[flow].append(
                (
                    _rename(src, suffix),
                    _rename(tgt, suffix),
                    name,
                    layer,
                    rule,
                    _rename(path, suffix),
                )
            )
    with (root / "flow_inventory.csv").open("w", newline="") as fh:
        csv.writer(fh).writerows(inv_rows)
    for flow, rows in sheets.items():
        book = Workbook()
        book.active.title = "Mapping"
        book.active.append(_MAPPING_HEADER)
        for row in rows:
            book.active.append(row)
        book.save(excel_dir / f"FL_{flow:04d}.xlsx")
    return {
        "code_dir": code_dir,
        "inventory": root / "flow_inventory.csv",
        "excel_dir": excel_dir,
    }
