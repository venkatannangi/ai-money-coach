"""Every calculation the app shows. Agents never supply or change a figure."""

import math
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date

from app.detectors import Candidate, Entry, Recurring

NEEDS_REVIEW = "Needs review"
MIN_TRIM, MAX_TRIM = 5, 30
# Essentials, and money that isn't really spending, can't be trimmed by a percentage.
NOT_TRIMMABLE = {"Income", "Housing", "Bills", "Transfers", "Cash", NEEDS_REVIEW}


class PlanProblem(ValueError):
    """An action that can't be calculated, with a message the agent or user can act on."""


# --- Overview ---


@dataclass(frozen=True)
class Overview:
    money_in_pence: int
    money_out_pence: int  # after refunds
    by_category: dict[str, int]  # spending after refunds
    by_month: dict[str, tuple[int, int]]  # month: (in, out)
    months: int


def _is_refund(entry: Entry) -> bool:
    return entry.amount_pence > 0 and entry.category not in (None, "Income", "Transfers")


def months_covered(entries: Sequence[Entry]) -> int:
    """Whole months in the statement. Part months round up, so averages are never too high."""
    days = (max(e.date for e in entries) - min(e.date for e in entries)).days + 1
    return max(1, math.ceil(days / 30.44 - 0.1))


def overview(entries: Sequence[Entry]) -> Overview:
    spending, months_in, months_out = Counter(), Counter(), Counter()
    for entry in entries:
        month = f"{entry.date:%Y-%m}"
        if entry.amount_pence > 0 and not _is_refund(entry):
            months_in[month] += entry.amount_pence
        else:
            spending[entry.category or NEEDS_REVIEW] -= entry.amount_pence
            months_out[month] -= entry.amount_pence
    return Overview(
        money_in_pence=sum(months_in.values()),
        money_out_pence=sum(months_out.values()),
        by_category=dict(spending),
        by_month={m: (months_in[m], months_out[m]) for m in sorted(months_in.keys() | months_out.keys())},
        months=months_covered(entries) if entries else 0,
    )


# --- Actions ---


@dataclass(frozen=True)
class Cancel:
    recurring: Recurring


@dataclass(frozen=True)
class Reduce:
    recurring: Recurring
    new_pence: int | None = None  # the user enters this


@dataclass(frozen=True)
class TrimCategory:
    category: str
    percent: int


@dataclass(frozen=True)
class QueryCharge:
    duplicate: Candidate


Action = Cancel | Reduce | TrimCategory | QueryCharge


@dataclass(frozen=True)
class PricedPlan:
    monthly_pence: list[int] = field(default_factory=list)  # same order as the actions
    one_off_pence: list[int] = field(default_factory=list)  # possible refunds, never in the monthly total

    @property
    def total_monthly_pence(self) -> int:
        return sum(self.monthly_pence)

    @property
    def total_one_off_pence(self) -> int:
        return sum(self.one_off_pence)


def _covered_ids(action: Action) -> tuple[int, ...]:
    if isinstance(action, (Cancel, Reduce)):
        return action.recurring.ids
    if isinstance(action, QueryCharge):
        return action.duplicate.ids
    return ()


def _recurring_saving(action: Cancel | Reduce) -> int:
    item = action.recurring
    if item.essential:
        raise PlanProblem(f"{item.merchant} is an essential payment, so it can't be cancelled or reduced here.")
    if not item.active:
        raise PlanProblem(f"{item.merchant} payments seem to have stopped already.")
    if isinstance(action, Cancel):
        return item.monthly_pence
    if action.new_pence is None:
        return 0
    if not 0 <= action.new_pence < item.monthly_pence:
        raise PlanProblem("The new cost must be lower than the current cost, and not below zero.")
    return item.monthly_pence - action.new_pence


def _trim_saving(action: TrimCategory, entries: Sequence[Entry], covered: set[int]) -> int:
    if action.category in NOT_TRIMMABLE:
        raise PlanProblem(f"{action.category} can't be trimmed by a percentage.")
    if not MIN_TRIM <= action.percent <= MAX_TRIM:
        raise PlanProblem(f"The percentage must be from {MIN_TRIM} to {MAX_TRIM}.")
    spent = -sum(e.amount_pence for e in entries if e.category == action.category and e.id not in covered)
    if spent <= 0:
        raise PlanProblem(f"There is no other {action.category} spending to trim.")
    return spent * action.percent // (100 * months_covered(entries))  # round down


def price_plan(actions: Sequence[Action], entries: Sequence[Entry]) -> PricedPlan:
    """Price actions together, counting each payment once. Leave out rejected actions."""
    covered: set[int] = set()
    trimmed: set[str] = set()
    for action in actions:
        ids = set(_covered_ids(action))
        if ids & covered:
            raise PlanProblem("Two actions use the same payment. Keep only one of them.")
        covered |= ids
        if isinstance(action, TrimCategory):
            if action.category in trimmed:
                raise PlanProblem(f"{action.category} is already being trimmed.")
            trimmed.add(action.category)

    plan = PricedPlan()
    for action in actions:
        monthly = one_off = 0
        if isinstance(action, TrimCategory):
            monthly = _trim_saving(action, entries, covered)
        elif isinstance(action, QueryCharge):
            if action.duplicate.type != "duplicate":
                raise PlanProblem("Only a possible duplicate can be queried.")
            one_off = action.duplicate.one_off_pence
        else:
            monthly = _recurring_saving(action)
        plan.monthly_pence.append(monthly)
        plan.one_off_pence.append(one_off)
    return plan


# --- Goal ---


@dataclass(frozen=True)
class Forecast:
    months_available: int
    needed_per_month_pence: int  # rounded up
    months_needed: int | None  # None means "No forecast yet"
    finish_month: str | None  # the goal is reached by the end of this month
    on_track: bool
    short_by_per_month_pence: int


def _month_number(day: date) -> int:
    return day.year * 12 + day.month - 1


def first_saving_month(entries: Iterable[Entry], today: date) -> date:
    """The month after the statement ends, or this month if the statement is older."""
    after = _month_number(max(e.date for e in entries)) + 1
    month = max(after, _month_number(today))
    return date(month // 12, month % 12 + 1, 1)


def forecast(goal_pence: int, goal_date: date, monthly_saving_pence: int, start: date) -> Forecast:
    """Compare the plan with the goal. "By August" means ready before August starts."""
    if goal_pence <= 0:
        raise PlanProblem("The goal must be more than zero.")
    available = _month_number(goal_date) - _month_number(start)
    if available < 1:
        raise PlanProblem("Choose a later goal date, so there is at least one month to save.")
    needed = -(-goal_pence // available)
    months = finish = None
    if monthly_saving_pence > 0:
        months = -(-goal_pence // monthly_saving_pence)
        last = _month_number(start) + months - 1
        finish = f"{last // 12:04d}-{last % 12 + 1:02d}"
    return Forecast(
        months_available=available,
        needed_per_month_pence=needed,
        months_needed=months,
        finish_month=finish,
        on_track=months is not None and months <= available,
        short_by_per_month_pence=max(0, needed - monthly_saving_pence),
    )
