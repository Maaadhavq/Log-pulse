# LogPulse: artifacts for the four milestones

Bosch BGSW AI Innovation Hackathon, VIT Chennai, 7 to 8 Dec 2026. Repository: https://github.com/Maaadhavq/Log-pulse

Everything here was generated on 8 Dec 2026 from one run on the **full OpenStack dataset** (LogHub: 207,820 lines,
3 services, known failure injected on 14 May 2017). Every number comes from code, not from an LLM.

Live demo: https://logpulse-2yig.onrender.com (rules text, log upload turned off), or locally
`docker compose up --build -d` then http://localhost:8001/ui/ (with `LOGPULSE_API_PORT=8001`).

| Milestone | What it asked | Artifacts in this folder | Headline result |
|---|---|---|---|
| **1. Setup & Exploration** | load and explore the logs; formats, services, key events, metrics | `1-setup-exploration/PROFILE.md`, `charts/` (10 PNG) | 207,820 lines parsed (100 %), 3 services, levels, top message types, per-service baselines, early signals with real log lines |
| **2. Anomaly Detection** (Log Analysis Agent) | detect unusual patterns and error spikes, early signals with evidence | `2-anomaly-detection/FINDINGS.md`, `anomalies.csv`, `findings.json` | 8 anomalies, 7 in the failure-injected period; each with detector votes, value vs normal, and 3 to 10 real log lines |
| **3. Predict & Recommend** (Correlation + Prediction Agents) | predict incidents/failures, actionable and explainable recommendations | `3-predict-recommend/RCA_REPORT.md` (+ `.html`), `incidents.json`, `predictions.json` | 3 incidents; root cause nova-compute (I-002 confidence 0.90); diagnosis "abnormal VM spawn/build latency" (high); P-001 Medium 65.8 with why, ETA and actions |
| **4. End-to-End Demonstration** | complete multi-agent workflow, evidence, actions, dashboard | `4-end-to-end/agent_trace.jsonl`, `accuracy_openstack.json`, `STRESS.md`, `JUDGING.md`, `demo-script.md` | 4 agents + Verifier in one LangGraph flow; failing VMs found 4/4 (precision 0.8, F1 0.889); stress test results |

Beyond the milestones (LLM, ML forecaster, root cause diagnosis, web UI, live API, deployment, and the proposed
parallel-processing pipeline): see [ENHANCEMENTS.md](ENHANCEMENTS.md).

## Milestone 1: Setup & Exploration
- `PROFILE.md`: files and parse rate, services, levels, top message types (Drain3 templates), key events (errors,
  warnings, slow requests), per-service baselines, early signals with the real log lines.
- `charts/`: log volume per service, levels, error rate, latency p95, RAM / disk / vCPU %, top templates, signals
  with anomalies, anomaly timeline.
- Regenerate: `python -m logpulse explore data/raw/OpenStack`.

## Milestone 2: Anomaly Detection (Log Analysis Agent)
- `FINDINGS.md`: how the agent decides (baseline = quietest stretch of the logs; detectors D1 z-score, D2 new message
  type, D3 PCA, D4 IsolationForest, D5 event-order model; an anomaly needs 2 or more votes or one very strong signal),
  what it did step by step, every confirmed anomaly with evidence lines, normal spikes it ignored, early signals.
- `anomalies.csv`: the 8 anomalies (id, service, time, scope, severity, score, detectors, reason).
- `findings.json`: the machine-readable Day 1 summary.
- Regenerate: `python -m logpulse detect data/raw/OpenStack`.

## Milestone 3: Predict & Recommend (Correlation + Prediction Agents)
- `RCA_REPORT.md` / `.html`: root cause analysis and prevention plan per incident (diagnosis rules, confidence,
  matched log lines, prevention measures with how to verify). Root cause diagnosis is Aarthi's contribution.
- `incidents.json`: each incident with its root-cause service, confidence, diagnosis and **next steps** (suggested
  fix, prevention, verification).
- `predictions.json`: each prediction with the 7-part risk score (parts add up to the score), risk patterns, trend
  and time-to-alarm, the ML forecast with its held-out record, and playbook actions (confidence, impact, recovery
  time, why, risk of acting). We recommend; a human approves every action.
- Live: `GET /api/rca/report?format=md`.

## Milestone 4: End-to-End Demonstration
- `agent_trace.jsonl`: every agent step of the run (inputs, outputs, timing, zoom hand-off, Verifier verdicts).
- `accuracy_openstack.json`: scored against the dataset's labels (labels are read only by the evaluator).
- `STRESS.md`: scenario injection S1 to S5, unseen logs, format chaos, scale, LLM faults, grounding, determinism,
  Advisor exam, prompt-injection safety, live API load.
- `JUDGING.md`: every requirement on the slides mapped to the page or command that proves it.
- `demo-script.md`: the 5-minute walkthrough.

**Honest limits:** HDFS 100k recall is weak (0.07); on OpenStack the first signal comes 1.1 min after the first
failing VM starts (detection, not early warning); scenario logs S1 to S5 are synthetic.
