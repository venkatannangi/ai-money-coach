"""Answers questions, and checks every amount in an answer before it is shown."""

import asyncio
import json
from datetime import datetime, timezone

from app import db
from app.agents import build_agent, helper_model
from app.brand import COACH_NAME
from app.figures import all_figures, figures_used, unsupported_amounts
from app.redaction import remove_numbers
from app.runner import OFFLINE, AgentError, cannot_connect, run_agent
from app.settings import MissingKeyError
from app.tools import RunTools

MAX_SECONDS = 90
UNCHECKED = "I couldn't check that answer against your data, so here are the figures I found."

# Each search counts the payments it couldn't place. Several counts together would only confuse.
SEVERAL_WARNINGS = "Some payments have no category yet, so this may be incomplete."


class HelperUnavailable(RuntimeError):
    """A message that is safe to show the user."""


async def ask_helper(tools: RunTools, question: str, screen: str, input_type: str) -> dict:
    question = remove_numbers(question)
    conn = db.connect(tools._db_path)
    try:
        recent = conn.execute(
            "SELECT role, text FROM chat_messages WHERE run_id = ? ORDER BY id DESC LIMIT 4", (tools._run_id,)
        ).fetchall()
        history = "".join(f"{m['role']}: {m['text']}\n" for m in reversed(recent))
        prompt = (f"Earlier messages:\n{history}\n" if history else "") + (
            f"Statement months: {', '.join(tools.months_covered())}\nScreen: {screen}\nQuestion: {question}"
        )
        try:
            async with asyncio.timeout(MAX_SECONDS):
                result = await run_agent(build_agent("helper", tools, model=helper_model()), prompt, max_calls=6)
                if unsupported_amounts(result.reply, result.tool_results):
                    result = await run_agent(
                        build_agent("helper", tools, model=helper_model()),
                        prompt + "\n\nYour last answer had an amount that no tool gave you. Use the tools, and copy amounts exactly.",
                        max_calls=6,
                    )
        except MissingKeyError as error:
            raise HelperUnavailable(str(error)) from error
        except (AgentError, TimeoutError) as error:
            if cannot_connect(error):
                raise HelperUnavailable(f"{OFFLINE}, then ask again.") from error
            limited = "RateLimitError" in str(error)
            raise HelperUnavailable(
                "The free AI service has reached its limit. Please try again in a few minutes."
                if limited else f"{COACH_NAME} couldn't answer just now. Please try again."
            ) from error
        text, figures = result.reply, figures_used(result.reply, result.tool_results)
        if unsupported_amounts(text, result.tool_results):
            text, figures = UNCHECKED, all_figures(result.tool_results)
        warnings = {r["warning"] for r in result.tool_results if r.get("warning")}
        warning = warnings.pop() if len(warnings) == 1 else SEVERAL_WARNINGS if warnings else ""
        if warning and warning not in text:
            text = f"{text} {warning}"
        now = datetime.now(timezone.utc).isoformat()
        with conn:
            conn.executemany(
                "INSERT INTO chat_messages (run_id, role, text, figures, input_type, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (tools._run_id, "user", question, "[]", input_type, now),
                    (tools._run_id, "helper", text, json.dumps(figures), input_type, now),
                ],
            )
        return {"text": text, "figures": figures}
    finally:
        conn.close()
