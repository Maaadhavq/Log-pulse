"""Readiness pass (8 Dec): overcommitted % metrics, incident next steps, and the ML metric forecaster's safeguards."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from logpulse import forecast, store
from logpulse.agents.graph import run_pipeline
from logpulse.predict import _alarm_levels

ROOT = Path(__file__).resolve().parents[1]
CFG = {"detectors": {"z_threshold": 3.5}, "forecast": {}}


def _windows(values, metric="p95_latency_ms", start="2024-01-01"):
    t = pd.date_range(start, periods=len(values), freq="10min")
    return pd.DataFrame({"service": "svc", "window_start": t, "n_logs": 50, metric: values,
                         "in_baseline": [i < len(values) // 3 for i in range(len(values))]})


def test_overcommitted_percent_has_no_alarm_level():
    w = _windows([120.0 + (i % 3) for i in range(30)], metric="disk_pct")
    for col in ("error_rate", "p95_latency_ms", "ram_pct", "vcpu_pct"):
        w[col] = np.nan
    assert ("svc", "disk_pct") not in _alarm_levels(w, CFG)  # normal ~121 %: allocation, nothing to count down to
    w["disk_pct"] = [50.0 + (i % 3) for i in range(30)]
    assert ("svc", "disk_pct") in _alarm_levels(w, CFG)


def _cycle(n=160, seed=0):
    rng = np.random.default_rng(seed)
    return 20 + 10 * np.sin(2 * np.pi * np.arange(n) / 8) + rng.normal(0, 0.3, n)


def test_forecaster_beats_last_value_on_a_cycle_and_finds_the_crossing():
    w = _windows(_cycle())
    fc = forecast.Forecaster(w, 600, CFG)
    bt = fc.backtest("svc", "p95_latency_ms")
    assert bt["passed"] and bt["improvement_pct"] >= 5
    out = fc.forecast("svc", "p95_latency_ms", w["window_start"].iloc[-1], alarm=28.0)
    assert out["used"] and out["crosses"] and out["eta_minutes_low"] is not None and out["eta_minutes_low"] <= 120


def test_forecaster_abstains_without_history_and_never_trains_on_the_future():
    w = _windows(_cycle())
    fc = forecast.Forecaster(w, 600, CFG)
    early = fc.forecast("svc", "p95_latency_ms", w["window_start"].iloc[20], alarm=28.0)
    assert early["status"] == "abstain" and not early["used"] and "history" in early["reason"]
    mid = fc.forecast("svc", "p95_latency_ms", w["window_start"].iloc[99], alarm=28.0)
    assert mid["trained_windows"] == 100 - 6  # windows 0..99 only, minus the 6 lags
    flat = forecast.Forecaster(_windows([5.0] * 80), 600, CFG).forecast("svc", "p95_latency_ms",
                                                                       pd.Timestamp("2030-01-01"), alarm=9.0)
    assert flat["status"] == "abstain"


def test_forecaster_is_deterministic():
    w = _windows(_cycle(seed=3))
    a = forecast.Forecaster(w, 600, CFG).forecast("svc", "p95_latency_ms", w["window_start"].iloc[-1], 28.0)
    b = forecast.Forecaster(w, 600, CFG).forecast("svc", "p95_latency_ms", w["window_start"].iloc[-1], 28.0)
    assert a["path"] == b["path"] and a["backtest"] == b["backtest"]


def test_every_incident_has_next_steps_and_predictions_carry_the_forecast():
    assert run_pipeline(ROOT / "data" / "sample" / "OpenStack_2k.log")["status"] == "ok"
    for r in store.read_df("SELECT context FROM incidents").itertuples():
        ns = json.loads(r.context)["next_steps"]
        assert ns["fix"] and ns["fix"][0]["action"] and ns["verify"] and ns["target"]
    for r in store.read_df("SELECT drivers FROM predictions").itertuples():
        assert "ml_forecast" in json.loads(r.drivers)
