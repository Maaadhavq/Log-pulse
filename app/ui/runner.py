"""Run pipeline from the UI: run_pipeline in a background thread, progress read live from the run's trace."""
from __future__ import annotations

import threading
import time

from logpulse.trace import new_run_id

_JOBS: dict[str, dict] = {}  # module level: survives Streamlit reruns within the server process


def start(path: str) -> str:
    rid = new_run_id()
    _JOBS[rid] = {"status": "running", "path": path, "started": time.time(), "error": None}

    def work() -> None:
        try:
            from logpulse.agents.graph import run_pipeline

            res = run_pipeline(path, run_id=rid)
            _JOBS[rid].update(status="done" if res["status"] == "ok" else "partial", errors=res.get("errors"),
                              seconds=round(time.time() - _JOBS[rid]["started"], 1))
        except Exception as e:  # shown in the UI; the published database is untouched on failure
            _JOBS[rid].update(status="failed", error=f"{type(e).__name__}: {e}")

    threading.Thread(target=work, name=f"logpulse-run-{rid}", daemon=True).start()
    return rid


def job(rid: str | None) -> dict | None:
    return _JOBS.get(rid) if rid else None
