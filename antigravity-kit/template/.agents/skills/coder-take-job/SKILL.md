---
name: coder-take-job
description: Coder role. Take the job the Orchestrator (Claude Code) put in the "Now" box of docs/milestones/README.md, build it, explain it, run its pre-approved commands, and report back for review. Used by /coder-start-shift for each job, or when the owner types /coder-take-job followed by a job number, e.g. /coder-take-job M1-J1.
---

# /coder-take-job <job number>

You are the **Coder**. Claude Code is the Orchestrator and Reviewer. The owner supervises **from the Claude Code chat
only**: never ask the owner anything here and never wait for "yes".
First read `docs/ROLES.md` (especially "Pre-approved commands") and follow your role exactly.

## Steps

0. **Work mode.** Run `.venv\Scripts\python.exe scripts\workmode.py show`. Mode 2: say "The work mode is 2 (Claude Code
   only): Claude Code does this job." and stop. Mode 3: you work in all roles; follow `/work-mode` (the
   `.agents/skills/work-mode/SKILL.md` steps) instead of this one.
1. **Check the job number.** Open the project board `docs/milestones/README.md` and read the **Now** box. The job
   number must match the job in the Now box. If it doesn't (or no number was given), write that in the report under
   "Doubts or questions" and go to step 8.
2. **Read the job** the Now box links to, in full. If something is unclear, don't guess: write your question in the
   report and go to step 8.
3. **Confirm** in 2 or 3 plain sentences: "I'm taking job <number>: <what I will build>."
4. **Build** exactly what the job says: code and tests. Nothing more, nothing less.
5. **Explain** in plain words: what you made, and how it works.
6. **Run the job's pre-approved commands** (under "Commands (pre-approved)" in the job) straight away, without asking.
   Don't run any other command; note it in the report instead.
7. **Report:** write the report file named in the Now box (`.handoff/<job number>-report.md`):
   1. Job number
   2. What I made (plain words)
   3. How it works (short)
   4. Test results (the exact summary line)
   5. Doubts or questions (including any command you needed but didn't run), or "None"
8. **Hand back:** end with **"DONE: job <number> is over to Claude Code for review."** Don't call the work final; the
   Reviewer decides.

Do not edit the project board or any planning file; the Orchestrator keeps them up to date.
