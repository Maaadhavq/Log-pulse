"""Gemini provider: same masking, Verifier and rules fallback as Claude, tested with a stand-in HTTP response."""
import httpx
import pytest

from logpulse import llm

FACTS = {"service": "nova-compute", "anomaly_id": "A-0005", "observed_s": 51.6, "baseline_s": 20.5,
         "instance": "a445709b-6ad0-40ec-8860-bec60b6ca0c2"}
RULES = "A-0005: nova-compute slowest operation 51.6 s vs 20.5 s normal."


def _fake_post(reply: str, status: int = 200, finish: str = "STOP", seen: list | None = None):
    def post(url, json=None, headers=None, timeout=None):
        if seen is not None:
            seen.append({"url": url, "body": json, "headers": headers})
        req = httpx.Request("POST", url)
        if status != 200:
            return httpx.Response(status, json={"error": {"message": "x"}}, request=req)
        return httpx.Response(200, request=req, json={
            "candidates": [{"content": {"parts": [{"text": reply}]}, "finishReason": finish}],
            "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5}, "modelVersion": "gemini-test"})
    return post


@pytest.fixture(autouse=True)
def gemini_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("LLM_MODEL", raising=False)


def test_grounded_reply_is_approved_and_facts_are_masked(monkeypatch):
    seen = []
    monkeypatch.setattr(httpx, "post", _fake_post("nova-compute: A-0005 took 51.6 s against a normal 20.5 s.", seen=seen))
    exp = llm.explain("advisor_answer", FACTS, RULES)
    assert exp.source == "llm" and exp.verdict == "approved"
    sent = str(seen[0]["body"])
    assert "a445709b-6ad0-40ec-8860-bec60b6ca0c2" not in sent  # UUID masked before it left the machine
    assert seen[0]["headers"]["x-goog-api-key"] == "test-key" and "gemini-3-flash-preview" in seen[0]["url"]


def test_invented_number_falls_back_to_rules(monkeypatch):
    monkeypatch.setattr(httpx, "post", _fake_post("A-0005 took 97.3 s."))
    exp = llm.explain("advisor_answer", FACTS, RULES)
    assert exp.source == "rules" and exp.text == RULES and "97.3" in " ".join(exp.rejected)


@pytest.mark.parametrize("status,finish", [(429, "STOP"), (403, "STOP"), (200, "SAFETY"), (200, "MAX_TOKENS")])
def test_errors_and_blocks_fall_back_to_rules(monkeypatch, status, finish):
    monkeypatch.setattr(httpx, "post", _fake_post("anything", status=status, finish=finish))
    exp = llm.explain("advisor_answer", FACTS, RULES)
    assert exp.source == "rules" and exp.text == RULES


def test_missing_key_reported_by_selftest(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    out = llm.selftest()
    assert out["provider"] == "gemini" and out["ok"] is False and out["error"] == "no_credentials" and "aistudio" in out["hint"]
