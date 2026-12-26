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


def figures_used(answer: str, tool_results: list[dict]) -> list[dict]:
    """The tool figures that appear in an answer, to show beside it."""
    wanted, found = amounts_in(answer), {}

    def look(label: str, value) -> None:
        if isinstance(value, dict):
            name = value.get("action") or value.get("title")
            for key, inner in value.items():
                look(f"{name}: {key}" if name else key, inner)
        elif isinstance(value, list):
            for inner in value:
                look(label, inner)
        elif isinstance(value, str):
            for pence in amounts_in(value) & wanted:
                found.setdefault(pence, {"label": label.replace("_", " ").capitalize(), "pence": pence})

    look("", tool_results)
    return list(found.values())


def all_figures(tool_results: list[dict]) -> list[dict]:
    return figures_used(json.dumps(tool_results, ensure_ascii=False), tool_results)[:6]
