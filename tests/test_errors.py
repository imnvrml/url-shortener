from __future__ import annotations

from fastapi.testclient import TestClient


def test_unexpected_exception_returns_500_json(app):
    @app.get("/v1/boom")
    def boom():
        raise RuntimeError("kaboom")

    with TestClient(app, raise_server_exceptions=False) as c:
        resp = c.get("/v1/boom")
    assert resp.status_code == 500
    body = resp.json()
    assert body["error"]["code"] == "internal_error"
    # Internal details must not leak to clients.
    assert "kaboom" not in resp.text
