"""Keeps each model inside Groq's free per-minute limits."""

import asyncio
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

REQUESTS_PER_MINUTE = 9  # Groq allows 10; keep one spare
TOKENS_PER_MINUTE = 7600  # Groq allows 8,000


@dataclass
class Slot:
    at: float
    tokens: int
    output_tokens: int
    waited: float = 0.0


class RateLimiter:
    """Reserves the largest possible reply before a call, then gives back what wasn't used.

    Groq works the same way: a check on 26 December 2026 showed that it returns
    the unused part of a reservation once the reply is finished.
    """

    def __init__(self, output_per_minute: int | None = None, clock=time.monotonic, sleep=asyncio.sleep):
        self._output_limit = output_per_minute
        self._clock, self._sleep = clock, sleep
        self._slots: deque[Slot] = deque()
        self._lock = asyncio.Lock()
        self.total_calls = 0
        self.total_tokens = 0
        self.total_waited = 0.0

    def _has_room(self, tokens: int, output: int) -> bool:
        return (
            len(self._slots) < REQUESTS_PER_MINUTE
            and sum(s.tokens for s in self._slots) + tokens <= TOKENS_PER_MINUTE
            and (self._output_limit is None or sum(s.output_tokens for s in self._slots) + output <= self._output_limit)
        )

    def _forget_old(self) -> None:
        while self._slots and self._clock() - self._slots[0].at >= 60:
            self._slots.popleft()

    def fits(self, tokens: int, output: int) -> bool:
        """Whether there's room for this much right now. Doesn't reserve anything."""
        self._forget_old()
        return self._has_room(tokens, output)

    async def reserve(
        self, prompt_tokens: int, reply_tokens: int, on_wait: Callable[[], None] = lambda: None
    ) -> Slot:
        """Calls on_wait once if there isn't room straight away."""
        tokens = prompt_tokens + reply_tokens
        if tokens > TOKENS_PER_MINUTE or reply_tokens > (self._output_limit or reply_tokens):
            raise ValueError(f"One request needs {tokens} tokens, which is more than the free limit for a minute.")
        async with self._lock:
            started, told = self._clock(), False
            while True:
                now = self._clock()
                self._forget_old()
                if self._has_room(tokens, reply_tokens):
                    slot = Slot(now, tokens, reply_tokens, now - started)
                    self._slots.append(slot)
                    self.total_calls += 1
                    self.total_waited += slot.waited
                    return slot
                if not told:
                    on_wait()
                    told = True
                # Check again soon, because another call may finish and give tokens back.
                await self._sleep(min(1.0, max(60 - (now - self._slots[0].at), 0.05)))

    def settle(self, slot: Slot, prompt_tokens: int, reply_tokens: int) -> None:
        slot.tokens, slot.output_tokens = prompt_tokens + reply_tokens, reply_tokens
        self.total_tokens += slot.tokens
