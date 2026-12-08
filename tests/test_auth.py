from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from conftest import ADMIN_TOKEN
from url_shortener.config import Settings
from url_shortener.main import create_app


def test_issue_api_key_returns_secret_once(client):
    resp = client.post(
        "/v1/api-keys", json={"name": "carol"}, headers={"X-Admin-Token": ADMIN_TOKEN}
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "carol"
    assert body["api_key"].startswith("usk_")
    assert body["key_prefix"] == body["api_key"][:8]


def test_api_key_is_stored_hashed(client, settings):
    key = client.post(
        "/v1/api-keys", json={"name": "dave"}, headers={"X-Admin-Token": ADMIN_TOKEN}
    ).json()["api_key"]
    conn = sqlite3.connect(settings.database_path)
    stored = [row[0] for row in conn.execute("SELECT key_hash FROM api_keys")]
    conn.close()
    assert key not in stored
    assert all(len(h) == 64 for h in stored)


def test_issue_api_key_requires_admin_token(client):
    resp = client.post("/v1/api-keys", json={"name": "eve"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


def test_issue_api_key_rejects_wrong_admin_token(client):
    resp = client.post("/v1/api-keys", json={"name": "eve"}, headers={"X-Admin-Token": "nope"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "forbidden"


def test_admin_disabled_without_admin_token(tmp_path):
    app = create_app(Settings(database_path=str(tmp_path / "x.db"), admin_token=None))
    with TestClient(app) as c:
        resp = c.post("/v1/api-keys", json={"name": "x"}, headers={"X-Admin-Token": "any"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "admin_disabled"


def test_issue_api_key_validates_name(client):
    resp = client.post("/v1/api-keys", json={"name": "   "}, headers={"X-Admin-Token": ADMIN_TOKEN})
    assert resp.status_code == 422


def test_links_require_api_key(client):
    resp = client.get("/v1/links")
    assert resp.status_code == 401
    assert resp.headers["WWW-Authenticate"] == "ApiKey"
    assert resp.json()["error"]["message"] == "Missing X-API-Key header"


def test_links_reject_invalid_api_key(client):
    resp = client.get("/v1/links", headers={"X-API-Key": "usk_invalid"})
    assert resp.status_code == 401
    assert resp.json()["error"]["message"] == "Invalid API key"


def test_users_cannot_see_each_others_links(client, alice, bob):
    code = client.post("/v1/links", json={"url": "https://example.com/a"}, headers=alice).json()[
        "code"
    ]
    assert client.get(f"/v1/links/{code}", headers=bob).status_code == 404
    assert client.delete(f"/v1/links/{code}", headers=bob).status_code == 404
    assert client.get("/v1/links", headers=bob).json()["total"] == 0
    # The owner still has it.
    assert client.get(f"/v1/links/{code}", headers=alice).status_code == 200
