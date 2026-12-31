"""Macros kept in other files: found, followed, and some kept as dbt macros.

A `%include` with a quoted path is read from the program's folder, the code
folder or a `--macro-dir`; a full path of another machine is read as the
`--macro-dir` file of that name, and so, for lineage only, is a path with a
macro variable whose value is not known where the file name is written whole.
A macro the program does not define is searched for in the macro folders, in
the order given, first match wins.

A macro from a macro folder becomes a dbt macro only when its body, with
its own `%let`, `%local` and `%global` statements removed, holds no `;`,
`%if` or `%do` and the translator reads it as one SQL expression. The
program is read twice, once with such calls written out (the truth) and
once with each as a call of a placeholder function; the second is kept only
when every step is the same as the first once each call is replaced by the
macro's SQL. Anything else is worked out in place.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import takewhile
from pathlib import Path

from sqlglot import exp

from sas_lineage.macro_words import is_sas_own, nothing_supplied
from sas_lineage.translator import macros, sas_functions
from sas_lineage.translator.sas_functions import FUNCTIONS, Function
from sas_lineage.translator.steps import Program, Step, Stub

PROBE = "pmark_"
PREFIX = "macro_"
OWN_STATEMENTS = re.compile(r"%(?:let|local|global)\b[^;]*;", re.I)
COMMENTS = re.compile(r"/\*.*?\*/|(?:^|;)\s*\*[^;]*;", re.S)
DEFINITION = re.compile(rf"%macro\s+({macros.NAME})", re.I)
_EDGE = re.compile(r"%(macro|mend)\b", re.I)
CALLED = re.compile(rf"%({macros.NAME})")
INCLUDED = re.compile(r"%include\s+(['\"])([^'\"&%\n]+)\1", re.I)
# `&folder.init.sas`: the file name is known though the folder is not
# one variable with nothing before it is taken for the folder. No other
# variable may join onto the name
FILE_NAME = re.compile(r"(?:^(?:&+[a-z_]\w*\.)?|[\\/])([^\\/&%]+\.\w+)$", re.I)
# an `%include` whose path holds, or is, macro code
UNLITERAL = re.compile(r"%inc(?:lude)?\b[^;]*[&%]", re.I)
UNKNOWN = re.compile(r"&+[a-z_]", re.I)
QUOTED_PATH = re.compile(r"\s*(['\"])([^'\"&%]+)\1\s*", re.S)
DOUBLE_QUOTED = re.compile(r'\s*"([^"]+)"\s*', re.S)


@dataclass
class Template:
    """A macro worked out once as one SQL expression.

    `tree` has a column named `PROBE + parameter` where each argument goes.
    `text` is the macro file.
    """

    params: tuple[str, ...]
    tree: exp.Expression
    text: str


class NotRead(macros.Unsupported):
    """An unread `%include` or macro call, listing `paths` or `texts`.

    `paths` are the supplied files that could be it. `texts` is the code the
    call might run.
    """

    def __init__(
        self,
        message: str,
        paths: Iterable[Path] = (),
        texts: Iterable[str] = (),
    ) -> None:
        """Creates an error that names its files and texts.

        Args:
            message: the text describing the error.
            paths: the files the error concerns.
            texts: the texts the error concerns.
        """
        super().__init__(message)
        self.paths = list(paths)
        self.texts = list(texts)

    def code(self) -> list[str]:
        """The code that might have run.

        Returns:
            `texts`, then the text of each file of `paths`.

        Raises:
            OSError: A file of `paths` cannot be read.
        """
        return self.texts + [_read(p) for p in self.paths]


class Ambiguous(NotRead):
    """More than one supplied file could be the one an `%include` names."""


class Library:
    """Where shared macros are searched for, and macros kept as dbt macros.

    They are those kept while one program was read.
    """

    def __init__(
        self,
        code_dir: Path | None = None,
        macro_dirs: tuple[Path, ...] = (),
        here: Path | None = None,
        mark: bool = False,
    ) -> None:
        """Creates a library of SAS macros for reading code.

        Args:
            code_dir: the folder of the code being read, if known.
            macro_dirs: the folders that hold macro files.
            here: the folder of the program being read, if known.
            mark: whether the library marks its output.
        """
        self.code_dir = code_dir
        self.macro_dirs = tuple(macro_dirs)
        self.here = here
        self.mark = mark
        self.templates: dict[str, Template | None] = {}
        self.used: dict[str, Template] = {}
        self.index: dict[str, Path] | None = None
        # macros of the index that no search order settles, and the files
        self.clashing: dict[str, list[Path]] = {}
        # every macro-folder file that defines a macro of the index
        self.definers: dict[str, list[Path]] = {}
        # of the job being read, and shared with its copies: where a file
        # matched by name is read, and the `%include`s that several fit
        self.by_name: list[tuple[str, int, str]] = []
        # keyed by line and `as_written` of the statement, or `%macro`
        self.not_read: dict[tuple[int, str], NotRead] = {}
        # the program whose statements are read; None for a probe
        self.reads: str | None = None

    def unread(self) -> Library:
        """A fresh library with nothing read, sharing name notes.

        Its name matches and unread-file notes are the same lists as this
        one's, so both record into them.

        Returns:
            a new library that has read no macros, sharing this library's notes
            of files matched by name.
        """
        found = Library(self.code_dir, self.macro_dirs)
        found.by_name, found.not_read = self.by_name, self.not_read
        return found

    def for_program(self, file: str) -> Library:
        """A copy of this library set up for one program.

        Args:
            file: the program's file, relative to the code folder.

        Returns:
            a copy placed in the program's folder, with no macro templates used
            yet.
        """
        here = self.code_dir / file if self.code_dir else None
        found = copy.copy(self)
        found.here = here.parent if here else None
        found.used = {}
        return found

    def marking(self) -> Library:
        """A copy of this library with marking turned on.

        Returns:
            a copy with marking turned on and no macro templates used yet.
        """
        found = copy.copy(self)
        found.mark = True
        found.used = {}
        return found

    def macro_file(
        self, name: str, pass_unreadable: bool = False
    ) -> Path | None:
        """Finds the file that defines a macro of a name.

        Args:
            name: the macro name to look up.
            pass_unreadable: whether to skip files that cannot be read while
                the index is built.

        Returns:
            the path of the file that defines the macro, or None when no
            indexed file does.
        """
        if self.index is None:
            self._build_index(pass_unreadable)
        return self.index.get(name)

    def _build_index(self, pass_unreadable: bool) -> None:
        """Settles the file each macro of the macro folders is read from.

        SAS searches the autocall libraries in order for the member of the
        macro's own name, so that file wins wherever it is. Without one, the
        first folder that defines the macro does, and its files must agree.

        Args:
            pass_unreadable: Whether a file that cannot be read is skipped.

        Raises:
            OSError: A file cannot be read and is not to be skipped.
        """
        self.index, self.clashing, self.definers = {}, {}, {}
        scans = [
            (folder, self._scan(folder, pass_unreadable))
            for folder in self.macro_dirs
        ]
        defines = {
            (path, found.lower())
            for _, texts in scans
            for path, text in texts.items()
            for found in DEFINITION.findall(text)
        }
        for name in {name for _, name in defines}:
            member = f"{name}.sas"
            for folder, texts in scans:
                ranked = [p for p in texts if p.name.lower() == member]
                if ranked:
                    if folder / member in ranked:
                        ranked = [folder / member]
                    break
            else:
                for folder, texts in scans:
                    ranked = [p for p in texts if (p, name) in defines]
                    if ranked:
                        break
            self.index[name] = ranked[0]
            self.definers[name] = sorted(p for p, n in defines if n == name)
            if len({_definition(texts[p], name) for p in ranked}) > 1:
                self.clashing[name] = ranked

    def _scan(self, folder: Path, pass_unreadable: bool) -> dict[Path, str]:
        """The code of each SAS file of `folder`, without comments.

        Args:
            folder: A macro folder.
            pass_unreadable: Whether a file that cannot be read is skipped.

        Returns:
            The text of each file, by path in path order.

        Raises:
            OSError: A file cannot be read and is not to be skipped.
        """
        texts: dict[Path, str] = {}
        for path in sorted(folder.rglob("*")):
            try:
                if not (
                    path.is_file()
                    and path.suffix.lower() == ".sas"
                    and self.allowed(path)
                ):
                    continue
                texts[path] = COMMENTS.sub(" ", _read(path))
            except OSError:
                if not pass_unreadable:
                    raise
        return texts

    def disputed(self, name: str) -> list[Path]:
        """Files that define one macro in more than one way.

        Among them are the files an unread `%include` could have named, and the
        macro folder file SAS would otherwise run.

        Args:
            name: The macro, in lower case.

        Returns:
            Those files, or none where the `%include`d files do not define
            the macro or one definition can be taken for it.

        Raises:
            OSError: A file that could be the one named cannot be read.
        """
        paths = {p for error in self.not_read.values() for p in error.paths}
        found = {p: _definition(_read(p), name) for p in paths}
        found = {p: code for p, code in found.items() if code}
        own = self.macro_file(name) if found else None
        if own is not None and (code := _definition(_read(own), name)):
            found[own] = code
        return sorted(found) if len(set(found.values())) > 1 else []

    def supplied(self, texts: Iterable[str]) -> Callable[[str], bool]:
        """Tells whether a macro name is given to a program.

        A macro counts as given when the program's texts define it or a macro
        folder does. The texts are the program and the files it uses.

        Args:
            texts: the program's text and the texts of the files it uses.

        Returns:
            a function that takes a macro name and tells whether it is given.
        """
        defined = {
            n.lower()
            for text in texts
            for n in DEFINITION.findall(COMMENTS.sub(" ", text))
        }
        return lambda name: (
            name in defined or self.macro_file(name, True) is not None
        )

    def in_macro_dir(self, path: Path) -> bool:
        """Tells whether a path lies inside a macro folder.

        Args:
            path: the path to check.

        Returns:
            True when the path is inside one of the macro folders.
        """
        return any(d in path.parents for d in self.macro_dirs)

    def include_file(
        self,
        written: str,
        here: Path | None,
        at: tuple[str, int] | None = None,
    ) -> Path | None:
        """Finds the file that an %include statement names.

        The at argument, the program and line that read it, notes a file
        matched by name.

        Args:
            written: the path as the %include statement writes it.
            here: the folder of the program that includes the file, if known.
            at: the program and line of the statement, used when a file is
                matched by name.

        Returns:
            the path of the included file, or None when no file is found.

        Raises:
            NotRead: the file lies outside the program, code and macro folders.
        """
        given = Path(written)
        starts = [here, self.code_dir, *self.macro_dirs]
        candidates = [given] if given.is_absolute() else []
        candidates += [s / given for s in starts if s is not None]
        found = next((c for c in candidates if c.is_file()), None)
        if found is None:
            found = self._same_name(written)
            if found and at:
                self.by_name.append((*at, self._in_folders(found)))
            return found
        if not self.allowed(found):
            raise NotRead(
                f"%include '{written}' is outside the program folder, the "
                "code folder and the macro folders"
            )
        return found

    def _same_name(self, written: str) -> Path | None:
        """Finds the macro-folder file a written path stands for.

        The written path may be a full path from another machine or hold a
        macro variable. Files are matched by name and told apart by their
        folders where those are written.

        Args:
            written: the %include path, which may be from another machine or
                hold a macro variable.

        Returns:
            the matching macro-folder file, or None when none fits.

        Raises:
            Ambiguous: several macro-folder files of that name fit the written
                path alike.
        """
        if UNKNOWN.search(written):  # only the file name is known
            named = FILE_NAME.search(written)
            wanted = [named[1].lower()] if named else []
        elif ANOTHER_MACHINE.match(written):
            wanted = [p for p in re.split(r"[\\/]", written.lower()) if p]
        else:
            return None
        if not wanted:
            return None
        shared: dict[Path, int] = {}
        for folder in self.macro_dirs:
            for path in sorted(folder.rglob("*")):
                parts = [p.lower() for p in path.parts]
                if parts[-1] != wanted[-1] or not path.is_file():
                    continue
                if not self.allowed(path):
                    continue
                pairs = zip(reversed(parts), reversed(wanted))
                shared[path] = len(
                    list(takewhile(lambda p: p[0] == p[1], pairs))
                )
        best = [p for p, n in shared.items() if n == max(shared.values())]
        if len(best) > 1:
            names = ", ".join(sorted(self._in_folders(p) for p in best))
            raise Ambiguous(
                f"%include '{written}' is not read: the macro folders hold "
                f"{len(best)} files of that name that fit it alike: {names}",
                best,
            )
        if not best:
            return None
        return best[0]

    def _in_folders(self, path: Path) -> str:
        """Gives a macro-folder file's path as it is told.

        Args:
            path: a file inside one of the macro folders.

        Returns:
            the path relative to its macro folder, prefixed with the folder
            name when there are several folders, in posix form.
        """
        root = next(d for d in self.macro_dirs if d in path.parents)
        told = path.relative_to(root)
        if len(self.macro_dirs) > 1:
            told = root.name / told
        return told.as_posix()

    def stated_by_name(self, texts: Iterable[str]) -> list[str]:
        """Reads macro-folder files an %include may match by name.

        The files are read to learn passwords from. Nothing is read unless a
        text's %include path holds macro code.

        Args:
            texts: the program texts whose %include paths are checked.

        Returns:
            the text of each readable macro-folder file that such an %include
            may match by name.
        """
        if not any(UNLITERAL.search(text) for text in texts):
            return []
        found = []
        for folder in self.macro_dirs:
            for path in folder.rglob("*"):
                if path.suffix.lower() not in (".sas", ".inc", ".txt"):
                    continue
                try:
                    if path.is_file() and self.allowed(path):
                        found.append(_read(path))
                except OSError:
                    continue
        return found

    def texts_used(self, code: str, here: Path) -> list[str]:
        """Collects the macro and include files a program uses.

        A file that cannot be read counts as not found.

        Args:
            code: the text of the program.
            here: the folder the program is in.

        Returns:
            the text of each such file, including the files those files use in
            turn.
        """
        self.here = here
        found: dict[Path, str] = {}
        todo = [code]
        while todo:
            text = todo.pop()
            called = {n.lower() for n in CALLED.findall(text)}
            paths = [self.macro_file(n, True) for n in sorted(called)]
            for _, written in INCLUDED.findall(text):
                try:
                    paths.append(self.include_file(written, here))
                except (macros.Unsupported, OSError):
                    continue
            for path in paths:
                if path is None or path in found:
                    continue
                try:
                    found[path] = _read(path)
                except OSError:
                    continue
                todo.append(found[path])
        return list(found.values())

    def allowed(self, path: Path) -> bool:
        """Tells whether a file lies inside an allowed folder.

        Args:
            path: the file to check.

        Returns:
            True when the path is inside the program, code or macro folders.
        """
        roots = [self.here, self.code_dir, *self.macro_dirs]
        real = path.resolve()
        return any(
            r is not None and r.resolve() in (real, *real.parents)
            for r in roots
        )


# A drive (`C:\`), a UNC share (`\\host`) or a root (`/`).
ANOTHER_MACHINE = re.compile(r"[a-z]:[\\/]|\\\\|/", re.I)


def _read(path: Path) -> str:
    """Reads a file's text, replacing undecodable bytes.

    Args:
        path: The file to read.

    Returns:
        The text of the file.
    """
    return path.read_text(errors="replace")


def _definition(text: str, name: str) -> str:
    """The last `%macro` of a name in `text`, up to its own `%mend`.

    It is the one that stands once the file has run.

    Args:
        text: A file's code.
        name: The macro, in lower case.

    Returns:
        The definition without comments and with single spaces, or an
        empty string where `text` has none.
    """
    code = " ".join(COMMENTS.sub(" ", text).split())
    starts = [
        f.start() for f in DEFINITION.finditer(code) if f[1].lower() == name
    ]
    if not starts:
        return ""
    depth = 0
    for edge in _EDGE.finditer(code, starts[-1]):
        depth += -1 if edge[1].lower() == "mend" else 1
        if not depth:
            return code[starts[-1] : edge.end()]
    return code[starts[-1] :]


_UNRESOLVED = re.compile(r"[&%][A-Za-z_]")
_TWO_LEVEL = re.compile(r"[A-Za-z_]\w*\.[A-Za-z_]\w*")


def _body_as_called(
    ex: macros.Expander, name: str, code: str, text: str, after: int, line: int
) -> tuple[list[str], int]:
    """What a macro call that is not run would have run.

    This shows the tables it would write.

    The expander runs the definition on a copy of its state, so `%let`,
    scope and inner calls resolve and nothing of the run is kept.

    Args:
        ex: The expander at the call.
        name: The macro, in lower case.
        code: Its definition.
        text: The code that calls it.
        after: Index after the macro's name.
        line: The line of the call.

    Returns:
        The code, and the index after the call. Where a name stays
        unresolved, also a step that writes each table passed as an
        argument.
    """
    probe = macros.Expander(text, set())
    probe.for_columns = True
    probe.scopes = [dict(scope) for scope in ex.scopes]
    probe.macros = dict(ex.macros)
    probe.called_at = int(ex.called_at or line)
    assert ex.library is not None
    probe.library = copy.copy(ex.library)
    assert probe.library is not None
    probe.library.not_read, probe.library.by_name = {}, []
    probe.library.used = dict(ex.library.used)
    probe.library.templates = dict(ex.library.templates)
    args, end, body = [], after, code
    try:
        probe.define(code, 0, len("%macro"), 1)
        macro = probe.macros[name]
        args, end = probe.call_args(name, macro, text, after)
        scope = probe.bind(name, macro, args, line)
        probe.run_body(name, macro, scope, {}, line, end)
        body = "".join(probe.out.parts)
        unresolved = bool(probe.problems) or _UNRESOLVED.search(body)
    except macros.Unsupported:
        unresolved = True
    bodies = [body]
    for error in probe.library.not_read.values():
        bodies += error.code()
    if unresolved:
        passed = (probe.resolved(a.split("=", 1)[-1].strip()) for a in args)
        if tables := [t for t in passed if t and _TWO_LEVEL.fullmatch(t)]:
            bodies.append(f"data {' '.join(tables)}; run;")
    return bodies, end


def _refused(
    ex: macros.Expander,
    name: str,
    why: str,
    paths: Iterable[Path],
    text: str,
    i: int,
    after: int,
    line0: int,
) -> NotRead:
    """Notes an unread macro call's Gaps on tables its definitions write.

    They cover the tables each of its definitions would write.

    Args:
        ex: The expander at the call.
        name: The macro, in lower case.
        why: Why it is not read.
        paths: The files that may define it.
        text: The code that calls it.
        i: Index of the call.
        after: Index after the macro's name.
        line0: The line `text` starts on.

    Returns:
        The refusal, to raise.

    Raises:
        OSError: A file of `paths` cannot be read.
    """
    line = line0 + text.count("\n", 0, i)
    bodies, stop = [], after
    for path in paths:
        if code := _definition(_read(path), name):
            ran, stop = _body_as_called(ex, name, code, text, after, line)
            bodies += ran
    called = f"%{name}{text[after:stop]}"
    key = int(ex.called_at or line), called
    # the same text may be called again, with other values
    assert ex.library is not None
    if earlier := ex.library.not_read.get(key):
        bodies = earlier.texts + bodies
    error = NotRead(
        f"{called} is not read: {why}", texts=dict.fromkeys(bodies)
    )
    ex.library.not_read[key] = error
    return error


def follow(
    ex: macros.Expander, word: str, text: str, i: int, after: int, line0: int
) -> int:
    """Runs the macro `%word` that the program does not define.

    An `%include` is read in place. Other macros are loaded from the macro
    folders; when none defines them, or the call cannot be worked out, it is
    refused.

    Args:
        ex: The expander at the call.
        word: The macro, in lower case.
        text: The code that calls it.
        i: Index of the call.
        after: Index after the macro's name.
        line0: The line `text` starts on.

    Returns:
        The index where the call or `%include` ends.

    Raises:
        macros.Unsupported: The macro cannot be worked out or loaded.
        NotRead: The macro is not read, and its Gaps are noted.
    """
    if word == "include":
        line = line0 + text.count("\n", 0, i)
        ex.sites.append((line, i, text))
        try:
            return _include(ex, text, after, line)
        finally:
            ex.sites.pop()
    call = text, i, after, line0
    assert ex.library is not None
    if ex.for_columns and (differ := ex.library.disputed(word)):
        why = f"the %include files that could define %{word} define it "
        raise _refused(ex, word, why + "differently", differ, *call)
    path = ex.library.macro_file(word)
    if ex.for_columns and word in ex.library.clashing:
        why = "the macro folder files that define it define it differently"
        raise _refused(ex, word, why, ex.library.clashing[word], *call)
    if path is None and is_sas_own(word, nothing_supplied):
        raise macros.Unsupported(
            f"%{word} is built into SAS and is not worked out here"
        )
    if path is None:
        raise macros.Unsupported(
            f"the macro %{word} is found nowhere: not in the program, its "
            "%include files or the macro folders"
        )
    _load(ex, path, keep=True)
    if word not in ex.macros:
        why = f"{path.name} does not define %{word}"
        if ex.for_columns and (others := ex.library.definers.get(word)):
            raise _refused(ex, word, why, others, *call)
        raise macros.Unsupported(why)
    return ex.call(word, text, i, after, line0)


# `%include` outside quoted text, `*` comments and `%put`: an apostrophe in
# those two opens no string
_WRITTEN_INCLUDE = re.compile(
    r"""(?:;|%then\b|%else\b)\s*(?:\*|%put\b)[^;]*(?=;)"""
    r"""|'[^']*'|"[^"]*"|(%inc(?:lude)?\b)""",
    re.I,
)


