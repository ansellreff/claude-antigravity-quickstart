"""Show or switch the project's work mode, and report unfinished hand-off steps.

Usage:
    python scripts/workmode.py show
    python scripts/workmode.py set <mode> --by "Claude Code"|"Antigravity"|"Codex" [--reason "<text>"]
    python scripts/workmode.py progress
    python scripts/workmode.py roles

Modes (numbers or words, case ignored):
    1 / both         Claude Code + Antigravity
    2 / claude       Claude Code only
    3 / antigravity  Antigravity only
    4 / codex        Codex only

Exit codes:
    0 = done (show, set, or progress succeeded)
    1 = failed (for example, broken .antigravity-kit/work-mode.json)
    2 = wrong usage
"""

from __future__ import annotations

import argparse
from datetime import date, datetime
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MODE_FILE_REL = Path(".antigravity-kit") / "work-mode.json"
BOARD_REL = Path("docs") / "milestones" / "README.md"
HANDOFF_REL = Path(".handoff")
WATCH_REL = Path("scripts") / "watch.py"

UTF8_BOM = b"\xef\xbb\xbf"
MAX_HISTORY = 20
MAX_REASON_LEN = 200
REPORT_WATCH_PREFIX = "report-watch-"
REPORT_WATCH_MAX_AGE_SECONDS = 180  # 3 minutes without a refresh counts as "not running"

MODE_NAMES: dict[int, str] = {
    1: "Claude Code + Antigravity",
    2: "Claude Code only",
    3: "Antigravity only",
    4: "Codex only",
}

MODE_ALIASES: dict[str, int] = {
    "1": 1,
    "both": 1,
    "2": 2,
    "claude": 2,
    "3": 3,
    "antigravity": 3,
    "4": 4,
    "codex": 4,
}

NEXT_STEP_BY_MODE: dict[int, str] = {
    1: "Type /coder-start-shift in the Antigravity panel.",
    2: "Claude Code does all the work; Antigravity's shift ends.",
    3: "Chat in the Antigravity panel: type /work-mode there.",
    4: "Chat in Codex's panel: open a new chat and type /work-mode there.",
}

VALID_BY: tuple[str, ...] = ("Claude Code", "Antigravity", "Codex")
MODE_OPTIONS = "1|2|3|4 or both|claude|antigravity|codex"
MONTH_ABBR: tuple[str, ...] = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)

WORK_MODE_BEGIN = "<!-- work-mode:begin -->"
WORK_MODE_END = "<!-- work-mode:end -->"


def parse_mode(value: str) -> int | None:
    """Parse a mode number or word (case ignored), or return None if invalid."""
    return MODE_ALIASES.get(value.strip().lower())


def format_timestamp(now: datetime | None = None) -> str:
    """Format local time as e.g. '7 Dec 2026 14:05' regardless of OS locale."""
    dt = now or datetime.now()
    return f"{dt.day} {MONTH_ABBR[dt.month - 1]} {dt.year} {dt.strftime('%H:%M')}"


def format_board_line(mode: int, since: str, by: str) -> str:
    return f"> **Work mode:** {mode}, {MODE_NAMES[mode]} (since {since}, set by {by}). Switch with /work-mode."


def _is_valid_mode_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool) and val in MODE_NAMES


