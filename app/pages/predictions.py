"""Predictions (docs/UI-PROMPT.md §3.5, Day 2): risk per service, the forecast with its widening band, why, and
what next with Approve / Dismiss (recorded with a timestamp; nothing is ever executed)."""
from __future__ import annotations

import html
import json
from datetime import datetime

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ui import components as ui
from ui import data, theme

ss = st.session_state
rid = data.run_id()
st.title("Predictions")
if not rid:
    ui.empty("No analysed run yet. Pick a dataset in the top bar and press Run pipeline.")
    st.stop()

t = theme.tokens()
preds = sorted([p for p in data.predictions(rid) if data.keep_prediction(p, rid)], key=lambda p: -p["risk_score"])
if not preds:
    ui.empty("No predictions in this range.")
    st.stop()


def eta_text(p: dict) -> str:
    if p.get("eta_minutes_low") is None:
        return "no rising trend"
    lo, hi = p["eta_minutes_low"], p.get("eta_minutes_high")
    if lo == 0 and (hi in (0, None)):
        return "already above its alarm level"
    rng = f"{lo:.0f}–{hi:.0f} min" if hi is not None else f"≥ {lo:.0f} min"
    return f"{rng} to threshold ({p.get('eta_confidence')} confidence)"


# ---------------------------------------------------------------- risk cards per service
best: dict[str, dict] = {}
for p in preds:
    if p["service"] not in best or p["risk_score"] > best[p["service"]]["risk_score"]:
        best[p["service"]] = p
cards = sorted(best.values(), key=lambda p: -p["risk_score"])
cc = st.columns(min(4, len(cards)))
for k, p in enumerate(cards[:8]):
    role = theme.RISK[p["risk"]][0]
    d = p.get("drivers") or {}
    with cc[k % len(cc)].container(border=True, height=250 if theme.projector() else 204):
        ui.md(f"<b><span style='color:{data.color_of(p['service'], rid)}'>■</span> {html.escape(p['service'])}</b> "
              f"<span class='lp-muted'>{p['prediction_id']}</span><br>{ui.risk_badge(p['risk'])}"
              f"<div style='display:flex;justify-content:space-between'><span class='lp-muted'>risk score</span>"
              f"<b>{p['risk_score']:.0f} / 100</b></div>{ui.meter(p['risk_score'], role)}"
              f"<div class='lp-muted'>{html.escape(eta_text(p))}<br>as of {html.escape(str(d.get('as_of')))} "
              f"({html.escape(str(d.get('label')))})</div>")
        if st.button("Details", key=f"pc_{p['prediction_id']}", type="tertiary", icon=":material/arrow_downward:"):
            ss["pred_pick"] = p["prediction_id"]

# ---------------------------------------------------------------- one prediction in detail
ids = [p["prediction_id"] for p in preds]
ss.setdefault("pred_pick", ids[0])
if ss["pred_pick"] not in ids:
    ss["pred_pick"] = ids[0]
label = {p["prediction_id"]: f"{p['prediction_id']} · {p['service']} · {theme.RISK[p['risk']][1]} "
                             f"{p['risk_score']:.0f} · {(p.get('drivers') or {}).get('label')}" for p in preds}
pid = st.selectbox("Prediction", ids, format_func=label.get, key="pred_pick")
p = next(x for x in preds if x["prediction_id"] == pid)
d = p.get("drivers") or {}
head = st.columns([5, 1.3], vertical_alignment="center")
pats = " ".join(ui.chip(x) for x in d.get("risk_patterns") or [])
score_badge = ui.risk_badge(p["risk"], " · " + format(p["risk_score"], ".0f"))
head[0].markdown(f"{score_badge} <b>{html.escape(p['service'])}</b> · as of {html.escape(str(d.get('as_of')))} · "
                 f"{html.escape(eta_text(p))} {pats}"
                 + (" " + ui.badge("warning", "needs human review") if p.get("needs_review") else ""),
                 unsafe_allow_html=True)
if head[1].button("Evidence", icon=":material/description:", key="pred_ev"):
    ui.open_evidence("prediction", pid)

# forecast: actual (solid) + linear forecast (dashed) + widening band (slope ± 1 standard error) + threshold
trends = [x for x in (d.get("trends") or []) if isinstance(x, dict) and x.get("alarm") is not None]
st.subheader("Forecast")
if not trends:
    ui.empty("No rising trend for this service: nothing to extrapolate (the risk comes from the factors below).")
