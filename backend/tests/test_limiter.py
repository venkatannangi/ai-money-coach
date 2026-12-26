import asyncio

import pytest

from app.limiter import TOKENS_PER_MINUTE, RateLimiter


class Clock:
    """Time that only moves when the limiter sleeps, so these tests are instant."""

    def __init__(self):
        self.now = 0.0

    async def sleep(self, seconds):
        self.now += seconds


@pytest.fixture
def make():
    clock = Clock()
    return clock, lambda output=None: RateLimiter(output, clock=lambda: clock.now, sleep=clock.sleep)


def test_waits_when_the_minute_is_full(make):
    async def go(limiter):
        waits = [(await limiter.reserve(3000, 1000)).waited, (await limiter.reserve(2000, 1000)).waited]
        waits.append((await limiter.reserve(2000, 1000)).waited)
        with pytest.raises(ValueError):
            await limiter.reserve(TOKENS_PER_MINUTE, 1)
        return waits

    assert asyncio.run(go(make[1]())) == [0, 0, 60]


def test_caps_requests_per_minute(make):
    async def go(limiter):
        return [(await limiter.reserve(5, 5)).waited for _ in range(10)]

    assert asyncio.run(go(make[1]())) == [0] * 9 + [60]


def test_fits_checks_for_room_without_using_it(make):
    clock, new = make

    async def go(limiter):
        assert limiter.fits(5500, 500) and limiter.fits(5500, 500)
        await limiter.reserve(5000, 200)
        full = limiter.fits(5500, 500)
        clock.now += 60
        return full, limiter.fits(5500, 500)

    assert asyncio.run(go(new(950))) == (False, True)


def test_unused_tokens_are_given_back(make):
    async def go(limiter):
        first = await limiter.reserve(3000, 3000)
        limiter.settle(first, 2800, 200)
        return (await limiter.reserve(3000, 1500)).waited, limiter.total_tokens

    assert asyncio.run(go(make[1]())) == (0, 3000)


def test_output_limit_is_respected(make):
    async def go(limiter):
        first = await limiter.reserve(100, 900)
        limiter.settle(first, 100, 400)
        waits = [(await limiter.reserve(100, 500)).waited, (await limiter.reserve(100, 500)).waited]
        with pytest.raises(ValueError):
            await limiter.reserve(1, 951)
        return waits

    assert asyncio.run(go(make[1](950))) == [0, 60]


def test_a_waiting_call_starts_when_another_finishes(make):
    clock, build = make

    async def go(limiter):
        first = await limiter.reserve(4000, 3000)

        async def finish_soon(seconds):
            clock.now += seconds
            if clock.now >= 5:
                limiter.settle(first, 1000, 100)

        limiter._sleep = finish_soon
        return (await limiter.reserve(2000, 1000)).waited

    assert asyncio.run(go(build())) == 5


def test_waiting_is_announced_once(make):
    told = []

    async def go(limiter):
        await limiter.reserve(5000, 1000, lambda: told.append("too early"))
        await limiter.reserve(5000, 1000, lambda: told.append("waiting"))

    asyncio.run(go(make[1]()))
    assert told == ["waiting"]
