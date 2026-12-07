"""LogPulse dashboard: STUB from the scaffold. Lane 2 (Kiyo) owns and replaces this file.

Read data only through logpulse.store.try_read_df / read_df (short-lived read-only connections) and the
tables in src/logpulse/schema.py (CLAUDE.md §5). Pages in demo order: CLAUDE.md §7.
Run: streamlit run app/dashboard.py
"""
import json

import streamlit as st

from logpulse import store, trace
from logpulse.agents.advisor_agent import answer

st.set_page_config(page_title="LogPulse", layout="wide")
PAGES = ["Overview", "Trends", "Anomalies", "Incidents", "Predictions", "Ask", "Agents", "Validation"]
page = st.sidebar.radio("Page", PAGES)

runs = store.try_read_df("SELECT * FROM runs ORDER BY started_at DESC LIMIT 1")
if runs.empty:
    st.info("No run yet. Run: python -m logpulse run data/sample/OpenStack_2k.log")
    st.stop()
run = runs.iloc[0]

if page == "Overview":
    st.title("LogPulse: Overview")
    c = st.columns(4)
    c[0].metric("Lines", f"{int(run['n_lines'] or 0):,}")
    c[1].metric("Events", f"{int(run['n_events'] or 0):,}")
    c[2].metric("Parse rate", f"{100 * float(run['parse_rate'] or 0):.1f}%")
    c[3].metric("Formats", ", ".join(json.loads(run["formats"] or "{}")))
    st.subheader("Services")
    st.dataframe(store.try_read_df("SELECT service, count(*) AS events FROM events GROUP BY 1 ORDER BY 2 DESC"))
    st.subheader("Levels")
    st.dataframe(store.try_read_df("SELECT level, count(*) AS events FROM events GROUP BY 1 ORDER BY 2 DESC"))
    st.subheader("Top templates")
    st.dataframe(store.try_read_df("SELECT template_id, template, n, max_level FROM templates ORDER BY n DESC LIMIT 10"))
elif page == "Ask":
    st.title("Ask the Advisor")
    q = st.text_input("Question", "What should I do?")
    if q:
        r = answer(q)
        st.write(r["answer"])
        st.caption(f"cites: {r['citations']} · intent: {r['intent']} · source: {r['source']} · "
                   f"needs human review: {r['needs_review']}")
elif page == "Agents":
    st.title("Agents: run trace")
    st.dataframe([{k: t.get(k) for k in ("ts", "agent", "event", "duration_ms", "llm_calls")}
                  for t in trace.read_trace()])
else:
    st.title(page)
    st.info(f"{page}: lane 2 (Kiyo) builds this page. Data contract: CLAUDE.md §5 and src/logpulse/schema.py.")
