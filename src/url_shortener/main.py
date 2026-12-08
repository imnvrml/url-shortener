"""Application factory and ASGI entry point."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI

from . import __version__, db
from .config import Settings
from .deps import Clock
from .errors import install_error_handlers
from .logging_config import configure_logging
from .middleware import install_middleware
from .ratelimit import RateLimiter
from .routes import router


def _utc_now() -> datetime:
    return datetime.now(UTC)


def create_app(settings: Settings | None = None, clock: Clock | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    configure_logging(settings.log_level)
    logger = logging.getLogger("url_shortener")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db.init_db(settings.database_path)
        logger.info(
            "startup",
            extra={
                "version": __version__,
                "database_path": settings.database_path,
                "admin_enabled": bool(settings.admin_token),
                "rate_limit_per_minute": settings.rate_limit_per_minute,
                "request_timeout_seconds": settings.request_timeout_seconds,
            },
        )
        yield
        logger.info("shutdown")

    app = FastAPI(
        title="URL Shortener API",
        version=__version__,
        description=(
            "Create short links for long URLs and redirect visitors. "
            "Authenticate with an `X-API-Key` header; keys are issued by an administrator.\n\n"
            "Every response carries an `X-Request-ID` header (a valid incoming value is reused). "
            'Errors share one JSON shape: `{"error": {"code", "message", '
            '"details"?, "request_id"}}`. Requests are rate limited per client IP; '
            "responses include `X-RateLimit-Limit` and `X-RateLimit-Remaining`."
        ),
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.clock = clock or _utc_now
    app.state.rate_limiter = RateLimiter(settings.rate_limit_per_minute)
    install_error_handlers(app)
    install_middleware(app, app.state.rate_limiter, settings.request_timeout_seconds)
    app.include_router(router)
    return app
