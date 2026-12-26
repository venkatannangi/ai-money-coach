import json
import random
import time
from dataclasses import replace
from datetime import date, timedelta

import pytest

from app import db
from app.detectors import Entry, find_candidates, find_recurring
from app.importer import import_csv
from app.money import (
    Cancel, PlanProblem, QueryCharge, Reduce, TrimCategory, first_saving_month, forecast, months_covered, overview, price_plan,
)
from app.settings import PROJECT_ROOT

SAMPLE = PROJECT_ROOT / "sample-data"
KEY = json.loads((SAMPLE / "expected.json").read_text())


@pytest.fixture(scope="module")
def imported(tmp_path_factory):
    """The sample after a real import and save, before any agent has worked on it."""
    conn = db.connect(tmp_path_factory.mktemp("db") / "test.db")
    run = db.create_run(conn, import_csv((SAMPLE / "statement.csv").read_bytes()), is_sample=True)
    entries = [Entry.from_row(row) for row in db.get_transactions(conn, run)]
    conn.close()
    return entries  # ids match the answer key's row numbers in a new database


@pytest.fixture(scope="module")
def labelled(imported):
    """The sample as it should be once the Categoriser has finished."""
    return [replace(e, merchant=t["merchant"], category=t["category"]) for e, t in zip(imported, KEY["transactions"], strict=True)]


def pay(day, amount, merchant="Shop", category="Shopping", id=None, description=None):
    pay.next += 1
    return Entry(id or pay.next, day, description or merchant, merchant, -amount, category)


pay.next = 1000


def monthly(amounts, merchant="Service", **kwargs):
    return [pay(date(2026 + (m > 11), m % 12 + 1, 10), a, merchant, **kwargs) for m, a in enumerate(amounts)]


# --- Sample against the answer key ---


def test_totals_match_the_key(labelled):
    found, totals = overview(labelled), KEY["totals"]
    assert (found.money_in_pence, found.money_out_pence) == (totals["income_pence"], totals["spending_pence"])
    assert found.by_category == {c: v for c, v in totals["by_category"].items() if v and c != "Income"}
    assert found.by_month == {m: (v["income_pence"], v["spending_pence"]) for m, v in totals["by_month"].items()}
    assert found.months == 3


@pytest.mark.parametrize("stage", ["imported", "labelled"])
def test_recurring_payments_match_the_key(stage, request):
    found = {(r.ids, r.amounts_pence, r.essential, r.active) for r in find_recurring(request.getfixturevalue(stage))}
    assert found == {(tuple(i["rows"]), tuple(i["amounts_pence"]), i["essential"], True) for i in KEY["recurring"]}


@pytest.mark.parametrize("stage", ["imported", "labelled"])
def test_every_planted_issue_is_a_candidate(stage, request):
    found = find_candidates(request.getfixturevalue(stage))
    by_type = {(c.type, c.ids): c for c in found}
    for planted in KEY["findings"]:
        match = by_type[(planted["id"], tuple(planted["rows"]))]
        assert match.certainty == planted["certainty"]
        if planted["id"] == "price_rise":
            assert (match.old_pence, match.new_pence, match.monthly_pence) == (999, 1299, 300)
        if planted["id"] == "duplicate":
            assert (match.one_off_pence, match.monthly_pence) == (planted["amount_pence"], 0)
        if planted["id"] == "recurring_review":
            assert match.monthly_pence == planted["monthly_pence"]
    kinds = [c.type for c in found]
    assert [kinds.count(k) for k in ("price_rise", "duplicate", "similar_services", "recurring_review")] == [1, 1, 1, 4]
    flagged = {i for c in found for i in c.ids}
    assert not flagged & {row for item in KEY["not_findings"] for row in item["rows"]}


def key_actions(entries):
    recurring = {r.merchant: r for r in find_recurring(entries)}
    return [
        Cancel(recurring[a["target"]]) if a["type"] == "cancel" else TrimCategory(a["target"], a["percent"])
        for a in KEY["example_plan"]["actions"]
    ]


