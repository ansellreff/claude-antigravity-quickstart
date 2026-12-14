# Hand-off notes

Part of the kit: don't edit it here; changes go into the kit and are installed from there.

Short hand-offs save usage only if nothing the next role needs is lost. Every hand-off — whether an Antigravity or Codex baton, a role prompt, or a Claude helper start — is a short note with these **four parts, in this exact order**:

1. **Hard rules for this job:** what the role must not touch, the exact commands it may run, and the role's limits.
2. **Done when:** the acceptance criteria, copied word for word from the spec.
3. **Read in full:** the paths of every file the role needs — such as the spec, the tests, the test run, the report, and the diff (as a git command like `git diff <start>..HEAD` when using git, or the watcher's changed-file list without git). Never put a summary of a file in its place.
4. **Write:** which handoff file to write, and nothing else.

Before the four parts, an Antigravity or Codex baton starts with these header lines:

~~~text
tool: antigravity|codex
role: <role>
model: <choice from limits.py <role>, or the model and effort the owner picked>
~~~

For a baton without `model:`, the model check uses the role choice from `limits.py`.

## Re-route a job in progress

Use `watch.py changed <job> [--role <role>]` to list changes from the original snapshot, then add this part to the
new baton after the four parts above.

> **Already changed (finish or check these, don't start over)**
>
> Copy the added, changed and deleted paths from the watcher. Use the report format even when the list is empty.

## What to cut and what never to cut
- Cut only pasted chat history, pasted file contents, and long logs. Point to a log file and its failing lines instead.
- If something the next role needs was decided only in chat, write it into the spec or `.handoff/progress.md` first, then point to it. Nothing reaches the next role only through chat.

## "Files read:" check and send-back
- Every report, review, test run, sign-off, and security check **starts at the top with `Files read:`** listing every file the role opened.
- The tool that started the job checks that every path under **Read in full** is listed under `Files read:`.
- If any path is missing, it sends the job back **once** to read the missing file(s).
- If a path is still missing after that one send-back, it stops and tells the owner.

## Handoff files per job
- `.handoff/<job>-spec.md` (planner)
- `.handoff/<job>-tests.md` (test designer)
- `.handoff/<job>-report.md` (builder)
- `.handoff/<job>-testrun.md` (test runner)
- `.handoff/<job>-review.md` (reviewer)
- `.handoff/<job>-signoff.md` (sign-off, when used)
- `.handoff/<job>-security.md` (security check, when used)
