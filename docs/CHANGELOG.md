# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
uses [Semantic Versioning](https://semver.org/).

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
