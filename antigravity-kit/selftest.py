"""Self-test for the Claude Code + Antigravity kit and installed projects.

Modes:
    --quick      Fast read-only health check inside an installed project (under a second).
    --coder      Antigravity's deeper self-check inside an installed project (live watcher run).
    --scenarios  Run the automated kit scenarios (only from inside antigravity-kit/).
    --keys-and-data  Add likely keys and data locations to the project's inventory.

Exit codes:
    0 = PASS (or PASS with warnings)
    1 = FAIL (or wrong location)
    2 = wrong usage
"""

from __future__ import annotations

import argparse
import contextlib
from datetime import date, datetime, timedelta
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
GUIDELINE_DIR_REL = Path(".antigravity-kit") / "guideline"
GUIDELINE_COPY_REL = GUIDELINE_DIR_REL / "CLAUDE-Ansell.md"
GUIDELINE_DETAIL_GLOB = "CLAUDE-Ansell-*.md"
ALWAYS_LOADED_MAX_BYTES = 21 * 1024
KIT_DOC_HINT_FILES: frozenset[str] = frozenset({
    "docs/ROLES.md",
    "docs/CODER-RULES.md",
    "docs/ROUTING.md",
    "docs/KIT-CARE.md",
    "docs/PUSH.md",
    "docs/FALLBACKS.md",
    "docs/HANDOFFS.md",
    "docs/WORK-MODES.md",
    "docs/PROGRESS-DESIGN.md",
})
UI_STYLES_COPY_REL = GUIDELINE_DIR_REL / "ui-styles"
UI_STYLES_TOP_FILES: tuple[str, ...] = ("README.md", "CONTRACT-TEMPLATE.md", "styles.json", "palettes.json")
WORK_MODE_NAMES: dict[int, str] = {
    1: "Claude Code + Antigravity",
    2: "Claude Code only",
    3: "Antigravity only",
    4: "Codex only",
}
KEYS_AND_DATA_REL = Path("docs") / "KEYS-AND-DATA.md"
KEYS_AND_DATA_ROW = re.compile(r"^\s*-\s+`([^`]+)`\s*$", re.MULTILINE)
KEYS_AND_DATA_SUFFIXES = frozenset({
    ".key", ".pem", ".crt", ".cer", ".cert", ".p12", ".pfx", ".jks", ".keystore", ".ppk", ".der",
})
REAL_DATA_SUFFIXES = frozenset({".csv", ".db", ".sqlite", ".sqlite3", ".xls", ".xlsx", ".xlsm", ".pdf", ".docx"})
KEYS_AND_DATA_SKIP_DIRS = frozenset({
    ".git", ".venv", ".tools", ".antigravity-kit", ".handoff", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    ".next", ".vercel", ".vscode", "__pycache__", "node_modules", "dist", "build", "coverage",
})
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

    empty_home = tmp_dir / "empty-records"
    watch_env = dict(
        os.environ, HOME=str(empty_home), USERPROFILE=str(empty_home),
        CODEX_HOME=str(empty_home / "codex"), CLAUDE_CONFIG_DIR=str(empty_home / "claude"),
    )

    def run_watch(tmp_watch: Path, *watch_args: str, timeout: int = 15) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(tmp_watch), *watch_args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=watch_env,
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
        for name in ("health.py", "modelcheck.py", "limits.py"):
            source = src_watch.parent / name
            if source.is_file():
                shutil.copy2(source, tmp_scripts / name)
        shift_file = tmp_handoff / "shift-on"
        stop_file = tmp_handoff / "stop-shift"
        shift_id_file = tmp_handoff / "shift-id"
        shift_line_re = re.compile(
            r"^SHIFT NUMBER: ([A-Za-z0-9]{1,10}) \(start every later wait in this shift with --shift \1\)$"
        )

        # 1. Status before shift starts -> SHIFT OFF for both tools (exit 1)
        p_off = run_watch(tmp_watch, "status")
        if p_off.returncode != 1 or p_off.stdout.strip().splitlines() != ["Antigravity: SHIFT OFF", "Codex: SHIFT OFF"]:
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
        if (
            p_stale.returncode != 1
            or p_stale.stdout.strip().splitlines() != ["Antigravity: SHIFT OFF", "Codex: SHIFT OFF"]
            or shift_file.exists()
        ):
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
            env=watch_env,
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
            if (
                p_waiting.returncode != 0
                or "Antigravity: SHIFT ON: waiting for a job" not in p_waiting.stdout.splitlines()
            ):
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
        if (
            p_working.returncode != 0
            or "Antigravity: SHIFT ON: working on job TEST" not in p_working.stdout.splitlines()
        ):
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
            or p_ended.stdout.strip().splitlines() != ["Antigravity: SHIFT OFF", "Codex: SHIFT OFF"]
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
            env=watch_env,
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
            if (
                p_new_status.returncode != 0
                or "Antigravity: SHIFT ON: waiting for a job" not in p_new_status.stdout.splitlines()
            ):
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
            or p_after_end.stdout.strip().splitlines() != ["Antigravity: SHIFT OFF", "Codex: SHIFT OFF"]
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
            env=watch_env,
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
        rep_proc = subprocess.Popen(
            [sys.executable, str(tmp_watch), "report", "MANUAL", "--minutes", "0.5", "--poll", "0.2"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=watch_env,
        )
        try:
            snap_manual = tmp_handoff / "snapshots" / "MANUAL.json"
            wait_deadline = time.monotonic() + 5.0
            while not snap_manual.is_file() and rep_proc.poll() is None and time.monotonic() < wait_deadline:
                time.sleep(0.05)
            (tmp_handoff / "MANUAL-report.md").write_text("Live watcher self-check report.\n", encoding="utf-8")
            rep_out, _ = rep_proc.communicate(timeout=15)
        finally:
            if rep_proc.poll() is None:
                rep_proc.terminate()
                try:
                    rep_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    rep_proc.kill()
                    rep_proc.wait(timeout=5)
        manual_taken = tmp_ready / "MANUAL.taken"
        expected_taken_line = "Job file MANUAL.ready marked as taken (manual route)."
        if (
            rep_proc.returncode != 0
            or "REPORT READY: MANUAL" not in rep_out
            or expected_taken_line not in rep_out
            or not manual_taken.is_file()
            or manual_ready.exists()
            or not other_ready.is_file()
        ):
            fail_watcher(
                f"report/manual-route: exit {rep_proc.returncode}, out={rep_out.strip()!r}, "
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


def _read_ignore_patterns(
    project_dir: Path, filenames: tuple[str, ...] = (".gitignore", ".vercelignore"),
) -> list[str]:
    patterns: list[str] = []
    for filename in filenames:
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
    def scan(current: Path, rel_prefix: str) -> bool:
        try:
            children = list(current.iterdir())
        except OSError:
            return False
        for child in children:
            if child.name == "__pycache__":
                continue
            rel = f"{rel_prefix}/{child.name}"
            if rel == "docs/milestones":
                continue
            if child.is_dir():
                if scan(child, rel):
                    return True
            elif rel not in kit_owned_files:
                return True
        return False

    return scan(folder, folder_name)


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
    kit_owned = set(record.get("files", {}).keys()) | KIT_DOC_HINT_FILES
    if _matches_data_ignore_rules(project_dir / KEYS_AND_DATA_REL, [(project_dir, ignore_patterns)], is_dir=False):
        kit_owned.add(KEYS_AND_DATA_REL.as_posix())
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


def run_paused_plans_check(project_dir: Path, rep: CheckReporter) -> None:
    if not (project_dir / "scripts" / "limits.py").is_file():
        return
    previous_bytecode_setting = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        from limits import PLAN_LABELS, parse_subscriptions
    finally:
        sys.dont_write_bytecode = previous_bytecode_setting

    subscriptions = parse_subscriptions(project_dir / "SUBSCRIPTIONS.md", date.today())
    for plan, info in subscriptions["plans"].items():
        if info["pause_passed"]:
            rep.warn(f"{PLAN_LABELS[plan]}'s pause date passed. Is this plan active again? Run /subscriptions to confirm.")


def run_claude_limits_format_check_quick(project_dir: Path, rep: CheckReporter) -> None:
    """Warn in --quick (never FAIL) if a Claude usage probe saw an unknown event layout."""
    claude_path = project_dir / ".handoff" / "limits-claude.json"
    if not claude_path.is_file():
        return
    try:
        data = json.loads(claude_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return
    if isinstance(data, dict) and data.get("format_changed") is True:
        rep.warn("Claude's usage reading changed format; tell Claude Code")


def _matches_data_ignore_rules(path: Path, rules: list[tuple[Path, list[str]]], *, is_dir: bool) -> bool:
    """Check project ignore rules for a likely data location, including nested paths."""
    ignored = False
    for folder, patterns in rules:
        relative = path.relative_to(folder).as_posix()
        for raw in patterns:
            pattern = raw.lstrip("!").removeprefix("./")
            if not is_dir and pattern.endswith("/"):
                continue
            anchored = pattern.startswith("/")
            pattern = pattern.strip("/")
            if is_dir:
                pattern = pattern.removesuffix("/**").removesuffix("/*")
            target = relative if anchored or "/" in pattern else path.name
            if pattern and fnmatch.fnmatchcase(target, pattern):
                ignored = not raw.startswith("!")
    return ignored


def _keys_and_data_candidates(project_dir: Path) -> set[str]:
    """Look at names and ignore rules only. Treat ignored folders as a single location."""
    def raise_walk_error(error: OSError) -> None:
        raise error

    candidates: set[str] = set()
    rules: list[tuple[Path, list[str]]] = []
    for folder_name, dirs, files in os.walk(project_dir, onerror=raise_walk_error):
        folder = Path(folder_name)
        while rules and rules[-1][0] != folder and rules[-1][0] not in folder.parents:
            rules.pop()
        ignore_file = folder / ".gitignore"
        if not ignore_file.is_symlink() and ".gitignore" in files:
            rules.append((folder, _read_ignore_patterns(folder, (".gitignore",))))
        for name in dirs[:]:
            child = folder / name
            if name.lower() in KEYS_AND_DATA_SKIP_DIRS or name.lower().startswith(".venv-broken-"):
                dirs.remove(name)
                continue
            attributes = getattr(child.lstat(), "st_file_attributes", 0)
            if child.is_symlink() or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                dirs.remove(name)
            elif _matches_data_ignore_rules(child, rules, is_dir=True):
                candidates.add(child.relative_to(project_dir).as_posix() + "/")
                dirs.remove(name)
        for name in files:
            low = name.lower()
            path = folder / name
            suffix = Path(low).suffix
            if (low.startswith(".env") or suffix in KEYS_AND_DATA_SUFFIXES or low in {"id_rsa", "id_ed25519"}
                    or (suffix in REAL_DATA_SUFFIXES and _matches_data_ignore_rules(path, rules, is_dir=False))):
                candidates.add(path.relative_to(project_dir).as_posix())
    return candidates


def _missing_keys_and_data(project_dir: Path, inventory: str) -> list[str]:
    listed = set(KEYS_AND_DATA_ROW.findall(inventory))
    patterns = {entry for entry in listed if "*" in entry or "?" in entry}
    missing: list[str] = []
    for path in sorted(_keys_and_data_candidates(project_dir) - listed):
        parents = [parent.as_posix() + "/" for parent in Path(path.rstrip("/")).parents]
        if listed.isdisjoint(parents) and not any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns):
            missing.append(path)
    return missing


def run_keys_and_data_check(project_dir: Path, rep: CheckReporter) -> None:
    inventory_path = project_dir / KEYS_AND_DATA_REL
    try:
        inventory = inventory_path.read_text(encoding="utf-8-sig") if inventory_path.is_file() else ""
        missing = _missing_keys_and_data(project_dir, inventory)
    except (OSError, UnicodeError):
        rep.warn("Could not check keys and data locations. Review docs/KEYS-AND-DATA.md locally.")
        return
    if missing:
        rep.warn(
            f"New keys and data locations to review: {len(missing)}. "
            "Update docs/KEYS-AND-DATA.md on this PC."
        )


def update_keys_and_data(project_dir: Path) -> int:
    """Save likely locations to the installed starter for the owner's review."""
    inventory_path = project_dir / KEYS_AND_DATA_REL
    try:
        inventory = inventory_path.read_text(encoding="utf-8-sig")
        missing = _missing_keys_and_data(project_dir, inventory)
        if missing:
            # Keep candidate names in the project file only. Use a pattern for names unsafe in Markdown.
            entries = [re.sub(r"[`\r\n]", "?", path) for path in missing]
            with inventory_path.open("a", encoding="utf-8") as out:
                out.write("\n" + "".join(f"- `{entry}`\n" for entry in entries))
    except (OSError, UnicodeError):
        print("Could not update docs/KEYS-AND-DATA.md. Review its locations on this PC.")
        return 1
    print("Review docs/KEYS-AND-DATA.md on this PC to confirm the keys and data locations.")
    return 0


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

    if copy_hash != master_hash:
        rep.warn(
            "your guideline copy is out of date (differs from the master guideline); "
            "re-run install.py to update it."
        )
        return

    master_details = {
        p.name: p for p in sorted(master_path.parent.glob(GUIDELINE_DETAIL_GLOB)) if p.is_file()
    }
    copy_dir = project_dir / GUIDELINE_DIR_REL
    detail_problems: list[str] = []
    for name, src in master_details.items():
        dst = copy_dir / name
        if not dst.is_file():
            detail_problems.append(f"missing {name}")
            continue
        try:
            if sha256_file(dst) != sha256_file(src):
                detail_problems.append(f"out of date {name}")
        except OSError:
            detail_problems.append(f"unreadable {name}")
    if copy_dir.is_dir():
        for existing in sorted(copy_dir.glob(GUIDELINE_DETAIL_GLOB)):
            if existing.is_file() and existing.name not in master_details:
                detail_problems.append(f"stale {existing.name}")
    if detail_problems:
        rep.warn(
            f"your guideline copy is out of date ({', '.join(detail_problems)}); "
            "re-run install.py to update it."
        )
    else:
        rep.ok("Guideline copy matches the master guideline.")


def run_always_loaded_size_check_quick(project_dir: Path, rep: CheckReporter) -> None:
    """Warn in --quick (never FAIL) if the kit section of CLAUDE.md + docs/ROLES.md exceeds 21 KB."""
    claude_path = project_dir / "CLAUDE.md"
    roles_path = project_dir / "docs" / "ROLES.md"
    if not claude_path.is_file() or not roles_path.is_file():
        return
    try:
        raw_claude = claude_path.read_bytes()
        if raw_claude.startswith(UTF8_BOM):
            raw_claude = raw_claude[len(UTF8_BOM):]
        claude_text = raw_claude.decode("utf-8")
        lines = claude_text.splitlines()
        begins = [i for i, line in enumerate(lines) if MD_BEGIN_RE.match(line)]
        ends = [i for i, line in enumerate(lines) if MD_END_RE.match(line)]
        if len(begins) != 1 or len(ends) != 1 or ends[0] <= begins[0]:
            return
        kit_claude_bytes = len("\n".join(lines[begins[0] + 1:ends[0]]).encode("utf-8"))
        roles_raw = roles_path.read_bytes()
        if roles_raw.startswith(UTF8_BOM):
            roles_raw = roles_raw[len(UTF8_BOM):]
        roles_bytes = len(roles_raw.replace(b"\r\n", b"\n"))
    except (OSError, UnicodeDecodeError):
        return
    total = kit_claude_bytes + roles_bytes
    if total > ALWAYS_LOADED_MAX_BYTES:
        rep.warn(
            f"Always-loaded kit text is {total} bytes (above the {ALWAYS_LOADED_MAX_BYTES}-byte / 21 KB limit)."
        )
    else:
        rep.ok(f"Always-loaded kit text is {total} bytes (at most 21 KB).")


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
        run_paused_plans_check(project_dir, rep)
        run_claude_limits_format_check_quick(project_dir, rep)
        run_keys_and_data_check(project_dir, rep)
        run_always_loaded_size_check_quick(project_dir, rep)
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


def _run_sub(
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
    fake_records = tmp_root / "empty tool records"
    fake_records.mkdir()
    tool_environment = {
        "HOME": str(fake_records),
        "USERPROFILE": str(fake_records),
        "CODEX_HOME": str(fake_records / "codex"),
        "CLAUDE_CONFIG_DIR": str(fake_records / "claude"),
    }

    def run_sub(cmd, *, env=None, **kwargs):
        return _run_sub(cmd, env={**tool_environment, **(env or {})}, **kwargs)

    def spawn_scenario(cmd, *, env=None, **kwargs):
        return subprocess.Popen(cmd, env={**os.environ, **tool_environment, **(env or {})}, **kwargs)

    ext_tested_dir = write_fake_ext_dir(tmp_root / "fake ext tested", ext_id, tested_ext)
    ext_newer_dir = write_fake_ext_dir(tmp_root / "fake ext newer", ext_id, "9.9.9")
    env_tested = {"ANTIGRAVITY_EXT_DIR": str(ext_tested_dir)}
    env_newer = {"ANTIGRAVITY_EXT_DIR": str(ext_newer_dir)}

    failed_scenarios: list[str] = []

    def check(name: str, fn) -> None:
        try:
            detail = fn()
            rep.ok(f"{name} - {detail}")
        except AssertionError as exc:
            failed_scenarios.append(name)
            rep.fail(f"{name} - {exc}. Likely cause: kit installer or selftest bug. Fix: inspect {tmp_root}.")
        except Exception as exc:  # noqa: BLE001
            failed_scenarios.append(name)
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
            k: v
            for k, v in after_all.items()
            if not k.startswith(".antigravity-kit/backup-")
        }
        assert after_filtered == saved_hashes, (
            f"files after --remove do not match original: "
            f"extra={set(after_filtered) - set(saved_hashes)}, "
            f"missing={set(saved_hashes) - set(after_filtered)}"
        )
        return "--remove restored original files byte-for-byte, kept only safety copies, and refused uninstalled folder"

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
        p1 = spawn_scenario(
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
        p2 = spawn_scenario(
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
        p4 = spawn_scenario(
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
        p5 = spawn_scenario(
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

        # Publish objects and refs to a local bare remote without spawning Git for Windows' shell.
        remote_dir = tmp_root / "S18 remote.git"
        remote_dir.mkdir()
        assert run_sub([git_exe, "init", "--bare"], cwd=remote_dir).returncode == 0
        git("remote", "add", "origin", str(remote_dir))

        def copy_new_object(source: str, destination: str) -> str:
            # Git objects are immutable. Existing copies need no rewrite.
            if not Path(destination).is_file():
                shutil.copyfile(source, destination)
            return destination

        def publish_to_remote(*, set_upstream: bool) -> None:
            branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
            head = git("rev-parse", "HEAD").stdout.strip()
            shutil.copytree(
                proj / ".git" / "objects", remote_dir / "objects",
                copy_function=copy_new_object, dirs_exist_ok=True,
            )
            ref = f"refs/heads/{branch}"
            updated = run_sub([git_exe, "update-ref", ref, head], cwd=remote_dir)
            assert updated.returncode == 0, updated.stderr
            published = run_sub([git_exe, "rev-parse", f"{ref}^{{commit}}"], cwd=remote_dir)
            assert published.returncode == 0 and published.stdout.strip() == head, published.stderr
            git("update-ref", f"refs/remotes/origin/{branch}", head)
            if set_upstream:
                git("branch", f"--set-upstream-to=origin/{branch}")

        publish_to_remote(set_upstream=True)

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
        publish_to_remote(set_upstream=False)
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
        publish_to_remote(set_upstream=False)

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

        return (
            "clean commit passes; private words (file/message/author/filename), fake token and .env fail "
            f"without leaking; new branch skips pushed history; non-English UTF-8 OK; "
            f"60+ commits --all in {speed_elapsed:.2f}s; missing list warns"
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
            proc = spawn_scenario(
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
            (["set", "5", "--by", "Claude Code"], "unknown mode 5"),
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
            proc = spawn_scenario(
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
        detail_ui = master_dir / "CLAUDE-Ansell-ui.md"
        detail_docs = master_dir / "CLAUDE-Ansell-docs.md"
        detail_ui_v1 = b"# UI detail v1\nPalette first.\n"
        detail_ui_v2 = b"# UI detail v2\nPalette and contrast.\n"
        detail_docs_v1 = b"# Docs detail v1\nPlain release notes.\n"
        detail_ui.write_bytes(detail_ui_v1)
        detail_docs.write_bytes(detail_docs_v1)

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
        detail_ui_copy = proj / GUIDELINE_DIR_REL / "CLAUDE-Ansell-ui.md"
        detail_docs_copy = proj / GUIDELINE_DIR_REL / "CLAUDE-Ansell-docs.md"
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
        assert "CLAUDE-Ansell-ui.md" in dry.stdout and "CLAUDE-Ansell-docs.md" in dry.stdout, (
            f"S28(a) preview missing guideline detail files: {dry.stdout!r}"
        )
        assert not mode_file.exists() and not guideline_copy.exists() and not detail_ui_copy.exists() and not board_file.exists(), (
            "S28(a) --dry-run created files"
        )

        # (b) Fresh install with --mode 3 and --guideline: mode file 3, board line, guideline + detail bytes + SHA-256, .gitignore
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
        assert detail_ui_copy.is_file() and detail_ui_copy.read_bytes() == detail_ui_v1, (
            "S28(b) guideline detail CLAUDE-Ansell-ui.md missing or bytes mismatch"
        )
        assert detail_docs_copy.is_file() and detail_docs_copy.read_bytes() == detail_docs_v1, (
            "S28(b) guideline detail CLAUDE-Ansell-docs.md missing or bytes mismatch"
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

        # (c) --quick shows Work mode 3 PASS and guideline copy PASS (matching master), then WARN when detail or master changes
        st_py = str(proj / "scripts" / "selftest.py")
        local_file.write_text(json.dumps({"kit_path": str(fake_kit_dir)}, indent=2) + "\n", encoding="utf-8")
        q1 = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q1.returncode == 0, f"S28(c) --quick failed: {q1.stdout}"
        assert "PASS: Work mode 3 (Antigravity only)." in q1.stdout, f"S28(c) missing mode PASS: {q1.stdout!r}"
        assert "PASS: Guideline copy matches the master guideline." in q1.stdout, (
            f"S28(c) missing guideline match PASS: {q1.stdout!r}"
        )

        # Update detail file on master -> --quick warns out of date (still exit 0)
        detail_ui.write_bytes(detail_ui_v2)
        q_det = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q_det.returncode == 0 and "WARN: your guideline copy is out of date" in q_det.stdout and "CLAUDE-Ansell-ui.md" in q_det.stdout, (
            f"S28(c) missing out-of-date detail WARN: {q_det.stdout!r}"
        )
        # Missing detail copy -> --quick warns too (still exit 0)
        detail_docs_copy.unlink()
        q_miss_det = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q_miss_det.returncode == 0 and "missing CLAUDE-Ansell-docs.md" in q_miss_det.stdout, (
            f"S28(c) missing detail-missing WARN: {q_miss_det.stdout!r}"
        )
        detail_docs_copy.write_bytes(detail_docs_v1)

        # Update master to v2 -> --quick warns out of date (still exit 0)
        master_file.write_bytes(master_v2)
        q2 = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q2.returncode == 0, f"S28(c) --quick out-of-date failed: {q2.stdout}"
        assert "WARN: your guideline copy is out of date" in q2.stdout, (
            f"S28(c) missing out-of-date guideline WARN: {q2.stdout!r}"
        )

        # (d) Upgrade without --mode keeps mode 3, updates guideline + detail_ui to v2, and removes stale detail_docs
        detail_docs.unlink()
        dry_upg = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--guideline", str(master_file), "--dry-run"],
            env=env_tested,
        )
        assert dry_upg.returncode == 0, f"S28(d) upgrade --dry-run failed: {dry_upg.stdout} {dry_upg.stderr}"
        assert "will update .antigravity-kit/guideline/CLAUDE-Ansell-ui.md" in dry_upg.stdout, dry_upg.stdout
        assert "will remove old .antigravity-kit/guideline/CLAUDE-Ansell-docs.md" in dry_upg.stdout, dry_upg.stdout
        assert detail_docs_copy.is_file() and detail_ui_copy.read_bytes() == detail_ui_v1, "S28(d) --dry-run changed detail files"

        upg1 = run_sub(
            [sys.executable, install_py, str(proj), "--skip-venv", "--guideline", str(master_file)],
            env=env_tested,
        )
        assert upg1.returncode == 0, f"S28(d) upgrade failed: {upg1.stdout} {upg1.stderr}"
        assert "Work mode: kept 3 (Antigravity only)." in upg1.stdout, f"S28(d) missing kept line: {upg1.stdout!r}"
        assert "Guideline copy: updated" in upg1.stdout, f"S28(d) missing updated guideline line: {upg1.stdout!r}"
        assert "removed old .antigravity-kit/guideline/CLAUDE-Ansell-docs.md" in upg1.stdout, upg1.stdout
        assert json.loads(read_signal_bytes(mode_file).decode("utf-8"))["mode"] == 3, "S28(d) upgrade changed mode 3"
        assert guideline_copy.read_bytes() == master_v2, "S28(d) guideline copy not updated to v2"
        assert detail_ui_copy.is_file() and detail_ui_copy.read_bytes() == detail_ui_v2, "S28(d) detail_ui not updated to v2"
        assert not detail_docs_copy.exists(), "S28(d) stale detail_docs was not removed"
        rec_upg = json.loads(rec_file.read_text(encoding="utf-8"))
        assert rec_upg.get("guideline_sha256") == sha256_file(master_file), "S28(d) guideline_sha256 not updated"
        local_file.write_text(json.dumps({"kit_path": str(fake_kit_dir)}, indent=2) + "\n", encoding="utf-8")
        q_after_upg = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q_after_upg.returncode == 0 and "PASS: Guideline copy matches the master guideline." in q_after_upg.stdout, q_after_upg.stdout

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
        assert not guideline_copy.exists() and not detail_ui_copy.exists() and not (proj / ".antigravity-kit" / "guideline").exists(), (
            "S28(g) --remove left guideline copy, detail file, or folder behind"
        )
        assert not mode_file.exists(), "S28(g) --remove left work-mode.json behind"
        assert not (proj / "scripts" / "workmode.py").exists(), "S28(g) --remove left workmode.py behind"
        assert not board_file.exists(), "S28(g) --remove left the unchanged starter board behind"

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

        # (b) template/docs/CODER-RULES.md has the .ps1 rule in Pre-approved commands and template/docs/ROLES.md has lessons L1-L4
        coder_rules_text = (kit_dir / "template" / "docs" / "CODER-RULES.md").read_text(encoding="utf-8")
        roles_text = roles_path.read_text(encoding="utf-8")
        pre_match = re.search(
            r"^## Pre-approved commands\b(.*?)(?=^## |\Z)",
            coder_rules_text,
            re.MULTILINE | re.DOTALL,
        )
        assert pre_match is not None, "S37(b) CODER-RULES.md missing '## Pre-approved commands' section"
        pre_section = pre_match.group(1)
        assert ".ps1" in pre_section, (
            "S37(b) CODER-RULES.md 'Pre-approved commands' is missing the .ps1 rule"
        )
        assert "full path" in pre_section.lower(), (
            "S37(b) CODER-RULES.md 'Pre-approved commands' should tell commands to call tools by full path"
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
        p_live = spawn_scenario(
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
        p_restart = spawn_scenario(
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

        # (h) template/docs/PUSH.md documents the rules for --accept-history and --all, and sections/CLAUDE.md points to it
        claude_sec = (kit_dir / "sections" / "CLAUDE.md").read_text(encoding="utf-8")
        push_doc = (kit_dir / "template" / "docs" / "PUSH.md").read_text(encoding="utf-8")
        assert "docs/PUSH.md" in claude_sec, "S39(h) sections/CLAUDE.md missing pointer to docs/PUSH.md"
        assert "--accept-history" in push_doc and "docs/DECISIONS.md" in push_doc, (
            "S39(h) template/docs/PUSH.md missing --accept-history or docs/DECISIONS.md rule"
        )
        assert "private" in push_doc.lower() and "--all" in push_doc, (
            "S39(h) template/docs/PUSH.md missing private-only or --all-before-public rule"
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
        assert KEYS_AND_DATA_REL.as_posix() in (proj_fp / ".vercelignore").read_text(encoding="utf-8").splitlines(), (
            "S40(a) Vercel ignore is missing the project keys and data inventory"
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

    # S41: M15-J1 roles, fallbacks, hand-off notes, and starters (SUBSCRIPTIONS.md, features.json, .handoff/progress.md)
    def s41() -> str:
        kit_docs = (
            "docs/ROLES.md",
            "docs/FALLBACKS.md",
            "docs/HANDOFFS.md",
            "docs/CODER-RULES.md",
            "docs/ROUTING.md",
            "docs/KIT-CARE.md",
            "docs/PUSH.md",
        )
        starters = ("SUBSCRIPTIONS.md", "features.json", ".handoff/progress.md")

        proj = tmp_root / "S41 roles fallbacks handoffs"
        proj.mkdir()

        # (a) Fresh install creates all kit docs and starters and passes --quick
        ins1 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins1.returncode == 0, f"S41(a) fresh install failed: {ins1.stdout} {ins1.stderr}"
        for rel in (*kit_docs, *starters):
            assert (proj / rel).is_file(), f"S41(a) fresh install did not create {rel}"

        q1 = run_sub([sys.executable, str(proj / "scripts" / "selftest.py"), "--quick"], env=env_tested)
        assert q1.returncode == 0, f"S41(a) --quick failed: {q1.stdout}"

        # (b) ROLES.md is 150 lines or fewer and contains the M15-J1 rules and pointers (Coder kit-file list in CODER-RULES.md)
        roles_text = (proj / "docs" / "ROLES.md").read_text(encoding="utf-8")
        coder_rules_text = (proj / "docs" / "CODER-RULES.md").read_text(encoding="utf-8")
        roles_lines = roles_text.splitlines()
        assert len(roles_lines) <= 150, f"S41(b) docs/ROLES.md has {len(roles_lines)} lines (limit 150)"
        roles_low = roles_text.lower()
        coder_low = coder_rules_text.lower()
        for expected_ref in (
            "subscriptions.md",
            "docs/fallbacks.md",
            "docs/handoffs.md",
            "docs/keys-and-data.md",
            "docs/coder-rules.md",
            "95%",
            "one automatic fix round",
            "code** style",
            "when the project has screens",
            "scripts/limits.py",
        ):
            assert expected_ref in roles_low, f"S41(b) docs/ROLES.md missing {expected_ref!r}"
        for expected_coder_ref in (
            "scripts/limits.py",
            "scripts/statusline.py",
            "docs/prompts/",
            ".claude/agents/",
            ".claude/settings.json",
        ):
            assert expected_coder_ref in coder_low, f"S41(b) docs/CODER-RULES.md missing {expected_coder_ref!r}"
        assert "claude code writing code** happens only in work mode 2" not in roles_low, (
            "S41(b) docs/ROLES.md still has the old 'Claude never writes code in mode 1' rule"
        )
        assert "breaks the work into milestones" in roles_low and "small, testable jobs" in roles_low, (
            "S41(b) docs/ROLES.md Orchestrator missing planning advice (milestones and small, testable jobs)"
        )
        assert "**modes 2 and 3" in roles_low and "owner talks only in claude code" in roles_low, (
            "S41(b) docs/ROLES.md missing '**Modes 2 and 3...' label or panel-chat exception"
        )
        assert "## when the owner isn't satisfied (revision)" in roles_low and "owner's notes" in roles_low, (
            "S41(b) docs/ROLES.md missing '## When the owner isn't satisfied (revision)' or Owner's notes steps"
        )

        # Every section name cited as "<name>" together with docs/ROLES.md or docs/CODER-RULES.md across kit files must exist in that doc
        for doc_rel, doc_text, required_cites in (
            (
                "docs/ROLES.md",
                roles_text,
                ("When the owner isn't satisfied (revision)", "Modes 2 and 3"),
            ),
            (
                "docs/CODER-RULES.md",
                coder_rules_text,
                ("Pre-approved commands",),
            ),
        ):
            escaped_doc = re.escape(doc_rel)
            cite_before = re.compile(rf'"([^"\n]+)"\s+(?:in|of|from)\s+`?{escaped_doc}`?')
            cite_after = re.compile(rf'`?{escaped_doc}`?(?:\]\([^)]+\))?\s*(?:,|\()\s*(?:especially\s+)?"([^"\n]+)"')
            cited_sections: set[str] = set()
            for folder_name in ("sections", "template", "personal-commands"):
                folder = kit_dir / folder_name
                if not folder.is_dir():
                    continue
                for fpath in sorted(folder.rglob("*")):
                    if not fpath.is_file() or "__pycache__" in fpath.parts or fpath.suffix == ".pyc":
                        continue
                    if fpath.resolve() == (kit_dir / "template" / doc_rel).resolve():
                        continue
                    txt = fpath.read_text(encoding="utf-8", errors="ignore")
                    for pattern in (cite_before, cite_after):
                        for m_cite in pattern.finditer(txt):
                            cited_sections.add(m_cite.group(1))
            for required_cite in required_cites:
                assert required_cite in cited_sections, (
                    f"S41(b) expected kit files to cite {required_cite!r} with {doc_rel}; found {sorted(cited_sections)}"
                )
            for cited in sorted(cited_sections):
                assert cited in doc_text, (
                    f"S41(b) kit files cite {cited!r} in {doc_rel}, but it is missing from installed {doc_rel}"
                )

        # (c) FALLBACKS.md has the per-plan note, no second-account line, all 7 setups, and a role map per setup
        fb_text = (proj / "docs" / "FALLBACKS.md").read_text(encoding="utf-8")
        fb_low = fb_text.lower()
        assert "per plan" in fb_low, "S41(c) docs/FALLBACKS.md missing 'per plan' note"
        assert "second claude account" not in fb_low, "S41(c) docs/FALLBACKS.md must not include second Claude account"
        assert "(low)" not in fb_low, "S41(c) docs/FALLBACKS.md lists a Low-effort model"
        model_name = re.compile(r"\b(?:Opus|Sonnet|Haiku|Neon|Hydrogen|Carbon|Sol|Astra)\b(?:\s+\d+(?:\.\d+)*)?")
        effort_level = re.compile(r"\s+\((?:High|Medium|XHigh)\)")

        def check_model_effort(table: str, label: str) -> None:
            for row in table.splitlines():
                if row.startswith("|"):
                    for cell in row.strip("|").split("|"):
                        model = model_name.search(cell)
                        if model:
                            assert effort_level.match(cell, model.end()), (
                                f"S41(c) {label} missing model effort in {cell.strip()!r}"
                            )

        full_table = re.search(r"^## Full role table\b(.*?)(?=^## |\Z)", fb_text, re.M | re.S)
        assert full_table is not None, "S41(c) missing full role table"
        check_model_effort(full_table.group(1), "full role table")
        helpers = sorted((proj / ".claude" / "agents").glob("*.md"))
        assert helpers, "S41(c) no installed Claude helpers"
        for helper in helpers:
            efforts = re.findall(r"^effort:[ \t]*(\w+)", helper.read_text(encoding="utf-8"), re.M)
            assert efforts and all(level in ("high", "medium", "xhigh") for level in efforts), (
                f"S41(c) missing or invalid effort in {helper.name}: {efforts}"
            )

        setups_match = re.search(
            r"^## Plan-by-plan setups\b(.*?)(?=^## |\Z)",
            fb_text,
            re.MULTILINE | re.DOTALL,
        )
        assert setups_match is not None, "S41(c) docs/FALLBACKS.md missing '## Plan-by-plan setups' section"
        setup_names: list[str] = []
        for ln in setups_match.group(1).splitlines():
            stripped = ln.strip()
            if not stripped.startswith("|"):
                continue
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if not cells or cells[0] in ("Plans active", "---") or set(cells[0]) <= {"-", ":"}:
                continue
            setup_names.append(cells[0])
        assert len(setup_names) == 7, f"S41(c) expected 7 setup rows in FALLBACKS.md, found {len(setup_names)}: {setup_names}"

        required_roles = (
            "setup",
            "planner",
            "explorer",
            "test-designer",
            "builder-core",
            "builder-ui",
            "builder-light",
            "reviewer",
            "signoff",
            "security-check",
            "recorder",
        )
        for name in setup_names:
            sec_re = re.compile(
                rf"^### Setup:\s*{re.escape(name)}\s*$(.*?)(?=^### |\Z)",
                re.MULTILINE | re.DOTALL,
            )
            m_sec = sec_re.search(fb_text)
            assert m_sec is not None, f"S41(c) FALLBACKS.md missing role map section for setup {name!r}"
            sec_body = m_sec.group(1)
            check_model_effort(sec_body, name)
            assert "| Role | Main | Fallback 1 | Fallback 2 |" in sec_body, (
                f"S41(c) role map for {name!r} missing standard table header"
            )
            role_keys = [
                c.strip()
                for ln in sec_body.splitlines()
                if ln.strip().startswith("|")
                for c in [ln.strip().strip("|").split("|")[0]]
                if c.strip() not in ("Role", "") and not set(c.strip()) <= {"-", ":"}
            ]
            for role_key in required_roles:
                assert role_key in role_keys, (
                    f"S41(c) role map for {name!r} missing role {role_key!r}: {role_keys}"
                )
            if name == "Claude only":
                for line_role in ("test-designer", "reviewer"):
                    row_line = next(
                        (ln for ln in sec_body.splitlines() if ln.strip().startswith(f"| {line_role} |")),
                        "",
                    )
                    assert "only when sonnet didn't build this feature" in row_line.lower(), (
                        f"S41(c) Claude only {line_role} fallback missing Sonnet-independence note: {row_line!r}"
                    )

        # (d) HANDOFFS.md has the 4 parts in order, "Files read:", and one send-back; starters have right shape
        ho_text = (proj / "docs" / "HANDOFFS.md").read_text(encoding="utf-8")
        ho_low = ho_text.lower()
        positions = [
            ho_low.find("hard rules for this job"),
            ho_low.find("done when"),
            ho_low.find("read in full"),
            ho_low.find("write:"),
        ]
        assert all(p >= 0 for p in positions) and positions == sorted(positions), (
            f"S41(d) HANDOFFS.md missing the 4 parts in order: positions={positions}"
        )
        assert "files read:" in ho_low and "once" in ho_low and "tells the owner" in ho_low, (
            "S41(d) HANDOFFS.md missing 'Files read:' or one send-back rule"
        )

        sub_text = (proj / "SUBSCRIPTIONS.md").read_text(encoding="utf-8")
        assert "second claude account" not in sub_text.lower(), "S41(d) SUBSCRIPTIONS.md has second Claude account"
        assert "## Roles in this project" in sub_text, "S41(d) SUBSCRIPTIONS.md missing '## Roles in this project'"

        feat_data = json.loads((proj / "features.json").read_text(encoding="utf-8"))
        assert isinstance(feat_data, dict) and feat_data.get("features") == [], (
            f"S41(d) features.json must have empty 'features' list: {feat_data!r}"
        )
        assert "passes" in str(feat_data.get("note", "")).lower(), (
            f"S41(d) features.json note missing 'passes': {feat_data!r}"
        )

        prog_lines = (proj / ".handoff" / "progress.md").read_text(encoding="utf-8").splitlines()
        assert len(prog_lines) == 1 and "model switches" in prog_lines[0].lower() and "starting test results" in prog_lines[0].lower(), (
            f"S41(d) .handoff/progress.md unexpected header: {prog_lines!r}"
        )

        # (e) Second install keeps owner's edited starters unchanged while restoring an edited kit doc
        edited_starters = {
            "SUBSCRIPTIONS.md": b"# Owner custom subscriptions\nActive setup: Claude + Google\n",
            "features.json": b'{\n  "note": "Owner edit",\n  "features": [{"id": "F1", "passes": false}]\n}\n',
            ".handoff/progress.md": b"# Progress log\n- 13 Dec 2026: reviewer -> Opus (test)\n",
        }
        for rel, data in edited_starters.items():
            (proj / rel).write_bytes(data)

        orig_fb_bytes = (proj / "docs" / "FALLBACKS.md").read_bytes()
        (proj / "docs" / "FALLBACKS.md").write_bytes(orig_fb_bytes + b"\n# hand edit\n")

        ins2 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins2.returncode == 0, f"S41(e) second install failed: {ins2.stdout} {ins2.stderr}"
        for rel, data in edited_starters.items():
            assert (proj / rel).read_bytes() == data, f"S41(e) second install overwrote edited starter {rel}"
        assert (proj / "docs" / "FALLBACKS.md").read_bytes() == orig_fb_bytes, (
            "S41(e) second install did not restore kit doc docs/FALLBACKS.md"
        )

        # (f) --remove removes the three kit docs and leaves the edited starters untouched byte-for-byte
        rem = run_sub([sys.executable, install_py, str(proj), "--remove"], env=env_tested)
        assert rem.returncode == 0, f"S41(f) --remove failed: {rem.stdout} {rem.stderr}"
        for rel in kit_docs:
            assert not (proj / rel).exists(), f"S41(f) --remove left kit doc behind: {rel}"
        for rel, data in edited_starters.items():
            assert (proj / rel).is_file() and (proj / rel).read_bytes() == data, (
                f"S41(f) --remove altered or deleted starter {rel}"
            )

        return (
            f"fresh install created all {len(kit_docs) + len(starters)} files; ROLES.md is {len(roles_lines)} lines (<=150); "
            "all 7 FALLBACKS.md setups have role maps; second install kept edited starters and restored kit doc; "
            f"--remove deleted the {len(kit_docs)} kit docs and left all {len(starters)} starters untouched"
        )

    # S42: M15-J2 instructions per tool (AGENTS.md three parts <=120 lines & <32 KiB after install & upgrade;
    # CLAUDE.md Helpers and usage once, <=170 lines, Compact instructions, Usage line, one automatic fix round)
    def s42() -> str:
        def extract_kit_section(path: Path) -> str:
            lines = path.read_text(encoding="utf-8").splitlines()
            begins = [i for i, ln in enumerate(lines) if MD_BEGIN_RE.match(ln)]
            ends = [i for i, ln in enumerate(lines) if MD_END_RE.match(ln)]
            assert len(begins) == 1 and len(ends) == 1 and ends[0] > begins[0], (
                f"S42 {path.name} missing clean kit markers (begins={begins}, ends={ends})"
            )
            return "\n".join(lines[begins[0] + 1:ends[0]])

        proj = tmp_root / "S42 tool instructions"
        proj.mkdir()
        owner_agents_intro = "# Owner agent notes\nKeep this intro.\n"
        owner_claude_intro = "# Owner project rules\nKeep this section.\n"
        (proj / "AGENTS.md").write_text(owner_agents_intro, encoding="utf-8")
        (proj / "CLAUDE.md").write_text(owner_claude_intro, encoding="utf-8")

        def verify_sections(stage: str) -> tuple[int, int, int]:
            agents_full = (proj / "AGENTS.md").read_text(encoding="utf-8")
            claude_full = (proj / "CLAUDE.md").read_text(encoding="utf-8")
            assert agents_full.startswith(owner_agents_intro), f"S42({stage}) AGENTS.md owner text altered"
            assert claude_full.startswith(owner_claude_intro), f"S42({stage}) CLAUDE.md owner text altered"

            agents_sec = extract_kit_section(proj / "AGENTS.md")
            agents_lines = agents_sec.splitlines()
            agents_bytes = len(agents_sec.encode("utf-8"))
            assert len(agents_lines) <= 120, f"S42({stage}) AGENTS.md kit part has {len(agents_lines)} lines (limit 120)"
            assert agents_bytes < 32 * 1024, f"S42({stage}) AGENTS.md kit part is {agents_bytes} bytes (>= 32 KiB)"

            headings = ("## Every tool", "## If you are Antigravity", "## If you are Codex")
            positions: list[int] = []
            for h in headings:
                assert agents_lines.count(h) == 1, (
                    f"S42({stage}) AGENTS.md expected heading {h!r} exactly once, found {agents_lines.count(h)}"
                )
                positions.append(agents_lines.index(h))
            assert positions == sorted(positions), f"S42({stage}) AGENTS.md headings out of order: {positions}"

            every_tool_part = "\n".join(agents_lines[positions[0]:positions[1]])
            shared_rules = (
                "- Python is `.venv\\Scripts\\python.exe`. Add libraries to `.venv` only, and only with the job's pre-approved install command.",
                "- Other tools (Node.js, git, ffmpeg ...) are portable copies in `.tools/`, called by full path. Downloads and caches stay inside the project (pip `--no-cache-dir`; npm with `npm_config_cache` in `.tools/`).",
                "- If a command is blocked (writing outside the project, internet, permissions), don't look for a way around it: write the command and its message in your report under \"Doubts or questions\".",
            )
            for rule in shared_rules:
                assert rule in every_tool_part.splitlines(), f"S42({stage}) missing shared rule: {rule}"
            assert len(re.findall(r"^- Python is ", agents_sec, re.M)) == 1, (
                f"S42({stage}) expected one Python rule in AGENTS.md"
            )
            codex_part = "\n".join(agents_lines[positions[2]:])
            assert "### The owner does not talk in this panel" in every_tool_part, (
                f"S42({stage}) '### The owner does not talk in this panel' must sit under '## Every tool'"
            )
            assert 'see "Pre-approved commands" in `docs/CODER-RULES.md`' in every_tool_part, (
                f"S42({stage}) '## Every tool' missing exact Pre-approved commands citation"
            )
            codex_low = codex_part.lower()
            for expected_codex in (
                "mode 1",
                "modes 2 and 3",
                "mode 4",
                "codex only",
                "/work-mode",
                "guideline copy",
                "don't apply in mode 4",
            ):
                assert expected_codex in codex_low, (
                    f"S42({stage}) '## If you are Codex' missing {expected_codex!r}"
                )

            agents_low = agents_sec.lower()
            for expected in (
                "docs/roles.md",
                "subscriptions.md",
                "docs/keys-and-data.md",
                "docs/handoffs.md",
                "gemini model only",
                "never pick a claude model in antigravity",
                "which model you used",
                "edit app code only when you are this job's builder",
                "pre-approved commands",
            ):
                assert expected in agents_low, f"S42({stage}) AGENTS.md kit part missing {expected!r}"

            claude_sec = extract_kit_section(proj / "CLAUDE.md")
            claude_lines = claude_sec.splitlines()
            assert len(claude_lines) <= 170, f"S42({stage}) CLAUDE.md kit part has {len(claude_lines)} lines (limit 170)"
            assert claude_sec.count("Helpers and usage") == 1, (
                f"S42({stage}) CLAUDE.md expected 'Helpers and usage' once, found {claude_sec.count('Helpers and usage')}"
            )
            claude_low = claude_sec.lower()
            for expected in (
                "### helpers and usage",
                "scout",
                "test-runner",
                "recorder",
                "never pass a model when starting a helper",
                "2 helpers at once",
                "one writer",
                "agent teams",
                "gemini models only",
                "/clear",
                "limits.py <role>",
                "95%",
                "### compact instructions",
                "**usage:**",
                "limits.py show",
                "30 days",
                "one automatic fix round",
            ):
                assert expected in claude_low, f"S42({stage}) CLAUDE.md kit part missing {expected!r}"
            assert "at most 3 fix rounds" not in claude_low, (
                f"S42({stage}) CLAUDE.md still mentions 'at most 3 fix rounds'"
            )
            route_line = next(line for line in claude_lines if line.startswith("2. **Route**"))
            assert "docs/ROUTING.md" in route_line, f"S42({stage}) CLAUDE.md Route step missing pointer to docs/ROUTING.md"
            routing_lines = (proj / "docs" / "ROUTING.md").read_text(encoding="utf-8").splitlines()
            routing_route_line = next(line for line in routing_lines if line.startswith("**Route**"))
            picker_line = next(line for line in routing_lines if "**Codex jobs:**" in line)
            assert all(part in routing_route_line for part in (
                "the Orchestrator installs it", "`.venv` before routing", "Agent mode has no internet",
            )), f"S42({stage}) Codex library install line is missing from docs/ROUTING.md"
            assert all(part in picker_line for part in (
                "model picker choose <model> · <level>", "Codex stops", "type **switched**",
            )), f"S42({stage}) Codex model picker line is missing from docs/ROUTING.md"
            return len(agents_lines), agents_bytes, len(claude_lines)

        # (a) Fresh install
        ins1 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins1.returncode == 0, f"S42(a) fresh install failed: {ins1.stdout} {ins1.stderr}"
        a_lines, a_bytes, c_lines = verify_sections("install")

        # (b) Simulated upgrade from kit 2.4 keeps owner text, all 3 AGENTS headings, and Helpers and usage once
        rec_path = proj / RECORD_REL
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        rec["kit_version"] = "2.4"
        rec_path.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
        (proj / "AGENTS.md").write_text(
            owner_agents_intro
            + "\n<!-- antigravity-kit:begin (kit 2.4) -->\n# Old Antigravity only\n<!-- antigravity-kit:end -->\n",
            encoding="utf-8",
        )
        (proj / "CLAUDE.md").write_text(
            owner_claude_intro
            + "\n<!-- antigravity-kit:begin (kit 2.4) -->\n## Old Claude section\n<!-- antigravity-kit:end -->\n",
            encoding="utf-8",
        )

        ins2 = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins2.returncode == 0, f"S42(b) upgrade install failed: {ins2.stdout} {ins2.stderr}"
        verify_sections("upgrade")

        q = run_sub([sys.executable, str(proj / "scripts" / "selftest.py"), "--quick"], env=env_tested)
        assert q.returncode == 0, f"S42(b) --quick failed after upgrade: {q.stdout}"

        return (
            f"AGENTS.md keeps all 3 part headings after install & upgrade ({a_lines} lines <=120, {a_bytes} bytes <32 KiB); "
            f"CLAUDE.md has 'Helpers and usage' once ({c_lines} lines <=170) with Compact instructions, Usage line, and 1-fix rule"
        )

    # S43: M15-J3 10 Claude helpers + .claude/settings.json merge/questions/byte-for-byte --remove
    def s43() -> str:
        expected_helpers = (
            ("scout.md", "haiku"),
            ("test-runner.md", "haiku"),
            ("test-designer.md", "sonnet"),
            ("builder.md", "sonnet"),
            ("builder-light.md", "haiku"),
            ("reviewer.md", "opus"),
            ("reviewer-backup.md", "sonnet"),
            ("signoff.md", "opus"),
            ("security-check.md", "opus"),
            ("recorder.md", "haiku"),
        )
        forbidden_model_words = ("neon", "hydrogen", "sol", "carbon")

        # (a) Fresh install: all 10 helpers installed with model:, KEYS-AND-DATA line, and no other-tool model names;
        # fresh settings.json has only kit keys and never sets SUBAGENT_MODEL*; --remove cleans up settings.json
        proj_fresh = tmp_root / "S43 fresh helpers"
        proj_fresh.mkdir()
        ins_f = run_sub([sys.executable, install_py, str(proj_fresh), "--skip-venv"], env=env_tested)
        assert ins_f.returncode == 0, f"S43(a) fresh install failed: {ins_f.stdout} {ins_f.stderr}"

        agents_dir = proj_fresh / ".claude" / "agents"
        for fname, expected_model in expected_helpers:
            hpath = agents_dir / fname
            assert hpath.is_file(), f"S43(a) missing helper {fname}"
            htxt = hpath.read_text(encoding="utf-8")
            assert re.search(rf"^model:\s*{re.escape(expected_model)}\s*$", htxt, re.MULTILINE), (
                f"S43(a) {fname} missing 'model: {expected_model}' line"
            )
            assert "docs/KEYS-AND-DATA.md" in htxt, f"S43(a) {fname} missing docs/KEYS-AND-DATA.md line"
            for word in forbidden_model_words:
                assert not re.search(rf"\b{word}\b", htxt, re.IGNORECASE), (
                    f"S43(a) {fname} unexpectedly names other-tool model {word!r}"
                )
        for rev_name in ("reviewer.md", "reviewer-backup.md"):
            rtxt = (agents_dir / rev_name).read_text(encoding="utf-8").lower()
            assert "skip code style" in rtxt and "docs/design.md" in rtxt, (
                f"S43(a) {rev_name} missing 'skip code style' or 'docs/DESIGN.md'"
            )
            assert "never when this helper's model built the feature" in rtxt, (
                f"S43(a) {rev_name} missing self-review guard"
            )

        settings_f = proj_fresh / ".claude" / "settings.json"
        assert settings_f.is_file(), "S43(a) fresh install did not create .claude/settings.json"
        sdata_f = json.loads(settings_f.read_text(encoding="utf-8"))
        assert sdata_f.get("model") == "opusplan", f"S43(a) wrong model: {sdata_f}"
        assert sdata_f.get("env") == {"CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": "2"}, f"S43(a) wrong env: {sdata_f}"
        sl_f = sdata_f.get("statusLine")
        assert isinstance(sl_f, dict) and sl_f.get("type") == "command", f"S43(a) wrong statusLine: {sl_f}"
        sl_cmd = sl_f.get("command", "")
        assert ".venv/Scripts/python.exe" in sl_cmd and "scripts/statusline.py" in sl_cmd and "\\" not in sl_cmd, (
            f"S43(a) statusLine command must use forward slashes: {sl_cmd!r}"
        )
        assert '".venv/Scripts/python.exe"' in sl_cmd, f"S43(a) statusLine python path must be quoted: {sl_cmd!r}"
        for forbidden_var in ("CLAUDE_CODE_SUBAGENT_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL_FORCE"):
            assert forbidden_var not in sdata_f and forbidden_var not in sdata_f.get("env", {}), (
                f"S43(a) kit wrote forbidden variable {forbidden_var}"
            )

        # Nothing in kit templates, starters, sections, or personal-commands sets CLAUDE_CODE_SUBAGENT_MODEL_FORCE
        set_force_re = re.compile(r"CLAUDE_CODE_SUBAGENT_MODEL_FORCE\s*[\"']?\s*[:=]")
        for sub_name in ("template", "starters", "sections", "personal-commands"):
            sub_dir = kit_dir / sub_name
            if not sub_dir.is_dir():
                continue
            for fpath in sorted(sub_dir.rglob("*")):
                if not fpath.is_file() or "__pycache__" in fpath.parts or fpath.suffix == ".pyc":
                    continue
                txt = fpath.read_text(encoding="utf-8", errors="ignore")
                assert not set_force_re.search(txt), (
                    f"S43(a) kit file {fpath.relative_to(kit_dir).as_posix()} sets CLAUDE_CODE_SUBAGENT_MODEL_FORCE"
                )

        rem_f = run_sub([sys.executable, install_py, str(proj_fresh), "--remove"], env=env_tested)
        assert rem_f.returncode == 0, f"S43(a) fresh --remove failed: {rem_f.stdout}"
        assert not settings_f.exists() and not (proj_fresh / ".claude").exists(), (
            "S43(a) fresh --remove left .claude/settings.json or empty .claude/ behind"
        )

        # (b) Existing project with its own reviewer.md and settings.json (custom key, own model, custom indent, no trailing NL)
        proj_own = tmp_root / "S43 own helper and settings"
        (proj_own / ".claude" / "agents").mkdir(parents=True)
        own_rev_path = proj_own / ".claude" / "agents" / "reviewer.md"
        own_rev_bytes = b"---\nname: reviewer\nmodel: sonnet\n---\nOwner custom reviewer.\n"
        own_rev_path.write_bytes(own_rev_bytes)

        own_settings_path = proj_own / ".claude" / "settings.json"
        own_settings_bytes = (
            b'{\n    "customOwnerKey": "keep-me",\n    "model": "sonnet",\n'
            b'    "env": {\n        "MY_FLAG": "1",\n        "CLAUDE_CODE_SUBAGENT_MODEL_FORCE": "1"\n    }\n}'
        )
        own_settings_path.write_bytes(own_settings_bytes)

        # Preview shows both helper choices, the merged settings file, and questions for owner's model & FORCE; changes nothing
        snap_before = snapshot_hashes(proj_own)
        dry_o = run_sub([sys.executable, install_py, str(proj_own), "--skip-venv", "--dry-run"], env=env_tested)
        assert dry_o.returncode == 0, f"S43(b) --dry-run failed: {dry_o.stdout} {dry_o.stderr}"
        assert snapshot_hashes(proj_own) == snap_before, "S43(b) --dry-run modified files"
        assert "kit-reviewer.md" in dry_o.stdout and "--replace-conflicts" in dry_o.stdout, (
            f"S43(b) preview missing helper conflict choices: {dry_o.stdout!r}"
        )
        assert "Preview of merged .claude/settings.json:" in dry_o.stdout, (
            f"S43(b) preview missing merged settings.json block: {dry_o.stdout!r}"
        )
        assert '"customOwnerKey": "keep-me"' in dry_o.stdout, (
            f"S43(b) preview missing owner's custom key: {dry_o.stdout!r}"
        )
        assert "Questions for Claude to ask the owner" in dry_o.stdout, (
            f"S43(b) preview missing owner questions section: {dry_o.stdout!r}"
        )
        assert '"model": "sonnet"' in dry_o.stdout and "CLAUDE_CODE_SUBAGENT_MODEL_FORCE" in dry_o.stdout, (
            f"S43(b) preview did not report owner's model or CLAUDE_CODE_SUBAGENT_MODEL_FORCE: {dry_o.stdout!r}"
        )

        # Real install keeps owner's reviewer.md and settings keys, adds kit-reviewer.md and only missing kit keys
        ins_o = run_sub([sys.executable, install_py, str(proj_own), "--skip-venv"], env=env_tested)
        assert ins_o.returncode == 0, f"S43(b) install failed: {ins_o.stdout} {ins_o.stderr}"
        assert own_rev_path.read_bytes() == own_rev_bytes, "S43(b) owner's reviewer.md was modified"
        kit_rev_path = proj_own / ".claude" / "agents" / "kit-reviewer.md"
        assert kit_rev_path.is_file(), "S43(b) kit-reviewer.md was not installed"
        kit_rev_txt = kit_rev_path.read_text(encoding="utf-8")
        assert "name: kit-reviewer" in kit_rev_txt and "model: opus" in kit_rev_txt, (
            f"S43(b) kit-reviewer.md missing expected frontmatter: {kit_rev_txt!r}"
        )
        for fname, _ in expected_helpers:
            if fname == "reviewer.md":
                continue
            assert (proj_own / ".claude" / "agents" / fname).is_file(), f"S43(b) missing other helper {fname}"

        merged_o = json.loads(own_settings_path.read_text(encoding="utf-8"))
        assert merged_o["customOwnerKey"] == "keep-me", "S43(b) customOwnerKey lost"
        assert merged_o["model"] == "sonnet", f"S43(b) owner's model was overwritten: {merged_o}"
        assert merged_o["env"]["MY_FLAG"] == "1", "S43(b) owner's env.MY_FLAG lost"
        assert merged_o["env"]["CLAUDE_CODE_SUBAGENT_MODEL_FORCE"] == "1", (
            "S43(b) owner's CLAUDE_CODE_SUBAGENT_MODEL_FORCE was altered"
        )
        assert merged_o["env"]["CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS"] == "2", (
            "S43(b) kit did not merge CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS"
        )
        assert merged_o["statusLine"]["type"] == "command", "S43(b) kit did not merge statusLine"

        rec_o = json.loads((proj_own / RECORD_REL).read_text(encoding="utf-8"))
        rec_added = set(rec_o.get("settings", {}).get("added_keys", []))
        assert rec_added == {"env.CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS", "statusLine"}, (
            f"S43(b) installed.json recorded wrong added_keys: {rec_added}"
        )

        # --quick passes and second install is a no-op
        q_o = run_sub([sys.executable, str(proj_own / "scripts" / "selftest.py"), "--quick"], env=env_tested)
        assert q_o.returncode == 0, f"S43(b) --quick failed: {q_o.stdout}"
        ins_o2 = run_sub([sys.executable, install_py, str(proj_own), "--skip-venv"], env=env_tested)
        assert ins_o2.returncode == 0 and "nothing to change" in ins_o2.stdout.lower(), (
            f"S43(b) second install was not a no-op: {ins_o2.stdout!r}"
        )

        # --remove removes kit-reviewer.md and the other 9 helpers, keeps owner's reviewer.md, restores settings byte-for-byte
        rem_o = run_sub([sys.executable, install_py, str(proj_own), "--remove"], env=env_tested)
        assert rem_o.returncode == 0, f"S43(b) --remove failed: {rem_o.stdout} {rem_o.stderr}"
        assert not kit_rev_path.exists(), "S43(b) --remove left kit-reviewer.md behind"
        assert own_rev_path.is_file() and own_rev_path.read_bytes() == own_rev_bytes, (
            "S43(b) --remove altered or deleted owner's reviewer.md"
        )
        assert own_settings_path.is_file() and own_settings_path.read_bytes() == own_settings_bytes, (
            f"S43(b) --remove did not restore .claude/settings.json byte-for-byte:\n"
            f"got:      {own_settings_path.read_bytes()!r}\n"
            f"expected: {own_settings_bytes!r}"
        )

        # (c) --replace-conflicts backs up and replaces owner's reviewer.md
        proj_rep = tmp_root / "S43 replace helper"
        (proj_rep / ".claude" / "agents").mkdir(parents=True)
        rep_rev = proj_rep / ".claude" / "agents" / "reviewer.md"
        rep_rev.write_bytes(own_rev_bytes)
        ins_rep = run_sub(
            [sys.executable, install_py, str(proj_rep), "--skip-venv", "--replace-conflicts"],
            env=env_tested,
        )
        assert ins_rep.returncode == 0, f"S43(c) --replace-conflicts failed: {ins_rep.stdout}"
        assert rep_rev.read_bytes() == (kit_dir / "template" / ".claude" / "agents" / "reviewer.md").read_bytes(), (
            "S43(c) reviewer.md was not replaced by kit version"
        )
        backups_rep = list((proj_rep / ".antigravity-kit").glob("backup-*/.claude/agents/reviewer.md"))
        assert backups_rep and backups_rep[0].read_bytes() == own_rev_bytes, (
            "S43(c) owner's reviewer.md not found in safety copy"
        )

        # (d) Owner later changes a kit-added setting ("model": "sonnet") -> re-install keeps it, asks, drops from added_keys;
        # --remove keeps .claude/settings.json with "model": "sonnet" and removes the other two kit keys
        proj_edit = tmp_root / "S43 owner edits kit setting"
        proj_edit.mkdir()
        ins_e1 = run_sub([sys.executable, install_py, str(proj_edit), "--skip-venv"], env=env_tested)
        assert ins_e1.returncode == 0, f"S43(d) initial install failed: {ins_e1.stdout}"
        set_e = proj_edit / ".claude" / "settings.json"
        sdata_e = json.loads(set_e.read_text(encoding="utf-8"))
        sdata_e["model"] = "sonnet"
        set_e.write_text(json.dumps(sdata_e, indent=2) + "\n", encoding="utf-8")

        ins_e2 = run_sub([sys.executable, install_py, str(proj_edit), "--skip-venv"], env=env_tested)
        assert ins_e2.returncode == 0, f"S43(d) re-install failed: {ins_e2.stdout} {ins_e2.stderr}"
        sdata_e2 = json.loads(set_e.read_text(encoding="utf-8"))
        assert sdata_e2.get("model") == "sonnet", f"S43(d) re-install overwrote owner's model: {sdata_e2}"
        assert "Questions for Claude to ask the owner" in ins_e2.stdout and '"model": "sonnet"' in ins_e2.stdout, (
            f"S43(d) re-install did not report owner's changed model as a question: {ins_e2.stdout!r}"
        )
        rec_e2 = json.loads((proj_edit / RECORD_REL).read_text(encoding="utf-8"))
        assert "model" not in rec_e2.get("settings", {}).get("added_keys", []), (
            f"S43(d) installed.json still lists model in added_keys: {rec_e2.get('settings')}"
        )

        rem_e = run_sub([sys.executable, install_py, str(proj_edit), "--remove"], env=env_tested)
        assert rem_e.returncode == 0, f"S43(d) --remove failed: {rem_e.stdout} {rem_e.stderr}"
        assert set_e.is_file(), "S43(d) --remove deleted .claude/settings.json despite owner's model change"
        sdata_rem = json.loads(set_e.read_text(encoding="utf-8"))
        assert sdata_rem == {"model": "sonnet"}, (
            f"S43(d) --remove did not keep only owner's model: got {sdata_rem}"
        )

        # (e) Owner later deletes a kit-added setting (statusLine, and also env) -> re-install does not add it back
        proj_del = tmp_root / "S43 owner deletes kit setting"
        proj_del.mkdir()
        ins_d1 = run_sub([sys.executable, install_py, str(proj_del), "--skip-venv"], env=env_tested)
        assert ins_d1.returncode == 0, f"S43(e) initial install failed: {ins_d1.stdout}"
        set_d = proj_del / ".claude" / "settings.json"
        sdata_d = json.loads(set_d.read_text(encoding="utf-8"))
        sdata_d.pop("statusLine", None)
        sdata_d.pop("env", None)
        set_d.write_text(json.dumps(sdata_d, indent=2) + "\n", encoding="utf-8")

        ins_d2 = run_sub([sys.executable, install_py, str(proj_del), "--skip-venv"], env=env_tested)
        assert ins_d2.returncode == 0, f"S43(e) re-install failed: {ins_d2.stdout} {ins_d2.stderr}"
        sdata_d2 = json.loads(set_d.read_text(encoding="utf-8"))
        assert "statusLine" not in sdata_d2 and "env" not in sdata_d2, (
            f"S43(e) re-install re-added owner-deleted statusLine/env: {sdata_d2}"
        )
        assert "Questions for Claude to ask the owner" not in ins_d2.stdout, (
            f"S43(e) unexpected question for owner-deleted key: {ins_d2.stdout!r}"
        )
        # Third install also respects the deletion (declined_keys remembered)
        ins_d3 = run_sub([sys.executable, install_py, str(proj_del), "--skip-venv"], env=env_tested)
        assert ins_d3.returncode == 0, f"S43(e) third install failed: {ins_d3.stdout}"
        sdata_d3 = json.loads(set_d.read_text(encoding="utf-8"))
        assert "statusLine" not in sdata_d3 and "env" not in sdata_d3, (
            f"S43(e) third install re-added owner-deleted statusLine/env: {sdata_d3}"
        )

        return (
            "all 10 helpers installed (model:, KEYS-AND-DATA, no other-tool models); no kit file sets SUBAGENT_MODEL_FORCE; "
            "owner's reviewer.md & settings.json kept (kit-reviewer.md, merged kit keys only, owner's model/FORCE reported); "
            "owner edits/deletions of kit-added settings preserved across upgrade & --remove; --replace-conflicts backed up owner's reviewer.md"
        )

    # S44: M15-J4 usage readings (statusline.py, limits.py, /usage), 95% rule, independence, looks-inactive, gitignore
    def s44() -> str:
        proj = tmp_root / "S44 usage and 95 rule"
        proj.mkdir()
        fake_home = tmp_root / "S44 fake home"
        fake_home.mkdir()

        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S44(a) install failed: {ins.stdout} {ins.stderr}"

        sl_py = proj / "scripts" / "statusline.py"
        lim_py = proj / "scripts" / "limits.py"
        usage_skill = proj / ".claude" / "skills" / "usage" / "SKILL.md"
        for fpath in (sl_py, lim_py, usage_skill):
            assert fpath.is_file(), f"S44(a) missing installed file: {fpath}"
        gi_lines = [ln.strip() for ln in (proj / ".gitignore").read_text(encoding="utf-8").splitlines()]
        assert ".handoff/limits-*.json" in gi_lines, f"S44(a) .gitignore missing .handoff/limits-*.json: {gi_lines}"
        assert ".handoff/limits-claude.lock" in gi_lines, f"S44(a) .gitignore missing .handoff/limits-claude.lock: {gi_lines}"
        assert ".tools/agy-home/" in gi_lines, f"S44(a) .gitignore missing .tools/agy-home/: {gi_lines}"
        assert ".tools/usage-probe/" in gi_lines, f"S44(a) .gitignore missing .tools/usage-probe/: {gi_lines}"
        rec = json.loads((proj / RECORD_REL).read_text(encoding="utf-8"))
        for rel in ("scripts/statusline.py", "scripts/limits.py", ".claude/skills/usage/SKILL.md"):
            assert rel in rec.get("files", {}), f"S44(a) {rel} not recorded in installed.json"

        # (b) statusline.py run from another working directory (tests Path(__file__) + spaces in project path, E24)
        now_i = int(time.time())
        future_ts = now_i + 3600
        past_ts = now_i - 60
        claude_lim_path = proj / ".handoff" / "limits-claude.json"
        google_lim_path = proj / ".handoff" / "limits-google.json"
        codex_lim_path = proj / ".handoff" / "limits-codex.json"

        def run_sl(stdin_text: str, script: Path = sl_py) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [sys.executable, str(script)],
                input=stdin_text,
                cwd=str(tmp_root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                check=False,
            )

        payload_full = json.dumps({
            "rate_limits": {
                "five_hour": {"used_percentage": 42, "resets_at": future_ts},
                "seven_day": {"used_percentage": 18, "resets_at": future_ts + 86400},
                "seven_day_opus": {"used_percentage": 35, "resets_at": future_ts + 86400},
            }
        })
        p_sl1 = run_sl(payload_full)
        assert p_sl1.returncode == 0, f"S44(b) statusline normal failed: {p_sl1.stdout} {p_sl1.stderr}"
        assert "5h 42%" in p_sl1.stdout and "week 18%" in p_sl1.stdout, (
            f"S44(b) unexpected statusline output: {p_sl1.stdout!r}"
        )
        assert claude_lim_path.is_file(), "S44(b) statusline.py did not create .handoff/limits-claude.json"
        saved_c1 = json.loads(claude_lim_path.read_text(encoding="utf-8"))
        assert saved_c1["five_hour"]["used_percentage"] == 42.0
        assert saved_c1["seven_day"]["used_percentage"] == 18.0
        assert saved_c1["seven_day_opus"]["used_percentage"] == 35.0

        # Missing seven_day window -> shows ?
        payload_miss = json.dumps({"rate_limits": {"five_hour": {"used_percentage": 42, "resets_at": future_ts}}})
        p_sl2 = run_sl(payload_miss)
        assert p_sl2.returncode == 0 and "5h 42%" in p_sl2.stdout and "week ?" in p_sl2.stdout, (
            f"S44(b) statusline missing window unexpected: {p_sl2.stdout!r}"
        )
        before_broken_bytes = claude_lim_path.read_bytes()

        # Broken input -> exits 0, short line with ?, no traceback, doesn't overwrite saved file
        p_sl3 = run_sl("{not valid json")
        assert p_sl3.returncode == 0 and "5h ?" in p_sl3.stdout and "week ?" in p_sl3.stdout, (
            f"S44(b) statusline broken input unexpected: rc={p_sl3.returncode} out={p_sl3.stdout!r} err={p_sl3.stderr!r}"
        )
        assert "traceback" not in (p_sl3.stdout + p_sl3.stderr).lower(), (
            f"S44(b) statusline printed traceback: {p_sl3.stderr!r}"
        )
        assert claude_lim_path.read_bytes() == before_broken_bytes, (
            "S44(b) broken statusline input overwrote saved limits-claude.json"
        )

        # (c) limits.py with sample readings only; USERPROFILE -> empty fake_home so real agy/codex never run
        env_s44 = dict(env_tested)
        env_s44["USERPROFILE"] = str(fake_home)
        env_s44["HOME"] = str(fake_home)

        def run_lim(*args: str) -> subprocess.CompletedProcess[str]:
            return run_sub([sys.executable, str(lim_py), *args], cwd=tmp_root, env=env_s44)

        subs_path = proj / "SUBSCRIPTIONS.md"
        three_plan_table = (
            "| Role | Main | Fallback 1 | Fallback 2 |\n"
            "|---|---|---|---|\n"
            "| test-designer | GPT-6.2 Sol (High), Codex | Sonnet 5.5 (High), `test-designer` helper (Claude Code) | Gemini 4 Hydrogen (High), Antigravity |\n"
            "| builder-core | Gemini 4 Neon (High), Antigravity | Sonnet 5.5 (High), `builder` helper (Claude Code) | GPT-6.2 Sol (High), Codex |\n"
            "| reviewer | GPT-6.2 Sol (High), Codex | Opus 5.5 (High), `reviewer` helper (Claude Code) | Sonnet 5.5 (High), `reviewer-backup` helper (Claude Code) |\n"
        )

        def write_subs(
            claude_st: str = "active",
            google_st: str = "active",
            codex_st: str = "active",
            setup_name: str = "Claude + Google + ChatGPT",
            role_table: str = three_plan_table,
        ) -> None:
            subs_path.write_text(
                "# AI subscriptions\n"
                "Last checked: 13 Dec 2026 (by /start-project)\n"
                f"Active setup: {setup_name}\n\n"
                "| Plan | Status | Tool | Notes |\n"
                "|---|---|---|---|\n"
                f"| Claude Pro | {claude_st} | Claude Code | |\n"
                f"| Google AI Pro | {google_st} | Antigravity | Gemini models only |\n"
                f"| ChatGPT Plus | {codex_st} | Codex | |\n\n"
                "## Roles in this project\n\n"
                + role_table,
                encoding="utf-8",
            )

        def write_claude(h5: float, wk: float, *, resets_5h: int = future_ts, resets_wk: int = future_ts + 86400, opus_wk: float | None = None) -> None:
            obj: dict[str, Any] = {
                "saved_at": int(time.time()),
                "five_hour": {"used_percentage": h5, "resets_at": resets_5h},
                "seven_day": {"used_percentage": wk, "resets_at": resets_wk},
            }
            if opus_wk is not None:
                obj["seven_day_opus"] = {"used_percentage": opus_wk, "resets_at": resets_wk}
            claude_lim_path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")

        def write_google(h5: float, wk: float, *, resets_5h: int = future_ts, resets_wk: int = future_ts + 86400) -> None:
            obj = {
                "saved_at": int(time.time()),
                "group": "Gemini Models",
                "five_hour": {"id": "gemini-5h", "used_percentage": h5, "resets_at": resets_5h},
                "weekly": {"id": "gemini-weekly", "used_percentage": wk, "resets_at": resets_wk},
            }
            google_lim_path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")

        def write_codex(h5: float, wk: float, *, plan_type: str = "plus", resets_5h: int = future_ts, resets_wk: int = future_ts + 86400) -> None:
            obj = {
                "saved_at": int(time.time()),
                "planType": plan_type,
                "primary": {"usedPercent": h5, "resetsAt": resets_5h},
                "secondary": {"usedPercent": wk, "resetsAt": resets_wk},
            }
            codex_lim_path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")

        write_subs()
        write_claude(20, 15)
        write_codex(10, 5)

        uninstalled = tmp_root / "S44 uninstalled"
        scripts = uninstalled / "scripts"
        scripts.mkdir(parents=True)
        loose_limits = scripts / lim_py.name
        loose_statusline = scripts / sl_py.name
        shutil.copy2(lim_py, loose_limits)
        shutil.copy2(sl_py, loose_statusline)
        expected_files = sorted(uninstalled.rglob("*"))
        loose_status = run_sl(payload_full, loose_statusline)
        assert loose_status.returncode == 0 and "5h 42%" in loose_status.stdout, (
            f"S44 uninstalled statusline failed: {loose_status.stdout!r}"
        )

        loose_home = tmp_root / "S44 uninstalled fake home"
        fake_agy = loose_home / ".gemini" / "bin" / "agy.exe"
        fake_agy.parent.mkdir(parents=True)
        fake_agy.touch()
        fake_usage = """
import json
from pathlib import Path
import runpy
import subprocess
import sys
from unittest.mock import patch

main = runpy.run_path(sys.argv[1])["main"]
namespace = main.__globals__
namespace["find_codex_exe"] = lambda: Path("fake-codex.exe")
namespace["_query_codex_app_server"] = lambda *args: ({
    "planType": "plus", "primary": {"usedPercent": 13},
}, None, False)
agy_homes = []

def fake_agy(args, *, env, **kwargs):
    assert args[1:] == ["usage", "--json"], args
    home = Path(env["USERPROFILE"])
    agy_homes.append(home)
    (home / "fake-output.txt").write_text("test only", encoding="utf-8")
    payload = {"groups": [{"name": "Gemini Models", "buckets": [
        {"id": "gemini-5h", "remaining_fraction": 0.75},
    ]}]}
    return subprocess.CompletedProcess(args, 0, json.dumps(payload), "")

with patch.object(subprocess, "run", fake_agy):
    assert main(["show"]) == 0
assert len(agy_homes) == 1 and not agy_homes[0].exists(), agy_homes
"""
        loose_usage = run_sub(
            [sys.executable, "-B", "-c", fake_usage, str(loose_limits)],
            cwd=uninstalled,
            env={**env_s44, "USERPROFILE": str(loose_home), "HOME": str(loose_home)},
        )
        assert loose_usage.returncode == 0 and "25%" in loose_usage.stdout and "13%" in loose_usage.stdout, (
            f"S44 uninstalled usage read failed: {loose_usage.stdout!r} {loose_usage.stderr!r}"
        )
        assert sorted(uninstalled.rglob("*")) == expected_files, (
            f"S44 usage scripts left files in the uninstalled project: "
            f"{sorted(set(uninstalled.rglob('*')) - set(expected_files))}"
        )

        # Exercise every configured role with usage below the cutoff in each of the seven setups.
        write_google(10, 10)
        fallback_doc = (proj / "docs" / "FALLBACKS.md").read_text(encoding="utf-8")
        setup_maps = re.findall(r"^### Setup: ([^\n]+)\n(.*?)(?=^#{2,3} |\Z)", fallback_doc, re.M | re.S)
        assert len(setup_maps) == 7, f"S44 expected seven role maps, found {len(setup_maps)}"
        for setup, role_map in setup_maps:
            plans = setup.removesuffix(" only").split(" + ")
            write_subs(
                "active" if "Claude" in plans else "none",
                "active" if "Google" in plans else "none",
                "active" if "ChatGPT" in plans else "none",
                setup,
                role_table="",
            )
            for role, main_model in re.findall(r"^\| ([a-z][a-z-]*) \| ([^|]+)\|", role_map, re.M):
                if main_model.strip() == "—":
                    continue
                result = run_lim(role)
                assert result.returncode == 0 and f"MODEL: {main_model.strip()}" in result.stdout.splitlines(), (
                    f"S44 {setup} {role} did not print its main model and effort: {result.stdout!r}"
                )
        write_subs()

        # 94% keeps Main
        write_google(94, 10)
        r_94 = run_lim("builder-core")
        assert r_94.returncode == 0 and "MODEL: Gemini 4 Neon" in r_94.stdout, f"S44(c) 94% should keep Main: {r_94.stdout!r}"

        # 95% on 5-hour window -> Fallback 1
        write_google(95, 10)
        r_95h = run_lim("builder-core")
        assert r_95h.returncode == 0 and "MODEL: Sonnet 5.5" in r_95h.stdout, f"S44(c) 95% 5h should pick FB1: {r_95h.stdout!r}"

        # 95% on weekly window -> Fallback 1
        write_google(10, 95)
        r_95w = run_lim("builder-core")
        assert r_95w.returncode == 0 and "MODEL: Sonnet 5.5" in r_95w.stdout, f"S44(c) 95% weekly should pick FB1: {r_95w.stdout!r}"

        # Both Google (100%) and Claude (95%) at limit -> Fallback 2
        write_google(100, 10)
        write_claude(95, 20)
        r_fb2 = run_lim("builder-core")
        assert r_fb2.returncode == 0 and "MODEL: GPT-6.2 Sol" in r_fb2.stdout, f"S44(c) both at 95%+ should pick FB2: {r_fb2.stdout!r}"

        # Passed reset -> counts as 0%, back to Main
        write_claude(20, 15)
        write_google(99, 10, resets_5h=past_ts)
        r_rst = run_lim("builder-core")
        assert r_rst.returncode == 0 and "MODEL: Gemini 4 Neon" in r_rst.stdout and "reset passed" in r_rst.stdout.lower(), (
            f"S44(c) passed reset should return to Main: {r_rst.stdout!r}"
        )

        # Unknown goes ahead (no saved Google file and no agy.exe in fake_home)
        google_lim_path.unlink()
        r_unk = run_lim("builder-core")
        assert r_unk.returncode == 0 and "MODEL: Gemini 4 Neon" in r_unk.stdout and "unknown" in r_unk.stdout.lower(), (
            f"S44(c) unknown should go ahead with Main: {r_unk.stdout!r}"
        )

        # A "none" plan is skipped
        write_subs(google_st="none")
        write_google(10, 10)
        r_none = run_lim("builder-core")
        assert r_none.returncode == 0 and "MODEL: Sonnet 5.5" in r_none.stdout and "none" in r_none.stdout.lower(), (
            f"S44(c) none plan was not skipped: {r_none.stdout!r}"
        )

        # (d) Independence (--built-by): Claude only skips Sonnet when Sonnet built; ChatGPT only allows fresh-session Sol
        claude_only_table = (
            "| Role | Main | Fallback 1 | Fallback 2 |\n"
            "|---|---|---|---|\n"
            "| test-designer | Opus 5.5, `test-designer` helper (Claude Code, fresh session) | Sonnet 5.5, `test-designer` helper (Claude Code, only when Sonnet didn't build this feature) | — |\n"
            "| reviewer | Opus 5.5, `reviewer` helper (Claude Code, fresh session) | Sonnet 5.5, `reviewer-backup` helper (Claude Code, only when Sonnet didn't build this feature) | — |\n"
        )
        write_subs("active", "none", "none", "Claude only", claude_only_table)
        write_claude(20, 15, opus_wk=95)
        r_ind_rev = run_lim("reviewer", "--built-by", "sonnet")
        assert r_ind_rev.returncode == 1 and "MODEL: NONE" in r_ind_rev.stdout, (
            f"S44(d) Claude-only reviewer should refuse Sonnet reviewing Sonnet: rc={r_ind_rev.returncode} out={r_ind_rev.stdout!r}"
        )
        r_ind_td = run_lim("test-designer", "--built-by", "sonnet")
        assert r_ind_td.returncode == 1 and "MODEL: NONE" in r_ind_td.stdout, (
            f"S44(d) Claude-only test-designer should refuse Sonnet for Sonnet: rc={r_ind_td.returncode} out={r_ind_td.stdout!r}"
        )
        r_ind_haiku = run_lim("reviewer", "--built-by", "haiku")
        assert r_ind_haiku.returncode == 0 and "MODEL: Sonnet 5.5" in r_ind_haiku.stdout, (
            f"S44(d) Claude-only reviewer should allow Sonnet when Haiku built: {r_ind_haiku.stdout!r}"
        )

        chatgpt_only_table = (
            "| Role | Main | Fallback 1 | Fallback 2 |\n"
            "|---|---|---|---|\n"
            "| test-designer | GPT-6.2 Sol (High), Codex (fresh session) | — | — |\n"
            "| reviewer | GPT-6.2 Astra (High), Codex (fresh session) | GPT-6.2 Sol (High), Codex (fresh session) | — |\n"
        )
        write_subs("none", "none", "active", "ChatGPT only", chatgpt_only_table)
        write_codex(10, 5, plan_type="plus")
        r_gpt_exc = run_lim("test-designer", "--built-by", "sol")
        assert r_gpt_exc.returncode == 0 and "MODEL: GPT-6.2 Sol" in r_gpt_exc.stdout, (
            f"S44(d) ChatGPT-only fresh-session Sol exception should be allowed: {r_gpt_exc.stdout!r}"
        )

        # (e) Plans that look inactive: show flags them and suggests /subscriptions; roles use backup for this job only
        write_subs()
        subs_before = subs_path.read_text(encoding="utf-8")
        write_claude(20, 15)
        write_google(10, 10)
        write_codex(10, 5, plan_type="free")
        r_show_free = run_lim("show")
        assert r_show_free.returncode == 0 and "looks inactive" in r_show_free.stdout.lower() and "/subscriptions" in r_show_free.stdout, (
            f"S44(e) show did not mark free Codex plan inactive: {r_show_free.stdout!r}"
        )
        r_td_free = run_lim("test-designer")
        assert r_td_free.returncode == 0 and "MODEL: Sonnet 5.5" in r_td_free.stdout, (
            f"S44(e) inactive Codex should route test-designer to Sonnet backup: {r_td_free.stdout!r}"
        )
        assert subs_path.read_text(encoding="utf-8") == subs_before, (
            "S44(e) limits.py modified SUBSCRIPTIONS.md without the owner"
        )

        # Google sign-in error + Claude missing >24h both marked looks inactive
        google_lim_path.write_text(
            json.dumps({"saved_at": int(time.time()), "signed_in": False, "auth_error": "not signed in"}) + "\n",
            encoding="utf-8",
        )
        claude_lim_path.unlink()
        old_time = time.time() - (25 * 3600)
        os.utime(proj / RECORD_REL, (old_time, old_time))
        r_show_all = run_lim("show")
        assert r_show_all.returncode == 0, f"S44(e) show failed: {r_show_all.stdout}"
        out_low = r_show_all.stdout.lower()
        assert "claude pro: looks inactive" in out_low, f"S44(e) Claude >24h missing not inactive: {r_show_all.stdout!r}"
        assert "google ai pro: looks inactive" in out_low, f"S44(e) Google auth error not inactive: {r_show_all.stdout!r}"
        assert "chatgpt plus: looks inactive" in out_low, f"S44(e) Codex free plan not inactive: {r_show_all.stdout!r}"

        # Confirm real agy.exe was never run (no .tools/agy-home created) and --remove removes all 3 kit files
        assert not (proj / ".tools" / "agy-home").exists(), "S44 unexpectedly created .tools/agy-home"
        rem = run_sub([sys.executable, install_py, str(proj), "--remove"], env=env_tested)
        assert rem.returncode == 0, f"S44 --remove failed: {rem.stdout} {rem.stderr}"
        for fpath in (sl_py, lim_py, usage_skill):
            assert not fpath.exists(), f"S44 --remove left {fpath} behind"

        return (
            "statusline.py handled normal/missing/broken input from another cwd (path with spaces); "
            "limits.py verified 94%/95% (5h & week)/100%+95%/passed-reset/unknown/none, --built-by independence "
            "(+ ChatGPT-only exception), looks-inactive for all 3 plans, .gitignore lines, and --remove without calling real agy/codex"
        )

    # S47: M15-J5 Codex route (per-tool watchers & shift signs, empty baton, SEND BACK, test-designer STOP,
    # limits.py codex-ok, gitignore additions, 6 role prompts <=30 lines, .codex/config.toml & owner conflict)
    def s45() -> str:
        proj = tmp_root / "S45 subscriptions and keys"
        proj.mkdir()
        installed = run_sub([sys.executable, install_py, str(proj), "--skip-venv", "--mode", "4"], env=env_tested)
        assert installed.returncode == 0, f"S45 install failed: {installed.stdout} {installed.stderr}"
        assert (proj / ".claude" / "skills" / "subscriptions" / "SKILL.md").is_file(), "S45 missing subscriptions skill"

        personal_skill = kit_dir / "personal-commands" / "work-mode" / "SKILL.md"
        panel_skill = proj / ".agents" / "skills" / "work-mode" / "SKILL.md"
        personal_text = personal_skill.read_text(encoding="utf-8")
        panel_text = panel_skill.read_text(encoding="utf-8")
        for skill, skill_text in ((personal_skill, personal_text), (panel_skill, panel_text)):
            assert re.search(r"^description: .*4 Codex only", skill_text, re.MULTILINE), (
                f"S45 {skill.parent.parent.name}/work-mode description is missing mode 4"
            )
        argument_hint = re.search(r'^argument-hint: "\[([^\]]+)\]"$', personal_text, re.MULTILINE)
        assert argument_hint and {"4", "codex"} <= set(argument_hint[1].split("|")), (
            "S45 personal work-mode argument-hint is missing mode 4 or its alias"
        )
        assert "**Mode 4:** tell the owner" in personal_text, "S45 personal work-mode is missing the mode 4 handoff"
        assert "Codex in mode 4:** pick up straight away" in panel_text, "S45 panel work-mode is missing Codex pickup"
        assert "Antigravity in mode 4 or Codex in mode 3:" in panel_text and "I don't work in this project" in panel_text, (
            "S45 panel work-mode is missing the stop instruction for the other tool"
        )

        workmode = [sys.executable, str(proj / "scripts" / "workmode.py")]
        watch = [sys.executable, str(proj / "scripts" / "watch.py")]
        checkup = [sys.executable, str(proj / "scripts" / "selftest.py")]
        shown = run_sub([*workmode, "show"])
        assert shown.returncode == 0 and "WORK MODE: 4 (Codex only)" in shown.stdout, f"S45 mode 4 show: {shown.stdout}"
        codex_roles = run_sub([*workmode, "roles"])
        assert codex_roles.returncode == 0 and "ROLE MAP: ChatGPT only" in codex_roles.stdout, codex_roles.stdout
        assert "reviewer: GPT-6.2 Astra" in codex_roles.stdout, codex_roles.stdout

        switched = run_sub([*workmode, "set", "1", "--by", "Codex"])
        assert switched.returncode == 0 and "WORK MODE SET: 1" in switched.stdout, switched.stdout
        subscriptions = proj / "SUBSCRIPTIONS.md"
        starter = subscriptions.read_text(encoding="utf-8")
        roles = run_sub([*workmode, "roles"])
        assert roles.returncode == 0 and "ROLE MAP: Claude + Google + ChatGPT" in roles.stdout, roles.stdout
        subscriptions.write_text(starter.replace("| Google AI Pro | active |", "| Google AI Pro | none |"), encoding="utf-8")
        roles = run_sub([*workmode, "roles"])
        assert roles.returncode == 0 and "ROLE MAP: Claude + ChatGPT" in roles.stdout, roles.stdout
        assert "builder-core: Sonnet 5.5" in roles.stdout and "Gemini" not in roles.stdout, roles.stdout

        handoff = proj / ".handoff"
        handoff.mkdir(exist_ok=True)
        for suffix in ("", "-codex"):
            (handoff / f"shift-on{suffix}").write_text("working sample\n", encoding="utf-8")
        switched = run_sub([*workmode, "set", "codex", "--by", "Claude Code"])
        assert switched.returncode == 0 and "WORK MODE SET: 4 (Codex only)" in switched.stdout, switched.stdout
        for suffix, tool in (("", "antigravity"), ("-codex", "codex")):
            assert (handoff / f"stop-shift{suffix}").is_file(), f"S45 no stop signal for {tool}"
            ended = run_sub([*watch, "job", "--tool", tool, "--new-shift"])
            assert ended.returncode == 3 and "SHIFT ENDED: the work mode is now 4 (Codex only)" in ended.stdout, ended.stdout

        ignore = proj / ".gitignore"
        with ignore.open("a", encoding="utf-8") as out:
            out.write("\n/data/\n")
        (proj / "data").mkdir()
        (proj / "data" / "sample.csv").write_text("sample\n", encoding="utf-8")
        (proj / ".env").write_text("MODE=sample\n", encoding="utf-8")
        inventory = proj / KEYS_AND_DATA_REL
        filled = run_sub([*checkup, "--keys-and-data"])
        assert filled.returncode == 0, filled.stdout
        inventory_text = inventory.read_text(encoding="utf-8")
        assert "- `.env`" in inventory_text and "- `data/`" in inventory_text, inventory_text
        assert "MODE=sample" not in inventory_text + filled.stdout, "S45 sample value copied from .env"

        keys_warning = "WARN: New keys and data locations to review: 1."
        quick = run_sub([*checkup, "--quick"], env=env_tested)
        assert quick.returncode == 0 and keys_warning not in quick.stdout, quick.stdout
        assert "PASS: Work mode 4 (Codex only)." in quick.stdout, quick.stdout
        (proj / ".env.local").write_text("MODE=another-example\n", encoding="utf-8")
        subscriptions.write_text(
            starter.replace("| Google AI Pro | active |", "| Google AI Pro | paused until 2000-01-01 |"),
            encoding="utf-8",
        )
        quick = run_sub([*checkup, "--quick"], env=env_tested)
        assert quick.returncode == 0 and keys_warning in quick.stdout, quick.stdout
        assert "Google AI Pro's pause date passed. Is this plan active again?" in quick.stdout, quick.stdout
        assert "MODE=another-example" not in quick.stdout, "S45 quick check printed sample value"
        assert inventory.read_text(encoding="utf-8") == inventory_text, "S45 quick check wrote to the inventory"
        return "Mode 4 set/shown and both watchers end; work-mode skills; plan-matched role maps; keys and data checks"

    def s46() -> str:
        reviewer_rel = ".claude/agents/reviewer.md"
        board_rel = "docs/milestones/README.md"
        settings_rel = ".claude/settings.json"
        test_rel = "tests/test_existing.py"
        starter_dir = kit_dir / "starters"

        def ongoing_project(name: str) -> Path:
            project = tmp_root / name
            create_ongoing_project(project, include_roles=False)
            fixtures = {
                reviewer_rel: b"---\r\nname: reviewer\r\n---\r\n# My own review steps",
                board_rel: b"# My existing board",
                settings_rel: b'{\r\n\t"model": "sonnet",\r\n\t"ownerSetting": true\r\n}\r\n',
                test_rel: (
                    b"from pathlib import Path\n"
                    b"project = Path(__file__).resolve().parents[1]\n"
                    b"assert (project / 'scripts' / 'other.py').read_text().strip() == \"print('owner script')\"\n"
                    b"print('Baseline test passed.')\n"
                ),
                # Even if an existing file has the exact starter text, it belongs to the owner.
                ".handoff/progress.md": (starter_dir / ".handoff" / "progress.md").read_bytes(),
            }
            for rel, data in fixtures.items():
                file = project / rel
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(data)
            return project

        def run_install(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
            return run_sub([sys.executable, install_py, str(project), *args], env=env_tested)

        def without_safety_copies(project: Path) -> dict[str, str]:
            return {
                rel: digest for rel, digest in snapshot_hashes(project).items()
                if not rel.startswith(".antigravity-kit/backup-")
            }

        project = ongoing_project("S46 existing project")
        before = snapshot_hashes(project)
        installed = run_install(project, "--skip-venv")
        assert installed.returncode == 0, installed.stdout
        for rel in (reviewer_rel, test_rel, ".handoff/progress.md"):
            assert sha256_file(project / rel) == before[rel], f"S46 install altered {rel}"
        for rel in ("CLAUDE.md", "AGENTS.md"):
            assert b"# My " in (project / rel).read_bytes(), f"S46 removed the owner's instructions in {rel}"
        assert json.loads((project / settings_rel).read_text())["ownerSetting"] is True
        assert (project / ".claude/agents/kit-reviewer.md").is_file(), "S46 missing the kit's renamed reviewer"
        baseline = run_sub([sys.executable, test_rel], cwd=project)
        assert baseline.returncode == 0 and "Baseline test passed." in baseline.stdout, baseline.stderr
        removed = run_install(project, "--remove")
        assert removed.returncode == 0, removed.stdout
        assert without_safety_copies(project) == before, "S46 regular uninstall altered the original project"

        replaced = ongoing_project("S46 replace owner conflicts")
        extra_owner_path = replaced / "docs" / "ROLES.md"
        extra_owner_path.write_bytes(b"# The owner's roles\r\n\r\nOriginal words")
        identical_path = replaced / "scripts" / "workmode.py"
        identical_path.write_bytes((kit_dir / "template/scripts/workmode.py").read_bytes())
        before_replace = snapshot_hashes(replaced)
        install_replace = run_install(replaced, "--skip-venv", "--replace-conflicts")
        assert install_replace.returncode == 0, install_replace.stdout
        for rel in (reviewer_rel, "docs/ROLES.md"):
            assert sha256_file(replaced / rel) != before_replace[rel], f"S46 did not replace {rel}"
        subscriptions = replaced / "SUBSCRIPTIONS.md"
        subscriptions.write_bytes(subscriptions.read_bytes() + b"\nOwner confirmed their plans.\n")
        record_path = replaced / RECORD_REL
        installed_record = json.loads(record_path.read_text(encoding="utf-8"))
        starter_hashes = installed_record["starter_hashes"]
        assert "features.json" in starter_hashes and ".handoff/progress.md" not in starter_hashes
        originals = installed_record["original_backups"]
        assert set(originals) >= {reviewer_rel, "docs/ROLES.md", "scripts/workmode.py"}

        # A retry or upgrade must keep the first original and the starter's creation hash.
        (replaced / reviewer_rel).write_bytes(b"Edited kit replacement during use.\n")
        reinstalled = run_install(replaced, "--skip-venv", "--replace-conflicts")
        assert reinstalled.returncode == 0, reinstalled.stdout
        updated_record = json.loads(record_path.read_text(encoding="utf-8"))
        assert updated_record["original_backups"] == originals and updated_record["starter_hashes"] == starter_hashes

        # A missing original must stop removal before any other file changes.
        original = replaced / originals[reviewer_rel]["path"]
        moved = original.with_name("test-hidden-reviewer.md")
        original.rename(moved)
        missing_snapshot = snapshot_hashes(replaced)
        failed_remove = run_install(replaced, "--remove")
        assert failed_remove.returncode == 1 and "missing from its safety copy" in failed_remove.stdout
        assert snapshot_hashes(replaced) == missing_snapshot, "S46 failed removal changed files"
        moved.rename(original)

        before_preview = snapshot_hashes(replaced)
        preview = run_install(replaced, "--remove", "--dry-run")
        assert preview.returncode == 0 and "Will restore original files" in preview.stdout
        assert "Will remove unchanged kit-created starters" in preview.stdout and "Will keep edited starters" in preview.stdout
        assert snapshot_hashes(replaced) == before_preview, "S46 preview changed files"

        edited_hash = sha256_file(subscriptions)
        remove_replace = run_install(replaced, "--remove")
        assert remove_replace.returncode == 0, remove_replace.stdout
        assert "Kept edited starters:\n  - SUBSCRIPTIONS.md" in remove_replace.stdout, remove_replace.stdout
        assert without_safety_copies(replaced) == {**before_replace, "SUBSCRIPTIONS.md": edited_hash}, (
            "S46 --remove did not restore original files and keep the edited starter byte-for-byte"
        )
        return "kept existing files and test command; renamed helper; restored all original bytes and kept edited starter"

    def s47() -> str:
        template_dir = kit_dir / "template"
        excluded_dirs = (".handoff", ".tools", ".venv", "node_modules")
        for name in excluded_dirs:
            stray_dir = template_dir / name
            assert not stray_dir.exists(), f"S47 stray path in kit template: {stray_dir}"

        kit_copy = tmp_root / "S47 kit copy"
        copied_template = kit_copy / "template"
        shutil.copytree(template_dir, copied_template)
        copied_installer = kit_copy / "install.py"
        shutil.copy2(install_py, copied_installer)
        for name in excluded_dirs:
            stray = copied_template / name / "stray.txt"
            stray.parent.mkdir()
            stray.write_text("test only\n", encoding="utf-8")
        collected = run_sub([
            sys.executable, "-B", "-c",
            "import runpy, sys; "
            "print(*runpy.run_path(sys.argv[1])['collect_kit_files'](), sep='\\n')",
            str(copied_installer),
        ])
        assert collected.returncode == 0, f"S47 template collector failed: {collected.stderr}"
        collected_lines = collected.stdout.splitlines()
        assert "scripts/watch.py" in collected_lines, "S47 copied template did not collect scripts/watch.py"
        for name in excluded_dirs:
            rel = f"{name}/stray.txt"
            assert collected_lines.count(f"WARN: skipped stray file in the kit template: {rel}") == 1, (
                f"S47 expected one warning for {rel}: {collected.stdout!r}"
            )
            assert rel not in collected_lines, f"S47 collector kept stray file: {rel}"

        proj = tmp_root / "S47 codex route"
        proj.mkdir()
        fake_home = tmp_root / "S47 fake home"
        fake_home.mkdir()

        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S47 install failed: {ins.stdout} {ins.stderr}"

        watch_py = str(proj / "scripts" / "watch.py")
        wm_py = str(proj / "scripts" / "workmode.py")
        lim_py = str(proj / "scripts" / "limits.py")
        handoff_dir = proj / ".handoff"
        ready_dir = handoff_dir / "ready"
        shift_agy = handoff_dir / "shift-on"
        shift_codex = handoff_dir / "shift-on-codex"

        # (a) .gitignore has .handoff/shift-on-codex and .handoff/limits-*.json.tmp; .codex/config.toml settings OK
        gi_lines = [ln.strip() for ln in (proj / ".gitignore").read_text(encoding="utf-8").splitlines()]
        assert ".handoff/shift-on-codex" in gi_lines, f"S47(a) .gitignore missing .handoff/shift-on-codex: {gi_lines}"
        assert ".handoff/limits-*.json.tmp" in gi_lines, (
            f"S47(a) .gitignore missing .handoff/limits-*.json.tmp: {gi_lines}"
        )

        codex_cfg = proj / ".codex" / "config.toml"
        assert codex_cfg.is_file(), "S47(a) .codex/config.toml not installed"
        cfg_txt = codex_cfg.read_text(encoding="utf-8")
        assert 'approval_policy = "never"' in cfg_txt, f"S47(a) missing approval_policy: {cfg_txt!r}"
        assert 'sandbox_mode = "workspace-write"' in cfg_txt, f"S47(a) missing sandbox_mode: {cfg_txt!r}"
        assert "[sandbox_workspace_write]" in cfg_txt and "network_access = true" in cfg_txt, (
            f"S47(a) missing network_access = true: {cfg_txt!r}"
        )
        assert 'model_reasoning_effort = "high"' in cfg_txt.split("[sandbox_workspace_write]")[0], (
            "S47(a) expected High effort in Codex project settings"
        )
        assert "danger-full-access" not in cfg_txt.lower(), f"S47(a) forbidden danger-full-access found: {cfg_txt!r}"

        # (b) 6 role prompts exist, each <= 30 lines, in docs/HANDOFFS.md order, with Files read: & edit rules
        prompt_names = ("test-designer.md", "reviewer.md", "builder.md", "signoff.md", "planner.md", "security-check.md")
        for pname in prompt_names:
            ppath = proj / "docs" / "prompts" / pname
            assert ppath.is_file(), f"S47(b) missing prompt {pname}"
            ptxt = ppath.read_text(encoding="utf-8")
            plines = ptxt.splitlines()
            assert len(plines) <= 30, f"S47(b) {pname} is {len(plines)} lines (limit 30)"
            plow = ptxt.lower()
            idx1 = plow.find("hard rules")
            idx2 = plow.find("done when")
            idx3 = plow.find("read in full")
            idx4 = plow.find("## 4. write")
            assert 0 <= idx1 < idx2 < idx3 < idx4, f"S47(b) {pname} sections out of HANDOFFS.md order"
            assert "files read:" in plow, f"S47(b) {pname} missing 'Files read:'"
            if pname in ("reviewer.md", "signoff.md", "security-check.md"):
                assert "never edit" in plow, f"S47(b) {pname} missing 'never edit' rule"
            if pname == "test-designer.md":
                assert "test files only" in plow, f"S47(b) {pname} missing 'test files only' rule"

        # (c) Owner's own .codex/config.toml is kept (refused as conflict, bytes untouched)
        proj_own_cfg = tmp_root / "S47 owner codex config"
        (proj_own_cfg / ".codex").mkdir(parents=True)
        own_cfg_path = proj_own_cfg / ".codex" / "config.toml"
        own_cfg_bytes = b'# Owner custom Codex config\napproval_policy = "on-request"\n'
        own_cfg_path.write_bytes(own_cfg_bytes)
        ins_own = run_sub([sys.executable, install_py, str(proj_own_cfg), "--skip-venv"], env=env_tested)
        assert ins_own.returncode == 1 and ".codex/config.toml" in ins_own.stdout, (
            f"S47(c) expected conflict refusal on owner .codex/config.toml: rc={ins_own.returncode} out={ins_own.stdout!r}"
        )
        assert own_cfg_path.read_bytes() == own_cfg_bytes, "S47(c) owner's .codex/config.toml was modified"

        # (d) Per-tool watchers, empty baton -> Antigravity, two shift signs, status shows both, stop --tool & workmode progress
        procs: list[subprocess.Popen[str]] = []

        def spawn_watch(*wargs: str) -> subprocess.Popen[str]:
            proc = spawn_scenario(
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
            # Start both watchers simultaneously
            p_agy = spawn_watch("job", "--tool", "antigravity", "--new-shift", "--minutes", "0.5", "--poll", "0.1")
            p_cdx = spawn_watch("job", "--tool", "codex", "--new-shift", "--minutes", "0.5", "--poll", "0.1")
            assert wait_until(lambda: shift_agy.is_file() and shift_codex.is_file()), (
                "S47(d) both shift-on and shift-on-codex should exist"
            )

            p_st = run_sub([sys.executable, watch_py, "status"], timeout=10)
            st_lines = p_st.stdout.strip().splitlines()
            assert p_st.returncode == 0 and len(st_lines) == 2, f"S47(d) unexpected status output: {p_st.stdout!r}"
            assert "Antigravity: SHIFT ON: waiting for a job" in st_lines, f"S47(d) missing Antigravity line: {st_lines}"
            assert "Codex: SHIFT ON: waiting for a job" in st_lines, f"S47(d) missing Codex line: {st_lines}"

            # Drop a Codex baton: only Codex takes it; Antigravity keeps waiting
            (ready_dir / "C1.ready").write_text("tool: codex\nrole: reviewer\n", encoding="utf-8")
            out_cdx, err_cdx = p_cdx.communicate(timeout=5)
            assert p_cdx.returncode == 0 and "JOB READY: C1" in out_cdx and "ROLE: reviewer" in out_cdx, (
                f"S47(d) Codex failed to take C1: rc={p_cdx.returncode} out={out_cdx!r} err={err_cdx!r}"
            )
            assert p_agy.poll() is None, "S47(d) Antigravity unexpectedly took Codex baton C1"

            # Drop an empty baton: Antigravity takes it
            (ready_dir / "A1.ready").write_text("", encoding="utf-8")
            out_agy, err_agy = p_agy.communicate(timeout=5)
            assert p_agy.returncode == 0 and "JOB READY: A1" in out_agy, (
                f"S47(d) Antigravity failed to take empty baton A1: rc={p_agy.returncode} out={out_agy!r} err={err_agy!r}"
            )

            # Codex watcher ignores an empty baton and takes only its own baton; stop --tool codex stops only Codex
            previous = {path: path.stat().st_mtime_ns for path in (shift_agy, shift_codex)}
            p_agy2 = spawn_watch("job", "--new-shift", "--minutes", "0.5", "--poll", "0.1")
            p_cdx2 = spawn_watch("job", "--tool", "codex", "--new-shift", "--minutes", "0.5", "--poll", "0.1")

            def second_pair_waiting() -> bool:
                try:
                    return all(path.stat().st_mtime_ns > stamp and path.read_text(encoding="utf-8").startswith("waiting ")
                               for path, stamp in previous.items())
                except OSError:
                    return False

            assert wait_until(second_pair_waiting), "S47(d) neither stale shift file can stand in for a new watcher"
            p_stop_cdx = run_sub([sys.executable, watch_py, "stop", "--tool", "codex"], timeout=10)
            assert p_stop_cdx.returncode == 0 and "STOP SENT" in p_stop_cdx.stdout, (
                f"S47(d) stop --tool codex failed: {p_stop_cdx.stdout!r}"
            )
            out_cdx2, _ = p_cdx2.communicate(timeout=5)
            assert p_cdx2.returncode == 3 and "SHIFT ENDED" in out_cdx2, (
                f"S47(d) Codex watcher did not stop on stop --tool codex: {out_cdx2!r}"
            )
            time.sleep(0.2)
            assert p_agy2.poll() is None, "S47(d) Antigravity stopped when only Codex was stopped"

            # workmode.py progress names Codex when a Codex baton waits with Codex's shift off
            (ready_dir / "C2.ready").write_text("tool: codex\nrole: test-designer\n", encoding="utf-8")
            p_prog = run_sub([sys.executable, wm_py, "progress"], timeout=10)
            assert p_prog.returncode == 0 and "Codex's shift is off" in p_prog.stdout, (
                f"S47(d) progress did not name Codex's off shift: {p_prog.stdout!r}"
            )
            (ready_dir / "C2.ready").unlink()

            # Stop remaining Antigravity shift cleanly
            p_stop_all = run_sub([sys.executable, watch_py, "stop"], timeout=10)
            assert p_stop_all.returncode == 0 and "STOP SENT" in p_stop_all.stdout
            out_agy2, _ = p_agy2.communicate(timeout=5)
            assert p_agy2.returncode == 3
        finally:
            for proc in procs:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=5)

        # (e) watch.py report hand-off checks: missing Read-in-full -> SEND BACK; test-designer changing app.py -> STOP
        (proj / "app.py").write_text("print('v1')\n", encoding="utf-8")
        (ready_dir / "H1.taken").write_text(
            "tool: codex\n"
            "role: test-designer\n\n"
            "1. **Hard rules:** test files only.\n"
            "2. **Done when:** tests written.\n"
            "3. **Read in full:**\n"
            "   - `.handoff/H1-spec.md`\n"
            "   - `docs/ROLES.md`\n"
            "4. **Write:** `.handoff/H1-tests.md`\n",
            encoding="utf-8",
        )
        p_rep = spawn_scenario(
            [sys.executable, watch_py, "report", "H1", "--role", "test-designer", "--minutes", "0.5", "--poll", "0.1"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            snap_h1 = handoff_dir / "snapshots" / "H1-test-designer.json"
            assert wait_until(lambda: snap_h1.is_file(), seconds=5.0), "S47(e) snapshot H1-test-designer.json not created"
            # Test designer illegally changes app.py and omits docs/ROLES.md from Files read:
            (proj / "app.py").write_text("print('v2 changed by test designer')\n", encoding="utf-8")
            (proj / "tests").mkdir(exist_ok=True)
            (proj / "tests" / "test_h1.py").write_text("# ok test file\n", encoding="utf-8")
            (handoff_dir / "H1-tests.md").write_text(
                "Files read:\n- .handoff/H1-spec.md\n\n# Tests H1\n",
                encoding="utf-8",
            )
            out_h1, err_h1 = p_rep.communicate(timeout=10)
            assert p_rep.returncode == 0 and "REPORT READY: H1" in out_h1, (
                f"S47(e) report watcher failed: rc={p_rep.returncode} out={out_h1!r} err={err_h1!r}"
            )
            assert "SEND BACK: docs/ROLES.md" in out_h1, f"S47(e) missing SEND BACK line: {out_h1!r}"
            assert "STOP: the test designer changed app.py" in out_h1, f"S47(e) missing STOP line: {out_h1!r}"
            assert "test_h1.py" not in [ln for ln in out_h1.splitlines() if ln.startswith("STOP:")][0], (
                f"S47(e) valid test file was flagged in STOP line: {out_h1!r}"
            )
            assert (proj / "app.py").read_text(encoding="utf-8") == "print('v2 changed by test designer')\n", (
                "S47(e) watch.py unexpectedly undid app.py automatically"
            )
        finally:
            if p_rep.poll() is None:
                p_rep.terminate()
                try:
                    p_rep.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p_rep.kill()
                    p_rep.wait(timeout=5)

        # (f) limits.py codex-ok with sample readings (empty fake_home -> real codex.exe never called)
        env_s47 = dict(env_tested)
        env_s47["USERPROFILE"] = str(fake_home)
        env_s47["HOME"] = str(fake_home)
        codex_lim_path = handoff_dir / "limits-codex.json"
        now_i = int(time.time())

        def write_codex_sample(login_st: str, plan_type: str, credits: dict[str, Any]) -> None:
            codex_lim_path.write_text(
                json.dumps(
                    {
                        "saved_at": now_i,
                        "login_status": login_st,
                        "planType": plan_type,
                        "primary": {"usedPercent": 10, "resetsAt": now_i + 3600},
                        "secondary": {"usedPercent": 5, "resetsAt": now_i + 86400},
                        "credits": credits,
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )

        credits_off = {"hasCredits": False, "unlimited": False, "balance": "0"}
        # Free plan -> refused
        write_codex_sample("Logged in using ChatGPT", "free", credits_off)
        r_free = run_sub([sys.executable, lim_py, "codex-ok"], env=env_s47)
        assert r_free.returncode == 1 and "CODEX REFUSED" in r_free.stdout, (
            f"S47(f) free plan should be refused: rc={r_free.returncode} out={r_free.stdout!r}"
        )

        # API key login -> refused
        write_codex_sample("Logged in using API key", "plus", credits_off)
        r_api = run_sub([sys.executable, lim_py, "codex-ok"], env=env_s47)
        assert r_api.returncode == 1 and "CODEX REFUSED" in r_api.stdout, (
            f"S47(f) API key should be refused: rc={r_api.returncode} out={r_api.stdout!r}"
        )

        # Extra credits on (hasCredits true, and balance > 0) -> refused
        write_codex_sample("Logged in using ChatGPT", "plus", {"hasCredits": True, "unlimited": False, "balance": "0"})
        r_cred1 = run_sub([sys.executable, lim_py, "codex-ok"], env=env_s47)
        assert r_cred1.returncode == 1 and "CODEX REFUSED" in r_cred1.stdout, (
            f"S47(f) hasCredits=true should be refused: rc={r_cred1.returncode} out={r_cred1.stdout!r}"
        )
        write_codex_sample("Logged in using ChatGPT", "plus", {"hasCredits": False, "unlimited": False, "balance": "5.00"})
        r_cred2 = run_sub([sys.executable, lim_py, "codex-ok"], env=env_s47)
        assert r_cred2.returncode == 1 and "CODEX REFUSED" in r_cred2.stdout, (
            f"S47(f) balance > 0 should be refused: rc={r_cred2.returncode} out={r_cred2.stdout!r}"
        )

        # Valid ChatGPT Plus with credits off -> OK
        write_codex_sample("Logged in using ChatGPT", "plus", credits_off)
        r_ok = run_sub([sys.executable, lim_py, "codex-ok"], env=env_s47)
        assert r_ok.returncode == 0 and "CODEX OK" in r_ok.stdout, (
            f"S47(f) valid Codex reading should pass: rc={r_ok.returncode} out={r_ok.stdout!r}"
        )

        # (g) Per-role report watcher (--role), pre-existing file guard, per-role snapshots, and legacy no---role mode
        role_procs: list[subprocess.Popen[str]] = []

        def spawn_rep(*rargs: str) -> subprocess.Popen[str]:
            proc = spawn_scenario(
                [sys.executable, watch_py, "report", *rargs],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            role_procs.append(proc)
            return proc

        try:
            # (g1) Reviewer's case: X-report.md already exists + tool:codex/role:reviewer baton X.ready.
            # workmode.py progress must suggest `--role reviewer`, and watch.py report X --role reviewer must NOT
            # fire on X-report.md and must NOT mark X.ready taken until X-review.md is written.
            (handoff_dir / "X-report.md").write_text("Files read:\n- spec.md\n\nBuilder report.\n", encoding="utf-8")
            x_ready = ready_dir / "X.ready"
            x_ready.write_text("tool: codex\nrole: reviewer\n", encoding="utf-8")

            p_prog_rev = run_sub([sys.executable, wm_py, "progress"], timeout=10)
            assert p_prog_rev.returncode == 0 and 'watch.py report X --role reviewer' in p_prog_rev.stdout, (
                f"S47(g1) progress did not include --role reviewer: {p_prog_rev.stdout!r}"
            )

            snap_x_rev = handoff_dir / "snapshots" / "X-reviewer.json"
            p_x_rev = spawn_rep("X", "--role", "reviewer", "--minutes", "0.2", "--poll", "0.1")
            assert wait_until(lambda: snap_x_rev.is_file(), seconds=5.0), "S47(g1) X-reviewer.json snapshot missing"
            time.sleep(0.35)
            assert p_x_rev.poll() is None, (
                f"S47(g1) reviewer watcher exited early on existing X-report.md ({p_x_rev.returncode})"
            )
            assert x_ready.is_file() and not (ready_dir / "X.taken").exists(), (
                "S47(g1) reviewer watcher marked X.ready taken before X-review.md existed"
            )

            (handoff_dir / "X-review.md").write_text("Files read:\n- X-report.md\n\nApproved.\n", encoding="utf-8")
            out_x1, err_x1 = p_x_rev.communicate(timeout=10)
            assert p_x_rev.returncode == 0 and "REPORT READY: X" in out_x1, (
                f"S47(g1) reviewer watcher did not report ready after X-review.md: rc={p_x_rev.returncode} out={out_x1!r} err={err_x1!r}"
            )
            assert (ready_dir / "X.taken").is_file() and not x_ready.exists(), (
                "S47(g1) X.ready was not marked taken after X-review.md arrived"
            )
            assert not snap_x_rev.exists(), "S47(g1) X-reviewer.json was not deleted after REPORT READY"

            # (g2) Existing X-review.md from earlier counts only after it changes (size or mtime)
            p_x_rev2 = spawn_rep("X", "--role", "reviewer", "--minutes", "0.2", "--poll", "0.1")
            assert wait_until(lambda: snap_x_rev.is_file(), seconds=5.0), "S47(g2) X-reviewer.json snapshot missing"
            time.sleep(0.35)
            assert p_x_rev2.poll() is None, (
                f"S47(g2) watcher fired on unchanged pre-existing X-review.md ({p_x_rev2.returncode})"
            )
            (handoff_dir / "X-review.md").write_text(
                "Files read:\n- X-report.md\n\nUpdated review pass 2.\n",
                encoding="utf-8",
            )
            out_x2, err_x2 = p_x_rev2.communicate(timeout=10)
            assert p_x_rev2.returncode == 0 and "REPORT READY: X" in out_x2, (
                f"S47(g2) watcher did not fire after X-review.md changed: rc={p_x_rev2.returncode} out={out_x2!r} err={err_x2!r}"
            )

            # (g2b) Restarted watcher reusing an existing snapshot accepts a newer report without another change,
            # while a report older than the reused snapshot still waits for a change.
            snap_r1 = handoff_dir / "snapshots" / "R1-builder-core.json"
            r1_first = run_sub(
                [sys.executable, watch_py, "report", "R1", "--role", "builder-core", "--minutes", "0.01", "--poll", "0.05"],
                timeout=15,
            )
            assert r1_first.returncode == 1 and "NO REPORT" in r1_first.stdout and snap_r1.is_file(), (
                f"S47(g2b) first R1 watcher should time out and keep snapshot: rc={r1_first.returncode} out={r1_first.stdout!r}"
            )
            r1_report = handoff_dir / "R1-report.md"
            r1_report.write_text("Files read:\n- spec.md\n\nArrived during restart.\n", encoding="utf-8")
            assert r1_report.stat().st_mtime_ns > snap_r1.stat().st_mtime_ns, "S47(g2b) R1 report was not newer than snapshot"
            r1_restart = run_sub(
                [sys.executable, watch_py, "report", "R1", "--role", "builder-core", "--minutes", "0.2", "--poll", "0.05"],
                timeout=15,
            )
            assert r1_restart.returncode == 0 and "REPORT READY: R1" in r1_restart.stdout and not snap_r1.exists(), (
                f"S47(g2b) restarted watcher did not accept newer report: rc={r1_restart.returncode} out={r1_restart.stdout!r} err={r1_restart.stderr!r}"
            )

            snap_r2 = handoff_dir / "snapshots" / "R2-builder-core.json"
            watch_r2 = handoff_dir / "report-watch-R2"
            r2_report = handoff_dir / "R2-report.md"
            r2_report.write_text("Files read:\n- spec.md\n\nOlder report.\n", encoding="utf-8")
            old_stamp = time.time() - 10
            os.utime(r2_report, (old_stamp, old_stamp))
            r2_first = run_sub(
                [sys.executable, watch_py, "report", "R2", "--role", "builder-core", "--minutes", "0.01", "--poll", "0.05"],
                timeout=15,
            )
            assert r2_first.returncode == 1 and "NO REPORT" in r2_first.stdout and snap_r2.is_file(), (
                f"S47(g2b) first R2 watcher should time out and keep snapshot: rc={r2_first.returncode} out={r2_first.stdout!r}"
            )
            p_r2 = spawn_rep("R2", "--role", "builder-core", "--minutes", "0.2", "--poll", "0.1")
            assert wait_until(lambda: watch_r2.is_file(), seconds=10.0), "S47(g2b) restarted R2 watcher did not start"
            time.sleep(0.35)
            assert p_r2.poll() is None, (
                f"S47(g2b) restarted watcher fired on report older than reused snapshot ({p_r2.returncode})"
            )
            r2_report.write_text("Files read:\n- spec.md\n\nUpdated R2 report.\n", encoding="utf-8")
            out_r2, err_r2 = p_r2.communicate(timeout=10)
            assert p_r2.returncode == 0 and "REPORT READY: R2" in out_r2 and not snap_r2.exists(), (
                f"S47(g2b) restarted watcher did not fire after older R2 report changed: rc={p_r2.returncode} out={out_r2!r} err={err_r2!r}"
            )

            # (g3) Two roles of one job get two separate snapshots (M9-J1-builder.json and M9-J1-reviewer.json)
            snap_m9_b = handoff_dir / "snapshots" / "M9-J1-builder.json"
            snap_m9_r = handoff_dir / "snapshots" / "M9-J1-reviewer.json"
            p_m9_b = spawn_rep("M9-J1", "--role", "builder", "--minutes", "0.2", "--poll", "0.1")
            p_m9_r = spawn_rep("M9-J1", "--role", "reviewer", "--minutes", "0.2", "--poll", "0.1")
            assert wait_until(lambda: snap_m9_b.is_file() and snap_m9_r.is_file(), seconds=5.0), (
                f"S47(g3) expected both per-role snapshots: builder={snap_m9_b.is_file()}, reviewer={snap_m9_r.is_file()}"
            )
            for p_tmp in (p_m9_b, p_m9_r):
                p_tmp.terminate()
                p_tmp.wait(timeout=5)

            # (g4) Legacy `watch.py report L1` without --role uses snapshots/L1.json and waits for L1-report.md
            snap_l1 = handoff_dir / "snapshots" / "L1.json"
            p_l1 = spawn_rep("L1", "--minutes", "0.2", "--poll", "0.1")
            assert wait_until(lambda: snap_l1.is_file(), seconds=5.0), "S47(g4) legacy L1.json snapshot missing"
            (handoff_dir / "L1-report.md").write_text("Files read:\n- spec.md\n\nLegacy report.\n", encoding="utf-8")
            out_l1, err_l1 = p_l1.communicate(timeout=10)
            assert p_l1.returncode == 0 and "REPORT READY: L1" in out_l1 and not snap_l1.exists(), (
                f"S47(g4) legacy watch.py report without --role failed: rc={p_l1.returncode} out={out_l1!r} err={err_l1!r}"
            )

            headings = (
                "## 3. Read in full", "### 3. Read in full", "## 3) Read in full",
                "## Read in full", "3. **Read in full:**", "**Read in full:**",
                "- **Read in full:**", "Read in full:",
            )
            endings = ("# Next", "**Next:**", "4) Next")
            cases = []
            for index, heading in enumerate(headings):
                ending = endings[index % len(endings)]
                baton = f"{heading}\n- docs/opened.md\n- docs/missing.md\n{ending}\n- docs/ignore.md\n"
                cases.append((baton, ["SEND BACK: docs/missing.md"]))
            cases.extend([
                ("##### 3) READ IN FULL:\n- docs/missing.md\n", ["SEND BACK: docs/missing.md"]),
                ("## Read in full\n- no file listed\n", [
                    'CHECK SKIPPED: the baton\'s "Read in full" list could not be read',
                ]),
                ("## Done when\n- no required reading\n", []),
            ])
            for index, (baton, expected) in enumerate(cases):
                job = f"Heading-{index}"
                report_watch = spawn_rep(job, "--minutes", "0.2", "--poll", "0.1")
                snapshot = handoff_dir / "snapshots" / f"{job}.json"
                assert wait_until(lambda: snapshot.is_file(), seconds=5.0), f"S47 snapshot missing for {job}"
                (ready_dir / f"{job}.taken").write_text(baton, encoding="utf-8")
                (handoff_dir / f"{job}-report.md").write_text("Files read:\n- docs/opened.md\n", encoding="utf-8")
                out, err = report_watch.communicate(timeout=10)
                assert report_watch.returncode == 0 and f"REPORT READY: {job}" in out, (
                    f"S47 report watcher failed for {baton!r}: {out!r} {err!r}"
                )
                checks = [line for line in out.splitlines() if line.startswith(("SEND BACK:", "CHECK SKIPPED:"))]
                assert checks == expected, f"S47 unexpected checks for {baton!r}: {checks}"

            # (h) M16-J2: RUNS SINCE BATON and CLAIM CHECK (logged run listed, older run omitted, claim without run warned, no claim silent)
            runs_log = handoff_dir / "runs.log"
            t_base = time.time()

            def iso_at(stamp: float) -> str:
                return datetime.fromtimestamp(stamp).astimezone().isoformat(timespec="milliseconds")

            # (h1) One older run (before baton) + one logged run (after baton) + broken log line + matching claim -> listed, no warning
            baton_c10 = ready_dir / "C10.taken"
            baton_c10.write_text("tool: antigravity\nrole: builder-core\n", encoding="utf-8")
            t_c10 = t_base - 30.0
            os.utime(baton_c10, (t_c10, t_c10))
            runs_log.write_text(
                "\n".join([
                    json.dumps({"label": "scenarios", "start": iso_at(t_c10 - 120), "end": iso_at(t_c10 - 60), "exit_code": 0, "passed": 10, "failed": 0}),
                    "{broken log line",
                    json.dumps({"label": "scenarios", "start": iso_at(t_c10 + 5), "end": iso_at(t_c10 + 65), "exit_code": 0, "passed": 66, "failed": 0}),
                ]) + "\n",
                encoding="utf-8",
            )
            p_c10 = spawn_rep("C10", "--role", "builder-core", "--minutes", "0.2", "--poll", "0.1")
            assert wait_until(lambda: (handoff_dir / "snapshots" / "C10-builder-core.json").is_file(), seconds=5.0)
            (handoff_dir / "C10-report.md").write_text(
                "Files read:\n- spec.md\n\nScenarios: 66 passed, 0 failed (PASS)\n",
                encoding="utf-8",
            )
            out_c10, err_c10 = p_c10.communicate(timeout=10)
            assert p_c10.returncode == 0 and "REPORT READY: C10" in out_c10, (p_c10.returncode, out_c10, err_c10)
            assert "RUNS SINCE BATON:" in out_c10 and "RUNS SINCE BATON: none" not in out_c10, out_c10
            assert "scenarios:" in out_c10 and "66 passed, 0 failed" in out_c10 and "exit 0" in out_c10, out_c10
            assert "10 passed" not in out_c10, f"S47(h1) older run was listed: {out_c10!r}"
            assert "CLAIM CHECK:" not in out_c10, f"S47(h1) unexpected CLAIM CHECK: {out_c10!r}"

            # (h2) Report claims scenarios and unit tests, but no tracked run started after baton -> RUNS SINCE BATON: none + both CLAIM CHECK warnings, exit still 0
            baton_c11 = ready_dir / "C11.taken"
            baton_c11.write_text("tool: antigravity\nrole: builder-core\n", encoding="utf-8")
            t_c11 = t_base + 5.0
            os.utime(baton_c11, (t_c11, t_c11))
            p_c11 = spawn_rep("C11", "--role", "builder-core", "--minutes", "0.2", "--poll", "0.1")
            assert wait_until(lambda: (handoff_dir / "snapshots" / "C11-builder-core.json").is_file(), seconds=5.0)
            (handoff_dir / "C11-report.md").write_text(
                "Files read:\n- spec.md\n\nScenarios: PASS\nUnit tests: 32 tests OK\n",
                encoding="utf-8",
            )
            out_c11, err_c11 = p_c11.communicate(timeout=10)
            assert p_c11.returncode == 0 and "REPORT READY: C11" in out_c11, (p_c11.returncode, out_c11, err_c11)
            assert "RUNS SINCE BATON: none" in out_c11, out_c11
            assert "CLAIM CHECK: the report names scenarios but no tracked run was seen" in out_c11, out_c11
            assert "CLAIM CHECK: the report names unit tests but no tracked run was seen" in out_c11, out_c11

            # (h3) Report makes no test-result claim -> RUNS SINCE BATON: none and no CLAIM CHECK warning
            baton_c12 = ready_dir / "C12.taken"
            baton_c12.write_text("tool: antigravity\nrole: builder-core\n", encoding="utf-8")
            os.utime(baton_c12, (t_c11, t_c11))
            p_c12 = spawn_rep("C12", "--role", "builder-core", "--minutes", "0.2", "--poll", "0.1")
            assert wait_until(lambda: (handoff_dir / "snapshots" / "C12-builder-core.json").is_file(), seconds=5.0)
            (handoff_dir / "C12-report.md").write_text(
                "Files read:\n- spec.md\n\nUpdated scenarios wording and unit tests helper notes.\n",
                encoding="utf-8",
            )
            out_c12, err_c12 = p_c12.communicate(timeout=10)
            assert p_c12.returncode == 0 and "REPORT READY: C12" in out_c12, (p_c12.returncode, out_c12, err_c12)
            assert "RUNS SINCE BATON: none" in out_c12, out_c12
            assert "CLAIM CHECK:" not in out_c12, f"S47(h3) unexpected CLAIM CHECK: {out_c12!r}"
            runs_log.unlink(missing_ok=True)
        finally:
            for proc in role_procs:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait(timeout=5)

        return (
            "per-tool watchers & empty baton routing, two shift signs + status/stop/progress, "
            "SEND BACK & test-designer STOP checks, --role report watcher (own file, pre-existing guard, per-role snapshots, legacy mode), "
            "codex-ok refusals (free/API key/credits) & pass, 6 role prompts (<=30 lines), .gitignore additions, and .codex/config.toml verified"
        )

    def s48() -> str:
        sample = tmp_root / "S48 model checker"
        proj = sample / "fake project"
        proj.mkdir(parents=True)
        installed = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert installed.returncode == 0, f"S48 install failed: {installed.stdout} {installed.stderr}"
        (proj / "SUBSCRIPTIONS.md").write_text(
            "| Claude Pro | active |\n| Google AI Pro | active |\n| ChatGPT Plus | active |\n\n"
            "## Roles in this project\n"
            "| builder-core | GPT-6.2 Sol (High), Codex | Gemini 4 Neon (High), Antigravity |\n",
            encoding="utf-8",
        )
        fake_home = sample / "sample home"
        codex_home = sample / "sample codex"
        sessions = codex_home / "sessions"
        brain = fake_home / ".gemini" / "antigravity" / "brain"
        env = {
            **env_tested,
            "CODEX_HOME": str(codex_home),
            "HOME": str(fake_home),
            "USERPROFILE": str(fake_home),
        }
        command = [sys.executable, str(proj / "scripts" / "modelcheck.py")]
        private_text = "private sample chat content"
        sample_job = "M1-J1"

        def state() -> dict[Path, int]:
            return {path.relative_to(sample): path.stat().st_mtime_ns for path in sample.rglob("*") if path.is_file()}

        def check_output(tool: str, target: list[str], code: int, status: str, *details: str) -> None:
            before = state()
            result = run_sub([*command, "--tool", tool, *target], env=env, cwd=sample)
            lines = result.stdout.splitlines()
            assert state() == before, "S48 model check changed a file"
            assert str(sample).casefold() not in (result.stdout + result.stderr).casefold(), "S48 leaked a path"
            assert private_text not in result.stdout + result.stderr, "S48 leaked chat text"
            assert result.returncode == code and not result.stderr and len(lines) == 1, (
                f"S48 expected {status} exit {code}, got {result.returncode}: {result.stdout!r} {result.stderr!r}"
            )
            assert lines[0].startswith(status + ":") and all(detail in lines[0] for detail in details), lines[0]

        def record(path: Path, age: int, *lines: dict[str, Any] | str) -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("\n".join(line if isinstance(line, str) else json.dumps(line) for line in lines), encoding="utf-8")
            os.utime(path, (age, age))

        def turn(effort: str, *, cwd: str = str(proj), model: str = "gpt-6.2-sol") -> dict[str, Any]:
            return {"type": "turn_context", "payload": {"cwd": cwd, "model": model, "effort": effort}}

        by_role = ["--role", "builder-core"]
        by_job = ["--job", sample_job]
        check_output("codex", by_role, 2, "MODEL UNKNOWN", "could not be found")
        older = sessions / "older" / "one.jsonl"
        latest = sessions / "newer" / "two.jsonl"
        unrelated = sessions / "newer" / "other.jsonl"
        record(older, 100, turn("high", cwd=str(proj).upper()), {"type": "message", "text": private_text})
        check_output("codex", by_role, 0, "MODEL OK", "GPT-6.2 Sol", "High")
        record(unrelated, 300, turn("xhigh", cwd=str(sample / "other project")))
        record(latest, 200, turn("high"), turn("medium"), "{damaged")
        check_output("codex", by_role, 1, "MODEL WRONG", "GPT-6.2 Sol", "Medium", "High")

        baton = proj / ".handoff" / "ready" / f"{sample_job}.taken"
        baton.parent.mkdir(parents=True, exist_ok=True)
        baton.write_text("tool: codex\nrole: builder-core\nmodel: GPT-6.2 Sol (Medium), Codex\n", encoding="utf-8")
        baton.with_suffix(".ready").write_text("tool: antigravity\nrole: builder-core\n", encoding="utf-8")
        check_output("codex", by_job, 0, "MODEL OK", "Medium")
        baton.write_text("tool: codex\nrole: builder-core\n", encoding="utf-8")
        check_output("codex", by_job, 1, "MODEL WRONG", "Medium", "High")

        agy_latest = brain / "one" / ".system_generated" / "logs" / "transcript.jsonl"
        agy_other = brain / "two" / ".system_generated" / "logs" / "transcript.jsonl"
        baton.write_text("tool: antigravity\nrole: builder-core\nmodel: Gemini 4 Neon (High)\n", encoding="utf-8")
        check_output("codex", by_job, 1, "MODEL WRONG TOOL", "Gemini 4 Neon", "Antigravity")
        record(agy_other, 400, {"cwd": str(proj) + "-other", "model": "gemini-4-carbon-xhigh"})
        metadata = {"cwd": str(proj), "text": private_text}
        record(agy_latest, 100, metadata, {"payload": {"model": "gemini-4-neon-high"}})
        check_output("antigravity", by_job, 0, "MODEL OK", "Gemini 4 Neon", "High")
        record(agy_latest, 200, metadata, {"model": "gemini-4-neon-high"}, {"model": "gemini-4-hydrogen-medium"})
        check_output("antigravity", by_job, 1, "MODEL WRONG", "Gemini 4 Hydrogen", "Medium", "Gemini 4 Neon", "High")

        record(latest, 400, turn("high"), turn("high", model=private_text))
        check_output("codex", by_role, 2, "MODEL UNKNOWN", "no recognized model and effort")
        record(older, 100, "")
        record(latest, 400, '{"type":"turn_context", broken')
        check_output("codex", by_role, 2, "MODEL UNKNOWN", "no chat record matches")
        fallback_session = fake_home / ".codex" / "sessions" / "fallback.jsonl"
        record(fallback_session, 100, turn("high"))
        env["CODEX_HOME"] = ""
        check_output("codex", by_role, 0, "MODEL OK", "High")

        switched_mode = run_sub([sys.executable, str(proj / "scripts" / "workmode.py"), "set", "4", "--by", "Codex"])
        assert switched_mode.returncode == 0, switched_mode.stdout
        check_output("codex", ["--role", "planner"], 0, "MODEL OK", "High")

        back_to_mode1 = run_sub([sys.executable, str(proj / "scripts" / "workmode.py"), "set", "1", "--by", "Codex"])
        assert back_to_mode1.returncode == 0, back_to_mode1.stdout
        assert ".handoff/*-modelcheck.txt" in (proj / ".gitignore").read_text(encoding="utf-8")
        baton.write_text("tool: antigravity\nrole: builder-core\nmodel: Gemini 4 Neon (High)\n", encoding="utf-8")
        record(agy_latest, 300, metadata, {"model": "gemini-4-neon-high"})
        watcher_mc_driver = r"""
import json
import os
from pathlib import Path
import sys
sys.path.insert(0, sys.argv[1])
import modelcheck
import watch

sample_dir = sys.argv[2]
private_text = sys.argv[3]
agy_path = Path(sys.argv[4])
job = sys.argv[5]
mc_file = watch.HANDOFF / f"{job}-modelcheck.txt"
watch._show_popup = lambda *args: (_ for _ in ()).throw(AssertionError("unexpected popup"))

# Waiting shift sign: watcher must not write modelcheck file yet.
watch.write_shift_signal("waiting", "antigravity")
assert watch.wait_for_report(job, 0.004, 0.01, role="builder-core") == 1
assert not mc_file.exists(), "wrote modelcheck while shift was waiting"

# Working <job> in mode 1: watcher runs modelcheck once and writes MODEL OK line only.
watch.write_shift_signal(f"working {job}", "antigravity")
calls = [0]
real_check = modelcheck.check_model
def counted_check(args):
    calls[0] += 1
    return real_check(args)
modelcheck.check_model = counted_check
try:
    assert watch.wait_for_report(job, 0.02, 0.01, role="builder-core") == 1
finally:
    modelcheck.check_model = real_check
assert calls[0] == 1, f"expected check_model once on MODEL OK, got {calls[0]}"
ok_text = mc_file.read_text(encoding="utf-8")
ok_lines = ok_text.splitlines()
assert len(ok_lines) == 1 and ok_lines[0].startswith("MODEL OK:"), ok_lines
assert "Gemini 4 Neon" in ok_lines[0] and "High" in ok_lines[0], ok_lines
assert sample_dir.casefold() not in ok_text.casefold() and private_text not in ok_text

# MODEL WRONG written, then updated to MODEL OK once chat transcript switches.
meta = {"cwd": str(watch.ROOT), "text": private_text}
agy_path.write_text(
    json.dumps(meta) + "\n" + json.dumps({"model": "gemini-4-hydrogen-medium"}) + "\n",
    encoding="utf-8",
)
mc_file.unlink(missing_ok=True)
switched_calls = [0]
def switching_check(args):
    switched_calls[0] += 1
    result = real_check(args)
    if switched_calls[0] == 1:
        agy_path.write_text(
            json.dumps(meta) + "\n" + json.dumps({"model": "gemini-4-neon-high"}) + "\n",
            encoding="utf-8",
        )
    return result
modelcheck.check_model = switching_check
try:
    assert watch.wait_for_report(job, 0.02, 0.01, role="builder-core") == 1
finally:
    modelcheck.check_model = real_check
assert switched_calls[0] == 2, switched_calls[0]
switched_lines = mc_file.read_text(encoding="utf-8").splitlines()
assert len(switched_lines) == 1 and switched_lines[0].startswith("MODEL OK:"), switched_lines

# Standalone MODEL WRONG stays as a single clean line.
agy_path.write_text(
    json.dumps(meta) + "\n" + json.dumps({"model": "gemini-4-hydrogen-medium"}) + "\n",
    encoding="utf-8",
)
mc_file.unlink(missing_ok=True)
assert watch.wait_for_report(job, 0.004, 0.01, role="builder-core") == 1
wrong_lines = mc_file.read_text(encoding="utf-8").splitlines()
assert len(wrong_lines) == 1 and wrong_lines[0].startswith("MODEL WRONG:"), wrong_lines
assert "Gemini 4 Hydrogen" in wrong_lines[0] and "Gemini 4 Neon" in wrong_lines[0], wrong_lines

# Mode 3 (not mode 1): watcher must not write modelcheck file.
mode_file = watch.MODE_FILE
mode_file.write_text(json.dumps({"mode": 3}) + "\n", encoding="utf-8")
mc_file.unlink(missing_ok=True)
assert watch.wait_for_report(job, 0.004, 0.01, role="builder-core") == 1
assert not mc_file.exists(), "wrote modelcheck outside mode 1"

# Mode 1 with Codex baton: watcher must not write Antigravity modelcheck file.
mode_file.write_text(json.dumps({"mode": 1}) + "\n", encoding="utf-8")
(watch.READY / f"{job}.taken").write_text("tool: codex\nrole: builder-core\nmodel: GPT-6.2 Sol (High)\n", encoding="utf-8")
mc_file.unlink(missing_ok=True)
assert watch.wait_for_report(job, 0.004, 0.01, role="builder-core") == 1
assert not mc_file.exists(), "wrote modelcheck for a Codex job"
"""
        mc_run = run_sub(
            [sys.executable, "-B", "-c", watcher_mc_driver, str(proj / "scripts"), str(sample), private_text, str(agy_latest), sample_job],
            env=env, cwd=proj, timeout=30,
        )
        assert mc_run.returncode == 0 and not mc_run.stderr, (mc_run.stdout, mc_run.stderr)

        for skill in ("coder-start-shift", "coder-take-job", "work-mode"):
            text = (proj / ".agents" / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
            argument = "--role <role>" if skill == "work-mode" else "--job <job>"
            assert "modelcheck.py --tool <tool> " + argument in text, f"S48 {skill} is missing the check"
        take_job = (proj / ".agents" / "skills" / "coder-take-job" / "SKILL.md").read_text(encoding="utf-8")
        assert "Please switch the model picker to **<model> · <level>**, then type **switched**." in take_job
        assert (
            "I can't read which model this chat uses (<reason>). Please check the model picker shows "
            "**<model> · <level>**, switch it if not, then type **checked**."
        ) in take_job
        for skill in ("coder-start-shift", "coder-take-job"):
            skill_text = (proj / ".agents" / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
            for phrase in ("-modelcheck.txt", "60 seconds", "could not be read", "MODEL OK", "MODEL WRONG"):
                assert phrase in skill_text, f"S48 {skill} missing mode-1 watcher modelcheck step: {phrase}"
        assert "modes 3 and 4" in take_job.lower(), "S48 coder-take-job missing modes 3 and 4 note"
        for path in ("docs/CODER-RULES.md", "AGENTS.md", "docs/ROUTING.md"):
            instructions = (proj / path).read_text(encoding="utf-8")
            assert all(word in instructions for word in ("picker check", "switched", "checked")), (
                f"S48 missing picker check exception or follow-up in {path}"
            )
        for path in ("docs/HANDOFFS.md", "docs/ROUTING.md"):
            assert "model: <choice from limits.py <role>" in (proj / path).read_text(encoding="utf-8")
        return "both panels' model and effort checked from fake records; baton and role choices, privacy and skills verified"

    def s49() -> str:
        proj = tmp_root / "S49 role pauses and changes"
        proj.mkdir()
        installed = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert installed.returncode == 0, installed.stdout
        fake_home = tmp_root / "S49 empty home"
        fake_home.mkdir()
        env = {**env_tested, "USERPROFILE": str(fake_home), "HOME": str(fake_home)}
        subs = proj / "SUBSCRIPTIONS.md"
        progress = proj / ".handoff" / "progress.md"
        (progress.parent / "limits-claude.json").write_text(
            '{"five_hour": {"used_percentage": 10}}', encoding="utf-8"
        )
        before, _, tail = subs.read_text(encoding="utf-8").partition("## Paused roles")
        _, _, roles_block = tail.partition("## Roles in this project")
        legacy = before + "## Roles in this project" + roles_block
        subs.write_text(legacy, encoding="utf-8")
        scripts = proj / "scripts"
        limits = [sys.executable, str(scripts / "limits.py")]

        def call(*args: str, expected: int = 0) -> str:
            result = run_sub([*limits, *args], env=env, cwd=proj)
            assert result.returncode == expected, f"S49 {args} returned {result.returncode}: {result.stdout} {result.stderr}"
            return result.stdout

        def pause(role: str, tool: str = "Antigravity", until: str = "back", expected: int = 0) -> str:
            return call("pause", "--role", role, "--tool", tool, "--until", until, "--why", "Practice pause", expected=expected)

        def model_for(role: str) -> str:
            return call(role).splitlines()[0]

        roles = (
            "setup", "planner", "explorer", "test-designer", "builder-core", "builder-ui",
            "builder-light", "reviewer", "signoff", "security-check", "recorder",
        )
        baseline = {role: model_for(role) for role in roles}
        assert baseline["builder-core"].startswith("MODEL: Gemini 4 Neon (High)")
        assert baseline["builder-light"].startswith("MODEL: Gemini 4 Hydrogen (Medium)")
        assert baseline["security-check"].startswith("MODEL: Gemini 4 Carbon (High)")

        before_invalid = (subs.read_bytes(), progress.read_bytes())
        for role, tool, end in (
            ("not-a-role", "Antigravity", "back"),
            ("builder-core", "not-a-tool", "back"),
            ("builder-core", "Antigravity", "13 Dec 2026 25:28"),
        ):
            pause(role, tool, end, expected=2)
            assert (subs.read_bytes(), progress.read_bytes()) == before_invalid, "S49 invalid pause changed a file"

        pause("builder-core")
        after_core = {role: model_for(role) for role in roles}
        assert after_core["builder-core"].startswith("MODEL: Sonnet 5.5"), after_core
        assert all(after_core[role] == baseline[role] for role in roles if role != "builder-core"), after_core
        assert "Antigravity paused for builder-core until the tool is back" in call("builder-core")
        assert "Paused roles: Antigravity paused for builder-core until the tool is back" in call("show")
        assert subs.read_text(encoding="utf-8").startswith(before)
        assert subs.read_text(encoding="utf-8").endswith("## Roles in this project" + roles_block)

        pause("all")
        all_paused = {role: model_for(role) for role in roles}
        assert all(
            not all_paused[role].startswith("MODEL: Gemini") if baseline[role].startswith("MODEL: Gemini")
            else all_paused[role] == baseline[role]
            for role in roles
        ), all_paused
        assert "Antigravity paused for all roles" in call("show")
        call("resume", "--role", "all", "--tool", "Antigravity")
        assert model_for("security-check") == baseline["security-check"], "S49 resume removed another pause or failed"
        assert model_for("builder-core") == after_core["builder-core"], "S49 resume removed the core-only pause"
        before_noop = (subs.read_bytes(), progress.read_bytes())
        assert "No pause found for Antigravity / all; nothing changed." in call("resume", "--role", "all", "--tool", "Antigravity")
        assert (subs.read_bytes(), progress.read_bytes()) == before_noop, "S49 a no-op resume wrote to a file"

        def as_of(instant: datetime, command: str) -> str:
            snippet = (
                "from datetime import datetime\n"
                "import sys\n"
                "sys.path.insert(0, sys.argv[1])\n"
                "import limits\n"
                "local = datetime.fromisoformat(sys.argv[2])\n"
                "target = sys.argv[3]\n"
                "if target == 'show':\n"
                "    raise SystemExit(limits.cmd_show(local.timestamp(), local.date()))\n"
                "raise SystemExit(limits.cmd_role(target, None, local.timestamp(), local.date()))\n"
            )
            result = run_sub(
                [sys.executable, "-B", "-c", snippet, str(scripts), instant.isoformat(), command], env=env, cwd=proj
            )
            assert result.returncode == 0, f"S49 test clock failed: {result.stdout} {result.stderr}"
            return result.stdout

        deadline = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0) + timedelta(days=2)
        one_minute = timedelta(minutes=1)
        assert "MODEL: Sonnet 5.5" in as_of(deadline + one_minute, "builder-core"), "S49 back expired"
        when = deadline.strftime("%d %b %Y %H:%M")
        pause("builder-core", until=when)
        assert subs.read_text(encoding="utf-8").count("| builder-core | Antigravity |") == 1
        assert "MODEL: Sonnet 5.5" in as_of(deadline - one_minute, "builder-core"), "S49 pause ended early"
        assert "MODEL: Gemini 4 Neon" in as_of(deadline, "builder-core"), "S49 did not end at the requested time"
        assert "MODEL: Gemini 4 Neon" in as_of(deadline + one_minute, "builder-core"), "S49 pause stayed active"
        assert "Role pause ended" in as_of(deadline + one_minute, "show")
        assert "Role pause ended" not in as_of(deadline + one_minute, "show"), "S49 repeated the expiry notice"

        plan_pause = legacy.replace("| Google AI Pro | active |", f"| Google AI Pro | paused until {when} |")
        subs.write_text(plan_pause, encoding="utf-8")
        assert f"paused until {when} (skipped)" in as_of(deadline - one_minute, "show")
        assert f"paused until {when} (date passed" in as_of(deadline + one_minute, "show")
        date_only = deadline.strftime("%Y-%m-%d")
        subs.write_text(plan_pause.replace(when, date_only), encoding="utf-8")
        assert f"paused until {date_only} (skipped)" in as_of(deadline + one_minute, "show")

        files = proj / "sample files"
        files.mkdir()
        changed_file = files / "changed.txt"
        deleted_file = files / "deleted.txt"
        changed_file.write_text("Before\n", encoding="utf-8")
        deleted_file.write_text("Before\n", encoding="utf-8")
        snapshot = proj / ".handoff" / "snapshots" / "M1-J1-builder-core.json"
        created = run_sub(
            [sys.executable, "-B", "-c",
             "from pathlib import Path; from watch import write_snapshot; import sys; "
             "raise SystemExit(not write_snapshot(Path(sys.argv[1]), 'M1-J1'))", str(snapshot)],
            cwd=scripts,
        )
        assert created.returncode == 0, created.stderr
        saved_snapshot = snapshot.read_bytes()
        changed_file.write_text("After\n", encoding="utf-8")
        deleted_file.unlink()
        (files / "added.txt").write_text("New\n", encoding="utf-8")
        report = run_sub(
            [sys.executable, str(scripts / "watch.py"), "changed", "M1-J1", "--role", "builder-core"], cwd=proj
        )
        assert report.returncode == 0, report.stdout
        for line in ("added: sample files/added.txt", "changed: sample files/changed.txt", "deleted: sample files/deleted.txt"):
            assert line in report.stdout, report.stdout
        assert snapshot.read_bytes() == saved_snapshot, "S49 changed consumed or edited the snapshot"
        return "role and tool pauses across 11 roles, timed expiry, plan pauses, validation and read-only snapshot diff"

    def s50() -> str:
        # The project path appears twice in the fake Claude record path on Windows.
        sample = tmp_root / "S50"
        proj = sample / "p"
        proj.mkdir(parents=True)
        installed = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert installed.returncode == 0, installed.stdout
        handoff = proj / ".handoff"
        scripts = proj / "scripts"
        home = sample / "fake-owner-name"
        thread = home / "claude" / "projects" / "".join(
            char if char.isalnum() else "-" for char in str(proj)
        ) / "sample.jsonl"
        log = home / "codex" / "logs_2.sqlite"
        record_id = "01234567-abcd"
        transcript = home / ".gemini" / "antigravity" / "brain" / record_id / ".system_generated" / "logs" / "transcript.jsonl"
        env = {
            **env_tested,
            "HOME": str(home), "USERPROFILE": str(home), "CLAUDE_CONFIG_DIR": str(home / "claude"),
            "CODEX_HOME": str(home / "codex"),
        }
        private = "private sample conversation"
        origin = datetime.now().replace(second=0, microsecond=0).timestamp() + 3600
        now = origin
        git_exe = shutil.which("git")
        git_env = _git_env_for_project(proj)
        if git_exe:
            initialized = run_sub([git_exe, "init"], cwd=proj, env=git_env)
            assert initialized.returncode == 0, initialized.stderr
            with (proj / ".gitignore").open("a", encoding="utf-8") as stream:
                stream.write("\n/ignored-sample/\n")

        def fixture(path: Path, text: str, stamp: float) -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            os.utime(path, (stamp, stamp))

        def baton(job: str, tool: str, *, report: bool = False) -> None:
            fixture(handoff / "ready" / f"{job}.taken", f"tool: {tool}\nrole: builder-core\n", now - 21 * 60)
            if report:
                fixture(handoff / f"{job}-report.md", "Files read:\n\nPractice report.\n", now - 11 * 60)

        # Use the real ancestry check with a made-up process list on Windows.
        fake_processes = r"""
function Get-CimInstance {
    param($ClassName, $Property, $ErrorAction)
    $launcher = switch ($env:KIT_SAMPLE_LAUNCHER) {
        'codex' { 'Codex-command-runner-example.exe' }
        'antigravity' { 'agy.exe' }
        default { 'WindowsTerminal.exe' }
    }
    [pscustomobject]@{
        ProcessId = 4; ParentProcessId = 3; Name = 'python.exe'
        ExecutablePath = $env:KIT_PROJECT_VENV + 'Scripts\python.exe'
        CommandLine = 'python.exe -m unittest discover'
    }
    [pscustomobject]@{ ProcessId = 3; ParentProcessId = 2; Name = 'powershell.exe' }
    if ($env:KIT_SAMPLE_LAUNCHER -ne 'missing') {
        [pscustomobject]@{ ProcessId = 2; ParentProcessId = 1; Name = $launcher }
    }
    [pscustomobject]@{ ProcessId = 1; ParentProcessId = 0; Name = 'Code.exe' }
}
"""

        # The harness fails if the health reader opens a transcript or work log, even a fake one.
        harness = (
            "import sys\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import watch, health, time\n"
            "now = float(sys.argv[2])\n"
            "time.time = lambda: now\n"
            "original_open = Path.open\n"
            "def watched_open(path, *args, **kwargs):\n"
            "    if path.suffix in ('.jsonl', '.sqlite'):\n"
            "        raise AssertionError('health check opened a tool record')\n"
            "    return original_open(path, *args, **kwargs)\n"
            "Path.open = watched_open\n"
            "def popup(tool, event, next_step):\n"
            "    if sys.argv[4] == 'M2-J8':\n"
            "        assert (watch.HANDOFF / 'alerts-sent').read_bytes().endswith(b'cut-off sample')\n"
            "    if sys.argv[5] == 'refuse':\n"
            "        raise OSError('simulated Windows refusal')\n"
            "    print('POPUP RECORDED')\n"
            "watch._show_popup = popup\n"
            "if sys.argv[6] == 'idle' or sys.platform != 'win32':\n"
            "    health._project_program_running = lambda tool: sys.argv[6] == tool\n"
            "else:\n"
            "    import os\n"
            "    os.environ['KIT_SAMPLE_LAUNCHER'] = sys.argv[6]\n"
            f"    health._PROJECT_PROCESS_SCRIPT = {fake_processes!r} + health._PROJECT_PROCESS_SCRIPT\n"
            "if sys.argv[7] == 'refuse':\n"
            "    watch._change_health_pause = lambda *args: False\n"
            "if sys.argv[3] == 'claude':\n"
            "    alerted = watch.check_claude_health(sys.argv[4], now, set())\n"
            "elif sys.argv[3] == 'shift':\n"
            "    raise SystemExit(watch.wait_for_job(0.01, 0.01, new_shift=True, tool=sys.argv[4]))\n"
            "elif sys.argv[3] == 'report':\n"
            "    raise SystemExit(watch.wait_for_report(sys.argv[4], 0.01, 0.01, role='builder-core'))\n"
            "else:\n"
            "    alerted = watch.check_tool_health(sys.argv[4], 'builder-core', now, set())\n"
            "raise SystemExit(4 if alerted else 0)\n"
        )

        def health_check(kind: str, target: str, expected: int = 0, *, refuse: bool = False,
                         launcher: str = "idle", refuse_pause: bool = False) -> str:
            result = run_sub(
                [sys.executable, "-B", "-c", harness, str(scripts), str(now), kind, target,
                 "refuse" if refuse else "record", launcher,
                 "refuse" if refuse_pause else "record"],
                env=env, cwd=proj,
            )
            assert result.returncode == expected and not result.stderr, (
                f"S50 {kind} {target}: exit {result.returncode}: {result.stdout!r} {result.stderr!r}"
            )
            assert str(sample) not in result.stdout and home.name not in result.stdout and private not in result.stdout
            return result.stdout

        fixture(proj / "activity.txt", "Project timestamp only\n", origin - 3600)
        for path in proj.rglob("*"):
            if path.is_file():
                os.utime(path, (origin - 3600, origin - 3600))
        if git_exe:
            fixture(proj / "ignored-sample" / "recent.txt", "Do not count me.\n", origin)

        assert "CLAUDE SILENT" not in health_check("claude", "codex"), "S50 alarmed with no report waiting"
        baton("M1-J1", "codex", report=True)
        fixture(thread, private, now - 11 * 60)
        first = health_check("shift", "codex", expected=4)
        assert "CLAUDE SILENT: no sign of life for 10 minutes" in first and "POPUP RECORDED" in first
        assert "CLAUDE SILENT" not in health_check("claude", "codex"), "S50 repeated the alarm"
        if git_exe:
            ignored = run_sub([git_exe, "check-ignore", ".handoff/alerts-sent"], cwd=proj, env=git_env)
            assert ignored.returncode == 0, "S50 the alert list is not ignored by Git"

        now += 3600
        baton("M1-J2", "codex", report=True)
        fixture(thread, private, now - 11 * 60)
        mark = handoff / "M1-J2-review.started"
        marked = run_sub([sys.executable, str(scripts / "watch.py"), "reviewing", "M1-J2"], env=env)
        assert marked.returncode == 0 and mark.is_file(), marked.stdout
        os.utime(mark, (now - 60, now - 60))
        assert "CLAUDE SILENT" not in health_check("claude", "codex")
        os.utime(mark, (now - 46 * 60, now - 46 * 60))
        assert "CLAUDE SILENT" in health_check("claude", "codex", expected=4)
        fixture(handoff / "M1-J2-review.md", "Approved.\n", now + 1)
        assert "CLAUDE SILENT" not in health_check("claude", "codex") and not mark.exists()

        now += 3600
        baton("M1-J3", "codex", report=True)
        fixture(thread, private, now - 11 * 60)
        reset = now + 45 * 60
        fixture(handoff / "limits-claude.json", json.dumps({
            "saved_at": now, "five_hour": {"used_percentage": 100, "resets_at": reset},
        }), now)
        claude_stopped = health_check("claude", "codex", expected=4, refuse=True)
        assert f"CLAUDE SILENT: Claude Pro usage at 100%, back at {datetime.fromtimestamp(reset):%d %b %H:%M}" in claude_stopped
        assert "POPUP SKIPPED:" in claude_stopped
        alarms = (handoff / "alerts-sent").read_text(encoding="utf-8").splitlines()
        assert alarms[-2].startswith("claude-silent codex M1-J3 ")
        assert float(alarms[-2].split("\t")[-1]) == now
        assert alarms[-1] == "POPUP SKIPPED: Windows could not show the notification"

        now += 3600
        baton("M1-J4", "codex", report=True)
        thread.rename(thread.with_suffix(".hidden"))
        fixture(proj / "activity.txt", "Recent\n", now - 30)
        aliased = health_check("claude", "codex")
        assert "project file times were checked" in aliased and "CLAUDE SILENT" not in aliased
        os.utime(proj / "activity.txt", (now - 21 * 60, now - 21 * 60))
        assert "project file times were checked" in health_check("claude", "codex", expected=4)

        subs = proj / "SUBSCRIPTIONS.md"
        for tool, plan, saved in (
            ("codex", "codex", {"planType": "plus", "primary": {"usedPercent": 100, "resetsAt": now + 3 * 3600}}),
            ("antigravity", "google", {"five_hour": {"used_percentage": 100, "resets_at": now + 3 * 3600}}),
        ):
            now += 3600
            job = f"M2-{tool}"
            baton(job, tool)
            fixture(handoff / f"limits-{plan}.json", json.dumps({"saved_at": now, **saved}), now)
            stopped = health_check("report", job, expected=4)
            title = "Codex" if tool == "codex" else "Antigravity"
            assert f"TOOL STOPPED: {title}:" in stopped and "| all | " + title in subs.read_text(encoding="utf-8")
            assert datetime.fromtimestamp(origin + 6 * 3600).strftime("%d %b %Y %H:%M") in subs.read_text(encoding="utf-8")
            snapshot = handoff / "snapshots" / f"{job}-builder-core.json"
            assert snapshot.is_file(), "S50 lost snapshot when health watcher ended"

        now += 7200
        baton("M2-J3", "antigravity")
        fixture(handoff / "limits-google.json", json.dumps({"saved_at": now, "signed_in": False}), now)
        assert "is signed out" in health_check("tool", "M2-J3", expected=4)
        assert "| all | Antigravity | back |" in subs.read_text(encoding="utf-8")
        fixture(handoff / "limits-google.json", "{}", now)
        before_quiet = subs.read_bytes()
        now += 3600
        baton("M2-J4", "codex")
        fixture(log, private, now - 30)
        assert "TOOL QUIET" not in health_check("tool", "M2-J4")
        os.utime(log, (now - 21 * 60, now - 21 * 60))
        assert "TOOL QUIET: Codex: no sign of life for 20 minutes" in health_check("tool", "M2-J4", expected=4)
        assert subs.read_bytes() == before_quiet, "S50 automatically paused a quiet tool"
        baton("M2-J5", "codex")
        log.rename(log.with_suffix(".hidden"))
        assert "project file times were checked" in health_check("tool", "M2-J5", expected=4)

        baton("M2-J6", "antigravity")
        fixture(transcript, private, now - 30)
        fixture(handoff / "shift-on", f"working M2-J6\nrecord-id {record_id}\n", now - 21 * 60)
        assert "TOOL QUIET" not in health_check("tool", "M2-J6")
        os.utime(transcript, (now - 21 * 60, now - 21 * 60))
        assert "TOOL QUIET: Antigravity" in health_check("tool", "M2-J6", expected=4)

        baton("M2-J7", "codex")
        (proj / ".venv").mkdir()
        test_started = now - 25 * 60
        running_baton = handoff / "ready" / "M2-J7.taken"
        os.utime(running_baton, (test_started, test_started))
        assert "TOOL QUIET" not in health_check("tool", "M2-J7", launcher="codex")
        assert "TOOL QUIET: Codex" in health_check("tool", "M2-J7", expected=4, launcher="terminal")

        baton("M2-J9", "antigravity")
        assert "TOOL QUIET" not in health_check("tool", "M2-J9", launcher="antigravity")
        assert "TOOL QUIET: Antigravity" in health_check("tool", "M2-J9", expected=4, launcher="codex")
        baton("M2-J10", "codex")
        assert "TOOL QUIET: Codex" in health_check("tool", "M2-J10", expected=4, launcher="missing")

        baton("M2-J8", "codex")
        fixture(handoff / "limits-codex.json", json.dumps({"saved_at": now, "signed_in": False}), now)
        alert_file = handoff / "alerts-sent"
        before_alarm = alert_file.read_bytes() + b"cut-off sample"
        alert_file.write_bytes(before_alarm)
        rejected = health_check("tool", "M2-J8", expected=4, refuse=True, refuse_pause=True)
        assert "TOOL STOPPED:" in rejected and "PAUSE SKIPPED:" in rejected and "POPUP SKIPPED:" in rejected
        assert alert_file.read_bytes().startswith(before_alarm + b"\nTOOL STOPPED codex M2-J8 ")
        alarms = alert_file.read_text(encoding="utf-8").splitlines()
        assert alarms[-3].startswith("TOOL STOPPED codex M2-J8 ")
        assert alarms[-2:] == ["PAUSE SKIPPED: the tool's pause could not be recorded",
                              "POPUP SKIPPED: Windows could not show the notification"]

        security_fixture = r"""
import os
import re
import subprocess
import sys
sys.path.insert(0, sys.argv[1])
import watch

def unexpected_report(*args, **kwargs):
    raise AssertionError("invalid job name reached the report watcher")

watch.wait_for_report = unexpected_report
assert watch.main(["report", "../sample"]) == 2

template_match = re.search(r"GetTemplateContent\('([^']+)'\)", watch._TOAST_SCRIPT)
assert template_match is not None, "toast template name missing"
template_name = template_match.group(1)
assert template_name == "ToastText04", template_name
slot_indices = [int(i) for i in re.findall(r"\$nodes\.Item\((\d+)\)", watch._TOAST_SCRIPT)]
assert slot_indices, "no toast text slots filled"
needed_slots = max(slot_indices) + 1
assert needed_slots == 3, needed_slots

if os.name == "nt":
    slot_script = (
        "$ErrorActionPreference = 'Stop'; "
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null; "
        "$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent($env:KIT_TOAST_TEMPLATE); "
        "Write-Output $xml.GetElementsByTagName('text').Count"
    )
    slot_result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", slot_script],
        env={**os.environ, "KIT_TOAST_TEMPLATE": template_name},
        capture_output=True, text=True, check=False, timeout=15,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    assert slot_result.returncode == 0 and slot_result.stdout.strip().isdigit(), (
        slot_result.returncode, slot_result.stdout, slot_result.stderr
    )
    actual_slots = int(slot_result.stdout.strip())
    assert actual_slots >= needed_slots, f"{template_name} has {actual_slots} text slots, need {needed_slots}"

    os.environ["USERNAME"] = "demo-user"
    expected_title = "Project: Codex alert"

    def record_popup(args, *, env, **kwargs):
        assert env["KIT_HEALTH_TITLE"] == expected_title
        return subprocess.CompletedProcess(args, 0)

    watch.subprocess.run = record_popup
    for folder in ("Sample-DEMO-USER_project", "Sample-Fake-Owner-Name_project"):
        watch.ROOT = watch.ROOT.with_name(folder)
        watch._show_popup("Codex", "Sample event", "Sample next step")
    watch.ROOT = watch.ROOT.with_name("Workshop")
    expected_title = "Workshop: Codex alert"
    watch._show_popup("Codex", "Sample event", "Sample next step")
"""
        secured = run_sub([sys.executable, "-B", "-c", security_fixture, str(scripts)], env=env, cwd=proj)
        assert secured.returncode == 0 and not secured.stderr, secured.stderr
        assert secured.stdout.strip() == "Use: watch.py report <job> [--role <role>]", secured.stdout

        antigravity_finder_fixture = r"""
import json
import os
from pathlib import Path
import sys
import time
sys.path.insert(0, sys.argv[1])
import health
import modelcheck
import watch

now = float(sys.argv[2])
private = sys.argv[3]
clock = [now]
time.time = lambda: clock[0]
watch._show_popup = lambda *args: print("POPUP RECORDED")
health._project_program_running = lambda tool: False

def write_file(path: Path, text: str, stamp: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (stamp, stamp))

def write_transcript(record_id: str, cwd: str, stamp: float, model: str = "gemini-4-neon-high") -> Path:
    path = modelcheck.antigravity_transcript(record_id)
    lines = [
        json.dumps({"cwd": cwd, "text": private}),
        json.dumps({"payload": {"model": model}}),
    ]
    write_file(path, "\n".join(lines) + "\n", stamp)
    return path

# Clear the earlier record-id transcript and remove record-id from shift-on.
old_transcript = modelcheck.antigravity_transcript("01234567-abcd")
if old_transcript.exists():
    old_transcript.unlink()
write_file(watch.HANDOFF / "shift-on", "working M2-J11 2026-12-14 07:00:00\n", clock[0] - 25 * 60)

# Keep project files old so activity comes only from the Antigravity transcript.
for path in watch.ROOT.rglob("*"):
    if path.is_file():
        try:
            os.utime(path, (clock[0] - 3600, clock[0] - 3600))
        except OSError:
            pass
write_file(watch.HANDOFF / "ready" / "M2-J11.taken", "tool: antigravity\nrole: builder-core\n", clock[0] - 21 * 60)

calls = [0]
real_finder = modelcheck.find_matching_record
def counted_finder(tool: str):
    calls[0] += 1
    return real_finder(tool)
modelcheck.find_matching_record = counted_finder

# 1. Only a newer transcript for another project -> no match, fallback note and TOOL QUIET.
other_path = write_transcript("other-proj-1", str(watch.ROOT) + "-other", clock[0] - 5, "gemini-4-carbon-high")
notes = set()
ev_miss = health.activity("antigravity", clock[0], clock[0] - 21 * 60, 20 * 60)
assert calls[0] == 1, calls[0]
assert ev_miss.fallback == "its work record was unavailable, so project file times were checked", ev_miss
assert watch.check_tool_health("M2-J11", "builder-core", clock[0], notes) is True
assert calls[0] == 1, f"re-searched immediately after miss: {calls[0]}"

# Within 10 minutes of a miss, do not search again.
clock[0] += 5 * 60
ev_miss_again = health.activity("antigravity", clock[0], clock[0] - 21 * 60, 20 * 60)
assert calls[0] == 1, f"re-searched within 10 minutes of a miss: {calls[0]}"
assert ev_miss_again.fallback == "its work record was unavailable, so project file times were checked", ev_miss_again

# 2. After 10 minutes, add a transcript for this project plus an even newer one for another project.
clock[0] += 6 * 60
this_stamp = clock[0] - 30
this_path = write_transcript("this-proj-1", str(watch.ROOT), this_stamp)
os.utime(other_path, (clock[0] - 5, clock[0] - 5))
write_file(watch.HANDOFF / "ready" / "M2-J12.taken", "tool: antigravity\nrole: builder-core\n", clock[0] - 21 * 60)

notes = set()
ev_hit = health.activity("antigravity", clock[0], clock[0] - 21 * 60, 20 * 60)
assert calls[0] == 2, f"expected search after 10 min miss window: {calls[0]}"
assert ev_hit.fallback is None and ev_hit.latest is not None and abs(ev_hit.latest - this_stamp) < 0.01, (ev_hit, this_stamp)
assert watch.check_tool_health("M2-J12", "builder-core", clock[0], notes) is False
assert not notes, notes
assert calls[0] == 2, f"re-searched when cached record was still present: {calls[0]}"

# 3. Second check within 10 minutes uses the cached record without searching again; newer other-project file is ignored.
clock[0] += 2 * 60
quiet_stamp = clock[0] - 21 * 60
os.utime(this_path, (quiet_stamp, quiet_stamp))
os.utime(other_path, (clock[0] - 5, clock[0] - 5))
ev_quiet = health.activity("antigravity", clock[0], clock[0] - 25 * 60, 20 * 60)
assert calls[0] == 2, f"re-searched within 10 minutes after found record: {calls[0]}"
assert ev_quiet.fallback is None and ev_quiet.latest is not None and abs(ev_quiet.latest - quiet_stamp) < 0.01, (ev_quiet, quiet_stamp)
assert watch.check_tool_health("M2-J12", "builder-core", clock[0], notes) is True
assert not notes, notes
assert calls[0] == 2, calls[0]

# 4. If the remembered transcript is removed, search again and find the replacement.
this_path.unlink()
next_stamp = clock[0] - 10
next_path = write_transcript("this-proj-2", str(watch.ROOT), next_stamp)
ev_replaced = health.activity("antigravity", clock[0], clock[0] - 25 * 60, 20 * 60)
assert calls[0] == 3, f"did not re-search after cached record vanished: {calls[0]}"
assert ev_replaced.fallback is None and ev_replaced.latest is not None and abs(ev_replaced.latest - next_stamp) < 0.01, (ev_replaced, next_stamp)

# 5. A usable record-id line in shift-on still wins without searching.
bound_id = "fedcba98-7654"
bound_stamp = clock[0] - 2
bound_path = modelcheck.antigravity_transcript(bound_id)
write_file(bound_path, private, bound_stamp)
write_file(watch.HANDOFF / "shift-on", f"working M2-J12 2026-12-14 07:00:00\nrecord-id {bound_id}\n", clock[0] - 25 * 60)
ev_bound = health.activity("antigravity", clock[0], clock[0] - 25 * 60, 20 * 60)
assert calls[0] == 3, f"searched despite usable record-id line: {calls[0]}"
assert ev_bound.fallback is None and ev_bound.latest is not None and abs(ev_bound.latest - bound_stamp) < 0.01, (ev_bound, bound_stamp)

# 6. Remembered record active (< 10 min old): no search, even after >= 10 min since last search and another transcript exists.
write_file(watch.HANDOFF / "shift-on", "working M2-J13 2026-12-14 07:00:00\n", clock[0] - 25 * 60)
clock[0] += 10 * 60
active_stamp = clock[0] - 5 * 60
os.utime(next_path, (active_stamp, active_stamp))
extra_path = write_transcript("this-proj-extra", str(watch.ROOT), clock[0] - 10)
ev_active = health.activity("antigravity", clock[0], clock[0] - 25 * 60, 20 * 60)
assert calls[0] == 3, f"searched while remembered record was active: {calls[0]}"
assert ev_active.fallback is None and ev_active.latest is not None and abs(ev_active.latest - active_stamp) < 0.01, (ev_active, active_stamp)
extra_path.unlink()

# 7. Remembered record silent >= 10 min and last search >= 10 min ago, with a newer transcript for this project:
# one search, activity from the newer file, no TOOL QUIET, no fallback note.
silent_old_stamp = clock[0] - 21 * 60
os.utime(next_path, (silent_old_stamp, silent_old_stamp))
new_conv_stamp = clock[0] - 20
new_conv_path = write_transcript("this-proj-3", str(watch.ROOT), new_conv_stamp)
write_file(watch.HANDOFF / "ready" / "M2-J13.taken", "tool: antigravity\nrole: builder-core\n", clock[0] - 21 * 60)
notes = set()
ev_switched = health.activity("antigravity", clock[0], clock[0] - 21 * 60, 20 * 60)
assert calls[0] == 4, f"expected one refresh search for silent record: {calls[0]}"
assert ev_switched.fallback is None and ev_switched.latest is not None and abs(ev_switched.latest - new_conv_stamp) < 0.01, (ev_switched, new_conv_stamp)
assert watch.check_tool_health("M2-J13", "builder-core", clock[0], notes) is False
assert not notes, notes
assert calls[0] == 4, f"extra search right after switching to new record: {calls[0]}"

# 8. Later checks use the new record without searching (no extra finder call).
clock[0] += 3 * 60
later_stamp = clock[0] - 15
os.utime(new_conv_path, (later_stamp, later_stamp))
ev_later = health.activity("antigravity", clock[0], clock[0] - 25 * 60, 20 * 60)
assert calls[0] == 4, f"re-searched instead of using new record: {calls[0]}"
assert ev_later.fallback is None and ev_later.latest is not None and abs(ev_later.latest - later_stamp) < 0.01, (ev_later, later_stamp)

# 9. Remembered record silent with no newer transcript: one search, old record kept, no second search within 10 min.
clock[0] += 11 * 60
ev_still_silent = health.activity("antigravity", clock[0], clock[0] - 25 * 60, 20 * 60)
assert calls[0] == 5, f"expected one search after 10 min silence: {calls[0]}"
assert ev_still_silent.fallback is None and ev_still_silent.latest is not None and abs(ev_still_silent.latest - later_stamp) < 0.01, (ev_still_silent, later_stamp)
clock[0] += 5 * 60
ev_cooldown = health.activity("antigravity", clock[0], clock[0] - 25 * 60, 20 * 60)
assert calls[0] == 5, f"re-searched within 10 minutes after silent refresh: {calls[0]}"
assert ev_cooldown.fallback is None and ev_cooldown.latest is not None and abs(ev_cooldown.latest - later_stamp) < 0.01, (ev_cooldown, later_stamp)

# A search that fails keeps the remembered record and also waits 10 minutes before searching again.
clock[0] += 6 * 60
def failing_finder(tool: str):
    calls[0] += 1
    raise OSError("simulated search error")
modelcheck.find_matching_record = failing_finder
ev_failed = health.activity("antigravity", clock[0], clock[0] - 25 * 60, 20 * 60)
assert calls[0] == 6, f"expected one search after 10 min cooldown: {calls[0]}"
assert ev_failed.fallback is None and ev_failed.latest is not None and abs(ev_failed.latest - later_stamp) < 0.01, (ev_failed, later_stamp)
modelcheck.find_matching_record = counted_finder
clock[0] += 2 * 60
ev_after_fail = health.activity("antigravity", clock[0], clock[0] - 25 * 60, 20 * 60)
assert calls[0] == 6, f"re-searched within 10 min after failed search: {calls[0]}"
assert ev_after_fail.fallback is None and ev_after_fail.latest is not None and abs(ev_after_fail.latest - later_stamp) < 0.01, (ev_after_fail, later_stamp)
"""
        finder_run = run_sub(
            [sys.executable, "-B", "-c", antigravity_finder_fixture, str(scripts), str(now + 3600), private],
            env=env, cwd=proj,
        )
        assert finder_run.returncode == 0 and not finder_run.stderr, (
            f"S50 antigravity finder: exit {finder_run.returncode}: {finder_run.stdout!r} {finder_run.stderr!r}"
        )
        assert "its work record was unavailable, so project file times were checked" in finder_run.stdout, finder_run.stdout
        assert finder_run.stdout.count("TOOL QUIET: Antigravity:") == 2, finder_run.stdout
        assert "TOOL QUIET: Antigravity: no sign of life for 20 minutes\n" in finder_run.stdout, finder_run.stdout
        combined_finder = finder_run.stdout + "\n" + finder_run.stderr
        for forbidden in (str(sample), home.name, private, "gemini-4-neon", "gemini-4-carbon"):
            assert forbidden.casefold() not in combined_finder.casefold(), (
                f"S50 antigravity finder leaked {forbidden!r}: {combined_finder!r}"
            )

        # M15-J21: Claude's .handoff/now-step counts as a sign of life, waiting-for-owner suppresses alarms,
        # older steps still alarm, broken now-step never crashes, and step text never leaks.
        step_secret = "SecretStepSampleText"
        wait_secret = "SecretWaitOwnerSample"
        step_path = handoff / "now-step"
        saved_now = now
        try:
            now = origin + 10 * 3600
            for path in proj.rglob("*"):
                if path.is_file():
                    try:
                        os.utime(path, (now - 3600, now - 3600))
                    except OSError:
                        pass

            # 1. Report 11 min old with no review, and a step 5 min old -> no alarm.
            baton("M3-J1", "antigravity", report=True)
            fixture(step_path, json.dumps({"text": step_secret, "waiting_for_owner": None, "at": now - 5 * 60}), now - 5 * 60)
            out_fresh = health_check("claude", "antigravity", expected=0)
            assert "CLAUDE SILENT" not in out_fresh, out_fresh
            assert step_secret not in out_fresh and wait_secret not in out_fresh, out_fresh

            # 2. Waiting-for-owner step newer than a 30-minute-old report -> no alarm even at 30 minutes.
            now += 3600
            fixture(handoff / "ready" / "M3-J2.taken", "tool: antigravity\nrole: builder-core\n", now - 40 * 60)
            fixture(handoff / "M3-J2-report.md", "Files read:\n\nPractice report.\n", now - 30 * 60)
            fixture(step_path, json.dumps({"text": step_secret, "waiting_for_owner": wait_secret, "at": now - 25 * 60}), now - 25 * 60)
            out_wait = health_check("claude", "antigravity", expected=0)
            assert "CLAUDE SILENT" not in out_wait, out_wait
            assert step_secret not in out_wait and wait_secret not in out_wait, out_wait

            # 3. Step older than the report (and > 10 min old) with no other sign -> alarm as today.
            now += 3600
            baton("M3-J3", "antigravity", report=True)
            fixture(step_path, json.dumps({"text": step_secret, "waiting_for_owner": wait_secret, "at": now - 20 * 60}), now - 20 * 60)
            out_old = health_check("claude", "antigravity", expected=4)
            assert "CLAUDE SILENT: no sign of life for 10 minutes" in out_old, out_old
            assert step_secret not in out_old and wait_secret not in out_old, out_old

            # 4. Broken now-step file: old mtime -> alarm as today without crashing; fresh mtime -> uses file time.
            now += 3600
            baton("M3-J4", "antigravity", report=True)
            fixture(step_path, f"{{broken {step_secret} {wait_secret}", now - 15 * 60)
            out_broken_old = health_check("claude", "antigravity", expected=4)
            assert "CLAUDE SILENT: no sign of life for 10 minutes" in out_broken_old, out_broken_old
            assert step_secret not in out_broken_old and wait_secret not in out_broken_old, out_broken_old

            now += 3600
            baton("M3-J5", "antigravity", report=True)
            fixture(step_path, f"{{broken {step_secret} {wait_secret}", now - 5 * 60)
            out_broken_fresh = health_check("claude", "antigravity", expected=0)
            assert "CLAUDE SILENT" not in out_broken_fresh, out_broken_fresh
            assert step_secret not in out_broken_fresh and wait_secret not in out_broken_fresh, out_broken_fresh
        finally:
            step_path.unlink(missing_ok=True)
            now = saved_now

        for path, phrases in (
            (".agents/skills/coder-start-shift/SKILL.md", ("CLAUDE SILENT", "Claude Code seems to have stopped (<reason>).", "/work-mode 4")),
            ("AGENTS.md", ("CLAUDE SILENT", "The message needs no reply")),
            ("CLAUDE.md", ("TOOL STOPPED", "TOOL QUIET", "watch.py reviewing <job>", "docs/KIT-CARE.md", "docs/ROUTING.md")),
            ("docs/KIT-CARE.md", ("TOOL STOPPED", "TOOL QUIET", "Already changed")),
            ("docs/ROUTING.md", ("Already changed",)),
        ):
            text = (proj / path).read_text(encoding="utf-8")
            assert all(phrase in text for phrase in phrases), f"S50 missing alarm instructions in {path}"
        return "health alarms and complete outcome writes, Antigravity record lookup, tool-owned .venv programs, private popup titles and report job validation"

    def s51() -> str:
        proj = tmp_root / "S51 progress"
        proj.mkdir()
        editor_file = proj / ".vscode" / "settings.json"
        editor_file.parent.mkdir()
        original = b'{\r\n  "editor.tabSize": 3,\r\n  "workbench.browser.newTabPlacement": "activeGroup"\r\n}\r\n'
        editor_file.write_bytes(original)
        (proj / "vercel.json").write_text("{}", encoding="utf-8")
        install = [sys.executable, install_py, str(proj)]
        installed = run_sub([*install, "--skip-venv"], env=env_tested)
        assert installed.returncode == 0, installed.stdout
        settings = json.loads(editor_file.read_text(encoding="utf-8"))
        assert settings == {
            "editor.tabSize": 3, "workbench.browser.newTabPlacement": "activeGroup",
            "workbench.browser.openLocalhostLinks": True,
        }, settings
        for rel in (".tools/progress-window-profile/", ".handoff/progress-window.json", ".handoff/now-step", ".handoff/now-run.json", ".handoff/now-steps.log", ".handoff/runs.log"):
            assert rel in (proj / ".gitignore").read_text(encoding="utf-8")
        assert "scripts/progress.py" in (proj / ".vercelignore").read_text(encoding="utf-8")

        driver = r'''
import contextlib
from datetime import datetime
from http.client import HTTPConnection
import io
import json
import os
from pathlib import Path
import socket
import sys
sys.path.insert(0, sys.argv[1])
import progress as p

now = datetime(2026, 12, 13, 14, 0).timestamp()
base = p.ROOT
os.environ["USERNAME"] = "demo-user"
assert p._public_text("Contact sample.operator+test@example.test for details") == "Contact for details"
assert p._public_text("See [support](mailto:sample.operator@example.test) or mailto:example@example.test") == "See support or"
for label in ("draft.demo-user", "demo-user-notes", "demo-user_notes"):
    assert "demo-user" not in p._public_text(label).lower()
assert p._public_text(r"Open [Tool](C:\Program Files (x86)\Sample\tool.exe) now") == "Open Tool now"

def write(name, text, minutes=0):
    file = base / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    stamp = now - minutes * 60
    os.utime(file, (stamp, stamp))

write("docs/milestones/README.md", "# Board\n\n## Now\n\n| | |\n|---|---|\n| Milestone | M1 |\n| Job | M1-J4 |\n| Who has the ball | Codex |\n")
write("docs/milestones/M1-example.md", """# M1: Sample work C:\\fake-owner-name\\private
> | Step | What it does | Status |
> |---|---|---|
> | M1-J1 | One | Approved |
> | M1-J1-F1 | Fix | Done |
> | M1-J2 | Two | Done |
> | M1-J3 | Three | Approved |
> | M1-J4 | Four | With Codex |
> | M1-J5 | Five | Waiting |
""")
write(".handoff/ready/M1-J4.ready", "tool: codex\nrole: builder-core\nmodel: GPT-6.2 Sol (High)\n", 15)
first = p.build_data(now)
assert first["now"]["phase"] == "waiting" and "estimate" not in first["now"] and "percent" not in first["now"], first["now"]
assert "estimate" not in first["milestone"], first["milestone"]
for number, age, build, review in ((1, 120, 20, 8), (2, 90, 30, 12), (3, 60, 40, 16)):
    job = f"M1-J{number}"
    write(f".handoff/ready/{job}.taken", "tool: codex\nrole: builder-core\n", age)
    write(f".handoff/{job}-report.md", "Practice report\n", age - build)
    write(f".handoff/{job}-review.md", "Approved\n", age - build - review)
write(".handoff/M1-J1-F1-report.md", "Practice fix\n", 90)
write(".handoff/M1-J1-F1-review.md", "Approved\n", 80)
ready = base / ".handoff/ready/M1-J4.ready"
ready.rename(ready.with_suffix(".taken"))
assert p.watch.write_snapshot(p.watch._snapshot_path_for("M1-J4", "builder-core"), "M1-J4")
write("example.py", "print('demo')\n")
write("SUBSCRIPTIONS.md", """# AI subscriptions
## Paused roles

| Role | Tool | Until | Why |
|---|---|---|---|
| security-check | Antigravity | back | A fake local detail |
""")
d = p.build_data(now)
assert d["milestone"]["percent"] == 60 and d["milestone"]["total"] == 5 and "estimate" not in d["milestone"], d["milestone"]
assert d["now"]["phase"] == "building" and d["now"]["elapsed"] == 15 and d["now"]["since"] == "13:45", d["now"]
assert "estimate" not in d["now"] and "percent" not in d["now"], d["now"]
assert any(ph["key"] == "building" and ph["time"] == "13:45" for ph in d["now"]["phases"]), d["now"]["phases"]
assert d["now"]["changes"] == [
    {"file": "SUBSCRIPTIONS.md", "action": "Changed"}, {"file": "example.py", "action": "Added"},
], d["now"]
assert d["now"]["model"] == "GPT-6.2 Sol · High"
assert [row["job"] for row in d["finished"]] == ["M1-J3", "M1-J2", "M1-J1"], d["finished"]
assert d["finished"][-1]["fixes"] == 1 and [row["job"] for row in d["upcoming"]] == ["M1-J5"]
assert all("estimate" not in row for row in d["upcoming"]), d["upcoming"]
assert next(x for x in d["tools"] if x["name"] == "Antigravity")["paused"][0]["role"] == "security-check"
codex_off = next(x for x in d["tools"] if x["name"] == "Codex")
assert codex_off["state"] == "Shift off" and codex_off["last_sign"] is None and codex_off["model"] is None, codex_off
def alarm(key, issued, outcomes=""):
    write(".handoff/alerts-sent", f"{key}\t{issued}\n{outcomes}")

quiet_key = "TOOL QUIET codex M1-J4 builder-core 123000000000"
alarm(quiet_key, now - 2 * 60)
signs = {tool: now - 22 * 60 for tool in p.TOOLS}
signs["claude"] = now - 30
p._tool_signals = lambda: signs
running_tools = {"antigravity"}
p.health._project_program_running = lambda tool: tool in running_tools
quiet = p.build_data(now)
assert quiet["now"]["status"] == "Quiet for 22 min" and quiet["now"]["note"] == "Waiting for Codex"
assert quiet["now"]["elapsed"] == 15 and quiet["alarms"][0]["tone"] == "warning"
assert "! Codex quiet for 22 min. Check its panel before moving the job." == quiet["alarms"][0]["text"]
assert quiet["tools"][0]["state"] == "Active"
running_tools.add("codex")
assert p.build_data(now)["now"]["status"] == "Building"
running_tools.clear()
signs["codex"] = now - 60
recovered = p.build_data(now)
assert not recovered["alarms"] and recovered["now"]["status"] == "Building", recovered["now"]
signs["claude"] = now - 12 * 60
alarm("claude-silent codex M1-J4 123000000000", now - 2 * 60)
silent = p.build_data(now)
assert silent["tools"][0]["state"] == "Quiet for 12 min"
assert "! Claude Code silent for 12 min. Wait or type /work-mode 4 in Codex." in silent["alarms"][0]["text"]
assert silent["alarms"][0]["tone"] == "danger"
signs["claude"] = now - 60
assert not p.build_data(now)["alarms"]
stopped_key = "TOOL STOPPED codex M1-J4 builder-core 123000000000"
popup = "POPUP SKIPPED: Windows could not show the notification\n"
alarm(stopped_key, now - 60, popup)
write(".handoff/limits-codex.json", json.dumps({"planType": "plus", "saved_at": now,
      "primary": {"usedPercent": 100, "resetsAt": now + 40 * 60}}))
stopped = p.build_data(now)
assert stopped["now"]["status"] == "Stopped" and stopped["now"]["note"] == "Waiting for Codex"
assert stopped["now"]["elapsed"] == 15
assert "✕ Codex stopped: ChatGPT Plus usage at 100%, back at 13 Dec 14:40." in stopped["alarms"][0]["text"]
assert stopped["alarms"][0]["tone"] == "danger" and "POPUP SKIPPED: Windows" in stopped["alarms"][1]["text"]
alarm(stopped_key, now - 60, "PAUSE SKIPPED: the tool's pause could not be recorded\n" + popup)
skipped = p.build_data(now)
assert skipped["alarms"][0]["text"].endswith("Check the tool before re-routing.")
assert "POPUP SKIPPED: Windows" in skipped["alarms"][1]["text"]
alarm(stopped_key, now - 60, popup)
with (base / "SUBSCRIPTIONS.md").open("a", encoding="utf-8") as f:
    f.write("| all | Codex | back | Health watch: ChatGPT Plus is signed out |\n")
write(".handoff/limits-codex.json", "{}")
assert p.build_data(now)["now"]["status"] == "Stopped"
p.watch._resume_returned_tool("codex", now)
recovered = p.build_data(now)
assert recovered["now"]["status"] == "Building" and not recovered["alarms"], recovered
with (base / "SUBSCRIPTIONS.md").open("a", encoding="utf-8") as f:
    f.write("| all | Antigravity | back | Health watch: Google AI Pro is signed out |\n")
assert any("⏸ Antigravity paused (all roles): Google AI Pro is signed out." == row["text"]
           for row in p.build_data(now)["alarms"])
write(".handoff/M1-J4-report.md", "Practice report\n", 4)
write(".handoff/M1-J4-review.started", "Started\n", 3)
assert p.build_data(now)["now"]["status"] == "Reviewing"
assert p.build_data(now)["now"]["tool"] == "Claude Code"
write(".handoff/M1-J4-review.md", "Verdict: Approved\n")
assert p.build_data(now)["now"]["phase"] == "reviewed"
payload = json.dumps(d)
assert str(base) not in payload and "fake-owner-name" not in payload and "A fake local detail" not in payload

# M15-J18: follow the work, Claude's review and steps, waiting-for-owner banner, upcoming C/Running rows, and privacy.
now2 = now + 7200
def write2(name, text, minutes=0):
    file = base / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
    stamp = now2 - minutes * 60
    os.utime(file, (stamp, stamp))

write2(".antigravity-kit/private-words.txt", "# Practice list\nSecretWordDemo\n", 60)
write2("SUBSCRIPTIONS.md", "# AI subscriptions\n", 20)
write2("docs/milestones/README.md", "# Board\n\n## Now\n\n| | |\n|---|---|\n| Milestone | M1 |\n| Job | M1-J5 |\n| Who has the ball | Antigravity |\n", 20)
write2("docs/milestones/M1-example.md", """# M1: Follow-the-work sample
> | Step | What it does | Status |
> |---|---|---|
> | M1-J1 | One | Approved |
> | M1-J2 | Two | Done |
> | M1-J3 | Three | Approved |
> | M1-J4 | Four | Approved |
> | M1-J5 | Job A | With Antigravity |
> | M1-J6 | Job B | Waiting |
> | M1-J7 | Job C | Running |
> | C3 | Publish and live checks | Running: checks |
""", 20)
write2(".handoff/ready/M1-J5.taken", "tool: antigravity\nrole: builder-core\n", 15)
write2(".handoff/M1-J5-report.md", "Files read:\n\n## What I made\n- Built SecretWordDemo feature at C:\\fake-secret\\file.py\n", 5)
a_waiting = p.build_data(now2)
assert a_waiting["now"]["job"] == "M1-J5" and a_waiting["now"]["tool"] == "Claude Code", a_waiting["now"]
assert a_waiting["now"]["phase"] == "review" and a_waiting["now"]["status"] == "Waiting for Claude's review", a_waiting["now"]

write2(".handoff/M1-J5-review.started", "Review started\n", 4)
a_reviewing = p.build_data(now2)
assert a_reviewing["now"]["tool"] == "Claude Code" and a_reviewing["now"]["status"] == "Reviewing", a_reviewing["now"]

real_ensure = p._ensure_server
p._ensure_server = lambda: None
step_out = io.StringIO()
with contextlib.redirect_stdout(step_out):
    assert p.write_step("Checking SecretWordDemo tests C:\\fake-secret\\dir\\app.py", now=now2 - 2 * 60) == 0
assert "SecretWordDemo" not in step_out.getvalue() and "fake-secret" not in step_out.getvalue()
a_step = p.build_data(now2)
assert a_step["now"]["step"] == {"text": "Checking tests", "since": p._clock(now2 - 2 * 60)}, a_step["now"]
assert "SecretWordDemo" not in json.dumps(a_step) and "fake-secret" not in json.dumps(a_step)

# When M1-J5 is reviewed with no newer baton open, a newer Claude step becomes the Now card.
write2(".handoff/M1-J5-review.md", "Verdict: Approved SecretWordDemo C:\\fake-secret\\rev.md\n", 3)
step_card = p.build_data(now2)
assert step_card["now"]["phase"] == "step" and step_card["now"]["tool"] == "Claude Code", step_card["now"]
assert step_card["now"]["name"] == f"Claude Code: Checking tests, since {p._clock(now2 - 2 * 60)}", step_card["now"]
j5_detail = step_card["jobs"]["M1-J5"]
assert j5_detail["what_i_made"] == "Built feature at" and "Approved" in (j5_detail["verdict_line"] or ""), j5_detail
assert "SecretWordDemo" not in json.dumps(j5_detail) and "fake-secret" not in json.dumps(j5_detail)
assert [ev["text"] for ev in j5_detail["events"]] == [
    "M1-J5 started", "M1-J5 report in", "M1-J5 review started", "M1-J5 reviewed (Approved)",
], j5_detail["events"]

# When a newer baton B (M1-J6) is taken, Now switches to B without editing the board, and the older step is hidden.
write2(".handoff/ready/M1-J6.taken", "tool: antigravity\nrole: builder-core\n", 1)
b_now = p.build_data(now2)
assert b_now["now"]["job"] == "M1-J6" and b_now["now"]["tool"] == "Antigravity" and b_now["now"]["phase"] == "building" and b_now["now"]["status"] == "Building", b_now["now"]
assert b_now["now"]["step"] is None, b_now["now"]
assert [row["job"] for row in b_now["upcoming"]] == ["M1-J7", "C3"], b_now["upcoming"]

# M15-J19: track command (passing then failing), last run total, live running summary, feed order, and privacy.
import subprocess
t_pass = subprocess.run(
    [sys.executable, str(base / "scripts" / "progress.py"), "track", "Scenarios", "--",
     sys.executable, "-c",
     "print('PASS: S1 - ok'); print('PASS: S2 - SecretWordDemo C:\\\\fake-secret\\\\x.py')"],
    cwd=base, capture_output=True, text=True, check=False, timeout=20,
)
assert t_pass.returncode == 0 and "PASS: S1 - ok" in t_pass.stdout, (t_pass.returncode, t_pass.stdout, t_pass.stderr)
run_pass = json.loads((base / ".handoff/now-run.json").read_text(encoding="utf-8"))
assert run_pass["passed"] == 2 and run_pass["failed"] == 0 and run_pass["exit_code"] == 0, run_pass
assert "SecretWordDemo" not in run_pass["last_line"] and "fake-secret" not in run_pass["last_line"], run_pass

t_fail = subprocess.run(
    [sys.executable, str(base / "scripts" / "progress.py"), "track", "Scenarios", "--",
     sys.executable, "-c",
     "import sys; sys.stderr.write('test_a ... ok\\ntest_b ... FAIL\\n'); raise SystemExit(3)"],
    cwd=base, capture_output=True, text=True, check=False, timeout=20,
)
assert t_fail.returncode == 3 and "test_b ... FAIL" in t_fail.stderr, (t_fail.returncode, t_fail.stdout, t_fail.stderr)
run_fail = json.loads((base / ".handoff/now-run.json").read_text(encoding="utf-8"))
assert run_fail["passed"] == 1 and run_fail["failed"] == 1 and run_fail["exit_code"] == 3 and run_fail["last_total"] == 2, run_fail

# M16-J2: runs.log records each finished run, trims to 200 lines, and never breaks on a broken or locked log.
runs_log_path = base / ".handoff/runs.log"
assert runs_log_path.is_file(), "runs.log not created by track"
logged_lines = [json.loads(ln) for ln in runs_log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
assert len(logged_lines) == 2, logged_lines
assert logged_lines[0]["label"] == "Scenarios" and logged_lines[0]["exit_code"] == 0 and logged_lines[0]["passed"] == 2 and logged_lines[0]["failed"] == 0, logged_lines[0]
assert logged_lines[1]["label"] == "Scenarios" and logged_lines[1]["exit_code"] == 3 and logged_lines[1]["passed"] == 1 and logged_lines[1]["failed"] == 1, logged_lines[1]
for entry in logged_lines:
    assert datetime.fromisoformat(entry["end"]).timestamp() >= datetime.fromisoformat(entry["start"]).timestamp(), entry
assert "SecretWordDemo" not in runs_log_path.read_text(encoding="utf-8") and "fake-secret" not in runs_log_path.read_text(encoding="utf-8")

# Trim to newest 200 lines.
runs_log_path.write_text(
    "\n".join(json.dumps({"label": f"old-{i}", "start": "2026-12-13T10:00:00", "end": "2026-12-13T10:01:00", "exit_code": 0, "passed": 1, "failed": 0}) for i in range(205)) + "\n",
    encoding="utf-8",
)
t_trim = subprocess.run(
    [sys.executable, str(base / "scripts" / "progress.py"), "track", "TrimCheck", "--",
     sys.executable, "-c", "print('PASS: T1 - ok')"],
    cwd=base, capture_output=True, text=True, check=False, timeout=20,
)
assert t_trim.returncode == 0, (t_trim.returncode, t_trim.stdout, t_trim.stderr)
trimmed_lines = [ln for ln in runs_log_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
assert len(trimmed_lines) == 200, len(trimmed_lines)
assert json.loads(trimmed_lines[0])["label"] == "old-6" and json.loads(trimmed_lines[-1])["label"] == "TrimCheck", (trimmed_lines[0], trimmed_lines[-1])

# Broken runs.log never stops the run or changes its exit code.
runs_log_path.write_bytes(b"\xff\xfe{not valid json\n")
t_broken = subprocess.run(
    [sys.executable, str(base / "scripts" / "progress.py"), "track", "BrokenLog", "--",
     sys.executable, "-c", "raise SystemExit(4)"],
    cwd=base, capture_output=True, text=True, check=False, timeout=20,
)
assert t_broken.returncode == 4, (t_broken.returncode, t_broken.stdout, t_broken.stderr)

# Unwritable/locked runs.log (simulated with a directory at that path) never stops the run or changes its exit code.
runs_log_path.unlink()
runs_log_path.mkdir()
try:
    t_locked = subprocess.run(
        [sys.executable, str(base / "scripts" / "progress.py"), "track", "LockedLog", "--",
         sys.executable, "-c", "print('PASS: L1 - ok'); raise SystemExit(5)"],
        cwd=base, capture_output=True, text=True, check=False, timeout=20,
    )
    assert t_locked.returncode == 5 and "PASS: L1 - ok" in t_locked.stdout, (t_locked.returncode, t_locked.stdout, t_locked.stderr)
finally:
    runs_log_path.rmdir()

# Simulate an in-progress run at now2 to verify Now card summary and feed order.
live_run = {
    "label": "Scenarios", "started": now2 - 12 * 60, "finished": None, "exit_code": None,
    "passed": 23, "failed": 0, "last_line": "PASS: S23 - SecretWordDemo C:\\fake-secret\\z.py",
    "last_total": 66, "history": {"Scenarios": 66},
}
(base / ".handoff/now-run.json").write_text(json.dumps(live_run), encoding="utf-8")
live_data = p.build_data(now2)
assert live_data["now"]["run"]["summary"] == "Scenarios: 23 passed, 0 failed (last run: 66), running 12 min", live_data["now"]["run"]
assert "SecretWordDemo" not in json.dumps(live_data) and "fake-secret" not in json.dumps(live_data)
feed_times = [item["time"] for item in live_data["feed"]]
assert feed_times == sorted(feed_times, reverse=True) and len(live_data["feed"]) <= 30 and len(live_data["feed"]) >= 5, live_data["feed"]
for forbidden_guess in ("min left", "Not enough history", "Taking longer than usual"):
    assert forbidden_guess not in json.dumps(live_data), forbidden_guess

# Waiting-for-owner step via CLI (with private word, path, and >200-char clipping) shows at top with Copy, then --clear removes it.
long_note = "Type /coder-start-shift for SecretWordDemo release " + ("x" * 240) + r" C:\secret-path\place.txt"
cli_out = io.StringIO()
with contextlib.redirect_stdout(cli_out):
    assert p.main(["step", "Ready to publish", "--waiting-for-owner", long_note]) == 0
assert "SecretWordDemo" not in cli_out.getvalue() and "secret-path" not in cli_out.getvalue() and "place.txt" not in cli_out.getvalue()
saved_step = json.loads((base / ".handoff/now-step").read_text(encoding="utf-8"))
assert len(saved_step["waiting_for_owner"]) <= 200
saved_step["at"] = now2
(base / ".handoff/now-step").write_text(json.dumps(saved_step), encoding="utf-8")
w_data = p.build_data(now2)
assert w_data["alarms"][0]["tone"] == "warning", w_data["alarms"]
assert w_data["alarms"][0]["text"].startswith("! Waiting for you: Type /coder-start-shift for release "), w_data["alarms"][0]
assert w_data["alarms"][0]["copy"] == "/coder-start-shift", w_data["alarms"][0]
assert "SecretWordDemo" not in json.dumps(w_data) and "secret-path" not in json.dumps(w_data) and "place.txt" not in json.dumps(w_data)

cli_clear = io.StringIO()
with contextlib.redirect_stdout(cli_clear):
    assert p.main(["step", "--clear"]) == 0
assert not (base / ".handoff/now-step").exists()
cleared_data = p.build_data(now2)
assert not any("Waiting for you:" in item["text"] for item in cleared_data["alarms"]) and cleared_data["now"]["step"] is None
p._ensure_server = real_ensure

# Check page HTML includes the new interactive elements, honest labels, and one-Since-line guard.
for phrase in ("Changed during the job (by anyone)", "Show all", "Reconnecting…", "Updated 0 s ago", "/events", "Activity today", "const hasStep = Boolean(current.step && current.step.text);", 'const jobSince = hasStep ? "" : (current.since ? "Since " + current.since : "");'):
    assert phrase in p.PAGE, phrase

# Check Edge start flags keep background downloads off and disk cache capped.
captured_edge_cmd = []
real_popen = p.subprocess.Popen
class DummyProc:
    pid = 12345
def fake_popen(cmd, *args, **kwargs):
    captured_edge_cmd.extend(cmd)
    return DummyProc()
p.subprocess.Popen = fake_popen
try:
    assert p._launch_edge(Path("fake-edge.exe"), "http://127.0.0.1:8761/") == 12345
finally:
    p.subprocess.Popen = real_popen
for required_flag in (
    "--disable-component-update",
    "--disable-background-networking",
    "--disable-sync",
    "--disable-extensions",
    "--disable-default-apps",
    "--disable-edgeupdater",
    "--disk-cache-size=10485760",
    "--media-cache-size=1048576",
):
    assert required_flag in captured_edge_cmd, (required_flag, captured_edge_cmd)

# Restore the original 5-row milestone table so the existing HTTP /data.json total == 5 check stays unchanged.
write("docs/milestones/M1-example.md", """# M1: Sample work C:\\fake-owner-name\\private
> | Step | What it does | Status |
> |---|---|---|
> | M1-J1 | One | Approved |
> | M1-J1-F1 | Fix | Done |
> | M1-J2 | Two | Done |
> | M1-J3 | Three | Approved |
> | M1-J4 | Four | With Codex |
> | M1-J5 | Five | Waiting |
""")

launched = []
p._edge = lambda: Path("fake-edge.exe")
p._launch_edge = lambda executable, url: launched.append(url) or 424242
p._profile_processes = lambda: set()
p._windows = lambda pids: []
p._write_state({"port": 8760, "pid": 999999, "started": now - 1800, "instance": "0" * 32})
bound = socket.socket()
try:
    try:
        bound.bind(("127.0.0.1", 8760))
    except OSError:
        pass
    else:
        bound.listen()
    assert p.open_progress() == 0
    state = p._read_state()
    assert state["port"] == 8761 and state["pid"] != 999999 and len(launched) == 1, state
    assert p.open_progress() == 0 and len(launched) == 1 and p._read_state()["pid"] == state["pid"]
    probes = []
    real_conn = p.HTTPConnection
    class RecordingConnection(real_conn):
        def __init__(self, host, port=None, timeout=None, *args, **kwargs):
            self._probe_target = (host, port, timeout)
            super().__init__(host, port, timeout=timeout, *args, **kwargs)
        def request(self, method, url, *args, **kwargs):
            probes.append((*self._probe_target, method, url))
            return super().request(method, url, *args, **kwargs)
    real_spawn = p._spawn_server
    p.HTTPConnection = RecordingConnection
    p._spawn_server = lambda: (_ for _ in ()).throw(AssertionError("opened a second server"))
    try:
        hidden_state = {**state, "pid": 999998}
        p._write_state(hidden_state)
        assert p.open_progress() == 0 and len(launched) == 1
        assert any(rec == ("127.0.0.1", 8761, 2, "GET", "/data.json") for rec in probes), probes
        assert p._read_state()["port"] == 8761 and p._read_state()["instance"] == state["instance"]
        assert not p._probe({**hidden_state, "instance": "f" * 32})
    finally:
        p._write_state(state)
        p.HTTPConnection = real_conn
        p._spawn_server = real_spawn
    p._edge = lambda: None
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        assert p.open_progress() == 0
    assert "PROGRESS WINDOW: http://127.0.0.1:8761/" in output.getvalue()
    assert "WINDOW SKIPPED: Edge not found" in output.getvalue()
    for method, route, host, expected in (
        ("GET", "/", "localhost:8761", 200), ("GET", "/data.json", "127.0.0.1:8761", 200),
        ("GET", "/", "example.invalid", 403), ("GET", "/events", "example.invalid", 403),
        ("GET", "/SUBSCRIPTIONS.md", "localhost:8761", 404),
        ("POST", "/data.json", "localhost:8761", 404), ("GET", "//data.json", "localhost:8761", 404),
    ):
        connection = HTTPConnection("127.0.0.1", 8761, timeout=4)
        try:
            connection.request(method, route, headers={"Host": host})
            response = connection.getresponse()
            assert response.status == expected, (method, route, host, response.status)
            assert response.getheader("X-Content-Type-Options") == "nosniff"
            assert "default-src 'self'" in response.getheader("Content-Security-Policy")
            raw = response.read()
            if route == "/data.json" and expected == 200:
                assert json.loads(raw)["milestone"]["total"] == 5
        finally:
            connection.close()

    # /events SSE notifies within 2 seconds on change and never leaks private text or paths.
    sse_conn = HTTPConnection("127.0.0.1", 8761, timeout=3)
    try:
        sse_conn.request("GET", "/events", headers={"Host": "localhost:8761"})
        sse_resp = sse_conn.getresponse()
        assert sse_resp.status == 200 and "text/event-stream" in (sse_resp.getheader("Content-Type") or ""), sse_resp.status
        init_line = sse_resp.readline()
        assert init_line.startswith(b": connected"), init_line
        sse_resp.readline()
        import time as _t
        t_mark = _t.monotonic()
        (base / ".handoff/now-step").write_text(
            json.dumps({"text": "SSE SecretWordDemo C:\\fake-secret\\sse.txt", "waiting_for_owner": None, "at": now}),
            encoding="utf-8",
        )
        sse_lines = []
        while _t.monotonic() - t_mark < 2.0:
            line = sse_resp.readline().decode("utf-8", errors="replace")
            sse_lines.append(line)
            if line.startswith("data:"):
                break
        sse_text = "".join(sse_lines)
        assert "event: change" in sse_text and "data:" in sse_text, sse_text
        assert "SecretWordDemo" not in sse_text and "fake-secret" not in sse_text, sse_text
    finally:
        sse_conn.close()
    # M15-J20: heartbeat advances while server runs; fresh heartbeat keeps open, status and step on the same server even when _probe fails; stop still stops it.
    beat_start = p._read_state().get("beat")
    assert isinstance(beat_start, (int, float)), p._read_state()
    beat_deadline = _t.monotonic() + 5.0
    beat_after = beat_start
    while _t.monotonic() < beat_deadline:
        beat_after = p._read_state().get("beat")
        if isinstance(beat_after, (int, float)) and beat_after > beat_start:
            break
        _t.sleep(0.15)
    assert isinstance(beat_after, (int, float)) and beat_after > beat_start, (beat_start, beat_after)
    assert p._read_state()["instance"] == state["instance"] and p._probe(p._read_state())

    real_probe = p._probe
    real_spawn2 = p._spawn_server
    p._edge = lambda: Path("fake-edge.exe")
    launched_hb = len(launched)
    p._probe = lambda info: False
    p._spawn_server = lambda: (_ for _ in ()).throw(AssertionError("opened a second server despite fresh heartbeat"))
    try:
        hb_open = io.StringIO()
        with contextlib.redirect_stdout(hb_open):
            assert p.open_progress() == 0
        assert "PROGRESS WINDOW: http://127.0.0.1:8761/" in hb_open.getvalue(), hb_open.getvalue()
        assert len(launched) == launched_hb, "open launched Edge on unreachable heartbeat"
        assert p._read_state()["instance"] == state["instance"] and real_probe(p._read_state())

        hb_status = io.StringIO()
        with contextlib.redirect_stdout(hb_status):
            assert p.main(["status"]) == 0
        assert "PROGRESS WINDOW: http://127.0.0.1:8761/" in hb_status.getvalue(), hb_status.getvalue()
        assert p._read_state()["instance"] == state["instance"] and real_probe(p._read_state())

        hb_step = io.StringIO()
        with contextlib.redirect_stdout(hb_step):
            assert p.main(["step", "Heartbeat check step"]) == 0
        assert "PROGRESS STEP: Heartbeat check step" in hb_step.getvalue(), hb_step.getvalue()
        assert p._read_state()["instance"] == state["instance"] and real_probe(p._read_state())

        # stop still sets the stop flag and shuts down the server even when _probe fails.
        with contextlib.redirect_stdout(io.StringIO()):
            assert p.stop_progress() == 0
        assert not real_probe(state), "server still listening after stop with failed probe"
    finally:
        p._probe = real_probe
        p._spawn_server = real_spawn2
finally:
    p.stop_progress()
    bound.close()
assert not p._probe(p._read_state()), "server still listening after stop"

# An old heartbeat (> 10 s) counts as not running and starts a new server.
p._edge = lambda: Path("fake-edge.exe")
stale_instance = "2" * 32
p._write_state({
    "port": 8761, "pid": 999997, "started": _t.time() - 60, "beat": _t.time() - 15, "instance": stale_instance,
})
try:
    stale_status = io.StringIO()
    with contextlib.redirect_stdout(stale_status):
        assert p.main(["status"]) == 0
    assert "PROGRESS WINDOW: closed" in stale_status.getvalue(), stale_status.getvalue()
    stale_open = io.StringIO()
    with contextlib.redirect_stdout(stale_open):
        assert p.open_progress() == 0
    fresh_state = p._read_state()
    assert fresh_state.get("instance") != stale_instance and p._probe(fresh_state), fresh_state
    assert p._fresh_heartbeat(fresh_state), fresh_state
    assert f"PROGRESS WINDOW: http://127.0.0.1:{fresh_state['port']}/" in stale_open.getvalue(), stale_open.getvalue()
finally:
    p.stop_progress()
assert not p._probe(p._read_state()), "server from stale-heartbeat restart still listening after stop"

# progress.py step restarts a stopped server without reopening Edge.
p._edge = lambda: Path("fake-edge.exe")
launched_before = len(launched)
try:
    with contextlib.redirect_stdout(io.StringIO()):
        assert p.main(["step", "Restarted after stop"]) == 0
    assert p._probe(p._read_state()), "step did not restart a stopped server"
    assert len(launched) == launched_before, "step reopened the window"
finally:
    p.stop_progress()
assert not p._probe(p._read_state()), "restarted server still listening after stop"
tick = iter((0, 899, 900))
instance = "1" * 32
server = p.ProgressServer(0, instance, clock=lambda: next(tick))
p.bind_server = lambda token: server
assert p.serve(instance) == 0 and server.socket.fileno() == -1 and not p.STATE.exists()
print("Progress checks passed.")
'''
        tested = run_sub([sys.executable, "-B", "-c", driver, str(proj / "scripts")], cwd=proj, env=env_tested, timeout=90)
        assert tested.returncode == 0 and "Progress checks passed." in tested.stdout, (
            f"S51 progress checks: {tested.stdout!r} {tested.stderr!r}"
        )
        removed = run_sub([*install, "--remove"], env=env_tested)
        assert removed.returncode == 0 and editor_file.read_bytes() == original, removed.stdout

        unreadable = tmp_root / "S51 unreadable settings"
        broken = unreadable / ".vscode" / "settings.json"
        broken.parent.mkdir(parents=True)
        broken.write_bytes(b"{unfinished")
        left_alone = run_sub([sys.executable, install_py, str(unreadable), "--skip-venv"], env=env_tested)
        assert left_alone.returncode == 0 and "WARN: could not read .vscode/settings.json" in left_alone.stdout
        assert broken.read_bytes() == b"{unfinished", "S51 installer changed unreadable settings"
        return "progress data and redaction, loopback and Host checks, one server and window, idle shutdown, editor settings undo"

    def drill_project(case: str) -> Path:
        project = tmp_root / case
        project.mkdir()
        result = run_sub([sys.executable, install_py, str(project), "--skip-venv"], env=env_tested)
        assert result.returncode == 0, result.stdout
        return project

    def drill_command(project: Path, script: str, *args: str, status: int = 0) -> str:
        result = run_sub([sys.executable, "-B", str(project / "scripts" / f"{script}.py"), *args], cwd=project)
        assert result.returncode == status, (script, args, result.stdout, result.stderr)
        assert not result.stderr, result.stderr
        return result.stdout

    drill_labels = ("Claude Pro", "Google AI Pro", "ChatGPT Plus")

    def drill_subscriptions(project: Path, statuses: tuple[str, str, str], *, checked: int = 0) -> Path:
        path = project / "SUBSCRIPTIONS.md"
        current = path.read_text(encoding="utf-8")
        date_checked = (datetime.now() - timedelta(days=checked)).strftime("%d %b %Y")
        current = re.sub(r"^Last checked:.*", f"Last checked: {date_checked}", current, flags=re.M)
        for label, status in zip(drill_labels, statuses):
            current, count = re.subn(rf"^(\| {re.escape(label)} \|) [^|]+", rf"\1 {status} ", current, flags=re.M)
            assert count == 1, label
        path.write_text(current, encoding="utf-8")
        return path

    def drill_usage(project: Path, **samples: dict) -> None:
        for plan, reading in samples.items():
            (project / ".handoff" / f"limits-{plan}.json").write_text(
                json.dumps({"saved_at": time.time(), **reading}), encoding="utf-8",
            )

    def s52() -> str:
        project = drill_project("S52 two plans")
        settings = project / "SUBSCRIPTIONS.md"
        full_setup = (project / "docs/FALLBACKS.md").read_text(encoding="utf-8").split(
            "### Setup: Claude + Google + ChatGPT\n", 1
        )[1].split("\n### Setup:", 1)[0]
        role_rows = "\n".join(line for line in full_setup.splitlines() if re.match(r"^\| [a-z][a-z-]+ \|", line))
        with settings.open("a", encoding="utf-8") as stream:
            stream.write(role_rows + "\n")
        for states, setup, role, model in (
            (("none", "active", "active"), "Google + ChatGPT", "planner", "Gemini 4 Neon"),
            (("active", "none", "active"), "Claude + ChatGPT", "builder-core", "Sonnet 5.5"),
            (("active", "active", "none"), "Claude + Google", "test-designer", "Sonnet 5.5"),
        ):
            drill_subscriptions(project, states)
            assert f"ROLE MAP: {setup}" in drill_command(project, "workmode", "roles")
            choice = drill_command(project, "limits", role)
            assert f"MODEL: {model}" in choice and "is none in SUBSCRIPTIONS.md" in choice, choice
        return "E2: each unavailable plan routes its roles to one of the other two"

    def s53() -> str:
        project = drill_project("S53 one plan")
        instructions = " ".join((project / ".claude/skills/subscriptions/SKILL.md").read_text(encoding="utf-8").split())
        for index, (setup, model) in enumerate((
            ("Claude only", "Sonnet 5.5"), ("Google only", "Gemini 4 Neon"), ("ChatGPT only", "GPT-6.2 Sol"),
        )):
            states = tuple("active" if slot == index else "none" for slot in range(3))
            drill_subscriptions(project, states)
            roles = drill_command(project, "workmode", "roles")
            assert f"ROLE MAP: {setup}" in roles and f"builder-core: {model}" in roles, roles
            assert f"MODEL: {model}" in drill_command(project, "limits", "builder-core")
            assert f"/work-mode {index + 2}` for {setup}" in instructions, setup
        return "E3: all three single-plan role maps and their mode suggestions"

    def s54() -> str:
        project = drill_project("S54 no plans")
        drill_subscriptions(project, ("none", "none", "none"))
        before = {path: path.read_bytes() for path in project.rglob("*") if path.is_file()}
        assert "No active plans." in drill_command(project, "workmode", "roles", status=1)
        assert "MODEL: NONE" in drill_command(project, "limits", "builder-core", status=1)
        assert {path: path.read_bytes() for path in project.rglob("*") if path.is_file()} == before
        return "E4: no active plan stops routing and leaves every file intact"

    def s55() -> str:
        project = drill_project("S55 plan pause")
        for days in (2, -2):
            until = (datetime.now() + timedelta(days=days)).strftime("%d %b %Y")
            settings = drill_subscriptions(project, ("active", f"paused until {until}", "active"))
            before = settings.read_bytes()
            roles = drill_command(project, "workmode", "roles")
            output = drill_command(project, "limits", "show")
            assert "ROLE MAP: Claude + ChatGPT" in roles
            assert "MODEL: Sonnet 5.5" in drill_command(project, "limits", "builder-core")
            if days > 0:
                assert "Google AI Pro: paused until" in output and "(skipped)" in output
                assert "CONFIRM PLAN" not in roles
            else:
                assert "date passed - run /subscriptions to confirm" in output and "CONFIRM PLAN" in roles
            assert settings.read_bytes() == before
        return "E5: a whole-plan pause takes effect and stays pending after the date until confirmed"

    def s56() -> str:
        project = drill_project("S56 looks inactive")
        settings = project / "SUBSCRIPTIONS.md"
        before = settings.read_bytes()
        drill_usage(
            project, codex={"planType": "free"}, google={"signed_in": False},
            claude={"missing_since": time.time() - 25 * 3600},
        )
        output = drill_command(project, "limits", "show")
        for label in drill_labels:
            assert f"{label}: looks inactive:" in output, output
        for detail in ("planType is free", "not signed in", "reading missing", "run /subscriptions"):
            assert detail in output, output
        assert settings.read_bytes() == before
        return "E6: free, signed out and missing readings request confirmation and keep all plan settings"

    def s57() -> str:
        project = drill_project("S57 confirm older plans")
        for days in (30, 31):
            settings = drill_subscriptions(project, ("active", "active", "active"), checked=days)
            before = settings.read_bytes()
            output = drill_command(project, "limits", "show")
            reminder = "Reminder: plans were last checked 31 days ago; run /subscriptions to confirm."
            assert (reminder in output) == (days == 31), output
            assert settings.read_bytes() == before
        return "E7: reminder starts once the last confirmation is more than 30 days old"

    def s58() -> str:
        project = drill_project("S58 Claude limit")
        settings = project / "SUBSCRIPTIONS.md"
        before = settings.read_bytes()
        for percent in (94, 95):
            drill_usage(project, claude={"five_hour": {"used_percentage": percent, "resets_at": time.time() + 3600}})
            output = drill_command(project, "limits", "show")
            for message in ("finish the current step", "update the board", "/work-mode 3 or /work-mode 4"):
                assert (message in output) == (percent == 95), output
        assert settings.read_bytes() == before
        return "E9: Claude at 95% advises saving the current step, updating the board and switching modes"

    def s59() -> str:
        project = drill_project("S59 exhausted role choices")
        settings = project / "SUBSCRIPTIONS.md"
        original = settings.read_text(encoding="utf-8")
        limited_choices = original.rstrip() + "\n| builder-core | Gemini 4 Neon (High), Antigravity | — | — |\n"
        settings.write_text(limited_choices, encoding="utf-8")
        reset = time.time() + 3600
        drill_usage(project, google={"five_hour": {"used_percentage": 95, "resets_at": reset}})
        output = drill_command(project, "limits", "builder-core")
        assert "MODEL: Sonnet 5.5" in output and "Fallback from 'Claude + ChatGPT' setup" in output, output
        settings.write_text(original, encoding="utf-8")
        drill_usage(
            project, claude={"five_hour": {"used_percentage": 95, "resets_at": reset + 3600}},
            codex={"planType": "plus", "primary": {"usedPercent": 95, "resetsAt": reset + 7200}},
        )
        output = drill_command(project, "limits", "builder-core", status=1)
        assert "MODEL: NONE" in output and output.count("resets ") == 3, output
        return "E10: remaining-plan setup supplies an unlisted backup, then all three reset times are reported"

    def s60() -> str:
        project = drill_project("S60 job interrupted")
        handoff = project / ".handoff"
        baton = handoff / "ready" / "M1-J1.taken"
        baton.parent.mkdir(parents=True, exist_ok=True)
        baton.write_text("tool: antigravity\nrole: builder-core\n", encoding="utf-8")
        scripts = project / "scripts"
        harness = r"""
import sys
sys.path.insert(0, sys.argv[1])
import watch
watch._show_popup = lambda *args: None
assert watch.write_snapshot(watch._snapshot_path_for("M1-J1", "builder-core"), "M1-J1")
(watch.ROOT / "sample.py").write_text("value = 1\n", encoding="utf-8")
assert watch.wait_for_report("M1-J1", 0.1, 0.01, role="builder-core") == 4
"""
        drill_usage(project, google={"five_hour": {"used_percentage": 100, "resets_at": time.time() + 3600}})
        stopped = run_sub([sys.executable, "-B", "-c", harness, str(scripts)], cwd=project)
        assert stopped.returncode == 0 and "TOOL STOPPED: Antigravity" in stopped.stdout, stopped
        assert "REPORT READY" not in stopped.stdout and not (handoff / "M1-J1-report.md").exists()
        changes = drill_command(project, "watch", "changed", "M1-J1", "--role", "builder-core")
        assert "added: sample.py" in changes and (project / "sample.py").read_text(encoding="utf-8") == "value = 1\n"
        assert "MODEL: Sonnet 5.5" in drill_command(project, "limits", "builder-core")
        instructions = (project / "CLAUDE.md").read_text(encoding="utf-8")
        kit_care = (project / "docs" / "KIT-CARE.md").read_text(encoding="utf-8")
        routing = (project / "docs" / "ROUTING.md").read_text(encoding="utf-8")
        assert "docs/KIT-CARE.md" in instructions and "docs/ROUTING.md" in instructions
        assert re.search(r"TOOL STOPPED:.+?Keep the same snapshot, re-route with.+?Already changed", kit_care, re.S)
        assert "update the board and re-route" in routing
        return "E11: interrupted work has no completed report, keeps its files and snapshot, and gets a backup"

    def s61() -> str:
        project = drill_project("S61 Codex extension")
        profile = tmp_root / "S61 pretend user"
        profile.mkdir()
        harness = """
from pathlib import Path
import subprocess
import sys
import time
sys.path.insert(0, sys.argv[1])
import limits
now = time.time()
home = Path(sys.argv[2])
limits._find_real_userprofile = lambda: home
def refuse_launch(*args, **kwargs):
    raise AssertionError("a real tool was called")
subprocess.run = refuse_launch
assert limits.find_codex_exe() is None
assert limits.cmd_codex_ok(now) == 1
for version in ("5.9", "5.10"):
    executable = home / ".vscode" / "extensions" / ("openai.chatgpt-" + version) / "bin" / "windows-x86_64" / "codex.exe"
    executable.parent.mkdir(parents=True)
    executable.touch()
    assert limits.find_codex_exe() == executable
for login in ("Not logged in", "Logged in using an API key"):
    reading = {"planType": "plus", "saved_at": now, "login_status": login, "primary": {"usedPercent": 12}}
    limits._write_json_safe(limits.LIMITS_CODEX_PATH, reading)
    assert limits.cmd_codex_ok(now) == 1
"""
        output = run_sub([sys.executable, "-B", "-c", harness, str(project / "scripts"), str(profile)], cwd=project)
        assert output.returncode == 0 and output.stdout.count("Use the role's backup") == 3, output
        assert all(detail in output.stdout for detail in ("extension not found", "Not logged in", "API key")), output
        drill_usage(project, codex={"signed_in": False})
        choice = drill_command(project, "limits", "test-designer")
        assert "MODEL: Sonnet 5.5" in choice and "not signed in" in choice, choice
        return "E12: newest fake extension located, missing/sign-out/API key refused, and backup verified"

    def s62() -> str:
        project = drill_project("S62 Antigravity readings")
        missing = drill_command(project, "limits", "builder-core")
        assert "MODEL: Gemini 4 Neon" in missing and "unknown (agy.exe not found) - going ahead" in missing, missing
        drill_usage(project, google={"signed_in": False})
        shown = drill_command(project, "limits", "show")
        assert "Antigravity is not signed in (usage unknown, run /subscriptions)" in shown, shown
        signed_out = drill_command(project, "limits", "builder-core")
        assert "MODEL: Sonnet 5.5" in signed_out and "Antigravity is not signed in" in signed_out, signed_out
        return "E13: missing program gives unknown usage, and a confirmed sign-out lets work continue on a backup"

    def s63() -> str:
        project = drill_project("S63 stop after first fix")
        instructions = (project / "CLAUDE.md").read_text(encoding="utf-8")
        assert re.search(
            r"one automatic fix round.*?same problem remains.*?stop and ask the owner.*?"
            r"problem, likely cause, 1–2 options, and your recommendation",
            instructions, re.S,
        )
        return "E19: installed reviewer instructions allow one fix and then require the problem, cause and options"

    def s64() -> str:
        project = drill_project("S64 no Git")
        assert not (project / ".git").exists()
        original = project / "sample.txt"
        original.write_text("Before\n", encoding="utf-8")
        harness = r"""
import sys
sys.path.insert(0, sys.argv[1])
import watch
snapshot = watch._snapshot_path_for("M1-J1", "builder-core")
assert watch.write_snapshot(snapshot, "M1-J1")
(watch.ROOT / "sample.txt").write_text("After\n", encoding="utf-8")
(watch.ROOT / "added.txt").write_text("Added\n", encoding="utf-8")
"""
        result = run_sub([sys.executable, "-B", "-c", harness, str(project / "scripts")], cwd=project)
        assert result.returncode == 0, result.stderr
        changes = drill_command(project, "watch", "changed", "M1-J1", "--role", "builder-core")
        assert "added: added.txt" in changes and "changed: sample.txt" in changes, changes
        assert not (project / ".git").exists()
        return "E22: kit snapshots list new and changed files in a project without Git"

    def s65() -> str:
        project = drill_project("S65 mode changes")
        handoff = project / ".handoff"
        watchers = [
            spawn_scenario(
                [sys.executable, "-B", str(project / "scripts" / "watch.py"), "job", "--tool", tool,
                 "--new-shift", "--minutes", "0.5", "--poll", "0.1"],
                cwd=project, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            for tool in ("antigravity", "codex")
        ]
        try:
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline and not all((handoff / name).is_file() for name in ("shift-on", "shift-on-codex")):
                time.sleep(0.05)
            assert all((handoff / name).is_file() for name in ("shift-on", "shift-on-codex"))
            assert "WORK MODE SET: 4" in drill_command(project, "workmode", "set", "4", "--by", "Codex")
            for watcher in watchers:
                output, error = watcher.communicate(timeout=8)
                assert watcher.returncode == 3 and "SHIFT ENDED:" in output and not error, (output, error)
            assert "ROLE MAP: ChatGPT only" in drill_command(project, "workmode", "roles")
            assert "WORK MODE SET: 1" in drill_command(project, "workmode", "set", "1", "--by", "Codex")
            assert "ROLE MAP: Claude + Google + ChatGPT" in drill_command(project, "workmode", "roles")
            for tool in ("antigravity", "codex"):
                assert "SHIFT OFF" in drill_command(project, "watch", "status", "--tool", tool, status=1)
            for prefix in ("shift-on", "shift-id", "stop-shift"):
                assert not list(handoff.glob(prefix + "*")), list(handoff.iterdir())
        finally:
            for watcher in watchers:
                if watcher.poll() is None:
                    watcher.kill()
                    watcher.communicate()
        return "E25: both live fixture watchers stop in mode 4, the role map returns in mode 1, and no shift files remain"

    def s66() -> str:
        coder_file = kit_dir / "template" / "docs" / "CODER-RULES.md"
        protected = next(line for line in coder_file.read_text(encoding="utf-8").splitlines()
                         if line.startswith("- edits the kit's own files"))
        listed = set(re.findall(r"`(scripts/[^`]+)`", protected))
        expected = {path.relative_to(kit_dir / "template").as_posix()
                    for path in (kit_dir / "template" / "scripts").rglob("*")
                    if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc"}
        assert expected <= listed, f"CODER-RULES.md omits {', '.join(sorted(expected - listed))}"
        return f"all {len(expected)} bundled scripts are listed among the Coder's protected kit files"

    def s67() -> str:
        project = drill_project("S67 shift signal concurrency")
        script = r"""
import sys
import time
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
import watch
signal = watch.HANDOFF / "shift-on-codex"
start = watch.HANDOFF / "start"
if sys.argv[2] == "write":
    watch.write_shift_signal("waiting", "codex")
    deadline = time.monotonic() + 8
    while not start.is_file() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert start.is_file()
    for index in range(200):
        watch.write_shift_signal(f"working sample-{index}", "codex")
        time.sleep(0.002)
else:
    start.touch()
    for _ in range(200):
        assert watch.read_shift_status("codex")[0] == 0, "False SHIFT OFF"
        time.sleep(0.002)
    assert signal.is_file()
    with patch.object(watch.Path, "open", side_effect=PermissionError) as locked:
        assert watch.read_shift_status("codex") == (1, "SHIFT OFF")
        assert locked.call_count == 3 and signal.is_file()
"""
        command = [sys.executable, "-B", "-c", script, str(project / "scripts")]
        writer = spawn_scenario(command + ["write"], cwd=project, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        signal = project / ".handoff" / "shift-on-codex"
        try:
            deadline = time.monotonic() + 8
            while not signal.is_file() and time.monotonic() < deadline:
                time.sleep(0.01)
            assert signal.is_file(), "test writer did not start"
            reader = run_sub(command + ["read"], cwd=project, timeout=15)
            output, error = writer.communicate(timeout=15)
            assert reader.returncode == writer.returncode == 0, (reader.stderr, output, error)
            assert signal.read_text(encoding="utf-8").startswith("working sample-199 ")
            signal.write_text("", encoding="utf-8")
            assert "SHIFT OFF" in drill_command(project, "watch", "status", "--tool", "codex", status=1)
            assert signal.is_file(), "an empty read deleted the shift file"
        finally:
            if writer.poll() is None:
                writer.kill()
                writer.communicate()
        return "200 concurrent writes and reads with no false off, plus locked and empty file checks"

    def s68() -> str:
        # M16-J1 (spec S52 nothing lost): every sentence of the kit 3.0.1 fixtures exists in current always-loaded
        # or detail docs after ignoring whitespace and leading '#' marks, with exactly two named differences.
        fixture_root = kit_dir / "fixtures" / "kit-3.0.1"
        fixture_paths = (
            fixture_root / "sections" / "CLAUDE.md",
            fixture_root / "template" / "docs" / "ROLES.md",
        )
        current_paths = (
            kit_dir / "sections" / "CLAUDE.md",
            kit_dir / "template" / "docs" / "ROLES.md",
            kit_dir / "template" / "docs" / "CODER-RULES.md",
            kit_dir / "template" / "docs" / "ROUTING.md",
            kit_dir / "template" / "docs" / "KIT-CARE.md",
            kit_dir / "template" / "docs" / "PUSH.md",
        )
        for p in (*fixture_paths, *current_paths):
            assert p.is_file(), f"S68 missing file: {p.relative_to(kit_dir).as_posix()}"

        def strip_heading(line: str) -> str:
            return re.sub(r"^\s*#+\s*", "", line)

        def normalize_corpus(text: str) -> str:
            cleaned = "\n".join(strip_heading(ln) for ln in text.splitlines())
            return re.sub(r"\s+", "", cleaned)

        def extract_sentences(text: str) -> list[str]:
            blocks: list[str] = []
            current: list[str] = []

            def flush() -> None:
                if current:
                    blocks.append(" ".join(current))
                    current.clear()

            for raw_line in text.splitlines():
                stripped = raw_line.strip()
                if not stripped:
                    flush()
                    continue
                if stripped.startswith(("#", "|", ">", "-", "*", "+")) or re.match(r"^\d+\.\s+", stripped):
                    flush()
                    cleaned = strip_heading(stripped)
                    cleaned = re.sub(r"^>\s*", "", cleaned)
                    cleaned = re.sub(r"^[-*+]\s+", "", cleaned)
                    cleaned = re.sub(r"^\d+\.\s+", "", cleaned)
                    if cleaned:
                        current.append(cleaned)
                    if stripped.startswith(("#", "|")):
                        flush()
                else:
                    current.append(stripped)
            flush()

            sentences: list[str] = []
            for block in blocks:
                if block.startswith("|"):
                    sentences.append(block)
                    continue
                for piece in re.split(r"(?<=[.!?])\s+", block):
                    part = piece.strip()
                    if part:
                        sentences.append(part)
            return sentences

        corpus_parts = [normalize_corpus(p.read_text(encoding="utf-8")) for p in current_paths]
        combined_corpus = "\n".join(corpus_parts)

        allowed_diff_1 = (
            'The owner\'s OK approves those commands; the Coder runs nothing else '
            '(see "Pre-approved commands" in `docs/ROLES.md`).'
        )
        allowed_diff_2 = (
            "After changing `AGENTS.md`, `docs/ROLES.md`, or `.agents/` (or after a kit upgrade), "
            "tell the owner to click **+** (New Conversation) in Antigravity's panel and type "
            "`/coder-start-shift`; don't answer anything in the old chat."
        )
        expected_diffs = {
            re.sub(r"\s+", "", allowed_diff_1): "Pre-approved commands pointer (now docs/CODER-RULES.md)",
            re.sub(r"\s+", "", allowed_diff_2): "After changing AGENTS.md sentence (now also naming docs/CODER-RULES.md)",
        }

        missing: list[str] = []
        matched_allowed: set[str] = set()
        total_checked = 0
        for fpath in fixture_paths:
            for sentence in extract_sentences(fpath.read_text(encoding="utf-8")):
                norm = re.sub(r"\s+", "", sentence)
                if not norm:
                    continue
                total_checked += 1
                if norm in combined_corpus:
                    continue
                if norm in expected_diffs:
                    matched_allowed.add(norm)
                else:
                    missing.append(f"{fpath.relative_to(fixture_root).as_posix()}: {sentence}")

        assert not missing, "S68 missing sentence(s) from kit 3.0.1 fixtures:\n" + "\n".join(f"  - {m}" for m in missing)
        assert matched_allowed == set(expected_diffs.keys()), (
            f"S68 expected exactly the 2 named differences; matched {len(matched_allowed)} of {len(expected_diffs)}"
        )
        # Verify both updated replacements exist in the new files.
        assert re.sub(r"\s+", "", allowed_diff_1.replace("docs/ROLES.md", "docs/CODER-RULES.md")) in corpus_parts[0]
        assert re.sub(
            r"\s+", "", allowed_diff_2.replace("`docs/ROLES.md`, or `.agents/`", "`docs/ROLES.md`, `docs/CODER-RULES.md`, or `.agents/`")
        ) in corpus_parts[4]
        return f"nothing lost across {total_checked} sentences of kit 3.0.1 fixtures (exactly 2 named differences verified)"

    def s69() -> str:
        # M16-J1 (spec S53 size limit): kit sections/CLAUDE.md + template/docs/ROLES.md <= 21,504 bytes (21 KB);
        # installed --quick measures kit section of CLAUDE.md + docs/ROLES.md and gives WARN (not FAIL) above 21 KB.
        claude_bytes = len((kit_dir / "sections" / "CLAUDE.md").read_bytes().replace(b"\r\n", b"\n"))
        roles_bytes = len((kit_dir / "template" / "docs" / "ROLES.md").read_bytes().replace(b"\r\n", b"\n"))
        kit_total = claude_bytes + roles_bytes
        assert kit_total <= ALWAYS_LOADED_MAX_BYTES, (
            f"S69 kit always-loaded text is {kit_total} bytes (limit {ALWAYS_LOADED_MAX_BYTES})"
        )

        proj = tmp_root / "S69 size limit"
        proj.mkdir()
        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S69 install failed: {ins.stdout} {ins.stderr}"
        st_py = str(proj / "scripts" / "selftest.py")

        q_ok = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q_ok.returncode == 0, f"S69 --quick failed: {q_ok.stdout}"
        assert "PASS: Always-loaded kit text is " in q_ok.stdout, q_ok.stdout
        assert "WARN: Always-loaded kit text" not in q_ok.stdout, q_ok.stdout

        # Adding owner text outside the kit section must not trigger the kit size WARN.
        claude_file = proj / "CLAUDE.md"
        orig_claude = claude_file.read_text(encoding="utf-8")
        claude_file.write_text("# Owner notes\n" + ("owner " * 1000) + "\n\n" + orig_claude, encoding="utf-8")
        q_owner = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q_owner.returncode == 0 and "WARN: Always-loaded kit text" not in q_owner.stdout, q_owner.stdout

        # Growing the kit section past 21,504 bytes gives WARN (exit 0, not FAIL).
        bloated = orig_claude.replace(
            "<!-- antigravity-kit:end -->",
            "Extra kit line: " + ("x" * 2000) + "\n<!-- antigravity-kit:end -->",
        )
        claude_file.write_text(bloated, encoding="utf-8")
        q_warn = run_sub([sys.executable, st_py, "--quick"], env=env_tested)
        assert q_warn.returncode == 0, f"S69 over-limit --quick should WARN (exit 0), not FAIL: {q_warn.stdout}"
        assert "WARN: Always-loaded kit text is " in q_warn.stdout and "21 KB" in q_warn.stdout, q_warn.stdout
        return f"always-loaded kit text is {kit_total} bytes (<= {ALWAYS_LOADED_MAX_BYTES}); --quick WARNs (not FAILs) above 21 KB"

    def s70() -> str:
        # M16-J1 (spec S54 pointers): every docs/<NAME>.md named in CLAUDE.md, AGENTS.md, ROLES.md, and
        # .agents/skills/*/SKILL.md resolves to an installed kit/starter doc (or known project doc);
        # CODER-RULES.md, ROUTING.md, KIT-CARE.md, and PUSH.md are all in template/docs/ and named in sections/CLAUDE.md.
        template_docs = {p.name for p in (kit_dir / "template" / "docs").glob("*.md") if p.is_file()}
        starter_docs = {p.name for p in (kit_dir / "starters" / "docs").glob("*.md") if p.is_file()}
        project_docs = {"ISSUES.md", "DESIGN.md"}
        valid_docs = template_docs | starter_docs | project_docs

        checked_files = [
            kit_dir / "sections" / "CLAUDE.md",
            kit_dir / "sections" / "AGENTS.md",
            kit_dir / "template" / "docs" / "ROLES.md",
            *sorted((kit_dir / "template" / ".agents" / "skills").glob("*/SKILL.md")),
        ]
        bad_refs: list[str] = []
        ref_count = 0
        for fpath in checked_files:
            assert fpath.is_file(), f"S70 missing file: {fpath}"
            txt = fpath.read_text(encoding="utf-8")
            for name in sorted(set(re.findall(r"\bdocs/([A-Za-z0-9_-]+\.md)\b", txt))):
                ref_count += 1
                if name not in valid_docs:
                    bad_refs.append(f"{fpath.relative_to(kit_dir).as_posix()} -> docs/{name}")
        assert not bad_refs, f"S70 unknown docs/<NAME>.md reference(s): {bad_refs}"

        claude_text = (kit_dir / "sections" / "CLAUDE.md").read_text(encoding="utf-8")
        for detail_doc in ("CODER-RULES.md", "ROUTING.md", "KIT-CARE.md", "PUSH.md"):
            assert detail_doc in template_docs, f"S70 missing template/docs/{detail_doc}"
            assert f"docs/{detail_doc}" in claude_text, f"S70 sections/CLAUDE.md does not name docs/{detail_doc}"
        return f"all {ref_count} docs/<NAME>.md pointer(s) verified and all 4 detail docs named in sections/CLAUDE.md"

    def s71() -> str:
        # M16-J3: Claude's usage reading in the VS Code panel (background probe with fake claude.exe only).
        proj = tmp_root / "S71 claude usage probe"
        proj.mkdir()
        ins = run_sub([sys.executable, install_py, str(proj), "--skip-venv"], env=env_tested)
        assert ins.returncode == 0, f"S71 install failed: {ins.stdout} {ins.stderr}"

        lim_py = proj / "scripts" / "limits.py"
        st_py = proj / "scripts" / "selftest.py"
        probe_dir = proj / ".tools" / "usage-probe"
        lock_file = proj / ".handoff" / "limits-claude.lock"
        claude_file = proj / ".handoff" / "limits-claude.json"
        fake_home = tmp_root / "S71 fake home"
        fake_home.mkdir()
        env_s71 = {**env_tested, "USERPROFILE": str(fake_home), "HOME": str(fake_home)}

        # (a) Missing claude.exe -> unknown with new reason text; neither probe dir nor lock file created.
        missing_out = run_sub([sys.executable, "-B", str(lim_py), "show"], cwd=proj, env=env_s71)
        assert missing_out.returncode == 0, f"S71(a) missing exe failed: {missing_out.stdout} {missing_out.stderr}"
        assert "Claude Pro: unknown (no reading (Claude Code's program not found or not signed in))" in missing_out.stdout, (
            f"S71(a) unexpected missing-exe output: {missing_out.stdout!r}"
        )
        assert not probe_dir.exists() and not lock_file.exists(), (
            "S71(a) missing claude.exe unexpectedly created probe dir or lock file"
        )

        # (b) Create two fake extension folders (2.9.0 and 2.10.0) so version-based sorting is verified.
        ext_root = fake_home / ".vscode" / "extensions"
        old_exe = ext_root / "anthropic.claude-code-2.9.0-win32-x64" / "resources" / "native-binary" / "claude.exe"
        new_exe = ext_root / "anthropic.claude-code-2.10.0-win32-x64" / "resources" / "native-binary" / "claude.exe"
        for exe_p in (old_exe, new_exe):
            exe_p.parent.mkdir(parents=True, exist_ok=True)
            exe_p.write_bytes(b"fake-exe-placeholder")

        # Fake Claude script (never calls real claude.exe); logs outside .tools/usage-probe/ so probe dir stays empty.
        fake_claude_py = tmp_root / "S71_fake_claude.py"
        probe_log = tmp_root / "S71_probe_calls.jsonl"
        hang_pids_file = tmp_root / "S71_hang_pids.json"
        fake_claude_py.write_text(
            r'''import json, os, subprocess, sys, time

log_path = os.environ["FAKE_CLAUDE_LOG"]
mode = os.environ.get("FAKE_CLAUDE_MODE", "normal")
stdin_data = sys.stdin.read() if not sys.stdin.isatty() else ""
with open(log_path, "a", encoding="utf-8") as f:
    f.write(json.dumps({
        "argv": sys.argv[1:],
        "cwd": os.getcwd(),
        "stdin": stdin_data,
        "mode": mode,
        "ts": time.time(),
    }) + "\n")

secret_first_line = {
    "type": "system",
    "subtype": "init",
    "cwd": "C:\\Users\\SecretProbeUser\\Desktop\\private-project",
    "claude_code_version": "2.10.0",
}
print(json.dumps(secret_first_line), flush=True)
sys.stderr.write("debug: C:\\Users\\SecretProbeUser\\stderr-secret\n")
sys.stderr.flush()

f1 = int(os.environ.get("FAKE_RESET_5H", str(int(time.time()) + 3600)))
f2 = int(os.environ.get("FAKE_RESET_7D", str(int(time.time()) + 86400)))

if mode == "normal":
    print(json.dumps({
        "type": "rate_limit_event",
        "rate_limit_info": {
            "status": "allowed_warning",
            "isUsingOverage": False,
            "unifiedWindows": {
                "five_hour": {"utilization": 0.08, "resetsAt": f1, "status": "allowed"},
                "seven_day": {"utilization": 0.89, "resetsAt": f2, "status": "allowed_warning"},
            },
        },
    }), flush=True)
    print(json.dumps({"type": "result", "result": "OK"}), flush=True)
elif mode == "slow_normal":
    time.sleep(0.9)
    print(json.dumps({
        "type": "rate_limit_event",
        "rate_limit_info": {
            "isUsingOverage": False,
            "unifiedWindows": {
                "five_hour": {"utilization": 0.08, "resetsAt": f1},
                "seven_day": {"utilization": 0.89, "resetsAt": f2},
            },
        },
    }), flush=True)
elif mode == "seven_day_only":
    print(json.dumps({
        "type": "rate_limit_event",
        "rate_limit_info": {
            "isUsingOverage": False,
            "unifiedWindows": {
                "seven_day": {"utilization": 0.42, "resetsAt": f2},
            },
        },
    }), flush=True)
elif mode == "no_event":
    print(json.dumps({"type": "assistant", "message": "OK"}), flush=True)
elif mode == "changed_no_unified":
    print(json.dumps({
        "type": "rate_limit_event",
        "rate_limit_info": {"status": "allowed", "percent": 50},
    }), flush=True)
elif mode == "changed_no_numbers":
    print(json.dumps({
        "type": "rate_limit_event",
        "rate_limit_info": {"unifiedWindows": {"five_hour": {"utilization": "high"}}},
    }), flush=True)
elif mode == "bad_json":
    print("{broken json line C:\\Users\\SecretProbeUser\\oops", flush=True)
    sys.exit(1)
elif mode == "overage":
    print(json.dumps({
        "type": "rate_limit_event",
        "rate_limit_info": {
            "isUsingOverage": True,
            "unifiedWindows": {
                "five_hour": {"utilization": 1.0, "resetsAt": f1},
                "seven_day": {"utilization": 0.70, "resetsAt": f2},
            },
        },
    }), flush=True)
elif mode == "hang":
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(15)"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
    )
    with open(os.environ["FAKE_HANG_PIDS"], "w", encoding="utf-8") as pf:
        json.dump({"parent": os.getpid(), "child": child.pid}, pf)
    time.sleep(15)
''',
            encoding="utf-8",
        )

        # Harness runs all single-process cases against the installed limits.py with fake_claude_py.
        harness = r'''
import contextlib, io, json, os, subprocess, sys, threading, time
from datetime import date
from pathlib import Path

scripts_dir = Path(sys.argv[1])
proj = scripts_dir.parent
fake_claude_py = Path(sys.argv[2])
probe_log = Path(sys.argv[3])
expected_exe = Path(sys.argv[4])
hang_pids_file = Path(sys.argv[5])
st_py = proj / "scripts" / "selftest.py"

sys.path.insert(0, str(scripts_dir))
import limits

# 1. Verify find_claude_exe picks 2.10.0 over 2.9.0 and command args match spec exactly.
found = limits.find_claude_exe()
assert found == expected_exe, f"expected {expected_exe}, got {found}"
expected_args = [
    "-p", "OK", "--model", "haiku", "--output-format", "stream-json", "--verbose",
    "--max-turns", "1", "--setting-sources", "project", "--no-session-persistence",
    "--system-prompt", "Reply with OK.", "--tools", "", "--strict-mcp-config",
    "--disable-slash-commands",
]
assert limits._claude_probe_command(found) == [str(found), *expected_args], limits._claude_probe_command(found)
assert limits.CLAUDE_PROBE_MAX_AGE_SECONDS == 600.0
assert limits.READ_TIMEOUT_SECONDS == 30.0

# Patch only the launched command so real Popen, cwd, CREATE_NO_WINDOW, DEVNULL, lock, and parsing run.
limits._claude_probe_command = lambda exe: [sys.executable, str(fake_claude_py), *limits.CLAUDE_PROBE_ARGS]

def call_count() -> int:
    if not probe_log.is_file():
        return 0
    return len([ln for ln in probe_log.read_text(encoding="utf-8").splitlines() if ln.strip()])

def last_call() -> dict:
    lines = [ln for ln in probe_log.read_text(encoding="utf-8").splitlines() if ln.strip()]
    return json.loads(lines[-1])

def run_cmd(fn, *args, **kwargs):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = fn(*args, **kwargs)
    return rc, buf.getvalue()

now = time.time()
today = date.today()
r5h = int(now) + 3600
r7d = int(now) + 86400
os.environ["FAKE_CLAUDE_LOG"] = str(probe_log)
os.environ["FAKE_HANG_PIDS"] = str(hang_pids_file)
os.environ["FAKE_RESET_5H"] = str(r5h)
os.environ["FAKE_RESET_7D"] = str(r7d)

# 2. Normal event: both windows saved, exact flags, cwd = .tools/usage-probe (empty), no secret path leaked.
os.environ["FAKE_CLAUDE_MODE"] = "normal"
rc, out = run_cmd(limits.cmd_show, now, today)
assert rc == 0 and "Claude Pro: 5h 8%, week 89%" in out, out
assert call_count() == 1
call1 = last_call()
assert call1["argv"] == expected_args, call1["argv"]
assert Path(call1["cwd"]).resolve() == limits.CLAUDE_PROBE_DIR.resolve(), call1["cwd"]
assert call1["stdin"] == "", call1["stdin"]
assert limits.CLAUDE_PROBE_DIR.is_dir() and list(limits.CLAUDE_PROBE_DIR.iterdir()) == []
assert not limits.LIMITS_CLAUDE_LOCK_PATH.exists()
saved = json.loads(limits.LIMITS_CLAUDE_PATH.read_text(encoding="utf-8"))
assert saved["source"] == "probe"
assert saved["five_hour"] == {"used_percentage": 8.0, "resets_at": r5h}
assert saved["seven_day"] == {"used_percentage": 89.0, "resets_at": r7d}
assert "SecretProbeUser" not in out
for hp in (proj / ".handoff").rglob("*"):
    if hp.is_file():
        assert "SecretProbeUser" not in hp.read_text(encoding="utf-8", errors="ignore"), hp

# 3. Fresh saved reading (< 10 min) -> no probe run.
rc, out = run_cmd(limits.cmd_show, now + 599.0, today)
assert rc == 0 and "Claude Pro: 5h 8%, week 89%" in out and call_count() == 1

# 4. Saved reading at 96% before reset (even when > 10 min old) -> no probe run, saved reading used.
limits._write_json_safe(limits.LIMITS_CLAUDE_PATH, {
    "saved_at": int(now) - 3600,
    "source": "probe",
    "five_hour": {"used_percentage": 96.0, "resets_at": r5h},
    "seven_day": {"used_percentage": 30.0, "resets_at": r7d},
})
rc, out = run_cmd(limits.cmd_show, now, today)
assert rc == 0 and "5h 96%" in out and "AT LIMIT >=95%" in out and call_count() == 1, out
rc_p, out_p = run_cmd(limits.cmd_role, "planner", None, now, today)
assert rc_p == 0 and "MODEL: Gemini 4 Neon" in out_p and call_count() == 1, out_p

# 5. Only seven_day -> 5h unknown, week 42%, no format warning.
limits.LIMITS_CLAUDE_PATH.unlink()
os.environ["FAKE_CLAUDE_MODE"] = "seven_day_only"
rc, out = run_cmd(limits.cmd_show, now, today)
assert rc == 0 and "Claude Pro: 5h unknown, week 42%" in out, out
assert limits.CLAUDE_FORMAT_WARN not in out and call_count() == 2
saved_7d = json.loads(limits.LIMITS_CLAUDE_PATH.read_text(encoding="utf-8"))
assert "five_hour" not in saved_7d and saved_7d["seven_day"]["used_percentage"] == 42.0

# 6. No rate_limit_event -> unknown, no crash, no leak.
limits.LIMITS_CLAUDE_PATH.unlink()
os.environ["FAKE_CLAUDE_MODE"] = "no_event"
rc, out = run_cmd(limits.cmd_show, now, today)
assert rc == 0 and "Claude Pro: unknown (no reading (Claude Code's program not found or not signed in))" in out, out
assert "SecretProbeUser" not in out and call_count() == 3

# 7. Changed layout (no unifiedWindows and no numbers) -> unknown + WARN once + --quick WARN.
limits.LIMITS_CLAUDE_PATH.unlink(missing_ok=True)
os.environ["FAKE_CLAUDE_MODE"] = "changed_no_unified"
rc, out = run_cmd(limits.cmd_show, now, today)
assert rc == 0 and "Claude Pro: unknown" in out and out.count(limits.CLAUDE_FORMAT_WARN) == 1, out
quick = subprocess.run([sys.executable, str(st_py), "--quick"], capture_output=True, text=True, check=False)
assert quick.returncode == 0 and "WARN: Claude's usage reading changed format; tell Claude Code" in quick.stdout, quick.stdout

limits.LIMITS_CLAUDE_PATH.unlink(missing_ok=True)
os.environ["FAKE_CLAUDE_MODE"] = "changed_no_numbers"
rc, out = run_cmd(limits.cmd_role, "planner", None, now, today)
assert rc == 0 and "MODEL: Opus 5.5" in out and out.count(limits.CLAUDE_FORMAT_WARN) == 1, out

# 8. Bad JSON -> unknown, no crash, no leak.
limits.LIMITS_CLAUDE_PATH.unlink(missing_ok=True)
os.environ["FAKE_CLAUDE_MODE"] = "bad_json"
rc, out = run_cmd(limits.cmd_show, now, today)
assert rc == 0 and "Claude Pro: unknown" in out and "SecretProbeUser" not in out, out

# 9. Hang -> killed at timeout (parent + grandchild), unknown.
limits.LIMITS_CLAUDE_PATH.unlink(missing_ok=True)
os.environ["FAKE_CLAUDE_MODE"] = "hang"
orig_timeout = limits.READ_TIMEOUT_SECONDS
limits.READ_TIMEOUT_SECONDS = 1.0
try:
    t0 = time.monotonic()
    rc, out = run_cmd(limits.cmd_show, now, today)
    elapsed = time.monotonic() - t0
finally:
    limits.READ_TIMEOUT_SECONDS = orig_timeout
assert rc == 0 and "Claude Pro: unknown (Claude usage check timed out after 30s)" in out, out
assert elapsed < 8.0, f"hang took too long: {elapsed:.2f}s"
pids = json.loads(hang_pids_file.read_text(encoding="utf-8"))
time.sleep(0.2)
if os.name == "nt":
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    k32.GetExitCodeProcess.restype = ctypes.c_int
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    k32.CloseHandle.restype = ctypes.c_int
    for role_name, pid in pids.items():
        h = k32.OpenProcess(0x1000, 0, int(pid))
        if h:
            try:
                code = ctypes.c_uint32(0)
                if k32.GetExitCodeProcess(h, ctypes.byref(code)):
                    assert code.value != 259, f"hung {role_name} process {pid} still alive"
            finally:
                k32.CloseHandle(h)

# 10. isUsingOverage: true -> WARN in show & <role>, no further probe until reset; probe allowed after reset.
limits.LIMITS_CLAUDE_PATH.unlink(missing_ok=True)
os.environ["FAKE_CLAUDE_MODE"] = "overage"
before_ov = call_count()
rc, out = run_cmd(limits.cmd_show, now, today)
assert rc == 0 and out.count(limits.CLAUDE_OVERAGE_WARN) == 1 and call_count() == before_ov + 1, out
saved_ov = json.loads(limits.LIMITS_CLAUDE_PATH.read_text(encoding="utf-8"))
saved_ov["saved_at"] = int(now) - 1800  # 30 min old, still before reset
limits._write_json_safe(limits.LIMITS_CLAUDE_PATH, saved_ov)
for cmd_out in (
    run_cmd(limits.cmd_show, now, today)[1],
    run_cmd(limits.cmd_role, "planner", None, now, today)[1],
    run_cmd(limits.cmd_role, "builder-core", None, now, today)[1],
):
    assert cmd_out.count(limits.CLAUDE_OVERAGE_WARN) == 1, cmd_out
assert call_count() == before_ov + 1, "overage triggered an extra probe before reset"

os.environ["FAKE_CLAUDE_MODE"] = "normal"
os.environ["FAKE_RESET_5H"] = str(r7d + 3660)
os.environ["FAKE_RESET_7D"] = str(r7d + 86460)
rc, out = run_cmd(limits.cmd_show, r7d + 60.0, today)
os.environ["FAKE_RESET_5H"] = str(r5h)
os.environ["FAKE_RESET_7D"] = str(r7d)
assert rc == 0 and "Claude Pro: 5h 8%, week 89%" in out and limits.CLAUDE_OVERAGE_WARN not in out, out
assert call_count() == before_ov + 2, "probe did not resume after overage resets passed"

# 11. Newer status-line wins over older probe, and newer probe wins over older status-line; read_only never probes.
limits._write_json_safe(limits.LIMITS_CLAUDE_PATH, {
    "saved_at": int(now) + 30,
    "five_hour": {"used_percentage": 11.0, "resets_at": r5h},
    "seven_day": {"used_percentage": 22.0, "resets_at": r7d},
})
c_prec = call_count()
rc, out = run_cmd(limits.cmd_show, now + 60.0, today)
assert rc == 0 and "Claude Pro: 5h 11%, week 22%" in out and call_count() == c_prec, out
# Stale status-line (> 10 min old) loses to newer probe:
limits._write_json_safe(limits.LIMITS_CLAUDE_PATH, {
    "saved_at": int(now) - 700,
    "five_hour": {"used_percentage": 11.0, "resets_at": r5h},
    "seven_day": {"used_percentage": 22.0, "resets_at": r7d},
})
rc, out = run_cmd(limits.cmd_show, now, today)
assert rc == 0 and "Claude Pro: 5h 8%, week 89%" in out and call_count() == c_prec + 1, out

# Status-line arriving while probe is running wins over older probe:
limits.LIMITS_CLAUDE_PATH.unlink()
os.environ["FAKE_CLAUDE_MODE"] = "slow_normal"
def write_mid_probe():
    time.sleep(0.3)
    limits._write_json_safe(limits.LIMITS_CLAUDE_PATH, {
        "saved_at": int(now) + 5,
        "five_hour": {"used_percentage": 17.0, "resets_at": r5h},
        "seven_day": {"used_percentage": 23.0, "resets_at": r7d},
    })
t_sl = threading.Thread(target=write_mid_probe, daemon=True)
t_sl.start()
rc, out = run_cmd(limits.cmd_show, now, today)
t_sl.join(timeout=5)
assert rc == 0 and "Claude Pro: 5h 17%, week 23%" in out, out

# Stale lock (> 60s) is cleared and replaced; read_only=True never probes.
limits.LIMITS_CLAUDE_PATH.unlink()
limits.LIMITS_CLAUDE_LOCK_PATH.write_text("0\n", encoding="utf-8")
stale_ts = time.time() - 90.0
os.utime(limits.LIMITS_CLAUDE_LOCK_PATH, (stale_ts, stale_ts))
c_stale = call_count()
os.environ["FAKE_CLAUDE_MODE"] = "normal"
rc, out = run_cmd(limits.cmd_show, now, today)
assert rc == 0 and "Claude Pro: 5h 8%, week 89%" in out and call_count() == c_stale + 1, out
assert not limits.LIMITS_CLAUDE_LOCK_PATH.exists()

limits.LIMITS_CLAUDE_PATH.unlink()
c_ro = call_count()
st_ro, ch_ro, _ = limits.choose_role("planner", None, now, today, read_only=True)
assert st_ro == 0 and ch_ro and call_count() == c_ro, "read_only=True ran a Claude probe"
assert limits.CLAUDE_PROBE_DIR.is_dir() and list(limits.CLAUDE_PROBE_DIR.iterdir()) == []
print("S71 single-process checks OK")
'''
        res_single = run_sub(
            [sys.executable, "-B", "-c", harness, str(proj / "scripts"), str(fake_claude_py), str(probe_log), str(new_exe), str(hang_pids_file)],
            cwd=proj,
            env=env_s71,
            timeout=60,
        )
        assert res_single.returncode == 0 and "S71 single-process checks OK" in res_single.stdout, (
            f"S71 single-process checks failed: rc={res_single.returncode}\nout={res_single.stdout!r}\nerr={res_single.stderr!r}"
        )

        # (c) Lock concurrency test: two real processes start at once -> only one probe runs, both get the reading.
        claude_file.unlink(missing_ok=True)
        lock_file.unlink(missing_ok=True)
        probe_log.unlink(missing_ok=True)
        now_conc = int(time.time())
        conc_env = {
            **env_s71,
            "FAKE_CLAUDE_LOG": str(probe_log),
            "FAKE_CLAUDE_MODE": "slow_normal",
            "FAKE_RESET_5H": str(now_conc + 3600),
            "FAKE_RESET_7D": str(now_conc + 86400),
        }
        conc_driver = r'''
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import limits
limits._claude_probe_command = lambda exe: [sys.executable, sys.argv[2], *limits.CLAUDE_PROBE_ARGS]
raise SystemExit(limits.main(["show"]))
'''
        conc_cmd = [sys.executable, "-B", "-c", conc_driver, str(proj / "scripts"), str(fake_claude_py)]
        p1 = spawn_scenario(conc_cmd, cwd=proj, env=conc_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        p2 = spawn_scenario(conc_cmd, cwd=proj, env=conc_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            o1, e1 = p1.communicate(timeout=20)
            o2, e2 = p2.communicate(timeout=20)
        finally:
            for p in (p1, p2):
                if p.poll() is None:
                    p.kill()
                    p.communicate()
        assert p1.returncode == 0 and p2.returncode == 0, (p1.returncode, o1, e1, p2.returncode, o2, e2)
        assert "Claude Pro: 5h 8%, week 89%" in o1 and "Claude Pro: 5h 8%, week 89%" in o2, (o1, o2)
        conc_calls = [ln for ln in probe_log.read_text(encoding="utf-8").splitlines() if ln.strip()]
        assert len(conc_calls) == 1, f"S71 concurrent lock allowed {len(conc_calls)} probes instead of 1"
        assert not lock_file.exists(), "S71 lock file was left behind after concurrent probes"
        assert probe_dir.is_dir() and list(probe_dir.iterdir()) == [], "S71 probe dir was not empty"

        return (
            "Claude probe verified: newest extension (2.10.0), exact options, 10-min cache, 96% & overage money guards, "
            "concurrent & stale lock, partial/missing/changed-format/bad-JSON/hang (process tree killed), privacy, empty probe folder"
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
    check("S41", s41)
    check("S42", s42)
    check("S43", s43)
    check("S44", s44)
    check("S45", s45)
    check("S46", s46)
    check("S47", s47)
    check("S48", s48)
    check("S49", s49)
    check("S50", s50)
    check("S51", s51)
    for number, drill in enumerate((
        s52, s53, s54, s55, s56, s57, s58, s59, s60, s61, s62, s63, s64, s65, s66, s67, s68, s69, s70, s71,
    ), start=52):
        check(f"S{number}", drill)

    exit_code = rep.finish()
    if exit_code == 0:
        safe_rmtree(tmp_root, ".scenario-tmp")
    else:
        if failed_scenarios:
            print(f"Failed scenarios: {', '.join(failed_scenarios)}")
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
    group.add_argument("--scenarios", action="store_true", help="Run the kit test scenarios (kit folder only)")
    group.add_argument("--keys-and-data", action="store_true", help="Update the local keys and data inventory")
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
    if args.keys_and_data:
        return update_keys_and_data(project_dir)
    return run_coder(project_dir)


if __name__ == "__main__":
    raise SystemExit(main())
