"""The saved run, deleting everything, and working without the internet."""

import asyncio
import json
import sqlite3
import time
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import agents, db, replay
from app.api import create_app
from app.runner import run_agent
from checks.hour7 import rows
from checks.record_replay import record
from checks.seed import KEY
from tests.test_api import GOAL, TODAY, finish, live, read_events  # noqa: F401  (live is a fixture)
from tests.test_analysis import RoleModel, team  # noqa: F401

TABLES = ("runs", "transactions", "findings", "finding_evidence", "actions", "run_events", "chat_messages")


@pytest.fixture
def client(tmp_path, monkeypatch):
    def no_ai(*_):
        raise AssertionError("The saved run must never use AI.")

    monkeypatch.setattr(agents, "model_for", no_ai)
    with TestClient(create_app(tmp_path / "t.db", TODAY, replay_speed=100), base_url="http://localhost") as client:
        client.path = tmp_path / "t.db"
        yield client


def watch(client):
    run = client.post("/api/runs?saved=true").json()["id"]
    return run, read_events(client.get(f"/api/runs/{run}/events"))


def test_the_saved_run_plays_without_ai_and_is_labelled(client):
    run_id, events = watch(client)
    saved = replay.load()
    assert [e[2]["message"] for e in events[:-1]] == [e["message"] for e in saved["events"]]
    assert events[-1][2] == {"status": "ready", "problem": ""}
    run = client.get(f"/api/runs/{run_id}").json()
    assert run["recorded_on"] == saved["recorded_on"] and run["is_sample"] and run["summary"] == saved["summary"]
    assert [t["category"] for t in run["transactions"]] == [t["category"] for t in KEY["transactions"]]
    # Python's own figures agree with the ones saved at the time.
    assert [a["monthly_pence"] for a in run["plan"]["actions"]] == [a["monthly_saving_pence"] for a in saved["actions"]]
    assert {f["type"] for f in run["findings"]} == {f["id"] for f in KEY["findings"]}
    assert all(f["transaction_ids"] for f in run["findings"])


def test_a_saved_plan_can_be_reviewed_and_starts_with_nothing_approved(client):
    run_id, _ = watch(client)
    plan = client.get(f"/api/runs/{run_id}").json()["plan"]
    assert plan["approved_monthly_pence"] == 0 and {a["status"] for a in plan["actions"]} == {"proposed"}
    for action in plan["actions"]:
        plan = client.patch(f"/api/runs/{run_id}/actions/{action['id']}", json={"status": "approved"}).json()
    assert plan["approved_monthly_pence"] == plan["proposed_monthly_pence"] and plan["forecast"]["on_track"]


def test_recording_the_saved_run_again_gives_the_same_decisions(client):
    run_id, _ = watch(client)
    again, saved = record(client.path, run_id), replay.load()
    for part in ("goal", "summary", "categories", "findings", "actions"):
        assert again[part] == saved[part]


def test_the_saved_run_works_while_an_analysis_is_stuck(live):
    live.pause = 5
    assert live.client.post(f"{live.url}/analyse", json=GOAL).status_code == 202
    assert live.client.post("/api/runs?saved=true").status_code == 201
    assert live.client.delete("/api/runs").status_code == 204
    assert all(rows(live.path, f"SELECT * FROM {t}") == [] for t in TABLES)
    fresh = live.client.post("/api/runs?sample=true").json()["id"]
    live.pause = 0
    assert live.client.post(f"/api/runs/{fresh}/analyse", json=GOAL).status_code == 202  # nothing is still running


def test_deleting_everything_removes_every_run_and_its_text(live):
    finish(live)
    live.steps["helper"][:] = [("query_spending", {"category": "Groceries", "merchant": "", "month": ""}), "You spent £900.00."]
    assert live.client.post(f"{live.url}/messages", json={"text": "Zebra groceries?"}).status_code == 200
    live.client.post("/api/runs?sample=true")
    assert all(rows(live.path, f"SELECT * FROM {t}") for t in TABLES) and b"Zebra" in live.path.read_bytes()
    assert live.client.delete("/api/runs").status_code == 204
    assert all(rows(live.path, f"SELECT * FROM {t}") == [] for t in TABLES)
    left = live.path.read_bytes()
    assert b"Zebra" not in left and b"Flixora" not in left and b"FLIXORA" not in left
    assert live.client.get(live.url).status_code == 404
    assert live.client.delete("/api/runs").status_code == 204  # nothing left is fine too


NO_INTERNET = RuntimeError("GroqException - Cannot connect to host api.groq.com:443 ssl:default [nodename nor servname provided]")


def test_no_internet_is_explained_straight_away(live):
    for role in ("coach", "categoriser", "waste_finder", "helper"):
        live.steps[role][:] = [NO_INTERNET] * 3
    assert "Check your internet connection" in finish(live)[-1][2]["problem"]
    answer = live.client.post(f"{live.url}/messages", json={"text": "Groceries?"})
    assert answer.status_code == 503 and "Check your internet connection" in answer.json()["detail"]
    assert len(live.steps["categoriser"]) == 2  # trying again straight away wouldn't help


def test_a_call_that_never_left_gives_its_tokens_back(monkeypatch, limiters):
    monkeypatch.setattr(agents, "model_for", lambda *_: RoleModel(model="fake", role="coach", steps=[NO_INTERNET], log=[]))
    with pytest.raises(Exception):
        asyncio.run(run_agent(agents.build_agent("coach"), "Hi"))
    assert limiters["fake"].settled == [(0, 0)]


def test_a_missing_key_is_explained(live, monkeypatch):
    from app.settings import MissingKeyError

    def no_key(*_):
        raise MissingKeyError("GROQ_API_KEY is empty.")

    monkeypatch.setattr(agents, "model_for", no_key)
    assert finish(live)[-1][2]["problem"] == "GROQ_API_KEY is empty."
    assert live.client.post(f"{live.url}/messages", json={"text": "Hi"}).json()["detail"] == "GROQ_API_KEY is empty."


def test_an_older_database_still_opens(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(db.SCHEMA.replace("    created_at TEXT NOT NULL,\n    recorded_on TEXT NOT NULL DEFAULT ''  -- set only while showing a saved run\n", "    created_at TEXT NOT NULL\n"))
    old.execute("INSERT INTO runs (id, is_sample, created_at) VALUES ('a', 1, 'x')")
    old.commit(), old.close()
    assert db.connect(path).execute("SELECT recorded_on FROM runs").fetchone()[0] == ""
