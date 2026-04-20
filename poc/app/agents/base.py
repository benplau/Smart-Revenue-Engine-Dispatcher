"""Shared helpers for poc3 agents.

Every agent supports two modes:
  1) LLM-backed (OpenRouter/Google ADK) when credentials are configured.
  2) Deterministic fallback when no credentials are available.

The deterministic path is purposely rich so the PoC is demonstrable offline.
"""
from __future__ import annotations

import os
from typing import Optional


def llm_enabled() -> bool:
    if os.getenv("ENABLE_LLM", "").strip() not in ("1", "true", "yes"):
        return False
    return bool(os.getenv("OPENROUTER_API_KEY") or os.getenv("GOOGLE_API_KEY"))


_LITELLM_QUIETED = False


def _quiet_litellm() -> None:
    """Silence litellm's verbose stdout banners on every call."""
    global _LITELLM_QUIETED
    if _LITELLM_QUIETED:
        return
    try:
        import litellm  # type: ignore

        litellm.suppress_debug_info = True
        litellm.set_verbose = False
        try:
            import logging
            logging.getLogger("LiteLLM").setLevel(logging.ERROR)
            logging.getLogger("litellm").setLevel(logging.ERROR)
        except Exception:
            pass
    except Exception:
        pass
    _LITELLM_QUIETED = True


def call_llm(system_prompt: str, user_prompt: str, max_tokens: int = 800) -> Optional[str]:
    """Best-effort LLM call. Returns None if not available or on failure.

    Uses litellm (already a project dep via google-adk) for provider-agnostic calls.
    """
    if not llm_enabled():
        return None
    try:
        import litellm  # type: ignore

        _quiet_litellm()
        model = os.getenv("LLM_MODEL", "openrouter/google/gemini-2.5-flash")
        response = litellm.completion(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=max_tokens,
            temperature=0.4,
        )
        return response["choices"][0]["message"]["content"].strip()
    except Exception:
        return None


def normalize_rationale(items) -> list:
    """Coerce rationale items into [{source, text}] shape, tolerating LLM quirks.

    Accepts:
      - list of dicts with any keys (maps known keys, falls back sensibly),
      - list of strings (becomes {source: 'heuristic', text: ...}),
      - None / anything else (returns []).
    """
    if not items:
        return []
    if not isinstance(items, list):
        return []
    out = []
    for item in items:
        if isinstance(item, dict):
            source = item.get("source") or item.get("src") or item.get("type") or "heuristic"
            text = item.get("text") or item.get("reason") or item.get("explanation") or ""
            if not text:
                text = " ".join(f"{k}: {v}" for k, v in item.items() if isinstance(v, (str, int, float)))
            out.append({"source": str(source), "text": str(text)})
        elif isinstance(item, str):
            out.append({"source": "heuristic", "text": item})
        else:
            out.append({"source": "heuristic", "text": str(item)})
    return out


def rationale(source: str, text: str) -> dict:
    """Standard rationale envelope."""
    return {"source": source, "text": text}
