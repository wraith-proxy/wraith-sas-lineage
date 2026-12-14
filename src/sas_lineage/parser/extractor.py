"""
StepExtractor Protocol: the interface all extractors must satisfy.

Each extractor handles one step type (DATA, PROC SQL, RSUBMIT, etc.)
and converts a raw code block + optional log block into typed model objects.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from sas_lineage.flag_refs import StepRef
from sas_lineage.models import (
    Column,
    Flag,
    LineageChain,
    StatementDraft,
    Table,
)
from sas_lineage.parser.log_resolver import LogResolver


@dataclass
class ExtractResult:
    """What an extractor found. Unpacks as (tables, columns, lineage,
    flags); `statements` rides along for extractors that own Statements,
    `outputs` for the tables the step writes, even when no edge shows it.
    """

    tables: list[Table] = field(default_factory=list)
    columns: list[Column] = field(default_factory=list)
    lineage: list[LineageChain] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)
    statements: list[StatementDraft] = field(default_factory=list)
    outputs: list[Table] = field(default_factory=list)

    def __iter__(self):
        return iter((self.tables, self.columns, self.lineage, self.flags))


class StepExtractor(Protocol):
    """Interface for all step-type extractors."""

    def can_extract(self, code_block: str) -> bool:
        """Return True if this extractor handles the given code block."""
        ...

    def extract(
        self,
        code_block: str,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
    ) -> ExtractResult:
        """
        Parse code_block and return discovered entities.

        Tables and Columns emitted here are incomplete candidates;
        the builder deduplicates and links them into the Provenance.
        """
        ...
