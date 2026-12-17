"""Offline tests: Hindsight and the LLM are stubbed, so these run without keys or network."""
import os

os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("HINDSIGHT_API_KEY", "test")

import pytest
from fastapi.testclient import TestClient

import agent
import app as app_module
import memory

FACTS = [{"text": "pip install inside the container FAILED", "bug_id": "BUG-0101", "developer": "Priya Sharma",
          "service": "payments-api", "kind": "bug", "date": "2026-09-16", "type": "world"}]


def fake_chat(system, user):
    return {"summary": "Missing dependency", "likely_cause": "not in requirements.txt",
            "fix_steps": ["add it", "rebuild"], "commands": [], "confidence": "high",
            "avoid": [{"what": "pip install in container", "why": "lost on restart", "ref": "BUG-0101"}],
            "ask": {"name": "Priya Sharma", "why": "fixed it", "ref": "BUG-0101"},
            "pattern": "Second time", "prevention": "CI import check",
            "cited": ["BUG-0101", "BUG-9999"], "_model": "stub"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "STATE", tmp_path / "state.json")
    monkeypatch.setattr(memory, "recall", lambda q: (FACTS, 5))
    monkeypatch.setattr(memory, "memory_count", lambda: 42)
    monkeypatch.setattr(agent, "_chat", fake_chat)
    return TestClient(app_module.app)


def test_bug_text_keeps_failed_and_working_fixes():
    bug = {"id": "BUG-1", "date": "2026-01-01", "developer": "A", "service": "s", "environment": "e", "error": "boom",
           "attempts": [{"fix": "x", "worked": False, "note": "n"}, {"fix": "y", "worked": True}], "root_cause": "r"}
    text = memory.bug_to_text(bug)
    assert "Attempted fix that FAILED: x" in text and "Fix that WORKED: y" in text


def test_ask_compares_and_drops_invented_citations(client):
    r = client.post("/api/ask", json={"error": "No module named boto3", "developer": "Arjun Mehta"})
    assert r.status_code == 200
    body = r.json()
    assert body["with"]["cited"] == ["BUG-0101"]          # BUG-9999 was never recalled
    assert body["without"]["cited"] == [] and body["without"]["ask"] is None
    assert body["memory"][0]["bug_id"] == "BUG-0101"
    assert body["incident_id"] == "LIVE-0001"


def test_ask_without_compare_skips_baseline(client):
    r = client.post("/api/ask", json={"error": "boom boom", "developer": "A", "compare": False})
    assert r.json()["without"] is None


def test_failed_fixes_reach_the_prompt(client, monkeypatch):
    seen = {}
    monkeypatch.setattr(agent, "_chat", lambda s, u: seen.setdefault("u", u) and fake_chat(s, u))
    client.post("/api/ask", json={"error": "boom boom", "developer": "A", "compare": False, "failed_fixes": ["rebuild image"]})
    assert "ALREADY TRIED (FAILED)" in seen["u"] and "rebuild image" in seen["u"]


def test_feedback_is_retained_and_logged(client, monkeypatch):
    calls = []
    monkeypatch.setattr(memory, "retain_outcome", lambda *a: calls.append(a) or 7)
    r = client.post("/api/feedback", json={"incident_id": "LIVE-0001", "developer": "A", "service": "payments-api",
                                           "error": "boom", "fix": "rebuild", "worked": False, "note": "still broken"})
    assert r.status_code == 200 and calls[0][5] is False
    meta = client.get("/api/meta").json()
    assert meta["live"][0]["incident_id"] == "LIVE-0001"
    assert client.post("/api/ask", json={"error": "boom boom", "developer": "A"}).json()["incident_id"] == "LIVE-0002"


def test_input_validation(client):
    assert client.post("/api/ask", json={"error": "", "developer": "A"}).status_code == 422
    assert client.post("/api/ask", json={"error": "x" * 9000, "developer": "A"}).status_code == 422
    assert client.post("/api/insights", json={"question": "?"}).status_code == 422


def test_upstream_failures_become_clean_502s(client, monkeypatch):
    def down(*a, **k):
        raise RuntimeError("service down")
    monkeypatch.setattr(memory, "recall", down)
    r = client.post("/api/ask", json={"error": "boom boom", "developer": "A"})
    assert r.status_code == 502 and "recall failed" in r.json()["detail"]
    monkeypatch.setattr(memory, "reflect", down)
    assert client.post("/api/insights", json={"question": "what breaks?"}).status_code == 502


def test_meta_lists_team_and_patterns(client):
    meta = client.get("/api/meta").json()
    assert meta["incidents"] == 37 and len(meta["developers"]) == 6 and meta["memory_units"] == 42
    assert meta["top_patterns"][0][1] >= meta["top_patterns"][-1][1]
