# Role table and plan-by-plan setups

Part of the kit: don't edit it here; changes go into the kit and are installed from there.
This file holds the full three-model role table and all 7 plan-by-plan setups. A project's active setup and copied role map live in `SUBSCRIPTIONS.md`.

## Important rule: backups count per plan

Usage is counted **per plan**, not per individual model:
- **Claude Pro** covers Opus, Sonnet, and Haiku (separate Opus and Sonnet weekly limits are used where Claude Code reports them).
- **Google AI Pro** covers Gemini 4 Neon, Hydrogen, and Carbon in one shared Gemini group. Never pick a Claude model inside Antigravity (its limit there is too small).
- **ChatGPT Plus** covers GPT-6.2 Sol and Astra in Codex.

When a plan reaches **95%** of its 5-hour or weekly limit (or is marked `none` or `paused` in `SUBSCRIPTIONS.md`), `scripts/limits.py` skips every model on that plan and moves to the next backup on another active plan. If a role has no backup left, use the setup for the remaining active plans below; if nothing is left, stop and name the reset times. A window whose reset time has passed counts as 0%, so the role returns to its main model on the next job.

## Effort levels: never Low

The level in brackets is the effort to pick with the model: in Antigravity's and Codex's model picker, in Claude Code's `/model`; Claude Code's helpers set their own in their file (`effort:`).
- **High** for every role that thinks or judges: setup, planner, test designer, core and UI builders, reviewer, sign-off, security check.
- **Medium** for the simple roles: explorer, simple edits, records.
- **Never Low** (it lowers quality), and XHigh or above only when the owner asks (it uses much more of the plan).

---

## Full role table (all three plans active)

The test designer and the reviewer are never the model that built the feature, and come from another company whenever your active plans allow it. When Sol builds as a fallback, Opus reviews that feature.

| # | Role | When | Main | Fallback 1 | Fallback 2 | Hands over |
|---|---|---|---|---|---|---|
| 0 | Project setup (`setup`) | Once per project | Opus 5.5 (High), Claude Code | Sonnet 5.5 (High), Claude Code | Gemini 4 Neon (High), Antigravity | `AGENTS.md`, `docs/ROLES.md`, `SUBSCRIPTIONS.md`, `features.json`, start script, first commit (when using git) |
| 1 | Planner (`planner`) | Every feature | Opus 5.5 (High), Claude Code main chat (plan mode) | Gemini 4 Neon (High), Antigravity | GPT-6.2 Sol (High), Codex | `.handoff/<job>-spec.md` with acceptance criteria |
| 2 | Explorer (`explorer`) | Inside planner and builder turns | Haiku 5.5 (Medium), `scout` helper | Gemini 4 Hydrogen (Medium), Antigravity | GPT-6.2 Sol (Medium), Codex | Short summary with `file:line` |
| 3 | Test designer (`test-designer`) | Every feature, before code | GPT-6.2 Sol (High), Codex | Sonnet 5.5 (High), `test-designer` helper | Gemini 4 Hydrogen (High), Antigravity | Unit tests (+ one Playwright end-to-end test when the project has screens), from the spec only; `.handoff/<job>-tests.md` |
| 4a | Builder, core logic (`builder-core`) | Every feature | Gemini 4 Neon (High), Antigravity | Sonnet 5.5 (High), `builder` helper | GPT-6.2 Sol (High), Codex | Code that passes the tests, one commit (when using git), `.handoff/<job>-report.md` |
| 4b | Builder, UI (`builder-ui`) | Features with UI work | Sonnet 5.5 (High), `builder` helper | Gemini 4 Neon (High), Antigravity | GPT-6.2 Sol (High), Codex | Same as 4a |
| 4c | Builder, simple edits (`builder-light`) | Small changes | Gemini 4 Hydrogen (Medium), Antigravity | Haiku 5.5 (Medium), `builder-light` helper | GPT-6.2 Sol (Medium), Codex | Same as 4a |
| 5 | Reviewer (`reviewer`) | Every feature, fresh session | GPT-6.2 Sol (High), Codex | Opus 5.5 (High), `reviewer` helper | Sonnet 5.5 (High), `reviewer-backup` helper | `.handoff/<job>-review.md`: Approved, or numbered findings affecting correctness / guideline / `DESIGN.md` |
| 6 | Final sign-off (`signoff`) | Big or risky changes only (many files, logins, payments, user data) | Opus 5.5 (High), `signoff` helper | GPT-6.2 Astra (High), Codex | Gemini 4 Carbon (High), Antigravity | Go or no-go in `.handoff/<job>-signoff.md` |
| 7 | Security check (`security-check`) | Before a release, or when logins or payments change | Gemini 4 Carbon (High), Antigravity | Opus 5.5 (High), `security-check` helper | GPT-6.2 Astra (High), Codex | `.handoff/<job>-security.md` |
| 8 | Records (`recorder`) | End of every feature | Haiku 5.5 (Medium), `recorder` helper | Gemini 4 Hydrogen (Medium), Antigravity | GPT-6.2 Sol (Medium), Codex | Updated `.handoff/progress.md` (switches/baseline), `features.json`, board, README if needed |