def load_mode_file(root: Path = ROOT) -> tuple[str, dict[str, Any] | None, str | None]:
    """Read .antigravity-kit/work-mode.json -> ('missing'|'ok'|'broken', data, error_message)."""
    mode_path = root / MODE_FILE_REL
    if not mode_path.is_file():
        return "missing", None, None
    try:
        raw = mode_path.read_bytes()
    except OSError as exc:
        return "broken", None, f"could not read file ({exc.strerror or exc})"
    if raw.startswith(UTF8_BOM):
        raw = raw[len(UTF8_BOM):]
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return "broken", None, f"not valid JSON ({exc})"

    if not isinstance(data, dict):
        return "broken", None, "file must hold a JSON object"
    if not _is_valid_mode_int(data.get("mode")):
        return "broken", None, "mode must be 1, 2, 3, or 4"
    if not isinstance(data.get("since"), str) or not data["since"].strip():
        return "broken", None, "missing or invalid 'since' value"
    if not isinstance(data.get("by"), str) or not data["by"].strip():
        return "broken", None, "missing or invalid 'by' value"
    history = data.get("history")
    if not isinstance(history, list):
        return "broken", None, "missing or invalid 'history' list"
    for item in history:
        if not isinstance(item, dict):
            return "broken", None, "a history entry is not an object"
        if not _is_valid_mode_int(item.get("mode")):
            return "broken", None, "a history entry has an invalid mode"
        if not isinstance(item.get("since"), str) or not isinstance(item.get("by"), str):
            return "broken", None, "a history entry is missing 'since' or 'by'"
        if not isinstance(item.get("reason"), str):
            return "broken", None, "a history entry has an invalid 'reason'"
    return "ok", data, None


def write_mode_file(data: dict[str, Any], root: Path = ROOT) -> str | None:
    """Write .antigravity-kit/work-mode.json atomically. Return error message or None on success."""
    mode_path = root / MODE_FILE_REL
    payload = json.dumps(data, indent=2) + "\n"
    token = secrets.token_hex(6)
    tmp_path = mode_path.with_name(f"work-mode.{os.getpid()}.{token}.tmp")
    try:
        mode_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return f"could not create folder {mode_path.parent}: {exc.strerror or exc}"

    last_exc: OSError | None = None
    for attempt in range(5):
        try:
            tmp_path.write_text(payload, encoding="utf-8")
            tmp_path.replace(mode_path)
            return None
        except OSError as exc:
            last_exc = exc
            try:
                tmp_path.unlink()
            except OSError:
                pass
            if attempt < 4:
                time.sleep(0.05)
    return f"could not write {MODE_FILE_REL.as_posix()}: {last_exc.strerror if last_exc else 'write failed'}"


def update_board_line(mode: int, since: str, by: str, root: Path = ROOT) -> str | None:
    """Update or insert the work-mode block in docs/milestones/README.md. Return WARN line or None."""
    board_path = root / BOARD_REL
    if not board_path.is_file():
        return f"WARN: project board not found ({BOARD_REL.as_posix()}); work mode was still set."

    try:
        raw = board_path.read_bytes()
    except OSError as exc:
        return f"WARN: could not read {BOARD_REL.as_posix()} ({exc.strerror or exc}); work mode was still set."

    has_bom = raw.startswith(UTF8_BOM)
    body = raw[len(UTF8_BOM):] if has_bom else raw
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        return f"WARN: {BOARD_REL.as_posix()} is not valid UTF-8 text; work mode was still set."

    eol = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines(keepends=True)
    begins = [i for i, ln in enumerate(lines) if ln.rstrip("\r\n") == WORK_MODE_BEGIN]
    ends = [i for i, ln in enumerate(lines) if ln.rstrip("\r\n") == WORK_MODE_END]

    mode_line = format_board_line(mode, since, by)

    if len(begins) == 1 and len(ends) == 1 and begins[0] < ends[0]:
        begin_idx = begins[0]
        end_idx = ends[0]
        end_raw = lines[end_idx]
        end_nl = end_raw[len(end_raw.rstrip("\r\n")):]
        block = f"{WORK_MODE_BEGIN}{eol}{mode_line}{eol}{WORK_MODE_END}{end_nl}"
        new_text = "".join(lines[:begin_idx]) + block + "".join(lines[end_idx + 1:])
    elif not begins and not ends:
        block = f"{WORK_MODE_BEGIN}{eol}{mode_line}{eol}{WORK_MODE_END}{eol}"
        heading_idx = next((i for i, ln in enumerate(lines) if ln.startswith("# ")), None)
        if heading_idx is not None:
            heading_line = lines[heading_idx]
            if not heading_line.endswith(("\r\n", "\n")):
                heading_line = heading_line + eol
            new_text = "".join(lines[:heading_idx]) + heading_line + block + "".join(lines[heading_idx + 1:])
        else:
            new_text = block + text
    else:
        return (
            f"WARN: {BOARD_REL.as_posix()} has broken work-mode markers; "
            "board was not changed, work mode was still set."
        )

    out_bytes = (UTF8_BOM if has_bom else b"") + new_text.encode("utf-8")
    try:
        board_path.write_bytes(out_bytes)
    except OSError as exc:
        return f"WARN: could not update {BOARD_REL.as_posix()} ({exc.strerror or exc}); work mode was still set."
    return None


