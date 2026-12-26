"""Saves a finished run of the sample data as sample-data/replay.json.

python -m checks.record_replay <database> <run id>
"""

import json
import sys
from datetime import datetime
from pathlib import Path

from app import db
from app.api import SAMPLE
from app.brand import COACH_NAME
from app.importer import import_csv
from app.money import price_plan
from app.replay import REPLAY
from app.tools import RunTools

SAVES = {"Categoriser categorised": "categories", "Waste Finder reported": "findings", "Planner proposed": "actions"}


def record(path: Path, run_id: str) -> dict:
    with RunTools(run_id, path)._reading() as s:
        original = import_csv(SAMPLE.read_bytes())
        if s.run["status"] != "ready" or [r["description_redacted"] for r in s.rows] != [t.description for t in original]:
            raise SystemExit("Choose a finished run of the sample data.")
        row = {r["id"]: i for i, r in enumerate(s.rows, 1)}
        finding = {r["id"]: i for i, (r, _) in enumerate(s.findings, 1)}
        evidence = s.conn.execute(
            "SELECT e.* FROM finding_evidence e JOIN findings f ON f.id = e.finding_id WHERE f.run_id = ?", (run_id,)
        ).fetchall()
        events = db.events_after(s.conn, run_id, 0)
        start = datetime.fromisoformat(events[0]["created_at"])
        # Price the plan as the agents proposed it, before any choices were made on screen.
        prices = price_plan([s.action_from_row(a) for a in s.saved_actions], s.entries).monthly_pence
        return {
            "about": "A real AI run of the fictional sample data. Rows and findings are counted from 1.",
            "recorded_on": s.run["created_at"][:10],
            "goal": {"name": s.run["goal_name"], "pence": s.run["goal_pence"], "date": s.run["goal_date"]},
            "summary": s.run["summary"],
            "categories": [
                {"row": row[r["id"]], "merchant": r["merchant"], "category": r["category"], "confidence": r["confidence"]}
                for r in s.rows if r["category_source"] == "agent"
            ],
            "findings": [
                {
                    "type": f["type"], "row": row[int(f["candidate_id"].rsplit("-", 1)[1])],
                    **{k: f[k] for k in ("title", "reason", "certainty", "monthly_pence", "one_off_pence")},
                    "evidence": [row[e["transaction_id"]] for e in evidence if e["finding_id"] == f["id"]],
                }
                for f, _ in s.findings
            ],
            "actions": [
                {
                    "type": a["type"], "finding": a["finding_id"] and finding[a["finding_id"]],
                    "parameters": {k: row[v] if k == "payment" else v for k, v in json.loads(a["parameters"]).items()},
                    "reason": a["reason"], "effort": a["effort"], "monthly_saving_pence": price,
                }
                for a, price in zip(s.saved_actions, prices, strict=True)
            ],
            "events": [
                {
                    "at": round((datetime.fromisoformat(e["created_at"]) - start).total_seconds(), 1),
                    "agent": e["agent"], "kind": e["kind"], "message": e["message"].replace(COACH_NAME, "{coach}"),
                }
                | next(({"saves": what} for start_, what in SAVES.items() if e["message"].startswith(start_)), {})
                for e in events
            ],
        }


if __name__ == "__main__":
    REPLAY.write_text(json.dumps(record(Path(sys.argv[1]), sys.argv[2]), indent=1, ensure_ascii=False) + "\n")
    print("Saved", REPLAY)
