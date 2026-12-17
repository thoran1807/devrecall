# 🧠 DevRecall: a debugging agent that remembers every bug your team has fixed

> Every engineering team fixes the same bug three times. The second time, someone wastes an afternoon. The third time, someone tries the fix that *already failed* last month.
>
> **DevRecall stops that.** It remembers every past incident: the error, who fixed it, which fixes **worked** and which **failed**, and why. When something breaks, it answers from your team's history, not from generic internet advice. And every ✅ or ❌ you give it makes the next answer better.

Built on **[Hindsight](https://github.com/vectorize-io/hindsight)** agent memory (retain → recall → reflect), with Groq-hosted LLMs for reasoning.

---

## What it does

| | Generic LLM | **DevRecall** |
|---|---|---|
| "No module named 'boto3'" in Docker | "Add it to requirements.txt" | "This is the **4th** missing-dependency crash since September (BUG-0101, 0107, 0129). **Don't** `pip install` inside the container; that failed in BUG-0101. Ask **Priya**, she fixed the last three." |
| "Evening refunds missing from the daily report" | "Check your time-window logic" | "Same **IST/UTC day-boundary** family as BUG-0104, 0120 and 0132. Use a half-open IST range converted to UTC. **Avoid** `BETWEEN` on date literals (BUG-0132). Ask **Sneha**." |
| You click ❌ "didn't work" | Suggests the same thing again | Stores the failure as team memory, **never suggests it again**, and re-diagnoses |

### Features
- **Side-by-side "amnesia vs. memory"**: the same incident answered by a memoryless LLM and by DevRecall, so the value of memory is obvious within seconds.
- **🧠 Recalled memories panel**: every answer shows exactly which past incidents (ID, date, engineer, service) it used. Click a citation to jump to the memory.
- **Known traps**: fixes that failed before are surfaced as "don't do this", with the bug that proves it.
- **Who knows this**: routes you to the teammate who fixed the same family of bug before.
- **Learning loop**: ✅/❌ feedback is retained into Hindsight instantly. A failed fix is never recommended again, by anyone on the team.
- **Recurring pattern detection**: "4th occurrence since September".
- **Team insights (Hindsight `reflect`)**: "Which fixes are traps we keep falling into?", "Who should I ask about Postgres?", "Which 3 guardrails would have prevented the most incidents?"
- **`devrecall run`**: wrap any command. If it crashes, DevRecall diagnoses it from team memory right in your terminal and asks whether the fix worked.
- **Memory over MCP for coding agents**: the same memory bank is available to Claude Code, Codex and other agents (including in Band rooms) through Hindsight's MCP server.

---

## How Hindsight memory is used

DevRecall makes memory the product, not a feature. All three Hindsight operations do real work:

```mermaid
flowchart LR
    U[Engineer<br/>web UI or terminal] -->|error + service + env| API[FastAPI]
    API -->|recall: semantic + keyword + graph + temporal| H[(Hindsight<br/>memory bank)]
    H -->|past incidents, failed fixes, who fixed what| API
    API -->|incident + recalled memory| LLM[Groq LLM<br/>gpt-oss-120b]
    LLM -->|fix, traps, pattern, who to ask, citations| U
    U -->|✅ worked / ❌ failed| API
    API -->|retain outcome with timestamp| H
    I[Team insights] -->|reflect| H
    A[Coding agents in Band rooms<br/>Claude Code, Codex] -->|MCP| H
```

| Hindsight op | Where | What it does |
|---|---|---|
| `create_bank` | [`memory.py`](memory.py) `ensure_bank()` | One bank per team, with a **mission** telling Hindsight what matters: errors, who fixed them, what WORKED vs FAILED, root causes, recurring patterns. |
| `retain_batch` | [`memory.py`](memory.py) `retain_bugs()` | Loads incident history. Each bug is retained with its **real date as `timestamp`** (so "3 months ago" means something), plus `metadata` (bug ID, engineer, service) and `tags`. |
| `recall` | [`memory.py`](memory.py) `recall()` | Each new error is recalled against the bank. Hindsight fuses semantic, BM25, entity-graph and temporal search, so `boto3` in Docker finds the `pandas`, `httpx` and `jinja2` incidents even though no keyword overlaps. |
| `retain` | [`memory.py`](memory.py) `retain_outcome()` | **The learning loop.** Every ✅/❌ becomes a dated memory: *"fix X for error Y FAILED (note)"*. The next recall surfaces it as a trap. |
| `reflect` | [`memory.py`](memory.py) `reflect()` | Team-level reasoning over all incidents: recurring traps, expertise routing, guardrails to build. |
| observations | automatic | Hindsight consolidates facts into learned patterns, shown as 🧩 in the UI. |

The LLM prompt ([`agent.py`](agent.py)) makes the model **ground answers in recalled memory, cite bug IDs, and never recommend a fix that memory says failed**. Cited IDs are validated against what was actually recalled, so it can't invent history.

---

## Run it

```bash
git clone https://github.com/thoran1807/devrecall && cd devrecall
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # add your Groq + Hindsight Cloud keys
python seed.py --reset      # loads 37 past incidents into Hindsight (~30s)
uvicorn app:app --port 8000 # open http://localhost:8000
```

**Terminal crash-catcher:**
```bash
python cli.py run --service payments-api -- python examples/daily_payouts_export.py
```

**Give coding agents the same memory (Claude Code / Codex, including in Band rooms):**
```bash
claude mcp add --transport http devrecall https://api.hindsight.ai/mcp/devrecall-kirana/ \
  --header "Authorization: Bearer $HINDSIGHT_API_KEY"
```

## The data
[`data/bugs.json`](data/bugs.json) holds 37 incidents from a fictional Hyderabad fintech team ("Kirana Cloud"). There are 6 engineers and 7 services (payments API, settlement cron, notification worker, Next.js dashboard, ML ranker, and more) spanning Sep–Dec 2026. Each one has realistic stack traces, **failed attempts** with reasons, the working fix and the root cause. Recurring families (missing dependencies, IST/UTC boundaries, Postgres connection exhaustion, config drift between environments, CORS) are what let memory shine.

## Project layout
```
app.py        FastAPI routes: /api/ask, /api/feedback, /api/insights, /api/meta
memory.py     All Hindsight calls: bank setup, retain, recall, reflect
agent.py      Groq prompts and JSON output, with fallback model and retry
cli.py        devrecall run: crash-catcher for any command
seed.py       loads data/bugs.json into Hindsight
static/       single-page UI (no build step)
```

## Stack
[Hindsight](https://hindsight.vectorize.io/) (agent memory, Cloud) · Groq (`openai/gpt-oss-120b`, falling back to `openai/gpt-oss-20b` and `qwen/qwen3.8-27b` on rate limits) · FastAPI · vanilla JS · Band Desktop for running coding agents in shared rooms.

Learn more about [agent memory](https://vectorize.io/what-is-agent-memory).
