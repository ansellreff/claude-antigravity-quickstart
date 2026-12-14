"""Check usage across Claude Pro, Google AI Pro, and ChatGPT Plus, and pick a role's model.

Usage:
    python scripts/limits.py show
    python scripts/limits.py <role> [--built-by <model>]
    python scripts/limits.py pause --role <role|all> --tool <tool> --until "<date and time>|back" --why "<reason>"
    python scripts/limits.py resume --role <role|all> --tool <tool>

Rules:
    - Reads active plans and the role map from SUBSCRIPTIONS.md (falling back to docs/FALLBACKS.md).
    - Skips plans marked none or paused.
    - At 95% or more of either window (5-hour or weekly), moves to the next backup.
    - A window whose reset time has passed counts as 0%.
    - An unknown reading goes ahead; a plan that looks inactive uses its backups for this job only.
    - For test-designer and reviewer, --built-by <model> skips the model that built the feature
      (except the explicit ChatGPT-only fresh-session Sol fallback in docs/FALLBACKS.md).
    - Reuses saved Google and ChatGPT readings less than 5 minutes old; hard 30s limit per live read.

Exit codes:
    0 = usage shown, or a model was chosen for <role>
    1 = no model available for <role>
    2 = wrong usage or unknown role
"""

from __future__ import annotations

import argparse
from contextlib import nullcontext
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
import threading
import time
from typing import Any, NamedTuple

PROJECT_DIR = Path(__file__).resolve().parents[1]
HANDOFF_DIR = PROJECT_DIR / ".handoff"
LIMITS_CLAUDE_PATH = HANDOFF_DIR / "limits-claude.json"
LIMITS_GOOGLE_PATH = HANDOFF_DIR / "limits-google.json"
LIMITS_CODEX_PATH = HANDOFF_DIR / "limits-codex.json"
PROGRESS_PATH = HANDOFF_DIR / "progress.md"
SUBSCRIPTIONS_PATH = PROJECT_DIR / "SUBSCRIPTIONS.md"
FALLBACKS_PATH = PROJECT_DIR / "docs" / "FALLBACKS.md"
INSTALLED_RECORD_PATH = PROJECT_DIR / ".antigravity-kit" / "installed.json"
AGY_HOME_DIR = PROJECT_DIR / ".tools" / "agy-home"

LIMIT_THRESHOLD = 95.0
CACHE_MAX_AGE_SECONDS = 300.0
READ_TIMEOUT_SECONDS = 30.0
CLAUDE_MISSING_INACTIVE_SECONDS = 24 * 3600.0
PLANS_RECHECK_DAYS = 30

PLAN_ORDER: tuple[str, ...] = ("claude", "google", "codex")
PLAN_LABELS: dict[str, str] = {
    "claude": "Claude Pro",
    "google": "Google AI Pro",
    "codex": "ChatGPT Plus",
}
TOOL_NAMES = {"claude": "Claude Code", "google": "Antigravity", "codex": "Codex"}
TOOL_KEYS = {name.lower(): key for key, name in TOOL_NAMES.items()}
TOOL_KEYS["claude"] = "claude"
PAUSED_ROLES_HEADING = "## Paused roles"
PAUSE_COLUMNS = ("Role", "Tool", "Until", "Why")
PAUSE_TABLE_HEADER = "| Role | Tool | Until | Why |"
PAUSE_TABLE_RULE = "|---|---|---|---|"
VALID_CODEX_PLANS: frozenset[str] = frozenset({
    "plus",
    "pro",
    "team",
    "business",
    "enterprise",
    "edu",
})
SETUP_NAMES_BY_PLANS: dict[frozenset[str], str] = {
    frozenset({"claude", "google", "codex"}): "Claude + Google + ChatGPT",
    frozenset({"claude", "google"}): "Claude + Google",
    frozenset({"claude", "codex"}): "Claude + ChatGPT",
    frozenset({"google", "codex"}): "Google + ChatGPT",
    frozenset({"claude"}): "Claude only",
    frozenset({"google"}): "Google only",
    frozenset({"codex"}): "ChatGPT only",
}
AUTH_ERROR_KEYWORDS: tuple[str, ...] = (
    "not signed in",
    "sign in",
    "signed out",
    "login required",
    "not logged in",
    "please log in",
    "unauthenticated",
    "unauthorized",
    "authentication failed",
    "auth error",
    "invalid credentials",
    "no credentials",
)
MODEL_FAMILIES: tuple[str, ...] = (
    "opus",
    "sonnet",
    "haiku",
    "neon",
    "hydrogen",
    "carbon",
    "sol",
    "astra",
)


def _safe_print(text: str) -> None:
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("ascii", errors="replace").decode("ascii"))


