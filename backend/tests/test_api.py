"""The API, offline: scripted models stand in for Groq."""

import json
import time
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import agents
from app.api import create_app
from app.brand import COACH_NAME
from app.events import describe
from app.runner import Activity
from checks.hour7 import rows
from checks.seed import KEY, new_run
from tests.test_analysis import SUMMARY, RoleModel, team  # noqa: F401  (team is a fixture)

GOAL = {"name": "Holiday", "pence": 120000, "date": "2027-08-01"}
TODAY = lambda: date(2027, 1, 5)


def client_for(path):
    return TestClient(create_app(path, TODAY), base_url="http://localhost")


@pytest.fixture
def client(tmp_path):
    with client_for(tmp_path / "api.db") as client:
        yield client


@pytest.fixture
def live(team, monkeypatch):  # noqa: F811
    """An imported run whose five agents are scripted."""
    monkeypatch.setattr(agents, "model_for", lambda role, name=None: RoleModel(
        model=role, role=role, steps=team.steps[role], log=team.log, pause=team.pause))
    team.steps["helper"] = []
    with client_for(team.path) as client:
        team.client, team.url = client, f"/api/runs/{team.tools._run_id}"
        yield team


def read_events(response):
    found = []
    for block in response.text.split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line and not line.startswith(":"))
        if "data" in fields:
            found.append((int(fields.get("id", 0)), fields.get("event", "message"), json.loads(fields["data"])))
    return found


def finish(live):
    assert live.client.post(f"{live.url}/analyse", json=GOAL).status_code == 202
    return read_events(live.client.get(f"{live.url}/events"))


# --- A full run through the API alone ---


def test_a_run_can_be_started_followed_and_read(live):
    events = finish(live)
    assert [e[0] for e in events[:-1]] == list(range(1, len(events)))
    assert events[-1][1:] == ("end", {"status": "ready", "problem": ""})
    messages = [e[2]["message"] for e in events[:-1]]
    for expected in (f"{COACH_NAME} handed out the tasks", "Planner took over with the team's results", f"{COACH_NAME} finished your summary", "Categoriser categorised 12 merchants", "Waste Finder reported 4 findings", "Planner proposed 4 actions"):
        assert expected in messages
    run = live.client.get(live.url).json()
    assert (run["status"], run["summary"], len(run["findings"]), len(run["plan"]["actions"])) == ("ready", SUMMARY, 4, 4)
    assert run["plan"]["approved_monthly_pence"] == 0 and run["plan"]["forecast"]["months_needed"] is None


def test_a_dropped_connection_resumes_without_gaps_or_repeats(live):
    everything = finish(live)
    resumed = read_events(live.client.get(f"{live.url}/events", headers={"Last-Event-ID": "3"}))
    assert resumed == everything[3:]
    assert len(read_events(live.client.get(f"{live.url}/events", headers={"Last-Event-ID": "9999"}))) == 1


def test_events_arrive_while_the_team_is_working(live):
    live.pause = 0.3
    live.client.post(f"{live.url}/analyse", json=GOAL)
    time.sleep(0.4)
    assert rows(live.path, "SELECT count(*) AS n FROM run_events")[0]["n"] >= 1
    assert live.client.get(live.url).json()["status"] == "analysing"


def test_a_failed_run_explains_itself_and_can_be_tried_again(live):
    good = live.steps["planner"][:]
    live.steps["planner"][:] = [RuntimeError("secret"), RuntimeError("secret")]
    events = finish(live)
    assert events[-1][2] == {"status": "failed", "problem": "The AI team couldn't finish. Please try again."}
    assert "Planner had a problem and is trying again" in [e[2].get("message") for e in events]
    assert "secret" not in json.dumps(events) + live.client.get(live.url).text
    live.steps["planner"][:], live.steps["coach"][:] = good, ["none", SUMMARY]
    live.steps["waste_finder"][:] = [live.make["findings"]]
    again = finish(live)
    assert again[-1][2]["status"] == "ready" and again[0][0] == 1
    # The panel must not mix in steps from the failed attempt.
    assert "Planner had a problem and is trying again" not in [e[2].get("message") for e in again]


