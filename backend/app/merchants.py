"""Recognises common UK merchants without using AI."""

import re
from dataclasses import dataclass

CATEGORIES = (
    "Income", "Housing", "Bills", "Groceries", "Eating out", "Transport", "Subscriptions",
    "Shopping", "Health and fitness", "Entertainment", "Transfers", "Cash", "Other",
)

_PAYMENT_PREFIX = re.compile(
    r"^(?:DIRECT DEBIT|STANDING ORDER|CARD PAYMENT|CONTACTLESS|DD|S/O|STO|FASTER PAYMENTS?)(?: TO)?\s+", re.I
)

# The first match wins, so specific names come before general ones.
_KNOWN = [
    ("Uber Eats", "Eating out", r"UBER ?\*? ?EATS"),
    ("Tesco Mobile", "Bills", r"TESCO MOBILE"),
    ("Amazon Prime", "Subscriptions", r"AMAZON PRIME|AMZN PRIME|PRIME VIDEO"),
    ("Tesco", "Groceries", r"TESCO(?! (?:BANK|INSURANCE|PFS|PETROL))"),
    ("Sainsbury's", "Groceries", r"SAINSBURY'?S(?! (?:BANK|PFS|PETROL))"),
    ("Aldi", "Groceries", r"ALDI"),
    ("Lidl", "Groceries", r"LIDL"),
    ("Asda", "Groceries", r"ASDA(?! (?:PFS|PETROL|MOBILE))"),
    ("Morrisons", "Groceries", r"(?:WM )?MORRISONS?(?! (?:PFS|PETROL))"),
    ("Waitrose", "Groceries", r"WAITROSE"),
    ("Co-op", "Groceries", r"CO-?OP(?: GROUP)? FOOD"),
    ("Iceland", "Groceries", r"ICELAND FOODS|ICELAND \d"),
    ("Ocado", "Groceries", r"OCADO"),
    ("Deliveroo", "Eating out", r"DELIVEROO"),
    ("Just Eat", "Eating out", r"JUST ?EAT"),
    ("Greggs", "Eating out", r"GREGGS"),
    ("Nando's", "Eating out", r"NANDO'?S"),
    ("McDonald's", "Eating out", r"MCDONALD'?S"),
    ("Pret", "Eating out", r"PRET(?: A MANGER)?"),
    ("Costa", "Eating out", r"COSTA(?: COFFEE)?"),
    ("Starbucks", "Eating out", r"STARBUCKS"),
    ("Bee Network", "Transport", r"BEE NETWORK"),
    ("Transport for London", "Transport", r"TFL"),
    ("Trainline", "Transport", r"(?:THE)?TRAINLINE"),
    ("Uber", "Transport", r"UBER"),
    ("Amazon", "Shopping", r"AMAZON|AMZN"),
    ("ASOS", "Shopping", r"ASOS"),
    ("Primark", "Shopping", r"PRIMARK"),
    ("H&M", "Shopping", r"H ?& ?M"),
    ("Argos", "Shopping", r"ARGOS"),
    ("IKEA", "Shopping", r"IKEA"),
    ("John Lewis", "Shopping", r"JOHN LEWIS"),
    ("Boots", "Health and fitness", r"BOOTS"),
    ("Superdrug", "Health and fitness", r"SUPERDRUG"),
    ("PureGym", "Health and fitness", r"PURE ?GYM"),
    ("Netflix", "Subscriptions", r"NETFLIX"),
    ("Spotify", "Subscriptions", r"SPOTIFY"),
    ("Disney+", "Subscriptions", r"DISNEY ?(?:\+|PLUS)"),
    ("Apple", "Subscriptions", r"APPLE\.COM/BILL"),
    ("Vue", "Entertainment", r"VUE"),
    ("Odeon", "Entertainment", r"ODEON"),
    ("Cineworld", "Entertainment", r"CINEWORLD"),
    ("Octopus Energy", "Bills", r"OCTOPUS ENERGY"),
    ("British Gas", "Bills", r"BRITISH GAS"),
    ("EDF", "Bills", r"EDF"),
    ("E.ON", "Bills", r"E\.?ON"),
    ("OVO Energy", "Bills", r"OVO ENERGY"),
    ("United Utilities", "Bills", r"UNITED UTILITIES"),
    ("Thames Water", "Bills", r"THAMES WATER"),
    ("Severn Trent", "Bills", r"SEVERN TRENT"),
    ("BT", "Bills", r"BT"),
    ("Sky", "Bills", r"SKY (?:DIGITAL|UK|SUBSCRIPTION)"),
    ("Virgin Media", "Bills", r"VIRGIN MEDIA"),
    ("Vodafone", "Bills", r"VODAFONE"),
    ("EE", "Bills", r"EE"),
    ("O2", "Bills", r"O2"),
    ("giffgaff", "Bills", r"GIFFGAFF"),
    ("TV Licensing", "Bills", r"TV LICEN[CS]"),
]
_KNOWN = [(name, category, re.compile(rf"(?:{p})(?![A-Z])", re.I)) for name, category, p in _KNOWN]

_COUNCIL_TAX = re.compile(r"^(?P<name>.*?)\s*COUNCIL TAX$", re.I)
_RENT = re.compile(r"^(?P<name>.*\b(?:LETTINGS|HOMES|HOUSING|PROPERTIES|PROPERTY)\b.*?)\s*(?:RENT)?$", re.I)
_SALARY = re.compile(r"^(?P<name>.*?)\s*\b(?:SALARY|WAGES|PAYROLL)$", re.I)
_CASH = re.compile(r"^(?:CASH WITHDRAWAL|ATM|CASHPOINT|LINK ATM)\b", re.I)
_SAVINGS = re.compile(r"^(?:BANK )?TRANSFER (?:TO|FROM) .*\b(?:SAVINGS|SAVER|ISA|POT)\b", re.I)


@dataclass(frozen=True)
class Match:
    merchant: str
    category: str | None  # None means the Categoriser agent must decide


def _tidy(name: str, fallback: str) -> str:
    name = re.sub(r"\s+(?:LTD|LIMITED|PLC|LLP)$", "", name.strip(), flags=re.I)
    return name.title() or fallback


def recognise(description: str, amount_pence: int) -> Match:
    """Match a redacted description. Names must be at the start, not hidden in the middle."""
    if description in ("Transfer to a person", "Transfer from a person"):
        return Match(description, "Transfers")
    if _SAVINGS.match(description):
        return Match("Savings", "Transfers")
    if _CASH.match(description):
        return Match("Cash machine", "Cash")
    text = _PAYMENT_PREFIX.sub("", description)
    if found := _COUNCIL_TAX.match(text):
        return Match(_tidy(found["name"], "Council tax"), "Bills")
    if amount_pence > 0 and (found := _SALARY.match(text)):
        return Match(_tidy(found["name"], "Salary"), "Income")
    if text != description and (found := _RENT.match(text)):
        return Match(_tidy(found["name"], "Rent"), "Housing")
    for name, category, pattern in _KNOWN:
        if pattern.match(text):
            return Match(name, category)
    return Match(text, None)
