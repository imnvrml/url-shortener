from __future__ import annotations

from pathlib import Path

import yaml

from url_shortener import __version__
from url_shortener.openapi_export import build_spec, main

SPEC_FILE = Path(__file__).resolve().parents[1] / "docs" / "openapi.yaml"


def test_committed_spec_matches_code():
    committed = yaml.safe_load(SPEC_FILE.read_text(encoding="utf-8"))
    assert committed == build_spec(), (
        "docs/openapi.yaml is out of date: run "
        "`PYTHONPATH=src python -m url_shortener.openapi_export docs/openapi.yaml`"
    )


def test_spec_basics():
    spec = build_spec()
    assert spec["info"]["version"] == __version__
    assert all(path.startswith("/v1/") for path in spec["paths"])
    schemes = spec["components"]["securitySchemes"]
    assert schemes["ApiKeyAuth"] == {
        "type": "apiKey",
        "in": "header",
        "name": "X-API-Key",
        "description": schemes["ApiKeyAuth"]["description"],
    }
    # Every error response uses the shared error envelope.
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            for status, resp in op["responses"].items():
                if int(status) >= 400 and path != "/v1/health":
                    ref = resp["content"]["application/json"]["schema"]["$ref"]
                    assert ref.endswith("/ErrorResponse"), (method, path, status)


def test_export_writes_file(tmp_path):
    target = tmp_path / "spec.yaml"
    assert main([str(target)]) == 0
    assert yaml.safe_load(target.read_text()) == build_spec()
