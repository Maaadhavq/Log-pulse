# Contributions

This file is based on the git history of `main` (`git shortlog -sn main`, `git log --author=<name> --stat`).
Anyone can check it with those commands. As of 8 Dec 2026: Madhav 66 commits, Parit 5, Aarthi 1.

## Madhav: architecture, all four agents, integration

Author of every commit to the core pipeline (`src/logpulse/`, apart from `rca/` and the frontend helper endpoints in `api.py`):

- Architecture: the four agents plus the Verifier, and the LangGraph workflow with the zoom handoff
- **Log Analysis Agent:** parsing for 7 formats plus a fallback, Drain3 templates, windows and sessions, the baseline, detectors D1–D5, fusion, the normal-spike check, evidence
- **Correlation Agent:** incidents, the dependency order learned from shared request ids, root-cause candidates, the evidence graph, next steps (`correlate.py`)
- **Prediction Agent:** risk scoring, trends and time to threshold, precursors, the playbook, the ML metric forecaster with its backtest (`predict.py`, `recommend.py`, `forecast.py`)
- **Advisor Agent, the Ask chatbot:** intents, read-only tools, answers with cited evidence (`agents/advisor_agent.py`)
- **LLM integration:** local Qwen through Ollama, Gemini, Claude; masking, the Verifier, the rules fallback (`llm.py`, `verifier.py`, `masking.py`)
- **The API** (`api.py`, FastAPI): log ingestion, analysis endpoints, the Ask endpoint, the RCA report, serving the UI; live mode (`live.py`)
- Streamlit dashboard, Docker, Render deployment
- Evaluation, scenarios S1–S5, stress tests, the unseen-log check, tests, docs
- Integration of Aarthi's RCA (`rca/bridge.py`) and merge of Parit's frontend

## Aarthi G: root-cause diagnosis (RCA)

One commit (`2b74839`, 7 files, 3,038 lines) adding a self-contained root-cause analysis module, `src/logpulse/rca/`:

- Diagnosis rules for four log families: HDFS, OpenStack, Apache, Linux
- An investigator that ranks diagnoses, gives each a confidence (high / medium / low / insufficient) and says "Unknown / Insufficient Evidence" instead of guessing
- Evidence extraction: each matched rule cites the log lines it matched
- Prevention measures for each diagnosis, with priority and how to verify the fix
- Report export to Markdown, HTML and JSON

This module runs on every incident:

- **Incidents page:** the "Diagnosis" card comes from it
- **Next steps:** the "prevent" and "verify" lines come from it
- **API:** `GET /api/rca/report` serves its report

It is the part of the system that names the kind of failure (for example "Abnormal VM Spawn / Build Latency Above Baseline" on OpenStack).

## Parit: web UI

Five commits on `main`:

- `80e99c1`: the HTML/CSS/JS web UI (`frontend/`), now the main UI at `/ui`. It also added helper endpoints for the UI in `api.py` (+340 lines) and their tests (`tests/test_frontend_api.py`)
- `8764540`, `d31136d`: 11 analytics graphs across the UI pages, with a short guide under each
- `7f2ad84`, `10c3c4e`: README edits

Design ideas from Parit's separate repository were ported into the pipeline by Madhav (8 Dec):

- the 7-part weighted risk score
- per-detector window scores and the detector-alone benchmark
- ranked root-cause candidates

The Parallel Log Processing Engine (PLPE) code is on the `parit` branch only. It is **not merged** and not part of the submitted system.
