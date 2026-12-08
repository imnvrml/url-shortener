"""Data access for API keys and links."""

from __future__ import annotations

import secrets
import sqlite3
import string
from dataclasses import dataclass
from datetime import datetime, timedelta

CODE_ALPHABET = string.ascii_letters + string.digits
CODE_LENGTH = 7
MAX_CODE_ATTEMPTS = 10


class AliasTakenError(Exception):
    """The requested custom alias is already used by an active link."""


class CodeSpaceExhaustedError(Exception):
    """Could not find a free random code (practically impossible with 62^7 codes)."""


@dataclass(frozen=True)
class LinkRecord:
    code: str
    target_url: str
    owner_id: int
    is_custom: bool
    created_at: datetime
    expires_at: datetime | None
    clicks: int

    def is_expired(self, now: datetime) -> bool:
        return self.expires_at is not None and self.expires_at <= now


def _to_record(row: sqlite3.Row) -> LinkRecord:
    return LinkRecord(
        code=row["code"],
        target_url=row["target_url"],
        owner_id=row["owner_id"],
        is_custom=bool(row["is_custom"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        expires_at=datetime.fromisoformat(row["expires_at"]) if row["expires_at"] else None,
        clicks=row["clicks"],
    )


# --- API keys ---------------------------------------------------------------


def create_api_key(
    conn: sqlite3.Connection, name: str, key_hash: str, key_prefix: str, now: datetime
) -> int:
    with conn:
        cur = conn.execute(
            "INSERT INTO api_keys (name, key_hash, key_prefix, created_at) VALUES (?, ?, ?, ?)",
            (name, key_hash, key_prefix, now.isoformat()),
        )
    return int(cur.lastrowid or 0)


# --- Links ------------------------------------------------------------------


def generate_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def get_link(conn: sqlite3.Connection, code: str) -> LinkRecord | None:
    row = conn.execute("SELECT * FROM links WHERE code = ?", (code,)).fetchone()
    return _to_record(row) if row else None


def find_reusable_link(
    conn: sqlite3.Connection, owner_id: int, target_url: str
) -> LinkRecord | None:
    """Duplicate handling: an owner's existing auto-generated, non-expiring link."""
    row = conn.execute(
        """
        SELECT * FROM links
        WHERE owner_id = ? AND target_url = ? AND is_custom = 0 AND expires_at IS NULL
        ORDER BY created_at LIMIT 1
        """,
        (owner_id, target_url),
    ).fetchone()
    return _to_record(row) if row else None


def create_link(
    conn: sqlite3.Connection,
    *,
    owner_id: int,
    target_url: str,
    alias: str | None,
    expires_in_seconds: int | None,
    now: datetime,
) -> LinkRecord:
    expires_at = now + timedelta(seconds=expires_in_seconds) if expires_in_seconds else None
    with conn:
        if alias is not None:
            existing = get_link(conn, alias)
            if existing is not None:
                if not existing.is_expired(now):
                    raise AliasTakenError(alias)
                # An expired alias may be claimed again.
                conn.execute("DELETE FROM links WHERE code = ?", (alias,))
            code = alias
            try:
                _insert(conn, code, target_url, owner_id, True, now, expires_at)
            except sqlite3.IntegrityError as exc:  # lost a race for the same alias
                raise AliasTakenError(alias) from exc
        else:
            for _ in range(MAX_CODE_ATTEMPTS):
                code = generate_code()
                try:
                    _insert(conn, code, target_url, owner_id, False, now, expires_at)
                    break
                except sqlite3.IntegrityError:
                    continue
            else:
                raise CodeSpaceExhaustedError()
    return LinkRecord(
        code=code,
        target_url=target_url,
        owner_id=owner_id,
        is_custom=alias is not None,
        created_at=now,
        expires_at=expires_at,
        clicks=0,
    )


def _insert(
    conn: sqlite3.Connection,
    code: str,
    target_url: str,
    owner_id: int,
    is_custom: bool,
    now: datetime,
    expires_at: datetime | None,
) -> None:
    conn.execute(
        """
        INSERT INTO links (code, target_url, owner_id, is_custom, created_at, expires_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            code,
            target_url,
            owner_id,
            int(is_custom),
            now.isoformat(),
            expires_at.isoformat() if expires_at else None,
        ),
    )


def list_links(
    conn: sqlite3.Connection, owner_id: int, limit: int, offset: int
) -> tuple[list[LinkRecord], int]:
    total = conn.execute("SELECT COUNT(*) FROM links WHERE owner_id = ?", (owner_id,)).fetchone()[0]
    rows = conn.execute(
        """
        SELECT * FROM links WHERE owner_id = ?
        ORDER BY created_at DESC, code LIMIT ? OFFSET ?
        """,
        (owner_id, limit, offset),
    ).fetchall()
    return [_to_record(r) for r in rows], int(total)


def delete_link(conn: sqlite3.Connection, code: str) -> None:
    with conn:
        conn.execute("DELETE FROM links WHERE code = ?", (code,))


def record_click(conn: sqlite3.Connection, code: str) -> None:
    with conn:
        conn.execute("UPDATE links SET clicks = clicks + 1 WHERE code = ?", (code,))
