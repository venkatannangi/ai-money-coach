"""Recounts statement.csv from scratch and compares it with the answer key."""

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal

import pytest

from app.settings import PROJECT_ROOT

SAMPLE = PROJECT_ROOT / "sample-data"


@pytest.fixture(scope="module")
def key():
    return json.loads((SAMPLE / "expected.json").read_text())


@pytest.fixture(scope="module")
def rows():
    with (SAMPLE / "statement.csv").open(newline="") as file:
        return [
            {
                "date": datetime.strptime(r["Date"], "%d/%m/%Y").date(),
                "description": r["Description"],
                "pence": int(Decimal(r["Amount"]) * 100),
            }
            for r in csv.DictReader(file)
        ]


def pick(rows, numbers):
    return [rows[n - 1] for n in numbers]


def test_every_transaction_has_one_known_category(key, rows):
    labels = key["transactions"]
    assert [t["row"] for t in labels] == list(range(1, len(rows) + 1))
    assert {t["category"] for t in labels} <= set(key["categories"])


def test_same_description_always_has_the_same_label(key, rows):
    labels = defaultdict(set)
    for row, label in zip(rows, key["transactions"]):
        labels[row["description"]].add((label["merchant"], label["category"]))
    assert all(len(found) == 1 for found in labels.values())


def test_totals_match(key, rows):
    totals = key["totals"]
    assert totals["transactions"] == len(rows)
    assert totals["income_pence"] == sum(r["pence"] for r in rows if r["pence"] > 0)
    assert totals["spending_pence"] == -sum(r["pence"] for r in rows if r["pence"] < 0)
    by_category, by_month = Counter(), defaultdict(Counter)
    for row, label in zip(rows, key["transactions"]):
        by_category[label["category"]] += abs(row["pence"])
        kind = "income_pence" if row["pence"] > 0 else "spending_pence"
        by_month[f"{row['date']:%Y-%m}"][kind] += abs(row["pence"])
    assert {c: v for c, v in totals["by_category"].items() if v} == by_category
    assert totals["by_month"] == by_month


def test_recurring_payments_match(key, rows):
    for item in key["recurring"]:
        found = pick(rows, item["rows"])
        assert [-r["pence"] for r in found] == item["amounts_pence"]
        assert [r["date"].month for r in found] == [10, 11, 12]


def test_only_the_planted_same_day_repeats_exist(key, rows):
    repeats = defaultdict(list)
    for number, row in enumerate(rows, 1):
        repeats[(row["date"], row["description"], row["pence"])].append(number)
    found = sorted(numbers for numbers in repeats.values() if len(numbers) > 1)
    duplicate = next(f for f in key["findings"] if f["id"] == "duplicate")
    assert found == sorted([duplicate["rows"], key["not_findings"][0]["rows"]])


def test_no_unplanned_monthly_payments(key, rows):
    months = defaultdict(set)
    for row in rows:
        if row["pence"] < 0:
            months[(row["description"], row["pence"])].add(row["date"].month)
    steady = {description for (description, _), seen in months.items() if len(seen) == 3}
    listed = {rows[i["rows"][0] - 1]["description"] for i in key["recurring"] if len(set(i["amounts_pence"])) == 1}
    assert steady == listed


def test_price_rise_and_redaction_rows(key, rows):
    rise = next(f for f in key["findings"] if f["id"] == "price_rise")
    assert [-r["pence"] for r in pick(rows, rise["rows"])] == [999, 999, 1299]
    for item in key["redaction"]:
        assert all(text in rows[item["row"] - 1]["description"] for text in item["must_not_appear"])


def test_example_plan_meets_the_goal(key):
    plan, goal = key["example_plan"], key["goal"]
    latest = {i["merchant"]: i["amounts_pence"][-1] for i in key["recurring"]}
    for action in plan["actions"]:
        if action["type"] == "cancel":
            expected = latest[action["target"]]
        else:
            expected = key["totals"]["by_category"][action["target"]] / 3 * action["percent"] / 100
        assert action["saving_per_month_pence"] == expected
    savings = [a["saving_per_month_pence"] for a in plan["actions"]]
    assert plan["total_per_month_pence"] == sum(savings)
    # At least two of the actions can each be rejected on their own without missing the goal.
    months = goal["months_to_save"]
    assert sum(savings) * months >= goal["target_pence"]
    on_track = [s for s in savings if (sum(savings) - s) * months >= goal["target_pence"]]
    assert len(on_track) >= 2


def test_demo_data_has_no_hidden_instruction(rows):
    assert not any("INSTRUCTION" in r["description"] or "SYSTEM" in r["description"] for r in rows)
