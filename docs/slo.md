# Service Level Objectives

Both SLOs are measured over a **rolling 30-day window** from the structured access log, which
records `status` and `duration_ms` for every request (`logger = "url_shortener.access"`).

## SLO 1 — Availability of the redirect path

**99.5 % of requests to `GET /v1/r/{code}` and `GET /v1/health` return a non-5xx response.**

*Why:* following short links is what end users experience; everything else is used by a few
key holders and can tolerate more. The service runs as a single container backed by SQLite, so
there is no redundancy — promising 99.9 % (≈ 43 min/month) would be dishonest. 99.5 % leaves an
error budget of about **3.6 hours per month**, enough for restarts, upgrades and a short incident
while still being a meaningful target. 4xx responses (unknown or expired links, rate limiting)
are correct behaviour and do not count against the budget.

## SLO 2 — Latency of redirects

**95 % of `GET /v1/r/{code}` requests complete in under 100 ms (server-side `duration_ms`).**

*Why:* the redirect adds a hop in front of every click, and delays above roughly 100 ms start to
be noticeable to people. The work is one primary-key lookup and one update in SQLite, which
normally takes a few milliseconds, so 100 ms at the 95th percentile leaves room for disk
contention and load spikes without hiding real regressions. Management endpoints are not covered
because they are used rarely and are not on a user's critical path.

## Measuring

```bash
# Availability: share of non-5xx responses for the redirect and health paths
docker compose logs --no-log-prefix url-shortener 2>/dev/null \
  | jq -r 'select(.logger=="url_shortener.access" and (.path|test("^/v1/(r/|health)"))) | .status' \
  | awk '{t++; if ($1<500) ok++} END {printf "availability: %.3f%% (%d requests)\n", 100*ok/t, t}'

# Latency: p95 of redirect duration
docker compose logs --no-log-prefix url-shortener 2>/dev/null \
  | jq -r 'select(.logger=="url_shortener.access" and (.path|startswith("/v1/r/"))) | .duration_ms' \
  | sort -n | awk '{a[NR]=$1} END {i=int(NR*0.95); if (i<1) i=1; print "p95 ms:", a[i]}'
```

The container's `HEALTHCHECK` probes `/v1/health` every 30 s, which also gives a coarse
availability signal when there is no traffic.

## Error budget policy

If either SLO is at risk of being missed in the current window, feature work pauses and the next
pull requests address reliability (for example the cause of 5xx responses or slow queries).
