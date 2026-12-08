# LogPulse: Predictive incident intelligence

Bosch BGSW AI Innovation Hackathon (VIT Chennai, 7–8 Dec 2026). A multi-agent system that reads application and infrastructure logs, detects abnormal behaviour, correlates it across services, predicts failures and recommends actions, with evidence for every claim.

**Try it:** hosted demo https://logpulse-2yig.onrender.com (full OpenStack, rules text, log upload turned off). Locally: http://localhost:8001/ui/ with Docker, or http://127.0.0.1:8000/ui/ with `serve` (below).

**Design:** 4 agents (Log Analysis, Correlation, Prediction, Advisor) plus a deterministic Verifier. Code computes every number; an LLM (optional) only words the results, and anything it says that isn't in the data is rejected. Details: [ARCHITECTURE.md](ARCHITECTURE.md). Design decisions: [DECISIONS.md](DECISIONS.md). Requirement-by-requirement proof: [JUDGING.md](JUDGING.md). Demo walkthrough: [docs/demo-script.md](docs/demo-script.md).

## Team

| Person | Agent / ownership | Responsibilities |
|---|---|---|
| **Madhav** | Architecture, all four agents, integration | Architecture and the LangGraph workflow that connects the four agents (including the zoom handoff); **Log Analysis Agent** (parsing for 7 formats with a fallback, Drain3 templates, windows and sessions, adaptive baselines, detectors D1–D5 and their fusion, the normal-spike check, evidence); **Correlation Agent** (incidents, dependency order learned from shared ids, root-cause candidates, evidence graph, next steps); **Prediction Agent** (risk scoring, trends and time to threshold, precursors, playbook, the backtested ML forecaster); **Advisor Agent**, the Ask chatbot (read-only tools, cited answers); the Verifier and masking; **LLM integration** (local Qwen through Ollama, Gemini, Claude) with rules fallback; **the API** (FastAPI: log ingestion, analysis endpoints, Ask, RCA report, serving the UI) and live mode; the Streamlit dashboard; Docker and the Render deployment; evaluation, failure-scenario injection (S1–S5) and stress testing |
| **Aarthi G** | Root-cause diagnosis (`src/logpulse/rca/`) | Diagnosis rules for HDFS, OpenStack, Apache and Linux logs; an investigator that ranks diagnoses with a confidence and says "Unknown" instead of guessing; evidence lines for each matched rule; prevention measures with how to verify; RCA reports (Markdown, HTML, JSON). Runs on every incident: the Diagnosis card, the prevent/verify part of Next steps and `GET /api/rca/report` |
| **Parit** | Web UI (`frontend/`) | The HTML/CSS/JS web UI served at `/ui` (the main UI), its helper API endpoints and tests, and 11 analytics graphs with guides. The 7-part risk score, per-detector window scores and ranked root-cause candidates were ported from ideas in his separate repository |

Details and commit references: [CONTRIBUTIONS.md](CONTRIBUTIONS.md).

## Run it

Requires **Python 3.11** (Windows: `winget install -e --id Python.Python.3.11`, or python.org).

Windows (PowerShell):
```powershell
git clone https://github.com/Maaadhavq/Log-pulse.git
cd Log-pulse
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
python -m logpulse run data/sample/OpenStack_2k.log
python -m logpulse serve        # then open http://127.0.0.1:8000/ui/
```

macOS / Linux:
```bash
git clone https://github.com/Maaadhavq/Log-pulse.git && cd Log-pulse
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && pip install -e .
python -m logpulse run data/sample/OpenStack_2k.log
python -m logpulse serve        # then open http://127.0.0.1:8000/ui/
```

The web UI (`frontend/`, Parit's) is served by the API at `/ui`. The Streamlit dashboard is the second UI: `streamlit run app/dashboard.py` (http://localhost:8501).

If PowerShell refuses to run `Activate.ps1`, skip activation and call `.\.venv\Scripts\python.exe -m logpulse ...` directly.

## Commands
| Command | What it does |
|---|---|
| `python -m logpulse run <file or folder>` | all four agents on any logs; writes `data/logpulse.duckdb`, `artifacts/findings.json` and a trace |
| `python -m logpulse run <path> --export parquet` | also exports the structured events (Parquet or CSV) |
| `python -m logpulse ask "Why is nova-compute at risk?"` | Advisor answer with citations, or "needs human review" |
| `python -m logpulse check --quick` | robustness check on logs we never tuned on (`data/unseen/`) |
| `python -m logpulse eval` | metrics against labels, when labels exist |
| `python -m logpulse serve` | API + web UI on http://127.0.0.1:8000/ui/ (logs via `POST /api/logs`, docs at `/docs`) |
| `python -m logpulse llm` | checks the runtime LLM setup with one tiny call |
| `streamlit run app/dashboard.py` | second UI (Streamlit) on http://localhost:8501 |
| `pytest` | smoke and Verifier tests |

## Data
- `data/sample/`: LogHub 2k samples (OpenStack, HDFS, BGL) plus their parsed CSVs for parser checks.
- `data/unseen/`: 13 other LogHub 2k logs. Never tune on these; they stand in for the hidden test.
- `python scripts/get_data.py --full` downloads the full OpenStack dataset (5.4 MB archive) into `data/raw/` (gitignored).

## Runtime LLM
Optional, chosen with `LLM_PROVIDER` in `.env` (see `.env.example`); `python -m logpulse llm` checks it:
- `ollama` (**demo default**): a local model, `qwen3:8b`, through the Ollama app. Free, no key, works offline. `ollama pull qwen3:8b`, keep Ollama running. Docker reaches it at `host.docker.internal:11434`.
- `gemini`: `GEMINI_API_KEY` from Google AI Studio (free tier: 20 requests a day per model; model `gemini-3-flash-preview`).
- `anthropic`: Claude (`claude-opus-5-5`) with `ANTHROPIC_API_KEY` or `ant auth login`; built and tested, not run live.
- `none` (code default): every sentence comes from rules over the computed facts.

Numbers never come from the LLM: identifiers are masked before any call, the Verifier rejects any sentence with a number or ID that is not in the facts, and the rules text is shown instead. Any LLM failure (no key, quota, Ollama not running) falls back to the same rules text.

## Root cause diagnosis and ML forecast
- **Root cause diagnosis (Aarthi's contribution, `src/logpulse/rca/`)**: every incident gets a diagnosis of what kind of failure it is (confidence, matched rules with log lines, prevention measures). Incidents page; full report at `/api/rca/report?format=md|html|json`.
- **Next steps**: each incident suggests a fix (from its own signals), prevention and how to verify. Recommendations only: a human approves every action.
- **ML forecast (`src/logpulse/forecast.py`)**: a gradient-boosted model learns each metric's next values from its own history and forecasts when it reaches its alarm level. Trained only on the past and used only when it beats "the value stays where it is" on the held-out second half. Shown on Predictions, next to the linear trend; not part of the risk score.

## Live mode, dashboard, Docker
```powershell
python -m logpulse serve                         # API + web UI on :8000 (/ui); send logs to POST /api/logs
python scripts/ship_logs.py data/raw/OpenStack --rate 5000 --analyze
streamlit run app/dashboard.py                   # second UI on :8501
$env:LOGPULSE_API_PORT=8001; docker compose up --build -d   # Docker: web UI http://localhost:8001/ui/, Streamlit :8501
python -m logpulse stress                        # stress test T1-T12 + live load -> out/STRESS.md
```
