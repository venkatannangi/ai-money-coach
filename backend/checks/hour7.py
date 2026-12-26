"""Hour 7: does each agent do its own job once, on the sample, with a real model?

python -m checks.hour7 [--roles coach categoriser waste_finder planner helper]

Each agent starts from correct earlier work, so one agent's mistake can't hide another's.
"""

import argparse
import asyncio
import json
import sqlite3
import tempfile
import time
from pathlib import Path

from app.agents import SAVE_TOOLS, build_agent, first_message, limiter_for
from app.coach import DEFAULT_BRIEFS, write_briefs, write_summary
from app.figures import amounts_in, unsupported_amounts
from app.runner import run_agent
from app.settings import MODELS
from app.tools import WORK_LISTS
from checks.seed import KEY, new_run

QUESTION = "How much did I spend on eating out in November?"


def rows(path, sql):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(sql)]
    finally:
        conn.close()


async def specialist(role, tools, prompt=None):
    prompt = prompt or first_message(DEFAULT_BRIEFS[role], getattr(tools, WORK_LISTS[role])())
    return await run_agent(build_agent(role, tools), prompt,
                           must_save_with=SAVE_TOOLS.get(role))


async def coach(path):
    _, tools = new_run(path, labelled=True, findings=True, plan=True)
    briefs = await write_briefs("Holiday", tools)
    summary = await write_summary("Holiday", tools)
    detail = {role: b.text for role, b in briefs.items()} | {"summary": summary.text}
    return {"briefs_from_ai": all(b.from_ai for b in briefs.values()), "summary_from_ai": summary.from_ai}, detail


async def categoriser(path):
    _, tools = new_run(path)
    result = await specialist("categoriser", tools)
    found = rows(path, "SELECT * FROM transactions ORDER BY id")
    right = [f["category"] == k["category"] for f, k in zip(found, KEY["transactions"], strict=True)]
    agent = {(f["merchant"], f["category"], f["confidence"], k["merchant"], k["category"])
             for f, k in zip(found, KEY["transactions"]) if f["category_source"] != "rule"}
    return {"all_categorised": all(f["category"] for f in found), "at_least_90_percent": sum(right) / len(right) >= 0.9}, {
        "accuracy": f"{sum(right)}/{len(right)}", "merchants": sorted(map(str, agent)), "result": result}


async def waste_finder(path):
    _, tools = new_run(path)
    result = await specialist("waste_finder", tools)
    found = rows(path, "SELECT candidate_id, title, reason FROM findings")
    ids, planted = {f["candidate_id"] for f in found}, {f"{f['id']}-{f['rows'][0]}" for f in KEY["findings"]}
    return {"all_planted_found": planted <= ids, "at_most_one_extra": len(ids - planted) <= 1}, {
        "findings": found, "result": result}


async def planner(path):
    _, tools = new_run(path, labelled=True, findings=True)
    result = await specialist("planner", tools)
    plan = tools.get_plan()
    on_track = tools.simulate_plan([a["action_id"] for a in plan["actions"]], "", 0)
    return {"three_to_five_actions": 3 <= len(plan["actions"]) <= 5, "on_track": on_track.get("on_track") is True}, {
        "actions": rows(path, "SELECT type, parameters, effort, monthly_saving_pence, reason FROM actions"),
        "total": plan["total_if_all_open_actions_approved"], "result": result}


async def helper(path):
    _, tools = new_run(path, labelled=True, findings=True, plan=True)
    result = await specialist("helper", tools, f"Screen: Dashboard\nQuestion: {QUESTION}")
    found = rows(path, "SELECT -SUM(amount_pence) AS p FROM transactions WHERE category = 'Eating out' AND date LIKE '2026-11%'")
    return {"right_answer": amounts_in(result.reply) == {found[0]["p"]},
            "figures_from_tools": not unsupported_amounts(result.reply, result.tool_results)}, {"result": result}


JOBS = {f.__name__: f for f in (coach, categoriser, waste_finder, planner, helper)}


async def check(role, folder):
    start = time.monotonic()
    try:
        checks, detail = await JOBS[role](Path(folder) / f"{role}.db")
    except Exception as error:  # report every failure rather than hiding it
        checks, detail = {"ran": False}, {"error": f"{type(error).__name__}: {str(error)[:600]}"}
        if getattr(error, "result", None):
            detail["result"] = error.result
    if result := detail.pop("result", None):
        checks["skill_loaded"] = any(a.kind == "skill_loaded" for a in result.activity)
        detail["steps"] = [a.detail for a in result.activity if a.kind in ("skill_loaded", "tool_called")]
        detail["reply"] = result.reply
        if "ran" in checks:
            detail["everything"] = [str(r)[:700] for r in result.tool_results]
        detail["tool_problems"] = [r for r in result.tool_results if r.get("error") or r.get("rejected")]
    print(f"\n=== {role}: {'PASS' if all(checks.values()) else 'FAIL'} in {time.monotonic() - start:.0f}s")
    print(json.dumps(checks | detail, indent=1, ensure_ascii=False), flush=True)


async def main(roles):
    with tempfile.TemporaryDirectory() as folder:
        await asyncio.gather(*(check(role, folder) for role in roles))
    print("\nCalls, tokens and seconds waited:", {m.split("/")[-1]: (limiter_for(m).total_calls, limiter_for(m).total_tokens, round(limiter_for(m).total_waited)) for m in dict.fromkeys(MODELS.values())})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--roles", nargs="+", choices=JOBS, default=list(JOBS))
    asyncio.run(main(parser.parse_args().roles))
