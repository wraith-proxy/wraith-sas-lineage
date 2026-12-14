"""
Load provenance.json into a SQLite/Turso database.

Rebuilds the database from schema/turso.sql on every load.
"""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from sas_lineage.ids import flag_id as make_flag_id

_DEFAULT_DDL = Path(__file__).parents[3] / "schema" / "turso.sql"


class ProvenanceLoader:
    """Load provenance.json entities into a SQLite/Turso database.

    The database is a derived cache: it is rebuilt from the DDL into a temp
    file and swapped over ``db_path`` on ``close()``, so there are no
    migrations, orphan rows or stale CHECK lists.
    """

    def __init__(self, db_path: Path, ddl_path: Path = _DEFAULT_DDL) -> None:
        self.db_path = db_path
        self.ddl_path = ddl_path
        self._tmp_path = db_path.with_name(db_path.name + ".tmp")
        self._conn: sqlite3.Connection | None = None

    def connect(self) -> None:
        """Start a fresh database from the DDL (raises if it is missing)."""
        ddl = self.ddl_path.read_text()
        self._tmp_path.unlink(missing_ok=True)
        self._conn = sqlite3.connect(self._tmp_path)
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(ddl)
        self._conn.commit()

    def close(self) -> None:
        """Swap the rebuilt database into place."""
        if self._conn:
            self._conn.close()
            self._conn = None
            for suffix in ("-wal", "-shm"):
                Path(str(self.db_path) + suffix).unlink(missing_ok=True)
            os.replace(self._tmp_path, self.db_path)

    def _abandon(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None
        self._tmp_path.unlink(missing_ok=True)

    def load(self, provenance: Path | dict) -> None:
        """Insert all entities, by column name.

        Accepts a path to provenance.json or an already-parsed (and possibly
        enriched) dict. On failure the previous database is left untouched.
        """
        data = (
            provenance
            if isinstance(provenance, dict)
            else json.loads(Path(provenance).read_text())
        )
        assert self._conn, "Call connect() first"
        try:
            self._insert_all(data)
        except Exception:
            self._abandon()
            raise

    def _insert_all(self, data: dict) -> None:
        conn = self._conn
        assert conn

        for row in data.get("tables", []):
            conn.execute(
                "INSERT OR REPLACE INTO tables "
                "(id, name, libref, engine, path, layer, is_remote, "
                "meta_id, is_intermediate, path_resolved) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    row["id"],
                    row["name"],
                    row["libref"],
                    row["engine"],
                    row["path"],
                    row["layer"],
                    int(row["is_remote"]),
                    row.get("meta_id"),
                    int(row.get("is_intermediate", False)),
                    row.get("path_resolved", ""),
                ),
            )

        for row in data.get("libref_aliases", []):
            conn.execute(
                "INSERT OR REPLACE INTO libref_aliases "
                "(table_id_a, table_id_b, path) VALUES (?,?,?)",
                (row["table_id_a"], row["table_id_b"], row["path"]),
            )

        for row in data.get("columns", []):
            conn.execute(
                "INSERT OR REPLACE INTO columns "
                "(id, table_id, name, layer, data_type, nullable) "
                "VALUES (?,?,?,?,?,?)",
                (
                    row["id"],
                    row["table_id"],
                    row["name"],
                    row["layer"],
                    row["data_type"],
                    int(row["nullable"]),
                ),
            )

        for row in data.get("jobs", []):
            conn.execute(
                "INSERT OR REPLACE INTO jobs "
                "(id, name, flow_id, frequency, frequency_evidence, "
                "owner, domain, meta_id, folder_path, inputs, outputs) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    row["id"],
                    row["name"],
                    row.get("flow_id"),
                    row.get("frequency"),
                    json.dumps(row.get("frequency_evidence", [])),
                    row.get("owner"),
                    row.get("domain"),
                    row.get("meta_id"),
                    row.get("folder_path"),
                    json.dumps(sorted(row.get("inputs", []))),
                    json.dumps(sorted(row.get("outputs", []))),
                ),
            )

        for row in data.get("lineage_chain", []):
            conn.execute(
                "INSERT OR REPLACE INTO lineage_chain "
                "(id, mart_column_id, source_column_id, chain_order, "
                "job_id, step_name, step_type, transformation_logic, "
                "data_type_at_step, nullable_at_step, unmappable_reason, "
                "evidence, hop_id, transform_type, confirmed_by) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    row["id"],
                    row["mart_column_id"],
                    row["source_column_id"],
                    row["chain_order"],
                    row["job_id"],
                    row["step_name"],
                    row["step_type"],
                    row.get("transformation_logic", ""),
                    row.get("data_type_at_step"),
                    (
                        int(row["nullable_at_step"])
                        if row.get("nullable_at_step") is not None
                        else None
                    ),
                    row.get("unmappable_reason"),
                    row.get("evidence"),
                    row["hop_id"],
                    row.get("transform_type"),
                    json.dumps(sorted(row.get("confirmed_by", []))),
                ),
            )

        for row in data.get("table_lineage", []):
            conn.execute(
                "INSERT OR REPLACE INTO table_lineage "
                "(id, source_table_id, target_table_id, job_id, "
                "step_name, transform_type, evidence) "
                "VALUES (?,?,?,?,?,?,?)",
                (
                    row["id"],
                    row["source_table_id"],
                    row["target_table_id"],
                    row["job_id"],
                    row["step_name"],
                    row.get("transform_type", ""),
                    row.get("evidence"),
                ),
            )

        for row in data.get("quality_rules", []):
            conn.execute(
                "INSERT OR REPLACE INTO quality_rules "
                "(id, job_id, rule_name, rule_definition, "
                "applies_to_column_id) VALUES (?,?,?,?,?)",
                (
                    row["id"],
                    row["job_id"],
                    row["rule_name"],
                    row["rule_definition"],
                    row.get("applies_to_column_id"),
                ),
            )

        for row in data.get("flags", []):
            conn.execute(
                "INSERT OR REPLACE INTO flags "
                "(id, ref_id, reason, context, snippet) "
                "VALUES (?,?,?,?,?)",
                (
                    make_flag_id(row["ref_id"], row["reason"]),
                    row["ref_id"],
                    row["reason"],
                    row.get("context", ""),
                    row.get("snippet", ""),
                ),
            )

        conn.commit()
