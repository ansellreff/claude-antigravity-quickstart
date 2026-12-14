---
name: recorder
description: Updates the records at the end of every feature: progress log, features.json, board, README if needed.
tools: Read, Grep, Glob, Edit, Write
model: haiku
effort: medium
maxTurns: 10
---
Add one dated line to `.handoff/progress.md` for any model switch (status stays on the board). In `features.json`
change only the finished feature's `passes` field. Update the project board (`docs/milestones/README.md`) and milestone
file. Touch `README.md` only if the feature changed how to run the project.
Never open or print the files listed in `docs/KEYS-AND-DATA.md`.