---

## Plan-by-plan setups

Rule behind every setup: the test designer and reviewer are a different model from the builder, and from a different company whenever your active plans allow it. Effort levels as above (the role maps below name them).

| Plans active | Planner | Test designer | Builder | Reviewer | Notes |
|---|---|---|---|---|---|
| Claude + Google + ChatGPT | Opus 5.5 | Sol | Neon core, Sonnet UI, Hydrogen simple | Sol | Full setup |
| Claude + Google | Opus 5.5 | Sonnet 5.5, fresh session | Neon core and UI, Hydrogen simple | Opus 5.5, fresh session | Neon takes the UI so Sonnet can design the tests. Carbon for security, Haiku explores and records |
| Claude + ChatGPT | Opus 5.5 | Sol | Sonnet 5.5 core and UI, Haiku simple | Sol | Claude runs out first. Opus for security |
| Google + ChatGPT | Neon | Sol | Neon core and UI, Hydrogen simple | Sol | Two companies. Hydrogen explores and records, Carbon for security |
| Claude only | Opus 5.5 | Opus 5.5, fresh session | Sonnet 5.5, Haiku simple | Opus 5.5, fresh session | Best single plan: most usage a week, and three models to split the roles |
| Google only | Neon | Hydrogen, fresh conversation (Neon when Hydrogen builds) | Neon core and UI, Hydrogen simple | Carbon, fresh conversation, for important features; for small ones Hydrogen, or Neon when Hydrogen built it | One company, so the tests matter more. Carbon reviews use a lot of the 5-hour window, so keep them for features that matter |
| ChatGPT only | Sol | Sol, fresh session | Sol | Astra, fresh session, or Sol in a fresh session when Astra is out | Weakest setup: one company and the smallest allowance. Keep features small |

With one plan, best to weakest: Claude only, Google only, ChatGPT only. In every one-company setup, same-company review is weaker, so the tests matter more.

---

## Role maps to copy into SUBSCRIPTIONS.md

`/start-project` and `/subscriptions` copy the matching table below into the `## Roles in this project` section of `SUBSCRIPTIONS.md`.

### Setup: Claude + Google + ChatGPT

| Role | Main | Fallback 1 | Fallback 2 |
|---|---|---|---|
| setup | Opus 5.5 (High), Claude Code | Sonnet 5.5 (High), Claude Code | Gemini 4 Neon (High), Antigravity |
| planner | Opus 5.5 (High), Claude Code (plan mode) | Gemini 4 Neon (High), Antigravity | GPT-6.2 Sol (High), Codex |
| explorer | Haiku 5.5 (Medium), `scout` helper (Claude Code) | Gemini 4 Hydrogen (Medium), Antigravity | GPT-6.2 Sol (Medium), Codex |
| test-designer | GPT-6.2 Sol (High), Codex | Sonnet 5.5 (High), `test-designer` helper (Claude Code) | Gemini 4 Hydrogen (High), Antigravity |
| builder-core | Gemini 4 Neon (High), Antigravity | Sonnet 5.5 (High), `builder` helper (Claude Code) | GPT-6.2 Sol (High), Codex |
| builder-ui | Sonnet 5.5 (High), `builder` helper (Claude Code) | Gemini 4 Neon (High), Antigravity | GPT-6.2 Sol (High), Codex |
| builder-light | Gemini 4 Hydrogen (Medium), Antigravity | Haiku 5.5 (Medium), `builder-light` helper (Claude Code) | GPT-6.2 Sol (Medium), Codex |
| reviewer | GPT-6.2 Sol (High), Codex | Opus 5.5 (High), `reviewer` helper (Claude Code) | Sonnet 5.5 (High), `reviewer-backup` helper (Claude Code) |
| signoff | Opus 5.5 (High), `signoff` helper (Claude Code) | GPT-6.2 Astra (High), Codex | Gemini 4 Carbon (High), Antigravity |
| security-check | Gemini 4 Carbon (High), Antigravity | Opus 5.5 (High), `security-check` helper (Claude Code) | GPT-6.2 Astra (High), Codex |
| recorder | Haiku 5.5 (Medium), `recorder` helper (Claude Code) | Gemini 4 Hydrogen (Medium), Antigravity | GPT-6.2 Sol (Medium), Codex |

