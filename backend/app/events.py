"""Turns agent steps into the short messages shown in the activity panel."""

from app.brand import COACH_NAME
from app.runner import Activity

NAMES = {
    "coach": COACH_NAME, "categoriser": "Categoriser", "waste_finder": "Waste Finder", "planner": "Planner", "helper": COACH_NAME,
}


# The Coach works twice, and hands over to the others in between.
COACH_STEPS = {
    ("started", "briefs"): "is deciding what each agent should do",
    ("finished", "briefs"): "handed out the tasks",
    ("started", "summary"): "is writing your summary",
    ("finished", "summary"): "finished your summary",
}


def _count(number: int, thing: str) -> str:
    return f"{number} {thing}{'' if number == 1 else 's'}"


def _tool_message(tool: str, data: dict) -> str | None:
    if "error" in data or (data.get("saved") == 0 and data.get("rejected")):
        return "is fixing a mistake"
    match tool:
        case "list_unknown_merchants":
            return f"has {_count(len(data['merchants']) + data['not_shown'], 'merchant')} to identify"
        case "save_categories":
            return f"categorised {_count(data['saved'], 'merchant')}"
        case "list_waste_candidates":
            return f"has {_count(len(data['candidates']) + data['not_shown'], 'possible issue')} to check"
        case "save_findings":
            return f"reported {_count(data['saved'], 'finding')}"
        case "get_plan_options":
            return "is comparing ways to save"
        case "save_actions":
            return "is improving the plan" if data.get("next_step") else f"proposed {_count(data['saved'], 'action')}"
    return None


def describe(activity: Activity) -> str | None:
    """A message for the user, or None if the step isn't worth showing."""
    text = {
        "started": "took over with the team's results" if activity.agent == "planner" else "started",
        "finished": "finished",
        "waiting": "is waiting for the free AI service, which can take up to a minute",
        "retrying": "had a problem and is trying again",
        "skill_loaded": f"loaded the {activity.detail} skill",
    }.get(activity.kind)
    if activity.agent == "coach":
        text = COACH_STEPS.get((activity.kind, activity.detail), text)
    if activity.kind == "tool_finished":
        text = _tool_message(activity.detail, activity.data)
    return f"{NAMES[activity.agent]} {text}" if text else None
