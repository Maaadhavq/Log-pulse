# LogPulse: Predictive incident intelligence

Bosch BGSW AI Innovation Hackathon (VIT Chennai, 7–8 Dec 2026). A multi-agent system that reads application and infrastructure logs, detects abnormal behaviour, correlates it across services, predicts failures and recommends actions, with evidence for every claim.

**Design:** 4 agents (Log Analysis, Correlation, Prediction, Advisor) plus a deterministic Verifier and an adaptive **Parallel Log Processing Engine (PLPE)** inside the Log Analysis Agent. Code computes every number; an LLM (optional) only words the results, and anything it says that isn't in the data is rejected. Details: [ARCHITECTURE.md](ARCHITECTURE.md), [docs/PLPE_ARCHITECTURE.md](docs/PLPE_ARCHITECTURE.md), and [README_PARIT.md](README_PARIT.md). Rules, plan and team lanes: [CLAUDE.md](CLAUDE.md). Team setup: [docs/TEAM.md](docs/TEAM.md).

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
streamlit run app/dashboard.py
```

macOS / Linux:
```bash
git clone https://github.com/Maaadhavq/Log-pulse.git && cd Log-pulse
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && pip install -e .
python -m logpulse run data/sample/OpenStack_2k.log
streamlit run app/dashboard.py
```

If PowerShell refuses to run `Activate.ps1`, skip activation and call `.\.venv\Scripts\python.exe -m logpulse ...` directly.

## Commands
| Command | What it does |
|---|---|
| `python -m logpulse run <file or folder>` | all four agents on any logs (auto PLPE sequential/parallel); writes `data/logpulse.duckdb`, `artifacts/findings.json` and a trace |
| `python -m logpulse run <path> --workers 4` | run with an explicit PLPE worker count (`1`=sequential, `2`/`4`/`8`=parallel) |
| `python -m logpulse run <path> --export parquet` | also exports the structured events (Parquet or CSV) |
| `python -m logpulse serve --host 127.0.0.1 --port 8000` | launches the FastAPI server and pure HTML/CSS/JS Web UI at `http://127.0.0.1:8000/ui/` |
| `python -m logpulse ask "Why is nova-compute at risk?"` | Advisor answer with citations, or "needs human review" |
| `python -m logpulse check --quick` | robustness check on logs we never tuned on (`data/unseen/`) |
| `python -m logpulse eval` | metrics against labels, when labels exist |
| `python scripts/benchmark_plpe.py` | real sequential vs. parallel PLPE benchmark (`workers = 1, 2, 4, 8`) with isolated RAM/CPU metrics |
| `streamlit run app/dashboard.py` | Streamlit fallback dashboard on http://localhost:8501 |
| `pytest` | unit, PLPE fault-tolerance, frontend API, and Verifier tests |

## Data
- `data/sample/`: LogHub 2k samples (OpenStack, HDFS, BGL) plus their parsed CSVs for parser checks.
- `data/unseen/`: 13 other LogHub 2k logs. Never tune on these; they stand in for the hidden test.
- `python scripts/get_data.py --full` downloads the full OpenStack dataset (5.4 MB archive) into `data/raw/` (gitignored).

## Runtime LLM
Claude (`claude-opus-5-5`), optional. With `LLM_PROVIDER=none` (the default) every sentence comes from rules over computed facts, so nothing depends on a key or the network. To turn Claude on, set `LLM_PROVIDER=anthropic` in `.env` and sign in with `ant auth login` (a Claude Console account), or set `ANTHROPIC_API_KEY` in `.env` (needed in Docker). Check it with `python -m logpulse llm`. Numbers never come from the LLM: the Verifier rejects any sentence with a number or ID that is not in the facts, and the rules text is shown instead. See `.env.example`.

## Parallel Log Processing Engine (PLPE)
Integrated directly inside the **Log Analysis Agent** (`src/logpulse/ingest/plpe/`) to accelerate preprocessing of large multi-domain log datasets while preserving exact Drain3 template identity and single-writer DuckDB safety:
- **Adaptive execution (`config/settings.yaml` -> `parallel:`):** Small datasets (`< 20 MiB` and `< 80,000` lines) automatically use the sequential fast path (`workers = 1`). Larger datasets split into multiline-safe byte-range chunks processed across parallel workers (`ProcessPoolExecutor`), writing chunk-scoped Parquet files and atomic checkpoints.
- **Exact Drain3 consistency:** Workers run stateless 7-regex Drain3 masking (`drain.mask_content()`) in parallel; the coordinator feeds pre-masked rows in deterministic `(file_index, chunk_id)` order into one centralized `DrainMiner(pre_masked=True)` and inserts into DuckDB via a single writer, followed by a post-ingest Validation & Consistency Layer.
- **Fault tolerance & observability:** Bounded in-flight backpressure, per-chunk timeouts, retry recovery, `BrokenProcessPool` worker-crash rebuild, and checkpoint resume.
- **Web UI visibility:** Open `http://127.0.0.1:8000/ui/#/agents`, select a worker count (`Auto / 1 / 2 / 4 / 8`) in the topbar, and click **Run pipeline** to inspect the 5-stage PLPE flow bar, individual **Worker 1..N** cards (OS PID, chunks, events parsed, parse time, throughput), and expandable chunk distribution table.
- Full design, architecture comparison, and benchmark tables (`workers = 1, 2, 4, 8`): [docs/PLPE_ARCHITECTURE.md](docs/PLPE_ARCHITECTURE.md).

## Live mode, Web UI, Docker
```powershell
python -m logpulse serve --host 127.0.0.1 --port 8000   # API + HTML/CSS/JS Web UI at http://127.0.0.1:8000/ui/ (API docs at /docs)
python scripts/ship_logs.py data/raw/OpenStack --rate 5000 --analyze
streamlit run app/dashboard.py                          # Streamlit fallback dashboard on :8501
docker compose up --build -d                            # all of it in Docker: dashboard :8501, API :8000
python -m logpulse stress                               # stress test T1-T12 + live load -> out/STRESS.md
```
