"""Waits for the next hand-off between Claude Code, Antigravity, and Codex. Uses no AI usage while waiting.

  Start a new shift (Antigravity):   .venv\\Scripts\\python.exe scripts\\watch.py job --new-shift
  Start a new shift (Codex):         .venv\\Scripts\\python.exe scripts\\watch.py job --tool codex --new-shift
  Wait for next job during a shift:  .venv\\Scripts\\python.exe scripts\\watch.py job --shift <number> [--tool codex]
  Reviewer waits for handoff file:   .venv\\Scripts\\python.exe scripts\\watch.py report M2-J1 [--role reviewer]
  List changes without waiting:     .venv\\Scripts\\python.exe scripts\\watch.py changed M2-J1 [--role reviewer]
  Mark an active review:            .venv\\Scripts\\python.exe scripts\\watch.py reviewing M2-J1
  Check shift status (both tools):   .venv\\Scripts\\python.exe scripts\\watch.py status [--tool antigravity|codex]
  Ask running shift(s) to stop:      .venv\\Scripts\\python.exe scripts\\watch.py stop [--tool antigravity|codex]
  End shift right now (from tool):   .venv\\Scripts\\python.exe scripts\\watch.py end [--tool antigravity|codex]
  Shorter or longer wait, once:      add  --minutes 20

A job is ready when Claude Code (Orchestrator) has created the "baton" file .handoff/ready/<job>.ready, which it only
does after the owner's OK. A baton may start with `tool: antigravity|codex` and `role: <role>` followed by the 4-part
hand-off note from docs/HANDOFFS.md; an empty baton means Antigravity, builder. Each tool's watcher takes only batons
for its own tool and renames the baton to <job>.taken so the same job is never started twice.

Shift signals: Antigravity uses .handoff/shift-on, .handoff/shift-id, and .handoff/stop-shift. Codex uses
.handoff/shift-on-codex, .handoff/shift-id-codex, and .handoff/stop-shift-codex. `watch.py status` prints one line per
tool without waiting and removes outdated shift signs.

Changed-file list and hand-off checks: when `watch.py report <job>` starts, it saves a file snapshot in
.handoff/snapshots/<job>.json (skipping ignored folders like .git/, .venv/, .handoff/) and keeps a heartbeat in
.handoff/report-watch-<job>. At REPORT READY it prints the added, changed and deleted files, checks that every
"Read in full" path in the baton is listed under "Files read:" in the report (otherwise prints `SEND BACK: <paths>`),
and for a test-designer baton checks that only test files and its own handoff file changed (otherwise prints
`STOP: the test designer changed <files>` without undoing anything).

Exit codes: 0 = found / shift on / stop handled (prints JOB READY, REPORT READY, SHIFT ON, STOP SENT or
NO SHIFT RUNNING), 1 = time limit reached or shift off (prints NO JOB, NO REPORT or SHIFT OFF),
2 = wrong usage, 3 = shift ended (by the owner, work mode change, a newer shift or watcher, or old instructions),
4 = health alarm (prints CLAUDE SILENT, TOOL STOPPED or TOOL QUIET).
"""

from __future__ import annotations

import contextlib
from datetime import datetime
import fnmatch
import hashlib
import io
import json
import math
import os
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Literal, NamedTuple

# ---- Settings: the one place to change them (also listed in docs/SETTINGS.md) ----
WAIT_MINUTES = 120  # both watchers give up after this long without news (owner's choice, 5 Dec 2026)
CLAUDE_SILENT_MINUTES = 10
REVIEW_MARK_MINUTES = 45
TOOL_QUIET_MINUTES = 20
HEALTH_CHECK_SECONDS = 60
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

VALID_TOOLS: tuple[str, ...] = ("antigravity", "codex")
TOOL_LABELS: dict[str, str] = {
    "antigravity": "Antigravity",
    "codex": "Codex",
}

ROLE_HANDOFF_SUFFIX: dict[str, str] = {
    "builder": "-report.md",
    "builder-core": "-report.md",
    "builder-ui": "-report.md",
    "builder-light": "-report.md",
    "test-designer": "-tests.md",
    "reviewer": "-review.md",
    "signoff": "-signoff.md",
    "security-check": "-security.md",
    "planner": "-spec.md",
}

MODE_NAMES = {
    1: "Claude Code + Antigravity",
    2: "Claude Code only",
    3: "Antigravity only",
    4: "Codex only",
}

