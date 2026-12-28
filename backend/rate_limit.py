"""In-memory token-bucket rate limiter for the public widget API.

Each key (for example ``chat:<site>:<ip>``) owns a bucket of ``per_minute``
tokens that refills continuously at ``per_minute / 60`` tokens per second.
A request takes one token; an empty bucket answers 429 with ``Retry-After``.

Limits:

* **Single replica.**  Buckets live in this process' memory: with several
  backend replicas each one counts separately, and a restart resets them.
  This matches the current deployment (one replica, see PRODUCT.md).
* **Bounded memory.**  At most ``max_keys`` buckets are kept; the least
  recently used is evicted first (an evicted key starts again full).
* **Thread and async safe.**  One lock guards the table; no ``await`` happens
  while it is held.

The clock is injectable for tests (``time.monotonic`` by default).
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
import math
import threading
import time

from fastapi.responses import JSONResponse

RATE_LIMIT_MESSAGE = "Demasiadas solicitudes. Espera un momento y vuelve a intentarlo."
DEFAULT_MAX_KEYS = 10_000


@dataclass(frozen=True)
class RateDecision:
    allowed: bool
    retry_after: int  # seconds until one token is available; 0 when allowed


class TokenBucketLimiter:
    def __init__(self, max_keys: int = DEFAULT_MAX_KEYS,
                 clock: Callable[[], float] = time.monotonic) -> None:
        if max_keys < 1:
            raise ValueError("max_keys debe ser al menos 1")
        self.max_keys = max_keys
        self._clock = clock
        self._lock = threading.Lock()
        # key -> (tokens, last refill time)
        self._buckets: OrderedDict[str, tuple[float, float]] = OrderedDict()

    def hit(self, key: str, per_minute: int) -> RateDecision:
        """Take one token from ``key``'s bucket of ``per_minute`` capacity."""
        if per_minute < 1:
            raise ValueError("per_minute debe ser al menos 1")
        capacity = float(per_minute)
        rate = per_minute / 60.0
        with self._lock:
            now = self._clock()
            tokens, last = self._buckets.get(key, (capacity, now))
            tokens = min(capacity, tokens + max(0.0, now - last) * rate)
            if tokens >= 1.0 - 1e-9:  # tolerate float drift at the boundary
                tokens = max(0.0, tokens - 1.0)
                decision = RateDecision(True, 0)
            else:
                decision = RateDecision(False, max(1, math.ceil((1.0 - tokens) / rate - 1e-9)))
            self._buckets[key] = (tokens, now)
            self._buckets.move_to_end(key)
            while len(self._buckets) > self.max_keys:
                self._buckets.popitem(last=False)
        return decision

    def __len__(self) -> int:
        with self._lock:
            return len(self._buckets)


def too_many_requests(decision: RateDecision) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content={"detail": RATE_LIMIT_MESSAGE},
        headers={"Retry-After": str(decision.retry_after)},
    )
