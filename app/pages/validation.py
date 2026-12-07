"""Validation (docs/UI-PROMPT.md §3.8): accuracy on the known failure, a confusion matrix, S1-S5 and the stress test.
Numbers come from artifacts/eval/<run>.json (python -m logpulse eval) and artifacts/stress/latest.json."""
from __future__ import annotations

import html
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from logpulse.settings import artifacts_dir
from ui import components as ui
from ui import data, theme

st.title("Validation")
rid = data.run_id()
SCEN = {"S1": "Errors ramp up before a failure", "S2": "RAM climbs before a slowdown",
        "S3": "Errors in several services, root cause in one", "S4": "Latency spike before an outage",
        "S5": "A normal 5× traffic spike must stay silent"}


def tiles(m: dict, fa_per_h, lead, lead_note: str = "") -> None:
    c = st.columns(5)
    c[0].markdown(ui.stat_tile("Precision", f"{m.get('precision')}",
                               sub="of the alarms, how many were real"), unsafe_allow_html=True)
    c[1].markdown(ui.stat_tile("Recall", f"{m.get('recall')}", sub="of the real failures, how many we caught"),
                  unsafe_allow_html=True)
    c[2].markdown(ui.stat_tile("F1", f"{m.get('f1')}", sub="balance of the two"), unsafe_allow_html=True)
    c[3].markdown(ui.stat_tile("False alarms / hour", "–" if fa_per_h is None else f"{fa_per_h:.3g}",
                               sub="alarms with no labelled failure"), unsafe_allow_html=True)
    if lead is None:
        c[4].markdown(ui.stat_tile("Lead time", "–", sub="not computed for this data"), unsafe_allow_html=True)
    else:
        txt = f"warned {lead:.1f} min before failure" if lead > 0 else f"detected {abs(lead):.1f} min after it started"
        c[4].markdown(ui.stat_tile("Lead time", f"{lead:+.1f} min", sub=txt, good=lead > 0, help_text=lead_note),
                      unsafe_allow_html=True)


def confusion(tp: int, fp: int, fn: int, tn: int | None, unit: str) -> None:
    total = tp + fp + fn + (tn or 0)

    def cell(label: str, n, role: str | None, note: str) -> str:
        pct = f"{100 * n / total:.1f} %" if total and n is not None else ""
        border = f"border-left:4px solid {theme.STATUS[role][0]};" if role else ""
        return (f"<div class='lp-card' style='{border}'><div class='lp-muted'>{label}</div>"
                f"<div style='font-size:1.7em;font-weight:600'>{'–' if n is None else f'{n:,}'}</div>"
                f"<div class='lp-muted'>{pct} · {note}</div></div>")
    ui.md(f"""<div style="display:grid;grid-template-columns:auto 1fr 1fr;gap:8px;align-items:stretch">
<div></div><div class="lp-muted" style="text-align:center">labelled failure</div><div class="lp-muted" style="text-align:center">labelled normal</div>
<div class="lp-muted" style="align-self:center">flagged</div>{cell('true positive', tp, 'good', f'{unit} caught')}{cell('false positive', fp, 'warning', 'false alarms')}
<div class="lp-muted" style="align-self:center">not flagged</div>{cell('false negative', fn, 'critical', 'missed')}{cell('true negative', tn, None, 'correctly quiet')}
</div>""")


evals = data.latest_json(artifacts_dir() / "eval")
st.subheader("Accuracy on labelled data")
if rid and rid not in [p.stem for p in evals]:
    if st.button("Evaluate this run now", icon=":material/fact_check:",
                 help="Scores the current run against labels next to its input (python -m logpulse eval)"):
        from logpulse import evaluate

        with st.spinner("Scoring against the labels…"):
            res = evaluate.run()
        st.toast(f"evaluation: {res.get('status')}")
        st.rerun()
if not evals:
    ui.empty("Not computed yet: run the pipeline on a labelled dataset (e.g. OpenStack full), then "
             "`python -m logpulse eval`.")
