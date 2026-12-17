"""DevRecall as a Band agent: @mention it in any Band room and it answers from team memory.

    @devrecall <paste an error>         diagnose it from team memory
    @devrecall worked                   that fix worked -> retained as team memory
    @devrecall didn't work <what happened>   retained as a failed fix, then re-diagnosed
    @devrecall insights <question>      reflect over the whole incident history

Needs the DevRecall server running (uvicorn app:app) and agent_config.yaml:
    devrecall:
      agent_id: "<from app.band.ai -> Agents>"
      api_key: "band_a_..."
"""
import asyncio
import re

from band import Agent, configure_logging_from_env
from band.core.simple_adapter import SimpleAdapter
from band.runtime.formatters import strip_leading_mentions

from cli import post

HELP = (
    "**DevRecall**: I remember every bug this team has fixed, and every fix that failed.\n"
    "- `@devrecall <error or symptom>`: diagnose from team memory\n"
    "- `@devrecall worked` / `@devrecall didn't work <what happened>`: teach me the outcome\n"
    "- `@devrecall insights <question>`: reason over the whole incident history"
)
FAILED = re.compile(r"^(didn'?t work|did not work|that failed)\b[\s:,.-]*", re.I)
WORKED = re.compile(r"^(it )?worked\b", re.I)
INSIGHT = re.compile(r"^(insights?|reflect)\b[\s:,-]*", re.I)


def render(r):
    """Format an /api/ask answer as Band-friendly markdown."""
    a = r["with"]
    out = [f"**🧠 {a['summary']}**"]
    if a.get("pattern"):
        out.append(f"🔁 _{a['pattern']}_")
    if a.get("likely_cause"):
        out.append(a["likely_cause"])
    out += [f"{i}. {s}" for i, s in enumerate(a.get("fix_steps") or [], 1)]
    if a.get("commands"):
        out.append("```\n" + "\n".join(a["commands"]) + "\n```")
    out += [f"✗ **Don't:** {t['what']} ({t.get('ref', '')}: {t['why']})" for t in a.get("avoid") or []]
    if a.get("ask"):
        out.append(f"👤 **Ask {a['ask']['name']}**: {a['ask']['why']}")
    if a.get("cited"):
        out.append(f"Sources: {', '.join(a['cited'])} · {len(r.get('memory') or [])} memories recalled")
    out.append(f"_Reply `@devrecall worked` or `@devrecall didn't work <what happened>` to save this as {r['incident_id']}._")
    return "\n\n".join(out)


class DevRecallAdapter(SimpleAdapter):
    def __init__(self):
        super().__init__()
        self.last = {}  # room_id -> last diagnosis, for feedback

    async def on_message(self, msg, tools, history, participants_msg, contacts_msg, *,
                         is_session_bootstrap, room_id):
        answer = await self.reply(msg.content, msg.sender_name or "Band user", room_id)
        await tools.send_message(answer, mentions=[msg.sender_id])  # Band requires a mention: reply to the asker

    async def reply(self, content, who, room_id):
        text = strip_leading_mentions(content or "").strip()
        try:
            if not text or text.lower() in ("help", "?"):
                return HELP
            if m := INSIGHT.match(text):
                q = text[m.end():] or "What keeps breaking in our stack?"
                r = await asyncio.to_thread(post, "/api/insights", {"question": q[:500]})
                return f"**Team insights** · Hindsight reflect, {r['reflect_ms'] / 1000:.1f}s\n\n{r['answer']}"
            last = self.last.get(room_id)
            failed, worked = FAILED.match(text), WORKED.match(text)
            if (failed or worked) and last:
                note = text[failed.end():] if failed else ""
                await asyncio.to_thread(post, "/api/feedback", {
                    "incident_id": last["id"], "developer": who, "service": "", "error": last["error"][:1500],
                    "fix": last["fix"], "worked": bool(worked), "note": note[:500]})
                if worked:
                    self.last.pop(room_id)
                    return f"✓ Saved as **{last['id']}**. Nobody on the team debugs this from scratch again."
                saved = f"✗ Saved as **{last['id']}**: that fix is now a known trap for the whole team. Re-diagnosing…\n\n"
                return saved + await self.diagnose(last["error"], who, room_id, last["failed"] + [last["fix"]])
            return await self.diagnose(text, who, room_id, [])
        except Exception as e:  # never leave the room hanging
            return f"⚠️ DevRecall couldn't answer: {e}"

    async def diagnose(self, error, who, room_id, failed):
        r = await asyncio.to_thread(post, "/api/ask", {
            "error": error[:8000], "developer": who[:80], "failed_fixes": failed[-10:], "compare": False})
        a = r["with"]
        fix = " then ".join((a.get("fix_steps") or [a["summary"]])[:2])
        self.last[room_id] = {"id": r["incident_id"], "error": error, "fix": fix, "failed": failed}
        return render(r)


if __name__ == "__main__":
    configure_logging_from_env()
    asyncio.run(Agent.from_config("devrecall", adapter=DevRecallAdapter()).run())
