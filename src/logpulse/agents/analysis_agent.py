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
    for table in ("anomalies", "sessions", "windows"):  # re-runs (`analyze`) start clean
        ctx.con.execute(f"DELETE FROM {table}")
    feats = features.build(ctx)
    det = detectors.run_all(ctx, feats)
    n_anomalies = fusion.fuse_and_store(ctx, det)
    f = findings.build(ctx)
    exp = llm.explain("findings_summary", f["facts"], f["summary_rules"], ctx=ctx, agent="log_analysis")
    findings.write(ctx, f, exp)
    votes = det.get("votes")
    fired = {d: int(votes[f"{d}_fired"].sum()) for d in ("D1", "D2", "D3", "D4")} if votes is not None else {}
    return {"n_anomalies": n_anomalies, "window_s": ctx.window_info.get("window_s"),
            "n_windows": ctx.window_info.get("n_windows"), "baseline_start": ctx.window_info.get("baseline_start"),
            "baseline_end": ctx.window_info.get("baseline_end"), "windows_fired": fired,
            "summary_source": exp.source, "summary": exp.text}


def zoom(state: dict, ctx) -> dict:
    """Re-run detection at finer windows around the incidents Correlation asked about (Day 2)."""
    return {"zoomed": len(state.get("zoom_requests") or []), "note": "zoom handoff is a Day 2 feature"}
