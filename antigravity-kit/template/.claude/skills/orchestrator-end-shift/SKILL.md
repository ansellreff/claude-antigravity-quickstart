---
name: orchestrator-end-shift
description: End Antigravity's shift now, from the Claude Code chat, without waiting for the watcher's time limit. Use when the owner types /orchestrator-end-shift or asks to end/stop Antigravity's shift.
disable-model-invocation: true
---

# /orchestrator-end-shift

You are the **Orchestrator**. The owner wants Antigravity's shift to end now.

1. Run: `.venv\Scripts\python.exe scripts\watch.py stop`
   - It prints `NO SHIFT RUNNING: nothing to stop.`: no shift was on (it may have paused after `WAIT_MINUTES` without
     a job). Nothing was left behind. Tell the owner that in one sentence and stop here.
   - It prints `STOP SENT`: go on.
2. Wait about 8 seconds, then run `.venv\Scripts\python.exe scripts\watch.py status`:
   - `SHIFT OFF`: the shift has ended.
   - `SHIFT ON: working on job <job>`: Antigravity finishes that job first, then stops (it won't restart its watcher).
   - `SHIFT ON: waiting for a job`: Antigravity may still be in its start-of-shift self-check; check again in about
     30 seconds.
3. **Don't stop your own report watcher** if a job is with the Coder: its report still comes, and you still review it.
4. Update the board's **Now** box ("Antigravity's shift: ended") and tell the owner in one or two plain sentences
   what happened, and that `/coder-start-shift` in the Antigravity panel starts a new shift.
