---
name: start-project
description: Start a new or ongoing project the way the owner's guideline says - guideline check, the work-mode question (Claude Code + Antigravity, Claude Code only, Antigravity only), then the brief or the existing plan. Only when the owner types /start-project.
disable-model-invocation: true
argument-hint: "[what to build, or what to do next]"
---

# /start-project

The owner wants this project started (or picked up) the way their guideline says.

1. Read `{{GUIDELINE_DIR}}\START-PROMPT.md` with the Read tool.
2. Follow **every step of the text in its box**, exactly, as if the owner had pasted it as this message. The owner's
   words after the command (if any) are the "My project" part: $ARGUMENTS
3. If they gave no words: ask for them at step 5 of that text, not before.
4. **If the project has screens** (after the brief, before the milestones): follow "How to use it at planning" in
   `{{GUIDELINE_DIR}}\ui-styles\README.md`: recommend **two** styles (and a variant) with their pictures, let the
   owner choose; then recommend **two colour palettes** with their pictures from
   `{{GUIDELINE_DIR}}\ui-styles\pictures\palettes\`, or "make your own"
   (`{{GUIDELINE_DIR}}\ui-styles\demo\palette-custom.html`, served on 127.0.0.1); then write `docs/DESIGN.md` from
   `{{GUIDELINE_DIR}}\ui-styles\CONTRACT-TEMPLATE.md`.

Never change the guideline folder from here. The kit itself is installed by `/work-mode` (step 4 of that text).
