"""Robustness checks (ARCHITECTURE.md §9): `python -m logpulse check [--quick]`.

unseen: run unchanged on every log in data/unseen/ (never tuned on) -> no crash, parse rate >= 90 %.
Each run uses its own temp database and artifacts folder, so the demo database is never touched.
"""
from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

from .settings import ROOT


def _run_isolated(path: Path) -> dict:
    from .agents.graph import run_pipeline

    with tempfile.TemporaryDirectory(prefix="logpulse-check-") as tmp:
        old = {k: os.environ.get(k) for k in ("LOGPULSE_DB", "LOGPULSE_ARTIFACTS")}
        os.environ["LOGPULSE_DB"] = str(Path(tmp) / "check.duckdb")
        os.environ["LOGPULSE_ARTIFACTS"] = str(Path(tmp) / "artifacts")
        t0 = time.perf_counter()
        try:
            res = run_pipeline(path)
            prof = res.get("profile") or {}
            return {"input": path.name, "ok": res["status"] == "ok", "crash": False, "status": res["status"],
                    "parse_rate": prof.get("parse_rate", 0.0), "ts_rate": prof.get("ts_rate", 0.0),
                    "events": prof.get("n_events", 0), "formats": prof.get("formats", {}),
                    "anomalies": (res["summaries"].get("log_analysis") or {}).get("n_anomalies"),
                    "errors": res["errors"], "seconds": round(time.perf_counter() - t0, 2)}
        except Exception as e:
            return {"input": path.name, "ok": False, "crash": True, "status": "crash", "parse_rate": 0.0,
                    "errors": [f"{type(e).__name__}: {e}"], "seconds": round(time.perf_counter() - t0, 2)}
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


def unseen(limit: int | None = None) -> list[dict]:
    files = sorted((ROOT / "data" / "unseen").glob("*.log"))
    return [_run_isolated(f) for f in (files[:limit] if limit else files)]


def run(quick: bool = False) -> dict:
    results = {"unseen": unseen(limit=4 if quick else None)}
    rows = results["unseen"]
    passed = [r for r in rows if not r["crash"] and r["parse_rate"] >= 0.9]
    results["summary"] = {"unseen_total": len(rows), "unseen_passed": len(passed),
                          "crashes": sum(1 for r in rows if r["crash"])}
    return results
