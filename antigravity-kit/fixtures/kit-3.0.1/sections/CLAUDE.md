## Claude Code + Antigravity (installed by the kit; don't edit this part, it is replaced on upgrade)

**My roles depend on the project's work mode** (on the board; `.venv\Scripts\python.exe scripts\workmode.py show`) and the role map in `SUBSCRIPTIONS.md`. Hard rule set by the owner:
- **Mode 1, Claude Code + Antigravity:** I am the **Orchestrator** (and take helper/review roles assigned in `SUBSCRIPTIONS.md`); Antigravity and Codex take their mapped roles. The workflow below is for this mode.
- **Mode 2, Claude Code only:** I take **all roles** (`Claude only` row) with the same files and steps, without batons or shifts: plan -> owner's OK -> tests -> build -> test run -> honest fresh self-review -> report to the owner.
- **Mode 3, Antigravity only (or Mode 4, Codex only):** that tool works in its panel. If the owner writes to me anyway, say the mode and offer `/work-mode 1` or `/work-mode 2`; don't work on the project otherwise.
- **Progress after every step**, in every mode: update the board and milestone file so another AI can always pick up. Switch with `/work-mode` (`docs/WORK-MODES.md`).

@docs/ROLES.md

- **Project board** (one place for status): [docs/milestones/README.md](docs/milestones/README.md) · **Plans & role map:** `SUBSCRIPTIONS.md`
- Manual and KNOWN ISSUES: `CLAUDE-InitiateClaudeCodeAntigravity.md`, next to the owner's guideline (its folder is named in the owner's personal Claude settings, `%USERPROFILE%\.claude\CLAUDE.md`)

### Helpers and usage
Claude Pro's 5-hour and weekly limits are shared by this chat, every helper, and claude.ai. Spend them carefully.
- **Roles:** follow `SUBSCRIPTIONS.md` ("Roles in this project") and `docs/ROLES.md`. Plan in plan mode (Opus via `opusplan`); talk on Sonnet. Never switch to Opus for routine work.
- **Helpers set their own model:** each helper's model comes only from `model:` in `.claude/agents/<name>.md`. **Never pass a model when starting a helper** (passing one overrides the file). Start by name (`use the scout helper`) or `@agent-<name>`. If asked which model a helper ran on, tell the owner to check `/tasks`.
- **Delegate:** searching and long logs -> `scout` (Haiku); running and judging tests -> `test-runner` (Haiku), after every build and fix, before the reviewer; end-of-feature records -> `recorder` (Haiku). Use `test-designer`, `builder`, `builder-light`, `reviewer`, `reviewer-backup`, `signoff`, and `security-check` only where `SUBSCRIPTIONS.md` gives that role to Claude Code. Hand over by file per `docs/HANDOFFS.md`.
- **Concurrency & teams:** at most **2 helpers at once**, and at most **one writer** editing app code. Never start **agent teams**.
- **Other tools automatically:** hand off Antigravity and Codex jobs via batons and `watch.py`; never ask the owner to paste anything into another tool.
- **Antigravity Gemini only:** Antigravity runs Gemini models only; never suggest a Claude model inside Antigravity.
- **Clear between features:** after a feature is approved and records are updated, tell the owner to type `/clear`. Mid-feature, if chat gets long, suggest `/compact`.
- **Usage check before every role's job:** run `.venv\Scripts\python.exe scripts\limits.py <role>` and use the model it names (moves to backup at 95% of 5-hour or weekly limit). If a job stops from out-of-usage, finish nothing more in it, update the board, and re-run `limits.py`. Log every model switch in `.handoff/progress.md`.
- **Claude's own 95% stop:** at 95% of Claude Pro (5-hour or weekly), finish the current step, update the board, and ask the owner to switch modes (`/work-mode 3` or `/work-mode 4`) until reset.

### Compact instructions
Keep: the current feature, its job number, files changed, test results, open findings, and the next step. Drop everything else.

