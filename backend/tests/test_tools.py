import asyncio
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest

from app import db
from app.importer import import_csv
from app.settings import PROJECT_ROOT
from app.tools import AGENT_TOOLS, RunTools, ToolProblem, check_reason, pounds

SAMPLE = PROJECT_ROOT / "sample-data"
KEY = json.loads((SAMPLE / "expected.json").read_text())
TODAY = lambda: date(2027, 1, 5)
GOAL = ("Holiday", 120000, date(2027, 8, 1))


class Run:
    def __init__(self, path, data):
        self.path = path
        self.conn = db.connect(path)
        self.id = db.create_run(self.conn, import_csv(data))
        db.start_analysis(self.conn, self.id, *GOAL)
        self.tools = RunTools(self.id, path, TODAY)

    def rows(self, table):
        return self.conn.execute(f"SELECT * FROM {table} WHERE run_id = ? ORDER BY id", (self.id,)).fetchall()

    def label_everything(self):
        """Do the Categoriser's job using the answer key."""
        first = self.rows("transactions")[0]["id"]
        choices = []
        for m in self.tools.list_unknown_merchants()["merchants"]:
            label = KEY["transactions"][int(m["merchant_id"][1:]) - first]
            choices.append({"merchant_id": m["merchant_id"], "clean_name": label["merchant"], "category": label["category"], "confidence": "high"})
        return self.tools.save_categories(choices)

    def find_everything(self):
        """Do the Waste Finder's job using the answer key."""
        first = self.rows("transactions")[0]["id"] - 1
        ids = [f"{f['id']}-{f['rows'][0] + first}" for f in KEY["findings"]]
        return self.tools.save_findings([{"candidate_id": i, "reason": "Worth a look by the user."} for i in ids])

    def option(self, action, title):
        for f in self.tools.list_findings()["findings"]:
            for o in f["options"]:
                if o["action"] == action and title in f["title"]:
                    return o["option_id"]
        raise AssertionError(action)

    def plan(self, **changes):
        chosen = [
            (self.option("Cancel Ironleaf Gym", "Regular"), 0), (self.option("Cancel Flixora", "Similar"), 0),
            ("trim-eating-out", 25), ("trim-shopping", 25), ("trim-groceries", 10),
        ]
        return [{"option_id": o, "percent": p, "reason": "An easy place to start.", "effort": "easy"} | changes for o, p in chosen]


@pytest.fixture
def run(tmp_path):
    return Run(tmp_path / "t.db", (SAMPLE / "statement.csv").read_bytes())


@pytest.fixture
def ready(run):
    run.label_everything(), run.find_everything()
    return run


# --- Whole flow without AI ---


def test_the_whole_job_matches_the_answer_key(run):
    assert run.label_everything() == {"saved": 12, "rejected": [], "still_unknown": 0}
    assert [(r["merchant"], r["category"]) for r in run.rows("transactions")] == [(t["merchant"], t["category"]) for t in KEY["transactions"]]
    assert run.find_everything() == {"saved": 4, "rejected": []}
    saved = run.tools.save_actions(run.plan())
    assert (saved["saved"], saved["total_per_month"], saved["on_track"]) == (5, "£202.98", True)
    assert [a["monthly_saving_pence"] for a in run.rows("actions")] == [a["saving_per_month_pence"] for a in KEY["example_plan"]["actions"]]
    assert {a["status"] for a in run.rows("actions")} == {"proposed"}


def test_findings_store_the_right_evidence_and_certainty(ready):
    first = ready.rows("transactions")[0]["id"] - 1
    for row, planted in zip(ready.rows("findings"), KEY["findings"], strict=True):
        evidence = [r[0] - first for r in ready.conn.execute("SELECT transaction_id FROM finding_evidence WHERE finding_id = ? ORDER BY 1", (row["id"],))]
        assert (evidence, row["certainty"]) == (sorted(planted["rows"]), planted["certainty"])


def test_the_agents_can_work_in_either_order(run):
    run.find_everything()
    assert run.rows("findings")[0]["title"] == "FLIXORA STREAMING went up in price"
    run.label_everything()
    assert run.rows("findings")[0]["title"] == "Flixora went up in price"
    assert len(run.tools.list_findings()["findings"]) == 4