def _include_path(ex: macros.Expander, body: str, line: int) -> str:
    """The path an `%include` names, with macro code resolved.

    A literal quoted path, a double-quoted path with macro code resolved, or a
    macro reference holding one.

    Args:
        ex: The expander at the `%include`.
        body: The text the `%include` holds after its keyword.
        line: The line of the `%include`.

    Returns:
        The path the `%include` names.

    Raises:
        macros.Unsupported: The path is not quoted, or it cannot be known.
    """
    found = QUOTED_PATH.fullmatch(body)
    if found:
        return found.group(2)
    if double := DOUBLE_QUOTED.fullmatch(body):
        raw = double.group(1)
    elif body.strip().startswith(("&", "%")):
        resolved = ex.literal(body, line, words=ex.for_columns)
        if found := QUOTED_PATH.fullmatch(resolved):
            return found.group(2)
        if double := DOUBLE_QUOTED.fullmatch(resolved):
            raw = double.group(1)
        else:
            raise macros.Unsupported(
                "%include of something other than a quoted path"
            )
    else:
        raise macros.Unsupported(
            "%include of something other than a quoted path"
        )
    written = ex.literal(raw, line, words=ex.for_columns)
    # the lineage reading can stand in a supplied file for the path
    by_name = ex.for_columns and FILE_NAME.search(written)
    if "%" in written or ("&" in written and not by_name):
        raise macros.Unsupported(f"%include path '{raw}' is not known")
    return written


