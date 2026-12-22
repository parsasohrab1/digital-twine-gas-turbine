"""
Branch-behavior edge tests for backend.core.rate_limiter.
Asserts real limiting behavior: blocking, retry_after, custom keys,
and stale-entry cleanup.
"""
import time
from flask import Flask

from backend.core.rate_limiter import RateLimiter, rate_limit, rate_limiter


def test_rate_limiter_blocks_after_max_and_reports_retry():
    rl = RateLimiter()
    limited = None
    for _ in range(6):  # the 6th call within the same window hits the limit
        limited = rl.is_rate_limited("user-a", max_requests=5, window_seconds=60)
    assert limited[0] is True
    assert limited[1] > 0  # retry_after seconds

    # a different key is independent
    assert rl.is_rate_limited("user-b", max_requests=5, window_seconds=60)[0] is False


def test_rate_limiter_allows_again_after_window():
    rl = RateLimiter()
    for _ in range(3):
        rl.is_rate_limited("k", max_requests=3, window_seconds=60)
    assert rl.is_rate_limited("k", max_requests=3, window_seconds=60)[0] is True
    # simulate the window elapsing: old timestamps drop out of the window
    rl.requests["k"] = [t - 61 for t in rl.requests["k"]]
    assert rl.is_rate_limited("k", max_requests=3, window_seconds=60)[0] is False


def test_cleanup_removes_stale_entries_and_empty_keys():
    rl = RateLimiter()
    now = time.time()
    # "user-a" has one stale and one fresh request; "user-old" only stale ones
    rl.requests["user-a"] = [now - 4000, now - 10]
    rl.requests["user-old"] = [now - 7200]
    rl.last_cleanup = now - 3700  # cleanup interval elapsed

    rl.is_rate_limited("user-c", max_requests=10, window_seconds=60)

    assert rl.requests["user-a"] == [now - 10]  # stale filtered, fresh kept
    assert "user-old" not in rl.requests  # empty key deleted
    assert "user-c" in rl.requests
    assert rl.last_cleanup > now - 3700  # cleanup timestamp refreshed


def test_cleanup_skipped_before_interval():
    rl = RateLimiter()
    rl.requests["keep"] = [1.0]
    rl.last_cleanup = time.time()  # interval NOT elapsed
    rl.is_rate_limited("x", max_requests=10, window_seconds=60)
    # stale entry untouched because cleanup did not run
    assert rl.requests["keep"] == [1.0]


def test_decorator_uses_custom_key_func_and_returns_429_on_burst():
    app = Flask(__name__)
    app.config["TESTING"] = True
    calls = {"n": 0}

    def fixed_key():
        return "tenant-42"

    @app.route("/limited")
    @rate_limit(max_requests=2, window_seconds=60, key_func=fixed_key)
    def limited_endpoint():
        calls["n"] += 1
        return {"ok": True}

    client = app.test_client()
    assert client.get("/limited").status_code == 200
    assert client.get("/limited").status_code == 200
    r = client.get("/limited")
    assert r.status_code == 429
    assert r.get_json()["error"] == "Rate limit exceeded"
    assert r.get_json()["retry_after"] > 0
    assert calls["n"] == 2  # handler only ran for allowed requests

    # a different tenant key is unaffected
    rate_limiter.requests.pop("tenant-42", None)
    assert client.get("/limited").status_code == 200
