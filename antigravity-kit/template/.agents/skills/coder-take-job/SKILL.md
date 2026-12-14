---
name: coder-take-job
description: Coder/role worker (Antigravity or Codex). Take the job the Orchestrator (Claude Code) put in the "Now" box of docs/milestones/README.md, follow its baton role and prompt in docs/prompts/, run its pre-approved commands, and report back. Used by /coder-start-shift for each job, or when the owner types /coder-take-job followed by a job number, e.g. /coder-take-job M1-J1.
---

# /coder-take-job <job number>

You are taking a routed job (Antigravity or Codex). Claude Code is the Orchestrator. The owner supervises **from the
Claude Code chat only**. The model picker check below is the only exception for a question or reply in this panel.
First read `docs/ROLES.md`, `docs/CODER-RULES.md` (especially "Pre-approved commands"), `SUBSCRIPTIONS.md`, and `docs/HANDOFFS.md`, and follow
your role exactly. **If you are Codex: add `--tool codex`** to any `watch.py` command.

## Steps

0. **Work mode.** Run `.venv\Scripts\python.exe scripts\workmode.py show`. Mode 2: say "The work mode is 2 (Claude Code
   only): Claude Code does this job." and stop. Mode 3 or 4: you work in all roles; follow `/work-mode` (the
   `.agents/skills/work-mode/SKILL.md` steps) instead of this one.
1. **Check the job number and baton role.** Open the project board `docs/milestones/README.md` and read the **Now**
   box. The job number must match the job in the Now box. If it doesn't (or no number was given), write that in the
   report under "Doubts or questions" and go to step 8.
   Open the baton `.handoff/ready/<job number>.taken` (or `.ready` on the manual route). Read its `role:` line (an empty
   baton means `builder`), then run `.venv\Scripts\python.exe scripts\modelcheck.py --tool <tool> --job <job>`.
   Use `codex` or `antigravity` for this panel. Apply the model check steps below before any work. On a successful
   check or owner confirmation, open the matching prompt in `docs/prompts/<role>.md` (`test-designer.md`,
   `reviewer.md`, `builder.md`, `signoff.md`, `planner.md`, or `security-check.md`).
2. **Read in full.** Open every path listed under "Read in full" in the baton and the job section linked by the Now
   box, in full. Never open or print any file listed in `docs/KEYS-AND-DATA.md`. If something is unclear, don't guess:
   write your question in the handoff file and go to step 8.
3. **Confirm** in 2 or 3 plain sentences: "I'm taking job <number> as <role>: <what I will do>."
4. **Do the role's work** following `docs/prompts/<role>.md` strictly:
   - `builder`: build only what the job asks, code and tests as named.
   - `test-designer`: edit **only test files** and `.handoff/<job number>-tests.md`.
   - `reviewer`, `signoff`, `security-check`: **never edit any code or test file**; write only the role's handoff file.
   - `planner`: write only `.handoff/<job number>-spec.md`.
5. **Explain** in plain words: what you made or checked, and how it works.
6. **Run the job's pre-approved commands** (under "Commands (pre-approved)" in the baton or job) straight away, without
   asking. Don't run any other command; note it in the report instead.
7. **Write the handoff file** named by `docs/prompts/<role>.md` (and the Now box, e.g. `.handoff/<job number>-report.md`
   for `builder`, `-tests.md` for `test-designer`, `-review.md` for `reviewer`, `-signoff.md` for `signoff`,
   `-security.md` for `security-check`, `-spec.md` for `planner`):
   - Line 1 MUST start with `Files read:` listing every file you opened (including every path under "Read in full").
   - State the job number, your role, and which model and effort you used. Take them from `MODEL OK` or say that
     the owner confirmed the picker when the chat record was unavailable.
   - Include what you did/found (plain words), exact test summary lines, and doubts or questions ("None" if none).
8. **Hand back:** end with **"DONE: job <number> is over to Claude Code for review."** Don't call the work final; the
   Reviewer decides.

## Model check

- **`MODEL OK`.** Go on with the job or role. Use the model and level from this line in your handoff.
- **`MODEL WRONG`.** Before doing any job or role work, end the turn with exactly:
  "Please switch the model picker to **<model> · <level>**, then type **switched**."
  On `switched`, run the same check again. On `MODEL WRONG`, ask again. Start work only after `MODEL OK`.
- **`MODEL WRONG TOOL`.** Put the line under "Doubts or questions" in the handoff and hand back without doing the job.
- **`MODEL UNKNOWN`.**
  - **Antigravity in mode 1 when the reason says `could not be read`:** Claude Code's report watcher runs the same check
    once your shift sign says `working <job>` and writes the result line to `.handoff/<job>-modelcheck.txt`. Wait up to
    60 seconds for `.handoff/<job>-modelcheck.txt` to appear (without running any non-pre-approved command) and read it:
    - `MODEL OK` → go on without asking the owner, and record that model and level in your handoff.
    - `MODEL WRONG` → follow the **`MODEL WRONG`** rule above (ask the owner to switch and type **switched**; on
      `switched`, run `modelcheck.py` again and, if it still says `could not be read`, wait up to 60 seconds for
      `.handoff/<job>-modelcheck.txt` to update to `MODEL OK`).
    - `MODEL WRONG TOOL` → follow the **`MODEL WRONG TOOL`** rule above.
    - No file after 60 seconds, or the file still says `MODEL UNKNOWN` → fall back to the prompt below.
  - **Otherwise (including modes 3 and 4, where Claude Code isn't watching):** use the expected model and level shown
    after the reason in the check's output, or in the baton. End the turn with exactly:
    "I can't read which model this chat uses (<reason>). Please check the model picker shows **<model> · <level>**, switch it if not, then type **checked**."
    On `checked`, go on and record the owner-confirmed model and level. If you had a `MODEL WRONG` for this same job or
    role, require `MODEL OK` before starting work. If you have no expected model, put the line under "Doubts or questions"
    and hand back.

When on shift, keep the same shift number while checking the picker. After handing back, resume with
`watch.py job --shift <number>` (add `--tool codex` in Codex).

Do not edit the project board or any planning file; the Orchestrator keeps them up to date.