def as_written(body: str) -> str:
    """What an `%include` names, to tell it from others.

    It is used on its line.

    Args:
        body: The text an `%include` holds.

    Returns:
        The text with its surrounding spaces and quotes removed.
    """
    return body.strip().strip("'\"")


def _include(ex: macros.Expander, text: str, after: int, line: int) -> int:
    """Reads an `%include` and records whether it ran.

    The read counts as run when it finishes without error. A read that did not
    run, on the same line, still owes its own Gap.

    Args:
        ex: The expander at the `%include`.
        text: The code that holds the `%include`.
        after: Index after the `%include` keyword.
        line: The line of the `%include`.

    Returns:
        The index where the `%include` ends.
    """
    assert ex.library is not None
    matched = len(ex.library.by_name)
    ran = False
    try:
        stop = _read_include(ex, text, after, line)
        ran = True
        return stop
    finally:
        # One read by name ran: no Gap is owed for a path `gap_notes`
        # cannot follow. One not read on the same line still owes its own.
        if not ran or len(ex.library.by_name) > matched:
            ex.tried.append((("include", line), set(), ran))


def note_unread_includes(
    ex: macros.Expander, text: str, start: int, end: int, line0: int
) -> None:
    """Notes `%include`s in code that may not run, for Gaps.

    It may run in SAS, so its file, found or not, is owed a Gap.

    Args:
        ex: The expander at the code.
        text: The code to scan.
        start: Start of the span to scan.
        end: End of the span to scan.
        line0: The line `text` starts on.
    """
    code = macros._code_only(text)
    for found in _WRITTEN_INCLUDE.finditer(code, start, end):
        if not found[1]:
            continue
        line = line0 + text.count("\n", 0, found.start())
        paths = []
        try:
            stop, path = _find_include(
                ex, text, found.end(), line, running=False
            )
            assert ex.library is not None
            paths = _with_included(ex.library, path)
        except NotRead:
            continue  # noted already, with why
        except macros.Unsupported:
            stop = ex.statement_end(text, found.end()) + 1 or len(text)
        written = as_written(text[found.end() : stop].rstrip(";"))
        assert ex.library is not None
        ex.library.not_read[int(ex.called_at or line), written] = NotRead(
            f"%include '{written}' is not read: it stands where the code "
            "may not run",
            paths,
        )


