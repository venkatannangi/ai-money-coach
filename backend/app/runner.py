"""Runs an agent and turns ADK events into short activity messages."""

from collections.abc import Callable
from dataclasses import dataclass, field

from app import settings  # noqa: F401  (must come before the ADK imports)

from google.adk.agents.run_config import RunConfig
from google.adk.runners import InMemoryRunner
from google.genai import types

APP_NAME = "ai-money-coach"
REMINDER = "Nothing has been saved yet, so the user can't see your work. Call {tool} now."


def cannot_connect(error: BaseException | str) -> bool:
    """The request never reached the AI service, usually because there's no internet connection."""
    return any(sign in str(error) for sign in ("Cannot connect to host", "APIConnectionError", "Connection error"))


OFFLINE = "The AI service can't be reached. Check your internet connection"


class AgentError(RuntimeError):
    """Keeps what the agent did before it failed, so the cause can be found."""

    def __init__(self, message: str, result: "Result | None" = None):
        super().__init__(message)
        self.result = result


@dataclass
class Activity:
    agent: str
    kind: str  # started, skill_loaded, tool_called, tool_finished, waiting, retrying, finished
    detail: str = ""
    data: dict = field(default_factory=dict, repr=False)  # a tool's result


@dataclass
class Result:
    reply: str = ""
    activity: list[Activity] = field(default_factory=list)
    tool_results: list[dict] = field(default_factory=list)  # what the agent was told


def _activities(event) -> list[Activity]:
    found = []
    for call in event.get_function_calls():
        if call.name != "load_skill":
            found.append(Activity(event.author, "tool_called", call.name))
    for response in event.get_function_responses():
        data = response.response or {}
        if response.name != "load_skill":
            found.append(Activity(event.author, "tool_finished", response.name, data))
        elif "error" not in data:
            found.append(Activity(event.author, "skill_loaded", str(data.get("skill_name", ""))))
    return found


async def run_agent(
    agent, text: str, max_calls: int = 8, on_activity: Callable[[Activity], None] = lambda activity: None,
    must_save_with: str | None = None,
) -> Result:
    """If must_save_with names a tool and the agent stops without using it, remind it once."""
    result = Result()

    def note(activity: Activity) -> None:
        result.activity.append(activity)
        on_activity(activity)

    saved_with = set()

    async def turn(runner, session_id: str, message: str, calls: int) -> None:
        async for event in runner.run_async(
            user_id="local",
            session_id=session_id,
            new_message=types.Content(role="user", parts=[types.Part(text=message)]),
            run_config=RunConfig(max_llm_calls=calls),
        ):
            saved_with.update(r.name for r in event.get_function_responses() if (r.response or {}).get("saved"))
            if event.error_code:
                raise AgentError(f"The AI service returned an error: {event.error_message or event.error_code}", result)
            for activity in _activities(event):
                note(activity)
            result.tool_results += [
                r.response for r in event.get_function_responses() if r.name != "load_skill" and r.response
            ]
            if event.is_final_response() and event.content:
                # Never show the model's private reasoning.
                parts = event.content.parts or []
                result.reply = "".join(p.text for p in parts if p.text and not p.thought).strip()

    runner = InMemoryRunner(agent=agent, app_name=APP_NAME)
    try:
        session = await runner.session_service.create_session(app_name=APP_NAME, user_id="local")
        note(Activity(agent.name, "started"))
        await turn(runner, session.id, text, max_calls)
        if must_save_with and must_save_with not in saved_with:
            await turn(runner, session.id, REMINDER.format(tool=must_save_with), 3)
            if must_save_with not in saved_with:
                raise AgentError("The agent finished without saving its work.", result)
        if not result.reply and not saved_with:
            raise AgentError("The agent finished without a reply.", result)
        note(Activity(agent.name, "finished"))
        return result
    finally:
        await runner.close()