def test_example_plan_and_forecast_match_the_key(labelled):
    plan = price_plan(key_actions(labelled), labelled)
    assert plan.monthly_pence == [a["saving_per_month_pence"] for a in KEY["example_plan"]["actions"]]
    assert plan.total_monthly_pence == KEY["example_plan"]["total_per_month_pence"]
    start = first_saving_month(labelled, today=date(2026, 12, 25))
    result = forecast(KEY["goal"]["target_pence"], date(2027, 8, 1), plan.total_monthly_pence, start)
    assert f"{start:%Y-%m}" == KEY["goal"]["start_month"]
    assert result.months_available == KEY["goal"]["months_to_save"]
    assert result.needed_per_month_pence == KEY["goal"]["needed_per_month_pence"]
    assert (result.months_needed, result.finish_month, result.on_track, result.short_by_per_month_pence) == (6, "2027-06", True, 0)


# --- Overview ---


def test_refunds_reduce_spending_and_totals_always_balance():
    day = date(2026, 1, 5)
    entries = [pay(day, 5000), pay(day, -2000), pay(day, -90000, "Work", "Income"), pay(day, 700, category=None)]
    found = overview(entries)
    assert (found.money_in_pence, found.money_out_pence) == (90000, 3700)
    assert found.by_category == {"Shopping": 3000, "Needs review": 700}
    rng = random.Random(1)
    many = [pay(day + timedelta(rng.randrange(200)), rng.randint(-9999, 9999), category=rng.choice([None, "Income", "Bills", "Transfers", "Shopping"])) for _ in range(500)]
    found = overview(many)
    assert found.money_in_pence - found.money_out_pence == sum(e.amount_pence for e in many)
    assert sum(found.by_category.values()) == found.money_out_pence == sum(out for _, out in found.by_month.values())


@pytest.mark.parametrize(
    "first, last, months",
    [("2026-01-01", "2026-01-31", 1), ("2026-02-01", "2026-02-28", 1), ("2026-01-01", "2026-03-31", 3), ("2026-10-01", "2026-12-30", 3),
     ("2026-01-01", "2026-12-31", 12), ("2026-01-01", "2026-02-15", 2), ("2026-01-05", "2026-01-05", 1)],
)
def test_months_covered(first, last, months):
    assert months_covered([pay(date.fromisoformat(first), 1), pay(date.fromisoformat(last), 1)]) == months


# --- Detection ---


def types(entries):
    return sorted(c.type for c in find_candidates(entries))


def test_small_repeats_are_ignored_but_larger_ones_are_possible_duplicates():
    day = date(2026, 5, 5)
    assert types([pay(day, 999), pay(day, 999)]) == []
    assert types([pay(day, 1000), pay(day, 1000)]) == ["duplicate"]
    assert types([pay(day, 1000), pay(day + timedelta(1), 1000)]) == []
    assert find_candidates([pay(day, 1000)] * 1 + [pay(day, 1000), pay(day, 1000)])[0].one_off_pence == 2000


def test_refunded_and_personal_repeats_are_not_duplicates():
    day = date(2026, 5, 5)
    assert types([pay(day, 4000), pay(day, 4000), pay(day + timedelta(3), -4000)]) == []
    assert types([pay(day, 4000, "Transfer to a person", "Transfers") for _ in range(2)]) == []


def test_regular_meals_out_are_not_subscriptions():
    assert find_recurring(monthly([2475, 2915, 3105], "Nando's", category="Eating out")) == []
    assert find_recurring(monthly([999, 999])) == []


def test_price_rise_only_when_the_latest_change_is_upwards():
    assert "price_rise" in types(monthly([999, 1299, 1299]))
    assert "price_rise" not in types(monthly([1299, 1299, 999]))
    bills = monthly([8000, 9100, 9900], "Phone Co", category="Bills", description="DIRECT DEBIT PHONE CO")
    assert len(find_recurring(bills)) == 1 and types(bills) == []


def test_stopped_payments_are_not_waste():
    old = monthly([999, 999, 999])
    entries = old + [pay(date(2026, 6, 1), 100)]
    assert not find_recurring(entries)[0].active and types(entries) == []
    with pytest.raises(PlanProblem, match="stopped"):
        price_plan([Cancel(find_recurring(entries)[0])], entries)


def test_two_subscriptions_from_one_merchant_are_separate():
    entries = monthly([299, 299, 299], "Apple") + monthly([1099, 1099, 1099], "Apple")
    assert sorted(r.monthly_pence for r in find_recurring(entries)) == [299, 1099]


# --- Savings ---


@pytest.fixture
def gym():
    return monthly([3000, 3000, 3000], "Gym", category="Health and fitness")


