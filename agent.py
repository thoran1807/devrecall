"""The reasoning layer: turns an error + recalled team memory into a concrete fix."""
import json
import os
import time

from dotenv import load_dotenv
from groq import Groq, RateLimitError

load_dotenv()

_groq = Groq(api_key=os.getenv("GROQ_API_KEY"), timeout=25, max_retries=0)
# primary model, then fallbacks with their own rate-limit buckets
MODELS = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"]
MAX_FACTS = 40

SCHEMA = """Return ONLY a JSON object with these keys:
{
  "summary": "one-line diagnosis",
  "likely_cause": "1-2 sentences",
  "fix_steps": ["concrete step", "..."],
  "commands": ["shell/code snippet to run", "..."],
  "avoid": [{"what": "fix that is known to fail", "why": "what happened last time", "ref": "BUG-xxxx"}],
  "ask": {"name": "teammate who fixed this before", "why": "short reason", "ref": "BUG-xxxx"} or null,
  "pattern": "recurring pattern sentence, e.g. 'Third missing-dependency crash since September'" or null,
  "prevention": "one guardrail so this never happens again",
  "cited": ["BUG-xxxx", "..."],
  "confidence": "high" | "medium" | "low"
}"""

SYSTEM_MEMORY = f"""You are DevRecall, the on-call debugging teammate of the Kirana Cloud engineering team.
You are given TEAM MEMORY: facts recalled from the team's past incidents (bug ID, date, engineer, service).
Rules:
- Ground your answer in TEAM MEMORY when it is relevant. Cite the bug IDs you used in "cited".
- If memory says a fix FAILED, NEVER recommend it. Put it in "avoid" with the reason and bug ID.
- Fixes listed under ALREADY TRIED (FAILED) must never be suggested again; propose the next best fix.
- If an engineer fixed something similar, put them in "ask" (never the current user). Refer to people by name, never with gendered pronouns.
- If the same family of bug happened before, describe it in "pattern": say this is occurrence number N (past matches + this one) and list the past bug IDs with months.
- Only cite bug IDs that appear in TEAM MEMORY. If memory is irrelevant, say so and answer generically.
- Be concrete: exact config keys, commands, file names. No filler.
- "commands" must be correct and safe to copy-paste. Show config or code as a literal snippet; never use sed to edit files.
{SCHEMA}"""

SYSTEM_PLAIN = f"""You are a generic AI debugging assistant with no knowledge of this team or its history.
Diagnose the error from general knowledge only. Leave "avoid", "cited" empty, "ask" and "pattern" null.
{SCHEMA}"""


def _chat(system, user):
    last = None
    for model in MODELS:
        for _ in range(2):
            try:
                kwargs = dict(
                    model=model,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                    temperature=0.2,
                    max_completion_tokens=2000,
                    response_format={"type": "json_object"},
                )
                if model.startswith("openai/"):
                    kwargs["reasoning_effort"] = "low"
                r = _groq.chat.completions.create(**kwargs)
                data = json.loads(r.choices[0].message.content)
                data["_model"] = model
                return data
            except RateLimitError as e:  # this model's quota is spent: go straight to the next one
                last = e
                print(f"[llm] {model} rate-limited, falling back", flush=True)
                break
            except Exception as e:  # bad JSON or a transient error: retry once, then fall back
                last = e
                print(f"[llm] {model} failed: {str(e)[:200]}", flush=True)
    raise RuntimeError(f"All models are busy right now. Please retry in a few seconds. ({str(last)[:160]})")


def _incident(req):
    parts = [f"Engineer: {req['developer']}", f"Service: {req.get('service') or 'unknown'}"]
    if req.get("environment"):
        parts.append(f"Environment: {req['environment']}")
    parts.append(f"Error / symptoms:\n{req['error']}")
    if req.get("failed_fixes"):
        parts.append("ALREADY TRIED (FAILED):\n" + "\n".join(f"- {f}" for f in req["failed_fixes"]))
    return "\n".join(parts)


def _format_memory(facts):
    if not facts:
        return "TEAM MEMORY: (nothing relevant recalled)"
    rows = []
    for f in facts[:MAX_FACTS]:  # recall results are ranked; keep the prompt inside free-tier token limits
        tag =" | ".join(x for x in [f.get("bug_id"), f.get("date"), f.get("developer"), f.get("service")] if x)
        rows.append(f"- [{tag}] {f['text']}")
    return "TEAM MEMORY:\n" + "\n".join(rows)


def diagnose(req, facts=None, use_memory=True):
    t = time.perf_counter()
    if use_memory:
        out = _chat(SYSTEM_MEMORY, _format_memory(facts) + "\n\nNEW INCIDENT:\n" + _incident(req))
        known = {f.get("bug_id") for f in facts or []}
        out["cited"] = [c for c in out.get("cited") or [] if c in known]  # no hallucinated IDs
    else:
        out = _chat(SYSTEM_PLAIN, _incident(req))
        out.update(avoid=[], cited=[], ask=None, pattern=None)
    out["_ms"] = round((time.perf_counter() - t) * 1000)
    return out
