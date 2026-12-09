# Start prompt for a project

**Easiest:** type `/start-project` as the first message in a project's Claude session. It does exactly what the text
below says.

**Without the command** (for example on another computer): paste the text in the box as the first message. Fill in
the part in [brackets].

Works for a **new** project and for an **ongoing** one. The guideline is loaded for every project through your
personal Claude settings; only Antigravity gets a read-only copy in the project (made by the kit, never pushed).

```
Start this project the way my general guideline says.

1. Read the guideline
   - Read "D:\Claude Project\Ansell Guideline\CLAUDE-Ansell.md" completely, now, with the Read tool (even if it
     seems already loaded). Only read it; never change it from here.
   - Follow every "Must" rule without exception. Follow the "Should" rules unless I decide otherwise.

2. New or ongoing?
   - Ongoing: the folder already has a PROJECT-PLAN.md, docs/BRIEF.md, docs/milestones/ or program files.
   - New: none of these.

3. Guideline check
   - Tell me in plain words the rules at a glance (chapter 1).
   - Ongoing project: also list anything in this folder that breaks a rule (for example tools installed outside the
     project, a copy of CLAUDE-Ansell.md that loads the guideline twice, private data that could be committed).
     Change nothing yet.
   - Ask whether any rule should be changed or switched off for this project. Wait for my answer, then write it in
     docs/DECISIONS.md.

4. The work-mode question (chapter 5)
   - Ask which work mode to start with, one plain line each:
     1. Claude Code + Antigravity (Claude plans and reviews, Antigravity codes; I chat here);
     2. Claude Code only (I chat here);
     3. Antigravity only (I chat in Antigravity's panel).
     Recommend 1 when both tools have usage left. Say that I can switch any time with /work-mode, here or in
     Antigravity's panel.
   - Then tell me to type /work-mode <my choice>: it previews and installs the kit, sets the mode and checks it.
     How it works: "D:\Claude Project\Ansell Guideline\CLAUDE-InitiateClaudeCodeAntigravity.md".
   - Write my choice in docs/DECISIONS.md.

5. Continue the guideline's way
   - Don't build anything yet.
   - GitHub repository (chapter 9): private is the default. Say it will be private unless I want this one public.
     Ongoing project already on GitHub: check what is pushed for personal or sensitive data first. Write the answer
     in docs/DECISIONS.md.
   - New project: start with the brief (chapter 5): ask me the brief questions, write docs/BRIEF.md and wait for my
     approval.
   - Choose a style (chapter 8), only if the project has screens (pages, an app, a dashboard): read
     "D:\Claude Project\Ansell Guideline\ui-styles\README.md", recommend two styles that suit the project and show
     their pictures from its pictures folder. When I have chosen, write docs/DESIGN.md from
     ui-styles\CONTRACT-TEMPLATE.md (with the style's known bugs) and check its contrast before anything is built.
   - New project: then propose the milestones and the day-one setup (chapter 7: folders, .venv, portable tools in
     .tools, .gitignore, start.bat). Keep it efficient from the start (chapter 12). Again, wait for my OK.
   - Ongoing project: read the plan, the milestone files and the issues log; tell me where the project stands and
     what you propose next, filling in only the tracking files that are missing (chapter 6). A project with screens
     but no docs/DESIGN.md: offer the style choice above. Wait for my OK.

My project: [new: what you want to build, for whom, on which devices · ongoing: what you want to do next]
```

## Check that it worked

Open a new Claude session in the project and type `/memory`. The list should show your personal `CLAUDE.md`, and
with it `CLAUDE-Ansell.md`. That means Claude reads the guideline in every session.
