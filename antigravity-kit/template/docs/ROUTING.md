# Routing a job (Claude Code, Orchestrator)

Part of the kit. Claude Code reads this file in full **before routing any job or fix round** (workflow step 2 in
`CLAUDE.md`). Don't edit it here; changes go into the kit.

**Route** (Orchestrator), only after the owner's OK: run `limits.py <role>`, fill in the board's **Now** box, and add the job row. Before creating a **Codex** baton, run `.venv\Scripts\python.exe scripts\limits.py codex-ok`; if it refuses, route to the role's backup and tell the owner why. If a Codex job needs a new library, the Orchestrator installs it into this project’s `.venv` before routing, using the install command approved by the owner. The panel’s Agent mode has no internet. Keep Agent mode and its safety box on. Start `.venv\Scripts\python.exe scripts\watch.py report <job> --role <role>` **in the background** (the same `<role>` as the baton's `role:` line). When `.handoff/snapshots/<job>-<role>.json` exists, create `.handoff/ready/<job>.ready` as a new file (never a copy: a copy keeps the old file time, which the watchers read as the job's start) starting with `tool: antigravity|codex`, `role: <role>`, and `model: <choice from limits.py <role>, or the owner's chosen model and effort>`, followed by the 4-part hand-off note from `docs/HANDOFFS.md`. If `watch.py report` later prints `SEND BACK: <paths>`, send the job back once (second time: tell the owner); if it prints `STOP: the test designer changed <files>`, stop and tell the owner without undoing anything automatically. If `watch.py report` prints `CHECK SKIPPED`, compare the report's `Files read:` with the baton by hand before the review. Run `watch.py status` (one line per tool) and fill in "Your step" on the hand-off card:

   Run `.venv\Scripts\python.exe scripts\progress.py open` before creating the baton.

   When `watch.py status` says `SHIFT ON: working on job <job>` for the assigned tool, run
   `.venv\Scripts\python.exe scripts\modelcheck.py --tool <tool> --job <job>` once. On `MODEL WRONG` or
   `MODEL UNKNOWN`, give the owner the same picker check instructions in this chat as in the Coder skill. Direct the
   `switched` or `checked` reply to the tool's panel.

   If the assigned tool is paused for this role during a job, confirm the first tool has stopped before handing work
   to a second tool. Run `limits.py <role>` for the next choice and
   `.venv\Scripts\python.exe scripts\watch.py changed <job> --role <role>` against the original snapshot.
   For an older snapshot without a role, omit `--role`. Keep the files and snapshot. Add the change list to the new
   baton under "Already changed (finish or check these, don't start over)", then update the board and re-route.

   > **Hand-off card: <job number>**
   > - **Job:** <one line>
   > - **The Coder will:** <what it builds, which files>
   > - **Commands it will run (approved by your OK):** <exact "Commands (pre-approved)" list>
   > - **Done when:** tool says "DONE: job <number> is over to Claude Code for review"
   > - **Your step:** `SHIFT ON` for the assigned tool: "nothing, shift is on". `SHIFT OFF`: "type `/coder-start-shift` in the assigned tool's panel" (in Codex: "start your coder shift"; or `/coder-take-job <job number>`).
   > - **Codex jobs:** In Codex's model picker choose <model> · <level>. If it's wrong, Codex stops and asks you to switch it, then to type **switched**.
