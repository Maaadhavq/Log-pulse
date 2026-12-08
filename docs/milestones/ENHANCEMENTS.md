# LogPulse: enhancements beyond the milestones

Part A is built and verified on 8 Dec 2026. Part B is the proposed next step (not built yet).

## A. Built and verified

| Enhancement | What it adds | Where |
|---|---|---|
| **Runtime LLM, local and private** | Explanations and Advisor answers worded by a local **Qwen (qwen3:8b) through Ollama** on the laptop GPU: free, offline, nothing leaves the machine. Gemini and Claude are also supported (`LLM_PROVIDER`). Qwen also answers open questions by calling read-only tools. | `src/logpulse/llm.py` |
| **Verifier (grounding guardrail)** | Identifiers are masked before any LLM call; any sentence with a number or ID not in the computed facts is rejected and replaced by rules text. Any LLM failure falls back to the same facts. | `verifier.py`, `masking.py` |
| **ML metric forecaster** | Gradient boosting (quantile 0.5 / 0.9) learns each metric's next values from its own history and forecasts when it reaches its alarm level. Trained only on the past; used only when it beats "the value stays where it is" on held-out data (full OpenStack: 50 % lower error on nova-compute error rate, 18.7 % on nova-api latency). Abstains when there is too little history. | `forecast.py` |
| **Root cause diagnosis** (Aarthi's contribution) | What kind of failure each incident is (e.g. "abnormal VM spawn/build latency", high confidence), the rules and log lines behind it, prevention measures, and a downloadable RCA report. Says "Unknown / Insufficient Evidence" instead of guessing. | `rca/` |
| **Incident next steps** | Each incident suggests a fix from its own signals, prevention, and how to verify. Recommendations only. | `correlate.py` |
| **7-part explainable risk score** | Recent anomalies 35, persistence 15, trend 15, recurrence 10, critical 10, blast radius 10, precursors 5; the parts add up exactly to the score. | `predict.py`, `config/settings.yaml` |
| **Evidence graph and ranked candidates** | Labelled, weighted links between anomalies (same VM/request id, same message type, same service, time order); ranked root-cause candidates. | `correlate.py` |
| **Web UI** (Parit's contribution) | HTML/CSS/JS dashboard at `/ui` with analytics charts and "Purpose / Why it matters" notes under every graph; Streamlit dashboard as a second UI. | `frontend/`, `app/` |
| **Live mode** | Logs arrive over an HTTP API; all four agents re-run on what was received every few seconds. 200,000 lines streamed with none lost. Upload/paste with a per-line format check. | `api.py`, `live.py` |
| **Deployment** | Docker (seed run + API + UI, one command) and a hosted demo on Render. | `Dockerfile`, `docker-compose.yml` |
| **Robustness and validation** | 13 unseen log types, format chaos, 1M-line scale, LLM fault injection, prompt-injection safety, determinism; accuracy against labels with bootstrap intervals and a per-detector benchmark. | `stress.py`, `evaluate.py` |

## B. Proposed: Hybrid Parallel Processing and Multi-Agent Architecture (PLP)

**Goal:** handle much larger log datasets by parsing in parallel, while keeping the four-agent analysis exactly as it
is. Today one process parses about 25,000 lines per second (1M lines end to end in under a minute, peak under
700 MB); parsing is the step that grows with data size, so it is the one to parallelise.

```text
raw logs
   │
   ▼
[Dataset Distribution]  splits the input into chunks by size, log format and available CPU cores
   │
   ├──► [Parsing worker 1] ─┐   each worker independently reads, parses and normalises its chunk:
   ├──► [Parsing worker 2] ─┤   timestamp, severity, request id, instance id, resource metrics
   └──► [Parsing worker N] ─┘
                            │
                            ▼
              [Central Drain3 template mining]   one miner, so every message type keeps one id
                            │
                            ▼
              [Aggregation & validation]   merge, remove duplicates at chunk borders, check integrity
                            │
                            ▼
                         DuckDB   (unified structured dataset)
                            │
                            ▼
   Log Analysis Agent → Correlation Agent → Prediction Agent → Advisor Agent   (unchanged)
```

**Components**
1. **Dataset Distribution**: looks at the input (file sizes, formats, line count) and the machine (CPU cores, memory),
   and cuts it into chunks on line boundaries, keeping each file's format together.
2. **Parallel parsing workers**: each worker reads, parses and normalises its chunk with the same parsers as today
   (regexes for OpenStack, HDFS, BGL, syslog, JSON, CSV, generic fallback) and extracts timestamps, levels, request
   and instance ids and resource metrics.
3. **Central Drain3 template mining**: templates are mined in one place so the same message gets the same template
   id across chunks (independent miners would give different ids to the same message).
4. **Aggregation and validation**: combines worker outputs in order, removes duplicates where chunks meet, keeps
   multi-line stack traces whole across chunk borders, and checks counts (lines in = events + skipped).
5. **DuckDB** stores the unified dataset; the four agents then run exactly as today.

**Expected benefits:** shorter preprocessing time through parallel execution, scaling by adding workers, and the same
analytical results as the current single-process pipeline.

**How we would verify it before adopting it:** the same input must give identical anomalies, incidents and
predictions with 1 worker and N workers (our determinism test), the line counts must reconcile, and the speed-up is
measured on 1M and 10M lines.

**Status:** design only. The current system parses in a single process.
