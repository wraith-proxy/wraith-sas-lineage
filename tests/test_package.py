"""The sdist and wheel that a release would upload.

The build input is a copy of the files git tracks, as they are in the
working tree, plus decoys. The result is then the same on a clean CI
clone and on a checkout with stray files lying around.
"""

import os
import shutil
import subprocess
import sys
import tarfile
from html.parser import HTMLParser
from pathlib import Path

import markdown
import pytest

_ROOT = Path(__file__).parents[1]

_DECOYS = (
    # ignored by git
    ".env",
    "src/sas_lineage/.env",
    "src/sas_lineage/stray.sas",
    "src/sas_lineage/__pycache__/stray.pyc",
    # untracked, and no ignore rule covers them
    "notes.txt",
    "docs/draft.md",
    "tests/test_draft.py",
)


def _tracked() -> list[str]:
    listing = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=_ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [name for name in listing.split("\0") if (_ROOT / name).is_file()]


def _build(work: Path, mtime: int, mode: int) -> list[Path]:
    """Build a fresh copy whose files carry ``mtime`` and ``mode``."""
    source = work / "source"
    for name in (*_tracked(), *_DECOYS):
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if name in _DECOYS:
            target.write_text("decoy\n")
        else:
            shutil.copyfile(_ROOT / name, target)
        target.chmod(mode)
        os.utime(target, (mtime, mtime))
    built = subprocess.run(
        ["uv", "build", "--out-dir", str(work / "dist")],
        cwd=source,
        capture_output=True,
        text=True,
    )
    assert built.returncode == 0, built.stderr
    return sorted(
        [*work.glob("dist/*.tar.gz"), *work.glob("dist/*.whl")],
    )


@pytest.fixture(scope="module")
def distributions(tmp_path_factory) -> list[Path]:
    return _build(tmp_path_factory.mktemp("package"), 1_600_000_000, 0o644)


def test_metadata_is_accepted_by_the_index(distributions):
    assert len(distributions) == 2
    checked = subprocess.run(
        [sys.executable, "-m", "twine", "check", "--strict", *distributions],
        capture_output=True,
        text=True,
    )
    assert checked.returncode == 0, checked.stdout + checked.stderr


def test_sdist_holds_only_tracked_files(distributions):
    (sdist,) = [p for p in distributions if p.name.endswith(".tar.gz")]
    with tarfile.open(sdist) as archive:
        members = {name.split("/", 1)[1] for name in archive.getnames()}
    assert members - set(_tracked()) - {"PKG-INFO"} == set()


def test_rebuilding_gives_identical_files(distributions, tmp_path):
    rebuilt = _build(tmp_path, 1_700_000_000, 0o600)
    assert [p.name for p in rebuilt] == [p.name for p in distributions]
    for first, second in zip(distributions, rebuilt):
        assert first.read_bytes() == second.read_bytes(), first.name


class _Targets(HTMLParser):
    """Every ``href`` and ``src`` of a page."""

    def __init__(self) -> None:
        super().__init__()
        self.found: list[str] = []

    def handle_starttag(self, tag, attrs):
        self.found += [v or "" for k, v in attrs if k in ("href", "src")]


def test_readme_has_no_relative_link():
    # The package index shows the README with none of the repo beside it.
    page = _Targets()
    text = (_ROOT / "README.md").read_text(encoding="utf-8")
    page.feed(markdown.markdown(text, extensions=["extra"]))
    assert page.found
    absolute = ("https://", "http://", "mailto:", "#")
    assert [t for t in page.found if not t.startswith(absolute)] == []
