"""DevRecall in your terminal: run any command; if it crashes, team memory explains it.

    python cli.py run [--service NAME] [--env "Docker, Python 3.11"] -- <command ...>
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from collections import deque

from redact import redact

API = os.getenv("DEVRECALL_URL", "http://localhost:8000")
ME = os.getenv("DEVRECALL_USER", "Arjun Mehta")
TOKEN = os.getenv("DEVRECALL_TOKEN", "")
os.system("")  # enable ANSI colours on Windows terminals
G, R, Y, C, D, B, X = "\033[32m", "\033[31m", "\033[33m", "\033[36m", "\033[2m", "\033[1m", "\033[0m"


def post(path, body):
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {})}
    req = urllib.request.Request(API + path, json.dumps(body).encode(), headers)
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def show(a):
    print(f"\n{Y}{B}🧠 DevRecall:{X} {B}{a['summary']}{X}")
    if a.get("pattern"):
        print(f"{Y}🔁 {a['pattern']}{X}")
    print(f"{D}{a.get('likely_cause', '')}{X}\n")
    for i, s in enumerate(a.get("fix_steps") or [], 1):
        print(f"  {G}{i}.{X} {s}")
    for c in a.get("commands") or []:
        print(f"     {C}$ {c}{X}")
    for t in a.get("avoid") or []:
        print(f"\n  {R}✗ Don't: {t['what']}{X} {D}({t.get('ref', '')}: {t['why']}){X}")
    if a.get("ask"):
        print(f"\n  👤 Ask {B}{a['ask']['name']}{X}: {a['ask']['why']}")
    if a.get("cited"):
        print(f"\n  {D}based on {', '.join(a['cited'])}{X}")


def main():
    p = argparse.ArgumentParser(prog="devrecall")
    sub = p.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="run a command and diagnose it if it fails")
    run.add_argument("--service", default="")
    run.add_argument("--env", default="")
    run.add_argument("command", nargs=argparse.REMAINDER)
    args = p.parse_args()
    cmd = [c for c in args.command if c != "--"]
    if not cmd:
        p.error("give a command after --")

    tail = deque(maxlen=60)
    cmd[0] = shutil.which(cmd[0]) or cmd[0]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace")
    except FileNotFoundError:
        p.error(f"command not found: {cmd[0]}")
    for line in proc.stdout:
        sys.stdout.write(line)
        tail.append(line)
    code = proc.wait()
    if code == 0:
        return 0

    error = redact("".join(tail).strip()) or f"`{' '.join(cmd)}` exited with code {code}"  # secrets never leave this machine
    print(f"\n{R}💥 Exit code {code}. Asking the team's memory…{X}")
    body = {"error": error, "developer": ME, "service": args.service, "environment": args.env, "compare": False}
    try:
        r = post("/api/ask", body)
    except Exception as e:
        print(f"{R}DevRecall server unreachable at {API}: {e}{X}")
        return code
    a = r["with"]
    show(a)

    try:
        ans = input(f"\n{B}Try the fix. Did it work? [y]es / [n]o / Enter to skip: {X}").strip().lower()
    except EOFError:
        ans = ""
    if ans in ("y", "n"):
        note = redact(input("What actually happened? (optional): ").strip()) if ans == "n" else ""
        fix = " then ".join((a.get("fix_steps") or [a["summary"]])[:2])
        saved = post("/api/feedback", {"developer": ME, "service": args.service,
                                       "error": error[:1500], "fix": fix, "worked": ans == "y", "note": note})
        print(f"{G}Saved to team memory as {saved['incident_id']}. Nobody debugs this from scratch again.{X}")
    return code


if __name__ == "__main__":
    sys.exit(main())
