"""Self-test for the Claude Code + Antigravity kit and installed projects.

Modes:
    --quick      Fast read-only health check inside an installed project (under a second).
    --coder      Antigravity's deeper self-check inside an installed project (live watcher run).
    --scenarios  Run the 39 automated kit scenarios (only from inside antigravity-kit/).

Exit codes:
    0 = PASS (or PASS with warnings)
    1 = FAIL (or wrong location)
    2 = wrong usage
"""

from __future__ import annotations

import argparse
import contextlib
import fnmatch
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import time
from typing import Any

# ---- Setting: the one place to change how old Antigravity's last self-check may be ----
SELFCHECK_MAX_DAYS = 7  # warn in --quick if .handoff/SELFCHECK-report.md is older than this
# ---------------------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
IS_IN_KIT = (SCRIPT_DIR / "kit.json").is_file() and (SCRIPT_DIR / "install.py").is_file()
RECORD_REL = Path(".antigravity-kit") / "installed.json"
LOCAL_RECORD_REL = Path(".antigravity-kit") / "local.json"
PRIVATE_WORDS_REL = Path(".antigravity-kit") / "private-words.txt"
WORK_MODE_REL = Path(".antigravity-kit") / "work-mode.json"
GUIDELINE_COPY_REL = Path(".antigravity-kit") / "guideline" / "CLAUDE-Ansell.md"
UI_STYLES_COPY_REL = Path(".antigravity-kit") / "guideline" / "ui-styles"
UI_STYLES_TOP_FILES: tuple[str, ...] = ("README.md", "CONTRACT-TEMPLATE.md", "styles.json", "palettes.json")
WORK_MODE_NAMES: dict[int, str] = {
    1: "Claude Code + Antigravity",
    2: "Claude Code only",
    3: "Antigravity only",
}
UTF8_BOM = b"\xef\xbb\xbf"
GITHUB_REMOTE_RE = re.compile(
    r"^(?:(?:https?|ssh)://(?:[^/@\s]+@)?github\.com(?::\d+)?/|git@github\.com:)([^/\s:]+)/",
    re.IGNORECASE,
)
WEB_ONLY_FILES = frozenset({"scripts/webcheck.py"})
DEFAULT_VERCEL_HINT_NAMES: tuple[str, ...] = (
    "docs/",
    "tests/",
    "test/",
    "scripts/",
    "archive/",
    "data/",
    "output/",
    "*.py",
    "requirements*.txt",
)
PYTHON_VERCEL_FRAMEWORKS: frozenset[str] = frozenset({
    "flask",
    "fastapi",
    "django",
    "python",
    "sanic",
    "starlette",
    "litestar",
    "quart",
    "falcon",
    "tornado",
    "bottle",
})
PYTHON_VERCEL_RUNTIME_FILES: frozenset[str] = frozenset({
    "requirements.txt",
    "pyproject.toml",
    ".python-version",
    "app.py",
    "server.py",
    "main.py",
    "index.py",
    "wsgi.py",
})
PYTHON_VERCEL_RUNTIME_DIRS: frozenset[str] = frozenset({"api"})

