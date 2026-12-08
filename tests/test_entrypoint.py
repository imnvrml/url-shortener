from __future__ import annotations

from url_shortener import __main__ as entry


def test_main_reads_host_and_port_from_env(monkeypatch):
    captured = {}
    monkeypatch.setattr(entry.uvicorn, "run", lambda *a, **kw: captured.update(kw, target=a[0]))
    monkeypatch.setenv("HOST", "10.0.0.5")
    monkeypatch.setenv("PORT", "9123")
    entry.main()
    assert captured["target"] == "url_shortener.main:create_app"
    assert captured["factory"] is True
    assert captured["host"] == "10.0.0.5"
    assert captured["port"] == 9123
    assert captured["access_log"] is False
