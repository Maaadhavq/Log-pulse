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
- 2026-12-07 · Drain3 masks also cover digits after separators (`core.728`), 8+ char hex words and file paths · BGL went from 874 templates (769 one-offs) to 113 vs 120 in the ground truth (accuracy 0.879) · the report's narrower masks
- 2026-12-07 · Warn rate is charted but does not vote in D1 · WARN-driven z-scores on 3-line windows gave 22 alarms in 15 minutes on OpenStack 2k; CLAUDE.md §4 lists error rate, latency, resources, volume · voting on warn rate
- 2026-12-07 · Rate votes need ≥ 5 lines and ≥ 2 errors in the window; p95 latency needs ≥ 5 timed requests · one stray line made z-scores of 20-100 · smoothing rates with a prior
- 2026-12-07 · D3/D4 use only templates the baseline knows · otherwise one new line counted as three votes (D2+D3+D4) and fusion meant nothing · all templates
- 2026-12-07 · D1 also needs the value above the baseline's 99.5th percentile · OpenStack's periodic image-cache error burst recurs in the normal files and raised 7 false alarms; now 1 · plain robust z
- 2026-12-07 · Window size from active time when the data has gaps; empty windows kept only up to 3 after activity · full OpenStack has a 26 h gap (900 s → 600 s windows); Linux 2k took 16.9 s on a full empty grid, now 2.8 s · a full calendar grid
- 2026-12-07 · Volume drops never vote alone; partial first/last windows excluded from volume · collection gaps and the cut-off last window look like outages (a false high-severity alarm on full OpenStack) · voting on every drop
- 2026-12-07 · Files with "label" in the name are skipped by ingest · a folder run on full OpenStack would otherwise ingest anomaly_labels.txt (reading the answers) · trusting the caller to pass only logs
- 2026-12-07 · matplotlib 3.11.2 added for Milestone 1 PNG charts (Madhav asked for PNGs) · plotly's PNG export needs kaleido plus a browser; matplotlib loads under Smart App Control · plotly + kaleido
- 2026-12-07 · `explore` reuses `run` and reads the database, then writes `out/` · one parser and one set of numbers for the profile, the dashboard and the agents · a separate exploration script
- 2026-12-07 · Early-signal error spikes report how many baseline windows had a similar rate · OpenStack's top 3 spikes are the periodic image-cache burst (7 similar baseline windows), so we say "recurring" instead of presenting them as new · listing z-scores alone
- 2026-12-07 · Session detection: D1 on the session's slowest operation and error count, plus D2, D3, D5 n-gram (history 10, top-9, start/end tokens), same fusion rule as windows · OpenStack failures are per VM instance; per-session D1 names the 5 slow VMs instead of only "a slow window" · D5 alone deciding (report F1 0.855 on HDFS, but no second opinion)
- 2026-12-07 · Sessions cut by a file edge are not judged at that edge; sessions spanning a system-wide logging gap are judged on D1 only · their middle or ends are missing from the data, which looked like broken lifecycles · judging every session the same
- 2026-12-07 · D3 threshold floor 1.0 (about two template counts) · identical baseline sessions gave a threshold of ~0, so any difference fired · no floor
- 2026-12-07 · Anomaly score = detectors agreeing + min(z, 30) / 10 · a 51.6 s VM build (z 30) ranked below a recurring error burst (z 3.8, 2 detectors) · + min(z, 20) / 20
- 2026-12-07 · Correlation links anomalies within 2 windows that share a service, an id in their evidence lines, or a learned dependency · evidence-line ids keep links explainable ("these two cite the same request") · linking on every event in the window (too many accidental shared ids)
- 2026-12-07 · Incident confidence = 0.5 + 0.1 per extra anomaly (max +0.3) + 0.1 shared ids + 0.05 dependency + 0.05 root leads by a window, cap 0.95; < 0.6 needs review · each part can be read out to a mentor · a trained model with no labels to train on
- 2026-12-07 · Risk = recent anomalies (50) + persistence (20) + trend (20) + precursors (10) + spread (10); predictions as of the end of the logs and just after each incident · the slide asks to score and prioritise with "why"; additive points explain themselves; the after-incident view shows what the system would have said then · a black-box classifier
- 2026-12-07 · Actions follow the evidence order (strongest anomaly signal first, then the trend that scored) · the playbook's file order put "raise memory limit" first for a latency incident · playbook order
- 2026-12-07 · `eval` scores OpenStack per VM session and BGL/Thunderbird per service-window; lead time uses the moment an anomaly is *known* (window end / session end) · measuring from window start claimed a +7.6 min early warning that the data doesn't support (honest value −1.1 min) · window-start lead time; "session or window" score (precision 0.09, meaningless)
- 2026-12-07 · Anomalies say "needs human review" when the normal period is under 60 minutes or 20 windows with logs · found while scoring Thunderbird (unseen): 3 false alarms from a 5-minute baseline. No detection threshold changed, but Thunderbird is no longer fully "unseen" for this rule · leaving them as confident anomalies
- 2026-12-07 · Year-less timestamps (syslog) borrow a full date found elsewhere in the line · Thunderbird lines carry "2005.11.09" and showed year 2000 · always using the placeholder year
- 2026-12-07 · Not removing OpenStack's one false positive (d7d68893, z 6.9) · it would mean raising the D1-alone threshold after seeing the labels: tuning on reported data (CLAUDE.md §8 rule 5) · raising z_extreme to 7+
- 2026-12-07 · Levels guessed from words are stored (`events.level_inferred`) but never vote (D1/D4 error rate, D2 "severe") · a word like "unable" made sendmail chatter an error spike (Thunderbird 3 false alarms → 1; unseen total 61 → 35) · narrowing the keyword list (that would be tuning to one file's words)
- 2026-12-07 · Apache/nginx `[error]`-style levels are read as real levels · without it the guessed-level rule would wrongly silence Apache's real levels. Prompted by knowing Apache's format, so noted here · leaving them guessed
- 2026-12-07 · Strong D2: a never-seen message type the program marked FATAL is an anomaly on its own (like D1 |z| ≥ 6) · lone severe lines in sparse windows never voted (BGL window recall 0.09 → 0.79, F1 0.14 → 0.73; anomaly precision 0.58) · a Poisson test on error counts (BGL's normal periods also have FATAL lines, so counts alone can't separate them)
- 2026-12-07 · `check` fails a run that finishes "partial" (a node error), not only a crash · it printed PASS for 9 runs whose detection had crashed · counting only crashes
- 2026-12-07 · Zoom is requested for incidents with confidence < 0.7 or an unclear order of services; it finds each service's first abnormal line at 4× finer windows · the handoff should sharpen the weak or ambiguous cases, not repeat confident ones; first-abnormal-line is explainable ("this ERROR line at 16:30:35") · re-running every detector at the fine scale (slower, same answer for clear incidents)
- 2026-12-07 · Incident context (components, hosts, instances, versions, environment, dependencies) comes only from the incident's evidence lines; absent values say "not found" · the slide asks to enrich with environment and version, but inventing them would break "numbers come from code" · config files or guesses
- 2026-12-07 · Advisor "metric" intent answers from the metric's own numbers (normal, highest, latest), anomalies on it and trends · the slide's example "Why is CPU high?" fell through to a generic overview; on OpenStack the honest answer is that CPU stayed normal · routing it to the generic overview
- 2026-12-07 · The Day 2 walkthrough traces the incident behind the highest-risk prediction · so the Prediction step and the Advisor's answer cite the same prediction (they disagreed when the most confident incident was picked) · the most confident incident
- 2026-12-07 · Evidence order follows the signal (latency anomaly → the slow requests first) · A-0002's evidence first showed unrelated image-cache WARN lines · fixed WARN-first order
- 2026-12-07 · Live mode: logs arrive over HTTP (`POST /api/logs`) into a spool, and the whole pipeline re-runs on everything received every 15 s (micro-batch) · Madhav asked for logs via an API instead of a file path; re-running the tested batch pipeline gives the same numbers as the file run (verified on full OpenStack) and keeps the baseline, sessions and correlation over all history · an incremental streaming rewrite of every detector (days of work, new untested numbers)
- 2026-12-07 · FastAPI + uvicorn added (Madhav asked for the API); the API binds to 127.0.0.1 by default and needs `X-API-Key` on every POST when `LOGPULSE_API_TOKEN` is set · the web-app endpoints in FRONTEND_HANDOVER §4 now exist · Flask (no request validation, no /docs page)
- 2026-12-07 · Spool source names are sanitised (no paths) and names containing "label" are refused · a client could otherwise write outside the spool or slip evaluation labels into the analysis · trusting client names
- 2026-12-07 · `scripts/ship_logs.py` is standard-library only (replay at a set rate, or follow a growing file) · runs on any laptop or server without installing our stack · requiring the full requirements on the sending side
- 2026-12-07 · duckdb pinned to 2.0.0 · the unchanged 2.0.1 DLL became blocked by Smart App Control mid-session ("An Application Control policy has blocked this file"); 2.0.0 loads, 1.5.2 is blocked too · turning off Smart App Control (a security setting)

## Lane 2: dashboard + Docker (Kiyo)

## Lane 3: data + robustness

## Lane 4: product + pitch
