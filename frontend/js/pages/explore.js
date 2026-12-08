import { api } from "../api.js";
import { renderLevelVolume } from "../charts.js";
import {
  chip,
  clear,
  dataTable,
  disclosure,
  el,
  emptyState,
  errorState,
  fmtDuration,
  fmtInt,
  fmtTs,
  loadingSkeleton,
  logViewer,
  meter,
  parseTs,
  refreshIcons,
  sparklineSvg,
  statTile,
  templateHighlight,
} from "../components.js";

const PAGE_SIZE = 25;

export async function mount(root, ctx) {
  const { state } = ctx;
  const run = state.meta?.run;
  const emptyHost = root.querySelector("#ex-empty");
  const content = root.querySelector("#ex-content");

  if (!run?.run_id) {
    content.classList.add("hidden");
    emptyHost.appendChild(emptyState("No analysed run yet. Pick a dataset in the top bar and click Run Pipeline.", "search"));
    return;
  }

  const ac = new AbortController();
  const { signal } = ac;

  const prof = state.profile?.profile || {};
  const ke = state.profile?.key_events || {};
  const bounds = state.meta?.time_bounds || [];
  const lo = parseTs(bounds[0]);
  const hi = parseTs(bounds[1]);
  const [rangeStart, rangeEnd] = ctx.getRange();

  // ---------------- Profile & Levels Split ----------------
  renderProfileAndLevels(root, run, prof, state.meta, lo, hi);

  // ---------------- Key Events (7 categories) ----------------
  const scopedW = ctx.filterWindows();
  const aggByWin = new Map();
  for (const w of scopedW) {
    const k = String(w.window_start);
    const cur = aggByWin.get(k) || { n_error: 0, n_warn: 0, kw_restart: 0, kw_timeout: 0, kw_conn_refused: 0, kw_oom: 0, kw_disk: 0 };
    for (const f of Object.keys(cur)) cur[f] += Number(w[f] || 0);
    aggByWin.set(k, cur);
  }
  const aggRows = Array.from(aggByWin.entries()).sort((a, b) => a[0].localeCompare(b[0])).map((x) => x[1]);

  const EVENTS = [
    { label: "Errors", n: ke.errors, col: "n_error", pat: "level:ERROR", tone: "critical" },
    { label: "Warnings", n: ke.warnings, col: "n_warn", pat: "level:WARN", tone: "warning" },
    { label: "Restarts", n: ke.restarts, col: "kw_restart", pat: "restart|reboot|start" },
    { label: "Timeouts", n: ke.timeouts, col: "kw_timeout", pat: "time.?out|timed out" },
    { label: "Slow requests", n: ke.slow_requests, col: null, pat: "time: " },
    { label: "Resource", n: Number(ke.oom || 0) + Number(ke.disk || 0), col: ["kw_oom", "kw_disk"], pat: "memory|disk|ram" },
    { label: "Connection", n: ke.conn_refused, col: "kw_conn_refused", pat: "connection|refused|unreachable" },
  ];

  const searchInput = root.querySelector("#ex-pattern-search");
  const keHost = root.querySelector("#ex-key-events");
  clear(keHost);
  for (const ev of EVENTS) {
    const spark = ev.col
      ? aggRows.map((r) => (Array.isArray(ev.col) ? ev.col.reduce((s, c) => s + r[c], 0) : r[ev.col]))
      : [];
    const tile = statTile({
      label: ev.label,
      value: fmtInt(ev.n || 0),
      sparkValues: spark,
      sparkColor: ev.tone === "critical" ? "var(--coral)" : ev.tone === "warning" ? "var(--amber)" : "var(--cyan)",
      tone: ev.tone,
      onClick: () => {
        searchInput.value = ev.pat;
        searchInput.dispatchEvent(new Event("input"));
        searchInput.scrollIntoView({ behavior: "smooth", block: "center" });
      },
    });
    tile.classList.add("key-event-tile");
    keHost.appendChild(tile);
  }

  if (ke.errors_from_words) {
    root.querySelector("#ex-guessed-note").textContent =
      `${fmtInt(ke.errors_from_words)} additional lines look like errors from message words only (no explicit level field); shown here but never vote.`;
  }

  // ---------------- Async load: Volume by Level + Templates + Template Series ----------------
  const volChartHost = root.querySelector("#ex-volume-chart");
  const volTableHost = root.querySelector("#ex-volume-table");
  const patTableHost = root.querySelector("#ex-patterns-table");
  const patDetailHost = root.querySelector("#ex-pattern-detail");
  patTableHost.appendChild(loadingSkeleton(200));

  try {
    const [volRows, tplRes, tplSeries] = await Promise.all([
      api.levelVolume({ windowS: run.window_s, signal }),
      api.templates({ limit: 1000, offset: 0, signal }),
      api.templateSeries(signal),
    ]);

    // 1. Volume by level chart
    const bucketMap = new Map();
    const seenLevels = new Set();
    for (const r of volRows || []) {
      const dt = parseTs(r.t);
      if (rangeStart && rangeEnd && dt && (dt < rangeStart || dt > rangeEnd)) continue;
      const k = String(r.t);
      const rawLvl = String(r.level || "NONE").toUpperCase();
      const lvl = ["INFO", "WARN", "ERROR", "FATAL"].includes(rawLvl)
        ? rawLvl
        : rawLvl === "WARNING"
          ? "WARN"
          : "OTHER";
      seenLevels.add(lvl);
      const cur = bucketMap.get(k) || {};
      cur[lvl] = (cur[lvl] || 0) + Number(r.n || 0);
      bucketMap.set(k, cur);
    }
    const buckets = Array.from(bucketMap.entries())
      .sort((a, b) => a[0].localeCompare(b[0]))
      .map(([t, counts]) => ({ t: fmtTs(t), counts }));
    const levels = Array.from(seenLevels);

    const hideInfoToggle = root.querySelector("#ex-hide-info");
    const drawVol = () => {
      if (!buckets.length) {
        clear(volChartHost);
        volChartHost.appendChild(emptyState("No lines in this time range.", "bar-chart-3"));
        return;
      }
      renderLevelVolume(volChartHost, { buckets, levels, hideInfo: hideInfoToggle.checked });
    };
    drawVol();
    hideInfoToggle.addEventListener("change", drawVol);

    clear(volTableHost);
    if (buckets.length) {
      volTableHost.appendChild(disclosure("Table view (lines per window & level)", dataTable({
        columns: [
          { key: "t", label: "Window" },
          ...["INFO", "WARN", "ERROR", "FATAL", "OTHER"].filter((l) => levels.includes(l)).map((l) => ({
            key: l,
            label: l,
            align: "right",
            render: (b) => fmtInt(b.counts[l] || 0),
          })),
        ],
        rows: buckets,
      }), { secondary: true }));
    }

    // 2. Patterns Explorer
    const allTemplates = tplRes?.data || [];
    const totalLines = Math.max(1, allTemplates.reduce((s, t) => s + Number(t.n || 0), 0));
    const starts = tplSeries?.starts || [];
    const seriesMap = tplSeries?.series || {};
    const keepIdx = starts
      .map((s, i) => ({ dt: parseTs(s), i }))
      .filter(({ dt }) => !rangeStart || !rangeEnd || !dt || (dt >= rangeStart && dt <= rangeEnd))
      .map((x) => x.i);
    const spanMs = lo && hi ? hi.getTime() - lo.getTime() : 0;
    const newCutoff = lo && spanMs > 0 ? lo.getTime() + 0.6 * spanMs : null;

    const enriched = allTemplates.map((t) => {
      const fullSeries = seriesMap[t.template_id] || [];
      const spark = keepIdx.slice(-80).map((idx) => fullSeries[idx] || 0);
      const firstDt = parseTs(t.first_ts);
      return {
        ...t,
        level: t.max_level || "–",
        share: (100 * Number(t.n || 0)) / totalLines,
        spark,
        isNew: Boolean(newCutoff && firstDt && firstDt.getTime() >= newCutoff),
      };
    });

    let sortBy = "lines";
    let page = 0;
    let selectedId = null;

    const excludeToggle = root.querySelector("#ex-pattern-exclude");
    const sortGroup = root.querySelector("#ex-pattern-sort");
    const countLabel = root.querySelector("#ex-pattern-count");

    const loadTemplateDetail = async (row) => {
      selectedId = row.template_id;
      renderPatterns();
      clear(patDetailHost);
      const card = el("div", { class: "card card-accent-purple" }, [
        el("div", { style: { display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap", marginBottom: "8px" } }, [
          el("strong", { class: "mono", text: row.template_id }),
          chip(row.level),
          chip(`${fmtInt(row.n)} lines`),
          el("span", { class: "section-caption", text: `first ${fmtTs(row.first_ts)} · last ${fmtTs(row.last_ts)}` }),
          row.isNew ? chip("NEW", { isNew: true }) : null,
        ]),
        el("div", { style: { marginBottom: "10px", fontSize: "0.88rem" } }, [templateHighlight(row.template)]),
      ]);
      const linesSlot = el("div", {}, [loadingSkeleton(110)]);
      card.appendChild(linesSlot);
      patDetailHost.appendChild(card);

      try {
        const lines = await api.linesByTemplate(row.template_id, 5, signal);
        clear(linesSlot);
        linesSlot.appendChild(logViewer(lines));
        refreshIcons(card);
      } catch (err) {
        if (err.name === "AbortError") return;
        clear(linesSlot);
        linesSlot.appendChild(errorState("Unable to load matching lines", err.message));
      }
    };

    const renderPatterns = () => {
      const q = (searchInput.value || "").trim();
      const exclude = excludeToggle.checked;
      let list = enriched;

      if (q) {
        if (q.toLowerCase().startsWith("level:")) {
          const wanted = q.slice(6).trim().toUpperCase().slice(0, 4);
          list = list.filter((r) => {
            const m = String(r.level || "").toUpperCase().startsWith(wanted);
            return exclude ? !m : m;
          });
        } else {
          let re = null;
          try { re = new RegExp(q, "i"); } catch { re = null; }
          list = list.filter((r) => {
            const m = re ? re.test(r.template || "") : String(r.template || "").toLowerCase().includes(q.toLowerCase());
            return exclude ? !m : m;
          });
        }
      }

      const rank = { FATAL: 0, ERROR: 1, WARN: 2, WARNING: 2 };
      list = [...list].sort((a, b) => {
        if (sortBy === "newest") return String(b.first_ts || "").localeCompare(String(a.first_ts || ""));
        if (sortBy === "errors") {
          const ra = rank[String(a.level).toUpperCase()] ?? 9;
          const rb = rank[String(b.level).toUpperCase()] ?? 9;
          return (ra - rb) || (Number(b.n) - Number(a.n));
        }
        return Number(b.n) - Number(a.n);
      });

      const totalPages = Math.max(1, Math.ceil(list.length / PAGE_SIZE));
      page = Math.max(0, Math.min(page, totalPages - 1));
      const slice = list.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

      countLabel.textContent = `${list.length} of ${enriched.length} patterns · NEW = first seen in last 40% of timeline · click a row for 5 raw lines`;

      clear(patTableHost);
      const tableNode = dataTable({
        columns: [
          { key: "template_id", label: "ID", render: (r) => el("span", { class: "mono", text: r.template_id }) },
          {
            key: "template",
            label: "Pattern",
            render: (r) => el("div", { style: { maxWidth: "460px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }, title: r.template }, [templateHighlight(r.template)]),
          },
          { key: "level", label: "Level", render: (r) => chip(r.level) },
          { key: "n", label: "Lines", align: "right", render: (r) => fmtInt(r.n) },
          {
            key: "share",
            label: "% Share",
            render: (r) => el("div", { style: { minWidth: "90px", display: "flex", flexDirection: "column", gap: "3px" } }, [
              el("span", { class: "section-caption mono", text: `${r.share.toFixed(2)}%` }),
              meter(r.share, "cyan"),
            ]),
          },
          {
            key: "spark",
            label: "Volume",
            render: (r) => sparklineSvg(r.spark, { color: "var(--purple)", width: 92, height: 22 }) || "–",
          },
          { key: "first_ts", label: "First seen", render: (r) => el("span", { class: "mono section-caption", text: fmtTs(r.first_ts) }) },
          { key: "isNew", label: "Status", render: (r) => (r.isNew ? chip("NEW", { isNew: true }) : "") },
        ],
        rows: slice,
        selectedKey: selectedId,
        getRowKey: (r) => r.template_id,
        onRowClick: loadTemplateDetail,
        emptyText: "No message patterns match this query.",
      });
      patTableHost.appendChild(tableNode);

      if (list.length > PAGE_SIZE) {
        patTableHost.appendChild(el("div", { class: "pagination-bar" }, [
          el("span", { text: `Showing ${page * PAGE_SIZE + 1}–${Math.min((page + 1) * PAGE_SIZE, list.length)} of ${list.length}` }),
          el("div", { style: { display: "flex", gap: "6px" } }, [
            el("button", {
              type: "button",
              class: "btn btn-sm",
              disabled: page === 0,
              text: "Previous",
              onClick: () => { page--; renderPatterns(); },
            }),
            el("button", {
              type: "button",
              class: "btn btn-sm",
              disabled: page >= totalPages - 1,
              text: "Next",
              onClick: () => { page++; renderPatterns(); },
            }),
          ]),
        ]));
      }
      refreshIcons(patTableHost);
    };

    searchInput.addEventListener("input", () => { page = 0; renderPatterns(); });
    excludeToggle.addEventListener("change", () => { page = 0; renderPatterns(); });
    sortGroup.addEventListener("click", (ev) => {
      const btn = ev.target.closest("button[data-sort]");
      if (!btn) return;
      sortBy = btn.dataset.sort;
      sortGroup.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b.dataset.sort === sortBy));
      page = 0;
      renderPatterns();
    });

    renderPatterns();
  } catch (err) {
    if (err.name === "AbortError") return;
    clear(patTableHost);
    patTableHost.appendChild(errorState("Unable to load Explore data", err.message));
  }

  refreshIcons(root);
  return () => ac.abort();
}

function renderProfileAndLevels(root, run, prof, meta, lo, hi) {
  const profCard = root.querySelector("#ex-profile-card");
  const lvlCard = root.querySelector("#ex-levels-card");
  clear(profCard);
  clear(lvlCard);

  const files = prof.files || [];
  const analysed = files.filter((x) => x.format !== "skipped");
  const skipped = files.filter((x) => x.format === "skipped");
  const pr = Number(run.parse_rate || 0);
  const svcs = meta?.services || [];
  const hosts = meta?.hosts || [];

  profCard.appendChild(el("div", { class: "card-title", text: "Dataset Profile" }));
  const kv = el("table", { class: "kv-table" });
  const addRow = (k, v) => {
    const td = el("td");
    if (v instanceof Node) td.appendChild(v);
    else if (Array.isArray(v)) v.forEach((n) => td.appendChild(n instanceof Node ? n : document.createTextNode(String(n))));
    else td.textContent = String(v);
    kv.appendChild(el("tr", {}, [el("td", { text: k }), td]));
  };

  addRow("Files", `${analysed.length} analysed${skipped.length ? `, ${skipped.length} skipped` : ""}`);
  for (const x of analysed.slice(0, 6)) {
    addRow(x.file, `${x.format} · ${fmtInt(x.lines)} lines${x.skipped ? ` · ${fmtInt(x.skipped)} skipped` : ""}`);
  }
  addRow("Parse rate", el("div", { style: { display: "flex", flexDirection: "column", gap: "4px" } }, [
    el("span", { class: "mono", text: `${(100 * pr).toFixed(1)}% of ${fmtInt(run.n_lines)} lines` }),
    meter(100 * pr, pr >= 0.9 ? "good" : "warning"),
  ]));
  addRow("Malformed / skipped", `${fmtInt(run.n_skipped || 0)} lines`);
  addRow("Time range", `${fmtTs(lo?.toISOString())} → ${fmtTs(hi?.toISOString())} (${fmtDuration(lo, hi)})`);
  addRow("Services", `${svcs.length}: ${svcs.slice(0, 8).join(", ")}${svcs.length > 8 ? " …" : ""}`);
  addRow("Hosts", hosts.length ? `${hosts.length}: ${hosts.slice(0, 5).join(", ")}` : "Not present in these logs");
  addRow("Message types", `${fmtInt(prof.n_templates || 0)} (Drain3 templates)`);
  if (analysed.some((x) => x.format === "bgl")) {
    addRow("Labels", "BGL first column: evaluation only, never used by detection");
  }
  for (const x of skipped) addRow(x.file, x.note || "skipped");
  profCard.appendChild(kv);

  lvlCard.appendChild(el("div", { class: "card-title", text: "Level Distribution" }));
  const levels = prof.levels || {};
  const entries = Object.entries(levels).sort((a, b) => Number(b[1]) - Number(a[1]));
  const total = Math.max(1, entries.reduce((s, [, v]) => s + Number(v || 0), 0));

  if (!entries.length) {
    lvlCard.appendChild(emptyState("No level statistics recorded.", "bar-chart"));
  } else {
    const t = el("table", { class: "kv-table" });
    for (const [k, v] of entries) {
      const pct = (100 * Number(v)) / total;
      const role = ["ERROR", "FATAL"].includes(k.toUpperCase())
        ? "critical"
        : ["WARN", "WARNING"].includes(k.toUpperCase())
          ? "warning"
          : "cyan";
      t.appendChild(el("tr", {}, [
        el("td", { class: "mono", text: k }),
        el("td", { class: "num", style: { textAlign: "right", width: "90px" }, text: fmtInt(v) }),
        el("td", { class: "num muted", style: { textAlign: "right", width: "70px" }, text: `${pct.toFixed(2)}%` }),
        el("td", { style: { width: "42%" } }, [meter(pct, role)]),
      ]));
    }
    lvlCard.appendChild(t);
  }

  const guessed = Number(prof.n_levels_guessed || 0);
  lvlCard.appendChild(el("div", {
    class: "section-caption",
    style: { marginTop: "10px" },
    text: guessed
      ? `${fmtInt(guessed)} levels guessed from words (no explicit level field); guessed levels never vote.`
      : "Levels as the programs emitted them; WARN and ERROR drive error-rate signals.",
  }));
}
