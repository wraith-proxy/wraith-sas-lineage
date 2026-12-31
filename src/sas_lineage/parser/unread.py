"""Code the DI reader takes nothing from, which must be said.

It covers a written table whose name is not known, and a `%macro` that never
closes.
"""

import re
from collections.abc import Iterator

from sas_lineage.flag_refs import StepRef, job_ref, step_ref
from sas_lineage.models import Flag, FlagReason
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.secrets import cut
from sas_lineage.translator.macros import DATA_STATEMENT

_TARGET = re.compile(
    r"\b(?:create\s+(?:table|view)|insert\s+into)\s+([\w.&]*&[\w.&]*)", re.I
)
_PARAMS = re.compile(r"%macro\s+\w+\s*\(([^)]*)\)", re.I)
_MACRO = re.compile(r"%(macro|mend)\b(?:\s+(\w+))?", re.I)


def unclosed_macro_flags(code: str, job_id: str) -> Iterator[Flag]:
    """Flags a %macro left open by the end of the code.

    The code must already have its comments removed, so a %macro or %mend
    inside a comment is not counted.

    Args:
        code: SAS code of the job, without its comments.
        job_id: Identifier of the job the flag is attached to.

    Yields:
        A flag naming the first %macro that is still open at the end of the
        code.
    """
    open_: list[str] = []
    for found in _MACRO.finditer(code):
        if found[1].lower() == "macro":
            open_.append(found[2] or "")
        elif open_:
            open_.pop()
    if open_:
        yield Flag(
            job_ref(job_id),
            FlagReason.HAND_WRITTEN_CODE,
            f"%macro {open_[0]} never closes with %mend, so what follows "
            "it may not be traced",
            "",
        )


def unknown_target_flags(
    block: str, resolver: LogResolver, step: StepRef
) -> Iterator[Flag]:
    """Flags written tables whose names use unresolved macros.

    Call after `resolver.enter` for the block.

    Args:
        block: Text of the block whose written tables are checked.
        resolver: Log resolver that holds the macro values in effect for the
            block.
        step: Step reference that the flags are attached to.

    Yields:
        A flag for each written table whose name uses a macro variable with no
        known value.
    """
    if "&" not in block:
        return
    written = [m[1] for m in _TARGET.finditer(block)]
    for listed in DATA_STATEMENT.finditer(block):
        names = re.sub(r"\([^)]*\)", " ", listed[1].split("/")[0])
        written += [n for n in names.split() if "&" in n]
    # a parameter of a macro of the block is for its calls to fill in
    params = {
        p.split("=")[0].strip().lower()
        for found in _PARAMS.finditer(block)
        for p in found[1].split(",")
    }
    for name in dict.fromkeys(written):
        value = resolver.resolve(name)[0]
        unknown = [
            v for v in re.findall(r"&+(\w+)", value) if v.lower() not in params
        ]
        if unknown:
            yield Flag(
                step_ref(step),
                FlagReason.MACRO_UNRESOLVED,
                f"the table {name} is written, but &{unknown[0]} is not "
                "known, so it is not traced",
                cut(name, 200),
            )
