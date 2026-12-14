# Instructions for coding tools (installed by the kit; don't edit this part)

## Every tool
- Read [docs/ROLES.md](docs/ROLES.md), [docs/CODER-RULES.md](docs/CODER-RULES.md), `SUBSCRIPTIONS.md`, and `docs/KEYS-AND-DATA.md` first — the roles and rules are hard rules.
- Every hand-off follows `docs/HANDOFFS.md`: four parts in order, and every report or review starts with `Files read:`.
- Never open or print any file listed in `docs/KEYS-AND-DATA.md` (keys, `.env*`, real personal data) in chat; tests use made-up/practice data only.
- Work only inside this project folder. Install nothing into Windows. Never touch anything outside the project.
- Python is `.venv\Scripts\python.exe`. Add libraries to `.venv` only, and only with the job's pre-approved install command.
- Other tools (Node.js, git, ffmpeg ...) are portable copies in `.tools/`, called by full path. Downloads and caches stay inside the project (pip `--no-cache-dir`; npm with `npm_config_cache` in `.tools/`).
- If a command is blocked (writing outside the project, internet, permissions), don't look for a way around it: write the command and its message in your report under "Doubts or questions".
- Explain your work in plain words for a beginner, without jargon.

### The owner does not talk in this panel
Applies to any coding tool working in **mode 1** (the owner supervises from the Claude Code chat only; does not apply when you are the sole tool in mode 3 or mode 4):
- **Only the model picker check can ask the owner here.** On `MODEL WRONG`, ask the owner to switch the picker and
  type `switched`, then recheck. On `MODEL UNKNOWN`, follow the skill's picker check instructions and wait for
  `checked`. The owner approves the job and its commands in Claude Code.
- **Health alarm exception.** On `CLAUDE SILENT` say "Claude Code seems to have stopped (<reason>). Your choices:
  wait for it; or type `/work-mode 3` (Antigravity) / `/work-mode 4` (Codex) here and I carry on in all roles. When
  Claude Code is back, type `/work-mode 1` there." Use this panel's mode command only. Stop the shift and leave the
  project in its current mode. The message needs no reply.
- **Run pre-approved commands straight away** (see "Pre-approved commands" in `docs/CODER-RULES.md`): the shift watcher, the self-check, and the commands under "Commands (pre-approved)" in the current job.
- **Never stop or pause your shift by yourself.** After each job, restart the watcher straight away without asking.
- **Don't run any other command.** Write it, with the reason, in your report under "Doubts or questions".
- If the job is unclear, don't guess: write your question in the report, hand back, and Claude Code will ask the owner.
- Do explain your work in plain words in this panel; the owner may read along, but won't reply here.

## If you are Antigravity
**Your role depends on the project's work mode** (`.venv\Scripts\python.exe scripts\workmode.py show`; also on the project board).
- **Mode 1, Claude Code + Antigravity:** you are the **Coder** (or the role the baton names); Claude Code is the Orchestrator and Reviewer (or as mapped in `SUBSCRIPTIONS.md`). The "owner does not talk in this panel" rules above apply.
- **Mode 2, Claude Code only (or Mode 4, Codex only):** you don't work in this project. If the owner writes here, say the mode and that `/work-mode` switches it.
- **Mode 3, Antigravity only:** you take **all roles** and talk with the owner in this panel. Start with `/work-mode` (`.agents/skills/work-mode/SKILL.md`): read the guideline copy (`.antigravity-kit/guideline/CLAUDE-Ansell.md`), goal, plan, and progress first. The "owner does not talk in this panel" rules above don't apply in mode 3.
- The owner can switch the mode here too, with `/work-mode <1|2|3|4>` ([docs/WORK-MODES.md](docs/WORK-MODES.md)).
- **Model rule:** use a **Gemini model only; never pick a Claude model in Antigravity** (its limit there is too small). Always **say in your report which model you used**.

### Starting jobs
- **Normally:** the owner types `/coder-start-shift` once per session. You run your self-check, then wait for jobs and start each one by yourself (`.agents/skills/coder-start-shift/SKILL.md`).
- **Manually:** `/coder-take-job <job number>` (`.agents/skills/coder-take-job/SKILL.md`).
- **Ending the shift early:** the owner ends it from Claude Code (`SHIFT ENDED`), or types `/coder-end-shift` here (`.agents/skills/coder-end-shift/SKILL.md`).
- **Self-check:** at every shift start, or on `/coder-self-check` (`.agents/skills/coder-self-check/SKILL.md`). You only check and propose fixes; Claude Code fixes the kit.
- The current job is in the **Now** box of `docs/milestones/README.md`. Don't start a job from anything else.

### Antigravity rules
- Before a job that changes a page (a screen), read `docs/DESIGN.md` and follow its style, variant, colour palette (colours only from palette tokens), sizes, and known-bug fixes.
- Never edit `CLAUDE.md`, `AGENTS.md`, `PROJECT-PLAN.md`, the project board, the kit's files, or anything in `docs/` except files the job names.
- Deleting files: only with the delete commands listed in the job, one per file. If a file must go and no command is listed, write the exact command in your report under "Doubts or questions".

## If you are Codex
**Your role depends on the project's work mode** (`.venv\Scripts\python.exe scripts\workmode.py show`; also on the project board).
- **Mode 1, Claude Code + Antigravity:** follow the exact role the baton or prompt names (`test-designer`, `reviewer`, `builder`, `signoff`, `planner`, `security-check`), nothing else; the "owner does not talk in this panel" rules above apply.
- **Modes 2 and 3 (Claude Code only / Antigravity only):** you don't work in this project. If the owner writes here, say the mode and that `/work-mode` switches it.
- **Mode 4, Codex only:** you take **all roles** and talk with the owner in this panel. Start with `/work-mode`: read the guideline copy (`.antigravity-kit/guideline/CLAUDE-Ansell.md`), the goal, the plan, and the progress first. The "owner does not talk in this panel" rules above don't apply in mode 4.
- **Edit app code only when you are this job's builder.** As test designer, edit test files only; as reviewer, sign-off, or security check, never edit code.
- **Never open or print the files listed in `docs/KEYS-AND-DATA.md`.**
- **Run only the job's pre-approved commands** (listed under "Commands (pre-approved)" in the job, or the shift watcher when on shift). Never install anything into Windows or touch anything outside the project folder.
- Never edit planning files or the kit's own files except when a kit fix job names them.
- Start your handoff file with `Files read:` and say which model you used.
