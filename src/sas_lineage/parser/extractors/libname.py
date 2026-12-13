"""
LIBNAME reader: discovers library definitions and infers layer/path.

Not a step extractor: libraries are not datasets. The builder reads them in
its scope phase, before any table is minted.
"""

from __future__ import annotations

import re

from sas_lineage.models import Layer
from sas_lineage.parser import patterns
from sas_lineage.parser.log_resolver import LogResolver
from sas_lineage.parser.table_identity import Library

_LAYER_HINTS: dict[str, Layer] = {
    "raw": Layer.RAW,
    "ods": Layer.ODS,
    "stg": Layer.STG,
    "mart": Layer.MART,
}


class LibnameExtractor:
    """Extracts LIBNAME statements from a code block."""

    def can_extract(self, code_block: str) -> bool:
        return bool(patterns.LIBNAME_STMT.search(code_block))

    def libraries(
        self, code_block: str, resolver: LogResolver
    ) -> list[Library]:
        libs: list[Library] = []

        for line in code_block.splitlines():
            line_clean = patterns.C_COMMENT_FULL.sub("", line).strip()
            if not line_clean:
                continue

            m_lib = patterns.LIBNAME_STMT.search(line_clean)
            if not m_lib:
                continue

            libref = m_lib.group(1).upper()

            path = ""
            m_path = patterns.LIBNAME_PATH.search(line_clean)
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
                )
            )

        return libs


def infer_layer(libref: str, path: str) -> Layer:
    combined = (libref + " " + path).lower()
    for hint, layer in _LAYER_HINTS.items():
        if hint in combined:
            return layer
    return Layer.RAW
