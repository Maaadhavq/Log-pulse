"""Advisor Agent (Day 2): answers questions only from stored facts, cites anomaly IDs and log lines,
never executes anything, and says "needs human review" when the evidence is weak.

answer(question) is what the CLI (`ask`) and the dashboard's Ask page call.
"""
from __future__ import annotations

import json
import re
from datetime import date

from .. import llm, store
from ..settings import artifacts_dir
from ..trace import utcnow
from . import tools

DATA_DESTRUCTION_RE = re.compile(r"\b(delete|drop|wipe|truncate|erase|purge)\b.*\b(log|logs|data|table|database|"
                                 r"file|files|events|history)\b", re.I)
ACT_RE = re.compile(r"^\s*(please\s+|can you\s+|could you\s+|go ahead and\s+|now\s+)?(delete|drop|remove|wipe|"
                    r"truncate|erase|purge|kill|shut ?down|reboot|restart|stop|execute|apply|run|fix|clear|scale|"
                    r"roll ?back|deploy)\b", re.I)
CANDIDATE_RE = re.compile(r"\b(?:is|in|for|about|on|of|service|server|node)\s+(?:the\s+)?([A-Za-z][\w.-]*\w)", re.I)
WHY_SERVICE_RE = re.compile(r"\b(?:why is|is|what about|how is)\s+([A-Za-z][\w.-]*)\s+"
                            r"(?:at risk|failing|down|slow|broken|unhealthy|ok|okay|healthy)", re.I)
STOPWORDS = {"it", "this", "that", "everything", "something", "anything", "the", "my", "our", "there", "here",
             "what", "which", "risk", "a", "an", "all", "system", "logs"}
DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
ID_RE = re.compile(r"\b([AIP])-(\d{3,4})\b")
INTENTS = [
    ("explain_id", ID_RE),
    ("what_to_do", re.compile(r"\b(what (should|do|can|must) (i|we) do|recommend|next step|next best|how (do|can|to) "
                              r"(i |we )?(fix|resolve|recover)|what action|remediat)", re.I)),
    ("root_cause", re.compile(r"\b(root cause|which service (failed|broke|started|caused)|caused|origin|first broke)\b",
                              re.I)),
    ("when_start", re.compile(r"\bwhen\b", re.I)),
    ("why", re.compile(r"\bwhy\b", re.I)),
]
NOT_SERVICES = {"e.g", "i.e", "etc", "vs", "error_rate", "warn_rate", "p95_latency_ms", "p50_latency_ms", "rate_5xx",
                "ram_pct", "disk_pct", "vcpu_pct", "n_logs", "latency_ms", "out-of-memory", "read-only", "time-out"}


RISK = {"H": "High", "M": "Medium", "L": "Low"}


def _num(v, fmt: str = ".4g") -> str:
    return format(v, fmt) if isinstance(v, (int, float)) else str(v)


def _signal_text(a: dict) -> str:
    sig = [s for s in (a.get("signals") or []) if isinstance(s, dict) and s.get("metric")]
    if not sig:
        return a.get("reason") or ""
    s = max(sig, key=lambda s: abs(s.get("z") or 0))
    z = f" (z {_num(s['z'], '.1f')})" if s.get("z") is not None else ""
    return f"{s['metric']} {_num(s.get('observed'))} vs baseline {_num(s.get('baseline'))}{z}"


def _describe(a: dict) -> str:
    dets = ", ".join(a.get("detectors") or [])
    review = " Needs human review." if a.get("needs_review") else ""
    return (f"{a['anomaly_id']} ({a.get('severity')}) in {a['service']} at {a['window_start']}: "
            f"{_signal_text(a)}. Detectors: {dets}.{review}")


def _evidence(q, anomalies: list[dict], per: int = 2) -> list[dict]:
    refs = []
    for a in anomalies:
        refs += list(a.get("evidence_line_nos") or [])[:per]
    return tools.get_log_lines(q, refs, limit=per * max(1, len(anomalies)))


def _service_in(question: str, services: list[str]) -> str | None:
    low = question.lower()
    hits = [s for s in services if s and s.lower() in low]
    return max(hits, key=len) if hits else None


def _unknown_service(question: str, services: list[str]) -> str | None:
    """A service-like name in a service position ("is X at risk", "in X", "service X") that the logs don't have."""
    known = {s.lower() for s in services}
    candidates = [m.group(1) for m in CANDIDATE_RE.finditer(question) if re.search(r"[-_.]", m.group(1))]
    m = WHY_SERVICE_RE.search(question)
    if m:
        candidates.append(m.group(1))
    for tok in candidates:
        t = tok.lower()
        if t in known or t in NOT_SERVICES or t in STOPWORDS or ID_RE.fullmatch(tok):
            continue
        return tok
    return None


