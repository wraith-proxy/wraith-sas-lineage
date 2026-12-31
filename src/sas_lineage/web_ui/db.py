"""SQLite/Turso connection helper for the web UI."""

from __future__ import annotations

import sqlite3
from pathlib import Path


def get_connection(db_path: Path) -> sqlite3.Connection:
    """Opens a SQLite connection with named rows and foreign keys on.

    Rows can be read by column name, and foreign key references are enforced on
    every write made through the connection.

    Args:
        db_path: Path to the SQLite database file to open.

    Returns:
        An open connection to the database.
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def query(
    conn: sqlite3.Connection, sql: str, params: tuple = ()
) -> list[dict]:
    """Runs a SQL statement and returns every row as a dict.

    Args:
        conn: Open connection to run the statement on.
        sql: SQL statement to execute, with ? placeholders for values.
        params: Values bound to the placeholders in sql, in order.

    Returns:
        All result rows, each as a dict keyed by column name.
    """
    cur = conn.execute(sql, params)
    return [dict(row) for row in cur.fetchall()]


def find_columns(conn: sqlite3.Connection, name: str) -> list[dict]:
    """Finds columns by name or table.name, case-insensitively.

    A name containing a dot is split at its last dot, so the part before it
    must match the table name and the part after it the column name. Matches
    are ordered by library, table and column name.

    Args:
        conn: Open connection to the metadata database.
        name: Column name, or table.name to also limit the table.

    Returns:
        Matching columns, each as a dict with id, name, libref and table_name.
    """
    table = None
    if "." in name:
        table, name = name.rsplit(".", 1)
    sql = (
        "SELECT c.id, c.name, t.libref, t.name AS table_name "
        "FROM columns c JOIN tables t ON t.id = c.table_id "
        "WHERE c.name LIKE ?"
    )
    params = (name,)
    if table:
        sql += " AND t.name LIKE ?"
        params = (name, table)
    sql += " ORDER BY t.libref, t.name, c.name"
    return query(conn, sql, params)
