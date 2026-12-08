"""Aarthi's RCA rules (src/logpulse/rca/) fed by LogPulse incidents through rca.bridge."""
import json
from pathlib import Path

from fastapi.testclient import TestClient

from logpulse import store
from logpulse.agents.graph import run_pipeline
from logpulse.api import create_app
from logpulse.rca import UNKNOWN_ROOT_CAUSE, log_family
from logpulse.rca.bridge import build_incident
from logpulse.rca.investigator import investigate_incident

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def _ev(lines):
    return pd.DataFrame([{"source_file": "x.log", "line_no": i + 1, "ts": pd.Timestamp("2017-05-14 21:40:00") + pd.Timedelta(seconds=i),
                          "service": "nova-compute", "level": lvl, "component": "nova.compute.manager",
                          "template_id": f"T{i}", "session_id": "vm-1", "instance_id": "vm-1", "message": msg,
                          "template": msg, "first_ts": pd.Timestamp("2017-05-14")} for i, (lvl, msg) in enumerate(lines)])


def _member(n):
    return {"anomaly_id": "A-0001", "service": "nova-compute", "session_id": "vm-1", "score": 3.0, "severity": "high",
            "scope": "session", "detectors": ["D1"], "window_start": "2017-05-14 21:40:00", "window_end": "2017-05-14 21:45:00",
            "evidence_line_nos": [{"file": "x.log", "line": i + 1} for i in range(n)]}


def test_family_from_format_and_apache_lines():
    assert log_family({"openstack": 3}, []) == "openstack" and log_family({"syslog": 1}, []) == "linux"
    assert log_family({"generic": 1}, ["[error] mod_jk child workerEnv in error state 6"] * 2) == "apache"
    assert log_family({"bgl": 1}, ["RAS KERNEL INFO generating core"]) is None


def test_slow_vm_build_is_diagnosed_with_its_evidence_line():
    ev = _ev([("INFO", "[instance: vm-1] Took 51.59 seconds to build instance."),
              ("INFO", "[instance: vm-1] Took 50.72 seconds to spawn the instance on the hypervisor.")])
    res = investigate_incident(build_incident("I-001", [_member(2)], ev, "openstack"), dataset_name="openstack")
    assert "Latency" in res.primary_root_cause and res.confidence_level in ("high", "medium")
    assert any("x.log:1" in c.supporting_log_ids for c in res.candidates)
    assert res.prevention_measures


def test_no_matching_rule_says_unknown():
    ev = _ev([("INFO", "Compute_service record updated for host")] * 3)
    res = investigate_incident(build_incident("I-001", [_member(3)], ev, "openstack"), dataset_name="openstack")
    assert res.primary_root_cause == UNKNOWN_ROOT_CAUSE and res.confidence_level == "insufficient"


def test_pipeline_stores_a_diagnosis_per_incident_and_report_downloads(tmp_path):
    res = run_pipeline(ROOT / "data" / "sample" / "OpenStack_2k.log")
    assert res["status"] == "ok"
    for r in store.read_df("SELECT context FROM incidents").itertuples():
        d = json.loads(r.context)["diagnosis"]
        assert d["primary_root_cause"] and d["confidence_level"] in ("high", "medium", "low", "insufficient")
    with TestClient(create_app(live_root=tmp_path / "live")) as c:
        r = c.get("/api/rca/report?format=md")
        assert r.status_code == 200 and "Root Cause Analysis" in r.text
