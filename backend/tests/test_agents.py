"""Offline tests: a scripted model stands in for Groq."""

import asyncio
import json

import pytest

from app import agents, coach
from app.agents import INCLUDED_SKILLS, MAX_REPLY_TOKENS, SKILLS, SKILLS_FOLDER, build_agent
from app.brand import APP_NAME, COACH_NAME
from app.coach import DEFAULT_BRIEFS, DEFAULT_SUMMARY, parse_briefs, write_briefs, write_summary
from app.figures import amounts_in, unsupported_amounts
from app.limiter import TOKENS_PER_MINUTE, RateLimiter
from app.merchants import CATEGORIES
from app.runner import AgentError, run_agent
from app.settings import MODELS, OUTPUT_TOKENS_PER_MINUTE, PROJECT_ROOT
from app.tools import AGENT_TOOLS, WORK_LISTS
from checks.seed import new_run
from tests.test_hour2 import ScriptedModel

from google.adk.skills import load_skill_from_dir
from google.genai import types


@pytest.fixture
def scripted(monkeypatch):
    def use(*steps):
        model = ScriptedModel(model="fake", steps=list(steps), seen=[])
        monkeypatch.setattr(agents, "model_for", lambda role, name=None: model)
        return model
    return use


def seen_text(request):
    return request.model_dump_json(exclude={"tools_dict"})


def test_all_five_skills_are_valid_and_short():
    folders = sorted(p.name for p in SKILLS_FOLDER.iterdir() if p.is_dir())
    assert folders == sorted([*SKILLS.values(), "money-guidance-safety"])
    for name in folders:
        skill = load_skill_from_dir(SKILLS_FOLDER / name)
        assert skill.name == name and len(skill.instructions) < 3000


def test_skills_only_mention_tools_the_agent_has():
    every_tool = {t for names in AGENT_TOOLS.values() for t in names} | set(WORK_LISTS.values())
    for role, name in SKILLS.items():
        text = load_skill_from_dir(SKILLS_FOLDER / name).instructions
        assert {t for t in every_tool if f"`{t}`" in text} <= set(AGENT_TOOLS[role])
    categories = load_skill_from_dir(SKILLS_FOLDER / "uk-transaction-categories").instructions
    assert all(f"| {c} |" in categories for c in CATEGORIES)


def test_skills_do_not_give_away_the_sample_answers():
    text = " ".join(p.read_text() for p in SKILLS_FOLDER.rglob("*.md")).lower()
    for name in ("flixora", "reelnest", "ironleaf", "hollin", "krnl", "brckyd", "lmn", "threadhaus", "tktfly", "tuneleaf", "weavers", "kettle"):
        assert name not in text


