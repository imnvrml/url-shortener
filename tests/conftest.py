from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from url_shortener.config import Settings
from url_shortener.main import create_app

ADMIN_TOKEN = "test-admin-token"


class FakeClock:
    """A controllable clock so expiry can be tested without sleeping."""

    def __init__(self) -> None:
        self.now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        database_path=str(tmp_path / "test.db"),
        admin_token=ADMIN_TOKEN,
        base_url="http://short.test",
        rate_limit_per_minute=1000,
    )


@pytest.fixture
def app(settings, clock):
    return create_app(settings, clock=clock)


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


def issue_key(client: TestClient, name: str = "alice") -> str:
    resp = client.post("/v1/api-keys", json={"name": name}, headers={"X-Admin-Token": ADMIN_TOKEN})
    assert resp.status_code == 201, resp.text
    return resp.json()["api_key"]


@pytest.fixture
def alice(client) -> dict[str, str]:
    return {"X-API-Key": issue_key(client, "alice")}


@pytest.fixture
def bob(client) -> dict[str, str]:
    return {"X-API-Key": issue_key(client, "bob")}
