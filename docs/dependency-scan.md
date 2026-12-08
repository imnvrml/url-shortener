# Dependency Vulnerability Scan

- **Tool:** [`pip-audit`](https://pypi.org/project/pip-audit/) 2.10.1 (data from the PyPI / OSV advisory databases).
- **Where:** the `Dependency vulnerability scan` job in `.github/workflows/ci.yml` runs on every
  push and pull request:
  `pip-audit --strict --desc on -r requirements.txt -r requirements-dev.txt`.
  The job — and therefore the pipeline — fails on any known vulnerability.
- **Updates:** Dependabot (`.github/dependabot.yml`) checks pip, GitHub Actions and the Docker
  base image weekly.

## Scan 1 — initial dependency draft (2026-12-08)

The first draft of `pyproject.toml` pinned older versions (`fastapi==0.115.6`,
`pytest==8.3.4`, …). Scanning them reported **8 distinct advisories in 2 packages**:

| Package | Version | Advisory | Summary | Fixed in | Action |
|---------|---------|----------|---------|----------|--------|
| starlette (via fastapi) | 0.41.3 | CVE-2025-54121 / GHSA-2c2j-9gv5-cj73 | Multipart parsing of large files blocks the event loop (DoS) | 0.47.2 | Upgraded |
| starlette | 0.41.3 | CVE-2025-62727 / GHSA-7f5h-v6xp-fcq8 | Quadratic `Range` header handling in `FileResponse` (CPU DoS) | 0.49.1 | Upgraded |
| starlette | 0.41.3 | CVE-2026-48710 / GHSA-86qp-5c8j-p5mr | Unvalidated `Host` header used to rebuild `request.url` | 1.0.1 | Upgraded |
| starlette | 0.41.3 | CVE-2026-48818 / GHSA-wqp7-x3pw-xc5r | `StaticFiles` UNC-path issue on Windows | 1.1.0 | Upgraded |
| starlette | 0.41.3 | CVE-2026-48817 / GHSA-x746-7m8f-x49c | `HTTPEndpoint` method lookup via `getattr` | 1.1.0 | Upgraded |
| starlette | 0.41.3 | CVE-2026-54283 / GHSA-82w8-qh3p-5jfq | Form limits ignored for urlencoded bodies | 1.3.1 | Upgraded |
| starlette | 0.41.3 | CVE-2026-54282 / GHSA-jp82-jpqv-5vv3 | Request path not validated when rebuilding `request.url` | 1.3.0 | Upgraded |
| pytest (dev only) | 8.3.4 | CVE-2025-71176 / GHSA-6w46-j5rx-g56g | Predictable `/tmp/pytest-of-{user}` directory (local DoS / privilege issue) | 9.0.3 | Upgraded |

**Assessment:** several Starlette issues concern features this service does not use
(`StaticFiles`, `FileResponse`, form parsing, `HTTPEndpoint`), but the `Host`/path handling issues
affect every application, and all fixes were available. Rather than reason about each one we
upgraded all dependencies to current releases before the first commit:
`fastapi 0.165.2` (→ `starlette 1.10.0`), `uvicorn 0.56.0`, `pydantic 2.14.4`, `pytest 9.2.0`,
`pytest-cov 7.1.0`, `ruff 0.17.6`, `pip-audit 2.10.1`, `pyyaml 6.0.4`.

## Scan 2 — current pinned dependencies (2026-12-08)

```
$ pip-audit -r requirements.txt -r requirements-dev.txt
No known vulnerabilities found
```

The full installed development environment (including `pip` 26.3) was also scanned with
`pip-audit` and showed no known vulnerabilities. The CI job has passed on every pull request
since it was introduced.

## Handling future findings

1. CI fails → check the advisory and whether a fixed version exists.
2. Fix available → upgrade the pin (or merge the Dependabot PR), run the tests, release a patch version.
3. No fix yet → assess whether the vulnerable code path is reachable; if not, document the
   decision here and ignore that single ID with `pip-audit --ignore-vuln <ID>` until a fix ships.
