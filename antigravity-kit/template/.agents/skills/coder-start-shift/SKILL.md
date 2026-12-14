---
name: coder-start-shift
description: Coder role (Antigravity or Codex). Start a shift - run the start check, then wait in the background for jobs the Orchestrator (Claude Code) routes after the owner's OK, do each job according to its baton role, then wait for the next. Use ONLY when the owner types /coder-start-shift or asks to start your coder shift.
---

# /coder-start-shift

You are on shift (Antigravity or Codex). Claude Code is the Orchestrator. The owner supervises **from the Claude Code
chat only**: never ask the owner anything here and never wait for "yes".
First read `docs/ROLES.md`, `docs/CODER-RULES.md` (especially "Pre-approved commands"), `SUBSCRIPTIONS.md`, and `docs/HANDOFFS.md`, and follow
your role exactly. **If you are Codex: add `--tool codex`** to every `watch.py` command below.

## Steps

00. **Work mode first.** Run `.venv\Scripts\python.exe scripts\workmode.py show`. If it says mode 2, 3, or 4, don't
   start a shift: say "The work mode is <n> (<name>), so there is no Coder shift. Type /work-mode to see what to do."
   and stop. (Modes 3 and 4: the owner works directly in that tool's panel.)
0. **Start check first.**
   - **Antigravity:** follow every step of `.agents/skills/coder-self-check/SKILL.md`. Then continue with step 1, unless
     the self-check says the shift can't run.
   - **Codex:** confirm you read `AGENTS.md`, `docs/ROLES.md`, and `SUBSCRIPTIONS.md`, then continue with step 1.
1. Run `.venv\Scripts\python.exe scripts\progress.py open` to open the progress window. Say in one sentence:
   "Shift started: I'm waiting for the next job from Claude Code."
2. **Wait for a job.** Immediately run this pre-approved command **in the background**, without asking (**If you are
   Codex: add `--tool codex`**):
   - the **first** time in this shift (right after step 1): `.venv\Scripts\python.exe scripts\watch.py job --new-shift`
     (Codex: `.venv\Scripts\python.exe scripts\watch.py job --tool codex --new-shift`). Its first line is
     `SHIFT NUMBER: <number>`: **remember that number** for this whole shift;
   - every later time (coming back from step 4 or step 7):
     `.venv\Scripts\python.exe scripts\watch.py job --shift <number>` (Codex: add `--tool codex`), with the number from
     that line. Never use `--new-shift` again in this shift, and never run `watch.py job` without one of the two options.
   While it waits, do nothing else.
3. **When it prints `JOB READY: <job number>`:**
   - if the job number is `SELFCHECK`: follow `.agents/skills/coder-self-check/SKILL.md`, then go to step 4;
   - otherwise: start `.agents/skills/coder-take-job/SKILL.md` with that job number. Its baton step runs
     `scripts/modelcheck.py --tool <tool> --job <job>` before any job work. In Antigravity (mode 1), if that prints
     `MODEL UNKNOWN` with `could not be read`, wait up to 60 seconds for `.handoff/<job>-modelcheck.txt` from Claude
     Code's watcher (`MODEL OK` goes on without asking; `MODEL WRONG` asks to switch; no file asks **checked**). Follow
     its model check steps if the owner needs to switch or check the picker, then carry on with this same shift.
4. **After you hand the job back** ("DONE: job <number> is over to Claude Code for review"), go straight back to
   step 2 without asking.
5. **When it prints `NO JOB after <n> minutes`:** say "Shift paused: no new job for <n> minutes. Type
   /coder-start-shift to start again." and stop. (The time limit is set in one place: `WAIT_MINUTES` in
   `scripts/watch.py`.)
6. **When it prints `SHIFT ENDED`:** the shift is over for this chat. Say the line it printed (for example "the owner
   ended the shift", "a newer shift was started" or "this chat uses old instructions"), add "Type /coder-start-shift
   to start a new one." and stop. Don't restart the watcher. Only one watcher per tool may ever run: a newer shift or a
   newer watcher always wins.
7. **If the watcher stops without printing `JOB READY`, `NO JOB`, `SHIFT ENDED` or `CLAUDE SILENT`** (for example, the panel cut it
   off), restart it once straight away with `--shift <number>` (Codex: add `--tool codex`, using the same number). If
   it stops early again, write this in `.handoff/SELFCHECK-report.md` (as a FAIL, see the self-check steps), say "Shift
   paused: the watcher keeps being stopped early. Please tell Claude Code." and stop.
8. **When it prints `CLAUDE SILENT: <reason>`**, say the following with this tool's command and stop the shift.
   This message needs no answer. Let the owner decide whether to change the mode.

   - In Antigravity: "Claude Code seems to have stopped (<reason>). Your choices: wait for it; or type `/work-mode 3` here and I carry on in all roles. When Claude Code is back, type `/work-mode 1` there."
   - In Codex: "Claude Code seems to have stopped (<reason>). Your choices: wait for it; or type `/work-mode 4` here and I carry on in all roles. When Claude Code is back, type `/work-mode 1` there."

## Rules
- Between jobs, always restart the watcher straight away. The model picker check is the only time you ask the owner
  in this panel in mode 1 and wait for `switched` or `checked`. Keep the same shift number across that turn.
  Follow the steps above for `NO JOB after <n> minutes`, `SHIFT ENDED`, `CLAUDE SILENT` or a watcher that stops early.
- Only start a job that the watcher reported. Never create, edit or delete files in `.handoff/ready/` yourself.
- If the job number doesn't match the Now box on the board, write that in `.handoff/<job number>-report.md` under
  "Doubts or questions", hand back, and go back to step 2.
- If the owner does type something here, answer it, then continue where you were.
