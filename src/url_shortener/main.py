"""Application factory and ASGI entry point."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI

from . import __version__, db
from .config import Settings
from .deps import Clock
from .errors import install_error_handlers
from .routes import router


def _utc_now() -> datetime:
    return datetime.now(UTC)


def create_app(settings: Settings | None = None, clock: Clock | None = None) -> FastAPI:
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db.init_db(settings.database_path)
        yield

    app = FastAPI(
        title="URL Shortener API",
        version=__version__,
        description=(
            "Create short links for long URLs and redirect visitors. "
            "Authenticate with an `X-API-Key` header; keys are issued by an administrator."
        ),
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.clock = clock or _utc_now
    install_error_handlers(app)
    app.include_router(router)
    return app
