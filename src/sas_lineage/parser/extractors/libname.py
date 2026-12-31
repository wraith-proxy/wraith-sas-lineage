"""LIBNAME reader: discovers library definitions and infers layer/path.

Not a step extractor: libraries are not datasets. The builder reads them in
its scope phase, before any table is minted.
"""

from __future__ import annotations

import re

from sas_lineage.models import Layer
from sas_lineage.parser import patterns
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.sql_passthrough import location
from sas_lineage.parser.table_identity import Library
from sas_lineage.secrets import BLANK, blank

_LAYER_HINTS: dict[str, Layer] = {
    "raw": Layer.RAW,
    "ods": Layer.ODS,
    "stg": Layer.STG,
    "mart": Layer.MART,
}

_TEMPORARY = re.compile(
    r"\blibname\s+(\w+)\s+(?:spde|sasspds)\b"
    r"(?=(?:'[^']*'|\"[^\"]*\"|[^;'\"])*?\btemp\s*=\s*yes\b)",
    re.I,
)


class LibnameExtractor:
    """Extracts LIBNAME statements from a code block.

    Each statement becomes a Library, so the builder knows which librefs
    exist before it names any table.
    """

    def can_extract(self, code_block: str) -> bool:
        """Tells whether the code block holds a LIBNAME statement.

        Args:
            code_block: The SAS code of one step.

        Returns:
            True when the pattern for a LIBNAME statement matches.
        """
        return bool(patterns.LIBNAME_STMT.search(code_block))

    def libraries(
        self, code_block: str, resolver: LogResolver
    ) -> list[Library]:
        """Reads every LIBNAME statement in a code block as a library.

        Comments are ignored. The path is resolved through the log, and a
        remote or database library takes its server or database name as
        the path, since it has no filesystem path.

        Args:
            code_block: The SAS code of one step.
            resolver: The log resolver, which replaces macro variables.

        Returns:
            One Library for each LIBNAME statement, in code order.
        """
        libs: list[Library] = []
        # Over the whole statement, which may run over several lines.
        temporary = {
            m.upper()
            for m in _TEMPORARY.findall(
                patterns.C_COMMENT_FULL.sub("", code_block)
            )
        }

        for line in code_block.splitlines():
            line_clean = patterns.C_COMMENT_FULL.sub("", line).strip()
            if not line_clean:
                continue

            m_lib = patterns.LIBNAME_STMT.search(line_clean)
            if not m_lib:
                continue

            libref = m_lib.group(1).upper()

            path = ""
            # The path is the last quoted text, so a quoted password after
            # it must go or it is taken for the path.
            m_path = patterns.LIBNAME_PATH.search(
                re.sub(rf"(['\"]){BLANK}\1", "", blank(line_clean))
            )
            if m_path:
                path, _ = resolver.resolve(m_path.group(1))

            engine = "BASE"
            if re.search(r"\bdb2\b", line_clean, re.IGNORECASE):
                engine = "DB2"
            elif re.search(r"\bodbc\b", line_clean, re.IGNORECASE):
                engine = "ODBC"

            server = remote_libref = None
            m_slibref = patterns.LIBNAME_SLIBREF.search(line_clean)
            if m_slibref or re.search(
                r"\bslibref\b", line_clean, re.IGNORECASE
            ):
                engine = "REMOTE"
            if m_slibref:
                remote_libref = m_slibref.group(2).upper()
                server, _ = resolver.resolve(m_slibref.group(3))
                server = server.upper()

            # Remote/DB librefs have no filesystem path; capture the logical
            # locator (server alias or database name) as the path instead.
            if not path:
                if server:
                    path = server
                elif engine in {"DB2", "ODBC"}:
                    m_db2 = patterns.LIBNAME_DB2.search(line_clean)
                    if m_db2:
                        path = m_db2.group(1).upper()

            libs.append(
                Library(
                    libref=libref,
                    engine=engine,
                    path=path,
                    layer=infer_layer(libref, path),
                    is_remote=engine == "REMOTE",
                    server=server,
                    remote_libref=remote_libref,
                    database=_database(line_clean, m_lib.end(), resolver),
                    temporary=libref in temporary,
                )
            )

        return libs


def _database(
    statement: str, after: int, resolver: LogResolver
) -> tuple[str, frozenset[tuple[str, str]], str] | None:
    """Which database schema a LIBNAME reaches, when it says.

    Args:
        statement: The LIBNAME statement, one line, comments removed.
        after: The offset just past the libref, where the engine name
            begins.
        resolver: The log resolver, which replaces macro variables.

    Returns:
        The engine in lower case, the location options and the schema in
        upper case, or None when the statement lacks an engine, a schema
        or a location.
    """
    engine = re.match(r"\s*([A-Za-z]\w*)\s", statement[after:])
    options, _ = resolver.resolve(statement)
    schema = re.search(r"\bschema\s*=\s*[\"']?(\w+)", options, re.IGNORECASE)
    where = location(options)
    if not (engine and schema and where):
        return None
    return engine[1].lower(), where, schema[1].upper()


def infer_layer(libref: str, path: str) -> Layer:
    """Guesses the layer of a library from its libref and path.

    A libref or path that names a layer such as raw or mart decides it.
    A library that names none is taken as raw.

    Args:
        libref: The libref, as written in the LIBNAME statement.
        path: The resolved path, server or database of the library.

    Returns:
        The layer the name hints at, or Layer.RAW when no hint matches.
    """
    combined = (libref + " " + path).lower()
    for hint, layer in _LAYER_HINTS.items():
        if hint in combined:
            return layer
    return Layer.RAW