def _parse_version(version_str: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", version_str)
    return tuple(int(p) for p in parts) if parts else (0,)


def _parse_timestamp(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        ts = float(value)
        if ts > 1e12:
            ts /= 1000.0
        return ts
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        try:
            num = float(raw)
            if num > 1e12:
                num /= 1000.0
            return num
        except ValueError:
            pass
        try:
            iso = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
            dt = datetime.fromisoformat(iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
        except ValueError:
            return None
    return None


def _parse_human_date(text: str) -> date | None:
    cleaned = text.strip().strip("`").strip()
    if not cleaned:
        return None
    # Take leading date portion if followed by parenthetical notes like "(by /start-project)".
    cleaned = cleaned.split("(", 1)[0].strip()
    for fmt in ("%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    iso_m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", cleaned)
    if iso_m:
        try:
            return datetime.strptime(iso_m.group(1), "%Y-%m-%d").date()
        except ValueError:
            pass
    dmy_m = re.search(r"\b(\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b", cleaned)
    if dmy_m:
        for fmt in ("%d %b %Y", "%d %B %Y"):
            try:
                return datetime.strptime(dmy_m.group(1), fmt).date()
            except ValueError:
                continue
    return None


def _format_reset(ts: float | None) -> str:
    if ts is None:
        return "unknown time"
    try:
        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except (OSError, OverflowError, ValueError):
        return "unknown time"


def _format_pct(pct: float) -> str:
    clamped = max(0.0, float(pct))
    if abs(clamped - round(clamped)) < 0.05:
        return f"{int(round(clamped))}%"
    return f"{clamped:.1f}%"


def _is_dash_or_empty(cell: str) -> bool:
    s = cell.strip()
    return not s or s in ("-", "--", "—", "–", "none", "None", "N/A", "n/a")


def _split_md_row(line: str) -> list[str] | None:
    stripped = line.strip()
    if not stripped.startswith("|"):
        return None
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    cells = [c.strip() for c in stripped[1:].split("|")]
    if not cells:
        return None
    if all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells if c):
        return None
    return cells


class RolePause(NamedTuple):
    role: str
    plan: str
    until: str
    why: str
    end: datetime | None


def _local_pause_end(value: str, *, allow_date: bool = False) -> datetime | None:
    for pattern in ("%d %b %Y %H:%M", "%d %B %Y %H:%M", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(value, pattern)
        except ValueError:
            continue
    if allow_date and ":" not in value:
        day = _parse_human_date(value)
        if day is not None and day < date.max:
            return datetime.combine(day + timedelta(days=1), datetime.min.time())
    return None


def _pause_rows_span(lines: list[str], *, strict: bool = False) -> tuple[int, int] | None:
    for index, line in enumerate(lines):
        if line.strip().casefold() != PAUSED_ROLES_HEADING.casefold():
            continue
        header = index + 1
        while header < len(lines) and not lines[header].strip():
            header += 1
        cells = _split_md_row(lines[header]) if header < len(lines) else None
        separator = lines[header + 1].strip() if header + 1 < len(lines) else ""
        if (
            cells is None
            or [cell.lower() for cell in cells] != [column.lower() for column in PAUSE_COLUMNS]
            or re.fullmatch(r"\|(?:\s*:?-{2,}:?\s*\|){4}", separator) is None
        ):
            if strict:
                raise ValueError("The Paused roles table needs its Role, Tool, Until and Why headings.")
            return None
        start = header + 2
        end = start
        while end < len(lines) and lines[end].lstrip().startswith("|"):
            end += 1
        return start, end
    return None


def _read_role_pauses(text: str) -> list[RolePause]:
    lines = text.splitlines()
    span = _pause_rows_span(lines)
    if span is None:
        return []
    pauses = []
    for line in lines[span[0]:span[1]]:
        cells = _split_md_row(line)
        if cells is None or len(cells) != 4:
            continue
        role, tool, until, why = cells
        plan = TOOL_KEYS.get(tool.lower())
        end = _local_pause_end(until)
        if role and plan and (until.lower() == "back" or end is not None):
            pauses.append(RolePause(role.lower(), plan, until, why, end))
    return pauses


def _running_pause(pauses: list[RolePause], role: str, plan: str, now: datetime) -> RolePause | None:
    for pause in pauses:
        if pause.plan == plan and pause.role in (role, "all") and (pause.end is None or now < pause.end):
            return pause
    return None


def _pause_description(pause: RolePause) -> str:
    end = "the tool is back" if pause.end is None else pause.until
    role = "all roles" if pause.role == "all" else pause.role
    return f"{TOOL_NAMES[pause.plan]} paused for {role} until {end}"


def _map_plan_name(text: str) -> str | None:
    low = text.lower()
    if "claude" in low or "opus" in low or "sonnet" in low or "haiku" in low:
        return "claude"
    if "google" in low or "gemini" in low or "antigravity" in low or "neon" in low or "hydrogen" in low or "carbon" in low:
        return "google"
    if "chatgpt" in low or "codex" in low or "openai" in low or "gpt-" in low or re.search(r"\b(sol|astra)\b", low):
        return "codex"
    return None


def identify_model_family(text: str) -> str | None:
    """Return the canonical short model name (opus, sonnet, haiku, neon, hydrogen, carbon, sol, astra)."""
    if not text:
        return None
    # Check before any parenthetical note first (e.g. "Gemini 4 Hydrogen, Antigravity (Neon when Hydrogen builds)").
    for part in (text.split("(", 1)[0], text):
        low = part.lower()
        for fam in MODEL_FAMILIES:
            if re.search(rf"\b{fam}\b", low):
                return fam
    return None


def _parse_fallbacks_setups(path: Path) -> dict[str, dict[str, list[str]]]:
    """Parse '### Setup: <name>' tables from docs/FALLBACKS.md."""
    setups: dict[str, dict[str, list[str]]] = {}
    if not path.is_file():
        return setups
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return setups

    current_setup: str | None = None
    for line in text.splitlines():
        m = re.match(r"^###\s+Setup:\s*(.+?)\s*$", line.strip())
        if m:
            current_setup = m.group(1).strip()
            setups.setdefault(current_setup, {})
            continue
        if line.strip().startswith("## "):
            current_setup = None
            continue
        if current_setup is None:
            continue
        cells = _split_md_row(line)
        if not cells or len(cells) < 2:
            continue
        role = cells[0].strip().strip("`").lower()
        if role in ("role", "#"):
            continue
        choices = [c.strip() for c in cells[1:4] if not _is_dash_or_empty(c)]
        if role and choices:
            setups[current_setup][role] = choices
    return setups


def parse_subscriptions(path: Path, today: date, *, now: datetime | None = None) -> dict[str, Any]:
    """Read plan statuses, active setup, last-checked date, and role map from SUBSCRIPTIONS.md."""
    plans: dict[str, dict[str, Any]] = {
        p: {"status": "active", "raw_status": "active", "paused_until": None, "pause_passed": False}
        for p in PLAN_ORDER
    }
    roles: dict[str, list[str]] = {}
    last_checked_raw = ""
    last_checked_date: date | None = None
    active_setup = ""
    text = ""
    local_now = now if now is not None else datetime.combine(today, datetime.now().time())

    if path.is_file():
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            text = ""
        section = "top"
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.lower().startswith("last checked:"):
                last_checked_raw = stripped.split(":", 1)[1].strip()
                last_checked_date = _parse_human_date(last_checked_raw)
                continue
            if stripped.lower().startswith("active setup:"):
                active_setup = stripped.split(":", 1)[1].strip()
                continue
            if re.match(r"^##\s+roles\s+in\s+this\s+project\b", stripped, re.IGNORECASE):
                section = "roles"
                continue
            if stripped.startswith("## "):
                section = "other"
                continue

            cells = _split_md_row(line)
            if not cells or len(cells) < 2:
                continue

            if section == "top":
                first_low = cells[0].strip().lower()
                if first_low == "plan":
                    continue
                plan_key = _map_plan_name(cells[0])
                if plan_key is None:
                    continue
                raw_status = cells[1].strip().strip("`").strip()
                low_status = raw_status.lower()
                if low_status == "none":
                    plans[plan_key] = {
                        "status": "none",
                        "raw_status": raw_status,
                        "paused_until": None,
                        "pause_passed": False,
                    }
                elif low_status.startswith("paused"):
                    until_text = re.sub(r"^paused(?:\s+until)?\s*", "", raw_status, flags=re.IGNORECASE)
                    end = _local_pause_end(until_text, allow_date=True)
                    plans[plan_key] = {
                        "status": "paused",
                        "raw_status": raw_status,
                        "paused_until": _parse_human_date(until_text),
                        "pause_passed": end is not None and local_now >= end,
                    }
                else:
                    plans[plan_key] = {
                        "status": "active",
                        "raw_status": raw_status or "active",
                        "paused_until": None,
                        "pause_passed": False,
                    }
            elif section == "roles":
                role_key = cells[0].strip().strip("`").lower()
                if role_key in ("role", "#"):
                    continue
                choices = [c.strip() for c in cells[1:4] if not _is_dash_or_empty(c)]
                if role_key and choices:
                    roles[role_key] = choices

    fallbacks = _parse_fallbacks_setups(FALLBACKS_PATH)
    active_plans = frozenset(p for p in PLAN_ORDER if plans[p]["status"] == "active")
    if not roles and active_plans in SETUP_NAMES_BY_PLANS:
        setup_name = SETUP_NAMES_BY_PLANS[active_plans]
        roles = dict(fallbacks.get(setup_name, {}))

    return {
        "plans": plans,
        "roles": roles,
        "fallbacks": fallbacks,
        "active_setup": active_setup,
        "active_plans": active_plans,
        "last_checked_raw": last_checked_raw,
        "last_checked_date": last_checked_date,
        "role_pauses": _read_role_pauses(text),
    }


def _make_window(label: str, raw_used: float, resets_at: float | None, now: float) -> dict[str, Any]:
    raw_val = max(0.0, float(raw_used))
    reset_passed = resets_at is not None and resets_at <= now
    effective = 0.0 if reset_passed else raw_val
    return {
        "label": label,
        "raw_used": raw_val,
        "used": effective,
        "resets_at": resets_at,
        "reset_passed": reset_passed,
    }


def _cache_is_fresh(data: dict[str, Any], path: Path, now: float) -> bool:
    saved_at = _parse_timestamp(data.get("saved_at"))
    if saved_at is None:
        try:
            saved_at = path.stat().st_mtime
        except OSError:
            return False
    return (now - saved_at) < CACHE_MAX_AGE_SECONDS


def _write_json_safe(path: Path, data: dict[str, Any]) -> None:
    if not INSTALLED_RECORD_PATH.is_file():
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
    except OSError:
        try:
            path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass


def _load_json_dict(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _looks_like_auth_error(text: str) -> bool:
    low = text.lower()
    return any(kw in low for kw in AUTH_ERROR_KEYWORDS)


def read_claude_limits(now: float) -> dict[str, Any]:
    """Read Claude Pro usage from .handoff/limits-claude.json."""
    data = _load_json_dict(LIMITS_CLAUDE_PATH)
    if data is not None:
        src = data.get("rate_limits") if isinstance(data.get("rate_limits"), dict) else data
        windows: dict[str, dict[str, Any]] = {}
        label_map = {"five_hour": "5h", "seven_day": "week"}
        for key, val in src.items():
            if not isinstance(key, str) or not isinstance(val, dict):
                continue
            if key not in ("five_hour", "seven_day") and not key.startswith("seven_day_"):
                continue
            pct = val.get("used_percentage")
            if isinstance(pct, bool) or not isinstance(pct, (int, float)):
                continue
            resets_at = _parse_timestamp(val.get("resets_at"))
            if key in label_map:
                label = label_map[key]
            else:
                suffix = key[len("seven_day_"):].replace("_", " ")
                label = f"{suffix} week"
            windows[key] = _make_window(label, float(pct), resets_at, now)

        if windows:
            return {
                "plan": "claude",
                "state": "ok",
                "reason": "",
                "plan_type": None,
                "windows": windows,
            }

        ref_ts = _parse_timestamp(data.get("missing_since")) or _parse_timestamp(data.get("saved_at"))
        if ref_ts is None:
            try:
                ref_ts = LIMITS_CLAUDE_PATH.stat().st_mtime
            except OSError:
                ref_ts = now
        if (now - ref_ts) > CLAUDE_MISSING_INACTIVE_SECONDS:
            return {
                "plan": "claude",
                "state": "looks_inactive",
                "reason": "Claude reading missing for more than 24 hours",
                "plan_type": None,
                "windows": {},
            }

    # File missing: check if the kit has been installed here for > 24 hours without ever getting a Claude reading.
    if not LIMITS_CLAUDE_PATH.exists() and INSTALLED_RECORD_PATH.is_file():
        try:
            age = now - INSTALLED_RECORD_PATH.stat().st_mtime
        except OSError:
            age = 0.0
        if age > CLAUDE_MISSING_INACTIVE_SECONDS:
            return {
                "plan": "claude",
                "state": "looks_inactive",
                "reason": "Claude reading missing for more than 24 hours",
                "plan_type": None,
                "windows": {},
            }

    return {
        "plan": "claude",
        "state": "unknown",
        "reason": "no Claude reading yet (appears after first reply)",
        "plan_type": None,
        "windows": {},
    }


def _extract_google_windows_from_raw(payload: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], str | None]:
    """Parse agy usage --json output, reading only the 'Gemini Models' group."""
    groups: Any = None
    cmd = payload.get("command")
    if isinstance(cmd, dict) and isinstance(cmd.get("data"), dict):
        groups = cmd["data"].get("groups")
    if groups is None and isinstance(payload.get("data"), dict):
        groups = payload["data"].get("groups")
    if groups is None:
        groups = payload.get("groups")
    if not isinstance(groups, list):
        return {}, None

    gemini_group: dict[str, Any] | None = None
    for grp in groups:
        if not isinstance(grp, dict):
            continue
        name = str(grp.get("name", "")).strip()
        if name.lower() == "gemini models":
            gemini_group = grp
            break
    if gemini_group is None:
        for grp in groups:
            if isinstance(grp, dict) and "gemini" in str(grp.get("name", "")).lower():
                gemini_group = grp
                break
    if gemini_group is None:
        return {}, None

    buckets = gemini_group.get("buckets")
    if not isinstance(buckets, list):
        return {}, str(gemini_group.get("name", "Gemini Models"))

    extracted: dict[str, dict[str, Any]] = {}
    for bucket in buckets:
        if not isinstance(bucket, dict):
            continue
        bid = str(bucket.get("id", "")).strip()
        rem = bucket.get("remaining_fraction")
        if isinstance(rem, bool) or not isinstance(rem, (int, float)):
            continue
        used_pct = round(max(0.0, min(100.0, 100.0 * (1.0 - float(rem)))), 4)
        reset_raw = bucket.get("reset_time")
        resets_at = _parse_timestamp(reset_raw)
        low_id = bid.lower()
        if low_id == "gemini-5h" or "5h" in low_id:
            key = "five_hour"
        elif low_id == "gemini-weekly" or "week" in low_id:
            key = "weekly"
        else:
            key = bid or f"bucket_{len(extracted)}"
        entry: dict[str, Any] = {
            "id": bid,
            "remaining_fraction": float(rem),
            "used_percentage": used_pct,
        }
        if isinstance(reset_raw, str) and reset_raw.strip():
            entry["reset_time"] = reset_raw.strip()
        if resets_at is not None:
            entry["resets_at"] = int(resets_at)
        extracted[key] = entry

    return extracted, str(gemini_group.get("name", "Gemini Models"))


def _parse_google_cache_dict(data: dict[str, Any], now: float) -> dict[str, Any]:
    if data.get("signed_in") is False or (isinstance(data.get("auth_error"), str) and data["auth_error"].strip()):
        reason = str(data.get("auth_error") or "Antigravity is not signed in").strip()
        return {
            "plan": "google",
            "state": "looks_inactive",
            "reason": reason,
            "plan_type": None,
            "windows": {},
        }

    # Support raw agy JSON saved directly in limits-google.json as well as our normalized format.
    raw_windows, _ = _extract_google_windows_from_raw(data)
    source = raw_windows if raw_windows else data

    windows: dict[str, dict[str, Any]] = {}
    label_map = {"five_hour": "5h", "weekly": "week", "seven_day": "week"}
    for key, val in source.items():
        if key in ("saved_at", "group", "signed_in", "auth_error", "command", "data", "groups"):
            continue
        if not isinstance(val, dict):
            continue
        pct = val.get("used_percentage")
        if isinstance(pct, bool) or not isinstance(pct, (int, float)):
            rem = val.get("remaining_fraction")
            if not isinstance(rem, bool) and isinstance(rem, (int, float)):
                pct = round(max(0.0, min(100.0, 100.0 * (1.0 - float(rem)))), 4)
            else:
                continue
        resets_at = _parse_timestamp(val.get("resets_at"))
        if resets_at is None:
            resets_at = _parse_timestamp(val.get("reset_time"))
        label = label_map.get(key, key)
        windows[key] = _make_window(label, float(pct), resets_at, now)

    if windows:
        return {
            "plan": "google",
            "state": "ok",
            "reason": "",
            "plan_type": None,
            "windows": windows,
        }
    return {
        "plan": "google",
        "state": "unknown",
        "reason": "no Gemini usage buckets in reading",
        "plan_type": None,
        "windows": {},
    }


def _find_real_userprofile() -> Path:
    up = os.environ.get("USERPROFILE", "").strip()
    if up:
        return Path(up)
    return Path.home()


def _parse_json_from_output(text: str) -> dict[str, Any] | None:
    stripped = text.strip()
    if not stripped:
        return None
    try:
        obj = json.loads(stripped)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end > start:
        try:
            obj = json.loads(stripped[start:end + 1])
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass
    return None


def read_google_limits(now: float) -> dict[str, Any]:
    """Read Google AI Pro usage from cache (<5 min) or agy.exe usage --json."""
    cached = _load_json_dict(LIMITS_GOOGLE_PATH)
    if cached is not None and _cache_is_fresh(cached, LIMITS_GOOGLE_PATH, now):
        return _parse_google_cache_dict(cached, now)

    real_profile = _find_real_userprofile()
    agy_exe = real_profile / ".gemini" / "bin" / "agy.exe"
    if not agy_exe.is_file():
        return {
            "plan": "google",
            "state": "unknown",
            "reason": "agy.exe not found",
            "plan_type": None,
            "windows": {},
        }

    # Use a temporary home when the kit scripts are run outside an installed project.
    try:
        home_context = (
            nullcontext(AGY_HOME_DIR) if INSTALLED_RECORD_PATH.is_file() else TemporaryDirectory(prefix="agy-home-")
        )
        with home_context as home:
            agy_home = Path(home)
            roaming = agy_home / "AppData" / "Roaming"
            local_app = agy_home / "AppData" / "Local"
            temp_dir = agy_home / "Temp"
            for folder in (roaming, local_app, temp_dir):
                folder.mkdir(parents=True, exist_ok=True)

            child_env = os.environ.copy()
            child_env.update(
                USERPROFILE=str(agy_home),
                HOME=str(agy_home),
                APPDATA=str(roaming),
                LOCALAPPDATA=str(local_app),
                TEMP=str(temp_dir),
                TMP=str(temp_dir),
            )
            proc = subprocess.run(
                [str(agy_exe), "usage", "--json"],
                env=child_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=READ_TIMEOUT_SECONDS,
                check=False,
            )
    except subprocess.TimeoutExpired:
        return {
            "plan": "google",
            "state": "unknown",
            "reason": "agy usage timed out after 30s",
            "plan_type": None,
            "windows": {},
        }
    except OSError as exc:
        return {
            "plan": "google",
            "state": "unknown",
            "reason": f"could not run agy.exe ({exc.strerror or exc})",
            "plan_type": None,
            "windows": {},
        }

    combined = f"{proc.stdout}\n{proc.stderr}"
    if proc.returncode != 0:
        if _looks_like_auth_error(combined):
            reason = "Antigravity is not signed in"
            _write_json_safe(
                LIMITS_GOOGLE_PATH,
                {"saved_at": int(now), "signed_in": False, "auth_error": reason},
            )
            return {
                "plan": "google",
                "state": "looks_inactive",
                "reason": reason,
                "plan_type": None,
                "windows": {},
            }
        return {
            "plan": "google",
            "state": "unknown",
            "reason": f"agy usage exited with code {proc.returncode}",
            "plan_type": None,
            "windows": {},
        }

    payload = _parse_json_from_output(proc.stdout)
    if payload is None:
        if _looks_like_auth_error(combined):
            reason = "Antigravity is not signed in"
            _write_json_safe(
                LIMITS_GOOGLE_PATH,
                {"saved_at": int(now), "signed_in": False, "auth_error": reason},
            )
            return {
                "plan": "google",
                "state": "looks_inactive",
                "reason": reason,
                "plan_type": None,
                "windows": {},
            }
        return {
            "plan": "google",
            "state": "unknown",
            "reason": "could not read JSON from agy usage",
            "plan_type": None,
            "windows": {},
        }

    extracted, group_name = _extract_google_windows_from_raw(payload)
    if not extracted:
        if _looks_like_auth_error(combined):
            reason = "Antigravity is not signed in"
            _write_json_safe(
                LIMITS_GOOGLE_PATH,
                {"saved_at": int(now), "signed_in": False, "auth_error": reason},
            )
            return {
                "plan": "google",
                "state": "looks_inactive",
                "reason": reason,
                "plan_type": None,
                "windows": {},
            }
        return {
            "plan": "google",
            "state": "unknown",
            "reason": "Gemini Models group not found in agy usage output",
            "plan_type": None,
            "windows": {},
        }

    record: dict[str, Any] = {
        "saved_at": int(now),
        "group": group_name or "Gemini Models",
    }
    record.update(extracted)
    _write_json_safe(LIMITS_GOOGLE_PATH, record)
    return _parse_google_cache_dict(record, now)


def find_codex_exe(userprofile: Path | None = None) -> Path | None:
    """Locate codex.exe in the newest openai.chatgpt-* VS Code extension folder."""
    base = userprofile if userprofile is not None else _find_real_userprofile()
    ext_dir = base / ".vscode" / "extensions"
    if not ext_dir.is_dir():
        return None
    candidates: list[tuple[tuple[int, ...], str, Path]] = []
    try:
        children = list(ext_dir.iterdir())
    except OSError:
        return None
    for child in children:
        if not child.is_dir():
            continue
        low_name = child.name.lower()
        if not low_name.startswith("openai.chatgpt-"):
            continue
        ver_str = child.name[len("openai.chatgpt-"):].split("-", 1)[0]
        exe_candidates = (
            child / "bin" / "windows-x86_64" / "codex.exe",
            child / "bin" / "codex.exe",
            child / "bin" / "codex",
        )
        for exe in exe_candidates:
            if exe.is_file():
                candidates.append((_parse_version(ver_str), child.name, exe))
                break
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1]))
    return candidates[-1][2]


