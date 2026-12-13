"""Walk the deployed code directory and pair each job with its log."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


@dataclass
class JobPair:
    name: str
    code_path: Path
    log_path: Path | None  # None when log is missing


def walk_pairs(code_dir: Path, log_dir: Path | None) -> Iterator[JobPair]:
    """Yield one JobPair per .sas file found under code_dir."""
    for sas_path in sorted(code_dir.rglob("*.sas")):
        log_path = None
        if log_dir is not None:
            relative = sas_path.relative_to(code_dir)
            log_path = _find_log((log_dir / relative).with_suffix(".log"))
        yield JobPair(
            name=sas_path.stem, code_path=sas_path, log_path=log_path
        )


# Batch logs default to JOB_#Y.#m.#d_#H.#M.#s.log; zero-padded, so the
# newest sorts last.
_STAMP = re.compile(r"\d{4}\.\d{2}\.\d{2}_\d{2}\.\d{2}\.\d{2}")


def _find_log(exact: Path) -> Path | None:
    """JOB.log if present, else the newest JOB_<timestamp>.log beside it."""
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