else:
    stems = [p.stem for p in evals]
    cur_input = str((data.run_row(rid) if rid else {}).get("input_path") or "")

    def _input(stem: str) -> str:
        try:
            return str(json.loads((artifacts_dir() / "eval" / f"{stem}.json").read_text(encoding="utf-8")).get("input"))
        except Exception:
            return ""
    same = [x for x in stems if cur_input and _input(x) == cur_input]  # newest evaluation of the same input
    default = stems.index(rid) if rid in stems else (stems.index(same[0]) if same else 0)

    def label(stem: str) -> str:
        try:
            e = json.loads((artifacts_dir() / "eval" / f"{stem}.json").read_text(encoding="utf-8"))
            return f"{stem} · {Path(str(e.get('input'))).name}" + (" (current run)" if stem == rid else "")
        except Exception:
            return stem
    pick = st.selectbox("Evaluation", stems, index=default, format_func=label)
    e = json.loads((artifacts_dir() / "eval" / f"{pick}.json").read_text(encoding="utf-8"))
    if pick != rid:
        st.caption("This evaluation belongs to an earlier run" + (" of the same input" if _input(pick) == cur_input else "")
                   + ". Press \"Evaluate this run now\" to score the current run.")
    for s in e.get("session_labels") or []:
        m = s.get("session_level") or {}
        tn = (s.get("sessions") or 0) - (s.get("labelled_in_data") or 0) - (m.get("fp") or 0)
        lo, hi = data.time_bounds(rid) if (rid and pick == rid) else (None, None)
        hours = (hi - lo).total_seconds() / 3600 if lo is not None else None
        tiles(m, (m.get("fp") or 0) / hours if hours else None, s.get("lead_time_minutes"), s.get("lead_time_note", ""))
        st.markdown(f"**Per session** ({html.escape(Path(str(s.get('label_file'))).name)}): "
                    f"{s.get('labelled_in_data')} labelled failures among {s.get('sessions'):,} sessions")
        confusion(m.get("tp", 0), m.get("fp", 0), m.get("fn", 0), tn, "sessions")
    for ln in e.get("line_labels") or []:
        wl = ln.get("window_level") or {}
        tn = (ln.get("windows_with_lines") or 0) - (ln.get("alert_windows") or 0) - (wl.get("fp") or 0)
        tiles(wl, ln.get("false_alarms_per_hour"), None)
        st.markdown(f"**Per window** ({html.escape(str(ln.get('file')))}): {ln.get('alert_windows')} windows with "
                    f"alert lines among {ln.get('windows_with_lines'):,}; alert-line recall {ln.get('alert_line_recall')}")
        confusion(wl.get("tp", 0), wl.get("fp", 0), wl.get("fn", 0), tn, "windows")
        if ln.get("time_split") and not theme.projector():
            st.dataframe(pd.DataFrame(ln["time_split"]).T, width="stretch", row_height=ui.row_height())
    if not e.get("session_labels") and not e.get("line_labels"):
        ui.empty(e.get("note") or "No labels for this run.")

stress = data.stress_results()
st.subheader("Failure scenarios S1–S5")
t3 = next((x for x in stress.get("tests") or [] if x.get("test") == "T3"), None)
if not t3:
    ui.empty("Not computed yet: `python -m logpulse scenarios` or `python -m logpulse stress`.")
else:
    rows = []
    for k, desc in SCEN.items():
        r = (t3.get("details") or {}).get(k) or {}
        ok = bool(r.get("passed"))
        lead = r.get("lead_minutes")
        what = ("silent: no alert" if k == "S5" and ok else
                f"root cause {r.get('root_cause')}" if k == "S3" else
                (f"found {lead} min before the failure" if lead is not None and lead > 0 else
                 f"found {abs(lead)} min after onset" if lead is not None else "not found"))
        rows.append(f"<div class='lp-card' style='display:flex;gap:12px;align-items:center;margin-bottom:6px'>"
                    f"{ui.badge('good' if ok else 'critical', 'pass' if ok else 'fail')}<b>{k}</b> {html.escape(desc)}"
                    f"<span class='lp-muted' style='margin-left:auto'>{html.escape(what)}</span></div>")
    ui.md("".join(rows))
    st.caption(f"From the stress run of {stress.get('started_at')} · synthetic: the OpenStack 2k sample repeated into "
               "6 h with failures injected (`python -m logpulse scenarios` reruns them).")

st.subheader("Stress test T1–T12")
if not stress:
    ui.empty("Not computed yet: `python -m logpulse stress`.")
else:
    tests = pd.DataFrame(stress.get("tests") or [])
    sym = {"PASS": "✓ pass", "FAIL": "⬣ fail", "PARTIAL": "▲ partial", "INFO": "· info", "N/A": "· n/a",
           "NOT RUN": "· not run"}
    c = st.columns(4)
    for k, (lab, st_) in enumerate((("Pass", "PASS"), ("Partial", "PARTIAL"), ("Fail", "FAIL"), ("Info / n/a", None))):
        n = int((tests["status"] == st_).sum()) if st_ else int((~tests["status"].isin(["PASS", "PARTIAL", "FAIL"])).sum())
        c[k].markdown(ui.stat_tile(lab, f"{n}", sub=f"of {len(tests)} checks"), unsafe_allow_html=True)
    view = tests.assign(status=tests["status"].map(lambda x: sym.get(x, x)))[["test", "name", "target", "result", "status"]]
    st.dataframe(view, hide_index=True, width="stretch", row_height=ui.row_height(),
                 column_config={"result": st.column_config.TextColumn("result", width="large")})
    st.caption(f"`python -m logpulse stress` · {stress.get('started_at')} · {stress.get('seconds')} s · full report "
               "in out/STRESS.md")
