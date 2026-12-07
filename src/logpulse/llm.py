"""One LLM wrapper (ARCHITECTURE.md §6). explain() ALWAYS returns usable text.

LLM_PROVIDER (from .env):
  none  -> rules text, no call (default; the provider is not chosen yet)
  fake  -> test double; simulates faults with LOGPULSE_LLM_FAULT
           (none_key | timeout | 429 | bad_json | fake_numbers | fake_id)
A real provider adapter is added in _call_provider() once the team picks one (Day 2).
Facts are masked before any call and the reply goes through the Verifier.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

from dotenv import load_dotenv

from . import masking, verifier

load_dotenv()

SYSTEM = (
    "You explain log-analysis results to an on-call engineer. Use ONLY the facts given. "
    "Never invent numbers, IDs, times or service names. If the facts are not enough, say "
    "'needs human review' and list what was found. Plain sentences, at most 120 words."
)

TASKS = {
    "findings_summary": "Summarise the key findings: dataset profile, top anomalies, affected services, early signals.",
    "incident_narrative": "Name this incident in a few words and narrate the chain of events from the first anomaly.",
    "prediction_explanation": "Explain why this service is at risk and what to do next, using the drivers and actions.",
    "advisor_answer": "Answer the user's question from the facts only, citing anomaly IDs and log line numbers.",
}


@dataclass
class Explanation:
    text: str
    source: str  # "llm" | "rules"
    verdict: str  # "rules" | "approved" | "retried_approved" | "fallback"
    rejected: list[str] = field(default_factory=list)


def provider() -> str:
    return (os.environ.get("LLM_PROVIDER") or "none").strip().lower()


def _budget(ctx) -> int:
    return int(ctx.settings["llm"]["max_calls_per_run"]) if ctx is not None else 10


def _prompt(kind: str, masked: dict) -> str:
    facts = json.dumps(masked["facts"], default=str, indent=1)[:12000]
    return (
        f"{SYSTEM}\n\nTask: {TASKS.get(kind, 'Summarise the facts.')}\n\n"
        f"Facts (JSON):\n{facts}\n\nRules-based version, for reference:\n{masked['reference']}"
    )


def _fake(prompt: str, reference: str) -> str | None:
    fault = (os.environ.get("LOGPULSE_LLM_FAULT") or "").strip().lower()
    if fault in {"none_key", "timeout", "429"}:
        return None
    if fault == "bad_json":
        return ""
    if fault == "fake_numbers":
        return reference + " The error rate peaked at 97.3% during the incident."
    if fault == "fake_id":
        return reference + " See A-9999 for the full evidence."
    return reference


def _call_provider(prov: str, prompt: str, timeout_s: float) -> str | None:
    """Real provider adapter goes here once chosen. Must return None on any failure."""
    return None


def _call(prov: str, prompt: str, reference: str, ctx) -> str | None:
    if ctx is not None:
        ctx.llm_calls += 1
    if prov == "fake":
        return _fake(prompt, reference)
    timeout = float(ctx.settings["llm"]["timeout_s"]) if ctx is not None else 20.0
    try:
        return _call_provider(prov, prompt, timeout)
    except Exception:
        return None


def explain(kind: str, facts: Any, fallback: str, ctx=None, agent: str = "?") -> Explanation:
    """Word computed facts. On no provider, budget exhausted, failure or failed verification: rules text."""
    prov = provider()

    def done(exp: Explanation) -> Explanation:
        if ctx is not None:
            ctx.log_verdict(agent, kind, exp.verdict, exp.rejected, exp.source)
        return exp

    if prov == "none":
        return done(Explanation(fallback, "rules", "rules"))
    if ctx is not None and ctx.llm_calls >= _budget(ctx):
        return done(Explanation(fallback, "rules", "rules"))

    masked, mapping = masking.mask({"facts": facts, "reference": fallback})
    prompt = _prompt(kind, masked)
    reply = _call(prov, prompt, masked["reference"], ctx)
    if not reply:
        return done(Explanation(fallback, "rules", "fallback"))
    text = masking.unmask(reply, mapping)
    v = verifier.check(text, facts)
    if v.ok:
        return done(Explanation(text, "llm", "approved"))

    if ctx is None or ctx.llm_calls < _budget(ctx):
        retry = prompt + (
            f"\n\nYour previous answer used values that are not in the facts: {v.rejected}. "
            "Rewrite it using only values from the facts."
        )
        reply2 = _call(prov, retry, masked["reference"], ctx)
        if reply2:
            text2 = masking.unmask(reply2, mapping)
            v2 = verifier.check(text2, facts)
            if v2.ok:
                return done(Explanation(text2, "llm", "retried_approved", v.rejected))
            return done(Explanation(fallback, "rules", "fallback", v.rejected + v2.rejected))
    return done(Explanation(fallback, "rules", "fallback", v.rejected))
