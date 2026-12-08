from __future__ import annotations

import pytest

from url_shortener import repository


def create(client, headers, **body):
    return client.post("/v1/links", json=body, headers=headers)


def test_create_link_generates_code(client, alice):
    resp = create(client, alice, url="https://example.com/very/long/path?q=1")
    assert resp.status_code == 201
    body = resp.json()
    assert len(body["code"]) == repository.CODE_LENGTH
    assert body["short_url"] == f"http://short.test/v1/r/{body['code']}"
    assert body["target_url"] == "https://example.com/very/long/path?q=1"
    assert body["is_custom"] is False
    assert body["expires_at"] is None
    assert body["clicks"] == 0
    assert resp.headers["Location"] == f"/v1/links/{body['code']}"


def test_create_link_with_custom_alias(client, alice):
    resp = create(client, alice, url="https://example.com", alias="my-link_1")
    assert resp.status_code == 201
    assert resp.json()["code"] == "my-link_1"
    assert resp.json()["is_custom"] is True


def test_duplicate_alias_conflicts(client, alice, bob):
    assert create(client, alice, url="https://a.example", alias="taken").status_code == 201
    resp = create(client, bob, url="https://b.example", alias="taken")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "alias_taken"


def test_expired_alias_can_be_reclaimed(client, alice, bob, clock):
    create(client, alice, url="https://a.example", alias="temp", expires_in_seconds=60)
    clock.advance(61)
    resp = create(client, bob, url="https://b.example", alias="temp")
    assert resp.status_code == 201
    assert client.get("/v1/r/temp", follow_redirects=False).headers["location"] == (
        "https://b.example"
    )


def test_duplicate_url_returns_existing_link(client, alice):
    first = create(client, alice, url="https://example.com/dup")
    second = create(client, alice, url="https://example.com/dup")
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["code"] == first.json()["code"]
    assert client.get("/v1/links", headers=alice).json()["total"] == 1


def test_duplicate_url_is_per_user(client, alice, bob):
    a = create(client, alice, url="https://example.com/dup").json()["code"]
    b = create(client, bob, url="https://example.com/dup")
    assert b.status_code == 201
    assert b.json()["code"] != a


def test_duplicate_url_with_expiry_creates_new_link(client, alice):
    a = create(client, alice, url="https://example.com/dup").json()["code"]
    b = create(client, alice, url="https://example.com/dup", expires_in_seconds=3600)
    assert b.status_code == 201
    assert b.json()["code"] != a


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"url": "ftp://example.com"}, "url"),
        ({"url": "not a url"}, "url"),
        ({"url": "https://"}, "url"),
        ({"url": "javascript:alert(1)"}, "url"),
        ({"url": "https://user:pw@example.com"}, "url"),
        ({"url": "https://example.com/" + "a" * 2100}, "url"),
        ({"url": "https://example.com", "alias": "ab"}, "alias"),
        ({"url": "https://example.com", "alias": "bad alias!"}, "alias"),
        ({"url": "https://example.com", "expires_in_seconds": 10}, "expires_in_seconds"),
        ({"url": "https://example.com", "expires_in_seconds": 10**9}, "expires_in_seconds"),
        ({"url": "https://example.com", "unknown": 1}, "unknown"),
        ({}, "url"),
    ],
)
def test_create_link_validation(client, alice, body, field):
    resp = create(client, alice, **body)
    assert resp.status_code == 422
    error = resp.json()["error"]
    assert error["code"] == "validation_error"
    assert any(d["field"] == field for d in error["details"]), error


def test_create_link_rejects_non_json_body(client, alice):
    resp = client.post(
        "/v1/links", content="url=x", headers={**alice, "Content-Type": "text/plain"}
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"


def test_cannot_shorten_own_domain(client, alice):
    resp = create(client, alice, url="http://short.test/v1/r/abc")
    assert resp.status_code == 422


def test_list_links_paginates(client, alice):
    for i in range(5):
        create(client, alice, url=f"https://example.com/{i}")
    page = client.get("/v1/links?limit=2&offset=1", headers=alice).json()
    assert page["total"] == 5
    assert page["limit"] == 2
    assert page["offset"] == 1
    assert len(page["items"]) == 2


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1", "limit=abc"])
def test_list_links_validates_query(client, alice, query):
    resp = client.get(f"/v1/links?{query}", headers=alice)
    assert resp.status_code == 422
    assert resp.json()["error"]["details"][0]["location"] == "query"


def test_get_and_delete_link(client, alice):
    code = create(client, alice, url="https://example.com/x").json()["code"]
    assert client.get(f"/v1/links/{code}", headers=alice).json()["code"] == code
    assert client.delete(f"/v1/links/{code}", headers=alice).status_code == 204
    assert client.get(f"/v1/links/{code}", headers=alice).status_code == 404
    assert client.get(f"/v1/r/{code}", follow_redirects=False).status_code == 404


def test_get_unknown_link_returns_404(client, alice):
    resp = client.get("/v1/links/doesnotexist", headers=alice)
    assert resp.status_code == 404
    error = resp.json()["error"]
    assert error["code"] == "not_found"
    assert error["message"] == "Link not found"
    assert error["request_id"] == resp.headers["X-Request-ID"]


def test_invalid_code_in_path_is_rejected(client, alice):
    resp = client.get("/v1/links/a%20b", headers=alice)
    assert resp.status_code == 422


def test_redirect_follows_and_counts_clicks(client, alice):
    code = create(client, alice, url="https://example.com/target").json()["code"]
    for _ in range(3):
        resp = client.get(f"/v1/r/{code}", follow_redirects=False)
        assert resp.status_code == 307
        assert resp.headers["location"] == "https://example.com/target"
        assert resp.headers["cache-control"] == "no-store"
    assert client.get(f"/v1/links/{code}", headers=alice).json()["clicks"] == 3


def test_redirect_unknown_code(client):
    resp = client.get("/v1/r/nothere", follow_redirects=False)
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


def test_redirect_expired_link_returns_410(client, alice, clock):
    body = create(client, alice, url="https://example.com/e", expires_in_seconds=60).json()
    assert body["expires_at"] is not None
    assert client.get(f"/v1/r/{body['code']}", follow_redirects=False).status_code == 307
    clock.advance(60)
    resp = client.get(f"/v1/r/{body['code']}", follow_redirects=False)
    assert resp.status_code == 410
    assert resp.json()["error"]["code"] == "link_expired"


def test_unknown_route_uses_error_format(client):
    resp = client.get("/v1/nope")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "not_found"


def test_wrong_method_uses_error_format(client):
    resp = client.put("/v1/links")
    assert resp.status_code == 405
    assert resp.json()["error"]["code"] == "method_not_allowed"


def test_code_generation_retries_on_collision(client, alice, monkeypatch):
    first = create(client, alice, url="https://example.com/1").json()["code"]
    codes = iter([first, "Fresh01"])
    monkeypatch.setattr(repository, "generate_code", lambda: next(codes))
    resp = create(client, alice, url="https://example.com/2")
    assert resp.status_code == 201
    assert resp.json()["code"] == "Fresh01"


def test_code_space_exhausted_returns_503(client, alice, monkeypatch):
    taken = create(client, alice, url="https://example.com/1").json()["code"]
    monkeypatch.setattr(repository, "generate_code", lambda: taken)
    resp = create(client, alice, url="https://example.com/2")
    assert resp.status_code == 503
