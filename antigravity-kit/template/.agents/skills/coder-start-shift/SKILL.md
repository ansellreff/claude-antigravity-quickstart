---
name: coder-start-shift
description: Coder role. Start a shift - run the self-check, then wait in the background for jobs the Orchestrator (Claude Code) routes after the owner's OK, do each job, then wait for the next. Use ONLY when the owner types /coder-start-shift.
---

# /coder-start-shift

You are the **Coder**. Claude Code is the Orchestrator and Reviewer. The owner supervises **from the Claude Code chat
only**: never ask the owner anything here and never wait for "yes".
First read `docs/ROLES.md` (especially "Pre-approved commands") and follow your role exactly.

## Steps

00. **Work mode first.** Run `.venv\Scripts\python.exe scripts\workmode.py show`. If it says mode 2 or 3, don't start a
   shift: say "The work mode is <n> (<name>), so there is no Coder shift. Type /work-mode to see what to do." and
   stop. (Mode 3: the owner types `/work-mode` here to work in all roles.)
0. **Self-check first.** Follow every step of `.agents/skills/coder-self-check/SKILL.md`. Then continue with step 1,
   unless the self-check says the shift can't run (it tells you when).
1. Say in one sentence: "Shift started: I'm waiting for the next job from Claude Code."
2. **Wait for a job.** Immediately run this pre-approved command **in the background**, without asking:
   - the **first** time in this shift (right after step 1): `.venv\Scripts\python.exe scripts\watch.py job --new-shift`
     (it first clears signals left over from an earlier shift). Its first line is `SHIFT NUMBER: <number>`:
     **remember that number** for this whole shift;
   - every later time (coming back from step 4 or step 7):
     `.venv\Scripts\python.exe scripts\watch.py job --shift <number>`, with the number from that line. Never use
     `--new-shift` again in this shift, and never run `watch.py job` without one of the two options.
   While it waits, do nothing else.
3. **When it prints `JOB READY: <job number>`:**
   - if the job number is `SELFCHECK`: follow `.agents/skills/coder-self-check/SKILL.md`, then go to step 4;
   - otherwise: do that job by following every step of `.agents/skills/coder-take-job/SKILL.md`, using that job
     number.
4. **After you hand the job back** ("DONE: job <number> is over to Claude Code for review"), go straight back to
   step 2 without asking.
5. **When it prints `NO JOB after <n> minutes`:** say "Shift paused: no new job for <n> minutes. Type
   /coder-start-shift to start again." and stop. (The time limit is set in one place: `WAIT_MINUTES` in
   `scripts/watch.py`.)
6. **When it prints `SHIFT ENDED`:** the shift is over for this chat. Say the line it printed (for example "the owner
   ended the shift", "a newer shift was started" or "this chat uses old instructions"), add "Type /coder-start-shift
   to start a new one." and stop. Don't restart the watcher. Only one watcher may ever run: a newer shift or a newer
   watcher always wins.
7. **If the watcher stops without printing `JOB READY`, `NO JOB` or `SHIFT ENDED`** (for example, the panel cut it
   off), restart it once straight away with `--shift <number>` (the same number; the restarted watcher takes over and
   any earlier one ends by itself). If it stops early again, write this in `.handoff/SELFCHECK-report.md` (as a
   FAIL, see the self-check steps), say "Shift paused: the watcher keeps being stopped early. Please tell Claude
   Code." and stop.

## Rules
- **The shift never stops by itself.** Between jobs, always restart the watcher straight away. Never end your turn,
  pause, or ask "shall I restart the watcher?". The shift only ends when the watcher prints `NO JOB after <n>
  minutes` or `SHIFT ENDED`, as in step 7, or when the owner tells you to stop.
- Only start a job that the watcher reported. Never create, edit or delete files in `.handoff/ready/` yourself.
- If the job number doesn't match the Now box on the board, write that in `.handoff/<job number>-report.md` under
  "Doubts or questions", hand back, and go back to step 2.
- If the owner does type something here, answer it, then continue where you were.
