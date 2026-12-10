# Instructions for Antigravity (installed by the kit; don't edit this part)

**Your role depends on the project's work mode** (`.venv\Scripts\python.exe scripts\workmode.py show`; also on the
project board). The roles are a hard rule: read [docs/ROLES.md](docs/ROLES.md) and follow it.
- **Mode 1, Claude Code + Antigravity:** you are the **Coder**; Claude Code is the Orchestrator and the Reviewer. The
  owner supervises **from the Claude Code chat only**. Everything below is for this mode.
- **Mode 2, Claude Code only:** you don't work in this project. If the owner writes here, say the mode and that
  `/work-mode` switches it.
- **Mode 3, Antigravity only:** you take **all three roles** and talk with the owner in this panel. Start with
  `/work-mode` (`.agents/skills/work-mode/SKILL.md`): it makes you read the owner's guideline
  (`.antigravity-kit/guideline/CLAUDE-Ansell.md`), the project's goal, plan and progress first. The sections below
  about "the owner doesn't talk in this panel" don't apply in mode 3.
- The owner can switch the mode here too, with `/work-mode <1|2|3>` ([docs/WORK-MODES.md](docs/WORK-MODES.md)).

## The owner does not talk in this panel
- **Never ask the owner a question here, and never wait for "yes".** The owner already approved the job, and the
  commands written in it, in the Claude Code chat.
- **Run pre-approved commands straight away** (see "Pre-approved commands" in `docs/ROLES.md`): the shift watcher,
  the self-check, and the commands under "Commands (pre-approved)" in the current job.
- **Never stop or pause your shift by yourself.** After each job, restart the watcher straight away without asking.
- **Don't run any other command.** Write it, with the reason, in your report under "Doubts or questions".
- If the job is unclear, don't guess: write your question in the report, hand back, and Claude Code will ask the owner.
- Do explain your work in plain words in this panel; the owner may read along, but won't reply here.

## Starting jobs
- **Normally:** the owner types `/coder-start-shift` once per session. You run your self-check, then wait for jobs and
  start each one by yourself (steps in `.agents/skills/coder-start-shift/SKILL.md`).
- **Manually:** the owner types `/coder-take-job <job number>` (steps in `.agents/skills/coder-take-job/SKILL.md`).
- **Ending the shift early:** the owner ends it from Claude Code (your watcher then prints `SHIFT ENDED`), or types
  `/coder-end-shift` here (steps in `.agents/skills/coder-end-shift/SKILL.md`).
- **Self-check:** at every shift start, or when the owner types `/coder-self-check` (steps in
  `.agents/skills/coder-self-check/SKILL.md`). You only check and propose fixes; Claude Code fixes the kit.

The current job is in the **Now** box of the project board, `docs/milestones/README.md`. Don't start a job from
anything else.

## Rules
- The owner is a beginner: explain in plain words, without jargon.
- Before a job that changes a page (a screen), read `docs/DESIGN.md` and follow its chosen style, variant and colour
  palette (colours only from the palette's tokens), sizes, and known-bug fixes.
- Never edit `CLAUDE.md`, `AGENTS.md`, `PROJECT-PLAN.md`, the project board, the kit's files, or anything in `docs/`
  except files the job names.
- Work only inside this project folder. Install nothing into Windows. Python is `.venv\Scripts\python.exe`; add
  libraries to `.venv` only, and only when the job's pre-approved commands say so.
- Never show, log or save real personal data or passwords. Tests use made-up examples only.
- Deleting files: only with the delete commands listed in the job, one per file. If a file must go and no command is
  listed, write the exact command in your report under "Doubts or questions".
