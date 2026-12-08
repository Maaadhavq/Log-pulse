"""Bridge from LogPulse incidents to Aarthi's root cause investigator (rca/investigator.py, Aarthi's contribution).

LogPulse's Correlation agent already decides WHERE an incident started (the earliest anomalous component). Aarthi's
rules and investigator add WHAT KIND of failure it is: ranked diagnoses such as "extreme VM spawn/build latency" or
"block transfer failure", each with a confidence level, the rules that matched and the log lines behind them, plus
prevention measures. When no rule matches it says "Unknown / Insufficient Evidence" instead of guessing.

This module only translates: our incident -> her CorrelatedIncident (evidence lines with her event stages), her
result -> a small JSON-able dict stored in incidents.context["diagnosis"]. Her rules are domain knowledge for four log
families (HDFS, OpenStack, Apache, Linux). The family comes from the parser's format, or from tell-tale Apache lines;
a log of any other family gets "no diagnosis rules for this log family" (detection is unaffected).
"""
from __future__ import annotations

import json
import re
from typing import Any

import pandas as pd

from .evidence_extractor import classify_event_stage, extract_endpoints, extract_exceptions
from .investigator import UNKNOWN_ROOT_CAUSE, investigate_incident
from .models import BlockContext, CorrelatedIncident, EventOrderStep, EvidenceItem, IncidentRCAResult, RCAReport
from .prevention import aggregate_prevention_measures

FAMILY_BY_FORMAT = {"openstack": "openstack", "hdfs": "hdfs", "syslog": "linux"}
APACHE_RE = re.compile(r"mod_jk|jk2_init|workerEnv|Directory index forbidden|File does not exist|script not found",
                       re.I)
TID_RE = re.compile(r"(\d+)")


def log_family(formats: dict | None, messages: list[str]) -> str | None:
    """Which of Aarthi's rule families fits these logs, or None."""
    fams = [FAMILY_BY_FORMAT[f] for f in (formats or {}) if f in FAMILY_BY_FORMAT]
    if fams:
        return max(set(fams), key=fams.count)
    if sum(bool(APACHE_RE.search(m)) for m in messages) >= 2:
        return "apache"
    return None


def _tid(template_id: Any) -> int:
    m = TID_RE.search(str(template_id or ""))
    return int(m.group(1)) if m else 0


def _events(ctx, refs: list[dict]) -> pd.DataFrame:
    refs = [r for r in refs if r.get("file") is not None][:120]
    if not refs:
        return pd.DataFrame()
    cond = " OR ".join("(e.source_file = ? AND e.line_no = ?)" for _ in refs)
    params = [v for r in refs for v in (r["file"], int(r["line"]))]
    return ctx.q(f"""SELECT e.source_file, e.line_no, e.ts, e.service, e.level, e.component, e.template_id,
                            e.session_id, e.instance_id, e.message, t.template, t.first_ts
                     FROM events e LEFT JOIN templates t USING (template_id)
                     WHERE {cond} ORDER BY e.ts, e.line_no""", params)


