"""The Coach's two jobs: brief the team, then sum up the plan. Both are text only."""

import re
from dataclasses import dataclass

from app.agents import CallBudget, build_agent
from app.runner import run_agent
from app.tools import RunTools, ToolProblem, check_reason

DEFAULT_BRIEFS = {
    "categoriser": "Tidy and categorise every unknown merchant, and mark anything unclear for review.",
    "waste_finder": "Find regular payments and charges that are worth the user's attention.",
    "planner": "Build a realistic plan towards the goal that protects essentials.",
}
DEFAULT_SUMMARY = "Your plan is ready. Review each action and approve only the ones that suit you."


@dataclass(frozen=True)
class CoachText:
    text: str
    from_ai: bool  # False when the Coach's text failed a check and a standard one was used


def _checked(text: str | None, fallback: str, limit: int) -> CoachText:
    try:
        return CoachText(check_reason(text or "", limit=limit), True)
    except ToolProblem:
        return CoachText(fallback, False)


def parse_briefs(reply: str) -> dict[str, CoachText]:
    briefs = {}
    for role, fallback in DEFAULT_BRIEFS.items():
        label = role.replace("_", "[ _]")
        found = re.search(rf"^\W*{label}\W*:\W*(.+)$", reply, re.I | re.M)
        briefs[role] = _checked(found and found[1], fallback, 240)
    return briefs


async def write_briefs(goal_name: str, tools: RunTools, budget: CallBudget | None = None) -> dict[str, CoachText]:
    # The Coach isn't shown any amounts, so it has none to repeat or change.
    categories = ", ".join(tools.get_run_overview()["spending_by_category"])
    reply = await run_agent(
        build_agent("coach", budget=budget),
        f"The user is saving for: {goal_name}\nSpending categories, largest first: {categories}\n\n"
        "Write one sentence of under 25 words for each specialist, on three lines starting exactly with:\n"
        "categoriser: (tidies unknown merchant names and picks categories)\n"
        "waste_finder: (reviews price rises, duplicates and regular payments)\n"
        "planner: (proposes savings actions for the user to approve)",
        max_calls=1,
    )
    return parse_briefs(reply.reply)


async def write_summary(goal_name: str, tools: RunTools, budget: CallBudget | None = None) -> CoachText:
    plan = tools.get_plan()
    actions = "\n".join(f"- {re.sub(r'[0-9]+% ', '', a['action'])}" for a in plan["actions"])
    reply = await run_agent(
        build_agent("coach", budget=budget),
        f"The user is saving for: {goal_name}\nThe team proposes these actions. None is approved yet:\n{actions}\n\n"
        "In two short sentences, tell the user what the plan focuses on, and that they decide which actions to approve.",
        max_calls=1,
    )
    return _checked(reply.reply, DEFAULT_SUMMARY, 400)
