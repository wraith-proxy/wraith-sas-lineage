"""Load provenance.json into a SQLite/Turso database.

Rebuilds the database from turso.sql on every load.
"""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from sas_lineage.ids import flag_id as make_flag_id

_DEFAULT_DDL = Path(__file__).with_name("turso.sql")


class ProvenanceLoader:
    """Load provenance.json entities into a SQLite/Turso database.

    The database is a derived cache: it is rebuilt from the DDL into a temp
    file and swapped over ``db_path`` on ``close()``, so there are no
    migrations, orphan rows or stale CHECK lists.
    """

    def __init__(self, db_path: Path, ddl_path: Path = _DEFAULT_DDL) -> None:
        """Store the database and schema paths for later use.

        Args:
            db_path: Path of the SQLite database file to write.
            ddl_path: Path of the SQL schema file that defines the tables.
        """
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
        """Close the connection and delete the temporary file.

        Used when an insert fails, so no partial database is kept.
        """
        if self._conn:
            self._conn.close()
            self._conn = None
        self._tmp_path.unlink(missing_ok=True)

    def load(self, provenance: Path | dict) -> None:
        """Insert all entities, by column name.

        Accepts a path to provenance.json or an already-parsed (and possibly
        enriched) dict. On failure the previous database is left untouched.

        Args:
            provenance: Path to a provenance.json file, or a parsed dict of the
                same content.

        Raises:
            AssertionError: If connect() has not been called first.
            Exception: Any error raised while inserting; the temporary database
                is discarded and the error is re-raised.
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
        """Insert every entity list from data, then commit.

        Rows are written with INSERT OR REPLACE, so a row with an existing id
        replaces the old one. The connection must already be open.

        Args:
            data: Parsed provenance content, with one list per entity kind such
                as tables, columns and jobs.
        """
        conn = self._conn
        assert conn

        for row in data.get("tables", []):
            conn.execute(
                "INSERT OR REPLACE INTO tables "
                "(id, name, libref, engine, path, layer, is_remote, "
                "meta_id, is_intermediate, path_resolved, description, "
                "description_evidence, grain, grain_evidence, grain_doubt) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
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
                    row.get("description"),
                    row.get("description_evidence"),
                    json.dumps(row["grain"]) if row.get("grain") else None,
                    row.get("grain_evidence"),
                    row.get("grain_doubt"),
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
                "(id, table_id, name, layer, data_type, nullable, "
                "generated_in, person_confirmed_in, format, "
                "format_evidence, length, length_evidence, kind, "
                "kind_evidence, label, label_evidence, "
                "primary_key_position, stated_by_job) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    row["id"],
                    row["table_id"],
                    row["name"],
                    row["layer"],
                    row["data_type"],
                    int(row["nullable"]),
                    json.dumps(row.get("generated_in", [])),
                    json.dumps(row.get("person_confirmed_in", [])),
                    row.get("format"),
                    row.get("format_evidence"),
                    row.get("length"),
                    row.get("length_evidence"),
                    row.get("kind"),
                    row.get("kind_evidence"),
                    row.get("label"),
                    row.get("label_evidence"),
                    row.get("primary_key_position"),
                    json.dumps(row.get("stated_by_job", [])),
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
                "unmappable_reason, "
                "evidence, hop_id, transform_type, confirmed_by, fed_by) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    row["id"],
                    row["mart_column_id"],
                    row["source_column_id"],
                    row["chain_order"],
                    row["job_id"],
                    row["step_name"],
                    row["step_type"],
                    row.get("transformation_logic", ""),
                    row.get("unmappable_reason"),
                    row.get("evidence"),
                    row["hop_id"],
                    row.get("transform_type"),
                    json.dumps(sorted(row.get("confirmed_by", []))),
                    json.dumps(row["fed_by"]),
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

        for row in data.get("gaps", []):
            location = row.get("location")
            conn.execute(
                "INSERT OR REPLACE INTO gaps "
                "(id, job_id, step_name, table_id, column_id, reason, "
                "context, macro, location, source_table_ids) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    row["id"],
                    row["job_id"],
                    row["step_name"],
                    row["table_id"],
                    row.get("column_id"),
                    row["reason"],
                    row.get("context", ""),
                    row.get("macro"),
                    json.dumps(location) if location else None,
                    json.dumps(row.get("source_table_ids", [])),
                ),
            )

        # A params rule may name a column the estate does not have. Stored
        # without it, the rule would read as one on the whole job, so it is
        # left to the gaps report.
        column_ids = {c["id"] for c in data.get("columns", [])}
        for row in data.get("quality_rules", []):
            column_id = row.get("applies_to_column_id")
            if column_id and column_id not in column_ids:
                continue
            conn.execute(
                "INSERT OR REPLACE INTO quality_rules "
                "(id, job_id, rule_name, rule_definition, "
                "applies_to_column_id) VALUES (?,?,?,?,?)",
                (
                    row["id"],
                    row["job_id"],
                    row["rule_name"],
                    row["rule_definition"],
                    column_id,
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
