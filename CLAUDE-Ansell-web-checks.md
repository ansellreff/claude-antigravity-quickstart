# Guideline details: web checks

Part of the owner's guideline `CLAUDE-Ansell.md` (version 2.15, chapter 10). It lies next to that file and is
read in full at the moment the guideline names. **Must** = the owner's rules; **Should** = good practice.

## 10. Testing, releasing and after release (web checks)
**Must**
- **Web checks with Playwright, done by Claude itself:** pages load, links work, private files give 404,
  screenshots (phone and PC, light and dark).
  - `playwright` in the project's `.venv` (Python) or `@playwright/test` in its `node_modules`, fixed version.
  - Use the PC's Microsoft Edge (`channel="msedge"`). If a downloaded browser is ever needed,
    `PLAYWRIGHT_BROWSERS_PATH` = the project's `.tools\ms-playwright`.
  - **Locked Vercel previews:** Google refuses sign-in in a Playwright browser. Ask the owner once per project, and
    log it: (1) unlock previews (Settings → Deployment Protection → Vercel Authentication off; only without private
    data); (2) Vercel's test key (Protection Bypass for Automation) in `.env`, sent by the check script; or (3) sign
    in without Google (Vercel's e-mail code or GitHub's own password). Never hide the automation from Google's check.
  - Other sign-ins: a visible window with a profile in `.tools\playwright-profile` (never pushed), signed in once by
    the owner. Never use tokens or passwords saved for something else.
  - One shared check script per project (for example `scripts/webcheck.py`) that reports passes and failures.