SHIFT_NUMBER_RE = re.compile(r"^[A-Za-z0-9]{1,10}$")
JOB_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
_ID_ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"
MSG_NEWER_SHIFT = (
    "SHIFT ENDED: a newer shift was started (another chat, or /coder-start-shift again). "
    "This chat stops here."
)
MSG_NEWER_WATCHER = "SHIFT ENDED: a newer watcher of this shift took over."
MSG_OLD_INSTRUCTIONS = (
    "SHIFT ENDED: this chat uses old instructions (the kit was upgraded). "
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
UTF8_BOM = b"\xef\xbb\xbf"


def _tool_files(tool: str) -> tuple[Path, Path, Path, str]:
    """Return (shift_file, shift_id_file, stop_file, label) for tool ('antigravity' or 'codex')."""
    if tool == "codex":
        return (
            HANDOFF / "shift-on-codex",
            HANDOFF / "shift-id-codex",
            HANDOFF / "stop-shift-codex",
            TOOL_LABELS["codex"],
        )
    return SHIFT_FILE, SHIFT_ID_FILE, STOP_FILE, TOOL_LABELS["antigravity"]


def clear_file(path: Path) -> bool:
    """Remove path if present; return True if removed, False if missing or momentarily locked."""
    try:
        path.unlink()
        return True
    except OSError:
        return False


def write_shift_signal(state: str, tool: str = "antigravity", record_id: str | None = None) -> None:
    """Record the current shift state and local time in the tool's shift-on file (best-effort hint)."""
    shift_file, _, _, _ = _tool_files(tool)
    temporary = None
    try:
        shift_file.parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        binding = f"record-id {record_id}\n" if record_id else ""
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=shift_file.parent,
            prefix=f"report-watch-{shift_file.name}-", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(f"{state} {stamp}\n{binding}")
        for attempt in range(3):
            try:
                os.replace(temporary, shift_file)
                temporary = None
                break
            except PermissionError:
                if attempt < 2:
                    time.sleep(0.05)
    except OSError:
        pass
    finally:
        if temporary is not None:
            clear_file(temporary)


def clear_shift_signal(tool: str = "antigravity") -> None:
    """Remove the tool's shift-on file if present (ignores brief locks)."""
    shift_file, _, _, _ = _tool_files(tool)
    clear_file(shift_file)


def clear_shift_id(tool: str = "antigravity") -> None:
    """Remove the tool's shift-id file if present (ignores brief locks)."""
    _, shift_id_file, _, _ = _tool_files(tool)
    clear_file(shift_id_file)


def read_work_mode() -> int:
    """Read current work mode from .antigravity-kit/work-mode.json; default to 1 if missing or unreadable."""
    try:
        if not MODE_FILE.is_file():
            return 1
        raw = MODE_FILE.read_bytes()
        if raw.startswith(UTF8_BOM):
            raw = raw[len(UTF8_BOM):]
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
    tool: str = "antigravity",
) -> int:
    _, _, stop_file, label = _tool_files(tool)
    clear_shift_signal(tool)
    if shift_number is not None and watcher_token is not None:
        status, cur_shift, cur_token = read_shift_id(tool)
        if status == "ok" and cur_shift == shift_number and cur_token == watcher_token:
            clear_shift_id(tool)
            clear_file(stop_file)
    print(
        f"SHIFT ENDED: the work mode is now {mode} ({MODE_NAMES[mode]}). "
        f"{label}'s shift isn't used in this mode.",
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


def read_shift_id(tool: str = "antigravity") -> tuple[str, str | None, str | None]:
    """Read shift-id -> ('ok', shift_number, token) | ('missing'|'locked'|'invalid', None, None)."""
    _, shift_id_file, _, _ = _tool_files(tool)
    last_locked = False
    for attempt in range(3):
        try:
            text = shift_id_file.read_text(encoding="utf-8").strip()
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


def write_shift_id(shift_number: str, watcher_token: str, tool: str = "antigravity") -> bool:
    """Write '<shift_number> <watcher_token>' to shift-id atomically (retries brief locks)."""
    _, shift_id_file, _, _ = _tool_files(tool)
    content = f"{shift_number} {watcher_token}\n"
    tmp_path = shift_id_file.with_name(f"{shift_id_file.name}.{watcher_token}.tmp")
    try:
        shift_id_file.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    for attempt in range(5):
        try:
            tmp_path.write_text(content, encoding="utf-8")
            tmp_path.replace(shift_id_file)
            return True
        except OSError:
            clear_file(tmp_path)
            if attempt < 4:
                time.sleep(0.05)
    try:
        shift_id_file.write_text(content, encoding="utf-8")
        return True
    except OSError:
        return False


def check_shift_ownership(shift_number: str, watcher_token: str, tool: str = "antigravity") -> str:
    """Check whether shift-id still belongs to this watcher ('mine', 'newer_watcher', 'newer_shift')."""
    status, cur_shift, cur_token = read_shift_id(tool)
    if status == "locked":
        return "mine"
    if status == "ok" and cur_shift == shift_number:
        return "mine" if cur_token == watcher_token else "newer_watcher"
    return "newer_shift"


def read_shift_status(tool: str = "antigravity") -> tuple[int, str]:
    """Check the tool's shift-on file without waiting; remove it if outdated. Return (exit_code, line)."""
    shift_file, _, _, _ = _tool_files(tool)
    text = ""
    age_seconds = 0.0
    for attempt in range(3):
        try:
            with shift_file.open(encoding="utf-8") as stream:
                text = stream.read().strip()
                age_seconds = time.time() - os.fstat(stream.fileno()).st_mtime
            if text:
                break
        except FileNotFoundError:
            return 1, "SHIFT OFF"
        except (OSError, UnicodeDecodeError):
            text = ""
        if attempt < 2:
            time.sleep(0.05)

    parts = text.split()
    if not parts:
        return 1, "SHIFT OFF"

    if parts[0] == "waiting":
        if age_seconds <= 3 * POLL_SECONDS:
            return 0, "SHIFT ON: waiting for a job"
        clear_shift_signal(tool)
        return 1, "SHIFT OFF"

    if parts[0] == "working" and len(parts) >= 2:
        if age_seconds <= WAIT_MINUTES * 60:
            return 0, f"SHIFT ON: working on job {parts[1]}"
        clear_shift_signal(tool)
        return 1, "SHIFT OFF"

    clear_shift_signal(tool)
    return 1, "SHIFT OFF"


def stop_requested(tool: str = "antigravity") -> bool:
    """True if the owner asked to end this tool's shift; removes the stop file. Skips if briefly locked."""
    _, _, stop_file, _ = _tool_files(tool)
    try:
        if not stop_file.is_file():
            return False
        age_minutes = (time.time() - stop_file.stat().st_mtime) / 60
        stop_file.unlink()
        return age_minutes <= WAIT_MINUTES
    except OSError:
        return False


def _normalize_rel_path(raw: str) -> str:
    """Normalize a relative file path for Read-in-full vs Files-read comparison."""
    cleaned = raw.strip().strip("`").strip("\"'").rstrip(",.;:")
    cleaned = cleaned.replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def _extract_paths_from_line(line: str) -> list[str]:
    """Extract relative file paths from a markdown bullet or inline path list, skipping git commands."""
    # Prefer backticked tokens when present.
    backticked = re.findall(r"`([^`]+)`", line)
    paths: list[str] = []
    if backticked:
        for tok in backticked:
            norm = _normalize_rel_path(tok)
            if not norm or " " in norm or norm.lower().startswith("git"):
                continue
            if "/" in norm or "." in norm:
                paths.append(norm)
        if paths:
            return paths

    # Otherwise strip bullet prefix and split on commas (or take leading path before notes like '(spec)').
    body = re.sub(r"^\s*[-*+]\s+", "", line).strip()
    if not body:
        return []
    for part in body.split(","):
        piece = part.strip()
        if not piece:
            continue
        # Remove trailing parenthetical or dash commentary: "foo/bar.md (spec)" or "foo/bar.md — spec"
        piece = re.split(r"\s+(?:\(|—|–|-)\s*", piece, maxsplit=1)[0].strip()
        if not piece or piece.lower().startswith("git "):
            continue
        token = piece.split()[0]
        norm = _normalize_rel_path(token)
        if norm and ("/" in norm or "." in norm):
            paths.append(norm)
    return paths


def parse_baton_file(path: Path) -> dict[str, Any]:
    """Parse tool, role, model and 'Read in full' paths. Empty baton -> antigravity, builder."""
    result: dict[str, Any] = {
        "tool": "antigravity",
        "role": "builder",
        "model": None,
        "readable": False,
        "has_role_line": False,
        "mentions_read_in_full": False,
        "read_in_full": [],
    }
    try:
        raw = path.read_bytes()
        if raw.startswith(UTF8_BOM):
            raw = raw[len(UTF8_BOM):]
        text = raw.decode("utf-8", errors="replace")
    except OSError:
        return result

    result["readable"] = True
    result["mentions_read_in_full"] = bool(re.search(r"\bread\s+in\s+full\b", text, re.IGNORECASE))
    lines = text.splitlines()
    for line in lines[:10]:
        stripped = line.strip()
        if not stripped:
            continue
        m_tool = re.match(r"^tool:\s*(antigravity|codex)\s*$", stripped, re.IGNORECASE)
        if m_tool:
            result["tool"] = m_tool.group(1).lower()
            continue
        m_role = re.match(r"^role:\s*([A-Za-z0-9_-]+)\s*$", stripped, re.IGNORECASE)
        if m_role:
            result["role"] = m_role.group(1).lower()
            result["has_role_line"] = True
            continue
        m_model = re.match(r"^model:\s*(.+)$", stripped, re.IGNORECASE)
        if m_model:
            result["model"] = m_model.group(1)

    in_read_section = False
    read_paths: list[str] = []
    seen: set[str] = set()
    read_header_re = re.compile(
        r"^(?:#{1,6}\s+)?(?:\d+[.)]\s*|[-*+]\s+)?"
        r"(?:\*\*)?read\s+in\s+full\b(?:\*\*)?\s*:?(?:\*\*)?\s*(.*)$",
        re.IGNORECASE,
    )
    next_section_re = re.compile(
        r"^(?:#{1,6}\s+|\d+[.)]\s+|(?:[-*+]\s+)?\*\*[^*]+\*\*(?:\s|:|$)|write\s*:)",
        re.IGNORECASE,
    )

    for line in lines:
        stripped = line.strip()
        if not in_read_section:
            m_hdr = read_header_re.match(stripped)
            if m_hdr:
                in_read_section = True
                rest = m_hdr.group(1).strip()
                if rest:
                    for p in _extract_paths_from_line(rest):
                        if p not in seen:
                            seen.add(p)
                            read_paths.append(p)
            continue

        if next_section_re.match(stripped):
            break
        if not stripped:
            continue
        for p in _extract_paths_from_line(stripped):
            if p not in seen:
                seen.add(p)
                read_paths.append(p)

    result["read_in_full"] = read_paths
    return result


def parse_report_files_read(path: Path) -> set[str]:
    """Extract normalized paths listed under 'Files read:' at the top of a report/handoff file."""
    found: set[str] = set()
    try:
        raw = path.read_bytes()
        if raw.startswith(UTF8_BOM):
            raw = raw[len(UTF8_BOM):]
        text = raw.decode("utf-8", errors="replace")
    except OSError:
        return found

    lines = text.splitlines()
    in_block = False
    header_re = re.compile(r"^(?:\*\*)?files\s+read(?:\*\*)?\s*:\s*(.*)$", re.IGNORECASE)
    for line in lines[:80]:
        stripped = line.strip()
        if not in_block:
            m = header_re.match(stripped)
            if m:
                in_block = True
                rest = m.group(1).strip()
                if rest:
                    for p in _extract_paths_from_line(rest):
                        found.add(p)
            continue
        if not stripped:
            if found:
                break
            continue
        if stripped.startswith("#") or re.match(r"^\d+\.\s+", stripped):
            break
        for p in _extract_paths_from_line(stripped):
            found.add(p)
    return found


def _is_allowed_test_designer_file(rel_posix: str, job: str) -> bool:
    """Return True if rel_posix is a test file or this test-designer job's own handoff file."""
    norm = _normalize_rel_path(rel_posix)
    if norm in (f".handoff/{job}-tests.md", f".handoff/{job}-report.md"):
        return True
    low = norm.lower()
    if low.startswith("tests/") or "/tests/" in low:
        return True
    base = norm.rsplit("/", 1)[-1].lower()
    for pattern in ("test_*.py", "*_test.py", "*.spec.*", "*.test.*"):
        if fnmatch.fnmatch(base, pattern):
            return True
    return False


def wait_for_job(
    minutes: float,
    poll_seconds: float = POLL_SECONDS,
    *,
    new_shift: bool = False,
    shift_number: str | None = None,
    tool: str = "antigravity",
) -> int:
    _, _, stop_file, _ = _tool_files(tool)
    mode = read_work_mode()
    if mode != 1:
        return _end_for_work_mode(mode, tool=tool)

    if not new_shift and shift_number is None:
        print(MSG_OLD_INSTRUCTIONS, flush=True)
        return 3

    if new_shift:
        removed_stop = clear_file(stop_file)
        _, prev_shift, _ = read_shift_id(tool)
        shift_number = make_shift_number(exclude=prev_shift)
        watcher_token = make_watcher_token()
        write_shift_id(shift_number, watcher_token, tool)
        if tool == "codex":
            print(
                f"SHIFT NUMBER: {shift_number} "
                f"(start every later wait in this shift with --tool codex --shift {shift_number})",
                flush=True,
            )
        else:
            print(
                f"SHIFT NUMBER: {shift_number} (start every later wait in this shift with --shift {shift_number})",
                flush=True,
            )
        write_shift_signal("waiting", tool)
        if removed_stop:
            print("Removed a stop signal from an earlier shift.", flush=True)
    else:
        assert shift_number is not None
        status, cur_shift, cur_token = read_shift_id(tool)
        if status != "ok" or cur_shift != shift_number:
            print(MSG_NEWER_SHIFT, flush=True)
            return 3
        watcher_token = make_watcher_token(exclude=cur_token)
        write_shift_id(shift_number, watcher_token, tool)

    record_id = _antigravity_record_id() if tool == "antigravity" else None
    _resume_returned_tool(tool, time.time())
    deadline = time.monotonic() + minutes * 60
    next_health_check = 0.0
    health_notes: set[str] = set()
    while time.monotonic() < deadline:
        mode = read_work_mode()
        if mode != 1:
            return _end_for_work_mode(mode, shift_number, watcher_token, tool=tool)

        ownership = check_shift_ownership(shift_number, watcher_token, tool)
        if ownership == "newer_shift":
            print(MSG_NEWER_SHIFT, flush=True)
            return 3
        if ownership == "newer_watcher":
            print(MSG_NEWER_WATCHER, flush=True)
            return 3

        if stop_requested(tool):
            clear_shift_signal(tool)
            clear_shift_id(tool)
            print("SHIFT ENDED: the owner ended the shift.", flush=True)
            return 3
        try:
            batons = sorted(READY.glob("*.ready"), key=lambda p: p.stat().st_mtime) if READY.is_dir() else []
        except OSError:
            batons = []
        for baton in batons:
            if not baton.is_file():
                continue
            baton_info = parse_baton_file(baton)
            if baton_info["tool"] != tool:
                continue  # meant for the other tool; leave it untouched
            try:
                baton.replace(baton.with_suffix(".taken"))
            except OSError:
                continue  # another watcher took it or it is briefly locked; retry on next look
            write_shift_signal(f"working {baton.stem}", tool, record_id)
            print(f"JOB READY: {baton.stem}", flush=True)
            if baton_info["has_role_line"]:
                print(f"ROLE: {baton_info['role']}", flush=True)
            return 0
        if time.monotonic() >= next_health_check:
            next_health_check = time.monotonic() + HEALTH_CHECK_SECONDS
            if check_claude_health(tool, time.time(), health_notes):
                if check_shift_ownership(shift_number, watcher_token, tool) == "mine":
                    clear_shift_signal(tool)
                    clear_shift_id(tool)
                return 4
        write_shift_signal("waiting", tool, record_id)
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(poll_seconds, remaining))

    mode = read_work_mode()
    if mode != 1:
        return _end_for_work_mode(mode, shift_number, watcher_token, tool=tool)

    status, cur_shift, cur_token = read_shift_id(tool)
    if status == "ok" and cur_shift == shift_number and cur_token != watcher_token:
        print(MSG_NEWER_WATCHER, flush=True)
        return 3
    if status in ("missing", "invalid") or (status == "ok" and cur_shift != shift_number):
        print(MSG_NEWER_SHIFT, flush=True)
        return 3
    clear_shift_signal(tool)
    if status == "ok" and cur_shift == shift_number and cur_token == watcher_token:
        clear_shift_id(tool)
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


