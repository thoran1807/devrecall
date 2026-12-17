"""Load the team's bug history into Hindsight.  Usage: python seed.py [--reset]"""
import json
import sys
import time
from pathlib import Path

import memory

bugs = json.loads(Path(__file__).with_name("data").joinpath("bugs.json").read_text(encoding="utf-8"))

if "--reset" in sys.argv:
    print(f"Resetting bank {memory.BANK} ...")
    memory.reset_bank()
    Path(__file__).with_name(".devrecall_state.json").unlink(missing_ok=True)
else:
    memory.ensure_bank()

t = time.time()
print(f"Retaining {len(bugs)} past bugs into {memory.BANK} ...")
memory.retain_bugs(bugs)
print(f"Done in {time.time() - t:.0f}s. Memory units in bank: {memory.memory_count()}")
