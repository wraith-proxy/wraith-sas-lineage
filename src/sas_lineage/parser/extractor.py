"""StepExtractor Protocol: the interface all extractors must satisfy.

Each extractor handles one step type (DATA, PROC SQL, RSUBMIT, etc.)
and converts a raw code block + optional log block into typed model objects.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from sas_lineage.flag_refs import StepRef, step_ref
from sas_lineage.models import (
    Column,
    Flag,
    FlagReason,
    LineageChain,
    StatementDraft,
    Table,
)
from sas_lineage.parser.log_resolver import LogResolver


@dataclass
class ExtractResult:
    """What an extractor found.

    Unpacks as (tables, columns, lineage, flags); `statements` rides along
    for extractors that own Statements, `outputs` for the tables the step
    writes, even when no edge shows it.
    """

    tables: list[Table] = field(default_factory=list)
    columns: list[Column] = field(default_factory=list)
    lineage: list[LineageChain] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)
    statements: list[StatementDraft] = field(default_factory=list)
    outputs: list[Table] = field(default_factory=list)
    # A Flag for a column, raised only if the job also draws a hop into it.
    if_loaded: list[tuple[str, Flag]] = field(default_factory=list)

    # Why a column's hops, or a table's columns, may not be all there is.
    doubted: dict[str, str] = field(default_factory=dict)
    unsure: dict[str, str] = field(default_factory=dict)
    # Columns (ids) that a step takes away from a table that has them.
    dropped: set[str] = field(default_factory=set)
    # The reader listed every column of the tables the step writes.
    complete: bool = False
    # The reader knows the names of them all, listed in `columns` or not.
    shaped: bool = False

    def __iter__(
        self,
    ) -> Iterator[list[Any]]:
        """Iterate over the four parts an extractor returns.

        Returns:
            An iterator over the tables, columns, lineage and flags, in
            that order.
        """
        return iter((self.tables, self.columns, self.lineage, self.flags))


class StepExtractor(Protocol):
    """The interface every step-type extractor satisfies.

    An extractor reads one step's code and returns what it found.
    """

    def can_extract(self, code_block: str) -> bool:
        """Say whether this extractor handles the code block.

        Args:
            code_block: The raw text of one step.

        Returns:
            True if this extractor reads the block.
        """
        ...

    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        """Parse the code block and return what it holds.

        Tables and Columns emitted here are incomplete candidates;
        the builder deduplicates and links them into the Provenance.

        Args:
            code_block: The raw text of one step.
            resolver: The log resolver of the job.
            step: The step being read.
            step_name: Its name.

        Returns:
            The tables, columns, lineage and flags found in the block.
        """
        ...


def unread_flag(step: StepRef, step_name: str, error: Exception) -> Flag:
    """One step the reader fails on never stops the run.

    Args:
        step: The step that was being read.
        step_name: Its name, as the Flag tells it.
        error: What was raised. Its text may quote the code, so only its
            type is told.

    Returns:
        The Flag that says the step is not traced.
    """
    return Flag(
        ref_id=step_ref(step),
        reason=FlagReason.HAND_WRITTEN_CODE,
        context=(
            f"step {step_name} could not be read ({type(error).__name__}); "
            "what the reader failed on is not traced"
        ),
        snippet="",
    )


def read_or_flag(
    extractor: StepExtractor,
    block: str,
    resolver: LogResolver,
    step: StepRef,
    step_name: str,
) -> ExtractResult:
    """What an extractor reads of a block, or the Flag that it failed.

    Args:
        extractor: The reader to run.
        block: The text of the step.
        resolver: The log resolver of the job.
        step: The step being read.
        step_name: Its name.

    Returns:
        The extractor's result; only the Flag where it raised.
    """
    try:
        return extractor.extract(block, resolver, step, step_name)
    except Exception as error:
        return ExtractResult(flags=[unread_flag(step, step_name, error)])
