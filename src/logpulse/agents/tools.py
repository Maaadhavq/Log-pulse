"""Read-only tools for the Advisor (and the dashboard). Every tool takes q(sql, params) -> DataFrame.

Inside a run q runs on the run's connection; afterwards it is store.read_df on the published database.
Tools never raise on missing tables: they return empty results.
"""
from __future__ import annotations

import json
import re
from typing import Callable

import pandas as pd

from .. import recommend, schema

Query = Callable[..., pd.DataFrame]
READONLY_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|copy|pragma|install|load|export|import|call|set|"
    r"vacuum|checkpoint|replace|truncate|grant|revoke)\b", re.I)


def _safe(q: Query, sql: str, params: list | None = None) -> pd.DataFrame:
    try:
        return q(sql, params or [])
    except Exception:
        return pd.DataFrame()


def _row(table: str, row: pd.Series) -> dict:
    out = {}
    for k, v in row.items():
        if k in schema.JSON_COLUMNS.get(table, set()) and isinstance(v, str):
            try:
                v = json.loads(v)
            except ValueError:
                pass
        elif isinstance(v, pd.Timestamp):
            v = str(v)
        elif hasattr(v, "item"):
            v = v.item()
        if isinstance(v, float) and v != v:  # NaN -> None
            v = None
        out[k] = v
    return out


def _rows(table: str, df: pd.DataFrame) -> list[dict]:
    return [_row(table, r) for _, r in df.iterrows()]


def services(q: Query) -> list[str]:
    df = _safe(q, "SELECT DISTINCT service FROM events WHERE service IS NOT NULL ORDER BY 1")
    return df["service"].tolist() if not df.empty else []


def latest_run(q: Query) -> dict | None:
    df = _safe(q, "SELECT * FROM runs ORDER BY started_at DESC LIMIT 1")
    return _row("runs", df.iloc[0]) if not df.empty else None


def time_range(q: Query) -> tuple[str | None, str | None]:
    df = _safe(q, "SELECT min(ts) AS t0, max(ts) AS t1 FROM events")
    if df.empty or pd.isna(df.iloc[0]["t0"]):
        return None, None
    return str(df.iloc[0]["t0"]), str(df.iloc[0]["t1"])


def top_anomalies(q: Query, service: str | None = None, limit: int = 5, include_normal: bool = False) -> list[dict]:
    where, params = [], []
    if service:
        where.append("service = ?")
        params.append(service)
    if not include_normal:
        where.append("NOT coalesce(is_normal_spike, false)")
    sql = "SELECT * FROM anomalies" + (" WHERE " + " AND ".join(where) if where else "")
    sql += f" ORDER BY score DESC LIMIT {int(limit)}"
    return _rows("anomalies", _safe(q, sql, params))


def earliest_anomalies(q: Query, service: str | None = None, limit: int = 3) -> list[dict]:
    sql = "SELECT * FROM anomalies WHERE NOT coalesce(is_normal_spike, false)"
    params = []
    if service:
        sql += " AND service = ?"
        params.append(service)
    sql += f" ORDER BY window_start LIMIT {int(limit)}"
    return _rows("anomalies", _safe(q, sql, params))


def get_anomaly(q: Query, anomaly_id: str) -> dict | None:
    df = _safe(q, "SELECT * FROM anomalies WHERE anomaly_id = ?", [anomaly_id])
    return _row("anomalies", df.iloc[0]) if not df.empty else None


def get_incident(q: Query, incident_id: str) -> dict | None:
    df = _safe(q, "SELECT * FROM incidents WHERE incident_id = ?", [incident_id])
    return _row("incidents", df.iloc[0]) if not df.empty else None


def incidents(q: Query, limit: int = 5) -> list[dict]:
    return _rows("incidents", _safe(q, f"SELECT * FROM incidents ORDER BY confidence DESC LIMIT {int(limit)}"))


def get_prediction(q: Query, service: str | None = None, prediction_id: str | None = None) -> dict | None:
    if prediction_id:
        df = _safe(q, "SELECT * FROM predictions WHERE prediction_id = ?", [prediction_id])
    else:
        df = _safe(q, "SELECT * FROM predictions WHERE service = ? ORDER BY risk_score DESC LIMIT 1", [service])
    return _row("predictions", df.iloc[0]) if not df.empty else None


def predictions(q: Query, limit: int = 5) -> list[dict]:
    return _rows("predictions", _safe(q, f"SELECT * FROM predictions ORDER BY risk_score DESC LIMIT {int(limit)}"))


def get_log_lines(q: Query, refs: list[dict], limit: int = 10) -> list[dict]:
    """refs: [{"file": source_file, "line": line_no}, ...] -> [{"file", "line", "text"}]."""
    refs = [r for r in refs if r.get("file") is not None and r.get("line") is not None][:limit]
    if not refs:
        return []
    cond = " OR ".join("(source_file = ? AND line_no = ?)" for _ in refs)
    params: list = []
    for r in refs:
        params += [r["file"], int(r["line"])]
    df = _safe(q, f"SELECT source_file, line_no, message FROM events WHERE {cond} ORDER BY source_file, line_no",
               params)
    return [{"file": r.source_file, "line": int(r.line_no), "text": r.message} for r in df.itertuples()]


def playbook_actions(signals: list[str], text: str = "") -> list[dict]:
    return recommend.actions_for(signals, text)


def sql_readonly(q: Query, sql: str, limit: int = 200) -> list[dict]:
    """SELECT/WITH queries only, one statement, with a row limit."""
    s = sql.strip().rstrip(";")
    if ";" in s or not re.match(r"(?is)^\s*(select|with)\b", s) or READONLY_FORBIDDEN.search(s):
        raise ValueError("only a single read-only SELECT query is allowed")
    df = q(f"SELECT * FROM ({s}) AS sub LIMIT {int(limit)}", [])
    return _rows("", df)
