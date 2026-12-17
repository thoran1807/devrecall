"""DevRecall web app.  Run: uvicorn app:app --port 8000"""
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import agent
import memory

ROOT = Path(__file__).parent
BUGS = json.loads((ROOT / "data" / "bugs.json").read_text(encoding="utf-8"))
STATE = ROOT / ".devrecall_state.json"
DEVELOPERS = sorted({b["developer"] for b in BUGS})
SERVICES = sorted({b["service"] for b in BUGS})

app = FastAPI(title="DevRecall")
pool = ThreadPoolExecutor(4)


def load_live():
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else []


def save_live(items):
    STATE.write_text(json.dumps(items, indent=2), encoding="utf-8")


class AskReq(BaseModel):
    error: str = Field(min_length=3, max_length=8000)
    developer: str = Field(max_length=80)
    service: str = Field("", max_length=80)
    environment: str = Field("", max_length=300)
    failed_fixes: list[str] = Field(default_factory=list, max_length=10)
    compare: bool = True


class FeedbackReq(BaseModel):
    incident_id: str = Field(max_length=20)
    developer: str = Field(max_length=80)
    service: str = Field("", max_length=80)
    error: str = Field(max_length=8000)
    fix: str = Field(max_length=2000)
    worked: bool
    note: str = Field("", max_length=500)


class InsightReq(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/meta")
def meta():
    live = load_live()
    tags = Counter(t for b in BUGS for t in b.get("tags", []))
    timeline = [{"id": b["id"], "date": b["date"], "developer": b["developer"], "service": b["service"],
                 "error": b["error"], "root_cause": b["root_cause"], "tags": b.get("tags", []),
                 "failed": sum(not a["worked"] for a in b["attempts"])} for b in BUGS]
    return {
        "bank": memory.BANK, "developers": DEVELOPERS, "services": SERVICES,
        "incidents": len(BUGS) + len(live), "memory_units": memory.memory_count(),
        "failed_fixes": sum(not a["worked"] for b in BUGS for a in b["attempts"]) + sum(not x["worked"] for x in live),
        "top_patterns": tags.most_common(8), "timeline": timeline[::-1], "live": live[::-1],
    }


@app.post("/api/ask")
def ask(req: AskReq):
    r = req.model_dump()
    query = f"{req.error[:1500]}\nService: {req.service}\nEnvironment: {req.environment}"
    try:
        facts, recall_ms = memory.recall(query)
    except Exception as e:
        raise HTTPException(502, f"Hindsight recall failed: {e}")
    with_f = pool.submit(agent.diagnose, r, facts, True)
    without_f = pool.submit(agent.diagnose, r, None, False) if req.compare else None
    try:
        with_mem = with_f.result()
        without = without_f.result() if without_f else None
    except Exception as e:
        raise HTTPException(502, str(e))
    live = load_live()
    return {"incident_id": f"LIVE-{len(live) + 1:04d}", "memory": facts, "recall_ms": recall_ms,
            "with": with_mem, "without": without}


@app.post("/api/feedback")
def feedback(req: FeedbackReq):
    try:
        ms = memory.retain_outcome(req.incident_id, req.developer, req.service or "unknown",
                                   req.error[:1500], req.fix, req.worked, req.note)
    except Exception as e:
        raise HTTPException(502, f"Hindsight retain failed: {e}")
    live = load_live()
    live.append(req.model_dump())
    save_live(live)
    return {"retain_ms": ms, "memory_units": memory.memory_count()}


@app.post("/api/insights")
def insights(req: InsightReq):
    try:
        text, ms = memory.reflect(req.question)
    except Exception as e:
        raise HTTPException(502, f"Hindsight reflect failed: {e}")
    return {"answer": text, "reflect_ms": ms}