def report_changed_files(
    snapshot_path: Path,
    root: Path = ROOT,
    *,
    consume_snapshot: bool = True,
) -> tuple[list[str], list[str], list[str]] | None:
    """Print the snapshot diff. The report watcher consumes the snapshot by default."""
    before = load_snapshot(snapshot_path)
    if before is None:
        print("Files changed by this job: unknown (no snapshot)", flush=True)
        if consume_snapshot:
            clear_file(snapshot_path)
        return None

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
    if consume_snapshot:
        clear_file(snapshot_path)
    return added, changed, deleted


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


def _find_job_baton(job: str) -> Path | None:
    for ext in (".taken", ".ready"):
        candidate = READY / f"{job}{ext}"
        if candidate.is_file():
            return candidate
    return None


def _file_sig(path: Path) -> tuple[int, int] | None:
    """Return (size, mtime_ns) if path is an existing file, else None."""
    try:
        if not path.is_file():
            return None
        st = path.stat()
        return st.st_size, st.st_mtime_ns
    except OSError:
        return None


def _target_report_path(job: str, role: str | None) -> Path:
    """Return the exact hand-off file path watch.py report waits for."""
    if role is None:
        return HANDOFF / f"{job}-report.md"
    suffix = ROLE_HANDOFF_SUFFIX[role]
    return HANDOFF / f"{job}{suffix}"


