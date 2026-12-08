"""The chatbot's routes for the dashboard's suggested questions, greetings and incident explanations."""
from pathlib import Path

from logpulse.agents.advisor_agent import answer
from logpulse.agents.graph import run_pipeline

ROOT = Path(__file__).resolve().parents[1]


def test_suggested_questions_route_and_cite():
    run_pipeline(ROOT / "data" / "sample" / "BGL_2k.log")
    r = answer("What changed before the spike?")
    assert r["intent"] == "what_changed" and r["citations"] and r["citations"][0].startswith("A-")
    assert "before" in r["answer"]
    assert answer("What's with your logs?")["intent"] == "overview"
    assert answer("What should I do now?")["intent"] == "what_to_do"
    h = answer("hello")
    assert h["intent"] == "help" and "What's wrong?" in h["answer"]
    r = answer("Explain I-001")
    assert r["intent"] == "explain_id" and r["citations"][0] == "I-001" and len(r["answer"]) > 60
    r = answer("summary abt the trends")
    assert r["intent"] == "trends" and "normal" in r["answer"]