def _read_watch_settings(root: Path = ROOT) -> tuple[float, float]:
    """Read (wait_minutes, poll_seconds) from scripts/watch.py, falling back to kit defaults."""
    wait_minutes = 120.0
    poll_seconds = 5.0
    watch_path = root / WATCH_REL
    try:
        text = watch_path.read_text(encoding="utf-8")
    except OSError:
        return wait_minutes, poll_seconds
    m_wait = re.search(r"^\s*WAIT_MINUTES\s*=\s*([0-9]+(?:\.[0-9]+)?)", text, re.MULTILINE)
    if m_wait:
        wait_minutes = float(m_wait.group(1))
    m_poll = re.search(r"^\s*POLL_SECONDS\s*=\s*([0-9]+(?:\.[0-9]+)?)", text, re.MULTILINE)
    if m_poll:
        poll_seconds = float(m_poll.group(1))
    return wait_minutes, poll_seconds


def is_shift_running(root: Path = ROOT, *, clean_stale: bool = True, tool: str = "antigravity") -> bool:
    """Check .handoff/shift-on (or shift-on-codex) the same way watch.py status does; optionally remove if outdated."""
    shift_name = "shift-on-codex" if tool == "codex" else "shift-on"
    shift_file = root / HANDOFF_REL / shift_name
    try:
        if not shift_file.is_file():
            return False
    except OSError:
        return False

    wait_minutes, poll_seconds = _read_watch_settings(root)
    text = ""
    age_seconds = 0.0
    for attempt in range(2):
        try:
            stat_info = shift_file.stat()
            text = shift_file.read_text(encoding="utf-8").strip()
            age_seconds = time.time() - stat_info.st_mtime
            if text:
                break
        except FileNotFoundError:
            return False
        except (OSError, UnicodeDecodeError):
            if attempt == 1:
                return False
        time.sleep(0.05)

    parts = text.split()
    if parts and parts[0] == "waiting" and age_seconds <= 3 * poll_seconds:
        return True
    if parts and parts[0] == "working" and len(parts) >= 2 and age_seconds <= wait_minutes * 60:
        return True
    if clean_stale:
        try:
            shift_file.unlink()
        except OSError:
            pass
    return False


def is_report_watcher_running(job_name: str, root: Path = ROOT) -> bool:
    """Return True if .handoff/report-watch-<job> exists and was refreshed within 3 minutes (read-only)."""
    watch_file = root / HANDOFF_REL / f"{REPORT_WATCH_PREFIX}{job_name}"
    try:
        if not watch_file.is_file():
            return False
        age_seconds = time.time() - watch_file.stat().st_mtime
    except OSError:
        return False
    return age_seconds <= REPORT_WATCH_MAX_AGE_SECONDS


def write_stop_signal(root: Path = ROOT, *, tool: str = "antigravity") -> str | None:
    """Write .handoff/stop-shift (or stop-shift-codex) exactly as watch.py stop does. Return WARN line on failure or None."""
    stop_name = "stop-shift-codex" if tool == "codex" else "stop-shift"
    label = "Codex" if tool == "codex" else "Antigravity"
    stop_file = root / HANDOFF_REL / stop_name
    try:
        stop_file.parent.mkdir(parents=True, exist_ok=True)
        stop_file.write_text(f"The owner asked to end {label}'s shift.\n", encoding="utf-8")
        return None
    except OSError as exc:
        return f"WARN: could not write stop signal (.handoff/{stop_name}): {exc.strerror or exc}"


