"""Read saved usage and activity times for the local kit health watcher."""

from __future__ import annotations

from datetime import datetime
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from threading import Lock
import time
from typing import NamedTuple

previous_bytecode_setting = sys.dont_write_bytecode
try:
    sys.dont_write_bytecode = True
    import limits
    import modelcheck
    from modelcheck import antigravity_transcript, record_folder
    from watch import HANDOFF, ROOT, _should_skip_dir
finally:
    sys.dont_write_bytecode = previous_bytecode_setting


PLANS = {"claude": "claude", "antigravity": "google", "codex": "codex"}
RECORD_ID_RE = re.compile(r"[a-fA-F0-9-]{8,64}")
USAGE_PATHS = {
    "claude": limits.LIMITS_CLAUDE_PATH,
    "antigravity": limits.LIMITS_GOOGLE_PATH,
    "codex": limits.LIMITS_CODEX_PATH,
}


class Stop(NamedTuple):
    reason: str
    until: str


class Activity(NamedTuple):
    latest: float | None
    fallback: str | None


def stopped(tool: str, now: float) -> Stop | None:
    """Require a known stopped state. An unreadable or unrecognized reading is inconclusive."""
    plan = PLANS[tool]
    name = limits.PLAN_LABELS[plan]
    local = datetime.fromtimestamp(now)
    try:
        info = limits.parse_subscriptions(limits.SUBSCRIPTIONS_PATH, local.date(), now=local)["plans"][plan]
        if info["status"] != "active":
            return Stop(f"{name} is paused or off", "back")
        path = USAGE_PATHS[tool]
        sample = limits._load_json_dict(path)
        if not sample:
            return None
        recent = limits._cache_is_fresh(sample, path, now)
        if recent and (sample.get("signed_in") is False or sample.get("auth_error")):
            return Stop(f"{name} is signed out", "back")
        if tool == "claude":
            reading = limits.read_claude_limits(now)
        elif tool == "antigravity":
            reading = limits._parse_google_cache_dict(sample, now)
        else:
            reading = limits._parse_codex_cache_dict(sample, now)
            plan_type = reading.get("plan_type")
            if recent and plan_type and plan_type.lower() not in limits.VALID_CODEX_PLANS:
                return Stop(f"{name} is off", "back")
        if reading["state"] != "ok":
            return None
        blocked = [
            window for window in reading["windows"].values()
            if window["used"] >= 100 and (recent or window["resets_at"] is not None)
        ]
        if not blocked:
            return None
        if any(window["resets_at"] is None for window in blocked):
            return Stop(f"{name} usage at 100%, reset time unavailable", "back")
        reset = max(window["resets_at"] for window in blocked)
        due = datetime.fromtimestamp(math.ceil(reset / 60) * 60)
        return Stop(f"{name} usage at 100%, back at {due:%d %b %H:%M}", due.strftime("%d %b %Y %H:%M"))
    except (OSError, ValueError, OverflowError):
        return None


def _mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime if path.is_file() else None
    except OSError:
        return None


def _newest(paths) -> float | None:
    return max((stamp for path in paths if (stamp := _mtime(path)) is not None), default=None)


_ANTIGRAVITY_SEARCH_SECONDS = 10 * 60
_antigravity_record_lock = Lock()
_antigravity_record_path: Path | None = None
_antigravity_last_search: float | None = None


def _antigravity_mtime(now: float) -> float | None:
    try:
        for line in (HANDOFF / "shift-on").read_text(encoding="utf-8").splitlines()[1:]:
            key, _, record_id = line.partition(" ")
            if key == "record-id" and RECORD_ID_RE.fullmatch(record_id):
                stamp = _mtime(antigravity_transcript(record_id))
                if stamp is not None:
                    return stamp
    except (OSError, ValueError, RuntimeError):
        pass

    global _antigravity_record_path, _antigravity_last_search
    with _antigravity_record_lock:
        searched_recently = (
            _antigravity_last_search is not None
            and 0 <= now - _antigravity_last_search < _ANTIGRAVITY_SEARCH_SECONDS
        )
        remembered_stamp: float | None = None
        if _antigravity_record_path is not None:
            remembered_stamp = _mtime(_antigravity_record_path)
            if remembered_stamp is not None:
                if now - remembered_stamp < _ANTIGRAVITY_SEARCH_SECONDS or searched_recently:
                    return remembered_stamp
            else:
                _antigravity_record_path = None
        elif searched_recently:
            return None

        _antigravity_last_search = now
        try:
            path, _ = modelcheck.find_matching_record("antigravity")
        except (OSError, ValueError, RuntimeError):
            path = None
        found_stamp = _mtime(path) if path is not None else None
        if path is not None and found_stamp is not None:
            if remembered_stamp is not None:
                if path != _antigravity_record_path:
                    _antigravity_record_path = path
                return max(remembered_stamp, found_stamp)
            _antigravity_record_path = path
            return found_stamp
        return remembered_stamp


