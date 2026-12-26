"""Runs the whole team offline, with a scripted model for each agent."""

import asyncio
import time
from typing import Any

import pytest

from app import agents
from app.analysis import analyse
from app.coach import DEFAULT_SUMMARY
from checks.hour7 import rows
from checks.seed import GOAL, KEY, new_run

from google.adk.models import BaseLlm, LlmResponse
from google.genai import types

BRIEFS = "categoriser: Tidy the names.\nwaste_finder: Check regular payments.\nplanner: Keep it gentle."
SUMMARY = "Your plan starts with easy wins. You decide which actions to approve."


class RoleModel(BaseLlm):
    """Calls the next step: text, a (tool, args) pair, an error, or a function returning one of those."""

    steps: Any  # shared between calls, so not copied
    log: Any
    role: str
    pause: float = 0

    async def generate_content_async(self, llm_request, stream=False):
        self.log.append((self.role, time.monotonic()))
        await asyncio.sleep(self.pause)
        step = self.steps.pop(0)
        if callable(step):
            step = step(llm_request) if step.__name__ == "step" else step()
        if isinstance(step, Exception):
            raise step
        part = types.Part(text=step) if isinstance(step, str) else types.Part(
            function_call=types.FunctionCall(name=step[0], args=step[1], id=f"c{len(self.log)}"))
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


@pytest.fixture
def team(tmp_path, monkeypatch):
    path = tmp_path / "t.db"
    run_id, tools = new_run(path, started=False)
    labels = {f"m{t['row']}": t for t in KEY["transactions"]}

    def categories():
        return "save_categories", {"categories": [
            {"merchant_id": m["merchant_id"], "clean_name": labels[m["merchant_id"]]["merchant"],
             "category": labels[m["merchant_id"]]["category"], "confidence": "high"}
            for m in tools.list_unknown_merchants()["merchants"]]}

    def findings():
        return "save_findings", {"findings": [
            {"candidate_id": f"{f['id']}-{f['rows'][0]}", "reason": "This is worth checking."} for f in KEY["findings"]]}

    def plan():
        options = tools.get_plan_options()
        gym = next(o["option_id"] for f in options["findings"] for o in f["options"] if o["action"] == "Cancel Ironleaf Gym")
        chosen = [(gym, 0), ("trim-eating-out", 30), ("trim-shopping", 30), ("trim-groceries", 10)]
        return "save_actions", {"actions": [{"option_id": o, "percent": p, "reason": "A gentle start.", "effort": "easy"} for o, p in chosen]}

    class Team:
        steps = {"coach": [BRIEFS, SUMMARY], "categoriser": [categories], "waste_finder": [findings], "planner": [plan]}
        pause = 0

        def __init__(self):
            self.log, self.seen = [], []

        def run(self, **options):
            monkeypatch.setattr(agents, "model_for", lambda role, name=None: RoleModel(
                model=role, role=role, steps=self.steps[role], log=self.log, pause=self.pause))
            return asyncio.run(analyse(run_id, *GOAL, db_path=path, tools=tools, on_activity=self.seen.append, **options))

        def status(self):
            return rows(path, "SELECT status FROM runs")[0]["status"]

    team = Team()
    team.tools, team.path, team.make = tools, path, {"categories": categories, "findings": findings, "plan": plan}
    return team


def test_a_full_run(team):
    outcome = team.run()
    assert (outcome.succeeded, outcome.summary, outcome.calls, outcome.notes) == (True, SUMMARY, 5, [])
    assert team.status() == "ready"
    assert len(rows(team.path, "SELECT * FROM findings")) == 4 and len(team.tools.get_plan()["actions"]) == 4
    order = [role for role, _ in team.log]
    assert order[0] == order[-1] == "coach" and set(order[1:3]) == {"categoriser", "waste_finder"} and order[3] == "planner"
    assert "isn't being analysed" in team.tools.save_findings([{"candidate_id": "x", "reason": "Too late now."}])["error"]


