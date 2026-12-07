"""Ask LogPulse (docs/UI-PROMPT.md §3.6): chat with the Advisor. Every answer carries citation chips that open the
Evidence drawer, a grounded / rules badge, and the tool calls or rule route behind it."""
from __future__ import annotations

import html
import re
from datetime import datetime

import streamlit as st

from logpulse import llm
from logpulse.agents.advisor_agent import answer
from ui import components as ui
from ui import data, theme

ss = st.session_state
rid = data.run_id()
st.title("Ask LogPulse")
if not rid:
    ui.empty("No analysed run yet. Pick a dataset in the top bar and press Run pipeline.")
    st.stop()

LINE_RE = re.compile(r"([\w.\-]+\.(?:log|txt|jsonl|csv|out)):(\d+)")
FRAC_RE = re.compile(r"(\d{2}:\d{2}:\d{2})\.\d+")
preds = data.predictions(rid)
top = preds[0]["service"] if preds else (data.services(rid) or ["the system"])[0]
CHIPS = [f"Why is {top} at risk?", "What should I do now?", "What changed before the spike?", "What's with your logs?",
         "What is the root cause?", "When did it start?"]
prov = llm.provider()
mode = (ui.badge("good", "Claude answers open questions with read-only tools") if prov == "anthropic"
        else ui.chip("Rules answers (LLM off): same facts, worded by rules"))
ui.md(f"<div class='lp-muted'>Answers come only from this run's stored facts and cite the anomaly, incident, "
      f"prediction and log line behind them. It recommends; it never executes. {mode}</div>")


def _chip() -> None:
    v = ss.get("ask_chip")
    if v:
        ss["pending_q"] = v
    ss["ask_chip"] = None  # allowed inside the widget's own callback: the chip can be clicked again


ss.setdefault("chat", [])
c = st.columns([8, 1], vertical_alignment="bottom")
c[0].pills("Suggested questions", CHIPS, selection_mode="single", key="ask_chip", on_change=_chip)
if c[1].button("Clear", icon=":material/delete_sweep:", disabled=not ss["chat"]):
    ss["chat"] = []
    st.rerun()
typed = st.chat_input("Ask about these logs, e.g. \"What changed before the spike?\"")
question = typed or ss.pop("pending_q", None)
if question:
    with st.spinner("Looking it up in the analysed logs…"):
        ss["chat"].append({"q": question, "r": answer(question), "at": datetime.now().strftime("%H:%M:%S")})


def readable(text: str) -> str:
    return FRAC_RE.sub(r"\1", ui.nice_signal(text))


def citations(r: dict) -> list[tuple[str, str, str]]:
    """(label, kind, ident) for ID citations and file:line references in the answer."""
    out, seen = [], set()
    for cid in r.get("citations") or []:
        kind = {"A": "anomaly", "I": "incident", "P": "prediction"}.get(str(cid)[:1])
        if kind and cid not in seen:
            seen.add(cid)
            out.append((cid, kind, cid))
    for m in LINE_RE.finditer(r.get("answer") or ""):
        ident = f"{m.group(1)}:{m.group(2)}"
        if ident not in seen:
            seen.add(ident)
            out.append((f"L-{m.group(2)}", "line", ident))
    return out[:8]


if not ss["chat"]:
    ui.empty("Pick a suggested question or type your own. Try a trap too: an unknown service, a future date, or "
             "\"delete the logs\": it refuses or says it needs human review.")
for k, turn in enumerate(ss["chat"]):
    r = turn["r"]
    with st.chat_message("user"):
        st.write(turn["q"])
    with st.chat_message("assistant"):
        main, _, ev_text = r["answer"].partition(" Evidence: ")
        ui.md(f"<div style='white-space:pre-wrap;line-height:1.55'>{html.escape(readable(main))}</div>")
        refs = [{"file": m.group(1), "line": int(m.group(2))} for m in LINE_RE.finditer(ev_text)]
        if refs:  # the evidence as real log lines (file:line gutter), not inline text
            ui.log_viewer(data.lines_with_level(refs, limit=6))
        badges = ui.source_badge(r.get("source")) + " " + ui.chip(f"route: {r.get('intent')}")
        if r.get("needs_review"):
            badges += " " + ui.badge("warning", "needs human review")
        ui.md(f"<div style='margin-top:6px'>{badges} <span class='lp-muted'>{turn['at']}</span></div>")
        cites = citations(r)
        if cites:
            row = st.container(horizontal=True, gap="small")
            for label, kind, ident in cites:
                if row.button(label, key=f"cite_{k}_{ident}", icon=":material/description:", type="secondary",
                              help=f"Open the evidence for {ident}"):
                    ui.open_evidence(kind, ident)
        with st.expander("Show tool calls"):
            calls = (r.get("facts") or {}).get("tool_calls")
            if calls:
                for cl in calls:
                    st.code(f"{cl['tool']}({cl.get('input')})" + (f"  -> error: {cl['error']}" if cl.get("error") else ""),
                            language=None)
            else:
                keys = [x for x in (r.get("facts") or {}) if x != "question"]
                st.caption(f"Rule route \"{r.get('intent')}\": read {', '.join(keys) or 'nothing'} from the run's "
                           f"tables (no LLM tool calls). Facts:")
                st.json(r.get("facts") or {}, expanded=False)
