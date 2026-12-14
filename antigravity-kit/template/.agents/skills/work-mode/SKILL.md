---
name: work-mode
description: Show or switch the project's work mode (1 Claude Code + Antigravity, 2 Claude Code only, 3 Antigravity only, 4 Codex only). Pick up the project in the working tool's panel in mode 3 or 4. Use ONLY when the owner types /work-mode (with or without a mode).
---

# /work-mode

The owner typed `/work-mode` in this panel, maybe followed by a mode: `1`/`both`, `2`/`claude`, `3`/`antigravity`,
or `4`/`codex`.

1. Read `docs/WORK-MODES.md` and `docs/ROLES.md` completely and follow them exactly. Use `--by "Antigravity"` in
   Antigravity and `--by "Codex"` in Codex.
2. **Nothing after the command:** show the mode (WORK-MODES.md, "show"). For mode 3 or 4, follow point 4 below.
   In mode 1, work only in the role your baton names.
3. **A mode after the command:** switch (WORK-MODES.md, "switch"). Then:
   - **Mode 3 or 4:** follow point 4 below straight away.
   - **Mode 1 or 2:** say in plain words: "Switched to mode <n>. Please type `/work-mode` in the Claude Code chat; Claude
     Code picks up from the board." Then stop working in this project. In mode 1, after `/coder-start-shift`, work only
     in the role your baton names.
4. **In mode 3 or 4, work from the panel for that mode.**
   - **Antigravity in mode 3 or Codex in mode 4:** pick up straight away (WORK-MODES.md, "Picking up"). Read the
     guideline copy (`.antigravity-kit/guideline/CLAUDE-Ansell.md`), the project's goal and plan, the board, the open
     milestone, and the progress. Show the "Welcome back" card in your own words and wait for the owner's OK. Then
     work in **all roles** with the owner in this panel. At the start of each role's step, run
     `.venv\Scripts\python.exe scripts\modelcheck.py --tool <tool> --role <role>` (use `antigravity` or `codex`).
     For a test designer or reviewer, add `--built-by "<model>"` if the builder's model is known. Follow
     "Model check" in `.agents/skills/coder-take-job/SKILL.md`, including `switched` and `checked`, before
     starting the role. On `MODEL WRONG TOOL` or if the expected model is missing, explain the result to the owner
     and stop that role. Plan and wait for the owner's OK, build and test, report, review your work honestly as
     described in `docs/ROLES.md`, and update the board **after every step**.
   - **Antigravity in mode 4 or Codex in mode 3:** say "The work mode is <n> (<name>), so I don't work in this project.
     Type /work-mode to switch." Then stop working in this project.
   - **Every rule of the owner's guideline applies** to the tool working in mode 3 or 4. Work only inside this
     project folder, install nothing into Windows, use plain words for a beginner, wait for the owner's OK on every
     plan, get the owner's OK before pushing or merging (run `scripts\pushcheck.py` first), and keep personal data
     and secrets private.
5. If something is unclear or missing, ask the owner here before acting. Never guess the project's goal.
