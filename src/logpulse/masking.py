"""Mask identifiers before any external LLM call (CLAUDE.md §8 rule 6); unmask the reply afterwards."""
from __future__ import annotations

import re
from typing import Any

PATTERNS: list[tuple[str, re.Pattern]] = [
    ("UUID", re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")),
    ("TOKEN", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{16,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,})\b")),
    ("IP", re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")),
    ("HEXID", re.compile(r"\b[0-9a-fA-F]{24,}\b")),  # user / tenant ids in OpenStack lines
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
]


def mask(obj: Any) -> tuple[Any, dict[str, str]]:
    """Return (masked copy, mapping placeholder -> original). Same value -> same placeholder."""
    mapping: dict[str, str] = {}
    reverse: dict[str, str] = {}
    counters: dict[str, int] = {}

    def mask_text(text: str) -> str:
        for kind, pattern in PATTERNS:
            def repl(m: re.Match, kind=kind) -> str:
                value = m.group(0)
                if value not in reverse:
                    counters[kind] = counters.get(kind, 0) + 1
                    placeholder = f"<{kind}_{counters[kind]}>"
                    reverse[value] = placeholder
                    mapping[placeholder] = value
                return reverse[value]
            text = pattern.sub(repl, text)
        return text

    def walk(x: Any) -> Any:
        if isinstance(x, str):
            return mask_text(x)
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [walk(v) for v in x]
        return x

    return walk(obj), mapping


def unmask(text: str, mapping: dict[str, str]) -> str:
    for placeholder, value in mapping.items():
        text = text.replace(placeholder, value)
    return text
