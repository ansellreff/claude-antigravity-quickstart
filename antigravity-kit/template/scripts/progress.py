"""Show project progress in a read-only window on this PC."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from datetime import datetime
import hashlib
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from tempfile import NamedTemporaryFile
import threading
import time

old_bytecode = sys.dont_write_bytecode
try:
    sys.dont_write_bytecode = True
    import health
    import limits
    import modelcheck
    import watch
    import workmode
finally:
    sys.dont_write_bytecode = old_bytecode


ROOT = Path(__file__).resolve().parents[1]
HANDOFF = ROOT / ".handoff"
BOARD = ROOT / "docs" / "milestones" / "README.md"
STATE = HANDOFF / "progress-window.json"
PROFILE = ROOT / ".tools" / "progress-window-profile"
HOST = "127.0.0.1"
PORTS = range(8760, 8800)
IDLE_SECONDS = 15 * 60
HEARTBEAT_INTERVAL = 2.0
HEARTBEAT_MAX_AGE = 10.0
RUNS_LOG_LIMIT = 200
EDGE_PROFILE_FLAGS = (
    "--disable-component-update",
    "--disable-background-networking",
    "--disable-sync",
    "--disable-extensions",
    "--disable-default-apps",
    "--disable-edgeupdater",
    "--disable-component-extensions-with-background-pages",
    "--disable-domain-reliability",
    "--disable-client-side-phishing-detection",
    "--disable-features=OptimizationHints,MediaRouter,LensOverlay,EdgeCollections,msEdgeSidebarV2",
    "--disk-cache-size=10485760",
    "--media-cache-size=1048576",
)
TOOLS = {"claude": "Claude Code", **watch.TOOL_LABELS}
JOB_RE = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*")
FIX_RE = re.compile(r"-F[0-9]+$", re.I)
VERDICTS = {"approved": "Approved", "done": "Done", "fix needed": "Fix needed"}


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return ""


def _mtime(path: Path) -> float | None:
    try:
        return path.stat().st_mtime if path.is_file() else None
    except OSError:
        return None


def _private_words() -> list[str]:
    words = []
    for line in _text(ROOT / ".antigravity-kit" / "private-words.txt").splitlines():
        word = line.strip()
        if word and not word.startswith("#"):
            words.append(word)
    return sorted(set(words), key=len, reverse=True)


def _public_text(text: str, *, limit: int = 180) -> str:
    """Only show labels, without account identifiers, links, or filesystem addresses."""
    text = re.sub(r"\[([^\]\r\n]+)\]\((?:[^()\r\n]|\([^()\r\n]*\))*\)", r"\1", text)
    text = re.sub(r"(?i)(?:[a-z]:[\\/]|\\\\)[^\r\n`|<>]*", "", text)
    text = re.sub(r"https?://\S+", "", text, flags=re.I)
    text = re.sub(r"(?<![\w/.])/(?!/)[\w.-]+/[\w./-]*(?:[ \t][\w.-]+(?=[\\/]))*", "", text)
    text = re.sub(r"\bmailto:[^\s<>()\[\]]+|[\w.!#$%&'*+/=?^`{|}~-]+@[\w-]+(?:\.[\w-]+)+", "", text, flags=re.I)
    names = {os.environ.get(name, "") for name in ("USERNAME", "USER", "LOGNAME")}
    try:
        names.add(Path.home().name)
    except RuntimeError:
        pass
    for name in sorted(names - {""}, key=len, reverse=True):
        text = re.sub(rf"(?<![^\W_]){re.escape(name)}(?![^\W_])", "", text, flags=re.I)
    for word in _private_words():
        text = re.sub(re.escape(word), "", text, flags=re.I)
    return " ".join(text.replace("**", "").replace("`", "").split())[:limit]


def _relative_name(value: str) -> str | None:
    path = Path(value)
    if path.anchor or not path.parts or ".." in path.parts or ":" in value or "\\" in value:
        return None
    return value if _public_text(value) == value else None


def _clock(stamp: float | None) -> str | None:
    return datetime.fromtimestamp(stamp).strftime("%H:%M") if stamp is not None else None


def _date(stamp: float) -> str:
    local = datetime.fromtimestamp(stamp)
    return f"{local:%A}, {local.day} {local:%b %Y}"


def _minutes(start: float | None, end: float | None) -> int | None:
    if start is None or end is None:
        return None
    return max(0, int((end - start) // 60))


def _table_row(line: str) -> list[str]:
    line = line.strip().removeprefix(">").strip()
    return [cell.strip() for cell in line.strip("|").split("|")] if line.startswith("|") else []


def _board_now() -> tuple[str | None, str | None, str | None]:
    match = re.search(r"^## Now[ \t]*\n(.*?)(?=^## |\Z)", _text(BOARD), re.M | re.S)
    if not match:
        return None, None, None
    cells = {}
    for line in match[1].splitlines():
        row = _table_row(line)
        if len(row) >= 2:
            cells[row[0].strip("*").lower()] = row[1]
    milestone = re.search(r"\bM\d+\b", cells.get("milestone", ""))
    job = re.search(r"\bM\d+-J\d+(?:-F\d+)?\b|\bC\d+\b", cells.get("job", ""))
    assigned = re.search(r"Claude Code|Antigravity|Codex", cells.get("who has the ball", ""), re.I)
    tool = next((key for key, name in TOOLS.items() if assigned and assigned[0].lower() == name.lower()), None)
    return milestone[0] if milestone else None, job[0] if job else None, tool


def _milestone(code: str | None) -> tuple[str | None, list[dict]]:
    if code is None:
        return None, []
    path = next(iter(sorted(BOARD.parent.glob(f"{code}-*.md"))), None)
    if path is None:
        return code, []
    text = _text(path)
    heading = next((line[2:] for line in text.splitlines() if line.startswith("# ")), code)
    rows = []
    columns: dict[str, int] = {}
    for line in text.splitlines():
        row = _table_row(line)
        labels = [cell.strip("*").lower() for cell in row]
        if "status" in labels and any(value in labels for value in ("step", "job", "job number")):
            columns = {label: index for index, label in enumerate(labels)}
            continue
        if not columns:
            continue
        if not row:
            break
        if len(row) <= max(columns.values()):
            continue
        job = row[columns.get("step", columns.get("job", columns.get("job number", 0)))].strip("*`")
        if not JOB_RE.fullmatch(job) or FIX_RE.search(job) or job.casefold() in ("job", "step"):
            continue
        status = row[columns["status"]].strip("*")
        summary = next((row[columns[key]] for key in ("what it does", "work", "task") if key in columns), job)
        verdict = next((label for key, label in VERDICTS.items() if re.match(rf"{key}\b", status, re.I)), None)
        rows.append({
            "job": job, "name": _public_text(summary) or job, "verdict": verdict,
            "status": _public_text(status, limit=80) or "Waiting",
            "waiting": status.lower().startswith(("waiting", "ready", "planned")),
        })
    return _public_text(heading) or code, rows


def _verdict(path: Path) -> str | None:
    for line in _text(path).splitlines()[:40]:
        value = line.strip().replace("**", "")
        match = re.match(r"(?i)(?:verdict:\s*)?(approved|done|fix needed)\b", value)
        if match:
            return VERDICTS[match[1].lower()]
    return None


def _verdict_line(path: Path) -> str | None:
    lines = _text(path).splitlines()[:40]
    for line in lines:
        cleaned = line.strip().replace("**", "")
        if re.match(r"(?i)(?:verdict:\s*|#\s*review\b.*\b)(approved|done|fix needed)\b", cleaned) or re.match(
            r"(?i)(?:verdict:\s*)?(approved|done|fix needed)\b", cleaned
        ):
            shown = _public_text(line, limit=200)
            if shown:
                return shown
    return None


def _what_i_made(path: Path) -> str | None:
    in_section = False
    for line in _text(path).splitlines():
        stripped = line.strip()
        if not in_section:
            if re.match(r"(?i)^#{1,4}\s+what\s+i\s+made\b", stripped):
                in_section = True
            continue
        if stripped.startswith("#"):
            break
        if not stripped:
            continue
        stripped = re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", stripped)
        shown = _public_text(stripped, limit=200)
        if shown:
            return shown
    return None


def _job_files(job: str) -> dict:
    ready = HANDOFF / "ready" / f"{job}.ready"
    taken = ready.with_suffix(".taken")
    baton = taken if taken.is_file() else ready
    info = watch.parse_baton_file(baton)
    role = info["role"]
    report = HANDOFF / f"{job}{watch.ROLE_HANDOFF_SUFFIX.get(role, '-report.md')}"
    review = HANDOFF / f"{job}-review.md"
    return {
        "tool": info["tool"] if info["readable"] else None, "choice": info["model"],
        "ready": _mtime(ready), "taken": _mtime(taken), "report": _mtime(report), "review": _mtime(review),
        "mark": _mtime(HANDOFF / f"{job}-review.started"), "verdict": _verdict(review),
        "role": role if info["has_role_line"] else None,
        "report_path": report, "review_path": review,
    }


def _finished(rows: list[dict]) -> list[dict]:
    reports = []
    for row in rows:
        job = row["job"]
        files = _job_files(job)
        fixes = sorted({
            match[1] for path in HANDOFF.glob(f"{job}-F*-*.md")
            if (match := re.match(rf"{re.escape(job)}-F(\d+)-(?:report|review)\.md$", path.name, re.I))
        }, key=int)
        latest = _job_files(f"{job}-F{fixes[-1]}") if fixes else files
        verdict = row["verdict"] or latest["verdict"] or files["verdict"]
        if verdict is None and files["review"] is None:
            continue
        reports.append({
            "job": job, "name": row["name"], "verdict": verdict or "Reviewed", "fixes": len(fixes),
            "built": _minutes(files["taken"], files["report"]), "reviewed": _minutes(files["report"], files["review"]),
            "start": files["taken"], "end": latest["review"] or files["review"], "reported": files["report"],
        })
    return sorted(reports, key=lambda item: item["end"] or item["reported"] or 0, reverse=True)


def _changed(job: str, role: str | None) -> list[dict]:
    before = watch.load_snapshot(watch._snapshot_path_for(job, role))
    if before is None and role is not None:
        before = watch.load_snapshot(watch._snapshot_path_for(job, None))
    if before is None:
        return []
    after = watch.take_snapshot(ROOT)
    result = []
    for name in sorted(set(before) | set(after)):
        if before.get(name) == after.get(name):
            continue
        rel = _relative_name(name)
        if rel:
            action = "Added" if name not in before else "Deleted" if name not in after else "Changed"
            result.append({"file": rel, "action": action})
    return result


def _tool_signals() -> dict[str, float | None]:
    return {tool: health._tool_mtime(tool) for tool in TOOLS}


def _model(tool: str | None, assigned: str | None = None) -> str | None:
    if tool in ("codex", "antigravity"):
        value, _ = modelcheck.current_model(tool)
        if value:
            return value
    if assigned:
        value = modelcheck.choice_label(assigned)
        return value[1] if value is not None else None
    return None


def _usage(tool: str, now: float) -> list[dict]:
    try:
        if tool == "claude":
            record = limits.read_claude_limits(now)
        else:
            saved = limits._load_json_dict(health.USAGE_PATHS[tool]) or {}
            read = limits._parse_codex_cache_dict if tool == "codex" else limits._parse_google_cache_dict
            record = read(saved, now)
    except (OSError, ValueError, OverflowError):
        return []
    windows = record["windows"]
    result = []
    for title, keys in (("5 hours", ("five_hour",)), ("Week", ("weekly", "seven_day"))):
        window = next((windows[key] for key in keys if key in windows), None)
        if window and math.isfinite(window["used"]):
            reset = window["resets_at"]
            try:
                reset_text = f"{datetime.fromtimestamp(reset):%d %b %H:%M}" if reset is not None else None
            except (OSError, ValueError, OverflowError):
                reset_text = None
            result.append({"label": title, "used": round(min(100, max(0, window["used"]))), "reset": reset_text})
    return result


def _stopped_reason(tool: str, pauses: list, now: float) -> str | None:
    expected = (
        r"(?:Claude Pro|Google AI Pro|ChatGPT Plus) (?:is (?:paused or off|signed out|off)"
        r"|usage at 100%, (?:reset time unavailable|back at \d{2} [A-Za-z]{3} \d{2}:\d{2}))"
    )
    for pause in pauses:
        if pause.plan == health.PLANS[tool] and pause.why.startswith("Health watch: "):
            reason = pause.why.removeprefix("Health watch: ")
            if re.fullmatch(expected, reason):
                return reason
    stopped = health.stopped(tool, now)
    return stopped.reason if stopped else None


def _alarm_data(current: str | None, signals: dict, pauses: list, now: float) -> tuple[dict, list[dict]]:
    active = {}
    banners = []
    entries = _text(HANDOFF / "alerts-sent") + "\n" + _text(HANDOFF / "report-watch-alerts-sent")
    entries_by_tool = {}
    entry = None
    for line in entries.splitlines():
        key, _, stamp = line.partition("\t")
        parts = key.split()
        if entry is not None and line in (
            "PAUSE SKIPPED: the tool's pause could not be recorded",
            "POPUP SKIPPED: the local alarm list was unavailable",
            "POPUP SKIPPED: Windows could not show the notification",
        ):
            entry[3].append(line)
            continue
        entry = None
        if len(parts) == 4 and parts[0] == "claude-silent":
            if parts[2] != current or parts[1] not in watch.TOOL_LABELS:
                continue
            tool, state, panel = "claude", "silent", parts[1]
        elif len(parts) == 6 and parts[0] == "TOOL" and parts[1] in ("STOPPED", "QUIET"):
            if parts[3] != current or parts[2] not in watch.TOOL_LABELS:
                continue
            tool = panel = parts[2]
            state = parts[1].lower()
        else:
            continue
        try:
            threshold = watch.CLAUDE_SILENT_MINUTES if state == "silent" else watch.TOOL_QUIET_MINUTES
            issued = float(stamp) if stamp else int(parts[-1]) / 1_000_000_000 + threshold * 60
        except ValueError:
            continue
        if not math.isfinite(issued):
            continue
        entry = (state, panel, issued, [])
        entries_by_tool.setdefault(tool, []).append(entry)

    popup = None
    for tool, events in entries_by_tool.items():
        state, panel, issued, outcomes = max(reversed(events), key=lambda event: event[2])
        name = TOOLS[tool]
        if state != "stopped" and (
            (signals[tool] or 0) > issued or (tool != "claude" and health._project_program_running(tool))
        ):
            continue
        if state == "stopped":
            reason = _stopped_reason(tool, pauses, now)
            if reason is None:
                continue
            next_step = ("Check the tool before re-routing." if any(x.startswith("PAUSE SKIPPED:") for x in outcomes)
                         else "Claude Code can re-route unfinished work.")
            text = f"✕ {name} stopped: {reason}. {next_step}"
            banners.append({"tone": "danger", "text": text})
        elif state == "quiet":
            age = max(watch.TOOL_QUIET_MINUTES, _minutes(signals[tool], now) or 0)
            text = f"! {name} quiet for {age} min. Check its panel before moving the job."
            banners.append({"tone": "warning", "text": text})
        else:
            age = max(watch.CLAUDE_SILENT_MINUTES, _minutes(signals[tool], now) or 0)
            reason = _stopped_reason(tool, pauses, now)
            detail = f": {reason}." if reason else "."
            mode = 3 if panel == "antigravity" else 4
            text = f"! Claude Code silent for {age} min{detail} Wait or type /work-mode {mode} in {TOOLS[panel]}."
            banners.append({"tone": "danger", "text": text})
        active[tool] = (state, panel)
        popup = next((outcome for outcome in outcomes if outcome.startswith("POPUP SKIPPED:")), popup)

    for tool in watch.TOOL_LABELS:
        if tool in active and active[tool][0] == "stopped":
            continue
        automatic = next((
            pause for pause in pauses
            if pause.plan == health.PLANS[tool] and pause.why.startswith("Health watch: ")
        ), None)
        if automatic:
            scope = "all roles" if automatic.role == "all" else _public_text(automatic.role)
            reason = _stopped_reason(tool, pauses, now)
            detail = f": {reason}." if reason else "."
            banners.append({"tone": "warning", "text": f"⏸ {TOOLS[tool]} paused ({scope}){detail}"})
            if automatic.role == "all":
                active[tool] = ("stopped", tool)
    if popup:
        banners.append({"tone": "warning", "text": f"! {popup}. The alarm is still shown here."})
    return active, banners


def _today(finished: list[dict], active: dict, now: float) -> dict:
    local = datetime.fromtimestamp(now)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    spans = [(item["start"], item["end"]) for item in finished]
    spans.append((active.get("taken") or active.get("report"), now if not active.get("review") else None))
    work = sorted((max(start, midnight), min(end, now)) for start, end in spans if start and end and end >= midnight)
    total = 0.0
    last = midnight
    for start, end in work:
        total += max(0.0, end - max(start, last))
        last = max(last, end)
    return {
        "jobs": sum(item["end"] is not None and midnight <= item["end"] <= now for item in finished),
        "minutes": int(total // 60), "date": _date(now),
    }


def _atomic_write_json(target: Path, payload: dict, prefix: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, prefix=prefix, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(payload, stream, ensure_ascii=False)
        for attempt in range(3):
            try:
                temporary.replace(target)
                temporary = None
                return
            except PermissionError:
                if attempt == 2:
                    raise
                time.sleep(0.04)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _append_step_log(entry: dict) -> None:
    target = HANDOFF / "now-steps.log"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _read_step() -> dict | None:
    path = HANDOFF / "now-step"
    try:
        raw = json.loads(_text(path))
    except (ValueError, RecursionError):
        return None
    if not isinstance(raw, dict):
        return None
    stamp = raw.get("at")
    if not isinstance(stamp, (int, float)) or isinstance(stamp, bool) or not math.isfinite(stamp):
        stamp = _mtime(path)
    if stamp is None:
        return None
    text = _public_text(raw["text"], limit=200) if isinstance(raw.get("text"), str) else ""
    waiting = _public_text(raw["waiting_for_owner"], limit=200) if isinstance(raw.get("waiting_for_owner"), str) else ""
    if not text and not waiting:
        return None
    return {"text": text, "waiting_for_owner": waiting or None, "at": float(stamp)}


def _extract_copy_command(waiting: str) -> str:
    slash = re.search(r"/(?:work-mode\s+[1-4]|coder-take-job\s+[A-Za-z0-9_-]+|[a-z][a-z0-9-]*)", waiting)
    if slash:
        return slash.group(0)
    quoted = re.search(r'"([^"]+)"|\'([^\']+)\'', waiting)
    if quoted:
        return (quoted.group(1) or quoted.group(2)).strip()
    return waiting


def _ensure_server() -> None:
    try:
        with _operation():
            info = _read_state()
            if not _is_running(info):
                _spawn_server()
    except OSError:
        pass


def write_step(
    text: str | None,
    waiting_for_owner: str | None = None,
    now: float | None = None,
    *,
    ensure_server: bool = False,
) -> int:
    clean_text = _public_text(text, limit=200) if isinstance(text, str) else ""
    clean_waiting = _public_text(waiting_for_owner, limit=200) if isinstance(waiting_for_owner, str) else ""
    if waiting_for_owner is not None and not clean_waiting:
        print("PROGRESS STEP: waiting text is empty after removing private details")
        return 2
    if not clean_text and not clean_waiting:
        print("PROGRESS STEP: step text is empty")
        return 2
    stamp = time.time() if now is None else float(now)
    payload = {"text": clean_text, "waiting_for_owner": clean_waiting or None, "at": stamp}
    _atomic_write_json(HANDOFF / "now-step", payload, ".now-step-")
    log_text = clean_text or f"Waiting for you: {clean_waiting}"
    _append_step_log({
        "at": stamp, "who": TOOLS["claude"], "kind": "step",
        "text": log_text, "waiting_for_owner": clean_waiting or None,
    })
    if ensure_server:
        _ensure_server()
    if clean_waiting and clean_text:
        print(f"PROGRESS STEP: {clean_text} (Waiting for you: {clean_waiting})")
    elif clean_waiting:
        print(f"PROGRESS STEP: Waiting for you: {clean_waiting}")
    else:
        print(f"PROGRESS STEP: {clean_text}")
    return 0


def clear_step() -> int:
    (HANDOFF / "now-step").unlink(missing_ok=True)
    print("PROGRESS STEP: cleared")
    return 0


def _read_run_raw() -> dict:
    try:
        raw = json.loads(_text(HANDOFF / "now-run.json"))
        return raw if isinstance(raw, dict) else {}
    except (ValueError, RecursionError):
        return {}


def _read_run(now: float) -> dict | None:
    raw = _read_run_raw()
    if not raw:
        return None
    label = _public_text(raw["label"], limit=80) if isinstance(raw.get("label"), str) else ""
    started = raw.get("started")
    if not label or not isinstance(started, (int, float)) or isinstance(started, bool) or not math.isfinite(started):
        return None
    finished = raw.get("finished")
    if finished is not None and (not isinstance(finished, (int, float)) or isinstance(finished, bool) or not math.isfinite(finished)):
        finished = None
    passed = raw.get("passed") if isinstance(raw.get("passed"), int) and not isinstance(raw.get("passed"), bool) else 0
    failed = raw.get("failed") if isinstance(raw.get("failed"), int) and not isinstance(raw.get("failed"), bool) else 0
    exit_code = raw.get("exit_code") if isinstance(raw.get("exit_code"), int) and not isinstance(raw.get("exit_code"), bool) else None
    last_total = raw.get("last_total") if isinstance(raw.get("last_total"), int) and not isinstance(raw.get("last_total"), bool) else None
    last_line = _public_text(raw["last_line"], limit=180) if isinstance(raw.get("last_line"), str) else ""
    running = finished is None
    elapsed = _minutes(started, now if running else finished)
    total_note = f" (last run: {last_total})" if last_total is not None else ""
    if running:
        summary = f"{label}: {passed} passed, {failed} failed{total_note}, running {elapsed} min"
    else:
        summary = f"{label}: {passed} passed, {failed} failed{total_note}, finished in {elapsed} min"
    return {
        "label": label, "started": float(started), "finished": float(finished) if finished is not None else None,
        "running": running, "passed": max(0, passed), "failed": max(0, failed),
        "last_total": last_total, "last_line": last_line, "exit_code": exit_code,
        "elapsed": elapsed, "since": _clock(started), "summary": summary,
    }


def _classify_result_line(line: str) -> str | None:
    stripped = line.strip()
    if not stripped:
        return None
    if stripped.startswith("PASS:") or stripped.endswith("... ok"):
        return "pass"
    if stripped.startswith("FAIL:") or stripped.endswith("... FAIL") or stripped.endswith("... ERROR"):
        return "fail"
    return None


def _iso_local(stamp: float) -> str:
    return datetime.fromtimestamp(stamp).astimezone().isoformat(timespec="milliseconds")


def _append_run_log(entry: dict) -> None:
    target = HANDOFF / "runs.log"
    line = json.dumps(entry, ensure_ascii=False)
    temporary = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        lines: list[str] = []
        try:
            raw = target.read_bytes().decode("utf-8-sig", errors="replace")
            lines = [ln for ln in raw.splitlines() if ln.strip()]
        except FileNotFoundError:
            lines = []
        lines.append(line)
        if len(lines) > RUNS_LOG_LIMIT:
            lines = lines[-RUNS_LOG_LIMIT:]
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, prefix=".runs-log-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write("\n".join(lines) + "\n")
        for attempt in range(3):
            try:
                temporary.replace(target)
                temporary = None
                return
            except PermissionError:
                if attempt == 2:
                    raise
                time.sleep(0.04)
    except OSError:
        pass
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def track_command(label: str, command: list[str]) -> int:
    clean_label = _public_text(label, limit=80)
    if not clean_label or not command:
        print('Use: progress.py track "<label>" -- <command ...>')
        return 2
    previous = _read_run_raw()
    raw_history = previous.get("history") if isinstance(previous.get("history"), dict) else {}
    history = {
        _public_text(k, limit=80): v
        for k, v in raw_history.items()
        if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v >= 0
    }
    history.pop("", None)
    last_total = history.get(clean_label)
    started = time.time()
    state = {
        "label": clean_label, "started": started, "finished": None, "exit_code": None,
        "passed": 0, "failed": 0, "last_line": "", "last_total": last_total, "history": history,
    }
    target = HANDOFF / "now-run.json"
    try:
        _atomic_write_json(target, state, ".now-run-")
    except OSError:
        pass
    _append_step_log({"at": started, "who": "Run", "kind": "run_start", "text": f"{clean_label} started"})

    env = dict(os.environ, PYTHONUNBUFFERED="1")
    try:
        proc = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
    except OSError as exc:
        finished = time.time()
        state["finished"] = finished
        state["exit_code"] = 1
        try:
            _atomic_write_json(target, state, ".now-run-")
        except OSError:
            pass
        _append_step_log({
            "at": finished, "who": "Run", "kind": "run_end",
            "text": f"{clean_label} could not start", "tone": "danger",
        })
        print(f"Could not start command: {exc.strerror or exc}", file=sys.stderr, flush=True)
        return 1

    lock = threading.Lock()

    def handle_line(raw_line: bytes) -> None:
        decoded = raw_line.decode("utf-8", errors="replace")
        outcome = _classify_result_line(decoded)
        if outcome is None:
            return
        redacted = _public_text(decoded, limit=180)
        with lock:
            if outcome == "pass":
                state["passed"] += 1
            else:
                state["failed"] += 1
            if redacted:
                state["last_line"] = redacted
            try:
                _atomic_write_json(target, state, ".now-run-")
            except OSError:
                pass

    def pump(source, sink) -> None:
        try:
            while True:
                chunk = source.readline()
                if not chunk:
                    break
                sink.write(chunk)
                sink.flush()
                handle_line(chunk)
        finally:
            source.close()

    t_out = threading.Thread(target=pump, args=(proc.stdout, sys.stdout.buffer), daemon=True)
    t_err = threading.Thread(target=pump, args=(proc.stderr, sys.stderr.buffer), daemon=True)
    t_out.start()
    t_err.start()
    try:
        exit_code = proc.wait()
    finally:
        t_out.join(timeout=5)
        t_err.join(timeout=5)
        finished = time.time()
        with lock:
            state["finished"] = finished
            state["exit_code"] = proc.returncode if proc.returncode is not None else 1
            history[clean_label] = state["passed"] + state["failed"]
            state["history"] = history
            try:
                _atomic_write_json(target, state, ".now-run-")
            except OSError:
                pass
            _append_step_log({
                "at": finished, "who": "Run", "kind": "run_end",
                "text": f"{clean_label} finished ({state['passed']} passed, {state['failed']} failed, exit {state['exit_code']})",
                "tone": "positive" if state["exit_code"] == 0 else "danger",
            })
            _append_run_log({
                "label": clean_label,
                "start": _iso_local(started),
                "end": _iso_local(finished),
                "exit_code": state["exit_code"],
                "passed": state["passed"],
                "failed": state["failed"],
            })
    return exit_code


def _job_events(job: str, files: dict) -> list[tuple[float, dict]]:
    events: list[tuple[float, dict]] = []
    tool_name = TOOLS.get(files["tool"] or "", "Tool")
    if files["ready"] is not None:
        events.append((files["ready"], {"time": _clock(files["ready"]), "who": TOOLS["claude"], "text": f"{job} baton ready for {tool_name}", "job": job, "tone": ""}))
    if files["taken"] is not None:
        events.append((files["taken"], {"time": _clock(files["taken"]), "who": tool_name, "text": f"{job} started", "job": job, "tone": ""}))
    if files["report"] is not None:
        events.append((files["report"], {"time": _clock(files["report"]), "who": tool_name, "text": f"{job} report in", "job": job, "tone": ""}))
    if files["mark"] is not None:
        events.append((files["mark"], {"time": _clock(files["mark"]), "who": TOOLS["claude"], "text": f"{job} review started", "job": job, "tone": ""}))
    if files["review"] is not None:
        verdict = files["verdict"] or "Reviewed"
        tone = "positive" if verdict in ("Approved", "Done") else "danger" if verdict == "Fix needed" else ""
        events.append((files["review"], {"time": _clock(files["review"]), "who": TOOLS["claude"], "text": f"{job} reviewed ({verdict})", "job": job, "tone": tone}))
    return events


def _activity_feed(now: float, known_jobs: set[str], step: dict | None, run: dict | None) -> list[dict]:
    local = datetime.fromtimestamp(now)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    collected: list[tuple[float, int, dict]] = []
    order = 0

    def add(stamp: float | None, item: dict) -> None:
        nonlocal order
        if stamp is None or not math.isfinite(stamp) or stamp < midnight or stamp > now:
            return
        order += 1
        collected.append((float(stamp), order, item))

    job_names = set(known_jobs)
    ready_dir = HANDOFF / "ready"
    if ready_dir.is_dir():
        try:
            for path in ready_dir.iterdir():
                if path.suffix in (".ready", ".taken") and path.is_file() and JOB_RE.fullmatch(path.stem) and path.stem.upper() != "SELFCHECK":
                    job_names.add(path.stem)
        except OSError:
            pass
    for name in sorted(job_names):
        for stamp, item in _job_events(name, _job_files(name)):
            add(stamp, item)

    seen_log: set[tuple[str, int]] = set()
    for line in _text(HANDOFF / "now-steps.log").splitlines():
        try:
            entry = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(entry, dict):
            continue
        stamp = entry.get("at")
        if not isinstance(stamp, (int, float)) or isinstance(stamp, bool) or not math.isfinite(stamp):
            continue
        text = _public_text(entry["text"], limit=200) if isinstance(entry.get("text"), str) else ""
        if not text:
            continue
        who = _public_text(entry["who"], limit=40) if isinstance(entry.get("who"), str) else TOOLS["claude"]
        kind = entry.get("kind") if isinstance(entry.get("kind"), str) else "step"
        tone = entry.get("tone") if entry.get("tone") in ("", "positive", "warning", "danger") else ""
        seen_log.add((kind, int(stamp)))
        add(stamp, {"time": _clock(stamp), "who": who or TOOLS["claude"], "text": text, "job": None, "tone": tone})

    if step is not None and ("step", int(step["at"])) not in seen_log:
        stext = step["text"] or (f"Waiting for you: {step['waiting_for_owner']}" if step["waiting_for_owner"] else "")
        if stext:
            add(step["at"], {"time": _clock(step["at"]), "who": TOOLS["claude"], "text": stext, "job": None, "tone": "warning" if step["waiting_for_owner"] else ""})

    if run is not None:
        if ("run_start", int(run["started"])) not in seen_log:
            add(run["started"], {"time": _clock(run["started"]), "who": "Run", "text": f"{run['label']} started", "job": None, "tone": ""})
        if run["finished"] is not None and ("run_end", int(run["finished"])) not in seen_log:
            tone = "positive" if run["exit_code"] == 0 else "danger"
            add(run["finished"], {
                "time": _clock(run["finished"]), "who": "Run",
                "text": f"{run['label']} finished ({run['passed']} passed, {run['failed']} failed, exit {run['exit_code']})",
                "job": None, "tone": tone,
            })

    alert_lines = (_text(HANDOFF / "alerts-sent") + "\n" + _text(HANDOFF / "report-watch-alerts-sent")).splitlines()
    for line in alert_lines:
        key, _, stamp_raw = line.partition("\t")
        parts = key.split()
        if len(parts) == 4 and parts[0] == "claude-silent" and parts[1] in watch.TOOL_LABELS:
            job_id, who, text, tone, thresh = parts[2], TOOLS["claude"], f"{parts[2]} alarm: Claude Code silent", "danger", watch.CLAUDE_SILENT_MINUTES
        elif len(parts) == 6 and parts[0] == "TOOL" and parts[1] in ("STOPPED", "QUIET") and parts[2] in watch.TOOL_LABELS:
            state = parts[1].lower()
            job_id, who = parts[3], TOOLS[parts[2]]
            text = f"{job_id} alarm: {who} {state}"
            tone = "danger" if state == "stopped" else "warning"
            thresh = watch.TOOL_QUIET_MINUTES
        else:
            continue
        try:
            issued = float(stamp_raw) if stamp_raw else int(parts[-1]) / 1_000_000_000 + thresh * 60
        except ValueError:
            continue
        add(issued, {"time": _clock(issued), "who": who, "text": text, "job": job_id, "tone": tone})

    collected.sort(key=lambda pair: (pair[0], pair[1]), reverse=True)
    return [item for _, _, item in collected[:30]]


def _job_detail(job: str) -> dict:
    files = _job_files(job)
    ev = sorted(_job_events(job, files), key=lambda pair: pair[0])
    return {
        "job": job,
        "events": [{"time": item["time"], "who": item["who"], "text": item["text"]} for _, item in ev],
        "changes": _changed(job, files["role"]),
        "what_i_made": _what_i_made(files["report_path"]) if files["report"] is not None else None,
        "verdict_line": _verdict_line(files["review_path"]) if files["review"] is not None else None,
    }


def _newer_open_baton(after: float) -> tuple[str, dict] | None:
    ready_dir = HANDOFF / "ready"
    if not ready_dir.is_dir():
        return None
    candidates: dict[str, tuple[float, dict]] = {}
    try:
        entries = list(ready_dir.iterdir())
    except OSError:
        return None
    for path in entries:
        if path.suffix not in (".ready", ".taken") or not path.is_file():
            continue
        name = path.stem
        if not JOB_RE.fullmatch(name) or name.upper() == "SELFCHECK" or name in candidates:
            continue
        info = _job_files(name)
        baton_time = info["taken"] or info["ready"]
        if baton_time is None or info["review"] is not None or baton_time <= after:
            continue
        candidates[name] = (baton_time, info)
    if not candidates:
        return None
    newest = max(candidates, key=lambda item: candidates[item][0])
    return newest, candidates[newest][1]


def build_data(now: float | None = None) -> dict:
    now = time.time() if now is None else now
    milestone_id, board_job, assigned_tool = _board_now()
    name, rows = _milestone(milestone_id)
    finished = _finished(rows)
    history = [item for item in finished if item["verdict"] in ("Done", "Approved")]
    done = len(history)
    signals = {tool: min(sign, now) if sign is not None else None for tool, sign in _tool_signals().items()}
    local = datetime.fromtimestamp(now)
    try:
        pauses = [
            pause for pause in limits.parse_subscriptions(limits.SUBSCRIPTIONS_PATH, local.date(), now=local)["role_pauses"]
            if pause.end is None or local < pause.end
        ]
    except (OSError, ValueError):
        pauses = []

    step = _read_step()
    run = _read_run(now)
    job = board_job
    files = _job_files(job) if job else {}
    step_only = False
    if job and files["review"] is not None:
        newer = _newer_open_baton(files["review"])
        if newer is not None:
            job, files = newer
            assigned_tool = files["tool"]
        elif step is not None and step["at"] > files["review"]:
            step_only = True
    elif not job and step is not None:
        step_only = True

    alarms, banners = _alarm_data(None if step_only else job, signals, pauses, now)
    current = None
    waiting_for_owner: str | None = None

    if step_only and step is not None:
        step_text = step["text"] or (f"Waiting for you: {step['waiting_for_owner']}" if step["waiting_for_owner"] else "")
        since_clock = _clock(step["at"])
        waiting_for_owner = step["waiting_for_owner"]
        current = {
            "job": None,
            "name": f"Claude Code: {step_text}, since {since_clock}" if since_clock else f"Claude Code: {step_text}",
            "tool": TOOLS["claude"],
            "phase": "step",
            "status": "Waiting for you" if waiting_for_owner else "Working",
            "elapsed": _minutes(step["at"], now),
            "since": since_clock,
            "changes": [],
            "last_sign": _clock(signals.get("claude")),
            "model": None,
            "step": {"text": step_text, "since": since_clock},
            "run": run if run and run["running"] else None,
        }
    elif job:
        tool = files["tool"] or assigned_tool
        if files["review"] is not None:
            phase, since, label = "reviewed", files["review"], files["verdict"] or "Reviewed"
            active_tool = tool
            model = _model(tool, files["choice"])
        elif files["report"] is not None:
            phase, since = "review", files["report"]
            label = "Reviewing" if files["mark"] is not None else "Waiting for Claude's review"
            active_tool = "claude"
            model = None
        elif files["taken"] is not None or (assigned_tool == "claude" and files["ready"] is None):
            phase, since, label = "building", files["taken"], "Building"
            active_tool = tool
            model = _model(tool, files["choice"])
        else:
            phase, since, label = "waiting", files["ready"], "Waiting"
            active_tool = tool
            model = _model(tool, files["choice"])
        elapsed = _minutes(since, now)
        last_event = max(
            (stamp for stamp in (files["ready"], files["taken"], files["report"], files["mark"], files["review"])
             if stamp is not None),
            default=None,
        )
        newer_step = step if step is not None and (last_event is None or step["at"] > last_event) else None
        if newer_step is not None:
            waiting_for_owner = newer_step["waiting_for_owner"]
        phases = [
            {"key": "waiting", "label": "Waiting", "time": _clock(files["ready"]), "reached": files["ready"] is not None or phase in ("waiting", "building", "review", "reviewed")},
            {"key": "building", "label": "Building", "time": _clock(files["taken"]), "reached": files["taken"] is not None or phase in ("building", "review", "reviewed")},
            {"key": "review", "label": "In review", "time": _clock(files["report"]), "reached": files["report"] is not None or phase in ("review", "reviewed")},
            {"key": "reviewed", "label": "Reviewed", "time": _clock(files["review"]), "reached": files["review"] is not None},
        ]
        current = {
            "job": job, "name": next((row["name"] for row in rows if row["job"] == FIX_RE.sub("", job)), job),
            "tool": TOOLS.get(active_tool), "phase": phase, "status": label, "elapsed": elapsed, "since": _clock(since),
            "phases": phases,
            "changes": _changed(job, files["role"]), "last_sign": _clock(signals.get(active_tool)),
            "model": model,
            "step": {"text": newer_step["text"], "since": _clock(newer_step["at"])}
                    if newer_step is not None and newer_step["text"] else None,
            "run": run if run and run["running"] else None,
        }
        if phase in ("waiting", "building") and active_tool in alarms:
            alarm = alarms[active_tool][0]
            if alarm == "stopped":
                current.update(status="Stopped", alarm_tone="danger", note=f"Waiting for {TOOLS[active_tool]}")
            elif alarm == "quiet":
                age = max(watch.TOOL_QUIET_MINUTES, _minutes(signals[active_tool], now) or 0)
                current.update(status=f"Quiet for {age} min", alarm_tone="warning", note=f"Waiting for {TOOLS[active_tool]}")
    elif run and run["running"]:
        current = {
            "job": None,
            "name": run["label"],
            "tool": "Run",
            "phase": "step",
            "status": "Working",
            "elapsed": run["elapsed"],
            "since": run["since"],
            "changes": [],
            "last_sign": None,
            "model": None,
            "step": None,
            "run": run,
        }

    if waiting_for_owner:
        banners.insert(0, {
            "tone": "warning",
            "text": f"! Waiting for you: {waiting_for_owner}",
            "copy": _extract_copy_command(waiting_for_owner),
        })

    done_jobs = {item["job"] for item in history}
    shown_base = FIX_RE.sub("", current["job"]) if current and current.get("job") else ""
    upcoming = [
        {"job": row["job"], "name": row["name"], "status": row["status"]}
        for row in rows
        if row["job"] != shown_base and row["verdict"] not in ("Done", "Approved") and row["job"] not in done_jobs
    ]
    tools = []
    for index, (tool, label) in enumerate(TOOLS.items(), start=1):
        sign = signals[tool]
        if tool == "claude":
            age = _minutes(sign, now)
            state = "Activity unavailable" if age is None else "Active" if age < watch.CLAUDE_SILENT_MINUTES else f"Quiet for {age} min"
            last_sign = _clock(sign)
            tool_model = _model(tool)
        else:
            shift_on = workmode.is_shift_running(ROOT, clean_stale=False, tool=tool)
            state = "Shift on" if shift_on else "Shift off"
            last_sign = _clock(sign) if shift_on else None
            tool_model = (
                current["model"] if current and current["tool"] == label and current["model"] else _model(tool)
            ) if shift_on else None
        tools.append({
            "name": label, "series": index, "state": state, "last_sign": last_sign,
            "model": tool_model,
            "usage": _usage(tool, now),
            "paused": [
                {"role": "All roles" if pause.role == "all" else _public_text(pause.role),
                 "until": "Until the tool is back" if pause.end is None else _public_text(pause.until)}
                for pause in pauses
                if pause.plan == health.PLANS[tool]
            ],
        })

    known_job_ids = {row["job"] for row in rows}
    if current and current.get("job"):
        known_job_ids.add(current["job"])
    job_details = {job_id: _job_detail(job_id) for job_id in sorted(known_job_ids)}
    feed = _activity_feed(now, known_job_ids, step, run)

    return {
        "milestone": {"name": name, "done": done, "total": len(rows), "percent": round(done * 100 / len(rows)) if rows else 0},
        "today": _today(history, {} if step_only else files, now), "now": current,
        "finished": [{key: item[key] for key in ("job", "name", "verdict", "fixes", "built", "reviewed")} for item in finished],
        "upcoming": upcoming, "tools": tools, "alarms": banners,
        "waiting_for_owner": waiting_for_owner, "run": run, "feed": feed, "jobs": job_details,
    }


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Project progress</title>
<style>
:root {
  color-scheme: light;
  --bg: #F7F8F8;
  --surface: #FCFDFD;
  --surface-solid: #FCFDFD;
  --text: #08090A;
  --muted: #676869;
  --accent-1: #4851B1;
  --accent-2: #363C8E;
  --danger: #B6322D;
  --success: #127E3B;
  --warning: #905C08;
  --series-1: #5E6AD2;
  --series-2: #0E8C5A;
  --series-3: #AE8C1B;
  --border: #7F8081;
  --pal-primary-100: #E8ECFE;
  --track: var(--pal-primary-100);
  --shadow: 0 1px 2px color-mix(in srgb, var(--text) 6%, transparent);
  --mono: ui-monospace, "Cascadia Mono", Consolas, monospace;
}
@media (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --bg: #08090A;
    --surface: #121415;
    --surface-solid: #121415;
    --text: #F7F8F8;
    --muted: #7F8081;
    --accent-1: #7685F0;
    --accent-2: #93A3FC;
    --danger: #FB988D;
    --success: #6FD087;
    --warning: #F0A646;
    --series-1: #5E6AD2;
    --series-2: #4CB782;
    --series-3: #F2C94C;
    --border: #676869;
    --pal-primary-950: #181A54;
    --track: var(--pal-primary-950);
    --shadow: inset 0 1px 0 color-mix(in srgb, var(--text) 6%, transparent);
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 14px/1.45 "Segoe UI", system-ui, sans-serif; }
main { max-width: 1120px; margin: auto; padding: 16px; display: grid; gap: 12px; }
h1, h2, h3, p, ol, ul { margin: 0; }
h1 { font-size: 21px; font-weight: 630; line-height: 1.22; }
h2 { font-size: 15px; font-weight: 650; }
h3 { font-size: 14px; font-weight: 640; }
.head, .card, .alarm-banner { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; box-shadow: var(--shadow); }
.alarm-banner { display: grid; gap: 7px; padding: 12px 14px; border-inline-start: 3px solid var(--border); }
.alarm-banner p { font-size: 14px; font-weight: 600; }
.alarm-banner:empty { display: none; }
.head { padding: 18px; display: grid; gap: 11px; }
.card { padding: 14px; min-width: 0; display: grid; align-content: start; gap: 10px; }
.groups, .tools { display: grid; gap: 12px; min-width: 0; }
.row { display: flex; justify-content: space-between; align-items: baseline; gap: 4px 12px; flex-wrap: wrap; }
.row > * { min-width: 0; }
.muted { color: var(--muted); }
.metric, time { font: 12px/1.45 var(--mono); text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
.label { min-width: 0; }
.along { display: flex; flex-wrap: wrap; gap: 6px 12px; align-items: baseline; }
.bar { height: 9px; border: 1px solid var(--border); border-radius: 8px; background: var(--track); overflow: hidden; }
.bar span { display: block; width: 0; height: 100%; background: var(--fill, var(--accent-1)); transition: width 200ms ease; }
.series-1 { --fill: var(--series-1); }
.series-2 { --fill: var(--series-2); }
.series-3 { --fill: var(--series-3); }
.status { font-size: 13px; font-weight: 600; }
.positive { color: var(--success); }
.warning { color: var(--warning); }
.danger { color: var(--danger); }
.steps { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); list-style: none; padding: 0; gap: 6px; }
.steps li { min-width: 0; padding-top: 5px; border-top: 2px solid var(--border); color: var(--muted); font-size: 12px; display: grid; gap: 2px; }
.steps li[aria-current="step"] { color: var(--text); border-color: var(--accent-1); }
.steps .step-time { font: 11px/1.3 var(--mono); color: var(--muted); font-variant-numeric: tabular-nums; }
.list { padding: 0; list-style: none; }
.list li, .tool { padding: 9px 0; border-top: 1px solid var(--border); min-width: 0; }
.list li:last-child, .tool:last-child { padding-bottom: 0; }
.file { overflow-wrap: anywhere; }
.tool { display: grid; align-content: start; gap: 6px; }
.usage { display: grid; gap: 6px; }
.btn, .job-btn { font: inherit; color: var(--text); background: transparent; cursor: pointer; border-radius: 8px; min-height: 44px; min-width: 44px; }
.btn { border: 1px solid var(--border); padding: 8px 14px; font-size: 13px; font-weight: 600; }
.job-btn { border: 0; padding: 6px 2px; width: 100%; text-align: left; display: grid; gap: 4px; }
.btn:focus-visible, .job-btn:focus-visible { outline: 2px solid var(--accent-2); outline-offset: 2px; }
.details { margin-top: 6px; padding: 10px 12px; border: 1px solid var(--border); border-radius: 8px; display: grid; gap: 6px; font-size: 13px; }
.feed-item { display: grid; gap: 2px; }
.feed-item .meta { display: flex; justify-content: space-between; gap: 8px; align-items: baseline; }
.run-box { padding: 8px 10px; border: 1px solid var(--border); border-radius: 8px; display: grid; gap: 3px; }
main.stale .head, main.stale .card { opacity: 0.55; }
#refresh-note:empty, #finished-more:empty { display: none; }
@media (min-width: 700px) {
  main { padding: 24px; gap: 14px; }
  .head { padding: 20px; }
  .groups { grid-template-columns: minmax(0, 1.15fr) minmax(0, .85fr); align-items: start; }
  .primary-col, .schedule { display: grid; gap: 12px; min-width: 0; }
  .tools { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .tool { padding-bottom: 0; }
}
@media (max-width: 699px) { .primary-col, .schedule { display: grid; gap: 12px; min-width: 0; } }
@media (prefers-reduced-motion: reduce) { .bar span { transition: none; } }
@media (forced-colors: active) {
  .bar { border-color: CanvasText; }
  .bar span { forced-color-adjust: none; background: Highlight; }
  .steps li[aria-current="step"] { border-color: Highlight; }
  .btn, .job-btn:focus-visible { border-color: CanvasText; }
}
</style>
</head>
<body>
<main id="main">
  <section class="alarm-banner" id="alarms" aria-label="Needs attention" aria-live="polite"></section>
  <header class="head" id="overview" aria-label="Milestone"></header>
  <p class="warning" id="refresh-note" role="status"></p>
  <div class="groups">
    <div class="primary-col">
      <section class="card" aria-labelledby="now-title"><h2 id="now-title">Now</h2><div id="now"></div></section>
      <section class="card" aria-labelledby="feed-title"><h2 id="feed-title">Activity today</h2><ul id="feed" class="list"></ul></section>
    </div>
    <div class="schedule">
      <section class="card" aria-labelledby="finished-title"><h2 id="finished-title">Finished</h2><ul id="finished" class="list"></ul><div id="finished-more"></div></section>
      <section class="card" aria-labelledby="upcoming-title"><h2 id="upcoming-title">Upcoming</h2><ul id="upcoming" class="list"></ul></section>
    </div>
  </div>
  <section class="card" aria-labelledby="tools-title"><h2 id="tools-title">Tools</h2><div class="tools" id="tools"></div></section>
</main>
<script>
const $ = id => document.getElementById(id);
const shown = new Map();
const expanded = new Set();
const strong = text => node("span", "label", text);
let lastAlarms = "";
let lastData = null;
let showAllFinished = false;
let lastUpdatedAt = null;
let eventSource = null;
let reconnectTimer = null;

function node(tag, classes = "", value = "") {
  const element = document.createElement(tag);
  if (classes) element.className = classes;
  element.textContent = value;
  return element;
}

function row(...children) {
  const wrapper = node("div", "row");
  wrapper.append(...children);
  return wrapper;
}

function stamp(value) {
  return node("span", "metric", value);
}

function status(value, alarmTone) {
  if (alarmTone) return node("span", "status " + alarmTone, (alarmTone === "danger" ? "✕ " : "! ") + value);
  const choice = {
    "Approved": ["✓", "positive"], "Done": ["✓", "positive"], "Reviewed": ["✓", "positive"],
    "Building": ["●", "warning"], "In review": ["●", "warning"], "Reviewing": ["●", "warning"],
    "Working": ["●", "warning"], "Waiting for you": ["!", "warning"], "Paused": ["⏸", "warning"],
    "Fix needed": ["!", "danger"], "Active": ["●", "positive"], "Shift on": ["●", "positive"], "Shift off": ["○", "muted"]
  }[value] || ["○", "muted"];
  return node("span", "status " + choice[1], choice[0] + " " + value);
}

function bar(key, label, value, tone = "") {
  const wrapper = node("div", "bar " + tone);
  const inner = node("span");
  const prior = shown.get(key);
  wrapper.setAttribute("role", "progressbar");
  wrapper.setAttribute("aria-label", label);
  wrapper.setAttribute("aria-valuemin", "0");
  wrapper.setAttribute("aria-valuemax", "100");
  wrapper.setAttribute("aria-valuenow", String(value));
  inner.style.width = (prior ?? value) + "%";
  wrapper.append(inner);
  if (prior !== undefined && prior !== value) {
    requestAnimationFrame(() => requestAnimationFrame(() => { inner.style.width = value + "%"; }));
  }
  shown.set(key, value);
  return wrapper;
}

function copyText(text, button) {
  const done = () => {
    const prev = button.textContent;
    button.textContent = "Copied";
    setTimeout(() => { button.textContent = prev; }, 2000);
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done));
  } else {
    fallbackCopy(text, done);
  }
}

function fallbackCopy(text, done) {
  const area = document.createElement("textarea");
  area.value = text;
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.append(area);
  area.select();
  try { document.execCommand("copy"); done(); } catch {}
  area.remove();
}

function renderDetails(jobId, data) {
  const detail = (data.jobs || {})[jobId];
  const box = node("div", "details");
  if (!detail) {
    box.append(node("p", "muted", "No details recorded yet."));
    return box;
  }
  if (detail.what_i_made) {
    box.append(node("p", "label", "What I made: " + detail.what_i_made));
  }
  if (detail.verdict_line) {
    box.append(node("p", "label", "Review: " + detail.verdict_line));
  }
  if (detail.events && detail.events.length) {
    box.append(node("strong", "", "Events"));
    const evList = node("ul", "list");
    for (const ev of detail.events) {
      const li = node("li");
      li.append(row(node("span", "label", ev.text), stamp(ev.time || "")));
      evList.append(li);
    }
    box.append(evList);
  }
  if (detail.changes && detail.changes.length) {
    box.append(node("strong", "", "Changed during the job (by anyone)"));
    const cList = node("ul", "list");
    for (const ch of detail.changes) {
      const li = node("li");
      li.append(row(node("span", "file", ch.file), node("span", "muted", ch.action)));
      cList.append(li);
    }
    box.append(cList);
  }
  if (!box.childNodes.length) {
    box.append(node("p", "muted", "No recorded events yet."));
  }
  return box;
}

function toggleJob(jobId) {
  if (expanded.has(jobId)) expanded.delete(jobId);
  else expanded.add(jobId);
  if (lastData) render(lastData);
}

function renderRunBox(run) {
  const box = node("div", "run-box");
  box.append(node("span", "label", run.summary));
  if (run.last_line) box.append(node("span", "muted label", run.last_line));
  return box;
}

function renderNow(current, data) {
  if (!current) {
    $("now").replaceChildren(node("p", "muted", "No work running. Claude Code opens this window when a job starts."));
    return;
  }
  const content = node("div", "usage");
  if (current.phase === "step") {
    content.append(
      node("h3", "label", current.name),
      row(node("span", "muted", current.tool || "Claude Code"), status(current.status)),
    );
    if (current.run) content.append(renderRunBox(current.run));
    if (current.elapsed != null || current.last_sign) {
      content.append(row(
        stamp(current.elapsed == null ? "" : current.elapsed + " min"),
        stamp(current.last_sign ? "Last active " + current.last_sign : ""),
      ));
    }
    $("now").replaceChildren(content);
    return;
  }
  const steps = node("ol", "steps");
  const phases = current.phases || [
    {key: "waiting", label: "Waiting", time: null, reached: true},
    {key: "building", label: "Building", time: null, reached: current.phase !== "waiting"},
    {key: "review", label: "In review", time: null, reached: current.phase === "review" || current.phase === "reviewed"},
    {key: "reviewed", label: "Reviewed", time: null, reached: current.phase === "reviewed"},
  ];
  const order = ["waiting", "building", "review", "reviewed"];
  const curIndex = order.indexOf(current.phase);
  for (let i = 0; i < phases.length; i++) {
    const p = phases[i];
    const active = current.phase === p.key;
    const item = node("li");
    if (active && current.alarm_tone) {
      item.append(status(current.status, current.alarm_tone));
    } else {
      const sym = active ? "● " : (i < curIndex && p.reached ? "✓ " : "○ ");
      item.append(node("span", "", sym + p.label));
    }
    if (p.time) item.append(node("span", "step-time", p.time));
    if (active) item.setAttribute("aria-current", "step");
    steps.append(item);
  }
  const label = current.name === current.job ? current.job : current.job + " · " + current.name;
  const headBtn = node("button", "job-btn");
  headBtn.type = "button";
  headBtn.setAttribute("aria-expanded", String(expanded.has(current.job)));
  headBtn.append(
    node("h3", "label", label),
    row(node("span", "muted", [current.tool, current.model].filter(Boolean).join(" · ")),
      status(current.status, current.alarm_tone)),
  );
  headBtn.addEventListener("click", () => toggleJob(current.job));
  content.append(headBtn, steps);
  if (current.note || current.elapsed != null) {
    content.append(row(node("span", "muted", current.note || ""), stamp(current.elapsed == null ? "" : current.elapsed + " min")));
  }
  if (current.run) content.append(renderRunBox(current.run));
  const hasStep = Boolean(current.step && current.step.text);
  if (hasStep) {
    content.append(row(
      node("span", "label", "Claude Code: " + current.step.text),
      stamp(current.step.since ? "Since " + current.step.since : ""),
    ));
  }
  const jobSince = hasStep ? "" : (current.since ? "Since " + current.since : "");
  const lastActive = current.last_sign ? "Last active " + current.last_sign : "";
  if (jobSince || lastActive) {
    content.append(row(stamp(jobSince), stamp(lastActive)));
  }
  if (expanded.has(current.job)) {
    content.append(renderDetails(current.job, data));
  } else if (current.changes && current.changes.length) {
    content.append(node("h3", "", "Changed during the job (by anyone)"));
    const list = node("ul", "list");
    for (const change of current.changes) {
      const item = node("li");
      item.append(row(node("span", "file", change.file), node("span", "muted", change.action)));
      list.append(item);
    }
    content.append(list);
  }
  $("now").replaceChildren(content);
}

function updateAge() {
  const el = $("updated-note");
  if (!el || lastUpdatedAt === null) return;
  const secs = Math.max(0, Math.floor((Date.now() - lastUpdatedAt) / 1000));
  el.textContent = "Updated " + secs + " s ago";
}

function render(data) {
  lastData = data;
  const signature = JSON.stringify(data.alarms);
  if (signature !== lastAlarms) {
    $("alarms").replaceChildren(...data.alarms.map(alarm => {
      if (alarm.copy) {
        const btn = node("button", "btn copy-btn", "Copy");
        btn.type = "button";
        btn.setAttribute("aria-label", "Copy command");
        btn.addEventListener("click", () => copyText(alarm.copy, btn));
        return row(node("p", alarm.tone, alarm.text), btn);
      }
      return node("p", alarm.tone, alarm.text);
    }));
    lastAlarms = signature;
  }
  const info = data.milestone;
  const updated = node("span", "muted metric", "Updated 0 s ago");
  updated.id = "updated-note";
  $("overview").replaceChildren(
    row(node("span", "muted", data.today.date), stamp(data.today.minutes + " min worked")),
    node("h1", "", info.name || "Project progress"),
    row(node("span", "muted", info.done + " of " + info.total + " steps"), stamp(info.percent + "%")),
    bar("milestone", "Milestone progress", info.percent),
    row(stamp(data.today.jobs + " done today"), updated),
  );
  updateAge();
  renderNow(data.now, data);

  const feedItems = data.feed || [];
  $("feed").replaceChildren(...(feedItems.length ? feedItems.map(ev => {
    const li = node("li", "feed-item");
    const meta = node("div", "meta");
    meta.append(node("span", "muted", ev.who), stamp(ev.time || ""));
    li.append(meta, node("span", ev.tone ? "label " + ev.tone : "label", ev.text));
    return li;
  }) : [node("li", "muted", "No events recorded today yet")]));

  const visibleFinished = showAllFinished ? data.finished : data.finished.slice(0, 5);
  $("finished").replaceChildren(...(visibleFinished.length ? visibleFinished.map(job => {
    const item = node("li");
    const btn = node("button", "job-btn");
    btn.type = "button";
    btn.setAttribute("aria-expanded", String(expanded.has(job.job)));
    const times = [];
    if (job.built !== null) times.push("Build " + job.built + " min");
    if (job.reviewed !== null) times.push("Review " + job.reviewed + " min");
    if (job.fixes) times.push(job.fixes + (job.fixes === 1 ? " fix" : " fixes"));
    btn.append(row(strong(job.job + (job.name === job.job ? "" : " · " + job.name)), status(job.verdict)));
    if (times.length) btn.append(row(...times.map(stamp)));
    btn.addEventListener("click", () => toggleJob(job.job));
    item.append(btn);
    if (expanded.has(job.job)) item.append(renderDetails(job.job, data));
    return item;
  }) : [node("li", "muted", "No finished jobs")]));

  const moreWrap = $("finished-more");
  if (data.finished.length > 5) {
    const toggleBtn = node("button", "btn", showAllFinished ? "Show fewer" : "Show all (" + data.finished.length + ")");
    toggleBtn.type = "button";
    toggleBtn.addEventListener("click", () => { showAllFinished = !showAllFinished; render(data); });
    moreWrap.replaceChildren(toggleBtn);
  } else {
    moreWrap.replaceChildren();
  }

  $("upcoming").replaceChildren(...(data.upcoming.length ? data.upcoming.map(job => {
    const item = node("li");
    const btn = node("button", "job-btn");
    btn.type = "button";
    btn.setAttribute("aria-expanded", String(expanded.has(job.job)));
    btn.append(row(strong(job.job + (job.name === job.job ? "" : " · " + job.name)), status(job.status || "Waiting")));
    btn.addEventListener("click", () => toggleJob(job.job));
    item.append(btn);
    if (expanded.has(job.job)) item.append(renderDetails(job.job, data));
    return item;
  }) : [node("li", "muted", "No waiting jobs")]));

  $("tools").replaceChildren(...data.tools.map(tool => {
    const item = node("article", "tool");
    item.append(row(node("h3", "", tool.name), status(tool.state)));
    if (tool.model || tool.last_sign) {
      item.append(row(node("span", "muted", tool.model || ""), stamp(tool.last_sign ? "Last active " + tool.last_sign : "")));
    }
    for (const pause of tool.paused) item.append(row(status("Paused"), node("span", "muted", pause.role + " · " + pause.until)));
    if (!tool.usage.length) item.append(node("p", "muted", "Usage unavailable"));
    for (const usage of tool.usage) {
      const block = node("div", "usage");
      block.append(row(strong(usage.label), stamp(usage.used + "%")),
        bar(tool.name + usage.label, tool.name + " " + usage.label + " usage", usage.used, "series-" + tool.series));
      if (usage.reset) block.append(node("span", "muted metric", "Resets " + usage.reset));
      item.append(block);
    }
    return item;
  }));
}

function setDisconnected() {
  $("main").classList.add("stale");
  $("refresh-note").textContent = "Reconnecting…";
}

function setConnected() {
  $("main").classList.remove("stale");
  $("refresh-note").textContent = "";
}

async function loadData() {
  try {
    const response = await fetch("/data.json", {cache: "no-store"});
    if (!response.ok) throw new Error("Unavailable");
    const payload = await response.json();
    lastUpdatedAt = Date.now();
    setConnected();
    render(payload);
    return true;
  } catch {
    setDisconnected();
    return false;
  }
}

function connectEvents() {
  if (reconnectTimer) { clearTimeout(reconnectTimer); reconnectTimer = null; }
  if (eventSource) { eventSource.close(); eventSource = null; }
  try {
    eventSource = new EventSource("/events");
    eventSource.addEventListener("change", () => { loadData(); });
    eventSource.onopen = () => { if ($("main").classList.contains("stale")) loadData(); };
    eventSource.onerror = () => {
      setDisconnected();
      if (eventSource) { eventSource.close(); eventSource = null; }
      reconnectTimer = setTimeout(() => { loadData().then(connectEvents); }, 2000);
    };
  } catch {
    setDisconnected();
    reconnectTimer = setTimeout(() => { loadData().then(connectEvents); }, 2000);
  }
}

loadData().then(() => { connectEvents(); });
setInterval(updateAge, 1000);
setInterval(() => { if (!eventSource) loadData(); }, 15000);
</script>
</body>
</html>
"""