def _snapshot_path_for(job: str, role: str | None) -> Path:
    """Return per-role snapshot path when --role is given, or legacy snapshots/<job>.json without --role."""
    if role is None:
        return SNAPSHOTS_DIR / f"{job}.json"
    return SNAPSHOTS_DIR / f"{job}-{role}.json"


def _health():
    # The health reader imports the shared snapshot exclusions and model record finder.
    old = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        import health
        return health
    finally:
        sys.dont_write_bytecode = old


def _antigravity_record_id() -> str | None:
    """Bind a record from within Antigravity's own shift."""
    health = _health()
    try:
        from modelcheck import find_matching_record
        record, _ = find_matching_record("antigravity")
        if record is not None:
            record_id = record.parents[2].name
            if health.RECORD_ID_RE.fullmatch(record_id):
                return record_id
    except (OSError, RuntimeError, ValueError):
        pass
    return None


def _change_health_pause(*args: str) -> bool:
    with contextlib.redirect_stdout(io.StringIO()):
        return _health().limits.main(list(args)) == 0


def _resume_returned_tool(tool: str, now: float) -> None:
    health = _health()
    local = datetime.fromtimestamp(now)
    try:
        subscriptions = health.limits.parse_subscriptions(health.limits.SUBSCRIPTIONS_PATH, local.date(), now=local)
        paused_automatically = any(
            pause.plan == health.PLANS[tool] and pause.role == "all" and pause.end is None
            and pause.why.startswith("Health watch: ")
            for pause in subscriptions["role_pauses"]
        )
        if paused_automatically and health.stopped(tool, now) is None:
            _change_health_pause("resume", "--role", "all", "--tool", TOOL_LABELS[tool])
    except (OSError, ValueError):
        pass