def _now_step_time() -> float | None:
    path = HANDOFF / "now-step"
    file_mtime = _mtime(path)
    if file_mtime is None:
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError, RecursionError):
        return file_mtime
    if isinstance(raw, dict):
        stamp = raw.get("at")
        if isinstance(stamp, (int, float)) and not isinstance(stamp, bool) and math.isfinite(stamp):
            return float(stamp)
    return file_mtime


def _tool_mtime(tool: str, now: float | None = None) -> float | None:
    try:
        if tool == "claude":
            record_time = None
            try:
                configured = os.environ.get("CLAUDE_CONFIG_DIR")
                base = Path(configured) if configured else limits._find_real_userprofile() / ".claude"
                project_key = "".join(char if char.isalnum() else "-" for char in str(ROOT))
                record_time = _newest((base / "projects" / project_key).glob("*.jsonl"))
            except (OSError, ValueError, RuntimeError):
                record_time = None
            step_time = _now_step_time()
            return max((stamp for stamp in (record_time, step_time) if stamp is not None), default=None)
        if tool == "codex":
            return _newest(record_folder("codex").parent.glob("logs_*.sqlite*"))
        return _antigravity_mtime(time.time() if now is None else now)
    except (OSError, ValueError, RuntimeError):
        pass
    return None


def _project_paths():
    git = shutil.which("git")
    if git and (ROOT / ".git").exists():
        try:
            listed = subprocess.run(
                [git, "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                cwd=ROOT, capture_output=True, timeout=10, check=False,
            )
            if listed.returncode == 0:
                for name in listed.stdout.decode("utf-8", errors="replace").split("\0"):
                    path = Path(name)
                    if name and not path.anchor and ".." not in path.parts and not any(
                        _should_skip_dir(path.parts[:i], part) for i, part in enumerate(path.parts[:-1])
                    ):
                        yield ROOT / path
                return
        except (OSError, subprocess.TimeoutExpired):
            pass
    for directory, subdirs, files in os.walk(ROOT):
        parent = Path(directory)
        relative = parent.relative_to(ROOT).parts
        subdirs[:] = [name for name in subdirs if not _should_skip_dir(relative, name)]
        for name in files:
            path = parent / name
            if not path.is_symlink():
                yield path


_PROJECT_PROCESS_SCRIPT = r"""
$prefix = $env:KIT_PROJECT_VENV
$processes = @(Get-CimInstance Win32_Process -Property ProcessId,ParentProcessId,Name,ExecutablePath,CommandLine -ErrorAction Stop)
$byId = @{}
foreach ($process in $processes) {
    $byId[[int]$process.ProcessId] = $process
}
foreach ($process in $processes) {
    if (-not $process.ExecutablePath -or
        -not $process.ExecutablePath.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase) -or
        -not $process.CommandLine -or
        $process.CommandLine -match '(?:^|[\\/\s"])(?:watch|health|progress)\.py(?:["\s]|$)') {
        continue
    }
    $parentId = $process.ParentProcessId
    for ($depth = 1; $depth -le 8; $depth++) {
        $parent = $byId[[int]$parentId]
        if (-not $parent -or -not $parent.Name) {
            break
        }
        if ($parent.Name -match $env:KIT_HEALTH_PARENT_PATTERN) {
            'running'
            return
        }
        $parentId = $parent.ParentProcessId
    }
}
"""
_PROCESS_OWNER_PATTERNS = {"codex": "^codex", "antigravity": r"^agy\.exe$|antigravity|language_server"}
_process_readings: dict[str, tuple[float, bool]] = {}
_process_lock = Lock()


def _project_program_running(tool: str) -> bool:
    """Check for a project virtual-environment program launched by the given tool."""
    owner_pattern = _PROCESS_OWNER_PATTERNS.get(tool)
    if os.name != "nt" or owner_pattern is None or not (ROOT / ".venv").is_dir():
        return False

    with _process_lock:
        now = time.monotonic()
        checked, running = _process_readings.get(tool, (float("-inf"), False))
        if now - checked < 10:
            return running
        running = False
        try:
            env = dict(
                os.environ, KIT_PROJECT_VENV=str((ROOT / ".venv").resolve()) + os.sep,
                KIT_HEALTH_PARENT_PATTERN=owner_pattern,
            )
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _PROJECT_PROCESS_SCRIPT],
                env=env, capture_output=True, timeout=5, check=False, creationflags=subprocess.CREATE_NO_WINDOW,
            )
            running = result.returncode == 0 and result.stdout.strip() == b"running"
        except (OSError, subprocess.TimeoutExpired):
            pass
        _process_readings[tool] = (time.monotonic(), running)
        return running


def activity(tool: str, now: float, since: float, quiet_seconds: float) -> Activity:
    primary = _tool_mtime(tool, now)
    secondary = _newest(_project_paths())
    latest = max((stamp for stamp in (primary, secondary) if stamp is not None), default=None)
    if tool != "claude" and now - max(since, latest or 0) >= quiet_seconds and _project_program_running(tool):
        return Activity(now, None)
    if primary is not None:
        return Activity(latest, None)
    if secondary is not None:
        return Activity(latest, "its work record was unavailable, so project file times were checked")
    return Activity(None, "neither its work record nor project file times were available")
