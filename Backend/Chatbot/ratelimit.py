"""Minimal in-memory rate limiter.

Counters live inside one worker process, so with several gunicorn workers each
worker keeps its own count: the effective limit is roughly limit * workers.
That is enough to slow down scripted abuse without needing a shared store.
"""

import threading
import time


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0):
        self.limit = max(0, limit)
        self.window = window_seconds
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        """Record one attempt for ``key``; True while it is inside the limit."""
        if self.limit <= 0:
            return True
        now = time.monotonic()
        with self._lock:
            recent = [stamp for stamp in self._hits.get(key, []) if now - stamp < self.window]
            if len(recent) >= self.limit:
                self._hits[key] = recent
                return False
            recent.append(now)
            self._hits[key] = recent
            if len(self._hits) > 10000:  # forget expired buckets so memory stays bounded
                self._hits = {
                    k: [stamp for stamp in stamps if now - stamp < self.window] for k, stamps in self._hits.items()
                }
                self._hits = {k: stamps for k, stamps in self._hits.items() if stamps}
            return True
