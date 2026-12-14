# Guideline details: documentation

Part of the owner's guideline `CLAUDE-Ansell.md` (version 2.15, chapter 6). It lies next to that file and is
read in full at the moment the guideline names. **Must** = the owner's rules; **Should** = good practice.

## 6. Documentation
**Must: version log**
- Every release gets a version (`1.0`, `1.1`, `2.0`: big change = first number) and an entry in `CHANGELOG.md`:
  version, date, short title, what changed **in plain words for the user**.
- The version shows **in the app** (footer, settings page or `version` command), and a **"What's new" page** shows
  the log, newest first.
- **Data files** (a spreadsheet, database, document the app works on) have their own version log: version, title,
  changes and a **checkpoint** (a full safety copy, ch. 9), visible to the owner.
- Releases on the same day may be one version: ask the owner which they prefer.

**Must: user guide**
- Every project has a user guide for the person who uses the app, **opened from inside the app** (Help menu, a
  `help` command, a guide sheet). Its master copy lives in the project.
- One part per feature, always in this order: what it does; how to use it, step by step; rules and limits; an
  example. Plain words, short sentences, the owner's terms, a table of contents, screenshots or examples where they
  help.
- **The guide changes in the same release as the feature**, and shows its own version and date.

**Must: tracking files**
| File | Holds | Updated |
|---|---|---|
| `PROJECT-PLAN.md` | Overview, status, rules, how to run it | When a status or rule changes |
| `docs/milestones/` | One file per milestone + a table in `README.md` (the board) | Whenever something is done; read every session |
| `docs/ISSUES.md` | Every problem: #, issue, how it was handled, where to look | With the milestone update |
| `docs/SETTINGS.md` | Every setting the owner asked to be changeable: where, what, default | After every layout change |
- When the owner asks "what changed?", compare exactly the settings in `docs/SETTINGS.md` and report before → after.
- Every closing report also says what went wrong and what was done about it.

**Should:** `README.md` (what it is, how to start it, where things are) · `docs/BRIEF.md` · `docs/DECISIONS.md`
(every important choice: what, the other options, why) · `docs/ACCOUNTS.md` · `docs/TROUBLESHOOTING.md` (what the
owner sees, what to do; fed from the issues log) · a short project `CLAUDE.md` with links to `docs/`.
