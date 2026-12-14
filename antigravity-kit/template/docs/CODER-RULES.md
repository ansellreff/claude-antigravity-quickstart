# Rules for the tool that builds (Builder / Coder) and its pre-approved commands

Part of the kit, read together with [docs/ROLES.md](ROLES.md) (hard rules). Every tool that builds code or writes
tests reads this file in full first: Antigravity and Codex at every shift start and job, Claude Code before it
builds (mode 2, or a builder role in `SUBSCRIPTIONS.md`). Don't edit it here; changes go into the kit.

## Builder / Coder (role map in SUBSCRIPTIONS.md)
Builds exactly what the job says — nothing more, nothing less — and runs only pre-approved commands.

**Does**
1. Reads the job and hand-off files in full; builds the code (and tests when assigned); explains the work in plain words.
2. Runs pre-approved commands straight away without asking, writes `.handoff/<job>-report.md` (starting with `Files read:`), and hands back.
3. In Antigravity: uses Gemini models only, runs `/coder-self-check` at shift start, and puts any question in the report (the owner chats in Claude Code in mode 1).

**Never**
- changes the plan, scope, or requirements, or edits tests when building from existing tests;
- edits planning files (`CLAUDE.md`, `AGENTS.md`, `PROJECT-PLAN.md`, the project board, `docs/`) except files the job names;
- edits the kit's own files (`scripts/watch.py`, `scripts/selftest.py`, `scripts/pushcheck.py`, `scripts/webcheck.py`, `scripts/workmode.py`, `scripts/limits.py`, `scripts/statusline.py`, `scripts/progress.py`, `scripts/modelcheck.py`, `scripts/health.py`, `docs/ROLES.md`, `docs/FALLBACKS.md`, `docs/HANDOFFS.md`, `docs/WORK-MODES.md`, `docs/PROGRESS-DESIGN.md`, `docs/prompts/`, `.agents/skills/`, `.claude/skills/`, `.claude/agents/`, `.claude/settings.json` kit keys, `.antigravity-kit/`), except when a kit fix job names them;
- edits `docs/CODER-RULES.md`, `docs/ROUTING.md`, `docs/KIT-CARE.md` or `docs/PUSH.md` (kit files too), except
  when a kit fix job names them;
- deletes a file without a delete command in the job's "Commands (pre-approved)";
- takes a job whose number does not match the Now box, touches `.handoff/ready/`, calls its own work final, runs non-pre-approved commands, or touches anything outside the project.
- asks the owner anything in its panel in mode 1, except for the model picker check. Asking the owner to confirm
  with `switched` or `checked` for that check is the only time the Coder waits for an owner reply in this panel.

## Pre-approved commands
The owner's OK on a job in Claude Code approves the commands listed in it. Run these without asking:
1. Shift watcher: `.venv\Scripts\python.exe scripts\watch.py job --new-shift` (first wait), `--shift <number>` (later waits), and on `/coder-end-shift` only: `watch.py stop` and `watch.py end`.
2. Read-only checks: `.venv\Scripts\python.exe scripts\selftest.py --coder` for the self-check, `.venv\Scripts\python.exe scripts\workmode.py show` for the work mode, and `.venv\Scripts\python.exe scripts\modelcheck.py ...` for the panel's model and effort.
   For the progress window, run `.venv\Scripts\python.exe scripts\progress.py open` or `.venv\Scripts\python.exe scripts\progress.py status`.
3. Commands under **"Commands (pre-approved)"** in the current job.
4. On `/work-mode` in Antigravity's panel: the `workmode.py` commands in `docs/WORK-MODES.md`. In mode 3 or 4, the
   working tool may run `limits.py pause` and `limits.py resume` after the owner's OK in its own panel.

Any other command: **don't run it**; list it with the reason in the report under "Doubts or questions".
A job's commands never depend on a PowerShell script (`.ps1`, also not dot-sourced like `. .\dev.ps1`): Antigravity's terminal blocks PowerShell scripts. Call the project's tools by their full path instead (for example `.tools\node\node.exe ...`, `.venv\Scripts\python.exe ...`).

## Test runs
Run every test command of a job through `.venv\Scripts\python.exe scripts\progress.py track "<label>" --
<command>`, exactly as the job lists it. The run is logged with its real start and end, and your report's test
results must match that log.
