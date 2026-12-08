"""Run the service: ``python -m url_shortener``. Host and port come from HOST and PORT."""

from __future__ import annotations

import os

import uvicorn


def main() -> None:
    uvicorn.run(
        "url_shortener.main:create_app",
        factory=True,
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8000")),
        access_log=False,  # the app writes its own structured access log
        proxy_headers=True,
    )


if __name__ == "__main__":  # pragma: no cover
    main()