def _with_included(library: Library, path: Path) -> list[Path]:
    """Lists `path` with the files it includes, recursively.

    Args:
        library: The library that resolves included paths.
        path: The file to start from.

    Returns:
        The file and each file it includes, in turn, without repeats.
    """
    paths = [path]
    for each in paths:
        for _, written in INCLUDED.findall(COMMENTS.sub(" ", _read(each))):
            try:
                inner = library.include_file(written, each.parent)
            except macros.Unsupported:
                continue
            if inner is not None and inner not in paths:
                paths.append(inner)
    return paths


def _find_include(
    ex: macros.Expander, text: str, after: int, line: int, running: bool = True
) -> tuple[int, Path]:
    """Finds the file a `%include` names, noting it if none.

    One that names none that can be read is noted for its Gaps.

    Args:
        ex: The expander at the `%include`.
        text: The code that holds the `%include`.
        after: Index after the `%include` keyword.
        line: The line of the `%include`.
        running: Whether this read runs, not only notes the file.

    Returns:
        Where the `%include` ends, and the file it names.

    Raises:
        NotRead: The file is found nowhere; it is noted first.
    """
    end = ex.statement_end(text, after)
    stop = len(text) if end < 0 else end + 1
    body = text[after : len(text) if end < 0 else end]
    written = _include_path(ex, body, line)
    here = ex.dirs[-1] if _dirs(ex) else None
    assert ex.library is not None
    file, outer = ex.library.reads, int(ex.called_at or line)
    try:
        path = ex.library.include_file(
            written, here, (file, outer) if file and running else None
        )
        if path is None:
            raise NotRead(f"%include '{written}' is a file found nowhere")
    except NotRead as error:
        # by the program's line, also where a file it includes holds this
        assert ex.library is not None
        ex.library.not_read[outer, as_written(body)] = error
        raise
    return stop, path


