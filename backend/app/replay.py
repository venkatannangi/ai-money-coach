"""Plays back a real AI run that was saved earlier. It needs no internet connection and no AI.

The saved file holds only what the agents decided. Python works out every amount again.
Make a new one with: ../.venv/bin/python -m checks.record_replay <database> <run id>
"""

import asyncio
import json
import sqlite3
from datetime import date
from pathlib import Path

from app import db
from app.brand import COACH_NAME
from app.settings import PROJECT_ROOT

REPLAY = PROJECT_ROOT / "sample-data" / "replay.json"
SHORTEST, LONGEST = 0.4, 2.5  # seconds between steps: slow enough to read, without the long waits
PROBLEM = "The saved run couldn't be played. Please try again."


def load() -> dict:
    return json.loads(REPLAY.read_text().replace("{coach}", COACH_NAME))  # so a new name needs no new recording


def begin(conn: sqlite3.Connection, run_id: str, saved: dict) -> None:
    goal = saved["goal"]
    db.start_analysis(conn, run_id, goal["name"], goal["pence"], date.fromisoformat(goal["date"]), saved["recorded_on"])


def _save(conn: sqlite3.Connection, run_id: str, what: str, saved: dict) -> None:
    """The file counts payments and findings from 1, so turn those into this run's IDs."""
    payments = [row["id"] for row in db.get_transactions(conn, run_id)]
    with conn:
        if what == "categories":
            conn.executemany(
                "UPDATE transactions SET merchant = ?, category = ?, category_source = 'agent', confidence = ? WHERE id = ?",
                [(c["merchant"], c["category"], c["confidence"], payments[c["row"] - 1]) for c in saved["categories"]],
            )
        elif what == "findings":
            for f in saved["findings"]:
                finding = conn.execute(
                    "INSERT INTO findings (run_id, candidate_id, type, title, reason, certainty, monthly_pence, one_off_pence)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (run_id, f"{f['type']}-{payments[f['row'] - 1]}", f["type"], f["title"], f["reason"], f["certainty"],
                     f["monthly_pence"], f["one_off_pence"]),
                ).lastrowid
                conn.executemany("INSERT INTO finding_evidence VALUES (?, ?)", [(finding, payments[r - 1]) for r in f["evidence"]])
        elif what == "actions":
            findings = [r["id"] for r in conn.execute("SELECT id FROM findings WHERE run_id = ? ORDER BY id", (run_id,))]
            for a in saved["actions"]:
                parameters = dict(a["parameters"])
                if "payment" in parameters:
                    parameters["payment"] = payments[parameters["payment"] - 1]
                conn.execute(
                    "INSERT INTO actions (run_id, finding_id, type, parameters, reason, effort, monthly_saving_pence)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (run_id, a["finding"] and findings[a["finding"] - 1], a["type"], json.dumps(parameters), a["reason"],
                     a["effort"], a["monthly_saving_pence"]),
                )


async def play(conn: sqlite3.Connection, run_id: str, saved: dict, speed: float = 1.0) -> None:
    done, problem, before = False, PROBLEM, 0.0
    try:
        for event in saved["events"]:
            await asyncio.sleep(min(max(event["at"] - before, SHORTEST), LONGEST) / speed)
            before = event["at"]
            if event.get("saves"):
                _save(conn, run_id, event["saves"], saved)
            db.save_event(conn, run_id, event["agent"], event["kind"], event["message"])
        done, problem = True, ""
    except asyncio.CancelledError:
        problem = db.INTERRUPTED
        raise
    finally:
        db.finish_analysis(conn, run_id, done, saved["summary"] if done else "", problem)
