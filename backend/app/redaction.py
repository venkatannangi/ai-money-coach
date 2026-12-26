"""Removes personal details from a bank description before anything is saved."""

import re
import unicodedata

REMOVED = "[removed]"
MAX_LENGTH = 200
MAX_INPUT = 400  # cut first, so a very long description can't stall the patterns

_PATTERNS = [
    re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),  # email address
    re.compile(r"\b[A-Z]{2}\d{2}\s?[A-Z]{4}(?:\s?\d){14}(?!\d)", re.I),  # UK IBAN
    re.compile(r"(?<![A-Z])[*X]{2,}[ -]?\d{4}(?!\d)", re.I),  # masked card, such as ****1234
    re.compile(r"\b(?:CARD|CD)(?: ENDING)?(?: IN)? \d{4}(?!\d)", re.I),
    # Sort codes, account, card and phone numbers: six or more digits, even when
    # split by spaces or punctuation. Short store numbers such as 3412 are kept.
    re.compile(r"\d(?:[ \-./]{0,3}\d){5,}"),
]

_TRANSFER = re.compile(
    r"^(?:FASTER PAYMENTS?|FPO|FPI|BANK TRANSFER|BILL PAYMENT|MOBILE PAYMENT|TRANSFER|PAYMENT|SENT|RECEIVED"
    r"|FP|TFR|BANK CREDIT|STANDING ORDER|S/O|STO)"
    r"(?: (?:TO|FROM|RECEIVED|SENT))*\s+(?P<name>.+)$",
    re.I,
)
_REFERENCE = re.compile(r"\s+(?:REF(?:ERENCE)?\b.*|\[removed\].*)$", re.I)
_PERSON = re.compile(r"^(?:(?:MR|MRS|MS|MISS|MX|DR)\b|[A-Z](?: [A-Z])* [A-Z][A-Z'\-]+$)", re.I)
_NOT_A_PERSON = re.compile(r"\b(?:LTD|LIMITED|PLC|LLP|HMRC|COUNCIL|LETTINGS|SAVINGS|SAVER|ISA|POT)\b", re.I)


def _is_person(text: str) -> bool:
    if transfer := _TRANSFER.match(text):
        name = _REFERENCE.sub("", transfer["name"])
        # When unsure, treat the payee as a person: that keeps more private.
        return bool(_PERSON.match(name)) or not _NOT_A_PERSON.search(name)
    return False


def remove_numbers(text: str) -> str:
    """Remove account details from free text, such as a question typed by the user."""
    for pattern in _PATTERNS:
        text = pattern.sub(REMOVED, text)
    return text


def redact(description: str, amount_pence: int) -> str:
    text = unicodedata.normalize("NFKC", description[:MAX_INPUT])
    if len(description) > MAX_INPUT:
        text = re.sub(r"[\d \-./]+$", "", text)  # don't leave part of a number that was cut in half
    text = "".join(" " if unicodedata.category(c).startswith("C") else c for c in text)
    text = " ".join(text.split())
    text = remove_numbers(text)
    if _is_person(text):
        return "Transfer from a person" if amount_pence > 0 else "Transfer to a person"
    return text[:MAX_LENGTH].strip() or "No description"