def _read_include(
    ex: macros.Expander, text: str, after: int, line: int
) -> int:
    """Reads the file an `%include` names, pasted or loaded.

    The file is pasted where it stands when the expander is writing its output,
    otherwise loaded for its macro definitions.

    Args:
        ex: The expander at the `%include`.
        text: The code that holds the `%include`.
        after: Index after the `%include` keyword.
        line: The line of the `%include`.

    Returns:
        The index where the `%include` ends.
    """
    stop, path = _find_include(ex, text, after, line)
    if ex.for_columns:
        _paste(ex, path, line)
    else:
        _load(ex, path, keep=False)
    return stop


def _paste(ex: macros.Expander, path: Path, line: int) -> None:
    """Reads the file where the `%include` stands, as SAS does.

    Args:
        ex: The expander reading the file.
        path: The file to read in place.
        line: The line of the `%include`.

    Raises:
        macros.Unsupported: The file includes itself.
    """
    if path in getattr(ex, "loading", ()):
        raise macros.Unsupported(f"{path.name} includes itself")
    before = dict(ex.macros)
    around = ex.called_at, ex.pasted
    ex.loading = (*getattr(ex, "loading", ()), path)
    _dirs(ex).append(path.parent)
    text = _read(path)
    ex.called_at, ex.pasted = ex.called_at or line, (path, text)
    # a line of its own, so that no line is part of both files
    ex.out.add("\n", macros.PastedLine(ex.called_at, path, 0))
    try:
        ex.stream(text, 1)
        ex.out.add("\n", ex.called_at, still=True)
    finally:
        ex.called_at, ex.pasted = around
        ex.loading = ex.loading[:-1]
        ex.dirs.pop()
    for name, macro in ex.macros.items():
        macro.elsewhere |= before.get(name) is not macro