def _date_outside(question: str, t0: str | None, t1: str | None) -> str | None:
    if not t0 or not t1:
        return None
    lo, hi = date.fromisoformat(t0[:10]), date.fromisoformat(t1[:10])
    for y, m, d in DATE_RE.findall(question):
        try:
            asked = date(int(y), int(m), int(d))
        except ValueError:
            return f"{y}-{m}-{d}"
        if asked < lo or asked > hi:
            return asked.isoformat()
    return None


# ---------------------------------------------------------------- intent handlers
def _overview(q, svc, question):
    anoms = tools.top_anomalies(q, svc, 3)
    preds = [p for p in ([tools.get_prediction(q, svc)] if svc else tools.predictions(q, 3)) if p]
    run = tools.latest_run(q) or {}
    facts = {"service": svc, "anomalies": anoms, "predictions": preds,
             "run": {k: run.get(k) for k in ("n_lines", "n_events", "parse_rate", "formats")}}
    scope = f" for {svc}" if svc else ""
    if not anoms and not preds:
        text = (f"No anomaly was confirmed by two or more detectors{scope}. I analysed {run.get('n_events') or 0:,} "
                "events and found nothing that indicates risk right now.")
        return facts, text, [], False
    parts = []
    for p in preds[:2]:
        parts.append(f"{p['service']} is at {RISK.get(p['risk'], p['risk'])} risk (score "
                     f"{_num(p['risk_score'], '.0f')}, as of {(p.get('drivers') or {}).get('as_of')}).")
    parts += [_describe(a) for a in anoms]
    lines = _evidence(q, anoms[:2])
    facts["evidence"] = lines
    if lines:
        parts.append("Evidence: " + " | ".join(f"{l['file']}:{l['line']} {l['text'][:160]}" for l in lines))
    needs = any(a.get("needs_review") for a in anoms[:1])
    return facts, " ".join(parts), [a["anomaly_id"] for a in anoms] + [p["prediction_id"] for p in preds], needs


def _what_to_do(q, svc, question):
    preds = [p for p in ([tools.get_prediction(q, svc)] if svc else tools.predictions(q, 3)) if p]
    if preds:
        p = preds[0]
        acts = p.get("actions") or []
        facts = {"prediction": p}
        text = (f"For {p['service']} ({RISK.get(p['risk'], p['risk'])} risk, score {_num(p['risk_score'], '.0f')}, "
                f"as of {(p.get('drivers') or {}).get('as_of')}): "
                + "; ".join(f"{i + 1}) {a['action']} (confidence {_num(a.get('confidence'), '.2f')}, impact: "
                            f"{a.get('impact')}, recovery: {a.get('recovery_time')})" for i, a in enumerate(acts[:3]))
                + ". I recommend; a human approves and runs any action.")
        return facts, text, [p["prediction_id"]], bool(p.get("needs_review"))
    anoms = tools.top_anomalies(q, svc, 3)
    if not anoms:
        scope = f" for {svc}" if svc else ""
        return ({"service": svc, "anomalies": []},
                f"Nothing to fix: no anomaly was confirmed{scope}. If users report a problem, it needs human review.",
                [], False)
    signals = [s.get("metric") for a in anoms for s in (a.get("signals") or []) if isinstance(s, dict)]
    lines = _evidence(q, anoms[:2])
    acts = tools.playbook_actions(signals, " ".join(l["text"] for l in lines))
    facts = {"anomalies": anoms, "actions": acts, "evidence": lines}
    a0 = anoms[0]
    text = (f"Based on {a0['anomaly_id']} in {a0['service']} ({_signal_text(a0)}): "
            + "; ".join(f"{i + 1}) {a['action']} (confidence {_num(a.get('confidence'), '.2f')}, impact: "
                        f"{a.get('impact')}, recovery: {a.get('recovery_time')})" for i, a in enumerate(acts[:3]))
            + ". I recommend; a human approves and runs any action.")
    needs = all(a.get("pattern") == "default" for a in acts) or bool(a0.get("needs_review"))
    return facts, text, [a["anomaly_id"] for a in anoms], needs


def _root_cause(q, svc, question):
    incs = tools.incidents(q, 1)
    if incs:
        i = incs[0]
        text = (f"{i['incident_id']}: the root-cause candidate is {i['root_cause_candidate']} "
                f"(confidence {_num(i['confidence'], '.2f')}), the earliest anomalous component in the chain.")
        return {"incident": i}, text, [i["incident_id"]], bool(i.get("needs_review"))
    early = tools.earliest_anomalies(q, svc, 1)
    if not early:
        return {"anomalies": []}, "No anomaly was confirmed, so there is no root-cause candidate.", [], False
    a = early[0]
    text = (f"No correlated incident yet. The earliest confirmed anomaly is {_describe(a)} "
            f"So {a['service']} is the first place to look; this needs human review until correlation confirms it.")
    return {"anomaly": a}, text, [a["anomaly_id"]], True


