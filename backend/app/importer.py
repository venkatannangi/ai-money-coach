"""Turns a bank CSV into clean, redacted transactions. The original file is never stored."""

import csv
import io
import re
from dataclasses import dataclass
from datetime import date, datetime

from app.merchants import recognise
from app.redaction import redact

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
HEADER_SEARCH_ROWS = 10  # some banks put account details above the header

_COLUMNS = {
    "date": {"date", "transactiondate", "datetime"},
    "description": {"description", "transactiondescription", "details", "transactiondetails", "narrative", "memo"},
    "amount": {"amount", "amountgbp", "value", "transactionamount"},
    "money_in": {"moneyin", "moneyingbp", "paidin", "credit", "creditamount"},
    "money_out": {"moneyout", "moneyoutgbp", "paidout", "debit", "debitamount"},
}
_DATE_FORMATS = ("%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%Y-%m-%d", "%d %b %Y", "%d %B %Y")
_TIME = re.compile(r"[T ]\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?Z?$")
_MONEY = re.compile(r"^(?:\d{1,9}|\d{1,3}(?:,\d{3}){1,2})(?:\.(\d{1,2}))?$")


class ImportProblem(ValueError):
    """A message that is safe and clear enough to show the user."""


@dataclass(frozen=True)
class Transaction:
    date: date
    description: str  # already redacted
    merchant: str
    amount_pence: int  # money in is positive, money out is negative
    category: str | None


def _decode(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ImportProblem("This file is larger than 2 MB. Export a shorter period and try again.")
    if not data.strip():
        raise ImportProblem("This file is empty.")
    if b"\x00" in data or data.startswith(b"%PDF"):
        raise ImportProblem("This isn't a CSV file. Export your statement as CSV and try again.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _find_columns(row: list[str]) -> dict[str, int] | None:
    names = [re.sub(r"[^a-z]", "", cell.lower()) for cell in row]
    found = {}
    for field, accepted in _COLUMNS.items():
        position = next((i for i, name in enumerate(names) if name in accepted), None)
        if position is not None:
            found[field] = position
    has_amount = "amount" in found or ("money_in" in found and "money_out" in found)
    return found if "date" in found and "description" in found and has_amount else None


def parse_date(text: str) -> date:
    text = _TIME.sub("", text.strip())
    for layout in _DATE_FORMATS:
        try:
            found = datetime.strptime(text, layout).date()
        except ValueError:
            continue
        if found.year >= 2000:
            return found
    raise ImportProblem("the date must be day/month/year, such as 31/12/2026.")


def parse_pence(text: str) -> int:
    cleaned = re.sub(r"[£\s]|GBP", "", text.replace("\u2212", "-"))
    negative = cleaned.startswith("-") or (cleaned.startswith("(") and cleaned.endswith(")"))
    cleaned = cleaned.strip("()").lstrip("+-")
    match = _MONEY.match(cleaned)
    if not match:
        raise ImportProblem("the amount must look like 12.50 or -12.50.")
    pounds = int(cleaned.split(".")[0].replace(",", ""))
    pence = pounds * 100 + int((match[1] or "0").ljust(2, "0"))
    return -pence if negative else pence


def _amount(row: list[str], columns: dict[str, int]) -> int:
    if "amount" in columns:
        return parse_pence(row[columns["amount"]])
    cells = [row[columns[name]].strip() for name in ("money_in", "money_out")]
    if not any(cells):
        raise ImportProblem("there is no money in or money out.")
    money_in, money_out = (parse_pence(cell) if cell else 0 for cell in cells)
    if money_in < 0 or (money_in and money_out):
        raise ImportProblem("money in and money out don't make sense together.")
    return money_in - abs(money_out)


def import_csv(data: bytes) -> list[Transaction]:
    reader = csv.reader(io.StringIO(_decode(data), newline=""), strict=True)
    columns, width = None, 0
    transactions: list[Transaction] = []
    rows_seen = 0
    try:
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            rows_seen += 1
            if columns is None:
                columns, width = _find_columns(row), len(row)
                if columns is None and rows_seen >= HEADER_SEARCH_ROWS:
                    break
                continue
            if len(transactions) >= MAX_ROWS:
                raise ImportProblem("This file has more than 5,000 transactions. Export a shorter period and try again.")
            # Messages give the line number but never repeat the file's contents.
            if len(row) <= max(columns.values()) or any(cell.strip() for cell in row[width:]):
                raise ImportProblem(f"Line {reader.line_num}: the number of columns doesn't match the header.")
            try:
                when, pence = parse_date(row[columns["date"]]), _amount(row, columns)
            except ImportProblem as problem:
                raise ImportProblem(f"Line {reader.line_num}: {problem}") from None
            description = redact(row[columns["description"]], pence)
            match = recognise(description, pence)
            transactions.append(Transaction(when, description, match.merchant, pence, match.category))
    except csv.Error:
        raise ImportProblem(f"Line {reader.line_num}: this line isn't valid CSV.") from None
    if columns is None:
        raise ImportProblem(
            "Couldn't find the columns. The file needs a date, a description, and either an amount "
            "or separate money in and money out columns."
        )
    if not transactions:
        raise ImportProblem("This file has no transactions.")
    if not any(t.amount_pence < 0 for t in transactions):
        raise ImportProblem("No spending found. Money out should be negative, or in its own money out column.")
    return transactions
