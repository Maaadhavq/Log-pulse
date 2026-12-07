# DECISIONS.md

One line per non-obvious choice: date · decision · why · alternative rejected. Add lines to **your lane's section only**, so two people never edit the same lines.

## Lane 1: core + integration (Madhav)
- 2026-12-07 · One architecture (Lean-4 + Verifier) instead of benching four · no time on Day 1, and the research report's evidence already favours small designs · building A/B/C/D and running the 13-test suite
- 2026-12-07 · 4 agents, one per slide milestone · shortlisted past designs were small (3 agents; one agent with a 12-call budget); each agent must be explainable in one sentence · a separate Ingest agent; Supervisor-7; Swarm-20
- 2026-12-07 · The Verifier is deterministic code, not an LLM Critic · grounding must hold when the LLM is down and must not cost LLM calls · an LLM Critic agent
- 2026-12-07 · No Supervisor: fixed LangGraph edges plus one bounded zoom loop · deterministic, testable runs with a known LLM budget · LLM routing on every turn
- 2026-12-07 · Detectors are tools that vote inside Log Analysis · same detection as "watcher agents", no extra LLM calls · one agent per detector (candidate D)
- 2026-12-07 · Baseline = quietest contiguous 30–40 % slice · a baseline that contains failures hides them (the reference repo flagged 0 anomalies) · always the first 30–40 %
- 2026-12-07 · Python 3.11 on every laptop and in Docker · one set of package versions everywhere · Python 3.10, already on Madhav's PC
- 2026-12-07 · DuckDB is written to a temp file, then atomically replaced · DuckDB allows one writer or many readers, not both; the dashboard must never block a run · one shared read-write file
- 2026-12-07 · Runtime LLM provider deferred; default `LLM_PROVIDER=none` · Madhav chooses later; every feature must work on rules · picking a provider now
- 2026-12-07 · LangGraph with a plain sequential fallback runner · App Control has blocked native wheels on this PC before; the demo must not hang on one import · LangGraph only
- 2026-12-07 · Resource and other numeric fields go in a long `metrics` table · one OpenStack line carries several metrics (ram, disk, vcpus) · `metric_name`/`metric_value` columns on `events`
- 2026-12-07 · LogHub 2k samples are committed (`data/sample/`, `data/unseen/`) · teammates and CI run without downloads; the unseen sets are our hidden-test proxy · downloading on every machine
- 2026-12-07 · Correlation learns dependency order from shared request/instance ids · CLAUDE.md rule 4 forbids hard-coded service names · the hard-coded nova-api → nova-scheduler → nova-compute chain
- 2026-12-07 · pandas pinned to 2.3.3 · Windows Smart App Control on Madhav's PC blocks the pandas 3.1.2 DLL (`DLL load failed ... Application Control policy`); 2.3.3 loads · pandas 3.x
- 2026-12-07 · `events.message` stores the raw line; Drain3 and field regexes read the message part · evidence must show the real line exactly as logged · storing only the parsed message
- 2026-12-07 · Evidence references are `{"file", "line"}` pairs · line numbers repeat across files in a folder run · bare line numbers
- 2026-12-07 · Parse rate = lines that became events or stack-trace continuations; timestamp rate reported separately · the generic fallback keeps every text line, so a separate ts_rate shows how much structure we found · counting only lines with timestamps

## Lane 2: dashboard + Docker (Kiyo)

## Lane 3: data + robustness

## Lane 4: product + pitch
