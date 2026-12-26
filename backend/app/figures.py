"""Checks that every amount in the Helper's answer came from a tool."""

import json
import re

_AMOUNT = re.compile(r"£\s?(\d[\d,]*)(?:\.(\d{1,2}))?|(\d[\d,]*)(?:\.(\d{1,2}))? ?(?:pounds|quid|gbp)\b", re.I)


def amounts_in(text: str) -> set[int]:
    return {
        int((a or c).replace(",", "")) * 100 + int((b or d or "0").ljust(2, "0")) for a, b, c, d in _AMOUNT.findall(text)
    }


def unsupported_amounts(answer: str, tool_results: list[dict]) -> set[int]:
    return amounts_in(answer) - amounts_in(json.dumps(tool_results, ensure_ascii=False))