def _alert_log() -> Path:
    """Keep the alarm list local, including private-handoff installations."""
    git_dir = ROOT / ".git"
    if git_dir.exists():
        exclude = git_dir / "info" / "exclude"
        try:
            if not git_dir.is_dir() or ROOT.resolve() not in exclude.resolve().parents:
                return HANDOFF / "report-watch-alerts-sent"
            try:
                text = exclude.read_bytes()
            except FileNotFoundError:
                text = b""
            pattern = b"/.handoff/alerts-sent"
            if pattern not in text.splitlines():
                exclude.parent.mkdir(parents=True, exist_ok=True)
                with exclude.open("ab") as stream:
                    stream.write((b"\n" if text and not text.endswith(b"\n") else b"") + pattern + b"\n")
        except (OSError, ValueError, RuntimeError):
            return HANDOFF / "report-watch-alerts-sent"
    return HANDOFF / "alerts-sent"


class _AlarmClaim(NamedTuple):
    path: Path
    previous: bytes
    line: str


def _claim_alarm(key: str, now: float) -> _AlarmClaim | Literal[False] | None:
    """Check for a duplicate while holding the lock until the full entry is saved."""
    try:
        HANDOFF.mkdir(parents=True, exist_ok=True)
        lock = HANDOFF / "report-watch-alerts-lock"
        try:
            handle = lock.open("x", encoding="utf-8")
        except FileExistsError:
            if time.time() - lock.stat().st_mtime > HEALTH_CHECK_SECONDS:
                clear_file(lock)
            return False
        claimed = False
        try:
            handle.close()
            path = _alert_log()
            try:
                previous = path.read_bytes()
            except FileNotFoundError:
                previous = b""
            key_bytes = key.encode("utf-8")
            if any(line.partition(b"\t")[0] == key_bytes for line in previous.splitlines()):
                return False
            claimed = True
            return _AlarmClaim(path, previous, f"{key}\t{now:.6f}")
        finally:
            if not claimed:
                clear_file(lock)
    except (OSError, ValueError):
        return None


def _save_alarm(claim: _AlarmClaim, outcomes: list[str]) -> None:
    """Publish the complete alarm and its outcomes together."""
    previous = claim.previous
    if previous and not previous.endswith(b"\n"):
        previous += b"\n"
    entry = "\n".join([claim.line, *outcomes]) + "\n"
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=claim.path.parent, prefix="report-watch-alerts-", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(previous + entry.encode("utf-8"))
        for attempt in range(3):
            try:
                os.replace(temporary, claim.path)
                break
            except PermissionError:
                if attempt == 2:
                    raise
                time.sleep(0.05)
    finally:
        if temporary is not None:
            clear_file(temporary)


