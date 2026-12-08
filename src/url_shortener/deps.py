"""Shared FastAPI dependencies."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from datetime import datetime

from fastapi import Request

from . import db
from .config import Settings

Clock = Callable[[], datetime]


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_clock(request: Request) -> Clock:
    return request.app.state.clock


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    """Yield a per-request connection.

    Writes are committed explicitly by the repository (``with conn:``), so the
    commit never depends on when FastAPI runs dependency teardown. Anything left
    uncommitted is rolled back when the connection closes.
    """
    conn = db.connect(request.app.state.settings.database_path)
    try:
        yield conn
    finally:
        conn.close()
