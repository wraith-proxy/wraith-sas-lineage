"""Reading programs so that no single one can stop the run.

Each program is read in a separate process that is killed when it passes
its time limit, which also stops a regex that never returns. That works on
every platform, unlike an alarm signal. A program that fails, hangs or
kills its process becomes a Stub for each table a plain scan of its text
finds being written.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from multiprocessing.connection import Connection

import multiprocessing
import pickle
import re
from collections.abc import Callable
from types import TracebackType

from sas_lineage.secrets import (
    KnownPasswords,
    in_force,
    passwords_in_force,
)
from sas_lineage.translator.context import Context
from sas_lineage.translator.program import read_program, unclosed_text
from sas_lineage.translator.steps import Program, Statement
from sas_lineage.translator.tables import scan_each

Reader = Callable[[str, str], Program]

DEFAULT_TIME_LIMIT = 60.0

COMMENTS = re.compile(r"/\*.*?\*/|(?:(?<=;)|^)\s*\*[^;]*;", re.DOTALL)
QUOTED = re.compile(r"'(?:[^'\n]|'')*'|\"(?:[^\"\n]|\"\")*\"")


class Failed(Exception):
    """The reader did not give a program back; the message says why."""


def _serve(
    connection: Connection, reader: Reader, known: KnownPasswords
) -> None:
    """Answers read requests from the parent over a pipe.

    Runs until the parent closes the pipe. Each read's error is sent back as a
    failure with its type name rather than ending the process.

    Args:
        connection: Child end of the pipe to the parent.
        reader: Function that reads one program.
        known: Passwords to keep in force while reading.
    """
    with passwords_in_force(known):
        while True:
            try:
                file, source = connection.recv()
            except EOFError:
                return
            try:
                answer = ("program", reader(file, source))
                payload = pickle.dumps(answer)
            except BaseException as error:
                payload = pickle.dumps(("failed", type(error).__name__))
            connection.send_bytes(payload)


class Reading:
    """One worker process that reads programs one after another.

    It is replaced whenever it has to be killed.
    """

    def __init__(self, reader: Reader, seconds: float) -> None:
        """Sets the reader and time limit for each read.

        Args:
            reader: Function that reads one program's text.
            seconds: Time limit for each read, in seconds.
        """
        self._reader = reader
        self._seconds = seconds
        self._process = None
        self._connection = None

    def __enter__(self) -> Reading:
        """Returns the Reading for use in a with block.

        Returns:
            This object, so the block can call read.
        """
        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Stops the reading process when the block ends.

        Args:
            kind: Type of exception leaving the block, if any.
            error: Exception leaving the block, if any.
            trace: Traceback of that exception, if any.
        """
        self._stop()

    def read(self, file: str, source: str) -> Program:
        """Reads one program in the child, within its time limit.

        Starts the reading process on first use. A process that stops or passes
        the time limit is stopped and reported as Failed.

        Args:
            file: Name of the program file.
            source: Full text of the program.

        Returns:
            The program read from source.

        Raises:
            Failed: The read passed the time limit, the process stopped, or the
                reader failed.
        """
        if self._process is None:
            self._start()
        try:
            self._connection.send((file, source))
            if not self._connection.poll(self._seconds):
                self._stop()
                raise Failed(f"passed the time limit of {self._seconds:g}s")
            kind, value = pickle.loads(self._connection.recv_bytes())
        except (EOFError, OSError):
            self._stop()
            raise Failed("the reading process stopped unexpectedly")
        if kind == "failed":
            raise Failed(f"reading failed: {value}")
        return value

    def _start(self) -> None:
        """Starts a daemon process that runs the reader.

        The process gets the reader and the passwords in force. The parent
        keeps the other end of a pipe to it.
        """
        context = multiprocessing.get_context()
        self._connection, child = context.Pipe()
        self._process = context.Process(
            target=_serve, args=(child, self._reader, in_force()), daemon=True
        )
        self._process.start()
        child.close()

    def _stop(self) -> None:
        """Kills the reading process and closes its pipe.

        Safe to call when no process is running.
        """
        if self._process is not None:
            self._process.kill()
            self._process.join()
            self._connection.close()
        self._process = self._connection = None


def read_programs(
    sources: dict[str, str],
    seconds: float = DEFAULT_TIME_LIMIT,
    reader: Reader = read_program,
) -> list[Program]:
    """Reads each program, turning failures into Stubs.

    A read that fails or passes the time limit gives a Stub instead. It never
    raises.

    Args:
        sources: Map of file name to program text.
        seconds: Time limit for each read, in seconds.
        reader: Function that reads one program's text.

    Returns:
        A Program for each source, in the same order.
    """
    programs = []
    with Reading(reader, seconds) as reading:
        for file, text in sources.items():
            try:
                programs.append(reading.read(file, text))
            except Failed as error:
                programs.append(failed_program(file, text, str(error)))
    return programs


def failed_program(file: str, source: str, reason: str) -> Program:
    """Builds a Stub program for a file that could not be read.

    A Stub is made for each table a plain scan finds written. The other
    statements are listed with the reason.

    Args:
        file: Name of the program file.
        source: Full text of the program.
        reason: Why the program could not be read.

    Returns:
        A Program holding Stubs and the statements, each with the reason.
    """
    statements = _naive_statements(file, source)
    context = Context()
    program = Program(
        file,
        statements,
        [],
        [],
        failure=reason,
        unclosed=unclosed_text(source),
    )
    why = f"program {reason}"
    scans = scan_each([_naive_clean(s.text) for s in statements])
    for statement, found in zip(statements, scans):
        result = context.stubbed((statement,), why, found)
        program.steps.extend(result.steps)
        program.untranslated.extend(result.untranslated)
    return program


def _naive_clean(text: str) -> str:
    """Strips comments and quoted text for a plain scan.

    Args:
        text: Statement text to clean.

    Returns:
        The text with comments blanked and quoted strings emptied.
    """
    return QUOTED.sub("''", COMMENTS.sub(" ", text))


def _naive_statements(file: str, source: str) -> tuple[Statement, ...]:
    """Splits source at semicolons into Statements.

    Comments are blanked first, keeping their line breaks, so each Statement's
    lines match the source. The lexer is not used.

    Args:
        file: Name of the program file.
        source: Full text of the program.

    Returns:
        The statements in source order, each with its lines.
    """
    blank = lambda m: re.sub(r"[^\n]", " ", m.group(0))  # noqa: E731
    text = COMMENTS.sub(blank, source)
    found = []
    start = 0
    for end in [m.end() for m in re.finditer(";", text)] + [len(text)]:
        piece = text[start:end]
        if piece.strip():
            lead = len(piece) - len(piece.lstrip())
            line = text.count("\n", 0, start + lead) + 1
            body = piece.strip()
            original = source[start + lead : start + lead + len(body)]
            found.append(
                Statement(
                    file, len(found), line, line + body.count("\n"), original
                )
            )
        start = end
    return tuple(found)