@pytest.mark.parametrize("role", MODELS)
def test_each_agent_has_its_own_model_tools_and_safety(role, tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-value")
    _, tools = new_run(tmp_path / "t.db")
    agent = build_agent(role, tools)
    found = [t.name for item in agent.tools for t in (asyncio.run(item.get_tools(None)) if hasattr(item, "get_tools") else [item])]
    opens_a_skill = role in SKILLS and role not in INCLUDED_SKILLS
    assert found == (["load_skill"] if opens_a_skill else []) + list(AGENT_TOOLS[role])
    assert ("# App helper" in agent.instruction(None)) == (role == "helper")
    assert agent.model.model == MODELS[role]
    assert ("StepChange" in agent.instruction(None)) == (role in ("coach", "planner", "helper"))


def test_users_meet_one_named_ai_guide(tmp_path, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-value")
    _, tools = new_run(tmp_path / "t.db")
    for role in MODELS:
        text = build_agent(role, tools).instruction(None)
        assert (f"Your name is {COACH_NAME}" in text and "say you are an AI" in text) == (role in ("coach", "helper"))


def test_the_page_and_the_backend_use_the_same_names():
    page = (PROJECT_ROOT / "frontend/src/brand.ts").read_text()
    assert f'APP_NAME = "{APP_NAME}"' in page and f'COACH_NAME = "{COACH_NAME}"' in page


def test_every_request_fits_the_free_limit(scripted, limiters, tmp_path):
    for role, skill in SKILLS.items():
        _, tools = new_run(tmp_path / f"{role}.db", labelled=role != "categoriser", findings=True)
        message = agents.first_message("Go", getattr(tools, WORK_LISTS[role])()) if role in WORK_LISTS else "Go"
        scripted(("load_skill", {"skill_name": skill}), "Done.")
        limiters.clear()
        asyncio.run(run_agent(build_agent(role, tools), message))
        reserved = limiters["fake"].reserved
        assert len(reserved) == 2 and max(reserved) < TOKENS_PER_MINUTE * 0.6


def test_reply_sizes_fit_each_models_limit():
    assert set(MAX_REPLY_TOKENS) == set(MODELS)
    for role, model in MODELS.items():
        assert MAX_REPLY_TOKENS[role] <= OUTPUT_TOKENS_PER_MINUTE.get(model, TOKENS_PER_MINUTE)


def test_the_helper_borrows_a_model_with_room(monkeypatch):
    real = {m: RateLimiter(OUTPUT_TOKENS_PER_MINUTE.get(m)) for m in MODELS.values()}
    monkeypatch.setattr(agents, "limiter_for", real.get)
    own, spare = MODELS["helper"], MODELS["planner"]

    def use_up(model):
        asyncio.run(agents.limiter_for(model).reserve(5000, 200))

    assert agents.helper_model() == own
    use_up(own)
    assert agents.helper_model() == spare
    use_up(spare)
    assert agents.helper_model() == own  # both are full, so wait for its own


def test_real_usage_is_settled_after_each_call(scripted, limiters):
    model = scripted("Hello.")
    model.usage = types.GenerateContentResponseUsageMetadata(prompt_token_count=90, total_token_count=130)
    asyncio.run(run_agent(build_agent("coach"), "Hi"))
    assert limiters["fake"].settled == [(90, 40)]


def test_a_failed_run_keeps_its_steps(scripted, tmp_path):
    _, tools = new_run(tmp_path / "t.db")
    scripted(*[("list_unknown_merchants", {})] * 3)
    with pytest.raises(AgentError, match="limit of `2` exceeded") as error:
        asyncio.run(run_agent(build_agent("categoriser", tools), "Go", max_calls=2))
    assert len(error.value.result.tool_results) == 2


# --- Coach ---


def test_good_briefs_are_used_and_bad_ones_replaced():
    briefs = parse_briefs("**Categoriser:** Tidy every name with care.\n- waste finder: Save at least £100 a month.\nplanner:")
    assert briefs["categoriser"] == coach.CoachText("Tidy every name with care.", True)
    assert briefs["waste_finder"] == coach.CoachText(DEFAULT_BRIEFS["waste_finder"], False)
    assert briefs["planner"].from_ai is False


def test_coach_never_sees_an_amount(scripted, tmp_path):
    _, tools = new_run(tmp_path / "t.db", labelled=True, findings=True, plan=True)
    model = scripted("categoriser: Tidy the names.\nwaste_finder: Check the regular payments.\nplanner: Keep it gentle.", "You save 30% more!")
    assert all(b.from_ai for b in asyncio.run(write_briefs("Holiday", tools)).values())
    assert asyncio.run(write_summary("Holiday", tools)) == coach.CoachText(DEFAULT_SUMMARY, False)
    for request in model.seen:
        words = json.dumps([p.text for c in request.contents for p in c.parts])
        assert "£" not in words and "%" not in words
    assert "Cancel Flixora" in seen_text(model.seen[1])


# --- Helper figures ---


def test_invented_amounts_are_caught():
    told = [{"money_out": "£1,234.50", "largest": ["01 Nov Shop £9.00"]}]
    assert unsupported_amounts("You spent £1,234.50, including £9.", told) == set()
    assert unsupported_amounts("About £1,200, or 50 pounds a week.", told) == {120000, 5000}
    assert amounts_in("In November 2026 you made 12 payments.") == set()


def test_tool_results_are_kept_for_checking(scripted, tmp_path):
    _, tools = new_run(tmp_path / "t.db", labelled=True)
    scripted(("query_spending", {"category": "Eating out", "merchant": "", "month": ""}), "You spent £810.00.")
    result = asyncio.run(run_agent(build_agent("helper", tools), "How much?"))
    assert result.tool_results[0]["money_out"] == "£810.00"
    assert unsupported_amounts(result.reply, result.tool_results) == set()


# --- Saving is not optional ---

FINDING = {"findings": [{"candidate_id": "price_rise-15", "reason": "The price went up."}]}


def test_an_agent_that_forgets_to_save_is_reminded_once(scripted, tmp_path):
    _, tools = new_run(tmp_path / "t.db")
    model = scripted("Here is a lovely table of findings.", ("save_findings", FINDING))
    result = asyncio.run(run_agent(build_agent("waste_finder", tools), "Go", must_save_with="save_findings"))
    assert "Call save_findings now" in seen_text(model.seen[1])
    assert tools.get_run_overview()["findings"] == ["FLIXORA STREAMING went up in price"]


def test_an_agent_that_never_saves_is_a_failure(scripted, tmp_path):
    _, tools = new_run(tmp_path / "t.db")
    rejected = {"findings": [{"candidate_id": "made-up", "reason": "The price went up."}]}
    scripted(("save_findings", rejected), "All done!", "Honestly, all done!")
    with pytest.raises(AgentError, match="without saving"):
        asyncio.run(run_agent(build_agent("waste_finder", tools), "Go", must_save_with="save_findings"))


def test_an_agent_stops_as_soon_as_its_work_is_saved(scripted, tmp_path):
    _, tools = new_run(tmp_path / "t.db")
    model = scripted(("save_findings", FINDING), "This extra call is never made.")
    asyncio.run(run_agent(build_agent("waste_finder", tools), "Go", must_save_with="save_findings"))
    assert len(model.seen) == 1


def test_an_agent_gets_one_chance_to_fix_a_rejected_item(scripted, tmp_path):
    _, tools = new_run(tmp_path / "t.db")
    mixed = {"findings": FINDING["findings"] + [{"candidate_id": "made-up", "reason": "The price went up."}]}
    model = scripted(*[("save_findings", mixed)] * 3)
    asyncio.run(run_agent(build_agent("waste_finder", tools), "Go", must_save_with="save_findings"))
    assert len(model.seen) == 2
