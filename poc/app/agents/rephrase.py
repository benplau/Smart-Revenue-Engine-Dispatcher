"""Agent 9 - AI Rephrase Agent.

Rephrases RM notes for clarity while preserving meaning.
"""
from __future__ import annotations

import re

from app.agents.base import call_llm


SYSTEM = (
    "You are a banking RM writing assistant. Rewrite the note in professional, "
    "concise business English. Preserve facts, numbers, and named entities. "
    "Return only the rewritten text."
)


def _deterministic(text: str) -> str:
    if not text:
        return text
    # Minimal cleanup: normalise whitespace, fix 'i ' -> 'I ', ensure final period.
    out = re.sub(r"\s+", " ", text.strip())
    out = re.sub(r"(^|\s)i(\s|\'|$)", lambda m: m.group(1) + "I" + m.group(2), out)
    if out and out[-1] not in ".!?":
        out += "."
    out = out[0].upper() + out[1:] if out else out
    return out


def rephrase(text: str) -> str:
    result = call_llm(SYSTEM, text, max_tokens=300)
    return result or _deterministic(text)
