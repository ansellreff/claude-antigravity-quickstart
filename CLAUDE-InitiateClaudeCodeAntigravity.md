# Claude Code + Antigravity: the manual

**Manual 2.4 · for kit 2.4 · 11 Dec 2026**

How to use Claude Code and Google Antigravity in a project, in one of three **work modes** (both together, Claude
Code only, Antigravity only), how to set it up, how to switch, and what to do when something goes wrong. Your
guideline (`CLAUDE-Ansell.md`, chapter 5) asks for the work mode at the start of every project.

## Contents
1. [What it is](#1-what-it-is), with [Work modes](#work-modes)
2. [What you need once](#2-what-you-need-once)
3. [Quick start](#3-quick-start), with [Two common cases](#two-common-cases) (new folder; existing GitHub + Vercel
   project)
4. [Daily use](#4-daily-use)
5. [Settings and core parts](#5-settings-and-core-parts), with [The style database](#the-style-database)
6. [Antigravity's routine self-check](#6-antigravitys-routine-self-check)
7. [Upgrading and undoing](#7-upgrading-and-undoing)
8. [How the kit itself is changed](#8-how-the-kit-itself-is-changed)
9. [Troubleshooting](#9-troubleshooting)
10. [KNOWN ISSUES](#10-known-issues)
11. [Kit version log](#11-kit-version-log)

---

## 1. What it is

| Role | Who | What it does |
|---|---|---|
| Owner | You | Decide and approve, **only in the Claude Code chat** |
| Orchestrator | Claude Code | Plans the work as milestones and jobs, and hands each job over |
| Coder | Antigravity | Builds exactly what the job says, explains it, runs the job's tests, reports |
| Reviewer | Claude Code | Checks the work and decides: approved, or fix needed |

**How a job travels:**
1. You ask Claude. Claude writes the plan (a milestone file) and waits for your OK.
2. After your OK, Claude puts a small "baton" file in `.handoff/ready/`.
3. Antigravity, on shift, sees the baton within seconds, builds the job live in its panel, runs the commands the job
   lists (your OK already approved them), and writes its report.
4. Claude notices the report by itself, reviews it, runs the tests again and gives a verdict. Fixes go back to
   Antigravity (at most 3 rounds).
5. Claude reports to you. You check, then give the go-ahead for the next milestone.

**When it is worth it:** projects with real code to write and test. For a small document or a one-off question,
Claude alone is simpler.

**What it is not:** Claude can't type into the Antigravity panel (Google offers no way to do that). That is why you
type `/coder-start-shift` once per session; after that, everything passes between them by itself.

### Work modes
The table and the job's journey above are **mode 1**. Every project is in one of three modes:

| Mode | Who works | You chat in | Typical reason |
|---|---|---|---|
| **1: Claude Code + Antigravity** | Claude plans and reviews, Antigravity codes | Claude Code | Both tools have usage left |
| **2: Claude Code only** | Claude plans, codes and reviews | Claude Code | Antigravity's limit is nearly used up |
| **3: Antigravity only** | Antigravity plans, codes and reviews | Antigravity's panel | Claude's limit is nearly used up |

**What stays the same in every mode:** your OK on every plan, the same board and milestone files, the same job
reports and reviews, your guideline, and **progress saved after every step**, so the other AI can always pick up,
even after a sudden stop at a usage limit.

**Switching:** type `/work-mode` followed by `1`, `2` or `3` (or `both`, `claude`, `antigravity`), **in Claude Code or
in Antigravity's panel**. `/work-mode` alone shows the current mode. A switch:
1. checks what is unfinished (a job half-done, a report not yet reviewed) and hands it over;
2. records the new mode (the board shows it, with the last 20 switches kept in `.antigravity-kit/work-mode.json`);
3. ends Antigravity's shift when leaving mode 1;
4. tells you what to type where next.

**Mode 3:** in Antigravity's panel, click **+** and type `/work-mode`. Antigravity reads your guideline (a read-only
copy in the project, made by the kit, only on this PC), the project's goal, plan and progress, and shows a **Welcome
back** card in its own words: the goal, where we are, what's unfinished, what's next. Check it, then say OK. If you
start a new Antigravity chat later, type `/work-mode` there again. To go back: `/work-mode 1` or `/work-mode 2` in
Claude Code (or in Antigravity's panel); Claude then catches up on what Antigravity did.

## 2. What you need once
- **VS Code** with the **Claude Code** extension.
- The **Antigravity** extension (by Google), signed in with your Google account: VS Code → Extensions (the four
  squares on the left) → search "Antigravity" → **Install** → follow its sign-in.
- **Python 3.9 or newer** that works with `py -3` or `python` (already on this PC). Nothing else is installed: each
  project gets its own `.venv`.
- The kit, in `D:\Claude Project\Ansell Guideline\antigravity-kit\` (already there).

## 3. Quick start
In the project's Claude Code chat:
1. **New project:** type `/start-project`; it asks for the work mode, then tells you to type `/work-mode <1|2|3>`.
   **Ongoing project, or later:** type `/work-mode <1|2|3>`. (Old names `/ansell-start-project` and
   `/ansell-add-antigravity` still work for now and lead to these.) The steps below are for mode 1; in mode 2 Claude
   starts working after step 5; in mode 3 you type `/work-mode` in Antigravity's panel after step 5.
2. Claude asks whether the project's GitHub repository is (or will be) **private** or **public**, with a
   recommendation after checking the project for personal or sensitive data. Private: the job reports in `.handoff/`
   are pushed with the code. Public: they stay on this PC.
3. **A website?** Claude proposes the **web check** (installer option `--web`): Claude then checks your pages, the
   Vercel previews and the live site itself, with Playwright and your PC's Edge (nothing installed into Windows).
4. Claude shows a **preview** of what will be added. Read it and say OK. Claude installs it and runs a quick check.
5. **Private words** (projects with git): Claude writes the list **itself** from what it can see (your Windows user
   name, private e-mail and the like) into a file on this PC only; you are never asked to type them, and Claude never
   shows them. It leaves out anything public anyway (your GitHub user name, a contact e-mail you chose to publish).
   The **push check** looks for them and for secrets just before publishing (the commit that will be pushed, every
   push, going online), not at the start, and says only where something was found.
6. Claude gives you **two clicks** in the Antigravity panel: **+** (New Conversation), then type
   `/coder-start-shift`. If the panel shows **"Allow …? Security analysis was inconclusive"** for one of the kit's
   commands, choose **3, "Yes, and always allow"**, then **Submit** (K35). Antigravity runs its self-check, then a
   tiny **handshake job** (`M0-J1`) goes through the whole chain once. When Claude says "The integration is ready",
   it is.

### Two common cases

**Case A: a brand-new, empty project folder**
1. In VS Code: **File → Open Folder…** → choose (or create) the new folder. Open the Claude Code chat.
2. Type `/start-project`. Claude summarises your guideline and asks whether any rule changes for this project.
   Answer.
3. Claude asks for the work mode. Answer (for example **1**), then type `/work-mode 1`.
4. Answer **private or public** (step 2 above), read the preview, say **OK**.
5. In the Antigravity panel: **+**, then `/coder-start-shift`. Wait until Claude says "The integration is ready".
6. Tell Claude what you want built. From here on: plan → your OK → Antigravity builds → Claude reviews.
7. Later, when the project should go to GitHub: Claude checks what would be pushed and recommends private or public;
   pushing happens only with your OK.

**Case B: an existing project already on GitHub (and hosted on Vercel)**
1. Open the project folder in VS Code and the Claude Code chat. Make sure everything is saved and pushed first (Claude
   can check this for you: nothing waiting to be committed).
2. Type `/work-mode 1` (or 2 or 3). Claude looks at the project: GitHub (private or public?), Vercel, files that would
   clash with the kit's files.
3. Claude proposes doing it on a **new branch** (`add-antigravity`), so your live site stays untouched. Say OK.
4. Read the preview. Your app's own files are never changed; only `CLAUDE.md`, `AGENTS.md`, `.gitignore` (and, with
   Vercel, `.vercelignore`) get a marked section. If the preview says **"Vercel may show these project files on your
   website"** (for example `docs/`, `tests/`, `scripts/`), Claude proposes hiding them too (K37). Say OK. Claude
   installs, runs the quick check, and you do the Antigravity clicks (step 6 above); the handshake job runs.
5. Claude runs the **push check** and shows what git would push: no `.venv`, no `.tools`, no names, no secrets.
   Pushing the branch happens **only with your OK**.
6. Vercel builds a **preview** of the branch; its address follows the pattern
   `<project>-git-<branch>-<your Vercel account>.vercel.app` (also shown on GitHub next to the branch). Claude checks it
   with the web check: the site works as before, and the kit's and project's files are not on the web (for example
   `<preview address>/docs/ROLES.md` must say "404 not found"). Vercel **locks previews** behind its sign-in by
   default: you sign in once in the web check's window (guideline chapter 10 has the choices; Google's sign-in is
   refused there, Vercel's "Continue with Email" works).
7. Only then, with your OK: merge the branch on GitHub (Pull request → **Merge**). Vercel puts it live.
8. To go back at any time: Claude runs the installer with `--remove` (after a preview), or you simply don't merge the
   branch.

## 4. Daily use

| What | Who types it | Where |
|---|---|---|
| Start Antigravity's shift (once per session, in a **new** Antigravity conversation) | You | Antigravity panel: `/coder-start-shift` |
| Ask for work, approve a job (`M1-J1 OK`), check a milestone (`M1 checked`) | You | Claude Code chat |
| End Antigravity's shift now | You | Claude Code: `/orchestrator-end-shift`, or Antigravity: `/coder-end-shift` |
| Start one job by hand (only if the shift is off) | You | Antigravity panel: `/coder-take-job <job number>` |
| Ask Antigravity for a self-check | You | Antigravity panel: `/coder-self-check` (it also runs at every shift start) |
| See where the project stands | You | Open `docs/milestones/README.md` (right-click its tab → **Open Preview**) |
| See or switch the work mode | You | Claude Code **or** Antigravity panel: `/work-mode` (show), `/work-mode 1`, `2` or `3` (switch) |
| Work with Antigravity alone (mode 3), also in every new Antigravity chat | You | Antigravity panel: **+**, then `/work-mode` |
| Start a new project | You | Claude Code: `/start-project` |

**Rules that keep it working:**
- In modes 1 and 2: never answer anything in the Antigravity panel; you talk only in Claude Code. In mode 3 you talk
  in Antigravity's panel.
- After any change to Antigravity's instructions (also after a kit upgrade): **+** (New Conversation) in the
  Antigravity panel, then `/coder-start-shift`. An old Antigravity chat keeps the old rules.
- At every session start Claude shows a **Welcome back** card, including **Antigravity health**.

## 5. Settings and core parts

### Settings you can change
All settings live in kit files, so a change made in one project shows up as "a kit file was changed" in the quick
check. **Change them in the kit** (section 8), so every project gets the same value.

| Setting | Where | What it does | Now |
|---|---|---|---|
| `WAIT_MINUTES` | `scripts/watch.py` (kit: `template/scripts/watch.py`) | How long both watchers wait: Antigravity's shift pauses after this long without a job; Claude stops waiting for a report after this long and tells you. For one wait only: add `--minutes N` to the watcher command. | **120** (2 hours; was 60 until 5 Dec 2026) |
| `POLL_SECONDS` | `scripts/watch.py` | How often both watchers look; also how fast "end shift" works | 5 seconds |
| `SELFCHECK_MAX_DAYS` | `scripts/selftest.py` (kit: `selftest.py`) | Claude's quick check warns when Antigravity's last self-check is older than this | 7 days |
| `tested_with_extension` | kit `kit.json` | The Antigravity extension version the kit was tested with; a different version gives a warning and a deeper check | 1.14.0 |
| `kit_version` | kit `kit.json` | The kit's version; raised for every kit change | 2.2 |
| `guideline_file` | kit `kit.json` | Where the installer finds your guideline to copy it for Antigravity | `../CLAUDE-Ansell.md` |
| `ui_styles_dir` | kit `kit.json` | Where the installer finds the style database to copy its text for Antigravity | `../ui-styles` |
| Work mode | the project's `.antigravity-kit/work-mode.json` | Which mode the project is in, since when, set by whom, and the last 20 switches. Change it only with `/work-mode <n>`. | per project |
| `playwright_version` | kit `kit.json` | The Playwright version the web check installs into `.venv` | 1.65.3 |
| `vercel_hint_names` | kit `kit.json` | Project folders and files the installer and quick check warn about on Vercel projects | `docs/`, `tests/`, `test/`, `scripts/`, `archive/`, `data/`, `output/`, `*.py`, `requirements*.txt` |
| Web check | the project's `.antigravity-kit/installed.json` (`"web": true`) | Whether the project has the web check. Added with installer `--web`; kept on upgrades. | per project |
| Private words | the project's `.antigravity-kit/private-words.txt` | The words the push check blocks, one per line. On this PC only, never pushed. | per project |
| `.handoff/` choice | the project's `.antigravity-kit/installed.json` (`"handoff"`) | `private`: job reports and verdicts are pushed with the code. `public`: all of `.handoff/` stays on this PC. Set when the integration is added; switch by asking Claude (installer `--handoff private` or `--handoff public`). | per project |

### Core parts, in plain words

| Part | Where (in a project) | What it does |
|---|---|---|
| The watcher | `scripts/watch.py` | One small Python script for both sides. Antigravity waits for a baton (`job --new-shift` for the first wait of a shift, which clears signals left from an earlier shift and prints a shift number; `job --shift <number>` for every later wait). Only one watcher ever runs: a newer shift or a newer watcher of the same shift makes every older one end by itself, touching nothing (K41). Claude waits for a report (`report <job>`). `status` says whether the shift is on; `stop` ends a running shift (and does nothing if none runs); `end` ends it on the spot after a job. Waiting costs no AI usage, and a briefly locked file never stops it. |
| Changed-file list | `.handoff/snapshots/<job>.json` (while a job runs) | Claude's report watcher notes every file when a job is handed out; at `REPORT READY` it lists what was added, changed or deleted, so Claude sees every change, also outside the job. Never pushed. |
| The push check | `scripts/pushcheck.py` | Before every push, Claude checks what would be uploaded (only what isn't on GitHub yet) for your private words (also in file names) and for secrets (tokens, keys, passwords in addresses), and blocks `.env` and `.tools/`. It says where, never what. |
| The web check | `scripts/webcheck.py` (only with `--web`) | Claude opens your pages, previews and live site with Playwright and your PC's Edge: pages open, links work, hidden addresses give 404, screenshots on phone and PC in light and dark. Its browser profile (your one-time sign-in) stays in `.tools/playwright-profile`, never pushed. No browser is downloaded. |
| Baton files | `.handoff/ready/<job>.ready` | Created by Claude only after your OK. The watcher renames it to `.taken`, so a job never runs twice. After a job started by hand (`/coder-take-job`), Claude's report watcher marks it taken when the report arrives. |
| Shift signal | `.handoff/shift-on` | Kept up to date by Antigravity's watcher: `waiting` or `working <job>`. Claude reads it with `watch.py status` before every hand-off. Never pushed to git. |
| Reports and verdicts | `.handoff/<job>-report.md`, `-review.md`, `-fix.md` | Antigravity's report, Claude's verdict, Claude's fix note. |
| Stop signal | `.handoff/stop-shift` | Written by the end-shift commands, only while a shift runs. A new shift clears an old one, so it can't end a later shift by surprise. |
| Self-check report | `.handoff/SELFCHECK-report.md` | Antigravity's latest self-check (replaced each time). |
| The roles | `docs/ROLES.md` | Who does what, the hard rule both AIs follow, and the commands Antigravity may run without asking. |
| Antigravity's commands | `.agents/skills/coder-*/` | `/coder-start-shift`, `/coder-take-job`, `/coder-end-shift`, `/coder-self-check`. |
| Claude's project command | `.claude/skills/orchestrator-end-shift/` | `/orchestrator-end-shift`. |
| Marked sections | inside `CLAUDE.md`, `AGENTS.md`, `.gitignore`, and `.vercelignore` (Vercel projects only) | The kit's part of these files, between `antigravity-kit:begin` and `antigravity-kit:end` lines. Your own text around them is never touched. The `.vercelignore` part keeps the kit's files, `.venv`, `.tools/` and `.env` out of what Vercel uploads, so they can't be read on your website. Your own lines below it (for example `docs/`, `tests/`) are kept. |
| The record | `.antigravity-kit/installed.json` | What the kit installed, with a fingerprint of each file, so upgrades and undo know exactly what is the kit's; also the `.handoff/` choice. No names or folder paths: it may be pushed. |
| The local record | `.antigravity-kit/local.json` | Only the kit's folder path on this PC (it contains your name). Never pushed. Missing on another PC: the installer recreates it. |
| Safety copies | `.antigravity-kit/backup-<date-time>/` | Made before the installer changes or removes any existing file. |
| The self-test | `scripts/selftest.py` | `--quick`: Claude, every session start, about a second. `--coder`: Antigravity's self-check, up to about 30 seconds. |
| The project board | `docs/milestones/README.md` | The one place for status. Created by the kit only if the project has none. |
| The work-mode tool | `scripts/workmode.py` | `show` prints the mode; `set <1\|2\|3>` records a switch (mode file, the line on the board, and ends the shift when leaving mode 1); `progress` lists unfinished jobs (read only). Used by `/work-mode` on both sides. |
| Work-mode rules | `docs/WORK-MODES.md` | The steps both AIs follow to show, switch and pick up a project. |
| Antigravity's work-mode command | `.agents/skills/work-mode/` | `/work-mode` in Antigravity's panel: show, switch, or (mode 3) read everything and take all three roles. |
| Guideline copy | `.antigravity-kit/guideline/CLAUDE-Ansell.md` | A read-only copy of your guideline for Antigravity (it can't read outside the project). Remade from the master at every install or upgrade; on this PC only, never pushed, never edited. |
| Style database copy | `.antigravity-kit/guideline/ui-styles/` | A read-only copy of the style database's **text** (README, contract template, `styles.json`, `palettes.json`, the entries, the look files) for Antigravity. Never the pictures or your private reference pictures. Kept up to date at every install or upgrade (only files the installer recorded are ever removed); on this PC only, never pushed, never edited. |
| Style contract | `docs/DESIGN.md` (projects with screens) | The project's chosen style and colour palette: sizes and shapes (from the style's look file), colours (from the palette), the 60 · 30 · 10 table, rules, and its known bugs with prevention and a check. Antigravity reads it before every page job; Claude ticks every known bug on the screenshots before approving. |
| Your personal commands | `%USERPROFILE%\.claude\skills\` | `/start-project` and `/work-mode`, available in every project. Their master copies are in the kit (`personal-commands/`); `setup_commands.py` puts them there (below). Claude's quick check says when they are out of date. The old names `/ansell-start-project` and `/ansell-add-antigravity` still lead to them, until the clean finish (M14) removes them. |
| The command setup | kit `setup_commands.py` (in the guideline folder, not in projects) | Copies your two commands from the kit into Claude Code, with the guideline folder filled in: preview (`--dry-run`), a safety copy of anything it replaces (in the guideline folder's `.backups\`), your other commands never touched. `--check` says whether they are up to date. It also tells you the exact line to add if your personal settings don't load the guideline yet (it never changes that file). |
| The repository | GitHub `claude-antigravity-quickstart` (public, your choice) | The guideline folder is this repository: guideline, start prompt, manual, kit, command masters, README with "Install on a new PC". Claude pushes every approved change after the push check (`pushcheck.py --repo <guideline folder> --words <list>`). |

### The style database
Pages made by an AI tend to look flat and bland, and different in every project. So every project with screens
(pages, an app, a dashboard) chooses its look **at planning**, from the style database `ui-styles\` in the guideline
folder (guideline chapter 8):
1. **Choosing:** after the brief, Claude (or Antigravity, in mode 3) recommends **two** of the 12 styles that suit the
   project and shows their pictures (`ui-styles\pictures\`: PC and phone, light and dark, plus a whole page). You
   choose one (and a variant, where the style has them). `/start-project` asks this by itself.
2. **The colour palette** (since kit 2.3): then Claude recommends **two** of the 26 tested palettes and shows their
   pictures (`ui-styles\pictures\palettes\`), or you make your own on `ui-styles\demo\palette-custom.html` (from
   codes, one colour, a picture on your PC, or Adobe Color) and give Claude its palette code. Every colour of the app
   comes from the palette; the style keeps its shapes and effects.
3. **The contract:** Claude writes `docs/DESIGN.md` from `ui-styles\CONTRACT-TEMPLATE.md`: the style's sizes and
   shapes (from its look file `ui-styles\demo\styles\<style>.css`), the palette's colours and its 60 · 30 · 10 table,
   the rules, and the style's **known bugs**, each with its prevention and a check. Contrast is checked before
   anything is built.
4. **Building and review:** Antigravity reads `docs/DESIGN.md` before every page job and uses only the palette's
   colours; Claude compares the screenshots with its checklist, ticks every known bug and checks the colours follow
   the palette. A page isn't done while one of them can happen.

To see the styles, look at the pictures, or ask Claude to open the demo page (`ui-styles\demo\index.html`: a
sample page in every style, with a style picker and light/dark; add `&palette=<code>` to see a palette on it; the
palette chooser is `ui-styles\demo\palettes.html`). Opened by double-click it can't load its style list;
it needs a small local server on `127.0.0.1`, which Claude starts for you. Real products in each style can be saved on your PC only, in
`ui-styles\private\` (never pushed). The database is refreshed every December.

## 6. Antigravity's routine self-check
Google can update the Antigravity extension or its AI at any time. So:
- **Antigravity checks itself** at every shift start (and when you type `/coder-self-check`, or Claude asks for it with
  job `SELFCHECK`): it runs `scripts/selftest.py --coder` (kit files unchanged, a live run of the watcher, the
  extension version), checks its own abilities (it sees its commands, runs approved commands without an approval
  question, can wait in the background), and writes `.handoff/SELFCHECK-report.md`.
- **A new extension version** gives a warning, not a stop: Antigravity reads Google's change notes (the extension's
  own notes are only a link: https://antigravity.google/docs/changelog?tab=extensions&ide=vscode) and looks for
  anything that touches commands, `AGENTS.md`, running commands or approvals.
- **Antigravity only proposes fixes**; it never changes the kit. Claude reads the report at every session start
  (the "Antigravity health" line), checks the proposal, explains it to you, and makes it a kit fix job for your OK
  (section 8).
- **Claude's own quick check** also spots a new extension version, and a self-check older than 7 days, even before
  the shift starts.
- **If an update breaks Antigravity so badly that it can't report** (for example its commands don't load): you notice
  that `/coder-start-shift` does nothing, or Claude's watcher reports `NO REPORT`. Tell Claude; see section 9.

## 7. Upgrading and undoing
- **Upgrade a project to a newer kit:** type `/work-mode` in Claude Code; it notices the older kit and offers the
  upgrade. The preview shows what changes; kit files are replaced, files the new kit dropped are removed, your own
  text stays, the work mode is kept, nothing is doubled, and safety copies are made first. Then start a new Antigravity
  conversation. **Projects on kit 1.x** get mode 1 at the upgrade (what they used before).
- **Undo:** ask Claude to remove the integration. Claude runs the installer with `--remove` (after a `--dry-run`
  preview): only the kit's files and sections go, after a safety copy. Your files, reports, board and `.venv` stay.
  In a git project the safety copies (`.antigravity-kit/backup-*`) are then no longer ignored by git: Claude deletes
  `.antigravity-kit/` with your OK, or you keep it out of your next commit.
- **Switching a repository from private to public:** switching the `.handoff/` choice only hides **new** reports.
  Reports already pushed stay in the repository and its history. Before making a repository public, Claude checks its
  files and history for personal or sensitive data and tells you what to do (for example remove the reports from git,
  or start a fresh public repository).
- **Installer commands** (Claude runs them for you):
  `py -3 "D:\Claude Project\Ansell Guideline\antigravity-kit\install.py" "<project>" [--dry-run] [--remove] [--replace-conflicts] [--handoff private|public] [--web] [--mode 1|2|3]`
  (`--mode` sets the work mode only when the project has none yet.)
- **Upgrading a project that had its own web check** (like the rehearsal's test folder): its `scripts/webcheck.py`
  shows as a conflict; `--replace-conflicts` saves it in a safety copy and puts the kit's version in its place.

## 8. How the kit itself is changed
- **The workshop:** `D:\Claude Project\Claude Pro and Antigravity Integration Test\antigravity-kit\` is the master.
  Antigravity may only work inside the project it is open in, so every kit change is made there, as a normal job
  (plan → your OK → Antigravity → Claude's review).
- **Before publishing:** Claude runs `selftest.py --scenarios` in the workshop (the 30 test scenarios, about
  5 minutes), raises `kit_version` in `kit.json` (and `tested_with_extension` if the change is for a new Antigravity
  version), adds a line to the kit version log (section 11), and adds the problem to KNOWN ISSUES.
- **Publishing:** Claude copies the workshop kit to `D:\Claude Project\Ansell Guideline\antigravity-kit\` (replacing
  changed files, removing files the kit dropped), checks every file matches, and runs the scenarios once more from
  the published copy. The published copy is never edited by hand.
- **After publishing:** if the command masters changed, Claude runs `setup_commands.py` (preview first). Then it
  commits the guideline folder and pushes it to GitHub after the push check passes (your standing OK, D28 in the
  workshop).
- **Projects** pick up the new version with `/work-mode` (it offers the upgrade).

## 9. Troubleshooting

| What you see | What to do |
|---|---|
| Antigravity doesn't start a job (Claude says the baton is still waiting) | Its shift is off (it pauses after 2 hours without a job). In the Antigravity panel: **+**, then `/coder-start-shift`. |
| Antigravity asks you "yes?" or "shall I restart the watcher?" in its panel | Don't answer there. **+** (New Conversation), then `/coder-start-shift`. Tell Claude if it happens again. |
| `/coder-start-shift` isn't offered in the Antigravity panel | **+** (New Conversation) first. Still missing: press `Ctrl+Shift+P`, type **Reload Window**, press Enter, and try again. Check that VS Code has this project's folder open. |
| The quick check warns "your personal commands are out of date" | Run the line it shows (or ask Claude to): it updates `/start-project` and `/work-mode` from the kit, with a safety copy first. |
| On a new PC, `/start-project` or `/work-mode` isn't offered | Follow "Install on a new PC" in the guideline folder's `README.md` (download, `setup_commands.py`, the settings line). |
| The Welcome back card says "Antigravity health: problem found" | Nothing to do yourself: Claude explains the problem and proposes a fix job. |
| The Welcome back card says "Antigravity was updated" | Start the shift as usual; Antigravity does the deeper check, and Claude tells you if anything needs fixing. |
| Claude says "NO REPORT after 120 minutes" | Look at the Antigravity panel and tell Claude what it shows. The job can be restarted by hand with `/coder-take-job <job number>`. |
| Claude says the shift is "working on job …", but no report comes and the Antigravity panel is closed or idle | The Antigravity chat stopped in the middle of a job (K27). In the Antigravity panel: **+**, then `/coder-start-shift`; then tell Claude, who routes the job again. |
| An install is refused: "not saved as UTF-8 text" or "can't be written" | Follow the fix the message prints (K23, K24), then ask Claude to run it again. |
| The Antigravity panel shows **Accept all / Reject all** for changed files | Ignore it or click **Accept all**; never **Reject all** (see K20). Claude's review is the real check. |
| You switched to mode 3, but Antigravity behaves like the Coder only (or waits for a baton) | Its chat started before the switch. **+** (New Conversation), then `/work-mode`. |
| The quick check warns "no guideline copy" or "your guideline copy is out of date" | Ask Claude to run `/work-mode` once: the upgrade remakes the copy. Mode 3 needs it. |
| The quick check warns "no style database copy" or "Style database copy is out of date" | Ask Claude to run `/work-mode` once: the upgrade copies the style database's text again (never the pictures). Mode 3 needs it to choose a style. |
| The install preview lists "Conflicts" | One of your own files sits where the kit wants one. Choose: rename your file, or let the installer keep it in a safety copy and replace it. |

## 10. KNOWN ISSUES
Every problem met so far, so it is solved the same way next time. **New problems are added here** (symptom → cause →
fix), and the kit is fixed when the fix belongs there. Claude has your standing OK to add entries.

| # | Symptom | Cause | Fix |
|---|---|---|---|
| K1 | The Claude Code panel can't send work to the Antigravity panel. | Google offers no way for another program to type into the panel; its only link opens a chat by number. | The shift: you type `/coder-start-shift` once; baton files do the rest. Manual fallback `/coder-take-job`. |
| K2 | Antigravity asks for "yes" before running commands, in its panel. | Its chat didn't know the owner's OK in Claude Code approves the job's commands. | The roles' "Pre-approved commands" list and `AGENTS.md`: run them without asking. New conversation after any rule change. |
| K3 | Antigravity paused its shift by itself, and a waiting job went unseen. | Its chat had started before the rules changed; an Antigravity chat keeps the instructions it read at its start. | Hard rule "the shift never stops by itself". After any rule or kit change: **+**, then `/coder-start-shift`. |
| K4 | Antigravity's watcher stops without "JOB READY", "NO JOB" or "SHIFT ENDED". | The panel may cut off long commands (not confirmed). | Antigravity restarts it once; if it stops early again it pauses, writes it in its self-check report, and says "Please tell Claude Code". |
| K5 | (Prevented, not yet seen) two Antigravity shifts running at once could both see the same baton. | Two Antigravity conversations each started a shift. | The watcher takes a baton by renaming it, which only one can do; the other keeps waiting. Still: one shift at a time. |
| K6 | A shift ended immediately at start. | A stop signal left from an earlier session. | Kit 1.1: a new shift (`job --new-shift`) removes any old stop signal; `stop` writes none when no shift runs (K25, K26). Older rule still holds: signals older than `WAIT_MINUTES` are ignored. |
| K7 | Install refused: "Conflicts". | A file of yours is at a path the kit uses (also a hand-made integration from before the kit). | Rename your file, or `--replace-conflicts` (your file goes into the safety copy first). |
| K8 | Install refused: "a marked section is broken". | A `antigravity-kit:begin` or `:end` line was deleted or doubled. | Restore the file from `.antigravity-kit/backup-*/`, or fix the markers so each appears once, then install again. |
| K9 | Quick check: "Kit files do not match the record". | A kit file was edited or deleted in the project. | Run `/work-mode` (it re-installs the kit; a hand-changed file is saved in a safety copy first). If the change was wanted, make it in the kit workshop. |
| K10 | Quick check or installer: "Antigravity extension was not found". | Extension not installed, or VS Code keeps extensions elsewhere. | Install it (section 2). If it is installed, tell Claude: the check reads `%USERPROFILE%\.vscode\extensions\extensions.json`. |
| K11 | Self-check: "extension version changed". | Google updated the extension. | Antigravity's deeper check; Claude makes a kit fix job if needed, or just records the new "tested with" version. |
| K12 | No Python found. | Neither `py -3` nor `python` works. | Never install into Windows. Ask Claude to set up a portable Python inside the project (`.tools\python\`, unpacked, no installer) and run the kit with it. |
| K13 | `.venv` creation failed during install. | Broken Python, disk, or permissions. | The kit files are already installed and recorded; fix the error shown and run the installer again (it only creates `.venv`). |
| K14 | Old files of an earlier kit were left in the project after an upgrade (found in testing, fixed in kit 1.0). | The installer used to forget files the new kit dropped. | Upgrades now remove them, after a safety copy. |
| K15 | Undo added a line break at the end of `CLAUDE.md` (found in testing, fixed in kit 1.0). | The installer didn't remember exactly what it added. | The record now saves it; undo removes exactly that. |
| K16 | The extension's change notes say nothing. | Its `CHANGELOG.md` only links to Google's website. | The self-check prints the link; Antigravity reads the live page. |
| K17 | (Background route only) a long message to `agy` got cut up, or the next option was taken as the message. | Windows PowerShell 5.1 breaks long quoted text; `agy -p` takes the very next word. | Put the plan in a file; send a short `-p "<message>"` as the last option. The kit doesn't use this route. |
| K18 | (Background route only) `agy` reported success but skipped a command. | Commands it may not run are skipped silently. | Check `denied_actions`; Claude re-runs tests itself. |
| K19 | A Reviewer check of a program that reads hidden keyboard input never finished. | Hidden typing reads straight from the keyboard. | Run such programs only in a real terminal; Claude's probes avoid them. |
| K20 | The Antigravity panel shows "N Files With Changes" with **Accept all / Reject all** after a job. | A built-in review bar of the Antigravity extension (1.14.0), not a question from its AI. The files are already saved on disk; Claude reviews them there. The extension has no setting to switch the bar off (checked: all 13 settings); `antigravity.autoAcceptOnChat` (on by default) accepts leftover changes when the next chat turn starts. | **Ignore it**, or click **Accept all** (it only clears the bar; Claude's review is the real check). **Never click Reject all**: it would undo Antigravity's work in the files. If a later extension version adds a setting to skip the bar, the kit sets it in the project's `.vscode/settings.json`. |
| K21 | (Kit 1.0, fixed in 1.1) In a git project, about 860 files of the `.venv` folder would be committed and pushed. | The kit's `.gitignore` section didn't list `.venv/`, and was only added when the project already used git. | Kit 1.1 lists `.venv/` and `.venv-broken-*/` and always adds the section. **Never install kit 1.0 into a git project.** |
| K22 | (Kit 1.0, fixed in 1.1) After a real install the installer still said "Will create…". | One wording for preview and install. | Preview says "Will…", a real install says what was done. |
| K23 | Install refused: "these files can't be written" (kit 1.0: a Python error and a half-installed project). | A file the kit changes is marked read-only, or another program has it open. | Kit 1.1 checks every file **before** changing anything. Fix: right-click the file → Properties → untick Read-only (or close the other program), then install again. |
| K24 | Install refused: "these files are not saved as UTF-8 text" (kit 1.0 wrongly said "a marked section is broken"). | Your `CLAUDE.md`, `AGENTS.md` or `.gitignore` was saved in an old Windows text format. | Open the file in VS Code, click the encoding in the bottom bar → **Save with Encoding** → **UTF-8**, then install again. |
| K25 | (Found in the live test, fixed in 1.1) `stop` with no shift running left a stop signal; a shift started within 2 hours ended at once. | `stop` didn't know whether a shift was on. | Antigravity's watcher keeps `.handoff/shift-on` up to date; `stop` writes nothing when no shift runs ("NO SHIFT RUNNING"). `/coder-end-shift` in the middle of a job uses `end` after the job. |
| K26 | (Found in the live test, fixed in 1.1) Claude couldn't tell whether Antigravity's shift was on (the list of running programs doesn't show it reliably). | No shift signal. | `watch.py status` (`SHIFT ON: waiting`, `SHIFT ON: working on job …`, `SHIFT OFF`); Claude checks it before every hand-off and tells you only when to type `/coder-start-shift`. |
| K27 | (Known limit) `status` says "working on job …" for up to 2 hours after the Antigravity chat was closed in the middle of a job. | The watcher can't notice that the chat itself is gone. | The report doesn't come; see Troubleshooting. The next `/coder-start-shift` clears the old signal. |
| K28 | (Found in the live test, fixed in 1.1) After a job started by hand (`/coder-take-job`), the next shift handed out the same job again. | Antigravity may not touch job files, so the waiting one stayed. | Claude's report watcher marks exactly that job file taken when the report arrives. |
| K29 | (Found in the live test, fixed in 1.1) The test run (`selftest.py --scenarios`) crashed while tidying up its test folders. | VS Code's Git feature briefly looked into a test git folder; git files are also read-only. | The tidy-up retries for up to 10 seconds; at the end of a run it only warns; at the start it stops with "an old test folder is still in use … wait a minute". The job watcher likewise never stops on a briefly locked file. |
| K30 | (Kit 1.1, fixed in 1.2) Files that may be pushed held the owner's first name (`docs/ROLES.md`) and the guideline folder path (`installed.json`, the `CLAUDE.md` section). | Written in by the kit. | `ROLES.md` says "the project owner"; the manual is named without its path; the kit path lives in `.antigravity-kit/local.json`, never pushed. Projects on 1.1: upgrade. |
| K31 | (Kit 1.1) Every project pushed Antigravity's reports and Claude's verdicts, also public ones. | One fixed rule for `.handoff/`. | Kit 1.2: `--handoff private` (pushed) or `public` (kept on this PC), asked when the integration is added and remembered. Switching later: see section 7. |
| K32 | (Found in planning, fixed in 1.2) On a Vercel site served straight from the project folder, kit files such as `docs/ROLES.md` or job reports could be readable on the web. | Vercel uploads the whole project unless told otherwise. | Vercel projects get a `.vercelignore` section with the kit's files (1.3: also `.tools/` and `.env`). Claude checks the Vercel preview with the web check: `<preview>/docs/ROLES.md` must give "404". Previews are locked by Vercel's sign-in: see Case B, step 6. The project's own files: K37. |
| K33 | (Found by Antigravity's own self-check, fixed in 1.2) A requested self-check (job `SELFCHECK`) warned "Job SELFCHECK was started but has no report yet". | The report is written only after the check. | `--coder` ignores its own running job; `--quick` still warns if a self-check never reported. |
| K34 | Antigravity's self-check says "Kit upgrade check skipped (kit source not found at recorded path)". | Antigravity can only see the project folder, not the guideline folder. Expected. | Nothing to do: Claude's quick check compares the kit version. |
| K35 | (Found in M8, extension 1.14.0) The Antigravity panel shows a pop-up "Allow start shift job watcher? Security analysis was inconclusive" for `.venv\Scripts\python.exe scripts\watch.py job`; the shift waits until you answer. | Not the AI asking (that is K2): Antigravity's own app checks each command, and when its check can't decide, it asks. The kit's instructions can't switch this off, and the extension has no allow-list setting. | Choose **3, "Yes, and always allow '…'"**, then **Submit**: that exact command is never asked again. Do the same for the kit's other fixed commands if they are asked (`watch.py job --new-shift`, `selftest.py --coder`, `watch.py stop`, `watch.py end`). Option 2 lasts only for that chat, and every shift is a new chat. |
| K36 | (Found in the M8 rehearsal) A clean-up job "deleted nothing"; Antigravity's report proposed delete commands instead. | Antigravity's file tools can't delete files, and the job listed no delete commands, so it correctly ran nothing unapproved. | A job that deletes files lists its delete commands, one exact path each, under "Commands (pre-approved)". Already wrong: a fix round with those commands after the owner's OK. |
| K37 | (Found in the M8 rehearsal) On a Vercel site served from the project folder, the project's own files (`docs/DECISIONS.md`, `tests/`, `scripts/`, `requirements.txt`) would be readable on the web. | The kit's `.vercelignore` section lists only the kit's files. | Before the first push, add the project's own non-website folders and files below the kit's section in `.vercelignore` (owner's lines, kept by upgrades). Check them on the Vercel preview: they must give "404". Kit 1.3: the installer's preview and the quick check list them for you. |
| K38 | (Found in the M8 rehearsal) Claude couldn't open a Vercel preview, and signing in with Google inside the web check's window failed: "This browser or app may not be secure". | Vercel locks previews by default; Google refuses sign-ins in a browser a program controls. | Sign in once with Vercel's **Continue with Email** (a code by e-mail) in the web check's window; the sign-in is kept in `.tools/playwright-profile`. Other choices in guideline chapter 10. |
| K39 | (Found in the M8 rehearsal) Antigravity also re-saved a file the job didn't name (an empty file got one empty line). | Probably its editor; harmless here. | Kit 1.3: the changed-file list shows every change after each job; Claude checks each one is named in the job. |
| K40 | (Found upgrading the rehearsal folder to 1.3) `pushcheck.py --all` fails on every commit: "author name / author email: private word N", although every file is clean. | A private word (for example the owner's first name) is part of the GitHub user name, which git puts in every commit's author and committer line (also the `…@users.noreply.github.com` address). The push check has no allow-list. | The owner's GitHub identity is never a private word: leave it out of `private-words.txt` for good (it is public on every commit anyway). **Kit 1.4** warns early, in the push check and the quick check: "private word N is part of your GitHub user name (public anyway). Remove it from the list …" (compared with `user.name`, `user.email` and the GitHub account in the remote address; never shows the word). |
| K41 | (Found after the 1.4 upgrade) `watch.py stop` ended only one shift; `status` still said "SHIFT ON". Several Antigravity watchers were running at once (up to 4), and some were frozen. | Opening a new Antigravity chat (**+**) doesn't stop the old chat's watcher; and the panel can pause a long-running command without ending it, so the chat starts the watcher again while the paused one still exists. A watcher whose chat no longer listens could take a job that is then never done; an old chat with old instructions could take the next job. K5 actually seen. | **Kit 1.5:** one shift, one watcher. `job --new-shift` prints a shift number; later waits use `job --shift <number>`; `.handoff/shift-id` names the current shift and watcher. Every older watcher, also a paused one that wakes up, ends by itself within seconds, before it can take a job or eat the stop signal; a chat with old instructions (plain `job`) ends at once. Upgrading from 1.4 or older: watchers that were already running keep the old code, so Claude ends them with `stop` (one at a time, until `SHIFT OFF`) before the new chat starts; a frozen one (no shift signal, no processor use) doesn't hear `stop`, so Claude closes that exact program (only `watch.py job` processes of this project, by their id). |
| K42 | (Found upgrading the rehearsal folder to 1.5) After the first 1.5 shift, `git status` shows a new file `.handoff/shift-id`, and it is committed and pushed with the next change. | Kit 1.5 added the file, but the kit's `.gitignore` section lists only `.handoff/shift-on` and `.handoff/stop-shift`, not `shift-id`. Harmless: it holds only a random shift number (no names), and `.vercelignore` keeps it off the website (checked: 404). It changes at every shift, so it adds noise to commits. | **Kit 1.6:** the kit's `.gitignore` section lists `.handoff/shift-id` (next to `.handoff/shift-on`). On an upgrade, if git already tracks it, the installer takes it off git's list once (`git rm --cached`; the file stays on the PC) and says "Taken off git's list … Commit this change with the upgrade." (the preview says "Will take off …"). Commit that change with the upgrade. If git can't be run, the installer prints the command to run by hand. **Confirmed** in the rehearsal folder (6 Dec 2026): the preview showed the line; after the upgrade git no longer tracks the file, the next shift wrote it again and git ignores it; quick check, push check and Antigravity's self-check PASS. |
| K43 | (Found in a test copy of a real project, kit 2.3) Antigravity's terminal refuses a job's pre-approved commands ("running scripts is disabled"), although Claude's dry run of the same commands worked. | The commands began with a PowerShell script (`. .\dev.ps1`). Antigravity's terminal blocks PowerShell scripts; Claude's own terminal allows them. And a blocked script doesn't stop the command: it still ends with exit code 0, so a check on the exit code alone misses it. | **Kit 2.4:** a job's commands never depend on a `.ps1` script; they call the project's tools by full path (`.tools\node\node.exe …`, `.venv\Scripts\python.exe …`) (`ROLES.md`). Before showing a plan, Claude runs each command once in `powershell -NoProfile -ExecutionPolicy Restricted -Command "<command>"` (that window only, no setting changes) and counts the words "running scripts is disabled" as a failure even at exit code 0. |
| K44 | (Found in a test copy, kit 2.3) After a PC restart in the middle of a job, nothing happens: Antigravity's shift watcher and Claude's report watcher are both gone, and nothing says so. | Both watchers are ordinary programs; a restart ends them. The report watcher left no sign, so nobody could tell it was gone. | **Kit 2.4:** the report watcher keeps `.handoff/report-watch-<job>` fresh (git-ignored); after 3 minutes without a refresh it counts as gone. `workmode.py progress` then says `<job>: no report watcher running (after a restart?)` and, if the shift is off, `the owner types /coder-start-shift`. At session start Claude restarts the report watcher itself (it reuses its snapshot) and the Welcome back card tells you the one click. |
| K45 | (Found in a test copy, kit 2.3) The push check fails with hundreds of findings in old commits (an old e-mail in author lines, old versions of files) in a project that keeps its old history on purpose and has no GitHub link yet. | With no remote, the push check checks every commit on the branch; there was no way to accept old history. | **Kit 2.4:** `pushcheck.py --accept-history` checks the whole history, shows only counts and places (never a value) and records the newest commit in `.antigravity-kit/pushcheck-accepted.txt` (this PC only, never pushed); later checks cover only newer commits and say how many were skipped. Only **private words** can be accepted: a secret or a forbidden file (`.env` …) in the old history is refused, and must be removed (and the key replaced) first. Only for a **private** repository, with your OK, written in `docs/DECISIONS.md`; accepted commits still go to GitHub with the first push. Before a repository is made public, `--all` always checks everything. |
| K46 | (Found in a test copy of a Python website, kit 2.3) The install preview says Vercel "may show" `server.py`, `requirements.txt` and `scripts/` on the website and advises hiding them in `.vercelignore`. Following that advice would break the site. | The warning assumed a static website. On a Python site (Flask and the like) those files are the website's program, not pages; and the warning ignored `!` lines, so `scripts/*` + `!scripts/env.py` still counted as shown. | **Kit 2.4:** on a Python website (`vercel.json` names a Python framework or runtime, or the project has `api/*.py`) the warning leaves out the files it needs to run (`requirements.txt`, `pyproject.toml`, `.python-version`, `app.py`, `server.py`, `main.py`, `index.py`, `wsgi.py`, `api/`), and it respects `!` lines. Other files (`tests/`, `docs/` …) still get the warning; a static site is unchanged. |

## 11. Kit version log

| Version | Date | What changed |
|---|---|---|
| 2.4 | 11 Dec 2026 | **Lessons from a real ongoing project** (M14, test copy of a real project: 12 of 12 jobs through the whole chain, two PC restarts survived). Private words the guideline 2.13 way: Claude writes and tests the list itself, you never type them, the check runs just before publishing. A job's commands never use `.ps1` scripts, and Claude tests them in a script-blocking window first (K43). After a PC restart, the Welcome back card says which watcher is gone and what to do (K44). The push check can accept old history with private words in a private repository (`--accept-history`, never secrets) (K45). No wrong website advice for Python sites (K46). Four review lessons in `ROLES.md`. 39 scenarios. **Projects on 2.3: upgrade with the installer, then start a new Antigravity conversation.** |
| 2.3 | 10 Dec 2026 | **Colour palettes** (M13): the style database (1.3) has 26 tested palettes (`palettes.json`) and a "make your own" page; Antigravity's copy now includes `palettes.json`; `/start-project` and the mode-3 planning step ask for a palette right after the style; Antigravity uses only the palette's colours, and Claude checks them against its 60 · 30 · 10 table. A new scenario checks that an older guideline folder without palettes still installs. Guideline 2.12. **Projects on 2.2: upgrade with the installer, then start a new Antigravity conversation.** |
| 2.2 | 9 Dec 2026 | **The style database** (M12): `ui-styles\` in the guideline folder: 12 styles (2020–2026), each with origin, references, pictures, a look file and 4–5 known bugs with fixes and checks; a yearly top 10; a demo page; real-product pictures on your PC only. Projects with screens choose a style at planning (`/start-project` asks) and keep it in `docs/DESIGN.md`. The installer copies the database's text for Antigravity (never pictures), and the quick check says when that copy is out of date. Antigravity reads `docs/DESIGN.md` before a page job; Claude ticks every known bug before approving. Guideline 2.11 (chapter 8). 34 test scenarios. **Projects on 2.1: nothing to do now; `/work-mode` offers the upgrade next time.** |
| 2.1 | 7 Dec 2026 | **One repository for the quick start** (M10): the guideline folder is the GitHub repository `claude-antigravity-quickstart` (public, the owner's choice), with a README and "Install on a new PC". Master copies of `/start-project` and `/work-mode` are in the kit (`personal-commands/`); `setup_commands.py` puts them into Claude Code (preview, safety copy, `--check`, the guideline settings line). Claude's quick check warns when your commands are out of date. The push check gets `--repo` and `--words`. Guideline 2.10: repositories are private by default. 30 test scenarios. **Projects on 2.0: nothing to do now; `/work-mode` offers the upgrade next time.** |
| 2.0 | 7 Dec 2026 | **Three work modes** (M9): 1 Claude Code + Antigravity, 2 Claude Code only, 3 Antigravity only. `/work-mode` (in Claude Code and in Antigravity's panel) shows or switches the mode, hands over unfinished work and ends the shift when leaving mode 1; in mode 3 Antigravity reads the guideline copy, the plan and the progress and takes all three roles. New: `scripts/workmode.py`, `docs/WORK-MODES.md`, Antigravity's `/work-mode`, the mode line on the board, a read-only guideline copy for Antigravity (never pushed), installer `--mode`, progress after every step. Personal commands renamed: `/start-project` and `/work-mode` (old names still lead there). 27 test scenarios. **Projects on 1.x: type `/work-mode` (it upgrades them, in mode 1), then start a new Antigravity conversation.** |
| 1.6 | 6 Dec 2026 | K42: `.handoff/shift-id` stays on the PC (in the kit's `.gitignore` section); an upgrade takes an already-committed one off git's list once (the file stays), shown in the preview first. 23 test scenarios. **Projects on 1.5: upgrade with `/ansell-add-antigravity` and commit the change it reports.** |
| 1.5 | 5 Dec 2026 | K41: **one shift, one watcher.** A new shift gets a shift number; an older watcher (an old chat, or a paused one started again) ends by itself and never takes a job; a chat with old instructions ends at once. The speed test of the quick check compares fastest with fastest (this PC's program start alternates between about 0.45 s and 2.3 s). 22 test scenarios. **Projects on 1.4 or older: upgrade with `/ansell-add-antigravity`, then start a new Antigravity conversation.** |
| 1.4 | 5 Dec 2026 | K40: a word that is part of the owner's own GitHub identity is never a private word. The push check and the quick check warn early when the private-words list holds one (by line number only); setup never proposes one. 21 test scenarios. |
| 1.3 | 5 Dec 2026 | From the GitHub + Vercel rehearsal (M8): **push check** (`scripts/pushcheck.py`: private words, also in file names, and secrets, only in what isn't on GitHub yet, never showing them); **changed-file list** after every job; **web check** for website projects (installer `--web`: Playwright in `.venv`, the PC's Edge, no browser download); the installer and the quick check warn when Vercel would show the project's own files; `.vercelignore` also hides `.tools/` and `.env`; jobs that delete files list their delete commands; setup steps include the "always allow" click and Vercel's locked previews. 20 test scenarios. KNOWN ISSUES K35–K39. |
| 1.2 | 5 Dec 2026 | Owner's answers Q1–Q3 (M7): no names or private paths in files that may be pushed (K30); `.handoff/` pushed or kept on this PC per project, `--handoff private|public` (K31); Vercel projects get a `.vercelignore` section (K32); false self-check warning fixed, proposed by Antigravity's own self-check (K33); manual: "Two common cases" (new folder; existing GitHub + Vercel project); 15 test scenarios. Tested with Antigravity extension 1.14.0. **Projects on 1.0 or 1.1: upgrade with `/ansell-add-antigravity`, then start a new Antigravity conversation.** |
| 1.1 | 5 Dec 2026 | From the live system test (M6): `.venv` never pushed to git (K21); clear refusals for read-only and non-UTF-8 files, nothing half-installed (K23, K24); past tense after installing (K22); shift signal and `watch.py status`, no stop trap, `job --new-shift` and `end` (K25–K27); a job started by hand is never handed out again (K28); test tidy-up and watcher robust against briefly locked files (K29); 12 test scenarios. Tested with Antigravity extension 1.14.0. **Projects on 1.0: upgrade with `/ansell-add-antigravity`, then start a new Antigravity conversation.** |
| 1.0 | 5 Dec 2026 | First version: installer (preview, install, safe upgrade, undo, safety copies), self-test (quick check, Antigravity's self-check, 10 test scenarios), Antigravity's 4 commands including the routine self-check, the roles, the project board, watcher time limit 2 hours. Tested with Antigravity extension 1.14.0. |
