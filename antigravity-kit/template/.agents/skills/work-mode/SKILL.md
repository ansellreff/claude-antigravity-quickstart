---
name: work-mode
description: Show or switch the project's work mode (1 Claude Code + Antigravity, 2 Claude Code only, 3 Antigravity only), and in mode 3 pick up the project and work in all roles. Use ONLY when the owner types /work-mode (with or without a mode).
---

# /work-mode

The owner typed `/work-mode` in this panel, maybe followed by a mode: `1`/`both`, `2`/`claude`, `3`/`antigravity`.

1. Read `docs/WORK-MODES.md` and `docs/ROLES.md` completely and follow them exactly. Your name in the commands is
   `--by "Antigravity"`.
2. **Nothing after the command:** show the mode (WORK-MODES.md, "show"). If the mode is 3: pick up (WORK-MODES.md,
   "Picking up"): read the guideline copy, the project's goal and plan, the board, the open milestone and the
   progress, then show the "Welcome back" card in your own words and wait for the owner's OK.
3. **A mode after the command:** switch (WORK-MODES.md, "switch"). Then:
   - **Mode 3:** pick up straight away, as in point 2. After the owner's OK on your card, work in **all three roles**
     (`docs/ROLES.md`, "Modes 2 and 3"): plan and wait for the owner's OK, build and test, report, review your own work
     honestly, update the board **after every step**.
   - **Mode 1 or 2:** say in plain words: "Switched to mode <n>. Please type `/work-mode` in the Claude Code chat; Claude
     Code picks up from the board." Then stop working in this project (in mode 1 you work only as the Coder again,
     after `/coder-start-shift`).
4. **In mode 3, every rule of the owner's guideline applies to you**, as it does to Claude Code: work only inside this
   project folder, install nothing into Windows, plain words for a beginner, wait for the owner's OK on every plan, no
   push or merge without the owner's OK (run `scripts\pushcheck.py` first), never show personal data or secrets.
5. If something is unclear or missing, ask the owner here before acting. Never guess the project's goal.
