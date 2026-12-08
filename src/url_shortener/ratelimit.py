"""In-memory token-bucket rate limiter."""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

MAX_TRACKED_CLIENTS = 10_000


@dataclass
class _Bucket:
    tokens: float
    updated: float


@dataclass(frozen=True)
class RateDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


class RateLimiter:
    """Allow ``per_minute`` requests per client, refilled continuously.

    A client may burst up to ``per_minute`` requests and then gets one new
    request every ``60 / per_minute`` seconds.
    """

    def __init__(self, per_minute: int, clock: Callable[[], float] = time.monotonic) -> None:
        if per_minute < 1:
            raise ValueError("per_minute must be >= 1")
        self.capacity = per_minute
        self.refill_per_second = per_minute / 60.0
        self._clock = clock
        self._buckets: dict[str, _Bucket] = {}
        self._lock = threading.Lock()

    def check(self, client: str) -> RateDecision:
        now = self._clock()
        with self._lock:
            bucket = self._buckets.get(client)
            if bucket is None:
                if len(self._buckets) >= MAX_TRACKED_CLIENTS:
                    self._prune(now)
                bucket = _Bucket(tokens=float(self.capacity), updated=now)
                self._buckets[client] = bucket
            else:
                elapsed = max(0.0, now - bucket.updated)
                bucket.tokens = min(
                    float(self.capacity), bucket.tokens + elapsed * self.refill_per_second
                )
                bucket.updated = now

            if bucket.tokens >= 1.0:
                bucket.tokens -= 1.0
                return RateDecision(True, self.capacity, int(bucket.tokens), 0)

            wait = (1.0 - bucket.tokens) / self.refill_per_second
            return RateDecision(False, self.capacity, 0, max(1, math.ceil(wait)))

    def _prune(self, now: float) -> None:
        """Forget clients whose bucket has fully refilled (they are idle)."""
        full_after = self.capacity / self.refill_per_second
        stale = [k for k, b in self._buckets.items() if now - b.updated >= full_after]
        for key in stale:
            del self._buckets[key]
        if len(self._buckets) >= MAX_TRACKED_CLIENTS:
            # Still full: drop the least recently seen half.
            oldest = sorted(self._buckets.items(), key=lambda kv: kv[1].updated)
            for key, _ in oldest[: len(oldest) // 2]:
                del self._buckets[key]
