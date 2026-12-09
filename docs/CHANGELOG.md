# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.2] - 2026-12-09

### Changed
- CI: `actions/checkout`, `actions/setup-python` and `actions/upload-artifact` updated
  from v4/v5 to v7 (Dependabot PRs #5, #6, #7).
- Build: `setuptools` build requirement raised to `>=84.2.1` (Dependabot PR #8).

### Not applied
- Docker base image `python:3.15-slim` (Dependabot PR #4) was declined: CI tests on
  Python 3.12, and the container must run the same version that is tested.

## [1.0.1] - 2026-12-08

### Changed
- README: group number (M666i5) and author (Ramil İmanov).

## [1.0.0] - 2026-12-08

First stable release. The `/v1` API, error format and configuration variables are now
considered stable and follow semantic versioning.

### Changed
- Version bumped to 1.0.0; OpenAPI document regenerated.

### Added
- `docs/openapi.yaml`, generated from the code (`python -m url_shortener.openapi_export`) and
  verified by a test so it cannot drift from the implementation.
- OpenAPI now documents the shared 500/504 errors, 413 body limit, `Location` and
  `Retry-After` headers, `X-Request-ID` and rate-limit headers.
- Security notes, SLO definitions, dependency-scan report and a complete README.

## [0.3.0] - 2026-12-08

### Added
- GitHub Actions pipeline on every push and pull request: Ruff lint and format check,
  pytest with coverage report (fails below 85 %), `pip-audit` dependency scan, Docker build
  and container smoke test.
- `Dockerfile` (non-root user, health check, `/data` volume) and `docker-compose.yml`.
- `python -m url_shortener` entry point reading `HOST` and `PORT`.
- Fully pinned `requirements.txt` / `requirements-dev.txt`, `.env.example`, Dependabot config.

## [0.2.0] - 2026-12-08

### Added
- `GET /v1/health` — liveness/readiness probe with a database check (`503` when degraded).
- Structured JSON logs on stdout, one access-log line per request with request id, status,
  duration and API-key prefix (never the key itself).
- `X-Request-ID` header: propagated when valid, generated otherwise; included in error bodies.
- Resilience: per-client token-bucket rate limiting (`429` + `Retry-After`,
  `X-RateLimit-*` headers), request timeouts (`504`), 16 KiB request-body limit (`413`),
  SQLite busy timeout.
- Unhandled exceptions are logged and answered with a JSON `500`; the process never crashes.

## [0.1.0] - 2026-12-08

### Added
- Core REST API under the `/v1` prefix (FastAPI + SQLite).
- `POST /v1/api-keys` — administrator issues per-user API keys (`X-Admin-Token`).
- `POST /v1/links` — create a short link with optional custom alias and expiry;
  duplicate URLs of the same owner return the existing link.
- `GET /v1/links`, `GET /v1/links/{code}`, `DELETE /v1/links/{code}` — owner-only management
  with pagination.
- `GET /v1/r/{code}` — public redirect (307), click counting, `410 Gone` for expired links.
- API-key authentication; keys stored as SHA-256 hashes; per-owner access control.
- Consistent JSON error format and strict input validation.
- Configuration through environment variables only.
- Automated tests with pytest.

[Unreleased]: https://github.com/imnvrml/url-shortener/compare/v1.0.2...HEAD
[1.0.2]: https://github.com/imnvrml/url-shortener/compare/v1.0.1...v1.0.2
[1.0.1]: https://github.com/imnvrml/url-shortener/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/imnvrml/url-shortener/compare/v0.3.0...v1.0.0
[0.3.0]: https://github.com/imnvrml/url-shortener/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/imnvrml/url-shortener/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/imnvrml/url-shortener/releases/tag/v0.1.0