def test_closing_the_app_during_an_analysis_says_so(live):
    live.pause = 5
    live.client.post(f"{live.url}/analyse", json=GOAL)
    time.sleep(0.2)
    live.client.__exit__(None, None, None)  # shuts the server down
    assert rows(live.path, "SELECT status, problem FROM runs")[0] == {
        "status": "failed", "problem": "The app was closed during the analysis. Please try again."}
    live.client.__enter__()


def test_only_one_analysis_at_a_time(live):
    live.pause = 0.3
    other = live.client.post("/api/runs?sample=true").json()["id"]
    assert live.client.post(f"{live.url}/analyse", json=GOAL).status_code == 202
    assert live.client.post(f"{live.url}/analyse", json=GOAL).status_code == 409
    assert live.client.post(f"/api/runs/{other}/analyse", json=GOAL).status_code == 409


def test_deleting_a_working_run_stops_it_and_removes_everything(live):
    live.pause = 0.5
    live.client.post(f"{live.url}/analyse", json=GOAL)
    time.sleep(0.2)
    assert live.client.delete(live.url).status_code == 204
    calls = len(live.log)
    time.sleep(0.8)
    assert len(live.log) == calls
    assert live.client.get(live.url).status_code == 404
    for table in ("transactions", "run_events", "findings", "actions"):
        assert rows(live.path, f"SELECT count(*) AS n FROM {table}")[0]["n"] == 0


def test_a_run_interrupted_by_a_crash_can_be_tried_again(tmp_path):
    run_id, _ = new_run(tmp_path / "t.db")  # left in the analysing state
    with client_for(tmp_path / "t.db") as client:
        run = client.get(f"/api/runs/{run_id}").json()
        assert run["status"] == "failed" and "closed during" in run["problem"]


# --- Import and dashboard ---


def test_sample_dashboard_matches_the_answer_key(client):
    created = client.post("/api/runs?sample=true")
    run = client.get(f"/api/runs/{created.json()['id']}").json()
    assert created.status_code == 201 and run["is_sample"] and run["status"] == "imported" and run["goal"] is None
    totals = KEY["totals"]
    assert (run["overview"]["money_in_pence"], run["overview"]["money_out_pence"]) == (totals["income_pence"], totals["spending_pence"])
    assert run["overview"]["recurring_pence"] == sum(i["amounts_pence"][-1] for i in KEY["recurring"])
    assert run["overview"]["needs_review"] == 34 and len(run["transactions"]) == 129


def test_uploads(client):
    good = client.post("/api/runs", content=b"Date,Description,Amount\n01/10/2026,TESCO,-1.00\n")
    assert good.status_code == 201 and not client.get(f"/api/runs/{good.json()['id']}").json()["is_sample"]
    for data, message in ((b"", "empty"), (b"a,b\n1,2\n", "find the columns"), (b"x" * (3 * 1024 * 1024), "larger than 2 MB")):
        bad = client.post("/api/runs", content=data)
        assert bad.status_code == 422 and message in bad.json()["detail"]


@pytest.mark.parametrize(
    "change", [{"pence": 0}, {"pence": 12.5}, {"pence": -5}, {"name": "  "}, {"name": "x" * 61}, {"date": "August"}, {"date": "2026-12-01"}, {"extra": 1}],
)
def test_bad_goals_are_refused(client, change):
    run = client.post("/api/runs?sample=true").json()["id"]
    response = client.post(f"/api/runs/{run}/analyse", json=GOAL | change)
    assert response.status_code == 422 and isinstance(response.json()["detail"], str)


# --- Reviewing the plan ---


