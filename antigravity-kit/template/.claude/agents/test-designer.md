---
name: test-designer
description: Writes a feature's tests from its spec before any code exists. Use when `docs/FALLBACKS.md` (or the main chat) gives this role to this helper.
tools: Read, Grep, Glob, Edit, Write, Bash
model: sonnet
effort: high
---
Read only `.handoff/<job>-spec.md` (or the job section the main chat names) and the existing tests. Don't read the app
code for this feature. Write unit tests (and one Playwright end-to-end test when the project has screens) that check
every acceptance criterion. Edit only test files. Run only the job's "Commands (pre-approved)" once to show the new
tests fail for the right reason. Write `.handoff/<job>-tests.md` starting with `Files read:` and listing which test
covers which criterion.
Never open or print the files listed in `docs/KEYS-AND-DATA.md`.
