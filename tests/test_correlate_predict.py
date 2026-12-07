"""Milestone 3: Correlation and Prediction agents fill incidents and predictions with explanations."""
import json
from pathlib import Path

from logpulse import recommend, store
from logpulse.agents.advisor_agent import answer
from logpulse.agents.graph import run_pipeline

ROOT = Path(__file__).resolve().parents[1]


def test_playbook_follows_signal_order():
    acts = recommend.actions_for(["max_latency_ms", "ram_pct"])
    assert acts[0]["pattern"] == "latency_increase"


def test_incidents_and_predictions_on_bgl():
    res = run_pipeline(ROOT / "data" / "sample" / "BGL_2k.log")
    assert res["status"] == "ok", res["errors"]
    incs = store.read_df("SELECT * FROM incidents")
    assert len(incs) >= 1
    for r in incs.itertuples():
        assert r.root_cause_candidate in json.loads(r.services)
        assert 0.5 <= r.confidence <= 0.95 and r.narrative
    preds = store.read_df("SELECT * FROM predictions")
    services = set(store.read_df("SELECT DISTINCT service FROM windows")["service"])
    assert services <= set(preds["service"])  # every service gets a health rating
    assert set(preds["risk"]) <= {"H", "M", "L"}
    assert all(json.loads(a) for a in preds["actions"])
    assert answer("What is the root cause?")["intent"] == "root_cause"