def _parse_codex_cache_dict(data: dict[str, Any], now: float) -> dict[str, Any]:
    if data.get("signed_in") is False or (isinstance(data.get("auth_error"), str) and data["auth_error"].strip()):
        reason = str(data.get("auth_error") or "Codex is not signed in").strip()
        return {
            "plan": "codex",
            "state": "looks_inactive",
            "reason": reason,
            "plan_type": data.get("planType") if isinstance(data.get("planType"), str) else None,
            "windows": {},
        }

    src = data.get("rateLimits") if isinstance(data.get("rateLimits"), dict) else data
    plan_type_raw = src.get("planType")
    plan_type = plan_type_raw.strip() if isinstance(plan_type_raw, str) and plan_type_raw.strip() else None
    credits = src.get("credits") if isinstance(src.get("credits"), dict) else None
    login_status = data.get("login_status") if isinstance(data.get("login_status"), str) else None

    windows: dict[str, dict[str, Any]] = {}
    for key, label in (("primary", "5h"), ("secondary", "week")):
        raw_win = src.get(key)
        if not isinstance(raw_win, dict):
            continue
        pct = raw_win.get("usedPercent")
        if isinstance(pct, bool) or not isinstance(pct, (int, float)):
            pct = raw_win.get("used_percent")
        if isinstance(pct, bool) or not isinstance(pct, (int, float)):
            continue
        resets_at = _parse_timestamp(raw_win.get("resetsAt"))
        if resets_at is None:
            resets_at = _parse_timestamp(raw_win.get("resets_at"))
        win_key = "five_hour" if key == "primary" else "weekly"
        windows[win_key] = _make_window(label, float(pct), resets_at, now)

    if plan_type is None or plan_type.lower() not in VALID_CODEX_PLANS:
        shown = plan_type if plan_type is not None else "missing"
        return {
            "plan": "codex",
            "state": "looks_inactive",
            "reason": f"planType is {shown} (needs plus or higher)",
            "plan_type": plan_type,
            "credits": credits,
            "login_status": login_status,
            "windows": windows,
        }

    if not windows:
        return {
            "plan": "codex",
            "state": "unknown",
            "reason": "no usage windows in Codex reading",
            "plan_type": plan_type,
            "credits": credits,
            "login_status": login_status,
            "windows": {},
        }

    return {
        "plan": "codex",
        "state": "ok",
        "reason": "",
        "plan_type": plan_type,
        "credits": credits,
        "login_status": login_status,
        "windows": windows,
    }


