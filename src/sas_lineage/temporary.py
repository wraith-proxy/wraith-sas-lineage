"""Which libraries are temporary: the one place that says.

A table in one lives for its SAS session. A LIBNAME with `temp=yes` on an
SPD engine makes one too; only the run that read the LIBNAME knows it, and
marks the table `is_intermediate`.
"""

TEMPORARY_LIBRARIES = frozenset({"WORK", "SPDSWORK"})


def is_temporary(libref: str) -> bool:
    """Tells whether a libref names a temporary library.

    Args:
        libref: The libref to check, in any letter case.

    Returns:
        True when the libref names a temporary library.
    """
    return libref.upper() in TEMPORARY_LIBRARIES


def permanent_only(document: dict) -> dict:
    """Returns provenance with temporary-column trails removed.

    Drops the trails that end in a temporary column and the Statements only
    those trails use. provenance.json keeps them for `sas-trace`; every other
    output is permanent only.

    Args:
        document: The provenance document to filter.

    Returns:
        A new document holding only the permanent trails and Statements.
    """
    working = {
        t["id"] for t in document.get("tables", ()) if t.get("is_intermediate")
    }
    hidden = {
        c["id"]
        for c in document.get("columns", ())
        if c["table_id"] in working
    }
    kept, left = [], []
    for row in document.get("lineage_chain", ()):
        (left if row["mart_column_id"] in hidden else kept).append(row)
    unused = {r.get("statement_id") for r in left}
    unused -= {r.get("statement_id") for r in kept}
    view = document | {"lineage_chain": kept}
    if "statements" in document:
        view["statements"] = [
            s for s in document["statements"] if s["id"] not in unused
        ]
    return view