def test_reduce(gym):
    item = find_recurring(gym)[0]
    assert price_plan([Reduce(item)], gym).total_monthly_pence == 0
    assert price_plan([Reduce(item, 1800)], gym).total_monthly_pence == 1200
    for bad in (3000, 3500, -1):
        with pytest.raises(PlanProblem, match="lower"):
            price_plan([Reduce(item, bad)], gym)


def test_query_is_a_one_off_and_never_monthly(labelled):
    duplicate = next(c for c in find_candidates(labelled) if c.type == "duplicate")
    plan = price_plan([QueryCharge(duplicate)], labelled)
    assert (plan.total_monthly_pence, plan.total_one_off_pence) == (0, 4250)


def test_trim_skips_payments_covered_by_another_action(gym):
    entries = gym + [pay(date(2026, 1, 31), 6001, category="Health and fitness"), pay(date(2026, 3, 31), 1, category="Income")]
    trim, cancel = TrimCategory("Health and fitness", 10), Cancel(find_recurring(entries)[0])
    assert months_covered(entries) == 3
    assert price_plan([trim], entries).monthly_pence == [500]  # 15,001 / 3 x 10%, rounded down
    assert price_plan([trim, cancel], entries).monthly_pence == [200, 3000]
    assert price_plan([cancel, trim], entries).monthly_pence == [3000, 200]


def test_the_same_payment_cannot_be_used_twice(labelled):
    flixora = next(r for r in find_recurring(labelled) if r.merchant == "Flixora")
    for second in (Cancel(flixora), Reduce(flixora, 999)):
        with pytest.raises(PlanProblem, match="same payment"):
            price_plan([Cancel(flixora), second], labelled)
    with pytest.raises(PlanProblem, match="already being trimmed"):
        price_plan([TrimCategory("Shopping", 10), TrimCategory("Shopping", 20)], labelled)


def test_essentials_are_protected(labelled):
    for item in find_recurring(labelled):
        if item.essential:
            with pytest.raises(PlanProblem, match="essential"):
                price_plan([Cancel(item)], labelled)
    for category in ("Housing", "Bills", "Income", "Transfers", "Needs review"):
        with pytest.raises(PlanProblem, match="can't be trimmed"):
            price_plan([TrimCategory(category, 10)], labelled)


@pytest.mark.parametrize("percent", [4, 31, 0, -10, 100])
def test_trim_limits(labelled, percent):
    with pytest.raises(PlanProblem, match="percentage"):
        price_plan([TrimCategory("Shopping", percent)], labelled)


# --- Forecast ---


def test_forecast_edges():
    start, goal = date(2027, 1, 1), date(2027, 8, 1)
    exact = forecast(70000, goal, 10000, start)
    assert exact.on_track and exact.months_needed == 7 and exact.finish_month == "2027-07"
    short = forecast(70001, goal, 10000, start)
    assert not short.on_track and short.months_needed == 8 and short.short_by_per_month_pence == 1
    nothing = forecast(70000, goal, 0, start)
    assert nothing.months_needed is None and nothing.finish_month is None and not nothing.on_track
    assert forecast(100, date(2028, 3, 1), 10, date(2027, 11, 1)).finish_month == "2028-08"
    for bad_goal, bad_date in ((0, goal), (100, start), (100, date(2026, 5, 1))):
        with pytest.raises(PlanProblem):
            forecast(bad_goal, bad_date, 10, start)


def test_saving_starts_after_the_statement_or_this_month(labelled):
    assert first_saving_month(labelled, date(2027, 1, 20)) == date(2027, 1, 1)
    assert first_saving_month(labelled, date(2027, 2, 3)) == date(2027, 2, 1)


def test_a_subscription_charged_twice_is_both_regular_and_a_possible_duplicate():
    entries = monthly([1500, 1500, 1500])
    entries.append(replace(entries[1], id=9999))
    assert [r.amounts_pence for r in find_recurring(entries)] == [(1500, 1500, 1500)]
    assert types(entries) == ["duplicate", "recurring_review"]


def test_a_full_size_statement_is_quick():
    day = date(2026, 1, 1)
    entries = [pay(day + timedelta(i % 360), 1000 + i, f"Shop {i % 900}") for i in range(5000)]
    start = time.perf_counter()
    find_candidates(entries), overview(entries)
    assert time.perf_counter() - start < 1
