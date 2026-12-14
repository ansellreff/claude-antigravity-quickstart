# Shift, alarms and self-check (Claude Code)

Part of the kit. Claude Code reads this file in full **at any watcher alarm** (`TOOL STOPPED`, `TOOL QUIET`,
`PAUSE SKIPPED`, `NO REPORT`), **before requesting a self-check or reading a problem in one, before ending or
checking a shift, and after changing a tool's instructions** (also after a kit upgrade). Don't edit it here.

## Health alarms

- **`TOOL STOPPED: <tool>: <reason>`.** The watcher has checked for a definite stop and paused that tool. Re-run
  `limits.py <role>` for the fallback. Keep the same snapshot, re-route with "Already changed (finish or check these,
  don't start over)" from route step 2, and tell the owner what moved. If the watcher printed `PAUSE SKIPPED`, confirm
  the pause before moving the job.
- **`TOOL QUIET: <tool>: no sign of life for <n> minutes`.** Leave the current assignment in place. Offer to look
  at the tool's panel, restart its shift, or pause the role after the owner's OK and re-route it.
- After either alarm, restart `watch.py report <job>` with the original `--role` when present. It reuses the job's
  snapshot. If a notification was skipped, give the owner the alarm in this chat.

## Antigravity's self-check
- Runs at every shift start and writes `.handoff/SELFCHECK-report.md` (proposes fixes only). To request one (after owner's OK): rename old report to `.handoff/SELFCHECK-report-previous.md`, start `watch.py report SELFCHECK` in the background, and create `.handoff/ready/SELFCHECK.ready`.
- **Problem found:** explain in plain words, verify the proposal, write a kit fix job for owner's OK, then update the kit, run `selftest.py --scenarios`, raise kit version, update KNOWN ISSUES, and re-install here.

## Watchers and the shift
- Both watchers share `WAIT_MINUTES` in `scripts/watch.py` (120 minutes); Claude Code does not cut off background commands at 10 minutes, so the script's limit is the real one. On `NO REPORT`, tell the owner; don't restart silently.
- End shift: `/orchestrator-end-shift` here or `/coder-end-shift` in the tool's panel (both run `scripts/watch.py stop`).
- **Is the shift on?** Check with `scripts/watch.py status` (`SHIFT ON: waiting...` / `working...` / `SHIFT OFF`); never guess.
- **Manual route:** after `/coder-take-job`, the report watcher marks `<job>.ready` as `.taken` so a later shift won't repeat it.

## After changing Antigravity's instructions
After changing `AGENTS.md`, `docs/ROLES.md`, `docs/CODER-RULES.md`, or `.agents/` (or after a kit upgrade), tell the owner to click **+** (New Conversation) in Antigravity's panel and type `/coder-start-shift`; don't answer anything in the old chat.
