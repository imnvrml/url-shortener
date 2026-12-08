"""API-key authentication.

Keys are random 256-bit secrets. Only their SHA-256 hash is stored, so a leaked
database does not reveal usable keys. The admin token comes from the
``ADMIN_TOKEN`` environment variable and is compared in constant time.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader

from .config import Settings
from .deps import get_db, get_settings
from .errors import APIError

KEY_PREFIX = "usk_"

api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    scheme_name="ApiKeyAuth",
    description="Per-user API key issued by an administrator via POST /v1/api-keys.",
)
admin_token_header = APIKeyHeader(
    name="X-Admin-Token",
    auto_error=False,
    scheme_name="AdminTokenAuth",
    description="Administrator token configured through the ADMIN_TOKEN environment variable.",
)


@dataclass(frozen=True)
class Principal:
    """The authenticated caller."""

    key_id: int
    name: str
    key_prefix: str


def generate_api_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(32)


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def _unauthorized(message: str) -> APIError:
    return APIError(401, "unauthorized", message, headers={"WWW-Authenticate": "ApiKey"})


def require_api_key(
    request: Request,
    db: Annotated[sqlite3.Connection, Depends(get_db)],
    api_key: Annotated[str | None, Depends(api_key_header)],
) -> Principal:
    if not api_key:
        raise _unauthorized("Missing X-API-Key header")
    row = db.execute(
        "SELECT id, name, key_prefix FROM api_keys WHERE key_hash = ?",
        (hash_api_key(api_key),),
    ).fetchone()
    if row is None:
        raise _unauthorized("Invalid API key")
    principal = Principal(key_id=row["id"], name=row["name"], key_prefix=row["key_prefix"])
    request.state.principal = principal
    return principal


def require_admin(
    settings: Annotated[Settings, Depends(get_settings)],
    token: Annotated[str | None, Depends(admin_token_header)],
) -> None:
    if not settings.admin_token:
        raise APIError(
            403, "admin_disabled", "Administration is disabled: ADMIN_TOKEN is not configured"
        )
    if not token:
        raise _unauthorized("Missing X-Admin-Token header")
    if not hmac.compare_digest(token.encode("utf-8"), settings.admin_token.encode("utf-8")):
        raise APIError(403, "forbidden", "Invalid admin token")
