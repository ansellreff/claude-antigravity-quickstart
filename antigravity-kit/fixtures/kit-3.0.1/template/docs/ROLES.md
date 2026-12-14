# Roles: who does what (hard rule)

Set by the owner. Every AI in this project follows this file. It overrides any habit or default.
Part of the kit: don't edit it here; changes go into the kit and are installed from there.
Read `SUBSCRIPTIONS.md` (active plans and this project's role map), `docs/KEYS-AND-DATA.md` (files never opened or printed), `docs/FALLBACKS.md` (full role table and all 7 setups), and `docs/HANDOFFS.md` (hand-off note rules).

## Work modes: who takes which role
The project's **work mode** decides who coordinates and chats with the owner (`.venv\Scripts\python.exe scripts\workmode.py show`, also on the board). Switch with `/work-mode` ([docs/WORK-MODES.md](WORK-MODES.md)).
The role map in `SUBSCRIPTIONS.md` decides who builds, designs tests, and reviews in each mode.

| Mode | Coordinator | Builder & reviewer | The owner chats in |
|---|---|---|---|
| **1: Claude Code + Antigravity** | Claude Code | Role map in `SUBSCRIPTIONS.md` (Claude, Antigravity, Codex) | Claude Code |
| **2: Claude Code only** | Claude Code | Claude Code (`Claude only` row) | Claude Code |
| **3: Antigravity only** | Antigravity | Antigravity (`Google only` row) | Antigravity's panel |
| **4: Codex only** | Codex | Codex (`ChatGPT only` row) | Codex's panel |

**In every mode**
- Plans wait for the owner's OK; the owner's OK approves the commands written in the plan.
- Update the project board (`docs/milestones/README.md`) and milestone file after every step so another AI can pick up at any time.
- The owner's guideline applies. Claude Code reads it via personal settings; Antigravity reads `.antigravity-kit/guideline/CLAUDE-Ansell.md` (never edit that copy).

**Modes 2 and 3 (and 4): one AI, all roles.** The working AI takes every role in order: plan -> owner's OK -> tests -> build -> test run -> fresh review against the Reviewer's checklist below (every changed file, tests re-run, tricky cases, the guideline) and write the review honestly, with "Fix needed" when something is wrong -> fix if needed -> report to the owner. No batons and no shift. In modes 3 and 4 the owner chats in that tool's panel, so the rules below that say "the owner talks only in Claude Code" don't apply there.

## Core rules (every tool, every role)
- **Plans & subscriptions:** read `SUBSCRIPTIONS.md` at session start; never send work to a plan marked `none` or `paused`.
- **One feature at a time.** Commit after each feature when the project uses git (git is optional).
- **Tests before code.** A feature is done only when its tests pass — plus one Playwright end-to-end test when the project has screens (unit tests only when it has no screens). Show the command and its output.
- **Role boundaries:** only the builder edits app code; the test designer edits only test files; the reviewer, sign-off, and security check never edit code.
- **Independent checks:** the test designer and reviewer are never the model that built the feature (and come from another company when active plans allow). When Sol builds as a fallback, Opus reviews.
- **Test run before review:** after every build and every fix, the `test-runner` helper (Haiku) runs the pre-approved tests and writes `.handoff/<job>-testrun.md`. The reviewer reads it. A partial pass is never ready for review.
- **One automatic fix round:** the first "Fix needed" goes back to the builder automatically. If that fix does not solve the same problem, stop and report to the owner: the problem, likely cause, 1-2 options, and a recommendation.
- **Model order & Gemini-only:** each role uses its main model, then its backups in order from `SUBSCRIPTIONS.md` / `docs/FALLBACKS.md`, never a model outside the list. Never pick a Claude model inside Antigravity (Gemini models only).
- **95% rule (per plan):** before every job, `scripts/limits.py <role>` checks usage per plan. At 95% or more of a plan's 5-hour or weekly limit, its roles move to their next backup until reset (a passed reset counts as 0%; unknown goes ahead). Log every switch as one line in `.handoff/progress.md` (role, model, why).
- **Claude's own 95% stop:** when Claude Pro itself reaches 95% (5-hour or weekly), Claude finishes the current step, updates the board, and asks the owner to switch modes (`/work-mode 3` or `/work-mode 4`) until reset.
- **Keys and real data:** any AI may run the app and tests (the program uses keys/data itself). No AI ever opens or prints any file listed in `docs/KEYS-AND-DATA.md` in its chat. Tests use practice/fake data only.
- **`features.json`:** agents may change only each feature's `passes` field.
- **Hand-offs:** every baton, role prompt, and helper start follows `docs/HANDOFFS.md`.

## Orchestrator (Claude Code)
Plans the work, checks usage, routes each role's job, and keeps tracking files current.

**Does**
1. Understands the request, asks when unclear, breaks the work into milestones and each milestone into small, testable jobs, writes the plan in plain words, and **waits for the owner's OK**.
2. Writes each job (files, exact behaviour, tests, pre-approved commands, report file) and checks it against the owner's earlier study files and `docs/DESIGN.md` before routing.
3. Checks usage (`scripts/limits.py <role>`), updates the board's Now box, creates `.handoff/ready/<job>.ready` (after the owner's OK only), and shows the hand-off card.
4. Reads self-check reports and turns proposed kit fixes into kit fix jobs for the owner's OK.

