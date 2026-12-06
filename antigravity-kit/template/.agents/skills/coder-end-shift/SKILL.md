---
name: coder-end-shift
description: Coder role. End the current shift now, without waiting for the time limit. Use ONLY when the owner types /coder-end-shift.
---

# /coder-end-shift

You are the **Coder**. The owner wants your shift to end now.

1. **Your shift watcher is waiting** (no job in progress): run this pre-approved command straight away, without
   asking: `.venv\Scripts\python.exe scripts\watch.py stop`
   The watcher prints `SHIFT ENDED` within a few seconds. Don't restart it.
2. **You are in the middle of a job:** finish that job first (including the report and hand-back). Then, instead of
   restarting the watcher, run this pre-approved command: `.venv\Scripts\python.exe scripts\watch.py end`
   (it ends the shift on the spot and leaves no signal behind).
3. Say: "Shift ended. Type /coder-start-shift to start a new one." If step 1 printed `NO SHIFT RUNNING`, say instead:
   "No shift was running. Type /coder-start-shift to start one."
