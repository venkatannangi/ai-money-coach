"""What the screens show, and the only place an action can be approved."""

import json
from datetime import date

from app import db
from app.money import MAX_TRIM, MIN_TRIM, PlanProblem, overview, price_plan
from app.tools import RunTools, _describe, _Snapshot


class NotFound(LookupError):
    pass


class NotAllowed(RuntimeError):
    """The request is valid, but not at this point in the run."""


def _needs_review(row) -> bool:
    return row["category"] is None or row["confidence"] == "low"


def _plan(s: _Snapshot) -> dict:
    rows = [(row, s.action_from_row(row)) for row in s.saved_actions]
    kept = [(row, action) for row, action in rows if row["status"] != "rejected"]
    proposed = price_plan([a for _, a in kept], s.entries)
    approved = price_plan([a for row, a in kept if row["status"] == "approved"], s.entries)
    savings = {row["id"]: pence for (row, _), pence in zip(kept, proposed.monthly_pence)}
    result, problem = None, ""
    if s.run["goal_pence"]:
        try:
            result = vars(s._forecast(approved.total_monthly_pence))
        except PlanProblem as error:
            problem = str(error)
    return {
        "actions": [
            {
                "id": row["id"], "type": row["type"], "title": _describe(action), "reason": row["reason"],
                "effort": row["effort"], "status": row["status"], "finding_id": row["finding_id"],
                "monthly_pence": savings.get(row["id"], row["monthly_saving_pence"]),
                "percent": getattr(action, "percent", None), "new_pence": getattr(action, "new_pence", None),
                "current_pence": action.recurring.monthly_pence if hasattr(action, "recurring") else None,
            }
            for row, action in rows
        ],
        "approved_monthly_pence": approved.total_monthly_pence,
        "approved_one_off_pence": approved.total_one_off_pence,
        "proposed_monthly_pence": proposed.total_monthly_pence,
        "forecast": result,
        "forecast_problem": problem,
    }


def run_view(tools: RunTools) -> dict:
    """Everything a screen needs. Amounts are whole pence."""
    with tools._reading() as s:
        totals = overview(s.entries)
        recurring = [r for r in s.recurring.values() if r.active]
        messages = s.conn.execute("SELECT * FROM chat_messages WHERE run_id = ? ORDER BY id", (s.run_id,)).fetchall()
        return {
            "id": s.run["id"], "status": s.run["status"], "is_sample": bool(s.run["is_sample"]),
            "summary": s.run["summary"], "problem": s.run["problem"], "recorded_on": s.run["recorded_on"],
            "goal": s.run["goal_pence"] and {
                "name": s.run["goal_name"], "pence": s.run["goal_pence"], "date": s.run["goal_date"],
            },
            "overview": {
                "from": min(e.date for e in s.entries).isoformat(), "to": max(e.date for e in s.entries).isoformat(),
                "months": totals.months, "money_in_pence": totals.money_in_pence, "money_out_pence": totals.money_out_pence,
                "recurring_pence": sum(r.monthly_pence for r in recurring),
                "by_category": [
                    {"category": c, "pence": p, "monthly_pence": p // totals.months}
                    for c, p in sorted(totals.by_category.items(), key=lambda item: -item[1])
                ],
                "by_month": [{"month": m, "in_pence": i, "out_pence": o} for m, (i, o) in totals.by_month.items()],
                "needs_review": sum(map(_needs_review, s.rows)),
            },
            "recurring": [
                {"merchant": r.merchant, "monthly_pence": r.monthly_pence, "essential": r.essential} for r in recurring
            ],
            "transactions": [
                {
                    "id": r["id"], "date": r["date"], "description": r["description_redacted"], "merchant": r["merchant"],
                    "amount_pence": r["amount_pence"], "category": r["category"], "needs_review": _needs_review(r),
                }
                for r in s.rows
            ],
            "findings": [
                {
                    "id": row["id"], "type": row["type"], "title": row["title"], "reason": row["reason"],
                    "certainty": row["certainty"], "monthly_pence": c.monthly_pence, "one_off_pence": c.one_off_pence,
                    "old_pence": c.old_pence, "new_pence": c.new_pence, "transaction_ids": list(c.ids),
                }
                for row, c in s.findings
            ],
            "plan": _plan(s),
            "messages": [
                {"role": m["role"], "text": m["text"], "figures": json.loads(m["figures"]), "input_type": m["input_type"]}
                for m in messages
            ],
        }


def review_action(
    tools: RunTools, action_id: int, status: str | None = None, new_pence: int | None = None, percent: int | None = None
) -> None:
    """Approve, reject or edit one action. Only the API calls this; no agent can."""
    conn = db.connect(tools._db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        s = _Snapshot(conn, tools._run_id, tools._today())
        row = next((a for a in s.saved_actions if a["id"] == action_id), None)
        if row is None:
            raise NotFound("This action doesn't exist.")
        if s.run["status"] != "ready":
            raise NotAllowed("Wait for the analysis to finish before reviewing the plan.")
        kind, parameters = row["type"], json.loads(row["parameters"])
        if new_pence is not None:
            if kind not in ("cancel", "reduce"):
                raise PlanProblem("Only a regular payment has a new cost to edit.")
            # Paying less instead of cancelling is a reduction, and paying nothing is a cancellation.
            kind = "reduce" if new_pence else "cancel"
            parameters = {"payment": parameters["payment"]} | ({"new_pence": new_pence} if new_pence else {})
        if percent is not None:
            if row["type"] != "trim_category":
                raise PlanProblem("Only a spending cut has a percentage to edit.")
            if not MIN_TRIM <= percent <= MAX_TRIM:
                raise PlanProblem(f"The percentage must be from {MIN_TRIM} to {MAX_TRIM}.")
            parameters["percent"] = percent
        conn.execute(
            "UPDATE actions SET type = ?, status = ?, parameters = ? WHERE id = ?",
            (kind, status or row["status"], json.dumps(parameters), action_id),
        )
        # Trims depend on the other actions, so work out every kept saving again.
        fresh = _Snapshot(conn, tools._run_id, tools._today())
        kept = [a for a in fresh.saved_actions if a["status"] != "rejected"]
        prices = price_plan([fresh.action_from_row(a) for a in kept], fresh.entries).monthly_pence
        conn.executemany(
            "UPDATE actions SET monthly_saving_pence = ? WHERE id = ?", [(p, a["id"]) for p, a in zip(prices, kept)]
        )
        conn.commit()
    finally:
        conn.close()
