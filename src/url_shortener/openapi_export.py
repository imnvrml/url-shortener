"""Export the OpenAPI specification generated from the code.

Usage::

    python -m url_shortener.openapi_export docs/openapi.yaml

A test compares the committed file with the live specification, so the
document cannot drift from the real behaviour of the service.
"""

from __future__ import annotations

import sys
from typing import Any

import yaml

from .config import Settings
from .main import create_app


def build_spec() -> dict[str, Any]:
    spec = create_app(Settings()).openapi()
    spec["servers"] = [{"url": "http://localhost:8000", "description": "Local development"}]
    return spec


def render_yaml(spec: dict[str, Any]) -> str:
    return yaml.safe_dump(spec, sort_keys=False, allow_unicode=True, width=100)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    target = args[0] if args else "docs/openapi.yaml"
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(render_yaml(build_spec()))
    print(f"Wrote {target}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
