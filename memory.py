"""Hindsight memory layer: everything DevRecall knows lives here."""
import os
import time
from datetime import datetime, timezone

from dotenv import load_dotenv
from hindsight_client import Hindsight

load_dotenv()

BANK = os.getenv("DEVRECALL_BANK", "devrecall-kirana")

_client = Hindsight(
    base_url=os.getenv("HINDSIGHT_BASE_URL", "https://api.hindsight.ai"),
    api_key=os.getenv("HINDSIGHT_API_KEY"),
    timeout=120,
)

MISSION = (
    "You are the long-term debugging memory of the Kirana Cloud engineering team. "
    "Remember every production bug: the exact error, the service and environment, who fixed it, "
    "which fixes WORKED and which FAILED and why, the root cause, and recurring patterns across incidents."
)


def ensure_bank():
    _client.create_bank(
        bank_id=BANK,
        name="Kirana Cloud debugging memory",
        mission=MISSION,
        disposition={"skepticism": 4, "literalism": 4, "empathy": 2},
        reflect_mission=(
            "Answer like a staff engineer reviewing the team's incident history: name concrete bug IDs, "
            "people, dates and recurring patterns. Refer to people by name, never by gendered pronouns. Be specific and brief."
        ),
    )


def reset_bank():
    try:
        _client.delete_bank(BANK)
    except Exception:
        pass
    ensure_bank()


def bug_to_text(b):
    lines = [f"[{b['id']}] On {b['date']}, {b['developer']} debugged {b['service']} ({b['environment']})."]
    lines.append(f"Error: {b['error']}")
    for a in b["attempts"]:
        verdict = "Fix that WORKED" if a["worked"] else "Attempted fix that FAILED"
        lines.append(f"{verdict}: {a['fix']}. ({a.get('note', '')})")
    lines.append(f"Root cause: {b['root_cause']}.")
    return "\n".join(lines)


def _item(b):
    return {
        "content": bug_to_text(b),
        "timestamp": f"{b['date']}T10:00:00Z",
        "context": f"resolved production bug report {b['id']}",
        "metadata": {"bug_id": b["id"], "developer": b["developer"], "service": b["service"], "kind": "bug"},
        "tags": [b["service"], *b.get("tags", [])],
    }


def retain_bugs(bugs, chunk=8):
    for i in range(0, len(bugs), chunk):
        _client.retain_batch(bank_id=BANK, items=[_item(b) for b in bugs[i:i + chunk]])


def retain_outcome(incident_id, developer, service, error, fix, worked, note=""):
    """The learning loop: store whether a suggested fix actually worked."""
    today = datetime.now(timezone.utc)
    verdict = "WORKED" if worked else "FAILED"
    content = (
        f"[{incident_id}] On {today:%Y-%m-%d}, {developer} hit this error in {service}: {error}\n"
        f"{'Fix that WORKED' if worked else 'Attempted fix that FAILED'}: {fix}."
        + (f" ({note})" if note else "")
    )
    t = time.perf_counter()
    _client.retain(
        bank_id=BANK,
        content=content,
        timestamp=today,
        context=f"live debugging outcome {incident_id}: suggested fix {verdict}",
        metadata={"bug_id": incident_id, "developer": developer, "service": service, "kind": "feedback"},
        tags=[service, "feedback"],
    )
    return round((time.perf_counter() - t) * 1000)


def recall(query):
    t = time.perf_counter()
    res = _client.recall(bank_id=BANK, query=query, budget="mid", max_tokens=3000)
    ms = round((time.perf_counter() - t) * 1000)
    facts = []
    for r in res.results:
        md = r.metadata or {}
        when = r.occurred_start or r.mentioned_at
        facts.append({
            "text": r.text.split(" | When:")[0],
            "bug_id": md.get("bug_id"),
            "developer": md.get("developer"),
            "service": md.get("service"),
            "kind": md.get("kind", "bug"),
            "date": str(when)[:10] if when else None,
            "type": r.type,
        })
    return facts, ms


def reflect(question):
    t = time.perf_counter()
    res = _client.reflect(bank_id=BANK, query=question, budget="mid")
    return res.text, round((time.perf_counter() - t) * 1000)


def memory_count():
    try:
        return _client.list_memories(bank_id=BANK, limit=1).total
    except Exception:
        return None