def build_incident(incident_id: str, members: list[dict], ev: pd.DataFrame, family: str,
                   baseline_end: Any = None) -> CorrelatedIncident:
    """Our incident (its member anomalies and their evidence lines) as Aarthi's CorrelatedIncident."""
    b_end = pd.Timestamp(baseline_end) if baseline_end else None
    items_by_anom: dict[str, list[EvidenceItem]] = {}
    all_items: list[EvidenceItem] = []
    for m in members:
        refs = {(r["file"], int(r["line"])) for r in (m.get("evidence_line_nos") or [])}
        part = ev[[(f, int(l)) in refs for f, l in zip(ev["source_file"], ev["line_no"])]] if not ev.empty else ev
        items = []
        for r in part.itertuples():
            msg, tpl = str(r.message or ""), str(r.template or "")
            unseen = b_end is not None and pd.notna(r.first_ts) and pd.Timestamp(r.first_ts) > b_end
            items.append(EvidenceItem(
                log_id=f"{r.source_file}:{int(r.line_no)}", block_id=str(r.session_id or r.instance_id or m["anomaly_id"]),
                timestamp=pd.Timestamp(r.ts).to_pydatetime() if pd.notna(r.ts) else None, ts_raw=str(r.ts),
                severity=(r.level or None), component=(r.component or r.service or None),
                template_id=-1 if unseen else _tid(r.template_id), event_template=tpl, original_message=msg,
                raw_line=msg, line_no=int(r.line_no), source_file=str(r.source_file),
                datanode_endpoints=extract_endpoints(msg), exceptions=extract_exceptions(msg),
                event_stage=classify_event_stage(family, msg, tpl), anomaly_id=m["anomaly_id"],
                detector_name=",".join(m.get("detectors") or []), is_anomalous_event=True))
        items_by_anom[m["anomaly_id"]] = items
        all_items += items
    all_items.sort(key=lambda e: (e.timestamp is None, e.timestamp, e.line_no or 0))
    contexts = []
    for m in members:
        items = items_by_anom.get(m["anomaly_id"], [])
        unit = m.get("session_id") or m["anomaly_id"]
        contexts.append(BlockContext(
            block_id=str(unit), unit_id=f"{m['service']}:{'entity:' if m.get('session_id') else 'window:'}{unit}",
            anomaly_id=m["anomaly_id"], anomaly_score=float(m.get("score") or 0), risk_level=str(m.get("severity")),
            anomaly_category=str(m.get("scope")), rule_override=False, fired_detectors=list(m.get("detectors") or []),
            split="run", first_ts=pd.Timestamp(m["window_start"]).to_pydatetime(),
            last_ts=pd.Timestamp(m["window_end"]).to_pydatetime(),
            components=sorted({e.component for e in items if e.component}),
            datanode_endpoints=sorted({d for e in items for d in e.datanode_endpoints}), events=items))
    stages = list(dict.fromkeys(e.event_stage for e in all_items))
    endpoints: dict[str, int] = {}
    for c in contexts:
        for d in c.datanode_endpoints:
            endpoints[d] = endpoints.get(d, 0) + 1
    start = min((c.first_ts for c in contexts), default=None)
    end = max((c.last_ts for c in contexts), default=None)
    return CorrelatedIncident(
        incident_id=incident_id, block_ids=[c.block_id for c in contexts], anomaly_ids=[m["anomaly_id"] for m in members],
        start_ts=start, end_ts=end, duration_seconds=(end - start).total_seconds() if start and end else None,
        max_anomaly_score=max((float(m.get("score") or 0) for m in members), default=0.0),
        risk_level=max((str(m.get("severity")) for m in members), key=lambda s: {"high": 3, "medium": 2}.get(s, 1)),
        components=sorted({e.component for e in all_items if e.component}), component_interactions=[],
        shared_datanodes=[d for d, n in endpoints.items() if n > 1], correlation_reasons=[],
        ordered_timeline=[EventOrderStep(seq_index=i, timestamp=e.timestamp, line_no=e.line_no, block_id=e.block_id,
                                         component=e.component, severity=e.severity, stage=e.event_stage,
                                         template_id=e.template_id, summary=e.original_message[:160], log_id=e.log_id)
                          for i, e in enumerate(all_items)],
        sequence_summary=" -> ".join(stages[:8]), evidence_items=all_items, surrounding_events=[],
        fired_detectors=sorted({d for m in members for d in (m.get("detectors") or [])}), block_contexts=contexts)


def summarise(res: IncidentRCAResult, family: str) -> dict:
    """The parts the dashboard, the Advisor and the report need, as plain JSON."""
    return {
        "by": "Aarthi's RCA rules (rca/investigator.py)", "log_family": family,
        "primary_root_cause": res.primary_root_cause, "category": res.primary_category,
        "confidence_level": res.confidence_level, "confidence_score": round(float(res.confidence_score), 3),
        "summary": res.investigation_summary,
        "candidates": [{"rank": c.rank, "title": c.title, "confidence_level": c.confidence_level,
                        "confidence_score": round(float(c.confidence_score), 3), "explanation": c.explanation,
                        "matched_rules": c.matched_rules, "supporting_lines": c.supporting_log_ids[:5]}
                       for c in res.candidates[:3]],
        "matched_rules": [{"rule_id": r.rule_id, "rule": r.rule_name, "rationale": r.rationale,
                           "lines": r.matched_log_ids[:5]} for r in res.rule_matches if r.matched],
        "rules_checked": len(res.rule_matches),
        "prevention": [{"title": p.title, "priority": p.priority, "category": p.category, "action": p.action,
                        "verification": p.verification} for p in res.prevention_measures[:4]],
    }


