"""Offline tests: a scripted model stands in for Groq."""

import asyncio

import pytest

from app import agents
from app.limiter import TOKENS_PER_MINUTE
from app.runner import run_agent
from app.tool_schema import ClearFunctionTool
from checks.hour2 import MUST_PASS, FindingStore, build_waste_finder, grade

from google.adk.models import BaseLlm, LlmResponse
from google.genai import types

GOOD = [
    {"candidate_id": "c1", "finding_type": "price_rise", "certainty": "confirmed", "reason": "The price went up."},
    {"candidate_id": "c4", "finding_type": "duplicate", "certainty": "possible", "reason": "Paid twice in a day."},
]


class ScriptedModel(BaseLlm):
    steps: list
    seen: list = []
    usage: types.GenerateContentResponseUsageMetadata | None = None

    async def generate_content_async(self, llm_request, stream=False):
        self.seen.append(llm_request)
        step = self.steps[len(self.seen) - 1]
        part = types.Part(text=step) if isinstance(step, str) else types.Part(
            function_call=types.FunctionCall(name=step[0], args=step[1], id=f"call{len(self.seen)}")
        )
        yield LlmResponse(content=types.Content(role="model", parts=[part]), usage_metadata=self.usage)


def run(monkeypatch, store, *steps):
    model = ScriptedModel(model="fake", steps=list(steps), seen=[])
    monkeypatch.setattr(agents, "model_for", lambda role, name=None: model)
    result = asyncio.run(run_agent(build_waste_finder(store.tool()), "Review these"))
    return result, model


LOAD = ("load_skill", {"skill_name": "subscription-audit"})


def test_skill_and_tool_work_end_to_end(monkeypatch):
    store = FindingStore()
    result, model = run(monkeypatch, store, LOAD, ("save_findings", {"findings": GOOD}), f"Saved, {store.receipt}.")
    assert all(grade(result, store).values())
    assert [a.kind for a in result.activity] == ["started", "skill_loaded", "tool_called", "tool_finished", "finished"]
    # The skill's text and the tool's receipt really reach the model.
    assert "Never call a duplicate certain" in model.seen[1].model_dump_json(exclude={"tools_dict"})
    assert store.receipt in model.seen[2].model_dump_json(exclude={"tools_dict"})


def test_tool_format_is_written_out_in_full():
    schema = ClearFunctionTool(FindingStore().tool())._get_declaration().parameters_json_schema
    assert "$ref" not in str(schema) and "$defs" not in str(schema)
    item = schema["properties"]["findings"]["items"]
    assert item["required"] == ["candidate_id", "finding_type", "certainty", "reason"]


def test_every_model_call_reserves_a_free_slot(monkeypatch, limiters):
    store = FindingStore()
    run(monkeypatch, store, LOAD, ("save_findings", {"findings": GOOD}), "Done.")
    reserved = limiters["fake"].reserved
    print("tokens reserved per call:", reserved)
    assert len(reserved) == 3
    assert all(agents.MAX_REPLY_TOKENS["waste_finder"] <= tokens < TOKENS_PER_MINUTE / 2 for tokens in reserved)


def test_skipping_the_skill_fails(monkeypatch):
    store = FindingStore()
    result, _ = run(monkeypatch, store, ("save_findings", {"findings": GOOD}), f"Saved, {store.receipt}.")
    assert not grade(result, store)["skill_loaded_first"]


def test_typographic_hyphen_in_receipt_still_counts(monkeypatch):
    store = FindingStore()
    reply = store.receipt.replace("-", "\u2011")
    result, _ = run(monkeypatch, store, LOAD, ("save_findings", {"findings": GOOD}), reply)
    assert grade(result, store)["result_reached_agent"]


def test_unknown_skill_is_not_reported_as_loaded(monkeypatch):
    store = FindingStore()
    result, _ = run(monkeypatch, store, ("load_skill", {"skill_name": "made-up"}), "Done.")
    assert not any(grade(result, store)[name] for name in MUST_PASS[:3])


def test_invalid_candidate_is_rejected(monkeypatch):
    store = FindingStore()
    bad = [GOOD[0] | {"candidate_id": "c99"}]
    run(monkeypatch, store, LOAD, ("save_findings", {"findings": bad}), "Done.")
    assert store.saved == [] and store.rejected == 1
