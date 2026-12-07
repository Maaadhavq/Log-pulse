"""Playbook lookups: pattern -> actions with confidence, impact and recovery time. We recommend; humans act."""
from __future__ import annotations

from functools import lru_cache

import yaml

from .settings import ROOT


@lru_cache(maxsize=1)
def playbook() -> dict:
    p = ROOT / "config" / "playbook.yaml"
    if not p.exists():
        return {"default": {"signals": [], "keywords": [], "actions": []}}
    with open(p, encoding="utf-8") as f:
        return (yaml.safe_load(f) or {}).get("patterns", {})


def match(signals: list[str], text: str = "") -> list[str]:
    """Return the playbook patterns whose signals or keywords match, most specific first."""
    low = text.lower()
    hits = []
    for name, spec in playbook().items():
        if name == "default":
            continue
        if any(s in signals for s in spec.get("signals", [])) or any(k in low for k in spec.get("keywords", [])):
            hits.append(name)
    return hits or ["default"]


def actions_for(signals: list[str], text: str = "") -> list[dict]:
    out, seen = [], set()
    for name in match(signals, text):
        for a in playbook().get(name, {}).get("actions", []):
            if a["action"] not in seen:
                seen.add(a["action"])
                out.append({**a, "pattern": name})
    return out