_TOAST_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
[Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent('ToastText04')
$nodes = $xml.GetElementsByTagName('text')
$nodes.Item(0).AppendChild($xml.CreateTextNode($env:KIT_HEALTH_TITLE)) | Out-Null
$nodes.Item(1).AppendChild($xml.CreateTextNode($env:KIT_HEALTH_EVENT)) | Out-Null
$nodes.Item(2).AppendChild($xml.CreateTextNode($env:KIT_HEALTH_NEXT)) | Out-Null
$audio = $xml.CreateElement('audio')
$audio.SetAttribute('silent', 'true') | Out-Null
$xml.DocumentElement.AppendChild($audio) | Out-Null
$toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show($toast)
"""


def _show_popup(tool: str, event: str, next_step: str) -> None:
    if os.name != "nt":
        raise RuntimeError("Windows notifications are unavailable")
    project = ROOT.name
    names = {os.environ.get("USERNAME", "")}
    try:
        names.add(Path.home().name)
    except RuntimeError:
        pass
    if any(name and name.casefold() in project.casefold() for name in names):
        project = "Project"
    env = dict(os.environ, KIT_HEALTH_TITLE=f"{project}: {tool} alert", KIT_HEALTH_EVENT=event, KIT_HEALTH_NEXT=next_step)
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _TOAST_SCRIPT],
        env=env, capture_output=True, check=False, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if result.returncode:
        raise RuntimeError("Windows refused the notification")


def _emit_alarm(claim: _AlarmClaim | None, line: str, tool: str, event: str, next_step: str, *, paused=True) -> None:
    print(line, flush=True)
    outcomes = []
    if not paused:
        outcomes.append("PAUSE SKIPPED: the tool's pause could not be recorded")
    try:
        if claim is None:
            outcomes.append("POPUP SKIPPED: the local alarm list was unavailable")
        else:
            try:
                _show_popup(tool, event, next_step)
            except (OSError, RuntimeError, subprocess.TimeoutExpired):
                outcomes.append("POPUP SKIPPED: Windows could not show the notification")
            try:
                _save_alarm(claim, outcomes)
            except OSError:
                print("HEALTH NOTE: the local alarm list could not be saved", flush=True)
    finally:
        if claim is not None:
            clear_file(HANDOFF / "report-watch-alerts-lock")
        for outcome in outcomes:
            print(outcome, flush=True)


def write_review_mark(job: str, now: float) -> int:
    mark = HANDOFF / f"{job}-review.started"
    try:
        if (HANDOFF / f"{job}-review.md").is_file():
            mark.unlink(missing_ok=True)
            print(f"Review complete: {job}", flush=True)
            return 0
        HANDOFF.mkdir(parents=True, exist_ok=True)
        mark.write_text(f"Review started {datetime.fromtimestamp(now):%Y-%m-%d %H:%M:%S}\n", encoding="utf-8")
        os.utime(mark, (now, now))
    except OSError:
        print("Could not record the review start.", flush=True)
        return 1
    print(f"Review in progress: {job}", flush=True)
    return 0


def _last_tool_report(tool: str) -> tuple[str, int] | None:
    last = None
    for baton in READY.glob("*.taken"):
        info = parse_baton_file(baton)
        if info["tool"] != tool or not info["readable"]:
            continue
        role = info["role"]
        report = _file_sig(_target_report_path(baton.stem, role if role in ROLE_HANDOFF_SUFFIX else None))
        if report and report[0] > 0 and (last is None or report[1] > last[1]):
            last = baton.stem, report[1]
    return last


def _quiet_reason(tool: str, now: float, since: float, minutes: float, notes: set[str], label: str) -> str | None:
    evidence = _health().activity(tool, now, since, minutes * 60)
    if now - max(since, evidence.latest or 0) < minutes * 60:
        if evidence.fallback:
            note = f"HEALTH NOTE: {label}: {evidence.fallback}"
            if note not in notes:
                print(note, flush=True)
                notes.add(note)
        return None
    detail = f"; {evidence.fallback}" if evidence.fallback else ""
    return f"no sign of life for {minutes:g} minutes{detail}"


def _claude_waiting_for_owner(since: float) -> bool:
    path = HANDOFF / "now-step"
    sig = _file_sig(path)
    if sig is None:
        return False
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError, RecursionError):
        return False
    if not isinstance(raw, dict):
        return False
    waiting = raw.get("waiting_for_owner")
    if not isinstance(waiting, str) or not waiting.strip():
        return False
    stamp = raw.get("at")
    if isinstance(stamp, (int, float)) and not isinstance(stamp, bool) and math.isfinite(stamp):
        step_time = float(stamp)
    else:
        step_time = sig[1] / 1_000_000_000
    return step_time > since


def check_claude_health(tool: str, now: float, notes: set[str]) -> bool:
    for mark in HANDOFF.glob("*-review.started"):
        if mark.with_suffix(".md").is_file():
            clear_file(mark)
    pending = _last_tool_report(tool)
    if pending is None:
        return False
    job, reported_ns = pending
    since = reported_ns / 1_000_000_000
    if (HANDOFF / f"{job}-review.md").is_file() or now - since < CLAUDE_SILENT_MINUTES * 60:
        return False
    review = _file_sig(HANDOFF / f"{job}-review.started")
    if review and now - review[1] / 1_000_000_000 < REVIEW_MARK_MINUTES * 60:
        return False
    if _claude_waiting_for_owner(since):
        return False
    stopped = _health().stopped("claude", now)
    reason = stopped.reason if stopped else _quiet_reason(tool="claude", now=now, since=since,
                                                         minutes=CLAUDE_SILENT_MINUTES, notes=notes, label="Claude Code")
    if reason is None:
        return False
    claim = _claim_alarm(f"claude-silent {tool} {job} {reported_ns}", now)
    if claim is False:
        return False
    mode = 3 if tool == "antigravity" else 4
    _emit_alarm(claim, f"CLAUDE SILENT: {reason}", "Claude Code", "Claude Code seems to have stopped.",
                f"Wait or type /work-mode {mode} in {TOOL_LABELS[tool]}.")
    return True


def check_tool_health(job: str, role: str | None, now: float, notes: set[str]) -> bool:
    baton = _find_job_baton(job)
    if baton is None:
        return False
    meta = parse_baton_file(baton)
    sig = _file_sig(baton)
    if sig is None or not meta["readable"] or (role and meta["has_role_line"] and role != meta["role"]):
        return False
    tool = meta["tool"]
    label = TOOL_LABELS[tool]
    since = sig[1] / 1_000_000_000
    stopped = _health().stopped(tool, now)
    reason = stopped.reason if stopped else _quiet_reason(tool, now, since, TOOL_QUIET_MINUTES, notes, label)
    if reason is None:
        return False
    status = "TOOL STOPPED" if stopped else "TOOL QUIET"
    claim = _claim_alarm(f"{status} {tool} {job} {role or meta['role']} {sig[1]}", now)
    if claim is False:
        return False
    paused = True
    if stopped:
        paused = _change_health_pause(
            "pause", "--role", "all", "--tool", label, "--until", stopped.until, "--why", f"Health watch: {reason}",
        )
        event = f"{label} stopped."
        next_step = "Claude Code can re-route unfinished work." if paused else "Check the tool before re-routing."
    else:
        event = f"{label} has been quiet for {TOOL_QUIET_MINUTES} minutes."
        next_step = "Check its panel before moving the job."
    _emit_alarm(claim, f"{status}: {label}: {reason}", label, event, next_step, paused=paused)
    return True


def modelcheck_file(job: str) -> Path:
    """Return the watcher-written model check file path .handoff/<job>-modelcheck.txt."""
    return HANDOFF / f"{job}-modelcheck.txt"


def _shift_working_job(tool: str) -> str | None:
    """Return the job name when tool's shift sign currently says 'working <job>', else None."""
    code, line = read_shift_status(tool)
    prefix = "SHIFT ON: working on job "
    if code == 0 and line.startswith(prefix):
        return line[len(prefix):].strip()
    return None


def _run_antigravity_modelcheck(job: str) -> str | None:
    """Run modelcheck for an Antigravity job outside Antigravity's sandbox and return its result line."""
    old = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        import argparse
        import modelcheck
        _, line = modelcheck.check_model(
            argparse.Namespace(tool="antigravity", job=job, role=None, built_by=None)
        )
        return line.splitlines()[0].strip() if line else None
    except (OSError, ValueError, RuntimeError):
        return None
    finally:
        sys.dont_write_bytecode = old


def _write_modelcheck_result(job: str, line: str) -> bool:
    """Atomically write only the single modelcheck result line to .handoff/<job>-modelcheck.txt."""
    clean = line.splitlines()[0].strip() if line else ""
    if not clean.startswith(("MODEL OK:", "MODEL WRONG:", "MODEL WRONG TOOL:", "MODEL UNKNOWN:")):
        return False
    target = modelcheck_file(job)
    temporary = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent,
            prefix=f"report-watch-modelcheck-{job}-", suffix=".tmp", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            stream.write(clean + "\n")
        for attempt in range(3):
            try:
                os.replace(temporary, target)
                temporary = None
                return True
            except PermissionError:
                if attempt < 2:
                    time.sleep(0.05)
        return False
    except OSError:
        return False
    finally:
        if temporary is not None:
            clear_file(temporary)


_RUN_CLAIM_TARGETS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("scenarios", re.compile(r"\bscenarios\b", re.IGNORECASE)),
    ("unit tests", re.compile(r"\bunit\s+tests\b", re.IGNORECASE)),
)
_RUN_RESULT_RE = re.compile(r"\b(?:ok|pass(?:ed)?|fail(?:ed)?|errors?)\b", re.IGNORECASE)


