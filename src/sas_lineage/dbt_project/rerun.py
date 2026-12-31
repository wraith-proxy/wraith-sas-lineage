"""Writing a project on top of an earlier run without losing anyone's work.

`sas_dbt_record.json` holds the hash of each file as `sas-dbt` wrote it. A
file is replaced or removed only while it still matches, so whatever a
person edited, or a file that was there before the first run, stays.
"""

from __future__ import annotations

import difflib
import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from sas_lineage.secrets import KnownPasswords

RECORD = "sas_dbt_record.json"
REPORT = "report.md"
OTHER_REPORT = "sas_dbt_report.md"
OLD_RECORD = "sas_dbt_record.old.json"
REPORT_TITLE = "# sas-dbt report"
VERSION = 1
PROTECTED = frozenset({"sas_check", "target", "logs", "dbt_packages"})
DIFF_LINES = 30


@dataclass
class Kept:
    """A file left as it is, and what `sas-dbt` would have put there.

    The diff says how the file would have differed from the new output.
    """

    path: str
    diff: str = ""
    sas_changed: bool = False


@dataclass
class Settled:
    """What a run did to files that were already there.

    Each list records one kind of change, so the report can name them.
    """

    edited: list[Kept] = field(default_factory=list)
    foreign: list[Kept] = field(default_factory=list)
    orphans: list[Kept] = field(default_factory=list)
    shadowed: list[tuple[str, str]] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unsafe: list[str] = field(default_factory=list)
    record_unusable: bool = False
    written: int = 0
    report_name: str | None = REPORT

    @property
    def count(self) -> int:
        """Count the files that need a person's attention.

        Returns:
            The number of edited, foreign, orphan, shadowed and unsafe files.
        """
        return (
            len(self.edited)
            + len(self.foreign)
            + len(self.orphans)
            + len(self.shadowed)
            + len(self.unsafe)
        )

    @property
    def kept(self) -> int:
        """Count the files on disk that this run left as they were.

        These are files that the run had a use for the path of.

        Returns:
            The number of edited, foreign and orphan files.
        """
        return len(self.edited) + len(self.foreign) + len(self.orphans)


@dataclass
class Record:
    """What `sas-dbt` wrote last time, by path and hash.

    Attributes:
        files: The hash of each file as it was last written.
        folders: The folders that `sas-dbt` created.
        pending: The hash of each file a run was writing when it stopped.
        unusable: True when the record exists but cannot be read.
    """

    files: dict[str, str] = field(default_factory=dict)
    folders: set[str] = field(default_factory=set)
    pending: dict[str, str] = field(default_factory=dict)
    unusable: bool = False

    def ours(self, path: str) -> set[str]:
        """Return the hashes that `sas-dbt` may have written at a path.

        Args:
            path: The project path of the file.

        Returns:
            The recorded and pending hashes of the path, without empty ones.
        """
        return {h for h in (self.files.get(path), self.pending.get(path)) if h}

    def knows(self, path: str) -> bool:
        """Return whether the record has any entry for a path.

        Args:
            path: The project path of the file.

        Returns:
            True when the path is recorded or pending.
        """
        return path in self.files or path in self.pending


def digest(data: bytes) -> str:
    """Return the SHA-256 hash of a file, ignoring line-ending differences.

    Line endings git changes on Windows are not part of the hash.

    Args:
        data: The bytes of the file.

    Returns:
        The hexadecimal hash of the file with CRLF read as LF.
    """
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def put(path: Path, data: bytes) -> None:
    """Replace a file with new bytes through a temporary file beside it.

    Write beside the target, then rename: a stopped run leaves a whole
    file or the old one.

    Args:
        path: The file to replace.
        data: The new contents of the file.
    """
    temp = path.with_name(f".{path.name}.sas-dbt-tmp")
    try:
        temp.write_bytes(data)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


NONE_KNOWN = KnownPasswords("")


def settle(
    output: Path, files: dict[str, str], known: KnownPasswords = NONE_KNOWN
) -> Settled:
    """Write the project files into a folder, keeping anyone's own work.

    Write `files` into `output` (all but the report) where that is safe,
    passwords blanked.

    Args:
        output: The folder to write the project into.
        files: The text of each project file, by path.
        known: The passwords to blank out of the text.

    Returns:
        What the run wrote, kept, removed and could not write.
    """
    return _Run(output, files, known).go()


def report_name(output: Path) -> str | None:
    """Return the file name for the report in a folder.

    Where the report goes: `report.md` unless a person's file or folder
    is there, then `sas_dbt_report.md`; `None` when both are taken.

    Args:
        output: The folder that will hold the report.

    Returns:
        The report's file name, or None when both names are taken.
    """
    for name in (REPORT, OTHER_REPORT):
        path = output / name
        if not path.exists() and not path.is_symlink():
            return name
        if _is_our_report(path):
            return name
    return None