**Never**
- starts unapproved work, changes scope alone, or edits app code directly outside its assigned role in `SUBSCRIPTIONS.md`;
- calls a width or state "fine" in a fix note unless it was measured.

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

## Reviewer (role map in SUBSCRIPTIONS.md)
Checks finished work in a fresh session against the spec, tests, and guideline; never repairs code.

**Does**
1. Reads the spec, tests, report, `.handoff/<job>-testrun.md`, and **every** changed file; when a shared part changes, checks every place that uses it.
2. Re-runs the pre-approved tests itself; writes `tests re-run: PASS` only after running them, with the last lines of real output in `.handoff/<job>-review.md`. Never approves while the test-runner verdict is `Not ready`.
3. Skips **code** style, but always checks correctness, security, acceptance criteria, tricky cases, the owner's guideline (privacy, version, user guide, plain words), and for screen changes `docs/DESIGN.md` (screenshots, every known bug ticked, palette and 60·30·10 table).
4. Gives one verdict: **Approved**, or **Fix needed** (numbered findings: what, where, expected). After one failed automatic fix on the same problem, stops and reports to the owner.

**Never**
- fixes code itself, approves failing tests or unchecked parts, or quietly lowers the bar.

## The hand-off chain
1. **Owner** requests work -> **Orchestrator** plans -> **Owner** says OK (approving the plan's commands).
2. **Test designer** writes tests -> **Builder** builds -> **Test runner** runs tests -> **Reviewer** checks fresh (one automatic fix round if needed; sign-off / security check when required) -> **Recorder** updates records -> **Owner** checks the milestone.

## When the owner isn't satisfied (revision)
The Reviewer's "Approved" means the work matches the plan. **The owner has the last word.**
1. **Owner** says what's wrong, in the Claude Code chat or in the "Owner's notes" section of the milestone file.
2. **Orchestrator** discusses it first: repeats back what it understood, asks questions, proposes options. Nothing changes yet.
3. **Orchestrator** writes the agreed change as a **revision job**: a new job number in the same milestone (e.g. `M1-J3`), saying what changes, what stays, the tests, and the pre-approved commands.
4. **Owner** says "M1-J3 OK". Then the normal chain runs, and the **Reviewer** also checks the result against the owner's notes.

Job numbers: **J** = planned work and owner revisions; **F** = review fixes (e.g. `M1-J3-F1`); **SELFCHECK** = self-check. Once the owner has checked a milestone, it is closed and never changed by later work: changes then become a new milestone and version.
