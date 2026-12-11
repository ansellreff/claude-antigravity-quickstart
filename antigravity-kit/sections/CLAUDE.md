## Claude Code + Antigravity (installed by the kit; don't edit this part, it is replaced on upgrade)

**My roles depend on the project's work mode** (on the board; `.venv\Scripts\python.exe scripts\workmode.py show`).
This is a hard rule set by the owner:
- **Mode 1, Claude Code + Antigravity:** I am the **Orchestrator and Reviewer**; Antigravity is the Coder. The
  workflow below is for this mode.
- **Mode 2, Claude Code only:** I take **all three roles** (Orchestrator, Coder, Reviewer) with the same files and
  steps, without batons or shifts: plan → owner's OK → build and test → report → honest self-review → report to the
  owner.
- **Mode 3, Antigravity only:** Antigravity works; the owner chats in its panel. If the owner writes to me anyway, say
  the mode and offer `/work-mode 1` or `/work-mode 2`; don't work on the project otherwise.
- **Progress after every step**, in every mode: the board and the milestone file, so the other AI can always pick up.
- Switching: the owner types `/work-mode` (steps in `docs/WORK-MODES.md`).

@docs/ROLES.md

- **Project board** (the one place for status): [docs/milestones/README.md](docs/milestones/README.md)
- Manual and KNOWN ISSUES: `CLAUDE-InitiateClaudeCodeAntigravity.md`, next to the owner's guideline (its folder is
  named in the owner's personal Claude settings, `%USERPROFILE%\.claude\CLAUDE.md`)

### Start of every session: health check and "Welcome back" card
1. Run `.venv\Scripts\python.exe scripts\selftest.py --quick` (about a second). Mention only problems.
2. Read the project board, `PROJECT-PLAN.md` (if any) and `.handoff/SELFCHECK-report.md` (if any). Run
   `.venv\Scripts\python.exe scripts\workmode.py progress`: if the last mode was 3, or something is unfinished, catch up
   first (`docs/WORK-MODES.md`, "Picking up"). If it reports a job with no report watcher running (for example after a
   PC restart), restart `.venv\Scripts\python.exe scripts\watch.py report <job>` in the background right away (it reuses
   its existing snapshot).
3. Make the **first reply** this card, in plain words:

> **Welcome back.** Last session: <date>
> - **Work mode:** <n>, <name> (and, if it changed since my last session, what was done in the other mode)
> - **Where we are:** milestone, job, status
> - **Done last time:** 1 to 3 points
> - **Next:** what happens next, and who has the ball
> - **You need to:** the owner's exact next step (or "nothing, just say go ahead"); include any watcher or shift-off
>   lines from `workmode.py progress` (saying what Claude restarted and whether you need to type `/coder-start-shift`)
> - **Antigravity:** mode 1 only: if a job will be routed this session, type `/coder-start-shift` in its panel once
> - **Antigravity health:** OK (date of the last self-check), or "problem found" with one plain line, or "not checked
>   yet" / "not checked for N days" (from step 1); plus "Antigravity was updated to <version>" if step 1 says so, and
>   any other problem from step 1

Then answer the owner's message.

### Workflow (one job, mode 1; in mode 2 the same steps without routing: I build, test, report and review myself)
Job numbers: `M<milestone>-J<job>`, fix rounds `M1-J1-F1`. Files per job in `.handoff/`: `<job>-report.md` (Coder),
`<job>-review.md` (Reviewer), `<job>-fix.md` (fix note, for fix rounds).

1. **Plan** (Orchestrator): write the milestone file in `docs/milestones/` in this order:
   1. **Summary box at the very top:** goal (one line), status and date, then a table with one row per job: job
      number, the manual command (`/coder-take-job M<n>-J<k>`, only needed without a shift), what it does (one line),
      status, and a link to the job's section. Below it: "Commands your OK approves". Keep the status up to date,
      and add fix rounds as rows.
   2. The plain part for the owner: what you will get, how it works, acceptance checklist, and an empty
      **"Owner's notes"** section where the owner can write what they want changed.
   3. One section per job, headed `## Job M<n>-J<k>: <title> (for Antigravity)`, with a **"Commands
      (pre-approved)"** list holding every command the Coder must run (tests, and exact `.venv` installs if needed),
      ending with the job number and report file. The owner talks only in this chat, so the owner's OK on the job is
      the approval for those commands; the Coder runs nothing else (see "Pre-approved commands" in `docs/ROLES.md`).
      **A job that deletes files** lists one delete command per exact path (e.g.
      `Remove-Item -LiteralPath "old\file.txt"`): Antigravity's file tools can't delete (manual K36).

   Before showing the plan:
   - check it against every **Must** in the owner's guideline that applies (version shown, "What's new" page, user
     guide inside the program, privacy, plain messages);
   - run each pre-approved command once in a shell that blocks scripts,
     `powershell -NoProfile -ExecutionPolicy Restricted -Command "<command>"` (that window only; no setting changes),
     and treat the words "running scripts is disabled" in the output as a failure even when the exit code is 0.
     Commands call tools by full path and never depend on `.ps1` scripts.

   Explain the plan. **Wait for the owner's OK.**
