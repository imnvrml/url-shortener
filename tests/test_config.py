from __future__ import annotations

import pytest

from url_shortener.config import ConfigError, Settings

ENV_VARS = [
    "DATABASE_PATH",
    "ADMIN_TOKEN",
    "BASE_URL",
    "RATE_LIMIT_PER_MINUTE",
    "REQUEST_TIMEOUT_SECONDS",
    "LOG_LEVEL",
]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def test_defaults_when_env_is_empty():
    s = Settings.from_env()
    assert s == Settings()
    assert s.admin_token is None


def test_reads_all_values_from_env(monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", "/data/links.db")
    monkeypatch.setenv("ADMIN_TOKEN", "s3cret")
    monkeypatch.setenv("BASE_URL", "https://sho.rt/")
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "10")
    monkeypatch.setenv("REQUEST_TIMEOUT_SECONDS", "2.5")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    s = Settings.from_env()
    assert s.database_path == "/data/links.db"
    assert s.admin_token == "s3cret"
    assert s.base_url == "https://sho.rt"
    assert s.rate_limit_per_minute == 10
    assert s.request_timeout_seconds == 2.5
    assert s.log_level == "DEBUG"


def test_blank_values_fall_back_to_defaults(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "   ")
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "")
    s = Settings.from_env()
    assert s.admin_token is None
    assert s.rate_limit_per_minute == Settings().rate_limit_per_minute


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("RATE_LIMIT_PER_MINUTE", "abc"),
        ("RATE_LIMIT_PER_MINUTE", "0"),
        ("REQUEST_TIMEOUT_SECONDS", "fast"),
        ("REQUEST_TIMEOUT_SECONDS", "-1"),
    ],
)
def test_invalid_numbers_raise(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ConfigError, match=name):
        Settings.from_env()
