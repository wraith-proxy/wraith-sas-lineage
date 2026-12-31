"""Unknown-macro-call extractor.

A user macro call (%load_sales(...)) can hide an entire transform the parser
cannot see into. SCD2 calls are handled by the SCD2 extractor; SAS
macro-language statements (%let, %if, %do, ...) and common utility functions
are control flow, not lineage. Everything else is flagged for human review
rather than silently dropped.
"""

from __future__ import annotations

from sas_lineage.flag_refs import (
    StepRef,
    step_ref,
)
from sas_lineage.macro_words import is_sas_own
from sas_lineage.models import (
    Flag,
    FlagReason,
)
from sas_lineage.parser import patterns
from sas_lineage.parser.extractor import ExtractResult
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.secrets import cut


class MacroCallExtractor:
    """Flags macro invocations that are neither SCD2 nor SAS built-ins.

    A flagged call is never traced into, so the lineage through it is
    left for a person to review rather than guessed at.
    """

    def can_extract(self, code_block: str) -> bool:
        """Tells whether the code block contains a macro invocation.

        Args:
            code_block: The SAS code of one step.

        Returns:
            True when the pattern for a macro call matches.
        """
        return bool(patterns.MACRO_CALL.search(code_block))

    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        """Flags each unrecognised macro call once in a step.

        Args:
            code_block: The SAS code of one step.
            resolver: The log resolver, which knows the supplied macros.
            step: The reference of the step the code belongs to.
            step_name: The name of the step the code belongs to.

        Returns:
            The flags for the unrecognised calls, and no lineage.
        """
        flags: list[Flag] = []
        seen: set[str] = set()
        for m in patterns.MACRO_CALL.finditer(code_block):
            name = m.group(1)
            low = name.lower()
            if is_sas_own(low, resolver.supplied) or low in seen:
                continue
            if patterns.SCD2_MACRO.match(m.group(0)):
                continue
            seen.add(low)
            flags.append(
                Flag(
                    ref_id=step_ref(step),
                    reason=FlagReason.HAND_WRITTEN_CODE,
                    context=f"unrecognised macro %{name}: lineage not traced",
                    snippet=cut(code_block[m.start() :], 200),
                )
            )
        return ExtractResult(flags=flags)
