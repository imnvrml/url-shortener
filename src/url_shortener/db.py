"""SQLite persistence: connection handling and schema."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS api_keys (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    key_hash    TEXT    NOT NULL UNIQUE,
    key_prefix  TEXT    NOT NULL,
    created_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS links (
    code        TEXT    PRIMARY KEY,
    target_url  TEXT    NOT NULL,
    owner_id    INTEGER NOT NULL REFERENCES api_keys(id) ON DELETE CASCADE,
    is_custom   INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT    NOT NULL,
    expires_at  TEXT,
    clicks      INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_links_owner_url ON links (owner_id, target_url);
"""

# Seconds SQLite waits for a lock before raising "database is locked".
BUSY_TIMEOUT_SECONDS = 5.0


def connect(database_path: str) -> sqlite3.Connection:
    """Open a new connection. One connection is used per request."""
    conn = sqlite3.connect(database_path, timeout=BUSY_TIMEOUT_SECONDS, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(database_path: str) -> None:
    """Create the database file, its parent directory and the schema if missing."""
    Path(database_path).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(database_path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()
