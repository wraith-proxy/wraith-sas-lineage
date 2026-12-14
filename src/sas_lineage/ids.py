"""Content-hashed stable IDs: re-runs produce diffable output."""

import hashlib


def _hash(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()[:12]


def table_id(libref: str, name: str, job: str = "") -> str:
    """A WORK table lives for one SAS session, so `job` scopes its id."""
    key = f"{libref.upper()}.{name.upper()}"
    if job and libref.upper() == "WORK":
        key = f"{job}.{key}"
    return f"tbl_{_hash(key)}"


def column_id(table_id: str, name: str) -> str:
    return f"col_{_hash(f'{table_id}.{name.upper()}')}"


def job_id(name: str) -> str:
    return f"job_{_hash(name.upper())}"


def flow_id(name: str) -> str:
    return f"flow_{_hash(name.upper())}"


def hop_id(
    job_id: str,
    target_col_id: str,
    source_col_id: str,
    writer: int | None = None,
) -> str:
    """One column hop: the edge merge key (job, target, source).

    `writer` is the write-order position of the step, given only when more
    than one step writes the target column.
    """
    key = f"{job_id}.{target_col_id}.{source_col_id}"
    if writer is not None:
        key += f".{writer}"
    return f"hop_{_hash(key)}"


def lineage_chain_id(hop: str, mart_col_id: str, chain_order: int) -> str:
    """A stitched row: the hop it was built from, seen from one terminal."""
    return f"lc_{_hash(f'{hop}.{mart_col_id}.{chain_order}')}"


def table_lineage_id(
    source_table_id: str, target_table_id: str, step_name: str
) -> str:
    return f"tl_{_hash(f'{source_table_id}.{target_table_id}.{step_name}')}"


def quality_rule_id(job_id: str, rule_name: str) -> str:
    return f"qr_{_hash(f'{job_id}.{rule_name}')}"


def flag_id(ref_id: str, reason: str) -> str:
    return f"flg_{_hash(f'{ref_id}.{reason}')}"


def statement_id(
    job_id: str, path: str | None, start_line: int, text: str
) -> str:
    """A Statement: its job, file place and verbatim text.

    The place tells apart identical text written twice in one job.
    """
    return f"stmt_{_hash(f'{job_id}.{path}.{start_line}.{text}')}"