def _query_codex_app_server(codex_exe: Path, timeout_seconds: float) -> tuple[dict[str, Any] | None, str | None, bool]:
    """Query codex app-server via JSON-RPC. Return (rate_limits_dict, error_reason, is_auth_error)."""
    try:
        proc = subprocess.Popen(
            [str(codex_exe), "app-server"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        return None, f"could not start codex.exe ({exc.strerror or exc})", False

    line_queue: queue.Queue[str | None] = queue.Queue()

    def _reader() -> None:
        assert proc.stdout is not None
        try:
            for line in proc.stdout:
                line_queue.put(line)
        except Exception:
            pass
        finally:
            line_queue.put(None)

    thread = threading.Thread(target=_reader, daemon=True)
    thread.start()

    deadline = time.monotonic() + timeout_seconds

    def _send(obj: dict[str, Any]) -> None:
        assert proc.stdin is not None
        proc.stdin.write(json.dumps(obj) + "\n")
        proc.stdin.flush()

    def _wait_for_id(target_id: int) -> tuple[dict[str, Any] | None, str | None]:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None, "Codex usage check timed out after 30s"
            try:
                line = line_queue.get(timeout=remaining)
            except queue.Empty:
                return None, "Codex usage check timed out after 30s"
            if line is None:
                return None, "Codex app-server exited before answering"
            stripped = line.strip()
            if not stripped:
                continue
            try:
                msg = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if isinstance(msg, dict) and msg.get("id") == target_id:
                return msg, None

    try:
        _send({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"clientInfo": {"name": "kit-limits", "version": "1"}},
        })
        init_resp, err = _wait_for_id(1)
        if err:
            return None, err, False
        assert init_resp is not None
        if "error" in init_resp:
            err_txt = str(init_resp["error"])
            return None, f"Codex initialize error: {err_txt}", _looks_like_auth_error(err_txt)

        _send({"jsonrpc": "2.0", "method": "initialized"})
        _send({"jsonrpc": "2.0", "id": 2, "method": "account/rateLimits/read", "params": {}})
        rl_resp, err = _wait_for_id(2)
        if err:
            return None, err, False
        assert rl_resp is not None
        if "error" in rl_resp:
            err_txt = str(rl_resp["error"])
            is_auth = _looks_like_auth_error(err_txt)
            reason = "Codex is not signed in" if is_auth else f"Codex rateLimits error: {err_txt}"
            return None, reason, is_auth

        result = rl_resp.get("result")
        if not isinstance(result, dict):
            return None, "unexpected answer from Codex app-server", False
        rate_limits = result.get("rateLimits") if isinstance(result.get("rateLimits"), dict) else result
        return rate_limits, None, False
    except OSError as exc:
        return None, f"Codex communication failed ({exc.strerror or exc})", False
    finally:
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception:
            pass
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2.0)
        except Exception:
            pass


