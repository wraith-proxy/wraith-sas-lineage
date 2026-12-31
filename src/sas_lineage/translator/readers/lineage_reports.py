"""For lineage only: the PROC steps whose output tables `parser` lists.

`parser` traces from the step itself (`parser.report_tables`). No SQL is
written for them, so each table is a Stub. This also holds where the
translator's scan of the step does not see its option (`outhistogram=`).
`sas-dbt` never comes here.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from sas_lineage.parser.procedure_tables import TABLE_OPTIONS
from sas_lineage.parser.report_tables import STATISTICS
from sas_lineage.translator.context import Context
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import Result, library_of
from sas_lineage.translator.tables import (
    ODS_OUTPUT,
    clean,
    scan,
    unbracketed,
)

if TYPE_CHECKING:
    from sas_lineage.translator.tables import Scan

# the procedures whose `ods output` inside the step is read
_ODS_PROCS = {f"proc {name.lower()}" for name in {*STATISTICS, *TABLE_OPTIONS}}
# MEANS and SUMMARY are translated, by `proc_means`
_PROCS = _ODS_PROCS - {"proc means", "proc summary"}
# `mean=` is apart: see below
_OPTIONS = set(
    "out out2 outp outs outk outh outplc outpls outtable outhistogram "
    "outkernel".split()
).union(*TABLE_OPTIONS.values()) - {"mean"}
_OUT = re.compile(
    rf"\b(?:{'|'.join(sorted(_OPTIONS))})"
    r"\s*=\s*"
    r"(?:([A-Za-z_]\w*)\.)?([A-Za-z_]\w*)(?![\w.&%])",
    re.I,
)
# `mean=` names a table only there: elsewhere it names a statistic
_MEAN = re.compile(r"\bmean\s*=\s*(?:([A-Za-z_]\w*)\.)?([A-Za-z_]\w*)", re.I)
_OUT2 = re.compile(r"\bout2\s*=", re.I)


def read(block: Block, ctx: Context) -> Result | None:
    """Stubs a block whose written tables no reader lists.

    Only runs for lineage. Blocks that write tables the readers do not cover,
    such as PROC CONTENTS with out2= or ODS OUTPUT, become Stubs so the trail
    does not miss them.

    Args:
        block: The block to check for tables it writes.
        ctx: The translation context, which says whether lineage is wanted.

    Returns:
        A Stub when the block writes a table no reader lists, otherwise None.
    """
    if not ctx.for_lineage:
        return None
    # what `out2=` of PROC CONTENTS writes is not listed, and the scan does
    # not see it
    if block.kind in ("proc contents", "proc datasets") and any(
        _OUT2.search(s.text) for s in block.statements
    ):
        return _stubbed(block, ctx)
    if block.kind not in _ODS_PROCS:
        return None
    if any(ODS_OUTPUT.match(s.text) for s in block.statements):
        return _stubbed(block, ctx)
    if block.kind not in _PROCS:
        return None
    # `tables / out=` alone is translated, by `proc_freq`
    if block.kind == "proc freq" and not any(
        s.keyword == "output" for s in block.statements
    ):
        return None
    if not any(
        pattern.search(s.text)
        for s in block.statements
        for pattern in _named(block)
    ):
        return None
    return _stubbed(block, ctx)


def _named(block: Block) -> list[re.Pattern]:
    """Patterns that find the tables a block names.

    Args:
        block: The block whose statements are searched for table names.

    Returns:
        The patterns that match table names in the block.
    """
    procedure = block.kind.removeprefix("proc ").upper()
    takes_mean = "mean" in TABLE_OPTIONS.get(procedure, ())
    return [_OUT, _MEAN] if takes_mean else [_OUT]


def _stubbed(block: Block, ctx: Context) -> Result:
    """Stub for a block that also lists the tables it writes.

    Args:
        block: The block to stub.
        ctx: The translation context that builds the Stub.

    Returns:
        A Stub holding the block's statements, the tables it writes, and the
        reason it was stubbed.
    """
    written = [
        (library_of(m[1] or ""), m[2])
        for statement in block.statements
        for pattern in _named(block)
        for m in pattern.finditer(unbracketed(clean(statement.text)))
    ]
    return ctx.stubbed(
        block.statements,
        f"no reader for {block.kind}",
        _with(scan(block.statements), written),
    )


def _with(found: Scan, written: list[tuple[str, str]]) -> Scan:
    """Adds the written tables the scan missed to its writes.

    The scan is updated in place, so tables already found are kept once.

    Args:
        found: The scan whose writes are extended.
        written: Tables the block names as written, as (library, name) pairs.

    Returns:
        The scan, with any unseen written tables added to its writes.
    """
    known = {
        (library.lower(), name.lower()) for library, name, _ in found.writes
    }
    for library, name in written:
        if (library.lower(), name.lower()) not in known:
            known.add((library.lower(), name.lower()))
            found.writes.append((library.lower(), name.lower(), name))
    return found