MD_BEGIN_RE = re.compile(r"^<!-- antigravity-kit:begin(?:\s+\(kit [^)]+\))?\s*-->$")
MD_END_RE = re.compile(r"^<!-- antigravity-kit:end\s*-->$")
HASH_BEGIN_RE = re.compile(r"^# antigravity-kit:begin(?:\s+\(kit [^)]+\))?$")
HASH_END_RE = re.compile(r"^# antigravity-kit:end$")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_version(version_str: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", version_str)
    return tuple(int(p) for p in parts) if parts else (0,)


def read_wait_minutes(watch_path: Path) -> float:
    try:
        text = watch_path.read_text(encoding="utf-8")
    except OSError:
        return 120.0
    match = re.search(r"^\s*WAIT_MINUTES\s*=\s*([0-9]+(?:\.[0-9]+)?)", text, re.MULTILINE)
    return float(match.group(1)) if match else 120.0


def find_extensions_dir() -> Path:
    override = os.environ.get("ANTIGRAVITY_EXT_DIR", "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.environ.get("USERPROFILE"):
        return Path(os.environ["USERPROFILE"]) / ".vscode" / "extensions"
    return Path.home() / ".vscode" / "extensions"


def detect_extension_version(extension_id: str) -> str | None:
    ext_dir = find_extensions_dir()
    if not ext_dir.is_dir():
        return None

    ext_json = ext_dir / "extensions.json"
    target_id = extension_id.lower()
    if ext_json.is_file():
        try:
            data = json.loads(ext_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = None
        if isinstance(data, list):
            versions: list[str] = []
            for entry in data:
                if not isinstance(entry, dict):
                    continue
                ident = entry.get("identifier")
                entry_id = ident.get("id") if isinstance(ident, dict) else entry.get("id")
                if isinstance(entry_id, str) and entry_id.lower() == target_id:
                    ver = entry.get("version")
                    if isinstance(ver, str) and ver.strip():
                        versions.append(ver.strip())
            return max(versions, key=parse_version) if versions else None
        if isinstance(data, dict):
            for key, val in data.items():
                if key.lower() == target_id:
                    if isinstance(val, str) and val.strip():
                        return val.strip()
                    if isinstance(val, dict) and isinstance(val.get("version"), str):
                        return val["version"].strip()
            return None

    prefix = f"{target_id}-"
    found: list[str] = []
    for child in ext_dir.iterdir():
        if child.is_dir() and child.name.lower().startswith(prefix):
            ver = child.name[len(prefix):].strip()
            if ver:
                found.append(ver)
    return max(found, key=parse_version) if found else None


def check_markers_in_file(path: Path) -> str | None:
    if not path.is_file():
        return "file is missing"
    raw = path.read_bytes()
    if raw.startswith(UTF8_BOM):
        raw = raw[len(UTF8_BOM):]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return "not valid UTF-8 text"

    if path.name in (".gitignore", ".vercelignore"):
        begin_re, end_re = HASH_BEGIN_RE, HASH_END_RE
    else:
        begin_re, end_re = MD_BEGIN_RE, MD_END_RE

    lines = text.splitlines()
    begins = [i for i, line in enumerate(lines) if begin_re.match(line)]
    ends = [i for i, line in enumerate(lines) if end_re.match(line)]
    if len(begins) != 1 or len(ends) != 1 or ends[0] < begins[0]:
        return f"expected 1 begin and 1 end marker (found {len(begins)} begin, {len(ends)} end)"
    return None


def venv_python_path(project_dir: Path) -> Path:
    if os.name == "nt":
        return project_dir / ".venv" / "Scripts" / "python.exe"
    return project_dir / ".venv" / "bin" / "python"


def _clear_readonly_and_retry(func: Any, path: str, _exc: Any) -> None:
    """Clear read-only attribute (common in .git objects on Windows) and retry removal."""
    try:
        os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
    except OSError:
        pass
    func(path)


def safe_rmtree(
    target: Path,
    expected_name: str,
    *,
    retry_seconds: float = 10.0,
    warn_if_locked: bool = True,
) -> bool:
    """Only remove the exact temporary folder created by this script; retry brief locks cleanly."""
    if target.name != expected_name or expected_name not in ("selftest-tmp", ".scenario-tmp"):
        raise RuntimeError(f"Refused to remove unexpected folder: {target}")
    deadline = time.monotonic() + retry_seconds
    while target.exists():
        try:
            if sys.version_info >= (3, 12):
                shutil.rmtree(target, onexc=_clear_readonly_and_retry)
            else:
                shutil.rmtree(target, onerror=_clear_readonly_and_retry)
            return True
        except OSError:
            if time.monotonic() >= deadline:
                if warn_if_locked:
                    print(
                        f"WARN: could not remove {target} yet (another program is using it); "
                        "it is removed at the next run"
                    )
                return False
            time.sleep(0.25)
    return True


def clean_tmp_before_run(
    target: Path,
    expected_name: str,
    rep: CheckReporter,
    *,
    retry_seconds: float = 10.0,
) -> bool:
    """Remove a leftover temp folder before starting a run, or record one plain FAIL and refuse."""
    if safe_rmtree(target, expected_name, retry_seconds=retry_seconds, warn_if_locked=False):
        return True
    rep.fail(
        f"an old test folder is still in use by another program: {target}. "
        "Fix: wait a minute, or close the program that has it open (often VS Code's Git), then run again."
    )
    return False


class CheckReporter:
    """Collects PASS / WARN / FAIL lines and prints the final RESULT summary."""

    def __init__(self) -> None:
        self.warns = 0
        self.fails = 0

    def ok(self, message: str) -> None:
        print(f"PASS: {message}")

    def warn(self, message: str) -> None:
        self.warns += 1
        print(f"WARN: {message}")

    def fail(self, message: str) -> None:
        self.fails += 1
        print(f"FAIL: {message}")

    def finish(self) -> int:
        if self.fails > 0:
            print(f"RESULT: FAIL ({self.fails} problem(s))")
            return 1
        if self.warns > 0:
            print(f"RESULT: PASS with {self.warns} warning(s)")
            return 0
        print("RESULT: PASS")
        return 0


def read_kit_path(project_dir: Path, record: dict[str, Any]) -> str | None:
    """Read the kit folder path from .antigravity-kit/local.json, falling back to older installed.json."""
    local_path = project_dir / LOCAL_RECORD_REL
    if local_path.is_file():
        try:
            local_data = json.loads(local_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            local_data = None
        if isinstance(local_data, dict):
            path_str = local_data.get("kit_path")
            if isinstance(path_str, str) and path_str.strip():
                return path_str.strip()
    fallback = record.get("kit_path")
    if isinstance(fallback, str) and fallback.strip():
        return fallback.strip()
    return None


def read_kit_meta_from_record(project_dir: Path, record: dict[str, Any]) -> dict[str, Any] | None:
    kit_path_str = read_kit_path(project_dir, record)
    if not kit_path_str:
        return None
    kit_json = Path(kit_path_str) / "kit.json"
    if not kit_json.is_file():
        return None
    try:
        return json.loads(kit_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def run_shared_checks(
    project_dir: Path,
    rep: CheckReporter,
    *,
    ignore_selfcheck_taken: bool = False,
) -> dict[str, Any] | None:
    """Checks 1 to 6 shared by --quick and --coder."""
    record_path = project_dir / RECORD_REL
    if not record_path.is_file():
        rep.fail(
            "Installation record is missing (.antigravity-kit/installed.json). "
            "Likely cause: the kit is not installed here. Fix: run install.py on this project."
        )
        return None
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        rep.fail(
            f"Installation record cannot be read ({exc}). "
            "Likely cause: .antigravity-kit/installed.json was damaged. Fix: run install.py on this project."
        )
        return None
    if not isinstance(record, dict) or not isinstance(record.get("files"), dict):
        rep.fail(
            "Installation record is incomplete. "
            "Likely cause: .antigravity-kit/installed.json was edited or damaged. Fix: run install.py."
        )
        return None
    rep.ok(
        f"Installation record loaded (kit {record.get('kit_version', '?')}, "
        f"installed {record.get('installed_on', '?')})."
    )

    # Check 2: kit files exist and match SHA-256
    missing: list[str] = []
    changed: list[str] = []
    for rel, expected_hash in sorted(record["files"].items()):
        target = project_dir / rel
        if not target.is_file():
            missing.append(rel)
        elif sha256_file(target) != expected_hash:
            changed.append(rel)
    if missing or changed:
        parts: list[str] = []
        if missing:
            parts.append("missing: " + ", ".join(missing))
        if changed:
            parts.append("changed: " + ", ".join(changed))
        rep.fail(
            f"Kit files do not match the record ({'; '.join(parts)}). "
            "Likely cause: a kit file was deleted or edited by hand. Fix: re-run install.py to restore it."
        )
    else:
        rep.ok(f"All {len(record['files'])} kit files match their recorded checksums.")

    # Check 3: marked sections intact
    sections = record.get("sections", [])
    bad_sections: list[str] = []
    for rel in sections:
        err = check_markers_in_file(project_dir / rel)
        if err:
            bad_sections.append(f"{rel} ({err})")
    if bad_sections:
        rep.fail(
            "Marked sections are broken: " + "; ".join(bad_sections) + ". "
            "Likely cause: a marker line was removed or duplicated. Fix: repair the markers or re-run install.py."
        )
    else:
        rep.ok(f"All {len(sections)} marked section(s) have one begin and one end marker.")

    # Check 4: .venv Python exists
    if record.get("venv_skipped"):
        rep.ok("Project .venv check skipped (installed with --skip-venv).")
    else:
        py = venv_python_path(project_dir)
        if py.is_file():
            rep.ok(f"Project Python found ({py.relative_to(project_dir).as_posix()}).")
        else:
            rep.fail(
                f"Project Python is missing ({py.relative_to(project_dir).as_posix()}). "
                "Likely cause: .venv was deleted or broken. Fix: re-run install.py to recreate .venv."
            )

    # Check 5: leftovers in .handoff/ (WARN only)
    handoff = project_dir / ".handoff"
    wait_minutes = read_wait_minutes(project_dir / "scripts" / "watch.py")
    leftover_msgs: list[str] = []
    stop_file = handoff / "stop-shift"
    if stop_file.is_file():
        age_min = (time.time() - stop_file.stat().st_mtime) / 60
        if age_min >= wait_minutes:
            leftover_msgs.append(
                f"Old stop-shift signal in .handoff/stop-shift ({int(age_min)} minutes old)."
            )
        else:
            leftover_msgs.append("Fresh stop-shift signal waiting in .handoff/stop-shift.")
    ready_dir = handoff / "ready"
    if ready_dir.is_dir():
        for ready_file in sorted(ready_dir.glob("*.ready")):
            leftover_msgs.append(f"Job {ready_file.stem} is waiting (.handoff/ready/{ready_file.name}).")
        for taken_file in sorted(ready_dir.glob("*.taken")):
            if ignore_selfcheck_taken and taken_file.stem == "SELFCHECK":
                continue
            if not (handoff / f"{taken_file.stem}-report.md").is_file():
                leftover_msgs.append(
                    f"Job {taken_file.stem} was started but has no report yet."
                )
    if leftover_msgs:
        for msg in leftover_msgs:
            rep.warn(msg)
    else:
        rep.ok("No leftovers in .handoff/.")

    # Check 6: newer kit available
    kit_meta = read_kit_meta_from_record(project_dir, record)
    if kit_meta and isinstance(kit_meta.get("kit_version"), str):
        avail = kit_meta["kit_version"]
        current = str(record.get("kit_version", "0"))
        if parse_version(avail) > parse_version(current):
            rep.warn(f"A newer kit ({avail}) is available (this project has {current}).")
        else:
            rep.ok(f"Kit version {current} matches the kit source.")
    else:
        rep.ok("Kit upgrade check skipped (kit source not found at recorded path).")

    return record


def run_extension_check(
    project_dir: Path,
    record: dict[str, Any],
    rep: CheckReporter,
    *,
    strict: bool,
) -> None:
    kit_meta = read_kit_meta_from_record(project_dir, record) or {}
    ext_id = str(record.get("extension_id") or kit_meta.get("extension_id") or "google.google-antigravity")
    tested = str(record.get("tested_with_extension") or kit_meta.get("tested_with_extension") or "")
    changelog = str(kit_meta.get("extension_changelog") or record.get("extension_changelog") or "")

    active = detect_extension_version(ext_id)
    if active is None:
        install_steps = (
            'open VS Code -> Extensions -> search "Antigravity" -> Install -> sign in.'
        )
        if strict:
            rep.fail(
                f"Antigravity extension ({ext_id}) was not found. "
                f"Likely cause: the extension is not installed in VS Code. Fix: {install_steps}"
            )
        else:
            rep.warn(f"Antigravity extension ({ext_id}) was not found. To install it: {install_steps}")
        return

    if active == tested:
        rep.ok(f"Antigravity extension {active} matches tested version {tested}.")
        return

    notes_part = f" Change notes: {changelog}." if changelog else ""
    if strict:
        rep.warn(
            f"Antigravity extension version changed (tested with {tested}, you have {active})."
            f"{notes_part} Do the deeper check"
        )
    else:
        rep.warn(
            f"Antigravity extension version changed (tested with {tested}, you have {active})."
            f"{notes_part} Antigravity's next self-check does the deeper check."
        )


def run_selfcheck_age(project_dir: Path, rep: CheckReporter) -> None:
    report = project_dir / ".handoff" / "SELFCHECK-report.md"
    if not report.is_file():
        rep.warn("Antigravity hasn't run a self-check yet.")
        return
    age_days = (time.time() - report.stat().st_mtime) / 86400
    if age_days > SELFCHECK_MAX_DAYS:
        days_int = int(age_days)
        rep.warn(
            f"Antigravity's last self-check was {days_int} days ago "
            f"(older than {SELFCHECK_MAX_DAYS} days)."
        )
    else:
        rep.ok(f"Antigravity's last self-check is recent ({int(age_days)} day(s) ago).")


def run_live_watcher_check(project_dir: Path, rep: CheckReporter) -> None:
    """Exercise scripts/watch.py (status, job, report, manual-route baton, stop) inside selftest-tmp/."""
    src_watch = project_dir / "scripts" / "watch.py"
    if not src_watch.is_file():
        rep.fail(
            "Watcher script is missing (scripts/watch.py). "
            "Likely cause: the file was deleted. Fix: re-run install.py."
        )
        return

    tmp_dir = project_dir / ".antigravity-kit" / "selftest-tmp"
    if not clean_tmp_before_run(tmp_dir, "selftest-tmp", rep):
        return

    def run_watch(tmp_watch: Path, *watch_args: str, timeout: int = 15) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(tmp_watch), *watch_args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    def fail_watcher(detail: str) -> None:
        rep.fail(
            f"Live watcher check failed ({detail}). "
            "Likely cause: scripts/watch.py is broken. Fix: re-run install.py to restore scripts/watch.py."
        )

    try:
        tmp_scripts = tmp_dir / "scripts"
        tmp_handoff = tmp_dir / ".handoff"
        tmp_ready = tmp_handoff / "ready"
        tmp_scripts.mkdir(parents=True, exist_ok=True)
        tmp_ready.mkdir(parents=True, exist_ok=True)

        tmp_watch = tmp_scripts / "watch.py"
        shutil.copy2(src_watch, tmp_watch)
        shift_file = tmp_handoff / "shift-on"
        stop_file = tmp_handoff / "stop-shift"
        shift_id_file = tmp_handoff / "shift-id"
        shift_line_re = re.compile(
            r"^SHIFT NUMBER: ([A-Za-z0-9]{1,10}) \(start every later wait in this shift with --shift \1\)$"
        )

        # 1. Status before shift starts -> SHIFT OFF (exit 1)
        p_off = run_watch(tmp_watch, "status")
        if p_off.returncode != 1 or p_off.stdout.strip() != "SHIFT OFF":
            fail_watcher(f"initial status: exit {p_off.returncode}, out={p_off.stdout.strip()!r}")
            return

        # 2. Stop with no shift -> NO SHIFT RUNNING (exit 0) and no stop-shift file left behind
        p_nostop = run_watch(tmp_watch, "stop")
        if p_nostop.returncode != 0 or "NO SHIFT RUNNING" not in p_nostop.stdout or stop_file.exists():
            fail_watcher(
                f"stop with no shift: exit {p_nostop.returncode}, "
                f"out={p_nostop.stdout.strip()!r}, stop_file={stop_file.exists()}"
            )
            return

        # 3. Outdated waiting signal -> SHIFT OFF (exit 1) and file deleted
        shift_file.write_text("waiting 2020-01-01 00:00:00\n", encoding="utf-8")
        old_time = time.time() - 120
        os.utime(shift_file, (old_time, old_time))
        p_stale = run_watch(tmp_watch, "status")
        if p_stale.returncode != 1 or p_stale.stdout.strip() != "SHIFT OFF" or shift_file.exists():
            fail_watcher(
                f"outdated waiting status: exit {p_stale.returncode}, "
                f"out={p_stale.stdout.strip()!r}, shift_file={shift_file.exists()}"
            )
            return

        # 4. Job watcher: waiting -> status SHIFT ON: waiting -> drop baton -> JOB READY -> working
        job_proc = subprocess.Popen(
            [sys.executable, str(tmp_watch), "job", "--new-shift", "--minutes", "0.5", "--poll", "0.2"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        shift_num = ""
        try:
            wait_deadline = time.monotonic() + 5.0
            while not shift_file.is_file() and job_proc.poll() is None and time.monotonic() < wait_deadline:
                time.sleep(0.1)

            if job_proc.poll() is not None or not shift_file.is_file():
                out_early, _ = job_proc.communicate(timeout=5)
                fail_watcher(
                    f"waiting watcher exited early (exit {job_proc.returncode}, out={out_early.strip()!r})"
                )
                return

            p_waiting = run_watch(tmp_watch, "status")
            if p_waiting.returncode != 0 or p_waiting.stdout.strip() != "SHIFT ON: waiting for a job":
                fail_watcher(
                    f"waiting status: exit {p_waiting.returncode}, out={p_waiting.stdout.strip()!r}"
                )
                return

            (tmp_ready / "TEST.ready").write_text("", encoding="utf-8")
            job_out, _ = job_proc.communicate(timeout=15)
            taken = tmp_ready / "TEST.taken"
            first_line = job_out.splitlines()[0].strip() if job_out.splitlines() else ""
            shift_match = shift_line_re.match(first_line)
            if (
                job_proc.returncode != 0
                or not shift_match
                or "JOB READY: TEST" not in job_out
                or not taken.is_file()
                or not shift_id_file.is_file()
            ):
                fail_watcher(
                    f"job baton: exit {job_proc.returncode}, out={job_out.strip()!r}, "
                    f"taken={taken.is_file()}, shift_id={shift_id_file.is_file()}"
                )
                return
            shift_num = shift_match.group(1)
        finally:
            if job_proc.poll() is None:
                job_proc.terminate()
                try:
                    job_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    job_proc.kill()
                    job_proc.wait(timeout=5)

        p_working = run_watch(tmp_watch, "status")
        if p_working.returncode != 0 or p_working.stdout.strip() != "SHIFT ON: working on job TEST":
            fail_watcher(f"working status: exit {p_working.returncode}, out={p_working.stdout.strip()!r}")
            return

        # 5. Stop while shift is on -> STOP SENT -> next job watcher exits 3 (SHIFT ENDED) -> SHIFT OFF
        p_stop = run_watch(tmp_watch, "stop")
        if p_stop.returncode != 0 or "STOP SENT" not in p_stop.stdout or not stop_file.is_file():
            fail_watcher(
                f"stop with shift on: exit {p_stop.returncode}, out={p_stop.stdout.strip()!r}"
            )
            return

        p_after_stop = run_watch(tmp_watch, "job", "--shift", shift_num, "--minutes", "0.5", "--poll", "0.2")
        if p_after_stop.returncode != 3 or "SHIFT ENDED" not in p_after_stop.stdout:
            fail_watcher(
                f"job after stop: exit {p_after_stop.returncode}, out={p_after_stop.stdout.strip()!r}"
            )
            return

        p_ended = run_watch(tmp_watch, "status")
        if (
            p_ended.returncode != 1
            or p_ended.stdout.strip() != "SHIFT OFF"
            or shift_file.exists()
            or shift_id_file.exists()
        ):
            fail_watcher(
                f"status after SHIFT ENDED: exit {p_ended.returncode}, "
                f"out={p_ended.stdout.strip()!r}, shift_file={shift_file.exists()}, "
                f"shift_id={shift_id_file.exists()}"
            )
            return

        # 6. Stop during a job with no watcher restarted -> job --new-shift clears old stop and keeps waiting
        (tmp_ready / "B1.ready").write_text("", encoding="utf-8")
        p_b1 = run_watch(tmp_watch, "job", "--new-shift", "--minutes", "0.5", "--poll", "0.2")
        if p_b1.returncode != 0 or "JOB READY: B1" not in p_b1.stdout:
            fail_watcher(f"B1 job setup: exit {p_b1.returncode}, out={p_b1.stdout.strip()!r}")
            return
        p_stop_b1 = run_watch(tmp_watch, "stop")
        if p_stop_b1.returncode != 0 or not stop_file.is_file():
            fail_watcher(f"stop during B1: exit {p_stop_b1.returncode}, out={p_stop_b1.stdout.strip()!r}")
            return

        new_proc = subprocess.Popen(
            [sys.executable, str(tmp_watch), "job", "--new-shift", "--minutes", "0.5", "--poll", "0.2"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            wait_deadline = time.monotonic() + 5.0
            while (
                (stop_file.exists() or not shift_file.is_file())
                and new_proc.poll() is None
                and time.monotonic() < wait_deadline
            ):
                time.sleep(0.1)

            if new_proc.poll() is not None:
                out_early, _ = new_proc.communicate(timeout=5)
                fail_watcher(
                    f"job --new-shift exited instead of waiting (exit {new_proc.returncode}, out={out_early.strip()!r})"
                )
                return

            p_new_status = run_watch(tmp_watch, "status")
            if p_new_status.returncode != 0 or p_new_status.stdout.strip() != "SHIFT ON: waiting for a job":
                fail_watcher(
                    f"status during --new-shift: exit {p_new_status.returncode}, out={p_new_status.stdout.strip()!r}"
                )
                return

            (tmp_ready / "B2.ready").write_text("", encoding="utf-8")
            new_out, _ = new_proc.communicate(timeout=15)
            new_first = new_out.splitlines()[0].strip() if new_out.splitlines() else ""
            if (
                new_proc.returncode != 0
                or not shift_line_re.match(new_first)
                or "Removed a stop signal from an earlier shift." not in new_out
                or "JOB READY: B2" not in new_out
            ):
                fail_watcher(
                    f"job --new-shift output: exit {new_proc.returncode}, out={new_out.strip()!r}"
                )
                return
        finally:
            if new_proc.poll() is None:
                new_proc.terminate()
                try:
                    new_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    new_proc.kill()
                    new_proc.wait(timeout=5)

        # 7. `end` while working (and with a stop file present) -> exit 3, SHIFT OFF, all signal files gone
        run_watch(tmp_watch, "stop")
        p_end = run_watch(tmp_watch, "end")
        if p_end.returncode != 3 or p_end.stdout.strip() != "SHIFT ENDED: the shift ended here.":
            fail_watcher(f"end command: exit {p_end.returncode}, out={p_end.stdout.strip()!r}")
            return
        p_after_end = run_watch(tmp_watch, "status")
        if (
            p_after_end.returncode != 1
            or p_after_end.stdout.strip() != "SHIFT OFF"
            or shift_file.exists()
            or stop_file.exists()
            or shift_id_file.exists()
        ):
            fail_watcher(
                f"status after end: exit {p_after_end.returncode}, out={p_after_end.stdout.strip()!r}, "
                f"shift_file={shift_file.exists()}, stop_file={stop_file.exists()}, "
                f"shift_id={shift_id_file.exists()}"
            )
            return

        # 8. Write-protected shift-on -> job watcher keeps running without crashing and still hands out a job
        shift_file.write_text("waiting 2020-01-01 00:00:00\n", encoding="utf-8")
        os.chmod(shift_file, stat.S_IREAD)
        ro_proc = subprocess.Popen(
            [sys.executable, str(tmp_watch), "job", "--new-shift", "--minutes", "0.5", "--poll", "0.2"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            time.sleep(0.6)
            if ro_proc.poll() is not None:
                out_ro, err_ro = ro_proc.communicate(timeout=5)
                fail_watcher(
                    f"watcher stopped on read-only shift-on (exit {ro_proc.returncode}, "
                    f"out={out_ro.strip()!r}, err={err_ro.strip()!r})"
                )
                return

            (tmp_ready / "ROJOB.ready").write_text("", encoding="utf-8")
            ro_out, ro_err = ro_proc.communicate(timeout=15)
            if (
                ro_proc.returncode != 0
                or "JOB READY: ROJOB" not in ro_out
                or "Traceback" in (ro_out + ro_err)
                or not (tmp_ready / "ROJOB.taken").is_file()
            ):
                fail_watcher(
                    f"read-only shift-on job handoff: exit {ro_proc.returncode}, "
                    f"out={ro_out.strip()!r}, err={ro_err.strip()!r}"
                )
                return
        finally:
            if ro_proc.poll() is None:
                ro_proc.terminate()
                try:
                    ro_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    ro_proc.kill()
                    ro_proc.wait(timeout=5)
            if shift_file.exists():
                os.chmod(shift_file, stat.S_IREAD | stat.S_IWRITE)

        # 9. Report watcher: manual route marks <job>.ready as <job>.taken without touching other .ready files
        manual_ready = tmp_ready / "MANUAL.ready"
        other_ready = tmp_ready / "OTHER.ready"
        manual_ready.write_text("", encoding="utf-8")
        other_ready.write_text("", encoding="utf-8")
        (tmp_handoff / "MANUAL-report.md").write_text("Live watcher self-check report.\n", encoding="utf-8")
        p_report = run_watch(tmp_watch, "report", "MANUAL", "--minutes", "0.5", "--poll", "0.2")
        manual_taken = tmp_ready / "MANUAL.taken"
        expected_taken_line = "Job file MANUAL.ready marked as taken (manual route)."
        if (
            p_report.returncode != 0
            or "REPORT READY: MANUAL" not in p_report.stdout
            or expected_taken_line not in p_report.stdout
            or not manual_taken.is_file()
            or manual_ready.exists()
            or not other_ready.is_file()
        ):
            fail_watcher(
                f"report/manual-route: exit {p_report.returncode}, out={p_report.stdout.strip()!r}, "
                f"taken={manual_taken.is_file()}, ready_left={manual_ready.exists()}, other_ok={other_ready.is_file()}"
            )
            return

        rep.ok(
            "Live watcher check passed (status, --new-shift, end, locked signal, job baton, report/manual-route, and stop)."
        )
    except subprocess.TimeoutExpired:
        rep.fail(
            "Live watcher check timed out. "
            "Likely cause: scripts/watch.py hung instead of detecting the test files. Fix: check scripts/watch.py."
        )
    finally:
        safe_rmtree(tmp_dir, "selftest-tmp")


def _is_python_vercel_project(project_dir: Path) -> bool:
    """Return True if vercel.json names a Python framework/runtime or the project has api/*.py."""
    vercel_json = project_dir / "vercel.json"
    if vercel_json.is_file():
        try:
            raw = vercel_json.read_bytes()
            if raw.startswith(UTF8_BOM):
                raw = raw[len(UTF8_BOM):]
            data = json.loads(raw.decode("utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            data = None
        if isinstance(data, dict):
            fw = data.get("framework")
            if isinstance(fw, str) and fw.strip().lower() in PYTHON_VERCEL_FRAMEWORKS:
                return True
            builds = data.get("builds")
            if isinstance(builds, list):
                for item in builds:
                    if isinstance(item, dict):
                        use = item.get("use")
                        if isinstance(use, str) and "python" in use.lower():
                            return True
            functions = data.get("functions")
            if isinstance(functions, dict):
                for key, cfg in functions.items():
                    if isinstance(key, str) and key.lower().endswith(".py"):
                        return True
                    if isinstance(cfg, dict):
                        runtime = cfg.get("runtime")
                        if isinstance(runtime, str) and "python" in runtime.lower():
                            return True

    api_dir = project_dir / "api"
    if api_dir.is_dir():
        try:
            for item in api_dir.rglob("*.py"):
                if item.is_file():
                    return True
        except OSError:
            pass
    return False


def _is_python_vercel_runtime_item(name: str, is_dir: bool) -> bool:
    low = name.lower()
    if is_dir:
        return low in PYTHON_VERCEL_RUNTIME_DIRS
    return low in PYTHON_VERCEL_RUNTIME_FILES


def _read_ignore_patterns(project_dir: Path) -> list[str]:
    patterns: list[str] = []
    for filename in (".gitignore", ".vercelignore"):
        path = project_dir / filename
        if not path.is_file():
            continue
        try:
            raw = path.read_bytes()
            if raw.startswith(UTF8_BOM):
                raw = raw[len(UTF8_BOM):]
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for line in text.splitlines():
            cleaned = line.strip()
            if not cleaned or cleaned.startswith("#"):
                continue
            patterns.append(cleaned)
    return patterns


def _is_ignored_top_level(name: str, is_dir: bool, patterns: list[str]) -> bool:
    ignored = False
    for raw_pat in patterns:
        is_neg = raw_pat.startswith("!")
        pat = (raw_pat[1:] if is_neg else raw_pat).strip().replace("\\", "/")
        while pat.startswith("./"):
            pat = pat[2:]
        pat = pat.lstrip("/")
        if not pat:
            continue

        matched = False
        if is_dir:
            if pat.endswith("/"):
                dir_pat = pat.rstrip("/")
                if "/" not in dir_pat and (dir_pat == name or fnmatch.fnmatch(name, dir_pat)):
                    matched = True
            elif pat.endswith("/**"):
                dir_pat = pat[:-3]
                if "/" not in dir_pat and (dir_pat == name or fnmatch.fnmatch(name, dir_pat)):
                    matched = True
            elif pat.endswith("/*"):
                dir_pat = pat[:-2]
                if "/" not in dir_pat and (dir_pat == name or fnmatch.fnmatch(name, dir_pat)):
                    matched = True
            elif "/" not in pat:
                if pat == name or fnmatch.fnmatch(name, pat):
                    matched = True
        else:
            if not pat.endswith("/") and "/" not in pat:
                if pat == name or fnmatch.fnmatch(name, pat):
                    matched = True

        if matched:
            ignored = not is_neg
    return ignored


def _dir_has_non_kit_content(folder: Path, folder_name: str, kit_owned_files: set[str]) -> bool:
    try:
        children = list(folder.iterdir())
    except OSError:
        return False
    for child in children:
        if child.name == "__pycache__":
            continue
        if folder_name == "docs" and child.name == "milestones":
            continue
        if child.is_dir():
            return True
        if f"{folder_name}/{child.name}" not in kit_owned_files:
            return True
    return False


def run_vercel_exposure_check(project_dir: Path, record: dict[str, Any], rep: CheckReporter) -> None:
    """Warn in --quick if a Vercel project has top-level project files/folders not in .vercelignore/.gitignore."""
    if not ((project_dir / "vercel.json").is_file() or (project_dir / ".vercel").is_dir()):
        return
    kit_meta = read_kit_meta_from_record(project_dir, record) or {}
    hint_names = kit_meta.get("vercel_hint_names")
    if not isinstance(hint_names, list):
        hint_names = list(DEFAULT_VERCEL_HINT_NAMES)

    python_site = _is_python_vercel_project(project_dir)
    ignore_patterns = _read_ignore_patterns(project_dir)
    kit_owned = set(record.get("files", {}).keys()) | {"docs/ROLES.md"}
    exposed: list[str] = []
    try:
        entries = sorted(project_dir.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return

    for entry in entries:
        name = entry.name
        is_dir = entry.is_dir()
        matched_label: str | None = None
        for hint in hint_names:
            if hint.endswith("/"):
                if is_dir and fnmatch.fnmatch(name, hint.rstrip("/")):
                    matched_label = f"{name}/"
                    break
            else:
                if not is_dir and fnmatch.fnmatch(name, hint):
                    matched_label = name
                    break
        if matched_label is None:
            continue
        if python_site and _is_python_vercel_runtime_item(name, is_dir):
            continue
        if _is_ignored_top_level(name, is_dir, ignore_patterns):
            continue
        if is_dir and name in ("docs", "scripts"):
            if not _dir_has_non_kit_content(entry, name, kit_owned):
                continue
        exposed.append(matched_label)

    if exposed:
        rep.warn(
            f"Vercel may show these project files on your website: {', '.join(sorted(exposed))}. "
            "Add them below the kit's section in .vercelignore."
        )


def _load_private_words_silent(words_path: Path) -> list[tuple[int, str]]:
    """Read 1-based (index, lowercased_word) pairs from private-words.txt, returning [] on any problem."""
    try:
        raw = words_path.read_bytes()
    except OSError:
        return []
    if raw.startswith(UTF8_BOM):
        raw = raw[len(UTF8_BOM):]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return []

    words: list[tuple[int, str]] = []
    idx = 0
    for line in text.splitlines():
        cleaned = line.strip()
        if not cleaned or cleaned.startswith("#"):
            continue
        idx += 1
        words.append((idx, cleaned.lower()))
    return words


def _git_env_for_project(project_dir: Path) -> dict[str, str]:
    env = os.environ.copy()
    resolved = project_dir.resolve()
    parent = resolved.parent
    if parent != resolved:
        existing = env.get("GIT_CEILING_DIRECTORIES", "")
        env["GIT_CEILING_DIRECTORIES"] = f"{parent}{os.pathsep}{existing}" if existing else str(parent)
    return env


def _run_git_quick(git_exe: str, project_dir: Path, args: list[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [git_exe, *args],
        cwd=str(project_dir),
        env=_git_env_for_project(project_dir),
        capture_output=True,
        timeout=5,
        check=False,
    )


def _extract_github_account(remote_url: str) -> str | None:
    match = GITHUB_REMOTE_RE.match(remote_url.strip())
    if not match:
        return None
    account = match.group(1).strip()
    return account or None


def run_private_words_identity_check(project_dir: Path, rep: CheckReporter) -> None:
    """Warn in --quick if a private word is part of the repo's GitHub identity (at most 2 git calls)."""
    words_path = project_dir / PRIVATE_WORDS_REL
    if not words_path.is_file():
        return
    private_words = _load_private_words_silent(words_path)
    if not private_words:
        return
    git_exe = shutil.which("git")
    if not git_exe:
        return

    try:
        inside = _run_git_quick(git_exe, project_dir, ["rev-parse", "--is-inside-work-tree"])
    except (OSError, subprocess.TimeoutExpired):
        return
    if inside.returncode != 0 or inside.stdout.strip() != b"true":
        return

    try:
        cfg = _run_git_quick(
            git_exe,
            project_dir,
            ["config", "-z", "--get-regexp", r"^(user\.(name|email)|remote\.origin\.url)$"],
        )
    except (OSError, subprocess.TimeoutExpired):
        return
    if cfg.returncode != 0 or not cfg.stdout:
        return

    effective: dict[str, str] = {}
    for raw_entry in cfg.stdout.split(b"\x00"):
        if not raw_entry:
            continue
        decoded = raw_entry.decode("utf-8", errors="replace")
        if "\n" not in decoded:
            continue
        key, value = decoded.split("\n", 1)
        effective[key.strip().lower()] = value.strip()

    identity_values: list[str] = []
    for key in ("user.name", "user.email"):
        val = effective.get(key, "")
        if val:
            identity_values.append(val.lower())
    remote_url = effective.get("remote.origin.url", "")
    if remote_url:
        account = _extract_github_account(remote_url)
        if account:
            identity_values.append(account.lower())
    if not identity_values:
        return

    for word_num, word_lower in private_words:
        if word_lower and any(word_lower in val for val in identity_values):
            rep.warn(
                f"private word {word_num} is part of your GitHub user name (public anyway). "
                "Remove it from the list, or every push will fail."
            )


def run_work_mode_check_quick(project_dir: Path, rep: CheckReporter) -> None:
    """Report current work mode in --quick (always PASS or WARN, never FAIL)."""
    mode_path = project_dir / WORK_MODE_REL
    if not mode_path.is_file():
        rep.ok(f"Work mode 1 ({WORK_MODE_NAMES[1]}), not set yet (default).")
        return
    try:
        raw = mode_path.read_bytes()
        if raw.startswith(UTF8_BOM):
            raw = raw[len(UTF8_BOM):]
        data = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        rep.warn(f"Work mode file ({WORK_MODE_REL.as_posix()}) cannot be read or is damaged.")
        return
    if not isinstance(data, dict):
        rep.warn(f"Work mode file ({WORK_MODE_REL.as_posix()}) is damaged.")
        return
    mode = data.get("mode")
    if isinstance(mode, int) and not isinstance(mode, bool) and mode in WORK_MODE_NAMES:
        rep.ok(f"Work mode {mode} ({WORK_MODE_NAMES[mode]}).")
    else:
        rep.warn(f"Work mode file ({WORK_MODE_REL.as_posix()}) has an unknown mode.")


def run_guideline_check_quick(project_dir: Path, record: dict[str, Any], rep: CheckReporter) -> None:
    """Compare the project's guideline copy with the master in the kit folder (never FAIL)."""
    copy_path = project_dir / GUIDELINE_COPY_REL
    if not copy_path.is_file():
        rep.warn(
            f"Work mode 3 has no guideline copy ({GUIDELINE_COPY_REL.as_posix()}); "
            "re-run install.py to copy it."
        )
        return
    try:
        copy_hash = sha256_file(copy_path)
    except OSError:
        rep.warn(f"Guideline copy cannot be read ({GUIDELINE_COPY_REL.as_posix()}).")
        return

    kit_path_str = read_kit_path(project_dir, record)
    if not kit_path_str:
        rep.ok("Guideline copy found (kit source not found; comparison skipped).")
        return
    kit_meta = read_kit_meta_from_record(project_dir, record) or {}
    rel_master = str(kit_meta.get("guideline_file") or "../CLAUDE-Ansell.md").strip()
    master_path = (Path(kit_path_str) / rel_master).resolve()
    if not master_path.is_file():
        rep.ok("Guideline copy found (master guideline not found at kit path; comparison skipped).")
        return
    try:
        master_hash = sha256_file(master_path)
    except OSError:
        rep.ok("Guideline copy found (master guideline unreadable; comparison skipped).")
        return

    if copy_hash == master_hash:
        rep.ok("Guideline copy matches the master guideline.")
    else:
        rep.warn(
            "your guideline copy is out of date (differs from the master guideline); "
            "re-run install.py to update it."
        )


def collect_ui_styles_text_files(src_dir: Path) -> dict[str, Path]:
    """Collect only the style database text files (never pictures/ or private/)."""
    files: dict[str, Path] = {}
    for name in UI_STYLES_TOP_FILES:
        path = src_dir / name
        if path.is_file():
            files[name] = path
    styles_dir = src_dir / "styles"
    if styles_dir.is_dir():
        for path in sorted(styles_dir.glob("*.md")):
            if path.is_file():
                files[f"styles/{path.name}"] = path
    demo_styles_dir = src_dir / "demo" / "styles"
    if demo_styles_dir.is_dir():
        for path in sorted(demo_styles_dir.glob("*.css")):
            if path.is_file():
                files[f"demo/styles/{path.name}"] = path
    return dict(sorted(files.items()))


def run_ui_styles_check_quick(project_dir: Path, record: dict[str, Any], rep: CheckReporter) -> None:
    """Compare the project's style database copy with the master (PASS or WARN, never FAIL)."""
    copy_dir = project_dir / UI_STYLES_COPY_REL
    if not copy_dir.is_dir():
        rep.warn(
            f"Work mode 3 has no style database copy ({UI_STYLES_COPY_REL.as_posix()}/); "
            "re-run install.py to copy it."
        )
        return

    kit_path_str = read_kit_path(project_dir, record)
    if not kit_path_str:
        rep.ok("Style database copy found (kit source not found; comparison skipped).")
        return
    kit_meta = read_kit_meta_from_record(project_dir, record) or {}
    rel_master = str(kit_meta.get("ui_styles_dir") or "../ui-styles").strip()
    master_dir = (Path(kit_path_str) / rel_master).resolve()
    if not master_dir.is_dir():
        rep.ok("Style database copy found (master style database not found at kit path; comparison skipped).")
        return

    master_files = collect_ui_styles_text_files(master_dir)
    if not master_files:
        rep.warn("Master style database has no text files; re-check the kit source.")
        return

    out_of_date = False
    for rel, src in master_files.items():
        dst = copy_dir / rel
        if not dst.is_file():
            out_of_date = True
            break
        try:
            if sha256_file(dst) != sha256_file(src):
                out_of_date = True
                break
        except OSError:
            out_of_date = True
            break

    if not out_of_date and isinstance(record.get("ui_styles_files"), dict):
        for rel in record["ui_styles_files"]:
            if not isinstance(rel, str) or rel in master_files:
                continue
            rel_path = Path(rel)
            if rel_path.is_absolute() or ".." in rel_path.parts:
                continue
            if (copy_dir / rel_path).is_file():
                out_of_date = True
                break

    if out_of_date:
        rep.warn(
            "Style database copy is out of date (differs from the master); "
            "re-run install.py to update it."
        )
    else:
        rep.ok("Style database copy matches the master.")


def run_guideline_check_coder(project_dir: Path, rep: CheckReporter) -> None:
    """Check in --coder that the guideline copy is present and readable (WARN if missing)."""
    copy_path = project_dir / GUIDELINE_COPY_REL
    if not copy_path.is_file():
        rep.warn(f"Work mode 3 has no guideline copy ({GUIDELINE_COPY_REL.as_posix()}).")
        return
    try:
        raw = copy_path.read_bytes()
        if raw.startswith(UTF8_BOM):
            raw = raw[len(UTF8_BOM):]
        raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        rep.warn(f"Guideline copy cannot be read ({GUIDELINE_COPY_REL.as_posix()}).")
        return
    rep.ok(f"Guideline copy is readable ({GUIDELINE_COPY_REL.as_posix()}).")


def run_workmode_check_coder(project_dir: Path, rep: CheckReporter) -> None:
    """Verify in --coder that scripts/workmode.py show runs cleanly."""
    wm_script = project_dir / "scripts" / "workmode.py"
    if not wm_script.is_file():
        rep.fail(
            "Work-mode script is missing (scripts/workmode.py). "
            "Likely cause: the file was deleted. Fix: re-run install.py."
        )
        return
    try:
        proc = subprocess.run(
            [sys.executable, str(wm_script), "show"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        rep.fail(f"Work-mode script could not run ({exc}). Fix: check scripts/workmode.py.")
        return
    out = proc.stdout.strip()
    if proc.returncode == 0 and out.startswith("WORK MODE:"):
        rep.ok(f"Work-mode script works ({out}).")
    else:
        rep.fail(
            f"Work-mode script check failed (exit {proc.returncode}, out={out!r}). "
            "Fix: check scripts/workmode.py or .antigravity-kit/work-mode.json."
        )


def run_personal_commands_check_quick(
    project_dir: Path,
    record: dict[str, Any],
    rep: CheckReporter,
) -> None:
    """Load the kit's setup_commands.py in-process in --quick (PASS, WARN, or silent; never FAIL)."""
    kit_path_str = read_kit_path(project_dir, record)
    if not kit_path_str:
        return
    kit_path = Path(kit_path_str)
    setup_script = kit_path / "setup_commands.py"
    if not setup_script.is_file() or not (kit_path / "personal-commands").is_dir():
        return

    try:
        spec = importlib.util.spec_from_file_location("_antigravity_kit_setup_commands", setup_script)
        if spec is None or spec.loader is None:
            return
        mod = importlib.util.module_from_spec(spec)
        prev_no_bytecode = sys.dont_write_bytecode
        try:
            sys.dont_write_bytecode = True
            spec.loader.exec_module(mod)
        finally:
            sys.dont_write_bytecode = prev_no_bytecode
        check_fn = getattr(mod, "check_status", None)
        if not callable(check_fn):
            return
        result = check_fn()
        if not isinstance(result, tuple) or len(result) != 2:
            return
        missing_cmds, outdated_cmds = result
        if not isinstance(missing_cmds, (list, tuple)) or not isinstance(outdated_cmds, (list, tuple)):
            return
    except Exception:  # noqa: BLE001
        return

    if not missing_cmds and not outdated_cmds:
        rep.ok("Your personal commands are up to date.")
        return

    names: list[str] = []
    for item in list(outdated_cmds) + list(missing_cmds):
        cleaned = str(item).strip()
        if cleaned and cleaned not in names:
            names.append(cleaned)
    if names:
        py_path = Path(sys.executable).resolve()
        proj_resolved = project_dir.resolve()
        try:
            py_display = str(py_path.relative_to(proj_resolved)).replace("/", "\\")
        except ValueError:
            py_display = str(Path(sys.executable))
        if " " in py_display:
            py_display = f'"{py_display}"'
        setup_win = str(setup_script.resolve()).replace("/", "\\")
        rep.warn(
            f"your personal commands are out of date ({', '.join(names)}). "
            f'Run: {py_display} "{setup_win}"'
        )


def run_quick(project_dir: Path) -> int:
    rep = CheckReporter()
    record = run_shared_checks(project_dir, rep)
    if record is not None:
        run_work_mode_check_quick(project_dir, rep)
        run_guideline_check_quick(project_dir, record, rep)
        run_ui_styles_check_quick(project_dir, record, rep)
        run_personal_commands_check_quick(project_dir, record, rep)
        run_vercel_exposure_check(project_dir, record, rep)
        run_private_words_identity_check(project_dir, rep)
        run_extension_check(project_dir, record, rep, strict=False)
        run_selfcheck_age(project_dir, rep)
    return rep.finish()


def run_coder(project_dir: Path) -> int:
    rep = CheckReporter()
    record = run_shared_checks(project_dir, rep, ignore_selfcheck_taken=True)
    if record is not None:
        run_guideline_check_coder(project_dir, rep)
        run_workmode_check_coder(project_dir, rep)
        run_live_watcher_check(project_dir, rep)
        run_extension_check(project_dir, record, rep, strict=True)
    return rep.finish()


# ---------------------------------------------------------------------------
# Automated kit scenarios (--scenarios, kit folder only)
# ---------------------------------------------------------------------------

def snapshot_hashes(folder: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            result[path.relative_to(folder).as_posix()] = sha256_file(path)
    return result


def read_signal_bytes(path: Path, *, retry_seconds: float = 2.0) -> bytes:
    """Read a signal file, retrying brief Windows PermissionError locks for up to retry_seconds."""
    deadline = time.monotonic() + retry_seconds
    while True:
        try:
            return path.read_bytes()
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


def run_sub(
    cmd: list[str],
    *,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
    timeout: int = 120,
) -> subprocess.CompletedProcess[str]:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        env=merged_env,
        cwd=str(cwd) if cwd is not None else None,
        timeout=timeout,
        check=False,
    )


def create_ongoing_project(folder: Path, *, include_roles: bool) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "CLAUDE.md").write_text("# My project\n\nKeep my Claude notes.\n", encoding="utf-8")
    (folder / "AGENTS.md").write_text("# My agents\n\nKeep my Agents notes.\n", encoding="utf-8")
    (folder / "docs" / "milestones").mkdir(parents=True, exist_ok=True)
    (folder / "scripts").mkdir(parents=True, exist_ok=True)
    (folder / "docs" / "notes.md").write_text("Owner notes.\n", encoding="utf-8")
    (folder / "scripts" / "other.py").write_text("print('owner script')\n", encoding="utf-8")
    (folder / "docs" / "milestones" / "README.md").write_text("# My own board\n", encoding="utf-8")
    if include_roles:
        (folder / "docs" / "ROLES.md").write_text("# My custom roles\n", encoding="utf-8")


def write_fake_ext_dir(folder: Path, ext_id: str, version: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    payload = [{"identifier": {"id": ext_id}, "version": version}]
    (folder / "extensions.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return folder


def run_scenarios() -> int:
    kit_dir = SCRIPT_DIR
    install_py = str(kit_dir / "install.py")
    kit_meta = json.loads((kit_dir / "kit.json").read_text(encoding="utf-8"))
    tested_ext = kit_meta["tested_with_extension"]
    ext_id = kit_meta["extension_id"]
    changelog_url = kit_meta["extension_changelog"]
    wait_minutes = read_wait_minutes(kit_dir / "template" / "scripts" / "watch.py")

    expected_kit_files = [
        p.relative_to(kit_dir / "template").as_posix()
        for p in sorted((kit_dir / "template").rglob("*"))
        if p.is_file()
        and "__pycache__" not in p.parts
        and p.suffix != ".pyc"
        and p.relative_to(kit_dir / "template").as_posix() not in WEB_ONLY_FILES
    ] + ["scripts/selftest.py"]

    rep = CheckReporter()
    tmp_root = kit_dir / ".scenario-tmp"
    if not clean_tmp_before_run(tmp_root, ".scenario-tmp", rep):
        return rep.finish()
    tmp_root.mkdir(parents=True, exist_ok=True)

    ext_tested_dir = write_fake_ext_dir(tmp_root / "fake ext tested", ext_id, tested_ext)
    ext_newer_dir = write_fake_ext_dir(tmp_root / "fake ext newer", ext_id, "9.9.9")
    env_tested = {"ANTIGRAVITY_EXT_DIR": str(ext_tested_dir)}
    env_newer = {"ANTIGRAVITY_EXT_DIR": str(ext_newer_dir)}

    def check(name: str, fn) -> None:
        try:
            detail = fn()
            rep.ok(f"{name} - {detail}")
        except AssertionError as exc:
            rep.fail(f"{name} - {exc}. Likely cause: kit installer or selftest bug. Fix: inspect {tmp_root}.")
        except Exception as exc:  # noqa: BLE001
            rep.fail(f"{name} - unexpected error: {exc}. Fix: inspect {tmp_root}.")

    # S1: New empty folder with spaces in its name
    def s1() -> str:
        proj = tmp_root / "S1 new project"
        proj.mkdir()
        res = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert res.returncode == 0, f"install failed ({res.returncode}): {res.stdout} {res.stderr}"
        assert "Created:" in res.stdout and "Will create:" not in res.stdout, (
            f"expected past-tense summary after real install: {res.stdout}"
        )
        for rel in expected_kit_files:
            assert (proj / rel).is_file(), f"missing kit file {rel}"
        assert (proj / "docs" / "milestones" / "README.md").is_file(), "starter board missing"
        assert (proj / "CLAUDE.md").is_file() and (proj / "AGENTS.md").is_file(), "section files missing"
        gi = proj / ".gitignore"
        assert gi.is_file(), ".gitignore should be created even without .git"
        gi_text = gi.read_text(encoding="utf-8")
        assert "# antigravity-kit:begin" in gi_text and "# antigravity-kit:end" in gi_text, (
            ".gitignore is missing the kit's marked section"
        )
        assert (proj / ".handoff" / "ready").is_dir(), ".handoff/ready missing"
        rec_path = proj / RECORD_REL
        assert rec_path.is_file(), "installed.json missing"
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        assert ".gitignore" in rec.get("created_files", []), ".gitignore not recorded in created_files"
        assert ".gitignore" in rec.get("sections", []), ".gitignore not recorded in sections"
        q = run_sub([sys.executable, str(proj / "scripts" / "selftest.py"), "--quick"], env=env_tested)
        assert q.returncode == 0, f"--quick failed ({q.returncode}): {q.stdout}"
        return (
            "installed into empty folder with spaces; kit files, starter board, "
            "CLAUDE.md/AGENTS.md/.gitignore sections, record and --quick OK"
        )

    # S2: Ongoing project with conflict, rename + retry, and --replace-conflicts
    def s2() -> str:
        proj = tmp_root / "S2 ongoing project"
        create_ongoing_project(proj, include_roles=True)
        proj_replace = tmp_root / "S2 replace conflicts"
        create_ongoing_project(proj_replace, include_roles=True)
        orig_roles_bytes = (proj / "docs" / "ROLES.md").read_bytes()
        orig_notes_bytes = (proj / "docs" / "notes.md").read_bytes()
        orig_other_bytes = (proj / "scripts" / "other.py").read_bytes()
        orig_board_bytes = (proj / "docs" / "milestones" / "README.md").read_bytes()
        orig_claude = (proj / "CLAUDE.md").read_text(encoding="utf-8")
        orig_agents = (proj / "AGENTS.md").read_text(encoding="utf-8")

        before = snapshot_hashes(proj)
        res1 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert res1.returncode == 1, f"expected conflict exit 1, got {res1.returncode}"
        assert snapshot_hashes(proj) == before, "files changed despite conflict refusal"

        (proj / "docs" / "ROLES.md").rename(proj / "docs" / "ROLES-mine.md")
        res2 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert res2.returncode == 0, f"install after rename failed: {res2.stdout}"
        assert (proj / "CLAUDE.md").read_text(encoding="utf-8").startswith(orig_claude), "CLAUDE.md text altered"
        assert (proj / "AGENTS.md").read_text(encoding="utf-8").startswith(orig_agents), "AGENTS.md text altered"
        assert (proj / "docs" / "notes.md").read_bytes() == orig_notes_bytes, "notes.md changed"
        assert (proj / "scripts" / "other.py").read_bytes() == orig_other_bytes, "other.py changed"
        board_bytes = (proj / "docs" / "milestones" / "README.md").read_bytes()
        assert board_bytes.startswith(orig_board_bytes), "owner board heading/text changed"
        assert b"<!-- work-mode:begin -->" in board_bytes and b"<!-- work-mode:end -->" in board_bytes, (
            "board missing work-mode block after install"
        )

        res3 = run_sub(
            [sys.executable, install_py, str(proj_replace), "--skip-venv", "--replace-conflicts"],
            env=env_tested,
        )
        assert res3.returncode == 0, f"--replace-conflicts failed: {res3.stdout}"
        backups = list((proj_replace / ".antigravity-kit").glob("backup-*/docs/ROLES.md"))
        assert backups and backups[0].read_bytes() == orig_roles_bytes, "old ROLES.md not found in safety copy"
        return "conflict refused cleanly; rename+install kept owner files; --replace-conflicts backed up old ROLES.md"

    # S3: Installer run twice
    def s3() -> str:
        proj = tmp_root / "S3 run twice"
        proj.mkdir()
        r1 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert r1.returncode == 0, f"first install failed: {r1.stdout}"
        r2 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert r2.returncode == 0, f"second install failed: {r2.stdout}"
        assert "nothing to change" in r2.stdout.lower(), f"expected no-change message, got: {r2.stdout}"
        backups = list((proj / ".antigravity-kit").glob("backup-*"))
        assert not backups, f"unexpected safety copy on unchanged second run: {backups}"
        for name in ("CLAUDE.md", "AGENTS.md", ".gitignore"):
            text = (proj / name).read_text(encoding="utf-8")
            assert text.count("antigravity-kit:begin") == 1, f"{name} section doubled"
        return "second run made no changes, created no safety copy, and kept each section once"

    # S4: No .venv, then broken .venv
    def s4() -> str:
        proj = tmp_root / "S4 venv test"
        proj.mkdir()
        r1 = run_sub([sys.executable, install_py, str(proj)], env=env_tested, timeout=180)
        assert r1.returncode == 0, f"install with venv failed: {r1.stdout} {r1.stderr}"
        vpy = venv_python_path(proj)
        assert vpy.is_file(), ".venv python was not created"
        ver1 = run_sub([str(vpy), "--version"])
        assert ver1.returncode == 0, "created .venv python failed --version"

        vpy.unlink()
        r2 = run_sub([sys.executable, install_py, str(proj)], env=env_tested, timeout=180)
        assert r2.returncode == 0, f"install with broken venv failed: {r2.stdout} {r2.stderr}"
        broken_dirs = list(proj.glob(".venv-broken-*"))
        assert broken_dirs, "broken .venv was not renamed to .venv-broken-*"
        assert vpy.is_file(), "replacement .venv python was not created"
        ver2 = run_sub([str(vpy), "--version"])
        assert ver2.returncode == 0, "replacement .venv python failed --version"
        return ".venv created; broken .venv renamed to .venv-broken-* and replaced with a working one"

    # S5: Leftovers in .handoff/
    def s5() -> str:
        proj = tmp_root / "S5 leftovers"
        ready = proj / ".handoff" / "ready"
        ready.mkdir(parents=True)
        stop = proj / ".handoff" / "stop-shift"
        stop.write_text("old stop\n", encoding="utf-8")
        old_time = time.time() - max(2 * 3600, wait_minutes * 60) - 60
        os.utime(stop, (old_time, old_time))
        j1 = ready / "OLD-J1.ready"
        j2 = ready / "OLD-J2.taken"
        j1.write_text("", encoding="utf-8")
        j2.write_text("", encoding="utf-8")

        res = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert res.returncode == 0, f"install failed: {res.stdout}"
        assert not stop.exists(), "stale stop-shift was not removed"
        assert "OLD-J1" in res.stdout and "OLD-J2" in res.stdout, f"leftovers not reported: {res.stdout}"
        assert j1.is_file() and j2.is_file(), "waiting/started batons were touched"
        return "stale stop-shift removed; OLD-J1 and OLD-J2 reported and left untouched"

    # S6: Project uses git
    def s6() -> str:
        proj = tmp_root / "S6 git project"
        (proj / ".git").mkdir(parents=True)
        gi = proj / ".gitignore"
        gi.write_text("*.log\n", encoding="utf-8")

        r1 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert r1.returncode == 0, f"install failed: {r1.stdout}"
        text1 = gi.read_text(encoding="utf-8")
        assert text1.startswith("*.log\n"), ".gitignore lost original line"
        assert text1.count("# antigravity-kit:begin") == 1, ".gitignore section count != 1"

        r2 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert r2.returncode == 0, f"second install failed: {r2.stdout}"
        text2 = gi.read_text(encoding="utf-8")
        assert text2.count("# antigravity-kit:begin") == 1, ".gitignore section doubled"
        assert text2.startswith("*.log\n"), ".gitignore order changed"
        return ".gitignore section added once after *.log and not doubled on re-run"

    # S7: Safe upgrade from older kit with hand-changed kit file and text after section
    def s7() -> str:
        proj = tmp_root / "S7 safe upgrade"
        proj.mkdir()
        prefix = "# Owner intro\n"
        footer = "\n# Owner footer after section\n"
        (proj / "CLAUDE.md").write_text(prefix, encoding="utf-8")

        r1 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert r1.returncode == 0, f"initial install failed: {r1.stdout}"

        rec_path = proj / RECORD_REL
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        rec["kit_version"] = "0.9"
        # Add a fake retired kit file in its own subfolder to verify upgrades remove it cleanly.
        retired_rel = ".agents/skills/retired-cmd/SKILL.md"
        retired_file = proj / retired_rel
        retired_file.parent.mkdir(parents=True, exist_ok=True)
        retired_bytes = b"# Old retired command\n"
        retired_file.write_bytes(retired_bytes)
        rec["files"][retired_rel] = sha256_file(retired_file)
        rec_path.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")

        for name in ("CLAUDE.md", "AGENTS.md"):
            p = proj / name
            txt = p.read_text(encoding="utf-8")
            txt = txt.replace(f"(kit {kit_meta['kit_version']})", "(kit 0.9)")
            txt = txt.replace("Orchestrator", "Old-Orchestrator", 1)
            if name == "CLAUDE.md":
                txt = txt + footer
            p.write_text(txt, encoding="utf-8")

        watch_dst = proj / "scripts" / "watch.py"
        hand_changed_watch = watch_dst.read_bytes() + b"\n# hand edit for S7\n"
        watch_dst.write_bytes(hand_changed_watch)

        r2 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert r2.returncode == 0, f"upgrade install failed: {r2.stdout}"

        new_rec = json.loads(rec_path.read_text(encoding="utf-8"))
        assert new_rec["kit_version"] == kit_meta["kit_version"], "record kit_version not upgraded"
        assert retired_rel not in new_rec["files"], "retired file was not dropped from new record"
        assert not retired_file.exists(), "retired kit file was left on disk"
        assert not retired_file.parent.exists(), "empty folder of retired kit file was not removed"
        retired_backups = list((proj / ".antigravity-kit").glob(f"backup-*/{retired_rel}"))
        assert any(b.read_bytes() == retired_bytes for b in retired_backups), (
            "retired kit file not found in safety copy"
        )
        claude_txt = (proj / "CLAUDE.md").read_text(encoding="utf-8")
        agents_txt = (proj / "AGENTS.md").read_text(encoding="utf-8")
        marker_now = f"(kit {kit_meta['kit_version']})"
        assert marker_now in claude_txt and marker_now in agents_txt, "markers not updated"
        assert claude_txt.count("antigravity-kit:begin") == 1, "CLAUDE.md section doubled"
        assert agents_txt.count("antigravity-kit:begin") == 1, "AGENTS.md section doubled"
        assert claude_txt.startswith(prefix), "owner text before section altered"
        assert claude_txt.endswith(footer), "owner text after section altered"
        assert watch_dst.read_bytes() == (kit_dir / "template" / "scripts" / "watch.py").read_bytes(), (
            "watch.py was not updated to kit version"
        )
        watch_backups = list((proj / ".antigravity-kit").glob("backup-*/scripts/watch.py"))
        assert any(b.read_bytes() == hand_changed_watch for b in watch_backups), (
            "hand-changed watch.py not found in safety copy"
        )
        return (
            f"upgraded to {kit_meta['kit_version']}, removed+backed up retired file, "
            "backed up watch.py, kept owner text"
        )

    # S9: Preview (--dry-run) before and after install
    def s9() -> str:
        proj = tmp_root / "S9 preview dry run"
        create_ongoing_project(proj, include_roles=False)
        before = snapshot_hashes(proj)
        d1 = run_sub([sys.executable, install_py, str(proj), "--skip-venv", "--dry-run"], env=env_tested)
        assert d1.returncode == 0, f"dry-run failed: {d1.stdout}"
        assert "Will create:" in d1.stdout, f"expected preview tense in --dry-run: {d1.stdout}"
        assert snapshot_hashes(proj) == before, "dry-run modified files before install"

        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"install failed: {ins.stdout}"
        assert "Created:" in ins.stdout and "Will create:" not in ins.stdout, (
            f"expected past tense after real install: {ins.stdout}"
        )
        after_ins = snapshot_hashes(proj)
        d2 = run_sub([sys.executable, install_py, str(proj), "--skip-venv", "--dry-run"], env=env_tested)
        assert d2.returncode == 0, f"second dry-run failed: {d2.stdout}"
        assert snapshot_hashes(proj) == after_ins, "dry-run modified files after install"
        return "--dry-run exited 0, showed preview tense, and changed nothing before and after install"

    # S10: Undo (--remove) and --remove on never-installed folder
    def s10() -> str:
        never = tmp_root / "S10 never installed"
        never.mkdir()
        rn = run_sub([sys.executable, install_py, str(never), "--remove"], env=env_tested)
        assert rn.returncode == 1, f"--remove on uninstalled folder expected exit 1, got {rn.returncode}"

        proj = tmp_root / "S10 undo remove"
        create_ongoing_project(proj, include_roles=False)
        # Ensure one owner file has no trailing line break (Finding 2: exact byte-for-byte undo).
        (proj / "AGENTS.md").write_text("# My agents\n\nLast line with no trailing newline", encoding="utf-8")
        saved_hashes = snapshot_hashes(proj)

        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"install failed: {ins.stdout}"
        assert (proj / ".gitignore").is_file(), ".gitignore was not created on install"
        rem = run_sub([sys.executable, install_py, str(proj), "--remove"], env=env_tested)
        assert rem.returncode == 0, f"--remove failed: {rem.stdout}"
        assert "Removed " in rem.stdout and "Will remove" not in rem.stdout, (
            f"expected past tense after --remove: {rem.stdout}"
        )
        assert not (proj / ".gitignore").exists(), "kit-created .gitignore was not removed on --remove"

        after_all = snapshot_hashes(proj)
        kit_meta_dir = proj / ".antigravity-kit"
        assert kit_meta_dir.is_dir(), ".antigravity-kit backup folder missing"
        for child in kit_meta_dir.iterdir():
            assert child.is_dir() and child.name.startswith("backup-"), (
                f"unexpected item left in .antigravity-kit/: {child.name}"
            )
        after_filtered = {
            k: v for k, v in after_all.items() if not k.startswith(".antigravity-kit/backup-")
        }
        assert after_filtered == saved_hashes, (
            f"files after --remove do not match original: "
            f"extra={set(after_filtered) - set(saved_hashes)}, "
            f"missing={set(saved_hashes) - set(after_filtered)}"
        )
        return "--remove restored original files byte-for-byte (keeping only backups) and refused uninstalled folder"

    # S11: Self-check catches changed kit file, broken watcher, newer extension, and selfcheck age
    def s11() -> str:
        proj = tmp_root / "S11 selfcheck problems"
        proj.mkdir()
        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"install failed: {ins.stdout}"
        st = str(proj / "scripts" / "selftest.py")

        # (a) Changed kit file
        roles = proj / "docs" / "ROLES.md"
        orig_roles = roles.read_bytes()
        roles.write_bytes(orig_roles + b" ")
        qa = run_sub([sys.executable, st, "--quick"], env=env_tested)
        roles.write_bytes(orig_roles)
        assert qa.returncode == 1 and "docs/ROLES.md" in qa.stdout, (
            f"S11(a) expected fail naming docs/ROLES.md: exit={qa.returncode} out={qa.stdout}"
        )

        # (b) Broken watcher
        watch = proj / "scripts" / "watch.py"
        orig_watch = watch.read_bytes()
        watch.write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
        cb = run_sub([sys.executable, st, "--coder"], env=env_tested)
        watch.write_bytes(orig_watch)
        assert cb.returncode == 1 and any(
            line.startswith("FAIL:") and "watcher" in line.lower() for line in cb.stdout.splitlines()
        ), f"S11(b) expected watcher FAIL: exit={cb.returncode} out={cb.stdout}"

        # (c) Newer extension in --coder
        t_coder = time.monotonic()
        cc = run_sub([sys.executable, st, "--coder"], env=env_newer)
        coder_elapsed = time.monotonic() - t_coder
        assert cc.returncode == 0, f"S11(c) expected exit 0: {cc.stdout}"
        warn_lines_c = [ln for ln in cc.stdout.splitlines() if ln.startswith("WARN:")]
        assert any(
            tested_ext in ln and "9.9.9" in ln and changelog_url in ln and "do the deeper check" in ln.lower()
            for ln in warn_lines_c
        ), f"S11(c) missing expected extension WARN: {cc.stdout}"

        # (d) Newer extension in --quick, within Python start-up + 1.0 s (fastest of 3 each)
        startup_times: list[float] = []
        for _ in range(3):
            ts = time.monotonic()
            ps = run_sub([sys.executable, "-c", "pass"], env=env_newer)
            startup_times.append(time.monotonic() - ts)
            assert ps.returncode == 0, f"S11(d) Python start-up check failed: {ps.stderr}"
        startup = min(startup_times)
        limit = startup + 1.0

        quick_times: list[float] = []
        for run_idx in range(1, 4):
            t0 = time.monotonic()
            qd = run_sub([sys.executable, st, "--quick"], env=env_newer)
            quick_times.append(time.monotonic() - t0)
            assert qd.returncode == 0, f"S11(d) run {run_idx} expected exit 0: {qd.stdout}"
            warn_lines_d = [ln for ln in qd.stdout.splitlines() if ln.startswith("WARN:")]
            assert any(
                tested_ext in ln and "9.9.9" in ln and changelog_url in ln for ln in warn_lines_d
            ), f"S11(d) run {run_idx} missing expected extension WARN: {qd.stdout}"
        elapsed = min(quick_times)
        assert elapsed <= limit, (
            f"S11(d) --quick took {elapsed:.2f}s (start-up {startup:.2f}s, fastest of 3 each; "
            f"allowed at most start-up + 1.0s = {limit:.2f}s)"
        )

        # (e) Self-check age warnings: missing, 10 days old, today
        sc_report = proj / ".handoff" / "SELFCHECK-report.md"
        if sc_report.exists():
            sc_report.unlink()
        qe1 = run_sub([sys.executable, st, "--quick"], env=env_tested)
        assert qe1.returncode == 0 and "hasn't run a self-check yet" in qe1.stdout, (
            f"S11(e) missing self-check warn not found: {qe1.stdout}"
        )

        sc_report.write_text("Self-check · old · RESULT: PASS\n", encoding="utf-8")
        ten_days_ago = time.time() - 10 * 86400 - 60
        os.utime(sc_report, (ten_days_ago, ten_days_ago))
        qe2 = run_sub([sys.executable, st, "--quick"], env=env_tested)
        assert qe2.returncode == 0 and "10 days" in qe2.stdout, (
            f"S11(e) 10-day self-check warn not found: {qe2.stdout}"
        )

        now = time.time()
        os.utime(sc_report, (now, now))
        qe3 = run_sub([sys.executable, st, "--quick"], env=env_tested)
        assert qe3.returncode == 0, f"S11(e) today check failed: {qe3.stdout}"
        assert not any(
            ln.startswith("WARN:") and "self-check" in ln.lower() for ln in qe3.stdout.splitlines()
        ), f"S11(e) unexpected self-check age warning for today's report: {qe3.stdout}"

        # (f) SELFCHECK.taken without a report: --coder does not warn, --quick does
        if sc_report.exists():
            sc_report.unlink()
        sc_taken = proj / ".handoff" / "ready" / "SELFCHECK.taken"
        sc_taken.write_text("", encoding="utf-8")
        try:
            cf = run_sub([sys.executable, st, "--coder"], env=env_tested)
            assert cf.returncode == 0, f"S11(f) --coder failed: {cf.stdout}"
            assert not any(
                ln.startswith("WARN:") and "SELFCHECK" in ln for ln in cf.stdout.splitlines()
            ), f"S11(f) --coder warned about its own SELFCHECK.taken: {cf.stdout}"

            qf = run_sub([sys.executable, st, "--quick"], env=env_tested)
            assert qf.returncode == 0, f"S11(f) --quick failed: {qf.stdout}"
            assert any(
                ln.startswith("WARN:") and "Job SELFCHECK was started but has no report yet." in ln
                for ln in qf.stdout.splitlines()
            ), f"S11(f) --quick did not warn about SELFCHECK.taken: {qf.stdout}"
        finally:
            if sc_taken.exists():
                sc_taken.unlink()

        return (
            f"caught changed ROLES.md, broken watcher, 9.9.9 extension "
            f"(--coder in {coder_elapsed:.2f}s & --quick in {elapsed:.2f}s (start-up {startup:.2f}s, fastest of 3 each)), "
            "self-check age, and SELFCHECK.taken (--coder silent, --quick warns)"
        )

    # S12: Git project ignores .venv/ and .antigravity-kit/backup-*/
    def s12() -> str:
        proj = tmp_root / "S12 git ignore"
        proj.mkdir()
        # Pre-existing CLAUDE.md forces a real backup-* folder so git status tests both .venv/ and backups.
        (proj / "CLAUDE.md").write_text("# Existing project\n", encoding="utf-8")

        git_exe = shutil.which("git")
        if git_exe:
            init_res = run_sub([git_exe, "init"], cwd=proj)
            assert init_res.returncode == 0, f"git init failed: {init_res.stdout} {init_res.stderr}"
            ins = run_sub([sys.executable, install_py, str(proj)], env=env_tested, timeout=180)
        else:
            ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"install failed: {ins.stdout} {ins.stderr}"

        gi = proj / ".gitignore"
        assert gi.is_file(), ".gitignore was not created"
        lines = gi.read_text(encoding="utf-8").splitlines()
        begins = [i for i, ln in enumerate(lines) if HASH_BEGIN_RE.match(ln)]
        ends = [i for i, ln in enumerate(lines) if HASH_END_RE.match(ln)]
        assert len(begins) == 1 and len(ends) == 1 and ends[0] > begins[0], (
            ".gitignore does not have a valid marked section"
        )
        section_lines = {ln.strip() for ln in lines[begins[0] + 1:ends[0]]}
        for required in (".venv/", ".venv-broken-*/", ".antigravity-kit/backup-*/"):
            assert required in section_lines, f".gitignore section is missing {required!r}"

        if not git_exe:
            return (
                ".gitignore section has .venv/, .venv-broken-*/, and .antigravity-kit/backup-*/ "
                "(git not available, skipped git status check)"
            )

        assert (proj / ".venv").is_dir(), ".venv was not created"
        backups = list((proj / ".antigravity-kit").glob("backup-*"))
        assert backups, "expected a backup-* folder for CLAUDE.md"

        st = run_sub([git_exe, "status", "--porcelain", "--untracked-files=all"], cwd=proj)
        assert st.returncode == 0, f"git status failed: {st.stdout} {st.stderr}"
        leaked: list[str] = []
        for raw_line in st.stdout.splitlines():
            if len(raw_line) < 4:
                continue
            path_part = raw_line[3:].strip().strip('"')
            if (
                path_part == ".venv"
                or path_part.startswith(".venv/")
                or path_part.startswith(".antigravity-kit/backup-")
            ):
                leaked.append(path_part)
        assert not leaked, f"git status listed ignored paths: {leaked[:5]}"
        return (
            ".gitignore section has .venv/, .venv-broken-*/, and .antigravity-kit/backup-*/; "
            "git status ignores .venv/ and backups"
        )

    # S13: Write-protected file and non-UTF-8 file refused cleanly with no Traceback and no files changed
    def s13() -> str:
        proj = tmp_root / "S13 write protected"
        proj.mkdir()
        claude_md = proj / "CLAUDE.md"
        claude_md.write_text("# Owner notes\n", encoding="utf-8")
        before = snapshot_hashes(proj)

        os.chmod(claude_md, stat.S_IREAD)
        try:
            res = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
            combined = res.stdout + "\n" + res.stderr
            assert res.returncode == 1, f"expected exit 1 for read-only CLAUDE.md, got {res.returncode}"
            assert "Traceback" not in combined, f"unexpected Python Traceback in output: {combined}"
            assert "CLAUDE.md" in res.stdout, f"output did not name CLAUDE.md: {res.stdout}"
            assert "Read-only" in res.stdout, f"output did not explain Read-only fix: {res.stdout}"
            assert snapshot_hashes(proj) == before, "files changed despite read-only refusal"
        finally:
            os.chmod(claude_md, stat.S_IREAD | stat.S_IWRITE)

        assert os.access(claude_md, os.W_OK), "CLAUDE.md was not restored to writable"

        # Also check a file in an old non-UTF-8 encoding gets its own clear message (not "broken section").
        proj_enc = tmp_root / "S13 non utf8"
        proj_enc.mkdir()
        agents_md = proj_enc / "AGENTS.md"
        agents_md.write_bytes(b"Caf\xe9 notes\n")
        before_enc = snapshot_hashes(proj_enc)

        res_enc = run_sub([sys.executable, install_py, str(proj_enc), "--skip-venv"], env=env_tested)
        combined_enc = res_enc.stdout + "\n" + res_enc.stderr
        assert res_enc.returncode == 1, f"expected exit 1 for non-UTF-8 AGENTS.md, got {res_enc.returncode}"
        assert "Traceback" not in combined_enc, f"unexpected Python Traceback in output: {combined_enc}"
        assert "not saved as UTF-8 text" in res_enc.stdout, (
            f"missing UTF-8 refusal message: {res_enc.stdout}"
        )
        assert "AGENTS.md" in res_enc.stdout, f"output did not name AGENTS.md: {res_enc.stdout}"
        assert "Save with Encoding" in res_enc.stdout, (
            f"output did not explain Save with Encoding fix: {res_enc.stdout}"
        )
        assert "marked section is broken" not in res_enc.stdout, (
            f"misleading broken-section message shown for non-UTF-8 file: {res_enc.stdout}"
        )
        assert snapshot_hashes(proj_enc) == before_enc, "files changed despite non-UTF-8 refusal"

        # Also check locked temp-folder handling: start-of-run refuses with FAIL, end-of-run only WARNs.
        locked_parent = tmp_root / "S13 locked cleanup"
        locked_dir = locked_parent / ".scenario-tmp"
        locked_dir.mkdir(parents=True)
        locked_file = locked_dir / "held.txt"
        locked_file.write_text("held open for lock check\n", encoding="utf-8")

        with locked_file.open("r+b"):
            start_buf = io.StringIO()
            start_rep = CheckReporter()
            with contextlib.redirect_stdout(start_buf):
                ok_start = clean_tmp_before_run(locked_dir, ".scenario-tmp", start_rep, retry_seconds=0.8)
                start_exit = start_rep.finish()
            start_out = start_buf.getvalue()
            assert not ok_start and start_exit == 1, (
                f"expected start-of-run cleanup refusal (ok={ok_start}, exit={start_exit}): {start_out}"
            )
            assert "FAIL: an old test folder is still in use by another program:" in start_out, (
                f"missing start-of-run FAIL line: {start_out}"
            )
            assert "Fix: wait a minute" in start_out, f"missing start-of-run Fix text: {start_out}"
            assert "RESULT: FAIL (1 problem(s))" in start_out, f"missing RESULT FAIL line: {start_out}"
            assert "WARN:" not in start_out, f"unexpected WARN during start-of-run refusal: {start_out}"
            assert "Traceback" not in start_out, f"unexpected Traceback in start-of-run check: {start_out}"

            end_buf = io.StringIO()
            with contextlib.redirect_stdout(end_buf):
                ok_end = safe_rmtree(locked_dir, ".scenario-tmp", retry_seconds=0.8, warn_if_locked=True)
            end_out = end_buf.getvalue()
            assert not ok_end, f"expected end-of-run cleanup to return False while locked: {end_out}"
            assert "WARN: could not remove" in end_out and "it is removed at the next run" in end_out, (
                f"missing end-of-run WARN line: {end_out}"
            )
            assert "FAIL:" not in end_out, f"unexpected FAIL during end-of-run cleanup: {end_out}"
            assert "Traceback" not in end_out, f"unexpected Traceback in end-of-run check: {end_out}"

        # Once the lock is released, safe_rmtree removes the folder cleanly.
        assert safe_rmtree(locked_dir, ".scenario-tmp", retry_seconds=1.0, warn_if_locked=True), (
            "safe_rmtree failed to remove folder after file handle was closed"
        )
        assert not locked_dir.exists(), "locked_dir still exists after cleanup"

        return (
            "read-only CLAUDE.md, non-UTF-8 AGENTS.md, and locked temp folder "
            "(start FAIL / end WARN) all handled cleanly"
        )

    # S14: No private paths outside .antigravity-kit/local.json; upgrade moves old kit_path out
    def s14() -> str:
        proj = tmp_root / "S14 no private paths"
        proj.mkdir()
        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"install failed: {ins.stdout} {ins.stderr}"

        rec_path = proj / RECORD_REL
        local_path = proj / LOCAL_RECORD_REL
        assert rec_path.is_file(), "installed.json missing"
        assert local_path.is_file(), "local.json missing"

        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        local_data = json.loads(local_path.read_text(encoding="utf-8"))
        kit_resolved = kit_dir.resolve()
        kit_path_native = str(kit_resolved)
        kit_path_posix = kit_resolved.as_posix()

        assert "kit_path" not in rec, f"installed.json must not contain kit_path: {rec}"
        assert local_data.get("kit_path") == kit_path_native, (
            f"local.json has unexpected kit_path: {local_data}"
        )

        # No file in the project except .antigravity-kit/local.json may contain the kit's folder path.
        leaked_files: list[str] = []
        for path in sorted(proj.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(proj).as_posix()
            if rel == LOCAL_RECORD_REL.as_posix():
                continue
            text_lower = path.read_bytes().decode("utf-8", errors="ignore").lower()
            if kit_path_native.lower() in text_lower or kit_path_posix.lower() in text_lower:
                leaked_files.append(rel)
        assert not leaked_files, f"kit folder path leaked into files: {leaked_files}"

        # Missing local.json (e.g. cloned on another PC) is not an error: kit upgrade check skips cleanly.
        st = str(proj / "scripts" / "selftest.py")
        local_path.unlink()
        q_missing = run_sub([sys.executable, st, "--quick"], env=env_tested)
        assert q_missing.returncode == 0, f"--quick failed without local.json: {q_missing.stdout}"
        assert "Kit upgrade check skipped" in q_missing.stdout, (
            f"expected skipped kit-upgrade check without local.json: {q_missing.stdout}"
        )

        # Older record that still holds kit_path: --quick falls back to it, and upgrade moves it to local.json.
        rec["kit_path"] = kit_path_native
        rec_path.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
        q_legacy = run_sub([sys.executable, st, "--quick"], env=env_tested)
        assert q_legacy.returncode == 0 and "matches the kit source" in q_legacy.stdout, (
            f"--quick did not fall back to legacy kit_path in installed.json: {q_legacy.stdout}"
        )

        upg = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert upg.returncode == 0, f"upgrade failed: {upg.stdout}"
        rec_after = json.loads(rec_path.read_text(encoding="utf-8"))
        assert "kit_path" not in rec_after, "upgrade did not remove kit_path from installed.json"
        assert local_path.is_file(), "upgrade did not recreate local.json"
        local_after = json.loads(local_path.read_text(encoding="utf-8"))
        assert local_after.get("kit_path") == kit_path_native, (
            f"local.json after upgrade has wrong kit_path: {local_after}"
        )
        q_after = run_sub([sys.executable, st, "--quick"], env=env_tested)
        assert q_after.returncode == 0 and "matches the kit source" in q_after.stdout, (
            f"--quick after upgrade did not read kit_path from local.json: {q_after.stdout}"
        )
        return (
            "kit path written to local.json only, absent from all other files; "
            "missing local.json skips cleanly; upgrade migrates legacy kit_path"
        )

    # S15: .handoff/ choice (--handoff public / private, remembered on upgrade)
    def s15() -> str:
        proj = tmp_root / "S15 handoff choice"
        proj.mkdir()
        git_exe = shutil.which("git")
        if git_exe:
            init_res = run_sub([git_exe, "init"], cwd=proj)
            assert init_res.returncode == 0, f"git init failed: {init_res.stdout} {init_res.stderr}"

        def read_gitignore_section() -> set[str]:
            lines = (proj / ".gitignore").read_text(encoding="utf-8").splitlines()
            begins = [i for i, ln in enumerate(lines) if HASH_BEGIN_RE.match(ln)]
            ends = [i for i, ln in enumerate(lines) if HASH_END_RE.match(ln)]
            assert len(begins) == 1 and len(ends) == 1 and ends[0] > begins[0], (
                ".gitignore does not have a valid marked section"
            )
            return {ln.strip() for ln in lines[begins[0] + 1:ends[0]]}

        def git_handoff_paths() -> list[str]:
            assert git_exe is not None
            st_res = run_sub([git_exe, "status", "--porcelain", "--untracked-files=all"], cwd=proj)
            assert st_res.returncode == 0, f"git status failed: {st_res.stdout} {st_res.stderr}"
            found: list[str] = []
            for raw_line in st_res.stdout.splitlines():
                if len(raw_line) < 4:
                    continue
                path_part = raw_line[3:].strip().strip('"')
                if path_part == ".handoff" or path_part.startswith(".handoff/"):
                    found.append(path_part)
            return found

        # Preview with --handoff public shows the plain-language choice line.
        dry_pub = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--handoff", "public", "--dry-run"],
            env=env_tested,
        )
        assert dry_pub.returncode == 0, f"dry-run --handoff public failed: {dry_pub.stdout}"
        assert "Job reports in .handoff/: kept on this PC only (public repository)" in dry_pub.stdout, (
            f"preview missing public handoff line: {dry_pub.stdout}"
        )

        # Create a test report first, then install with --handoff public.
        report_file = proj / ".handoff" / "M1-J1-report.md"
        report_file.parent.mkdir(parents=True, exist_ok=True)
        report_file.write_text("# Sample report\n", encoding="utf-8")

        pub = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--handoff", "public"],
            env=env_tested,
        )
        assert pub.returncode == 0, f"--handoff public install failed: {pub.stdout}"
        assert "Job reports in .handoff/: kept on this PC only (public repository)" in pub.stdout, (
            f"summary missing public handoff line: {pub.stdout}"
        )
        rec_pub = json.loads((proj / RECORD_REL).read_text(encoding="utf-8"))
        assert rec_pub.get("handoff") == "public", f"expected handoff='public' in record: {rec_pub}"
        assert ".handoff/" in read_gitignore_section(), ".gitignore missing .handoff/ for public mode"
        if git_exe:
            leaked_pub = git_handoff_paths()
            assert not leaked_pub, f"git status listed .handoff/ paths in public mode: {leaked_pub}"

        # Upgrade without --handoff keeps the recorded "public" choice.
        keep = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert keep.returncode == 0, f"upgrade without --handoff failed: {keep.stdout}"
        assert "Job reports in .handoff/: kept on this PC only (public repository)" in keep.stdout, (
            f"upgrade did not keep public handoff line: {keep.stdout}"
        )
        rec_keep = json.loads((proj / RECORD_REL).read_text(encoding="utf-8"))
        assert rec_keep.get("handoff") == "public", f"upgrade did not preserve handoff='public': {rec_keep}"
        assert ".handoff/" in read_gitignore_section(), "upgrade dropped .handoff/ from .gitignore"
        if git_exe:
            leaked_keep = git_handoff_paths()
            assert not leaked_keep, f"git status listed .handoff/ paths after upgrade: {leaked_keep}"

        # Switching to --handoff private exposes the report again.
        priv = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--handoff", "private"],
            env=env_tested,
        )
        assert priv.returncode == 0, f"--handoff private switch failed: {priv.stdout}"
        assert "Job reports in .handoff/: pushed with the code (private repository)" in priv.stdout, (
            f"summary missing private handoff line: {priv.stdout}"
        )
        rec_priv = json.loads((proj / RECORD_REL).read_text(encoding="utf-8"))
        assert rec_priv.get("handoff") == "private", f"expected handoff='private' in record: {rec_priv}"
        assert ".handoff/" not in read_gitignore_section(), ".gitignore still had .handoff/ in private mode"
        if git_exe:
            listed_priv = git_handoff_paths()
            assert ".handoff/M1-J1-report.md" in listed_priv, (
                f"git status did not list .handoff/M1-J1-report.md in private mode: {listed_priv}"
            )
            return "public hides .handoff/ from git, upgrade keeps it, and --handoff private shows reports again"
        return "public adds .handoff/ to .gitignore, upgrade keeps it, and --handoff private removes it (no git)"

    # S16: Vercel projects get managed .vercelignore (once, keeps owner lines, exact undo); non-Vercel get none
    def s16() -> str:
        # (a) Project without Vercel files gets no .vercelignore.
        proj_no = tmp_root / "S16 no vercel"
        proj_no.mkdir()
        r_no = run_sub([sys.executable, install_py, str(proj_no), "--skip-venv"], env=env_tested)
        assert r_no.returncode == 0, f"non-Vercel install failed: {r_no.stdout}"
        assert not (proj_no / ".vercelignore").exists(), ".vercelignore created for project without Vercel"
        rec_no = json.loads((proj_no / RECORD_REL).read_text(encoding="utf-8"))
        assert ".vercelignore" not in rec_no.get("sections", []), ".vercelignore recorded without Vercel"

        # (b) Project with vercel.json and no existing .vercelignore: created once, --quick passes, --remove deletes it.
        proj_fresh = tmp_root / "S16 vercel fresh"
        proj_fresh.mkdir()
        (proj_fresh / "vercel.json").write_text('{"version": 2}\n', encoding="utf-8")
        r_f1 = run_sub([sys.executable, install_py, str(proj_fresh), "--skip-venv"], env=env_tested)
        assert r_f1.returncode == 0, f"Vercel fresh install failed: {r_f1.stdout}"
        vi_fresh = proj_fresh / ".vercelignore"
        assert vi_fresh.is_file(), ".vercelignore was not created for vercel.json project"
        vi_txt1 = vi_fresh.read_text(encoding="utf-8")
        assert vi_txt1.count("# antigravity-kit:begin") == 1, ".vercelignore missing begin marker"
        assert vi_txt1.count("# antigravity-kit:end") == 1, ".vercelignore missing end marker"
        for expected_entry in (".handoff/", "docs/ROLES.md", "scripts/watch.py", "scripts/selftest.py"):
            assert expected_entry in vi_txt1, f".vercelignore missing {expected_entry!r}"
        q_fresh = run_sub(
            [sys.executable, str(proj_fresh / "scripts" / "selftest.py"), "--quick"],
            env=env_tested,
        )
        assert q_fresh.returncode == 0, f"--quick failed on Vercel project: {q_fresh.stdout}"

        r_f2 = run_sub([sys.executable, install_py, str(proj_fresh), "--skip-venv"], env=env_tested)
        assert r_f2.returncode == 0, f"Vercel second install failed: {r_f2.stdout}"
        assert vi_fresh.read_text(encoding="utf-8").count("# antigravity-kit:begin") == 1, (
            ".vercelignore section doubled on second run"
        )
        rem_f = run_sub([sys.executable, install_py, str(proj_fresh), "--remove"], env=env_tested)
        assert rem_f.returncode == 0, f"Vercel fresh --remove failed: {rem_f.stdout}"
        assert not vi_fresh.exists(), "kit-created .vercelignore was not deleted by --remove"

        # (c) Project with vercel.json and existing .vercelignore: owner lines kept and restored byte-for-byte.
        proj_own = tmp_root / "S16 vercel own"
        proj_own.mkdir()
        (proj_own / "vercel.json").write_text("{}\n", encoding="utf-8")
        vi_own = proj_own / ".vercelignore"
        vi_own.write_text("my-local-notes/\n*.bak", encoding="utf-8")
        orig_vi_bytes = vi_own.read_bytes()

        r_o1 = run_sub([sys.executable, install_py, str(proj_own), "--skip-venv"], env=env_tested)
        assert r_o1.returncode == 0, f"Vercel existing install failed: {r_o1.stdout}"
        own_txt1 = vi_own.read_text(encoding="utf-8")
        assert own_txt1.startswith("my-local-notes/\n*.bak"), "owner lines in .vercelignore were altered"
        assert own_txt1.count("# antigravity-kit:begin") == 1, "existing .vercelignore section count != 1"

        r_o2 = run_sub([sys.executable, install_py, str(proj_own), "--skip-venv"], env=env_tested)
        assert r_o2.returncode == 0, f"Vercel existing second install failed: {r_o2.stdout}"
        own_txt2 = vi_own.read_text(encoding="utf-8")
        assert own_txt2.count("# antigravity-kit:begin") == 1, "existing .vercelignore doubled on second run"
        assert own_txt2.startswith("my-local-notes/\n*.bak"), "owner lines altered on second run"

        rem_o = run_sub([sys.executable, install_py, str(proj_own), "--remove"], env=env_tested)
        assert rem_o.returncode == 0, f"Vercel existing --remove failed: {rem_o.stdout}"
        assert vi_own.read_bytes() == orig_vi_bytes, (
            "existing .vercelignore was not restored byte-for-byte on --remove"
        )

        # (d) Project with .vercel folder (no vercel.json) also gets .vercelignore.
        proj_dir = tmp_root / "S16 vercel dir"
        (proj_dir / ".vercel").mkdir(parents=True)
        r_d = run_sub([sys.executable, install_py, str(proj_dir), "--skip-venv"], env=env_tested)
        assert r_d.returncode == 0, f".vercel folder install failed: {r_d.stdout}"
        assert (proj_dir / ".vercelignore").is_file(), ".vercelignore not created for .vercel folder project"

        return (
            "vercel.json and .vercel get .vercelignore once, owner lines kept and restored byte-for-byte, "
            "kit-created file deleted on --remove, non-Vercel projects untouched"
        )

    # S17: Report watcher snapshot lists added/changed/deleted files, deletes snapshot, and handles missing/broken snapshot
    def s17() -> str:
        proj = tmp_root / "S17 report snapshot"
        proj.mkdir()
        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"install failed: {ins.stdout} {ins.stderr}"

        watch_py = proj / "scripts" / "watch.py"
        handoff_dir = proj / ".handoff"
        snaps_dir = handoff_dir / "snapshots"

        # Seed tracked files and excluded folders.
        (proj / "keep.txt").write_text("unchanged\n", encoding="utf-8")
        (proj / "to_change.txt").write_text("before\n", encoding="utf-8")
        (proj / "to_delete.txt").write_text("delete me\n", encoding="utf-8")
        excluded_samples = [
            proj / ".git" / "HEAD",
            proj / ".venv" / "pyvenv.cfg",
            proj / ".venv-broken-old" / "old.txt",
            proj / ".tools" / "token.txt",
            proj / "node_modules" / "pkg" / "index.js",
            proj / "__pycache__" / "mod.pyc",
            proj / ".antigravity-kit" / "backup-old" / "old.txt",
            proj / ".antigravity-kit" / "selftest-tmp" / "tmp.txt",
            proj / "antigravity-kit" / ".scenario-tmp" / "tmp.txt",
        ]
        for ex_path in excluded_samples:
            ex_path.parent.mkdir(parents=True, exist_ok=True)
            ex_path.write_text("ignored\n", encoding="utf-8")

        def wait_for_file(target: Path, proc: subprocess.Popen[str], seconds: float = 5.0) -> None:
            deadline = time.monotonic() + seconds
            while not target.is_file() and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)

        def stop_proc(proc: subprocess.Popen[str]) -> None:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)

        # (a) Add one file, change one, delete one (plus changes in excluded folders) -> 3 lines shown, snapshot deleted.
        snap1 = snaps_dir / "M1-J1.json"
        p1 = subprocess.Popen(
            [sys.executable, str(watch_py), "report", "M1-J1", "--minutes", "0.5", "--poll", "0.2"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            wait_for_file(snap1, p1)
            assert p1.poll() is None and snap1.is_file(), "report watcher did not create M1-J1.json snapshot"
            snap_data = json.loads(snap1.read_text(encoding="utf-8"))
            snap_files = snap_data.get("files", {})
            assert "keep.txt" in snap_files and "to_change.txt" in snap_files and "to_delete.txt" in snap_files, (
                f"expected tracked files missing from snapshot: {list(snap_files)}"
            )
            assert "size" in snap_files["keep.txt"] and "sha256" in snap_files["keep.txt"], (
                f"snapshot entry missing size/sha256: {snap_files['keep.txt']}"
            )
            for forbidden_prefix in (
                ".git/", ".venv/", ".venv-broken-old/", ".tools/", "node_modules/",
                "__pycache__/", ".handoff/", ".antigravity-kit/backup-old/",
                ".antigravity-kit/selftest-tmp/", "antigravity-kit/.scenario-tmp/",
            ):
                assert not any(k.startswith(forbidden_prefix) for k in snap_files), (
                    f"excluded folder {forbidden_prefix!r} appeared in snapshot"
                )

            (proj / "added file.txt").write_text("brand new\n", encoding="utf-8")
            (proj / "to_change.txt").write_text("after\n", encoding="utf-8")
            (proj / "to_delete.txt").unlink()
            (proj / ".tools" / "token.txt").write_text("changed ignored\n", encoding="utf-8")
            (proj / "__pycache__" / "extra.pyc").write_text("ignored\n", encoding="utf-8")
            (proj / "antigravity-kit" / ".scenario-tmp" / "extra.txt").write_text("ignored\n", encoding="utf-8")
            (handoff_dir / "M1-J1-report.md").write_text("# Report M1-J1\n", encoding="utf-8")

            out1, err1 = p1.communicate(timeout=15)
            assert p1.returncode == 0, f"M1-J1 report watcher failed ({p1.returncode}): {out1} {err1}"
            assert "REPORT READY: M1-J1" in out1, f"missing REPORT READY: {out1}"
            assert "Files changed by this job:" in out1, f"missing changed-files heading: {out1}"
            assert "added: added file.txt" in out1, f"missing added line: {out1}"
            assert "changed: to_change.txt" in out1, f"missing changed line: {out1}"
            assert "deleted: to_delete.txt" in out1, f"missing deleted line: {out1}"
            assert (
                "keep.txt" not in out1
                and ".tools" not in out1
                and "__pycache__" not in out1
                and ".scenario-tmp" not in out1
            ), f"unchanged or excluded file appeared in diff: {out1}"
            assert not snap1.exists(), "snapshot M1-J1.json was not deleted after REPORT READY"
        finally:
            stop_proc(p1)

        # (b) No file changes -> "Files changed by this job: none" and snapshot deleted.
        snap2 = snaps_dir / "M1-J2.json"
        p2 = subprocess.Popen(
            [sys.executable, str(watch_py), "report", "M1-J2", "--minutes", "0.5", "--poll", "0.2"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            wait_for_file(snap2, p2)
            assert p2.poll() is None and snap2.is_file(), "report watcher did not create M1-J2.json snapshot"
            (handoff_dir / "M1-J2-report.md").write_text("# Report M1-J2\n", encoding="utf-8")
            out2, err2 = p2.communicate(timeout=15)
            assert p2.returncode == 0, f"M1-J2 report watcher failed ({p2.returncode}): {out2} {err2}"
            assert "Files changed by this job: none" in out2, f"expected 'none' summary: {out2}"
            assert not snap2.exists(), "snapshot M1-J2.json was not deleted after REPORT READY"
        finally:
            stop_proc(p2)

        # (c) NO REPORT keeps the snapshot.
        snap3 = snaps_dir / "M1-J3.json"
        p3 = run_sub([sys.executable, str(watch_py), "report", "M1-J3", "--minutes", "0.01", "--poll", "0.1"])
        assert p3.returncode == 1 and "NO REPORT" in p3.stdout, f"expected NO REPORT exit 1: {p3.returncode} {p3.stdout}"
        assert snap3.is_file(), "snapshot M1-J3.json was not kept on NO REPORT"

        # (d) Missing snapshot -> "Files changed by this job: unknown (no snapshot)" without failing.
        snap4 = snaps_dir / "M1-J4.json"
        p4 = subprocess.Popen(
            [sys.executable, str(watch_py), "report", "M1-J4", "--minutes", "0.5", "--poll", "0.2"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            wait_for_file(snap4, p4)
            assert p4.poll() is None and snap4.is_file(), "report watcher did not create M1-J4.json snapshot"
            snap4.unlink()
            (handoff_dir / "M1-J4-report.md").write_text("# Report M1-J4\n", encoding="utf-8")
            out4, err4 = p4.communicate(timeout=15)
            assert p4.returncode == 0, f"missing-snapshot watcher failed ({p4.returncode}): {out4} {err4}"
            assert "REPORT READY: M1-J4" in out4, f"missing REPORT READY for M1-J4: {out4}"
            assert "Files changed by this job: unknown (no snapshot)" in out4, (
                f"missing unknown-snapshot line: {out4}"
            )
            assert "Traceback" not in (out4 + err4), f"unexpected Traceback on missing snapshot: {err4}"
        finally:
            stop_proc(p4)

        # (e) Broken snapshot JSON -> "Files changed by this job: unknown (no snapshot)" without failing.
        snap5 = snaps_dir / "M1-J5.json"
        p5 = subprocess.Popen(
            [sys.executable, str(watch_py), "report", "M1-J5", "--minutes", "0.5", "--poll", "0.2"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            wait_for_file(snap5, p5)
            assert p5.poll() is None and snap5.is_file(), "report watcher did not create M1-J5.json snapshot"
            snap5.write_text("{broken json", encoding="utf-8")
            (handoff_dir / "M1-J5-report.md").write_text("# Report M1-J5\n", encoding="utf-8")
            out5, err5 = p5.communicate(timeout=15)
            assert p5.returncode == 0, f"broken-snapshot watcher failed ({p5.returncode}): {out5} {err5}"
            assert "REPORT READY: M1-J5" in out5, f"missing REPORT READY for M1-J5: {out5}"
            assert "Files changed by this job: unknown (no snapshot)" in out5, (
                f"missing unknown-snapshot line on broken JSON: {out5}"
            )
            assert "Traceback" not in (out5 + err5), f"unexpected Traceback on broken snapshot: {err5}"
            assert not snap5.exists(), "broken snapshot M1-J5.json was not cleaned up"
        finally:
            stop_proc(p5)

        return (
            "report watcher lists added/changed/deleted files (skipping ignored folders), "
            "deletes snapshot on REPORT READY, keeps it on NO REPORT, and handles missing/broken snapshots"
        )

    # S18: Push check catches private words (file, message, author), fake secrets, forbidden .env,
    # respects upstream after push, and warns when private-words list is missing.
    def s18() -> str:
        git_exe = shutil.which("git")
        if not git_exe:
            return "skipped (git not found on this PC)"

        proj = tmp_root / "S18 push check"
        proj.mkdir()
        init_res = run_sub([git_exe, "init"], cwd=proj)
        assert init_res.returncode == 0, f"git init failed: {init_res.stdout} {init_res.stderr}"
        assert run_sub([git_exe, "config", "user.name", "Test Owner"], cwd=proj).returncode == 0
        assert run_sub([git_exe, "config", "user.email", "owner@example.invalid"], cwd=proj).returncode == 0

        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"install failed: {ins.stdout} {ins.stderr}"

        pushcheck_py = proj / "scripts" / "pushcheck.py"
        assert pushcheck_py.is_file(), "pushcheck.py was not installed"

        words_file = proj / ".antigravity-kit" / "private-words.txt"
        word_one = "Private" + "AlphaWord"
        word_two = "Private" + "BetaWord"
        words_file.write_text(
            f"# Private words for S18\n\n{word_one}\n{word_two}\n",
            encoding="utf-8",
        )

        def git(*gargs: str, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
            res = run_sub([git_exe, *gargs], cwd=proj, env=env_extra)
            assert res.returncode == 0, f"git {' '.join(gargs)} failed: {res.stdout} {res.stderr}"
            return res

        def run_pc(*pargs: str) -> subprocess.CompletedProcess[str]:
            return run_sub([sys.executable, str(pushcheck_py), *pargs])

        # (a) Clean commit passes (including pushcheck.py itself).
        (proj / "hello.txt").write_text("Hello world\n", encoding="utf-8")
        git("add", "hello.txt", "scripts/pushcheck.py")
        git("commit", "-m", "Add greeting and pushcheck")
        pc_clean = run_pc()
        assert pc_clean.returncode == 0 and "RESULT: PASS" in pc_clean.stdout, (
            f"clean commit failed pushcheck: exit={pc_clean.returncode} out={pc_clean.stdout} err={pc_clean.stderr}"
        )

        # Push initial clean commit to a throw-away bare remote folder so we have an upstream.
        remote_dir = tmp_root / "S18 remote.git"
        remote_dir.mkdir()
        assert run_sub([git_exe, "init", "--bare"], cwd=remote_dir).returncode == 0
        git("remote", "add", "origin", str(remote_dir))
        used_ref_fallback = False

        def push_to_remote(*, set_upstream: bool) -> None:
            nonlocal used_ref_fallback
            args = ["push", "-u", "origin", "HEAD"] if set_upstream else ["push", "origin", "HEAD"]
            res = run_sub([git_exe, *args], cwd=proj)
            if res.returncode == 0:
                return
            combined = res.stdout + "\n" + res.stderr
            # Local git push on Windows spawns MSYS2 sh.exe, which restricted sandboxes block with 0xC0000022.
            if "NtCreateDirectoryObject" in combined and "0xC0000022" in combined:
                used_ref_fallback = True
                branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
                head_sha = git("rev-parse", "HEAD").stdout.strip()
                git("update-ref", f"refs/remotes/origin/{branch}", head_sha)
                if set_upstream:
                    git("branch", f"--set-upstream-to=origin/{branch}")
                return
            assert False, f"git {' '.join(args)} failed: {res.stdout} {res.stderr}"

        push_to_remote(set_upstream=True)

        # (b) Private word in a file fails without printing the word.
        (proj / "notes.txt").write_text(f"Line 1\nHas {word_one.lower()} inside\n", encoding="utf-8")
        git("add", "notes.txt")
        git("commit", "-m", "Add notes")
        pc_file = run_pc()
        combined_file = pc_file.stdout + "\n" + pc_file.stderr
        assert pc_file.returncode == 1 and "RESULT: FAIL" in pc_file.stdout, (
            f"expected FAIL for private word in file: exit={pc_file.returncode} out={pc_file.stdout}"
        )
        assert "notes.txt line 2: private word 1" in pc_file.stdout, f"missing expected FAIL line: {pc_file.stdout}"
        assert word_one.lower() not in combined_file.lower(), f"private word leaked in output: {combined_file}"

        # (c) Private word in commit message fails without printing the word.
        git("reset", "--hard", "@{upstream}")
        (proj / "msg.txt").write_text("Clean file\n", encoding="utf-8")
        git("add", "msg.txt")
        git("commit", "-m", f"Update for {word_two}")
        pc_msg = run_pc()
        combined_msg = pc_msg.stdout + "\n" + pc_msg.stderr
        assert pc_msg.returncode == 1 and "RESULT: FAIL" in pc_msg.stdout, (
            f"expected FAIL for private word in message: exit={pc_msg.returncode} out={pc_msg.stdout}"
        )
        assert "commit message line 1: private word 2" in pc_msg.stdout, (
            f"missing commit message FAIL line: {pc_msg.stdout}"
        )
        assert word_two.lower() not in combined_msg.lower(), f"private word leaked in output: {combined_msg}"

        # (d) Private word in author name fails without printing the word.
        git("reset", "--hard", "@{upstream}")
        (proj / "author.txt").write_text("Clean file\n", encoding="utf-8")
        git("add", "author.txt")
        git("commit", "-m", "Clean message", env_extra={"GIT_AUTHOR_NAME": f"{word_one} Person"})
        pc_auth = run_pc()
        combined_auth = pc_auth.stdout + "\n" + pc_auth.stderr
        assert pc_auth.returncode == 1 and "RESULT: FAIL" in pc_auth.stdout, (
            f"expected FAIL for private word in author name: exit={pc_auth.returncode} out={pc_auth.stdout}"
        )
        assert "author name: private word 1" in pc_auth.stdout, f"missing author name FAIL line: {pc_auth.stdout}"
        assert word_one.lower() not in combined_auth.lower(), f"private word leaked in output: {combined_auth}"

        # (e) Fake token fails without printing the token.
        git("reset", "--hard", "@{upstream}")
        fake_tok = "ghp_" + "AbCdEf1234567890GhIjKl1234567890MnOp"
        (proj / "config.js").write_text(f"const token = '{fake_tok}';\n", encoding="utf-8")
        git("add", "config.js")
        git("commit", "-m", "Add config")
        pc_tok = run_pc()
        combined_tok = pc_tok.stdout + "\n" + pc_tok.stderr
        assert pc_tok.returncode == 1 and "RESULT: FAIL" in pc_tok.stdout, (
            f"expected FAIL for fake token: exit={pc_tok.returncode} out={pc_tok.stdout}"
        )
        assert "config.js line 1: GitHub token" in pc_tok.stdout, f"missing GitHub token FAIL line: {pc_tok.stdout}"
        assert fake_tok not in combined_tok, f"fake token leaked in output: {combined_tok}"

        # (f) Tracked .env fails.
        git("reset", "--hard", "@{upstream}")
        (proj / ".env").write_text("MODE=test\n", encoding="utf-8")
        git("add", "-f", ".env")
        git("commit", "-m", "Add env file")
        pc_env = run_pc()
        assert pc_env.returncode == 1 and "RESULT: FAIL" in pc_env.stdout, (
            f"expected FAIL for tracked .env: exit={pc_env.returncode} out={pc_env.stdout}"
        )
        assert ".env:" in pc_env.stdout, f"missing .env FAIL line: {pc_env.stdout}"

        # (g) After pushing to the remote, only new commits are checked (while --all still sees older ones).
        push_to_remote(set_upstream=False)
        (proj / "after.txt").write_text("Clean follow-up\n", encoding="utf-8")
        git("add", "after.txt")
        git("commit", "-m", "Clean follow-up")
        pc_after = run_pc()
        assert pc_after.returncode == 0 and "RESULT: PASS" in pc_after.stdout, (
            f"expected PASS for clean commit after push: exit={pc_after.returncode} out={pc_after.stdout}"
        )
        pc_all = run_pc("--all")
        assert pc_all.returncode == 1 and "RESULT: FAIL" in pc_all.stdout, (
            f"expected --all to catch already-pushed .env: exit={pc_all.returncode} out={pc_all.stdout}"
        )

        # (h) New branch without upstream: old already-pushed private word does not block a clean new commit.
        # Push a commit containing a private word onto the main branch first.
        (proj / "old_pushed.txt").write_text(f"Already pushed {word_one}\n", encoding="utf-8")
        git("add", "old_pushed.txt")
        git("commit", "-m", "Old pushed commit with private word")
        push_to_remote(set_upstream=False)

        git("checkout", "-b", "new-branch-no-upstream")
        (proj / "branch_clean.txt").write_text("Clean work on new branch\n", encoding="utf-8")
        git("add", "branch_clean.txt")
        git("commit", "-m", "Clean commit on new branch")
        pc_new_branch = run_pc()
        assert pc_new_branch.returncode == 0 and "RESULT: PASS" in pc_new_branch.stdout, (
            f"new branch without upstream failed on old pushed history: "
            f"exit={pc_new_branch.returncode} out={pc_new_branch.stdout}"
        )
        assert "Checked 1 commit(s) not yet on GitHub (new branch)." in pc_new_branch.stdout, (
            f"missing new-branch scope line: {pc_new_branch.stdout}"
        )

        # (i) Private word in a file name fails without printing the word.
        bad_filename = f"notes-{word_one}.md"
        (proj / bad_filename).write_text("Completely clean file body\n", encoding="utf-8")
        git("add", bad_filename)
        git("commit", "-m", "Add note file")
        pc_fname = run_pc()
        combined_fname = pc_fname.stdout + "\n" + pc_fname.stderr
        assert pc_fname.returncode == 1 and "RESULT: FAIL" in pc_fname.stdout, (
            f"expected FAIL for private word in file name: exit={pc_fname.returncode} out={pc_fname.stdout}"
        )
        assert "file name notes-***.md: private word 1" in pc_fname.stdout, (
            f"missing masked file-name FAIL line: {pc_fname.stdout}"
        )
        assert word_one.lower() not in combined_fname.lower(), (
            f"private word leaked via file name: {combined_fname}"
        )

        # (j) Non-English file name with a finding works (no traceback) when piped with cp1252 default.
        git("reset", "--hard", "HEAD~1")
        non_english_name = "отчёт-日本語.txt"
        (proj / non_english_name).write_text(f"Contains {word_two}\n", encoding="utf-8")
        git("add", non_english_name)
        git("commit", "-m", "Add non-English filename")
        cp1252_env = os.environ.copy()
        cp1252_env.pop("PYTHONIOENCODING", None)
        cp1252_env["PYTHONUTF8"] = "0"
        pc_unicode = subprocess.run(
            [sys.executable, str(pushcheck_py)],
            env=cp1252_env,
            capture_output=True,
            timeout=30,
            check=False,
        )
        uni_out = pc_unicode.stdout.decode("utf-8", errors="replace")
        uni_err = pc_unicode.stderr.decode("utf-8", errors="replace")
        uni_combined = uni_out + "\n" + uni_err
        assert pc_unicode.returncode == 1 and "RESULT: FAIL" in uni_out, (
            f"non-English filename check failed: exit={pc_unicode.returncode} out={uni_out!r} err={uni_err!r}"
        )
        assert "Traceback" not in uni_combined and "UnicodeEncodeError" not in uni_combined, (
            f"unexpected encoding crash on non-English filename: {uni_combined!r}"
        )
        assert non_english_name in uni_out and "private word 2" in uni_out, (
            f"expected non-English filename and finding in output: {uni_out!r}"
        )
        assert word_two.lower() not in uni_combined.lower(), (
            f"private word leaked in non-English output: {uni_combined!r}"
        )

        # (k) Missing private-words list gives the expected WARN and still passes on clean commits.
        git("reset", "--hard", "HEAD~1")
        words_file.unlink()
        pc_nowords = run_pc()
        assert pc_nowords.returncode == 0 and "RESULT: PASS" in pc_nowords.stdout, (
            f"expected PASS with missing private-words list: exit={pc_nowords.returncode} out={pc_nowords.stdout}"
        )
        assert (
            "WARN: no private-words list (.antigravity-kit/private-words.txt); only secrets were checked"
            in pc_nowords.stdout
        ), f"missing expected WARN line: {pc_nowords.stdout}"

        # (l) Speed check: 60 commits (3 files each) with --all completes in under 15 s.
        fi_lines: list[str] = []
        for idx in range(1, 61):
            msg = f"Speed commit {idx}\n"
            fi_lines.append("commit refs/heads/speed-bench")
            fi_lines.append(f"mark :{idx}")
            fi_lines.append(f"author Test Owner <owner@example.invalid> {1700000000 + idx} +0000")
            fi_lines.append(f"committer Test Owner <owner@example.invalid> {1700000000 + idx} +0000")
            fi_lines.append(f"data {len(msg.encode('utf-8'))}")
            fi_lines.append(msg.rstrip("\n"))
            if idx > 1:
                fi_lines.append(f"from :{idx - 1}")
            for fnum in (1, 2, 3):
                body = f"commit {idx} file {fnum} clean text\n"
                fi_lines.append(f"M 100644 inline speed/file_{fnum}.txt")
                fi_lines.append(f"data {len(body.encode('utf-8'))}")
                fi_lines.append(body.rstrip("\n"))
        fi_input = ("\n".join(fi_lines) + "\n").encode("utf-8")
        fi_res = subprocess.run(
            [git_exe, "fast-import", "--quiet"],
            cwd=str(proj),
            input=fi_input,
            capture_output=True,
            timeout=60,
            check=False,
        )
        assert fi_res.returncode == 0, f"git fast-import failed: {fi_res.stderr.decode('utf-8', errors='replace')}"

        t0 = time.monotonic()
        pc_speed = run_pc("--all")
        speed_elapsed = time.monotonic() - t0
        assert pc_speed.returncode == 1 and "RESULT: FAIL" in pc_speed.stdout, (
            f"speed --all run unexpected result: exit={pc_speed.returncode} out={pc_speed.stdout}"
        )
        assert speed_elapsed < 15.0, f"--all on 60+ commits took {speed_elapsed:.2f}s (must be under 15.0s)"

        suffix = " (updated origin tracking ref directly; sandbox blocked sh.exe)" if used_ref_fallback else ""
        return (
            "clean commit passes; private words (file/message/author/filename), fake token and .env fail "
            f"without leaking; new branch skips pushed history; non-English UTF-8 OK; "
            f"60+ commits --all in {speed_elapsed:.2f}s; missing list warns{suffix}"
        )

    # S19: webcheck.py --help works without Playwright, and missing Playwright prints the plain exit-2 message.
    def s19() -> str:
        webcheck_py = kit_dir / "template" / "scripts" / "webcheck.py"
        assert webcheck_py.is_file(), "template/scripts/webcheck.py is missing"

        res_help = run_sub([sys.executable, str(webcheck_py), "--help"])
        combined_help = res_help.stdout + "\n" + res_help.stderr
        assert res_help.returncode == 0, f"webcheck.py --help failed ({res_help.returncode}): {combined_help}"
        assert "Traceback" not in combined_help, f"unexpected Traceback in --help: {combined_help}"
        for opt in ("--pages", "--hidden", "--shots", "--wait-login"):
            assert opt in res_help.stdout, f"webcheck.py --help missing {opt}: {res_help.stdout}"

        if importlib.util.find_spec("playwright") is not None:
            return "--help works with all options (Playwright is installed in this Python; skipped missing-Playwright check)"

        res_missing = run_sub([sys.executable, str(webcheck_py), "https://example.invalid"])
        combined_missing = res_missing.stdout + "\n" + res_missing.stderr
        expected_msg = (
            "Playwright is not installed in .venv. "
            "Ask Claude Code to add the web check (installer option --web)."
        )
        assert res_missing.returncode == 2, (
            f"expected exit 2 without Playwright, got {res_missing.returncode}: {combined_missing}"
        )
        assert expected_msg in res_missing.stdout, (
            f"missing expected Playwright message: {res_missing.stdout!r}"
        )
        assert "Traceback" not in combined_missing, f"unexpected Traceback without Playwright: {combined_missing}"
        return "--help works with all options; missing Playwright prints the plain exit-2 message with no traceback"

    # S20: Vercel warning lists exposed docs/ and tests/, disappears once added to .vercelignore,
    # never appears on non-Vercel projects, and .vercelignore includes .tools/ and .env.
    def s20() -> str:
        proj = tmp_root / "S20 vercel warning"
        (proj / "docs").mkdir(parents=True)
        (proj / "tests").mkdir(parents=True)
        (proj / "vercel.json").write_text('{"cleanUrls": true}\n', encoding="utf-8")
        (proj / "docs" / "notes.md").write_text("Project docs\n", encoding="utf-8")
        (proj / "tests" / "test_app.py").write_text("# test\n", encoding="utf-8")

        heading = "Vercel may show these project files on your website:"
        hint_line = "Website project: add --web to get the web check (Playwright)."

        dry1 = run_sub([sys.executable, install_py, str(proj), "--skip-venv", "--dry-run"], env=env_tested)
        assert dry1.returncode == 0, f"S20 preview failed: {dry1.stdout}"
        assert heading in dry1.stdout and "docs/" in dry1.stdout and "tests/" in dry1.stdout, (
            f"S20 preview missing Vercel warning for docs/ and tests/: {dry1.stdout}"
        )
        assert hint_line in dry1.stdout, f"S20 preview missing --web hint line: {dry1.stdout}"

        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S20 install failed: {ins.stdout}"
        assert heading in ins.stdout and "docs/" in ins.stdout and "tests/" in ins.stdout, (
            f"S20 summary missing Vercel warning for docs/ and tests/: {ins.stdout}"
        )
        vi_path = proj / ".vercelignore"
        vi_text = vi_path.read_text(encoding="utf-8")
        for req_entry in (".tools/", ".env", ".env.*"):
            assert req_entry in vi_text.splitlines(), f".vercelignore missing {req_entry!r}: {vi_text}"

        st = str(proj / "scripts" / "selftest.py")
        q1 = run_sub([sys.executable, st, "--quick"], env=env_tested)
        assert q1.returncode == 0, f"S20 --quick failed: {q1.stdout}"
        warn_lines = [ln for ln in q1.stdout.splitlines() if ln.startswith("WARN:")]
        assert any(heading in ln and "docs/" in ln and "tests/" in ln for ln in warn_lines), (
            f"S20 --quick missing Vercel WARN line: {q1.stdout}"
        )

        # After adding docs/ and tests/ below the kit's section in .vercelignore, the warning disappears.
        vi_path.write_text(vi_text.rstrip("\r\n") + "\ndocs/\ntests/\n", encoding="utf-8")
        dry2 = run_sub([sys.executable, install_py, str(proj), "--skip-venv", "--dry-run"], env=env_tested)
        assert dry2.returncode == 0 and heading not in dry2.stdout, (
            f"S20 preview still showed Vercel warning after ignoring: {dry2.stdout}"
        )
        q2 = run_sub([sys.executable, st, "--quick"], env=env_tested)
        assert q2.returncode == 0 and heading not in q2.stdout, (
            f"S20 --quick still showed Vercel WARN after ignoring: {q2.stdout}"
        )

        # Non-Vercel project with docs/ and tests/ gets no Vercel warning and no --web hint.
        proj_no = tmp_root / "S20 no vercel"
        (proj_no / "docs").mkdir(parents=True)
        (proj_no / "tests").mkdir(parents=True)
        (proj_no / "docs" / "notes.md").write_text("Project docs\n", encoding="utf-8")
        (proj_no / "tests" / "test_app.py").write_text("# test\n", encoding="utf-8")
        dry_no = run_sub([sys.executable, install_py, str(proj_no), "--skip-venv", "--dry-run"], env=env_tested)
        assert dry_no.returncode == 0 and heading not in dry_no.stdout and hint_line not in dry_no.stdout, (
            f"S20 non-Vercel preview showed unexpected Vercel lines: {dry_no.stdout}"
        )
        ins_no = run_sub([sys.executable, install_py, str(proj_no), "--skip-venv"], env=env_tested)
        assert ins_no.returncode == 0 and heading not in ins_no.stdout, (
            f"S20 non-Vercel install showed unexpected Vercel warning: {ins_no.stdout}"
        )
        q_no = run_sub(
            [sys.executable, str(proj_no / "scripts" / "selftest.py"), "--quick"],
            env=env_tested,
        )
        assert q_no.returncode == 0 and heading not in q_no.stdout, (
            f"S20 non-Vercel --quick showed unexpected Vercel WARN: {q_no.stdout}"
        )
        return (
            "Vercel project warns on docs/ and tests/ (preview, summary, --quick) until added to .vercelignore; "
            ".vercelignore has .tools/ and .env; non-Vercel project gets no warning"
        )

    # S21: --web --skip-venv copies webcheck.py and records "web": true, kept on upgrade without --web,
    # omitted without --web, pushcheck.py always installed, --remove cleans up webcheck.py.
    def s21() -> str:
        # (a) Without --web: pushcheck.py is installed, webcheck.py is not.
        proj_plain = tmp_root / "S21 without web"
        proj_plain.mkdir()
        r_plain = run_sub([sys.executable, install_py, str(proj_plain), "--skip-venv"], env=env_tested)
        assert r_plain.returncode == 0, f"S21 plain install failed: {r_plain.stdout}"
        assert (proj_plain / "scripts" / "pushcheck.py").is_file(), "pushcheck.py missing without --web"
        assert not (proj_plain / "scripts" / "webcheck.py").exists(), "webcheck.py should not be copied without --web"
        rec_plain = json.loads((proj_plain / RECORD_REL).read_text(encoding="utf-8"))
        assert not rec_plain.get("web"), f"unexpected web flag without --web: {rec_plain}"

        # (b) With --web --skip-venv: copies webcheck.py, skips pip, records "web": true.
        proj_web = tmp_root / "S21 with web"
        proj_web.mkdir()
        (proj_web / "vercel.json").write_text('{"cleanUrls": true}\n', encoding="utf-8")

        dry_web = run_sub(
            [sys.executable, install_py, str(proj_web), "--web", "--skip-venv", "--dry-run"],
            env=env_tested,
        )
        assert dry_web.returncode == 0, f"S21 --web preview failed: {dry_web.stdout}"
        assert "scripts/webcheck.py" in dry_web.stdout, f"S21 preview missing scripts/webcheck.py: {dry_web.stdout}"
        assert "add --web" not in dry_web.stdout, f"S21 preview showed add --web hint despite --web: {dry_web.stdout}"

        r_web = run_sub([sys.executable, install_py, str(proj_web), "--web", "--skip-venv"], env=env_tested)
        assert r_web.returncode == 0, f"S21 --web install failed: {r_web.stdout}"
        assert (proj_web / "scripts" / "webcheck.py").is_file(), "webcheck.py not copied with --web"
        assert (proj_web / "scripts" / "pushcheck.py").is_file(), "pushcheck.py missing with --web"
        assert "skipped pip install" in r_web.stdout.lower(), f"S21 did not note skipped pip install: {r_web.stdout}"
        rec_web = json.loads((proj_web / RECORD_REL).read_text(encoding="utf-8"))
        assert rec_web.get("web") is True, f"expected 'web': true in installed.json: {rec_web}"

        q_web = run_sub([sys.executable, str(proj_web / "scripts" / "selftest.py"), "--quick"], env=env_tested)
        assert q_web.returncode == 0, f"S21 --quick failed: {q_web.stdout}"

        # (c) Upgrade without --web keeps webcheck.py and "web": true.
        r_upg = run_sub([sys.executable, install_py, str(proj_web), "--skip-venv"], env=env_tested)
        assert r_upg.returncode == 0, f"S21 upgrade without --web failed: {r_upg.stdout}"
        assert (proj_web / "scripts" / "webcheck.py").is_file(), "upgrade without --web removed webcheck.py"
        rec_upg = json.loads((proj_web / RECORD_REL).read_text(encoding="utf-8"))
        assert rec_upg.get("web") is True, f"upgrade without --web dropped 'web': true: {rec_upg}"

        # (d) --remove deletes webcheck.py cleanly.
        r_rem = run_sub([sys.executable, install_py, str(proj_web), "--remove"], env=env_tested)
        assert r_rem.returncode == 0, f"S21 --remove failed: {r_rem.stdout}"
        assert not (proj_web / "scripts" / "webcheck.py").exists(), "--remove left webcheck.py behind"
        assert not (proj_web / "scripts" / "pushcheck.py").exists(), "--remove left pushcheck.py behind"

        return (
            "--web --skip-venv copies webcheck.py and records web=true; upgrade keeps it; "
            "without --web omits webcheck.py; pushcheck.py always copied; --remove removes both"
        )

    # S22: Early warning when a private word is part of git user.name, user.email, or GitHub origin account name.
    def s22() -> str:
        git_exe = shutil.which("git")
        if not git_exe:
            return "skipped (git not found on this PC)"

        proj = tmp_root / "S22 identity warn"
        proj.mkdir()
        init_res = run_sub([git_exe, "init"], cwd=proj)
        assert init_res.returncode == 0, f"git init failed: {init_res.stdout} {init_res.stderr}"

        ident_word = "Ident" + "SampleName"
        account_word = "Acct" + "HandleOnly"
        other_word = "Other" + "UnrelatedWord"
        user_name = f"{ident_word} Dev"
        user_email = f"12345+{ident_word.lower()}@users.noreply.github.com"
        remote_https = f"https://github.com/{account_word}/demo-repo.git"
        remote_ssh = f"git@github.com:{account_word}/demo-repo.git"

        def git(*gargs: str) -> subprocess.CompletedProcess[str]:
            res = run_sub([git_exe, *gargs], cwd=proj)
            assert res.returncode == 0, f"git {' '.join(gargs)} failed: {res.stdout} {res.stderr}"
            return res

        git("config", "user.name", user_name)
        git("config", "user.email", user_email)
        git("remote", "add", "origin", remote_https)

        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S22 install failed: {ins.stdout} {ins.stderr}"

        (proj / "hello.txt").write_text("Hello world\n", encoding="utf-8")
        git("add", "hello.txt")
        git("commit", "-m", "Initial commit")

        pushcheck_py = str(proj / "scripts" / "pushcheck.py")
        selftest_py = str(proj / "scripts" / "selftest.py")
        words_file = proj / PRIVATE_WORDS_REL

        def warn_line(num: int) -> str:
            return (
                f"WARN: private word {num} is part of your GitHub user name (public anyway). "
                "Remove it from the list, or every push will fail."
            )

        secrets_to_hide = (ident_word, account_word, other_word, user_name, user_email, remote_https, remote_ssh)

        def assert_no_leak(out: str, err: str, label: str) -> None:
            combined = (out + "\n" + err).lower()
            for item in secrets_to_hide:
                assert item.lower() not in combined, f"S22 ({label}) leaked secret/identity in output: {out}\n{err}"

        # (a) Word 1 in user.name + noreply email, word 2 only in HTTPS remote account, word 3 unrelated.
        words_file.write_text(
            f"# S22 private words\n\n{ident_word}\n{account_word}\n{other_word}\n",
            encoding="utf-8",
        )
        pc1 = run_sub([sys.executable, pushcheck_py])
        assert_no_leak(pc1.stdout, pc1.stderr, "pushcheck https")
        pc1_lines = pc1.stdout.splitlines()
        assert pc1_lines.count(warn_line(1)) == 1, f"expected word 1 WARN once in pushcheck: {pc1.stdout}"
        assert pc1_lines.count(warn_line(2)) == 1, f"expected word 2 WARN once in pushcheck: {pc1.stdout}"
        assert warn_line(3) not in pc1_lines, f"unexpected word 3 WARN in pushcheck: {pc1.stdout}"
        assert pc1.returncode == 1 and "RESULT: FAIL" in pc1.stdout, (
            f"pushcheck should still FAIL commit check (no allow-list): exit={pc1.returncode} out={pc1.stdout}"
        )

        q1 = run_sub([sys.executable, selftest_py, "--quick"], env=env_tested)
        assert_no_leak(q1.stdout, q1.stderr, "quick https")
        assert q1.returncode == 0, f"S22 --quick failed: {q1.stdout}"
        q1_lines = q1.stdout.splitlines()
        assert q1_lines.count(warn_line(1)) == 1, f"expected word 1 WARN once in --quick: {q1.stdout}"
        assert q1_lines.count(warn_line(2)) == 1, f"expected word 2 WARN once in --quick: {q1.stdout}"
        assert warn_line(3) not in q1_lines, f"unexpected word 3 WARN in --quick: {q1.stdout}"

        # (b) SSH remote format (git@github.com:<account>/...) with only remote account word + unrelated word.
        git("remote", "set-url", "origin", remote_ssh)
        words_file.write_text(f"{account_word}\n{other_word}\n", encoding="utf-8")
        pc2 = run_sub([sys.executable, pushcheck_py])
        assert_no_leak(pc2.stdout, pc2.stderr, "pushcheck ssh")
        pc2_lines = pc2.stdout.splitlines()
        assert pc2_lines.count(warn_line(1)) == 1, f"expected SSH account WARN once in pushcheck: {pc2.stdout}"
        assert warn_line(2) not in pc2_lines, f"unexpected word 2 WARN in pushcheck ssh: {pc2.stdout}"
        assert pc2.returncode == 0 and "RESULT: PASS" in pc2.stdout, (
            f"expected PASS when commit itself has no private words: exit={pc2.returncode} out={pc2.stdout}"
        )

        q2 = run_sub([sys.executable, selftest_py, "--quick"], env=env_tested)
        assert_no_leak(q2.stdout, q2.stderr, "quick ssh")
        assert q2.returncode == 0, f"S22 --quick ssh failed: {q2.stdout}"
        q2_lines = q2.stdout.splitlines()
        assert q2_lines.count(warn_line(1)) == 1, f"expected SSH account WARN once in --quick: {q2.stdout}"
        assert warn_line(2) not in q2_lines, f"unexpected word 2 WARN in --quick ssh: {q2.stdout}"

        # (c) Only an unrelated word -> no identity WARN in either pushcheck or --quick.
        words_file.write_text(f"{other_word}\n", encoding="utf-8")
        pc3 = run_sub([sys.executable, pushcheck_py])
        assert_no_leak(pc3.stdout, pc3.stderr, "pushcheck unrelated")
        assert pc3.returncode == 0 and "RESULT: PASS" in pc3.stdout, f"expected PASS: {pc3.stdout}"
        assert "part of your GitHub user name" not in pc3.stdout, f"unexpected WARN for unrelated word: {pc3.stdout}"

        q3 = run_sub([sys.executable, selftest_py, "--quick"], env=env_tested)
        assert_no_leak(q3.stdout, q3.stderr, "quick unrelated")
        assert q3.returncode == 0, f"S22 --quick unrelated failed: {q3.stdout}"
        assert "part of your GitHub user name" not in q3.stdout, f"unexpected --quick WARN: {q3.stdout}"

        # (d) No private-words file -> pushcheck gives unchanged missing-list WARN, --quick prints nothing about it.
        words_file.unlink()
        pc4 = run_sub([sys.executable, pushcheck_py])
        assert_no_leak(pc4.stdout, pc4.stderr, "pushcheck no file")
        assert pc4.returncode == 0 and "RESULT: PASS" in pc4.stdout, f"expected PASS without words file: {pc4.stdout}"
        assert (
            "WARN: no private-words list (.antigravity-kit/private-words.txt); only secrets were checked"
            in pc4.stdout
        ), f"missing unchanged no-list WARN: {pc4.stdout}"
        assert "part of your GitHub user name" not in pc4.stdout, f"unexpected identity WARN without file: {pc4.stdout}"

        q4 = run_sub([sys.executable, selftest_py, "--quick"], env=env_tested)
        assert_no_leak(q4.stdout, q4.stderr, "quick no file")
        assert q4.returncode == 0, f"S22 --quick no file failed: {q4.stdout}"
        assert "part of your GitHub user name" not in q4.stdout, f"unexpected --quick identity WARN: {q4.stdout}"

        # (e) Non-git folder with private-words file -> --quick prints no identity WARN and no error.
        proj_nogit = tmp_root / "S22 no git"
        proj_nogit.mkdir()
        ins_ng = run_sub([sys.executable, install_py, str(proj_nogit), "--skip-venv"], env=env_tested)
        assert ins_ng.returncode == 0, f"S22 non-git install failed: {ins_ng.stdout}"
        (proj_nogit / PRIVATE_WORDS_REL).write_text(f"{ident_word}\n", encoding="utf-8")
        q_ng = run_sub([sys.executable, str(proj_nogit / "scripts" / "selftest.py"), "--quick"], env=env_tested)
        assert q_ng.returncode == 0, f"S22 non-git --quick failed: {q_ng.stdout}"
        assert "part of your GitHub user name" not in q_ng.stdout, (
            f"unexpected --quick identity WARN in non-git project: {q_ng.stdout}"
        )

        return (
            "pushcheck and --quick warn once for words in user.name/email and GitHub origin account (HTTPS/SSH), "
            "stay silent for unrelated words or missing list, and never leak words or identity"
        )

    # S23: One shift, one watcher (--new-shift / --shift / shift-id takeover, old instructions, stop, end, usage)
    def s23() -> str:
        proj = tmp_root / "S23 one shift one watcher"
        proj.mkdir()
        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S23 install failed: {ins.stdout} {ins.stderr}"

        watch_py = str(proj / "scripts" / "watch.py")
        handoff_dir = proj / ".handoff"
        ready_dir = handoff_dir / "ready"
        shift_on = handoff_dir / "shift-on"
        shift_id = handoff_dir / "shift-id"
        stop_file = handoff_dir / "stop-shift"
        shift_line_re = re.compile(
            r"^SHIFT NUMBER: ([A-Za-z0-9]{1,10}) \(start every later wait in this shift with --shift \1\)$"
        )

        procs: list[subprocess.Popen[str]] = []

        def spawn_watch(*wargs: str) -> subprocess.Popen[str]:
            proc = subprocess.Popen(
                [sys.executable, watch_py, *wargs],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            procs.append(proc)
            return proc

        def read_shift_id_parts() -> tuple[str, str] | None:
            if not shift_id.is_file():
                return None
            try:
                parts = read_signal_bytes(shift_id).decode("utf-8").strip().split()
            except FileNotFoundError:
                return None
            return (parts[0], parts[1]) if len(parts) == 2 else None

        def wait_until(pred, seconds: float = 5.0) -> bool:
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                if pred():
                    return True
                time.sleep(0.05)
            return bool(pred())

        try:
            # (a) watcher A --new-shift prints SHIFT NUMBER: n1
            proc_a = spawn_watch("job", "--new-shift", "--minutes", "0.5", "--poll", "0.1")
            assert proc_a.stdout is not None
            first_a = proc_a.stdout.readline().strip()
            match_a = shift_line_re.match(first_a)
            assert match_a, f"S23(a) unexpected first line from A: {first_a!r}"
            n1 = match_a.group(1)
            assert wait_until(lambda: shift_on.is_file() and shift_id.is_file()), (
                "S23(a) watcher A did not create shift-on and shift-id"
            )
            assert proc_a.poll() is None, f"S23(a) watcher A exited early ({proc_a.returncode})"
            id_a = read_shift_id_parts()
            assert id_a is not None and id_a[0] == n1, f"S23(a) unexpected shift-id: {id_a!r}"
            tok_a = id_a[1]

            # (b) watcher B --shift n1: A ends within 2 s, exit 3, "newer watcher"; B keeps waiting
            proc_b = spawn_watch("job", "--shift", n1, "--minutes", "0.5", "--poll", "0.1")
            assert wait_until(
                lambda: (cur := read_shift_id_parts()) is not None and cur[0] == n1 and cur[1] != tok_a
            ), "S23(b) watcher B did not update shift-id with a new token"
            t_b = time.monotonic()
            rest_a, err_a = proc_a.communicate(timeout=5)
            elapsed_a = time.monotonic() - t_b
            out_a = first_a + "\n" + rest_a
            assert elapsed_a <= 2.0, f"S23(b) watcher A took {elapsed_a:.2f}s to end (limit 2.0s)"
            assert proc_a.returncode == 3, f"S23(b) expected A exit 3, got {proc_a.returncode}: {out_a} {err_a}"
            assert "newer watcher" in out_a.lower(), f"S23(b) missing 'newer watcher' in A output: {out_a!r}"
            time.sleep(0.25)
            assert proc_b.poll() is None, f"S23(b) watcher B stopped instead of waiting ({proc_b.returncode})"
            id_b = read_shift_id_parts()
            assert id_b is not None and id_b[0] == n1 and id_b[1] != tok_a, (
                f"S23(b) shift-id did not update token for B: {id_b!r}"
            )

            # (c) watcher C --new-shift (n2): B ends within 2 s, exit 3, "newer shift"; shift-on is still there
            proc_c = spawn_watch("job", "--new-shift", "--minutes", "0.5", "--poll", "0.1")
            assert proc_c.stdout is not None
            first_c = proc_c.stdout.readline().strip()
            t_c = time.monotonic()
            match_c = shift_line_re.match(first_c)
            assert match_c, f"S23(c) unexpected first line from C: {first_c!r}"
            n2 = match_c.group(1)
            assert n2 != n1, f"S23(c) expected new shift number != {n1!r}"
            out_b, err_b = proc_b.communicate(timeout=5)
            elapsed_b = time.monotonic() - t_c
            assert elapsed_b <= 2.0, f"S23(c) watcher B took {elapsed_b:.2f}s to end (limit 2.0s)"
            assert proc_b.returncode == 3, f"S23(c) expected B exit 3, got {proc_b.returncode}: {out_b} {err_b}"
            assert "newer shift" in out_b.lower(), f"S23(c) missing 'newer shift' in B output: {out_b!r}"
            assert wait_until(lambda: shift_on.is_file(), seconds=2.0), "S23(c) shift-on missing after B ended"
            time.sleep(0.2)
            assert proc_c.poll() is None and shift_on.is_file(), "S23(c) C stopped or shift-on disappeared"

            # (d, live waiting check) --shift n1 while C is live: exit 3 at once; shift-on still starts with waiting,
            # shift-id stays byte-for-byte unchanged, and C keeps waiting.
            before_live_shift_id = read_signal_bytes(shift_id)
            t_d_live = time.monotonic()
            p_old_live = run_sub(
                [sys.executable, watch_py, "job", "--shift", n1, "--minutes", "0.5", "--poll", "0.1"],
                timeout=10,
            )
            elapsed_d_live = time.monotonic() - t_d_live
            assert p_old_live.returncode == 3 and elapsed_d_live < 5.0, (
                f"S23(d) expected immediate exit 3 while C waiting: exit={p_old_live.returncode} "
                f"elapsed={elapsed_d_live:.2f}s out={p_old_live.stdout!r}"
            )
            assert "newer shift" in p_old_live.stdout.lower(), (
                f"S23(d) missing 'newer shift' message while C waiting: {p_old_live.stdout!r}"
            )
            assert shift_on.is_file() and read_signal_bytes(shift_on).decode("utf-8").startswith("waiting"), (
                f"S23(d) shift-on no longer starts with 'waiting': {read_signal_bytes(shift_on)!r}"
            )
            assert shift_id.is_file() and read_signal_bytes(shift_id) == before_live_shift_id, (
                "S23(d) shift-id changed while C waiting"
            )
            assert proc_c.poll() is None, f"S23(d) C stopped after rejected --shift {n1}"

            # (f, part 1) drop a baton -> C prints JOB READY (keeps shift-id and shift-on intact for d/e)
            (ready_dir / "J1.ready").write_text("", encoding="utf-8")
            rest_c, err_c = proc_c.communicate(timeout=5)
            out_c = first_c + "\n" + rest_c
            assert proc_c.returncode == 0 and "JOB READY: J1" in out_c, (
                f"S23(f) C failed to take J1: exit={proc_c.returncode} out={out_c!r} err={err_c!r}"
            )
            assert (ready_dir / "J1.taken").is_file() and shift_id.is_file() and shift_on.is_file(), (
                "S23(f) expected J1.taken, shift-id and shift-on after C took baton"
            )

            # (d, stop-shift check) --shift n1 again with a test stop-shift: exit 3 at once; shift-on still starts
            # with its state (not comparing timestamp), and shift-id + stop-shift are byte-for-byte unchanged.
            stop_file.write_text("S23 test stop\n", encoding="utf-8")
            before_shift_on_state = read_signal_bytes(shift_on).decode("utf-8").strip().split()[0]
            before_shift_id = read_signal_bytes(shift_id)
            before_stop = read_signal_bytes(stop_file)
            t_d = time.monotonic()
            p_old_shift = run_sub(
                [sys.executable, watch_py, "job", "--shift", n1, "--minutes", "0.5", "--poll", "0.1"],
                timeout=10,
            )
            elapsed_d = time.monotonic() - t_d
            assert p_old_shift.returncode == 3, (
                f"S23(d) expected exit 3 for old shift {n1}, got {p_old_shift.returncode}: {p_old_shift.stdout}"
            )
            assert elapsed_d < 5.0, f"S23(d) --shift {n1} did not exit at once ({elapsed_d:.2f}s)"
            assert "newer shift" in p_old_shift.stdout.lower(), (
                f"S23(d) missing 'newer shift' message: {p_old_shift.stdout!r}"
            )
            assert shift_on.is_file() and read_signal_bytes(shift_on).decode("utf-8").startswith(before_shift_on_state), (
                "S23(d) shift-on state changed"
            )
            assert shift_id.is_file() and read_signal_bytes(shift_id) == before_shift_id, "S23(d) shift-id changed"
            assert stop_file.is_file() and read_signal_bytes(stop_file) == before_stop, "S23(d) stop-shift changed"
            stop_file.unlink()

            # (e) plain `job`: exit 3, "old instructions", no file changed
            before_handoff = snapshot_hashes(handoff_dir)
            t_e = time.monotonic()
            p_plain = run_sub(
                [sys.executable, watch_py, "job", "--minutes", "0.5", "--poll", "0.1"],
                timeout=10,
            )
            elapsed_e = time.monotonic() - t_e
            assert p_plain.returncode == 3, (
                f"S23(e) expected exit 3 for plain job, got {p_plain.returncode}: {p_plain.stdout}"
            )
            assert elapsed_e < 5.0, f"S23(e) plain job did not exit at once ({elapsed_e:.2f}s)"
            assert "old instructions" in p_plain.stdout.lower(), (
                f"S23(e) missing 'old instructions' message: {p_plain.stdout!r}"
            )
            assert snapshot_hashes(handoff_dir) == before_handoff, "S23(e) plain job modified files in .handoff/"

            # (f, part 2) D --shift n2 waits and takes a second baton
            id_before_d = read_shift_id_parts()
            assert id_before_d is not None
            proc_d = spawn_watch("job", "--shift", n2, "--minutes", "0.5", "--poll", "0.1")
            assert wait_until(
                lambda: (cur := read_shift_id_parts()) is not None and cur[0] == n2 and cur[1] != id_before_d[1]
            ), "S23(f) watcher D did not take over shift-id"
            assert proc_d.poll() is None, f"S23(f) watcher D exited early ({proc_d.returncode})"
            (ready_dir / "J2.ready").write_text("", encoding="utf-8")
            out_d, err_d = proc_d.communicate(timeout=5)
            assert proc_d.returncode == 0 and "JOB READY: J2" in out_d, (
                f"S23(f) D failed to take J2: exit={proc_d.returncode} out={out_d!r} err={err_d!r}"
            )
            assert (ready_dir / "J2.taken").is_file(), "S23(f) J2.taken missing"

            # (g) second D-style watcher E --shift n2 takes over from D2; stop ends E ("owner");
            # shift-on and shift-id are gone; later --shift n2 exits 3 at once
            id_before_d2 = read_shift_id_parts()
            assert id_before_d2 is not None
            proc_d2 = spawn_watch("job", "--shift", n2, "--minutes", "0.5", "--poll", "0.1")
            assert wait_until(
                lambda: (cur := read_shift_id_parts()) is not None and cur[0] == n2 and cur[1] != id_before_d2[1]
            ), "S23(g) watcher D2 did not start waiting"
            assert proc_d2.poll() is None, f"S23(g) watcher D2 exited early ({proc_d2.returncode})"

            id_d2 = read_shift_id_parts()
            assert id_d2 is not None
            proc_e = spawn_watch("job", "--shift", n2, "--minutes", "0.5", "--poll", "0.1")
            assert wait_until(
                lambda: (cur := read_shift_id_parts()) is not None and cur[0] == n2 and cur[1] != id_d2[1]
            ), "S23(g) watcher E did not update shift-id with a new token"
            t_e_takeover = time.monotonic()
            out_d2, err_d2 = proc_d2.communicate(timeout=5)
            elapsed_d2 = time.monotonic() - t_e_takeover
            assert elapsed_d2 <= 2.0, f"S23(g) watcher D2 took {elapsed_d2:.2f}s to end (limit 2.0s)"
            assert proc_d2.returncode == 3 and "newer watcher" in out_d2.lower(), (
                f"S23(g) expected D2 exit 3 'newer watcher': exit={proc_d2.returncode} out={out_d2!r} err={err_d2!r}"
            )
            assert wait_until(lambda: shift_on.is_file(), seconds=2.0), "S23(g) shift-on missing for E"
            assert proc_e.poll() is None, f"S23(g) watcher E stopped early ({proc_e.returncode})"

            p_stop = run_sub([sys.executable, watch_py, "stop"], timeout=10)
            assert p_stop.returncode == 0 and "STOP SENT" in p_stop.stdout, (
                f"S23(g) stop failed: exit={p_stop.returncode} out={p_stop.stdout!r}"
            )
            out_e, err_e = proc_e.communicate(timeout=5)
            assert proc_e.returncode == 3 and "owner" in out_e.lower(), (
                f"S23(g) expected E exit 3 'owner': exit={proc_e.returncode} out={out_e!r} err={err_e!r}"
            )
            assert not shift_on.exists() and not shift_id.exists(), (
                f"S23(g) signal files left after stop: shift-on={shift_on.exists()}, shift-id={shift_id.exists()}"
            )

            t_after_stop = time.monotonic()
            p_n2_after = run_sub(
                [sys.executable, watch_py, "job", "--shift", n2, "--minutes", "0.5", "--poll", "0.1"],
                timeout=10,
            )
            assert p_n2_after.returncode == 3 and (time.monotonic() - t_after_stop) < 5.0, (
                f"S23(g) expected later --shift {n2} exit 3 at once: "
                f"exit={p_n2_after.returncode} out={p_n2_after.stdout!r}"
            )

            # (h) NO JOB removes shift-id; end removes shift-id; wrong usage returns exit 2
            p_timeout = run_sub(
                [sys.executable, watch_py, "job", "--new-shift", "--minutes", "0.002", "--poll", "0.05"],
                timeout=10,
            )
            assert p_timeout.returncode == 1 and "NO JOB" in p_timeout.stdout, (
                f"S23(h) expected NO JOB exit 1: exit={p_timeout.returncode} out={p_timeout.stdout!r}"
            )
            assert not shift_on.exists() and not shift_id.exists(), (
                f"S23(h) NO JOB left signal files: shift-on={shift_on.exists()}, shift-id={shift_id.exists()}"
            )

            (ready_dir / "J3.ready").write_text("", encoding="utf-8")
            p_j3 = run_sub(
                [sys.executable, watch_py, "job", "--new-shift", "--minutes", "0.5", "--poll", "0.1"],
                timeout=10,
            )
            assert p_j3.returncode == 0 and shift_id.is_file(), (
                f"S23(h) setup for end failed: exit={p_j3.returncode} shift_id={shift_id.exists()}"
            )
            p_end = run_sub([sys.executable, watch_py, "end"], timeout=10)
            assert p_end.returncode == 3 and not shift_id.exists() and not shift_on.exists(), (
                f"S23(h) end failed to clean up: exit={p_end.returncode} "
                f"shift_id={shift_id.exists()} shift_on={shift_on.exists()}"
            )

            bad_cases = [
                (["job", "--shift"], "--shift without number"),
                (["job", "--shift", "ab/c"], "--shift ab/c"),
                (["job", "--shift", "12345678901"], "--shift with 11 chars"),
                (["job", "--new-shift", "--shift", "abc123"], "--new-shift with --shift"),
            ]
            for bad_args, label in bad_cases:
                p_bad = run_sub([sys.executable, watch_py, *bad_args], timeout=10)
                assert p_bad.returncode == 2, (
                    f"S23(h) expected exit 2 for {label}, got {p_bad.returncode}: {p_bad.stdout!r}"
                )
        finally:
            for proc in procs:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=5)

        return (
            "one shift, one watcher: newer watcher/shift take over within 2s without touching files, "
            "plain job rejected (old instructions), batons/stop/end/NO JOB and bad --shift usage all verified"
        )

    # S24: shift-id kept out of git (.gitignore entry, --dry-run preview, git rm --cached on upgrade, no-op repeat, non-git)
    def s24() -> str:
        git_exe = shutil.which("git")
        if not git_exe:
            return "skipped (git not found on this PC)"

        proj = tmp_root / "S24 shift id git"
        proj.mkdir()

        def git(repo: Path, *gargs: str) -> subprocess.CompletedProcess[str]:
            res = run_sub([git_exe, *gargs], cwd=repo, env=_git_env_for_project(repo))
            assert res.returncode == 0, f"git {' '.join(gargs)} failed: {res.stdout} {res.stderr}"
            return res

        git(proj, "init")
        git(proj, "config", "user.name", "Test Owner")
        git(proj, "config", "user.email", "owner@example.invalid")

        # (a) Fresh install into a git project: .gitignore has .handoff/shift-id right after .handoff/shift-on,
        # and creating .handoff/shift-id leaves git status clean of it.
        ins1 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins1.returncode == 0, f"S24(a) install failed: {ins1.stdout} {ins1.stderr}"
        gi_lines = [line.strip() for line in (proj / ".gitignore").read_text(encoding="utf-8").splitlines()]
        begin_idx = next((i for i, ln in enumerate(gi_lines) if HASH_BEGIN_RE.match(ln)), None)
        end_idx = next((i for i, ln in enumerate(gi_lines) if HASH_END_RE.match(ln)), None)
        assert begin_idx is not None and end_idx is not None and end_idx > begin_idx, (
            f"S24(a) missing kit section in .gitignore: {gi_lines}"
        )
        section_lines = gi_lines[begin_idx + 1:end_idx]
        assert ".handoff/shift-on" in section_lines, (
            f"S24(a) .handoff/shift-on missing from .gitignore section: {section_lines}"
        )
        shift_on_pos = section_lines.index(".handoff/shift-on")
        assert shift_on_pos + 1 < len(section_lines) and section_lines[shift_on_pos + 1] == ".handoff/shift-id", (
            f"S24(a) expected .handoff/shift-id right after .handoff/shift-on: {section_lines}"
        )

        shift_id_path = proj / ".handoff" / "shift-id"
        shift_id_bytes = b"abc123 tok987654\n"
        shift_id_path.write_bytes(shift_id_bytes)
        st_a = git(proj, "status", "--porcelain", "--untracked-files=all")
        assert ".handoff/shift-id" not in st_a.stdout, (
            f"S24(a) git status listed ignored .handoff/shift-id: {st_a.stdout!r}"
        )

        # (b) Commit .handoff/shift-id with git add -f alongside another project file; --dry-run previews and changes nothing.
        (proj / "app.txt").write_text("Project file stays tracked.\n", encoding="utf-8")
        git(proj, "add", "app.txt", ".gitignore")
        git(proj, "add", "-f", ".handoff/shift-id")
        git(proj, "commit", "-m", "Commit project file and shift-id")

        tracked_before = git(proj, "ls-files").stdout.splitlines()
        assert ".handoff/shift-id" in tracked_before and "app.txt" in tracked_before, (
            f"S24(b) expected shift-id and app.txt tracked: {tracked_before}"
        )

        will_line = "Will take off git's list (the file stays on this PC): .handoff/shift-id"
        taken_line = (
            "Taken off git's list (the file stays on this PC): .handoff/shift-id. "
            "Commit this change with the upgrade."
        )

        dry = run_sub([sys.executable, install_py, str(proj), "--skip-venv", "--dry-run"], env=env_tested)
        assert dry.returncode == 0, f"S24(b) --dry-run failed: {dry.stdout} {dry.stderr}"
        assert will_line in dry.stdout, f"S24(b) missing expected 'Will take off' line: {dry.stdout!r}"
        assert taken_line not in dry.stdout, f"S24(b) unexpected 'Taken off' line on --dry-run: {dry.stdout!r}"
        assert git(proj, "ls-files", ".handoff/shift-id").stdout.strip() == ".handoff/shift-id", (
            "S24(b) --dry-run untracked .handoff/shift-id"
        )
        assert git(proj, "ls-files").stdout.splitlines() == tracked_before, (
            "S24(b) --dry-run altered git's tracked file list"
        )
        assert read_signal_bytes(shift_id_path) == shift_id_bytes, "S24(b) --dry-run changed .handoff/shift-id bytes"

        # (c) Real run (upgrade): prints 'Taken off', untracks shift-id only, keeps exact file bytes on disk.
        upg1 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert upg1.returncode == 0, f"S24(c) upgrade failed: {upg1.stdout} {upg1.stderr}"
        assert taken_line in upg1.stdout, f"S24(c) missing expected 'Taken off' line: {upg1.stdout!r}"
        assert git(proj, "ls-files", ".handoff/shift-id").stdout.strip() == "", (
            "S24(c) .handoff/shift-id is still tracked by git"
        )
        assert shift_id_path.is_file() and read_signal_bytes(shift_id_path) == shift_id_bytes, (
            "S24(c) .handoff/shift-id missing or altered on disk"
        )
        tracked_after = git(proj, "ls-files").stdout.splitlines()
        expected_after = [p for p in tracked_before if p != ".handoff/shift-id"]
        assert tracked_after == expected_after, (
            f"S24(c) unexpected change in git's tracked list: before={tracked_before} after={tracked_after}"
        )

        # (d) Second run: nothing more done, no 'Taken off' or 'Will take off' line.
        upg2 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert upg2.returncode == 0, f"S24(d) second run failed: {upg2.stdout} {upg2.stderr}"
        assert "nothing to change" in upg2.stdout.lower(), f"S24(d) expected no-change message: {upg2.stdout!r}"
        assert "git's list" not in upg2.stdout.lower() and "shift-id" not in upg2.stdout, (
            f"S24(d) unexpected git untrack line on second run: {upg2.stdout!r}"
        )

        # (e) Project without git: no line, no error.
        proj_nogit = tmp_root / "S24 no git"
        (proj_nogit / ".handoff").mkdir(parents=True)
        (proj_nogit / ".handoff" / "shift-id").write_bytes(shift_id_bytes)
        dry_ng = run_sub([sys.executable, install_py, str(proj_nogit), "--skip-venv", "--dry-run"], env=env_tested)
        assert dry_ng.returncode == 0, f"S24(e) non-git --dry-run failed: {dry_ng.stdout} {dry_ng.stderr}"
        assert "git's list" not in dry_ng.stdout.lower() and "shift-id" not in dry_ng.stdout, (
            f"S24(e) unexpected git line in non-git --dry-run: {dry_ng.stdout!r}"
        )
        ins_ng = run_sub([sys.executable, install_py, str(proj_nogit), "--skip-venv"], env=env_tested)
        assert ins_ng.returncode == 0, f"S24(e) non-git install failed: {ins_ng.stdout} {ins_ng.stderr}"
        assert "git's list" not in ins_ng.stdout.lower() and "shift-id" not in ins_ng.stdout, (
            f"S24(e) unexpected git line in non-git install: {ins_ng.stdout!r}"
        )
        assert read_signal_bytes(proj_nogit / ".handoff" / "shift-id") == shift_id_bytes, (
            "S24(e) non-git install altered .handoff/shift-id"
        )

        return (
            "shift-id ignored right after shift-on; --dry-run previews without changing git; "
            "upgrade untracks shift-id while keeping its bytes and other tracked paths intact; "
            "repeat and non-git stay silent"
        )

    # S25: work mode (show default, set + board insert/replace byte-for-byte, already, words/numbers,
    # bad inputs exit 2, history capped at newest 20, missing board WARN, broken file exit 1, fake shift stop-shift)
    def s25() -> str:
        proj = tmp_root / "S25 work mode"
        proj.mkdir()
        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S25 install failed: {ins.stdout} {ins.stderr}"

        wm_py = str(proj / "scripts" / "workmode.py")
        mode_file = proj / ".antigravity-kit" / "work-mode.json"
        board_file = proj / "docs" / "milestones" / "README.md"
        shift_file = proj / ".handoff" / "shift-on"
        stop_file = proj / ".handoff" / "stop-shift"

        # Reset the installer's initial mode file and board markers so S25 exercises the missing-file/missing-marker paths.
        if mode_file.exists():
            mode_file.unlink()
        board_file.write_bytes((kit_dir / "starters" / "docs" / "milestones" / "README.md").read_bytes())

        # (a) show without a mode file -> default line
        p_def = run_sub([sys.executable, wm_py, "show"])
        assert p_def.returncode == 0, f"S25 default show failed: {p_def.stdout} {p_def.stderr}"
        assert p_def.stdout.strip() == "WORK MODE: 1 (Claude Code + Antigravity), not set yet (default).", (
            f"S25 unexpected default show: {p_def.stdout!r}"
        )

        # (b) set 2 with markers missing -> inserts after first '# ' line, rest byte-for-byte unchanged
        orig_board_bytes = board_file.read_bytes()
        orig_board_text = orig_board_bytes.decode("utf-8")
        orig_lines = orig_board_text.splitlines(keepends=True)
        heading_idx = next(i for i, ln in enumerate(orig_lines) if ln.startswith("# "))
        expected_prefix = "".join(orig_lines[:heading_idx + 1]).encode("utf-8")
        expected_suffix = "".join(orig_lines[heading_idx + 1:]).encode("utf-8")

        p_set2 = run_sub([sys.executable, wm_py, "set", "2", "--by", "Claude Code", "--reason", "limit"])
        assert p_set2.returncode == 0, f"S25 set 2 failed: {p_set2.stdout} {p_set2.stderr}"
        set2_lines = p_set2.stdout.strip().splitlines()
        assert set2_lines[0] == "WORK MODE SET: 2 (Claude Code only).", f"S25 set 2 line 1: {set2_lines!r}"
        assert set2_lines[1] == "Claude Code does all the work; Antigravity's shift ends.", (
            f"S25 set 2 line 2: {set2_lines!r}"
        )

        data2 = json.loads(read_signal_bytes(mode_file).decode("utf-8"))
        assert data2["mode"] == 2 and data2["by"] == "Claude Code" and data2["since"], f"S25 bad json: {data2}"
        assert len(data2["history"]) == 1 and data2["history"][0]["reason"] == "limit", (
            f"S25 bad history: {data2['history']}"
        )

        p_show2 = run_sub([sys.executable, wm_py, "show"])
        assert p_show2.returncode == 0, f"S25 show 2 failed: {p_show2.stdout}"
        assert p_show2.stdout.strip() == (
            f"WORK MODE: 2 (Claude Code only), since {data2['since']}, set by Claude Code."
        ), f"S25 unexpected show 2: {p_show2.stdout!r}"

        board_after_insert = board_file.read_bytes()
        begin_marker = b"<!-- work-mode:begin -->"
        end_marker = b"<!-- work-mode:end -->\n"
        b_idx = board_after_insert.index(begin_marker)
        e_idx = board_after_insert.index(end_marker) + len(end_marker)
        assert board_after_insert[:b_idx] == expected_prefix, "S25 board prefix altered on insert"
        assert board_after_insert[e_idx:] == expected_suffix, "S25 board suffix altered on insert"
        expected_line2 = (
            f"> **Work mode:** 2, Claude Code only (since {data2['since']}, set by Claude Code). Switch with /work-mode."
        )
        assert expected_line2.encode("utf-8") in board_after_insert[b_idx:e_idx], (
            f"S25 missing mode 2 line in board: {board_after_insert[b_idx:e_idx]!r}"
        )

        # (c) set claude again -> "already", nothing changed
        mode_bytes_before = read_signal_bytes(mode_file)
        board_bytes_before = board_file.read_bytes()
        p_same = run_sub([sys.executable, wm_py, "set", "claude", "--by", "Claude Code"])
        assert p_same.returncode == 0, f"S25 set claude again failed: {p_same.stdout}"
        assert p_same.stdout.strip() == "WORK MODE: already 2 (Claude Code only). Nothing changed.", (
            f"S25 unexpected already output: {p_same.stdout!r}"
        )
        assert read_signal_bytes(mode_file) == mode_bytes_before, "S25 mode file changed on same-mode set"
        assert board_file.read_bytes() == board_bytes_before, "S25 board changed on same-mode set"

        # (d) words & numbers with markers already present -> replaced, rest of board byte-for-byte unchanged
        p_set3 = run_sub([sys.executable, wm_py, "set", "Antigravity", "--by", "Antigravity", "--reason", "try 3"])
        assert p_set3.returncode == 0, f"S25 set antigravity failed: {p_set3.stdout} {p_set3.stderr}"
        set3_lines = p_set3.stdout.strip().splitlines()
        assert set3_lines[0] == "WORK MODE SET: 3 (Antigravity only).", f"S25 set 3 line 1: {set3_lines!r}"
        assert set3_lines[1] == "Chat in the Antigravity panel: type /work-mode there.", (
            f"S25 set 3 line 2: {set3_lines!r}"
        )
        board_after_replace = board_file.read_bytes()
        assert board_after_replace.count(begin_marker) == 1, "S25 work-mode begin marker doubled"
        assert board_after_replace.count(b"<!-- work-mode:end -->") == 1, "S25 work-mode end marker doubled"
        b2_idx = board_after_replace.index(begin_marker)
        e2_idx = board_after_replace.index(end_marker) + len(end_marker)
        assert board_after_replace[:b2_idx] == expected_prefix, "S25 board prefix altered on replace"
        assert board_after_replace[e2_idx:] == expected_suffix, "S25 board suffix altered on replace"
        assert b"> **Work mode:** 3, Antigravity only (" in board_after_replace[b2_idx:e2_idx], (
            f"S25 board not updated to mode 3: {board_after_replace[b2_idx:e2_idx]!r}"
        )

        p_set1 = run_sub([sys.executable, wm_py, "set", "BOTH", "--by", "Claude Code"])
        assert p_set1.returncode == 0, f"S25 set BOTH failed: {p_set1.stdout}"
        set1_lines = p_set1.stdout.strip().splitlines()
        assert set1_lines[0] == "WORK MODE SET: 1 (Claude Code + Antigravity).", f"S25 set 1 line 1: {set1_lines!r}"
        assert set1_lines[1] == "Type /coder-start-shift in the Antigravity panel.", (
            f"S25 set 1 line 2: {set1_lines!r}"
        )

        # (e) bad inputs -> exit 2 and no change
        before_bad = read_signal_bytes(mode_file)
        bad_invocations = [
            (["set", "2", "--by", "Owner"], "wrong --by"),
            (["set", "2"], "missing --by"),
            (["set", "2", "--by", "Claude Code", "--reason", "r" * 201], "reason > 200 chars"),
            (["set", "2", "--by", "Claude Code", "--reason", "line1\nline2"], "multiline reason"),
            (["set", "4", "--by", "Claude Code"], "unknown mode 4"),
            (["set", "unknown", "--by", "Claude Code"], "unknown mode word"),
        ]
        for bad_args, label in bad_invocations:
            p_bad = run_sub([sys.executable, wm_py, *bad_args])
            assert p_bad.returncode == 2, (
                f"S25 expected exit 2 for {label}, got {p_bad.returncode}: {p_bad.stdout!r} {p_bad.stderr!r}"
            )
        assert read_signal_bytes(mode_file) == before_bad, "S25 invalid set call modified mode file"

        # (f) history keeps only the newest 20 entries (currently at 3 entries, mode 1)
        for step_num in range(1, 22):
            next_mode = "2" if step_num % 2 == 1 else "1"
            p_step = run_sub([
                sys.executable, wm_py, "set", next_mode, "--by", "Claude Code", "--reason", f"step {step_num}",
            ])
            assert p_step.returncode == 0, f"S25 history step {step_num} failed: {p_step.stdout}"
        hist_data = json.loads(read_signal_bytes(mode_file).decode("utf-8"))
        assert len(hist_data["history"]) == 20, f"S25 expected 20 history entries, got {len(hist_data['history'])}"
        assert hist_data["history"][0]["reason"] == "step 21", (
            f"S25 newest entry wrong: {hist_data['history'][0]!r}"
        )
        assert hist_data["history"][-1]["reason"] == "step 2", (
            f"S25 oldest kept entry wrong: {hist_data['history'][-1]!r}"
        )

        # (g) fake shift on -> set 2 writes stop-shift; set 1 does not
        # Currently at step 21 (mode 2); switch to 1 cleanly first without shift-on
        p_to1 = run_sub([sys.executable, wm_py, "set", "1", "--by", "Claude Code"])
        assert p_to1.returncode == 0
        if stop_file.exists():
            stop_file.unlink()
        shift_file.write_text(f"waiting {time.strftime('%Y-%m-%d %H:%M:%S')}\n", encoding="utf-8")
        p_stop_trigger = run_sub([sys.executable, wm_py, "set", "2", "--by", "Claude Code"])
        assert p_stop_trigger.returncode == 0, f"S25 set 2 with fake shift failed: {p_stop_trigger.stdout}"
        assert stop_file.is_file(), "S25 set 2 with fresh shift-on did not write stop-shift"

        stop_file.unlink()
        shift_file.write_text(f"waiting {time.strftime('%Y-%m-%d %H:%M:%S')}\n", encoding="utf-8")
        p_no_stop = run_sub([sys.executable, wm_py, "set", "1", "--by", "Claude Code"])
        assert p_no_stop.returncode == 0, f"S25 set 1 with fake shift failed: {p_no_stop.stdout}"
        assert not stop_file.exists(), "S25 set 1 unexpectedly wrote stop-shift"

        # (h) no board -> WARN, mode still set; broken mode file -> show exits 1
        proj_nb = tmp_root / "S25 no board"
        proj_nb.mkdir()
        ins_nb = run_sub([sys.executable, install_py, str(proj_nb), "--skip-venv"], env=env_tested)
        assert ins_nb.returncode == 0, f"S25 no-board install failed: {ins_nb.stdout}"
        (proj_nb / "docs" / "milestones" / "README.md").unlink()
        wm_nb = str(proj_nb / "scripts" / "workmode.py")
        p_nb = run_sub([sys.executable, wm_nb, "set", "2", "--by", "Claude Code"])
        assert p_nb.returncode == 0, f"S25 no-board set 2 failed: {p_nb.stdout} {p_nb.stderr}"
        assert "WARN:" in p_nb.stdout and "WORK MODE SET: 2 (Claude Code only)." in p_nb.stdout, (
            f"S25 missing WARN or SET line without board: {p_nb.stdout!r}"
        )
        nb_mode_file = proj_nb / ".antigravity-kit" / "work-mode.json"
        assert json.loads(read_signal_bytes(nb_mode_file).decode("utf-8"))["mode"] == 2, (
            "S25 mode not saved when board was missing"
        )

        nb_mode_file.write_text("{broken json\n", encoding="utf-8")
        p_broken = run_sub([sys.executable, wm_nb, "show"])
        assert p_broken.returncode == 1 and "FAIL:" in p_broken.stdout, (
            f"S25 expected exit 1 FAIL on broken file: exit={p_broken.returncode} out={p_broken.stdout!r}"
        )

        return (
            "default show, set+board insert/replace byte-for-byte, already no-op, words/numbers, bad input exit 2, "
            "newest-20 history, missing-board WARN, broken-file exit 1, and fake-shift stop-shift all verified"
        )

    # S26: watcher and work mode (waiting watcher ends in <=2s on mode 2; mode 3 ends at once; mode 1 waits)
    def s26() -> str:
        proj = tmp_root / "S26 watcher work mode"
        proj.mkdir()
        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S26 install failed: {ins.stdout} {ins.stderr}"

        watch_py = str(proj / "scripts" / "watch.py")
        wm_py = str(proj / "scripts" / "workmode.py")
        handoff_dir = proj / ".handoff"
        ready_dir = handoff_dir / "ready"
        shift_on = handoff_dir / "shift-on"
        shift_id = handoff_dir / "shift-id"

        procs: list[subprocess.Popen[str]] = []

        def spawn_watch(*wargs: str) -> subprocess.Popen[str]:
            proc = subprocess.Popen(
                [sys.executable, watch_py, *wargs],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            procs.append(proc)
            return proc

        def wait_until(pred, seconds: float = 5.0) -> bool:
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                if pred():
                    return True
                time.sleep(0.05)
            return bool(pred())

        try:
            # (a) Waiting watcher in mode 1 ends within 2s with mode-2 message when mode is set to 2
            proc_a = spawn_watch("job", "--new-shift", "--minutes", "0.5", "--poll", "0.1")
            assert proc_a.stdout is not None
            first_a = proc_a.stdout.readline().strip()
            assert first_a.startswith("SHIFT NUMBER: "), f"S26(a) unexpected first line: {first_a!r}"
            assert wait_until(lambda: shift_on.is_file() and shift_id.is_file()), (
                "S26(a) watcher did not create shift-on and shift-id"
            )
            assert proc_a.poll() is None, f"S26(a) watcher exited early ({proc_a.returncode})"

            p_mode2 = run_sub([sys.executable, wm_py, "set", "2", "--by", "Claude Code", "--reason", "limit"])
            assert p_mode2.returncode == 0, f"S26(a) set 2 failed: {p_mode2.stdout} {p_mode2.stderr}"
            t_set = time.monotonic()
            rest_a, err_a = proc_a.communicate(timeout=5)
            elapsed_a = time.monotonic() - t_set
            assert elapsed_a <= 2.0, f"S26(a) watcher took {elapsed_a:.2f}s to stop after mode 2 (limit 2.0s)"
            assert proc_a.returncode == 3, (
                f"S26(a) expected exit 3, got {proc_a.returncode}: {rest_a!r} {err_a!r}"
            )
            expected_m2 = (
                "SHIFT ENDED: the work mode is now 2 (Claude Code only). "
                "Antigravity's shift isn't used in this mode."
            )
            assert expected_m2 in rest_a, f"S26(a) missing mode-2 SHIFT ENDED line: {rest_a!r}"
            assert not shift_on.exists() and not shift_id.exists(), (
                f"S26(a) signal files left behind: shift-on={shift_on.exists()}, shift-id={shift_id.exists()}"
            )

            # (b) New --new-shift in mode 3 ends at once with mode-3 message
            p_mode3 = run_sub([sys.executable, wm_py, "set", "3", "--by", "Antigravity"])
            assert p_mode3.returncode == 0, f"S26(b) set 3 failed: {p_mode3.stdout}"
            t_m3 = time.monotonic()
            p_w3 = run_sub(
                [sys.executable, watch_py, "job", "--new-shift", "--minutes", "0.5", "--poll", "0.1"],
                timeout=10,
            )
            elapsed_m3 = time.monotonic() - t_m3
            expected_m3 = (
                "SHIFT ENDED: the work mode is now 3 (Antigravity only). "
                "Antigravity's shift isn't used in this mode."
            )
            assert p_w3.returncode == 3 and elapsed_m3 < 5.0, (
                f"S26(b) expected immediate exit 3 in mode 3: exit={p_w3.returncode} elapsed={elapsed_m3:.2f}s "
                f"out={p_w3.stdout!r}"
            )
            assert expected_m3 in p_w3.stdout, f"S26(b) missing mode-3 SHIFT ENDED line: {p_w3.stdout!r}"
            assert not shift_on.exists() and not shift_id.exists(), "S26(b) mode-3 watcher created signal files"

            # (c) Mode back to 1 -> --new-shift waits as before and picks up a baton
            p_mode1 = run_sub([sys.executable, wm_py, "set", "1", "--by", "Claude Code"])
            assert p_mode1.returncode == 0, f"S26(c) set 1 failed: {p_mode1.stdout}"
            proc_b = spawn_watch("job", "--new-shift", "--minutes", "0.5", "--poll", "0.1")
            assert proc_b.stdout is not None
            first_b = proc_b.stdout.readline().strip()
            assert first_b.startswith("SHIFT NUMBER: "), f"S26(c) unexpected first line: {first_b!r}"
            assert wait_until(lambda: shift_on.is_file() and shift_id.is_file()), (
                "S26(c) watcher did not start in mode 1"
            )
            time.sleep(0.25)
            assert proc_b.poll() is None, f"S26(c) watcher stopped unexpectedly in mode 1 ({proc_b.returncode})"
            (ready_dir / "M9T.ready").write_text("", encoding="utf-8")
            rest_b, err_b = proc_b.communicate(timeout=5)
            assert proc_b.returncode == 0 and "JOB READY: M9T" in rest_b, (
                f"S26(c) watcher failed to take baton in mode 1: exit={proc_b.returncode} out={rest_b!r} err={err_b!r}"
            )
        finally:
            for proc in procs:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=5)

        return (
            "waiting watcher stopped in <=2s on mode 2 (clearing shift-on/shift-id), "
            "mode 3 exited at once, and mode 1 waited and took a baton as before"
        )

    # S27: progress check (.ready, .taken, report only, report+review hidden, fix+report listed, empty)
    def s27() -> str:
        proj = tmp_root / "S27 progress"
        proj.mkdir()
        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S27 install failed: {ins.stdout} {ins.stderr}"

        wm_py = str(proj / "scripts" / "workmode.py")
        handoff_dir = proj / ".handoff"
        ready_dir = handoff_dir / "ready"

        # (a) Empty .handoff/ -> nothing unfinished
        p_empty = run_sub([sys.executable, wm_py, "progress"])
        assert p_empty.returncode == 0, f"S27 empty progress failed: {p_empty.stdout} {p_empty.stderr}"
        assert p_empty.stdout.strip() == "PROGRESS: nothing unfinished.", (
            f"S27 unexpected empty output: {p_empty.stdout!r}"
        )

        # (b) Populate jobs with controlled mtimes (oldest first)
        base_t = time.time() - 600

        def touch(path: Path, text: str, offset_sec: int) -> None:
            path.write_text(text, encoding="utf-8")
            t = base_t + offset_sec
            os.utime(path, (t, t))

        touch(ready_dir / "M1-J1.ready", "", 10)
        touch(ready_dir / "M1-J2.taken", "", 20)
        touch(handoff_dir / "M1-J3-report.md", "Report 3\n", 30)
        touch(handoff_dir / "M1-J4-report.md", "Report 4\n", 40)
        touch(handoff_dir / "M1-J4-review.md", "Approved\n", 45)
        touch(handoff_dir / "M1-J5-F1-fix.md", "Fix note\n", 50)
        touch(handoff_dir / "M1-J5-F1-report.md", "Fix report\n", 55)
        # SELFCHECK-report-previous.md must be ignored throughout.
        touch(handoff_dir / "SELFCHECK-report-previous.md", "Old self-check\n", 5)

        # (b1) SELFCHECK waiting (ready/SELFCHECK.ready) -> listed as waiting
        sc_ready = ready_dir / "SELFCHECK.ready"
        touch(sc_ready, "", 60)
        before_snap = snapshot_hashes(handoff_dir)
        p_prog1 = run_sub([sys.executable, wm_py, "progress"])
        assert p_prog1.returncode == 0, f"S27 progress (SELFCHECK waiting) failed: {p_prog1.stdout} {p_prog1.stderr}"
        assert snapshot_hashes(handoff_dir) == before_snap, "S27 progress modified files in .handoff/"
        lines1 = p_prog1.stdout.strip().splitlines()
        expected_lines1 = [
            "M1-J1: waiting for the Coder",
            "M1-J2: started, no report yet",
            "M1-J3: report written, not reviewed yet",
            "M1-J5-F1: report written, not reviewed yet",
            "SELFCHECK: waiting for the Coder",
            'M1-J1: no report watcher running (after a restart?): Claude restarts "watch.py report M1-J1"',
            'M1-J2: no report watcher running (after a restart?): Claude restarts "watch.py report M1-J2"',
            'SELFCHECK: no report watcher running (after a restart?): Claude restarts "watch.py report SELFCHECK"',
            "Antigravity's shift is off: the owner types /coder-start-shift",
            "PROGRESS: 5 unfinished step(s).",
        ]
        assert lines1 == expected_lines1, f"S27(waiting) unexpected lines:\ngot:      {lines1}\nexpected: {expected_lines1}"
        assert "M1-J4" not in p_prog1.stdout, f"S27 finished job M1-J4 was listed: {p_prog1.stdout!r}"

        # (b2) SELFCHECK started (ready/SELFCHECK.taken, no SELFCHECK-report.md) -> listed as started
        sc_ready.unlink()
        sc_taken = ready_dir / "SELFCHECK.taken"
        touch(sc_taken, "", 60)
        p_prog2 = run_sub([sys.executable, wm_py, "progress"])
        assert p_prog2.returncode == 0, f"S27 progress (SELFCHECK started) failed: {p_prog2.stdout}"
        lines2 = p_prog2.stdout.strip().splitlines()
        expected_lines2 = [
            "M1-J1: waiting for the Coder",
            "M1-J2: started, no report yet",
            "M1-J3: report written, not reviewed yet",
            "M1-J5-F1: report written, not reviewed yet",
            "SELFCHECK: started, no report yet",
            'M1-J1: no report watcher running (after a restart?): Claude restarts "watch.py report M1-J1"',
            'M1-J2: no report watcher running (after a restart?): Claude restarts "watch.py report M1-J2"',
            'SELFCHECK: no report watcher running (after a restart?): Claude restarts "watch.py report SELFCHECK"',
            "Antigravity's shift is off: the owner types /coder-start-shift",
            "PROGRESS: 5 unfinished step(s).",
        ]
        assert lines2 == expected_lines2, f"S27(started) unexpected lines:\ngot:      {lines2}\nexpected: {expected_lines2}"

        # (b3) SELFCHECK report present -> counts as finished and is not listed
        touch(handoff_dir / "SELFCHECK-report.md", "Self-check PASS\n", 65)
        p_prog3 = run_sub([sys.executable, wm_py, "progress"])
        assert p_prog3.returncode == 0, f"S27 progress (SELFCHECK reported) failed: {p_prog3.stdout}"
        lines3 = p_prog3.stdout.strip().splitlines()
        expected_lines3 = [
            "M1-J1: waiting for the Coder",
            "M1-J2: started, no report yet",
            "M1-J3: report written, not reviewed yet",
            "M1-J5-F1: report written, not reviewed yet",
            'M1-J1: no report watcher running (after a restart?): Claude restarts "watch.py report M1-J1"',
            'M1-J2: no report watcher running (after a restart?): Claude restarts "watch.py report M1-J2"',
            "Antigravity's shift is off: the owner types /coder-start-shift",
            "PROGRESS: 4 unfinished step(s).",
        ]
        assert lines3 == expected_lines3, f"S27(reported) unexpected lines:\ngot:      {lines3}\nexpected: {expected_lines3}"
        assert "SELFCHECK" not in p_prog3.stdout, f"S27 finished SELFCHECK was still listed: {p_prog3.stdout!r}"

        return (
            "empty .handoff/ prints nothing unfinished; ready/taken/report/fix+report listed oldest first; "
            "reviewed job omitted; SELFCHECK waiting/started/reported and SELFCHECK-report-previous.md verified"
        )

    # S28: mode and guideline at install (--mode 3, upgrade keeps 3, --mode 2 NOTE, --dry-run,
    # guideline copy/update/missing WARN, .gitignore hides guideline/, --quick lines, --remove cleanup)
    def s28() -> str:
        master_dir = tmp_root / "S28 master"
        master_dir.mkdir()
        master_file = master_dir / "CLAUDE-Ansell.md"
        master_v1 = b"# Master guideline v1\nPlain words only.\n"
        master_v2 = b"# Master guideline v2\nUpdated plain words.\n"
        master_file.write_bytes(master_v1)

        # Fake kit folder pointing kit.json's guideline_file at our throw-away master so --quick compares against it.
        fake_kit_dir = tmp_root / "S28 fake kit"
        fake_kit_dir.mkdir()
        fake_meta = dict(kit_meta)
        fake_meta["guideline_file"] = "../S28 master/CLAUDE-Ansell.md"
        (fake_kit_dir / "kit.json").write_text(json.dumps(fake_meta, indent=2) + "\n", encoding="utf-8")

        proj = tmp_root / "S28 mode and guideline"
        proj.mkdir()
        git_exe = shutil.which("git")
        if git_exe:
            init_res = run_sub([git_exe, "init"], cwd=proj, env=_git_env_for_project(proj))
            assert init_res.returncode == 0, f"S28 git init failed: {init_res.stdout} {init_res.stderr}"

        mode_file = proj / WORK_MODE_REL
        guideline_copy = proj / GUIDELINE_COPY_REL
        board_file = proj / "docs" / "milestones" / "README.md"
        rec_file = proj / RECORD_REL
        local_file = proj / LOCAL_RECORD_REL

        # (a) --dry-run with --mode 3 and --guideline previews both and changes nothing
        dry = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--mode", "3", "--guideline", str(master_file), "--dry-run"],
            env=env_tested,
        )
        assert dry.returncode == 0, f"S28(a) --dry-run failed: {dry.stdout} {dry.stderr}"
        assert "Work mode: will set to 3 (Antigravity only)." in dry.stdout, (
            f"S28(a) preview missing work-mode line: {dry.stdout!r}"
        )
        assert "Guideline copy: will copy" in dry.stdout, f"S28(a) preview missing guideline line: {dry.stdout!r}"
        assert not mode_file.exists() and not guideline_copy.exists() and not board_file.exists(), (
            "S28(a) --dry-run created files"
        )

        # (b) Fresh install with --mode 3 and --guideline: mode file 3, board line, guideline bytes + SHA-256, .gitignore
        ins = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--mode", "3", "--guideline", str(master_file)],
            env=env_tested,
        )
        assert ins.returncode == 0, f"S28(b) install failed: {ins.stdout} {ins.stderr}"
        assert "Work mode: set to 3 (Antigravity only)." in ins.stdout, f"S28(b) missing mode summary: {ins.stdout!r}"
        assert "Guideline copy: copied" in ins.stdout, f"S28(b) missing guideline summary: {ins.stdout!r}"
        mode_data = json.loads(read_signal_bytes(mode_file).decode("utf-8"))
        assert mode_data["mode"] == 3 and mode_data["by"] == "Claude Code", f"S28(b) bad mode file: {mode_data}"
        assert mode_data["history"][0]["reason"] == "set at install", f"S28(b) bad reason: {mode_data['history']}"
        board_txt = board_file.read_text(encoding="utf-8")
        assert "<!-- work-mode:begin -->" in board_txt and "> **Work mode:** 3, Antigravity only (" in board_txt, (
            f"S28(b) board missing mode 3 line: {board_txt!r}"
        )
        assert guideline_copy.is_file() and guideline_copy.read_bytes() == master_v1, (
            "S28(b) guideline copy missing or bytes mismatch"
        )
        rec = json.loads(rec_file.read_text(encoding="utf-8"))
        assert rec.get("guideline_sha256") == sha256_file(master_file), (
            f"S28(b) guideline_sha256 mismatch in installed.json: {rec.get('guideline_sha256')}"
        )
        assert "scripts/workmode.py" in rec.get("files", {}), "S28(b) scripts/workmode.py missing from installed.json"
        gi_lines = [ln.strip() for ln in (proj / ".gitignore").read_text(encoding="utf-8").splitlines()]
        assert ".antigravity-kit/guideline/" in gi_lines, f"S28(b) .gitignore missing guideline/: {gi_lines}"
        if git_exe:
            st = run_sub(
                [git_exe, "status", "--porcelain", "--untracked-files=all"],
                cwd=proj,
                env=_git_env_for_project(proj),
            )
            assert st.returncode == 0, f"S28(b) git status failed: {st.stdout} {st.stderr}"
            assert ".antigravity-kit/guideline" not in st.stdout, (
                f"S28(b) git status listed ignored guideline copy: {st.stdout!r}"
            )

        # (c) --quick shows Work mode 3 PASS and guideline copy PASS (matching master), then WARN when master changes
        st_py = str(proj / "scripts" / "selftest.py")
        local_file.write_text(json.dumps({"kit_path": str(fake_kit_dir)}, indent=2) + "\n", encoding="utf-8")
        q1 = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q1.returncode == 0, f"S28(c) --quick failed: {q1.stdout}"
        assert "PASS: Work mode 3 (Antigravity only)." in q1.stdout, f"S28(c) missing mode PASS: {q1.stdout!r}"
        assert "PASS: Guideline copy matches the master guideline." in q1.stdout, (
            f"S28(c) missing guideline match PASS: {q1.stdout!r}"
        )

        # Update master to v2 -> --quick warns out of date (still exit 0)
        master_file.write_bytes(master_v2)
        q2 = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q2.returncode == 0, f"S28(c) --quick out-of-date failed: {q2.stdout}"
        assert "WARN: your guideline copy is out of date" in q2.stdout, (
            f"S28(c) missing out-of-date guideline WARN: {q2.stdout!r}"
        )

        # (d) Upgrade without --mode keeps mode 3 and updates guideline copy to v2
        upg1 = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--guideline", str(master_file)],
            env=env_tested,
        )
        assert upg1.returncode == 0, f"S28(d) upgrade failed: {upg1.stdout} {upg1.stderr}"
        assert "Work mode: kept 3 (Antigravity only)." in upg1.stdout, f"S28(d) missing kept line: {upg1.stdout!r}"
        assert "Guideline copy: updated" in upg1.stdout, f"S28(d) missing updated guideline line: {upg1.stdout!r}"
        assert json.loads(read_signal_bytes(mode_file).decode("utf-8"))["mode"] == 3, "S28(d) upgrade changed mode 3"
        assert guideline_copy.read_bytes() == master_v2, "S28(d) guideline copy not updated to v2"
        rec_upg = json.loads(rec_file.read_text(encoding="utf-8"))
        assert rec_upg.get("guideline_sha256") == sha256_file(master_file), "S28(d) guideline_sha256 not updated"

        # (e) Upgrade with --mode 2 prints NOTE and keeps mode 3
        upg2 = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--mode", "2", "--guideline", str(master_file)],
            env=env_tested,
        )
        assert upg2.returncode == 0, f"S28(e) upgrade --mode 2 failed: {upg2.stdout} {upg2.stderr}"
        assert "NOTE: work mode stays 3; switch with /work-mode." in upg2.stdout, (
            f"S28(e) missing NOTE line: {upg2.stdout!r}"
        )
        assert json.loads(read_signal_bytes(mode_file).decode("utf-8"))["mode"] == 3, (
            "S28(e) --mode 2 overwrote existing mode 3"
        )

        # (f) Missing guideline copy -> --quick warns (never FAIL) and --coder checks guideline + workmode.py show
        guideline_copy.unlink()
        local_file.write_text(json.dumps({"kit_path": str(fake_kit_dir)}, indent=2) + "\n", encoding="utf-8")
        q3 = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q3.returncode == 0, f"S28(f) --quick missing guideline failed: {q3.stdout}"
        assert any(ln.startswith("WARN:") and "no guideline copy" in ln.lower() for ln in q3.stdout.splitlines()), (
            f"S28(f) --quick missing no-guideline-copy WARN: {q3.stdout!r}"
        )

        # Re-copy guideline and verify --remove deletes copy, folder, work-mode.json, and workmode.py
        upg3 = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--guideline", str(master_file)],
            env=env_tested,
        )
        assert upg3.returncode == 0 and guideline_copy.is_file()

        rem = run_sub([sys.executable, install_py, str(proj), "--remove"], env=env_tested)
        assert rem.returncode == 0, f"S28(g) --remove failed: {rem.stdout} {rem.stderr}"
        assert not guideline_copy.exists() and not (proj / ".antigravity-kit" / "guideline").exists(), (
            "S28(g) --remove left guideline copy or folder behind"
        )
        assert not mode_file.exists(), "S28(g) --remove left work-mode.json behind"
        assert not (proj / "scripts" / "workmode.py").exists(), "S28(g) --remove left workmode.py behind"
        assert "<!-- work-mode:begin -->" not in board_file.read_text(encoding="utf-8"), (
            "S28(g) --remove left work-mode block in board"
        )

        # (h) Missing guideline source at install -> WARN line and install still succeeds
        proj_miss = tmp_root / "S28 missing guideline"
        proj_miss.mkdir()
        missing_src = tmp_root / "S28 master" / "does-not-exist.md"
        dry_miss = run_sub(
            [sys.executable, install_py, str(proj_miss), "--skip-venv", "--guideline", str(missing_src), "--dry-run"],
            env=env_tested,
        )
        assert dry_miss.returncode == 0 and "not found" in dry_miss.stdout.lower(), (
            f"S28(h) --dry-run missing guideline unexpected: {dry_miss.stdout!r}"
        )
        ins_miss = run_sub(
            [sys.executable, install_py, str(proj_miss), "--skip-venv", "--guideline", str(missing_src)],
            env=env_tested,
        )
        assert ins_miss.returncode == 0, f"S28(h) install with missing guideline failed: {ins_miss.stdout}"
        assert any(
            ln.startswith("WARN:") and "work mode 3 needs your guideline" in ln.lower()
            for ln in ins_miss.stdout.splitlines()
        ), f"S28(h) missing expected WARN line: {ins_miss.stdout!r}"
        assert not (proj_miss / GUIDELINE_COPY_REL).exists(), "S28(h) unexpected guideline copy created"

        return (
            "--mode 3 sets mode+board, upgrade keeps 3, --mode 2 prints NOTE, --dry-run previews cleanly, "
            "guideline copy/update/missing WARN/.gitignore/--quick/--remove all verified"
        )

    # S29: setup commands (fresh setup, placeholder replaced, no BOM, repeat up-to-date,
    # changed master + safety copy, other skills untouched, extra file NOTE, --dry-run, --check,
    # CLAUDE.md missing/non-loading/loading WARN, read-only atomic refusal, empty personal-commands FAIL)
    def s29() -> str:
        src_setup = kit_dir / "setup_commands.py"
        assert src_setup.is_file(), "antigravity-kit/setup_commands.py is missing"

        fake_guideline = tmp_root / "S29 Guideline Folder"
        fake_kit = fake_guideline / "antigravity-kit"
        fake_masters = fake_kit / "personal-commands"
        fake_home = tmp_root / "S29 fake home"
        (fake_masters / "start-project").mkdir(parents=True)
        (fake_masters / "work-mode").mkdir(parents=True)
        fake_home.mkdir(parents=True)

        fake_setup = fake_kit / "setup_commands.py"
        shutil.copy2(src_setup, fake_setup)

        guideline_win = str(fake_guideline.resolve()).replace("/", "\\").rstrip("\\")
        expected_guideline_file_win = f"{guideline_win}\\CLAUDE-Ansell.md"
        expected_at_line = "@" + expected_guideline_file_win.replace("\\", "/").replace(" ", "\\ ")
        expected_claude_md_win = str((fake_home / ".claude" / "CLAUDE.md").resolve()).replace("/", "\\")

        sp_v1 = "---\nname: start-project\n---\nRead {{GUIDELINE_DIR}}\\START-PROMPT.md\n"
        wm_v1 = "---\nname: work-mode\n---\nUse {{GUIDELINE_DIR}}\\antigravity-kit\n"
        wm_setup_v1 = "# Work mode setup\nFolder: {{GUIDELINE_DIR}}\n"
        (fake_masters / "start-project" / "SKILL.md").write_bytes(sp_v1.encode("utf-8"))
        (fake_masters / "work-mode" / "SKILL.md").write_bytes(wm_v1.encode("utf-8"))
        (fake_masters / "work-mode" / "setup.md").write_bytes(wm_setup_v1.encode("utf-8"))

        # Different command folder in skills/ must never be touched byte for byte.
        skills_dir = fake_home / ".claude" / "skills"
        other_cmd_file = skills_dir / "other-tool" / "SKILL.md"
        other_cmd_file.parent.mkdir(parents=True)
        other_cmd_bytes = b"# Owner other command\r\nDo not touch.\r\n"
        other_cmd_file.write_bytes(other_cmd_bytes)

        def run_sc(*sargs: str) -> subprocess.CompletedProcess[str]:
            return run_sub([sys.executable, str(fake_setup), "--home", str(fake_home), *sargs])

        # (a) --check before setup -> exit 1, COMMANDS: missing with both names, changes nothing
        before_home = snapshot_hashes(fake_home)
        c0 = run_sc("--check")
        assert c0.returncode == 1, f"S29(a) --check before setup expected exit 1: {c0.stdout} {c0.stderr}"
        assert "COMMANDS: missing: start-project, work-mode" in c0.stdout, (
            f"S29(a) missing expected COMMANDS: missing line: {c0.stdout!r}"
        )
        assert "Run:" in c0.stdout and "setup_commands.py" in c0.stdout, (
            f"S29(a) missing Run line: {c0.stdout!r}"
        )
        assert snapshot_hashes(fake_home) == before_home, "S29(a) --check changed files"

        # (b) --dry-run before setup -> exit 0, preview tense, CLAUDE.md WARN, changes nothing
        d0 = run_sc("--dry-run")
        assert d0.returncode == 0, f"S29(b) --dry-run failed: {d0.stdout} {d0.stderr}"
        assert "Will create:" in d0.stdout and "Created:" not in d0.stdout, (
            f"S29(b) expected preview tense: {d0.stdout!r}"
        )
        assert expected_at_line in d0.stdout.splitlines(), (
            f"S29(b) missing exact @ line in WARN: {d0.stdout!r}"
        )
        assert snapshot_hashes(fake_home) == before_home, "S29(b) --dry-run modified files"
        assert not (fake_guideline / ".backups").exists(), "S29(b) --dry-run created .backups"

        # (c) Fresh setup -> creates both commands with folder filled in, no '{{', no BOM, no backup, CLAUDE.md WARN
        r1 = run_sc()
        assert r1.returncode == 0, f"S29(c) fresh setup failed: {r1.stdout} {r1.stderr}"
        assert "Created:" in r1.stdout and "Will create:" not in r1.stdout, (
            f"S29(c) expected past tense: {r1.stdout!r}"
        )
        assert "RESULT: PASS" in r1.stdout, f"S29(c) missing RESULT: PASS: {r1.stdout!r}"
        warn_heading = (
            f"WARN: your personal Claude settings don't load the guideline yet. "
            f"Add this line to {expected_claude_md_win}:"
        )
        r1_lines = r1.stdout.splitlines()
        assert warn_heading in r1_lines, f"S29(c) missing CLAUDE.md WARN heading: {r1.stdout!r}"
        warn_idx = r1_lines.index(warn_heading)
        assert warn_idx + 1 < len(r1_lines), f"S29(c) missing suggested @ line after WARN heading: {r1.stdout!r}"
        suggested_line = r1_lines[warn_idx + 1]
        assert suggested_line == expected_at_line, (
            f"S29(c) unexpected suggested @ line: got={suggested_line!r}, expected={expected_at_line!r}"
        )
        assert suggested_line.startswith("@"), f"S29(c) suggested line does not start with @: {suggested_line!r}"
        assert "\\" not in suggested_line.replace("\\ ", ""), (
            f"S29(c) suggested line has a backslash not before a space: {suggested_line!r}"
        )
        assert suggested_line[1:].replace("\\ ", " ").replace("/", "\\") == expected_guideline_file_win, (
            f"S29(c) suggested line round-trip failed: {suggested_line!r}"
        )
        assert not (fake_guideline / ".backups").exists(), "S29(c) fresh setup unexpectedly created .backups"

        sp_dst = skills_dir / "start-project" / "SKILL.md"
        wm_dst = skills_dir / "work-mode" / "SKILL.md"
        wm_setup_dst = skills_dir / "work-mode" / "setup.md"
        for fpath in (sp_dst, wm_dst, wm_setup_dst):
            assert fpath.is_file(), f"S29(c) missing installed file: {fpath}"
            raw = fpath.read_bytes()
            assert not raw.startswith(UTF8_BOM), f"S29(c) file has UTF-8 BOM: {fpath}"
            txt = raw.decode("utf-8")
            assert "{{" not in txt, f"S29(c) placeholder left in {fpath}: {txt!r}"
            assert guideline_win in txt, f"S29(c) guideline folder not filled in {fpath}: {txt!r}"
        assert sp_dst.read_bytes() == sp_v1.replace("{{GUIDELINE_DIR}}", guideline_win).encode("utf-8")
        assert other_cmd_file.read_bytes() == other_cmd_bytes, "S29(c) other-tool command was modified"

        # (d) --check now returns exit 0, COMMANDS: up to date
        c1 = run_sc("--check")
        assert c1.returncode == 0 and "COMMANDS: up to date" in c1.stdout.splitlines(), (
            f"S29(d) --check after setup unexpected: exit={c1.returncode} out={c1.stdout!r}"
        )

        # (e) Second run with nothing changed -> "Up to date. Nothing changed.", exit 0, no safety copy
        r2 = run_sc()
        assert r2.returncode == 0, f"S29(e) second run failed: {r2.stdout} {r2.stderr}"
        assert "Up to date. Nothing changed." in r2.stdout, (
            f"S29(e) missing 'Up to date. Nothing changed.': {r2.stdout!r}"
        )
        assert not (fake_guideline / ".backups").exists(), "S29(e) second run created .backups"

        # (f) Non-loading CLAUDE.md -> WARN with exact line, CLAUDE.md untouched; loading CLAUDE.md -> no WARN
        claude_md = fake_home / ".claude" / "CLAUDE.md"
        non_loading_bytes = b"# Personal settings\n@D:\\Other\\ Folder\\CLAUDE-Ansell.md\n"
        claude_md.write_bytes(non_loading_bytes)
        r_nl = run_sc()
        assert r_nl.returncode == 0, f"S29(f) non-loading run failed: {r_nl.stdout}"
        assert "WARN: your personal Claude settings don't load the guideline yet." in r_nl.stdout, (
            f"S29(f) missing WARN for non-loading CLAUDE.md: {r_nl.stdout!r}"
        )
        assert expected_at_line in r_nl.stdout.splitlines(), (
            f"S29(f) missing exact @ line for non-loading CLAUDE.md: {r_nl.stdout!r}"
        )
        assert claude_md.read_bytes() == non_loading_bytes, "S29(f) setup modified CLAUDE.md"

        loading_bytes = f"# Personal settings\n{suggested_line}\n".encode("utf-8")
        claude_md.write_bytes(loading_bytes)
        r_ld = run_sc()
        assert r_ld.returncode == 0, f"S29(f) loading run failed: {r_ld.stdout}"
        assert "WARN:" not in r_ld.stdout, f"S29(f) unexpected WARN when CLAUDE.md loads guideline: {r_ld.stdout!r}"
        assert claude_md.read_bytes() == loading_bytes, "S29(f) setup modified loading CLAUDE.md"

        # (g) Extra file in a target command folder is kept byte-for-byte with a NOTE
        extra_file = skills_dir / "work-mode" / "my-notes.txt"
        extra_bytes = b"Owner extra note.\n"
        extra_file.write_bytes(extra_bytes)
        r_ex = run_sc()
        assert r_ex.returncode == 0, f"S29(g) extra-file run failed: {r_ex.stdout}"
        assert any(ln.startswith("NOTE:") and "work-mode/my-notes.txt" in ln for ln in r_ex.stdout.splitlines()), (
            f"S29(g) missing NOTE for extra file: {r_ex.stdout!r}"
        )
        assert extra_file.read_bytes() == extra_bytes, "S29(g) extra file altered"
        c_ex = run_sc("--check")
        assert c_ex.returncode == 0 and "COMMANDS: up to date" in c_ex.stdout.splitlines(), (
            f"S29(g) extra file broke --check: exit={c_ex.returncode} out={c_ex.stdout!r}"
        )

        # (h) Changed master -> --check exit 1 with right name, --dry-run changes nothing, real run replaces + backs up old
        sp_v1_installed_bytes = sp_dst.read_bytes()
        sp_v2 = "---\nname: start-project\n---\nUpdated v2: {{GUIDELINE_DIR}}\\START-PROMPT.md\n"
        (fake_masters / "start-project" / "SKILL.md").write_bytes(sp_v2.encode("utf-8"))

        c2 = run_sc("--check")
        assert c2.returncode == 1, f"S29(h) --check expected exit 1 after master edit: {c2.stdout}"
        assert "COMMANDS: out of date: start-project" in c2.stdout.splitlines(), (
            f"S29(h) wrong out-of-date line: {c2.stdout!r}"
        )
        assert "work-mode" not in c2.stdout, f"S29(h) unchanged work-mode listed as out of date: {c2.stdout!r}"

        snap_before_dry = snapshot_hashes(fake_home)
        d2 = run_sc("--dry-run")
        assert d2.returncode == 0 and "Will replace" in d2.stdout and "start-project/SKILL.md" in d2.stdout, (
            f"S29(h) --dry-run unexpected: exit={d2.returncode} out={d2.stdout!r}"
        )
        assert snapshot_hashes(fake_home) == snap_before_dry, "S29(h) --dry-run changed files"
        assert not (fake_guideline / ".backups").exists(), "S29(h) --dry-run created .backups"

        r3 = run_sc()
        assert r3.returncode == 0 and "RESULT: PASS" in r3.stdout and "Replaced" in r3.stdout, (
            f"S29(h) update run failed: exit={r3.returncode} out={r3.stdout!r}"
        )
        assert sp_dst.read_bytes() == sp_v2.replace("{{GUIDELINE_DIR}}", guideline_win).encode("utf-8"), (
            "S29(h) start-project/SKILL.md was not updated to v2"
        )
        backups = list((fake_guideline / ".backups").glob("commands-*/start-project/SKILL.md"))
        assert len(backups) == 1 and backups[0].read_bytes() == sp_v1_installed_bytes, (
            f"S29(h) old start-project/SKILL.md not found in safety copy: {backups}"
        )
        assert other_cmd_file.read_bytes() == other_cmd_bytes, "S29(h) other-tool touched during update"
        assert extra_file.read_bytes() == extra_bytes, "S29(h) extra file touched during update"

        # (i) Unwritable target file -> FAIL naming file, exit 1, nothing half-done
        sp_v3 = "---\nname: start-project\n---\nUpdated v3: {{GUIDELINE_DIR}}\n"
        wm_v2 = "---\nname: work-mode\n---\nUpdated v2: {{GUIDELINE_DIR}}\n"
        (fake_masters / "start-project" / "SKILL.md").write_bytes(sp_v3.encode("utf-8"))
        (fake_masters / "work-mode" / "SKILL.md").write_bytes(wm_v2.encode("utf-8"))
        snap_before_ro = snapshot_hashes(fake_home)
        backups_before_ro = list((fake_guideline / ".backups").glob("commands-*"))
        os.chmod(wm_dst, stat.S_IREAD)
        try:
            r_ro = run_sc()
            assert r_ro.returncode == 1, f"S29(i) expected exit 1 on read-only target: {r_ro.stdout}"
            assert any(ln.startswith("FAIL:") and "work-mode/SKILL.md" in ln for ln in r_ro.stdout.splitlines()), (
                f"S29(i) missing FAIL naming work-mode/SKILL.md: {r_ro.stdout!r}"
            )
            assert snapshot_hashes(fake_home) == snap_before_ro, (
                "S29(i) partial write occurred despite unwritable target"
            )
            assert list((fake_guideline / ".backups").glob("commands-*")) == backups_before_ro, (
                "S29(i) created backup despite unwritable refusal"
            )
        finally:
            os.chmod(wm_dst, stat.S_IREAD | stat.S_IWRITE)

        # (j) Empty personal-commands/ -> FAIL exit 1
        empty_kit = tmp_root / "S29 empty kit" / "antigravity-kit"
        (empty_kit / "personal-commands").mkdir(parents=True)
        empty_setup = empty_kit / "setup_commands.py"
        shutil.copy2(src_setup, empty_setup)
        r_empty = run_sub([sys.executable, str(empty_setup), "--home", str(fake_home)])
        assert r_empty.returncode == 1 and any(ln.startswith("FAIL:") for ln in r_empty.stdout.splitlines()), (
            f"S29(j) expected FAIL exit 1 for empty personal-commands/: exit={r_empty.returncode} out={r_empty.stdout!r}"
        )

        return (
            "fresh setup fills {{GUIDELINE_DIR}} without BOM; repeat up to date without backup; "
            "changed master backs up old file; other skills untouched; extra file NOTE; --dry-run, --check, "
            "CLAUDE.md WARN/no-WARN, read-only atomic refusal, and empty personal-commands FAIL all verified"
        )

    # S30: push check options (--repo and --words check another repository with another list)
    def s30() -> str:
        git_exe = shutil.which("git")
        if not git_exe:
            return "skipped (git not found on this PC)"

        host_proj = tmp_root / "S30 host project"
        host_proj.mkdir()
        ins = run_sub([sys.executable, install_py, str(host_proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S30 install failed: {ins.stdout} {ins.stderr}"
        pushcheck_py = host_proj / "scripts" / "pushcheck.py"

        other_repo = tmp_root / "S30 other repo"
        other_repo.mkdir()
        repo_env = _git_env_for_project(other_repo)

        def git(*gargs: str) -> subprocess.CompletedProcess[str]:
            res = run_sub([git_exe, *gargs], cwd=other_repo, env=repo_env)
            assert res.returncode == 0, f"S30 git {' '.join(gargs)} failed: {res.stdout} {res.stderr}"
            return res

        git("init")
        git("config", "user.name", "Test Owner")
        git("config", "user.email", "owner@example.invalid")

        secret_word = "Private" + "GammaWord"
        words_file = tmp_root / "S30 words folder" / "custom-words.txt"
        words_file.parent.mkdir(parents=True)
        words_file.write_text(f"# S30 list\n{secret_word}\n", encoding="utf-8")

        # (a) Clean commit in other_repo passes with --repo and --words
        (other_repo / "readme.txt").write_text("Clean repository file\n", encoding="utf-8")
        git("add", "readme.txt")
        git("commit", "-m", "Initial clean commit")

        pc_clean = run_sub([
            sys.executable, str(pushcheck_py), "--repo", str(other_repo), "--words", str(words_file),
        ])
        assert pc_clean.returncode == 0 and "RESULT: PASS" in pc_clean.stdout, (
            f"S30(a) clean --repo/--words failed: exit={pc_clean.returncode} out={pc_clean.stdout!r} err={pc_clean.stderr!r}"
        )

        # (b) Commit with private word fails without showing the word
        (other_repo / "notes.txt").write_text(f"Contains {secret_word} here\n", encoding="utf-8")
        git("add", "notes.txt")
        git("commit", "-m", "Add notes")

        pc_fail = run_sub([
            sys.executable, str(pushcheck_py), "--repo", str(other_repo), "--words", str(words_file),
        ])
        combined = pc_fail.stdout + "\n" + pc_fail.stderr
        assert pc_fail.returncode == 1 and "RESULT: FAIL" in pc_fail.stdout, (
            f"S30(b) expected FAIL for private word: exit={pc_fail.returncode} out={pc_fail.stdout!r}"
        )
        assert "notes.txt line 1: private word 1" in pc_fail.stdout, (
            f"S30(b) missing expected finding line: {pc_fail.stdout!r}"
        )
        assert secret_word.lower() not in combined.lower(), (
            f"S30(b) private word leaked in output: {combined!r}"
        )

        # (c) Non-existent --repo exits 2 cleanly
        pc_missing = run_sub([
            sys.executable, str(pushcheck_py), "--repo", str(tmp_root / "S30 no such repo"),
        ])
        assert pc_missing.returncode == 2, (
            f"S30(c) expected exit 2 for missing --repo: exit={pc_missing.returncode} out={pc_missing.stdout!r}"
        )

        return "--repo and --words check another repository with a separate list (clean passes, private word fails without leaking)"

    # S31: commands in the quick check (PASS up to date, WARN after master edit, silent without setup_commands.py)
    def s31() -> str:
        src_setup = kit_dir / "setup_commands.py"
        assert src_setup.is_file(), "antigravity-kit/setup_commands.py is missing"

        fake_guideline = tmp_root / "S31 Guideline Folder"
        fake_kit = fake_guideline / "antigravity-kit"
        fake_masters = fake_kit / "personal-commands"
        fake_home = tmp_root / "S31 fake home"
        (fake_masters / "start-project").mkdir(parents=True)
        (fake_masters / "work-mode").mkdir(parents=True)
        fake_home.mkdir(parents=True)

        fake_setup = fake_kit / "setup_commands.py"
        shutil.copy2(src_setup, fake_setup)
        (fake_kit / "kit.json").write_text(json.dumps(kit_meta, indent=2) + "\n", encoding="utf-8")
        (fake_masters / "start-project" / "SKILL.md").write_text(
            "# Start project\n{{GUIDELINE_DIR}}\n", encoding="utf-8",
        )
        (fake_masters / "work-mode" / "SKILL.md").write_text(
            "# Work mode\n{{GUIDELINE_DIR}}\n", encoding="utf-8",
        )

        proj = tmp_root / "S31 project"
        proj.mkdir()
        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S31 install failed: {ins.stdout} {ins.stderr}"
        (proj / LOCAL_RECORD_REL).write_text(json.dumps({"kit_path": str(fake_kit)}, indent=2) + "\n", encoding="utf-8")

        r_setup = run_sub([sys.executable, str(fake_setup), "--home", str(fake_home)])
        assert r_setup.returncode == 0, f"S31 initial setup_commands failed: {r_setup.stdout} {r_setup.stderr}"

        st_py = str(proj / "scripts" / "selftest.py")
        env_s31 = {"ANTIGRAVITY_EXT_DIR": str(ext_tested_dir), "USERPROFILE": str(fake_home)}

        # (a) Up to date -> PASS line
        q1 = run_sub([sys.executable, st_py, "--quick"], env=env_s31)
        assert q1.returncode == 0, f"S31(a) --quick failed: {q1.stdout} {q1.stderr}"
        assert "PASS: Your personal commands are up to date." in q1.stdout.splitlines(), (
            f"S31(a) missing personal commands PASS line: {q1.stdout!r}"
        )

        # (b) Master changes -> WARN line naming the command and Run: ... setup_commands.py (still exit 0)
        (fake_masters / "start-project" / "SKILL.md").write_text(
            "# Start project v2\n{{GUIDELINE_DIR}}\n", encoding="utf-8",
        )
        q2 = run_sub([sys.executable, st_py, "--quick"], env=env_s31)
        assert q2.returncode == 0, f"S31(b) --quick failed on out-of-date commands: {q2.stdout}"
        setup_win = str(fake_setup.resolve()).replace("/", "\\")
        warn_lines = [ln for ln in q2.stdout.splitlines() if ln.startswith("WARN:")]
        assert any(
            "your personal commands are out of date (start-project). Run:" in ln and f'"{setup_win}"' in ln
            for ln in warn_lines
        ), f"S31(b) missing expected WARN line: {q2.stdout!r}"

        # (c) Broken setup_commands.py -> no line, exit 0 (never FAIL)
        fake_setup.write_text("def broken(:\n", encoding="utf-8")
        q_broken = run_sub([sys.executable, st_py, "--quick"], env=env_s31)
        assert q_broken.returncode == 0, f"S31(c) --quick failed on broken setup_commands.py: {q_broken.stdout}"
        assert "personal commands" not in q_broken.stdout.lower() and "setup_commands.py" not in q_broken.stdout, (
            f"S31(c) unexpected commands line on broken setup_commands.py: {q_broken.stdout!r}"
        )

        # (d) Kit without setup_commands.py -> no line, exit 0
        fake_setup.unlink()
        q3 = run_sub([sys.executable, st_py, "--quick"], env=env_s31)
        assert q3.returncode == 0, f"S31(d) --quick failed without setup_commands.py: {q3.stdout}"
        assert "personal commands" not in q3.stdout.lower() and "setup_commands.py" not in q3.stdout, (
            f"S31(d) unexpected commands line when setup_commands.py is absent: {q3.stdout!r}"
        )

        return "--quick prints PASS when up to date, WARN with command names and Run line when out of date, and stays silent when setup_commands.py is broken or absent"

    def make_fake_ui_styles_master(master_dir: Path, include_palettes: bool = True) -> None:
        (master_dir / "styles").mkdir(parents=True, exist_ok=True)
        (master_dir / "demo" / "styles").mkdir(parents=True, exist_ok=True)
        (master_dir / "pictures" / "palettes").mkdir(parents=True, exist_ok=True)
        (master_dir / "private").mkdir(parents=True, exist_ok=True)
        (master_dir / "README.md").write_text("# UI styles\n", encoding="utf-8")
        (master_dir / "CONTRACT-TEMPLATE.md").write_text("# Contract template\n", encoding="utf-8")
        (master_dir / "styles.json").write_text('{"styles": [{"slug": "glass"}, {"slug": "retro"}]}\n', encoding="utf-8")
        if include_palettes:
            (master_dir / "palettes.json").write_text('{"palettes": [{"slug": "ocean-calm"}]}\n', encoding="utf-8")
        (master_dir / "styles" / "glass.md").write_text("# Glass\n", encoding="utf-8")
        (master_dir / "styles" / "retro.md").write_text("# Retro\n", encoding="utf-8")
        (master_dir / "demo" / "styles" / "glass.css").write_text(":root { --bg: #eef2ff; }\n", encoding="utf-8")
        (master_dir / "demo" / "styles" / "retro.css").write_text(":root { --bg: #fdf6e3; }\n", encoding="utf-8")
        # Non-allowlisted files that must NEVER be copied
        (master_dir / "demo" / "index.html").write_text("<html></html>\n", encoding="utf-8")
        (master_dir / "demo" / "palettes.html").write_text("<html></html>\n", encoding="utf-8")
        (master_dir / "demo" / "palette-custom.html").write_text("<html></html>\n", encoding="utf-8")
        (master_dir / "demo" / "demo.js").write_text("console.log('demo');\n", encoding="utf-8")
        (master_dir / "demo" / "palette-pages.js").write_text("console.log('palettes');\n", encoding="utf-8")
        (master_dir / "demo" / "base.css").write_text("body { margin: 0; }\n", encoding="utf-8")
        (master_dir / "pictures" / "glass-pc-light.jpg").write_bytes(b"\xff\xd8\xff\xe0FAKEJPG")
        (master_dir / "pictures" / "palettes" / "card-ocean-calm.jpg").write_bytes(b"\xff\xd8\xff\xe0PALJPG")
        (master_dir / "private" / "sources.txt").write_text("glass | Example | https://example.invalid\n", encoding="utf-8")
        (master_dir / "private" / "glass-1.jpg").write_bytes(b"\xff\xd8\xff\xe0PRIVATEJPG")

    # S32: style database copy (text only including palettes.json, no pictures/private, checksums, --dry-run, --quick PASS)
    def s32() -> str:
        master = tmp_root / "S32 master ui-styles"
        make_fake_ui_styles_master(master)

        fake_kit_dir = tmp_root / "S32 fake kit"
        fake_kit_dir.mkdir()
        fake_meta = dict(kit_meta)
        fake_meta["ui_styles_dir"] = "../S32 master ui-styles"
        (fake_kit_dir / "kit.json").write_text(json.dumps(fake_meta, indent=2) + "\n", encoding="utf-8")

        proj = tmp_root / "S32 style copy"
        proj.mkdir()
        copy_dir = proj / UI_STYLES_COPY_REL

        # (a) --dry-run previews style database copy without writing anything
        dry = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--ui-styles", str(master), "--dry-run"],
            env=env_tested,
        )
        assert dry.returncode == 0, f"S32(a) --dry-run failed: {dry.stdout} {dry.stderr}"
        assert "Style database copy: will copy 8 text file(s)" in dry.stdout, (
            f"S32(a) --dry-run missing style database preview: {dry.stdout!r}"
        )
        assert not copy_dir.exists(), "S32(a) --dry-run created ui-styles folder"

        # (b) Real install copies exact 8 text files (including palettes.json), skips pictures/private/demo-html-js-base, records checksums
        ins = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--ui-styles", str(master)],
            env=env_tested,
        )
        assert ins.returncode == 0, f"S32(b) install failed: {ins.stdout} {ins.stderr}"
        assert "Style database copy: copied 8 text file(s)" in ins.stdout, (
            f"S32(b) missing style database summary: {ins.stdout!r}"
        )
        expected_rels = {
            "README.md",
            "CONTRACT-TEMPLATE.md",
            "styles.json",
            "palettes.json",
            "styles/glass.md",
            "styles/retro.md",
            "demo/styles/glass.css",
            "demo/styles/retro.css",
        }
        copied_rels = {
            p.relative_to(copy_dir).as_posix()
            for p in copy_dir.rglob("*")
            if p.is_file()
        }
        assert copied_rels == expected_rels, f"S32(b) copied files mismatch: {copied_rels!r}"
        assert not (copy_dir / "pictures").exists(), "S32(b) pictures/ was copied"
        assert not (copy_dir / "private").exists(), "S32(b) private/ was copied"
        assert not (copy_dir / "demo" / "index.html").exists(), "S32(b) demo/index.html was copied"
        assert not (copy_dir / "demo" / "palettes.html").exists(), "S32(b) demo/palettes.html was copied"
        assert not (copy_dir / "demo" / "palette-custom.html").exists(), "S32(b) demo/palette-custom.html was copied"
        assert not (copy_dir / "demo" / "palette-pages.js").exists(), "S32(b) demo/palette-pages.js was copied"

        rec = json.loads((proj / RECORD_REL).read_text(encoding="utf-8"))
        recorded_ui = rec.get("ui_styles_files", {})
        assert set(recorded_ui.keys()) == expected_rels, f"S32(b) installed.json ui_styles_files mismatch: {recorded_ui!r}"
        for rel in expected_rels:
            assert recorded_ui[rel] == sha256_file(master / rel), f"S32(b) checksum mismatch for {rel}"

        # (c) --quick reports PASS matching master
        (proj / LOCAL_RECORD_REL).write_text(json.dumps({"kit_path": str(fake_kit_dir)}, indent=2) + "\n", encoding="utf-8")
        q = run_sub([sys.executable, str(proj / "scripts" / "selftest.py"), "--quick"], env=env_tested)
        assert q.returncode == 0, f"S32(c) --quick failed: {q.stdout}"
        assert "PASS: Style database copy matches the master." in q.stdout.splitlines(), (
            f"S32(c) missing style database PASS line: {q.stdout!r}"
        )

        return "--dry-run previews; install copies 8 text files (including palettes.json) with checksums, skips pictures/private, and --quick passes"

    # S33: style database upgrade (updates changed, adds new, removes stale recorded file only, keeps owner file)
    def s33() -> str:
        master = tmp_root / "S33 master ui-styles"
        make_fake_ui_styles_master(master)

        fake_kit_dir = tmp_root / "S33 fake kit"
        fake_kit_dir.mkdir()
        fake_meta = dict(kit_meta)
        fake_meta["ui_styles_dir"] = "../S33 master ui-styles"
        (fake_kit_dir / "kit.json").write_text(json.dumps(fake_meta, indent=2) + "\n", encoding="utf-8")

        proj = tmp_root / "S33 style upgrade"
        proj.mkdir()
        copy_dir = proj / UI_STYLES_COPY_REL

        ins = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--ui-styles", str(master)],
            env=env_tested,
        )
        assert ins.returncode == 0, f"S33 initial install failed: {ins.stdout}"

        # Owner adds their own unrecorded file inside .antigravity-kit/guideline/ui-styles/
        owner_note = copy_dir / "my-local-note.md"
        owner_note_bytes = b"# Owner personal note\nKeep me on upgrade.\n"
        owner_note.write_bytes(owner_note_bytes)

        # Master edits glass.md and palettes.json, adds tactile.md + tactile.css, and drops retro.md + retro.css
        (master / "styles" / "glass.md").write_text("# Glass v2\nUpdated rules.\n", encoding="utf-8")
        (master / "palettes.json").write_text(
            '{"palettes": [{"slug": "ocean-calm"}, {"slug": "warm-sand"}]}\n', encoding="utf-8"
        )
        (master / "styles" / "tactile.md").write_text("# Tactile\n", encoding="utf-8")
        (master / "demo" / "styles" / "tactile.css").write_text(":root { --bg: #ece8e0; }\n", encoding="utf-8")
        (master / "styles" / "retro.md").unlink()
        (master / "demo" / "styles" / "retro.css").unlink()

        # (a) --quick now warns out of date (WARN, exit 0, never FAIL)
        (proj / LOCAL_RECORD_REL).write_text(json.dumps({"kit_path": str(fake_kit_dir)}, indent=2) + "\n", encoding="utf-8")
        st_py = str(proj / "scripts" / "selftest.py")
        q_stale = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q_stale.returncode == 0, f"S33(a) --quick failed instead of WARN: {q_stale.stdout}"
        assert any(
            ln.startswith("WARN:") and "style database copy is out of date" in ln.lower()
            for ln in q_stale.stdout.splitlines()
        ), f"S33(a) missing out-of-date WARN: {q_stale.stdout!r}"

        # (b) --dry-run previews update and stale removals without changing disk
        snap_before_dry = snapshot_hashes(copy_dir)
        dry = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--ui-styles", str(master), "--dry-run"],
            env=env_tested,
        )
        assert dry.returncode == 0, f"S33(b) --dry-run failed: {dry.stdout}"
        assert "Style database copy: will update" in dry.stdout and "retro.md" in dry.stdout, (
            f"S33(b) --dry-run missing update/stale preview: {dry.stdout!r}"
        )
        assert snapshot_hashes(copy_dir) == snap_before_dry, "S33(b) --dry-run modified ui-styles copy"

        # (c) Real upgrade updates glass.md, adds tactile, removes stale retro, keeps owner note untouched
        upg = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--ui-styles", str(master)],
            env=env_tested,
        )
        assert upg.returncode == 0, f"S33(c) upgrade failed: {upg.stdout} {upg.stderr}"
        assert "Style database copy: updated" in upg.stdout, f"S33(c) missing updated summary: {upg.stdout!r}"
        assert (copy_dir / "styles" / "glass.md").read_text(encoding="utf-8") == "# Glass v2\nUpdated rules.\n"
        assert (copy_dir / "palettes.json").read_text(encoding="utf-8") == (
            '{"palettes": [{"slug": "ocean-calm"}, {"slug": "warm-sand"}]}\n'
        )
        assert (copy_dir / "styles" / "tactile.md").is_file() and (copy_dir / "demo" / "styles" / "tactile.css").is_file()
        assert not (copy_dir / "styles" / "retro.md").exists(), "S33(c) stale recorded retro.md was not removed"
        assert not (copy_dir / "demo" / "styles" / "retro.css").exists(), "S33(c) stale recorded retro.css was not removed"
        assert owner_note.is_file() and owner_note.read_bytes() == owner_note_bytes, (
            "S33(c) owner's unrecorded file was touched during upgrade"
        )
        rec = json.loads((proj / RECORD_REL).read_text(encoding="utf-8"))
        assert "styles/retro.md" not in rec.get("ui_styles_files", {}), "S33(c) stale entry left in installed.json"
        assert rec["ui_styles_files"]["palettes.json"] == sha256_file(master / "palettes.json")
        assert rec["ui_styles_files"]["styles/glass.md"] == sha256_file(master / "styles" / "glass.md")
        assert rec["ui_styles_files"]["styles/tactile.md"] == sha256_file(master / "styles" / "tactile.md")

        # (d) --quick now returns PASS (owner's unrecorded file does not trigger WARN)
        (proj / LOCAL_RECORD_REL).write_text(json.dumps({"kit_path": str(fake_kit_dir)}, indent=2) + "\n", encoding="utf-8")
        q_ok = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q_ok.returncode == 0, f"S33(d) --quick failed after upgrade: {q_ok.stdout}"
        assert "PASS: Style database copy matches the master." in q_ok.stdout.splitlines(), (
            f"S33(d) missing PASS after upgrade: {q_ok.stdout!r}"
        )

        return "upgrade updates changed files, adds new files, removes stale recorded files only, keeps owner note, and --quick WARN->PASS works"

    # S34: missing master style database folder -> WARN only (install and --quick never FAIL)
    def s34() -> str:
        missing_master = tmp_root / "S34 no such ui-styles"
        proj = tmp_root / "S34 missing master"
        proj.mkdir()
        copy_dir = proj / UI_STYLES_COPY_REL

        # (a) --dry-run warns and exits 0
        dry = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--ui-styles", str(missing_master), "--dry-run"],
            env=env_tested,
        )
        assert dry.returncode == 0, f"S34(a) --dry-run failed: {dry.stdout}"
        assert any(
            ln.startswith("WARN:") and "style database folder not found" in ln.lower()
            for ln in dry.stdout.splitlines()
        ), f"S34(a) missing expected WARN in --dry-run: {dry.stdout!r}"

        # (b) Real install warns, exits 0, does not create ui-styles/
        ins = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--ui-styles", str(missing_master)],
            env=env_tested,
        )
        assert ins.returncode == 0, f"S34(b) install failed on missing master: {ins.stdout} {ins.stderr}"
        assert any(
            ln.startswith("WARN:") and "style database folder not found" in ln.lower()
            for ln in ins.stdout.splitlines()
        ), f"S34(b) missing expected WARN on install: {ins.stdout!r}"
        assert not copy_dir.exists(), "S34(b) ui-styles/ was unexpectedly created"

        # (c) --quick warns (never FAIL) when copy is missing
        q = run_sub([sys.executable, str(proj / "scripts" / "selftest.py"), "--quick"], env=env_tested)
        assert q.returncode == 0, f"S34(c) --quick failed instead of WARN: {q.stdout}"
        assert any(
            ln.startswith("WARN:") and "no style database copy" in ln.lower()
            for ln in q.stdout.splitlines()
        ), f"S34(c) missing no-style-database-copy WARN: {q.stdout!r}"

        # (d) Upgrading an existing install when master is temporarily missing keeps existing copy + warns
        real_master = tmp_root / "S34 temp master"
        make_fake_ui_styles_master(real_master)
        ins2 = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--ui-styles", str(real_master)],
            env=env_tested,
        )
        assert ins2.returncode == 0 and (copy_dir / "README.md").is_file() and (copy_dir / "palettes.json").is_file()
        snap_before = snapshot_hashes(copy_dir)
        upg_miss = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--ui-styles", str(missing_master)],
            env=env_tested,
        )
        assert upg_miss.returncode == 0, f"S34(d) upgrade with missing master failed: {upg_miss.stdout}"
        assert any(
            ln.startswith("WARN:") and "style database folder not found" in ln.lower()
            for ln in upg_miss.stdout.splitlines()
        ), f"S34(d) missing WARN on upgrade with missing master: {upg_miss.stdout!r}"
        assert snapshot_hashes(copy_dir) == snap_before, "S34(d) existing copy was altered when master was missing"

        return "missing master prints WARN and succeeds (exit 0), --quick warns without failing, and upgrade preserves existing copy"

    # S35: --remove removes only recorded style database files and leaves owner's own files untouched
    def s35() -> str:
        master = tmp_root / "S35 master ui-styles"
        make_fake_ui_styles_master(master)

        proj = tmp_root / "S35 remove keeps owner"
        proj.mkdir()
        copy_dir = proj / UI_STYLES_COPY_REL

        ins = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--ui-styles", str(master)],
            env=env_tested,
        )
        assert ins.returncode == 0, f"S35 install failed: {ins.stdout}"
        assert (copy_dir / "README.md").is_file() and (copy_dir / "palettes.json").is_file() and (copy_dir / "styles" / "glass.md").is_file()

        owner_top = copy_dir / "my-notes.md"
        owner_nested = copy_dir / "styles" / "my-custom-style.md"
        owner_top_bytes = b"Owner top note\n"
        owner_nested_bytes = b"# Owner custom style\n"
        owner_top.write_bytes(owner_top_bytes)
        owner_nested.write_bytes(owner_nested_bytes)

        # (a) --remove --dry-run previews removal without changing anything
        snap_before = snapshot_hashes(copy_dir)
        dry_rem = run_sub([sys.executable, install_py, str(proj), "--remove", "--dry-run"], env=env_tested)
        assert dry_rem.returncode == 0, f"S35(a) --remove --dry-run failed: {dry_rem.stdout}"
        assert "Will remove style database copy: 8 file(s)" in dry_rem.stdout, (
            f"S35(a) missing style database removal preview: {dry_rem.stdout!r}"
        )
        assert snapshot_hashes(copy_dir) == snap_before, "S35(a) --remove --dry-run modified files"

        # (b) Real --remove deletes all 8 recorded files (including palettes.json) and leaves both owner files intact byte-for-byte
        rem = run_sub([sys.executable, install_py, str(proj), "--remove"], env=env_tested)
        assert rem.returncode == 0, f"S35(b) --remove failed: {rem.stdout} {rem.stderr}"
        assert "Removed style database copy: 8 file(s)" in rem.stdout, (
            f"S35(b) missing removed style database summary: {rem.stdout!r}"
        )
        for rel in (
            "README.md",
            "CONTRACT-TEMPLATE.md",
            "styles.json",
            "palettes.json",
            "styles/glass.md",
            "styles/retro.md",
            "demo/styles/glass.css",
            "demo/styles/retro.css",
        ):
            assert not (copy_dir / rel).exists(), f"S35(b) recorded file still exists after --remove: {rel}"
        assert not (copy_dir / "demo").exists(), "S35(b) empty demo/ folder left behind"
        assert owner_top.is_file() and owner_top.read_bytes() == owner_top_bytes, (
            "S35(b) owner top note was altered or deleted"
        )
        assert owner_nested.is_file() and owner_nested.read_bytes() == owner_nested_bytes, (
            "S35(b) owner nested file was altered or deleted"
        )

        # (c) Clean project with no owner files removes .antigravity-kit/guideline/ completely
        clean_proj = tmp_root / "S35 remove clean"
        clean_proj.mkdir()
        ins_clean = run_sub(
            [sys.executable, install_py, str(clean_proj), "--skip-venv", "--ui-styles", str(master)],
            env=env_tested,
        )
        assert ins_clean.returncode == 0
        rem_clean = run_sub([sys.executable, install_py, str(clean_proj), "--remove"], env=env_tested)
        assert rem_clean.returncode == 0, f"S35(c) clean --remove failed: {rem_clean.stdout}"
        assert not (clean_proj / ".antigravity-kit" / "guideline").exists(), (
            "S35(c) empty .antigravity-kit/guideline/ left behind after --remove"
        )

        return "--remove deletes only recorded style database files, keeps owner's own files byte-for-byte, and cleans empty folders"

    # S36: older master style database without palettes.json still installs cleanly with no error
    def s36() -> str:
        master = tmp_root / "S36 master without palettes"
        make_fake_ui_styles_master(master, include_palettes=False)
        assert not (master / "palettes.json").exists(), "S36 setup error: palettes.json should not exist"

        fake_kit_dir = tmp_root / "S36 fake kit"
        fake_kit_dir.mkdir()
        fake_meta = dict(kit_meta)
        fake_meta["ui_styles_dir"] = "../S36 master without palettes"
        (fake_kit_dir / "kit.json").write_text(json.dumps(fake_meta, indent=2) + "\n", encoding="utf-8")

        proj = tmp_root / "S36 older master"
        proj.mkdir()
        copy_dir = proj / UI_STYLES_COPY_REL

        # (a) --dry-run previews 7 files with no error or palettes warning
        dry = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--ui-styles", str(master), "--dry-run"],
            env=env_tested,
        )
        assert dry.returncode == 0, f"S36(a) --dry-run failed: {dry.stdout} {dry.stderr}"
        assert "Style database copy: will copy 7 text file(s)" in dry.stdout, (
            f"S36(a) --dry-run missing 7-file preview: {dry.stdout!r}"
        )
        assert "palettes.json" not in dry.stdout.lower() and "palettes.json" not in dry.stderr.lower(), (
            f"S36(a) unexpected palettes.json message on --dry-run: {dry.stdout!r} {dry.stderr!r}"
        )

        # (b) Real install succeeds cleanly with 7 text files and no error
        ins = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--ui-styles", str(master)],
            env=env_tested,
        )
        assert ins.returncode == 0, f"S36(b) install failed without palettes.json: {ins.stdout} {ins.stderr}"
        assert "Style database copy: copied 7 text file(s)" in ins.stdout, (
            f"S36(b) missing 7-file summary: {ins.stdout!r}"
        )
        expected_rels = {
            "README.md",
            "CONTRACT-TEMPLATE.md",
            "styles.json",
            "styles/glass.md",
            "styles/retro.md",
            "demo/styles/glass.css",
            "demo/styles/retro.css",
        }
        copied_rels = {
            p.relative_to(copy_dir).as_posix()
            for p in copy_dir.rglob("*")
            if p.is_file()
        }
        assert copied_rels == expected_rels, f"S36(b) copied files mismatch: {copied_rels!r}"
        assert not (copy_dir / "palettes.json").exists(), "S36(b) palettes.json should not exist"
        rec = json.loads((proj / RECORD_REL).read_text(encoding="utf-8"))
        assert set(rec.get("ui_styles_files", {}).keys()) == expected_rels, (
            f"S36(b) installed.json ui_styles_files mismatch: {rec.get('ui_styles_files')!r}"
        )

        # (c) --quick passes against the older master without palettes.json
        (proj / LOCAL_RECORD_REL).write_text(json.dumps({"kit_path": str(fake_kit_dir)}, indent=2) + "\n", encoding="utf-8")
        st_py = str(proj / "scripts" / "selftest.py")
        q = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q.returncode == 0, f"S36(c) --quick failed without palettes.json: {q.stdout}"
        assert "PASS: Style database copy matches the master." in q.stdout.splitlines(), (
            f"S36(c) missing PASS line: {q.stdout!r}"
        )

        # (d) Later, when the master gains palettes.json, --quick warns and upgrade copies it
        (master / "palettes.json").write_text('{"palettes": [{"slug": "ocean-calm"}]}\n', encoding="utf-8")
        q_stale = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q_stale.returncode == 0, f"S36(d) --quick failed when master added palettes.json: {q_stale.stdout}"
        assert any(
            ln.startswith("WARN:") and "style database copy is out of date" in ln.lower()
            for ln in q_stale.stdout.splitlines()
        ), f"S36(d) missing out-of-date WARN after master added palettes.json: {q_stale.stdout!r}"
        upg = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--ui-styles", str(master)],
            env=env_tested,
        )
        assert upg.returncode == 0, f"S36(d) upgrade failed: {upg.stdout} {upg.stderr}"
        assert (copy_dir / "palettes.json").is_file(), "S36(d) palettes.json not copied on upgrade"
        rec2 = json.loads((proj / RECORD_REL).read_text(encoding="utf-8"))
        assert rec2["ui_styles_files"]["palettes.json"] == sha256_file(master / "palettes.json")
        (proj / LOCAL_RECORD_REL).write_text(json.dumps({"kit_path": str(fake_kit_dir)}, indent=2) + "\n", encoding="utf-8")
        q_ok = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q_ok.returncode == 0, f"S36(d) --quick failed after upgrade: {q_ok.stdout}"
        assert "PASS: Style database copy matches the master." in q_ok.stdout.splitlines(), (
            f"S36(d) missing PASS after upgrade: {q_ok.stdout!r}"
        )

        return "master without palettes.json installs 7 files cleanly with no error, passes --quick, and picks up palettes.json on later upgrade"

    # S37: rules text checks (no .ps1 in pre-approved commands, Restricted dry-run, L1-L4, private words not asked at start)
    def s37() -> str:
        setup_path = kit_dir / "personal-commands" / "work-mode" / "setup.md"
        roles_path = kit_dir / "template" / "docs" / "ROLES.md"
        claude_sec_path = kit_dir / "sections" / "CLAUDE.md"
        for required_path in (setup_path, roles_path, claude_sec_path):
            assert required_path.is_file(), f"S37 missing kit file: {required_path.relative_to(kit_dir).as_posix()}"

        # (a) setup.md and all files in personal-commands/ and sections/ must never ask the owner to type private words
        ask_words_re = re.compile(
            r"(?<!never\s)(?<!not\s)\bask(?:s|ing)?\s+the\s+owner\b[^.\n]{0,80}\b(?:private\s+)?words\b",
            re.IGNORECASE,
        )
        setup_text = setup_path.read_text(encoding="utf-8")
        setup_low = setup_text.lower()
        assert not ask_words_re.search(setup_text), (
            "S37(a) setup.md still asks the owner for private words"
        )
        assert "ask the owner which words" not in setup_low, (
            "S37(a) setup.md contains 'ask the owner which words'"
        )
        assert "never ask the owner to type private words" in setup_low, (
            "S37(a) setup.md must state never to ask the owner to type private words"
        )
        assert "not at the start" in setup_low and "k40" in setup_low, (
            "S37(a) setup.md missing K40 or 'not at the start' rule for private words"
        )

        for folder_name in ("personal-commands", "sections"):
            folder = kit_dir / folder_name
            for fpath in sorted(folder.rglob("*")):
                if not fpath.is_file() or "__pycache__" in fpath.parts or fpath.suffix == ".pyc":
                    continue
                txt = fpath.read_text(encoding="utf-8")
                assert not ask_words_re.search(txt), (
                    f"S37(a) {fpath.relative_to(kit_dir).as_posix()} asks the owner for private words"
                )

        # (b) template/docs/ROLES.md has the .ps1 rule in Pre-approved commands and lessons L1-L4
        roles_text = roles_path.read_text(encoding="utf-8")
        pre_match = re.search(
            r"^## Pre-approved commands\b(.*?)(?=^## |\Z)",
            roles_text,
            re.MULTILINE | re.DOTALL,
        )
        assert pre_match is not None, "S37(b) ROLES.md missing '## Pre-approved commands' section"
        pre_section = pre_match.group(1)
        assert ".ps1" in pre_section, (
            "S37(b) ROLES.md 'Pre-approved commands' is missing the .ps1 rule"
        )
        assert "full path" in pre_section.lower(), (
            "S37(b) ROLES.md 'Pre-approved commands' should tell commands to call tools by full path"
        )

        orch_match = re.search(
            r"^## Orchestrator\b(.*?)(?=^## |\Z)",
            roles_text,
            re.MULTILINE | re.DOTALL,
        )
        assert orch_match is not None, "S37(b) ROLES.md missing '## Orchestrator' section"
        orch_section = orch_match.group(1)
        assert "study files" in orch_section.lower() and "docs/design.md" in orch_section.lower(), (
            "S37(b) ROLES.md Orchestrator missing L1 (check job against study files and docs/DESIGN.md)"
        )
        assert "unless it was measured" in orch_section.lower(), (
            "S37(b) ROLES.md Orchestrator missing L2 (fix note width/state measured)"
        )

        rev_match = re.search(
            r"^## Reviewer\b(.*?)(?=^## |\Z)",
            roles_text,
            re.MULTILINE | re.DOTALL,
        )
        assert rev_match is not None, "S37(b) ROLES.md missing '## Reviewer' section"
        rev_section = rev_match.group(1)
        assert "shared part" in rev_section.lower(), (
            "S37(b) ROLES.md Reviewer missing L3 (check every place using a changed shared part)"
        )
        assert "tests re-run: pass" in rev_section.lower(), (
            "S37(b) ROLES.md Reviewer missing L4 ('tests re-run: PASS' with real output)"
        )

        # (c) sections/CLAUDE.md has the Restricted-shell command check in Workflow step 1 (Plan)
        claude_text = claude_sec_path.read_text(encoding="utf-8")
        plan_match = re.search(
            r"^1\. \*\*Plan\*\*(.*?)(?=^2\. \*\*Route\*\*|\Z)",
            claude_text,
            re.MULTILINE | re.DOTALL,
        )
        assert plan_match is not None, "S37(c) sections/CLAUDE.md missing Workflow step 1 (Plan)"
        plan_section = plan_match.group(1)
        assert "-ExecutionPolicy Restricted" in plan_section, (
            "S37(c) sections/CLAUDE.md Plan step missing '-ExecutionPolicy Restricted' dry-run command"
        )
        assert "running scripts is disabled" in plan_section.lower(), (
            "S37(c) sections/CLAUDE.md Plan step missing 'running scripts is disabled' output check"
        )
        assert "exit code is" in plan_section.lower() and "0" in plan_section, (
            "S37(c) sections/CLAUDE.md Plan step missing exit-code-0 failure note"
        )

        return (
            "setup.md never asks owner for private words (and no other command/section does); "
            "ROLES.md has .ps1 rule + L1-L4; sections/CLAUDE.md has Restricted dry-run check"
        )

    # S38: report watcher heartbeat & progress after a restart (old sign -> both lines; fresh sign -> no watcher line;
    # live watch.py report creates/cleans report-watch-<job> and reuses snapshot on restart)
    def s38() -> str:
        proj = tmp_root / "S38 watchers after restart"
        proj.mkdir()
        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S38 install failed: {ins.stdout} {ins.stderr}"

        watch_py = str(proj / "scripts" / "watch.py")
        wm_py = str(proj / "scripts" / "workmode.py")
        handoff_dir = proj / ".handoff"
        ready_dir = handoff_dir / "ready"
        shift_file = handoff_dir / "shift-on"

        watcher_line = 'M1-J1: no report watcher running (after a restart?): Claude restarts "watch.py report M1-J1"'
        shift_off_line = "Antigravity's shift is off: the owner types /coder-start-shift"

        # (a) Taken baton + old heartbeat sign (> 3 min old) + shift off -> progress prints both lines, read-only
        (ready_dir / "M1-J1.taken").write_text("", encoding="utf-8")
        sign_j1 = handoff_dir / "report-watch-M1-J1"
        sign_j1.write_text("watching M1-J1 2020-01-01 00:00:00\n", encoding="utf-8")
        old_mtime = time.time() - 240  # 4 minutes ago (> 3 minutes)
        os.utime(sign_j1, (old_mtime, old_mtime))

        snap_before = snapshot_hashes(handoff_dir)
        p_old = run_sub([sys.executable, wm_py, "progress"])
        assert p_old.returncode == 0, f"S38(a) progress failed: {p_old.stdout} {p_old.stderr}"
        assert snapshot_hashes(handoff_dir) == snap_before, "S38(a) progress modified files in .handoff/"
        old_lines = p_old.stdout.strip().splitlines()
        assert watcher_line in old_lines, f"S38(a) missing watcher line for old sign: {old_lines!r}"
        assert shift_off_line in old_lines, f"S38(a) missing shift-off line: {old_lines!r}"

        # (b) Fresh heartbeat sign -> no watcher line; fresh shift-on -> no shift-off line
        sign_j1.write_text(f"watching M1-J1 {time.strftime('%Y-%m-%d %H:%M:%S')}\n", encoding="utf-8")
        p_fresh = run_sub([sys.executable, wm_py, "progress"])
        assert p_fresh.returncode == 0, f"S38(b) progress with fresh sign failed: {p_fresh.stdout}"
        fresh_lines = p_fresh.stdout.strip().splitlines()
        assert watcher_line not in fresh_lines, f"S38(b) unexpected watcher line for fresh sign: {fresh_lines!r}"
        assert shift_off_line in fresh_lines, f"S38(b) expected shift-off line while shift is off: {fresh_lines!r}"

        shift_file.write_text(f"working M1-J1 {time.strftime('%Y-%m-%d %H:%M:%S')}\n", encoding="utf-8")
        p_both_on = run_sub([sys.executable, wm_py, "progress"])
        assert p_both_on.returncode == 0, f"S38(b) progress with fresh shift failed: {p_both_on.stdout}"
        both_on_lines = p_both_on.stdout.strip().splitlines()
        assert watcher_line not in both_on_lines and shift_off_line not in both_on_lines, (
            f"S38(b) unexpected warning line when watcher and shift are both running: {both_on_lines!r}"
        )
        shift_file.unlink()
        sign_j1.unlink()
        (ready_dir / "M1-J1.taken").unlink()

        def wait_for_file(target: Path, proc: subprocess.Popen[str], seconds: float = 5.0) -> None:
            deadline = time.monotonic() + seconds
            while not target.is_file() and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)

        def stop_proc(proc: subprocess.Popen[str]) -> None:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)

        # (c) Live watch.py report creates .handoff/report-watch-<job>, progress sees it as running,
        # and watch.py removes it on REPORT READY and on NO REPORT.
        (ready_dir / "M2-J1.taken").write_text("", encoding="utf-8")
        sign_m2 = handoff_dir / "report-watch-M2-J1"
        p_live = subprocess.Popen(
            [sys.executable, watch_py, "report", "M2-J1", "--minutes", "0.5", "--poll", "0.1"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            wait_for_file(sign_m2, p_live)
            assert p_live.poll() is None and sign_m2.is_file(), (
                "S38(c) live watch.py report did not create .handoff/report-watch-M2-J1"
            )
            sign_text = sign_m2.read_text(encoding="utf-8").strip()
            assert "M2-J1" in sign_text and re.search(r"\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}", sign_text), (
                f"S38(c) heartbeat file missing job/timestamp: {sign_text!r}"
            )
            p_during = run_sub([sys.executable, wm_py, "progress"])
            assert p_during.returncode == 0, f"S38(c) progress during live watcher failed: {p_during.stdout}"
            assert "no report watcher running" not in p_during.stdout, (
                f"S38(c) progress reported no watcher while live watcher ran: {p_during.stdout!r}"
            )

            (handoff_dir / "M2-J1-report.md").write_text("# Report M2-J1\n", encoding="utf-8")
            out_live, err_live = p_live.communicate(timeout=15)
            assert p_live.returncode == 0 and "REPORT READY: M2-J1" in out_live, (
                f"S38(c) live watcher failed: exit={p_live.returncode} out={out_live!r} err={err_live!r}"
            )
            assert not sign_m2.exists(), "S38(c) report-watch-M2-J1 was not removed after REPORT READY"
        finally:
            stop_proc(p_live)

        sign_timeout = handoff_dir / "report-watch-M2-J2"
        p_no_rep = run_sub([sys.executable, watch_py, "report", "M2-J2", "--minutes", "0.01", "--poll", "0.05"])
        assert p_no_rep.returncode == 1 and "NO REPORT" in p_no_rep.stdout, (
            f"S38(c) expected NO REPORT exit 1: exit={p_no_rep.returncode} out={p_no_rep.stdout!r}"
        )
        assert not sign_timeout.exists(), "S38(c) report-watch-M2-J2 was not removed after NO REPORT"

        # (d) Restarting watch.py report reuses existing snapshot so changes made before restart are still listed
        assert (handoff_dir / "snapshots" / "M2-J2.json").is_file(), "S38(d) M2-J2 snapshot missing after NO REPORT"
        (proj / "created-before-restart.txt").write_text("added before restart\n", encoding="utf-8")
        p_restart = subprocess.Popen(
            [sys.executable, watch_py, "report", "M2-J2", "--minutes", "0.5", "--poll", "0.1"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            wait_for_file(sign_timeout, p_restart)
            assert p_restart.poll() is None and sign_timeout.is_file(), (
                "S38(d) restarted report watcher did not create heartbeat file"
            )
            (handoff_dir / "M2-J2-report.md").write_text("# Report M2-J2\n", encoding="utf-8")
            out_r, err_r = p_restart.communicate(timeout=15)
            assert p_restart.returncode == 0 and "REPORT READY: M2-J2" in out_r, (
                f"S38(d) restarted watcher failed: exit={p_restart.returncode} out={out_r!r} err={err_r!r}"
            )
            assert "added: created-before-restart.txt" in out_r, (
                f"S38(d) restarted watcher did not reuse earlier snapshot: {out_r!r}"
            )
            assert not sign_timeout.exists(), "S38(d) report-watch-M2-J2 left behind after restarted watcher ended"
        finally:
            stop_proc(p_restart)

        # (e) sections/CLAUDE.md Welcome back card includes watcher/shift-off lines and restarts report watcher
        claude_sec = (kit_dir / "sections" / "CLAUDE.md").read_text(encoding="utf-8")
        assert "watch.py report" in claude_sec and "reuses" in claude_sec.lower(), (
            "S38(e) sections/CLAUDE.md missing instruction to restart watch.py report (reusing snapshot)"
        )
        assert "you need to:" in claude_sec.lower() and "/coder-start-shift" in claude_sec, (
            "S38(e) sections/CLAUDE.md Welcome back card missing watcher/shift-off lines under You need to"
        )

        # (f) .handoff/report-watch-* is in .gitignore and ignored by git check-ignore
        gi_lines = [ln.strip() for ln in (proj / ".gitignore").read_text(encoding="utf-8").splitlines()]
        assert ".handoff/report-watch-*" in gi_lines, (
            f"S38(f) .gitignore missing .handoff/report-watch-*: {gi_lines!r}"
        )
        git_exe = shutil.which("git")
        if git_exe:
            git_env = _git_env_for_project(proj)
            init_res = run_sub([git_exe, "init"], cwd=proj, env=git_env)
            assert init_res.returncode == 0, f"S38(f) git init failed: {init_res.stdout} {init_res.stderr}"
            ign_res = run_sub(
                [git_exe, "check-ignore", ".handoff/report-watch-M1-J1"],
                cwd=proj,
                env=git_env,
            )
            assert ign_res.returncode == 0 and ".handoff/report-watch-M1-J1" in ign_res.stdout, (
                f"S38(f) git check-ignore did not ignore .handoff/report-watch-M1-J1: "
                f"exit={ign_res.returncode} out={ign_res.stdout!r} err={ign_res.stderr!r}"
            )

        return (
            "taken baton + old sign gives watcher & shift-off lines (read-only); fresh sign hides watcher line; "
            "live watch.py report creates/removes heartbeat on REPORT READY & NO REPORT, reuses snapshot on restart, "
            "and .handoff/report-watch-* is git-ignored"
        )

    # S39: pushcheck --accept-history (old commit with private word -> accept -> new clean commit passes;
    # new commit with private word fails; --all still fails on old commit; accepted file git-ignored & refused)
    def s39() -> str:
        git_exe = shutil.which("git")
        if not git_exe:
            return "skipped (git not found on this PC)"

        proj = tmp_root / "S39 accept history"
        proj.mkdir()
        git_env = _git_env_for_project(proj)

        def git(*gargs: str) -> subprocess.CompletedProcess[str]:
            res = run_sub([git_exe, *gargs], cwd=proj, env=git_env)
            assert res.returncode == 0, f"S39 git {' '.join(gargs)} failed: {res.stdout} {res.stderr}"
            return res

        git("init")
        git("config", "user.name", "Test Owner")
        git("config", "user.email", "owner@example.invalid")

        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S39 install failed: {ins.stdout} {ins.stderr}"

        # (a) .antigravity-kit/pushcheck-accepted.txt is git-ignored
        gi_lines = [ln.strip() for ln in (proj / ".gitignore").read_text(encoding="utf-8").splitlines()]
        assert ".antigravity-kit/pushcheck-accepted.txt" in gi_lines, (
            f"S39(a) .gitignore missing .antigravity-kit/pushcheck-accepted.txt: {gi_lines!r}"
        )
        ign = run_sub(
            [git_exe, "check-ignore", ".antigravity-kit/pushcheck-accepted.txt"],
            cwd=proj,
            env=git_env,
        )
        assert ign.returncode == 0 and ".antigravity-kit/pushcheck-accepted.txt" in ign.stdout, (
            f"S39(a) git check-ignore did not ignore pushcheck-accepted.txt: {ign.stdout!r} {ign.stderr!r}"
        )

        pushcheck_py = str(proj / "scripts" / "pushcheck.py")
        words_file = proj / PRIVATE_WORDS_REL
        accepted_file = proj / ".antigravity-kit" / "pushcheck-accepted.txt"
        secret_word = "Legacy" + "PrivateWord"
        words_file.write_text(f"# S39 private words\n{secret_word}\n", encoding="utf-8")

        def run_pc(*pargs: str) -> subprocess.CompletedProcess[str]:
            return run_sub([sys.executable, pushcheck_py, *pargs])

        # (b) Old commits (1 clean + 1 with private word) fail a normal push check
        (proj / "base.txt").write_text("Initial base\n", encoding="utf-8")
        git("add", "base.txt", ".gitignore")
        git("commit", "-m", "Initial clean commit")

        (proj / "legacy.txt").write_text(f"Old history contains {secret_word}\n", encoding="utf-8")
        git("add", "legacy.txt")
        git("commit", "-m", "Legacy commit with private word")
        head_old = git("rev-parse", "HEAD").stdout.strip()

        pc_before = run_pc()
        assert pc_before.returncode == 1 and "RESULT: FAIL" in pc_before.stdout, (
            f"S39(b) expected FAIL before accept: exit={pc_before.returncode} out={pc_before.stdout!r}"
        )
        assert secret_word.lower() not in (pc_before.stdout + pc_before.stderr).lower(), (
            "S39(b) private word leaked before accept"
        )

        # (c) --accept-history checks full history, prints only counts & places (never value), records HEAD
        pc_acc = run_pc("--accept-history")
        acc_combined = pc_acc.stdout + "\n" + pc_acc.stderr
        assert pc_acc.returncode == 0 and "RESULT: ACCEPTED" in pc_acc.stdout, (
            f"S39(c) --accept-history failed: exit={pc_acc.returncode} out={pc_acc.stdout!r} err={pc_acc.stderr!r}"
        )
        assert "2 commit(s) checked" in pc_acc.stdout and "1 finding(s)" in pc_acc.stdout, (
            f"S39(c) missing commit/finding counts: {pc_acc.stdout!r}"
        )
        assert "private word 1" in pc_acc.stdout and "legacy.txt" in pc_acc.stdout, (
            f"S39(c) missing kind or file place: {pc_acc.stdout!r}"
        )
        assert secret_word.lower() not in acc_combined.lower(), (
            f"S39(c) private word leaked in --accept-history output: {acc_combined!r}"
        )
        assert accepted_file.is_file(), "S39(c) .antigravity-kit/pushcheck-accepted.txt was not created"
        acc_file_text = accepted_file.read_text(encoding="utf-8")
        assert head_old in acc_file_text and "findings: 1" in acc_file_text and "date:" in acc_file_text, (
            f"S39(c) unexpected pushcheck-accepted.txt content: {acc_file_text!r}"
        )
        assert secret_word.lower() not in acc_file_text.lower(), (
            f"S39(c) private word leaked into pushcheck-accepted.txt: {acc_file_text!r}"
        )

        # (d) New clean commit passes normal run and prints the one-line skip notice
        (proj / "clean_new.txt").write_text("Brand new clean file\n", encoding="utf-8")
        git("add", "clean_new.txt")
        git("commit", "-m", "Add clean new file")

        pc_clean = run_pc()
        assert pc_clean.returncode == 0 and "RESULT: PASS" in pc_clean.stdout, (
            f"S39(d) expected PASS for new clean commit: exit={pc_clean.returncode} out={pc_clean.stdout!r}"
        )
        assert "2 older commits accepted on " in pc_clean.stdout and ", not checked." in pc_clean.stdout, (
            f"S39(d) missing accepted-history skip line: {pc_clean.stdout!r}"
        )
        assert "Checked 1 commit(s)" in pc_clean.stdout, (
            f"S39(d) expected 1 new commit checked: {pc_clean.stdout!r}"
        )

        # (e) New commit with private word still fails normal run (without re-flagging legacy.txt)
        (proj / "bad_new.txt").write_text(f"New leak {secret_word}\n", encoding="utf-8")
        git("add", "bad_new.txt")
        git("commit", "-m", "Add bad new file")

        pc_bad_new = run_pc()
        bad_combined = pc_bad_new.stdout + "\n" + pc_bad_new.stderr
        assert pc_bad_new.returncode == 1 and "RESULT: FAIL" in pc_bad_new.stdout, (
            f"S39(e) expected FAIL for new commit with private word: exit={pc_bad_new.returncode} out={pc_bad_new.stdout!r}"
        )
        assert "bad_new.txt line 1: private word 1" in pc_bad_new.stdout, (
            f"S39(e) missing bad_new.txt finding: {pc_bad_new.stdout!r}"
        )
        assert "legacy.txt" not in pc_bad_new.stdout, (
            f"S39(e) accepted old commit legacy.txt was re-flagged on normal run: {pc_bad_new.stdout!r}"
        )
        assert secret_word.lower() not in bad_combined.lower(), (
            f"S39(e) private word leaked in output: {bad_combined!r}"
        )

        # (f) --all ignores accepted commit, says so, and still fails on the old commit
        git("reset", "--hard", "HEAD~1")
        pc_all = run_pc("--all")
        all_combined = pc_all.stdout + "\n" + pc_all.stderr
        assert pc_all.returncode == 1 and "RESULT: FAIL" in pc_all.stdout, (
            f"S39(f) expected --all to FAIL on old commit: exit={pc_all.returncode} out={pc_all.stdout!r}"
        )
        assert "ignores the accepted commit" in pc_all.stdout.lower(), (
            f"S39(f) --all did not say it ignores the accepted commit: {pc_all.stdout!r}"
        )
        assert "legacy.txt line 1: private word 1" in pc_all.stdout, (
            f"S39(f) --all did not catch legacy.txt: {pc_all.stdout!r}"
        )
        assert secret_word.lower() not in all_combined.lower(), (
            f"S39(f) private word leaked in --all output: {all_combined!r}"
        )

        # (g) Tracking .antigravity-kit/pushcheck-accepted.txt in a commit fails the push check
        git("add", "-f", ".antigravity-kit/pushcheck-accepted.txt")
        git("commit", "-m", "Accidentally add accepted history file")
        pc_forbid = run_pc()
        assert pc_forbid.returncode == 1 and "RESULT: FAIL" in pc_forbid.stdout, (
            f"S39(g) expected FAIL for committed pushcheck-accepted.txt: exit={pc_forbid.returncode} out={pc_forbid.stdout!r}"
        )
        assert ".antigravity-kit/pushcheck-accepted.txt: accepted-history record must never be pushed" in pc_forbid.stdout, (
            f"S39(g) missing forbidden-file FAIL line: {pc_forbid.stdout!r}"
        )

        # (h) sections/CLAUDE.md documents the rules for --accept-history and --all
        claude_sec = (kit_dir / "sections" / "CLAUDE.md").read_text(encoding="utf-8")
        assert "--accept-history" in claude_sec and "docs/DECISIONS.md" in claude_sec, (
            "S39(h) sections/CLAUDE.md missing --accept-history or docs/DECISIONS.md rule"
        )
        assert "private" in claude_sec.lower() and "--all" in claude_sec, (
            "S39(h) sections/CLAUDE.md missing private-only or --all-before-public rule"
        )

        # (i) Old history holding a secret (fake token) or forbidden file (.env) is refused by --accept-history:
        # exits 1, writes no pushcheck-accepted.txt, and never leaks the token value.
        refuse_msg = (
            "Not accepted: the old history holds a secret or a forbidden file. "
            "Only private words can be accepted; the secret must be removed from the history "
            "(and the key replaced) first."
        )
        proj_sec = tmp_root / "S39 secret refusal"
        proj_sec.mkdir()
        sec_env = _git_env_for_project(proj_sec)
        for gargs in (
            ["init"],
            ["config", "user.name", "Test Owner"],
            ["config", "user.email", "owner@example.invalid"],
        ):
            r_g = run_sub([git_exe, *gargs], cwd=proj_sec, env=sec_env)
            assert r_g.returncode == 0, f"S39(i) git {gargs} failed: {r_g.stdout} {r_g.stderr}"
        fake_tok = "ghp_" + "ZyXwVu9876543210TsRqPo9876543210NmLk"
        (proj_sec / "leaked_token.js").write_text(f"const k = '{fake_tok}';\n", encoding="utf-8")
        assert run_sub([git_exe, "add", "leaked_token.js"], cwd=proj_sec, env=sec_env).returncode == 0
        assert run_sub([git_exe, "commit", "-m", "Add token"], cwd=proj_sec, env=sec_env).returncode == 0

        pc_tok_acc = run_pc("--accept-history", "--repo", str(proj_sec))
        tok_combined = pc_tok_acc.stdout + "\n" + pc_tok_acc.stderr
        assert pc_tok_acc.returncode == 1 and "RESULT: FAIL" in pc_tok_acc.stdout, (
            f"S39(i) expected FAIL for old secret: exit={pc_tok_acc.returncode} out={pc_tok_acc.stdout!r}"
        )
        assert refuse_msg in pc_tok_acc.stdout, (
            f"S39(i) missing refusal line for old secret: {pc_tok_acc.stdout!r}"
        )
        assert "GitHub token" in pc_tok_acc.stdout and "leaked_token.js" in pc_tok_acc.stdout, (
            f"S39(i) missing kind/place counts for old secret: {pc_tok_acc.stdout!r}"
        )
        assert fake_tok not in tok_combined, f"S39(i) fake token leaked in output: {tok_combined!r}"
        assert not (proj_sec / ".antigravity-kit" / "pushcheck-accepted.txt").exists(), (
            "S39(i) pushcheck-accepted.txt was written despite old secret"
        )

        proj_env = tmp_root / "S39 env refusal"
        proj_env.mkdir()
        env_git_env = _git_env_for_project(proj_env)
        for gargs in (
            ["init"],
            ["config", "user.name", "Test Owner"],
            ["config", "user.email", "owner@example.invalid"],
        ):
            r_g = run_sub([git_exe, *gargs], cwd=proj_env, env=env_git_env)
            assert r_g.returncode == 0, f"S39(i) env git {gargs} failed: {r_g.stdout} {r_g.stderr}"
        (proj_env / ".env").write_text("SAMPLE=1\n", encoding="utf-8")
        assert run_sub([git_exe, "add", "-f", ".env"], cwd=proj_env, env=env_git_env).returncode == 0
        assert run_sub([git_exe, "commit", "-m", "Add env"], cwd=proj_env, env=env_git_env).returncode == 0

        pc_env_acc = run_pc("--accept-history", "--repo", str(proj_env))
        assert pc_env_acc.returncode == 1 and "RESULT: FAIL" in pc_env_acc.stdout, (
            f"S39(i) expected FAIL for old .env: exit={pc_env_acc.returncode} out={pc_env_acc.stdout!r}"
        )
        assert refuse_msg in pc_env_acc.stdout, (
            f"S39(i) missing refusal line for old .env: {pc_env_acc.stdout!r}"
        )
        assert not (proj_env / ".antigravity-kit" / "pushcheck-accepted.txt").exists(), (
            "S39(i) pushcheck-accepted.txt was written despite old .env"
        )

        return (
            "--accept-history checks full history (counts & places only, no leak), skips older commits on normal run, "
            "new private-word commit fails, --all ignores accepted commit and catches old one, "
            "old secret/.env are refused without writing record, and pushcheck-accepted.txt is git-ignored and refused if committed"
        )

    # S40: Vercel warning for Python sites (Financial Plan layout with flask, server.py, requirements.txt,
    # scripts/* + !scripts/env.py -> no warning; api/*.py Python site -> no warning; static site keeps warning)
    def s40() -> str:
        heading = "Vercel may show these project files on your website:"

        # (a) Financial Plan layout: vercel.json with flask, server.py, requirements.txt, scripts/* + !scripts/env.py
        proj_fp = tmp_root / "S40 flask financial plan"
        (proj_fp / "scripts").mkdir(parents=True)
        (proj_fp / "vercel.json").write_text('{"framework": "flask"}\n', encoding="utf-8")
        (proj_fp / "server.py").write_text("from flask import Flask\napp = Flask(__name__)\n", encoding="utf-8")
        (proj_fp / "requirements.txt").write_text("flask==3.0.0\n", encoding="utf-8")
        (proj_fp / "pyproject.toml").write_text("[project]\nname = 'demo'\n", encoding="utf-8")
        (proj_fp / ".python-version").write_text("3.12\n", encoding="utf-8")
        (proj_fp / "scripts" / "env.py").write_text("ENV = 'prod'\n", encoding="utf-8")
        (proj_fp / "scripts" / "local_only.py").write_text("# local helper\n", encoding="utf-8")
        (proj_fp / ".vercelignore").write_text("scripts/*\n!scripts/env.py\n", encoding="utf-8")

        dry_fp = run_sub([sys.executable, install_py, str(proj_fp), "--skip-venv", "--dry-run"], env=env_tested)
        assert dry_fp.returncode == 0, f"S40(a) --dry-run failed: {dry_fp.stdout} {dry_fp.stderr}"
        assert heading not in dry_fp.stdout, (
            f"S40(a) unexpected Vercel warning on Flask layout (--dry-run): {dry_fp.stdout!r}"
        )

        ins_fp = run_sub([sys.executable, install_py, str(proj_fp), "--skip-venv"], env=env_tested)
        assert ins_fp.returncode == 0, f"S40(a) install failed: {ins_fp.stdout} {ins_fp.stderr}"
        assert heading not in ins_fp.stdout, (
            f"S40(a) unexpected Vercel warning on Flask layout (install): {ins_fp.stdout!r}"
        )

        st_fp = str(proj_fp / "scripts" / "selftest.py")
        q_fp = run_sub([sys.executable, st_fp, "--quick"], env=env_tested)
        assert q_fp.returncode == 0, f"S40(a) --quick failed: {q_fp.stdout}"
        assert heading not in q_fp.stdout, (
            f"S40(a) unexpected Vercel warning on Flask layout (--quick): {q_fp.stdout!r}"
        )

        # Adding an unignored non-runtime folder (tests/) and non-entry script (helper.py) still warns ONLY about those
        (proj_fp / "tests").mkdir()
        (proj_fp / "tests" / "test_server.py").write_text("# test\n", encoding="utf-8")
        (proj_fp / "helper.py").write_text("# not an entry file\n", encoding="utf-8")
        q_fp2 = run_sub([sys.executable, st_fp, "--quick"], env=env_tested)
        assert q_fp2.returncode == 0, f"S40(a) --quick after adding tests/ failed: {q_fp2.stdout}"
        warn_lines_fp2 = [ln for ln in q_fp2.stdout.splitlines() if heading in ln]
        assert len(warn_lines_fp2) == 1, f"S40(a) expected one Vercel WARN line: {q_fp2.stdout!r}"
        wline = warn_lines_fp2[0]
        assert "tests/" in wline and "helper.py" in wline, f"S40(a) missing tests/ or helper.py in WARN: {wline!r}"
        for exempted in ("server.py", "requirements.txt", "scripts/"):
            assert exempted not in wline, f"S40(a) exempted item {exempted!r} appeared in WARN: {wline!r}"

        # (b) Project with api/*.py (no framework in vercel.json): runtime files (app.py, main.py, index.py, wsgi.py,
        # requirements.txt) are not warned
        proj_api = tmp_root / "S40 api python"
        (proj_api / "api").mkdir(parents=True)
        (proj_api / "vercel.json").write_text("{}\n", encoding="utf-8")
        (proj_api / "api" / "hello.py").write_text("def handler(req, res): pass\n", encoding="utf-8")
        (proj_api / "requirements.txt").write_text("requests==2.32.0\n", encoding="utf-8")
        (proj_api / "app.py").write_text("# entry\n", encoding="utf-8")
        (proj_api / "main.py").write_text("# entry\n", encoding="utf-8")
        (proj_api / "index.py").write_text("# entry\n", encoding="utf-8")
        (proj_api / "wsgi.py").write_text("# entry\n", encoding="utf-8")

        ins_api = run_sub([sys.executable, install_py, str(proj_api), "--skip-venv"], env=env_tested)
        assert ins_api.returncode == 0 and heading not in ins_api.stdout, (
            f"S40(b) unexpected Vercel warning on api/*.py project: {ins_api.stdout!r}"
        )
        q_api = run_sub([sys.executable, str(proj_api / "scripts" / "selftest.py"), "--quick"], env=env_tested)
        assert q_api.returncode == 0 and heading not in q_api.stdout, (
            f"S40(b) unexpected --quick Vercel warning on api/*.py project: {q_api.stdout!r}"
        )

        # (c) Static site keeps today's warning for server.py, requirements.txt, scripts/ (until scripts/* + !scripts/...)
        proj_static = tmp_root / "S40 static site"
        (proj_static / "scripts").mkdir(parents=True)
        (proj_static / "vercel.json").write_text('{"cleanUrls": true}\n', encoding="utf-8")
        (proj_static / "index.html").write_text("<h1>Hello</h1>\n", encoding="utf-8")
        (proj_static / "server.py").write_text("# stray python file\n", encoding="utf-8")
        (proj_static / "requirements.txt").write_text("flask==3.0.0\n", encoding="utf-8")
        (proj_static / "scripts" / "build.py").write_text("# build script\n", encoding="utf-8")

        dry_st = run_sub([sys.executable, install_py, str(proj_static), "--skip-venv", "--dry-run"], env=env_tested)
        assert dry_st.returncode == 0 and heading in dry_st.stdout, (
            f"S40(c) static site missing Vercel warning on --dry-run: {dry_st.stdout!r}"
        )
        for expected_item in ("server.py", "requirements.txt", "scripts/"):
            assert expected_item in dry_st.stdout, (
                f"S40(c) static site warning missing {expected_item!r}: {dry_st.stdout!r}"
            )

        ins_st = run_sub([sys.executable, install_py, str(proj_static), "--skip-venv"], env=env_tested)
        assert ins_st.returncode == 0 and heading in ins_st.stdout, (
            f"S40(c) static site missing Vercel warning on install: {ins_st.stdout!r}"
        )
        q_st = run_sub([sys.executable, str(proj_static / "scripts" / "selftest.py"), "--quick"], env=env_tested)
        assert q_st.returncode == 0, f"S40(c) static site --quick failed: {q_st.stdout}"
        st_warns = [ln for ln in q_st.stdout.splitlines() if heading in ln]
        assert len(st_warns) == 1 and all(x in st_warns[0] for x in ("server.py", "requirements.txt", "scripts/")), (
            f"S40(c) static site --quick warning unexpected: {q_st.stdout!r}"
        )

        # Adding scripts/* + !scripts/build.py hides scripts/ on static site too while keeping server.py & requirements.txt
        vi_st = proj_static / ".vercelignore"
        vi_st.write_text(vi_st.read_text(encoding="utf-8").rstrip("\r\n") + "\nscripts/*\n!scripts/build.py\n", encoding="utf-8")
        q_st2 = run_sub([sys.executable, str(proj_static / "scripts" / "selftest.py"), "--quick"], env=env_tested)
        assert q_st2.returncode == 0, f"S40(c) static site --quick after scripts/* failed: {q_st2.stdout}"
        st_warns2 = [ln for ln in q_st2.stdout.splitlines() if heading in ln]
        assert len(st_warns2) == 1 and "scripts/" not in st_warns2[0] and "server.py" in st_warns2[0], (
            f"S40(c) static site scripts/* + !scripts/build.py unexpected: {q_st2.stdout!r}"
        )

        return (
            "Flask layout (server.py, requirements.txt, scripts/* + !scripts/env.py) and api/*.py site get no false "
            "Vercel warning while non-runtime files still warn; static site keeps today's warning"
        )

    check("S1", s1)
    check("S2", s2)
    check("S3", s3)
    check("S4", s4)
    check("S5", s5)
    check("S6", s6)
    check("S7", s7)
    check("S9", s9)
    check("S10", s10)
    check("S11", s11)
    check("S12", s12)
    check("S13", s13)
    check("S14", s14)
    check("S15", s15)
    check("S16", s16)
    check("S17", s17)
    check("S18", s18)
    check("S19", s19)
    check("S20", s20)
    check("S21", s21)
    check("S22", s22)
    check("S23", s23)
    check("S24", s24)
    check("S25", s25)
    check("S26", s26)
    check("S27", s27)
    check("S28", s28)
    check("S29", s29)
    check("S30", s30)
    check("S31", s31)
    check("S32", s32)
    check("S33", s33)
    check("S34", s34)
    check("S35", s35)
    check("S36", s36)
    check("S37", s37)
    check("S38", s38)
    check("S39", s39)
    check("S40", s40)

    exit_code = rep.finish()
    if exit_code == 0:
        safe_rmtree(tmp_root, ".scenario-tmp")
    else:
        print(f"Kept scenario folders for inspection at: {tmp_root}")
    return exit_code


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="selftest.py",
        description="Self-test for the Claude Code + Antigravity kit.",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--quick", action="store_true", help="Fast read-only project health check")
    group.add_argument("--coder", action="store_true", help="Antigravity self-check with live watcher run")
    group.add_argument("--scenarios", action="store_true", help="Run the 39 kit test scenarios (kit folder only)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)

    if IS_IN_KIT:
        if args.scenarios:
            return run_scenarios()
        print("Run this inside a project (not in the kit folder).")
        return 1

    project_dir = SCRIPT_DIR.parent
    if args.scenarios:
        print("Run --scenarios from the kit folder (antigravity-kit\\selftest.py --scenarios).")
        return 1
    if args.quick:
        return run_quick(project_dir)
    return run_coder(project_dir)


if __name__ == "__main__":
    raise SystemExit(main())
