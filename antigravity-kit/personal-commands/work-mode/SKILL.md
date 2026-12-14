---
name: work-mode
description: Show or switch the project's work mode (1 Claude Code + Antigravity, 2 Claude Code only, 3 Antigravity only, 4 Codex only), and install or upgrade the owner's kit when the project doesn't have the current one. Only when the owner types /work-mode, with or without a mode.
disable-model-invocation: true
argument-hint: "[1|2|3|4|both|claude|antigravity|codex]"
---

# /work-mode

The owner typed `/work-mode` in **this** project (the folder this Claude session is open in). What came after it:
"$ARGUMENTS" (`1`/`both`, `2`/`claude`, `3`/`antigravity`, `4`/`codex`, or nothing). Talk in plain words.

**Fixed places**
- Kit: `{{GUIDELINE_DIR}}\antigravity-kit\` (never edit it from here)
- Manual with KNOWN ISSUES: `{{GUIDELINE_DIR}}\CLAUDE-InitiateClaudeCodeAntigravity.md`

## 1. Does this project have the current kit?
Read `.antigravity-kit/installed.json` (if there) and `kit_version` in the kit's `kit.json`.
- **No kit, or an older kit version** (also kits before 2.0, which had no work modes): follow
  [setup.md](setup.md) in this command's folder (preview, the owner's OK, install with `--mode`, checks). The mode the
  owner named is the one to install with (nothing named: offer all four modes and recommend one based on the plans
  available, as in setup.md). Then come back to step 2 only if the owner asked for a different mode than the
  project already had.
- **Current kit:** go on.

## 2. Show or switch
Read the project's `docs/WORK-MODES.md` and `docs/ROLES.md`, and follow `docs/WORK-MODES.md` exactly, with
`--by "Claude Code"`:
- **Nothing after the command:** "show".
- **A mode after it:** "switch". Then the "Next, by the new mode" step:
  - **Mode 1:** catch up ("Picking up"), then ask the owner to type `/coder-start-shift` in Antigravity's panel (after
    **+** if that chat worked in mode 3); check with `.venv\Scripts\python.exe scripts\watch.py status` that exactly
    one shift is on.
  - **Mode 2:** catch up, then work in all three roles (`docs/ROLES.md`, "Modes 2 and 3").
  - **Mode 3:** tell the owner: "In Antigravity's panel, click **+** and type `/work-mode`. Antigravity reads your
    guideline and the progress, shows a Welcome back card, and carries on. To come back here, type `/work-mode 1` or
    `/work-mode 2` in this chat." Then stop working on the project.
  - **Mode 4:** tell the owner: "In Codex's panel, start a new chat, choose the model and effort level from the role
    table (`limits.py planner`, normally GPT-6.2 Sol · High), and ask Codex to run the work-mode skill. Codex reads your
    guideline and the progress, shows a Welcome back card, and carries on. To come back here, type `/work-mode 1` or
    `/work-mode 2` in this chat." Then stop working on the project.
- If `workmode.py set` prints a `WARN` (board line not written), fix the board's Now box by hand and say so.

## 3. Record
`docs/DECISIONS.md` needs no line for a switch (the mode history is in `.antigravity-kit/work-mode.json`); a first
setup is recorded by setup.md.
