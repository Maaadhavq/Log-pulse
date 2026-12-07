"""Log Analysis Agent (Day 1, Milestones 1 + 2): ingest + detect + evidence + findings.

All numbers come from the tools below; the LLM (if any) only words the findings summary, through the Verifier.
Every tool step writes a trace line (agent=log_analysis, event=tool) so the Agents page shows what the agent did.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable

from .. import llm
from ..analysis import detectors, features, findings, fusion, sequences
from ..ingest import reader


def _step(ctx, tool: str, fn: Callable[[], Any], brief: Callable[[Any], dict]) -> Any:
    t0 = time.perf_counter()
    result = fn()
    ctx.trace.event(agent="log_analysis", event="tool", tool=tool,
                    duration_ms=round(1000 * (time.perf_counter() - t0), 1), outputs=brief(result))
    return result


def run(state: dict, ctx) -> dict:
    profile = _step(ctx, "ingest", lambda: reader.ingest(Path(state["input_path"]), ctx),
                    lambda p: {"files": p["n_files"], "formats": p["formats"], "events": p["n_events"],
                               "parse_rate": p["parse_rate"], "templates": p["n_templates"]})
    ctx.profile = profile
    out = detect(state, ctx)
    out["profile"] = {k: profile[k] for k in ("n_files", "formats", "n_lines", "n_events", "parse_rate",
                                             "ts_rate", "time_start", "time_end", "n_templates")}
    out["services"] = list(profile["services"])[:10]
    return out


def detect(state: dict, ctx) -> dict:
    for table in ("anomalies", "sessions", "windows"):  # re-runs (`analyze`) start clean
        ctx.con.execute(f"DELETE FROM {table}")
    feats = _step(ctx, "windows_and_baseline", lambda: features.build(ctx),
                  lambda f: {k: ctx.window_info.get(k) for k in ("window_s", "n_windows", "baseline_start",
                                                                 "baseline_end", "n_sessions")})
    det = _step(ctx, "window_detectors_D1_D4", lambda: detectors.run_all(ctx, feats),
                lambda d: {k: int(d["votes"][f"{k}_fired"].sum()) for k in ("D1", "D2", "D3", "D4")}
                if not d.get("empty") else {})
    srec, ssum = _step(ctx, "session_detectors_D1_D2_D3_D5", lambda: sequences.detect(ctx, feats),
                       lambda r: r[1])
    n_anomalies = _step(ctx, "fusion_spikes_evidence", lambda: fusion.fuse_and_store(ctx, det, srec),
                        lambda n: {"confirmed": n, "normal_spikes": ctx.window_info.get("n_normal_spikes", 0)})
    f = _step(ctx, "findings", lambda: findings.build(ctx), lambda f: {"anomalies": f["facts"]["n_anomalies"]})
    exp = llm.explain("findings_summary", f["facts"], f["summary_rules"], ctx=ctx, agent="log_analysis")
    findings.write(ctx, f, exp)
    votes = det.get("votes")
    fired = {d: int(votes[f"{d}_fired"].sum()) for d in ("D1", "D2", "D3", "D4")} if votes is not None else {}
    return {"n_anomalies": n_anomalies, "window_s": ctx.window_info.get("window_s"),
            "n_windows": ctx.window_info.get("n_windows"), "baseline_start": ctx.window_info.get("baseline_start"),
            "baseline_end": ctx.window_info.get("baseline_end"), "windows_fired": fired, "sessions": ssum,
            "summary_source": exp.source, "summary": exp.text}


def zoom(state: dict, ctx) -> dict:
    """Re-run detection at finer windows around the incidents Correlation asked about (Day 2)."""
    return {"zoomed": len(state.get("zoom_requests") or []), "note": "zoom handoff is a Day 2 feature"}
