# Contributions

This file is based on the git history of `main` (`git shortlog -sn main`, `git log --author=<name> --stat`).
Anyone can check it with those commands. As of 8 Dec 2026: Madhav 64 commits, Parit 5, Aarthi 1.

## Madhav: architecture, all four agents, integration

Author of every commit to the core pipeline (`src/logpulse/`, apart from `rca/` and the frontend helper endpoints in `api.py`):

- Architecture: the four agents plus the Verifier, and the LangGraph workflow with the zoom handoff
- **Log Analysis Agent:** parsing for 7 formats plus a fallback, Drain3 templates, windows and sessions, the baseline, detectors D1–D5, fusion, the normal-spike check, evidence
- **Correlation Agent:** incidents, the dependency order learned from shared request ids, root-cause candidates, the evidence graph, next steps (`correlate.py`)
- **Prediction Agent:** risk scoring, trends and time to threshold, precursors, the playbook, the ML metric forecaster with its backtest (`predict.py`, `recommend.py`, `forecast.py`)
- **Advisor Agent:** intents, read-only tools, answers with evidence (`agents/advisor_agent.py`)
- LLM layer: Ollama/Qwen, Gemini, Claude, masking, the Verifier, the rules fallback (`llm.py`, `verifier.py`, `masking.py`)
- Live ingest API, Streamlit dashboard, Docker, Render deployment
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

## Parit — Incident Prediction Agent, PLPE Architecture, Frontend, and API Integration

**Primary ownership:** Incident Prediction Agent + Parallel Log Processing Engine (PLPE) + Frontend and API Integration

### Responsibilities and contributions
- Independently designed and developed the **Parallel Log Processing Engine (PLPE)** architecture from scratch. **The PLPE architecture is Parit's individual contribution.**
- Implemented the PLPE pipeline in the `parit` Git branch.
- Designed PLPE as a parallel ingestion subsystem supporting the Log Analysis Agent, not as a fifth reasoning agent.
- Dataset analysis and adaptive selection between sequential and parallel execution.
- Chunk distribution while preserving log-event boundaries, including multiline stack traces.
- Multiprocessing worker-pool architecture for parallel parsing, field and telemetry extraction, and stateless Drain3 regex masking.
- Worker-specific Parquet intermediate outputs and checkpoint-based processing.
- Deterministic result aggregation, centralized Drain3 template mining, and controlled single-writer DuckDB integration.
- Validation of chunk completeness, schemas, row counts, duplicate source lines, and template consistency.
- Fault-tolerance design, including retries, worker-pool recovery, and checkpoint resume.
- Seven-part risk scoring, failure prediction, risk assessment, trend analysis, and forecasting.
- Playbook actions, predictive analytics, and incident prioritization.
- Prediction explainability, model evaluation, and risk visualization.
- Prediction-related API endpoints, dashboard integration, and frontend integration.
- Also contributed supporting help to the Log Analysis Agent and its integration with the prediction workflow.

### PLPE Architecture — Designed and Developed Solely by Parit

PLPE is a parallel ingestion subsystem designed to improve the processing of large log datasets. It supports the existing LogPulse Log Analysis Agent; it is an execution engine, not an additional reasoning agent.

#### Architecture flow
```text
Raw Log Datasets
      |
      v
Dataset Analyzer
      |
      v
Chunk Distributor
      |
      v
Parallel Worker Pool
      |
      v
Worker-specific Parquet Outputs
      |
      v
Result Aggregator
      |
      v
Centralized Drain3 Template Mining
      |
      v
Validation and Consistency Checks
      |
      v
Unified DuckDB Tables
(events, metrics, templates)
      |
      v
Existing LogPulse Analysis Pipeline
```

#### Main architectural components
1. **Dataset Analyzer (`analyzer.py`)**  
   Inspects dataset characteristics and available system resources, then selects sequential or parallel execution. The small-dataset threshold avoids multiprocessing overhead when parallel execution is not worthwhile.
2. **Chunk Distributor (`distributor.py`)**  
   Divides large inputs into manageable chunks while preserving record boundaries and multiline log events. Chunk and source metadata support deterministic reconstruction.
3. **Parallel Worker Pool (`worker.py`)**  
   Uses separate operating-system processes to perform supported-format parsing, field extraction, telemetry extraction, and stateless Drain3 regex masking. Workers write isolated Parquet outputs rather than writing directly to the shared DuckDB database.
4. **Result Aggregator and Centralized Drain3 (`aggregator.py`)**  
   Reads worker outputs in deterministic file and chunk order. A single centralized Drain3 miner performs stateful template clustering, and the coordinator controls writes to DuckDB.
5. **Validation Layer (`validator.py`)**  
   Checks chunk completion, schema validity, row counts, duplicate source-line records, timestamp validity, template references, and frequency conservation.
6. **Fault tolerance and recovery**  
   Uses bounded in-flight work, retries, worker-pool recovery, and completion checkpoints to support recovery from interrupted or failed chunks.

#### Key architectural decisions
- Parallelize stateless parsing and masking work, but keep stateful Drain3 clustering centralized and ordered.
- Use Parquet as intermediate worker output to avoid concurrent worker writes to the same DuckDB database.
- Use a controlled single-writer path for final database insertion.
- Preserve the existing four-agent LogPulse architecture while accelerating its ingestion stage.

**Branch location:** The PLPE pipeline is in the `parit` branch.

---
The Parallel Log Processing Engine (PLPE) code is on the `parit` branch only. It is **not merged** and not part of the submitted system.

## Chahanaa

No commits on `main`.
