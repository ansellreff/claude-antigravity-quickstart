# Push and website check (Claude Code)

Part of the kit. Claude Code reads this file in full **before every push or merge** to GitHub and before the
website check after it. Don't edit it here.

## Before every push (GitHub) and after it (website)
- Push or merge only with the owner's OK for that push.
- First run `.venv\Scripts\python.exe scripts\pushcheck.py`: checks for private words (`.antigravity-kit/private-words.txt`, local only) and secrets without showing them. Push only on `RESULT: PASS`; on `FAIL`, report where (never the value) and fix first.
- **Old git history (`--accept-history`):** only for a **private** repository and only with the owner's OK — record the decision in `docs/DECISIONS.md`. `pushcheck.py --accept-history` checks full history, reports counts/places only, and saves HEAD in `.antigravity-kit/pushcheck-accepted.txt` (local only, never pushed). Before making a repository public, always run `pushcheck.py --all` (ignores the accepted commit).
- **Vercel projects:** keep non-website files out of the website (manual K37). After pushing, check preview/live URLs with `.venv\Scripts\python.exe scripts\webcheck.py <address> --pages / ... --hidden /docs/ROLES.md /AGENTS.md ...` if `--web` is installed. Locked previews: owner signs in once in its window.
