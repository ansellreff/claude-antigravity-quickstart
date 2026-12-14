---
name: subscriptions
description: Confirm or update the project's AI plans and role map. Use for /subscriptions, during /start-project before setup, or at session start when a plan's pause date has passed.
---

# /subscriptions

Use plain language and wait for the owner's answers before changing their plan settings.

1. **Show the last-known plans.** During `/start-project`, read `<guideline folder>\.tools\subscriptions-last.md`
   for Claude Pro, Google AI Pro, and ChatGPT Plus. During a project, use its `SUBSCRIPTIONS.md` first. If a
   source is missing or still says "not checked yet", use the other confirmed source if available. Show the three
   statuses and ask **"Are these still your plans?"** (Yes / Change). If there is no confirmed copy, say so and
   collect each answer instead of treating the starter's examples as confirmed.
2. **Confirm any changes.** On Change, ask one question per plan with **Active / None / Paused until a date or time**.
   Use the owner's local time, for example `paused until 13 Dec 2026 21:28`. A date alone lasts through that day.
   Mid-project use `.venv\Scripts\python.exe scripts\limits.py show` (or reuse its
   result from this session). If a plan looks inactive, offer **Still active** first, then **None** and
   **Paused until a date**. For Claude, say that no reading for 24 hours can also mean the owner simply worked in
   mode 3 or 4. Usage near or at a limit leaves a plan active.
3. **At the start of a session**, if the pause time passed, ask whether that plan is active again. Offer
   **Active again / None / Paused until a new date or time**. Until the owner answers, keep the saved pause and skip the
   plan's roles. If the owner confirms no plans are active, explain and stop before making any changes.
4. **Update the project's `SUBSCRIPTIONS.md`.** Use the existing file or the kit's `starters/SUBSCRIPTIONS.md`
   structure. Set **Last checked** to today's date and **Active setup** to the confirmed combination. Copy the
   matching **Setup** table into **Roles in this project** from `docs/FALLBACKS.md` (the kit's
   `template/docs/FALLBACKS.md` before installation). Keep other notes. When a pause is pending, only count the
   confirmed active plans for this role map.
5. **Remember the plans locally.** Find the guideline folder used by the owner's personal Claude instructions
   if `/start-project` did not supply it. Keep only the three confirmed statuses and the check date in
   `<guideline folder>\.tools\subscriptions-last.md`. Before writing, check that Git ignores the path and it is
   untracked. Add `/.tools/subscriptions-last.md` to the guideline folder's `.gitignore` if needed. If it is
   already tracked or you cannot verify its protection, leave the local copy alone and tell the owner.
6. **After a mid-project confirmation**, append one dated line to `.handoff/progress.md` with the plan statuses
   and the chosen role map. If the main tool for the project changed, suggest the work mode that fits. For one
   active plan, suggest `/work-mode 2` for Claude only, `/work-mode 3` for Google only, or `/work-mode 4` for
   ChatGPT only. For more than one, show who plans and builds from the new role map and suggest mode 1 when
   coordinating work across tools. Let the owner choose when to switch.

## Pause or resume a role

Offer **Pause a role** and **Resume a role** in a project with the kit. For either option, confirm the role
(or `all` for every role of that tool) and the tool (Claude Code, Antigravity or Codex). For a pause, also confirm
the local end date and time or `back`, and a brief reason on one line. Show the exact command and run it after the
owner's OK. The command writes the Paused roles table and the progress log.

- Pause `.venv\Scripts\python.exe scripts\limits.py pause --role <role|all> --tool "<tool>" --until "<date and time or back>" --why "<reason>"`
- Resume `.venv\Scripts\python.exe scripts\limits.py resume --role <role|all> --tool "<tool>"`
