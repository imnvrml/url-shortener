# Security Notes

Scope: the URL Shortener API (`/v1`), its SQLite database and its container image.
Assets worth protecting: API keys and the admin token, the mapping of short codes to target
URLs (owned by individual users), and the availability of the redirect endpoint.

## Main risks and measures

| # | Risk | Measures taken |
|---|------|----------------|
| 1 | **Unauthorized access** — a caller reads, lists or deletes links they do not own, or issues API keys. | Every management endpoint requires an `X-API-Key`. Keys are 256-bit random secrets (`secrets.token_urlsafe(32)`). All queries are scoped to the caller's key id; a link owned by someone else returns **404**, not 403, so codes cannot be probed. Issuing keys requires `X-Admin-Token`, compared in constant time (`hmac.compare_digest`). If `ADMIN_TOKEN` is unset the admin endpoint is disabled (403) instead of being open. |
| 2 | **Leaked secrets** — keys or tokens end up in the repository, image, logs or a stolen database. | No secret is stored in the repository: configuration comes only from environment variables, `.env` is git-ignored and `.env.example` holds no values. The image contains no secrets (`ADMIN_TOKEN` is passed at run time). API keys are stored only as SHA-256 hashes and shown once at creation. Logs contain only an 8-character key prefix, the path without the query string, and no request bodies. CI generates a throw-away admin token and masks it. |
| 3 | **Abuse of the redirect** — phishing, `javascript:` / `data:` URLs, redirect loops. | Only absolute `http`/`https` URLs with a host are accepted; URLs with embedded credentials (`user:pw@host`) and whitespace are rejected; links to the service's own host are refused (no loops). Creating links requires an API key, so every link is traceable to a key owner. |
| 4 | **Denial of service** — floods, huge bodies, slow requests, unbounded lists. | Token-bucket rate limiting per client (429 + `Retry-After`), 16 KiB request-body limit (413), per-request timeout (504), URL length ≤ 2048, page size ≤ 100, SQLite busy timeout. The rate-limiter's memory is bounded (10 000 tracked clients). |
| 5 | **Injection** — SQL injection, malformed input. | All SQL uses parameterised queries. Every input is validated by Pydantic models; unknown fields are rejected (`extra="forbid"`); aliases and path codes must match `^[A-Za-z0-9_-]{3,32}$`. Errors never echo stack traces (generic JSON 500). |
| 6 | **Guessing short codes** to discover private URLs. | Generated codes are 7 characters from 62 symbols (≈3.5 × 10¹²) drawn with the `secrets` CSPRNG; together with rate limiting enumeration is impractical. |
| 7 | **Vulnerable dependencies.** | All dependencies are pinned. `pip-audit` runs in CI on every push and pull request and fails the build on any known vulnerability; Dependabot opens upgrade PRs weekly. Findings and actions are recorded in [`dependency-scan.md`](dependency-scan.md). |
| 8 | **Container compromise.** | Slim base image, process runs as an unprivileged user (uid 10001), data confined to the `/data` volume, no build tools or secrets in the image. |

## Residual risks and recommendations

- **No TLS in the app.** API keys travel in headers, so the service must be deployed behind a
  TLS-terminating reverse proxy or platform load balancer. Do not expose port 8000 directly to
  the internet.
- **Rate limiting is per process and per client IP.** Several replicas each keep their own
  counters, and many users behind one NAT share a bucket. A shared store (e.g. Redis) would be
  needed for horizontal scaling. Behind a proxy, uvicorn only trusts `X-Forwarded-For` from
  `127.0.0.1` by default (`--forwarded-allow-ips`).
- **Key revocation is manual** (delete the row from `api_keys`); there is no revocation endpoint yet.
- **No reputation check of target URLs.** A key holder can still shorten a malicious but
  syntactically valid URL; mitigated by accountability of key owners and the ability to delete links.
- **Unsalted SHA-256 for keys** is acceptable because keys are long random values (not
  passwords), so precomputation attacks are infeasible.
