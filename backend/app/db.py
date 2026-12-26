"""The local SQLite database. It holds redacted transactions only."""

import os
import secrets
import sqlite3
from collections.abc import Iterable
from datetime import date, datetime, timezone
from pathlib import Path

from app.importer import Transaction
from app.settings import PROJECT_ROOT

DB_PATH = PROJECT_ROOT / "data" / "coach.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'imported' CHECK (status IN ('imported', 'analysing', 'ready', 'failed')),
    goal_name TEXT,
    goal_pence INTEGER CHECK (goal_pence > 0),
    goal_date TEXT,
    is_sample INTEGER NOT NULL CHECK (is_sample IN (0, 1)),
    summary TEXT NOT NULL DEFAULT '',
    problem TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    recorded_on TEXT NOT NULL DEFAULT ''  -- set only while showing a saved run
) STRICT;
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    date TEXT NOT NULL,
    description_redacted TEXT NOT NULL,
    merchant TEXT NOT NULL,
    amount_pence INTEGER NOT NULL,
    category TEXT,
    category_source TEXT CHECK (category_source IN ('rule', 'agent', 'user')),
    confidence TEXT CHECK (confidence IN ('high', 'low')),
    CHECK ((category IS NULL) = (category_source IS NULL))
) STRICT;
CREATE TABLE IF NOT EXISTS findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    candidate_id TEXT NOT NULL,
    type TEXT NOT NULL,
    title TEXT NOT NULL,
    reason TEXT NOT NULL,
    certainty TEXT NOT NULL CHECK (certainty IN ('confirmed', 'possible')),
    monthly_pence INTEGER NOT NULL DEFAULT 0,
    one_off_pence INTEGER NOT NULL DEFAULT 0,
    UNIQUE (run_id, candidate_id)
) STRICT;
CREATE TABLE IF NOT EXISTS finding_evidence (
    finding_id INTEGER NOT NULL REFERENCES findings(id) ON DELETE CASCADE,
    transaction_id INTEGER NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
    PRIMARY KEY (finding_id, transaction_id)
) STRICT;
CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    finding_id INTEGER REFERENCES findings(id) ON DELETE CASCADE,
    type TEXT NOT NULL CHECK (type IN ('cancel', 'reduce', 'trim_category', 'query_charge')),
    parameters TEXT NOT NULL DEFAULT '{}',
    reason TEXT NOT NULL,
    effort TEXT NOT NULL CHECK (effort IN ('easy', 'medium', 'hard')),
    monthly_saving_pence INTEGER NOT NULL CHECK (monthly_saving_pence >= 0),
    status TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed', 'approved', 'rejected')),
    CHECK ((type = 'trim_category') = (finding_id IS NULL))
) STRICT;
CREATE TABLE IF NOT EXISTS run_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    sequence INTEGER NOT NULL,
    agent TEXT NOT NULL,
    kind TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (run_id, sequence)
) STRICT;
CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'helper')),
    text TEXT NOT NULL,
    figures TEXT NOT NULL DEFAULT '[]',
    input_type TEXT NOT NULL DEFAULT 'typed' CHECK (input_type IN ('typed', 'voice')),
    created_at TEXT NOT NULL
) STRICT;
CREATE INDEX IF NOT EXISTS transactions_by_run ON transactions(run_id);
CREATE INDEX IF NOT EXISTS findings_by_run ON findings(run_id);
CREATE INDEX IF NOT EXISTS evidence_by_transaction ON finding_evidence(transaction_id);
CREATE INDEX IF NOT EXISTS actions_by_run ON actions(run_id);
CREATE INDEX IF NOT EXISTS actions_by_finding ON actions(finding_id);
CREATE INDEX IF NOT EXISTS chat_by_run ON chat_messages(run_id);
"""


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Create the file so only this Mac user can read it.
    os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA secure_delete = ON")  # overwrite deleted data, not just hide it
    conn.executescript(SCHEMA)
    if "recorded_on" not in [c["name"] for c in conn.execute("PRAGMA table_info(runs)")]:
        try:  # a database made before saved runs were added
            conn.execute("ALTER TABLE runs ADD COLUMN recorded_on TEXT NOT NULL DEFAULT ''")
        except sqlite3.OperationalError as error:
            if "duplicate column" not in str(error):  # another connection may have just added it
                raise
    return conn


def create_run(conn: sqlite3.Connection, transactions: Iterable[Transaction], is_sample: bool = False) -> str:
    """Save a run and all its transactions, or nothing if any of them fails."""
    run_id = secrets.token_urlsafe(16)
    with conn:
        conn.execute(
            "INSERT INTO runs (id, is_sample, created_at) VALUES (?, ?, ?)",
            (run_id, int(is_sample), datetime.now(timezone.utc).isoformat()),
        )
        conn.executemany(
            "INSERT INTO transactions (run_id, date, description_redacted, merchant, amount_pence, category,"
            " category_source, confidence) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (run_id, t.date.isoformat(), t.description, t.merchant, t.amount_pence, t.category)
                + (("rule", "high") if t.category else (None, None))
                for t in transactions
            ],
        )
    return run_id


def start_analysis(
    conn: sqlite3.Connection, run_id: str, goal_name: str, goal_pence: int, goal_date: date, recorded_on: str = ""
) -> None:
    """Save the goal and let the agents write to this run. A saved run also has the date it was recorded."""
    with conn:
        changed = conn.execute(
            "UPDATE runs SET status = 'analysing', summary = '', problem = '', goal_name = ?, goal_pence = ?, goal_date = ?,"
            " recorded_on = ?"
            " WHERE id = ? AND status IN ('imported', 'failed')",
            (goal_name, goal_pence, goal_date.isoformat(), recorded_on, run_id),
        ).rowcount
        if changed:  # a new attempt starts with an empty activity panel
            conn.execute("DELETE FROM run_events WHERE run_id = ?", (run_id,))
    if not changed:
        raise ValueError("This run doesn't exist or has already been analysed.")


def finish_analysis(
    conn: sqlite3.Connection, run_id: str, succeeded: bool, summary: str = "", problem: str = ""
) -> None:
    """After this, agents can no longer write to the run."""
    with conn:
        conn.execute(
            "UPDATE runs SET status = ?, summary = ?, problem = ? WHERE id = ? AND status = 'analysing'",
            ("ready" if succeeded else "failed", summary, problem, run_id),
        )


INTERRUPTED = "The app was closed during the analysis. Please try again."


def fail_interrupted_runs(conn: sqlite3.Connection) -> None:
    """At start-up nothing can still be running, so free any run a crash left behind."""
    with conn:
        conn.execute(
            "UPDATE runs SET status = 'failed', problem = ? WHERE status = 'analysing'", (INTERRUPTED,)
        )


def save_event(conn: sqlite3.Connection, run_id: str, agent: str, kind: str, message: str) -> None:
    with conn:
        conn.execute(
            "INSERT INTO run_events (run_id, sequence, agent, kind, message, created_at)"
            " SELECT ?, COALESCE(MAX(sequence), 0) + 1, ?, ?, ?, ? FROM run_events WHERE run_id = ?",
            (run_id, agent, kind, message, datetime.now(timezone.utc).isoformat(), run_id),
        )


def events_after(conn: sqlite3.Connection, run_id: str, sequence: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM run_events WHERE run_id = ? AND sequence > ? ORDER BY sequence", (run_id, sequence)
    ).fetchall()


def get_transactions(conn: sqlite3.Connection, run_id: str) -> list[sqlite3.Row]:
    """In the same order as the original file."""
    return conn.execute("SELECT * FROM transactions WHERE run_id = ? ORDER BY id", (run_id,)).fetchall()


def delete_run(conn: sqlite3.Connection, run_id: str) -> bool:
    with conn:
        return conn.execute("DELETE FROM runs WHERE id = ?", (run_id,)).rowcount > 0


def delete_everything(conn: sqlite3.Connection) -> None:
    """Every statement, finding, plan, step and chat message. Linked rows go with their run."""
    with conn:
        conn.execute("DELETE FROM runs")