else:
    w = data.windows(rid)
    as_of = pd.Timestamp(d.get("as_of"))
    figs = st.columns(min(2, len(trends)))
    for k, tr in enumerate(trends[:2]):
        m = tr["metric"]
        sw = w[(w["service"] == p["service"]) & (w["window_start"] <= as_of)].sort_values("window_start").tail(36)
        slope, se, cur, alarm = float(tr["slope_per_h"]), float(tr.get("se") or 0), float(tr["current"]), float(tr["alarm"])
        horizon = max(1.0, min(12.0, 1.5 * float(tr.get("eta_high_h") or tr.get("eta_h") or 1.0)))
        hs = [horizon * i / 24 for i in range(25)]
        xs = [as_of + pd.Timedelta(hours=h) for h in hs]
        fig = go.Figure()
        fig.add_scatter(x=xs + xs[::-1], y=[cur + (slope + se) * h for h in hs] + [cur + (slope - se) * h for h in hs[::-1]],
                        fill="toself", fillcolor="rgba(51,140,237,0.14)" if t["mode"] == "dark" else "rgba(37,125,224,0.12)",
                        line=dict(width=0), hoverinfo="skip", name="forecast range (slope ± 1 s.e.)")
        fig.add_scatter(x=sw["window_start"], y=sw[m], mode="lines", name="actual",
                        line=dict(color=data.color_of(p["service"], rid), width=2), hovertemplate="%{y:,.4g}<extra>actual</extra>")
        fig.add_scatter(x=xs, y=[cur + slope * h for h in hs], mode="lines", name="forecast",
                        line=dict(color=data.color_of(p["service"], rid), width=2, dash="dash"),
                        hovertemplate="%{y:,.4g}<extra>forecast</extra>")
        fig.add_hline(y=alarm, line=dict(color=theme.STATUS["critical"][0], width=1.5, dash="dot"),
                      annotation_text="failure threshold", annotation_position="top left",
                      annotation_font=dict(color=t["ink2"], size=11))
        theme.plotly_layout(fig, height=290, title=f"{ui.METRIC_LABEL.get(m, m)} (R² {tr.get('r2')}, "
                                                    f"{tr.get('confidence', 'low')} confidence)")
        figs[k].plotly_chart(fig, width="stretch", theme=None, config={"displaylogo": False})

# ---------------------------------------------------------------- why and what next
left, right = st.columns([2, 3], gap="large")
with left:
    st.subheader("Why")
    facs = sorted(d.get("factors") or [], key=lambda f: -float(f.get("points") or 0))
    for f in facs[:3]:
        ui.md(f"<div class='lp-card' style='margin-bottom:8px'><b>+{float(f.get('points') or 0):.0f} points</b> · "
              f"{html.escape(str(f.get('factor')))}<div class='lp-muted'>{html.escape(ui.nice_signal(f.get('detail')))}</div></div>")
    if len(facs) > 3:
        st.caption(f"{len(facs) - 3} smaller factor(s) in the evidence drawer.")
    if p.get("explanation"):
        with st.expander("Explanation", expanded=not theme.projector()):
            st.write(p["explanation"])
            ui.md(ui.source_badge(p.get("explanation_source")))
with right:
    st.subheader("What next")
    st.caption("Recommendation, human approval required: Approve only records your decision with a timestamp; "
               "LogPulse never executes anything.")
    decisions = data.approvals(rid)
    for k, a in enumerate(p.get("actions") or []):
        rec = decisions.get((pid, a["action"]))
        with st.container(border=True):
            row = st.columns([4, 1.5, 1.5], vertical_alignment="center")
            row[0].markdown(f"**{a['action']}**  \n<span class='lp-muted'>confidence {a.get('confidence')} · impact: "
                            f"{html.escape(str(a.get('impact')))} · recovery: {html.escape(str(a.get('recovery_time')))}</span>",
                            unsafe_allow_html=True)
            if rec:
                row[1].markdown(ui.badge("good" if rec["decision"] == "approved" else "warning",
                                         rec["decision"]), unsafe_allow_html=True)
                row[2].caption(rec["ts"][11:19])
            else:
                for col, decision, icon in ((row[1], "approved", ":material/check:"), (row[2], "dismissed", ":material/close:")):
                    if col.button(decision[:-1].capitalize() if decision == "approved" else "Dismiss",
                                  key=f"{decision}_{pid}_{k}", icon=icon):
                        path = data.approvals_path()
                        path.parent.mkdir(parents=True, exist_ok=True)
                        with open(path, "a", encoding="utf-8") as fh:
                            fh.write(json.dumps({"ts": datetime.now().isoformat(timespec="seconds"), "run_id": rid,
                                                 "prediction_id": pid, "action": a["action"], "decision": decision,
                                                 "executed": False}) + "\n")
                        st.rerun()
    if not p.get("actions"):
        ui.empty("No playbook action matched: needs human review.")