def _parse_iso_timestamp(value: Any) -> tuple[float, str] | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        dt = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    return dt.timestamp(), dt.strftime("%H:%M:%S")


def _read_runs_since(since_time: float | None) -> list[dict[str, Any]]:
    path = HANDOFF / "runs.log"
    try:
        raw = path.read_bytes().decode("utf-8-sig", errors="replace")
    except OSError:
        return []
    runs: list[dict[str, Any]] = []
    for line in raw.splitlines():
        text = line.strip()
        if not text:
            continue
        try:
            item = json.loads(text)
        except (ValueError, RecursionError):
            continue
        if not isinstance(item, dict):
            continue
        label = item.get("label")
        if not isinstance(label, str) or not label.strip():
            continue
        start_info = _parse_iso_timestamp(item.get("start"))
        end_info = _parse_iso_timestamp(item.get("end"))
        if start_info is None or end_info is None:
            continue
        start_ts, start_clock = start_info
        end_ts, end_clock = end_info
        if since_time is not None and start_ts < since_time:
            continue
        exit_code = item.get("exit_code")
        passed = item.get("passed")
        failed = item.get("failed")
        if (
            not isinstance(exit_code, int) or isinstance(exit_code, bool)
            or not isinstance(passed, int) or isinstance(passed, bool)
            or not isinstance(failed, int) or isinstance(failed, bool)
        ):
            continue
        runs.append({
            "label": " ".join(label.split()),
            "start_ts": start_ts,
            "end_ts": end_ts,
            "start_clock": start_clock,
            "end_clock": end_clock,
            "minutes": max(0.0, (end_ts - start_ts) / 60.0),
            "exit_code": exit_code,
            "passed": max(0, passed),
            "failed": max(0, failed),
        })
    return runs


def _report_runs_and_claims(report_path: Path, since_time: float | None) -> None:
    runs = _read_runs_since(since_time)
    if not runs:
        print("RUNS SINCE BATON: none", flush=True)
    else:
        print("RUNS SINCE BATON:", flush=True)
        for run in runs:
            print(
                f"  {run['label']}: {run['start_clock']}-{run['end_clock']} "
                f"({run['minutes']:.1f} min), exit {run['exit_code']}, "
                f"{run['passed']} passed, {run['failed']} failed",
                flush=True,
            )
    try:
        raw = report_path.read_bytes()
        if raw.startswith(UTF8_BOM):
            raw = raw[len(UTF8_BOM):]
        report_text = raw.decode("utf-8", errors="replace")
    except OSError:
        return
    for name, pattern in _RUN_CLAIM_TARGETS:
        claimed = any(
            pattern.search(line) and _RUN_RESULT_RE.search(line)
            for line in report_text.splitlines()
        )
        if claimed and not any(pattern.search(run["label"]) for run in runs):
            print(f"CLAIM CHECK: the report names {name} but no tracked run was seen", flush=True)


