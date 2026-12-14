# AI subscriptions
Last checked: not checked yet (run /start-project or /subscriptions)
Active setup: not set yet

| Plan | Status | Tool | Notes |
|---|---|---|---|
| Claude Pro | active | Claude Code | |
| Google AI Pro | active | Antigravity | Gemini models only. Claude models inside Antigravity: not used (limit too small) |
| ChatGPT Plus | active | Codex | |

Status is one of `active`, `none`, or `paused until <date and time>`. A date alone means the end of that local day.
Never record "out of usage" here — a plan at its limit stays `active` and its roles move to their backups until reset.

## Paused roles

| Role | Tool | Until | Why |
|---|---|---|---|

Use `limits.py pause` or `limits.py resume` to change this table. A pause can apply to one role or `all` roles for
the named tool. Use local date and time, or `back` for a pause that stays in place until the tool returns.

## Roles in this project
(Filled in from `docs/FALLBACKS.md` by `/start-project` or `/subscriptions`.)

| Role | Main | Fallback 1 | Fallback 2 |
|---|---|---|---|
