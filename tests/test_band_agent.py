import asyncio

import pytest

pytest.importorskip("band")
import band_agent  # noqa: E402

ANSWER = {"incident_id": "LIVE-0001", "memory": [{}, {}],
          "with": {"summary": "boto3 missing", "pattern": "4th time", "fix_steps": ["pin boto3", "rebuild"],
                   "commands": ["docker compose build"], "cited": ["BUG-0101"],
                   "avoid": [{"what": "pip install in container", "why": "lost on restart", "ref": "BUG-0101"}],
                   "ask": {"name": "Priya Sharma", "why": "fixed the last three"}}}


@pytest.fixture
def calls(monkeypatch):
    log = []

    def fake_post(path, body):
        log.append((path, body))
        return ANSWER if path == "/api/ask" else {"answer": "ok", "reflect_ms": 900, "retain_ms": 5}
    monkeypatch.setattr(band_agent, "post", fake_post)
    return log


def say(bot, text, room="r1"):
    return asyncio.run(bot.reply(text, "Uday", room))


def test_diagnose_strips_mention_and_renders(calls):
    out = say(band_agent.DevRecallAdapter(), "@devrecall No module named 'boto3'")
    assert calls[0][0] == "/api/ask" and calls[0][1]["error"] == "No module named 'boto3'"
    assert "Don't:" in out and "Ask Priya Sharma" in out and "BUG-0101" in out


def test_failed_feedback_retains_then_rediagnoses_without_that_fix(calls):
    bot = band_agent.DevRecallAdapter()
    say(bot, "@devrecall No module named 'boto3'")
    out = say(bot, "@thoranbilu1807/devrecall didn't work: still crashing")  # real Band handle format
    fb = calls[1][1]
    assert calls[1][0] == "/api/feedback" and fb["worked"] is False and fb["note"] == "still crashing"
    assert calls[2][1]["failed_fixes"] == ["pin boto3 then rebuild"]
    assert "known trap" in out


def test_worked_feedback_and_rooms_are_separate(calls):
    bot = band_agent.DevRecallAdapter()
    say(bot, "@devrecall No module named 'boto3'", room="a")
    assert "Saved as" not in say(bot, "worked", room="b")  # no diagnosis in room b yet
    assert "Saved as **LIVE-0001**" in say(bot, "worked", room="a")


def test_error_text_starting_with_no_is_not_feedback(calls):
    bot = band_agent.DevRecallAdapter()
    say(bot, "No module named 'x'")
    say(bot, "No module named 'y'")
    assert [p for p, _ in calls] == ["/api/ask", "/api/ask"]


def test_insights_and_help(calls):
    bot = band_agent.DevRecallAdapter()
    assert "Team insights" in say(bot, "@devrecall insights who knows postgres?")
    assert calls[0] == ("/api/insights", {"question": "who knows postgres?"})
    assert "DevRecall" in say(bot, "@devrecall")


def test_upstream_failure_is_reported_not_raised(monkeypatch):
    def boom(*_):
        raise OSError("server down")
    monkeypatch.setattr(band_agent, "post", boom)
    assert "server down" in say(band_agent.DevRecallAdapter(), "some error")