def test_each_specialist_is_given_its_list(team):
    seen = {}

    def spy(role, make):
        def step(request):
            seen[role] = str(request.contents)
            return make()
        return step

    for role, name in (("categoriser", "categories"), ("waste_finder", "findings"), ("planner", "plan")):
        team.steps[role][:] = [spy(role, team.make[name])]
    assert team.run().succeeded
    assert "KRNL" in seen["categoriser"] and "price_rise-15" in seen["waste_finder"] and "trim-eating-out" in seen["planner"]


def test_an_agents_mistakes_are_noted_for_us(team):
    team.steps["waste_finder"].insert(0, ("save_findings", {"findings": [{"candidate_id": "guess", "reason": "Worth a look."}]}))
    outcome = team.run()
    assert outcome.succeeded and "Unknown candidate_id" in outcome.notes[0]


def test_the_two_specialists_work_at_the_same_time(team):
    team.pause = 0.2
    team.run()
    times = dict(team.log[1:3])
    assert abs(times["categoriser"] - times["waste_finder"]) < 0.15


def test_a_specialist_that_fails_once_is_tried_again(team):
    team.steps["planner"].insert(0, RuntimeError("Failed to parse tool call arguments as JSON"))
    outcome = team.run()
    assert outcome.succeeded and "planner attempt 1" in outcome.notes[0]


def test_two_failures_stop_the_run_safely(team):
    team.steps["waste_finder"][:] = [RuntimeError("secret detail")] * 2
    outcome = team.run()
    assert not outcome.succeeded and team.status() == "failed"
    assert outcome.problem == "The AI team couldn't finish. Please try again."
    assert "planner" not in [role for role, _ in team.log]
    assert team.tools.get_run_overview()["money_out"] == "£6,745.36"  # the dashboard still works


def test_a_rate_limit_is_explained_and_not_retried(team):
    team.steps["planner"][:] = [RuntimeError("litellm.RateLimitError: used up"), team.make["plan"]]
    outcome = team.run()
    assert "reached its limit" in outcome.problem and len(team.steps["planner"]) == 1


def test_the_time_limit_stops_everything(team):
    team.pause = 0.5
    outcome = team.run(max_seconds=0.7)
    assert not outcome.succeeded and "too long" in outcome.problem and team.status() == "failed"
    assert outcome.seconds < 3


def test_a_saved_plan_survives_running_out_of_time(team):
    # Found in a real run: a good plan was saved, then lost while the Planner waited to improve it.
    def small_plan():
        name, args = team.make["plan"]()
        gym = args["actions"][0]
        return name, {"actions": [gym] + [gym | {"option_id": f"trim-{c}", "percent": 5} for c in ("groceries", "transport")]}

    def stuck():
        raise asyncio.TimeoutError

    team.steps["planner"][:] = [small_plan, stuck]
    outcome = team.run()
    assert outcome.succeeded and outcome.problem in (None, "")
    assert team.status() == "ready" and len(team.tools.get_plan()["actions"]) == 3


def test_the_call_limit_stops_everything(team):
    outcome = team.run(max_calls=3)
    assert not outcome.succeeded and outcome.calls == 3 and "too many AI calls" in outcome.problem


def test_the_coach_failing_does_not_stop_the_run(team):
    team.steps["coach"][:] = [RuntimeError("no"), RuntimeError("no")]
    outcome = team.run()
    assert outcome.succeeded and outcome.summary == DEFAULT_SUMMARY


def test_a_failed_run_can_be_tried_again(team):
    team.steps["planner"][:] = [RuntimeError("no"), RuntimeError("no")]
    assert not team.run().succeeded
    for role, steps in {"coach": [BRIEFS, SUMMARY], "waste_finder": [team.make["findings"]], "planner": [team.make["plan"]]}.items():
        team.steps[role][:] = steps
    team.log.clear()
    assert team.run().succeeded and team.status() == "ready"
    # Everything was categorised the first time, so that agent isn't needed again.
    assert "categoriser" not in [role for role, _ in team.log]
