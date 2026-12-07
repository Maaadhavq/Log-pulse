# JUDGING.md: every requirement, and the command or page that proves it

Owner: lane 4. Fill the "Status" column only from things that ran (CLAUDE.md §8 rule 14). Statuses: working · partial · mocked · not verified.

| Requirement (slides) | Proof: command / page | Status |
|---|---|---|
| Ingest & explore logs (formats, services, time range) | `python -m logpulse run data/sample/OpenStack_2k.log` → Overview page | not verified |
| Parse & structure into a queryable format | `--export parquet` → `artifacts/runs/<id>/events.parquet`; DuckDB `data/logpulse.duckdb` | not verified |
| Key events & baseline metrics, trends | Overview + Trends pages | not verified |
| Early anomalies with evidence (snippets, metrics, window) | Anomalies page → evidence | not verified |
| Summary of findings | `artifacts/findings.json` | not verified |
| Log Analysis Agent (Milestone 2) | Agents page / `trace.jsonl` | not verified |
| Correlate events across services, timeline | Incidents page | not verified |
| Predict incidents, risk High/Medium/Low | Predictions page | not verified |
| Recommendations with confidence and impact | Predictions page; `ask "What should I do?"` | not verified |
| Advisor Agent answers NL questions with evidence | `python -m logpulse ask "Why is nova-compute at risk?"`; Ask page | not verified |
| Multi-agent implementation (3–5 agents) | Agents page: 4 agents + Verifier | not verified |
| Working prototype (web or Docker) | `docker compose up --build` → http://localhost:8501 | not verified |
| Normal spikes vs real anomalies (S5) | Anomalies page, "normal spike" rows with reasons | not verified |
| Robustness on unseen logs | `python -m logpulse check` | not verified |
| Stretch: root cause with evidence graph | Incidents page | not verified |
| Stretch: time to failure | Predictions page | not verified |
| Stretch: LangGraph | `src/logpulse/agents/graph.py`; trace shows `engine=langgraph` | not verified |
