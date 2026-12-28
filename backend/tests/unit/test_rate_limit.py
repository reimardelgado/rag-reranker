"""In-memory token bucket (T4): boundary, refill, LRU bound, thread safety."""
import threading

import pytest

from backend import rate_limit as rl


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_allows_up_to_the_limit_then_429_with_retry_after():
    clock = Clock()
    limiter = rl.TokenBucketLimiter(clock=clock)
    for _ in range(3):
        assert limiter.hit("k", 3) == rl.RateDecision(True, 0)
    denied = limiter.hit("k", 3)
    assert denied.allowed is False
    assert denied.retry_after == 20  # one token every 60/3 s


def test_refills_with_the_clock():
    clock = Clock()
    limiter = rl.TokenBucketLimiter(clock=clock)
    for _ in range(3):
        limiter.hit("k", 3)
    clock.now += 19.9
    assert limiter.hit("k", 3).allowed is False
    clock.now += 0.1
    assert limiter.hit("k", 3).allowed is True
    assert limiter.hit("k", 3).allowed is False
    clock.now += 3600  # never refills above capacity
    assert [limiter.hit("k", 3).allowed for _ in range(4)] == [True, True, True, False]


def test_retry_after_is_at_least_one_second():
    clock = Clock()
    limiter = rl.TokenBucketLimiter(clock=clock)
    for _ in range(120):
        limiter.hit("k", 120)
    clock.now += 0.4  # 0.8 tokens: still short of one
    decision = limiter.hit("k", 120)
    assert decision == rl.RateDecision(False, 1)


def test_keys_are_independent():
    limiter = rl.TokenBucketLimiter(clock=Clock())
    assert limiter.hit("a", 1).allowed
    assert not limiter.hit("a", 1).allowed
    assert limiter.hit("b", 1).allowed


def test_lru_bound_evicts_least_recently_used():
    limiter = rl.TokenBucketLimiter(max_keys=2, clock=Clock())
    limiter.hit("a", 1)
    limiter.hit("b", 1)
    limiter.hit("a", 1)  # a is now most recent (and empty)
    limiter.hit("c", 1)  # evicts b
    assert len(limiter) == 2
    assert limiter.hit("a", 1).allowed is False  # kept, still empty
    assert limiter.hit("b", 1).allowed is True  # evicted: fresh bucket


def test_thread_safe_total_never_exceeds_capacity():
    limiter = rl.TokenBucketLimiter(clock=Clock())
    allowed = []
    lock = threading.Lock()

    def worker():
        for _ in range(50):
            ok = limiter.hit("shared", 20).allowed
            with lock:
                allowed.append(ok)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(allowed) == 20


@pytest.mark.parametrize("bad", [0, -1])
def test_invalid_limit_rejected(bad):
    with pytest.raises(ValueError):
        rl.TokenBucketLimiter(clock=Clock()).hit("k", bad)
    with pytest.raises(ValueError):
        rl.TokenBucketLimiter(max_keys=bad)


def test_429_response_is_spanish_with_retry_after():
    response = rl.too_many_requests(rl.RateDecision(False, 7))
    assert response.status_code == 429
    assert response.headers["retry-after"] == "7"
    assert response.body.decode("utf-8") == (
        '{"detail":"Demasiadas solicitudes. Espera un momento y vuelve a intentarlo."}'
    )
