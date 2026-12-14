# Claude Code + Antigravity + Codex: the manual

**Manual 3.1 · for kit 3.1 · 14 Dec 2026**

How to use Claude Code, Google Antigravity and OpenAI Codex together in a project, in one of four **work modes**, how
to set it up, how the roles move between your AI plans, how to switch, and what to do when something goes wrong.
Your guideline (`CLAUDE-Ansell.md`, chapter 5) asks for your plans and the work mode at the start of every project.

## Contents
1. [What it is](#1-what-it-is), with [Work modes](#work-modes) and [Roles, plans and backups](#roles-plans-and-backups)
2. [What you need once](#2-what-you-need-once)
3. [Quick start](#3-quick-start), with [Three common cases](#three-common-cases) (new folder; existing GitHub + Vercel
   project; a project built without the kit)
4. [Daily use](#4-daily-use), with [Usage and the 95% rule](#usage-and-the-95-rule), [The model check](#the-model-check),
   [Alarms, pauses and the health watch](#alarms-pauses-and-the-health-watch) and [The progress window](#the-progress-window)
5. [Settings and core parts](#5-settings-and-core-parts), with [The style database](#the-style-database)
6. [The routine self-check](#6-the-routine-self-check)
7. [Upgrading and undoing](#7-upgrading-and-undoing)
8. [How the kit itself is changed](#8-how-the-kit-itself-is-changed)
9. [Troubleshooting](#9-troubleshooting)
10. [KNOWN ISSUES](#10-known-issues)
11. [Kit version log](#11-kit-version-log)

---

## 1. What it is

| Role | Who (mode 1, all three plans) | What it does |
|---|---|---|
| Owner | You | Decide and approve, **only in the Claude Code chat** |
| Orchestrator | Claude Code | Plans the work as milestones and jobs, and hands each job over |
| Coder (builder) | Antigravity, Codex or a Claude helper, as the role table says | Builds exactly what the job says, explains it, runs the job's tests, reports |
| Reviewer | Codex, or a Claude helper | Checks the work and decides: approved, or fix needed |

**How a job travels:**
1. You ask Claude. Claude checks usage, writes the plan (a milestone file) and waits for your OK.
2. After your OK, Claude puts a small "baton" file in `.handoff/ready/`. Its first lines name the **tool**, the
   **role** and the **model** (for example `tool: antigravity`, `role: builder-core`, `model: Gemini 4 Neon (High)`).
3. That tool, on shift in its own panel, sees the baton within seconds, checks that its chat runs the right model,
   builds the job live in its panel, runs the commands the job lists (your OK already approved them), and writes its
   report.
4. Claude notices the report by itself, reviews it (or hands it to the reviewer role), runs the tests again and gives
   a verdict. A fix goes back once automatically; if the same problem stays, Claude stops and asks you.
5. Claude reports to you. You check, then give the go-ahead for the next milestone.

**When it is worth it:** projects with real code to write and test. For a small document or a one-off question,
Claude alone is simpler.

**What it is not:** Claude can't type into the Antigravity or Codex panel (neither company offers a way). That is why
you start each tool's shift yourself, once per session; after that, everything passes between them by itself.

### Work modes
Every project is in one of four modes:

| Mode | Who works | You chat in | Typical reason |
|---|---|---|---|
| **1: Claude Code + Antigravity** (and Codex, when you have ChatGPT Plus) | Claude plans and reviews; the other tools take the roles the role table gives them | Claude Code | More than one plan has usage left |
| **2: Claude Code only** | Claude and its helpers take every role | Claude Code | Only Claude Pro has usage left |
| **3: Antigravity only** | Antigravity takes every role | Antigravity's panel | Only Google AI Pro has usage left |
| **4: Codex only** | Codex takes every role | Codex's panel | Only ChatGPT Plus has usage left |

**What stays the same in every mode:** your OK on every plan, the same board and milestone files, the same job
reports and reviews, your guideline, and **progress saved after every step**, so another AI can always pick up, even
after a sudden stop at a usage limit.

**Switching:** type `/work-mode` followed by `1`, `2`, `3` or `4` (or `both`, `claude`, `antigravity`, `codex`), **in
Claude Code or in the Antigravity or Codex panel**. `/work-mode` alone shows the current mode. A switch:
1. checks what is unfinished (a job half-done, a report not yet reviewed) and hands it over;
2. records the new mode (the board shows it, with the last 20 switches kept in `.antigravity-kit/work-mode.json`);
3. ends the tools' shifts when leaving mode 1;
4. tells you what to type where next.

**Modes 3 and 4:** in that tool's panel, start a new chat and type `/work-mode`. The tool reads your guideline (a
read-only copy in the project, made by the kit, only on this PC), the project's goal, plan and progress, and shows a
**Welcome back** card: the goal, where we are, what's unfinished, what's next. Check it, then say OK. In a new chat
later, type `/work-mode` there again. To go back: `/work-mode 1` or `/work-mode 2` in Claude Code; Claude then catches
up on what the other tool did, and resumes any role pause it no longer needs.

### Roles, plans and backups
Since kit 3.0, one **role table** covers all three companies' models. It lives in each project's
`docs/FALLBACKS.md` (part of the kit); the project's own copy of the matching part is in `SUBSCRIPTIONS.md`.

| Role | Main model (all three plans) | Who it is |
|---|---|---|
| Planner | Opus (High) | Claude Code's main chat, in plan mode |
| Explorer | Haiku (Medium) | Claude's `scout` helper |
| Test designer | GPT Sol (High) | Codex |
| Builder, core logic | Gemini Neon (High) | Antigravity |
| Builder, screens | Sonnet (High) | Claude's `builder` helper |
| Builder, small edits | Gemini Hydrogen (Medium) | Antigravity |
| Reviewer | GPT Sol (High) | Codex |
| Sign-off (big or risky changes) | Opus (High) | Claude's `signoff` helper |
| Security check (before a release) | Gemini Carbon (High) | Antigravity |
| Records | Haiku (Medium) | Claude's `recorder` helper |

- **Every role has two backups**, on other plans where possible (the full table is in `docs/FALLBACKS.md`).
- **The test designer and the reviewer are never the model that built the feature**, and come from another company
  when your plans allow it.
- **Effort is never Low:** High for every role that thinks or judges, Medium for the simple ones (explorer, small
  edits, records). Higher than High only when you ask.
- **Your plans decide the setup.** There are 7 setups, from all three plans down to one plan. With one plan, best to
  weakest: Claude only, Google only, ChatGPT only.
- **Claude's helpers** (10 small files in `.claude/agents/`) each have a fixed model, so cheap work runs on cheap
  models: Haiku searches, runs tests and keeps records; Sonnet builds screens; Opus reviews and signs off. Normal chat
  runs on Sonnet, plans on Opus (`opusplan`). At most 2 helpers run at once.

## 2. What you need once
- **VS Code** with the **Claude Code** extension, signed in with your Claude Pro plan.
- The **Antigravity** extension (by Google), signed in with the Google account that has Google AI Pro:
  VS Code → Extensions (the four squares on the left) → search "Antigravity" → **Install** → follow its sign-in.
- **Only with ChatGPT Plus:** the **Codex** extension (by OpenAI), signed in **with your ChatGPT account** (never an
  API key, which costs money per use): Extensions → search "Codex" → **Install** → **Sign in with ChatGPT**. Keep
  ChatGPT's extra credits off. The kit checks both before every Codex job and refuses otherwise.
- **Python 3.9 or newer** that works with `py -3` or `python`. Nothing else is installed: each project gets its own
  `.venv`. The kit only **runs** the programs that came with the Antigravity and Codex extensions; it never installs
  or updates them.
- The kit, in `D:\Claude Project\Ansell Guideline\antigravity-kit\`.

## 3. Quick start
In the project's Claude Code chat:
1. **New project:** type `/start-project`. It first shows your last-known plans and asks **"Are these still your
   plans?"**, then your guideline check, then the work mode (it recommends one from your plans) and tells you to type
   `/work-mode <1|2|3|4>`. **Ongoing project, or later:** type `/work-mode <1|2|3|4>`. The steps below are for mode
   1; in mode 2 Claude starts working after step 6; in modes 3 and 4 you type `/work-mode` in that tool's panel after
   step 6.
2. Claude asks whether the project's GitHub repository is (or will be) **private** or **public**, with a
   recommendation after checking the project for personal or sensitive data. Private: the job reports in `.handoff/`
   are pushed with the code. Public: they stay on this PC.
3. **A website?** Claude proposes the **web check** (installer option `--web`): Claude then checks your pages, the
   Vercel previews and the live site itself, with Playwright and your PC's Edge (nothing installed into Windows).
4. **Keys and data:** Claude lists the places no AI may open or print (`.env` files, key files, folders with your
   real data) in `docs/KEYS-AND-DATA.md` and shows you the list once. Confirm or correct it. Any AI may still run the
   app and its tests; the programs use the keys themselves.
5. Claude shows a **preview** of what will be added. It includes the merged Claude settings (model, the 2-helper
   limit, the usage status line) and names any setting of yours it leaves alone, as a question. Read it and say OK.
   Claude installs it and runs a quick check.
6. **Private words** (projects with git): Claude writes the list **itself** from what it can see (your Windows user
   name, private e-mail and the like) into a file on this PC only; you are never asked to type them, and Claude never
   shows them. It leaves out anything public anyway (your GitHub user name, a contact e-mail you chose to publish).
   The **push check** looks for them and for secrets just before publishing, and says only where something was found.
7. **Start the shifts** (Claude tells you which tools the project's roles need):
   - **Antigravity:** in its panel, set the model picker to the model the hand-off card names, click **+** (New
     Conversation), type `/coder-start-shift`. If the panel shows **"Allow …? Security analysis was inconclusive"**
     for one of the kit's commands, choose **3, "Yes, and always allow"**, then **Submit** (K35).
   - **Codex:** in its panel, start a new chat, set the model picker to the model and level the card names (for
     example **GPT Sol · High**), and type `$coder-start-shift` (Codex calls the kit's commands with `$`; typing `$`
     shows the list). The words `start your coder shift` also work. The first time, Codex may ask once whether to
     trust the project folder: trust it (K52).
   Each tool runs its self-check, then a tiny **handshake job** (`M0-J1`) goes through the whole chain once. When
   Claude says "The integration is ready", it is.
8. **Usage at the bottom of the chat:** after Claude's next reply, the Claude Code status line shows your Claude Pro
   usage (for example `5h 42% · week 18%`). `/usage` shows all three plans at any time.

### Three common cases

**Case A: a brand-new, empty project folder**
1. In VS Code: **File → Open Folder…** → choose (or create) the new folder. Open the Claude Code chat.
2. Type `/start-project`. Answer "Are these still your plans?". Claude summarises your guideline and asks whether any
   rule changes for this project. Answer.
3. Claude recommends a work mode. Answer (for example **1**), then type `/work-mode 1`.
4. Answer **private or public**, confirm the keys-and-data list, read the preview, say **OK**.
5. Start the shifts Claude names (step 7 above). Wait until Claude says "The integration is ready".
6. Tell Claude what you want built. From here on: plan → your OK → the tools build → review → Claude reports.
7. Later, when the project should go to GitHub: Claude checks what would be pushed and recommends private or public;
   pushing happens only with your OK.

**Case B: an existing project already on GitHub (and hosted on Vercel)**
1. Open the project folder in VS Code and the Claude Code chat. Make sure everything is saved and pushed first (Claude
   can check this for you: nothing waiting to be committed).
2. Type `/work-mode 1` (or 2, 3 or 4). Claude looks at the project: GitHub (private or public?), Vercel, files that
   would clash with the kit's files.
3. Claude proposes doing it on a **new branch** (`add-antigravity`), so your live site stays untouched. Say OK.
4. Read the preview. Your app's own files are never changed; only `CLAUDE.md`, `AGENTS.md`, `.gitignore` (and, with
   Vercel, `.vercelignore`) get a marked section, and `.claude/settings.json` and `.vscode/settings.json` get a few
   keys merged in. If the preview says **"Vercel may show these project files on your website"**, Claude proposes
   hiding them too (K37). Say OK. Claude installs, runs the quick check, and you start the shifts (step 7 above); the
   handshake job runs.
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

**Case C: an ongoing project built without the kit (adoption)**
Type `/start-project`. Claude notices there is no kit yet and, before the mode question:
1. **Restore point:** with git, it checks that everything is committed and works on a new branch
   `kit-adoption-<date>`; without git, it offers local git (recommended), otherwise the installer's safety copy is the
   only restore point, and Claude says so plainly.
2. **Read-only scan:** the `scout` helper (Haiku) writes `docs/PROJECT-SCAN.md`: what the project is, its folders, its
   tests. Nothing is changed.
3. **Your plans**, then the **keys-and-data list**, as in a new project.
4. **Starting test results:** with your OK on the exact commands, Claude runs the project's own tests once and writes
   the result in `.handoff/progress.md`, so later changes can be compared with today.
5. **Missing tracking files** are filled in (`features.json` from the scan, marked as passing only where a test
   proves it; the board, the issues log), keeping your existing goal and plan.
6. Then `/work-mode` installs with the usual preview. Your own helper files, settings and instructions stay; a kit
   file that would clash with one of yours is installed under another name (for example `kit-reviewer.md`) or, if you
   choose, replaces yours after a safety copy. `--remove` later gives every file back exactly as it was.

## 4. Daily use

| What | Who types it | Where |
|---|---|---|
| Start Antigravity's shift (once per session, in a **new** conversation) | You | Antigravity panel: **+**, then `/coder-start-shift` |
| Start Codex's shift (once per session, in a **new** chat, picker set first) | You | Codex panel: `$coder-start-shift` (or the words `start your coder shift`). In Codex every kit command starts with `$` instead of `/`: `$coder-take-job`, `$coder-end-shift`, `$work-mode`, `$progress` |
| Ask for work, approve a job (`M1-J1 OK`), check a milestone (`M1 checked`) | You | Claude Code chat |
| See your usage on all three plans | You | Claude Code: `/usage` (Claude's is also at the bottom of the chat) |
| Change your plans, or pause or resume one role of one tool | You | Claude Code: `/subscriptions` |
| Open the progress window again | You | Claude Code: `/progress` (also in the Antigravity and Codex panels) |
| Answer the model check (only when a tool asks) | You | That tool's panel: switch the picker, then type **switched** (or **checked**) |
| End the shifts now | You | Claude Code: `/orchestrator-end-shift`, or in the tool's panel: `/coder-end-shift` |
| Start one job by hand (only if the shift is off) | You | The tool's panel: `/coder-take-job <job number>` |
| Ask a tool for a self-check | You | The tool's panel: `/coder-self-check` (it also runs at every shift start) |
| See where the project stands | You | The progress window, or `docs/milestones/README.md` (right-click its tab → **Open Preview**) |
| See or switch the work mode | You | Claude Code or a tool's panel: `/work-mode` (show), `/work-mode 1` … `4` (switch) |
| Start a new project | You | Claude Code: `/start-project` |

**Rules that keep it working:**
- In modes 1 and 2 you talk only in Claude Code. The **only** exceptions: a tool asks you to switch its model picker
  (type **switched** or **checked**), and a tool tells you Claude Code seems to have stopped (no answer needed). In
  modes 3 and 4 you talk in that tool's panel.
- After any change to the tools' instructions (also after a kit upgrade): a **new** conversation or chat in the
  tool's panel, then start the shift again. An old chat keeps the old rules.
- At every session start Claude shows a **Welcome back** card, including a **Usage** line, any paused roles, and the
  tools' health.

### Usage and the 95% rule
- **Before every job**, Claude reads the usage of the plan the role needs (`scripts/limits.py <role>`). The readings
  cost no AI usage, except Claude's, which costs one very small Haiku request: Claude's comes from a short background run of the Claude Code program that came with your VS Code extension (the chat panel can't run the status line; in a terminal the status line works too, and the newer reading wins), Google's from the Antigravity extension's own program
  (`agy usage`), ChatGPT's from the Codex extension's own program. A reading less than 5 minutes old (Claude's: 10 minutes) is reused; Claude's is never taken from 95% until the reset, and never while extra usage is in use (you get a warning: switch extra usage off on claude.ai); a
  reading that takes over 30 seconds is given up ("unknown").
- **At 95%** of a plan's 5-hour or weekly window, that plan's roles move to their next backup until the reset, and the
  switch is logged in `.handoff/progress.md`. After the reset, they move back by themselves.
- **"Unknown" means go ahead:** a reading that can't be taken never stops work.
- **At 95% of Claude Pro itself**, Claude finishes the current step, updates the board and asks you to switch modes
  (for example `/work-mode 3`).
- **A plan that looks inactive** (Codex not on Plus or signed out, Antigravity signed out, no Claude reading for 24
  hours) is reported in the Usage line, and Claude asks you to run `/subscriptions`. Nothing is switched off without
  you; until then that plan's roles use their backups.
- **Plans are checked again** after 30 days: `/start-project` or the Welcome back card asks "Are these still your
  plans?".

### The model check
A program can't change a chat panel's model picker, and the picker wins over the project's settings (K47). So before
every job, the tool runs `scripts/modelcheck.py`, which reads its own chat's record (only the model and level, nothing
else) and compares it with the baton's `model:` line:
- **OK:** it starts.
- **Wrong model or level:** it stops before doing anything and asks: "Please switch the model picker to **<model> ·
  <level>**, then type **switched**." Switch the picker in that panel and type **switched**; it checks again and
  starts.
- **Can't read it:** it asks you to look at the picker yourself and type **checked**.
- **The job is for the other tool:** it doesn't do it, and hands it back with the reason.
In mode 1 Claude checks once more when the job starts, and tells you here if something is wrong. **Antigravity can't
read its own chat record** from inside its protected box (K64), so in mode 1 Claude's report watcher (outside the box)
does the check for it and leaves the answer in `.handoff/<job>-modelcheck.txt`; Antigravity goes on without asking
you, unless the model is wrong. In modes 3 and 4 it still asks you to type **checked**. A Codex shift is one long turn,
so set Codex's picker **before** you type `$coder-start-shift`.

### Alarms, pauses and the health watch
The tools watch each other while a job runs. Every alarm comes as a line in the chat or panel, in the progress
window, and as a quiet Windows pop-up (no sound, no buttons, at most once per alarm).

| Alarm | When | What happens |
|---|---|---|
| **Tool stopped** | A tool is at 100% of a window, signed out, or its plan is off, mid-job | Its roles are paused by themselves until its reset; Claude moves the job to the backup with an "Already changed" list (nothing lost, nothing done twice) and tells you |
| **Tool quiet** | No sign of life from a tool for 20 minutes (a long test run counts as alive) | Nothing moves by itself. Claude gives you the choices: look at its panel, restart its shift, or pause the role and move the job |
| **Claude Code seems to have stopped** | A report has waited 10 minutes and Claude shows no sign of life (45 minutes while Claude marks a long review) | The tool says so in its panel, with the reason (for example "usage at 100%, back at 16:40"), and offers `/work-mode 3` or `4` there. It never switches by itself. When Claude is back: `/work-mode 1` in Claude Code |

**Pausing one role by hand:** `/subscriptions` → "pause a role". A pause covers one role (or all) of one tool, until a
date and time, or until the tool is back. Every other role keeps that tool: pausing Antigravity's coding keeps its
security check. The Welcome back card and `/usage` list every running pause; it ends by itself at its time.

### The progress window
A small window that **opens by itself when work starts** and **updates by itself** within about a second of any
change ("Updated <n> s ago" shows it is live; "Reconnecting…" with greyed cards if the connection drops). It shows
**only real progress**, no guesses:
- **Now:** whoever really has the work: the tool while it builds, **Claude Code** after the hand-back (waiting for
  review, reviewing), with each phase's real time and Claude's current step. When a job is finished and the next one
  is handed out, it moves to the next job by itself. A test run shows live counts ("Scenarios: 23 passed, 0 failed").
- **Waiting for you:** a line at the top with exactly what you need to do, and a **Copy** button.
- **Activity today:** a feed of real events, newest first (job taken, report in, review started, verdict, Claude's
  steps, test runs, alarms).
- **Finished** (the last 5, "Show all"), **Upcoming** (every step still open, Claude's included), and the three tools
  (shift, usage, pauses, alarms; "Last active" only while a tool's shift is on).
- **Click any job** to see its own timeline, the files changed during it, the first line of its report and the review's
  verdict.
- Close it any time; `/progress` reopens it. Nothing stays running: its little server stops 15 minutes after the
  window is closed.
- It runs only on this PC (`127.0.0.1`), shows no paths, user names or e-mail addresses, and changes no file.
- It follows your PC's light or dark setting.
- Its Edge window starts with Edge's own background downloads switched off, so its folder stays small (about 20 MB;
  K71).

## 5. Settings and core parts

### Settings you can change
Kit settings live in kit files, so a change made in one project shows up as "a kit file was changed" in the quick
check. **Change them in the kit** (section 8), so every project gets the same value. Project settings are yours.

| Setting | Where | What it does | Now |
|---|---|---|---|
| `WAIT_MINUTES` | `scripts/watch.py` | How long the watchers wait: a shift pauses after this long without a job; Claude stops waiting for a report after this long and tells you. For one wait only: `--minutes N`. | **120** (2 hours) |
| `POLL_SECONDS` | `scripts/watch.py` | How often the watchers look; also how fast "end shift" works | 5 seconds |
| `CLAUDE_SILENT_MINUTES` · `REVIEW_MARK_MINUTES` · `TOOL_QUIET_MINUTES` | `scripts/watch.py` | When the health watch raises "Claude seems to have stopped" (normally, and during a marked review) and "tool quiet" | 10 · 45 · 20 minutes |
| `LIMIT_THRESHOLD` | `scripts/limits.py` | When a plan's roles move to their backups | 95% |
| `PLANS_RECHECK_DAYS` | `scripts/limits.py` | When you are asked to confirm your plans again | 30 days |
| Port range, idle stop | `scripts/progress.py` (`PORTS`, `IDLE_SECONDS`) | Where the progress window's server listens (this PC only), and when it stops after the window closes | 8760–8799 · 15 minutes |
| `SELFCHECK_MAX_DAYS` | kit `selftest.py` | Claude's quick check warns when the last self-check is older than this | 7 days |
| `tested_with_extension` | kit `kit.json` | The Antigravity extension version the kit was tested with; a different version gives a warning and a deeper check | 1.14.0 |
| `kit_version` | kit `kit.json` | The kit's version; raised for every kit change | 3.1 |
| `guideline_file` · `ui_styles_dir` | kit `kit.json` | Where the installer finds your guideline and the style database to copy their text for the tools | `../CLAUDE-Ansell.md` · `../ui-styles` |
| `playwright_version` | kit `kit.json` | The Playwright version the web check installs into `.venv` | 1.65.3 |
| `vercel_hint_names` | kit `kit.json` | Project folders and files the installer and quick check warn about on Vercel projects | `docs/`, `tests/`, `test/`, `scripts/`, `archive/`, `data/`, `output/`, `*.py`, `requirements*.txt` |
| Your plans and the role map | the project's `SUBSCRIPTIONS.md` | Which plans are active, none or paused; the role map for them; the paused roles. Change it only with `/subscriptions`. | per project |
| Keys and data | the project's `docs/KEYS-AND-DATA.md` | The places no AI opens or prints. The quick check warns when a new file of that kind appears. | per project |
| Claude settings | the project's `.claude/settings.json` | The kit adds only `"model": "opusplan"`, at most 2 helpers at once, and the usage status line, and records exactly what it added. Your own keys, and any kit key you later change, stay yours. | per project |
| Codex settings | the project's `.codex/config.toml` | Never ask for approval; write only inside the project; internet on (for `.venv` installs). Applies to Codex's background program; in the panel, the picker and "Agent" mode decide (K47). Never "full access". | per project |
| VS Code settings | the project's `.vscode/settings.json` | Two keys so local links open inside VS Code, beside the chat | per project |
| Work mode | the project's `.antigravity-kit/work-mode.json` | Which mode, since when, by whom, the last 20 switches. Change it only with `/work-mode <n>`. | per project |
| Web check | the project's `.antigravity-kit/installed.json` (`"web": true`) | Whether the project has the web check. Added with installer `--web`; kept on upgrades. | per project |
| Private words | the project's `.antigravity-kit/private-words.txt` | The words the push check blocks, one per line. On this PC only, never pushed. | per project |
| `.handoff/` choice | the project's `.antigravity-kit/installed.json` (`"handoff"`) | `private`: job reports and verdicts are pushed with the code. `public`: all of `.handoff/` stays on this PC. Switch by asking Claude (installer `--handoff private` or `--handoff public`). | per project |

### Core parts, in plain words

| Part | Where (in a project) | What it does |
|---|---|---|
| The watcher | `scripts/watch.py` | One small script for every side. Each tool waits for its own batons (`job --new-shift` for the first wait of a shift, which prints a shift number; `job --shift <number>` later; Codex adds `--tool codex`). Only one watcher per tool ever runs; an older one ends by itself (K41). Claude waits for a report (`report <job>`, with `--role` when several roles share a job). `status` shows one line per tool; `stop` ends the shifts; `changed <job>` lists what a job changed so far. Waiting costs no AI usage. |
| Batons | `.handoff/ready/<job>.ready` | Created by Claude only after your OK. The first lines name `tool:`, `role:` and `model:`; the rest is the hand-off note (what to read in full, what to write). An empty baton means Antigravity, builder (older projects). The watcher renames it to `.taken`, so a job never runs twice. |
| Hand-off checks | in `watch.py report` | Every "Read in full" file must appear under "Files read:" in the report, or the job is sent back once (`SEND BACK`); a test designer that changed anything but tests is stopped (`STOP`). A note it can't read gives `CHECK SKIPPED`, never a quiet pass. The real test runs since the job started are listed (`RUNS SINCE BATON`); a report that claims a run that isn't in the log gets a warning (`CLAIM CHECK`). |
| Test-run log | `.handoff/runs.log` | Every test run started through `progress.py track`: label, real start and end, result (the newest 200). Never pushed. |
| Changed-file list | `.handoff/snapshots/<job>.json` | Claude's report watcher notes every file when a job is handed out, and lists what was added, changed or deleted at `REPORT READY`. Never pushed. |
| Shift signs | `.handoff/shift-on` (Antigravity), `.handoff/shift-on-codex` (Codex) | `waiting` or `working <job>`, written in one go so a reader never sees half a file. Never pushed. |
| Reports and verdicts | `.handoff/<job>-report.md`, `-review.md`, `-fix.md`, `-tests.md`, `-signoff.md`, `-security.md` | Each role's file. Every report starts with "Files read:". |
| Roles and backups | `docs/ROLES.md`, `docs/CODER-RULES.md`, `docs/FALLBACKS.md`, `docs/HANDOFFS.md`, `docs/prompts/` | The short rules every AI follows; the rules and pre-approved commands for the tool that builds; the full role table and the 7 setups; how hand-off notes are written; one short instruction sheet per role. |
| Moment instructions | `docs/ROUTING.md`, `docs/KIT-CARE.md`, `docs/PUSH.md` | Details Claude reads only at their moment (routing a job; alarms, self-check and shifts; a push), so less text is re-read with every message. Claude's part of `CLAUDE.md` names each moment. The self-test checks that nothing was lost, that every pointer leads to a file, and that Claude's re-read kit text stays under 21 KB. |
| Your plans | `SUBSCRIPTIONS.md` (yours) | Plans, the role map, paused roles. The last-known plans for the next project are kept in the guideline folder's `.tools\subscriptions-last.md` (this PC only). |
| Feature list and progress log | `features.json`, `.handoff/progress.md` (yours) | Which features pass their tests (an AI may change only `passes`); model switches and starting test results (status stays on the board). |
| Keys and data list | `docs/KEYS-AND-DATA.md` (yours) | See section 3, step 4. |
| Usage | `scripts/limits.py`, `scripts/statusline.py`, `/usage` | The readings and the 95% rule; Claude's line at the bottom of the chat (in a terminal); one plain line per plan. Claude's reading in the VS Code panel: a 2-second background run in the empty folder `.tools/usage-probe/`, no chat record kept, only the numbers saved. Readings are saved in `.handoff/limits-*.json` (never pushed). |
| The model check | `scripts/modelcheck.py` | Reads only the model and level from the tool's own chat record; prints OK, WRONG, WRONG TOOL or UNKNOWN, never a path or chat text. |
| The health watch | `scripts/health.py` (used by the watcher) | Reads only file times and the saved usage readings (never another tool's chat), to tell alive, quiet or stopped. A program counts as a sign of life only if that tool started it. |
| The progress window | `scripts/progress.py`, `/progress` | See section 4. Its window profile stays in `.tools/progress-window-profile` (never pushed). |
| Claude's helpers | `.claude/agents/` (10 files) | `scout`, `test-runner`, `test-designer`, `builder`, `builder-light`, `reviewer`, `reviewer-backup`, `signoff`, `security-check`, `recorder`, each with its model and effort. A helper of yours with the same name is never replaced without your choice. |
| The tools' commands | `.agents/skills/` | `/coder-start-shift`, `/coder-take-job`, `/coder-end-shift`, `/coder-self-check`, `/work-mode`, `/progress`. Antigravity and Codex both read them. |
| Claude's project commands | `.claude/skills/` | `/orchestrator-end-shift`, `/usage`, `/subscriptions`, `/progress`. |
| The push check | `scripts/pushcheck.py` | Before every push: your private words (also in file names) and secrets in what would be uploaded; blocks `.env` and `.tools/`. Says where, never what. `--accept-history` and `--all`: see K45. |
| The web check | `scripts/webcheck.py` (only with `--web`) | Opens your pages, previews and live site with Playwright and your PC's Edge: pages open, links work, hidden addresses give 404, screenshots on phone and PC in light and dark. No browser is downloaded. |
| Stop signal | `.handoff/stop-shift` | Written by the end-shift commands only while a shift runs; a new shift clears an old one. |
| Self-check report | `.handoff/SELFCHECK-report.md` | The latest self-check (replaced each time). |
| Marked sections | inside `CLAUDE.md`, `AGENTS.md`, `.gitignore`, and `.vercelignore` (Vercel projects only) | The kit's part of these files, between `antigravity-kit:begin` and `antigravity-kit:end` lines. Your own text around them is never touched. `AGENTS.md`'s part has three parts: every tool, Antigravity, Codex. |
| The record | `.antigravity-kit/installed.json` | What the kit installed, with a fingerprint of each file and each merged setting, so upgrades and undo know exactly what is the kit's. No names or folder paths: it may be pushed. |
| The local record | `.antigravity-kit/local.json` | Only the kit's folder path on this PC. Never pushed. |
| Safety copies | `.antigravity-kit/backup-<date-time>/` | Made before the installer changes or removes any existing file. |
| The self-test | `scripts/selftest.py` | `--quick`: Claude, every session start, about a second. `--coder`: a tool's self-check, up to about 30 seconds. |
| The project board | `docs/milestones/README.md` | The one place for status. Created by the kit only if the project has none. |
| The work-mode tool | `scripts/workmode.py`, `docs/WORK-MODES.md`, `/work-mode` | `show`, `set <1-4>`, `progress` (unfinished jobs, read only); the steps every AI follows to switch and pick up. |
| Guideline and style database copies | `.antigravity-kit/guideline/` | Read-only copies of your guideline (with its detail files `CLAUDE-Ansell-*.md`) and the style database's **text** for the other tools (they can't read outside the project). Remade at every install or upgrade; this PC only, never pushed, never edited. |
| Style contract | `docs/DESIGN.md` (projects with screens) | The project's chosen style and palette, its 60 · 30 · 10 table, rules, and known bugs with prevention and a check. Read before every page job; ticked by the reviewer on the screenshots. |
| Your personal commands | `%USERPROFILE%\.claude\skills\` | `/start-project` and `/work-mode`, in every project. Masters in the kit (`personal-commands/`); `setup_commands.py` puts them there (preview, safety copy, `--check`). |
| The repository | GitHub `claude-antigravity-quickstart` (public, your choice) | The guideline folder: guideline, start prompt, manual, kit, command masters, README with "Install on a new PC". Claude pushes every approved change after the push check. |

### The style database
Pages made by an AI tend to look flat and bland, and different in every project. So every project with screens
(pages, an app, a dashboard) chooses its look **at planning**, from the style database `ui-styles\` in the guideline
folder (guideline chapter 8):
1. **Choosing:** after the brief, Claude (or the working tool, in modes 3 and 4) recommends **two** of the 12 styles
   that suit the project and shows their pictures (`ui-styles\pictures\`: PC and phone, light and dark, plus a whole
   page). You choose one (and a variant, where the style has them). `/start-project` asks this by itself.
2. **The colour palette:** then two of the 26 tested palettes with their pictures (`ui-styles\pictures\palettes\`),
   or your own from `ui-styles\demo\palette-custom.html` (from codes, one colour, a picture on your PC, or Adobe
   Color). Every colour of the app comes from the palette; the style keeps its shapes and effects.
3. **The contract:** Claude writes `docs/DESIGN.md` from `ui-styles\CONTRACT-TEMPLATE.md`: sizes and shapes, the
   palette's colours and its 60 · 30 · 10 table, the rules, and the style's **known bugs**, each with its prevention
   and a check. Contrast is checked before anything is built.
4. **Building and review:** the builder reads `docs/DESIGN.md` before every page job and uses only the palette's
   colours; the reviewer compares the screenshots with its checklist, ticks every known bug and checks the colours.

To see the styles, look at the pictures, or ask Claude to open the demo page (`ui-styles\demo\index.html`, with a
style picker, light/dark, and `&palette=<code>`; the palette chooser is `ui-styles\demo\palettes.html`). It needs a
small local server on `127.0.0.1`, which Claude starts for you. Real products in each style can be saved on your PC
only, in `ui-styles\private\` (never pushed). The database is refreshed every December.

## 6. The routine self-check
Google and OpenAI can update their extensions or AIs at any time. So:
- **Each tool checks itself** at every shift start (and when you type `/coder-self-check`, or Claude asks for it with
  job `SELFCHECK`): it runs `scripts/selftest.py --coder` (kit files unchanged, a live run of the watcher, the
  extension version), checks its own abilities (it sees its commands, runs approved commands without an approval
  question, can wait in the background), and writes `.handoff/SELFCHECK-report.md`.
- **A new Antigravity extension version** gives a warning, not a stop: Antigravity reads Google's change notes
  (https://antigravity.google/docs/changelog?tab=extensions&ide=vscode) for anything that touches commands,
  `AGENTS.md`, running commands or approvals.
- **A tool only proposes fixes**; it never changes the kit. Claude reads the report at every session start (the health
  line), checks the proposal, explains it to you, and makes it a kit fix job for your OK (section 8).
- **Claude's own quick check** also spots a new extension version, and a self-check older than 7 days.
- **If an update breaks a tool so badly that it can't report** (its commands don't load): its shift start does
  nothing, or Claude's watcher reports `NO REPORT`. Tell Claude; see section 9.

## 7. Upgrading and undoing
- **Upgrade a project to a newer kit:** type `/work-mode` in Claude Code; it notices the older kit and offers the
  upgrade. The preview shows what changes; kit files are replaced, files the new kit dropped are removed, your own
  text and settings stay, the work mode is kept, nothing is doubled, and safety copies are made first. Then start a
  new conversation in each tool's panel.
- **From 2.x to 3.0:** the upgrade also asks about your plans (writes `SUBSCRIPTIONS.md`), the keys-and-data list,
  and adds the helpers, the usage status line and the new starter files. Your existing board, plan and reports stay.
- **Undo:** ask Claude to remove the integration. Claude runs the installer with `--remove` (after a `--dry-run`
  preview): only the kit's files, sections and settings go, after a safety copy. Files of yours that the kit replaced
  come back exactly as they were; starter files the kit made and nobody changed are removed; edited ones (your plans,
  progress, features) stay and are listed. Your reports, board and `.venv` stay.
- **Safety-copy folders** (`.antigravity-kit/backup-<date-time>/`): kept after an install or undo so nothing is lost.
  Once you are happy with the result, Claude can delete them for you (one exact folder at a time, with your OK). In a
  git project, after an undo they are no longer ignored by git: delete them or keep them out of your next commit.
- **Switching a repository from private to public:** switching the `.handoff/` choice only hides **new** reports.
  Before making a repository public, Claude checks its files and history for personal or sensitive data and tells you
  what to do (for example remove the reports from git, or start a fresh public repository).
- **Installer commands** (Claude runs them for you):
  `py -3 "D:\Claude Project\Ansell Guideline\antigravity-kit\install.py" "<project>" [--dry-run] [--remove] [--replace-conflicts] [--handoff private|public] [--web] [--mode 1|2|3|4]`
  (`--mode` sets the work mode only when the project has none yet.)
- **Upgrading a project that had its own web check or its own helper files:** they show as conflicts;
  `--replace-conflicts` saves yours in a safety copy and puts the kit's in their place (helpers can instead go in as
  `kit-<name>.md`).

## 8. How the kit itself is changed
- **The workshop:** `D:\Claude Project\Claude Pro and Antigravity Integration Test\antigravity-kit\` is the master.
  The tools may only work inside the project they are open in, so every kit change is made there, as a normal job
  (plan → your OK → a tool builds → Claude's review).
- **Never run usage readings from the kit's template folder** (K58): only from an installed project.
- **Before publishing:** Claude runs `selftest.py --scenarios` in the workshop (67 test scenarios, about 12–27
  minutes depending on how busy the PC is), raises `kit_version` in `kit.json` (and `tested_with_extension` if the
  change is for a new Antigravity version), adds a line to the kit version log (section 11), and adds the problem to
  KNOWN ISSUES.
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
| A tool doesn't start a job (Claude says the baton is still waiting) | Its shift is off (it pauses after 2 hours without a job). Start it again (section 4). The Welcome back card says which tool's shift is needed. |
| A tool asks "Please switch the model picker to … then type switched" | Switch the picker in that panel to exactly that model and level, then type **switched**. "type checked": look at the picker, fix it if needed, type **checked**. |
| A tool asks you anything else ("yes?", "shall I restart the watcher?") | Don't answer there. Start a new conversation or chat in its panel and start the shift again. Tell Claude if it happens again. |
| A tool says "Claude Code seems to have stopped (…)" | Wait for Claude (the reason says why, for example usage back at a given time), or type `/work-mode 3` (Antigravity) or `/work-mode 4` (Codex) in that panel to carry on there. When Claude is back: `/work-mode 1` in Claude Code. |
| Claude says "Tool quiet: … no sign of life for 20 minutes" | Look at that tool's panel. Choose with Claude: wait, restart its shift, or pause the role and move the job. |
| Claude says "Tool stopped: …" and moved a job | Nothing to do: the role is paused until the tool's reset and the backup finishes the job. `/usage` shows the pause. |
| `/coder-start-shift` isn't offered in the Antigravity panel | **+** (New Conversation) first. Still missing: `Ctrl+Shift+P`, type **Reload Window**, Enter, try again. Check that VS Code has this project's folder open. |
| Codex doesn't react to `$coder-start-shift` | New chat in Codex's panel, check this project's folder is open, type `$` and pick `coder-start-shift` from the list (or type the words `start your coder shift`). If Codex asks to trust the folder, trust it (K52). |
| Antigravity's unit-test run shows errors about Edge ("Target page, context or browser has been closed") | Nothing to do: Edge can't start inside Antigravity's box (K65). Claude runs those tests outside it during the review. |
| The Usage line says a plan "looks inactive" | Type `/subscriptions`: it offers "still active", "none" or "paused until …". After working in mode 3 or 4, Claude often looks inactive: choose "still active" (K54). |
| `/usage` says Google or ChatGPT is "unknown" | Work goes on as normal. It usually reads again within 5 minutes (K53). |
| The status line at the bottom of Claude's chat is empty | It fills after Claude's next reply. Still empty: ask Claude to run the quick check. |
| The progress window didn't open, or you closed it | Type `/progress`. If it prints `WINDOW SKIPPED`, open the printed link (it starts with `http://127.0.0.1:`). |
| No Windows pop-up for an alarm | Windows may hold them back (Do not disturb). The message is still in the chat or panel and the progress window (K61). |
| The quick check warns "your personal commands are out of date" | Run the line it shows (or ask Claude to): it updates `/start-project` and `/work-mode` from the kit, with a safety copy first. |
| On a new PC, `/start-project` or `/work-mode` isn't offered | Follow "Install on a new PC" in the guideline folder's `README.md`. |
| The Welcome back card says "health: problem found" | Nothing to do yourself: Claude explains the problem and proposes a fix job. |
| The Welcome back card says "Antigravity was updated" | Start the shift as usual; Antigravity does the deeper check, and Claude tells you if anything needs fixing. |
| Claude says "NO REPORT after 120 minutes" | Look at the tool's panel and tell Claude what it shows. The job can be restarted by hand with `/coder-take-job <job number>`. |
| Claude says the shift is "working on job …", but no report comes and the panel is closed or idle | The tool's chat stopped in the middle of a job (K27). Start the shift again in a new conversation; then tell Claude, who routes the job again. |
| An install is refused: "not saved as UTF-8 text" or "can't be written" | Follow the fix the message prints (K23, K24), then ask Claude to run it again. |
| The Antigravity panel shows **Accept all / Reject all** for changed files | Ignore it or click **Accept all**; never **Reject all** (K20). Claude's review is the real check. |
| You switched to mode 3 or 4, but the tool behaves like the Coder only (or waits for a baton) | Its chat started before the switch. New conversation, then `/work-mode`. |
| The quick check warns "no guideline copy", "out of date", or the same for the style database | Ask Claude to run `/work-mode` once: the upgrade remakes the copies. Modes 3 and 4 need them. |
| The quick check warns about a new file of the keys-and-data kind | Tell Claude whether it holds keys or real data; Claude adds it to `docs/KEYS-AND-DATA.md`. |
| The install preview lists "Conflicts" | One of your own files sits where the kit wants one. Choose: rename yours, install the kit's under another name (helpers), or let the installer keep yours in a safety copy and replace it. |

## 10. KNOWN ISSUES
Every problem met so far, so it is solved the same way next time. **New problems are added here** (symptom → cause →
fix), and the kit is fixed when the fix belongs there. Claude has your standing OK to add entries.

| # | Symptom | Cause | Fix |
|---|---|---|---|
| K1 | The Claude Code panel can't send work to the Antigravity panel. | Google offers no way for another program to type into the panel; its only link opens a chat by number. | The shift: you type `/coder-start-shift` once; baton files do the rest. Manual fallback `/coder-take-job`. The same holds for Codex. |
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
| K20 | The Antigravity panel shows "N Files With Changes" with **Accept all / Reject all** after a job. | A built-in review bar of the Antigravity extension (1.14.0), not a question from its AI. The files are already saved on disk. The extension has no setting to switch the bar off; `antigravity.autoAcceptOnChat` (on by default) accepts leftover changes when the next chat turn starts. | **Ignore it**, or click **Accept all**. **Never click Reject all**: it would undo the work in the files. If a later extension version adds a setting to skip the bar, the kit sets it in the project's `.vscode/settings.json`. |
| K21 | (Kit 1.0, fixed in 1.1) In a git project, about 860 files of the `.venv` folder would be committed and pushed. | The kit's `.gitignore` section didn't list `.venv/`, and was only added when the project already used git. | Kit 1.1 lists `.venv/` and `.venv-broken-*/` and always adds the section. **Never install kit 1.0 into a git project.** |
| K22 | (Kit 1.0, fixed in 1.1) After a real install the installer still said "Will create…". | One wording for preview and install. | Preview says "Will…", a real install says what was done. |
| K23 | Install refused: "these files can't be written" (kit 1.0: a Python error and a half-installed project). | A file the kit changes is marked read-only, or another program has it open. | Kit 1.1 checks every file **before** changing anything. Fix: right-click the file → Properties → untick Read-only (or close the other program), then install again. |
| K24 | Install refused: "these files are not saved as UTF-8 text" (kit 1.0 wrongly said "a marked section is broken"). | Your `CLAUDE.md`, `AGENTS.md` or `.gitignore` was saved in an old Windows text format. | Open the file in VS Code, click the encoding in the bottom bar → **Save with Encoding** → **UTF-8**, then install again. |
| K25 | (Found in the live test, fixed in 1.1) `stop` with no shift running left a stop signal; a shift started within 2 hours ended at once. | `stop` didn't know whether a shift was on. | The watcher keeps the shift sign up to date; `stop` writes nothing when no shift runs ("NO SHIFT RUNNING"). `/coder-end-shift` in the middle of a job uses `end` after the job. |
| K26 | (Found in the live test, fixed in 1.1) Claude couldn't tell whether Antigravity's shift was on (the list of running programs doesn't show it reliably). | No shift signal. | `watch.py status` (`SHIFT ON: waiting`, `SHIFT ON: working on job …`, `SHIFT OFF`, one line per tool since 3.0); Claude checks it before every hand-off and tells you only when to start a shift. |
| K27 | (Known limit) `status` says "working on job …" for up to 2 hours after the tool's chat was closed in the middle of a job. | The watcher can't notice that the chat itself is gone. | The report doesn't come; see Troubleshooting. The next shift start clears the old signal. Since 3.0 the health watch also raises "tool quiet" after 20 minutes. |
| K28 | (Found in the live test, fixed in 1.1) After a job started by hand (`/coder-take-job`), the next shift handed out the same job again. | The tools may not touch job files, so the waiting one stayed. | Claude's report watcher marks exactly that job file taken when the report arrives. |
| K29 | (Found in the live test, fixed in 1.1) The test run (`selftest.py --scenarios`) crashed while tidying up its test folders. | VS Code's Git feature briefly looked into a test git folder; git files are also read-only. | The tidy-up retries for up to 10 seconds; at the end of a run it only warns; at the start it stops with "an old test folder is still in use … wait a minute". The job watcher likewise never stops on a briefly locked file. |
| K30 | (Kit 1.1, fixed in 1.2) Files that may be pushed held the owner's first name (`docs/ROLES.md`) and the guideline folder path (`installed.json`, the `CLAUDE.md` section). | Written in by the kit. | `ROLES.md` says "the project owner"; the manual is named without its path; the kit path lives in `.antigravity-kit/local.json`, never pushed. Projects on 1.1: upgrade. |
| K31 | (Kit 1.1) Every project pushed the job reports and verdicts, also public ones. | One fixed rule for `.handoff/`. | Kit 1.2: `--handoff private` (pushed) or `public` (kept on this PC), asked when the integration is added and remembered. Switching later: see section 7. |
| K32 | (Found in planning, fixed in 1.2) On a Vercel site served straight from the project folder, kit files such as `docs/ROLES.md` or job reports could be readable on the web. | Vercel uploads the whole project unless told otherwise. | Vercel projects get a `.vercelignore` section with the kit's files (1.3: also `.tools/` and `.env`). Claude checks the Vercel preview with the web check: `<preview>/docs/ROLES.md` must give "404". The project's own files: K37. |
| K33 | (Found by Antigravity's own self-check, fixed in 1.2) A requested self-check (job `SELFCHECK`) warned "Job SELFCHECK was started but has no report yet". | The report is written only after the check. | `--coder` ignores its own running job; `--quick` still warns if a self-check never reported. |
| K34 | A tool's self-check says "Kit upgrade check skipped (kit source not found at recorded path)". | The tools can only see the project folder, not the guideline folder. Expected. | Nothing to do: Claude's quick check compares the kit version. |
| K35 | (Found in M8, extension 1.14.0) The Antigravity panel shows a pop-up "Allow start shift job watcher? Security analysis was inconclusive" for `.venv\Scripts\python.exe scripts\watch.py job`; the shift waits until you answer. | Not the AI asking (that is K2): Antigravity's own app checks each command, and when its check can't decide, it asks. The kit's instructions can't switch this off, and the extension has no allow-list setting. | Choose **3, "Yes, and always allow '…'"**, then **Submit**: that exact command is never asked again. Do the same for the kit's other fixed commands if they are asked. Option 2 lasts only for that chat, and every shift is a new chat. |
| K36 | (Found in the M8 rehearsal) A clean-up job "deleted nothing"; Antigravity's report proposed delete commands instead. | Antigravity's file tools can't delete files, and the job listed no delete commands, so it correctly ran nothing unapproved. | A job that deletes files lists its delete commands, one exact path each, under "Commands (pre-approved)". Already wrong: a fix round with those commands after the owner's OK. |
| K37 | (Found in the M8 rehearsal) On a Vercel site served from the project folder, the project's own files (`docs/DECISIONS.md`, `tests/`, `scripts/`, `requirements.txt`) would be readable on the web. | The kit's `.vercelignore` section lists only the kit's files. | Before the first push, add the project's own non-website folders and files below the kit's section in `.vercelignore` (owner's lines, kept by upgrades). Check them on the Vercel preview: they must give "404". Kit 1.3: the installer's preview and the quick check list them for you. |
| K38 | (Found in the M8 rehearsal) Claude couldn't open a Vercel preview, and signing in with Google inside the web check's window failed: "This browser or app may not be secure". | Vercel locks previews by default; Google refuses sign-ins in a browser a program controls. | Sign in once with Vercel's **Continue with Email** (a code by e-mail) in the web check's window; the sign-in is kept in `.tools/playwright-profile`. Other choices in guideline chapter 10. |
| K39 | (Found in the M8 rehearsal) Antigravity also re-saved a file the job didn't name (an empty file got one empty line). | Probably its editor; harmless here. | Kit 1.3: the changed-file list shows every change after each job; Claude checks each one is named in the job. |
| K40 | (Found upgrading the rehearsal folder to 1.3) `pushcheck.py --all` fails on every commit: "author name / author email: private word N", although every file is clean. | A private word is part of the GitHub user name, which git puts in every commit's author line (also the `…@users.noreply.github.com` address). | The owner's GitHub identity is never a private word: leave it out of `private-words.txt`. **Kit 1.4** warns early, in the push check and the quick check, by line number only. |
| K41 | (Found after the 1.4 upgrade) `watch.py stop` ended only one shift; `status` still said "SHIFT ON". Several watchers were running at once (up to 4), and some were frozen. | Opening a new chat doesn't stop the old chat's watcher; and the panel can pause a long-running command without ending it, so the chat starts the watcher again while the paused one still exists. | **Kit 1.5:** one shift, one watcher. `job --new-shift` prints a shift number; later waits use `job --shift <number>`; every older watcher ends by itself within seconds, before it can take a job; a chat with old instructions (plain `job`) ends at once. Upgrading from 1.4 or older: Claude ends the old watchers with `stop` (one at a time, until `SHIFT OFF`), and closes a frozen one by its exact process id. |
| K42 | (Found upgrading the rehearsal folder to 1.5) `.handoff/shift-id` was committed and pushed with the next change. | The kit's `.gitignore` section didn't list it. Harmless (a random number), but noise in every commit. | **Kit 1.6:** listed in `.gitignore`; an upgrade takes an already-committed one off git's list once (`git rm --cached`; the file stays), shown in the preview first. Commit that change with the upgrade. |
| K43 | (Found in a test copy of a real project, kit 2.3) A tool's terminal refuses a job's pre-approved commands ("running scripts is disabled"), although Claude's dry run of the same commands worked. | The commands began with a PowerShell script (`. .\dev.ps1`). The tools' terminals block PowerShell scripts; Claude's allows them. A blocked script still ends with exit code 0. | **Kit 2.4:** a job's commands never depend on a `.ps1` script; they call the project's tools by full path. Before showing a plan, Claude runs each command once in `powershell -NoProfile -ExecutionPolicy Restricted -Command "<command>"` and counts the words "running scripts is disabled" as a failure even at exit code 0. |
| K44 | (Found in a test copy, kit 2.3) After a PC restart in the middle of a job, nothing happens: the shift watcher and Claude's report watcher are both gone, and nothing says so. | Both watchers are ordinary programs; a restart ends them. | **Kit 2.4:** the report watcher keeps `.handoff/report-watch-<job>` fresh; after 3 minutes without a refresh it counts as gone. `workmode.py progress` says so, and at session start Claude restarts it itself (it reuses its snapshot); the Welcome back card tells you which shift to start. |
| K45 | (Found in a test copy, kit 2.3) The push check fails with hundreds of findings in old commits in a project that keeps its old history on purpose and has no GitHub link yet. | With no remote, the push check checks every commit on the branch. | **Kit 2.4:** `pushcheck.py --accept-history` checks the whole history, shows only counts and places, and records the newest commit in `.antigravity-kit/pushcheck-accepted.txt` (this PC only); later checks cover only newer commits. Only private words can be accepted (a secret or `.env` must be removed first), only for a **private** repository, with your OK in `docs/DECISIONS.md`. Before going public, `--all` checks everything. |
| K46 | (Found in a test copy of a Python website, kit 2.3) The install preview advised hiding `server.py`, `requirements.txt` and `scripts/` from Vercel. Following that advice would break the site. | The warning assumed a static website, and ignored `!` lines. | **Kit 2.4:** on a Python website the warning leaves out the files it needs to run (`requirements.txt`, `pyproject.toml`, `.python-version`, `app.py`, `server.py`, `main.py`, `index.py`, `wsgi.py`, `api/`), and it respects `!` lines. |
| K47 | (Found building kit 3.0) A Codex job ran on Medium, asked for approvals and had no internet, although the project's `.codex/config.toml` says High, never ask, internet on. | In VS Code's Codex panel, the model picker and "Agent" mode win over the project file (the file applies only to Codex's background program). A shift is one long turn, so its level is fixed when the shift chat starts. | **Kit 3.0:** the model check before every job (section 4): on a wrong model the tool stops and asks you to switch the picker and type **switched**. Set Codex's picker **before** starting its shift. A Codex job that needs a new library: Claude installs it into `.venv` before routing. Never use Codex's "full access" (it removes the safety box). |
| K48 | (Found building kit 3.0) Codex didn't follow the "everything inside the project" rules (`.venv`, `.tools`, caches). | In mode 1 Codex reads only `AGENTS.md`, where those rules were written for Antigravity only. | **Kit 3.0:** they are in `AGENTS.md`'s "Every tool" part, with "no workaround when a command is blocked: report it". |
| K49 | Windows shows two new local accounts, `CodexSandboxOffline` and `CodexSandboxOnline`. | Codex's own Windows safety box ("elevated" sandbox) creates them once, the first time it runs. Not the kit. They keep Codex's writes inside the project (tested: writes to other folders are blocked). | Kept by your choice (13 Dec 2026). Removing them needs an admin window, so Claude never does it. To be looked at again later. |
| K50 | A Codex chat ran on Low effort. | GPT Sol's built-in default is Low when no level is chosen. | **Never Low** (your rule): every role names its level in `docs/FALLBACKS.md`; Codex's project setting says High; the model check catches a Low picker; the self-test fails on any Low in the kit. |
| K51 | Codex refused a job and handed back with no changes. | It was started without a baton (in the background); the Coder never starts a job without one. | Jobs always go by baton to a shift in the tool's panel, where you can watch. Claude never runs a tool's job in the background without your choice. |
| K52 | Codex's panel asks once whether to trust the project folder. | Codex uses a project's own settings only for folders you trust. | Trust it (this project only). It asks once per folder. |
| K53 | `/usage` says Google is "unknown (could not run agy.exe … used by another process)". | Antigravity's panel is using the same program at that moment. | Nothing: "unknown" means go ahead, and the next reading (after 5 minutes) usually works. |
| K54 | The Usage line says Claude Pro "looks inactive". | No Claude reading for 24 hours: the status line saves one only after a Claude reply, so working in mode 3 or 4 for a day looks the same. | `/subscriptions` offers "still active" first. Nothing is switched off without you. |
| K55 | (Found building kit 3.0, fixed in 3.0) `status` said `SHIFT OFF` for about a second while a shift was starting, and a half-written shift file could be read as "off" and deleted; an end-shift landing in that gap missed the shift. | A new shift removed the old sign and wrote the new one only after its health checks. | **Kit 3.0:** the shift file is written in one swap and never deleted on an empty read; "waiting" is written before the health checks. A scenario reads and writes it 200 times at once. |
| K56 | (Found in review, fixed in 3.0) The "tool quiet" alarm could be silenced by any program running from the project's `.venv` (for example the app's own server), and an alarm stayed in the progress window after the tool was back. | The health watch counted every `.venv` program as the tool's sign of life; alarms had no end. | **Kit 3.0:** only a program that tool started counts (its parent programs are checked, measured live for Codex); alarms clear when the problem is over. |
| K57 | `selftest.py --scenarios` fails only S11 ("quick check too slow", for example 2.56 s). | The PC was busy (for example a tool starting a job): Python itself took 8 times longer to start. | Re-run when the PC is quiet. If S11 also fails on a quiet PC, it is a real problem: a kit fix job. |
| K58 | (Found in the workshop, fixed in 3.0) Running `limits.py` from the kit's template folder saved usage files and agy's settings (119 files) there; the installer would have copied them into every project. | Usage readings save their results next to the script. | **Kit 3.0:** nothing is saved without an installed project; the installer skips stray folders; the self-test fails on them. Run usage readings only from an installed project. |
| K59 | (Found by Antigravity's security check, fixed in 3.0) The progress window could show an e-mail address, a user name joined to another word, or part of a `(x86)` folder path; the pop-up title showed the project folder name; an alarm was saved in two steps. | Gaps in the text cleaning and the alarm writing. | **Kit 3.0:** e-mails, joined names and such paths are removed; the pop-up says "Project" when the folder name holds your user name; each alarm is saved in one go; job names are checked. A scenario each. |
| K60 | (Prevented) The Claude status line would stay empty on Windows. | Claude Code may run the status line through Git Bash, which drops backslashes from a path. | The kit writes the command with forward slashes, quoted. |
| K61 | No Windows pop-up came for an alarm; the watcher printed `POPUP SKIPPED`. | Windows held it back (Do not disturb) or refused it (for example inside a tool's safety box). | Nothing: the message still comes in the chat or panel and in the progress window. |
| K63 | (Found in the 3.0 live check, fixed in 3.0.1) No Windows pop-up ever came for an alarm; the watcher printed `POPUP SKIPPED: Windows could not show the notification`. | The pop-up filled 3 text lines into a Windows layout (`ToastText03`) that has only 2. The tests replace the pop-up with a recorder, so they couldn't see it. | **Kit 3.0.1:** the 3-line layout (`ToastText04`); the self-test asks Windows for the layout's real line count. A real pop-up was shown in the review. |
| K64 | (Found in the 3.0 live check, fixed in 3.0.1) Antigravity asked you to type **checked** at every job ("I can't read which model this chat uses … could not be read"); its progress-window command started a second window; the health watch said "Antigravity: its work record was unavailable". | Antigravity runs commands in a protected box that can't read its own chat record (in your user folder) or see programs outside it. The same check run by Claude Code reads it fine. | **Kit 3.0.1:** in mode 1 Claude's report watcher checks Antigravity's model and leaves the answer for it; the progress window is found by asking its own address; the health watch finds Antigravity's record from Claude's side (time only, nothing else). Modes 3 and 4 still ask **checked**. |
| K65 | Antigravity's unit-test run has errors about Edge ("Target page, context or browser has been closed", "The pipe has been ended"). | Antigravity's protected box doesn't let Edge start, so tests that take page pictures can't run there. | Nothing to do: Antigravity reports it without a workaround (correct), and Claude runs the tests outside the box during the review. |
| K66 | Codex has no `/coder-…` commands in its `/` menu. | Codex's `/` menu holds only its own built-in commands; it calls the kit's commands (skills) with `$`. | Type `$coder-start-shift` (typing `$` shows the list), or the words `start your coder shift`. Confirmed on 14 Dec 2026. |
| K67 | (Found live, fixed in 3.0.1) Work stood still: the tool had finished, but Claude didn't review until you asked. | A "tool quiet" alarm ended Claude's report watcher; the report arrived seconds later; the restarted watcher counted an existing report only after it changed, so it never woke Claude. | **Kit 3.0.1:** a report newer than the job's open snapshot counts at once. Claude's instructions gained "Never stand still": after every background command ends, Claude checks the job itself; on a failure it asks you at once with the cause and a proposed fix, and continues after your OK. |
| K68 | (Found by you, fixed in 3.0.1) The progress window stayed on one finished job, kept naming Antigravity after the hand-back, and showed guessed times. | It followed only the board's job line, never Claude Code's part, and its estimates came from older jobs. | **Kit 3.0.1:** updates within a second by itself, real progress only, Claude Code's steps and "Waiting for you", the next job picked up by itself, clickable jobs. |
| K69 | (Found live, fixed in 3.0.1) Right after Antigravity started its shift, the progress window stopped updating ("Reconnecting…"). | Inside its protected box Antigravity can't reach the window's little server, so it started a second one; the first then stepped aside, and the second stopped with Antigravity's command. | **Kit 3.0.1:** the server writes a heartbeat every 2 seconds; a fresh heartbeat counts as running even when the box can't reach it, so no second server is started. |
| K70 | (Found live, fixed in 3.0.1) Antigravity's shift ended with "Claude Code seems to have stopped" while Claude was only waiting for your answer. | From inside its box Antigravity can't see Claude's chat record, so only file times counted; a report without its review file also looked unreviewed. | **Kit 3.0.1:** Claude's recorded step (shown in the progress window) counts as its sign of life, and "waiting for you" never counts as stopped. Claude writes every review file at once and creates every job baton as a new file. If it happens anyway: type `/coder-start-shift` in Antigravity's panel. |
| K71 | (Found 14 Dec 2026, fixed in 3.1) The progress window's folder `.tools\progress-window-profile` grew to hundreds of MB. | Edge downloads its own add-ons and data into every profile, also the progress window's. | **Kit 3.1:** the window starts with Edge's background downloads off and small caches (a new folder: about 20 MB). An old big folder can be deleted after closing the window; `/progress` makes a new one. |
| K72 | (Found in review, fixed in 3.1) A Coder's report claimed a test run that couldn't have happened in the time it had. | The reviewer can't see the tool's chat. | **Kit 3.1:** every run through `progress.py track` is logged with its real times (`.handoff/runs.log`); at `REPORT READY` the watcher lists them (`RUNS SINCE BATON`) and warns about a claim with no logged run (`CLAIM CHECK`). Claude still re-runs every test itself. |
| K73 | (Found 14 Dec 2026, fixed in 3.1) Claude's usage always showed "unknown (appears after first reply)" in the VS Code panel, so the 95% rule never acted for Claude. | Claude Code's status line works only in a terminal; the panel never runs it. | **Kit 3.1:** `limits.py` reads Claude's usage with a tiny background run of Claude Code (Haiku, at most every 10 minutes, none from 95% or while extra usage is in use). If Anthropic changes its output, the reading is "unknown" and the quick check warns: tell Claude Code, which adapts the kit. |
| K62 | (Found in review, fixed in 3.0) When several roles worked on the same job, Claude's report watcher took the builder's report as the reviewer's and marked the reviewer's baton taken. | All roles of one feature share a job number. | **Kit 3.0:** `watch.py report <job> --role <role>`, one snapshot per role; an older file counts only after it changes. |

## 11. Kit version log

| Version | Date | What changed |
|---|---|---|
| 3.1 | 14 Dec 2026 | **Less to re-read** (M16). Claude's part of `CLAUDE.md` and `docs/ROLES.md` shrink from 28.6 to 20.7 KB: details that matter only at certain moments moved to `docs/ROUTING.md`, `docs/KIT-CARE.md` and `docs/PUSH.md`, and the builder's rules to `docs/CODER-RULES.md`, each named at its moment; nothing lost (checked sentence by sentence, scenario S68), pointers checked (S70), a 21 KB limit (S69, quick-check warning). Your guideline's detail files (`CLAUDE-Ansell-*.md`, guideline 2.15) are copied for Antigravity and Codex. Test-run log with `RUNS SINCE BATON` and `CLAIM CHECK` (K72); Claude's usage is read in the VS Code panel too (K73); one "Since" line in the progress window; a small progress-window folder (K71). |
| 3.0.1 | 14 Dec 2026 | **Fixes from the live checks of 3.0** (both tools took jobs named for their roles; the `scout` helper ran on Haiku). The alarm pop-up shows again (K63). Antigravity no longer asks **checked** at every job in mode 1, its progress-window command finds the open window, and the health watch finds its record from Claude's side, also after a new conversation (K64). Codex's commands start with `$` (K66). A report that arrives while Claude's watcher restarts still counts, and Claude never waits silently on a failure (K67). The progress window is live and honest: it follows the work to Claude Code and to the next job by itself, shows Claude's steps, real test counts and a "Waiting for you" line, and every job can be clicked (K68); it survives Antigravity's shift start (K69). Antigravity no longer ends its shift while Claude waits for you (K70). **Projects on 3.0: upgrade with `/work-mode`, then start a new conversation in each tool's panel.** |
| 3.0 | 13 Dec 2026 | **Three AI plans, one role table** (M15). Codex (ChatGPT Plus) joins as a third tool, on a shift in its own panel like Antigravity. Every role (planner, explorer, test designer, builders, reviewer, sign-off, security check, records) has a main model and two backups per plan, and moves to its backup at **95%** usage until the reset; 7 setups from three plans to one. Your plans are asked first and kept per project (`SUBSCRIPTIONS.md`, `/subscriptions`). Usage of all three plans in the Welcome back card, with `/usage`, and Claude's at the bottom of the chat. 10 Claude helpers with fixed models (cheap work on cheap models). **Mode 4** (Codex only). Keys-and-data list per project. **Adoption** for projects built without the kit, and an undo that gives every replaced file back. The **model check** before every job; **one role of one tool can be paused**; the **health watch** (tool stopped, tool quiet, Claude silent) with quiet pop-ups; the **progress window**. One automatic fix round, then Claude asks you. Never Low effort. 67 test scenarios, plus 14 error drills; Antigravity's own security check of the new code (5 findings, all fixed). K47–K62. **Projects on 2.x: upgrade with `/work-mode` (it asks your plans), then start a new conversation in each tool's panel.** |
| 2.4 | 11 Dec 2026 | **Lessons from a real ongoing project** (M14, test copy of a real project: 12 of 12 jobs through the whole chain, two PC restarts survived). Private words the guideline 2.13 way: Claude writes and tests the list itself, you never type them, the check runs just before publishing. A job's commands never use `.ps1` scripts, and Claude tests them in a script-blocking window first (K43). After a PC restart, the Welcome back card says which watcher is gone and what to do (K44). The push check can accept old history with private words in a private repository (`--accept-history`, never secrets) (K45). No wrong website advice for Python sites (K46). Four review lessons in `ROLES.md`. 39 scenarios. **Projects on 2.3: upgrade with the installer, then start a new Antigravity conversation.** |
| 2.3 | 10 Dec 2026 | **Colour palettes** (M13): the style database (1.3) has 26 tested palettes (`palettes.json`) and a "make your own" page; Antigravity's copy now includes `palettes.json`; `/start-project` and the mode-3 planning step ask for a palette right after the style; Antigravity uses only the palette's colours, and Claude checks them against its 60 · 30 · 10 table. A new scenario checks that an older guideline folder without palettes still installs. Guideline 2.12. **Projects on 2.2: upgrade with the installer, then start a new Antigravity conversation.** |
| 2.2 | 9 Dec 2026 | **The style database** (M12): `ui-styles\` in the guideline folder: 12 styles (2020–2026), each with origin, references, pictures, a look file and 4–5 known bugs with fixes and checks; a yearly top 10; a demo page; real-product pictures on your PC only. Projects with screens choose a style at planning (`/start-project` asks) and keep it in `docs/DESIGN.md`. The installer copies the database's text for Antigravity (never pictures), and the quick check says when that copy is out of date. Antigravity reads `docs/DESIGN.md` before a page job; Claude ticks every known bug before approving. Guideline 2.11 (chapter 8). 34 test scenarios. **Projects on 2.1: nothing to do now; `/work-mode` offers the upgrade next time.** |
| 2.1 | 7 Dec 2026 | **One repository for the quick start** (M10): the guideline folder is the GitHub repository `claude-antigravity-quickstart` (public, the owner's choice), with a README and "Install on a new PC". Master copies of `/start-project` and `/work-mode` are in the kit (`personal-commands/`); `setup_commands.py` puts them into Claude Code (preview, safety copy, `--check`, the guideline settings line). Claude's quick check warns when your commands are out of date. The push check gets `--repo` and `--words`. Guideline 2.10: repositories are private by default. 30 test scenarios. **Projects on 2.0: nothing to do now; `/work-mode` offers the upgrade next time.** |
| 2.0 | 7 Dec 2026 | **Three work modes** (M9): 1 Claude Code + Antigravity, 2 Claude Code only, 3 Antigravity only. `/work-mode` (in Claude Code and in Antigravity's panel) shows or switches the mode, hands over unfinished work and ends the shift when leaving mode 1; in mode 3 Antigravity reads the guideline copy, the plan and the progress and takes all three roles. New: `scripts/workmode.py`, `docs/WORK-MODES.md`, Antigravity's `/work-mode`, the mode line on the board, a read-only guideline copy for Antigravity (never pushed), installer `--mode`, progress after every step. Personal commands renamed: `/start-project` and `/work-mode`. 27 test scenarios. **Projects on 1.x: type `/work-mode` (it upgrades them, in mode 1), then start a new Antigravity conversation.** |
| 1.6 | 6 Dec 2026 | K42: `.handoff/shift-id` stays on the PC (in the kit's `.gitignore` section); an upgrade takes an already-committed one off git's list once (the file stays), shown in the preview first. 23 test scenarios. |
| 1.5 | 5 Dec 2026 | K41: **one shift, one watcher.** A new shift gets a shift number; an older watcher ends by itself and never takes a job; a chat with old instructions ends at once. 22 test scenarios. |
| 1.4 | 5 Dec 2026 | K40: a word that is part of the owner's own GitHub identity is never a private word. 21 test scenarios. |
| 1.3 | 5 Dec 2026 | From the GitHub + Vercel rehearsal (M8): **push check**; **changed-file list** after every job; **web check** for website projects (installer `--web`); Vercel warnings; `.vercelignore` also hides `.tools/` and `.env`; jobs that delete files list their delete commands; setup steps include the "always allow" click and Vercel's locked previews. 20 test scenarios. K35–K39. |
| 1.2 | 5 Dec 2026 | Owner's answers Q1–Q3 (M7): no names or private paths in files that may be pushed (K30); `.handoff/` pushed or kept on this PC per project (K31); Vercel projects get a `.vercelignore` section (K32); false self-check warning fixed (K33); manual: "Two common cases"; 15 test scenarios. |
| 1.1 | 5 Dec 2026 | From the live system test (M6): `.venv` never pushed to git (K21); clear refusals for read-only and non-UTF-8 files (K23, K24); past tense after installing (K22); shift signal and `watch.py status`, no stop trap, `job --new-shift` and `end` (K25–K27); a job started by hand is never handed out again (K28); robust test tidy-up (K29); 12 test scenarios. |
| 1.0 | 5 Dec 2026 | First version: installer (preview, install, safe upgrade, undo, safety copies), self-test (quick check, Antigravity's self-check, 10 test scenarios), Antigravity's 4 commands including the routine self-check, the roles, the project board, watcher time limit 2 hours. Tested with Antigravity extension 1.14.0. |