def _is_our_report(path: Path) -> bool:
    """Return whether a file is a report that `sas-dbt` wrote.

    Args:
        path: The file to check.

    Returns:
        True when the first line of the file is the report title.
    """
    if path.is_symlink() or not path.is_file():
        return False
    try:
        with path.open("rb") as handle:
            first = handle.readline(200)
    except OSError:
        return False
    return first.decode(errors="replace").strip() == REPORT_TITLE


class _Run:
    """One write of a project into a folder, from classifying to saving.

    Each file is sorted into write, keep or remove, then the changes are
    applied and the record is saved.
    """

    def __init__(
        self, output: Path, files: dict[str, str], known: KnownPasswords
    ) -> None:
        """Prepare a run: the wanted files, hashes and the record on disk.

        Args:
            output: The folder to write the project into.
            files: The text of each project file, by path.
            known: The passwords to blank out of the text.
        """
        self.output = output
        self.root = output.resolve()
        self.want = {
            path: known.blank(text).encode()
            for path, text in files.items()
            if path not in (REPORT, OTHER_REPORT, RECORD)
        }
        self.hash = {p: digest(d) for p, d in self.want.items()}
        self.record = _load(output)
        self.result = Settled(
            record_unusable=self.record.unusable,
            report_name=report_name(output),
        )
        self.write: list[str] = []
        self.remove: list[str] = []
        self.keep: dict[str, str] = {}

    def go(self) -> Settled:
        """Run every step of the write and return what was done.

        Returns:
            What the run wrote, kept, removed and could not write.
        """
        self._keep_unusable_record()
        self._classify()
        self._unwanted()
        self._shadow()
        self._apply()
        return self.result

    def _keep_unusable_record(self) -> None:
        """Move a record of a later version aside, if one is there.

        A record of a later version is not ours to replace.
        """
        path = self.output / RECORD
        if self.record.unusable and path.is_file() and not path.is_symlink():
            os.replace(path, self.output / OLD_RECORD)

    def _safe(self, path: str) -> bool:
        """Return whether a project path can be written inside the folder.

        Args:
            path: The project path, relative to the folder.

        Returns:
            True when the path is inside the folder, is not protected, and
            crosses no link or file.
        """
        parts = Path(path).parts
        if not parts or Path(path).is_absolute() or ".." in parts:
            return False
        if parts[0] in PROTECTED or path in (RECORD, REPORT, OTHER_REPORT):
            return False
        here = self.output
        for number, part in enumerate(parts, 1):
            here = here / part
            if here.is_symlink():
                return False
            if number < len(parts) and here.exists() and not here.is_dir():
                return False
        return here.resolve().is_relative_to(self.root) and not here.is_dir()

    def _disk(self, path: str) -> str | None:
        """Return the hash of a file on disk.

        Args:
            path: The project path, relative to the folder.

        Returns:
            The hash of the file, or None when it is not there.
        """
        target = self.output / path
        return digest(target.read_bytes()) if target.exists() else None

    def _classify(self) -> None:
        """Sort each wanted file into write, keep or leave the person's.

        Each wanted file is written, left as it is, or kept as the person's.
        """
        for path in sorted(self.want):
            if not self._safe(path):
                self.result.unsafe.append(path)
                continue
            disk = self._disk(path)
            if disk is None:
                self.write.append(path)
            elif disk == self.hash[path]:
                self.keep[path] = "same"
            elif disk in self.record.ours(path):
                self.write.append(path)
            else:
                self._left(path)

    def _left(self, path: str) -> None:
        """Keep a file on disk that differs from what would be written.

        Args:
            path: The project path of the file that is kept.
        """
        kept = Kept(path, self._diff(path))
        if self.record.knows(path):
            old = self.record.files.get(path)
            kept.sas_changed = old is not None and old != self.hash[path]
            self.result.edited.append(kept)
            self.keep[path] = "edited"
        else:
            self.result.foreign.append(kept)
            self.keep[path] = "foreign"

    def _diff(self, path: str) -> str:
        """Return the diff between the file on disk and the one to write.

        Args:
            path: The project path of the file.

        Returns:
            The unified diff, cut to a fixed number of lines.
        """
        mine = (self.output / path).read_bytes().decode(errors="replace")
        lines = difflib.unified_diff(
            mine.replace("\r\n", "\n").splitlines(),
            self.want[path].decode().splitlines(),
            "on disk",
            "would write",
            lineterm="",
        )
        shown = list(lines)
        extra = len(shown) - DIFF_LINES
        if extra > 0:
            shown = [*shown[:DIFF_LINES], f"... and {extra} more lines"]
        return "\n".join(shown)

    def _unwanted(self) -> None:
        """Remove files written before and not needed now.

        A file that a person has edited, or that was not written by a run,
        is kept and reported as an orphan instead.
        """
        for path in sorted(self.record.files):
            if path in self.want:
                continue
            if not self._safe(path):
                self.result.unsafe.append(path)
                continue
            disk = self._disk(path)
            if disk is None:
                continue
            if disk in self.record.ours(path):
                self.remove.append(path)
            else:
                self.result.orphans.append(Kept(path))
                self.keep[path] = "orphan"

    def _shadow(self) -> None:
        """Drop our model when a person's model of the same name exists.

        dbt stops on two models of one name: a person's model at another
        path wins over ours.
        """
        gone = set(self.remove)
        theirs: dict[str, list[str]] = {}
        for found in sorted((self.output / "models").rglob("*.sql")):
            path = found.relative_to(self.output).as_posix()
            persons = self.keep.get(path) in ("foreign", "edited", "orphan")
            if path in gone or not self._safe(path):
                continue
            if persons or path not in self.want:
                theirs.setdefault(found.stem, []).append(path)
        for path in sorted(self.want):
            if not path.endswith(".sql") or self.keep.get(path) in (
                "foreign",
                "edited",
            ):
                continue
            other = [
                p
                for p in theirs.get(Path(path).stem, [])
                if p != path and path.startswith("models/")
            ]
            if not other:
                continue
            self.result.shadowed.append((path, other[0]))
            companion = path.removesuffix(".sql") + ".yml"
            for gone_path in (path, companion):
                if gone_path not in self.want:
                    continue
                if gone_path in self.write:
                    self.write.remove(gone_path)
                if (
                    self.record.knows(gone_path)
                    and (self.output / gone_path).exists()
                ):
                    self.remove.append(gone_path)
                self.keep.pop(gone_path, None)
                self.want.pop(gone_path)
                self.hash.pop(gone_path)

    def _apply(self) -> None:
        """Write, remove and save the files the run decided on.

        Writes go first, then removals, then empty folders are cleaned and
        the record is saved.
        """
        pending = {p: self.hash[p] for p in self.write}
        if pending or self.remove:
            self._save({**self.record.files}, self.record.folders, pending)
        made = set(self.record.folders)
        for path in self.write:
            target = self.output / path
            for folder in reversed(target.relative_to(self.output).parents):
                here = self.output / folder
                if folder != Path(".") and not here.exists():
                    made.add(folder.as_posix())
            target.parent.mkdir(parents=True, exist_ok=True)
            put(target, self.want[path])
            self.result.written += 1
        for path in self.remove:
            (self.output / path).unlink()
            self.result.removed.append(path)
        made = self._empty_folders(made)
        files = {
            p: self.hash[p]
            for p in self.want
            if p in self.write or self.keep.get(p) == "same"
        }
        for path, state in self.keep.items():
            if state in ("edited", "orphan"):
                files[path] = (
                    self.record.files.get(path) or self.record.pending[path]
                )
        self._save(files, made, {})

    def _empty_folders(self, folders: set[str]) -> set[str]:
        """Remove the folders that are empty and that this run made.

        Args:
            folders: The folders that this run or an earlier one made.

        Returns:
            The folders that were kept because they still hold something.
        """
        left = set()
        for folder in sorted(folders, key=lambda f: -len(Path(f).parts)):
            here = self.output / folder
            if not here.is_dir():
                continue
            if self._safe(folder + "/x") and not any(here.iterdir()):
                here.rmdir()
            else:
                left.add(folder)
        return left

    def _save(
        self, files: dict[str, str], folders: set[str], pending: dict[str, str]
    ) -> None:
        """Write the record of the project to disk.

        Args:
            files: The hash of each file the record keeps.
            folders: The folders the record keeps.
            pending: The hash of each file that is being written now.
        """
        body = {
            "version": VERSION,
            "files": dict(sorted(files.items())),
            "folders": sorted(folders),
            **({"pending": dict(sorted(pending.items()))} if pending else {}),
        }
        self.output.mkdir(parents=True, exist_ok=True)
        put(
            self.output / RECORD,
            (json.dumps(body, indent=2) + "\n").encode(),
        )


