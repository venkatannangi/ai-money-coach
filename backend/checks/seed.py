"""Prepares the sample, using the answer key to stand in for agents that aren't being tested."""

import json
from datetime import date
from pathlib import Path

from app import db
from app.importer import import_csv
from app.settings import PROJECT_ROOT
from app.tools import RunTools

SAMPLE = PROJECT_ROOT / "sample-data"
KEY = json.loads((SAMPLE / "expected.json").read_text())

GOAL = (KEY["goal"]["name"], KEY["goal"]["target_pence"], date.fromisoformat(KEY["goal"]["goal_month"] + "-01"))


def new_run(
    path: Path, labelled: bool = False, findings: bool = False, plan: bool = False, started: bool = True
) -> tuple[str, RunTools]:
    conn = db.connect(path)
    run_id = db.create_run(conn, import_csv((SAMPLE / "statement.csv").read_bytes()), is_sample=True)
    if started:
        db.start_analysis(conn, run_id, *GOAL)
    conn.close()
    tools = RunTools(run_id, path, today=lambda: date(2027, 1, 5))
    if labelled:
        labels = {f"m{t['row']}": t for t in KEY["transactions"]}  # a new database numbers rows from 1
        assert not tools.save_categories([
            {"merchant_id": m["merchant_id"], "clean_name": labels[m["merchant_id"]]["merchant"],
             "category": labels[m["merchant_id"]]["category"], "confidence": "high"}
            for m in tools.list_unknown_merchants()["merchants"]
        ])["rejected"]
    if findings:
        assert not tools.save_findings([
            {"candidate_id": f"{f['id']}-{f['rows'][0]}", "reason": "This is worth checking."} for f in KEY["findings"]
        ])["rejected"]
    if plan:
        options = {(f["title"].split()[0], o["action"]): o["option_id"] for f in tools.list_findings()["findings"] for o in f["options"]}
        chosen = [(options["Regular", "Cancel Ironleaf Gym"], 0), (options["Similar", "Cancel Flixora"], 0),
                  ("trim-eating-out", 25), ("trim-shopping", 25), ("trim-groceries", 10)]
        assert "error" not in tools.save_actions(
            [{"option_id": o, "percent": p, "reason": "A gentle place to start.", "effort": "easy"} for o, p in chosen]
        )
    return run_id, tools