def cmd_show(root: Path = ROOT) -> int:
    status, data, err = load_mode_file(root)
    if status == "missing":
        print(f"WORK MODE: 1 ({MODE_NAMES[1]}), not set yet (default).")
        return 0
    if status == "broken" or data is None:
        print(f"FAIL: {MODE_FILE_REL.as_posix()} is broken ({err}).")
        return 1
    mode = data["mode"]
    print(f"WORK MODE: {mode} ({MODE_NAMES[mode]}), since {data['since']}, set by {data['by']}.")
    return 0


def cmd_set(mode_raw: str, by: str, reason: str, root: Path = ROOT) -> int:
    mode = parse_mode(mode_raw)
    if mode is None:
        print(f'Usage: workmode.py set <{MODE_OPTIONS}> --by "Claude Code"|"Antigravity"|"Codex" [--reason "<text>"]')
        return 2
    if by not in VALID_BY:
        print('Usage: --by must be "Claude Code", "Antigravity", or "Codex".')
        return 2
    if "\n" in reason or "\r" in reason:
        print("Usage: --reason must be one line (no line breaks).")
        return 2
    if len(reason) > MAX_REASON_LEN:
        print(f"Usage: --reason must be at most {MAX_REASON_LEN} characters.")
        return 2

    status, current, err = load_mode_file(root)
    if status == "broken":
        print(f"FAIL: {MODE_FILE_REL.as_posix()} is broken ({err}).")
        return 1

    if status == "ok" and current is not None and current["mode"] == mode:
        print(f"WORK MODE: already {mode} ({MODE_NAMES[mode]}). Nothing changed.")
        return 0

    since = format_timestamp()
    new_entry = {
        "mode": mode,
        "since": since,
        "by": by,
        "reason": reason,
    }
    old_history = list(current["history"]) if (status == "ok" and current is not None) else []
    new_data = {
        "mode": mode,
        "since": since,
        "by": by,
        "history": [new_entry, *old_history][:MAX_HISTORY],
    }

    write_err = write_mode_file(new_data, root)
    if write_err:
        print(f"FAIL: {write_err}")
        return 1

    warnings: list[str] = []
    board_warn = update_board_line(mode, since, by, root)
    if board_warn:
        warnings.append(board_warn)

    if mode != 1:
        for shift_tool in ("antigravity", "codex"):
            if is_shift_running(root, tool=shift_tool):
                stop_warn = write_stop_signal(root, tool=shift_tool)
                if stop_warn:
                    warnings.append(stop_warn)

    print(f"WORK MODE SET: {mode} ({MODE_NAMES[mode]}).")
    print(NEXT_STEP_BY_MODE[mode])
    for warn in warnings:
        print(warn)
    return 0


def cmd_roles(root: Path = ROOT) -> int:
    """Show the role map for the project without checking live usage."""
    # Import only for this subcommand. The installer loads mode helpers from this file directly.
    previous_bytecode_setting = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        from limits import PLAN_LABELS, SETUP_NAMES_BY_PLANS, parse_subscriptions
    finally:
        sys.dont_write_bytecode = previous_bytecode_setting

    status, mode_data, err = load_mode_file(root)
    if status == "broken":
        print(f"FAIL: {MODE_FILE_REL.as_posix()} is broken ({err}).")
        return 1

    subscriptions = parse_subscriptions(root / "SUBSCRIPTIONS.md", date.today())
    for plan, info in subscriptions["plans"].items():
        if info["pause_passed"]:
            print(f"CONFIRM PLAN: {PLAN_LABELS[plan]}'s pause date passed. Is this plan active again?")

    active_plans = subscriptions["active_plans"]
    if mode_data and mode_data["mode"] == 4:
        if "codex" not in active_plans:
            print("No active ChatGPT plan for mode 4. Run /subscriptions to confirm your plans.")
            return 1
        active_plans = frozenset({"codex"})
    setup = SETUP_NAMES_BY_PLANS.get(active_plans)
    if setup is None:
        print("No active plans. Run /subscriptions to confirm your plans.")
        return 1
    roles = subscriptions["roles"] if subscriptions["active_setup"] == setup else {}
    roles = roles or subscriptions["fallbacks"].get(setup, {})
    if not roles:
        print(f"Role map missing for {setup}. Check SUBSCRIPTIONS.md and docs/FALLBACKS.md.")
        return 1
    print(f"ROLE MAP: {setup}")
    for role, choices in roles.items():
        print(f"{role}: {' | '.join(choices)}")
    return 0


