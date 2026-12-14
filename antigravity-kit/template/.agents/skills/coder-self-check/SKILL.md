---
name: coder-self-check
description: Coder role. Check that your side of the Claude Code + Antigravity setup still works (Google may update Antigravity at any time), find the cause of any problem and propose a fix for Claude Code. Run at every shift start (step 0 of /coder-start-shift), when the watcher reports job SELFCHECK, or when the owner types /coder-self-check.
---

# /coder-self-check

You are on shift (Antigravity or Codex). This check makes sure the hand-off between Claude Code and you still works, for
example after an extension update. The owner supervises **from the Claude Code chat only**: never ask the owner anything
here and never wait for "yes". **If you are Codex: add `--tool codex`** to any `watch.py` command; for a normal job
baton, read its `role:` line and follow the matching prompt in `docs/prompts/`.

**You only check and propose. You never fix the kit yourself**: no edits to `scripts/`, `docs/`, `.agents/`,
`.claude/`, `AGENTS.md`, `CLAUDE.md` or `.antigravity-kit/`. Claude Code turns your proposal into a fix job for the
owner's OK.

## Steps

1. **Run the check script** (pre-approved, it changes nothing in the project), straight away without asking:
   `.venv\Scripts\python.exe scripts\selftest.py --coder`
   It takes about 15 seconds and prints one line per check (`PASS`, `WARN` or `FAIL`) and a last line `RESULT: ...`.
   If the command itself can't run (for example `.venv` is missing), that is a FAIL: note the exact error.
2. **Check your own abilities** (answer each honestly from what you actually did in this chat):
   1. You read `AGENTS.md` and `docs/ROLES.md` at the start of this chat.
   2. You can see the commands `/coder-start-shift`, `/coder-take-job`, `/coder-end-shift` and `/coder-self-check`.
   3. You ran step 1 without an approval question appearing. If an approval question did appear, that is a FAIL.
   4. You can run a command in the background and carry on by yourself when it ends (step 1 is enough proof if you
      ran it that way; otherwise say what happened).
3. **If the script printed a WARN that the extension version changed:** do the deeper check. If you can read web
   pages, open the change notes link the script printed and look for anything about: skills or slash commands,
   `AGENTS.md`, running terminal commands, background commands, approval or permission settings. Note what you found.
   If you can't read web pages, say so.
4. **For every FAIL or WARN:** find the most likely cause and write a **proposed fix**: which file, what to change, and
   why. Don't make the change.
5. **Write the report** `.handoff/SELFCHECK-report.md` (replace the old one):
   - First line: `Self-check · <date and time> · RESULT: PASS` (or `PROBLEM FOUND`)
   - If everything passed: one line, "All checks passed (extension <version>)." Nothing more.
   - Otherwise these parts:
     1. What failed or changed (the script's lines, and your own ability checks)
     2. Likely cause
     3. Proposed fix (file, change, why)
     4. Can the shift still run? (yes / no, and why)
6. **Tell the owner here in one sentence**, then carry on:
   - all passed: "Self-check passed."
   - a problem: "Self-check found a problem; details are for Claude Code in .handoff/SELFCHECK-report.md."
7. **What next:**
   - Came from `/coder-start-shift` step 0: continue the shift, unless your report says the shift can't run (for
     example the watcher itself failed). Then say "Shift paused: the self-check found a problem. Please tell Claude
     Code." and stop.
   - Came from the watcher (job `SELFCHECK`): end with "DONE: job SELFCHECK is over to Claude Code for review." and
     go back to waiting for jobs.
   - The owner typed `/coder-self-check`: stop after step 6.
