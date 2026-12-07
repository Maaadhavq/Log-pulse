"""Correlation Agent tools (CLAUDE.md §4): link anomalies into incidents, build a timeline, pick a root cause.

- Two anomalies are linked when they are close in time (within `window_slack` windows) AND share a service, a key
  in their evidence lines (request / instance / block id), or a dependency between their services.
- Dependency order is learned from shared request ids: if a request appears first in service A and later in B
  more often than the reverse, A is upstream of B. No service names are hard-coded.
- Root-cause candidate = the earliest anomalous component; ties go to the upstream service.
- Confidence comes from the amount of supporting evidence (see _confidence); < 0.6 -> needs human review.
"""
from __future__ import annotations

import json

import pandas as pd

from . import llm, store

PHRASE = {"max_latency_ms": "slow operations", "p95_latency_ms": "latency rise", "error_rate": "error spike",
          "rate_5xx": "5xx responses", "ram_pct": "memory pressure", "disk_pct": "disk pressure",
          "vcpu_pct": "CPU pressure", "log_volume": "volume change"}
DET_PHRASE = {"D2": "new message types", "D3": "unusual message mix", "D4": "outlier behaviour",
              "D5": "unusual event order"}


def dependencies(ctx) -> dict[tuple[str, str], int]:
    """(upstream, downstream) -> number of requests seen first upstream, from shared request ids."""
    df = ctx.q("""
        WITH r AS (SELECT request_id, service, min(ts) AS t FROM events WHERE request_id IS NOT NULL GROUP BY 1, 2)
        SELECT a.service AS up, b.service AS down, count(*) AS n
        FROM r a JOIN r b ON a.request_id = b.request_id AND a.service <> b.service AND a.t < b.t
        GROUP BY 1, 2""")
    pairs = {(r.up, r.down): int(r.n) for r in df.itertuples()}
    return {(u, d): n for (u, d), n in pairs.items() if n >= 3 and n > pairs.get((d, u), 0)}


def _keys(ctx, a: dict) -> set[str]:
    refs = a["evidence_line_nos"]
    keys = {f"session:{a['session_id']}"} if a.get("session_id") else set()
    if refs:
        cond = " OR ".join("(source_file = ? AND line_no = ?)" for _ in refs)
        params = [v for r in refs for v in (r["file"], int(r["line"]))]
        for req, inst, sess in ctx.q(f"SELECT request_id, instance_id, session_id FROM events WHERE {cond}",
                                     params).itertuples(index=False):
            keys |= {f"request:{req}"} if req else set()
            keys |= {f"session:{inst}"} if inst else set()
            keys |= {f"session:{sess}"} if sess else set()
    return keys


def _signal(a: dict) -> dict | None:
    sig = [s for s in a["signals"] if s.get("z") is not None]
    return max(sig, key=lambda s: abs(s["z"])) if sig else None


def _sig_text(a: dict) -> str:
    s = _signal(a)
    if s:
        return f"{s['metric']} {s['observed']:.4g} vs baseline {s['baseline']:.4g} (z {s['z']:.1f})"
    return ", ".join(DET_PHRASE.get(d, d) for d in a["detectors"])


def _phrase(a: dict) -> str:
    s = _signal(a)
    return PHRASE.get(s["metric"], s["metric"]) if s else DET_PHRASE.get(a["detectors"][0], "anomaly")


def _confidence(members: list[dict], key_links: int, dep_used: bool, lead: bool) -> tuple[float, list[str]]:
    why = [f"{len(members)} anomal{'y' if len(members) == 1 else 'ies'}"]
    c = 0.5 + min(0.1 * (len(members) - 1), 0.3)
    if key_links:
        c += 0.1
        why.append(f"{key_links} link(s) by shared request/instance/block ids")
    if dep_used:
        c += 0.05
        why.append("dependency order learned from shared request ids")
    if lead:
        c += 0.05
        why.append("root component was anomalous at least one window before the others")
    return round(min(c, 0.95), 2), why