def _watch_fingerprint(data_clock=time.time) -> str:
    """Fast file-stat fingerprint of all progress inputs; never exposes paths or text."""
    entries: list[str] = [str(int(data_clock() // 60))]
    def stat_entry(label: str, path: Path) -> None:
        try:
            st = path.stat()
            entries.append(f"{label}:{st.st_size}:{st.st_mtime_ns}")
        except OSError:
            pass
    stat_entry("board", BOARD)
    stat_entry("subs", ROOT / "SUBSCRIPTIONS.md")
    ms_dir = BOARD.parent
    if ms_dir.is_dir():
        try:
            for p in sorted(ms_dir.glob("*.md")):
                stat_entry("m:" + p.name, p)
        except OSError:
            pass
    for sub, folder in (("h", HANDOFF), ("r", HANDOFF / "ready"), ("s", HANDOFF / "snapshots")):
        if folder.is_dir():
            try:
                for p in sorted(folder.iterdir()):
                    if p.is_file():
                        if sub == "h" and (p.name == STATE.name or p.name.startswith(".")):
                            continue
                        stat_entry(f"{sub}:{p.name}", p)
            except OSError:
                pass
    return hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()[:16]


class ProgressServer(ThreadingHTTPServer):
    """Local-only server. Its instance marker distinguishes it from other programs on the same port."""

    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def __init__(self, port: int, instance: str, clock=time.monotonic, data_clock=time.time):
        self.stop_event = threading.Event()
        super().__init__((HOST, port), ProgressHandler)
        self.instance = instance
        self.clock = clock
        self.data_clock = data_clock
        self.last_request = clock()
        self.timeout = 0.35

    def idle(self) -> bool:
        return self.clock() - self.last_request >= IDLE_SECONDS

    def server_close(self) -> None:
        if hasattr(self, "stop_event"):
            self.stop_event.set()
        super().server_close()

    def handle_error(self, request, client_address) -> None:
        # A closed window can disconnect during a refresh. Avoid dumping request details.
        pass


class ProgressHandler(BaseHTTPRequestHandler):
    def setup(self) -> None:
        self.request.settimeout(4)
        super().setup()

    def log_message(self, format, *args) -> None:
        pass

    def _allowed_host(self) -> bool:
        port = self.server.server_port
        return self.headers.get_all("Host", []) in ([f"{HOST}:{port}"], [f"localhost:{port}"])

    def _send(self, code: int, kind: str, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(body) if self.command != "HEAD" else 0))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'")
        self.send_header("X-Content-Type-Options", "nosniff")
        if code == 200:
            self.send_header("X-Progress-Instance", self.server.instance)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _stream_events(self) -> None:
        self.request.settimeout(5)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Progress-Instance", self.server.instance)
        self.end_headers()
        try:
            last_token = _watch_fingerprint(self.server.data_clock)
            self.wfile.write(b": connected\n\n")
            self.wfile.flush()
            last_ping = time.monotonic()
            while not self.server.stop_event.is_set() and not self.server.idle():
                if self.server.stop_event.wait(0.35):
                    break
                token = _watch_fingerprint(self.server.data_clock)
                if token != last_token:
                    last_token = token
                    self.server.last_request = self.server.clock()
                    self.wfile.write(f"event: change\ndata: {token}\n\n".encode("utf-8"))
                    self.wfile.flush()
                    last_ping = time.monotonic()
                elif time.monotonic() - last_ping >= 15:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    self.server.last_request = self.server.clock()
                    last_ping = time.monotonic()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError, OSError):
            pass

    def send_error(self, code, message=None, explain=None) -> None:
        if not hasattr(self, "headers"):
            super().send_error(code)
            return
        self._send(404 if self._allowed_host() else 403, "text/plain", b"Unavailable")

    def do_GET(self) -> None:
        if not self._allowed_host():
            self._send(403, "text/plain", b"Forbidden")
            return
        # BaseHTTPRequestHandler normalizes leading slashes. Require the literal route on the wire.
        target = self.requestline.split()[1]
        if target not in ("/", "/data.json", "/events"):
            self._send(404, "text/plain", b"Not found")
            return
        if self.headers.get("X-Progress-Probe") != self.server.instance:
            self.server.last_request = self.server.clock()
        if target == "/events":
            self._stream_events()
            return
        if target == "/":
            self._send(200, "text/html", PAGE.encode("utf-8"))
            return
        try:
            body = json.dumps(build_data(self.server.data_clock()), ensure_ascii=False).encode("utf-8")
        except (OSError, ValueError, RuntimeError):
            self._send(503, "text/plain", b"Progress unavailable")
            return
        self._send(200, "application/json", body)


def _read_state() -> dict:
    for attempt in range(3):
        try:
            text = STATE.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            return {}
        except PermissionError:
            if attempt == 2:
                return {}
            time.sleep(0.02)
            continue
        except (OSError, UnicodeError):
            return {}
        try:
            value = json.loads(text)
            return value if isinstance(value, dict) else {}
        except (ValueError, RecursionError):
            return {}
    return {}


def _write_state(info: dict) -> None:
    _atomic_write_json(STATE, info, ".progress-")


def _write_heartbeat(instance: str) -> bool:
    try:
        with _try_operation() as locked:
            if not locked:
                return False
            state = _read_state()
            if state.get("instance") != instance or state.get("stop"):
                return False
            _write_state({**state, "beat": time.time()})
            return True
    except OSError:
        return False


def bind_server(instance: str, clock=time.monotonic, data_clock=time.time) -> ProgressServer:
    for port in PORTS:
        try:
            return ProgressServer(port, instance, clock, data_clock)
        except OSError:
            continue
    raise OSError("No progress window port is available.")


def serve(instance: str) -> int:
    with bind_server(instance) as server:
        started = time.time()
        _write_state({
            "port": server.server_port,
            "pid": os.getpid(),
            "started": started,
            "beat": started,
            "instance": instance,
        })
        last_beat = time.monotonic()
        try:
            while not server.idle():
                state = _read_state()
                if state.get("instance") != instance or state.get("stop"):
                    break
                now_mono = time.monotonic()
                if now_mono - last_beat >= HEARTBEAT_INTERVAL:
                    if _write_heartbeat(instance):
                        last_beat = now_mono
                server.handle_request()
        finally:
            server.stop_event.set()
            if _read_state().get("instance") == instance:
                STATE.unlink(missing_ok=True)
    return 0


def _valid_state(info: dict) -> bool:
    port, instance, pid = info.get("port"), info.get("instance"), info.get("pid")
    if not isinstance(port, int) or isinstance(port, bool) or port not in PORTS:
        return False
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    return isinstance(instance, str) and re.fullmatch(r"[0-9a-f]{32}", instance) is not None


def _fresh_heartbeat(info: dict, now: float | None = None) -> bool:
    if not _valid_state(info):
        return False
    beat = info.get("beat")
    if not isinstance(beat, (int, float)) or isinstance(beat, bool) or not math.isfinite(beat):
        return False
    age = (time.time() if now is None else float(now)) - float(beat)
    return -5.0 <= age <= HEARTBEAT_MAX_AGE


def _probe(info: dict) -> bool:
    if not _valid_state(info):
        return False
    port, instance = info["port"], info["instance"]
    connection = HTTPConnection(HOST, port, timeout=2)
    try:
        connection.request("GET", "/data.json", headers={"X-Progress-Probe": instance})
        response = connection.getresponse()
        raw = response.read()
        if response.status != 200 or response.getheader("X-Progress-Instance") != instance:
            return False
        payload = json.loads(raw.decode("utf-8"))
        return isinstance(payload, dict) and "milestone" in payload
    except (OSError, HTTPException, ValueError, UnicodeDecodeError):
        return False
    finally:
        connection.close()


def _is_running(info: dict) -> bool:
    if info.get("stop"):
        return False
    return _probe(info) or _fresh_heartbeat(info)


@contextmanager
def _try_operation():
    """Try to acquire the progress window lock without waiting."""
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
        kernel.CreateMutexW.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.ReleaseMutex.argtypes = kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        name = hashlib.sha256(os.path.normcase(str(ROOT)).encode()).hexdigest()
        handle = kernel.CreateMutexW(None, False, "Local\\KitProgress-" + name)
        if not handle:
            yield False
            return
        acquired = False
        try:
            acquired = kernel.WaitForSingleObject(handle, 0) in (0, 128)
            yield acquired
        finally:
            if acquired:
                kernel.ReleaseMutex(handle)
            kernel.CloseHandle(handle)
    else:
        import fcntl
        HANDOFF.mkdir(parents=True, exist_ok=True)
        with (HANDOFF / "report-watch-progress-lock").open("a+b") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                yield False
                return
            yield True


@contextmanager
def _operation():
    """Serialize open and stop requests from different panels for this project."""
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateMutexW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
        kernel.CreateMutexW.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.ReleaseMutex.argtypes = kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        name = hashlib.sha256(os.path.normcase(str(ROOT)).encode()).hexdigest()
        handle = kernel.CreateMutexW(None, False, "Local\\KitProgress-" + name)
        if not handle:
            raise OSError("Could not coordinate the progress window.")
        acquired = False
        try:
            acquired = kernel.WaitForSingleObject(handle, 20000) in (0, 128)
            if not acquired:
                raise OSError("The progress window is already opening.")
            yield
        finally:
            if acquired:
                kernel.ReleaseMutex(handle)
            kernel.CloseHandle(handle)
    else:
        import fcntl
        HANDOFF.mkdir(parents=True, exist_ok=True)
        with (HANDOFF / "report-watch-progress-lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield


def _spawn_server() -> dict:
    instance = secrets.token_hex(16)
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    process = subprocess.Popen(
        [sys.executable, "-B", str(Path(__file__).resolve()), "_serve", instance],
        cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options,
    )
    deadline = time.monotonic() + 8
    while process.poll() is None and time.monotonic() < deadline:
        info = _read_state()
        if info.get("instance") == instance and _probe(info):
            return info
        time.sleep(0.08)
    if process.poll() is None:
        process.terminate()
    raise OSError("The local progress server did not start.")


def _edge() -> Path | None:
    if os.name != "nt":
        return None
    for variable in ("ProgramFiles(x86)", "ProgramW6432", "ProgramFiles"):
        base = os.environ.get(variable)
        if base:
            candidate = Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if candidate.is_file():
                return candidate
    return None


def _profile_processes() -> set[int]:
    if os.name != "nt":
        return set()
    script = r"""
$p = [regex]::Escape($env:KIT_PROGRESS_PROFILE)
$exact = '(?i)(?:^|\s)(?:"--user-data-dir=' + $p + '"|--user-data-dir="' + $p + '"|--user-data-dir=' + $p + ')(?=\s|$)'
Get-CimInstance Win32_Process -Filter "Name = 'msedge.exe'" -ErrorAction Stop |
  Where-Object { $_.CommandLine -match $exact -and $_.CommandLine -notmatch '(?:^|\s)--type=' } |
  ForEach-Object { $_.ProcessId }
"""
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            env={**os.environ, "KIT_PROGRESS_PROFILE": str(PROFILE)}, capture_output=True, text=True,
            timeout=6, check=False, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return {int(line) for line in result.stdout.splitlines() if line.strip().isdigit()} if result.returncode == 0 else set()
    except (OSError, subprocess.TimeoutExpired):
        return set()


def _windows(pids: set[int]) -> list[int]:
    if os.name != "nt" or not pids:
        return []
    gui = ctypes.WinDLL("user32", use_last_error=True)
    windows = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    gui.EnumWindows.argtypes = (callback_type, wintypes.LPARAM)
    gui.IsWindowVisible.argtypes = (wintypes.HWND,)
    gui.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))

    @callback_type
    def collect(handle, _):
        pid = wintypes.DWORD()
        gui.GetWindowThreadProcessId(handle, ctypes.byref(pid))
        if pid.value in pids and gui.IsWindowVisible(handle):
            windows.append(handle)
        return True

    gui.EnumWindows(collect, 0)
    return windows