def read_codex_limits(now: float) -> dict[str, Any]:
    """Read ChatGPT Plus usage from cache (<5 min) or codex app-server."""
    cached = _load_json_dict(LIMITS_CODEX_PATH)
    if cached is not None and _cache_is_fresh(cached, LIMITS_CODEX_PATH, now):
        return _parse_codex_cache_dict(cached, now)

    codex_exe = find_codex_exe()
    if codex_exe is None:
        return {
            "plan": "codex",
            "state": "unknown",
            "reason": "Codex extension not found",
            "plan_type": None,
            "windows": {},
        }

    rate_limits, err, is_auth = _query_codex_app_server(codex_exe, READ_TIMEOUT_SECONDS)
    if err or rate_limits is None:
        if is_auth:
            reason = err or "Codex is not signed in"
            _write_json_safe(
                LIMITS_CODEX_PATH,
                {"saved_at": int(now), "signed_in": False, "auth_error": reason},
            )
            return {
                "plan": "codex",
                "state": "looks_inactive",
                "reason": reason,
                "plan_type": None,
                "windows": {},
            }
        return {
            "plan": "codex",
            "state": "unknown",
            "reason": err or "could not read Codex usage",
            "plan_type": None,
            "windows": {},
        }

    record: dict[str, Any] = {"saved_at": int(now)}
    if isinstance(rate_limits.get("planType"), str):
        record["planType"] = rate_limits["planType"]
    if isinstance(rate_limits.get("credits"), dict):
        record["credits"] = rate_limits["credits"]
    for key in ("primary", "secondary"):
        win = rate_limits.get(key)
        if isinstance(win, dict):
            saved_win: dict[str, Any] = {}
            if "usedPercent" in win:
                saved_win["usedPercent"] = win["usedPercent"]
            elif "used_percent" in win:
                saved_win["usedPercent"] = win["used_percent"]
            if "resetsAt" in win:
                saved_win["resetsAt"] = win["resetsAt"]
            elif "resets_at" in win:
                saved_win["resetsAt"] = win["resets_at"]
            if saved_win:
                record[key] = saved_win
    _write_json_safe(LIMITS_CODEX_PATH, record)
    return _parse_codex_cache_dict(record, now)