def test_only_approved_actions_count(live):
    finish(live)
    actions = {a["title"]: a["id"] for a in live.client.get(live.url).json()["plan"]["actions"]}

    def change(title, **body):
        return live.client.patch(f"{live.url}/actions/{actions[title]}", json=body)

    assert change("Cancel Ironleaf Gym", status="approved").json()["approved_monthly_pence"] == 3499
    plan = change("Spend 30% less on Eating out", status="approved").json()
    assert plan["approved_monthly_pence"] == 3499 + 8100 and plan["forecast"]["on_track"] is False
    assert change("Spend 30% less on Eating out", percent=10).json()["approved_monthly_pence"] == 3499 + 2700
    assert change("Cancel Ironleaf Gym", status="rejected").json()["approved_monthly_pence"] == 2700
    assert change("Spend 30% less on Shopping", percent=31).status_code == 422
    assert change("Cancel Ironleaf Gym", percent=10).status_code == 422
    assert change("Cancel Ironleaf Gym", status="done").status_code == 422
    assert live.client.patch(f"{live.url}/actions/9999", json={"status": "approved"}).status_code == 404


def test_a_payment_can_be_reduced_instead_of_cancelled(live):
    finish(live)
    gym = next(a for a in live.client.get(live.url).json()["plan"]["actions"] if a["title"] == "Cancel Ironleaf Gym")

    def change(**body):
        response = live.client.patch(f"{live.url}/actions/{gym['id']}", json=body)
        plan = response.json()
        return response.status_code, plan, next((a for a in plan.get("actions", []) if a["id"] == gym["id"]), None)

    _, plan, action = change(status="approved", new_pence=2000)
    assert (action["type"], action["title"], action["new_pence"]) == ("reduce", "Reduce Ironleaf Gym", 2000)
    assert plan["approved_monthly_pence"] == 1499
    assert change(new_pence=3499)[0] == 422  # must be lower than now
    assert live.client.get(live.url).json()["plan"]["approved_monthly_pence"] == 1499  # and nothing changed
    _, plan, action = change(new_pence=0)
    assert (action["type"], action["status"], plan["approved_monthly_pence"]) == ("cancel", "approved", 3499)


def test_the_plan_cannot_be_reviewed_before_it_is_ready(tmp_path):
    with client_for(tmp_path / "t.db") as client:
        run_id, tools = new_run(tmp_path / "t.db", labelled=True, findings=True, plan=True)
        action = tools.get_plan()["actions"][0]["action_id"]
        assert client.patch(f"/api/runs/{run_id}/actions/{action}", json={"status": "approved"}).status_code == 409


def test_an_action_from_another_run_cannot_be_changed(live):
    finish(live)
    action = live.client.get(live.url).json()["plan"]["actions"][0]["id"]
    other = live.client.post("/api/runs?sample=true").json()["id"]
    assert live.client.patch(f"/api/runs/{other}/actions/{action}", json={"status": "approved"}).status_code == 404


# --- Helper ---

WARNING = " 34 payments have no category yet, so this may be incomplete."  # nothing is sorted in these tests
ASK = ("query_spending", {"category": "Groceries", "merchant": "", "month": ""})


def test_a_correct_answer_shows_its_figures_and_is_remembered(live):
    live.steps["helper"][:] = [ASK, "You spent £900.00 on groceries."]
    answer = live.client.post(f"{live.url}/messages", json={"text": "Groceries? My account is 12345678"}).json()
    assert answer == {"text": "You spent £900.00 on groceries." + WARNING, "figures": [{"label": "Money out", "pence": 90000}]}
    saved = live.client.get(live.url).json()["messages"]
    assert [m["role"] for m in saved] == ["user", "helper"] and "12345678" not in json.dumps(saved)


def test_an_answer_from_unsorted_payments_says_so(client, monkeypatch):
    steps = [("query_spending", {"category": "Eating out", "merchant": "", "month": "2026-11"}), "You spent £130.85."]
    monkeypatch.setattr(agents, "model_for", lambda role, name=None: RoleModel(model=role, role=role, steps=steps, log=[]))
    run = client.post("/api/runs?sample=true").json()["id"]
    answer = client.post(f"/api/runs/{run}/messages", json={"text": "Eating out in November?"}).json()
    assert answer["text"].startswith("You spent £130.85. ") and "no category yet, so this may be incomplete" in answer["text"]


