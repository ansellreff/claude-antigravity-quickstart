# Work modes: switching and picking up

Part of the kit: don't edit it here. Both AIs follow these steps when the owner types `/work-mode`, in Claude Code or
in Antigravity's panel. Who does what in each mode: [docs/ROLES.md](ROLES.md).

| Mode | Words that also work | Who works | The owner chats in |
|---|---|---|---|
| 1 | `both` | Claude Code plans and reviews, Antigravity codes | Claude Code |
| 2 | `claude` | Claude Code does everything | Claude Code |
| 3 | `antigravity` | Antigravity does everything | Antigravity's panel |

Commands (pre-approved in every mode, they only read or change the mode file, the board line and the stop signal):
- `.venv\Scripts\python.exe scripts\workmode.py show`
- `.venv\Scripts\python.exe scripts\workmode.py progress`
- `.venv\Scripts\python.exe scripts\workmode.py set <mode> --by "Claude Code"|"Antigravity" --reason "<owner's words>"`

## `/work-mode` with nothing after it: show
Run `workmode.py show` and tell the owner in one or two plain sentences: the mode, what it means, and how to switch.
In Antigravity's panel while the mode is 3: also **pick up** (below).

## `/work-mode <mode>`: switch
1. **Where things stand:** run `workmode.py show` and `workmode.py progress`, and read the board's Now box.
2. **Same mode:** say so; nothing changes (Antigravity in mode 3: pick up).
3. **A job in progress** (from `progress`):
   - *report written, not reviewed yet*: the new mode's reviewer reviews it next (mode 1 or 2: Claude Code; mode 3:
     Antigravity);
   - *started, no report yet*: the work stopped half-way. The new mode's coder checks which of the job's files exist
     and what they hold, and finishes the job (mode 1: Claude Code routes it again; modes 2 and 3: the working AI
     finishes it itself);
   - *waiting for the Coder* (baton not taken): in mode 2 or 3 the working AI does that job itself; the baton stays
     and is harmless.
4. **Switch:** `workmode.py set <mode> --by "<who you are>" --reason "<the owner's words, short>"`. It writes the mode,
   updates the board's work-mode line, and ends Antigravity's shift when leaving mode 1.
5. **Record:** in the board's Now box, the next step for the owner; under "Where we left off", one line: "Switched to
   mode <n> (<date>): <reason>".
6. **Next, by the new mode:**
   - **Mode 1:** tell the owner to type `/coder-start-shift` in Antigravity's panel (click **+** first if that chat was
     working in mode 3). Claude Code first catches up (below), then carries on as Orchestrator and Reviewer.
   - **Mode 2:** Claude Code catches up and carries on in all three roles. Antigravity does nothing in this project.
   - **Mode 3:** switched from Claude Code: tell the owner "In Antigravity's panel, click **+** and type `/work-mode`".
     Switched in Antigravity's panel: pick up straight away.
7. **Tell the owner** in plain words: the new mode, who works now, what happens next, what the owner types where.

## Picking up (catching up)
Whenever an AI starts working in a mode, or after a switch, it reads before it acts:
1. The owner's guideline: Claude Code has it loaded; **Antigravity reads `.antigravity-kit/guideline/CLAUDE-Ansell.md`
   completely** (if it is missing: tell the owner "Claude Code must re-run /work-mode to copy your guideline in", and
   work only on what the owner confirms).
2. **Mode 3 style and palette choice (projects with screens):** when planning a project with screens (after the brief,
   before writing the milestones), follow "How to use it at planning" in
   `.antigravity-kit/guideline/ui-styles/README.md`: recommend **two** styles (and a variant) from
   `.antigravity-kit/guideline/ui-styles/` (the owner views the style pictures in their guideline folder's
   `ui-styles\pictures\`), let the owner choose; then recommend **two colour palettes** from
   `.antigravity-kit/guideline/ui-styles/palettes.json` (the owner views the palette pictures in their guideline
   folder's `ui-styles\pictures\palettes\`, or uses "make your own" from `ui-styles\demo\palette-custom.html`, served
   on 127.0.0.1); then write `docs/DESIGN.md` from `.antigravity-kit/guideline/ui-styles/CONTRACT-TEMPLATE.md`.
3. The project's goal and rules: `CLAUDE.md` (the project's own part, above the kit's section), `PROJECT-PLAN.md` and
   `docs/BRIEF.md` (if there).
4. Where things stand: the board (`docs/milestones/README.md`), the open milestone file, the last entries of
   `docs/DECISIONS.md` and `docs/ISSUES.md`, and `workmode.py progress`.
5. The "Welcome back" card, **in its own words**, then wait for the owner:

   > **Welcome back (work mode <n>: <name>).**
   > - **The project's goal:** one or two sentences
   > - **Where we are:** milestone, job, status
   > - **Unfinished:** from `progress` and what the files show, or "nothing"
   > - **Next:** what it will do next, and what it needs from the owner
   > - **Unclear:** anything it couldn't work out (or "nothing")

   It starts work only after the owner's OK on that card. If anything was unclear, it asks first.
