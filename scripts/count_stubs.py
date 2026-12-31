"""Count the Stubs of `sas-dbt` by reason on the public borrowed programs.

Run it as `uv run python scripts/count_stubs.py`. Reasons that differ only
in the names, numbers or code of the program they came from count as one.
Names of SAS functions and procedures are kept: they say what to fix.
"""

import re
import tempfile
from collections import Counter
from pathlib import Path

from sas_lineage.dbt_project.cli import convert

BORROWED = Path(__file__).parents[1] / "tests" / "fixtures" / "borrowed"

NAMES = (
    (r" \(lines? [\d, to]+\)", ""),
    (r"`(\S+)\s[^`]*`", r"`\1 ...`"),
    (r"&+\w+", "&x"),
    (r"(?<![\w%])%\w+(?= is found nowhere)", "%x"),
    (r"\b(data|base)=[\w.]+", r"\1=x"),
    (r"(?<=before this step orders )\S+", "x"),
    (r"\b\w+(?= is (read before|set, so))", "x"),
    (r"(?<=before )\w+(?= is set)", "x"),
    (r"(?<![\w&])\d+\b", "N"),
)


def grouped(reason: str) -> str:
    for pattern, instead in NAMES:
        reason = re.sub(pattern, instead, reason)
    return " ".join(reason.split())


def main() -> None:
    reasons: Counter[str] = Counter()
    skipped = 0
    for folder in sorted(p for p in BORROWED.iterdir() if p.is_dir()):
        with tempfile.TemporaryDirectory() as out:
            plan = convert(folder, Path(out) / "project", echo=lambda t: None)
        print(
            f"{folder.name}: {len(plan.stubs)} Stubs, "
            f"{len(plan.skipped)} steps skipped"
        )
        reasons.update(grouped(stub.reason) for stub in plan.stubs)
        skipped += len(plan.skipped)
    print(f"all: {reasons.total()} Stubs, {skipped} steps skipped")
    for reason, count in sorted(reasons.items(), key=lambda r: (-r[1], r[0])):
        print(f"{count:4}  {reason}")


if __name__ == "__main__":
    main()
