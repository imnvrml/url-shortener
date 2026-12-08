# URL Shortener API

A small REST service that creates short links for long URLs and redirects visitors —
built for the *Modern Software Engineering* group project with a documented API, a pull-request
workflow, a CI pipeline, a container image, and basic security and reliability measures.

## Group

| | |
|---|---|
| **Group number** | `<N>` |
| **Member 1** | `<First name Last name>` |
| **Member 2** | `<First name Last name>` |

## Features

- REST API under `/v1`, described in [`docs/openapi.yaml`](docs/openapi.yaml) (generated from the
  code and checked by a test, so it always matches the real behaviour).
- Random 7-character codes or custom aliases, optional expiry (`410 Gone` afterwards),
  duplicate-URL detection, click counting, paginated listing.
- API-key authentication; each user can only see and delete their own links.
- Consistent JSON errors: `{"error": {"code", "message", "details"?, "request_id"}}`.
- Structured JSON logs, `X-Request-ID` correlation, health endpoint.
- Rate limiting, request timeouts and request-size limits.

## API overview

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET` | `/v1/health` | – | Liveness/readiness (checks the database) |
| `POST` | `/v1/api-keys` | `X-Admin-Token` | Issue a new API key (admin) |
| `POST` | `/v1/links` | `X-API-Key` | Create a short link (`url`, optional `alias`, `expires_in_seconds`) |
| `GET` | `/v1/links?limit=&offset=` | `X-API-Key` | List your links |
| `GET` | `/v1/links/{code}` | `X-API-Key` | Get one of your links |
| `DELETE` | `/v1/links/{code}` | `X-API-Key` | Delete one of your links |
| `GET` | `/v1/r/{code}` | – | Redirect (307) to the target URL |

Interactive docs are served at `http://localhost:8000/docs` while the service runs.

## Configuration

All configuration comes from environment variables (see [`.env.example`](.env.example));
nothing secret is stored in the repository.

| Variable | Default | Meaning |
|----------|---------|---------|
| `ADMIN_TOKEN` | *(unset → admin endpoint disabled)* | Secret for `X-Admin-Token`. Required to issue API keys. |
| `BASE_URL` | `http://localhost:8000` | Public base URL used to build `short_url`. |
| `HOST` / `PORT` | `127.0.0.1` / `8000` (`0.0.0.0` in Docker) | Listen address. |
| `DATABASE_PATH` | `data/url_shortener.db` (`/data/url_shortener.db` in Docker) | SQLite file; created if missing. |
| `RATE_LIMIT_PER_MINUTE` | `60` | Requests per minute per client IP. |
| `REQUEST_TIMEOUT_SECONDS` | `5` | Requests running longer get `504`. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, … |

Generate a strong admin token with:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

## Run with Docker (recommended)

One command, using Docker Compose (reads an optional `.env` file):

```bash
cp .env.example .env          # then set ADMIN_TOKEN in .env
docker compose up --build
```

Or with plain Docker:

```bash
docker build -t url-shortener .
docker run --rm -p 8000:8000 -e ADMIN_TOKEN=change-me -v url-shortener-data:/data url-shortener
```

The image runs as a non-root user, stores its database in the `/data` volume and has a
`HEALTHCHECK` on `/v1/health`.

## Install and run locally

Requires Python 3.12+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

export ADMIN_TOKEN=change-me
PYTHONPATH=src python -m url_shortener      # listens on http://127.0.0.1:8000
```

## Authentication: obtaining and using credentials

1. **Administrator** — set `ADMIN_TOKEN` when starting the service. Keep it secret; it is only
   used to issue API keys.
2. **Issue an API key** for a user (the key is shown **once**; only its hash is stored):

   ```bash
   curl -s -X POST http://localhost:8000/v1/api-keys \
     -H "X-Admin-Token: $ADMIN_TOKEN" -H "Content-Type: application/json" \
     -d '{"name": "alice"}'
   # {"id":1,"name":"alice","api_key":"usk_…","key_prefix":"usk_AbCd","created_at":"…"}
   ```

3. **Use the key** in the `X-API-Key` header:

   ```bash
   export API_KEY=usk_…
   curl -s -X POST http://localhost:8000/v1/links \
     -H "X-API-Key: $API_KEY" -H "Content-Type: application/json" \
     -d '{"url": "https://example.com/a/very/long/path", "alias": "example", "expires_in_seconds": 86400}'

   curl -s http://localhost:8000/v1/links -H "X-API-Key: $API_KEY"
   curl -i http://localhost:8000/v1/r/example          # 307 → https://example.com/a/very/long/path
   ```

Missing or invalid keys get `401`; links owned by other users appear as `404`.

## Testing and quality checks

```bash
ruff check . && ruff format --check .                     # lint + formatting
pytest --cov                                               # tests + coverage (fails < 85 %)
pip-audit -r requirements.txt -r requirements-dev.txt      # dependency vulnerability scan
PYTHONPATH=src python -m url_shortener.openapi_export docs/openapi.yaml   # regenerate the spec
```

## CI pipeline

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push and pull request:

1. **Lint** — Ruff lint and format check.
2. **Tests and coverage** — pytest with a coverage report in the job summary (fails below 85 %).
3. **Dependency vulnerability scan** — `pip-audit`, fails on any known vulnerability.
4. **Docker build and smoke test** — builds the image, starts it, issues a key, creates a link and
   checks the redirect.

The pipeline fails if any step fails.

## Development workflow

- `main` only changes through pull requests (after the initial setup commit); work happens on
  short-lived branches such as `feat/…`, `ci/…`, `docs/…`.
- Every PR must pass CI before it is merged.
- Releases are tagged with semantic versions (`vX.Y.Z`) and described in
  [`docs/CHANGELOG.md`](docs/CHANGELOG.md).

## Repository layout

```
src/url_shortener/   application code (FastAPI app, routes, auth, middleware, storage)
tests/               automated tests (pytest)
docs/                OpenAPI spec, security notes, SLOs, dependency scan, changelog
.github/workflows/   CI pipeline
Dockerfile, docker-compose.yml
```

## Documentation

- [OpenAPI specification](docs/openapi.yaml)
- [Security notes](docs/security-notes.md)
- [Dependency scan report](docs/dependency-scan.md)
- [Service level objectives](docs/slo.md)
- [Changelog](docs/CHANGELOG.md)
