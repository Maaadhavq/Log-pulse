"""Live stream: logs sent to the HTTP API (python -m logpulse serve) and the analyses they triggered."""
from __future__ import annotations

import html
import json
import os
import urllib.request

import pandas as pd
import streamlit as st

from ui import components as ui
from ui import data

API_URL = os.environ.get("LOGPULSE_API_URL", "http://127.0.0.1:8000").rstrip("/")
st.title("Live stream")
st.caption(f"Log shippers POST lines to {API_URL}/api/logs; all four agents re-run on everything received every few "
           "seconds and this dashboard follows the newest run.")


def get(path: str):
    try:
        with urllib.request.urlopen(API_URL + path, timeout=1.0) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def post(path: str, payload: dict):
    headers = {"Content-Type": "application/json"}
    if os.environ.get("LOGPULSE_API_TOKEN"):
        headers["X-API-Key"] = os.environ["LOGPULSE_API_TOKEN"]
    req = urllib.request.Request(API_URL + path, data=json.dumps(payload).encode("utf-8"), headers=headers,
                                 method="POST")
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode("utf-8"))


@st.fragment(run_every=3.0)
def status() -> None:
    s = get("/api/status")
    if not s:
        ui.empty("The live API is not running. Start it with `python -m logpulse serve` (Docker: the api service), then "
                 "stream logs: `python scripts/ship_logs.py data/raw/OpenStack --rate 5000`.")
        return
    c = st.columns(4)
    c[0].markdown(ui.stat_tile("Lines received", f"{s['received_total']:,}"), unsafe_allow_html=True)
    c[1].markdown(ui.stat_tile("Waiting for analysis", f"{s['pending_lines']:,}"), unsafe_allow_html=True)
    c[2].markdown(ui.stat_tile("Analysed", f"{s['analyzed_lines']:,}"), unsafe_allow_html=True)
    run_badge = ui.badge("warning", "analysing") if s.get("analysis_running") else ui.badge("good", "idle")
    c[3].markdown(ui.stat_tile("Analysis", run_badge, sub=f"every {s.get('interval_s')} s · server peak "
                                                         f"{s.get('peak_memory_mb')} MB"), unsafe_allow_html=True)
    left, right = st.columns([2, 3])
    with left:
        st.markdown("**Sources**")
        st.dataframe(pd.DataFrame([{"source": k, "lines": v} for k, v in (s.get("sources") or {}).items()]),
                     hide_index=True, width="stretch", row_height=ui.row_height())
    with right:
        st.markdown("**Recent analyses**")
        runs = pd.DataFrame(s.get("recent_runs") or [])
        if runs.empty:
            st.caption("No analysis yet.")
        else:
            st.dataframe(runs[[c for c in ("finished_at", "lines_analyzed", "anomalies", "incidents", "seconds", "status")
                               if c in runs]], hide_index=True, width="stretch", row_height=ui.row_height())
    if s.get("last_error"):
        st.error(f"Last analysis failed: {s['last_error']}")


status()
a, b = st.columns([1, 3])
if a.button("Analyse now", type="primary", icon=":material/play_arrow:"):
    with st.spinner("Running all four agents on everything received…"):
        try:
            res = post("/api/analyze", {})
            st.toast(f"analysed: {(res.get('run') or {}).get('status', 'nothing new')}")
            st.cache_data.clear()
        except Exception as ex:
            st.error(f"API error: {ex}")
with st.expander("Send log lines from here"):
    src = st.text_input("Source (file / stream name)", "manual.log")
    text = st.text_area("Log lines, one per line", height=140)
    if st.button("Send") and text.strip():
        try:
            res = post("/api/logs", {"source": src, "lines": text.splitlines()})
            st.success(f"accepted {res['accepted']} lines into {html.escape(res['source'])}")
        except Exception as ex:
            st.error(f"API error: {ex}")