def wait_for_report(
    job: str,
    minutes: float,
    poll_seconds: float = POLL_SECONDS,
    *,
    role: str | None = None,
) -> int:
    target_report = _target_report_path(job, role)
    snapshot_path = _snapshot_path_for(job, role)
    watch_file = report_watch_file(job)
    existing_snapshot_sig = _file_sig(snapshot_path)
    initial_sig = _file_sig(target_report)
    if (
        existing_snapshot_sig is not None
        and initial_sig is not None
        and initial_sig[0] > 0
        and initial_sig[1] > existing_snapshot_sig[1]
    ):
        # A restarted watcher reuses the job's snapshot; a report written after that snapshot counts as arrived.
        initial_sig = None
    if _shift_working_job("antigravity") != job:
        clear_file(modelcheck_file(job))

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
        last_sig: tuple[int, int] | None = None
        next_health_check = 0.0
        health_notes: set[str] = set()
        modelcheck_done = False
        last_modelcheck_line: str | None = None
        while time.monotonic() < deadline:
            now = time.monotonic()
            if now - last_refresh >= REPORT_WATCH_REFRESH_SECONDS:
                write_report_watch_signal(job)
                last_refresh = now

            if not modelcheck_done and read_work_mode() == 1 and _shift_working_job("antigravity") == job:
                baton_path = _find_job_baton(job)
                if baton_path is not None:
                    baton_meta = parse_baton_file(baton_path)
                    role_ok = role is None or not baton_meta["has_role_line"] or role == baton_meta["role"]
                    if baton_meta["readable"] and baton_meta["tool"] == "antigravity" and role_ok:
                        mc_line = _run_antigravity_modelcheck(job)
                        if mc_line is not None:
                            if mc_line != last_modelcheck_line:
                                _write_modelcheck_result(job, mc_line)
                                last_modelcheck_line = mc_line
                            if not mc_line.startswith("MODEL WRONG:"):
                                modelcheck_done = True

            cur_sig = _file_sig(target_report)
            if cur_sig is not None and cur_sig[0] > 0:
                # A file that already existed when the watcher started counts only after it changes.
                if initial_sig is not None and cur_sig == initial_sig:
                    last_sig = None
                elif cur_sig == last_sig:
                    print(f"REPORT READY: {job}", flush=True)
                    # Manual route (/coder-take-job) leaves <job>.ready behind; mark only when our report arrived.
                    baton_info: dict[str, Any] | None = None
                    baton_time: float | None = None
                    baton_ready = READY / f"{job}.ready"
                    try:
                        if baton_ready.is_file():
                            bsig = _file_sig(baton_ready)
                            if bsig is not None:
                                baton_time = bsig[1] / 1_000_000_000
                            baton_info = parse_baton_file(baton_ready)
                            baton_ready.replace(baton_ready.with_suffix(".taken"))
                            print(f"Job file {job}.ready marked as taken (manual route).", flush=True)
                    except OSError:
                        pass
                    if baton_info is None:
                        bp2 = _find_job_baton(job)
                        if bp2 is not None:
                            bsig = _file_sig(bp2)
                            if bsig is not None:
                                baton_time = bsig[1] / 1_000_000_000
                            baton_info = parse_baton_file(bp2)
                    if baton_time is None:
                        ssig = _file_sig(snapshot_path)
                        if ssig is not None:
                            baton_time = ssig[1] / 1_000_000_000

                    diff_lists = report_changed_files(snapshot_path, ROOT)
                    effective_role = role or (baton_info.get("role") if baton_info else "builder")

                    # Hand-off check 1: every "Read in full" path in the baton must be listed under "Files read:".
                    if baton_info and baton_info.get("read_in_full"):
                        opened = parse_report_files_read(target_report)
                        missing = [p for p in baton_info["read_in_full"] if p not in opened]
                        if missing:
                            print(f"SEND BACK: {', '.join(missing)}", flush=True)
                    elif baton_info and baton_info.get("mentions_read_in_full"):
                        print('CHECK SKIPPED: the baton\'s "Read in full" list could not be read', flush=True)

                    # Hand-off check 2: test-designer may change only test files and its own handoff file.
                    if effective_role == "test-designer" and diff_lists is not None:
                        added, changed, deleted = diff_lists
                        touched = sorted(set(added) | set(changed) | set(deleted))
                        bad_files = [p for p in touched if not _is_allowed_test_designer_file(p, job)]
                        if bad_files:
                            print(f"STOP: the test designer changed {', '.join(bad_files)}", flush=True)

                    _report_runs_and_claims(target_report, baton_time)

                    return 0
                else:
                    last_sig = cur_sig
            else:
                last_sig = None

            if (cur_sig is None or cur_sig == initial_sig) and now >= next_health_check:
                next_health_check = now + HEALTH_CHECK_SECONDS
                if check_tool_health(job, role, time.time(), health_notes):
                    return 4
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
    if args and args[0] == "reviewing":
        if len(args) == 2 and JOB_NAME_RE.fullmatch(args[1]):
            return write_review_mark(args[1], time.time())
        print("Use: watch.py reviewing <job>")
        return 2
    if args and args[0] == "changed":
        valid = len(args) == 2 or (len(args) == 4 and args[2] == "--role")
        if not valid or any(not JOB_NAME_RE.fullmatch(name) for name in args[1::2]):
            print("Use: watch.py changed <job> [--role <role>]")
            return 2
        role = args[3].lower() if len(args) == 4 else None
        result = report_changed_files(_snapshot_path_for(args[1], role), consume_snapshot=False)
        return 1 if result is None else 0

    minutes: float = WAIT_MINUTES
    poll_seconds: float = POLL_SECONDS
    new_shift = False
    requested_tool: str | None = None
    requested_role: str | None = None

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

    if "--tool" in args:
        i = args.index("--tool")
        if i + 1 >= len(args):
            print("--tool must be antigravity or codex")
            return 2
        requested_tool = args[i + 1].strip().lower()
        if requested_tool not in VALID_TOOLS:
            print("--tool must be antigravity or codex")
            return 2
        del args[i:i + 2]
        if "--tool" in args:
            print("Use --tool only once.")
            return 2

    if "--role" in args:
        i = args.index("--role")
        if i + 1 >= len(args):
            print(f"--role must be one of: {', '.join(sorted(ROLE_HANDOFF_SUFFIX.keys()))}")
            return 2
        requested_role = args[i + 1].strip().lower()
        if requested_role not in ROLE_HANDOFF_SUFFIX:
            print(f"--role must be one of: {', '.join(sorted(ROLE_HANDOFF_SUFFIX.keys()))}")
            return 2
        del args[i:i + 2]
        if "--role" in args:
            print("Use --role only once.")
            return 2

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

    if len(args) == 2 and args[0] == "report":
        if requested_tool is not None:
            print(__doc__)
            return 2
        if not JOB_NAME_RE.fullmatch(args[1]):
            print("Use: watch.py report <job> [--role <role>]")
            return 2
        return wait_for_report(args[1], minutes, poll_seconds, role=requested_role)
    if requested_role is not None:
        print(__doc__)
        return 2
    if args == ["job"]:
        tool = requested_tool or "antigravity"
        return wait_for_job(minutes, poll_seconds, new_shift=new_shift, shift_number=shift_number, tool=tool)
    if new_shift or shift_number is not None:
        print(__doc__)
        return 2
    if args == ["status"]:
        tools_to_check = (requested_tool,) if requested_tool else VALID_TOOLS
        any_on = False
        for t in tools_to_check:
            code, line = read_shift_status(t)
            if code == 0:
                any_on = True
            print(f"{TOOL_LABELS[t]}: {line}", flush=True)
        return 0 if any_on else 1
    if args == ["end"]:
        tool = requested_tool or "antigravity"
        _, _, stop_file, _ = _tool_files(tool)
        clear_shift_signal(tool)
        clear_file(stop_file)
        clear_shift_id(tool)
        print("SHIFT ENDED: the shift ended here.", flush=True)
        return 3
    if args == ["stop"]:
        tools_to_stop = (requested_tool,) if requested_tool else VALID_TOOLS
        running: list[str] = []
        for t in tools_to_stop:
            code, _ = read_shift_status(t)
            if code == 0:
                running.append(t)
        if not running:
            print("NO SHIFT RUNNING: nothing to stop.", flush=True)
            return 0
        for t in running:
            _, _, stop_file, label = _tool_files(t)
            try:
                stop_file.parent.mkdir(parents=True, exist_ok=True)
                stop_file.write_text(f"The owner asked to end {label}'s shift.\n", encoding="utf-8")
            except OSError as exc:
                print(
                    f"Could not write stop signal (.handoff/{stop_file.name}): {exc.strerror or exc}",
                    flush=True,
                )
                return 1
        names = " and ".join(TOOL_LABELS[t] for t in running)
        print(
            f"STOP SENT: {names}'s shift ends within a few seconds (or right after its current job).",
            flush=True,
        )
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