def _read_baton_meta(path: Path) -> tuple[str, str | None]:
    """Read (tool, role_or_none) from a baton file; empty or missing defaults to ('antigravity', None)."""
    tool = "antigravity"
    role: str | None = None
    try:
        raw = path.read_bytes()
        if raw.startswith(UTF8_BOM):
            raw = raw[len(UTF8_BOM):]
        text = raw.decode("utf-8", errors="replace")
    except OSError:
        return tool, role
    for line in text.splitlines()[:10]:
        stripped = line.strip()
        if not stripped:
            continue
        m_tool = re.match(r"^tool:\s*(antigravity|codex)\s*$", stripped, re.IGNORECASE)
        if m_tool:
            tool = m_tool.group(1).lower()
            continue
        m_role = re.match(r"^role:\s*([A-Za-z0-9_-]+)\s*$", stripped, re.IGNORECASE)
        if m_role:
            role = m_role.group(1).lower()
    return tool, role


def _collect_progress_entries(root: Path = ROOT) -> list[tuple[str, str, bool, str, str | None]]:
    """Inspect .handoff/ read-only and return oldest-first list of (job, status_text, with_coder_baton, tool, role)."""
    handoff = root / HANDOFF_REL
    if not handoff.is_dir():
        return []

    jobs: dict[str, dict[str, Any]] = {}

    def record(
        job_name: str,
        kind: str,
        path: Path,
        *,
        baton_tool: str | None = None,
        baton_role: str | None = None,
    ) -> None:
        if not job_name:
            return
        try:
            mtime = path.stat().st_mtime
        except OSError:
            mtime = 0.0
        entry = jobs.setdefault(
            job_name,
            {
                "ready": False,
                "taken": False,
                "report": False,
                "review": False,
                "fix": False,
                "oldest": mtime,
                "tool": "antigravity",
                "role": None,
            },
        )
        entry[kind] = True
        if baton_tool is not None:
            entry["tool"] = baton_tool
        if baton_role is not None:
            entry["role"] = baton_role
        if mtime < entry["oldest"]:
            entry["oldest"] = mtime

    ready_dir = handoff / "ready"
    if ready_dir.is_dir():
        try:
            for item in ready_dir.iterdir():
                if not item.is_file():
                    continue
                if item.name.endswith(".ready"):
                    b_tool, b_role = _read_baton_meta(item)
                    record(item.name[:-len(".ready")], "ready", item, baton_tool=b_tool, baton_role=b_role)
                elif item.name.endswith(".taken"):
                    b_tool, b_role = _read_baton_meta(item)
                    record(item.name[:-len(".taken")], "taken", item, baton_tool=b_tool, baton_role=b_role)
        except OSError:
            pass

    try:
        for item in handoff.iterdir():
            if not item.is_file():
                continue
            name = item.name
            if name.endswith("-report.md"):
                record(name[:-len("-report.md")], "report", item)
            elif name.endswith("-review.md"):
                record(name[:-len("-review.md")], "review", item)
            elif name.endswith("-fix.md"):
                record(name[:-len("-fix.md")], "fix", item)
    except OSError:
        pass

    unfinished: list[tuple[float, str, str, bool, str, str | None]] = []
    for job_name, info in jobs.items():
        with_coder_baton = False
        if job_name == "SELFCHECK":
            if info["report"] or info["review"]:
                continue
            if info["taken"]:
                label = "started, no report yet"
                with_coder_baton = True
            elif info["ready"]:
                label = "waiting for the Coder"
                with_coder_baton = True
            else:
                continue
        else:
            if info["review"]:
                continue
            non_builder_baton = (
                info["role"] not in (None, "builder", "builder-core", "builder-ui", "builder-light")
                and (info["taken"] or info["ready"])
            )
            if non_builder_baton:
                label = "started, no report yet" if info["taken"] else "waiting for the Coder"
                with_coder_baton = True
            elif info["report"]:
                label = "report written, not reviewed yet"
            elif info["taken"]:
                label = "started, no report yet"
                with_coder_baton = True
            elif info["ready"]:
                label = "waiting for the Coder"
                with_coder_baton = True
            elif info["fix"]:
                label = "waiting for the Coder"
            else:
                continue
        unfinished.append((info["oldest"], job_name, label, with_coder_baton, info["tool"], info["role"]))

    unfinished.sort(key=lambda row: (row[0], row[1]))
    return [(job_name, label, with_coder_baton, tool, role) for _, job_name, label, with_coder_baton, tool, role in unfinished]