def run(ctx) -> dict:
    ctx.con.execute("DELETE FROM incidents")
    a = ctx.q("SELECT * FROM anomalies WHERE NOT coalesce(is_normal_spike, false) ORDER BY window_start")
    if a.empty:
        return {"n_incidents": 0, "zoom_requests": [], "note": "no confirmed anomalies to correlate"}
    rows = []
    for r in a.to_dict("records"):
        for col in ("detectors", "signals", "evidence_line_nos"):
            r[col] = json.loads(r[col]) if isinstance(r[col], str) else (r[col] or [])
        rows.append(r)
    window = pd.Timedelta(seconds=float(ctx.window_info.get("window_s") or 600))
    slack = window * int(ctx.settings["correlation"]["window_slack"])
    deps = dependencies(ctx)
    keys = [_keys(ctx, r) for r in rows]

    parent = list(range(len(rows)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    link_kind: dict[int, set] = {}
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            if rows[j]["window_start"] > rows[i]["window_end"] + slack:
                break  # sorted by start: nothing later can be near i
            si, sj = rows[i]["service"], rows[j]["service"]
            shared = keys[i] & keys[j]
            dep = (si, sj) in deps or (sj, si) in deps
            if si == sj or shared or dep:
                parent[find(j)] = find(i)
                kind = "shared ids" if shared else ("dependency" if dep else "same service")
                link_kind.setdefault(i, set()).add(kind)
                link_kind.setdefault(j, set()).add(kind)

    groups: dict[int, list[int]] = {}
    for i in range(len(rows)):
        groups.setdefault(find(i), []).append(i)

    records = []
    for n, idx in enumerate(sorted(groups.values(), key=lambda g: rows[g[0]]["window_start"]), start=1):
        members = [rows[i] for i in idx]
        services = list(dict.fromkeys(m["service"] for m in members))
        first_start = min(m["window_start"] for m in members)
        early = [m for m in members if m["window_start"] <= first_start]
        root, dep_used = early[0]["service"], False
        if len({m["service"] for m in early}) > 1:  # several services at once: prefer the upstream one
            for m in early:
                if any((m["service"], o["service"]) in deps for o in early if o is not m):
                    root, dep_used = m["service"], True
                    break
        others = [m for m in members if m["service"] != root]
        lead = bool(others) and min(o["window_start"] for o in others) - first_start >= window
        key_links = sum(1 for i in idx if "shared ids" in link_kind.get(i, set())) // 2
        conf, why = _confidence(members, key_links, dep_used, lead)
        first = min(members, key=lambda m: m["window_start"])
        title = f"{_phrase(first)} in {', '.join(services)}"
        timeline = [{"ts": str(m["window_start"]), "anomaly_id": m["anomaly_id"], "service": m["service"],
                     "scope": m["scope"], "session_id": m["session_id"], "severity": m["severity"],
                     "detectors": m["detectors"], "signal": _sig_text(m)} for m in members]
        end = max(m["window_end"] for m in members)
        facts = {"incident": f"I-{n:03d}", "title": title, "start": str(first_start), "end": str(end),
                 "services": services, "root_cause_candidate": root, "confidence": conf,
                 "confidence_reasons": why, "timeline": timeline,
                 "dependencies": [{"upstream": u, "downstream": d, "requests": c} for (u, d), c in deps.items()]}
        dep_note = ""
        ups = [f"{u} → {d}" for (u, d) in deps if u in services or d in services]
        if ups:
            dep_note = f" Learned dependency order: {', '.join(ups)}."
        rules = (f"I-{n:03d} {title}. It started at {first_start} in {root} with {first['anomaly_id']} "
                 f"({_sig_text(first)}). {len(members)} anomal{'y' if len(members) == 1 else 'ies'} until {end} "
                 f"across {', '.join(services)}. Root-cause candidate: {root}, the earliest anomalous component; "
                 f"confidence {conf:.2f} ({'; '.join(why)}).{dep_note}")
        review = conf < 0.6
        if review:
            rules += " Needs human review: little supporting evidence."
        exp = llm.explain("incident_narrative", facts, rules, ctx=ctx, agent="correlation")
        records.append({"incident_id": f"I-{n:03d}", "start_ts": first_start, "end_ts": end,
                        "services": json.dumps(services), "anomaly_ids": json.dumps([m["anomaly_id"] for m in members]),
                        "root_cause_candidate": root, "confidence": conf, "timeline": json.dumps(timeline, default=str),
                        "title": title, "narrative": exp.text, "narrative_source": exp.source, "needs_review": review})
    store.insert_df(ctx.con, "incidents", pd.DataFrame(records))
    return {"n_incidents": len(records), "zoom_requests": [],
            "dependencies": [f"{u}->{d} ({c})" for (u, d), c in deps.items()],
            "incidents": [{"id": r["incident_id"], "title": r["title"], "root": r["root_cause_candidate"],
                           "confidence": r["confidence"]} for r in records],
            "note": "zoom handoff not built yet"}
