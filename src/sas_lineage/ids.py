"""Content-hashed stable IDs: re-runs produce diffable output."""

import hashlib

from sas_lineage.temporary import is_temporary


def _hash(content: str) -> str:
    """Hash a text to a short hexadecimal digest.

    Args:
        content: The text to hash.

    Returns:
        The first twelve hexadecimal digits of its SHA-256 hash.
    """
    return hashlib.sha256(content.encode()).hexdigest()[:12]


def table_id(
    libref: str, name: str, job: str = "", temporary: bool = False
) -> str:
    """Return the ID of a table, scoped to its job when it is temporary.

    A temporary table lives for one SAS session, so `job` scopes its id.
    `temporary` is for a library only its LIBNAME says is temporary.

    Args:
        libref: The library reference of the table.
        name: The name of the table.
        job: The job that the table belongs to, when it is temporary.
        temporary: True when the LIBNAME says the library is temporary.

    Returns:
        The ID of the table, with the `tbl_` prefix.
    """
    key = f"{libref.upper()}.{name.upper()}"
    if job and (temporary or is_temporary(libref)):
        key = f"{job}.{key}"
    return f"tbl_{_hash(key)}"


def column_id(table_id: str, name: str) -> str:
    """Return the ID of a column of a table.

    Args:
        table_id: The ID of the table that holds the column.
        name: The name of the column.

    Returns:
        The ID of the column, with the `col_` prefix.
    """
    return f"col_{_hash(f'{table_id}.{name.upper()}')}"


def job_id(name: str) -> str:
    """Return the ID of a job.

    Args:
        name: The name of the job.

    Returns:
        The ID of the job, with the `job_` prefix.
    """
    return f"job_{_hash(name.upper())}"


def flow_id(name: str) -> str:
    """Return the ID of a flow.

    Args:
        name: The name of the flow.

    Returns:
        The ID of the flow, with the `flow_` prefix.
    """
    return f"flow_{_hash(name.upper())}"


def hop_id(
    job_id: str,
    target_col_id: str,
    source_col_id: str,
    writer: int | None = None,
) -> str:
    """Return the ID of one column hop, keyed by its edge merge key.

    One column hop: the edge merge key (job, target, source).

    `writer` is the write-order position of the step, given only when more
    than one step writes the target column.

    Args:
        job_id: The ID of the job that makes the hop.
        target_col_id: The ID of the column that the hop writes to.
        source_col_id: The ID of the column that the hop reads from.
        writer: The write-order position of the step, when more than one
            step writes the target column.

    Returns:
        The ID of the hop, with the `hop_` prefix.
    """
    key = f"{job_id}.{target_col_id}.{source_col_id}"
    if writer is not None:
        key += f".{writer}"
    return f"hop_{_hash(key)}"


def lineage_chain_id(hop: str, mart_col_id: str, chain_order: int) -> str:
    """Return the ID of a stitched row, seen from one terminal column.

    A stitched row: the hop it was built from, seen from one terminal.

    Args:
        hop: The ID of the hop the row was built from.
        mart_col_id: The ID of the terminal column the row is seen from.
        chain_order: The position of the row in its chain.

    Returns:
        The ID of the row, with the `lc_` prefix.
    """
    return f"lc_{_hash(f'{hop}.{mart_col_id}.{chain_order}')}"


def table_lineage_id(
    source_table_id: str, target_table_id: str, step_name: str
) -> str:
    """Return the ID of a table-level lineage edge.

    Args:
        source_table_id: The ID of the table that is read.
        target_table_id: The ID of the table that is written.
        step_name: The name of the step that makes the edge.

    Returns:
        The ID of the edge, with the `tl_` prefix.
    """
    return f"tl_{_hash(f'{source_table_id}.{target_table_id}.{step_name}')}"


def quality_rule_id(
    job_id: str, rule_name: str, column_id: str | None = None
) -> str:
    """Return the ID of a quality rule.

    A rule: its job, its name and the column it is on, if any.

    Args:
        job_id: The ID of the job that holds the rule.
        rule_name: The name of the rule.
        column_id: The ID of the column the rule is on, if any.

    Returns:
        The ID of the rule, with the `qr_` prefix.
    """
    key = f"{job_id}.{rule_name}"
    if column_id:
        key += f".{column_id}"
    return f"qr_{_hash(key)}"


def flag_id(ref_id: str, reason: str) -> str:
    """Return the ID of a Flag, from its ref and its reason.

    Args:
        ref_id: The ref of the thing the Flag is on.
        reason: The reason the Flag was raised.

    Returns:
        The ID of the Flag, with the `flg_` prefix.
    """
    return f"flg_{_hash(f'{ref_id}.{reason}')}"


def statement_id(
    job_id: str, path: str | None, start_line: int, text: str
) -> str:
    """Return the ID of a Statement from its job, place and text.

    A Statement: its job, file place and text, passwords blanked.

    The place tells apart identical text written twice in one job. A
    Statement from a log has no lasting place: path "log", line 0.

    Args:
        job_id: The ID of the job that holds the Statement.
        path: The file the Statement is in, or None when it has no place.
        start_line: The line where the Statement starts.
        text: The text of the Statement, with passwords blanked.

    Returns:
        The ID of the Statement, with the `stmt_` prefix.
    """
    return f"stmt_{_hash(f'{job_id}.{path}.{start_line}.{text}')}"


def gap_id(
    job_id: str,
    reason: str,
    maker: str,
    target_id: str,
    nth: int = 0,
) -> str:
    """Return the ID of a Gap, which a later run of changed code keeps.

    A Gap: its job, reason, macro or kind of step, and target column (or
    table). Never a line or a step's position, so that a later run of
    changed code finds the same Gap. `nth` tells the second and later ones
    of one key apart, in write order.

    Args:
        job_id: The ID of the job that holds the Gap.
        reason: The reason the Gap was raised.
        maker: The macro or kind of step that made the Gap.
        target_id: The ID of the target column or table.
        nth: The write-order number of the Gap among those with one key.
            Zero for the first.

    Returns:
        The ID of the Gap, with the `gap_` prefix.
    """
    key = f"{job_id}.{reason}.{maker.upper()}.{target_id}"
    if nth:
        key += f".{nth}"
    return f"gap_{_hash(key)}"
