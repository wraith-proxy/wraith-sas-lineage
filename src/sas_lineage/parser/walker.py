"""Walk the deployed code directory and pair each job with its log."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from sas_lineage.ids import job_id


@dataclass
class JobPair:
    """Holds one job's code file and its optional log file."""

    name: str
    code_path: Path
    log_path: Path | None  # None when log is missing


def relative_path(path: Path, code_dir: Path | None) -> str:
    """A program's path as the Provenance states it.

    Args:
        path: The file.
        code_dir: The folder of the code; None where there is none.

    Returns:
        The path below `code_dir`; without one, the file's name.
    """
    return path.relative_to(code_dir).as_posix() if code_dir else path.name


def walk_pairs(code_dir: Path, log_dir: Path | None) -> Iterator[JobPair]:
    """Pairs each .sas file under a folder with its log.

    Args:
        code_dir: Folder searched recursively for .sas files.
        log_dir: Folder holding the logs, or None to pair no logs.

    Yields:
        One JobPair per .sas file, in sorted path order.
    """
    for sas_path in sorted(code_dir.rglob("*.sas")):
        log_path = None
        if log_dir is not None:
            relative = sas_path.relative_to(code_dir)
            log_path = _find_log((log_dir / relative).with_suffix(".log"))
        yield JobPair(
            name=sas_path.stem, code_path=sas_path, log_path=log_path
        )


def duplicate_jobs(pairs: list[JobPair]) -> dict[str, list[Path]]:
    """Finds job ids claimed by more than one code file.

    Both files run; the provenance keeps the later one in walk order.

    Args:
        pairs: Pairs to group, as produced by walk_pairs.

    Returns:
        Mapping from each duplicated job id to all its code paths.
    """
    by_id: dict[str, list[Path]] = {}
    for pair in pairs:
        by_id.setdefault(job_id(pair.name), []).append(pair.code_path)
    return {i: paths for i, paths in by_id.items() if len(paths) > 1}


# Batch logs default to JOB_#Y.#m.#d_#H.#M.#s.log; zero-padded, so the
# newest sorts last.
_STAMP = re.compile(r"\d{4}\.\d{2}\.\d{2}_\d{2}\.\d{2}\.\d{2}")


def _find_log(exact: Path) -> Path | None:
    """Finds the log for a job, preferring the exact file name.

    When the exact file is absent, falls back to the newest JOB_<timestamp>.log
    beside it.

    Args:
        exact: Expected path of the job's log, JOB.log in its folder.

    Returns:
        The exact log if present, else the newest stamped log, or None.
    """
    if exact.exists():
        return exact
    if not exact.parent.is_dir():
        return None
    prefix = exact.stem + "_"
    stamped = sorted(
        p
        for p in exact.parent.glob(f"{exact.stem}_*.log")
        if _STAMP.fullmatch(p.stem[len(prefix) :])
    )
    return stamped[-1] if stamped else None


find_log = _find_log
