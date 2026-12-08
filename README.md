# LogPulse: Predictive incident intelligence

Bosch BGSW AI Innovation Hackathon (VIT Chennai, 7–8 Dec 2026). A multi-agent system that reads application and infrastructure logs, detects abnormal behaviour, correlates it across services, predicts failures and recommends actions, with evidence for every claim.

**Try it:** hosted demo https://logpulse-2yig.onrender.com (full OpenStack, rules text, log upload turned off). Locally: http://localhost:8001/ui/ with Docker, or http://127.0.0.1:8000/ui/ with `serve` (below).

**Design:** 4 agents (Log Analysis, Correlation, Prediction, Advisor) plus a deterministic Verifier and an adaptive **Parallel Log Processing Engine (PLPE)** inside the Log Analysis Agent. Code computes every number; an LLM (optional) only words the results, and anything it says that isn't in the data is rejected. Details: [ARCHITECTURE.md](ARCHITECTURE.md), [docs/PLPE_ARCHITECTURE.md](docs/PLPE_ARCHITECTURE.md). Design decisions: [DECISIONS.md](DECISIONS.md). Requirement-by-requirement proof: [JUDGING.md](JUDGING.md). Demo walkthrough: [docs/demo-script.md](docs/demo-script.md).

## Team

| Person | Agent / ownership | Responsibilities |
|---|---|---|
| **Madhav** | Log Analysis Agent, system architecture and integration | Architecture and the LangGraph workflow that connects the four agents (including the zoom handoff); raw log ingestion and parsing for 7 formats with a fallback for unknown ones; Drain3 template mining; windows, sessions and feature engineering; adaptive baselines; anomaly detectors D1–D5 and their fusion; the normal-spike check; evidence generation; the Verifier and masking; the LLM layer (local Qwen through Ollama, Gemini, Claude) with rules fallback; the live ingest API; the Streamlit dashboard; Docker and the Render deployment; evaluation, failure-scenario injection (S1–S5) and stress testing |
| **Aarthi G** | Correlation Agent + Advisor Agent | Event correlation, root cause analysis, diagnosis rules, service dependency analysis, prevention measures, RCA reports, the Ask page, natural-language queries, LLM integration, incident explanations and remediation recommendations |
| **Parit** | Incident Prediction Agent, PLPE architecture, frontend and API integration | Independently designed and developed the Parallel Log Processing Engine (PLPE) ingestion subsystem (`src/logpulse/ingest/plpe/`, worker pool UI, benchmarks, fault-tolerance tests); seven-part risk scoring, failure prediction, risk assessment, trend analysis, forecasting, playbook actions, risk visualisation, incident prioritisation, prediction explainability, model evaluation, the web UI (`frontend/`), dashboard integration, API endpoints and frontend integration |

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
| `python -m logpulse run <file or folder>` | all four agents on any logs (auto PLPE sequential/parallel); writes `data/logpulse.duckdb`, `artifacts/findings.json` and a trace |
| `python -m logpulse run <path> --workers 4` | run with an explicit PLPE worker count (`1`=sequential, `2`/`4`/`8`=parallel) |
| `python -m logpulse run <path> --export parquet` | also exports the structured events (Parquet or CSV) |
| `python -m logpulse ask "Why is nova-compute at risk?"` | Advisor answer with citations, or "needs human review" |
| `python -m logpulse check --quick` | robustness check on logs we never tuned on (`data/unseen/`) |
| `python -m logpulse eval` | metrics against labels, when labels exist |
| `python -m logpulse serve` | API + web UI on http://127.0.0.1:8000/ui/ (logs via `POST /api/logs`, docs at `/docs`) |
| `python -m logpulse llm` | checks the runtime LLM setup with one tiny call |
| `python scripts/benchmark_plpe.py` | real sequential vs. parallel PLPE benchmark (`workers = 1, 2, 4, 8`) with isolated RAM/CPU metrics |
| `streamlit run app/dashboard.py` | second UI (Streamlit) on http://localhost:8501 |
| `pytest` | unit, PLPE fault-tolerance, frontend API, and Verifier tests |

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

## Parallel Log Processing Engine (PLPE)

