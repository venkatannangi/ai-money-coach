"""Finds regular payments and possible waste. The agents decide which ones matter."""

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

MIN_DUPLICATE_PENCE = 1000  # two coffees or bus fares on one day are normal
MIN_PAYMENTS = 3
MONTHLY_GAP_DAYS = range(25, 37)  # weekends and bank holidays move payment dates

_ESSENTIAL = re.compile(
    r"\b(?:RENT|MORTGAGE|COUNCIL TAX|ENERGY|ELECTRIC(?:ITY)?|GAS|WATER|EDF|E\.?ON|UNITED UTILITIES|SEVERN TRENT)\b", re.I
)
_FIXED_ORDER = re.compile(r"^(?:DIRECT DEBIT|DD|STANDING ORDER|S/O|STO)\b", re.I)
_SERVICES = [  # the first match wins
    ("music", re.compile(r"\b(?:MUSIC|SPOTIFY|DEEZER)\b", re.I)),
    ("gym", re.compile(r"\b(?:GYM|PURE ?GYM|FITNESS)\b", re.I)),
    ("TV streaming", re.compile(r"\b(?:STREAMING|TV|NETFLIX|DISNEY|PRIME VIDEO|AMAZON PRIME)\b(?! LICEN)", re.I)),
]


@dataclass(frozen=True)
class Entry:
    """One saved transaction. Money in is positive and money out is negative."""

    id: int
    date: date
    description: str
    merchant: str
    amount_pence: int
    category: str | None

    @classmethod
    def from_row(cls, row) -> "Entry":
        return cls(
            row["id"], date.fromisoformat(row["date"]), row["description_redacted"],
            row["merchant"], row["amount_pence"], row["category"],
        )


@dataclass(frozen=True)
class Recurring:
    merchant: str
    ids: tuple[int, ...]
    amounts_pence: tuple[int, ...]
    essential: bool
    active: bool  # False when the payments seem to have stopped
    category: str | None
    service: str | None

    @property
    def monthly_pence(self) -> int:
        return self.amounts_pence[-1]


@dataclass(frozen=True)
class Candidate:
    type: str  # price_rise, duplicate, recurring_review or similar_services
    merchants: tuple[str, ...]
    ids: tuple[int, ...]
    certainty: str  # confirmed or possible
    monthly_pence: int = 0
    one_off_pence: int = 0
    old_pence: int | None = None
    new_pence: int | None = None


def _is_monthly(entries: Sequence[Entry]) -> bool:
    return len(entries) >= MIN_PAYMENTS and all(
        (later.date - earlier.date).days in MONTHLY_GAP_DAYS for earlier, later in zip(entries, entries[1:])
    )


def _is_steady(entries: Sequence[Entry]) -> bool:
    """A subscription keeps its price, apart from an occasional change. Meals out vary."""
    if all(_FIXED_ORDER.match(e.description) for e in entries):
        return True
    same = sum(a.amount_pence == b.amount_pence for a, b in zip(entries, entries[1:]))
    return same * 2 >= len(entries) - 1


def find_recurring(entries: Iterable[Entry]) -> list[Recurring]:
    entries = sorted(entries, key=lambda e: (e.date, e.id))
    by_merchant, seen = defaultdict(list), set()
    for entry in entries:
        # A repeat on the same day may be a duplicate charge, not a second month.
        charge = (entry.merchant, entry.date, entry.amount_pence)
        if entry.amount_pence < 0 and entry.category not in ("Transfers", "Cash") and charge not in seen:
            seen.add(charge)
            by_merchant[entry.merchant].append(entry)

    found = []
    for merchant, paid in by_merchant.items():
        if _is_monthly(paid) and _is_steady(paid):
            groups = [paid]
        else:  # one merchant may bill two subscriptions, so try each amount alone
            by_amount = defaultdict(list)
            for entry in paid:
                by_amount[entry.amount_pence].append(entry)
            groups = [group for group in by_amount.values() if _is_monthly(group)]
        for group in groups:
            last = group[-1]
            found.append(
                Recurring(
                    merchant=merchant,
                    ids=tuple(e.id for e in group),
                    amounts_pence=tuple(-e.amount_pence for e in group),
                    essential=last.category == "Housing" or bool(_ESSENTIAL.search(last.description)),
                    active=(entries[-1].date - last.date).days < MONTHLY_GAP_DAYS.stop,
                    category=last.category,
                    service=next((name for name, pattern in _SERVICES if pattern.search(last.description)), None),
                )
            )
    return found


def _price_rises(recurring: Iterable[Recurring]) -> list[Candidate]:
    found = []
    for item in recurring:
        # Energy and similar bills change with use, so a higher bill isn't a price rise.
        changes = [(a, b) for a, b in zip(item.amounts_pence, item.amounts_pence[1:]) if a != b]
        if not changes or changes[-1][1] <= changes[-1][0] or len(changes) * 2 > len(item.amounts_pence) - 1:
            continue
        old, new = changes[-1]
        if item.monthly_pence == new:
            found.append(
                Candidate("price_rise", (item.merchant,), item.ids, "confirmed", new - old, old_pence=old, new_pence=new)
            )
    return found


def _duplicates(entries: Sequence[Entry]) -> list[Candidate]:
    groups = defaultdict(list)
    for entry in entries:
        # Every person is saved as "Transfer to a person", so two may be different people.
        if entry.amount_pence <= -MIN_DUPLICATE_PENCE and entry.category not in ("Transfers", "Cash"):
            groups[(entry.date, entry.merchant, entry.amount_pence)].append(entry)
    found, used_refunds = [], set()
    for (day, merchant, pence), group in groups.items():
        if len(group) < 2:
            continue
        refunds = [
            e.id for e in entries
            if e.merchant == merchant and e.amount_pence == -pence and e.date >= day and e.id not in used_refunds
        ][: len(group) - 1]
        used_refunds.update(refunds)
        extra = len(group) - 1 - len(refunds)
        if extra > 0:
            found.append(
                Candidate("duplicate", (merchant,), tuple(e.id for e in group), "possible", one_off_pence=-pence * extra)
            )
    return found


def find_candidates(entries: Iterable[Entry]) -> list[Candidate]:
    entries = sorted(entries, key=lambda e: (e.date, e.id))
    current = [r for r in find_recurring(entries) if r.active and not r.essential]
    found = _price_rises(current) + _duplicates(entries)
    found += [
        Candidate("recurring_review", (r.merchant,), r.ids, "possible", r.monthly_pence)
        for r in current
        if r.category != "Bills"  # broadband and mobile are listed, but aren't likely waste
    ]
    by_service = defaultdict(list)
    for item in current:
        if item.service:
            by_service[item.service].append(item)
    for items in by_service.values():
        if len(items) > 1:
            found.append(
                Candidate(
                    "similar_services", tuple(r.merchant for r in items),
                    tuple(sorted(i for r in items for i in r.ids)), "possible", sum(r.monthly_pence for r in items),
                )
            )
    return found
