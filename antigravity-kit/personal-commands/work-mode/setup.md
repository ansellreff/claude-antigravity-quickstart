# Setting up or upgrading the kit (part of /work-mode)

You are setting up the owner's kit in **this** project, or upgrading it. The kit serves all three work modes; the mode
decides who works. Follow these steps in order. Talk in plain words.

**Fixed places**
- Kit: `{{GUIDELINE_DIR}}\antigravity-kit\` (never edit it from here; see the manual on how the kit
  is changed)
- Manual with KNOWN ISSUES: `{{GUIDELINE_DIR}}\CLAUDE-InitiateClaudeCodeAntigravity.md`

## Steps

1. **Read the manual** completely, especially "Work modes" and "KNOWN ISSUES". Use its fixes whenever something
   below goes wrong.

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
   - **A project already on GitHub (and Vercel):** follow the manual's "Two common cases", case B: propose installing
     on a new branch (`add-antigravity`), so the live site is untouched; every git command and every push only with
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

3. **Preview:** run
   `<python> "{{GUIDELINE_DIR}}\antigravity-kit\install.py" "<this folder>" --dry-run --handoff <private|public> --mode <1|2|3> [--web]`
   Show the owner, in plain words: what will be created, what of theirs gets a section added, what stays theirs, the
   work mode that will be set or kept, the guideline copy for Antigravity (copied only on this PC, never pushed),
   warnings, and conflicts. If it lists **"Vercel may show these project files on your website"**, propose adding
   those names below the kit's section in `.vercelignore` (the owner's own lines, kept by upgrades; manual K37). For
   each conflict explain the two choices: rename their file, or let the installer save it in a safety copy and replace
   it (`--replace-conflicts`).
   Then say what happens after the install, by mode: mode 1: Antigravity's first self-check and the **handshake job
   M0-J1** (it only writes one report file in `.handoff/` and runs no commands); mode 2: nothing more, Claude starts
   working; mode 3: the owner types `/work-mode` in Antigravity's panel.
   **Wait for the owner's OK.** Their OK covers the install and, in mode 1, the handshake job.

4. **Install:** the same command without `--dry-run` (add `--replace-conflicts` only if the owner chose it). If it
   exits with 1, show the message, look it up in KNOWN ISSUES, and stop.
   **Upgrade with Antigravity watchers around** (KNOWN ISSUES K41): before installing, run
   `.venv\Scripts\python.exe scripts\watch.py stop` one at a time until `watch.py status` says `SHIFT OFF`, then list
   this project's running `watch.py job` programs; close a frozen one by its exact id (only those). Running watchers
   keep their old code, so none may be left when the new kit is in.
   If the installer says **"Taken off git's list … Commit this change with the upgrade"** (K42), commit it with the
   upgrade (owner's OK for the commit and push as usual).

5. **Quick check:** `.venv\Scripts\python.exe scripts\selftest.py --quick`. Expected: `RESULT: PASS`, possibly with
   a warning that Antigravity hasn't run a self-check yet. A `WARN` about the guideline copy: the master guideline
   wasn't found; tell the owner (mode 3 needs it). Any FAIL: KNOWN ISSUES, then stop.

5b. **Private words for the push check** (projects with git): ask the owner which words must never reach GitHub
   (for example their names, e-mail, Windows user name, home address, folder names with their name). If the owner
   asks Claude to propose them, write the proposal straight into the file, never into the chat, and describe each
   line only by what it is ("your Windows user name"). The file is `.antigravity-kit/private-words.txt`, one word per
   line (git-ignored, stays on this PC; never repeat the words in the chat afterwards or in any other file).
   **Test before asking:** run `.venv\Scripts\python.exe scripts\pushcheck.py --all` **before** showing the list to
   the owner. Never propose a word that is part of the owner's GitHub identity (manual K40): it is public anyway and
   would block every push; the push check warns about it itself. The owner then decides once, on tested facts.
   Report only the result (where, never the value). Every push from now on runs `pushcheck.py` first (project
   `CLAUDE.md`).

6. **Tidy up hand-made leftovers** (only if step 2 found any): if this project's own `CLAUDE.md` or `AGENTS.md`
   still holds older integration text outside the kit's markers, show it to the owner and, with their OK, remove that
   old text so the rules aren't written twice.

7. **Record:** add to `docs/DECISIONS.md`: "Kit <version> installed (<date>), work mode <n>; repository
   private/public, so `.handoff/` is pushed / kept on this PC; web check yes/no".
   If the board `docs/milestones/README.md` came from the kit, it is ready; if the project had its own board, add the
   M0 milestone row (mode 1) and the Now box parts the kit's board has. The installer writes the work-mode line.

8. **Upgrade from a kit before 2.0, or a mode-1 install:** Antigravity's chat must read the new instructions: give the
   owner the clicks in step 9 (an upgrade in mode 2 or 3: only "click **+** in Antigravity's panel before using it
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

13. **Closing report** (guideline chapter 11): what was installed, the work mode, what was checked, what went wrong and
    how it was handled, and the owner's next step.