def _dirs(ex: macros.Expander) -> list[Path]:
    """The stack of folders the code being read is in.

    It is created on first use, from the library's folder.

    Args:
        ex: The expander reading the code.

    Returns:
        The stack of folders, innermost last.
    """
    if not hasattr(ex, "dirs"):
        ex.dirs = [ex.library.here] if ex.library.here else []
    return ex.dirs


def _load(ex: macros.Expander, path: Path, keep: bool) -> None:
    """Runs a file for its macros; refuses one with other code.

    Code that is not a macro definition is not followed: the file is refused,
    never half read.

    Args:
        ex: The expander loading the file.
        path: The file to run.
        keep: Whether a macro the file redefines keeps its earlier definition.

    Raises:
        macros.Unsupported: The file includes itself, holds code besides macro
            definitions, or has a problem.
    """
    if path in getattr(ex, "loading", ()):
        raise macros.Unsupported(f"{path.name} includes itself")
    ex.loading = (*getattr(ex, "loading", ()), path)
    _dirs(ex).append(path.parent)
    before = dict(ex.macros)
    kept = (dict(ex.scopes[0]), set(ex.lets), set(ex.froze))
    out, problems, ex.out, ex.problems = ex.out, ex.problems, macros.Out(), []
    try:
        ex.stream(_read(path), 1)
        left = COMMENTS.sub(" ", "".join(ex.out.parts)).strip()
        bad = ex.problems
    finally:
        ex.out, ex.problems = out, problems
        ex.loading = ex.loading[:-1]
        ex.dirs.pop()
    if bad or left:
        ex.macros.clear()
        ex.macros.update(before)
        ex.scopes[0].clear()
        ex.scopes[0].update(kept[0])
        ex.lets.clear()
        ex.lets.update(kept[1])
        ex.froze.clear()
        ex.froze.update(kept[2])
    if bad:
        raise macros.Unsupported(f"{path.name}: {bad[0].reason}")
    assert ex.library is not None
    if left:
        raise macros.Unsupported(
            f"{path.name} holds code besides macro definitions"
        )
    for name, macro in list(ex.macros.items()):
        if before.get(name) is macro:
            continue
        macro.elsewhere = True
        if keep and name in before:
            ex.macros[name] = before[name]
        elif ex.library.in_macro_dir(path):
            macro.origin = str(path)