PLPE (`src/logpulse/ingest/plpe/`, designed and developed by Parit) is a parallel ingestion subsystem integrated directly inside the **Log Analysis Agent**. It is an execution engine—**not** a fifth reasoning agent—built to accelerate large log datasets while keeping Drain3 templates, DuckDB writes, and all four downstream agents 100% deterministic.

### How to Understand PLPE (Step-by-Step Flow)
```text
Raw Log Datasets (OpenStack / HDFS / BGL / Apache / Linux / JSONL)
      |
      v
1. Dataset Analyzer (analyzer.py)
      |-- Small file (< 20 MiB and < 80,000 lines) --> Sequential fast path (zero spawn overhead)
      |-- Large dataset or explicit --workers N
      v
2. Chunk Distributor (distributor.py)
      |  Splits files by byte range without breaking multiline stack traces
      v
3. Parallel Worker Pool (worker.py — ProcessPoolExecutor)
      |  Separate OS processes parse formats, extract IDs/telemetry, and run stateless
      |  7-regex Drain3 masking -> write isolated chunk Parquet + atomic .done.json checkpoints
      v
4. Result Aggregator + Centralized Drain3 (aggregator.py)
      |  Reads chunk Parquet files in deterministic (file_index, chunk_id) order, runs ONE
      |  centralized DrainMiner(pre_masked=True), and inserts into DuckDB via a single writer
      v
5. Validation & Consistency Layer (validator.py)
      |  Verifies chunk completeness, schema, row counts, zero duplicate (source_file, line_no),
      |  non-null timestamps, template references, and frequency conservation
      v
Unified DuckDB Tables (events, metrics, templates) --> Existing 4-Agent LogPulse Pipeline
```

### How to Run PLPE (Terminal & Web UI)
```powershell
python -m logpulse run data/sample --workers 4             # force 4 parallel workers
python -m logpulse run data/sample --workers 1             # compare sequential (100% identical outputs)
python scripts/benchmark_plpe.py                           # sequential vs parallel benchmark (w = 1, 2, 4, 8)
pytest tests/test_plpe.py -v                               # 9 PLPE equivalence, crash-recovery & checkpoint tests
```
In the Web UI (`http://127.0.0.1:8000/ui/#/agents`), choose a **Workers** count (`Auto / 1 / 2 / 4 / 8`) in the topbar and click **Run pipeline** to view the 5-stage PLPE flow bar, individual **Worker 1..N** cards (real OS PIDs, chunks, events parsed, throughput), and expandable Chunk Distribution table.

### Measured Benchmark Highlights (Windows 11, 12 Logical CPUs, Isolated Subprocesses)
| Dataset | `w=1` (Seq) | `w=4` (Parallel) | `w=8` (Parallel) | Parse Speedup | Total Speedup | Peak CPU |
|---|---:|---:|---:|---:|---:|---:|
| **40k OpenStack (11.35 MB)** | **3.20s** *(auto stays seq)* | 6.90s | 12.65s | 0.57x *(spawn overhead)* | 0.46x | 117.5% |
| **240k Multi-Domain (45.78 MB)** | 17.16s | **16.98s** | 19.39s | **1.50x** | **1.01x** | 255.5% |
| **480k Multi-Domain (91.56 MB)** | 41.85s | **31.80s** | **30.85s** | **2.02x – 2.18x** | **1.32x – 1.36x** | **371.9%** |

Full architecture, Drain3 design comparison, and complete benchmark tables: [docs/PLPE_ARCHITECTURE.md](docs/PLPE_ARCHITECTURE.md).

## Live mode, Web UI, Docker
```powershell
python -m logpulse serve                         # API + web UI on :8000 (/ui); send logs to POST /api/logs
python scripts/ship_logs.py data/raw/OpenStack --rate 5000 --analyze
streamlit run app/dashboard.py                   # second UI on :8501
$env:LOGPULSE_API_PORT=8001; docker compose up --build -d   # Docker: web UI http://localhost:8001/ui/, Streamlit :8501
python -m logpulse stress                        # stress test T1-T12 + live load -> out/STRESS.md
```
