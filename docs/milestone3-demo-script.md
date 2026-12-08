# Milestone 3 (Predict & Recommend) demo script, about 5 minutes

Checkpoint question: **"Show the end-to-end working solution that correlates, predicts and recommends with clear evidence."**
One story, one incident: **I-002**, slow VM builds in nova-compute on 14 May 2017 (full OpenStack, 207,820 lines).
Every number below comes from that run (`python -m logpulse run data/raw/OpenStack`). Status: rules text (LLM off), so
say so if asked.

## Before you start (2 minutes before)
- Open the UI: **local Docker http://localhost:8001/ui/** (no Wi-Fi needed). Backup: **https://logpulse-2yig.onrender.com**
  (free tier: open it 1 minute early so it wakes up). Second backup: Streamlit dashboard http://localhost:8501.
- Top bar: dataset **OpenStack full**, time range **All**, all services. Dark theme. Projector toggle on if the room is big.
- Keep one terminal ready for `python -m logpulse ask "Why is CPU high?"` in case the browser fails.

## Flow (maps to the 5 boxes on the Day 2 slide)

| # | Time | Click | Say (short) | Point at |
|---|---|---|---|---|
| 0 | 0:00–0:20 | **Overview** | "LogPulse reads raw logs and four agents turn them into incidents, a risk score and actions, with the log lines as proof. This is the full OpenStack dataset: 207,820 lines, 3 services, 100 % parsed, 8 anomalies, 3 incidents." | KPI tiles, Service Health: nova-compute is the one in trouble |
| 1 | 0:20–1:30 | **Incidents → I-002** | **Correlate & enrich.** "The Correlation Agent linked 4 anomalies across time into one incident. It learned that nova-api calls nova-compute from 4,129 shared request ids (we never hard-code service names). Root cause: nova-compute, confidence 0.90. First signal A-0004: p95 latency 31.7 s against a normal 21.1 s. Worst point A-0005: a VM build took 51.6 s against a normal 20.5 s." | RCA strip (Root cause → Critical failure → Impact), evidence graph (service → anomalies → first log line), timeline, context (components, VM instances, versions, "not found" when the logs don't say) |
| 1b | | click **Evidence** on the root cause | "Every claim opens its proof: the detector votes, the values against the normal period, and the real log lines with line numbers." | Signals tab, Log lines tab |
| 2 | 1:30–2:30 | **Predictions → P-001 nova-compute** | **Predict & prioritise.** "The Prediction Agent scores risk 0–100 and maps it to High / Medium / Low. Right after the first incident, nova-compute is **Medium, 66**. The score is 7 weighted parts that add up exactly: recent anomalies 35, rising trend 15, a critical anomaly 10, blast radius 3, persistence 3. Risk patterns: increasing latency and resource saturation. The trend says the alarm level is 94 to 240 minutes away, medium confidence." | Risk card, forecast chart with the band and the threshold, Why factors |
| 3 | 2:30–3:15 | stay on **Predictions → What next** | **Recommend.** "Actions come from a playbook keyed by the risk pattern: scale out nova-compute and check its slowest dependency, confidence 0.5, recovery 5 to 15 minutes, with why and the risk of acting. We recommend; a human approves. Approve only records the decision; nothing is executed." | Action cards, Approve / Dismiss |
| 4 | 3:15–4:15 | **Ask LogPulse** | **Advisor Agent.** Type: *Why is nova-compute at risk?* then *What should I do?* then *Why is CPU high?* "It answers from the agents' results and cites the IDs and log lines. CPU was normally 5 % and peaked at 6.25 %, so it says CPU is not the problem: it does not invent a cause." | Citations, source badge (rules / LLM), "needs human review" when evidence is thin |
| 5 | 4:15–4:50 | **Agents** | **End-to-end.** "One LangGraph workflow: Ingest → Log Analysis → Correlation, which can ask Log Analysis to zoom into finer windows → Prediction → Advisor. Code computes every number; when an LLM is on, it only words the findings and a Verifier rejects any number or ID that isn't in the facts." | 5-stage pipeline, zoom handoff, Verifier verdicts |
| 6 | 4:50–5:00 | **Validation** (optional, if asked) | "On the labelled OpenStack failures we caught 4 of 4 failing VMs with 1 false alarm (F1 0.89). BGL F1 0.73. HDFS recall is weak (0.07) and we say so." | Confusion matrix, S1–S5 scenarios |

Closing line: *"Correlate, predict, recommend, each with the log lines that prove it, and a human in charge of every action."*

## Likely mentor questions
- **Where is the ML / AI?** Detectors are ML and statistics: robust z-score, new-message detection, PCA reconstruction
  error, IsolationForest, and an n-gram sequence model, fused by vote. Trend = linear fit with R². The LLM (Claude) only
  explains, never computes, and is checked by the Verifier.
- **Why Medium and not High?** The score is the sum of 7 weighted parts with fixed, written-down reasons. We did not tune
  the weights to get High: the evidence is one service, short persistence.
- **How did you learn the dependency?** Requests that appear in nova-api first and nova-compute later share request ids:
  4,129 of them. Nothing is hard-coded.
- **How do you avoid reading the answers?** Labels are only read by `evaluate.py`, never by detection or thresholds.
- **What if the LLM is down?** Rules text with the same numbers; the demo runs that way now.
- **What if evidence is weak?** It says "needs human review" (I-003 does, confidence 0.55) instead of guessing.
- **Early warning?** Injected scenarios: errors flagged 3.3 min before the burst (S1), RAM 36 min before the slowdown (S2),
  latency 4 min before the outage (S4); normal spikes stay silent (S5). On real OpenStack we detect, not predict: first
  signal 1.1 min after the first failing VM started.
- **Scale?** 1M lines in under 3 minutes, under 700 MB; live API took 200,000 lines with none lost.

## If something breaks
- UI blank: Streamlit at http://localhost:8501 has the same pages (Incidents, Predictions, Ask, Agents).
- No browser: `python -m logpulse ask "What should I do?"` and `out/FINDINGS.md` (walkthrough section).