def _launch_edge(edge: Path, url: str) -> int:
    return subprocess.Popen(
        [str(edge), f"--app={url}", f"--user-data-dir={PROFILE}", "--window-size=460,800",
         "--no-first-run", "--no-default-browser-check", *EDGE_PROFILE_FLAGS],
        cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).pid


def _url(info: dict) -> str:
    return f"http://{HOST}:{info['port']}/"


def open_progress() -> int:
    with _operation():
        info = _read_state()
        probed = not info.get("stop") and _probe(info)
        if not probed and not info.get("stop") and _fresh_heartbeat(info):
            print("PROGRESS WINDOW: " + _url(info))
            return 0
        if not probed:
            info = _spawn_server()
        print("PROGRESS WINDOW: " + _url(info))
        edge = _edge()
        if edge is None:
            print("WINDOW SKIPPED: Edge not found")
            return 0
        processes = _profile_processes()
        stored_pid = info.get("window_pid")
        candidates = processes | ({stored_pid} if isinstance(stored_pid, int) else set())
        if _windows(candidates) or _opening_window(info):
            return 0
        try:
            pid = _launch_edge(edge, _url(info))
        except OSError:
            print("WINDOW SKIPPED: Edge could not open the page")
            return 0
        info["window_pid"] = next(iter(processes), pid)
        info["opened_at"] = time.time()
        _write_state(info)
    return 0


