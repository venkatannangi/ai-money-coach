"""These tests never contact Groq, so they use none of the free allowance."""

import asyncio
import os

import pytest

from app import settings
from app.agents import build_agent
from app.runner import AgentError, run_agent

from google.adk import Agent
from google.adk.models import BaseLlm, LlmResponse
from google.genai import types


class FakeModel(BaseLlm):
    parts: list[types.Part]

    async def generate_content_async(self, llm_request, stream=False):
        yield LlmResponse(content=types.Content(role="model", parts=self.parts))


def fake_agent(*parts):
    return Agent(name="coach", model=FakeModel(model="fake", parts=list(parts)))


def test_key_is_read_from_env_file(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    (tmp_path / ".env").write_text("GROQ_API_KEY=test-value\n")
    assert settings.groq_api_key(tmp_path / ".env") == "test-value"


def test_blank_key_gives_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    (tmp_path / ".env").write_text("GROQ_API_KEY=\n")
    with pytest.raises(settings.MissingKeyError, match="GROQ_API_KEY is empty"):
        settings.groq_api_key(tmp_path / ".env")


def test_certificate_file_exists():
    assert os.path.isfile(os.environ["SSL_CERT_FILE"])


def test_every_model_is_on_groq():
    assert all(model.startswith("groq/") for model in settings.MODELS.values())


def test_coach_uses_its_configured_model(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-value")
    coach = build_agent("coach")
    assert coach.model.model == settings.MODELS["coach"]
    assert coach.tools == []


def test_reply_hides_private_reasoning():
    agent = fake_agent(types.Part(text="secret thoughts", thought=True), types.Part(text="Hello!"))
    assert asyncio.run(run_agent(agent, "Hi")).reply == "Hello!"


def test_empty_reply_is_an_error():
    with pytest.raises(AgentError, match="without a reply"):
        asyncio.run(run_agent(fake_agent(types.Part(text=" ")), "Hi"))
