"""HTTP API (python -m logpulse serve): logs come in over HTTP, results go out as JSON.

Ingest (what a log shipper calls):
  POST /api/logs                {"source": "nova-api.log", "lines": ["...", ...]}  or  {"source": ..., "events": [{...}]}
  POST /api/logs/{source}       raw text body, one log line per line (curl --data-binary @file)
  POST /api/analyze             run all four agents now on everything received (otherwise every live.interval_s)
Read (what the dashboard / a web app calls):
  GET  /api/health  /api/status  /api/run  /api/profile  /api/windows?service=  /api/templates?limit=
  GET  /api/anomalies?limit=  /api/anomalies/{id}  /api/incidents  /api/incidents/{id}  /api/predictions  /api/trace
  POST /api/ask                 {"question": "..."}
If LOGPULSE_API_TOKEN is set, every POST needs the header X-API-Key: <token>.
"""
from __future__ import annotations

import json
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from . import store, trace
from .agents import tools
from .live import LiveSpool, SourceError, jsonable
from .settings import artifacts_dir


class LogBatch(BaseModel):
    source: str = Field(..., description="log file / stream name, e.g. nova-api.log (decides the service name)")
    lines: list[str] | None = Field(None, description="raw log lines")
    events: list[dict[str, Any]] | None = Field(None, description="structured events: ts, level, service, message")


class Question(BaseModel):
    question: str


def create_app(live_root: str | Path | None = None, db: str | Path | None = None,
               interval_s: float | None = None, fresh: bool = False) -> FastAPI:
    spool = LiveSpool(live_root, db=db, interval_s=interval_s)
    if fresh:
        spool.reset()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        spool.start()
        yield
        spool.stop()

    app = FastAPI(title="LogPulse API", version="1.0", lifespan=lifespan,
                  description="Send logs over HTTP; four agents analyse them; read anomalies, incidents, "
                              "predictions and Advisor answers back.")
    app.state.spool = spool

    def require_token(x_api_key: str | None = Header(None)) -> None:
        token = os.environ.get("LOGPULSE_API_TOKEN")
        if token and not (x_api_key and secrets.compare_digest(x_api_key, token)):
            raise HTTPException(401, "missing or wrong X-API-Key")

    def q(sql: str, params: list | None = None):
        return store.read_df(sql, params, db)

    # ------------------------------------------------------------------ ingest
    @app.post("/api/logs", status_code=202, dependencies=[Depends(require_token)])
    def post_logs(batch: LogBatch) -> dict:
        if not batch.lines and not batch.events:
            raise HTTPException(422, "send 'lines' (raw log lines) or 'events' (JSON objects)")
        try:
            out = spool.append(batch.source, batch.lines) if batch.lines else None
            if batch.events:
                out = spool.append_events(batch.source, batch.events)
        except SourceError as e:
            raise HTTPException(400, str(e))
        return out

    @app.post("/api/logs/{source}", status_code=202, dependencies=[Depends(require_token)])
    async def post_raw(source: str, request: Request) -> dict:
        body = (await request.body()).decode("utf-8", errors="replace")
        try:
            return spool.append(source, [body])
        except SourceError as e:
            raise HTTPException(400, str(e))

    @app.post("/api/analyze", dependencies=[Depends(require_token)])
    def analyze() -> dict:
        res = spool.analyze()
        return {"analyzed": res is not None, "run": res, "status": spool.status()}

    # ------------------------------------------------------------------ read
    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse("/docs")

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/api/status")
    def status() -> dict:
        return jsonable(spool.status())

    @app.get("/api/run")
    def run() -> dict:
        r = tools.latest_run(q)
        if r and isinstance(r.get("formats"), str):
            r["formats"] = json.loads(r["formats"] or "{}")
        return jsonable(r or {})

    @app.get("/api/profile")
    def profile() -> dict:
        p = artifacts_dir() / "findings.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    @app.get("/api/windows")
    def windows(service: str | None = None, limit: int = 5000) -> list:
        sql = "SELECT * EXCLUDE (template_counts) FROM windows" + (" WHERE service = ?" if service else "")
        df = store.try_read_df(sql + f" ORDER BY service, window_start LIMIT {int(limit)}", [service] if service else [], db)
        return jsonable(tools._rows("windows", df))

    @app.get("/api/templates")
    def templates(limit: int = 15) -> list:
        return jsonable(tools._rows("templates", store.try_read_df(
            f"SELECT * FROM templates ORDER BY n DESC, template_id LIMIT {int(limit)}", None, db)))

    @app.get("/api/anomalies")
    def anomalies(limit: int = 50, service: str | None = None, include_normal: bool = False) -> list:
        return jsonable(tools.top_anomalies(q, service, limit, include_normal))

    @app.get("/api/anomalies/{anomaly_id}")
    def anomaly(anomaly_id: str) -> dict:
        a = tools.get_anomaly(q, anomaly_id)
        if not a:
            raise HTTPException(404, f"no {anomaly_id} in the latest run")
        return jsonable({**a, "evidence": tools.get_log_lines(q, a.get("evidence_line_nos") or [], limit=10)})

    @app.get("/api/incidents")
    def incidents(limit: int = 20) -> list:
        return jsonable(tools.incidents(q, limit))

    @app.get("/api/incidents/{incident_id}")
    def incident(incident_id: str) -> dict:
        i = tools.get_incident(q, incident_id)
        if not i:
            raise HTTPException(404, f"no {incident_id} in the latest run")
        return jsonable(i)

    @app.get("/api/predictions")
    def predictions(limit: int = 20) -> list:
        return jsonable(tools.predictions(q, limit))

    @app.get("/api/trace")
    def get_trace() -> list:
        return jsonable(trace.read_trace())

    @app.post("/api/ask", dependencies=[Depends(require_token)])
    def ask(body: Question) -> dict:
        from .agents.advisor_agent import answer

        return jsonable(answer(body.question, db=db))

    return app
