"""LogPulse dashboard (Streamlit). Run: streamlit run app/dashboard.py

Reads only through logpulse.store (short-lived read-only connections) and the tables in schema.py, so it keeps
working while a run or the live API republishes the database. Pages follow the demo path in CLAUDE.md §7, plus Live.
Charts: one measure per chart (no dual axes), categorical colours in a fixed order per service, status colours only
for state (risk, anomaly) and always with a text label, light and dark steps chosen separately.
"""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from logpulse import store, trace
from logpulse.agents import tools
from logpulse.agents.advisor_agent import answer
from logpulse.settings import artifacts_dir

st.set_page_config(page_title="LogPulse", page_icon=":material/monitor_heart:", layout="wide")

# ---------------------------------------------------------------- theme (dataviz reference palette, validated)
try:
    DARK = st.context.theme.type == "dark"
except Exception:
    DARK = False
SERIES = (["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"] if DARK else
          ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"])
INK, INK2 = ("#efefef", "#9c9c9c") if DARK else ("#191919", "#666666")
GRID, AXIS, SURFACE = ("#303030", "#474747", "#191919") if DARK else ("#e7e7e7", "#c2c2c2", "#ffffff")
BAND = "rgba(255,255,255,0.07)" if DARK else "rgba(11,11,11,0.06)"
STATUS = {"good": "#0aac23", "warning": "#fbb315", "serious": "#f18a59", "critical": "#dc3c3d"}
RISK = {"H": ("High", "critical", "red", ":material/priority_high:"),
        "M": ("Medium", "warning", "orange", ":material/warning:"),
        "L": ("Low", "good", "green", ":material/check_circle:")}
SEVERITY = {"high": "red", "medium": "orange", "low": "gray"}
FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'
API_URL = os.environ.get("LOGPULSE_API_URL", "http://127.0.0.1:8000").rstrip("/")


def q(sql: str, params: list | None = None) -> pd.DataFrame:
    return store.try_read_df(sql, params)


def rq(sql: str, params: list | None = None) -> pd.DataFrame:  # for tools.* (they handle errors themselves)
    return store.read_df(sql, params)


def jl(v, default=None):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return default
    return v if v is not None else default


def num(v, fmt: str = ",.4g") -> str:
    return format(v, fmt) if isinstance(v, (int, float)) and v == v else "–"


def fig_base(height: int = 300, title: str | None = None) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=40 if title else 10, b=8),
        title=dict(text=title, font=dict(size=14, color=INK), x=0, xanchor="left") if title else None,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", font=dict(family=FONT, color=INK2, size=12),
        legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0, font=dict(color=INK2)),
        hoverlabel=dict(bgcolor=SURFACE, font=dict(color=INK, family=FONT), bordercolor=AXIS))
    fig.update_xaxes(showgrid=False, linecolor=AXIS, tickcolor=AXIS, ticks="outside", zeroline=False, automargin=True)
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zeroline=False, automargin=True)  # long labels push the margin
    return fig


def show(fig: go.Figure) -> None:
    st.plotly_chart(fig, width="stretch", theme=None, config={"displaylogo": False})


def risk_badge(risk: str, extra: str = "") -> None:
    label, _, color, icon = RISK.get(risk, (risk, "", "gray", None))
    st.badge(f"{label} risk{extra}", icon=icon, color=color)