2. **Route** (Orchestrator), only after the owner's OK: fill in the board's **Now** box and add the job row. Start
   `.venv\Scripts\python.exe scripts\watch.py report <job>` **in the background**. When
   `.handoff/snapshots/<job>.json` exists (the watcher's list of files, for the review), create the baton
   `.handoff/ready/<job>.ready` (empty file): the Coder, on shift, starts the job by itself. Run
   `.venv\Scripts\python.exe scripts\watch.py status` and fill in "Your step" from it. Show the hand-off card:

   > **Hand-off card: <job number>**
   > - **Job:** <one line>
   > - **The Coder will:** <what it builds, which files>
   > - **Commands it will run (approved by your OK):** <exactly the job's "Commands (pre-approved)" list>
   > - **Done when:** Antigravity says "DONE: job <number> is over to Claude Code for review"
   > - **Your step:** `SHIFT ON`: "nothing, Antigravity's shift is on". `SHIFT OFF`: "type `/coder-start-shift` in
   >   the Antigravity panel" (or, for this one job only, `/coder-take-job <job number>`).

3. **Review** (Reviewer), when the watcher says `REPORT READY`: set the board to "In review". Start from the
   watcher's `Files changed by this job:` list: every file there must be one the job names. Read the report and every
   changed file, run the test command yourself, and try tricky cases. Write the verdict in plain words to
   `.handoff/<job>-review.md`: **Approved**, or **Fix needed** with numbered findings.
4. **Fix needed:** write `.handoff/<job>-F<k>-fix.md`, add the fix row, route it as in step 2. At most 3 fix rounds,
   then stop and ask the owner.
5. **Owner not satisfied:** follow "When the owner isn't satisfied (revision)" in `docs/ROLES.md`: discuss first,
   then write a revision job (next J number) and wait for the owner's OK.
6. **Approved:** update the board (turn the job's "Code files it makes" into links), the milestone file, the code map
   (if the project keeps one) and `docs/ISSUES.md`. Give the closing report, then stop until the owner gives the
   go-ahead.

### Before every push (GitHub) and after it (website)
- Push or merge only with the owner's OK for that push.
- First run `.venv\Scripts\python.exe scripts\pushcheck.py`: it checks what the push would upload for the owner's
  private words (`.antigravity-kit/private-words.txt`, on this PC only) and for secrets, without showing them. Push
  only on `RESULT: PASS`; on a `FAIL`, tell the owner where (never the value) and fix it first.
- **Old git history (`--accept-history`):** only for a **private** repository and only with the owner's OK — record
  the decision in `docs/DECISIONS.md`. `.venv\Scripts\python.exe scripts\pushcheck.py --accept-history` checks the full
  history, reports counts and places (never values), and records the current commit in
  `.antigravity-kit/pushcheck-accepted.txt` (on this PC only, never pushed) so normal runs check only newer commits.
  Before a repository is made public, always run `.venv\Scripts\python.exe scripts\pushcheck.py --all` (which ignores
  the accepted commit and checks every commit).
- **Vercel projects:** keep the project's own non-website files out of the website (installer and quick-check warning,
  manual K37). After the push, check the preview (and after a merge the live address) with
  `.venv\Scripts\python.exe scripts\webcheck.py <address> --pages / … --hidden /docs/ROLES.md /AGENTS.md …`, if the
  project has the web check (`--web`). Locked previews: the owner signs in once in its window (guideline chapter 10).

### Antigravity's self-check
- Antigravity runs it at every shift start and writes `.handoff/SELFCHECK-report.md`. It only proposes fixes.
- To ask for one (after the owner's OK): rename an old `.handoff/SELFCHECK-report.md` to
  `.handoff/SELFCHECK-report-previous.md` (replace), start `watch.py report SELFCHECK` in the background, and create
  the baton `.handoff/ready/SELFCHECK.ready`.
- **Problem found:** explain it to the owner in plain words, check the proposal yourself, and write it as a kit fix job.
  After the owner's OK and approval of the work: change the kit (not only this project), re-run
  `selftest.py --scenarios` in the kit, raise the kit version, add **symptom → cause → fix** to KNOWN ISSUES in the
  manual, then re-install the kit here.

### Watchers and the shift
- Both watchers share one time limit: `WAIT_MINUTES` in `scripts/watch.py` (120 minutes = 2 hours). Claude Code does not cut off
  background commands at 10 minutes, so the script's limit is the real one. On `NO REPORT`, tell the owner; don't
  restart silently.
- The owner can end Antigravity's shift with `/orchestrator-end-shift` here (or by asking), or `/coder-end-shift` in
  the Antigravity panel. Both run `scripts/watch.py stop`, which leaves nothing behind when no shift is running.
- **Is the shift on?** `scripts/watch.py status` prints `SHIFT ON: waiting for a job`, `SHIFT ON: working on job
  <job>` or `SHIFT OFF` (read from `.handoff/shift-on`, which Antigravity's watcher keeps up to date). Never guess
  from the list of running programs.
- **Manual route:** after `/coder-take-job`, the report watcher marks that job's waiting baton as taken, so a later
  shift never hands out the same job again.

### After changing Antigravity's instructions
An Antigravity chat keeps the instructions it read when it started. After changing `AGENTS.md`, `docs/ROLES.md` or
anything in `.agents/` (also after a kit upgrade), tell the owner: in the Antigravity panel, click **+** (New
Conversation) and type `/coder-start-shift`; don't answer anything in the old chat.

### End of every session
Update the board's **Where we left off** box (date, where we are, what's next) so the next session, even weeks later,
starts from it.
