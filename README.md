<div align="center">

# DevRecall

### The debugger that remembers every bug your team has already fixed.

[![tests](https://github.com/thoran1807/devrecall/actions/workflows/ci.yml/badge.svg)](https://github.com/thoran1807/devrecall/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.11%2B-0b2a52?labelColor=081f3e)
![memory](https://img.shields.io/badge/memory-Hindsight-d7ff3a?labelColor=081f3e)
![llm](https://img.shields.io/badge/LLM-Groq%20gpt--oss--120b-7cc7ff?labelColor=081f3e)
![license](https://img.shields.io/badge/license-MIT-4ef0b0?labelColor=081f3e)

### ▶ Try it live: [devrecall-xcjk.onrender.com](https://devrecall-xcjk.onrender.com)
<sub>Free hosting sleeps when idle. The first load can take about 50 seconds.</sub>

<img src="docs/home.png" alt="DevRecall home: paste an incident, see three months of team memory as a timeline" width="100%">

</div>

---

Every engineering team fixes the same bug three times. The second time, someone loses an afternoon. The third time, someone confidently applies the fix that **already failed** last month, because the person who learned that lesson is on leave and the answer is buried in a Slack thread.

**DevRecall is an on-call debugging agent with long-term team memory.** It remembers every incident: the error, the service, who fixed it, **which fixes worked and which failed**, and why. When something breaks, it answers from your team's own history instead of generic internet advice. Every ✓ or ✗ you give it becomes new memory, so it gets measurably better with use, for everyone on the team.

Memory is powered by **[Hindsight](https://github.com/vectorize-io/hindsight)**, using all three of its operations: `retain`, `recall` and `reflect`.

## Memory vs. no memory, same model

<img src="docs/recall.png" alt="Side-by-side: generic answer vs DevRecall's memory-grounded answer, with recalled incidents lit up on the timeline" width="100%">

Same LLM, same incident. The left column has no memory. The middle column is DevRecall.

| Incident | Same model, no memory | DevRecall |
|---|---|---|
| `No module named 'boto3'` in Docker | "Add it to requirements.txt." | "**4th** missing-dependency crash since September (BUG-0101, 0107, 0129). **Don't** `pip install` inside the running container: that failed in BUG-0101. **Priya** fixed the last three." |
| Evening refunds missing from the daily report | "Check your time-window logic." | "Same **IST/UTC day-boundary** family as BUG-0104, 0120 and 0132. Use a half-open IST range converted to UTC. **Avoid** `BETWEEN` on date literals (BUG-0132). Ask **Sneha**." |
| You report "that didn't work" | Suggests the same thing again. | Retains the failure as team memory, **never suggests it again, to anyone**, and re-diagnoses. |

## It learns while you watch

<img src="docs/learning.png" alt="After clicking 'didn't work', the failure becomes LIVE-0001 memory and the next answer changes" width="100%">

Click **✗ Didn't work** and the outcome is retained into Hindsight immediately. A red dot drops onto the timeline at *now*, the failed attempt shows up as `LIVE-0001` at the top of recalled memory, and the next diagnosis routes around it.

## What makes it different

- **Amnesia vs. memory, side by side.** The value of memory is visible in seconds, not described in a slide.
- **Memory timeline.** Three months of incidents laid out by service. Recalled incidents light up and arc into *now*, and cited ones are ringed.
- **Known traps.** Fixes that failed before are shown crossed out, with the bug that proves it.
- **Who has fixed this.** Routes you to the teammate who solved the same family of bug.
- **Recurring patterns.** "4× missing-dependency crash since September."
- **Every claim is sourced.** Each answer cites bug IDs, and citations are validated against what Hindsight actually recalled, so the model can't invent history.
- **Team insights with `reflect`.** "Which fixes are traps we keep falling into?" "Who should I ask about Postgres?" "Which three guardrails would have prevented the most incidents?"
- **`devrecall run` in your terminal.** Wrap any command. If it crashes, team memory diagnoses it on the spot.
- **Lives in your team's Band room.** `@devrecall` answers in chat and learns from "worked" / "didn't work" replies. The same memory is exposed over MCP, so coding agents check team history before they touch code.

<img src="docs/insights.png" alt="Team insights powered by Hindsight reflect" width="100%">

## How Hindsight memory is used

```mermaid
flowchart LR
    U[Engineer<br/>web or terminal] -->|error · service · env| API[FastAPI]
    API -->|recall<br/>semantic + keyword + graph + temporal| H[(Hindsight<br/>memory bank)]
    H -->|past incidents · failed fixes · who fixed what| API
    API -->|incident + recalled memory| LLM[Groq<br/>gpt-oss-120b]
    LLM -->|fix · traps · pattern · owner · citations| U
    U -->|✓ worked / ✗ failed| API
    API -->|retain outcome, timestamped| H
    I[Team insights] -->|reflect| H
    B[Band room<br/>@devrecall] -->|ask · feedback| API
    A[Coding agents<br/>any MCP client] -->|MCP| H
```

| Hindsight operation | Where | Why it matters |
|---|---|---|
| `create_bank` with a **mission** | [`memory.py`](memory.py) `ensure_bank()` | Tells Hindsight what to extract: errors, owners, what **worked** vs. **failed**, root causes, recurring patterns. |
| `retain_batch` | [`memory.py`](memory.py) `retain_bugs()` | Loads incident history. Each incident is retained with its **real date as `timestamp`** (so "three months ago" means something), plus `metadata` (bug ID, engineer, service) and `tags`. |
| `recall` | [`memory.py`](memory.py) `recall()` | Multi-strategy retrieval. `boto3` in Docker finds the earlier `pandas`, `httpx` and `jinja2` incidents with no keyword overlap. Results keep their metadata, which powers the citations and the timeline. |
| `retain` | [`memory.py`](memory.py) `retain_outcome()` | **The learning loop.** Every ✓/✗ becomes a dated memory such as *"fix X for error Y FAILED (what happened)"*, and the next recall surfaces it as a trap. |
| `reflect` | [`memory.py`](memory.py) `reflect()` | Reasoning across the whole bank: recurring traps, who knows what, guardrails worth building. |
| observations | automatic | Hindsight consolidates facts into learned patterns, shown as *LEARNED PATTERN* cards. |

The prompt in [`agent.py`](agent.py) requires the model to ground answers in recalled memory, cite bug IDs, and **never recommend a fix that memory says failed**. Cited IDs are checked against the recall results before anything reaches the screen.

## Run it

```bash
git clone https://github.com/thoran1807/devrecall && cd devrecall
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # add a Groq key and a Hindsight Cloud key
python seed.py --reset        # loads 37 past incidents into Hindsight (~30 s)
uvicorn app:app --port 8000   # open http://localhost:8000
```

Or deploy your own copy in one click: [![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/thoran1807/devrecall). Render asks for the two API keys.

Free-tier friendly: if the main model is rate-limited, DevRecall falls back to `openai/gpt-oss-20b`, then `qwen/qwen3.8-27b`, automatically.

### In your terminal

```bash
python cli.py run --service payments-api -- python examples/daily_payouts_export.py
```
```
ModuleNotFoundError: No module named 'pandas'

💥 Exit code 1. Asking the team's memory…

🧠 DevRecall: Missing pandas package in the local environment
🔁 Fifth missing-dependency ModuleNotFoundError in payments-api (BUG-0101, BUG-0107, BUG-0123, BUG-0129)
  1. Install pandas==2.2.3 (the version pinned in production)
  ✗ Don't: pip install inside a running container (BUG-0101: lost on restart)
  👤 Ask Priya Sharma: fixed the last three dependency crashes

Try the fix. Did it work? [y]es / [n]o / Enter to skip:
```

### In your team's Band room

[`band_agent.py`](band_agent.py) puts DevRecall into [Band](https://www.band.ai) as an agent. @mention it in any room and the whole team, humans and coding agents alike, gets answers from the same memory:

<img src="docs/band.png" alt="DevRecall in a Band room: a failed fix is saved as LIVE-0001 and the next answer routes around it" width="100%">

```
@devrecall Pods in orders-service stuck in CrashLoopBackOff, KeyError: 'DATABASE_URL'
@devrecall didn't work: the secret already has DATABASE_URL     ← retained as a failed fix, then re-diagnosed
@devrecall worked                                               ← retained as the fix that worked
@devrecall insights who should I ask about Postgres?            ← Hindsight reflect
```

Setup: create an agent at app.band.ai (**Agents → Connect remote agent**), copy `agent_config.yaml.example` to `agent_config.yaml` with its ID and key, then run:

```bash
pip install band-sdk
python band_agent.py        # needs the DevRecall server running
```

Feedback from a Band room lands in the same memory bank as the web UI and the terminal, so a fix that failed in chat is never suggested in the terminal either.

### Give coding agents the same memory over MCP

Hindsight serves the memory bank over MCP. In Band Desktop, open your agent, go to **MCP → Add server**, and point it at the bank. Any other MCP client takes the same config:

```json
{
  "mcpServers": {
    "devrecall": {
      "url": "https://api.hindsight.ai/mcp/devrecall-kirana/",
      "headers": { "Authorization": "Bearer <HINDSIGHT_API_KEY>" }
    }
  }
}
```

## Security and limits

- **Secrets are scrubbed before they travel.** Crash logs often carry credentials. [`redact.py`](redact.py) masks passwords, `key=value` secrets, credentials in URLs, bearer tokens, JWTs, private keys, and AWS, GitHub, Slack, Groq and OpenAI-style keys. The CLI redacts on your machine before anything is sent, and the API redacts again before the LLM call and before anything is retained into team memory, so the Band agent and the web UI are covered too.
- **Optional team token.** Set `DEVRECALL_TOKEN` and every API write (`/api/ask`, `/api/feedback`, `/api/insights`) requires `Authorization: Bearer <token>`. The CLI and Band agent read the same variable; the web UI asks for it once. The public demo leaves it unset so anyone can try it.
- **Incident IDs are assigned by the server** when an outcome is recorded, under a lock, so two people giving feedback at once never share a `LIVE-####` ID.
- **Hindsight is the source of truth.** `.devrecall_state.json` is only a local index of today's live outcomes for the dashboard, written atomically. It assumes one server process; a multi-instance deployment would move that index to a database.

## Tests

```bash
pip install -r requirements-dev.txt && pytest -q
```

The tests run offline (Hindsight and the LLM are stubbed). They cover citation validation, the failed-fix loop reaching the prompt, feedback persistence, unique incident IDs under concurrent feedback, secret redaction before the LLM and memory, the optional team token, input limits, clean `502`s when an upstream service is down, and the Band agent's chat commands and per-room feedback.

## The data

[`data/bugs.json`](data/bugs.json) holds 37 incidents from a fictional Hyderabad fintech team, *Kirana Cloud*: 6 engineers and 8 services (payments API, settlement cron, notification worker, Next.js dashboard, ML ranker, invoices, orders, infra), spanning September to December 2026. Every incident has a realistic stack trace, **failed attempts with reasons**, the working fix and the root cause. Recurring families are deliberate, because that's what memory is for: missing dependencies, IST/UTC boundaries, Postgres connection exhaustion, config drift between environments, CORS.

## Project layout

```
app.py          FastAPI: /api/ask · /api/feedback · /api/insights · /api/meta
memory.py       every Hindsight call: bank setup, retain, recall, reflect
agent.py        prompts, JSON output, citation validation, model fallback
cli.py          devrecall run: crash-catcher for any command
band_agent.py   @devrecall in Band rooms
redact.py       scrubs credentials from logs before they leave the machine
seed.py         loads data/bugs.json into Hindsight
static/         single-page UI, no build step
tests/          offline API tests
```

## Stack

[Hindsight](https://hindsight.vectorize.io/) agent memory (Cloud) · Groq (`openai/gpt-oss-120b`) · FastAPI · vanilla JS + SVG · [Band](https://www.band.ai) SDK for the in-room agent.

Further reading: [what agent memory is and why it matters](https://vectorize.io/what-is-agent-memory).

<sub>MIT licensed.</sub>