def collect_unfinished_progress(root: Path = ROOT) -> list[tuple[str, str]]:
    """Inspect .handoff/ read-only and return oldest-first list of (job, status_text) for unfinished jobs."""
    return [(job_name, label) for job_name, label, _, _, _ in _collect_progress_entries(root)]


def cmd_progress(root: Path = ROOT) -> int:
    entries = _collect_progress_entries(root)
    for job_name, label, _, _, _ in entries:
        print(f"{job_name}: {label}")

    status, data, _ = load_mode_file(root)
    current_mode = data["mode"] if (status == "ok" and data is not None) else 1
    coder_entries = [(job_name, tool, role) for job_name, _, with_coder_baton, tool, role in entries if with_coder_baton]
    if current_mode == 1 and coder_entries:
        for job_name, _, role in coder_entries:
            if not is_report_watcher_running(job_name, root):
                role_flag = f" --role {role}" if role else ""
                print(
                    f'{job_name}: no report watcher running (after a restart?): '
                    f'Claude restarts "watch.py report {job_name}{role_flag}"'
                )
        waiting_tools = {tool for _, tool, _ in coder_entries}
        if "antigravity" in waiting_tools and not is_shift_running(root, clean_stale=False, tool="antigravity"):
            print("Antigravity's shift is off: the owner types /coder-start-shift")
        if "codex" in waiting_tools and not is_shift_running(root, clean_stale=False, tool="codex"):
            print("Codex's shift is off: the owner starts Codex's shift in Codex's panel")

    if not entries:
        print("PROGRESS: nothing unfinished.")
    else:
        print(f"PROGRESS: {len(entries)} unfinished step(s).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="workmode.py",
        description="Show or switch the project's work mode, see roles, or check unfinished progress.",
    )
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("show", help="Show the current work mode")
    p_set = sub.add_parser("set", help="Switch the project's work mode")
    p_set.add_argument("mode", help=MODE_OPTIONS)
    p_set.add_argument("--by", required=True, help='Who switched: "Claude Code", "Antigravity", or "Codex"')
    p_set.add_argument("--reason", default="", help="Optional one-line reason (at most 200 characters)")
    sub.add_parser("progress", help="List unfinished hand-off steps (read-only)")
    sub.add_parser("roles", help="Show the role map for the current mode (read-only)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if args.command == "show":
        return cmd_show(ROOT)
    if args.command == "set":
        return cmd_set(args.mode, args.by, args.reason, ROOT)
    if args.command == "progress":
        return cmd_progress(ROOT)
    if args.command == "roles":
        return cmd_roles(ROOT)
    parser.print_usage()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