def no_rules(family: str | None) -> dict:
    return {"by": "Aarthi's RCA rules (rca/investigator.py)", "log_family": family,
            "primary_root_cause": UNKNOWN_ROOT_CAUSE, "category": "no_rules_for_family",
            "confidence_level": "insufficient", "confidence_score": 0.0,
            "summary": "No diagnosis rules exist for this log family yet (rules cover HDFS, OpenStack, Apache and "
                       "Linux). The anomalies, incident and root-cause service above still stand.",
            "candidates": [], "matched_rules": [], "rules_checked": 0, "prevention": []}


def diagnose(ctx, incident_id: str, members: list[dict], formats: dict | None) -> tuple[dict, IncidentRCAResult | None]:
    """Run Aarthi's investigator on one LogPulse incident. Never raises: any problem gives an 'unknown' diagnosis."""
    try:
        ev = _events(ctx, [r for m in members for r in (m.get("evidence_line_nos") or [])[:10]])
        family = log_family(formats, [str(x) for x in (ev["message"] if not ev.empty else [])])
        if family is None or ev.empty:
            return no_rules(family), None
        inc = build_incident(incident_id, members, ev, family, (ctx.window_info or {}).get("baseline_end"))
        res = investigate_incident(inc, dataset_name=family)
        return summarise(res, family), res
    except Exception as e:  # her rules are new to this pipeline: a bug there must not stop the run
        out = no_rules(None)
        out["summary"] = f"Diagnosis skipped: {type(e).__name__}."
        return out, None


def run_report(results: list[IncidentRCAResult], family: str | None) -> RCAReport:
    """All diagnosed incidents as Aarthi's RCAReport, for render_rca_markdown / html / json."""
    return RCAReport(dataset_name=family or "unknown", source_mode="logpulse_incidents",
                     total_anomalous_blocks=sum(len(r.incident.block_ids) for r in results),
                     total_incidents=len(results),
                     unknown_or_insufficient_count=sum(r.primary_root_cause == UNKNOWN_ROOT_CAUSE for r in results),
                     results=results, prevention_summary=aggregate_prevention_measures(results),
                     metadata={"source": "LogPulse Correlation agent incidents"})


def report_from_db(q, fmt: str = "md") -> str:
    """Rebuild the RCA report from the published database (used by the API download and the CLI)."""
    from .report_exporter import render_rca_html, render_rca_json, render_rca_markdown

    class _Ctx:
        def __init__(self):
            self.q = q
            run = q("SELECT baseline_end, formats FROM runs ORDER BY started_at DESC LIMIT 1")
            self.window_info = {"baseline_end": run.iloc[0]["baseline_end"]} if not run.empty else {}
            f = run.iloc[0]["formats"] if not run.empty else "{}"
            self.formats = json.loads(f) if isinstance(f, str) and f else (f or {})

    c = _Ctx()
    anoms = q("SELECT * FROM anomalies WHERE NOT coalesce(is_normal_spike, false)")
    rows = {}
    for r in anoms.to_dict("records"):
        for col in ("detectors", "evidence_line_nos"):
            r[col] = json.loads(r[col]) if isinstance(r[col], str) else (r[col] or [])
        rows[r["anomaly_id"]] = r
    results, family = [], None
    for i in q("SELECT incident_id, anomaly_ids FROM incidents ORDER BY start_ts").itertuples():
        members = [rows[a] for a in json.loads(i.anomaly_ids) if a in rows]
        d, res = diagnose(c, i.incident_id, members, c.formats)
        if res is not None:
            results.append(res)
            family = family or d["log_family"]
    rep = run_report(results, family)
    return {"md": render_rca_markdown, "html": render_rca_html, "json": render_rca_json}[fmt](rep)
