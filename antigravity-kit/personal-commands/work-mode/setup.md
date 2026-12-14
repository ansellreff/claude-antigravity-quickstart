# Setting up or upgrading the kit (part of /work-mode)

You are setting up the owner's kit in **this** project, or upgrading it. The kit serves all four work modes; the mode
decides who works. Follow these steps in order. Talk in plain words.

**Fixed places**
- Kit: `{{GUIDELINE_DIR}}\antigravity-kit\` (never edit it from here; see the manual on how the kit
  is changed)
- Manual with KNOWN ISSUES: `{{GUIDELINE_DIR}}\CLAUDE-InitiateClaudeCodeAntigravity.md`

## Adopt the kit in an ongoing project

Use these steps for an ongoing project without `.antigravity-kit/installed.json`, before asking for a work mode or
running the installer preview. If `/start-project` already finished them in this session, use its results.

1. **Make a restore point.** With the owner's approval for the Git commands, check that the working tree is clean
   and create a local branch named `kit-adoption-YYYY-MM-DD`. If the tree has changes, help the owner save them before
   branching. For a project without Git, recommend starting a local repository and making an approved baseline
   commit on this PC, with the project's private data and secrets ignored. If the owner chooses to go ahead without
   Git, say plainly that the installer's safety copy is the only restore point for files the installer changes.
2. **Scan the project.** Use the read-only scout helper with the kit's
   `template/.claude/agents/scout.md` instructions. Have it identify the project goal, what already works, the files
   and test commands that show it, and gaps in tracking. The main chat saves those findings to `docs/PROJECT-SCAN.md`.
   Inspect filenames and ignore rules for sensitive locations and keep their contents out of the scan.
3. **Confirm plans.** Follow the kit's `template/.claude/skills/subscriptions/SKILL.md` with
   `{{GUIDELINE_DIR}}` as the guideline folder. Use the answers to fill or update `SUBSCRIPTIONS.md` and stop if the
   owner confirms there is no active plan.
4. **Check keys and data locations.** Prepare `docs/KEYS-AND-DATA.md` from the kit starter, the scan, and the project's
   ignore rules. Record names or patterns only and ask the owner to confirm or correct them once. Use the confirmed
   list for the installation preview and skip step 4b for that list.
5. **Record the starting tests.** Find this project's existing test commands, get the owner's OK on the exact
   commands, then run them with practice data. Append the date, commands and outcomes to `.handoff/progress.md`.
   Record missing or blocked tests as such.
6. **Fill the missing tracking files.** Build `features.json` from the scan and the test results. Set `passes: true`
   only where a test proves that feature works. Fill only gaps in the existing plan, milestone board, decisions and
   issues log. Keep existing notes and use them when picking up the project.
7. **Continue with the usual work-mode setup.** Ask for the mode and show the same `/work-mode` preview described
   below. Reuse the adoption branch if the project uses Git.

## Steps

1. **Read the manual** completely, especially "Work modes" and "KNOWN ISSUES". Use its fixes whenever something
   below goes wrong. For an ongoing project without an installation record, complete the adoption steps above
   before the mode question.

2. **Check first** (change nothing):
   - This folder is a project folder, not the guideline folder and not inside the kit.
   - Python 3.9 or newer: try `py -3 --version`, then `python --version`. Use the first that works as `<python>`
     (full command, e.g. `py -3`). If none works: stop and follow KNOWN ISSUES ("no Python"). Never install anything
     into Windows.
   - If this project already has a hand-made integration (for example its own `scripts/watch.py`, `AGENTS.md` or
     `.agents/skills/` without `.antigravity-kit/installed.json`), say so: the preview will show them as conflicts.
   - **Upgrade:** if `.antigravity-kit/installed.json` exists, note its `"handoff"` value (`private` or `public`; none
     means `private`) and `"web"`. Keep them unless the owner wants to switch, and skip the question in step 2b. A
     project that already has a work mode keeps it (the installer never changes it; switching is `/work-mode <n>`).
   - **Hosting:** note whether the project is on GitHub (a `.git` folder with a remote: `git remote -v`, read only) and
     on Vercel (`vercel.json` or a `.vercel` folder). With Vercel, the installer also adds the kit's section to
     `.vercelignore`; mention it in the preview.
   - **A project already on GitHub (and Vercel):** follow the manual's "Two common cases", case B: use the adoption
     branch if there is one, or propose an installation branch (`add-antigravity`). Run every git command and push with
     the owner's OK. After the push, check the Vercel **preview** before anything goes live: the kit's files must not
     be served (for example `<preview address>/docs/ROLES.md` must give "404 not found").
   - **Website project** (Vercel, or another website): propose the web check, installer option `--web` (Playwright in
     `.venv`, the PC's Edge, no browser download, about 40 seconds). Recommended for every website; the owner decides.
   - A hand-made `scripts/webcheck.py` or `scripts/pushcheck.py` shows as a conflict: recommend `--replace-conflicts`
     (it is saved in a safety copy).

2b. **Private or public repository** (new install, or when the owner asks to switch; if `docs/DECISIONS.md` already
   records the answer, for example from `/start-project`, use it and don't ask again): **private is the default**
   (guideline chapter 9). Tell the owner the repository will be private unless they want this one public. Only if
   they do: first look at what would be pushed (the project's own files, not `.venv`, and the git history) for
   personal or sensitive data (names, phone numbers, addresses, money details, customer data, keys), report what you
   found without showing the values, and recommend staying private if anything is there; the owner decides. The
   answer decides the installer option:
   - **private** → `--handoff private`: job reports and verdicts in `.handoff/` are pushed with the code;
   - **public** → `--handoff public`: all of `.handoff/` stays on this PC.
   Write the answer in `docs/DECISIONS.md` at step 7.

3. **Preview:** use the mode the owner named in the command, including `4` or `codex`. When you need a first
   choice, include all four modes and use `SUBSCRIPTIONS.md` to make a recommendation. The one-plan modes are
   Claude only (2), Google only (3), and ChatGPT only (4). Run
   `<python> "{{GUIDELINE_DIR}}\antigravity-kit\install.py" "<this folder>" --dry-run --handoff <private|public> --mode <1|2|3|4> [--web]`
   Show the owner, in plain words: what will be created, what of theirs gets a section added, what stays theirs, the
   work mode that will be set or kept, the guideline copy for Antigravity (copied only on this PC, never pushed),
   warnings, and conflicts. If it lists **"Vercel may show these project files on your website"**, propose adding
   those names below the kit's section in `.vercelignore` (the owner's own lines, kept by upgrades; manual K37). For
   each conflict explain the two choices: rename their file, or let the installer save it in a safety copy and replace
   it (`--replace-conflicts`).
   Then say what happens after the install, by mode: mode 1: Antigravity's first self-check and the **handshake job
   M0-J1** (it only writes one report file in `.handoff/` and runs no commands); mode 2: nothing more, Claude starts
   working; mode 3: the owner types `/work-mode` in Antigravity's panel; mode 4: the owner types `/work-mode` in
   Codex's panel. Include the keys and data location list in the setup preview and get the owner's OK to prepare it.
   **Wait for the owner's OK.** Their OK covers the install and, in mode 1, the handshake job.

4. **Install:** the same command without `--dry-run` (add `--replace-conflicts` only if the owner chose it). If it
   exits with 1, show the message, look it up in KNOWN ISSUES, and stop.
   **Upgrade with Antigravity watchers around** (KNOWN ISSUES K41): before installing, run
   `.venv\Scripts\python.exe scripts\watch.py stop` one at a time until `watch.py status` says `SHIFT OFF`, then list
   this project's running `watch.py job` programs; close a frozen one by its exact id (only those). Running watchers
   keep their old code, so none may be left when the new kit is in.
   If the installer says **"Taken off git's list … Commit this change with the upgrade"** (K42), commit it with the
   upgrade (owner's OK for the commit and push as usual).

4b. **Keys and data locations:** if the project has no confirmed list, run
   `.venv\Scripts\python.exe scripts\selftest.py --keys-and-data` to fill in `docs/KEYS-AND-DATA.md`. It looks
   at names only for files such as `.env*`, keys and certificates, and data folders Git ignores. Use the project's
   existing ignore rules and what the owner already identified to propose locations for any other real files.
   Use a folder or pattern when a name would reveal personal information. Open the list locally for the owner's
   review and ask them to confirm or correct it once, before continuing. Keep a checked list on future upgrades.

5. **Quick check:** `.venv\Scripts\python.exe scripts\selftest.py --quick`. Expected: `RESULT: PASS`, possibly with
   a warning that Antigravity hasn't run a self-check yet. A `WARN` about the guideline copy: the master guideline
   wasn't found; tell the owner (mode 3 needs it). A new keys and data location is a warning to review the list.
   Any FAIL: KNOWN ISSUES, then stop.

5b. **Private words for the push check** (projects with git): Claude writes `.antigravity-kit/private-words.txt`
   **itself** from what it can see (Windows user name, private e-mail, folder names with the owner's name, and the
   like), one word per line, straight into the file and **never** in the chat or any other file (the file is
   git-ignored and stays on this PC). **Never ask the owner to type private words** — if you mention what is in the
   file, describe each line only by kind ("your Windows user name"). Test the list against what is public: leave out
   any word that is part of the owner's GitHub identity (manual K40) or of contact details the owner chose to publish.
   The push check (`.venv\Scripts\python.exe scripts\pushcheck.py`) runs before the commit that will be pushed, before
   every push and before going online — not at the start (project `CLAUDE.md`).

6. **Tidy up hand-made leftovers** (only if step 2 found any): if this project's own `CLAUDE.md` or `AGENTS.md`
   still holds older integration text outside the kit's markers, show it to the owner and, with their OK, remove that
   old text so the rules aren't written twice.

7. **Record:** add to `docs/DECISIONS.md`: "Kit <version> installed (<date>), work mode <n>; repository
   private/public, so `.handoff/` is pushed / kept on this PC; web check yes/no".
   If the board `docs/milestones/README.md` came from the kit, it is ready; if the project had its own board, add the
   M0 milestone row (mode 1) and the Now box parts the kit's board has. The installer writes the work-mode line.

8. **Upgrade from a kit before 2.0, or a mode-1 install:** Antigravity's chat must read the new instructions: give the
   owner the clicks in step 9 (an upgrade in mode 2, 3 or 4: only "click **+** in Antigravity's panel before using it
   next time").

9. **Mode 1 only: Antigravity's first self-check.** Start `.venv\Scripts\python.exe scripts\watch.py report SELFCHECK`
   **in the background**. Give the owner these clicks:
   1. Check the Antigravity panel belongs to this VS Code window (the window title shows this project's folder).
   2. In the Antigravity panel, click **+** (New Conversation).
   3. Type `/coder-start-shift` and press Enter.
   4. If the panel shows **"Allow …? Security analysis was inconclusive"** for one of the kit's commands
      (`watch.py`, `selftest.py`, `workmode.py`): choose **3, "Yes, and always allow"**, then **Submit** (manual K35).
      Option 2 lasts only for that chat.
   Antigravity runs its self-check first and writes `.handoff/SELFCHECK-report.md`. When the watcher says
   `REPORT READY`, read the report and tell the owner the result in one line. A problem: follow "Antigravity's
   self-check" in the project's `CLAUDE.md` section.
   If nothing arrives within 3 minutes, ask the owner what the Antigravity panel shows and use KNOWN ISSUES.

10. **Mode 1 only, new install: handshake job M0-J1.** Write `docs/milestones/M0-handshake.md` with exactly this
   content (fill in the date):

   ```
   # M0: Handshake test

   > **Summary**
   > - **Goal:** prove the whole Claude Code + Antigravity chain works in this project.
   > - **Status:** in progress · <date>
   >
   > | Job | Manual command (only if Antigravity's shift is off) | What it does | Status | Details |
   > |---|---|---|---|---|
   > | M0-J1 | `/coder-take-job M0-J1` | Writes one short report, runs no commands | Ready for Coder | [Job M0-J1](#job-m0-j1-handshake-for-antigravity) |
   >
   > **Commands your OK approves:** none.

   ## Job M0-J1: handshake (for Antigravity)
   Don't create or change any file except the report. Write `.handoff/M0-J1-report.md` with the usual 5 parts:
   1. Job number: M0-J1
   2. What I made: "Handshake report only."
   3. How it works: one line saying which commands you can see that start with `/coder-` or `/work-`
   4. Test results: "No tests (handshake)."
   5. Doubts or questions: anything that was unclear or asked for approval, or "None"

   **Commands (pre-approved):** none.

   **Job number:** M0-J1 · **Report file:** `.handoff/M0-J1-report.md`
   ```

   Then route it like any job (project `CLAUDE.md`, Workflow step 2): Now box and job row on the board, start
   `watch.py report M0-J1` in the background, create the baton `.handoff/ready/M0-J1.ready`, show the hand-off card.

11. **Review the handshake** when the watcher says `REPORT READY`: the report has the 5 parts, lists the 4 `/coder-`
    commands and `/work-mode`, says "None" under doubts, and no other file changed. Write `.handoff/M0-J1-review.md`,
    mark M0 closed on the board.
    - **Passed:** tell the owner "The kit is ready in this project" and how to use it (one line per mode).
    - **Failed or no report:** find the symptom in KNOWN ISSUES, apply the fix, and try once more. Still failing:
      stop, tell the owner plainly, and if it is a new problem, add it to KNOWN ISSUES (symptom → cause → fix; the
      owner gave a standing OK for new entries) and to the project's `docs/ISSUES.md`.

12. **Mode 3 at setup:** tell the owner: "In Antigravity's panel, click **+** and type `/work-mode`." Its Welcome back
    card is the check that it understood the project.
    **Mode 4 at setup:** tell the owner: "In Codex's panel, open a new chat and type `/work-mode`." Use the
    ChatGPT-only role map in `docs/WORK-MODES.md` when picking up.

13. **Closing report** (guideline chapter 11): what was installed, the work mode, what was checked, what went wrong and
    how it was handled, and the owner's next step.
