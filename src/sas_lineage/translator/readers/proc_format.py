"""PROC FORMAT writes no table, so the block is listed.

A format it defines is applied where `put` uses it (see `formats`). The formats
it could not read are listed too. `cntlout=` writes a table of formats, which
is not read.
"""

import re

from sas_lineage.translator import formats
from sas_lineage.translator.context import Context
from sas_lineage.translator.statements import Block
from sas_lineage.translator.steps import Result, Untranslated

CNTLOUT = re.compile(r"\bcntlout\s*=", re.IGNORECASE)


def read(block: Block, ctx: Context) -> Result | None:
    """Reads a PROC FORMAT block, or stubs its CNTLOUT form.

    Formats are applied where they are used, so this step records the columns
    of each CNTLIN catalogue and reports the formats not read. A CNTLOUT= write
    is stubbed, since the formats it writes are not read here.

    Args:
        block: The block to read; only a PROC FORMAT block is handled.
        ctx: The translation context, used to stub the step and to look up the
            columns of each CNTLIN dataset.

    Returns:
        The stub or untranslated record for a PROC FORMAT block, or None for
        any other block.
    """
    if block.kind != "proc format":
        return None
    if CNTLOUT.search(block.statements[0].text):
        return ctx.stubbed(
            block.statements,
            "cntlout= writes the formats of a catalogue, which are not "
            "read here",
        )
    found = formats.current()
    for library, name in found.cntlin:
        found.cntlin_columns[library, name] = ctx.columns_of(library, name)
    unread = [
        f"{key[1] * '$'}{key[0].lower()}: {why}"
        for key, why in found.defined.items()
        if isinstance(why, str)
    ]
    reason = "formats are applied where they are used"
    if unread:
        reason += "; not read: " + "; ".join(unread)
    return Result(untranslated=[Untranslated(block.statements, reason)])
