from concurrent.futures import ThreadPoolExecutor

from app.services.throttle import LoginThrottle


def test_window_slides_and_tells_how_long_to_wait() -> None:
    now = 0.0
    throttle = LoginThrottle(attempts=2, window=60, clock=lambda: now)
    assert throttle.acquire() == 0
    now = 10
    assert throttle.acquire() == 0
    assert throttle.acquire() == 50
    now = 60
    assert throttle.acquire() == 0
    assert throttle.acquire() == 10
    throttle.reset()
    assert throttle.acquire() == 0


def test_parallel_attempts_cannot_exceed_the_limit() -> None:
    throttle = LoginThrottle(attempts=5)
    with ThreadPoolExecutor(20) as pool:
        waits = list(pool.map(lambda _: throttle.acquire(), range(100)))
    assert waits.count(0) == 5
