"""Log Analysis Agent (Day 1, Milestones 1 + 2): ingest + detect + evidence + findings.

All numbers come from the tools below; the LLM (if any) only words the findings summary, through the Verifier.
"""
from __future__ import annotations

from pathlib import Path

from .. import llm
from ..analysis import detectors, features, findings, fusion
from ..ingest import reader


def run(state: dict, ctx) -> dict:
    profile = reader.ingest(Path(state["input_path"]), ctx)
    ctx.profile = profile
    out = detect(state, ctx)
    out["profile"] = {k: profile[k] for k in ("n_files", "formats", "n_lines", "n_events", "parse_rate",
                                             "ts_rate", "time_start", "time_end", "n_templates")}
    out["services"] = list(profile["services"])[:10]
    return out


def detect(state: dict, ctx) -> dict:
    win = features.build(ctx)
    votes = detectors.run_all(ctx, win)
    n_anomalies = fusion.fuse_and_store(ctx, votes)
    f = findings.build(ctx)
    exp = llm.explain("findings_summary", f["facts"], f["summary_rules"], ctx=ctx, agent="log_analysis")
    findings.write(ctx, f, exp)
    return {"n_anomalies": n_anomalies, "window_s": win.get("window_s"), "summary_source": exp.source,
            "summary": exp.text}


def zoom(state: dict, ctx) -> dict:
    """Re-run detection at finer windows around the incidents Correlation asked about (Day 2)."""
    return {"zoomed": len(state.get("zoom_requests") or []), "note": "zoom handoff is a Day 2 feature"}
