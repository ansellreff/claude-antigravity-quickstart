"""Waits for the next hand-off between Claude Code and Antigravity. Uses no AI usage while waiting.

  Coder starts a new shift (clears old signals): .venv\\Scripts\\python.exe scripts\\watch.py job --new-shift
  Coder waits for next job (during a shift):     .venv\\Scripts\\python.exe scripts\\watch.py job --shift <number>
  Reviewer (Claude Code) waits for report:       .venv\\Scripts\\python.exe scripts\\watch.py report M2-J1
  Check whether Antigravity's shift is on:       .venv\\Scripts\\python.exe scripts\\watch.py status
  Ask a running shift to stop (from Claude):     .venv\\Scripts\\python.exe scripts\\watch.py stop
  End the shift right now (from Antigravity):    .venv\\Scripts\\python.exe scripts\\watch.py end
  Shorter or longer wait, this time only:        add  --minutes 20

A job is ready when Claude Code (Orchestrator) has created the "baton" file .handoff/ready/<job>.ready, which it only
does after the owner's OK. This script renames the baton to <job>.taken so the same job is never started twice (also
when a report arrives after the manual /coder-take-job route).

Shift signal: while `watch.py job` waits or after it hands out a job, it keeps .handoff/shift-on updated (`waiting` or
`working <job>`, with the time) and removes it on timeout or stop. `watch.py status` reads .handoff/shift-on without
waiting and removes it if outdated. One shift, one watcher: `.handoff/shift-id` holds `<shift number> <watcher token>`.
`watch.py job --new-shift` clears any leftover `stop-shift` or `shift-on`, creates a new shift number and token, writes
`shift-id`, prints `SHIFT NUMBER: <number> ...`, and waits. Every later wait in that shift uses `watch.py job --shift
<number>`, which writes a new token for the same shift so any older watcher ends within POLL_SECONDS without touching
any file. Plain `watch.py job` (with neither option) ends immediately with exit 3 so an Antigravity chat with old
instructions cannot join. `watch.py end` clears `shift-on`, `stop-shift` and `shift-id` and exits immediately with
code 3.

To end Antigravity's shift from Claude Code: run `watch.py stop` (the /orchestrator-end-shift command does this). If no
shift is running, it writes no stop file and prints NO SHIFT RUNNING. Otherwise it creates .handoff/stop-shift; the
current job watcher sees it within POLL_SECONDS, removes all shift signal files, and stops. A stop file older than
WAIT_MINUTES is left over from an earlier session and is ignored (and removed).

Changed-file list: when `watch.py report <job>` starts, it saves a file snapshot in .handoff/snapshots/<job>.json
(skipping ignored folders like .git/, .venv/, .handoff/, and using size + modified time for files over 50 MB). It also
keeps a heartbeat file in .handoff/report-watch-<job> (refreshed at least every 60 seconds, removed when it ends); a
file not refreshed for 3 minutes counts as not running. At REPORT READY it prints the added, changed and deleted files
and deletes the snapshot; on NO REPORT it keeps the snapshot.

Exit codes: 0 = found / shift on / stop handled (prints JOB READY, REPORT READY, SHIFT ON, STOP SENT or
NO SHIFT RUNNING), 1 = time limit reached or shift off (prints NO JOB, NO REPORT or SHIFT OFF),
2 = wrong usage, 3 = shift ended (by the owner, work mode 2 or 3, a newer shift or watcher, or old instructions; prints SHIFT ENDED).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import signal
import sys
import time
from pathlib import Path
from typing import Any

# ---- Settings: the one place to change them (also listed in docs/SETTINGS.md) ----
WAIT_MINUTES = 120  # both watchers give up after this long without news (owner's choice, 5 Dec 2026)
POLL_SECONDS = 5    # how often both watchers look
REPORT_WATCH_REFRESH_SECONDS = 30   # refresh .handoff/report-watch-<job> at least every 60 seconds
REPORT_WATCH_MAX_AGE_SECONDS = 180  # 3 minutes without a refresh counts as "not running"
# ------------------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parent.parent
HANDOFF = ROOT / ".handoff"
READY = HANDOFF / "ready"
SNAPSHOTS_DIR = HANDOFF / "snapshots"
REPORT_WATCH_PREFIX = "report-watch-"
STOP_FILE = HANDOFF / "stop-shift"
SHIFT_FILE = HANDOFF / "shift-on"
SHIFT_ID_FILE = HANDOFF / "shift-id"
MODE_FILE = ROOT / ".antigravity-kit" / "work-mode.json"

MODE_NAMES = {
    1: "Claude Code + Antigravity",
    2: "Claude Code only",
    3: "Antigravity only",
}

SHIFT_NUMBER_RE = re.compile(r"^[A-Za-z0-9]{1,10}$")
_ID_ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"
MSG_NEWER_SHIFT = (
    "SHIFT ENDED: a newer shift was started (another Antigravity chat, or /coder-start-shift again). "
    "This chat stops here."
)
MSG_NEWER_WATCHER = "SHIFT ENDED: a newer watcher of this shift took over."
MSG_OLD_INSTRUCTIONS = (
    "SHIFT ENDED: this Antigravity chat uses old instructions (the kit was upgraded). "
    "Start a new chat: click + and type /coder-start-shift."
)

MAX_HASH_BYTES = 50 * 1024 * 1024  # 50 MB: larger files use size + modified time instead of SHA-256
HASH_CHUNK_BYTES = 256 * 1024
SKIP_DIR_NAMES = frozenset({
    ".git",
    ".venv",
    ".tools",
    "node_modules",
    "__pycache__",
    ".handoff",
    ".scenario-tmp",
})


def clear_file(path: Path) -> bool:
    """Remove path if present; return True if removed, False if missing or momentarily locked."""
    try:
        path.unlink()
        return True
    except OSError:
        return False


def write_shift_signal(state: str) -> None:
    """Record the current shift state and local time in .handoff/shift-on (best-effort hint)."""
    try:
        SHIFT_FILE.parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        SHIFT_FILE.write_text(f"{state} {stamp}\n", encoding="utf-8")
    except OSError:
        pass


def clear_shift_signal() -> None:
    """Remove .handoff/shift-on if present (ignores brief locks)."""
    clear_file(SHIFT_FILE)


def clear_shift_id() -> None:
    """Remove .handoff/shift-id if present (ignores brief locks)."""
    clear_file(SHIFT_ID_FILE)


def read_work_mode() -> int:
    """Read current work mode from .antigravity-kit/work-mode.json; default to 1 if missing or unreadable."""
    try:
        if not MODE_FILE.is_file():
            return 1
        raw = MODE_FILE.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            raw = raw[3:]
        data = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return 1
    if not isinstance(data, dict):
        return 1
    mode = data.get("mode")
    if isinstance(mode, int) and not isinstance(mode, bool) and mode in MODE_NAMES:
        return mode
    return 1


def _end_for_work_mode(
    mode: int,
    shift_number: str | None = None,
    watcher_token: str | None = None,
) -> int:
    clear_shift_signal()
    if shift_number is not None and watcher_token is not None:
        status, cur_shift, cur_token = read_shift_id()
        if status == "ok" and cur_shift == shift_number and cur_token == watcher_token:
            clear_shift_id()
            clear_file(STOP_FILE)
    print(
        f"SHIFT ENDED: the work mode is now {mode} ({MODE_NAMES[mode]}). "
        "Antigravity's shift isn't used in this mode.",
        flush=True,
    )
    return 3


def make_shift_number(exclude: str | None = None) -> str:
    """Return a short random shift number (6 lowercase letters/digits, different from exclude)."""
    while True:
        candidate = "".join(secrets.choice(_ID_ALPHABET) for _ in range(6))
        if candidate != exclude:
            return candidate


def make_watcher_token(exclude: str | None = None) -> str:
    """Return a random watcher token (16 lowercase letters/digits, different from exclude)."""
    while True:
        candidate = "".join(secrets.choice(_ID_ALPHABET) for _ in range(16))
        if candidate != exclude:
            return candidate


def read_shift_id() -> tuple[str, str | None, str | None]:
    """Read .handoff/shift-id -> ('ok', shift_number, token) | ('missing'|'locked'|'invalid', None, None)."""
    last_locked = False
    for attempt in range(3):
        try:
            text = SHIFT_ID_FILE.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            return "missing", None, None
        except OSError:
            last_locked = True
            if attempt < 2:
                time.sleep(0.03)
            continue
        except UnicodeDecodeError:
            return "invalid", None, None
        parts = text.split()
        if len(parts) == 2:
            return "ok", parts[0], parts[1]
        if attempt < 2:
            time.sleep(0.03)
            continue
        return "invalid", None, None
    return ("locked" if last_locked else "invalid"), None, None


def write_shift_id(shift_number: str, watcher_token: str) -> bool:
    """Write '<shift_number> <watcher_token>' to .handoff/shift-id atomically (retries brief locks)."""
    content = f"{shift_number} {watcher_token}\n"
    tmp_path = SHIFT_ID_FILE.with_name(f"shift-id.{watcher_token}.tmp")
    try:
        SHIFT_ID_FILE.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    for attempt in range(5):
        try:
            tmp_path.write_text(content, encoding="utf-8")
            tmp_path.replace(SHIFT_ID_FILE)
            return True
        except OSError:
            clear_file(tmp_path)
            if attempt < 4:
                time.sleep(0.05)
    try:
        SHIFT_ID_FILE.write_text(content, encoding="utf-8")
        return True
    except OSError:
        return False


def check_shift_ownership(shift_number: str, watcher_token: str) -> str:
    """Check whether .handoff/shift-id still belongs to this watcher ('mine', 'newer_watcher', 'newer_shift')."""
    status, cur_shift, cur_token = read_shift_id()
    if status == "locked":
        return "mine"
    if status == "ok" and cur_shift == shift_number:
        return "mine" if cur_token == watcher_token else "newer_watcher"
    return "newer_shift"


def read_shift_status() -> tuple[int, str]:
    """Check .handoff/shift-on without waiting; remove it if outdated. Return (exit_code, line)."""
    try:
        if not SHIFT_FILE.is_file():
            return 1, "SHIFT OFF"
    except OSError:
        return 1, "SHIFT OFF"

    text = ""
    age_seconds = 0.0
    for attempt in range(2):
        try:
            stat_info = SHIFT_FILE.stat()
            text = SHIFT_FILE.read_text(encoding="utf-8").strip()
            age_seconds = time.time() - stat_info.st_mtime
            if text:
                break
        except FileNotFoundError:
            return 1, "SHIFT OFF"
        except (OSError, UnicodeDecodeError):
            if attempt == 1:
                return 1, "SHIFT OFF"
        time.sleep(0.05)

    parts = text.split()
    if not parts:
        clear_shift_signal()
        return 1, "SHIFT OFF"

    if parts[0] == "waiting":
        if age_seconds <= 3 * POLL_SECONDS:
            return 0, "SHIFT ON: waiting for a job"
        clear_shift_signal()
        return 1, "SHIFT OFF"

    if parts[0] == "working" and len(parts) >= 2:
        if age_seconds <= WAIT_MINUTES * 60:
            return 0, f"SHIFT ON: working on job {parts[1]}"
        clear_shift_signal()
        return 1, "SHIFT OFF"

    clear_shift_signal()
    return 1, "SHIFT OFF"


def stop_requested() -> bool:
    """True if the owner asked to end the shift; removes the stop file. Skips if briefly locked."""
    try:
        if not STOP_FILE.is_file():
            return False
        age_minutes = (time.time() - STOP_FILE.stat().st_mtime) / 60
        STOP_FILE.unlink()
        return age_minutes <= WAIT_MINUTES
    except OSError:
        return False


def wait_for_job(
    minutes: float,
    poll_seconds: float = POLL_SECONDS,
    *,
    new_shift: bool = False,
    shift_number: str | None = None,
) -> int:
    mode = read_work_mode()
    if mode in (2, 3):
        return _end_for_work_mode(mode)

    if not new_shift and shift_number is None:
        print(MSG_OLD_INSTRUCTIONS, flush=True)
        return 3

    if new_shift:
        removed_stop = clear_file(STOP_FILE)
        clear_shift_signal()
        _, prev_shift, _ = read_shift_id()
        shift_number = make_shift_number(exclude=prev_shift)
        watcher_token = make_watcher_token()
        write_shift_id(shift_number, watcher_token)
        print(
            f"SHIFT NUMBER: {shift_number} (start every later wait in this shift with --shift {shift_number})",
            flush=True,
        )
        if removed_stop:
            print("Removed a stop signal from an earlier shift.", flush=True)
    else:
        assert shift_number is not None
        status, cur_shift, cur_token = read_shift_id()
        if status != "ok" or cur_shift != shift_number:
            print(MSG_NEWER_SHIFT, flush=True)
            return 3
        watcher_token = make_watcher_token(exclude=cur_token)
        write_shift_id(shift_number, watcher_token)

    deadline = time.monotonic() + minutes * 60
    while time.monotonic() < deadline:
        mode = read_work_mode()
        if mode in (2, 3):
            return _end_for_work_mode(mode, shift_number, watcher_token)

        ownership = check_shift_ownership(shift_number, watcher_token)
        if ownership == "newer_shift":
            print(MSG_NEWER_SHIFT, flush=True)
            return 3
        if ownership == "newer_watcher":
            print(MSG_NEWER_WATCHER, flush=True)
            return 3

        if stop_requested():
            clear_shift_signal()
            clear_shift_id()
            print("SHIFT ENDED: the owner ended the shift.", flush=True)
            return 3
        try:
            batons = sorted(READY.glob("*.ready"), key=lambda p: p.stat().st_mtime) if READY.is_dir() else []
        except OSError:
            batons = []
        for baton in batons:
            try:
                baton.replace(baton.with_suffix(".taken"))
            except OSError:
                continue  # another watcher took it or it is briefly locked; retry on next look
            write_shift_signal(f"working {baton.stem}")
            print(f"JOB READY: {baton.stem}", flush=True)
            return 0
        write_shift_signal("waiting")
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(poll_seconds, remaining))

    mode = read_work_mode()
    if mode in (2, 3):
        return _end_for_work_mode(mode, shift_number, watcher_token)

    status, cur_shift, cur_token = read_shift_id()
    if status == "ok" and cur_shift == shift_number and cur_token != watcher_token:
        print(MSG_NEWER_WATCHER, flush=True)
        return 3
    if status in ("missing", "invalid") or (status == "ok" and cur_shift != shift_number):
        print(MSG_NEWER_SHIFT, flush=True)
        return 3
    clear_shift_signal()
    if status == "ok" and cur_shift == shift_number and cur_token == watcher_token:
        clear_shift_id()
    print(f"NO JOB after {minutes:g} minutes. Shift paused.", flush=True)
    return 1


def _should_skip_dir(rel_parts: tuple[str, ...], name: str) -> bool:
    if name in SKIP_DIR_NAMES or name.startswith(".venv-broken-"):
        return True
    if rel_parts == (".antigravity-kit",):
        if name == "selftest-tmp" or name.startswith("backup-"):
            return True
    return False


def _sha256_file(path: str) -> str:
    with open(path, "rb") as fh:
        if hasattr(hashlib, "file_digest"):
            return hashlib.file_digest(fh, "sha256").hexdigest()
        hasher = hashlib.sha256()
        while True:
            chunk = fh.read(HASH_CHUNK_BYTES)
            if not chunk:
                break
            hasher.update(chunk)
        return hasher.hexdigest()


def take_snapshot(root: Path = ROOT) -> dict[str, dict[str, Any]]:
    """Scan project files and return {rel_posix_path: metadata}, skipping ignored folders."""
    files: dict[str, dict[str, Any]] = {}

    def scan(current_path: str, rel_parts: tuple[str, ...]) -> None:
        try:
            with os.scandir(current_path) as entries:
                entry_list = list(entries)
        except OSError:
            return
        for entry in entry_list:
            name = entry.name
            try:
                if entry.is_dir(follow_symlinks=False):
                    if _should_skip_dir(rel_parts, name):
                        continue
                    scan(entry.path, (*rel_parts, name))
                elif entry.is_file(follow_symlinks=False):
                    st = entry.stat(follow_symlinks=False)
                    rel_key = "/".join((*rel_parts, name)) if rel_parts else name
                    if st.st_size > MAX_HASH_BYTES:
                        files[rel_key] = {"size": st.st_size, "mtime": st.st_mtime}
                    else:
                        files[rel_key] = {"size": st.st_size, "sha256": _sha256_file(entry.path)}
            except OSError:
                continue

    scan(str(root), ())
    return dict(sorted(files.items()))


def write_snapshot(snapshot_path: Path, job: str, root: Path = ROOT) -> bool:
    """Write a snapshot JSON atomically; return True on success, False on any OS error."""
    try:
        snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"job": job, "files": take_snapshot(root)}
        tmp_path = snapshot_path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8")
        tmp_path.replace(snapshot_path)
        return True
    except OSError:
        return False


def load_snapshot(snapshot_path: Path) -> dict[str, dict[str, Any]] | None:
    """Load and validate a snapshot JSON; return None if missing or broken."""
    try:
        if not snapshot_path.is_file():
            return None
        data = json.loads(snapshot_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    files = data.get("files")
    if not isinstance(files, dict):
        return None
    for rel, meta in files.items():
        if not isinstance(rel, str) or not isinstance(meta, dict):
            return None
        if not isinstance(meta.get("size"), int) or isinstance(meta.get("size"), bool):
            return None
        has_hash = isinstance(meta.get("sha256"), str)
        has_mtime = isinstance(meta.get("mtime"), (int, float)) and not isinstance(meta.get("mtime"), bool)
        if not (has_hash or has_mtime):
            return None
    return files


def report_changed_files(snapshot_path: Path, root: Path = ROOT) -> None:
    """Compare current project files against snapshot_path, print the summary, and delete the snapshot."""
    before = load_snapshot(snapshot_path)
    if before is None:
        print("Files changed by this job: unknown (no snapshot)", flush=True)
        clear_file(snapshot_path)
        return

    after = take_snapshot(root)
    added = sorted(p for p in after if p not in before)
    changed = sorted(p for p in after if p in before and before[p] != after[p])
    deleted = sorted(p for p in before if p not in after)

    if not (added or changed or deleted):
        print("Files changed by this job: none", flush=True)
    else:
        print("Files changed by this job:", flush=True)
        for rel in added:
            print(f"  added: {rel}", flush=True)
        for rel in changed:
            print(f"  changed: {rel}", flush=True)
        for rel in deleted:
            print(f"  deleted: {rel}", flush=True)
    clear_file(snapshot_path)


class _ReportWatchStopped(Exception):
    """Raised on SIGTERM so wait_for_report cleans up its heartbeat file cleanly."""


def report_watch_file(job: str) -> Path:
    """Return the heartbeat file path .handoff/report-watch-<job>."""
    return HANDOFF / f"{REPORT_WATCH_PREFIX}{job}"


def write_report_watch_signal(job: str) -> None:
    """Record that watch.py report <job> is running with the local time (best-effort)."""
    path = report_watch_file(job)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        path.write_text(f"watching {job} {stamp}\n", encoding="utf-8")
    except OSError:
        pass


def wait_for_report(job: str, minutes: float, poll_seconds: float = POLL_SECONDS) -> int:
    report = HANDOFF / f"{job}-report.md"
    snapshot_path = SNAPSHOTS_DIR / f"{job}.json"
    watch_file = report_watch_file(job)

    prev_sigterm = None
    has_sigterm = hasattr(signal, "SIGTERM")

    def _handle_stop(_signum: int, _frame: Any) -> None:
        raise _ReportWatchStopped()

    if has_sigterm:
        try:
            prev_sigterm = signal.signal(signal.SIGTERM, _handle_stop)
        except (ValueError, OSError):
            has_sigterm = False

    try:
        if not snapshot_path.exists():
            write_snapshot(snapshot_path, job, ROOT)

        write_report_watch_signal(job)
        last_refresh = time.monotonic()

        deadline = time.monotonic() + minutes * 60
        last_size = -1
        while time.monotonic() < deadline:
            now = time.monotonic()
            if now - last_refresh >= REPORT_WATCH_REFRESH_SECONDS:
                write_report_watch_signal(job)
                last_refresh = now

            try:
                is_ready_file = report.is_file()
                size = report.stat().st_size if is_ready_file else -1
            except OSError:
                is_ready_file = False
                size = -1
            if is_ready_file:
                # Ready once the file has stopped growing (the Coder has finished writing it).
                if size > 0 and size == last_size:
                    print(f"REPORT READY: {job}", flush=True)
                    # Manual route (/coder-take-job) leaves <job>.ready behind; mark only this job taken.
                    baton = READY / f"{job}.ready"
                    try:
                        if baton.is_file():
                            baton.replace(baton.with_suffix(".taken"))
                            print(f"Job file {job}.ready marked as taken (manual route).", flush=True)
                    except OSError:
                        pass
                    report_changed_files(snapshot_path, ROOT)
                    return 0
                last_size = size
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(poll_seconds, remaining, REPORT_WATCH_REFRESH_SECONDS))
        print(f"NO REPORT after {minutes:g} minutes: {job}", flush=True)
        return 1
    except (KeyboardInterrupt, _ReportWatchStopped):
        return 3
    finally:
        clear_file(watch_file)
        if has_sigterm and prev_sigterm is not None:
            try:
                signal.signal(signal.SIGTERM, prev_sigterm)
            except (ValueError, OSError):
                pass


def main(argv: list[str]) -> int:
    args = list(argv)
    minutes: float = WAIT_MINUTES
    poll_seconds: float = POLL_SECONDS
    new_shift = False

    if "--minutes" in args:
        i = args.index("--minutes")
        try:
            minutes = float(args[i + 1])
        except (IndexError, ValueError):
            print("--minutes needs a number, e.g. --minutes 20")
            return 2
        if minutes <= 0:
            print("--minutes must be more than 0")
            return 2
        del args[i:i + 2]

    if "--poll" in args:
        i = args.index("--poll")
        try:
            poll_seconds = float(args[i + 1])
        except (IndexError, ValueError):
            print("--poll needs a number, e.g. --poll 0.2")
            return 2
        if poll_seconds <= 0:
            print("--poll must be more than 0")
            return 2
        del args[i:i + 2]

    if "--new-shift" in args:
        new_shift = True
        args.remove("--new-shift")

    shift_number: str | None = None
    if "--shift" in args:
        i = args.index("--shift")
        if i + 1 >= len(args):
            print("--shift needs a shift number (1-10 letters or digits), e.g. --shift a1b2c3")
            return 2
        shift_number = args[i + 1]
        if not SHIFT_NUMBER_RE.fullmatch(shift_number):
            print("--shift needs 1-10 letters or digits only, e.g. --shift a1b2c3")
            return 2
        del args[i:i + 2]
        if "--shift" in args:
            print("Use --shift only once.")
            return 2

    if new_shift and shift_number is not None:
        print("Use either --new-shift or --shift <number>, not both.")
        return 2

    if args == ["job"]:
        return wait_for_job(minutes, poll_seconds, new_shift=new_shift, shift_number=shift_number)
    if new_shift or shift_number is not None:
        print(__doc__)
        return 2
    if args == ["status"]:
        code, line = read_shift_status()
        print(line, flush=True)
        return code
    if args == ["end"]:
        clear_shift_signal()
        clear_file(STOP_FILE)
        clear_shift_id()
        print("SHIFT ENDED: the shift ended here.", flush=True)
        return 3
    if args == ["stop"]:
        status_code, _ = read_shift_status()
        if status_code != 0:
            print("NO SHIFT RUNNING: nothing to stop.", flush=True)
            return 0
        try:
            STOP_FILE.parent.mkdir(parents=True, exist_ok=True)
            STOP_FILE.write_text("The owner asked to end Antigravity's shift.\n", encoding="utf-8")
        except OSError as exc:
            print(f"Could not write stop signal (.handoff/stop-shift): {exc.strerror or exc}", flush=True)
            return 1
        print("STOP SENT: Antigravity's shift ends within a few seconds (or right after its current job).", flush=True)
        return 0
    if len(args) == 2 and args[0] == "report":
        return wait_for_report(args[1], minutes, poll_seconds)
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
