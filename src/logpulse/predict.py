"""Prediction Agent tools (CLAUDE.md §4): risk score H/M/L, time to threshold, why, and what next.

Risk 0-100 is a sum of explainable parts, each listed in `drivers`:
  recent anomalies   severity points (high 25, medium 15, low 8) in the last 6 windows, max 50
  persistence        share of the last 6 windows that were anomalous, max 20
  trend              a metric rising towards its alarm level (the D1 threshold), max 20 (20 if R^2 >= 0.5 and
                     ETA <= 6 h, 10 if R^2 >= 0.5, 5 if the fit is weak: "low confidence")
  precursors         templates over-represented before earlier incidents (learned on the first half only), 10
  spread             an incident involving 2+ services at that time, 10
High >= 70, Medium 40-69, Low < 40. Predictions are made for every service as of the end of the logs, and for
each incident's root service as of the incident's end. We recommend; a human approves every action.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import llm, recommend, store

TREND_METRICS = ["error_rate", "p95_latency_ms", "ram_pct", "disk_pct", "vcpu_pct"]
# risk patterns named on the slide (error spike, resource saturation, increasing latency) + two more we see
RISK_PATTERNS = {"error_rate": "error spike", "n_error": "error spike", "rate_5xx": "error spike",
                 "p95_latency_ms": "increasing latency", "max_latency_ms": "increasing latency",
                 "ram_pct": "resource saturation", "disk_pct": "resource saturation", "vcpu_pct": "resource saturation",
                 "log_volume": "volume change"}
FLOORS = {"error_rate": 0.01, "ram_pct": 1.0, "disk_pct": 1.0, "vcpu_pct": 1.0}
SEV_POINTS = {"high": 25, "medium": 15, "low": 8}
LOOKBACK = 6
MAD_K = 1.4826


def _alarm_levels(w: pd.DataFrame, cfg: dict) -> dict:
    thr = float(cfg["detectors"]["z_threshold"])
    out = {}
    for svc, part in w[w["in_baseline"]].groupby("service"):
        for m in TREND_METRICS:
            b = part[m].dropna()
            if len(b) < 3:
                continue
            med = float(b.median())
            scale = max(MAD_K * float((b - med).abs().median()), FLOORS.get(m, max(1.0, 0.05 * abs(med))))
            out[(svc, m)] = {"baseline": med, "alarm": max(med + thr * scale, float(b.quantile(0.995)))}
    return out


def _trend(part: pd.DataFrame, metric: str, as_of) -> dict | None:
    # windows with >= 5 lines only: a p95 or a rate from a nearly empty window is noise
    recent = part[(part["window_start"] <= as_of) & part[metric].notna() & (part["n_logs"] >= 5)].tail(LOOKBACK)
    if len(recent) < 4:
        return None
    x = (recent["window_start"] - recent["window_start"].iloc[0]).dt.total_seconds().to_numpy() / 3600.0
    y = recent[metric].to_numpy(dtype=float)
    if np.ptp(x) == 0:
        return None
    slope, icpt = np.polyfit(x, y, 1)
    res = y - (slope * x + icpt)
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - float((res ** 2).sum()) / ss_tot if ss_tot > 0 else 0.0
    se = float(np.sqrt((res ** 2).sum() / max(len(x) - 2, 1)) / np.sqrt(((x - x.mean()) ** 2).sum()))
    return {"metric": metric, "slope_per_h": float(slope), "se": se, "r2": round(r2, 3), "current": float(y[-1])}


def precursors(w: pd.DataFrame, incidents: pd.DataFrame, window: pd.Timedelta) -> dict[str, list[str]]:
    """Templates whose share in the 3 windows before early incidents is >= 3x their usual share (first half only)."""
    if incidents.empty or w.empty:
        return {}
    t0, t1 = w["window_start"].min(), w["window_end"].max()
    mid = t0 + (t1 - t0) / 2
    out: dict[str, list[str]] = {}
    for inc in incidents[incidents["start_ts"] < mid].itertuples():
        svc = inc.root_cause_candidate
        part = w[(w["service"] == svc) & (w["window_start"] < mid)]
        pre = part[(part["window_start"] >= inc.start_ts - 3 * window) & (part["window_start"] < inc.start_ts)]
        if pre.empty:
            continue
        def counts(df):
            c: dict[str, int] = {}
            for tc in df["template_counts"]:
                for t, n in json.loads(tc).items():
                    c[t] = c.get(t, 0) + n
            return c
        cp, ca = counts(pre), counts(part)
        sp, sa = sum(cp.values()) or 1, sum(ca.values()) or 1
        lifts = [t for t, n in cp.items() if n >= 3 and (n / sp) / (ca.get(t, n) / sa) >= 3]
        out.setdefault(svc, [])
        out[svc] += [t for t in lifts if t not in out[svc]]
    return out


def _predict_one(svc, as_of, label, w, anoms, incs, alarms, prec, window, texts) -> dict:
    lo = as_of - LOOKBACK * window
    recent = anoms[(anoms["service"] == svc) & (anoms["window_start"] > lo) & (anoms["window_start"] <= as_of)]
    factors = []
    pts = min(50, sum(SEV_POINTS.get(s, 8) for s in recent["severity"]))
    if pts:
        factors.append({"factor": "recent anomalies", "points": pts, "detail":
                        f"{len(recent)} in the last {LOOKBACK} windows: " + ", ".join(
                            f"{r.anomaly_id} ({r.severity})" for r in recent.itertuples())})
    nwin = recent["window_start"].dt.floor(window).nunique() if len(recent) else 0
    if nwin:
        p = round(20 * nwin / LOOKBACK, 1)
        factors.append({"factor": "persistence", "points": p, "detail": f"{nwin} of the last {LOOKBACK} windows anomalous"})
    part = w[w["service"] == svc].sort_values("window_start")
    trends, best_trend, eta = [], 0, None
    for m in TREND_METRICS:
        if (svc, m) not in alarms:
            continue
        tr = _trend(part, m, as_of)
        if tr is None or tr["slope_per_h"] <= 0:
            continue
        al = alarms[(svc, m)]["alarm"]
        tr["alarm"] = round(al, 4)
        if tr["current"] < al:
            gap = al - tr["current"]
            tr["eta_h"] = gap / tr["slope_per_h"]
            tr["eta_low_h"] = gap / (tr["slope_per_h"] + tr["se"])
            tr["eta_high_h"] = gap / (tr["slope_per_h"] - tr["se"]) if tr["slope_per_h"] > tr["se"] else None
        else:
            tr["eta_h"] = tr["eta_low_h"] = tr["eta_high_h"] = 0.0  # already beyond the alarm level
        p = (20 if tr["r2"] >= 0.5 and tr["eta_h"] <= 6 else 10) if tr["r2"] >= 0.5 else 5
        tr["points"], tr["confidence"] = p, ("medium" if tr["r2"] >= 0.5 else "low")
        trends.append(tr)
        if p > best_trend or (p == best_trend and eta is not None and tr["eta_h"] < eta["eta_h"]):
            best_trend, eta = p, tr
    if best_trend:
        factors.append({"factor": "trend", "points": best_trend, "detail":
                        f"{eta['metric']} rising {eta['slope_per_h']:.4g}/h towards its alarm level {eta['alarm']:.4g} "
                        f"(now {eta['current']:.4g}, R² {eta['r2']:.2f}{', low confidence' if eta['r2'] < 0.5 else ''})"})
    seen = set()
    for tc in part[(part["window_start"] > lo) & (part["window_start"] <= as_of)]["template_counts"]:
        seen |= set(json.loads(tc))
    hits = [t for t in prec.get(svc, []) if t in seen]
    if hits:
        factors.append({"factor": "precursors", "points": 10, "detail": "templates that preceded earlier incidents: "
                        + ", ".join(f"{t} '{(texts.get(t) or '')[:40]}'" for t in hits[:3])})
    active = incs[(incs["start_ts"] <= as_of) & (incs["end_ts"] >= lo)] if not incs.empty else incs
    multi = [i for i in active.itertuples() if svc in json.loads(i.services) and len(json.loads(i.services)) > 1]
    if multi:
        factors.append({"factor": "spread", "points": 10, "detail": f"{multi[0].incident_id} spans "
                        + ", ".join(json.loads(multi[0].services))})
    score = round(min(100.0, sum(f["points"] for f in factors)), 1)
    risk = "H" if score >= 70 else ("M" if score >= 40 else "L")

    # actions follow the evidence: anomaly signals (strongest first), then only the trend that scored
    ranked = sorted(recent.itertuples(), key=lambda r: -r.score)
    signals = [s["metric"] for r in ranked for s in json.loads(r.signals)] + ([eta["metric"]] if eta else [])
    upstream = [i for i in active.itertuples() if svc in json.loads(i.services) and i.root_cause_candidate != svc]
    if upstream:
        signals.append("root_cause_other_service")
    patterns = list(dict.fromkeys(RISK_PATTERNS[s] for s in signals if s in RISK_PATTERNS))
    if len(recent) and not patterns:  # only novelty / order / mix detectors fired
        patterns = ["unusual behaviour (new, rare or out-of-order messages)"]
    if upstream:
        patterns.append(f"upstream dependency ({upstream[0].root_cause_candidate})")
    text = " ".join(t["template"] for tt in recent["top_templates"] for t in json.loads(tt))
    if not factors:
        actions = [{"action": "No action needed; keep watching the trends", "confidence": 0.8, "impact": "none",
                    "recovery_time": "n/a", "pattern": "none"}]
    else:
        actions = recommend.actions_for(signals, text)[:3]
    review = bool(factors) and (all(a.get("pattern") == "default" for a in actions)
                                or (len(factors) == 1 and factors[0]["factor"] == "trend" and best_trend == 5))
    evidence = list(recent["anomaly_id"]) + [i.incident_id for i in active.itertuples() if svc in json.loads(i.services)]
    return {"service": svc, "risk": risk, "risk_score": score,
            "eta_minutes_low": round(60 * eta["eta_low_h"], 1) if eta else None,
            "eta_minutes_high": round(60 * eta["eta_high_h"], 1) if eta and eta.get("eta_high_h") is not None else None,
            "eta_confidence": eta["confidence"] if eta else None,
            "drivers": {"as_of": str(as_of), "label": label, "risk_patterns": patterns, "factors": factors,
                        "trends": trends},
            "actions": actions, "evidence_ids": evidence, "needs_review": review}


def _rules_text(p: dict) -> str:
    name = {"H": "High", "M": "Medium", "L": "Low"}[p["risk"]]
    d = p["drivers"]
    why = "; ".join(f"{f['factor']} +{f['points']:g}: {f['detail']}" for f in d["factors"]) or "no recent anomalies, " \
                                                                                              "no rising trend"
    eta = ""
    if p["eta_minutes_low"] is not None:
        hi = f"{p['eta_minutes_high']:.0f}" if p["eta_minutes_high"] is not None else "unknown"
        eta = (" Already at or above its alarm level." if p["eta_minutes_low"] == 0 else
               f" Time to alarm level: {p['eta_minutes_low']:.0f}–{hi} min ({p['eta_confidence']} confidence).")
    acts = "; ".join(f"{i + 1}) {a['action']} (confidence {a['confidence']:.2f}, impact: {a['impact']}, recovery: "
                     f"{a['recovery_time']})" for i, a in enumerate(p["actions"]))
    pat = f" Risk pattern: {', '.join(d['risk_patterns'])}." if d.get("risk_patterns") else ""
    out = f"{p['service']}: {name} risk (score {p['risk_score']:g}) as of {d['as_of']} ({d['label']}).{pat} Why: {why}." \
          f"{eta} What next: {acts}. We recommend; a human approves every action."
    return out + (" Needs human review." if p["needs_review"] else "")


def run(ctx) -> dict:
    ctx.con.execute("DELETE FROM predictions")
    w = ctx.q("SELECT * FROM windows")
    if w.empty:
        return {"n_predictions": 0, "note": "no windows"}
    window = pd.Timedelta(seconds=float(ctx.window_info.get("window_s") or 600))
    anoms = ctx.q("SELECT * FROM anomalies WHERE NOT coalesce(is_normal_spike, false)")
    incs = ctx.q("SELECT * FROM incidents ORDER BY start_ts")
    tpl = ctx.q("SELECT template_id, template FROM templates")
    texts = dict(zip(tpl["template_id"], tpl["template"]))
    alarms = _alarm_levels(w, ctx.settings)
    prec = precursors(w, incs, window)
    points = [(svc, w["window_end"].max(), "end of the logs") for svc in sorted(w["service"].unique())]
    points += [(i.root_cause_candidate, i.end_ts, f"just after {i.incident_id}") for i in incs.itertuples()]
    preds = [_predict_one(s, t, lab, w, anoms, incs, alarms, prec, window, texts) for s, t, lab in points]
    preds.sort(key=lambda p: (-p["risk_score"], p["drivers"]["as_of"]))
    rows = []
    for n, p in enumerate(preds, start=1):
        p["prediction_id"] = f"P-{n:03d}"
    # only the highest High/Medium predictions get LLM wording (preds are sorted by risk); the rest keep rules text
    hm = [k for k, p in enumerate(preds) if p["risk"] in ("H", "M")][:int(ctx.settings["llm"]["top_predictions"])]
    exps = llm.explain_many([("prediction_explanation", p, _rules_text(p), k in hm) for k, p in enumerate(preds)],
                            ctx=ctx, agent="prediction")
    for p, exp in zip(preds, exps):
        rows.append({**p, "drivers": json.dumps(p["drivers"], default=str), "actions": json.dumps(p["actions"]),
                     "evidence_ids": json.dumps(p["evidence_ids"]), "explanation": exp.text,
                     "explanation_source": exp.source})
    store.insert_df(ctx.con, "predictions", pd.DataFrame(rows))
    return {"n_predictions": len(rows), "precursors": prec,
            "predictions": [{"id": p["prediction_id"], "service": p["service"], "risk": p["risk"],
                             "score": p["risk_score"], "as_of": p["drivers"]["as_of"]} for p in preds]}
