"""HTTP endpoints, all under the /v1 prefix."""

from __future__ import annotations

import sqlite3
from typing import Annotated, Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Path, Query, Response
from fastapi.responses import JSONResponse, RedirectResponse

from . import __version__, db, repository
from .config import Settings
from .deps import Clock, get_clock, get_db, get_settings
from .errors import APIError
from .repository import LinkRecord
from .schemas import (
    ALIAS_PATTERN,
    ApiKeyCreate,
    ApiKeyCreated,
    ErrorResponse,
    Health,
    Link,
    LinkCreate,
    LinkList,
)
from .security import Principal, generate_api_key, hash_api_key, require_admin, require_api_key

_COMMON_ERRORS: dict[int | str, dict[str, Any]] = {
    500: {"model": ErrorResponse, "description": "Unexpected server error"},
    504: {"model": ErrorResponse, "description": "Request timed out"},
}

router = APIRouter(prefix="/v1", responses=_COMMON_ERRORS)

Db = Annotated[sqlite3.Connection, Depends(get_db)]
Auth = Annotated[Principal, Depends(require_api_key)]
CodePath = Annotated[
    str,
    Path(
        min_length=3,
        max_length=32,
        pattern=ALIAS_PATTERN.pattern,
        description="Short code or custom alias.",
    ),
]


def _err(*codes: int) -> dict[int | str, dict[str, Any]]:
    descriptions = {
        401: "Missing or invalid credentials",
        403: "Credentials valid but not allowed",
        404: "Not found (or not owned by the caller)",
        409: "Alias already in use",
        410: "Link has expired",
        413: "Request body larger than 16 KiB",
        422: "Request validation failed",
        429: "Rate limit exceeded",
        503: "Service unavailable",
    }
    responses: dict[int | str, dict[str, Any]] = {
        c: {"model": ErrorResponse, "description": descriptions[c]} for c in codes
    }
    if 429 in responses:
        responses[429]["headers"] = {
            "Retry-After": {
                "description": "Seconds to wait before retrying",
                "schema": {"type": "integer"},
            }
        }
    return responses


def _to_link(record: LinkRecord, settings: Settings) -> Link:
    return Link(
        code=record.code,
        short_url=f"{settings.base_url}/v1/r/{record.code}",
        target_url=record.target_url,
        is_custom=record.is_custom,
        created_at=record.created_at,
        expires_at=record.expires_at,
        clicks=record.clicks,
    )


def _owned_link(db: sqlite3.Connection, code: str, principal: Principal) -> LinkRecord:
    record = repository.get_link(db, code)
    # Links owned by someone else are reported as missing so that callers
    # cannot probe which codes exist.
    if record is None or record.owner_id != principal.key_id:
        raise APIError(404, "not_found", "Link not found")
    return record


# --- Health -----------------------------------------------------------------


@router.get(
    "/health",
    response_model=Health,
    tags=["health"],
    summary="Liveness and readiness probe (public)",
    responses={503: {"model": Health, "description": "A dependency is unavailable"}},
)
def health(settings: Annotated[Settings, Depends(get_settings)]) -> JSONResponse:
    try:
        conn = db.connect(settings.database_path)
        try:
            conn.execute("SELECT 1 FROM links LIMIT 1").fetchall()
        finally:
            conn.close()
        database = "ok"
    except Exception:
        database = "unavailable"
    healthy = database == "ok"
    body = Health(
        status="ok" if healthy else "degraded",
        version=__version__,
        checks={"database": database},
    )
    return JSONResponse(status_code=200 if healthy else 503, content=body.model_dump())


# --- API keys ---------------------------------------------------------------


@router.post(
    "/api-keys",
    status_code=201,
    response_model=ApiKeyCreated,
    tags=["admin"],
    summary="Issue a new API key (admin only)",
    dependencies=[Depends(require_admin)],
    responses=_err(401, 403, 413, 422, 429),
)
def create_api_key(
    body: ApiKeyCreate, db: Db, clock: Annotated[Clock, Depends(get_clock)]
) -> ApiKeyCreated:
    api_key = generate_api_key()
    prefix = api_key[:8]
    now = clock()
    key_id = repository.create_api_key(db, body.name, hash_api_key(api_key), prefix, now)
    return ApiKeyCreated(
        id=key_id, name=body.name, api_key=api_key, key_prefix=prefix, created_at=now
    )


