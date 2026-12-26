"""Tests for the in-memory rate limiter."""

from ratelimit import RateLimiter


def test_allows_up_to_the_limit_then_blocks_that_key():
    limiter = RateLimiter(2, window_seconds=60)
    assert limiter.allow("a") and limiter.allow("a")
    assert not limiter.allow("a")
    assert limiter.allow("b")  # other keys are independent


def test_limit_zero_disables_the_limiter():
    limiter = RateLimiter(0)
    assert all(limiter.allow("a") for _ in range(500))


def test_window_expires(monkeypatch):
    clock = {"now": 0.0}
    monkeypatch.setattr("ratelimit.time.monotonic", lambda: clock["now"])
    limiter = RateLimiter(1, window_seconds=10)
    assert limiter.allow("a")
    assert not limiter.allow("a")
    clock["now"] = 11.0
    assert limiter.allow("a")
