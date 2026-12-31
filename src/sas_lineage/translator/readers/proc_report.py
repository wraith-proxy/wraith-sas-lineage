"""PROCs that print, plot or export, and PROC CONTENTS, write no table.

They are listed as not translated. What they show is a separate matter. A
report reads `data=`; when that is a working table the program made, the table
is kept as a model named after it, so the rows a report shows are rows the
project builds.

A `report`, `tabulate` or `contents` with `out=` writes a table, and is a
Stub. A report with no `data=` shows the last table made, which the code
does not name, so it is only listed.
"""

from __future__ import annotations

import re

from sas_lineage.translator import proc_parts
from sas_lineage.translator.context import Context
from sas_lineage.translator.program import REPORT_PROCS
from sas_lineage.translator.refused import Refused
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import Result, Step, library_of

TABLE = re.compile(r"\s*(?:([A-Za-z_]\w*)\s*\.\s*)?([A-Za-z_]\w*)\s*(?:\(|$)")
WRITES = {"out", "out2"}


def read(block: Block, ctx: Context) -> Result | None:
    """Translates a report PROC that reads, not writes, tables.

    Report PROCs print their input and write no table of their own, so only
    their printed output counts for lineage. A PROC with an output option that
    writes a table is stubbed, because that table's contents cannot be traced
    from the printed code. When the PROC reads a table written earlier in the
    job, the step that wrote it is kept as the model for that table.

    Args:
        block: The block of SAS code that holds the PROC step.
        ctx: The translation context, used to find the step that wrote the
            table the PROC reads and to stub the block when it writes a table.

    Returns:
        None when the block is not a report PROC. Otherwise the Result for the
        PROC: its printed output, or a Stub when it writes a table.
    """
    kind = block.kind.removeprefix("proc ")
    if not block.kind.startswith("proc ") or kind not in REPORT_PROCS:
        return None
    try:
        proc = proc_parts.parse_proc(block)
    except Refused:
        return proc_parts.only_prints(block)
    if any(proc.option(w) is not None for w in WRITES):
        return ctx.stubbed(
            block.statements,
            f"proc {kind} with out= writes a table of its own",
        )
    data = proc.option("data")
    found = TABLE.match(data) if data else None
    if found:
        writer = ctx.writer_of(
            library_of(found.group(1) or ""), found.group(2).lower()
        )
        if isinstance(writer, Step):
            proc_parts.keep_as_model(writer)
    return proc_parts.only_prints(block)