def read_plan_limits(plan: str, now: float, memo: dict[str, dict[str, Any]]) -> dict[str, Any]:
    if plan in memo:
        return memo[plan]
    if plan == "claude":
        res = read_claude_limits(now)
    elif plan == "google":
        res = read_google_limits(now)
    elif plan == "codex":
        res = read_codex_limits(now)
    else:
        res = {"plan": plan, "state": "unknown", "reason": "unknown plan", "plan_type": None, "windows": {}}
    memo[plan] = res
    return res


def _applicable_windows(plan: str, choice_text: str, reading: dict[str, Any]) -> list[dict[str, Any]]:
    windows: dict[str, dict[str, Any]] = reading.get("windows", {})
    if plan != "claude":
        return list(windows.values())
    selected: list[dict[str, Any]] = []
    for base_key in ("five_hour", "seven_day"):
        if base_key in windows:
            selected.append(windows[base_key])
    fam = identify_model_family(choice_text)
    if fam:
        extra_key = f"seven_day_{fam}"
        if extra_key in windows:
            selected.append(windows[extra_key])
    return selected


def _format_windows_inline(windows: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    for w in windows:
        item = f"{w['label']} {_format_pct(w['used'])}"
        if w.get("reset_passed"):
            item += " (reset passed)"
        parts.append(item)
    return ", ".join(parts) if parts else "no windows"


def _evaluate_choice(
    role: str,
    choice: str,
    subs: dict[str, Any],
    now: float,
    memo: dict[str, dict[str, Any]],
    built_by: str | None,
) -> tuple[bool, str]:
    """Return (allowed, detail_reason) for one candidate model choice."""
    built_family = identify_model_family(built_by) if built_by else None
    choice_family = identify_model_family(choice)

    if role in ("test-designer", "reviewer") and built_family and choice_family == built_family:
        is_chatgpt_only = (
            subs["active_plans"] == frozenset({"codex"})
            or subs.get("active_setup", "").strip().lower() == "chatgpt only"
        )
        allowed_exception = is_chatgpt_only and choice_family == "sol" and "fresh session" in choice.lower()
        if not allowed_exception:
            return False, f"skipped {choice} (same model {built_family} built this feature)"

    plan = _map_plan_name(choice)
    if plan is None:
        return True, "plan unknown - going ahead"

    pause = _running_pause(subs["role_pauses"], role, plan, datetime.fromtimestamp(now))
    if pause is not None:
        return False, _pause_description(pause)

    plan_info = subs["plans"].get(plan, {"status": "active", "raw_status": "active"})
    if plan_info["status"] == "none":
        return False, f"{PLAN_LABELS[plan]} is none in SUBSCRIPTIONS.md"
    if plan_info["status"] == "paused":
        return False, f"{PLAN_LABELS[plan]} is {plan_info['raw_status']} in SUBSCRIPTIONS.md"

    reading = read_plan_limits(plan, now, memo)
    if reading["state"] == "looks_inactive":
        return False, f"{PLAN_LABELS[plan]} looks inactive ({reading['reason']})"
    if reading["state"] == "unknown":
        return True, f"{PLAN_LABELS[plan]}: unknown ({reading['reason']}) - going ahead"

    windows = _applicable_windows(plan, choice, reading)
    blocked = [w for w in windows if w["used"] >= LIMIT_THRESHOLD]
    if blocked:
        hit_parts = [
            f"{w['label']} {_format_pct(w['used'])} (resets {_format_reset(w['resets_at'])})"
            for w in blocked
        ]
        return False, f"{PLAN_LABELS[plan]} at limit: {', '.join(hit_parts)}"

    return True, f"{PLAN_LABELS[plan]}: {_format_windows_inline(windows)} (under 95%)"


def _plan_is_usable_for_fallback(plan: str, subs: dict[str, Any], now: float, memo: dict[str, dict[str, Any]]) -> bool:
    if subs["plans"][plan]["status"] != "active":
        return False
    reading = read_plan_limits(plan, now, memo)
    if reading["state"] == "looks_inactive":
        return False
    if reading["state"] == "unknown":
        return True
    # Base windows (five_hour / seven_day / weekly): if any base window is >= 95%, whole plan is exhausted.
    for key in ("five_hour", "seven_day", "weekly"):
        win = reading["windows"].get(key)
        if win is not None and win["used"] >= LIMIT_THRESHOLD:
            return False
    return True


def cmd_show(now: float, today: date) -> int:
    local_now = datetime.fromtimestamp(now)
    subs = parse_subscriptions(SUBSCRIPTIONS_PATH, today, now=local_now)
    memo: dict[str, dict[str, Any]] = {}
    any_inactive = False
    any_pause_passed = False
    claude_at_limit = False

    for plan in PLAN_ORDER:
        label = PLAN_LABELS[plan]
        pinfo = subs["plans"][plan]
        if pinfo["status"] == "none":
            _safe_print(f"{label}: none (skipped)")
            continue
        if pinfo["status"] == "paused":
            if pinfo.get("pause_passed"):
                any_pause_passed = True
                _safe_print(f"{label}: {pinfo['raw_status']} (date passed - run /subscriptions to confirm)")
            else:
                _safe_print(f"{label}: {pinfo['raw_status']} (skipped)")
            continue

        reading = read_plan_limits(plan, now, memo)
        if reading["state"] == "looks_inactive":
            any_inactive = True
            action = "usage unknown, run /subscriptions" if plan == "google" else "run /subscriptions"
            _safe_print(f"{label}: looks inactive: {reading['reason']} ({action})")
            continue
        if reading["state"] == "unknown":
            _safe_print(f"{label}: unknown ({reading['reason']})")
            continue

        windows = list(reading["windows"].values())
        summary = _format_windows_inline(windows)
        extra = ""
        if plan == "codex" and reading.get("plan_type"):
            extra = f" ({reading['plan_type']})"
        blocked = [w for w in windows if w["used"] >= LIMIT_THRESHOLD]
        if blocked:
            if plan == "claude" and any(
                reading["windows"].get(k) in blocked for k in ("five_hour", "seven_day")
            ):
                claude_at_limit = True
            resets = ", ".join(f"{w['label']} resets {_format_reset(w['resets_at'])}" for w in blocked)
            _safe_print(f"{label}: {summary}{extra} [AT LIMIT >=95%; {resets}]")
        else:
            _safe_print(f"{label}: {summary}{extra}")

    if any_inactive:
        _safe_print(
            "Action: run /subscriptions to update inactive plans "
            "(their roles use backups for this job only; nothing was switched off)."
        )
    if any_pause_passed:
        _safe_print("Action: a paused plan's date has passed; run /subscriptions to confirm whether it is active again.")
    if claude_at_limit:
        _safe_print(
            "Action: Claude Pro is at 95% or more; finish the current step, update the board, "
            "and ask the owner to switch modes (/work-mode 3 or /work-mode 4) until reset."
        )
    _show_role_pauses(subs["role_pauses"], local_now)
    last_date = subs.get("last_checked_date")
    if last_date is not None:
        days_ago = (today - last_date).days
        if days_ago > PLANS_RECHECK_DAYS:
            _safe_print(f"Reminder: plans were last checked {days_ago} days ago; run /subscriptions to confirm.")
    return 0


def _progress_text() -> str:
    try:
        return PROGRESS_PATH.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""


def _append_progress(message: str, now: datetime, existing: str) -> None:
    PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with PROGRESS_PATH.open("a", encoding="utf-8") as stream:
        prefix = "\n" if existing and not existing.endswith("\n") else ""
        stream.write(f"{prefix}- {now:%d %b %Y %H:%M} — {message}\n")


def _show_role_pauses(pauses: list[RolePause], now: datetime) -> None:
    running = [pause for pause in pauses if pause.end is None or now < pause.end]
    if running:
        _safe_print("Paused roles: " + "; ".join(_pause_description(pause) for pause in running))
    ended = [pause for pause in pauses if pause.end is not None and now >= pause.end]
    if not ended:
        return
    try:
        log = _progress_text()
        recorded = {line.partition(" — ")[2] for line in log.splitlines()}
        for pause in ended:
            notice = f"Role pause ended: {_pause_description(pause)}"
            if notice in recorded:
                continue
            _append_progress(notice, now, log)
            recorded.add(notice)
            log = "\n"
            _safe_print(notice)
    except (OSError, UnicodeError):
        _safe_print("Could not record a role pause ending in .handoff/progress.md.")


def _updated_pause_table(text: str, role: str, tool: str, new_row: str | None) -> str:
    lines = text.splitlines(keepends=True)
    span = _pause_rows_span(lines, strict=True)
    newline = "\r\n" if "\r\n" in text else "\n"
    if span is None:
        if new_row is None:
            return text
        index = next(
            (i for i, line in enumerate(lines) if line.strip().lower() == "## roles in this project"),
            len(lines),
        )
        if index and not lines[index - 1].endswith(("\r", "\n")):
            lines[index - 1] += newline
        block = (PAUSED_ROLES_HEADING, "", PAUSE_TABLE_HEADER, PAUSE_TABLE_RULE, new_row, "")
        lines[index:index] = [line + newline for line in block]
        return "".join(lines)

    start, end = span
    rows = []
    inserted = False
    for line in lines[start:end]:
        cells = _split_md_row(line)
        if cells and len(cells) == 4 and cells[0].lower() == role and TOOL_KEYS.get(cells[1].lower()) == tool:
            if new_row is not None and not inserted:
                rows.append(new_row + newline)
                inserted = True
        else:
            rows.append(line)
    if new_row is not None and not inserted:
        if rows and not rows[-1].endswith(("\r", "\n")):
            rows[-1] += newline
        elif not rows and not lines[start - 1].endswith(("\r", "\n")):
            lines[start - 1] += newline
        rows.append(new_row + newline)
    lines[start:end] = rows
    return "".join(lines)


def _save_subscription_text(old: bytes, new: bytes) -> None:
    temp_path = None
    try:
        with NamedTemporaryFile(dir=SUBSCRIPTIONS_PATH.parent, prefix=".subscriptions-", delete=False) as temp:
            temp_path = Path(temp.name)
            temp.write(new)
        if SUBSCRIPTIONS_PATH.read_bytes() != old:
            raise OSError("SUBSCRIPTIONS.md changed while this command was running. Run it again.")
        temp_path.replace(SUBSCRIPTIONS_PATH)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def cmd_role_pause(args: argparse.Namespace, local_now: datetime) -> int:
    role = (args.role or "").strip().lower()
    plan = TOOL_KEYS.get((args.tool or "").strip().lower())
    subs = parse_subscriptions(SUBSCRIPTIONS_PATH, local_now.date(), now=local_now)
    known_roles = {"all", *subs["roles"]}
    for setup in subs["fallbacks"].values():
        known_roles.update(setup)
    if role not in known_roles:
        _safe_print("Choose --role from: " + ", ".join(sorted(known_roles)))
        return 2
    if plan is None:
        _safe_print('Choose --tool "Claude Code", Antigravity or Codex.')
        return 2

    row = None
    if args.target.strip().lower() == "pause":
        until = (args.until or "").strip()
        end = _local_pause_end(until)
        if until.lower() == "back":
            until = "back"
        elif end is None or end <= local_now:
            _safe_print('Use --until "back" or a future local date and time like "13 Dec 2026 21:28".')
            return 2
        why = (args.why or "").strip()
        if not why or len(why.splitlines()) != 1 or "|" in why:
            _safe_print("Use --why with a brief reason on one line, without a table separator (|).")
            return 2
        pause = RolePause(role, plan, until, why, end)
        row = f"| {role} | {TOOL_NAMES[plan]} | {until} | {why} |"
        message = f"{_pause_description(pause)}. {why}"
    else:
        message = f"Resumed {TOOL_NAMES[plan]} for {'all roles' if role == 'all' else role}."

    try:
        old = SUBSCRIPTIONS_PATH.read_bytes()
        updated = _updated_pause_table(old.decode("utf-8"), role, plan, row).encode("utf-8")
        if row is None and updated == old:
            _safe_print(f"No pause found for {TOOL_NAMES[plan]} / {role}; nothing changed.")
            return 0
        log = _progress_text()
        if updated != old:
            _save_subscription_text(old, updated)
        try:
            _append_progress(message, local_now, log)
        except OSError:
            if updated != old:
                _save_subscription_text(updated, old)
            raise
    except (OSError, ValueError) as exc:
        _safe_print(f"Could not update the paused roles: {exc}")
        return 1
    _safe_print(message)
    return 0


def choose_role(
    role_raw: str,
    built_by: str | None,
    now: float,
    today: date,
    *,
    read_only: bool = False,
    only_plan: str | None = None,
) -> tuple[int, str | None, str]:
    """Return the exit code, chosen model, and explanation without printing."""
    role = role_raw.strip().lower()
    local_now = datetime.fromtimestamp(now)
    subs = parse_subscriptions(SUBSCRIPTIONS_PATH, today, now=local_now)
    if only_plan is not None:
        setup = SETUP_NAMES_BY_PLANS[frozenset({only_plan})]
        if subs["active_setup"] != setup:
            subs["roles"] = subs["fallbacks"].get(setup, {})
        for plan in PLAN_ORDER:
            if plan != only_plan:
                subs["plans"][plan]["status"] = "none"
        subs["active_plans"] = subs["active_plans"] & {only_plan}
        subs["active_setup"] = setup

    memo: dict[str, dict[str, Any]] = {}
    if read_only:
        # Seed these readings so selection never starts a usage program or refreshes a cache.
        for plan, path, parse_cache in (
            ("google", LIMITS_GOOGLE_PATH, _parse_google_cache_dict),
            ("codex", LIMITS_CODEX_PATH, _parse_codex_cache_dict),
        ):
            cached = _load_json_dict(path)
            if cached is not None and _cache_is_fresh(cached, path, now):
                memo[plan] = parse_cache(cached, now)
            else:
                memo[plan] = {"plan": plan, "state": "unknown", "reason": "no recent saved reading", "windows": {}}

    choices = subs["roles"].get(role)
    if not subs["active_plans"]:
        return 1, None, "No active plans. Run /subscriptions to confirm your plans."
    if not choices:
        known = ", ".join(sorted(subs["roles"].keys()))
        return 2, None, f"Unknown role: {role_raw!r}. Known roles: {known or 'none'}"

    skip_reasons: list[str] = []
    tried: set[str] = set()
    slot_names = ("Main", "Fallback 1", "Fallback 2")

    for idx, choice in enumerate(choices):
        tried.add(choice)
        allowed, detail = _evaluate_choice(role, choice, subs, now, memo, built_by)
        if allowed:
            slot = slot_names[idx] if idx < len(slot_names) else f"Fallback {idx}"
            if skip_reasons:
                why = f"{slot} for {role} ({'; '.join(skip_reasons)}; using {detail})."
            else:
                why = f"{slot} for {role} ({detail})."
            return 0, choice, why
        skip_reasons.append(detail)

    # If all listed choices were skipped, check the setup in docs/FALLBACKS.md for remaining usable plans.
    remaining_plans = frozenset(
        plan for plan in PLAN_ORDER
        if _running_pause(subs["role_pauses"], role, plan, local_now) is None
        and _plan_is_usable_for_fallback(plan, subs, now, memo)
    )
    if remaining_plans in SETUP_NAMES_BY_PLANS:
        fb_setup_name = SETUP_NAMES_BY_PLANS[remaining_plans]
        fb_choices = subs["fallbacks"].get(fb_setup_name, {}).get(role, [])
        for choice in fb_choices:
            if choice in tried:
                continue
            tried.add(choice)
            allowed, detail = _evaluate_choice(role, choice, subs, now, memo, built_by)
            if allowed:
                why = f"Fallback from '{fb_setup_name}' setup for {role} ({'; '.join(skip_reasons)}; using {detail})."
                return 0, choice, why
            skip_reasons.append(detail)

    return 1, None, f"No model available for {role} ({'; '.join(skip_reasons)})."


def cmd_role(role_raw: str, built_by: str | None, now: float, today: date) -> int:
    status, choice, why = choose_role(role_raw, built_by, now, today)
    if status == 2:
        _safe_print(why)
    else:
        _safe_print(f"MODEL: {choice or 'NONE'}")
        _safe_print(f"WHY: {why}")
    return status


def _credits_are_on(credits: Any) -> tuple[bool, str]:
    """Return (True, reason) if Codex extra credits are enabled or have balance > 0."""
    if not isinstance(credits, dict):
        return False, ""
    if credits.get("hasCredits") is True:
        return True, "extra credits are on (hasCredits is true)"
    if credits.get("unlimited") is True:
        return True, "extra credits are on (unlimited is true)"
    bal_raw = credits.get("balance")
    if bal_raw is not None and not isinstance(bal_raw, bool):
        bal_str = str(bal_raw).strip().lstrip("$").replace(",", "").strip()
        if bal_str:
            try:
                if float(bal_str) > 0.0:
                    return True, f"extra credits balance is above 0 ({bal_raw})"
            except ValueError:
                return True, f"extra credits balance could not be verified ({bal_raw!r})"
    return False, ""


def cmd_codex_ok(now: float) -> int:
    """Verify Codex is signed in with ChatGPT, on Plus or higher, and has extra credits off."""
    reading = read_codex_limits(now)

    # 1. Check login status: use fresh sample login_status if present, else run `codex.exe login status`.
    login_text = reading.get("login_status") if isinstance(reading.get("login_status"), str) else None
    if login_text is None:
        codex_exe = find_codex_exe()
        if codex_exe is None:
            _safe_print(
                "CODEX REFUSED: Codex extension not found (cannot verify ChatGPT sign-in). "
                "Use the role's backup and tell the owner."
            )
            return 1
        try:
            proc = subprocess.run(
                [str(codex_exe), "login", "status"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=READ_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired:
            _safe_print(
                "CODEX REFUSED: codex login status timed out after 30s. "
                "Use the role's backup and tell the owner."
            )
            return 1
        except OSError as exc:
            _safe_print(
                f"CODEX REFUSED: could not run codex.exe login status ({exc.strerror or exc}). "
                "Use the role's backup and tell the owner."
            )
            return 1
        login_text = f"{proc.stdout}\n{proc.stderr}".strip()
        if proc.returncode != 0 and "Logged in using ChatGPT" not in login_text:
            _safe_print(
                f"CODEX REFUSED: Codex is not signed in with a ChatGPT account ({login_text or f'exit {proc.returncode}'}). "
                "Use the role's backup and tell the owner."
            )
            return 1

    if "Logged in using ChatGPT" not in (login_text or ""):
        shown = (login_text or "empty output").splitlines()[0].strip()
        _safe_print(
            f"CODEX REFUSED: Codex is not signed in with a ChatGPT account ({shown}). "
            "Use the role's backup and tell the owner."
        )
        return 1

    # 2. Check plan type (must be plus or higher) from the same rate-limits reading.
    plan_type = reading.get("plan_type")
    if reading.get("state") == "looks_inactive":
        _safe_print(
            f"CODEX REFUSED: {reading.get('reason') or 'plan looks inactive'}. "
            "Use the role's backup and tell the owner."
        )
        return 1
    if not isinstance(plan_type, str) or plan_type.lower() not in VALID_CODEX_PLANS:
        shown_plan = plan_type if isinstance(plan_type, str) and plan_type else (reading.get("reason") or "unknown")
        _safe_print(
            f"CODEX REFUSED: Codex plan is {shown_plan} (needs plus or higher). "
            "Use the role's backup and tell the owner."
        )
        return 1

    # 3. Check extra credits are off.
    credits_on, credits_reason = _credits_are_on(reading.get("credits"))
    if credits_on:
        _safe_print(
            f"CODEX REFUSED: {credits_reason}. Turn extra credits off, use the role's backup, and tell the owner."
        )
        return 1

    _safe_print(f"CODEX OK: signed in with ChatGPT, plan is {plan_type}, extra credits are off.")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="limits.py",
        description="Show usage across all three plans, verify Codex sign-in, or pick the model for a role.",
    )
    parser.add_argument(
        "target",
        help="'show' for all three plans, 'codex-ok' to check Codex sign-in/plan/credits, or a role name",
    )
    parser.add_argument(
        "--built-by",
        default=None,
        help="Model that built this feature (used with test-designer or reviewer to keep checks independent)",
    )
    parser.add_argument("--role", help="Role to pause or resume, or all")
    parser.add_argument("--tool", help="Claude Code, Antigravity or Codex")
    parser.add_argument("--until", help="Local date and time, or back")
    parser.add_argument("--why", help="Reason for pausing")
    args = parser.parse_args(argv)
    target = args.target.strip().lower()
    if target == "resume" and (args.until is not None or args.why is not None):
        parser.error("resume uses --role and --tool")
    if target not in ("pause", "resume") and any(
        value is not None for value in (args.role, args.tool, args.until, args.why)
    ):
        parser.error("--role, --tool, --until and --why are for pause or resume")
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    now = time.time()
    local_now = datetime.fromtimestamp(now)
    today = local_now.date()

    target_low = args.target.strip().lower()
    if target_low == "show":
        return cmd_show(now, today)
    if target_low == "codex-ok":
        return cmd_codex_ok(now)
    if target_low in ("pause", "resume"):
        return cmd_role_pause(args, local_now)
    return cmd_role(args.target, args.built_by, now, today)


if __name__ == "__main__":
    raise SystemExit(main())