# --- Every agent gets only its own tools ---


def test_tool_lists_match_the_design_and_none_can_approve(run):
    for role, names in AGENT_TOOLS.items():
        tools = run.tools.for_agent(role)
        assert tuple(t.name for t in tools) == names
        for tool in tools:
            declaration = tool._get_declaration()
            text = json.dumps(declaration.parameters_json_schema or {})
            assert declaration.description and "$ref" not in text
            assert not any(word in text for word in ("run_id", "status", "pence", "approved"))
    assert not any("approve" in name or "delete" in name for names in AGENT_TOOLS.values() for name in names)


def test_tools_work_when_called_by_adk(run):
    async def call(name, args):
        tool = next(t for role in AGENT_TOOLS for t in run.tools.for_agent(role) if t.name == name)
        return await tool.run_async(args=args, tool_context=None)

    assert len(asyncio.run(call("list_unknown_merchants", {}))["merchants"]) == 12
    candidate = run.tools.list_waste_candidates()["candidates"][0]["candidate_id"]
    good = {"findings": [{"candidate_id": candidate, "reason": "The price went up."}]}
    assert asyncio.run(call("save_findings", good)) == {"saved": 1, "rejected": []}
    result = asyncio.run(call("save_findings", {"findings": [{"candidate_id": candidate}]}))
    assert result["saved"] == 0 if "saved" in result else "error" in result


def test_results_are_short(ready):
    ready.tools.save_actions(ready.plan())
    calls = [t for names in AGENT_TOOLS.values() for t in names if t.startswith(("list_", "get_")) and t != "get_transactions"]
    for name in calls:
        assert len(json.dumps(getattr(ready.tools, name)(), ensure_ascii=False)) < 3000, name


# --- Another run's data ---


def test_another_runs_data_is_out_of_reach(ready):
    other = Run(ready.path, (SAMPLE / "statement.csv").read_bytes())
    other.label_everything(), other.find_everything()
    theirs = other.tools.list_waste_candidates()["candidates"][0]["candidate_id"]
    assert ready.tools.save_findings([{"candidate_id": theirs, "reason": "Take this one."}])["saved"] == 0
    assert "aren't in this statement" in ready.tools.get_transactions([other.rows("transactions")[0]["id"]])["error"]
    assert "unknown option" in ready.tools.save_actions(other.plan())["error"]
    merchant = f"m{other.rows('transactions')[11]['id']}"
    assert ready.tools.save_categories([{"merchant_id": merchant, "clean_name": "X", "category": "Other", "confidence": "low"}])["saved"] == 0
    other.tools.save_actions(other.plan())
    assert "Unknown action_id" in ready.tools.simulate_plan([other.rows("actions")[0]["id"]], "", 0)["error"]


# --- Agent-written text ---


@pytest.mark.parametrize(
    "text",
    ["Costs £3 more now", "It went up by 30%", "Save 12.99 a month", "Up three pounds a month", "Ten GBP extra each time", "Saves ３ each month",
     "Costs ½ more than before", "Cut this by ten per cent", "See www.example.com", "<b>Cancel this</b>", "no", "x" * 201, "   "],
)
def test_reasons_with_amounts_or_links_are_rejected(text):
    with pytest.raises(ToolProblem):
        check_reason(text)


def test_possible_findings_cannot_claim_certainty(run):
    duplicate = next(c for c in run.tools.list_waste_candidates()["candidates"] if c["type"] == "duplicate")
    result = run.tools.save_findings([{"candidate_id": duplicate["candidate_id"], "reason": "This is definitely a duplicate."}])
    assert result["saved"] == 0 and "only possible" in result["rejected"][0]["problem"]


# --- Bad requests ---