def _opening_window(info: dict) -> bool:
    stamp = info.get("opened_at")
    return isinstance(stamp, (int, float)) and 0 <= time.time() - stamp < 8


def stop_progress() -> int:
    with _operation():
        info = _read_state()
        pid = info.get("window_pid")
        if isinstance(pid, int) and pid in _profile_processes():
            gui = ctypes.WinDLL("user32", use_last_error=True)
            gui.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
            for window in _windows({pid}):
                gui.PostMessageW(window, 0x0010, 0, 0)
        probed = _probe(info)
        if probed or _fresh_heartbeat(info):
            _write_state({**info, "stop": True})
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                current = _read_state()
                if current.get("instance") != info.get("instance"):
                    break
                if probed and not _probe(info):
                    break
                time.sleep(0.08)
    print("PROGRESS WINDOW: stopped")
    return 0


def main(argv: list[str] | None = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] == "track":
        rest = raw_args[1:]
        if "--" not in rest:
            print('Use: progress.py track "<label>" -- <command ...>')
            return 2
        sep = rest.index("--")
        label_parts = rest[:sep]
        cmd = rest[sep + 1:]
        if len(label_parts) != 1 or not cmd:
            print('Use: progress.py track "<label>" -- <command ...>')
            return 2
        return track_command(label_parts[0], cmd)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("open", "stop", "status", "step", "track", "_serve"))
    parser.add_argument("value", nargs="?")
    parser.add_argument("--waiting-for-owner", dest="waiting_for_owner")
    parser.add_argument("--clear", action="store_true")
    args = parser.parse_args(raw_args)
    try:
        if args.command == "step":
            if args.clear:
                if args.value is not None or args.waiting_for_owner is not None:
                    print("Use: progress.py step --clear")
                    return 2
                return clear_step()
            if args.value is None and args.waiting_for_owner is None:
                print('Use: progress.py step "<text>" [--waiting-for-owner "<what>"] | progress.py step --clear')
                return 2
            return write_step(args.value, args.waiting_for_owner, ensure_server=True)
        if args.clear or args.waiting_for_owner is not None:
            print("Those options are only for progress.py step.")
            return 2
        if args.command == "_serve":
            if not args.value or not re.fullmatch(r"[0-9a-f]{32}", args.value):
                return 2
            return serve(args.value)
        if args.command == "open":
            return open_progress()
        if args.command == "stop":
            return stop_progress()
        info = _read_state()
        print("PROGRESS WINDOW: " + (_url(info) if _is_running(info) else "closed"))
        return 0
    except OSError:
        print("PROGRESS WINDOW: the local window could not be started or stopped")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
