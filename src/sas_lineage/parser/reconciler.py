"""Reconciler: compares parser output against manual Excel mappings.

Excel never overwrites parser output. Mismatches are flagged for human
review. No workbook outranks another: each is reconciled against the
parser on its own, and workbooks that disagree with each other are
reported separately.
"""

from __future__ import annotations

import zipfile
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from openpyxl.utils.exceptions import InvalidFileException

from sas_lineage.models import ReconciliationResult

if TYPE_CHECKING:
    from openpyxl import Workbook

# The one built-in workbook layout: a sheet is a mapping sheet when its
# header row holds all three of these.
SOURCE, TARGET, JOB = "source", "target", "job"

_Key = tuple[str, str]  # (job, target)


def reconcile(
    parser_hops: Iterable[tuple[str, str, str]],
    excel_paths: Iterable[Path],
    known_jobs: Iterable[str] = (),
) -> ReconciliationResult:
    """Compare parser (job, source, target) column hops to Excel mappings.

    excel_paths: .xlsx files and folders of them. Each workbook's mapping
    sheet is the first whose headers hold source, target and job. The
    workbook belongs to the jobs named in its job column that are known
    (a parser hop's job or one of known_jobs); only those jobs are
    compared. Per (job, target):

    - mismatches: both sides know the target but disagree on its sources;
      "renamed source" when the differing sources sit in the same tables,
      else "different rule".
    - parser_only: the parser builds a target the workbook has no row for.
    - excel_only: the workbook lists a target the parser did not build.

    Each entry names every workbook and sheet that raised it.
    workbook_conflicts lists (job, target) pairs two workbooks give
    different sources. A workbook with no mapping sheet or no known job
    lands in unmatched_workbooks. Nothing here raises on bad data.

    A workbook row with no source (a generated column) or a FILE: source
    (the parser models no file columns) names a target but no pair, so it
    is never compared.

    Args:
        parser_hops: The (job, source, target) column hops the parser found.
        excel_paths: Workbook files, or folders of workbooks, to compare.
        known_jobs: Jobs to compare even where no parser hop names them.

    Returns:
        The matches, mismatches, parser-only and Excel-only entries, the
        workbook conflicts, and the workbooks that were not matched.
    """
    paths = _expand(excel_paths)
    if not paths:
        return ReconciliationResult(excel_supplied=False)

    parser: dict[_Key, set[str]] = {}
    jobs = {_norm(j) for j in known_jobs}
    for job, source, target in parser_hops:
        jobs.add(_norm(job))
        _add(parser, (_norm(job), str(target)), source)

    result = ReconciliationResult(excel_supplied=True)
    mismatches: dict[_Key, dict] = {}
    parser_only: dict[_Key, dict] = {}
    excel_only: dict[_Key, dict] = {}
    claims: dict[_Key, list[dict]] = {}

    for path in paths:
        try:
            sheets, rows = _read_mapping(path)
        except _UNREADABLE:
            result.unmatched_workbooks.append(
                {"workbook": path.name, "reason": "unreadable"}
            )
            continue
        if not sheets:
            result.unmatched_workbooks.append(
                {
                    "workbook": path.name,
                    "reason": "no_matching_sheet",
                    "sheets": _sheet_titles(path),
                }
            )
            continue
        excel: dict[_Key, set[str]] = {}
        for source, target, job in rows:
            if job and target:
                _add(excel, (_norm(job), str(target)), source)
        listed = sorted({k[0] for k in excel})
        covered = {j for j in listed if j in jobs}
        if not covered:
            result.unmatched_workbooks.append(
                {
                    "workbook": path.name,
                    "reason": "no_known_job",
                    "jobs": listed,
                }
            )
            continue

        ref = {"workbook": path.name, "sheet": sheets[0]}
        matches = 0
        for key in sorted(k for k in parser if k[0] in covered):
            if key not in excel:
                _entry(parser_only, key, parser=parser[key]).append(ref)
            elif parser[key] == excel[key]:
                matches += len(parser[key])
            elif excel[key]:
                kind = _kind(excel[key], parser[key])
                _entry(mismatches, key, parser=parser[key]).append(
                    {**ref, "kind": kind, "sources": sorted(excel[key])}
                )
        for key in sorted(excel):
            if excel[key]:
                claim = {**ref, "sources": sorted(excel[key])}
                claims.setdefault(key, []).append(claim)
                if key not in parser:
                    _entry(excel_only, key).append(claim)
        result.matches += matches
        result.workbooks.append(
            {
                "workbook": path.name,
                "sheet": sheets[0],
                "sheets": sheets,
                "jobs": sorted(covered),
                "unknown_jobs": [j for j in listed if j not in jobs],
                "matches": matches,
            }
        )

    for key, entry in mismatches.items():
        kinds = {w["workbook"]: w["kind"] for w in entry["workbooks"]}
        entry["workbooks"] = [
            {**c, "kind": kinds.get(c["workbook"], "match")}
            for c in claims[key]
        ]
    result.mismatches = _ordered(mismatches)
    result.parser_only = _ordered(parser_only)
    result.excel_only = _ordered(excel_only)
    result.workbook_conflicts = [
        {"job": job, "target": target, "workbooks": refs}
        for (job, target), refs in sorted(claims.items())
        if len({tuple(r["sources"]) for r in refs}) > 1
    ]
    return result


