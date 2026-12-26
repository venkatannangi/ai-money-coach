"""The whole product in the terminal: sample statement in, findings and savings plan out.

python -m checks.full_run          (uses about 13 free AI calls)
"""

import asyncio
import json
import tempfile
import time
from datetime import datetime
from pathlib import Path

from app.agents import limiter_for
from app.analysis import MAX_CALLS, MAX_SECONDS, analyse
from app.settings import MODELS
from app.tools import pounds
from checks.hour7 import rows
from checks.seed import GOAL, KEY, new_run

RESULTS = Path("full-run-results.jsonl")


def grade(path: Path, tools, outcome) -> dict:
    found = rows(path, "SELECT * FROM transactions ORDER BY id")
    right = sum(f["category"] == k["category"] for f, k in zip(found, KEY["transactions"], strict=True))
    findings = {f["candidate_id"] for f in rows(path, "SELECT candidate_id FROM findings")}
    planted = {f"{f['id']}-{f['rows'][0]}" for f in KEY["findings"]}
    actions = tools.get_plan()["actions"]
    simulated = tools.simulate_plan([a["action_id"] for a in actions], "", 0)
    return {
        "finished": outcome.succeeded,
        "categories_right": f"{right}/{len(found)}", "categories_ok": right / len(found) >= 0.9,
        "planted_found": f"{len(planted & findings)}/{len(planted)}", "extra_findings": len(findings - planted),
        "findings_ok": planted <= findings and len(findings - planted) <= 1,
        "actions": len(actions), "plan_ok": 3 <= len(actions) <= 5,
        "total_per_month": simulated.get("total_per_month"), "on_track": simulated.get("on_track") is True,
        "from_findings": sum(a["type"] != "trim_category" for a in rows(path, "SELECT type FROM actions")),
    }


async def main() -> None:
    start = time.monotonic()
    timings: dict[str, list] = {}

    def show(activity):
        now = time.monotonic() - start
        if activity.kind == "started":
            timings.setdefault(activity.agent, []).append([round(now), None])
        if activity.kind == "finished":
            timings[activity.agent][-1][1] = round(now)
        print(f"{now:6.1f}s  {activity.agent.replace('_', ' ').title()}: {activity.kind.replace('_', ' ')} {activity.detail}", flush=True)

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "run.db"
        run_id, tools = new_run(path, started=False)
        outcome = await analyse(run_id, *GOAL, db_path=path, on_activity=show, tools=tools)
        checks = grade(path, tools, outcome)
        findings = rows(path, "SELECT title, certainty, reason FROM findings")
        plan = tools.get_plan()

    print("\nFINDINGS")
    for f in findings:
        print(f"- {f['title']} ({f['certainty']}): {f['reason']}")
    print("\nPLAN")
    for a in plan["actions"]:
        print(f"- {a['action']}: {a['saves_per_month']} a month. {a['reason']}")
    print(f"\nTotal {checks['total_per_month']} a month towards {GOAL[0]}, {pounds(GOAL[1])}. On track: {checks['on_track']}")
    print("Coach:", outcome.summary or outcome.problem)

    models = {}
    for model in dict.fromkeys(MODELS.values()):
        limiter = limiter_for(model)
        models[model.split("/")[-1]] = {"calls": limiter.total_calls, "tokens": limiter.total_tokens, "waited": round(limiter.total_waited)}
    record = {"at": datetime.now().isoformat(timespec="minutes"), "seconds": outcome.seconds, "calls": outcome.calls,
              "limits": [MAX_SECONDS, MAX_CALLS], "models": models, "timings": timings, "notes": outcome.notes} | checks
    print("\nRESULT", json.dumps(record, indent=1))
    with RESULTS.open("a") as out:
        out.write(json.dumps(record | {"plan": plan["actions"], "findings": findings}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