### Setup: Claude + Google

| Role | Main | Fallback 1 | Fallback 2 |
|---|---|---|---|
| setup | Opus 5.5 (High), Claude Code | Sonnet 5.5 (High), Claude Code | Gemini 4 Neon (High), Antigravity |
| planner | Opus 5.5 (High), Claude Code (plan mode) | Gemini 4 Neon (High), Antigravity | — |
| explorer | Haiku 5.5 (Medium), `scout` helper (Claude Code) | Gemini 4 Hydrogen (Medium), Antigravity | — |
| test-designer | Sonnet 5.5 (High), `test-designer` helper (Claude Code, fresh session) | Gemini 4 Hydrogen (High), Antigravity | — |
| builder-core | Gemini 4 Neon (High), Antigravity | Sonnet 5.5 (High), `builder` helper (Claude Code) | — |
| builder-ui | Gemini 4 Neon (High), Antigravity | Sonnet 5.5 (High), `builder` helper (Claude Code) | — |
| builder-light | Gemini 4 Hydrogen (Medium), Antigravity | Haiku 5.5 (Medium), `builder-light` helper (Claude Code) | — |
| reviewer | Opus 5.5 (High), `reviewer` helper (Claude Code, fresh session) | Sonnet 5.5 (High), `reviewer-backup` helper (Claude Code) | Gemini 4 Carbon (High), Antigravity |
| signoff | Opus 5.5 (High), `signoff` helper (Claude Code) | Gemini 4 Carbon (High), Antigravity | — |
| security-check | Gemini 4 Carbon (High), Antigravity | Opus 5.5 (High), `security-check` helper (Claude Code) | — |
| recorder | Haiku 5.5 (Medium), `recorder` helper (Claude Code) | Gemini 4 Hydrogen (Medium), Antigravity | — |

### Setup: Claude + ChatGPT

| Role | Main | Fallback 1 | Fallback 2 |
|---|---|---|---|
| setup | Opus 5.5 (High), Claude Code | Sonnet 5.5 (High), Claude Code | GPT-6.2 Sol (High), Codex |
| planner | Opus 5.5 (High), Claude Code (plan mode) | GPT-6.2 Sol (High), Codex | — |
| explorer | Haiku 5.5 (Medium), `scout` helper (Claude Code) | GPT-6.2 Sol (Medium), Codex | — |
| test-designer | GPT-6.2 Sol (High), Codex | Sonnet 5.5 (High), `test-designer` helper (Claude Code) | — |
| builder-core | Sonnet 5.5 (High), `builder` helper (Claude Code) | GPT-6.2 Sol (High), Codex | — |
| builder-ui | Sonnet 5.5 (High), `builder` helper (Claude Code) | GPT-6.2 Sol (High), Codex | — |
| builder-light | Haiku 5.5 (Medium), `builder-light` helper (Claude Code) | GPT-6.2 Sol (Medium), Codex | — |
| reviewer | GPT-6.2 Sol (High), Codex | Opus 5.5 (High), `reviewer` helper (Claude Code) | Sonnet 5.5 (High), `reviewer-backup` helper (Claude Code) |
| signoff | Opus 5.5 (High), `signoff` helper (Claude Code) | GPT-6.2 Astra (High), Codex | — |
| security-check | Opus 5.5 (High), `security-check` helper (Claude Code) | GPT-6.2 Astra (High), Codex | — |
| recorder | Haiku 5.5 (Medium), `recorder` helper (Claude Code) | GPT-6.2 Sol (Medium), Codex | — |

### Setup: Google + ChatGPT

