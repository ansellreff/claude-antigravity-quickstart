---
name: usage
description: Show current usage for Claude Pro, Google AI Pro, and ChatGPT Plus in plain words. Use when the owner types /usage or asks how much usage is left.
disable-model-invocation: true
---

# /usage

Check current usage for all three plans and explain it in plain words.

1. Run `.venv\Scripts\python.exe scripts\limits.py show`.
   - This reads Claude's saved status-line reading and checks Antigravity and Codex without spending any AI usage (recent readings under 5 minutes old are reused).
2. Show the owner **one plain line per plan** (Claude Pro, Google AI Pro, ChatGPT Plus):
   - the 5-hour and weekly percentages used (and the reset time if either window is at 95% or more);
   - if a plan is `none` or `paused`, say so plainly;
   - if a plan is `unknown`, give the short reason (for example, Claude's reading appears after the first reply, or a tool wasn't found) and note that work still goes ahead;
   - if a plan **looks inactive**, state the reason in plain words and ask the owner to run `/subscriptions` (roles on that plan use their backups for this job only; nothing is switched off automatically).
3. If the output says plans were last checked more than 30 days ago, or that a paused plan's date has passed, remind the owner to run `/subscriptions`.
4. If Claude Pro itself is at **95% or more** on either window, tell the owner plainly and offer `/work-mode 3` (Antigravity only) or `/work-mode 4` (Codex only) until reset.
