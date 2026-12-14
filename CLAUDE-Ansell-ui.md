# Guideline details: the user interface

Part of the owner's guideline `CLAUDE-Ansell.md` (version 2.15, chapter 8). It lies next to that file and is
read in full at the moment the guideline names. **Must** = the owner's rules; **Should** = good practice.

## 8. The user interface
**Must**
- **A chosen style** from the style database `ui-styles\` next to this file: recommend **two** with their pictures;
  the owner chooses. Write it in `docs/DESIGN.md` from `ui-styles\CONTRACT-TEMPLATE.md`; every page follows it.
- **A chosen colour palette** right after the style, from the same database or made there (from codes, one colour, a
  picture or Adobe Color): recommend **two**; the owner chooses. It goes in `docs/DESIGN.md` with its 60 · 30 · 10
  table; every colour on every page comes from its 5 core colours, checked (also chart colours, for colour
  blindness). How: "How to use it at planning" in `ui-styles\README.md`.
- **Known bugs never happen:** the style contract lists each with its prevention and a check; the Reviewer ticks
  every one on the screenshots.
- **Contrast is checked before building**, against the real background (also behind glass or gradients).
- **Readable:** large enough text, checked contrast, no pure white or black, touch targets at least 44 px, light and
  dark mode, phone and PC.
- **Consistent:** styles in one shared place; a UI change applies to every page; new pages use the shared parts;
  after a UI change, screenshot every page type in both themes.
- **Organised:** every feature has a proper home (tab, menu, settings page), never a random button. Simple and
  professional.
- **Nothing cut off:** text, numbers and table columns fully readable.
- **Plain messages:** success; errors (what went wrong, how to fix it); empty screens (what to do first).

**Should**
- Buttons say exactly what they do ("Save expense"); the same action keeps the same name everywhere.
- Ask before anything destructive ("Delete 3 items?"); offer undo.
- Visible keyboard focus, screen-reader labels on icons, "reduce motion" respected, animation only where it explains
  something.
- Something shows within a second; long jobs show progress.
- All tabs fit a 375 px phone (a test checks it); date fields show the date in words ("Tuesday, 8 Dec 2026"); words
  never break in the middle; charts fill their box; phone pages also get window-sized screenshots.
- The style database is refreshed every December and when the owner asks, with its own version log.
