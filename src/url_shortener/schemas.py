"""Request and response models (also the source of the OpenAPI schemas)."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_URL_LENGTH = 2048
ALIAS_PATTERN = re.compile(r"^[A-Za-z0-9_-]{3,32}$")
MIN_EXPIRY_SECONDS = 60
MAX_EXPIRY_SECONDS = 365 * 24 * 3600


class ErrorDetail(BaseModel):
    location: str = Field(description="Where the problem is: body, query, path or header.")
    field: str | None = Field(default=None, description="Dotted path of the invalid field.")
    message: str


class ErrorBody(BaseModel):
    code: str = Field(examples=["not_found"], description="Stable, machine-readable code.")
    message: str = Field(examples=["Link not found"])
    details: list[ErrorDetail] | None = None
    request_id: str | None = Field(default=None, description="Correlates with server logs.")


class ErrorResponse(BaseModel):
    error: ErrorBody


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    checks: dict[str, str] = Field(examples=[{"database": "ok"}])


class ApiKeyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        min_length=1,
        max_length=64,
        description="Human-readable owner name for the key.",
        examples=["alice"],
    )

    @field_validator("name")
    @classmethod
    def _strip(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name must not be blank")
        return value


class ApiKeyCreated(BaseModel):
    id: int
    name: str
    api_key: str = Field(description="The secret key. It is shown only once; store it safely.")
    key_prefix: str = Field(description="Non-secret prefix that identifies the key in logs.")
    created_at: datetime


class LinkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(
        description="Absolute http(s) URL to shorten.",
        examples=["https://example.com/some/very/long/path?with=query"],
    )
    alias: str | None = Field(
        default=None,
        description="Optional custom short code: 3-32 characters of A-Z, a-z, 0-9, '_' or '-'.",
        examples=["my-link"],
    )
    expires_in_seconds: int | None = Field(
        default=None,
        ge=MIN_EXPIRY_SECONDS,
        le=MAX_EXPIRY_SECONDS,
        description="Optional lifetime of the link in seconds (60 s to 365 days).",
        examples=[86400],
    )

    @field_validator("url")
    @classmethod
    def _validate_url(cls, value: str) -> str:
        value = value.strip()
        if len(value) > MAX_URL_LENGTH:
            raise ValueError(f"url must be at most {MAX_URL_LENGTH} characters")
        if any(ch.isspace() for ch in value):
            raise ValueError("url must not contain whitespace")
        parts = urlsplit(value)
        if parts.scheme.lower() not in {"http", "https"}:
            raise ValueError("url must use the http or https scheme")
        if not parts.hostname:
            raise ValueError("url must include a host name")
        if parts.username or parts.password:
            raise ValueError("url must not contain credentials")
        return value

    @field_validator("alias")
    @classmethod
    def _validate_alias(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not ALIAS_PATTERN.fullmatch(value):
            raise ValueError("alias must be 3-32 characters of A-Z, a-z, 0-9, '_' or '-'")
        return value


class Link(BaseModel):
    code: str = Field(examples=["aB3xY9k"])
    short_url: str = Field(examples=["http://localhost:8000/v1/r/aB3xY9k"])
    target_url: str
    is_custom: bool = Field(description="True when the code is a user-chosen alias.")
    created_at: datetime
    expires_at: datetime | None = None
    clicks: int = Field(ge=0, description="Number of successful redirects.")


class LinkList(BaseModel):
    items: list[Link]
    total: int = Field(ge=0)
    limit: int
    offset: int