| Role | Main | Fallback 1 | Fallback 2 |
|---|---|---|---|
| setup | Gemini 4 Neon (High), Antigravity | GPT-6.2 Sol (High), Codex | — |
| planner | Gemini 4 Neon (High), Antigravity | GPT-6.2 Sol (High), Codex | — |
| explorer | Gemini 4 Hydrogen (Medium), Antigravity | GPT-6.2 Sol (Medium), Codex | — |
| test-designer | GPT-6.2 Sol (High), Codex | Gemini 4 Hydrogen (High), Antigravity | — |
| builder-core | Gemini 4 Neon (High), Antigravity | GPT-6.2 Sol (High), Codex | — |
| builder-ui | Gemini 4 Neon (High), Antigravity | GPT-6.2 Sol (High), Codex | — |
| builder-light | Gemini 4 Hydrogen (Medium), Antigravity | GPT-6.2 Sol (Medium), Codex | — |
| reviewer | GPT-6.2 Sol (High), Codex | Gemini 4 Carbon (High), Antigravity | — |
| signoff | GPT-6.2 Astra (High), Codex | Gemini 4 Carbon (High), Antigravity | — |
| security-check | Gemini 4 Carbon (High), Antigravity | GPT-6.2 Astra (High), Codex | — |
| recorder | Gemini 4 Hydrogen (Medium), Antigravity | GPT-6.2 Sol (Medium), Codex | — |

### Setup: Claude only

| Role | Main | Fallback 1 | Fallback 2 |
|---|---|---|---|
| setup | Opus 5.5 (High), Claude Code | Sonnet 5.5 (High), Claude Code | — |
| planner | Opus 5.5 (High), Claude Code (plan mode) | Sonnet 5.5 (High), Claude Code | — |
| explorer | Haiku 5.5 (Medium), `scout` helper (Claude Code) | — | — |
| test-designer | Opus 5.5 (High), `test-designer` helper (Claude Code, fresh session) | Sonnet 5.5 (High), `test-designer` helper (Claude Code, only when Sonnet didn't build this feature) | — |
| builder-core | Sonnet 5.5 (High), `builder` helper (Claude Code) | — | — |
| builder-ui | Sonnet 5.5 (High), `builder` helper (Claude Code) | — | — |
| builder-light | Haiku 5.5 (Medium), `builder-light` helper (Claude Code) | Sonnet 5.5 (High), `builder` helper (Claude Code) | — |
| reviewer | Opus 5.5 (High), `reviewer` helper (Claude Code, fresh session) | Sonnet 5.5 (High), `reviewer-backup` helper (Claude Code, only when Sonnet didn't build this feature) | — |
| signoff | Opus 5.5 (High), `signoff` helper (Claude Code) | — | — |
| security-check | Opus 5.5 (High), `security-check` helper (Claude Code) | — | — |
| recorder | Haiku 5.5 (Medium), `recorder` helper (Claude Code) | — | — |

### Setup: Google only

| Role | Main | Fallback 1 | Fallback 2 |
|---|---|---|---|
| setup | Gemini 4 Neon (High), Antigravity | — | — |
| planner | Gemini 4 Neon (High), Antigravity | — | — |
| explorer | Gemini 4 Hydrogen (Medium), Antigravity | — | — |
| test-designer | Gemini 4 Hydrogen (High), Antigravity (fresh conversation; Neon (High) when Hydrogen builds) | — | — |
| builder-core | Gemini 4 Neon (High), Antigravity | — | — |
| builder-ui | Gemini 4 Neon (High), Antigravity | — | — |
| builder-light | Gemini 4 Hydrogen (Medium), Antigravity | — | — |
| reviewer | Gemini 4 Carbon (High), Antigravity (fresh conversation; Hydrogen (High) for small changes, Neon (High) when Hydrogen built) | — | — |
| signoff | Gemini 4 Carbon (High), Antigravity | — | — |
| security-check | Gemini 4 Carbon (High), Antigravity | — | — |
| recorder | Gemini 4 Hydrogen (Medium), Antigravity | — | — |

### Setup: ChatGPT only

| Role | Main | Fallback 1 | Fallback 2 |
|---|---|---|---|
| setup | GPT-6.2 Sol (High), Codex | — | — |
| planner | GPT-6.2 Sol (High), Codex | — | — |
| explorer | GPT-6.2 Sol (Medium), Codex | — | — |
| test-designer | GPT-6.2 Sol (High), Codex (fresh session) | — | — |
| builder-core | GPT-6.2 Sol (High), Codex | — | — |
| builder-ui | GPT-6.2 Sol (High), Codex | — | — |
| builder-light | GPT-6.2 Sol (Medium), Codex | — | — |
| reviewer | GPT-6.2 Astra (High), Codex (fresh session) | GPT-6.2 Sol (High), Codex (fresh session) | — |
| signoff | GPT-6.2 Astra (High), Codex | GPT-6.2 Sol (High), Codex | — |
| security-check | GPT-6.2 Astra (High), Codex | GPT-6.2 Sol (High), Codex | — |
| recorder | GPT-6.2 Sol (Medium), Codex | — | — |