def _norm(job: object) -> str:
    """Upper-cases and trims a job name, so that names from both sides match.

    Args:
        job: The job name, as the parser or a workbook gives it.

    Returns:
        The normalised job name.
    """
    return str(job).strip().upper()


def _add(by_key: dict[_Key, set[str]], key: _Key, source: str | None) -> None:
    """Adds a source to a key, unless it is missing or a FILE: source.

    Args:
        by_key: The sources of each (job, target) key, which is changed.
        key: The (job, target) key to add the source to.
        source: The source column, or None where the row gives none.
    """
    sources = by_key.setdefault(key, set())
    if source and not str(source).upper().startswith("FILE:"):
        sources.add(str(source))


def _entry(
    bucket: dict[_Key, dict[str, object]], key: _Key, **extra: set[str]
) -> list[dict[str, object]]:
    """The workbooks list of a (job, target) entry, made where it is new.

    Args:
        bucket: The entries by (job, target) key, which may gain one.
        key: The (job, target) key of the entry.
        **extra: The sets to record on a new entry, as sorted lists.

    Returns:
        The list of workbooks that raised the entry, which is changed.
    """
    entry = bucket.setdefault(
        key,
        {
            "job": key[0],
            "target": key[1],
            **{k: sorted(v) for k, v in extra.items()},
            "workbooks": [],
        },
    )
    return entry["workbooks"]


def _ordered(
    bucket: dict[_Key, dict[str, object]],
) -> list[dict[str, object]]:
    """The entries of a bucket, sorted by their (job, target) key.

    Args:
        bucket: The entries by (job, target) key.

    Returns:
        The entries in key order.
    """
    return [bucket[k] for k in sorted(bucket)]


def _kind(excel: set[str], parser: set[str]) -> str:
    """Names how a workbook's sources differ from the parser's.

    Args:
        excel: The sources the workbook gives for a target.
        parser: The sources the parser gives for it.

    Returns:
        "renamed source" where the differing columns sit in the same tables,
        else "different rule".
    """

    def tables(cols: set[str]) -> set[str]:
        """The tables that the columns belong to.

        Args:
            cols: The columns, each written as table.column.

        Returns:
            The table part of each column.
        """
        return {c.rsplit(".", 1)[0] for c in cols}

    only_excel = tables(excel - parser)
    only_parser = tables(parser - excel)
    if only_excel and only_excel == only_parser:
        return "renamed source"
    return "different rule"


def _expand(paths: Iterable[Path]) -> list[Path]:
    """Workbook files from files and folders: sorted, each once.

    Args:
        paths: Workbook files, or folders of workbooks.

    Returns:
        The workbook files that exist, in order, without repeats.
    """
    found: dict[Path, None] = {}
    for path in paths:
        if path.is_dir():
            for child in sorted(path.glob("*.xlsx")):
                if not child.name.startswith("~$"):
                    found[child.resolve()] = None
        elif path.exists():
            found[path.resolve()] = None
    return list(found)


_UNREADABLE = (zipfile.BadZipFile, OSError, KeyError, InvalidFileException)


def _open(path: Path) -> Workbook:
    """Opens a workbook read only, with the values its formulas last gave.

    openpyxl is imported here, so that importing this module stays cheap.

    Args:
        path: The workbook file.

    Returns:
        The open workbook.
    """
    import openpyxl

    return openpyxl.load_workbook(path, read_only=True, data_only=True)


def _sheet_titles(path: Path) -> list[str]:
    """The names of the sheets of a workbook.

    Args:
        path: The workbook file.

    Returns:
        The sheet names, in workbook order.
    """
    return list(_open(path).sheetnames)


def _read_mapping(
    path: Path,
) -> tuple[list[str], list[tuple[str | None, str | None, str | None]]]:
    """Matching sheet names, and the first one's (source, target, job).

    Args:
        path: The workbook file.

    Returns:
        The names of the sheets whose header holds source, target and job,
        and the (source, target, job) cells of the first of them, below
        its header row.
    """
    sheets: list[str] = []
    rows: list = []
    for ws in _open(path).worksheets:
        grid = list(ws.iter_rows(values_only=True))
        if not grid:
            continue
        headers = [str(h).lower().strip() for h in grid[0]]
        if not {SOURCE, TARGET, JOB} <= set(headers):
            continue
        sheets.append(ws.title)
        if len(sheets) == 1:
            at = [headers.index(h) for h in (SOURCE, TARGET, JOB)]
            rows = [tuple(row[i] for i in at) for row in grid[1:] if any(row)]
    return sheets, rows