def mark(
    ex: macros.Expander, name: str, macro: macros.Macro, scope: dict
) -> str | None:
    """Placeholder call when the macro is kept as a dbt macro.

    Otherwise None, so the call is worked out in place.

    Args:
        ex: The expander at the call.
        name: The macro, in lower case.
        macro: Its definition.
        scope: The values the call binds to its parameters.

    Returns:
        The placeholder call text, or None to work the call out in place.
    """
    library = ex.library
    assert library is not None
    if not (library.mark and macro.origin and macro.params):
        return None
    values = [scope[p] for p, _ in macro.params]
    if any(v.source is not None or not v.text.strip() for v in values):
        return None
    if name not in library.templates:
        library.templates[name] = _template(library, name, macro)
    template = library.templates[name]
    if template is None:
        return None
    library.used[name] = template
    return f"{PREFIX}{name}(" + ", ".join(v.text.strip() for v in values) + ")"


def _template(
    library: Library, name: str, macro: macros.Macro
) -> Template | None:
    """Builds the dbt template for a macro, or None if it cannot.

    The macro's body must be one SQL expression with no statements, `%if` or
    `%do`, and it is probed by a SAS program.

    Args:
        library: The library the macro is read from.
        name: The macro, in lower case.
        macro: Its definition.

    Returns:
        The template, or None when the macro is not one expression.
    """
    from sas_lineage.dbt_project.parts import warehouses
    from sas_lineage.translator.program import read_program_once

    body = OWN_STATEMENTS.sub("", macro.body)
    if re.search(r";|%if\b|%do\b", COMMENTS.sub(" ", body), re.I):
        return None
    params = tuple(p for p, _ in macro.params)
    path = Path(macro.origin)
    probe = Library(library.code_dir, library.macro_dirs, path.parent)
    probe.templates = library.templates
    args = ", ".join(PROBE + p for p in params)
    source = (
        f"{_read(path)}\nproc sql;\n create table mi.probe_out as\n"
        f" select %{name}({args}) as v from ods.probe_in;\nquit;\n"
    )
    program = read_program_once("probe.sas", source, probe)
    if len(program.steps) != 1 or program.untranslated:
        return None
    [step] = program.steps
    if not isinstance(step, Step) or step.flags:
        return None
    columns = step.tree.expressions
    if len(columns) != 1 or not isinstance(columns[0], exp.Alias):
        return None
    tree = columns[0].this.copy()
    if any(isinstance(n, (exp.Select, exp.Star)) for n in tree.walk()):
        return None
    if warehouses.differences(tree):
        return None
    shown = _fill(tree, {PROBE + p: f"{{{{ p_{p} }}}}" for p in params})
    text = warehouses.printed(shown).strip()
    head = ", ".join(f"p_{p}" for p in params)
    return Template(
        params,
        tree,
        f"{{% macro sas_{PREFIX}{name}({head}) -%}}\n{text}\n"
        "{%- endmacro %}\n",
    )