def _load(output: Path) -> Record:
    """Read the record of the last run from a folder.

    Args:
        output: The folder that holds the record.

    Returns:
        The record, or an unusable record when the file cannot be read.

    Raises:
        ValueError: Never raised out of this function. A record of another
            version or of the wrong shape gives an unusable record instead.
    """
    path = output / RECORD
    if not path.is_file() or path.is_symlink():
        return Record(unusable=path.exists() or path.is_symlink())
    try:
        body = json.loads(path.read_text())
        if body["version"] != VERSION:
            raise ValueError("another version")
        record = Record(
            files=_strings(body["files"]),
            folders=set(_names(body.get("folders", []))),
            pending=_strings(body.get("pending", {})),
        )
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return Record(unusable=True)
    return record


def _strings(value: object) -> dict[str, str]:
    """Check that a value is a map of text to text.

    Args:
        value: The value read from the record.

    Returns:
        The same value, typed as a map of text.

    Raises:
        ValueError: When the value is not a map of text to text.
    """
    if not isinstance(value, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in value.items()
    ):
        raise ValueError("not a map of text")
    return value


def _names(value: object) -> list[str]:
    """Check that a value is a list of text.

    Args:
        value: The value read from the record.

    Returns:
        The same value, typed as a list of text.

    Raises:
        ValueError: When the value is not a list of text.
    """
    if not isinstance(value, list) or not all(
        isinstance(i, str) for i in value
    ):
        raise ValueError("not a list of text")
    return value