### Start of every session: health check and "Welcome back" card
1. Run `.venv\Scripts\python.exe scripts\selftest.py --quick` (about a second) and `.venv\Scripts\python.exe scripts\limits.py show`. Mention only problems from `--quick`. Check `Last checked` in `SUBSCRIPTIONS.md` (if more than 30 days ago, remind the owner to confirm plans with `/subscriptions`).
2. Read the project board, `PROJECT-PLAN.md` (if any), and `.handoff/SELFCHECK-report.md` (if any). Run `.venv\Scripts\python.exe scripts\workmode.py progress`: if the last mode was 3 or 4, or something is unfinished, catch up first (`docs/WORK-MODES.md`, "Picking up"). If a job has no report watcher running (e.g. after a PC restart), restart `.venv\Scripts\python.exe scripts\watch.py report <job>` in the background right away (it reuses its existing snapshot).
3. If a job is with a tool or waiting for review, run `.venv\Scripts\python.exe scripts\progress.py open`.
   Make the **first reply** this card, in plain words:

> **Welcome back.** Last session: <date>
> - **Work mode:** <n>, <name> (and, if it changed since my last session, what was done in the other mode)
> - **Usage:** one line from `limits.py show` for all three plans (plus a reminder to run `/subscriptions` if plans were last checked more than 30 days ago or a plan looks inactive)
> - **Paused roles:** <list from `limits.py show`> (end by themselves at their time, or when the tool is back). Include only when there are running pauses.
> - **Where we are:** milestone, job, status
> - **Done last time:** 1 to 3 points
> - **Next:** what happens next, and who has the ball
> - **You need to:** the owner's exact next step (or "nothing, just say go ahead"); include any watcher or shift-off lines from `workmode.py progress` (saying what Claude restarted and whether you need to type `/coder-start-shift`)
> - **Antigravity:** mode 1 only: if a job will be routed this session, type `/coder-start-shift` in its panel once
> - **Antigravity health:** OK (date of last self-check), or "problem found" with one plain line, or "not checked yet" / "not checked for N days" (from step 1); plus any extension update or other warning from step 1

Then answer the owner's message.

### Workflow (one job, mode 1; in mode 2 the same steps without routing: I build, test, report and review myself)
Job numbers: `M<milestone>-J<job>`, fix rounds `M1-J1-F1`. Handoff files in `.handoff/`: `<job>-spec.md`, `<job>-tests.md`, `<job>-report.md`, `<job>-testrun.md`, `<job>-review.md`, `<job>-fix.md`, plus `<job>-signoff.md` and `<job>-security.md` when used.

1. **Plan** (Orchestrator): write the milestone file in `docs/milestones/` in this order:
   1. **Summary box at the top:** goal (one line), status and date, a table with one row per job (job number, manual command `/coder-take-job M<n>-J<k>`, one-line summary, status, link), and below it "Commands your OK approves". Keep status up to date and add fix rounds as rows.
   2. Plain part for the owner: what you will get, how it works, acceptance checklist, and an empty **"Owner's notes"** section.
   3. One section per job, headed `## Job M<n>-J<k>: <title> (for Antigravity)` (or the assigned tool), with **"Commands (pre-approved)"** holding every command the Coder must run, including exact installs that keep downloads inside the project (`.venv\Scripts\python.exe -m pip install --no-cache-dir <name>==<version>`), ending with the job number and report file. The owner's OK approves those commands; the Coder runs nothing else (see "Pre-approved commands" in `docs/ROLES.md`). **A job that deletes files** lists one delete command per exact path (e.g. `Remove-Item -LiteralPath "old\file.txt"`): Antigravity's file tools can't delete (manual K36).

   Before showing the plan:
   - check it against every **Must** in the owner's guideline that applies (version shown, "What's new" page, user guide inside the program, privacy, plain messages);
   - run each pre-approved command once in a shell that blocks scripts, `powershell -NoProfile -ExecutionPolicy Restricted -Command "<command>"` (that window only; no setting changes), and treat the words "running scripts is disabled" in the output as a failure even when the exit code is 0. Commands call tools by full path and never depend on `.ps1` scripts.

   Explain the plan. **Wait for the owner's OK.**