def test_a_gym_with_no_category_yet_can_be_found_by_name(client, monkeypatch):
    seen = []

    def step(request):
        seen.append(str(request.contents))
        return "You spend £34.99 a month on Ironleaf Gym."

    month = lambda m: ("query_spending", {"category": "Health and fitness", "merchant": "", "month": m})
    steps = [month("2026-10"), month("2026-11"), ("query_spending", {"category": "", "merchant": "gym", "month": ""}), step]
    monkeypatch.setattr(agents, "model_for", lambda role, name=None: RoleModel(model=role, role=role, steps=steps, log=[]))
    run = client.post("/api/runs?sample=true").json()["id"]
    reply = client.post(f"/api/runs/{run}/messages", json={"text": "How much is my gym each month?"}).json()
    assert "no_category_yet" in seen[0] and "IRONLEAF GYM" in seen[0]
    # Two searches with different counts give one warning, not two.
    assert reply["text"] == "You spend £34.99 a month on Ironleaf Gym. Some payments have no category yet, so this may be incomplete."
    assert 3499 in [figure["pence"] for figure in reply["figures"]]


def test_the_helper_is_told_which_months_the_statement_covers(live):
    seen = []

    def step(request):
        seen.append(str(request.contents))
        return "I can help with that."

    live.steps["helper"][:] = [step]
    live.client.post(f"{live.url}/messages", json={"text": "What about December?"})
    assert "2026-10, 2026-11, 2026-12" in seen[0]


def test_an_invented_amount_is_corrected_once(live):
    live.steps["helper"][:] = [ASK, "About £950.", ASK, "You spent £900.00."]
    assert live.client.post(f"{live.url}/messages", json={"text": "Groceries?"}).json()["text"] == "You spent £900.00." + WARNING


def test_an_answer_that_stays_wrong_is_never_shown(live):
    live.steps["helper"][:] = [ASK, "About £950.", ASK, "Around £955."]
    answer = live.client.post(f"{live.url}/messages", json={"text": "Groceries?"}).json()
    assert "couldn't check" in answer["text"] and {"label": "Money out", "pence": 90000} in answer["figures"]


def test_helper_problems_are_explained(live):
    live.steps["helper"][:] = [RuntimeError("litellm.RateLimitError: org detail")]
    response = live.client.post(f"{live.url}/messages", json={"text": "Hello?"})
    assert response.status_code == 503 and "reached its limit" in response.json()["detail"] and "org" not in response.text
    assert live.client.get(live.url).json()["messages"] == []
    assert live.client.post(f"{live.url}/messages", json={"text": "x" * 501}).status_code == 422


# --- Safety ---


def test_other_websites_cannot_use_the_api(client):
    assert client.post("/api/runs?sample=true", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/runs?sample=true", headers={"Origin": "http://localhost:5173"}).status_code == 201
    assert client.get("/api/runs/x", headers={"Host": "evil.example"}).status_code == 400


def test_unknown_runs_are_not_found(client):
    for method, path in (("get", ""), ("delete", ""), ("get", "/events"), ("post", "/analyse"), ("post", "/messages")):
        body = {"json": GOAL if path == "/analyse" else {"text": "Hi"}} if method == "post" else {}
        assert getattr(client, method)(f"/api/runs/nothing{path}", **body).status_code == 404


def test_every_step_has_a_clear_message_or_none():
    assert describe(Activity("waste_finder", "skill_loaded", "subscription-audit")) == "Waste Finder loaded the subscription-audit skill"
    assert "up to a minute" in describe(Activity("planner", "waiting"))
    assert describe(Activity("planner", "tool_finished", "save_actions", {"error": "secret"})) == "Planner is fixing a mistake"
    assert describe(Activity("planner", "tool_finished", "save_actions", {"saved": 1})) == "Planner proposed 1 action"
    assert describe(Activity("planner", "tool_called", "save_actions")) is None
