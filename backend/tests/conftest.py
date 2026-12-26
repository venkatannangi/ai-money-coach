from collections import defaultdict

import pytest

from app import agents
from app.limiter import Slot


class RecordingLimiter:
    """Notes each reservation without waiting. The real limiter has its own tests."""

    def __init__(self):
        self.reserved, self.settled = [], []

    def fits(self, tokens, output):
        return True

    async def reserve(self, prompt_tokens, reply_tokens, on_wait=None):
        self.reserved.append(prompt_tokens + reply_tokens)
        return Slot(0, prompt_tokens + reply_tokens, reply_tokens)

    def settle(self, slot, prompt_tokens, reply_tokens):
        self.settled.append((prompt_tokens, reply_tokens))


@pytest.fixture(autouse=True)
def limiters(monkeypatch):
    fakes = defaultdict(RecordingLimiter)
    monkeypatch.setattr(agents, "limiter_for", lambda model: fakes[model])
    return fakes
