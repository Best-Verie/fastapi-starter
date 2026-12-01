import pytest

from app.core.rate_limit import LoginRateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def test_blocks_after_max_failures(clock: FakeClock) -> None:
    limiter = LoginRateLimiter(max_failures=3, window_seconds=60, clock=clock)

    for _ in range(2):
        limiter.record_failure("k")
    assert limiter.retry_after("k") == 0

    limiter.record_failure("k")
    assert limiter.retry_after("k") == 60


def test_failures_expire_after_window(clock: FakeClock) -> None:
    limiter = LoginRateLimiter(max_failures=2, window_seconds=60, clock=clock)
    limiter.record_failure("k")
    limiter.record_failure("k")

    clock.now += 61

    assert limiter.retry_after("k") == 0


def test_reset_clears_failures(clock: FakeClock) -> None:
    limiter = LoginRateLimiter(max_failures=1, window_seconds=60, clock=clock)
    limiter.record_failure("k")

    limiter.reset("k")

    assert limiter.retry_after("k") == 0


def test_keys_are_independent(clock: FakeClock) -> None:
    limiter = LoginRateLimiter(max_failures=1, window_seconds=60, clock=clock)
    limiter.record_failure("a")

    assert limiter.retry_after("b") == 0