# --- Links ------------------------------------------------------------------


@router.post(
    "/links",
    status_code=201,
    response_model=Link,
    tags=["links"],
    summary="Create a short link",
    description=(
        "Creates a short link owned by the caller. Without an `alias` a random 7-character "
        "code is generated. **Duplicate handling:** if the request has neither `alias` nor "
        "`expires_in_seconds` and the caller already owns a generated, non-expiring link to "
        "the same URL, that link is returned with status 200 instead of creating a new one."
    ),
    responses={
        200: {"model": Link, "description": "Existing link returned (duplicate URL)"},
        **_err(401, 409, 413, 422, 429, 503),
    },
)
def create_link(
    body: LinkCreate,
    response: Response,
    db: Db,
    principal: Auth,
    settings: Annotated[Settings, Depends(get_settings)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> Link:
    own_host = urlsplit(settings.base_url).hostname
    if own_host and urlsplit(body.url).hostname == own_host:
        raise APIError(422, "validation_error", "url must not point to this service")

    if body.alias is None and body.expires_in_seconds is None:
        existing = repository.find_reusable_link(db, principal.key_id, body.url)
        if existing is not None:
            response.status_code = 200
            return _to_link(existing, settings)

    try:
        record = repository.create_link(
            db,
            owner_id=principal.key_id,
            target_url=body.url,
            alias=body.alias,
            expires_in_seconds=body.expires_in_seconds,
            now=clock(),
        )
    except repository.AliasTakenError as exc:
        raise APIError(409, "alias_taken", f"Alias '{body.alias}' is already in use") from exc
    except repository.CodeSpaceExhaustedError as exc:
        raise APIError(503, "service_unavailable", "Could not allocate a short code") from exc
    response.headers["Location"] = f"/v1/links/{record.code}"
    return _to_link(record, settings)


@router.get(
    "/links",
    response_model=LinkList,
    tags=["links"],
    summary="List the caller's links",
    responses=_err(401, 422, 429),
)
def list_links(
    db: Db,
    principal: Auth,
    settings: Annotated[Settings, Depends(get_settings)],
    limit: Annotated[int, Query(ge=1, le=100, description="Page size")] = 20,
    offset: Annotated[int, Query(ge=0, description="Number of items to skip")] = 0,
) -> LinkList:
    records, total = repository.list_links(db, principal.key_id, limit, offset)
    return LinkList(
        items=[_to_link(r, settings) for r in records], total=total, limit=limit, offset=offset
    )


@router.get(
    "/links/{code}",
    response_model=Link,
    tags=["links"],
    summary="Get one of the caller's links",
    responses=_err(401, 404, 422, 429),
)
def get_link(
    code: CodePath,
    db: Db,
    principal: Auth,
    settings: Annotated[Settings, Depends(get_settings)],
) -> Link:
    return _to_link(_owned_link(db, code, principal), settings)


@router.delete(
    "/links/{code}",
    status_code=204,
    tags=["links"],
    summary="Delete one of the caller's links",
    responses=_err(401, 404, 422, 429),
)
def delete_link(code: CodePath, db: Db, principal: Auth) -> Response:
    _owned_link(db, code, principal)
    repository.delete_link(db, code)
    return Response(status_code=204)


# --- Redirect ---------------------------------------------------------------


@router.get(
    "/r/{code}",
    status_code=307,
    response_class=RedirectResponse,
    tags=["redirect"],
    summary="Follow a short link (public)",
    responses={
        307: {
            "description": "Redirect to the target URL",
            "headers": {
                "Location": {"description": "The target URL", "schema": {"type": "string"}}
            },
        },
        **_err(404, 410, 422, 429),
    },
)
def follow_link(
    code: CodePath, db: Db, clock: Annotated[Clock, Depends(get_clock)]
) -> RedirectResponse:
    record = repository.get_link(db, code)
    if record is None:
        raise APIError(404, "not_found", "Link not found")
    if record.is_expired(clock()):
        raise APIError(410, "link_expired", "Link has expired")
    repository.record_click(db, code)
    return RedirectResponse(
        record.target_url, status_code=307, headers={"Cache-Control": "no-store"}
    )
