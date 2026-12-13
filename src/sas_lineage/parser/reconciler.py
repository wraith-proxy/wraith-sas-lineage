"""
Reconciler: compares parser output against a manual Excel mapping.

Excel never overwrites parser output. Mismatches are flagged for human review.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from sas_lineage.models import ReconciliationResult


def reconcile(
    parser_pairs: Iterable[tuple[str, str]],
    excel_path: Path | None,
) -> ReconciliationResult:
    """
    Compare parser-discovered (source, target) column pairs to an Excel map.

    excel_path: optional .xlsx whose first sheet has columns
    source, target, job. Pairs are compared per target column:

    - mismatches: both sides know the target but disagree on its sources;
      "renamed source" when the differing sources sit in the same tables,
      else "different rule".
    - parser_only: the parser builds a target the workbook has no row for.
    - excel_only: the workbook lists a target the parser did not build.

    A workbook row with no source (a generated column) or a FILE: source
    (the parser models no file columns) names a target but no pair, so it
    is never compared.
    """
    if excel_path is None or not excel_path.exists():
        return ReconciliationResult(excel_supplied=False)

    excel_rows = _load_excel(excel_path)
    excel = _sources_by_target(
        (r.get("source"), r.get("target")) for r in excel_rows
    )
    parser_pair_set = set(parser_pairs)
    parser = _sources_by_target(parser_pair_set)

    mismatches: list[str] = []
    parser_only: list[str] = []
    excel_only: list[str] = []
    matches = 0

    for target in sorted(parser):
        if target not in excel:
            parser_only.append(_entry(target, parser[target]))
        elif parser[target] == excel[target]:
            matches += len(parser[target])
        elif excel[target]:
            mismatches.append(
                f"{target}: {_kind(excel[target], parser[target])}: "
                f"excel {sorted(excel[target])}, "
                f"parser {sorted(parser[target])}"
            )
    for target in sorted(excel):
        if target not in parser and excel[target]:
            excel_only.append(_entry(target, excel[target]))

    return ReconciliationResult(
        excel_supplied=True,
        matches=matches,
        mismatches=mismatches,
        parser_only=parser_only,
        excel_only=excel_only,
    )


def _sources_by_target(
    pairs: Iterable[tuple[str | None, str | None]],
) -> dict[str, set[str]]:
    by_target: dict[str, set[str]] = {}
    for source, target in pairs:
        if not target:
            continue
        sources = by_target.setdefault(str(target), set())
        if source and not str(source).upper().startswith("FILE:"):
            sources.add(str(source))
    return by_target


def _entry(target: str, sources: set[str]) -> str:
    return f"{target}: {', '.join(sorted(sources))}"


def _kind(excel: set[str], parser: set[str]) -> str:
    def tables(cols: set[str]) -> set[str]:
        return {c.rsplit(".", 1)[0] for c in cols}

    only_excel = tables(excel - parser)
    only_parser = tables(parser - excel)
    if only_excel and only_excel == only_parser:
        return "renamed source"
    return "different rule"


def _load_excel(path: Path) -> list[dict]:
    """Load Excel mapping sheet. Expects columns: source, target, job."""
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(h).lower().strip() for h in rows[0]]
    return [dict(zip(headers, row)) for row in rows[1:] if any(row)]