def api_get(path: str, timeout: float = 1.0):
    try:
        with urllib.request.urlopen(API_URL + path, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def api_post(path: str, payload: dict, timeout: float = 120.0):
    headers = {"Content-Type": "application/json"}
    if os.environ.get("LOGPULSE_API_TOKEN"):
        headers["X-API-Key"] = os.environ["LOGPULSE_API_TOKEN"]
    req = urllib.request.Request(API_URL + path, data=json.dumps(payload).encode("utf-8"), headers=headers,
                                 method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


# ---------------------------------------------------------------- sidebar
PAGES = ["Overview", "Trends", "Anomalies", "Incidents", "Predictions", "Ask", "Agents", "Validation", "Live"]
ICONS = [":material/dashboard:", ":material/show_chart:", ":material/crisis_alert:", ":material/account_tree:",
         ":material/trending_up:", ":material/forum:", ":material/hub:", ":material/fact_check:",
         ":material/sensors:"]
st.sidebar.title("LogPulse")
st.sidebar.caption("Predictive incident intelligence: 4 agents + Verifier")
page = st.sidebar.radio("Page", PAGES, format_func=lambda p: p, label_visibility="collapsed",
                        captions=None)

runs = q("SELECT * FROM runs ORDER BY started_at DESC LIMIT 1")
live = api_get("/api/status", timeout=0.5)

with st.sidebar:
    if not runs.empty:
        r0 = runs.iloc[0]
        st.caption(f"Run `{r0['run_id']}` · {r0['status']} · input `{Path(str(r0['input_path'])).name}` · "
                   f"LLM: {r0['llm_provider']} ({int(r0['llm_calls'] or 0)} calls)")
    if live:
        st.success(f"Live API: {live['received_total']:,} lines received, {live['pending_lines']:,} pending",
                   icon=":material/sensors:")
    auto = st.toggle("Refresh when a new run lands", value=bool(live), help="Checks every 5 s")
    with st.expander("Analyse a log file"):
        up = st.file_uploader("Log file", type=None, label_visibility="collapsed")
        if up is not None and st.button("Run all four agents", type="primary"):
            dest = artifacts_dir() / "uploads" / Path(up.name).name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(up.getvalue())
            from logpulse.agents.graph import run_pipeline

            with st.spinner(f"Analysing {up.name}…"):
                res = run_pipeline(dest)
            st.toast(f"Run {res['run_id']}: {res['status']}")
            st.rerun()


@st.fragment(run_every=5)
def _watch_for_new_runs() -> None:
    latest = trace.latest_run_id()
    if "seen_run" not in st.session_state:
        st.session_state.seen_run = latest
    elif latest != st.session_state.seen_run:
        st.session_state.seen_run = latest
        st.rerun(scope="app")


if auto:
    with st.sidebar:
        _watch_for_new_runs()

if runs.empty and page not in ("Live", "Validation"):
    st.title("LogPulse")
    st.info("No analysed run yet. Run `python -m logpulse run data/sample/OpenStack_2k.log`, upload a log file in "
            "the sidebar, or send logs to the live API (`python -m logpulse serve`).")
    st.stop()

run = runs.iloc[0] if not runs.empty else None
SERVICES = q("SELECT service, count(*) AS n FROM events WHERE service IS NOT NULL GROUP BY 1 ORDER BY n DESC, 1")
TOP8 = SERVICES["service"].tolist()[:8] if not SERVICES.empty else []
COLOR = {s: SERIES[i] for i, s in enumerate(TOP8)}  # colour follows the service, never its rank in a filter


def svc_color(s: str) -> str:
    return COLOR.get(s, INK2)


# ---------------------------------------------------------------- pages
def page_overview() -> None:
    st.title("Overview")
    f = {}
    p = artifacts_dir() / "findings.json"
    if p.exists():
        f = json.loads(p.read_text(encoding="utf-8"))
    n_anom = q("SELECT count(*) FILTER (WHERE NOT coalesce(is_normal_spike, false)) AS a, "
               "count(*) FILTER (WHERE is_normal_spike) AS s FROM anomalies")
    n_inc = q("SELECT count(*) AS n FROM incidents")
    c = st.columns(3) + st.columns(3)
    c[0].metric("Log lines", f"{int(run['n_lines'] or 0):,}", border=True)
    c[1].metric("Parse rate", f"{100 * float(run['parse_rate'] or 0):.1f}%", border=True)
    c[2].metric("Services", f"{len(SERVICES)}", border=True)
    c[3].metric("Anomalies", f"{int(n_anom.iloc[0]['a']) if not n_anom.empty else 0}", border=True,
                help="confirmed by two or more detectors (or one very strong signal)")
    c[4].metric("Incidents", f"{int(n_inc.iloc[0]['n']) if not n_inc.empty else 0}", border=True)
    c[5].metric("Normal spikes", f"{int(n_anom.iloc[0]['s']) if not n_anom.empty else 0}", border=True,
                help="volume spikes the S5 classifier judged normal, each with a reason")
    st.caption(f"Time range {f.get('time_start', '?')} → {f.get('time_end', '?')} · formats "
               f"{', '.join(k for k in (jl(run['formats'], {}) or {}) if k != 'skipped')} · window {num(run['window_s'], 'g')} s · "
               f"normal period (baseline) {run['baseline_start']} → {run['baseline_end']}")

    st.subheader("Service health")
    preds = tools.predictions(rq, 200)
    end = {p["service"]: p for p in preds if (p.get("drivers") or {}).get("label") == "end of the logs"}
    worst = {}
    for p in preds:
        if p["service"] not in worst or p["risk_score"] > worst[p["service"]]["risk_score"]:
            worst[p["service"]] = p
    counts = q("SELECT service, count(*) AS n FROM anomalies WHERE NOT coalesce(is_normal_spike, false) GROUP BY 1")
    counts = dict(zip(counts["service"], counts["n"])) if not counts.empty else {}
    svcs = SERVICES["service"].tolist()[:12]
    cols = st.columns(min(4, max(1, len(svcs))))
    for i, s in enumerate(svcs):
        with cols[i % len(cols)].container(border=True):
            st.markdown(f"**{s}**")
            now, peak = end.get(s), worst.get(s)
            if now:
                risk_badge(now["risk"], f" now · {num(now['risk_score'], '.0f')}")
            else:
                st.badge("No prediction", color="gray")
            if peak and peak is not now and peak["risk"] in ("H", "M"):
                st.caption(f"Peak: {RISK[peak['risk']][0]} {num(peak['risk_score'], '.0f')} "
                           f"({peak['drivers'].get('label')}, {peak['prediction_id']})")
            st.caption(f"{counts.get(s, 0)} anomalies · "
                       f"{int(SERVICES.set_index('service').loc[s, 'n']):,} lines")

    if f.get("summary"):
        st.subheader("Findings")
        st.write(f["summary"])
        st.caption(f"Written by: {f.get('summary_source', 'rules')} · Verifier: {f.get('verifier_verdict', '–')}")

    left, right = st.columns([2, 3])
    with left:
        lv = q("SELECT level, count(*) AS n FROM events GROUP BY 1 ORDER BY n DESC")
        if not lv.empty:
            fig = fig_base(260, "Lines per level")
            fig.add_bar(y=lv["level"].astype(str), x=lv["n"], orientation="h", marker_color=SERIES[0],
                        text=[f"{n:,}" for n in lv["n"]], textposition="outside", textfont=dict(color=INK2),
                        hovertemplate="%{y}: %{x:,} lines<extra></extra>", cliponaxis=False)
            fig.update_layout(bargap=0.35, showlegend=False)
            fig.update_xaxes(showgrid=True, gridcolor=GRID, type="log", title="lines (log scale)")
            fig.update_yaxes(showgrid=False, autorange="reversed")
            show(fig)
    with right:
        st.markdown("**Most frequent message types**")
        st.dataframe(q("SELECT template_id AS id, template, n AS lines, max_level AS level FROM templates "
                       "ORDER BY n DESC, template_id LIMIT 12"), hide_index=True, width="stretch", height=260)
    if f.get("early_signals"):
        st.subheader("Early signals")
        st.dataframe(pd.DataFrame([{"anomaly": e.get("anomaly_id"), "service": e.get("service"),
                                    "window": e.get("window_start"),
                                    "signal": (e.get("strongest_signal") or {}).get("metric"),
                                    "observed": (e.get("strongest_signal") or {}).get("observed"),
                                    "baseline": (e.get("strongest_signal") or {}).get("baseline"),
                                    "z": (e.get("strongest_signal") or {}).get("z")} for e in f["early_signals"]]),
                     hide_index=True, width="stretch")


METRICS = {"n_logs": "Log volume (lines per window)", "error_rate": "Error rate", "warn_rate": "Warn rate",
           "p95_latency_ms": "Latency p95 (ms)", "rate_5xx": "5xx rate", "ram_pct": "RAM used (%)",
           "disk_pct": "Disk used (%)", "vcpu_pct": "vCPU used (%)"}


def _with_gaps(d: pd.DataFrame, window_s: float) -> pd.DataFrame:
    """Insert an empty point wherever windows are missing (collection gaps), so lines break instead of bridging."""
    d = d.sort_values("window_start")
    gap = d["window_start"].diff() > pd.Timedelta(seconds=1.5 * window_s)
    if not gap.any():
        return d
    holes = d.loc[gap, ["window_start"]].copy()
    holes["window_start"] = holes["window_start"] - pd.Timedelta(seconds=window_s / 2)
    return pd.concat([d, holes]).sort_values("window_start")


def page_trends() -> None:
    st.title("Trends")
    w = q("SELECT service, window_start, " + ", ".join(METRICS) + ", in_baseline FROM windows ORDER BY window_start")
    if w.empty:
        st.info("No windows in this run.")
        return
    have = [m for m in METRICS if w[m].notna().any() and (w[m].fillna(0) != 0).any()]
    c1, c2 = st.columns([3, 2])
    pick = c1.multiselect("Services", SERVICES["service"].tolist(), default=TOP8[:4], max_selections=8)
    mets = c2.multiselect("Measures", have, default=[m for m in ("n_logs", "error_rate", "p95_latency_ms", "ram_pct")
                                                     if m in have][:3], format_func=lambda m: METRICS[m])
    a = q("SELECT anomaly_id, service, window_start, scope, severity, signals, is_normal_spike, reason FROM anomalies")
    b0, b1 = run["baseline_start"], run["baseline_end"]
    for m in mets:
        fig = fig_base(300, METRICS[m])
        if pd.notna(b0) and pd.notna(b1):
            fig.add_vrect(x0=b0, x1=b1, fillcolor=BAND, line_width=0, layer="below",
                          annotation_text="normal period (baseline)", annotation_position="top left",
                          annotation_font=dict(color=INK2, size=11))
        for s in pick:
            d = _with_gaps(w[w["service"] == s][["window_start", m]], float(run["window_s"] or 600))
            fig.add_scatter(x=d["window_start"], y=d[m], name=s, mode="lines", line=dict(color=svc_color(s), width=2),
                            connectgaps=False,
                            hovertemplate=f"{s}<br>%{{x}}<br>{METRICS[m]}: %{{y:,.4g}}<extra></extra>")
        if not a.empty:
            pts, normal = [], []
            for r in a.itertuples():
                if r.service not in pick:
                    continue
                sig = {x.get("metric") for x in (jl(r.signals, []) or []) if isinstance(x, dict)}
                on_this = (m in sig or (m == "p95_latency_ms" and "max_latency_ms" in sig)
                           or (m == "n_logs" and (not sig or r.is_normal_spike)))
                if not on_this:
                    continue
                d = w[(w["service"] == r.service) & (w["window_start"] <= r.window_start)].tail(1)
                if d.empty:
                    continue
                item = (d["window_start"].iloc[0], d[m].iloc[0], r)
                (normal if r.is_normal_spike else pts).append(item)
            if pts:
                fig.add_scatter(x=[p[0] for p in pts], y=[p[1] for p in pts], name="anomaly", mode="markers",
                                marker=dict(symbol="diamond", size=12, color=STATUS["critical"],
                                            line=dict(color=SURFACE, width=2)),
                                customdata=[[p[2].anomaly_id, p[2].service, p[2].severity, p[2].scope] for p in pts],
                                hovertemplate="%{customdata[0]} · %{customdata[1]}<br>%{customdata[2]} "
                                              "(%{customdata[3]})<extra>anomaly</extra>")
            if normal:
                fig.add_scatter(x=[p[0] for p in normal], y=[p[1] for p in normal], name="normal spike",
                                mode="markers", marker=dict(symbol="circle-open", size=12, color=INK2,
                                                            line=dict(width=2)),
                                customdata=[[p[2].anomaly_id, (p[2].reason or "")[:120]] for p in normal],
                                hovertemplate="%{customdata[0]}: %{customdata[1]}<extra>normal spike</extra>")
        fig.update_layout(hovermode="closest")
        show(fig)
    with st.expander("Table view"):
        st.dataframe(w[w["service"].isin(pick)][["service", "window_start", *mets, "in_baseline"]], hide_index=True,
                     width="stretch")


def _votes_table(a: dict) -> pd.DataFrame:
    rows = []
    for k, v in (a.get("votes") or {}).items():
        rows.append({"detector": k, "voted": "✓ yes" if v.get("fired") else "✗ no", "score": v.get("score"),
                     "reason": v.get("reason") or ""})
    return pd.DataFrame(rows)


def page_anomalies() -> None:
    st.title("Anomalies")
    allr = tools.top_anomalies(rq, None, 500, include_normal=True)
    if not allr:
        st.success("No anomaly: nothing was confirmed by two or more detectors.")
        return
    c1, c2, c3 = st.columns([2, 3, 2])
    kind = c1.segmented_control("Show", ["Anomalies", "Normal spikes", "All"], default="Anomalies")
    svc = c2.multiselect("Service", sorted({a["service"] for a in allr}))
    sev = c3.pills("Severity", ["high", "medium", "low"], selection_mode="multi")
    rows = [a for a in allr if (kind == "All" or (kind == "Normal spikes") == bool(a.get("is_normal_spike")))
            and (not svc or a["service"] in svc) and (not sev or a.get("severity") in sev)]
    if not rows:
        st.info("Nothing matches these filters.")
        return
    table = pd.DataFrame([{"id": a["anomaly_id"], "service": a["service"], "scope": a.get("scope"),
                           "when": a["window_start"], "severity": a.get("severity"),
                           "detectors": ", ".join(a.get("detectors") or []),
                           "signal": next((f"{s['metric']} {num(s.get('observed'))} vs {num(s.get('baseline'))}"
                                           for s in (a.get("signals") or []) if isinstance(s, dict)), a.get("reason")),
                           "needs review": bool(a.get("needs_review")),
                           "kind": "normal spike" if a.get("is_normal_spike") else "anomaly"} for a in rows])
    ev = st.dataframe(table, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                      height=min(400, 38 + 35 * len(table)))
    sel = ev.selection.rows[0] if ev and ev.selection.rows else 0
    a = rows[sel]
    st.divider()
    st.subheader(f"{a['anomaly_id']} · {a['service']}")
    b = st.container(horizontal=True)
    with b:
        st.badge(a.get("severity", "?"), color=SEVERITY.get(a.get("severity"), "gray"), icon=":material/bolt:")
        st.badge(a.get("scope", "window"), color="gray")
        if a.get("is_normal_spike"):
            st.badge("normal spike", color="green", icon=":material/check_circle:")
        if a.get("needs_review"):
            st.badge("needs human review", color="orange", icon=":material/flag:")
    st.caption(f"{a['window_start']} → {a.get('window_end')}" +
               (f" · session `{a['session_id']}`" if a.get("session_id") else ""))
    if a.get("reason"):
        st.write(a["reason"])
    left, right = st.columns(2)
    with left:
        st.markdown("**Signals vs the normal period**")
        sig = [s for s in (a.get("signals") or []) if isinstance(s, dict)]
        st.dataframe(pd.DataFrame(sig) if sig else pd.DataFrame([{"signal": "template-based (see votes)"}]),
                     hide_index=True, width="stretch")
        st.markdown("**Detector votes** (every detector, voted or not)")
        st.dataframe(_votes_table(a), hide_index=True, width="stretch")
    with right:
        st.markdown("**Evidence: the real log lines**")
        lines = tools.get_log_lines(rq, a.get("evidence_line_nos") or [], limit=10)
        if lines:
            st.code("\n".join(f"{l['file']}:{l['line']}  {l['text']}" for l in lines), language=None,
                    wrap_lines=True)
        else:
            st.caption("No evidence lines.")
        tt = a.get("top_templates") or []
        if tt:
            st.markdown("**Message types in it**")
            st.dataframe(pd.DataFrame(tt), hide_index=True, width="stretch")


def _dot_escape(s: str) -> str:
    return str(s).replace("\\", "\\\\").replace('"', "'")[:70]


def page_incidents() -> None:
    st.title("Incidents")
    incs = tools.incidents(rq, 50)
    if not incs:
        st.info("No incidents: anomalies were not linked across services and time.")
        return
    i = st.selectbox("Incident", incs, format_func=lambda x: f"{x['incident_id']} · {x.get('title')} "
                                                            f"(confidence {num(x['confidence'], '.2f')})")
    b = st.container(horizontal=True)
    with b:
        st.badge(f"root cause: {i['root_cause_candidate']}", color="violet", icon=":material/target:")
        st.badge(f"confidence {num(i['confidence'], '.2f')}", color="blue")
        if i.get("needs_review"):
            st.badge("needs human review", color="orange", icon=":material/flag:")
    st.caption(f"{i['start_ts']} → {i['end_ts']} · services: {', '.join(i.get('services') or [])}")
    st.write(i.get("narrative") or "")
    st.caption(f"Narrative written by: {i.get('narrative_source')}")
    tl = i.get("timeline") or []
    if tl:
        fig = fig_base(120 + 40 * len({t['service'] for t in tl}), "Event timeline")
        fig.add_scatter(x=[t["ts"] for t in tl], y=[t["service"] for t in tl], mode="lines", showlegend=False,
                        line=dict(color=AXIS, width=1, dash="dot"), hoverinfo="skip")
        for s in dict.fromkeys(t["service"] for t in tl):
            pts = [t for t in tl if t["service"] == s]
            fig.add_scatter(x=[t["ts"] for t in pts], y=[s] * len(pts), name=s, mode="markers+text",
                            text=[t["anomaly_id"] for t in pts], textposition="top center",
                            textfont=dict(color=INK2, size=11),
                            marker=dict(size=12, color=svc_color(s), line=dict(color=SURFACE, width=2)),
                            customdata=[[t["anomaly_id"], t.get("severity"), t.get("signal")] for t in pts],
                            hovertemplate="%{customdata[0]} (%{customdata[1]})<br>%{customdata[2]}<extra></extra>")
        fig.add_annotation(x=tl[0]["ts"], y=tl[0]["service"], text="first signal", showarrow=True, arrowhead=0,
                           ax=0, ay=28, font=dict(color=INK2, size=11), arrowcolor=AXIS)
        fig.update_yaxes(showgrid=False, type="category")
        fig.update_xaxes(showgrid=True, gridcolor=GRID)
        show(fig)

        st.markdown("**Evidence graph**: services → anomalies → log lines")
        edge, fontc = AXIS, INK
        dot = ["digraph G {", "rankdir=LR; bgcolor=\"transparent\"; nodesep=0.25; ranksep=0.6;",
               f'node [fontname="Segoe UI", fontsize=10, color="{edge}", fontcolor="{fontc}", shape=box, '
               f'style="rounded"]; edge [color="{edge}", arrowsize=0.6];']
        for s in dict.fromkeys(t["service"] for t in tl):
            pen = 3 if s == i["root_cause_candidate"] else 1.5
            dot.append(f'"s:{s}" [label="{_dot_escape(s)}", color="{svc_color(s)}", penwidth={pen}];')
        for t in tl:
            dot.append(f'"a:{t["anomaly_id"]}" [label="{t["anomaly_id"]}\\n{t.get("severity")}", '
                       f'color="{STATUS["critical"]}"];')
            dot.append(f'"s:{t["service"]}" -> "a:{t["anomaly_id"]}";')
            fl = t.get("first_line")
            if fl:
                key = f'l:{fl["file"]}:{fl["line"]}'
                dot.append(f'"{key}" [label="{_dot_escape(fl["file"])}:{fl["line"]}", shape=note, '
                           f'fontcolor="{INK2}"];')
                dot.append(f'"a:{t["anomaly_id"]}" -> "{key}";')
        dot.append("}")
        st.graphviz_chart("\n".join(dot), width="content")
    left, right = st.columns(2)
    with left:
        st.markdown("**Context** (only what the evidence lines show)")
        cx = i.get("context") or {}
        st.dataframe(pd.DataFrame([{"field": k, "value": json.dumps(v) if not isinstance(v, str) else v}
                                   for k, v in cx.items()]), hide_index=True, width="stretch")
    with right:
        st.markdown("**First log line of each anomaly**")
        st.dataframe(pd.DataFrame([{"anomaly": t["anomaly_id"], "service": t["service"], "ts": t["ts"],
                                    "signal": t.get("signal"),
                                    "first line": f"{(t.get('first_line') or {}).get('file')}:"
                                                  f"{(t.get('first_line') or {}).get('line')}"} for t in tl]),
                     hide_index=True, width="stretch")


def page_predictions() -> None:
    st.title("Predictions")
    preds = tools.predictions(rq, 200)
    if not preds:
        st.info("No predictions in this run.")
        return
    preds = sorted(preds, key=lambda p: -p["risk_score"])
    fig = fig_base(90 + 30 * min(len(preds), 15), "Risk score (0–100)")
    for code in ("H", "M", "L"):
        ps = [p for p in preds[:15] if p["risk"] == code]
        if not ps:
            continue
        fig.add_bar(y=[f"{p['prediction_id']} {p['service']} · {(p.get('drivers') or {}).get('label')}" for p in ps],
                    x=[p["risk_score"] for p in ps], orientation="h", name=RISK[code][0],
                    marker=dict(color=STATUS[RISK[code][1]], line=dict(color=SURFACE, width=2)),
                    text=[num(p["risk_score"], ".0f") for p in ps], textposition="outside",
                    textfont=dict(color=INK2), cliponaxis=False,
                    hovertemplate="%{y}<br>risk %{x:.1f}<extra>" + RISK[code][0] + "</extra>")
    for x, lab in ((40, "Medium ≥ 40"), (70, "High ≥ 70")):
        fig.add_vline(x=x, line=dict(color=AXIS, dash="dash", width=1), annotation_text=lab,
                      annotation_position="top", annotation_font=dict(color=INK2, size=11))
    order = [f"{p['prediction_id']} {p['service']} · {(p.get('drivers') or {}).get('label')}" for p in preds[:15]]
    fig.update_yaxes(categoryorder="array", categoryarray=order[::-1], showgrid=False)
    fig.update_xaxes(range=[0, 105], showgrid=True, gridcolor=GRID)
    fig.update_layout(bargap=0.3, barmode="overlay")
    show(fig)

    for n, p in enumerate(preds):
        d = p.get("drivers") or {}
        with st.expander(f"{p['prediction_id']} · {p['service']} · {RISK.get(p['risk'], (p['risk'],))[0]} risk "
                         f"{num(p['risk_score'], '.0f')} · {d.get('label')}", expanded=n < 2):
            b = st.container(horizontal=True)
            with b:
                risk_badge(p["risk"], f" · {num(p['risk_score'], '.0f')}")
                for rp in d.get("risk_patterns") or []:
                    st.badge(rp, color="violet")
                if p.get("needs_review"):
                    st.badge("needs human review", color="orange", icon=":material/flag:")
            eta = (f"{num(p['eta_minutes_low'], '.0f')}–{num(p['eta_minutes_high'], '.0f')} min "
                   f"({p.get('eta_confidence')})" if p.get("eta_minutes_low") is not None else "no rising trend")
            st.caption(f"As of {d.get('as_of')} · time to alarm level: {eta}")
            st.write(p.get("explanation") or "")
            st.caption(f"Written by: {p.get('explanation_source')} · evidence: {', '.join(p.get('evidence_ids') or [])}")
            left, right = st.columns(2)
            with left:
                st.markdown("**Why** (points add up to the score)")
                st.dataframe(pd.DataFrame(d.get("factors") or []), hide_index=True, width="stretch")
            with right:
                st.markdown("**What next** (we recommend; a human approves)")
                st.dataframe(pd.DataFrame(p.get("actions") or [])[["action", "confidence", "impact", "recovery_time"]]
                             if p.get("actions") else pd.DataFrame(), hide_index=True, width="stretch")
            tr = [t for t in d.get("trends") or [] if isinstance(t, dict)]
            if tr:
                st.dataframe(pd.DataFrame(tr)[[c for c in ("metric", "slope_per_h", "r2", "current", "alarm", "eta_h")
                                               if c in pd.DataFrame(tr)]], hide_index=True, width="stretch")


SUGGESTED = ["What's wrong?", "What should I do?", "What is the root cause?", "Why is CPU high?", "When did it start?"]


def _render_reply(r: dict) -> None:
    st.write(r["answer"])
    b = st.container(horizontal=True)
    with b:
        st.badge(f"source: {r['source']}", color="blue" if r["source"] == "llm" else "gray")
        st.badge(f"intent: {r['intent']}", color="gray")
        if r.get("needs_review"):
            st.badge("needs human review", color="orange", icon=":material/flag:")
    calls = (r.get("facts") or {}).get("tool_calls")
    if calls:
        st.caption("Tools used: " + ", ".join(c["tool"] for c in calls))
    for cid in [c for c in r.get("citations") or [] if str(c).startswith("A-")][:3]:
        a = tools.get_anomaly(rq, cid)
        if a:
            with st.expander(f"Evidence for {cid}"):
                lines = tools.get_log_lines(rq, a.get("evidence_line_nos") or [], limit=5)
                st.code("\n".join(f"{l['file']}:{l['line']}  {l['text']}" for l in lines) or "–", language=None,
                        wrap_lines=True)


def page_ask() -> None:
    st.title("Ask the Advisor")
    st.caption("Answers come from the stored facts and cite anomaly, incident and prediction IDs. It recommends; "
               "it never executes.")
    st.session_state.setdefault("chat", [])
    pick = st.pills("Try", SUGGESTED, selection_mode="single", key="suggest")
    typed = st.chat_input("Ask about these logs…")
    question = typed or (pick if pick and st.session_state.get("last_pick") != pick else None)
    if pick:
        st.session_state.last_pick = pick
    if question:
        with st.spinner("Looking it up…"):
            st.session_state.chat.append((question, answer(question)))
    for qtext, r in st.session_state.chat[::-1]:
        with st.chat_message("user"):
            st.write(qtext)
        with st.chat_message("assistant"):
            _render_reply(r)


def page_agents() -> None:
    st.title("Agents")
    tr = trace.read_trace()
    if not tr:
        st.info("No trace for the latest run.")
        return
    ends = [t for t in tr if t.get("event") == "end" and t.get("agent") != "orchestrator"]
    ran = {}
    for t in ends:
        ran.setdefault(t["agent"], []).append(t)
    zoomed = "zoom" in ran
    names = {"log_analysis": "1 Log Analysis", "correlation": "2 Correlation", "zoom": "zoom (Log Analysis)",
             "prediction": "3 Prediction", "advisor": "4 Advisor"}

    def lab(a: str) -> str:
        ms = sum(float(t.get("duration_ms") or 0) for t in ran.get(a, []))
        calls = sum(int(t.get("llm_calls") or 0) for t in ran.get(a, []))
        return f"{names[a]}\\n{ms / 1000:.1f} s · {calls} LLM" if a in ran else f"{names[a]}\\nnot run"

    dot = ["digraph G {", 'rankdir=LR; bgcolor="transparent"; nodesep=0.35;',
           f'node [fontname="Segoe UI", fontsize=11, shape=box, style="rounded", color="{SERIES[0]}", '
           f'fontcolor="{INK}", penwidth=1.6]; edge [color="{AXIS}", fontcolor="{INK2}", fontsize=9, arrowsize=0.7];',
           f'logs [label="logs\\n(file or live API)", shape=cylinder, color="{AXIS}"];',
           f'verifier [label="Verifier\\n(code, no LLM)", shape=octagon, color="{STATUS["good"]}"];',
           f'out [label="dashboard / CLI / API", shape=note, color="{AXIS}"];']
    for a in names:
        style = "" if a in ran else f', style="rounded,dashed", color="{AXIS}", fontcolor="{INK2}"'
        dot.append(f'{a} [label="{lab(a)}"{style}];')
    dot += ["logs -> log_analysis; log_analysis -> correlation;",
            f'correlation -> zoom [label="zoom request", style="{"solid" if zoomed else "dashed"}"];',
            f'zoom -> correlation [label="refined onsets", style="{"solid" if zoomed else "dashed"}"];',
            "correlation -> prediction; prediction -> advisor; advisor -> out;"]
    for a in ("log_analysis", "correlation", "prediction", "advisor"):
        dot.append(f'{a} -> verifier [style=dotted, arrowhead=none];')
    dot.append("}")
    st.graphviz_chart("\n".join(dot), width="content")
    st.caption("Fixed LangGraph edges plus one bounded zoom loop (≤ 1 per incident, ≤ 3 per run). Every generated "
               "sentence is checked by the Verifier; dashed = did not run in this run.")

    st.subheader("Steps")
    st.dataframe(pd.DataFrame([{"agent": t["agent"], "seconds": round(float(t.get("duration_ms") or 0) / 1000, 2),
                                "LLM calls": t.get("llm_calls"),
                                "outputs": json.dumps(t.get("outputs"), default=str)[:300]} for t in ends]),
                 hide_index=True, width="stretch")
    tools_ev = [t for t in tr if t.get("event") == "tool"]
    if tools_ev:
        st.subheader("Log Analysis tool steps")
        st.dataframe(pd.DataFrame([{"tool": t.get("tool"), "seconds": round(float(t.get("duration_ms") or 0) / 1000, 2),
                                    "outputs": json.dumps(t.get("outputs"), default=str)[:240]} for t in tools_ev]),
                     hide_index=True, width="stretch")
    zr = [z for t in ran.get("correlation", []) for z in (t.get("outputs") or {}).get("zoom_requests") or []]
    if zr:
        st.subheader("Zoom requests (Correlation → Log Analysis)")
        st.dataframe(pd.DataFrame(zr), hide_index=True, width="stretch")
    verdicts = [t for t in tr if t.get("event") == "verdict"]
    if verdicts:
        st.subheader("Verifier verdicts")
        st.dataframe(pd.DataFrame([{"agent": t.get("checked_for"), "kind": t.get("kind"), "verdict": t.get("verdict"),
                                    "text from": t.get("source"), "rejected": ", ".join(t.get("rejected") or [])}
                                   for t in verdicts]), hide_index=True, width="stretch")
    calls = [t for t in tr if t.get("event") == "llm_call"]
    if calls:
        st.subheader("LLM calls")
        st.dataframe(pd.DataFrame([{k: t.get(k) for k in ("agent", "kind", "model", "ok", "stop_reason", "error",
                                                          "input_tokens", "output_tokens", "latency_ms")}
                                   for t in calls]), hide_index=True, width="stretch")
    with st.expander("Raw trace (JSON lines)"):
        st.json(tr, expanded=False)


def _latest_json(folder: Path) -> list[Path]:
    return sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True) if folder.exists() else []


def page_validation() -> None:
    st.title("Validation")
    stress = artifacts_dir() / "stress" / "latest.json"
    st.subheader("Stress test (T1–T12)")
    if stress.exists():
        s = json.loads(stress.read_text(encoding="utf-8"))
        st.caption(f"Run {s.get('started_at')} · {s.get('seconds')} s · `python -m logpulse stress`")
        tests = pd.DataFrame(s.get("tests") or [])
        if not tests.empty:
            c = st.columns(4)
            c[0].metric("Pass", f"{int((tests['status'] == 'PASS').sum())} / {len(tests)}", border=True)
            c[1].metric("Partial", f"{int((tests['status'] == 'PARTIAL').sum())}", border=True)
            c[2].metric("Fail", f"{int((tests['status'] == 'FAIL').sum())}", border=True)
            c[3].metric("Info / n/a / not run", f"{int((~tests['status'].isin(['PASS', 'PARTIAL', 'FAIL'])).sum())}",
                        border=True)
            st.dataframe(tests[[c for c in ("test", "name", "target", "result", "status", "seconds") if c in tests]],
                         hide_index=True, width="stretch")
            with st.expander("Details per test (JSON)"):
                st.json([{"test": t.get("test"), "details": t.get("details")} for t in s.get("tests") or []],
                        expanded=False)
    else:
        st.info("No stress-test results yet: run `python -m logpulse stress`.")

    st.subheader("Accuracy against labels")
    evals = _latest_json(artifacts_dir() / "eval")
    if not evals:
        st.info("No evaluation yet: run the pipeline on a labelled dataset, then `python -m logpulse eval`.")
        return
    pick = st.selectbox("Evaluation", evals, format_func=lambda p: p.stem)
    e = json.loads(pick.read_text(encoding="utf-8"))
    st.caption(f"Input: {e.get('input')} · run {e.get('run_id')}")
    for s in e.get("session_labels") or []:
        m = s.get("session_level") or {}
        c = st.columns(5)
        c[0].metric("Precision", num(m.get("precision"), ".3f"), border=True)
        c[1].metric("Recall", num(m.get("recall"), ".3f"), border=True)
        c[2].metric("F1", num(m.get("f1"), ".3f"), border=True)
        c[3].metric("Labelled sessions", f"{s.get('labelled_in_data')}", border=True)
        c[4].metric("Lead time (min)", num(s.get("lead_time_minutes"), ".1f"), border=True,
                    help=s.get("lead_time_note"))
        st.caption(f"Session level ({Path(str(s.get('label_file'))).name}): tp {m.get('tp')} · fp {m.get('fp')} · "
                   f"fn {m.get('fn')} · normal sessions flagged {s.get('normal_sessions_flagged')}")
    for ln in e.get("line_labels") or []:
        st.markdown(f"**{ln.get('file')}** (labels in the log lines)")
        st.json({k: v for k, v in ln.items() if k not in ("alert_codes",)}, expanded=False)


def page_live() -> None:
    st.title("Live")
    st.caption(f"Logs sent to the API ({API_URL}) are analysed by all four agents every few seconds.")
    if not live:
        st.info("The live API is not running. Start it with `python -m logpulse serve` (Docker: the `api` service), "
                "then send logs with `python scripts/ship_logs.py data/raw/OpenStack --rate 5000`.")
        return
    c = st.columns(4)
    c[0].metric("Lines received", f"{live['received_total']:,}", border=True)
    c[1].metric("Waiting for analysis", f"{live['pending_lines']:,}", border=True)
    c[2].metric("Analysed", f"{live['analyzed_lines']:,}", border=True)
    c[3].metric("Analysis", "running" if live.get("analysis_running") else "idle", border=True)
    left, right = st.columns([2, 3])
    with left:
        st.markdown("**Sources**")
        st.dataframe(pd.DataFrame([{"source": k, "lines": v} for k, v in (live.get("sources") or {}).items()]),
                     hide_index=True, width="stretch")
        if st.button("Analyse now", type="primary"):
            with st.spinner("Running all four agents on everything received…"):
                try:
                    res = api_post("/api/analyze", {})
                    st.toast(f"analysed: {(res.get('run') or {}).get('status', 'nothing new')}")
                except Exception as ex:
                    st.error(f"API error: {ex}")
            st.rerun()
    with right:
        st.markdown("**Recent analyses**")
        st.dataframe(pd.DataFrame(live.get("recent_runs") or [])[[c for c in ("finished_at", "lines_analyzed",
                                                                              "anomalies", "incidents", "seconds",
                                                                              "status")
                                                                  if c in pd.DataFrame(live.get("recent_runs") or [])]]
                     if live.get("recent_runs") else pd.DataFrame(), hide_index=True, width="stretch")
    with st.expander("Send log lines from here"):
        src = st.text_input("Source (file / stream name)", "manual.log")
        text = st.text_area("Log lines, one per line", height=140)
        if st.button("Send") and text.strip():
            try:
                res = api_post("/api/logs", {"source": src, "lines": text.splitlines()})
                st.success(f"accepted {res['accepted']} lines into {res['source']}")
            except Exception as ex:
                st.error(f"API error: {ex}")


{"Overview": page_overview, "Trends": page_trends, "Anomalies": page_anomalies, "Incidents": page_incidents,
 "Predictions": page_predictions, "Ask": page_ask, "Agents": page_agents, "Validation": page_validation,
 "Live": page_live}[page]()