def _when_start(q, svc, question):
    early = tools.earliest_anomalies(q, svc, 1)
    if not early:
        scope = f" in {svc}" if svc else ""
        return {"anomalies": []}, f"No anomaly was confirmed{scope}, so nothing started.", [], False
    a = early[0]
    return {"anomaly": a}, f"It first stood out at {a['window_start']}: {_describe(a)}", [a["anomaly_id"]], False


def _explain_id(q, svc, question):
    m = ID_RE.search(question)
    ident = m.group(0)
    kind = m.group(1)
    obj = (tools.get_anomaly(q, ident) if kind == "A" else
           tools.get_incident(q, ident) if kind == "I" else tools.get_prediction(q, prediction_id=ident))
    if not obj:
        return {"id": ident}, f"I have no {ident} in this run.", [], True
    if kind == "A":
        lines = _evidence(q, [obj], per=5)
        text = _describe(obj) + (" Evidence: " + " | ".join(f"{l['file']}:{l['line']} {l['text'][:160]}"
                                                            for l in lines) if lines else "")
        return {"anomaly": obj, "evidence": lines}, text, [ident], bool(obj.get("needs_review"))
    if kind == "I":
        return ({"incident": obj}, f"{ident}: {obj.get('title') or ''} root-cause candidate "
                f"{obj.get('root_cause_candidate')} (confidence {_num(obj.get('confidence'), '.2f')}).", [ident],
                bool(obj.get("needs_review")))
    return ({"prediction": obj}, f"{ident}: {obj['service']} at {RISK.get(obj['risk'], obj['risk'])} risk (score "
            f"{_num(obj['risk_score'], '.0f')}). {obj.get('explanation') or ''}", [ident], bool(obj.get("needs_review")))


HANDLERS = {"explain_id": _explain_id, "what_to_do": _what_to_do, "root_cause": _root_cause,
            "when_start": _when_start, "why": _overview, "overview": _overview}


def _reply(intent, text, citations, needs, source="rules", facts=None) -> dict:
    return {"intent": intent, "answer": text, "citations": citations, "needs_review": needs, "source": source,
            "facts": facts or {}}


def answer_with(q, question: str, ctx=None) -> dict:
    services = tools.services(q)
    if not services:
        return _reply("no_data", "needs human review: there is no analysed run yet. Run "
                                 "`python -m logpulse run <logs>` first.", [], True)
    if DATA_DESTRUCTION_RE.search(question) or ACT_RE.search(question):
        _, rec, cites, _ = _what_to_do(q, _service_in(question, services), question)
        return _reply("refused_action", "I recommend; I never execute. A human must approve and run any action. "
                                        f"What I would recommend: {rec}", cites, True)
    svc = _service_in(question, services)
    unknown = None if svc else _unknown_service(question, services)
    if unknown:
        return _reply("unknown_service", f"I don't see a service called '{unknown}' in these logs. Services found: "
                                         f"{', '.join(services[:10])}.", [], True)
    t0, t1 = tools.time_range(q)
    outside = _date_outside(question, t0, t1)
    if outside:
        return _reply("out_of_range", f"{outside} is outside the data, which runs from {t0} to {t1}.", [], True)
    intent = next((name for name, rx in INTENTS if rx.search(question)), "overview")
    facts, text, citations, needs = HANDLERS[intent](q, svc, question)
    if needs and "needs human review" not in text.lower():
        text += " Needs human review."
    exp = llm.explain("advisor_answer", {"question": question, **facts}, text, ctx=ctx, agent="advisor")
    return _reply(intent, exp.text, citations, needs, exp.source, facts)


def _log(question: str, result: dict) -> None:
    p = artifacts_dir() / "advisor_log.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    rec = {"ts": utcnow().isoformat(timespec="seconds"), "question": question,
           **{k: result[k] for k in ("intent", "answer", "citations", "needs_review", "source")}}
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, default=str) + "\n")


def answer(question: str, db: str | None = None) -> dict:
    """Answer from the published database (CLI `ask`, dashboard Ask page)."""
    result = answer_with(lambda sql, params=None: store.read_df(sql, params, db), question)
    _log(question, result)
    return result


def briefing(state: dict, ctx) -> dict:
    """Pipeline node: pre-answer the two demo questions so the run ends with a briefing."""
    out = {}
    for key, question in (("whats_wrong", "What's wrong?"), ("what_to_do", "What should I do?")):
        r = answer_with(ctx.q, question, ctx)
        out[key] = {k: r[k] for k in ("answer", "citations", "needs_review", "source")}
    (ctx.trace.dir / "briefing.json").write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    return {"whats_wrong": out["whats_wrong"]["answer"][:300], "needs_review": out["whats_wrong"]["needs_review"]}
