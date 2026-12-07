"""Agents (docs/UI-PROMPT.md §3.7): the multi-agent workflow, live while Run pipeline works, then each step's
timing, LLM calls, rows in -> out, outputs, Verifier verdicts and LLM calls from the run trace."""
from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from logpulse import trace
from ui import components as ui
from ui import data, runner, theme

ss = st.session_state
st.title("Agents")
st.caption("Ingest → Log Analysis → Correlation (⇄ zoom handoff to Log Analysis) → Prediction → Advisor. "
           "Code computes every number; the Verifier checks every generated sentence.")


@st.fragment(run_every=1.0)
def live() -> None:
    jid = ss.get("job")
    j = runner.job(jid)
    rid = jid if j else data.run_id()
    if not rid:
        ui.empty("No run yet: pick a dataset in the top bar and press Run pipeline.")
        return
    events = trace.read_trace(rid)
    stages = ui.pipeline_state(events)
    head = f"Run {rid}" + (f" · running on {j['path']}" if j and j["status"] == "running" else "")
    ui.md(f"<div class='lp-muted' style='margin-bottom:6px'>{head}</div>")
    ui.md(ui.pipeline_html(stages, zoomed=any(s.get("passes", 1) > 1 for s in stages)))


live()
rid = data.run_id()
if not rid:
    st.stop()
events = data.trace_events(rid)
stages = ui.pipeline_state(events)

st.subheader("Steps")
cols = st.columns(len(stages))
for k, s in enumerate(stages):
    with cols[k].popover(f"{s['label']}: view output", width="stretch"):
        st.json(s.get("outputs") or {}, expanded=False)
ends = [e for e in events if e.get("event") == "end" and e.get("agent") != "orchestrator"]
st.dataframe(pd.DataFrame([{"agent": e["agent"], "seconds": round(float(e.get("duration_ms") or 0) / 1000, 2),
                            "LLM calls": e.get("llm_calls"),
                            "outputs": json.dumps(e.get("outputs"), default=str)[:240]} for e in ends]),
             hide_index=True, width="stretch", row_height=ui.row_height())

tools_ev = [e for e in events if e.get("event") == "tool"]
if tools_ev and not theme.projector():
    st.subheader("Log Analysis tool steps")
    st.dataframe(pd.DataFrame([{"tool": e.get("tool"), "seconds": round(float(e.get("duration_ms") or 0) / 1000, 2),
                                "outputs": json.dumps(e.get("outputs"), default=str)[:200]} for e in tools_ev]),
                 hide_index=True, width="stretch", row_height=ui.row_height())
zr = [z for e in ends if e["agent"] == "correlation" for z in (e.get("outputs") or {}).get("zoom_requests") or []]
if zr:
    st.subheader("Zoom handoff (Correlation → Log Analysis)")
    st.dataframe(pd.DataFrame(zr), hide_index=True, width="stretch", row_height=ui.row_height())
verdicts = [e for e in events if e.get("event") == "verdict"]
st.subheader("Verifier verdicts")
if verdicts:
    st.dataframe(pd.DataFrame([{"for agent": e.get("checked_for"), "kind": e.get("kind"), "verdict": e.get("verdict"),
                                "text from": e.get("source"), "rejected": ", ".join(e.get("rejected") or [])}
                               for e in verdicts]), hide_index=True, width="stretch", row_height=ui.row_height())
    st.caption("rules = LLM off; approved = LLM text passed; fallback = LLM text rejected and the rules text used.")
calls = [e for e in events if e.get("event") == "llm_call"]
if calls:
    st.subheader("LLM calls")
    st.dataframe(pd.DataFrame([{k: e.get(k) for k in ("agent", "kind", "model", "ok", "stop_reason", "error",
                                                      "input_tokens", "output_tokens", "latency_ms")} for e in calls]),
                 hide_index=True, width="stretch", row_height=ui.row_height())
with st.expander("Raw trace (JSON lines)"):
    st.json(events, expanded=False)
