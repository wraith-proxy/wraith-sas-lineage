"""Rebuild the bus flow inventory (csv + xlsx) from existing_output.csv.

Run from the repo root (uv run python, this file's path).
The bus run has one flow; the inventory splits it into two and puts
STG_TRIPS in both, so a job in two flows is covered.
"""

import csv
from pathlib import Path

from openpyxl import Workbook

HERE = Path(__file__).parent
RUN = next((HERE.parent / "metadata_run").iterdir())
HEADER = ["FlowName", "JobName", "TableName", "Usage"]
BOTH = {"STG_TRIPS"}


def flow_of(job: str) -> list[str]:
    flows = ["FL_BUS_LOAD"] if job.startswith(("RAW_", "STG_")) else []
    if not flows or job in BOTH:
        flows.append("FL_BUS_MART")
    return flows


def main() -> None:
    with (RUN / "existing_output.csv").open(newline="") as f:
        source = list(csv.DictReader(f))
    rows = [HEADER]
    for r in source:
        for flow in flow_of(r["job_name"]):
            rows.append(
                [
                    flow,
                    r["job_name"],
                    f"{r['table_libref']}.{r['table_name']}",
                    r["direction"].capitalize(),
                ]
            )
    with (HERE / "flow_inventory.csv").open("w", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    wb.save(HERE / "flow_inventory.xlsx")


if __name__ == "__main__":
    main()