def _fill(tree: exp.Expression, texts: dict[str, str]) -> exp.Expression:
    """Swaps named columns of an expression for variables.

    Args:
        tree: The expression to fill.
        texts: Column names mapped to the text to put in their place.

    Returns:
        A copy of the expression with the columns replaced.
    """
    return _put(tree, {k: exp.Var(this=v) for k, v in texts.items()})


def _put(
    tree: exp.Expression, nodes: dict[str, exp.Expression]
) -> exp.Expression:
    """Replaces matching unqualified columns with the given nodes.

    Where the whole tree is one such column, that node is returned instead.

    Args:
        tree: The expression to change; it is copied first.
        nodes: Replacement nodes keyed by column name.

    Returns:
        A copy of the expression with the columns replaced.
    """
    tree = tree.copy()
    for column in list(tree.find_all(exp.Column)):
        node = nodes.get(column.name)
        if node is None or column.table:
            continue
        if column is tree:
            return node.copy()
        column.replace(node.copy())
    return tree


@contextmanager
def registered(used: dict[str, Template]) -> Iterator[None]:
    """Registers placeholder functions while one program is read.

    The functions are removed on exit.

    Args:
        used: The templates whose placeholder functions to register.

    Yields:
        Nothing, while the functions are registered.
    """
    keys = []
    for name, template in used.items():
        key = f"{PREFIX}{name}"

        def build(
            args: tuple[object, ...],
            know: Callable[[str], bool],
            key: str = key,
        ) -> exp.Expression:
            """Builds the SAS function call for one key.

            Args:
                args: the arguments of the call, as the function received them.
                know: tells whether a macro name is given to the program.
                key: the name of the function to call.

            Returns:
                the call that the SAS function macro builds for the key.
            """
            return sas_functions._macro(key, *args)

        n = len(template.params)
        FUNCTIONS[key] = Function(build, None, "n", "", (n, n))
        keys.append(key)
    try:
        yield
    finally:
        for key in keys:
            FUNCTIONS.pop(key, None)


def same(truth: Program, marked: Program, used: dict[str, Template]) -> bool:
    """Whether marked steps match truth, placeholders expanded.

    Each placeholder call in `marked` is replaced by the macro's SQL before the
    steps are compared.

    Args:
        truth: The program read with its macros worked out.
        marked: The program read with placeholder calls.
        used: The templates behind the placeholder calls.

    Returns:
        True when the programs' steps match, otherwise False.
    """
    if len(truth.steps) != len(marked.steps):
        return False
    if [u.reason for u in truth.untranslated] != [
        u.reason for u in marked.untranslated
    ]:
        return False
    for a, b in zip(truth.steps, marked.steps):
        if type(a) is not type(b) or a.flags != b.flags:
            return False
        if a.output.label != b.output.label:
            return False
        if [t.label for t in a.inputs] != [t.label for t in b.inputs]:
            return False
        if isinstance(a, Stub) and a.reason != b.reason:
            return False
        if isinstance(a, Step) and (
            a.appends != b.appends
            or a.key != b.key
            or a.tree.sql("duckdb") != _opened(b.tree, used).sql("duckdb")
        ):
            return False
    return True


def _opened(tree: exp.Expression, used: dict[str, Template]) -> exp.Expression:
    """Expands macro calls in a tree into their bodies.

    Args:
        tree: the SQL expression to expand; it is copied, not changed.
        used: the macro templates that the tree's calls may name, by lower-case
            name.

    Returns:
        a copy of the tree with each matching macro call replaced by its
        expanded body.
    """
    tree = tree.copy()
    for node in reversed(list(tree.find_all(exp.Anonymous))):
        name = node.name.lower().removeprefix("sas_" + PREFIX)
        template = used.get(name)
        if template is None or not node.meta.get(sas_functions.MACRO):
            continue
        given = {
            PROBE + p: a for p, a in zip(template.params, node.expressions)
        }
        body = _put(template.tree, given)
        if node is tree:
            return body
        node.replace(body)
    return tree


def macro_files(programs: Iterable[Program]) -> dict[str, str]:
    """Maps dbt macro file paths to the macros in programs.

    Each macro is keyed by its file path, so every dbt macro gets its own file
    under a shared SAS prefix.

    Args:
        programs: the programs whose dbt macros are collected.

    Returns:
        a dict from each macro file path to that macro's text.
    """
    return {
        f"macros/sas_{PREFIX}{name}.sql": text
        for program in programs
        for name, text in program.dbt_macros
    }
