"""Runs the whole team in order: brief, two specialists together, plan, summary."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from app import db
from app.agents import SAVE_TOOLS, CallBudget, build_agent, first_message
from app.coach import DEFAULT_BRIEFS, DEFAULT_SUMMARY, CoachText, write_briefs, write_summary
from app.runner import OFFLINE, Activity, AgentError, cannot_connect, run_agent
from app.settings import MissingKeyError
from app.tools import WORK_LISTS, RunTools

MAX_SECONDS = 180
MAX_CALLS = 20


@dataclass
class Outcome:
    succeeded: bool = False
    summary: str = ""
    problem: str = ""  # safe to show the user
    seconds: float = 0.0
    calls: int = 0
    notes: list[str] = field(default_factory=list)  # for us: retries and standard texts used


def _first_error(error: BaseException) -> BaseException:
    while isinstance(error, BaseExceptionGroup):
        error = error.exceptions[0]
    return error


def _explain(error: BaseException) -> str:
    text = str(error)
    if isinstance(error, TimeoutError):
        return "The analysis took too long, so it was stopped. Please try again."
    if isinstance(error, MissingKeyError):
        return text
    if cannot_connect(error):
        return f"{OFFLINE}, then try again. You can also watch the saved run."
    if "RateLimitError" in text:
        return "The free AI service has reached its limit. Try again later, or watch the saved run."
    if "limit of" in text and "AI calls" in text:
        return "The analysis used too many AI calls, so it was stopped. Please try again."
    return "The AI team couldn't finish. Please try again."


async def analyse(
    run_id: str, goal_name: str, goal_pence: int, goal_date: date, db_path: Path = db.DB_PATH,
    on_activity: Callable[[Activity], None] = lambda activity: None, tools: RunTools | None = None,
    max_seconds: float = MAX_SECONDS, max_calls: int = MAX_CALLS,
) -> Outcome:
    tools = tools or RunTools(run_id, db_path)
    budget, outcome, started = CallBudget(max_calls), Outcome(), time.monotonic()
    conn = db.connect(db_path)

    plan_saved = False

    async def specialist(role: str, brief: str) -> None:
        for attempt in (1, 2):
            work = getattr(tools, WORK_LISTS[role])()

            def follow(activity: Activity) -> None:
                nonlocal plan_saved
                on_activity(activity)
                if activity.data.get("error") or activity.data.get("rejected"):
                    outcome.notes.append(f"{role} mistake: {str(activity.data)[:300]}")
                if activity.detail == "save_actions" and activity.data.get("saved"):
                    plan_saved = True
                if activity.kind == "started":
                    on_activity(Activity(role, "tool_finished", WORK_LISTS[role], work))

            try:
                await run_agent(
                    build_agent(role, tools, budget, lambda: on_activity(Activity(role, "waiting"))), first_message(brief, work),
                    on_activity=follow, must_save_with=SAVE_TOOLS[role],
                )
                return
            except AgentError as error:
                outcome.notes.append(f"{role} attempt {attempt}: {str(error)[:200]}")
                if role == "planner" and plan_saved:
                    return  # it failed while improving a plan that already works
                # Saves are safe to repeat, but trying again can't fix a limit.
                if attempt == 2 or cannot_connect(error) or "RateLimitError" in str(error) or budget.used >= budget.limit:
                    raise
                on_activity(Activity(role, "retrying"))

    async def coach(step: str, job, fallback):
        """The Coach only writes text, so a failure here shouldn't stop the run."""
        on_activity(Activity("coach", "started", step))
        try:
            return await job(goal_name, tools, budget)
        except AgentError as error:
            outcome.notes.append(f"coach: {str(error)[:200]}")
            return fallback
        finally:
            on_activity(Activity("coach", "finished", step))

    try:
        db.start_analysis(conn, run_id, goal_name, goal_pence, goal_date)
        try:
            async with asyncio.timeout(max_seconds):
                briefs = await coach("briefs", write_briefs, {r: CoachText(t, False) for r, t in DEFAULT_BRIEFS.items()})
                # An agent with nothing to do is skipped: it would have nothing to save.
                needed = {
                    "categoriser": tools.list_unknown_merchants()["merchants"],
                    "waste_finder": tools.list_waste_candidates()["candidates"],
                }
                async with asyncio.TaskGroup() as team:  # if one fails, the other is stopped too
                    for role, work in needed.items():
                        if work:
                            team.create_task(specialist(role, briefs[role].text))
                await specialist("planner", briefs["planner"].text)
                summary = await coach("summary", write_summary, CoachText(DEFAULT_SUMMARY, False))
            outcome.succeeded, outcome.summary = True, summary.text
            outcome.notes += [f"standard text used: {r}" for r, t in {**briefs, "summary": summary}.items() if not t.from_ai]
        except Exception as error:
            cause = _first_error(error)
            if plan_saved:  # everything the user needs is there, so don't throw it away
                outcome.succeeded, outcome.summary = True, DEFAULT_SUMMARY
            else:
                outcome.problem = _explain(cause)
            outcome.notes.append(f"stopped: {type(cause).__name__}: {str(cause)[:300]}")
        except asyncio.CancelledError:
            outcome.problem = db.INTERRUPTED
            raise
        return outcome
    finally:
        # Also runs if the caller cancels, so a run is never left half finished.
        db.finish_analysis(conn, run_id, outcome.succeeded, outcome.summary, outcome.problem)
        conn.close()
        outcome.seconds, outcome.calls = round(time.monotonic() - started, 1), budget.used