def test_good_items_are_saved_and_bad_ones_explained(run):
    m = run.tools.list_unknown_merchants()["merchants"]
    good = {"merchant_id": m[0]["merchant_id"], "clean_name": "Gym", "category": "Health and fitness", "confidence": "low"}
    bad = [
        good | {"merchant_id": m[1]["merchant_id"], "category": "Income"},
        good | {"merchant_id": m[2]["merchant_id"], "category": "Investments", "clean_name": "A"},
        good | {"merchant_id": m[3]["merchant_id"], "clean_name": "Tesco"},
        good | {"merchant_id": m[4]["merchant_id"], "clean_name": "http://x"},
        good | {"merchant_id": "m999999", "clean_name": "B"},
        good | {"merchant_id": m[5]["merchant_id"], "clean_name": "C", "status": "approved"},
        good, "nonsense",
    ]
    bad[0]["clean_name"] = "D"
    result = run.tools.save_categories([good, *bad])
    assert result["saved"] == 1 and len(result["rejected"]) == 8 and result["still_unknown"] == 11
    assert run.tools.get_run_overview()["payments_to_check"] == 34


def test_agents_cannot_change_rules_or_the_users_choice(run):
    row = run.rows("transactions")[11]
    with run.conn:
        run.conn.execute("UPDATE transactions SET category = 'Other', category_source = 'user' WHERE id = ?", (row["id"],))
    result = run.tools.save_categories([{"merchant_id": f"m{row['id']}", "clean_name": "X", "category": "Shopping", "confidence": "high"}])
    assert result["saved"] == 0
    assert run.rows("transactions")[11]["category"] == "Other"


@pytest.mark.parametrize("bad", [[], None, "text", [1] * 41])
def test_lists_must_be_sensible(run, bad):
    for name in ("save_categories", "save_findings", "save_actions"):
        assert "error" in getattr(run.tools, name)(bad)


def test_an_invalid_plan_saves_nothing(ready):
    plan = ready.plan()
    price_rise = ready.option("Cancel Flixora", "went up")
    rejected = {
        "at least 3": plan[:2],
        "at most 5": plan + [plan[0] | {"option_id": "trim-transport", "percent": 5}],
        "same payment": plan[1:4] + [plan[0] | {"option_id": price_rise}],
        "only one action": plan[1:4] + [plan[0] | {"option_id": ready.option("Cancel Reelnest", "Similar")}],
        "from 5 to 10": plan[:4] + [plan[4] | {"percent": 50}],
        "percent must be 0": [plan[0] | {"percent": 10}, *plan[1:]],
        "from the findings": [plan[0] | {"option_id": f"trim-{c}", "percent": 10} for c in ("groceries", "shopping", "eating-out")],
        "unknown option": plan[:4] + [plan[4] | {"option_id": "trim-housing"}],
    }
    for message, actions in rejected.items():
        assert message in ready.tools.save_actions(actions)["error"]
    for change in ({"status": "approved"}, {"monthly_saving_pence": 99999}, {"reason": "Saves £50 a month"}, {"effort": "none"}):
        result = ready.tools.save_actions([plan[0] | change, *plan[1:]])
        assert "Nothing was saved" in result["error"] and len(result["rejected"]) == 1
    assert ready.rows("actions") == []


# --- Repeats and timing ---


def test_plan_options_show_every_saving_and_hide_tiny_categories(ready):
    options = ready.tools.get_plan_options()
    trims = {t["option_id"]: t["saves_per_month"] for t in options["trims"]}
    assert trims["trim-eating-out"]["percent 25"] == "£67.50"
    assert list(trims["trim-groceries"]) == ["percent 5", "percent 10"]
    assert "trim-subscriptions" not in trims and "trim-housing" not in trims
    assert options["aim_for_total_per_month"] == "£188.57 to £214.28"
    gym = next(f for f in options["findings"] if "Gym" in f["title"])["options"][0]
    assert (gym["action"], gym["saves_per_month"]) == ("Cancel Ironleaf Gym", "£34.99")


def test_a_plan_that_falls_short_says_by_how_much(ready):
    small = [p | {"percent": 5} if p["percent"] else p for p in ready.plan()]
    assert "Short by £" in ready.tools.save_actions(small)["next_step"]
    assert "next_step" not in ready.tools.save_actions(ready.plan())


def test_repeating_a_save_changes_nothing(ready):
    ready.tools.save_actions(ready.plan())
    before = [[tuple(r) for r in ready.rows(t)] for t in ("transactions", "findings")]
    ready.find_everything()
    ready.tools.save_actions(ready.plan())
    assert [[tuple(r) for r in ready.rows(t)] for t in ("transactions", "findings")] == before
    assert len(ready.rows("actions")) == 5


