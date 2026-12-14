---
name: start-project
description: Start a new project or pick up an ongoing project. Check plans and work mode, and prepare an ongoing project for its first kit install. Only when the owner types /start-project.
disable-model-invocation: true
argument-hint: "[what to build, or what to do next]"
---

# /start-project

The owner wants this project started (or picked up) the way their guideline says.

**Ongoing project without `.antigravity-kit/installed.json`:** read the owner's guideline and the existing project
plan. Follow "Adopt the kit in an ongoing project" in the sibling command's [setup.md](../work-mode/setup.md) before
asking for a work mode. Use the results when following `START-PROMPT.md` and call `/work-mode` for the usual preview.
Keep the existing goal and plan. Reuse the completed adoption steps and the confirmed plans in this session.

**New project or a project that already has the kit**

1. **Plans first.** Read `{{GUIDELINE_DIR}}\antigravity-kit\template\.claude\skills\subscriptions\SKILL.md`
   and follow its startup steps. Use `{{GUIDELINE_DIR}}` as the guideline folder. Stop here if no plan is active.
2. Read `{{GUIDELINE_DIR}}\START-PROMPT.md` with the Read tool.
3. Follow the steps of the text in its box as if the owner had pasted it as this message. If it asks about plans
   again, use the confirmed answer. At the mode question include mode 4 (Codex only) and use the active plans to
   recommend the matching mode. The owner's
   words after the command (if any) are the "My project" part: $ARGUMENTS
4. If they gave no words: ask for them at step 5 of that text, not before.
5. **If the project has screens** (after the brief, before the milestones): follow "How to use it at planning" in
   `{{GUIDELINE_DIR}}\ui-styles\README.md`: recommend **two** styles (and a variant) with their pictures, let the
   owner choose; then recommend **two colour palettes** with their pictures from
   `{{GUIDELINE_DIR}}\ui-styles\pictures\palettes\`, or "make your own"
   (`{{GUIDELINE_DIR}}\ui-styles\demo\palette-custom.html`, served on 127.0.0.1); then write `docs/DESIGN.md` from
   `{{GUIDELINE_DIR}}\ui-styles\CONTRACT-TEMPLATE.md`.

The only guideline-folder changes here are the last-known plans and their Git ignore rule when needed. The kit
itself is installed by `/work-mode` (step 4 of that text).
