import { api } from "../api.js";
import {
  chip,
  clear,
  dataTable,
  disclosure,
  el,
  emptyState,
  fmtInt,
  pipelineBar,
  pipelineState,
  refreshIcons,
  statusBadge,
} from "../components.js";

function summarizeOutput(agent, o = {}) {
  if (o.error) return `error: ${o.error}`;
  if (agent === "log_analysis") return `${o.n_anomalies ?? "–"} anomalies · ${o.window_s ?? "–"} s windows`;
  if (agent === "correlation") return `${o.n_incidents ?? "–"} incidents · ${(o.zoom_requests || []).length} zoom request(s)`;
  if (agent === "zoom") return `looked again at ${o.zoomed ?? 0} incident(s) with ${o.fine_window_s ?? "–"} s windows`;
  if (agent === "prediction") return `${o.n_predictions ?? "–"} predictions`;
  if (agent === "advisor") return String(o.whats_wrong || "briefing written").slice(0, 160);
  return Object.entries(o)
    .filter(([, v]) => typeof v !== "object" || v === null)
    .slice(0, 4)
    .map(([k, v]) => `${k}: ${v}`)
    .join(" · ") || "ok";
}

export async function mount(root, ctx) {
  const { state } = ctx;
  const ac = new AbortController();
  let pollTimer = null;
  let selectedStageKey = null;

  const emptyHost = root.querySelector("#ag-empty");
  const content = root.querySelector("#ag-content");
  const refreshBtn = root.querySelector("#ag-refresh-btn");

  const renderTrace = (rid, events, isRunning = false) => {
    if (!rid) {
      content.classList.add("hidden");
      clear(emptyHost);
      emptyHost.appendChild(emptyState("No run trace yet. Pick a dataset in the top bar and click Run Pipeline.", "cpu"));
      refreshIcons(root);
      return;
    }

    content.classList.remove("hidden");
    clear(emptyHost);

    const stages = pipelineState(events);
    root.querySelector("#ag-run-title").textContent =
      `Run ${rid}${isRunning ? " · Live Execution In Progress" : ""}`;

    const pipeHost = root.querySelector("#ag-pipeline-host");
    const stageOutHost = root.querySelector("#ag-stage-output");
    clear(pipeHost);
    pipeHost.appendChild(pipelineBar(stages, {
      onStageClick: (st) => {
        selectedStageKey = selectedStageKey === st.key ? null : st.key;
        renderStageOutput(stages);
      },
    }));

    const renderStageOutput = (curStages) => {
      clear(stageOutHost);
      const st = curStages.find((s) => s.key === selectedStageKey);
      if (!st) return;
      stageOutHost.appendChild(el("div", { class: "card", style: { background: "var(--bg-secondary)" } }, [
        el("div", { class: "card-header" }, [
          el("strong", { text: `${st.label} — Stage Output` }),
          el("button", {
            type: "button",
            class: "btn btn-sm btn-ghost",
            text: "Close",
            onClick: () => {
              selectedStageKey = null;
              clear(stageOutHost);
            },
          }),
        ]),
        el("pre", { class: "json-pre", text: JSON.stringify(st.outputs || {}, null, 2) }),
      ]));
    };
    renderStageOutput(stages);

    // Agent execution summary table
    const ends = events.filter((e) => e.event === "end" && e.agent !== "orchestrator");
    const stepsHost = root.querySelector("#ag-steps-table");
    clear(stepsHost);
    stepsHost.appendChild(dataTable({
      columns: [
        { key: "agent", label: "Agent", render: (e) => el("span", { class: "mono", style: { fontWeight: 600 }, text: e.agent }) },
        { key: "duration_ms", label: "Seconds", align: "right", render: (e) => (Number(e.duration_ms || 0) / 1000).toFixed(2) },
        { key: "llm_calls", label: "LLM Calls", align: "right", render: (e) => fmtInt(e.llm_calls || 0) },
        { key: "result", label: "Result", render: (e) => summarizeOutput(e.agent, e.outputs || {}) },
      ],
      rows: ends,
      emptyText: isRunning ? "Waiting for first agent stage to finish…" : "No completed agent steps recorded.",
    }));

    // Log analysis tool steps
    const toolEvs = events.filter((e) => e.event === "tool");
    const toolsSec = root.querySelector("#ag-tools-section");
    const toolsHost = root.querySelector("#ag-tools-table");
    clear(toolsHost);
    toolsSec.classList.toggle("hidden", !toolEvs.length);
    if (toolEvs.length) {
      toolsHost.appendChild(dataTable({
        columns: [
          { key: "tool", label: "Tool", render: (e) => el("span", { class: "mono", text: e.tool || "–" }) },
          { key: "duration_ms", label: "Seconds", align: "right", render: (e) => (Number(e.duration_ms || 0) / 1000).toFixed(2) },
          { key: "result", label: "Result", render: (e) => summarizeOutput(e.tool || "", e.outputs || {}) },
        ],
        rows: toolEvs,
      }));
    }

    // Zoom handoffs
    const zooms = ends
      .filter((e) => e.agent === "correlation")
      .flatMap((e) => e.outputs?.zoom_requests || []);
    const zoomSec = root.querySelector("#ag-zoom-section");
    const zoomHost = root.querySelector("#ag-zoom-table");
    clear(zoomHost);
    zoomSec.classList.toggle("hidden", !zooms.length);
    if (zooms.length) {
      const cols = Object.keys(zooms[0]).map((k) => ({ key: k, label: k }));
      zoomHost.appendChild(dataTable({ columns: cols, rows: zooms }));
    }

    // Verifier verdicts
    const verdicts = events.filter((e) => e.event === "verdict");
    const verdHost = root.querySelector("#ag-verdicts-table");
    clear(verdHost);
    verdHost.appendChild(dataTable({
      columns: [
        { key: "checked_for", label: "For Agent", render: (e) => el("span", { class: "mono", text: e.checked_for || "–" }) },
        { key: "kind", label: "Kind" },
        {
          key: "verdict",
          label: "Verdict",
          render: (e) => {
            const v = String(e.verdict || "");
            if (v === "approved") return statusBadge("good", "approved");
            if (v === "fallback") return statusBadge("warning", "fallback");
            return chip(v || "rules");
          },
        },
        { key: "source", label: "Text From", render: (e) => chip(e.source || "rules") },
        { key: "rejected", label: "Rejected Claims", render: (e) => (e.rejected || []).join(", ") || "–" },
      ],
      rows: verdicts,
      emptyText: "No verifier verdicts recorded for this run.",
    }));

    // LLM calls
    const llmCalls = events.filter((e) => e.event === "llm_call");
    const llmSec = root.querySelector("#ag-llm-section");
    const llmHost = root.querySelector("#ag-llm-table");
    clear(llmHost);
    llmSec.classList.toggle("hidden", !llmCalls.length);
    if (llmCalls.length) {
      llmHost.appendChild(dataTable({
        columns: [
          { key: "agent", label: "Agent", render: (e) => el("span", { class: "mono", text: e.agent }) },
          { key: "kind", label: "Kind" },
          { key: "model", label: "Model", render: (e) => el("span", { class: "mono section-caption", text: e.model || "–" }) },
          { key: "ok", label: "Status", render: (e) => (e.ok ? statusBadge("good", "ok") : statusBadge("critical", "failed")) },
          { key: "input_tokens", label: "In Tok", align: "right", render: (e) => fmtInt(e.input_tokens) },
          { key: "output_tokens", label: "Out Tok", align: "right", render: (e) => fmtInt(e.output_tokens) },
          { key: "latency_ms", label: "Latency (ms)", align: "right", render: (e) => fmtInt(e.latency_ms) },
          { key: "error", label: "Error" },
        ],
        rows: llmCalls,
      }));
    }

    // Raw trace
    const rawHost = root.querySelector("#ag-raw-trace");
    clear(rawHost);
    rawHost.appendChild(disclosure(`Raw Trace (${events.length} JSON events)`, el("pre", {
      class: "json-pre",
      text: JSON.stringify(events, null, 2),
    })));

    refreshIcons(root);
  };

  const fetchAndRender = async () => {
    const activeJobId = state.activeJobId;
    const rid = activeJobId || state.meta?.run?.run_id;
    if (!rid) {
      renderTrace(null, [], false);
      return;
    }
    try {
      const events = await api.trace({ runId: rid, signal: ac.signal });
      if (!activeJobId) state.trace = events;
      renderTrace(rid, events, Boolean(activeJobId));
    } catch (err) {
      if (err.name === "AbortError") return;
      renderTrace(rid, state.trace || [], Boolean(activeJobId));
    }
  };

  refreshBtn.addEventListener("click", fetchAndRender);
  await fetchAndRender();

  // Poll only while a pipeline job is actively running
  pollTimer = setInterval(() => {
    if (state.activeJobId) fetchAndRender();
  }, 1500);

  return () => {
    ac.abort();
    if (pollTimer) clearInterval(pollTimer);
  };
}