def test_a_reviewed_plan_or_finished_run_cannot_be_changed(ready):
    ready.tools.save_actions(ready.plan())
    with ready.conn:
        ready.conn.execute("UPDATE actions SET status = 'approved' WHERE id = ?", (ready.rows("actions")[0]["id"],))
    assert "started reviewing" in ready.tools.save_actions(ready.plan())["error"]
    db.finish_analysis(ready.conn, ready.id, succeeded=True)
    assert "isn't being analysed" in ready.find_everything()["error"]
    with pytest.raises(ValueError):
        db.start_analysis(ready.conn, ready.id, *GOAL)


def test_two_agents_can_save_at_the_same_time(run):
    """Both save repeatedly from separate threads, as parallel agents would."""
    unknown = run.tools.list_unknown_merchants()["merchants"]
    first = run.rows("transactions")[0]["id"]
    labels = {m["merchant_id"]: KEY["transactions"][int(m["merchant_id"][1:]) - first] for m in unknown}
    categories = [{"merchant_id": k, "clean_name": v["merchant"], "category": v["category"], "confidence": "high"} for k, v in labels.items()]
    findings = [{"candidate_id": f"{f['id']}-{f['rows'][0] + first - 1}", "reason": "Worth a look."} for f in KEY["findings"]]
    with ThreadPoolExecutor(8) as pool:
        jobs = []
        for _ in range(10):
            jobs.append((pool.submit(run.tools.save_categories, categories), 12))
            jobs.append((pool.submit(run.tools.save_findings, findings), 4))
        for job, expected in jobs:
            assert job.result()["saved"] == expected
    assert [f["title"] for f in run.rows("findings")][0] == "Flixora went up in price"
    assert (len(run.rows("findings")), run.tools.get_run_overview()["payments_to_check"]) == (4, 0)


# --- Helper ---


def test_helper_answers_from_real_figures(ready):
    ready.tools.save_actions(ready.plan())
    assert ready.tools.query_spending("Eating out", "", "")["money_out"] == "£810.00"
    assert ready.tools.query_spending("", "flixora", "2026-12")["money_out"] == "£12.99"
    assert ready.tools.query_spending("", "nowhere", "")["payments"] == 0
    assert "error" in ready.tools.query_spending("Cars", "", "") and "error" in ready.tools.query_spending("", "", "November")
    overview = ready.tools.get_run_overview()
    assert (overview["money_in"], overview["money_out"], overview["payments_to_check"]) == ("£7,275.00", "£6,745.36", 0)


def test_what_if_changes_nothing(ready):
    ready.tools.save_actions(ready.plan())
    ids = [a["action_id"] for a in ready.tools.get_plan()["actions"]]
    before = "\n".join(ready.conn.iterdump())
    assert ready.tools.simulate_plan(ids, "", 0)["total_per_month"] == "£202.98"
    assert ready.tools.simulate_plan(ids[:-1], "", 0)["total_per_month"] == "£172.98"
    assert ready.tools.simulate_plan(ids, "Eating out", 30)["total_per_month"] == "£216.48"
    assert "error" in ready.tools.simulate_plan(ids, "Housing", 10)
    assert "\n".join(ready.conn.iterdump()) == before


def test_only_approved_actions_count(ready):
    ready.tools.save_actions(ready.plan())
    assert ready.tools.get_plan()["approved_plan"]["reached_by_end_of"] == "No forecast yet"
    rows = ready.rows("actions")
    with ready.conn:
        ready.conn.execute("UPDATE actions SET status = 'approved' WHERE id = ?", (rows[0]["id"],))
        ready.conn.execute("UPDATE actions SET status = 'rejected' WHERE id = ?", (rows[1]["id"],))
    plan = ready.tools.get_plan()
    assert (plan["approved_total_per_month"], plan["total_if_all_open_actions_approved"]) == ("£34.99", "£189.99")


def test_reading_tools_cannot_write_even_by_mistake(ready):
    with ready.tools._reading() as snapshot, pytest.raises(sqlite3.OperationalError, match="readonly"):
        snapshot.conn.execute("DELETE FROM transactions")


def test_pounds():
    assert [pounds(p) for p in (0, 5, -1299, 123456)] == ["£0.00", "£0.05", "-£12.99", "£1,234.56"]
