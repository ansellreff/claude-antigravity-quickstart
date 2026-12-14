# Claude + Antigravity quick start

Everything needed to start and run a project with Claude Code, Google Antigravity and OpenAI Codex inside VS Code,
the way the owner's guideline says: the guideline itself, the start prompt, the manual, the kit, two personal Claude
commands, and a UI/UX style database.

**Versions:** guideline 2.15 (14 Dec 2026: same rules; details of chapters 6, 8, 9 and 10 in 4 detail files `CLAUDE-Ansell-*.md`, read at their moment) · kit 3.1 and manual 3.1 (14 Dec 2026: about a quarter less text re-read with every message, test-run log and claim check, Claude's usage read in the VS Code panel, small progress window; 3.0.1 and 3.0 on 13–14 Dec 2026: three AI plans with one role table and backups, Codex, mode 4, usage, model check, health watch, progress window) · style database 1.3 with colour palettes (11 Dec 2026). What changed in each version: the manual's kit
version log (section 11), the guideline's version line, and the style database's version log (`ui-styles/README.md`).

## What is in here

| File or folder | What it is |
|---|---|
| `CLAUDE-Ansell.md` | The guideline: the rules Claude follows in every project |
| `CLAUDE-Ansell-docs.md`, `-ui.md`, `-security.md`, `-web-checks.md` | The guideline's detail files (chapters 6, 8, 9, 10), read at their moment |
| `START-PROMPT.md` | The start of every project (what `/start-project` runs) |
| `CLAUDE-InitiateClaudeCodeAntigravity.md` | The manual: work modes, setup, daily use, troubleshooting, KNOWN ISSUES |
| `antigravity-kit/` | The kit that each project gets (installer, self-test, the tools' commands, the roles and backups, Claude's helpers) |
| `antigravity-kit/personal-commands/` | The master copies of your Claude commands `/start-project` and `/work-mode` |
| `antigravity-kit/setup_commands.py` | Puts those two commands into Claude Code |
| `ui-styles/` | The UI/UX style database: 12 styles (2020–2026) with pictures, look files and known bugs; a yearly top 10; a demo page. Projects with screens choose a style from it at planning |

## How to use it (every day)
- **New or ongoing project:** open the project folder in VS Code, and in Claude Code type `/start-project`.
- **Choose or switch who works:** `/work-mode 1` (Claude Code leads, with Antigravity and Codex as your plans allow),
  `/work-mode 2` (Claude Code only), `/work-mode 3` (Antigravity only), `/work-mode 4` (Codex only). Type it in Claude
  Code or in the Antigravity or Codex panel. `/work-mode` alone shows the mode.
- **Your plans and usage:** `/subscriptions` changes your AI plans; `/usage` shows how much of each is used.
- Everything else: the manual, `CLAUDE-InitiateClaudeCodeAntigravity.md`.

## Install on a new PC
You need VS Code with the Claude Code and Antigravity extensions (and the Codex extension if you have ChatGPT Plus), and Python (manual, section 2, "What you need
once"). Then:

1. Open this repository on github.com, click the green **Code** button → **Download ZIP**. No sign-in is needed.
2. Unpack the ZIP. Rename the folder inside it (`claude-antigravity-quickstart-main`) to `Ansell Guideline` and put it
   in `D:\Claude Project\`, so it is exactly `D:\Claude Project\Ansell Guideline\`. Use this place: the start prompt
   and the manual name it.
3. In VS Code: **File → Open Folder…** → choose that folder. Then **Terminal → New Terminal**, type this line and press
   Enter:

   ```
   py -3 antigravity-kit\setup_commands.py
   ```

   It shows what it creates, ends with `RESULT: PASS`, and puts `/start-project` and `/work-mode` into Claude Code.
4. If it says **"WARN: your personal Claude settings don't load the guideline yet"**, it prints one line that starts
   with `@`. Copy that line. In VS Code: **File → Open File…**, type `%USERPROFILE%\.claude\CLAUDE.md` and open it
   (if it doesn't exist, create a new file and save it under that name), paste the line on a new line, and save.
5. Check: run `py -3 antigravity-kit\setup_commands.py --check`. It must say `COMMANDS: up to date` and no WARN.
6. Open a project folder in VS Code and type `/start-project` in Claude Code.

## Keeping it up to date
- **On the main PC** Claude keeps this repository up to date by itself: after every kit or guideline change you
  approve, it pushes the change here (after the push check).
- **On another PC:** download the ZIP again, replace the folder, and run step 3 again. Your commands are replaced
  only where they changed; a safety copy of the old ones goes into `.backups\` in this folder.
- Claude's quick check in every project also tells you when your commands are out of date, and the line to run.

## How the kit is changed
Never by hand here. Kit changes are made, tested and reviewed in the kit workshop project, then published to this
folder (manual, section 8).

## Privacy
This repository is public by the owner's choice (checked for personal data before it went public). Every push runs
the push check for private words and secrets first. Private words, safety copies and tools on this PC (`.tools\`,
`.backups\`) are never uploaded, nor the pictures of real products in `ui-styles\private\` (other companies' work,
kept on this PC for comparison only).
