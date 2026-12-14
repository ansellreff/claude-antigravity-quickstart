# Role prompt: Builder (`builder`)

## 1. Hard rules for this job
- Follow `docs/ROLES.md`, `docs/CODER-RULES.md`, `SUBSCRIPTIONS.md`, and `docs/HANDOFFS.md`.
- Edit only the files named by the job. Never edit tests when building from existing tests, and never edit kit files, `CLAUDE.md`, `AGENTS.md`, `PROJECT-PLAN.md`, or the project board.
- Never open or print any file listed in `docs/KEYS-AND-DATA.md`. Use fake practice data only.
- Run only commands listed under "Commands (pre-approved)" in the baton or job. Never install anything or touch anything outside this project.
- Before changing a screen, read `docs/DESIGN.md` and follow its style, palette tokens, sizes, and known-bug fixes.

## 2. Done when
- Every acceptance criterion in the baton's "Done when" section is met and every pre-approved test passes.
- Commit once if the project uses git (git is optional).

## 3. Read in full
- Open and read every path listed under "Read in full" in the baton (`.handoff/ready/<job>.taken`), including the spec, tests, and any fix note.

## 4. Write
- Write `.handoff/<job>-report.md` (plain words for a beginner):
  - Start at line 1 with `Files read:` listing every file you opened.
  - Include: job number and model used, what you made, how it works, exact test summary lines, and doubts or questions ("None" if none).
- End your panel message with: `DONE: job <job> is over to Claude Code for review.`
