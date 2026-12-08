from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3

import pytest
from fastapi.testclient import TestClient

from url_shortener import __version__
from url_shortener.config import Settings
from url_shortener.logging_config import JsonFormatter, configure_logging
from url_shortener.main import create_app
from url_shortener.ratelimit import MAX_TRACKED_CLIENTS, RateLimiter

# --- Health -----------------------------------------------------------------


def test_health_ok(client):
    resp = client.get("/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "version": __version__, "checks": {"database": "ok"}}


def test_health_degraded_when_database_unavailable(client, settings):
    conn = sqlite3.connect(settings.database_path)
    conn.execute("DROP TABLE links")
    conn.commit()
    conn.close()
    resp = client.get("/v1/health")
    assert resp.status_code == 503
    assert resp.json()["status"] == "degraded"
    assert resp.json()["checks"]["database"] == "unavailable"


def test_database_directory_is_created(tmp_path):
    path = tmp_path / "nested" / "dir" / "db.sqlite3"
    with TestClient(create_app(Settings(database_path=str(path)))) as c:
        assert c.get("/v1/health").status_code == 200
    assert os.path.exists(path)


# --- Request ids and logging ------------------------------------------------


def test_request_id_is_generated(client):
    resp = client.get("/v1/health")
    assert len(resp.headers["X-Request-ID"]) == 32


def test_valid_incoming_request_id_is_propagated(client):
    resp = client.get("/v1/r/missing", headers={"X-Request-ID": "trace-123"})
    assert resp.headers["X-Request-ID"] == "trace-123"
    assert resp.json()["error"]["request_id"] == "trace-123"


def test_invalid_incoming_request_id_is_replaced(client):
    resp = client.get("/v1/health", headers={"X-Request-ID": "bad id\twith spaces"})
    assert resp.headers["X-Request-ID"] != "bad id\twith spaces"


def test_access_log_is_structured_and_has_no_secrets(client, alice, caplog):
    caplog.set_level(logging.INFO, logger="url_shortener.access")
    client.get("/v1/links?limit=5", headers=alice)
    records = [r for r in caplog.records if r.name == "url_shortener.access"]
    assert records, "expected an access log entry"
    record = records[-1]
    line = json.loads(JsonFormatter().format(record))
    assert line["message"] == "request"
    assert line["method"] == "GET"
    assert line["path"] == "/v1/links"
    assert line["status"] == 200
    assert line["api_key_prefix"] == alice["X-API-Key"][:8]
    assert isinstance(line["duration_ms"], float)
    assert alice["X-API-Key"] not in json.dumps(line)


def test_json_formatter_includes_exception():
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        record = logging.LogRecord("x", logging.ERROR, __file__, 1, "failed %s", ("op",), None)
        record.exc_info = sys.exc_info()
    line = json.loads(JsonFormatter().format(record))
    assert line["message"] == "failed op"
    assert line["level"] == "ERROR"
    assert "ValueError: boom" in line["exception"]


def test_configure_logging_installs_json_handler():
    configure_logging("WARNING")
    root = logging.getLogger()
    assert root.level == logging.WARNING
    assert isinstance(root.handlers[0].formatter, JsonFormatter)
    assert logging.getLogger("uvicorn.access").disabled


# --- Errors never crash the service ------------------------------------------


def test_unhandled_error_returns_json_500_with_request_id(app):
    @app.get("/v1/explode")
    def explode():
        raise RuntimeError("secret internals")

    with TestClient(app, raise_server_exceptions=False) as c:
        resp = c.get("/v1/explode")
        assert resp.status_code == 500
        assert resp.json()["error"]["code"] == "internal_error"
        assert resp.json()["error"]["request_id"] == resp.headers["X-Request-ID"]
        assert "secret internals" not in resp.text
        # The service keeps serving afterwards.
        assert c.get("/v1/health").status_code == 200


def test_oversized_body_is_rejected(client, alice):
    resp = client.post(
        "/v1/links",
        content=b'{"url": "https://example.com/' + b"a" * 20_000 + b'"}',
        headers={**alice, "Content-Type": "application/json"},
    )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "payload_too_large"


# --- Timeouts ---------------------------------------------------------------


def test_slow_request_times_out(tmp_path):
    app = create_app(Settings(database_path=str(tmp_path / "t.db"), request_timeout_seconds=0.05))

    @app.get("/v1/slow")
    async def slow():
        await asyncio.sleep(1)
        return {}

    with TestClient(app) as c:
        resp = c.get("/v1/slow")
    assert resp.status_code == 504
    assert resp.json()["error"]["code"] == "timeout"


# --- Rate limiting ------------------------------------------------------------


def test_rate_limit_returns_429_with_retry_after(tmp_path):
    app = create_app(Settings(database_path=str(tmp_path / "r.db"), rate_limit_per_minute=3))
    with TestClient(app) as c:
        statuses = [c.get("/v1/r/nothere").status_code for _ in range(4)]
        assert statuses == [404, 404, 404, 429]
        resp = c.get("/v1/r/nothere")
        assert resp.status_code == 429
        assert resp.json()["error"]["code"] == "rate_limited"
        assert int(resp.headers["Retry-After"]) >= 1
        assert resp.headers["X-RateLimit-Remaining"] == "0"
        # Health checks are never throttled.
        assert c.get("/v1/health").status_code == 200


def test_rate_limit_headers_on_success(client):
    resp = client.get("/v1/r/nothere")
    assert resp.headers["X-RateLimit-Limit"] == "1000"
    assert int(resp.headers["X-RateLimit-Remaining"]) == 999


class FakeTime:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


def test_token_bucket_refills_over_time():
    t = FakeTime()
    limiter = RateLimiter(per_minute=60, clock=t)  # one token per second
    for _ in range(60):
        assert limiter.check("a").allowed
    denied = limiter.check("a")
    assert not denied.allowed
    assert denied.retry_after_seconds == 1
    t.t += 1.0
    assert limiter.check("a").allowed
    # Other clients have their own bucket.
    assert limiter.check("b").allowed


def test_rate_limiter_rejects_invalid_limit():
    with pytest.raises(ValueError):
        RateLimiter(per_minute=0)


def test_rate_limiter_bounds_memory():
    t = FakeTime()
    limiter = RateLimiter(per_minute=1, clock=t)
    for i in range(MAX_TRACKED_CLIENTS):
        limiter.check(f"c{i}")
    # All buckets are recent, so pruning must evict the oldest half.
    limiter.check("newcomer")
    assert len(limiter._buckets) <= MAX_TRACKED_CLIENTS // 2 + 1

    # After the refill period every bucket is stale and gets dropped.
    limiter = RateLimiter(per_minute=1, clock=t)
    for i in range(MAX_TRACKED_CLIENTS):
        limiter.check(f"d{i}")
    t.t += 120
    limiter.check("later")
    assert len(limiter._buckets) == 1
