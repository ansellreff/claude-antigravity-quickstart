"""Claude Code status line script: saves Claude Pro rate limits and prints one short line.

Reads Claude Code's JSON payload from standard input, writes rate_limits windows
(five_hour, seven_day, and any seven_day_* window) to .handoff/limits-claude.json
inside this project, and prints a short summary like:
    5h 42% · week 18%

Never fails loudly and never uses the network.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import time
from typing import Any

PROJECT_DIR = Path(__file__).resolve().parents[1]
LIMITS_CLAUDE_PATH = PROJECT_DIR / ".handoff" / "limits-claude.json"


def _clean_window(raw: Any) -> dict[str, Any] | None:
    """Extract a valid window dict with used_percentage and optional resets_at."""
    if not isinstance(raw, dict):
        return None
    pct = raw.get("used_percentage")
    if isinstance(pct, bool) or not isinstance(pct, (int, float)):
        return None
    window: dict[str, Any] = {"used_percentage": float(pct)}
    resets_at = raw.get("resets_at")
    if not isinstance(resets_at, bool) and isinstance(resets_at, (int, float, str)):
        window["resets_at"] = resets_at
    return window


def _extract_windows(payload: Any) -> dict[str, dict[str, Any]]:
    """Collect five_hour, seven_day, and any seven_day_* windows from payload."""
    if not isinstance(payload, dict):
        return {}
    rl = payload.get("rate_limits")
    if not isinstance(rl, dict):
        return {}
    found: dict[str, dict[str, Any]] = {}
    for key in ("five_hour", "seven_day"):
        win = _clean_window(rl.get(key))
        if win is not None:
            found[key] = win
    for key, val in rl.items():
        if isinstance(key, str) and key.startswith("seven_day_"):
            win = _clean_window(val)
            if win is not None:
                found[key] = win
    return found


def _format_pct(window: dict[str, Any] | None) -> str:
    if window is None:
        return "?"
    pct = window.get("used_percentage")
    if isinstance(pct, bool) or not isinstance(pct, (int, float)):
        return "?"
    val = max(0.0, float(pct))
    return f"{int(round(val))}%"


def _save_windows(windows: dict[str, dict[str, Any]]) -> None:
    if not windows or not (PROJECT_DIR / ".antigravity-kit" / "installed.json").is_file():
        return
    record: dict[str, Any] = {"saved_at": int(time.time())}
    for key in sorted(windows.keys()):
        record[key] = windows[key]
    try:
        LIMITS_CLAUDE_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = LIMITS_CLAUDE_PATH.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        tmp_path.replace(LIMITS_CLAUDE_PATH)
    except OSError:
        try:
            LIMITS_CLAUDE_PATH.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass


def _safe_print(text: str) -> None:
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.replace(" · ", " | ").encode("ascii", errors="replace").decode("ascii"))


def main() -> int:
    windows: dict[str, dict[str, Any]] = {}
    try:
        raw_input = sys.stdin.read()
        if raw_input and raw_input.strip():
            payload = json.loads(raw_input)
            windows = _extract_windows(payload)
            _save_windows(windows)
    except Exception:
        windows = {}

    five_str = _format_pct(windows.get("five_hour"))
    week_str = _format_pct(windows.get("seven_day"))
    _safe_print(f"5h {five_str} · week {week_str}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