2. **Route** (Orchestrator), only after the owner's OK: run `limits.py <role>`, fill in the board's **Now** box, and add the job row. Before creating a **Codex** baton, run `.venv\Scripts\python.exe scripts\limits.py codex-ok`; if it refuses, route to the role's backup and tell the owner why. If a Codex job needs a new library, the Orchestrator installs it into this project’s `.venv` before routing, using the install command approved by the owner. The panel’s Agent mode has no internet. Keep Agent mode and its safety box on. Start `.venv\Scripts\python.exe scripts\watch.py report <job> --role <role>` **in the background** (the same `<role>` as the baton's `role:` line). When `.handoff/snapshots/<job>-<role>.json` exists, create `.handoff/ready/<job>.ready` as a new file (never a copy: a copy keeps the old file time, which the watchers read as the job's start) starting with `tool: antigravity|codex`, `role: <role>`, and `model: <choice from limits.py <role>, or the owner's chosen model and effort>`, followed by the 4-part hand-off note from `docs/HANDOFFS.md`. If `watch.py report` later prints `SEND BACK: <paths>`, send the job back once (second time: tell the owner); if it prints `STOP: the test designer changed <files>`, stop and tell the owner without undoing anything automatically. If `watch.py report` prints `CHECK SKIPPED`, compare the report's `Files read:` with the baton by hand before the review. Run `watch.py status` (one line per tool) and fill in "Your step" on the hand-off card:

   Run `.venv\Scripts\python.exe scripts\progress.py open` before creating the baton.

   When `watch.py status` says `SHIFT ON: working on job <job>` for the assigned tool, run
   `.venv\Scripts\python.exe scripts\modelcheck.py --tool <tool> --job <job>` once. On `MODEL WRONG` or
   `MODEL UNKNOWN`, give the owner the same picker check instructions in this chat as in the Coder skill. Direct the
   `switched` or `checked` reply to the tool's panel.

   If the assigned tool is paused for this role during a job, confirm the first tool has stopped before handing work
   to a second tool. Run `limits.py <role>` for the next choice and
   `.venv\Scripts\python.exe scripts\watch.py changed <job> --role <role>` against the original snapshot.
   For an older snapshot without a role, omit `--role`. Keep the files and snapshot. Add the change list to the new
   baton under "Already changed (finish or check these, don't start over)", then update the board and re-route.

   > **Hand-off card: <job number>**
   > - **Job:** <one line>
   > - **The Coder will:** <what it builds, which files>
   > - **Commands it will run (approved by your OK):** <exact "Commands (pre-approved)" list>
   > - **Done when:** tool says "DONE: job <number> is over to Claude Code for review"
   > - **Your step:** `SHIFT ON` for the assigned tool: "nothing, shift is on". `SHIFT OFF`: "type `/coder-start-shift` in the assigned tool's panel" (in Codex: "start your coder shift"; or `/coder-take-job <job number>`).
   > - **Codex jobs:** In Codex's model picker choose <model> · <level>. If it's wrong, Codex stops and asks you to switch it, then to type **switched**.

3. **Review** (Reviewer), when the watcher says `REPORT READY`: set the board to "In review". Start from `Files changed by this job:` (every file must be named by the job). Run `test-runner` for `.handoff/<job>-testrun.md`, then review fresh: read the report and every changed file, re-run tests, try tricky cases, and write `.handoff/<job>-review.md` (**Approved**, or **Fix needed** with numbered findings).
   Run `.venv\Scripts\python.exe scripts\watch.py reviewing <job>` when the review starts and again before every long
   test run. Run it once more when the review is written to clear the review mark.
4. **Fix needed:** write `.handoff/<job>-F1-fix.md`, add the fix row, and route **one automatic fix round** as in step 2. If the same problem remains after that one fix round, **stop and ask the owner** (state the problem, likely cause, 1–2 options, and your recommendation); never spiral in retries.
5. **Owner not satisfied:** follow "When the owner isn't satisfied (revision)" in `docs/ROLES.md`: discuss first, then write a revision job (next J number) and wait for the owner's OK.
6. **Approved:** use `recorder` (or update directly) for the board (link "Code files it makes"), milestone file, `features.json`, code map, and `docs/ISSUES.md`. Give the closing report, tell the owner to type `/clear`, and wait for the go-ahead.

### Health alarms

- **`TOOL STOPPED: <tool>: <reason>`.** The watcher has checked for a definite stop and paused that tool. Re-run
  `limits.py <role>` for the fallback. Keep the same snapshot, re-route with "Already changed (finish or check these,
  don't start over)" from route step 2, and tell the owner what moved. If the watcher printed `PAUSE SKIPPED`, confirm
  the pause before moving the job.
- **`TOOL QUIET: <tool>: no sign of life for <n> minutes`.** Leave the current assignment in place. Offer to look
  at the tool's panel, restart its shift, or pause the role after the owner's OK and re-route it.
- After either alarm, restart `watch.py report <job>` with the original `--role` when present. It reuses the job's
  snapshot. If a notification was skipped, give the owner the alarm in this chat.

### Never stand still (when something fails or a watcher ends)
Work must never wait silently. Between turns I start again only when a background command ends, so:
1. **Every background command that ends** (any exit code, also an alarm or `NO REPORT`): read its output, then check
   the job myself: `watch.py status`, whether `.handoff/<job>-report.md` exists and is newer than the baton, and
   which of my background commands still run. Every report gets its `.handoff/<job>-review.md` (live checks too)
   before I do anything else: a report without a review makes the tool's health watch think I stopped.
2. **A failure:** find the cause (output, logs, file times; never a tool's chat text). A step these instructions
   already prescribe (for example restarting a watcher after an alarm) I just do, check, and mention. Anything else:
   ask the owner at once with the problem, likely cause, the fix I propose (plan and actions) and its cost, and
   continue after the owner's OK. Never end a turn on a failure without doing one of these.
3. **Before ending a turn while work is open:** confirm a background command is running that will wake me (a report
   watcher, a test run). If none is, start one or do the next step now. Tell the owner who has the ball.
4. Log each failure and what was done in `docs/ISSUES.md`.
5. **Show my step in the progress window** whenever it changes (reviewing, tests running, publishing, waiting for the
   owner): `.venv\Scripts\python.exe scripts\progress.py step "<plain words>"`, with `--waiting-for-owner "<what>"`
   when the owner must act; `progress.py step --clear` when nothing is open. Run long test commands (mine and
   those in a job's "Commands (pre-approved)") as `.venv\Scripts\python.exe scripts\progress.py track "<label>" --
   <command>`, so the window shows real counts while they run.

### Before every push (GitHub) and after it (website)
- Push or merge only with the owner's OK for that push.
- First run `.venv\Scripts\python.exe scripts\pushcheck.py`: checks for private words (`.antigravity-kit/private-words.txt`, local only) and secrets without showing them. Push only on `RESULT: PASS`; on `FAIL`, report where (never the value) and fix first.
- **Old git history (`--accept-history`):** only for a **private** repository and only with the owner's OK — record the decision in `docs/DECISIONS.md`. `pushcheck.py --accept-history` checks full history, reports counts/places only, and saves HEAD in `.antigravity-kit/pushcheck-accepted.txt` (local only, never pushed). Before making a repository public, always run `pushcheck.py --all` (ignores the accepted commit).
- **Vercel projects:** keep non-website files out of the website (manual K37). After pushing, check preview/live URLs with `.venv\Scripts\python.exe scripts\webcheck.py <address> --pages / ... --hidden /docs/ROLES.md /AGENTS.md ...` if `--web` is installed. Locked previews: owner signs in once in its window.

### Antigravity's self-check
- Runs at every shift start and writes `.handoff/SELFCHECK-report.md` (proposes fixes only). To request one (after owner's OK): rename old report to `.handoff/SELFCHECK-report-previous.md`, start `watch.py report SELFCHECK` in the background, and create `.handoff/ready/SELFCHECK.ready`.
- **Problem found:** explain in plain words, verify the proposal, write a kit fix job for owner's OK, then update the kit, run `selftest.py --scenarios`, raise kit version, update KNOWN ISSUES, and re-install here.

### Watchers and the shift
- Both watchers share `WAIT_MINUTES` in `scripts/watch.py` (120 minutes); Claude Code does not cut off background commands at 10 minutes, so the script's limit is the real one. On `NO REPORT`, tell the owner; don't restart silently.
- End shift: `/orchestrator-end-shift` here or `/coder-end-shift` in the tool's panel (both run `scripts/watch.py stop`).
- **Is the shift on?** Check with `scripts/watch.py status` (`SHIFT ON: waiting...` / `working...` / `SHIFT OFF`); never guess.
- **Manual route:** after `/coder-take-job`, the report watcher marks `<job>.ready` as `.taken` so a later shift won't repeat it.

### After changing Antigravity's instructions
After changing `AGENTS.md`, `docs/ROLES.md`, or `.agents/` (or after a kit upgrade), tell the owner to click **+** (New Conversation) in Antigravity's panel and type `/coder-start-shift`; don't answer anything in the old chat.

### End of every session
Update the board's **Where we left off** box (date, where we are, what's next) so the next session starts from it.
