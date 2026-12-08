"""Runtime configuration, read exclusively from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


class ConfigError(ValueError):
    """Raised when an environment variable holds an invalid value."""


def _env_str(name: str, default: str | None) -> str | None:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc
    if value < minimum:
        raise ConfigError(f"{name} must be >= {minimum}, got {value}")
    return value


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from exc
    if value <= 0:
        raise ConfigError(f"{name} must be > 0, got {value}")
    return value


@dataclass(frozen=True)
class Settings:
    """Service settings. Defaults are safe for local development only."""

    database_path: str = "data/url_shortener.db"
    admin_token: str | None = None
    base_url: str = "http://localhost:8000"
    rate_limit_per_minute: int = 60
    request_timeout_seconds: float = 5.0
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> Settings:
        defaults = cls()
        return cls(
            database_path=_env_str("DATABASE_PATH", defaults.database_path) or "",
            admin_token=_env_str("ADMIN_TOKEN", None),
            base_url=(_env_str("BASE_URL", defaults.base_url) or "").rstrip("/"),
            rate_limit_per_minute=_env_int("RATE_LIMIT_PER_MINUTE", defaults.rate_limit_per_minute),
            request_timeout_seconds=_env_float(
                "REQUEST_TIMEOUT_SECONDS", defaults.request_timeout_seconds
            ),
            log_level=(_env_str("LOG_LEVEL", defaults.log_level) or "INFO").upper(),
        )
