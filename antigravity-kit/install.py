"""Install, upgrade, preview, or remove the Claude Code + Antigravity kit in a project.

Usage:
    python install.py <project folder> [--dry-run] [--remove] [--skip-venv] [--replace-conflicts] [--handoff private|public] [--web] [--mode 1|2|3|4] [--guideline <path>] [--ui-styles <path>]

Exit codes:
    0 = done (or preview shown with no conflicts)
    1 = refused or failed
    2 = wrong usage
"""

from __future__ import annotations

import argparse
import contextlib
from datetime import datetime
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
import tempfile
import time
from typing import Any

KIT_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = KIT_DIR / "template"
SECTIONS_DIR = KIT_DIR / "sections"
STARTERS_DIR = KIT_DIR / "starters"
KIT_META_PATH = KIT_DIR / "kit.json"
KIT_SELFTEST_PATH = KIT_DIR / "selftest.py"
KIT_WATCH_PATH = TEMPLATE_DIR / "scripts" / "watch.py"
KIT_WORKMODE_PATH = TEMPLATE_DIR / "scripts" / "workmode.py"

RECORD_REL = Path(".antigravity-kit") / "installed.json"
LOCAL_RECORD_REL = Path(".antigravity-kit") / "local.json"
WORK_MODE_REL = Path(".antigravity-kit") / "work-mode.json"
GUIDELINE_DIR_REL = Path(".antigravity-kit") / "guideline"
GUIDELINE_DEST_REL = GUIDELINE_DIR_REL / "CLAUDE-Ansell.md"
GUIDELINE_DETAIL_GLOB = "CLAUDE-Ansell-*.md"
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
UI_STYLES_DEST_REL = GUIDELINE_DIR_REL / "ui-styles"
UI_STYLES_TOP_FILES: tuple[str, ...] = ("README.md", "CONTRACT-TEMPLATE.md", "styles.json", "palettes.json")
BOARD_REL = Path("docs") / "milestones" / "README.md"
SETTINGS_REL = Path(".claude") / "settings.json"
EDITOR_SETTINGS_REL = Path(".vscode") / "settings.json"
EDITOR_SETTINGS = {
    "workbench.browser.openLocalhostLinks": True,
    "workbench.browser.newTabPlacement": "sideGroup",
}
KEYS_AND_DATA_REL = "docs/KEYS-AND-DATA.md"
CLAUDE_AGENTS_PREFIX = ".claude/agents/"
KIT_SETTINGS_MODEL = "opusplan"
KIT_SETTINGS_MAX_SUBAGENTS = "2"
KIT_SETTINGS_STATUSLINE: dict[str, str] = {
    "type": "command",
    "command": '".venv/Scripts/python.exe" "scripts/statusline.py"',
}
FORBIDDEN_SUBAGENT_MODEL_VARS: tuple[str, ...] = (
    "CLAUDE_CODE_SUBAGENT_MODEL",
    "CLAUDE_CODE_SUBAGENT_MODEL_FORCE",
)
UTF8_BOM = b"\xef\xbb\xbf"
WEB_ONLY_FILES = frozenset({"scripts/webcheck.py"})
GIT_UNTRACKED_SIGNAL_FILES: list[str] = [".handoff/shift-id"]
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

SECTION_SPECS: tuple[tuple[str, str, str], ...] = (
    # (section template filename, target rel path, marker kind)
    ("CLAUDE.md", "CLAUDE.md", "md"),
    ("AGENTS.md", "AGENTS.md", "md"),
    ("gitignore.txt", ".gitignore", "hash"),
)
VERCEL_SECTION_SPEC: tuple[str, str, str] = ("vercelignore.txt", ".vercelignore", "hash")

MD_BEGIN_RE = re.compile(r"^<!-- antigravity-kit:begin(?:\s+\(kit [^)]+\))?\s*-->$")
MD_END_RE = re.compile(r"^<!-- antigravity-kit:end\s*-->$")
HASH_BEGIN_RE = re.compile(r"^# antigravity-kit:begin(?:\s+\(kit [^)]+\))?$")
HASH_END_RE = re.compile(r"^# antigravity-kit:end$")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def recorded_project_path(project_dir: Path, rel: str) -> Path:
    """Resolve a recorded path without following links or accepting paths outside the project."""
    path = Path(rel)
    if path.anchor or not path.parts or any(part == ".." or ":" in part for part in path.parts):
        raise ValueError("the installation record contains an invalid path")
    root = project_dir.resolve()
    if (root / path).resolve() != root / path:
        raise ValueError("a recorded path now points to a different location")
    return project_dir / path


def write_bytes_atomically(path: Path, data: bytes) -> None:
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


_WORKMODE_MOD: Any = None


def load_workmode_module() -> Any:
    """Import template/scripts/workmode.py once so mode rules live in one place."""
    global _WORKMODE_MOD
    if _WORKMODE_MOD is None:
        spec = importlib.util.spec_from_file_location("kit_workmode", KIT_WORKMODE_PATH)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Could not load workmode script at {KIT_WORKMODE_PATH}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _WORKMODE_MOD = mod
    return _WORKMODE_MOD


def resolve_guideline_source(kit_meta: dict[str, Any], override_path: str | None) -> Path | None:
    """Return the master guideline file path (from --guideline or kit.json), or None if unset."""
    if override_path is not None and override_path.strip():
        return Path(override_path.strip()).resolve()
    rel = str(kit_meta.get("guideline_file", "")).strip()
    if not rel:
        return None
    return (KIT_DIR / rel).resolve()


def collect_guideline_detail_files(guideline_src: Path) -> dict[str, Path]:
    """Collect CLAUDE-Ansell-*.md detail files in the same folder as the master guideline."""
    parent = guideline_src.parent
    if not parent.is_dir():
        return {}
    return {
        path.name: path
        for path in sorted(parent.glob(GUIDELINE_DETAIL_GLOB))
        if path.is_file()
    }


def resolve_ui_styles_source(kit_meta: dict[str, Any], override_path: str | None) -> Path | None:
    """Return the master style database folder (from --ui-styles or kit.json), or None if unset."""
    if override_path is not None and override_path.strip():
        return Path(override_path.strip()).resolve()
    rel = str(kit_meta.get("ui_styles_dir", "")).strip()
    if not rel:
        return None
    return (KIT_DIR / rel).resolve()


def collect_ui_styles_files(src_dir: Path) -> dict[str, Path]:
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


def safe_ui_styles_dest(project_dir: Path, rel: str) -> Path | None:
    """Return the destination Path under .antigravity-kit/guideline/ui-styles/ if rel is safe, else None."""
    rel_path = Path(rel)
    if rel_path.is_absolute() or not rel_path.parts or ".." in rel_path.parts:
        return None
    dest_root = (project_dir / UI_STYLES_DEST_REL).resolve()
    candidate = (project_dir / UI_STYLES_DEST_REL / rel_path).resolve()
    if dest_root not in candidate.parents:
        return None
    return project_dir / UI_STYLES_DEST_REL / rel_path


def remove_workmode_block_bytes(target: Path) -> tuple[bool, bytes | None]:
    """Strip <!-- work-mode:begin --> ... <!-- work-mode:end --> from a board file, preserving BOM/EOL."""
    if not target.is_file():
        return False, None
    try:
        raw = target.read_bytes()
        has_bom, text = decode_with_bom(raw)
    except (OSError, UnicodeDecodeError):
        return False, None
    wm = load_workmode_module()
    lines = text.splitlines(keepends=True)
    begins = [i for i, ln in enumerate(lines) if ln.rstrip("\r\n") == wm.WORK_MODE_BEGIN]
    ends = [i for i, ln in enumerate(lines) if ln.rstrip("\r\n") == wm.WORK_MODE_END]
    if len(begins) != 1 or len(ends) != 1 or ends[0] < begins[0]:
        return False, None
    remaining_text = "".join(lines[:begins[0]]) + "".join(lines[ends[0] + 1:])
    return True, encode_with_bom(has_bom, remaining_text)


def load_kit_meta() -> dict[str, Any]:
    return json.loads(KIT_META_PATH.read_text(encoding="utf-8"))


def read_wait_minutes(watch_path: Path) -> float:
    """Read WAIT_MINUTES from watch.py so the limit stays in one place."""
    text = watch_path.read_text(encoding="utf-8")
    match = re.search(r"^\s*WAIT_MINUTES\s*=\s*([0-9]+(?:\.[0-9]+)?)", text, re.MULTILINE)
    if not match:
        raise ValueError(f"Could not find WAIT_MINUTES in {watch_path}")
    return float(match.group(1))


def parse_version(version_str: str) -> tuple[int, ...]:
    parts = re.findall(r"\d+", version_str)
    return tuple(int(p) for p in parts) if parts else (0,)


def print_group(heading: str, items: list[str]) -> None:
    """Print a heading followed by one indented bullet per item."""
    if not items:
        return
    print(heading)
    for item in items:
        print(f"  - {item}")


def marker_lines(kind: str, kit_version: str) -> tuple[str, str]:
    if kind == "md":
        return (
            f"<!-- antigravity-kit:begin (kit {kit_version}) -->",
            "<!-- antigravity-kit:end -->",
        )
    return (
        f"# antigravity-kit:begin (kit {kit_version})",
        "# antigravity-kit:end",
    )


def marker_regexes(kind: str) -> tuple[re.Pattern[str], re.Pattern[str]]:
    if kind == "md":
        return MD_BEGIN_RE, MD_END_RE
    return HASH_BEGIN_RE, HASH_END_RE


def inspect_markers(text: str, kind: str) -> tuple[int | None, int | None, str | None]:
    """Return (begin_index, end_index, error_message) over text.splitlines(keepends=True)."""
    begin_re, end_re = marker_regexes(kind)
    lines = text.splitlines(keepends=True)
    begins = [i for i, line in enumerate(lines) if begin_re.match(line.rstrip("\r\n"))]
    ends = [i for i, line in enumerate(lines) if end_re.match(line.rstrip("\r\n"))]

    if not begins and not ends:
        return None, None, None
    if len(begins) > 1:
        return None, None, "has more than one begin marker"
    if len(ends) > 1:
        return None, None, "has more than one end marker"
    if len(begins) == 1 and not ends:
        return None, None, "has a begin marker without an end marker"
    if len(ends) == 1 and not begins:
        return None, None, "has an end marker without a begin marker"
    if ends[0] < begins[0]:
        return None, None, "has an end marker before the begin marker"
    return begins[0], ends[0], None


def decode_with_bom(raw: bytes) -> tuple[bool, str]:
    has_bom = raw.startswith(UTF8_BOM)
    body = raw[len(UTF8_BOM):] if has_bom else raw
    return has_bom, body.decode("utf-8")


def encode_with_bom(has_bom: bool, text: str) -> bytes:
    data = text.encode("utf-8")
    return UTF8_BOM + data if has_bom else data


def detect_eol(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def build_section_block(body_text: str, kind: str, kit_version: str, eol: str) -> str:
    begin_line, end_line = marker_lines(kind, kit_version)
    normalized_body = body_text.strip("\r\n").replace("\r\n", "\n").replace("\n", eol)
    return f"{begin_line}{eol}{normalized_body}{eol}{end_line}{eol}"


def plan_section_bytes(
    target: Path,
    body_text: str,
    kind: str,
    kit_version: str,
) -> tuple[str, bytes | None, bool, str | None, str | None]:
    """Compute (action, new_bytes, created_from_nothing, separator, error) for one marked section."""
    if not target.exists():
        block = build_section_block(body_text, kind, kit_version, "\n")
        return "add", block.encode("utf-8"), True, "", None

    raw = target.read_bytes()
    try:
        has_bom, text = decode_with_bom(raw)
    except UnicodeDecodeError:
        return "error", None, False, None, "is not valid UTF-8 text"

    begin_idx, end_idx, err = inspect_markers(text, kind)
    if err:
        return "error", None, False, None, err

    eol = detect_eol(text)
    block = build_section_block(body_text, kind, kit_version, eol)

    if begin_idx is None:
        # Record the exact separator inserted before begin_line so --remove restores byte-for-byte.
        if text == "":
            separator = ""
        elif text.endswith(("\r\n", "\n")):
            separator = eol
        else:
            separator = eol + eol
        new_text = text + separator + block
        return "add", encode_with_bom(has_bom, new_text), False, separator, None

    lines = text.splitlines(keepends=True)
    assert end_idx is not None
    old_block = "".join(lines[begin_idx:end_idx + 1])
    if old_block == block:
        return "unchanged", None, False, None, None

    prefix = "".join(lines[:begin_idx])
    suffix = "".join(lines[end_idx + 1:])
    new_text = prefix + block + suffix
    return "update", encode_with_bom(has_bom, new_text), False, None, None


def remove_section_bytes(
    target: Path,
    kind: str,
    recorded_separator: str | None = None,
) -> tuple[bool, bytes | None, str | None]:
    """Return (changed, remaining_bytes, error) after removing a marked section."""
    raw = target.read_bytes()
    try:
        has_bom, text = decode_with_bom(raw)
    except UnicodeDecodeError:
        return False, None, "is not valid UTF-8 text"

    begin_idx, end_idx, err = inspect_markers(text, kind)
    if err:
        return False, None, err
    if begin_idx is None:
        return False, raw, None

    assert end_idx is not None
    lines = text.splitlines(keepends=True)
    prefix = "".join(lines[:begin_idx])
    suffix = "".join(lines[end_idx + 1:])

    if recorded_separator is not None:
        # Remove the exact separator the installer placed before the marker, if still intact.
        if recorded_separator and prefix.endswith(recorded_separator):
            prefix = prefix[:-len(recorded_separator)]
    elif begin_idx > 0 and lines[begin_idx - 1] in ("\n", "\r\n"):
        # Fallback for records written before section_separators existed.
        prefix = "".join(lines[:begin_idx - 1])

    remaining_text = prefix + suffix
    return True, encode_with_bom(has_bom, remaining_text), None


def collect_kit_files(*, include_web: bool = False) -> dict[str, Path]:
    """Return mapping of relative POSIX path -> source file path for all kit-owned files."""
    files: dict[str, Path] = {}
    if TEMPLATE_DIR.is_dir():
        for src in sorted(TEMPLATE_DIR.rglob("*")):
            if not src.is_file():
                continue
            relative_path = src.relative_to(TEMPLATE_DIR)
            rel = relative_path.as_posix()
            if relative_path.parts[0].lower() in {".handoff", ".tools", ".venv", "node_modules"}:
                print(f"WARN: skipped stray file in the kit template: {rel}")
                continue
            if "__pycache__" in src.parts or src.suffix == ".pyc":
                continue
            if not include_web and rel in WEB_ONLY_FILES:
                continue
            files[rel] = src
    if KIT_SELFTEST_PATH.is_file():
        files["scripts/selftest.py"] = KIT_SELFTEST_PATH
    return dict(sorted(files.items()))


def collect_starters() -> dict[str, Path]:
    starters: dict[str, Path] = {}
    if STARTERS_DIR.is_dir():
        for src in sorted(STARTERS_DIR.rglob("*")):
            if src.is_file():
                rel = src.relative_to(STARTERS_DIR).as_posix()
                starters[rel] = src
    return dict(sorted(starters.items()))


def prefix_kit_helper_bytes(raw: bytes) -> bytes:
    """Prefix the frontmatter 'name:' field with 'kit-' when a helper is installed as kit-<name>.md."""
    try:
        has_bom, text = decode_with_bom(raw)
    except UnicodeDecodeError:
        return raw
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].rstrip("\r\n") != "---":
        return raw
    for idx in range(1, len(lines)):
        stripped = lines[idx].rstrip("\r\n")
        if stripped == "---":
            break
        m = re.match(r"^(name:\s*)(\S+)(.*)$", stripped)
        if m:
            eol = lines[idx][len(stripped):]
            name_val = m.group(2)
            if not name_val.startswith("kit-"):
                lines[idx] = f"{m.group(1)}kit-{name_val}{m.group(3)}{eol}"
            return encode_with_bom(has_bom, "".join(lines))
    return raw


def plan_settings_merge(
    project_dir: Path,
    old_record: dict[str, Any] | None,
) -> dict[str, Any]:
    """Plan a non-destructive merge of the kit's keys into .claude/settings.json."""
    settings_path = project_dir / SETTINGS_REL
    old_settings = (
        old_record.get("settings")
        if isinstance(old_record, dict) and isinstance(old_record.get("settings"), dict)
        else None
    )
    old_added_keys: set[str] = set()
    if old_settings and isinstance(old_settings.get("added_keys"), list):
        old_added_keys = {k for k in old_settings["added_keys"] if isinstance(k, str)}
    old_declined_keys: set[str] = set()
    if old_settings and isinstance(old_settings.get("declined_keys"), list):
        old_declined_keys = {k for k in old_settings["declined_keys"] if isinstance(k, str)}
    old_created_file = bool(old_settings.get("created_file", False)) if old_settings else False
    old_added_env = bool(old_settings.get("added_env_object", False)) if old_settings else False
    old_orig_backup = (
        old_settings["original_backup"]
        if old_settings and isinstance(old_settings.get("original_backup"), str)
        else None
    )

    if not settings_path.exists():
        merged: dict[str, Any] = {
            "model": KIT_SETTINGS_MODEL,
            "env": {"CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": KIT_SETTINGS_MAX_SUBAGENTS},
            "statusLine": dict(KIT_SETTINGS_STATUSLINE),
        }
        merged_text = json.dumps(merged, indent=2) + "\n"
        return {
            "action": "create",
            "error": None,
            "new_bytes": merged_text.encode("utf-8"),
            "merged_text": merged_text,
            "created_file": True,
            "added_keys": [
                "env.CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS",
                "model",
                "statusLine",
            ],
            "declined_keys": [],
            "added_env_object": True,
            "questions": [],
            "original_backup": None,
        }

    try:
        raw = settings_path.read_bytes()
    except OSError as exc:
        return {
            "action": "error",
            "error": f"{SETTINGS_REL.as_posix()} could not be read ({exc.strerror or exc})",
            "new_bytes": None,
            "merged_text": None,
            "created_file": old_created_file,
            "added_keys": sorted(old_added_keys),
            "added_env_object": old_added_env,
            "questions": [],
            "original_backup": old_orig_backup,
        }
    try:
        has_bom, text = decode_with_bom(raw)
    except UnicodeDecodeError:
        return {
            "action": "error",
            "error": f"{SETTINGS_REL.as_posix()} is not valid UTF-8 text",
            "new_bytes": None,
            "merged_text": None,
            "created_file": old_created_file,
            "added_keys": sorted(old_added_keys),
            "added_env_object": old_added_env,
            "questions": [],
            "original_backup": old_orig_backup,
        }
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return {
            "action": "error",
            "error": f"{SETTINGS_REL.as_posix()} is not valid JSON ({exc.msg})",
            "new_bytes": None,
            "merged_text": None,
            "created_file": old_created_file,
            "added_keys": sorted(old_added_keys),
            "added_env_object": old_added_env,
            "questions": [],
            "original_backup": old_orig_backup,
        }
    if not isinstance(data, dict):
        return {
            "action": "error",
            "error": f"{SETTINGS_REL.as_posix()} must contain a JSON object",
            "new_bytes": None,
            "merged_text": None,
            "created_file": old_created_file,
            "added_keys": sorted(old_added_keys),
            "added_env_object": old_added_env,
            "questions": [],
            "original_backup": old_orig_backup,
        }
    if "env" in data and not isinstance(data["env"], dict):
        return {
            "action": "error",
            "error": f'{SETTINGS_REL.as_posix()} has a non-object "env" value',
            "new_bytes": None,
            "merged_text": None,
            "created_file": old_created_file,
            "added_keys": sorted(old_added_keys),
            "added_env_object": old_added_env,
            "questions": [],
            "original_backup": old_orig_backup,
        }

    merged = json.loads(json.dumps(data))
    questions: list[str] = []
    added_keys: set[str] = set()
    declined_keys: set[str] = set(old_declined_keys)
    added_env_object = old_added_env

    # Never write or modify SUBAGENT_MODEL variables; flag them as questions if the owner sets them.
    env_existing = merged.get("env") if isinstance(merged.get("env"), dict) else {}
    for var_name in FORBIDDEN_SUBAGENT_MODEL_VARS:
        if var_name in merged or var_name in env_existing:
            if var_name == "CLAUDE_CODE_SUBAGENT_MODEL_FORCE":
                questions.append(
                    f"{SETTINGS_REL.as_posix()} sets {var_name} "
                    "(kept yours; ask the owner whether to remove it, as FORCE makes Claude Code ignore every helper's model: line)"
                )
            else:
                questions.append(
                    f"{SETTINGS_REL.as_posix()} sets {var_name} "
                    "(kept yours; ask the owner whether to remove it so each helper uses its own model: line)"
                )

    # 1. model
    if "model" not in merged:
        if "model" in old_added_keys or "model" in declined_keys:
            declined_keys.add("model")
        else:
            merged["model"] = KIT_SETTINGS_MODEL
            added_keys.add("model")
    elif "model" in old_added_keys:
        if merged["model"] == KIT_SETTINGS_MODEL:
            added_keys.add("model")
        else:
            questions.append(
                f'{SETTINGS_REL.as_posix()} already sets "model": {json.dumps(merged["model"])} '
                f'(kept yours; ask the owner whether to switch to "{KIT_SETTINGS_MODEL}")'
            )
    elif merged["model"] != KIT_SETTINGS_MODEL:
        questions.append(
            f'{SETTINGS_REL.as_posix()} already sets "model": {json.dumps(merged["model"])} '
            f'(kept yours; ask the owner whether to switch to "{KIT_SETTINGS_MODEL}")'
        )

    # 2. env.CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS
    sub_key = "env.CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS"
    if "env" not in merged:
        if sub_key in old_added_keys or sub_key in declined_keys:
            declined_keys.add(sub_key)
            added_env_object = False
        else:
            merged["env"] = {"CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": KIT_SETTINGS_MAX_SUBAGENTS}
            added_env_object = True
            added_keys.add(sub_key)
    else:
        env_dict = merged["env"]
        if "CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS" not in env_dict:
            if sub_key in old_added_keys or sub_key in declined_keys:
                declined_keys.add(sub_key)
            else:
                env_dict["CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS"] = KIT_SETTINGS_MAX_SUBAGENTS
                added_keys.add(sub_key)
        elif sub_key in old_added_keys:
            if env_dict["CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS"] == KIT_SETTINGS_MAX_SUBAGENTS:
                added_keys.add(sub_key)
            else:
                questions.append(
                    f'{SETTINGS_REL.as_posix()} already sets "env.CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": '
                    f'{json.dumps(env_dict["CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS"])} '
                    f'(kept yours; ask the owner whether to switch to "{KIT_SETTINGS_MAX_SUBAGENTS}")'
                )

    # 3. statusLine
    if "statusLine" not in merged:
        if "statusLine" in old_added_keys or "statusLine" in declined_keys:
            declined_keys.add("statusLine")
        else:
            merged["statusLine"] = dict(KIT_SETTINGS_STATUSLINE)
            added_keys.add("statusLine")
    elif "statusLine" in old_added_keys:
        if merged["statusLine"] == KIT_SETTINGS_STATUSLINE:
            added_keys.add("statusLine")
        else:
            questions.append(
                f'{SETTINGS_REL.as_posix()} already sets "statusLine" '
                "(kept yours; ask the owner before replacing or combining it)"
            )
    elif merged["statusLine"] != KIT_SETTINGS_STATUSLINE:
        questions.append(
            f'{SETTINGS_REL.as_posix()} already sets "statusLine" '
            "(kept yours; ask the owner before replacing or combining it)"
        )

    merged_text = json.dumps(merged, indent=2) + "\n"
    if merged == data:
        return {
            "action": "unchanged",
            "error": None,
            "new_bytes": None,
            "merged_text": merged_text,
            "created_file": old_created_file,
            "added_keys": sorted(added_keys),
            "declined_keys": sorted(declined_keys),
            "added_env_object": added_env_object,
            "questions": questions,
            "original_backup": old_orig_backup,
        }

    eol = detect_eol(text)
    new_bytes = encode_with_bom(has_bom, merged_text.replace("\n", eol))
    return {
        "action": "update",
        "error": None,
        "new_bytes": new_bytes,
        "merged_text": merged_text,
        "created_file": old_created_file,
        "added_keys": sorted(added_keys),
        "declined_keys": sorted(declined_keys),
        "added_env_object": added_env_object,
        "questions": questions,
        "original_backup": old_orig_backup,
    }


def plan_settings_remove(
    project_dir: Path,
    settings_rec: dict[str, Any] | None,
) -> tuple[str, bytes | None, str | None]:
    """Return (action, remaining_bytes, error) for removing only the kit's keys from .claude/settings.json."""
    if not isinstance(settings_rec, dict):
        return "unchanged", None, None
    settings_path = project_dir / SETTINGS_REL
    if not settings_path.is_file():
        return "unchanged", None, None

    added_keys = {k for k in settings_rec.get("added_keys", []) if isinstance(k, str)}
    created_file = bool(settings_rec.get("created_file", False))
    added_env_object = bool(settings_rec.get("added_env_object", False))
    original_backup = (
        settings_rec["original_backup"]
        if isinstance(settings_rec.get("original_backup"), str)
        else None
    )

    if not added_keys and not created_file:
        return "unchanged", None, None

    try:
        raw = settings_path.read_bytes()
        has_bom, text = decode_with_bom(raw)
        data = json.loads(text)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return "error", None, f"{SETTINGS_REL.as_posix()} could not be read for removal ({exc})"
    if not isinstance(data, dict):
        return "error", None, f"{SETTINGS_REL.as_posix()} is not a JSON object"

    remaining = json.loads(json.dumps(data))
    if "model" in added_keys and remaining.get("model") == KIT_SETTINGS_MODEL:
        remaining.pop("model", None)
    if "statusLine" in added_keys and remaining.get("statusLine") == KIT_SETTINGS_STATUSLINE:
        remaining.pop("statusLine", None)
    if (
        "env.CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS" in added_keys
        and isinstance(remaining.get("env"), dict)
        and remaining["env"].get("CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS") == KIT_SETTINGS_MAX_SUBAGENTS
    ):
        remaining["env"].pop("CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS", None)
        if added_env_object and not remaining["env"]:
            remaining.pop("env", None)

    if created_file and not remaining:
        return "delete", None, None

    if not created_file and original_backup:
        backup_rel = Path(original_backup)
        if not backup_rel.is_absolute() and ".." not in backup_rel.parts:
            backup_path = project_dir / backup_rel
            if backup_path.is_file():
                try:
                    orig_raw = backup_path.read_bytes()
                    _, orig_text = decode_with_bom(orig_raw)
                    orig_data = json.loads(orig_text)
                    if remaining == orig_data:
                        return "restore", orig_raw, None
                except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                    pass

    if remaining == data:
        return "unchanged", None, None

    eol = detect_eol(text)
    formatted = (json.dumps(remaining, indent=2) + "\n").replace("\n", eol)
    return "update", encode_with_bom(has_bom, formatted), None


def plan_editor_settings(project_dir: Path, previous: Any, *, remove: bool = False) -> dict[str, Any]:
    """Track the VS Code keys owned by the installer, keeping other values and edits."""
    target = project_dir / EDITOR_SETTINGS_REL
    prior = previous if isinstance(previous, dict) else {}
    result: dict[str, Any] = {"action": "unchanged", "record": prior}
    if remove and (not prior or not target.exists()):
        return result
    try:
        raw = target.read_bytes() if target.exists() else b""
        has_bom, text = decode_with_bom(raw)
        data = json.loads(text) if target.exists() else {}
        if not isinstance(data, dict):
            raise ValueError("expected a settings object")
    except (OSError, ValueError):
        result["warning"] = f"WARN: could not read {EDITOR_SETTINGS_REL.as_posix()}. The file was kept."
        return result

    remaining = dict(data)
    owned = set(prior.get("added_keys", ()))
    declined = set(prior.get("declined_keys", ()))
    backup = prior.get("original_backup")
    if remove:
        for key, value in EDITOR_SETTINGS.items():
            if key in owned and remaining.get(key) == value:
                remaining.pop(key)
        if prior.get("created_file") and not remaining:
            return {**result, "action": "delete"}
        if remaining != data and isinstance(backup, str):
            try:
                original = recorded_project_path(project_dir, backup).read_bytes()
                _, original_text = decode_with_bom(original)
                if json.loads(original_text) == remaining:
                    return {**result, "action": "restore", "bytes": original}
            except (OSError, ValueError, RuntimeError):
                pass
    else:
        for key, value in EDITOR_SETTINGS.items():
            if key in owned and data.get(key) != value:
                declined.add(key)
                owned.remove(key)
            if key not in data and key not in declined:
                remaining[key] = value
                owned.add(key)
        result["record"] = {
            "created_file": prior.get("created_file", not target.exists()),
            "added_keys": sorted(owned), "declined_keys": sorted(declined), "original_backup": backup,
        }

    if remaining != data:
        formatted = (json.dumps(remaining, indent=2, ensure_ascii=False) + "\n").replace("\n", detect_eol(text))
        result.update(action="update" if target.exists() else "create", bytes=encode_with_bom(has_bom, formatted))
    return result


def load_record(project_dir: Path) -> dict[str, Any] | None:
    record_path = project_dir / RECORD_REL
    if not record_path.is_file():
        return None
    return json.loads(record_path.read_text(encoding="utf-8"))


def venv_python_path(project_dir: Path) -> Path:
    if os.name == "nt":
        return project_dir / ".venv" / "Scripts" / "python.exe"
    return project_dir / ".venv" / "bin" / "python"


def check_venv_status(project_dir: Path) -> str:
    """Return 'create', 'unchanged', or 'broken'."""
    venv_dir = project_dir / ".venv"
    if not venv_dir.exists():
        return "create"
    py = venv_python_path(project_dir)
    if not py.is_file():
        return "broken"
    try:
        proc = subprocess.run(
            [str(py), "--version"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except OSError:
        return "broken"
    return "unchanged" if proc.returncode == 0 else "broken"


def find_extensions_dir() -> Path:
    override = os.environ.get("ANTIGRAVITY_EXT_DIR", "").strip()
    if override:
        return Path(override)
    if os.name == "nt" and os.environ.get("USERPROFILE"):
        return Path(os.environ["USERPROFILE"]) / ".vscode" / "extensions"
    return Path.home() / ".vscode" / "extensions"


def detect_extension_version(extension_id: str) -> str | None:
    """Read active Antigravity extension version from extensions.json, or folders if no JSON exists."""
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
            if versions:
                return max(versions, key=parse_version)
            return None
        if isinstance(data, dict):
            for key, val in data.items():
                if key.lower() == target_id:
                    if isinstance(val, str) and val.strip():
                        return val.strip()
                    if isinstance(val, dict) and isinstance(val.get("version"), str):
                        return val["version"].strip()
            return None

    # No readable extensions.json: fall back to highest version among <extension_id>-<version> folders.
    prefix = f"{target_id}-"
    found: list[str] = []
    for child in ext_dir.iterdir():
        if child.is_dir() and child.name.lower().startswith(prefix):
            ver = child.name[len(prefix):].strip()
            if ver:
                found.append(ver)
    return max(found, key=parse_version) if found else None


def check_extension_warning(kit_meta: dict[str, Any]) -> str | None:
    ext_id = kit_meta["extension_id"]
    tested = kit_meta["tested_with_extension"]
    active = detect_extension_version(ext_id)
    if active is None:
        return (
            f"Antigravity extension ({ext_id}) was not found. "
            'To install it: open VS Code -> Extensions -> search "Antigravity" -> Install -> sign in.'
        )
    if active != tested:
        return (
            f"Antigravity extension: tested with {tested}, you have {active}: "
            "the handshake test will confirm it still works."
        )
    return None


def inspect_leftovers(project_dir: Path, wait_minutes: float) -> tuple[bool, list[str]]:
    """Return (remove_stale_stop, warning_messages) for .handoff/ leftovers."""
    handoff = project_dir / ".handoff"
    remove_stale_stop = False
    warnings: list[str] = []

    stop_file = handoff / "stop-shift"
    if stop_file.is_file():
        age_minutes = (time.time() - stop_file.stat().st_mtime) / 60
        if age_minutes >= wait_minutes:
            remove_stale_stop = True
        else:
            warnings.append("A fresh stop-shift signal is waiting in .handoff/stop-shift (left untouched).")

    ready_dir = handoff / "ready"
    if ready_dir.is_dir():
        for ready_file in sorted(ready_dir.glob("*.ready")):
            warnings.append(f"Leftover baton: job {ready_file.stem} is waiting (not touched).")
        for taken_file in sorted(ready_dir.glob("*.taken")):
            report_file = handoff / f"{taken_file.stem}-report.md"
            if not report_file.is_file():
                warnings.append(
                    f"Leftover job: job {taken_file.stem} was started but has no report yet (not touched)."
                )

    return remove_stale_stop, warnings


def make_unique_dir(parent: Path, base_name: str) -> Path:
    candidate = parent / base_name
    counter = 2
    while candidate.exists():
        candidate = parent / f"{base_name}-{counter}"
        counter += 1
    return candidate


def is_file_writable(path: Path) -> bool:
    """Return True if an existing file can be written to without altering its contents."""
    try:
        st = path.stat()
        if not (st.st_mode & stat.S_IWRITE):
            return False
        if not os.access(path, os.W_OK):
            return False
        with path.open("r+b"):
            return True
    except OSError:
        return False


def print_unwritable_files(unwritable: list[str]) -> None:
    print_group(
        "Refused: these files cannot be written to (for example, they are read-only), so nothing was changed:",
        unwritable,
    )
    print(
        "Fix: right-click the file -> Properties -> untick Read-only, "
        "then run the installer again."
    )


def print_apply_error(file_label: str, exc: OSError, backup_dir: Path | None) -> None:
    print(f"Stopped because a file could not be changed: {file_label}")
    print(f"  Reason: {exc.strerror or exc}")
    if backup_dir is not None and backup_dir.is_dir():
        print(f"  Your safety copy is at: {backup_dir}")
    else:
        print("  No safety copy was created yet.")
    print("  Fix it and run the installer again.")


def prepare_backup_dir(project_dir: Path, rel_paths: list[str]) -> tuple[Path | None, list[str]]:
    """Return (backup_dir, existing_rel_paths) if any target files exist to back up."""
    existing = [rel for rel in sorted(set(rel_paths)) if (project_dir / rel).is_file()]
    if not existing:
        return None, []
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return make_unique_dir(project_dir / ".antigravity-kit", f"backup-{stamp}"), existing


def remove_empty_kit_dirs(project_dir: Path, deleted_paths: list[Path]) -> None:
    """Remove folders left empty that held deleted kit files, up to (not including) project_dir."""
    candidate_dirs: set[Path] = set()
    for path in deleted_paths:
        parent = path.parent
        while parent != project_dir and project_dir in parent.parents:
            candidate_dirs.add(parent)
            parent = parent.parent
    for folder in sorted(candidate_dirs, key=lambda p: len(p.parts), reverse=True):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()


def format_date_today() -> str:
    now = datetime.now()
    return f"{now.day} {now.strftime('%b %Y')}"


def validate_project_dir(project_dir: Path) -> str | None:
    if sys.version_info < (3, 9):
        return f"Python 3.9 or newer is required (this is Python {sys.version.split()[0]})."
    if not project_dir.exists() or not project_dir.is_dir():
        return f"Project folder does not exist: {project_dir}"
    proj_resolved = project_dir.resolve()
    kit_resolved = KIT_DIR.resolve()
    # Allow the kit's own throw-away scenario subfolders under .scenario-tmp/,
    # while still refusing the kit folder itself and all real kit subfolders.
    scenario_tmp = kit_resolved / ".scenario-tmp"
    in_scenario_tmp = scenario_tmp in proj_resolved.parents
    if proj_resolved == kit_resolved or (kit_resolved in proj_resolved.parents and not in_scenario_tmp):
        return "Refused: the project folder cannot be the kit folder or inside it."
    return None


def is_vercel_project(project_dir: Path) -> bool:
    """Return True if the project contains Vercel configuration."""
    return (project_dir / "vercel.json").is_file() or (project_dir / ".vercel").is_dir()


def is_python_vercel_project(project_dir: Path) -> bool:
    """Return True if vercel.json names a Python framework/runtime or the project has api/*.py."""
    vercel_json = project_dir / "vercel.json"
    if vercel_json.is_file():
        try:
            raw = vercel_json.read_bytes()
            _, text = decode_with_bom(raw)
            data = json.loads(text)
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


def is_python_vercel_runtime_item(name: str, is_dir: bool) -> bool:
    """Return True if name is a runtime file or folder a Python Vercel site needs to run."""
    low = name.lower()
    if is_dir:
        return low in PYTHON_VERCEL_RUNTIME_DIRS
    return low in PYTHON_VERCEL_RUNTIME_FILES


def read_ignore_patterns(project_dir: Path) -> list[str]:
    """Read non-comment patterns (including '!' lines) from .gitignore then .vercelignore."""
    patterns: list[str] = []
    for filename in (".gitignore", ".vercelignore"):
        path = project_dir / filename
        if not path.is_file():
            continue
        try:
            raw = path.read_bytes()
            _, text = decode_with_bom(raw)
        except (OSError, UnicodeDecodeError):
            continue
        for line in text.splitlines():
            cleaned = line.strip()
            if not cleaned or cleaned.startswith("#"):
                continue
            patterns.append(cleaned)
    return patterns


def is_ignored_top_level(name: str, is_dir: bool, patterns: list[str]) -> bool:
    """Match a top-level item against .gitignore / .vercelignore entries, respecting '!' lines."""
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


def dir_has_non_kit_content(folder: Path, folder_name: str, kit_owned_files: set[str]) -> bool:
    """Return True if a kit-shared folder (docs/ or scripts/) has any project files beyond kit files."""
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


def find_vercel_exposed_items(
    project_dir: Path,
    hint_names: list[str] | tuple[str, ...],
    kit_owned_files: set[str],
) -> list[str]:
    """Return sorted top-level project folders/files matching hint_names and not ignored."""
    if not is_vercel_project(project_dir):
        return []
    python_site = is_python_vercel_project(project_dir)
    ignore_patterns = read_ignore_patterns(project_dir)
    found: list[str] = []
    try:
        entries = sorted(project_dir.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return []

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
        if python_site and is_python_vercel_runtime_item(name, is_dir):
            continue
        if is_ignored_top_level(name, is_dir, ignore_patterns):
            continue
        if is_dir and name in ("docs", "scripts"):
            if not dir_has_non_kit_content(entry, name, kit_owned_files):
                continue
        found.append(matched_label)
    return sorted(found)


def resolve_web_mode(record: dict[str, Any] | None, requested_web: bool) -> bool:
    """Enable web check when --web is passed or was recorded in installed.json."""
    if requested_web:
        return True
    return isinstance(record, dict) and record.get("web") is True


def check_playwright_installed(project_dir: Path, expected_version: str) -> bool:
    """Return True if expected_version of playwright is installed in project_dir/.venv."""
    py = venv_python_path(project_dir)
    if not py.is_file():
        return False
    try:
        proc = subprocess.run(
            [str(py), "-c", "import importlib.metadata as m; print(m.version('playwright'))"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    if proc.returncode != 0:
        return False
    installed_ver = proc.stdout.strip()
    return bool(installed_ver) and (not expected_version or installed_ver == expected_version)


def _git_env_for_project(project_dir: Path) -> dict[str, str]:
    env = os.environ.copy()
    resolved = project_dir.resolve()
    parent = resolved.parent
    if parent != resolved:
        existing = env.get("GIT_CEILING_DIRECTORIES", "")
        env["GIT_CEILING_DIRECTORIES"] = f"{parent}{os.pathsep}{existing}" if existing else str(parent)
    return env


def _format_git_rm_command(rel: str) -> str:
    target = f'"{rel}"' if " " in rel else rel
    return f"git rm --cached --quiet -- {target}"


def find_tracked_signal_files(project_dir: Path) -> tuple[list[str], list[str]]:
    """Return (tracked_signal_files, warn_lines) for kit signal files that git currently tracks."""
    if not (project_dir / ".git").is_dir():
        return [], []
    git_exe = shutil.which("git")
    if not git_exe:
        return [], []

    env = _git_env_for_project(project_dir)
    tracked: list[str] = []
    warnings: list[str] = []
    for rel in GIT_UNTRACKED_SIGNAL_FILES:
        try:
            proc = subprocess.run(
                [git_exe, "ls-files", "--", rel],
                cwd=str(project_dir),
                env=env,
                capture_output=True,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            warnings.append(
                f"WARN: could not check if git tracks {rel}. "
                f"If git tracks it, run by hand: {_format_git_rm_command(rel)}"
            )
            continue
        if proc.returncode != 0:
            warnings.append(
                f"WARN: could not check if git tracks {rel}. "
                f"If git tracks it, run by hand: {_format_git_rm_command(rel)}"
            )
            continue
        if proc.stdout.strip():
            tracked.append(rel)
    return tracked, warnings


def untrack_signal_files(project_dir: Path) -> tuple[list[str], list[str]]:
    """Remove tracked kit signal files from git's index only (keeping the files on disk)."""
    tracked, warnings = find_tracked_signal_files(project_dir)
    if not tracked:
        return [], warnings
    git_exe = shutil.which("git")
    if not git_exe:
        return [], warnings

    env = _git_env_for_project(project_dir)
    removed: list[str] = []
    for rel in tracked:
        try:
            proc = subprocess.run(
                [git_exe, "rm", "--cached", "--quiet", "--", rel],
                cwd=str(project_dir),
                env=env,
                capture_output=True,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            warnings.append(
                f"WARN: could not take {rel} off git's list. "
                f"Run by hand: {_format_git_rm_command(rel)}"
            )
            continue
        if proc.returncode != 0:
            warnings.append(
                f"WARN: could not take {rel} off git's list. "
                f"Run by hand: {_format_git_rm_command(rel)}"
            )
            continue
        removed.append(rel)
    return removed, warnings


def active_section_specs(project_dir: Path) -> list[tuple[str, str, str]]:
    """Return the marked sections that apply to this project."""
    specs = list(SECTION_SPECS)
    if is_vercel_project(project_dir):
        specs.append(VERCEL_SECTION_SPEC)
    return specs


def resolve_handoff_mode(record: dict[str, Any] | None, requested: str | None) -> str:
    """Pick private or public .handoff/ handling: explicit flag wins, then saved record, else private."""
    if requested in ("private", "public"):
        return requested
    if isinstance(record, dict) and record.get("handoff") in ("private", "public"):
        return record["handoff"]
    return "private"


def render_section_body(template_name: str, handoff_mode: str) -> str:
    """Load a section template and add the exclusions for this installation."""
    body_text = (SECTIONS_DIR / template_name).read_text(encoding="utf-8")
    if template_name == "gitignore.txt":
        body_text = body_text.rstrip("\r\n") + "\n.tools/progress-window-profile/\n.handoff/progress-window.json\n"
        lines = [line.strip() for line in body_text.splitlines()]
        if handoff_mode == "public" and ".handoff/" not in lines:
            body_text = body_text.rstrip("\r\n") + "\n.handoff/\n"
    if template_name == "vercelignore.txt":
        body_text = body_text.rstrip("\r\n") + f"\n{KEYS_AND_DATA_REL}\nscripts/progress.py\n"
    return body_text


def handoff_summary_line(handoff_mode: str) -> str:
    if handoff_mode == "public":
        return "Job reports in .handoff/: kept on this PC only (public repository)"
    return "Job reports in .handoff/: pushed with the code (private repository)"


def check_all_existing_sections(
    project_dir: Path,
    specs: list[tuple[str, str, str]] | None = None,
) -> tuple[list[str], list[str]]:
    """Return (non_utf8_files, broken_marker_errors) for existing section target files."""
    if specs is None:
        specs = active_section_specs(project_dir)
    non_utf8: list[str] = []
    marker_errors: list[str] = []
    for _, rel_path, kind in specs:
        target = project_dir / rel_path
        if not target.is_file():
            continue
        try:
            _, text = decode_with_bom(target.read_bytes())
        except UnicodeDecodeError:
            non_utf8.append(rel_path)
            continue
        _, _, err = inspect_markers(text, kind)
        if err:
            marker_errors.append(f"{rel_path}: {err}")
    return non_utf8, marker_errors


def print_section_validation_errors(non_utf8: list[str], marker_errors: list[str]) -> bool:
    """Print refusal messages for non-UTF-8 files or broken markers. Return True if any error."""
    if non_utf8:
        print_group(
            "Refused: these files are not saved as UTF-8 text, so nothing was changed:",
            non_utf8,
        )
        print(
            "Fix: open the file in VS Code, click the encoding in the bottom bar -> "
            "Save with Encoding -> UTF-8, then run the installer again."
        )
    if marker_errors:
        print("Refused: a marked section is broken, so nothing was changed:")
        for msg in marker_errors:
            print(f"  - {msg}")
    return bool(non_utf8 or marker_errors)


def build_install_plan(
    project_dir: Path,
    kit_meta: dict[str, Any],
    *,
    skip_venv: bool,
    replace_conflicts: bool,
    handoff: str | None = None,
    web: bool = False,
    requested_mode: int | None = None,
    guideline_override: str | None = None,
    ui_styles_override: str | None = None,
) -> dict[str, Any]:
    """Work out every install action without changing anything on disk."""
    wm = load_workmode_module()
    kit_version = kit_meta["kit_version"]
    record = load_record(project_dir)
    recorded_files: dict[str, str] = record.get("files", {}) if isinstance(record, dict) else {}
    handoff_mode = resolve_handoff_mode(record, handoff)
    web_enabled = resolve_web_mode(record, web)
    vercel_project = is_vercel_project(project_dir)
    playwright_version = str(kit_meta.get("playwright_version", "")).strip()
    vercel_hint_names = kit_meta.get("vercel_hint_names")
    if not isinstance(vercel_hint_names, list):
        vercel_hint_names = list(DEFAULT_VERCEL_HINT_NAMES)

    # Plan work mode: create when missing (default 1), keep when already present.
    wm_status, wm_data, wm_err = wm.load_mode_file(project_dir)
    mode_note: str | None = None
    extra_warn_lines: list[str] = []
    if wm_status == "missing":
        mode_action = "create"
        mode_target = requested_mode if requested_mode is not None else 1
    elif wm_status == "ok" and wm_data is not None:
        mode_action = "keep"
        mode_target = int(wm_data["mode"])
        if requested_mode is not None and requested_mode != mode_target:
            mode_note = f"NOTE: work mode stays {mode_target}; switch with /work-mode."
    else:
        mode_action = "broken"
        mode_target = 1
        extra_warn_lines.append(
            f"WARN: {WORK_MODE_REL.as_posix()} is broken ({wm_err}); left untouched."
        )

    # Plan guideline copy and CLAUDE-Ansell-*.md detail files for Antigravity (work mode 3).
    guideline_src = resolve_guideline_source(kit_meta, guideline_override)
    guideline_dst = project_dir / GUIDELINE_DEST_REL
    guideline_hash: str | None = None
    guideline_detail_actions: dict[str, dict[str, Any]] = {}
    guideline_detail_stale: list[str] = []
    if guideline_src is not None and guideline_src.is_file():
        guideline_hash = sha256_file(guideline_src)
        if not guideline_dst.is_file():
            guideline_action = "create"
        elif sha256_file(guideline_dst) != guideline_hash:
            guideline_action = "update"
        else:
            guideline_action = "unchanged"
        master_details = collect_guideline_detail_files(guideline_src)
        for name, src in master_details.items():
            d_hash = sha256_file(src)
            d_dst = project_dir / GUIDELINE_DIR_REL / name
            if not d_dst.is_file():
                d_action = "create"
            elif sha256_file(d_dst) != d_hash:
                d_action = "update"
            else:
                d_action = "unchanged"
            guideline_detail_actions[name] = {"action": d_action, "src": src, "hash": d_hash}
        guideline_dir_existing = project_dir / GUIDELINE_DIR_REL
        if guideline_dir_existing.is_dir():
            for existing in sorted(guideline_dir_existing.glob(GUIDELINE_DETAIL_GLOB)):
                if existing.is_file() and existing.name not in master_details:
                    guideline_detail_stale.append(existing.name)
    else:
        guideline_action = "missing"
        if guideline_dst.is_file():
            guideline_hash = sha256_file(guideline_dst)
        extra_warn_lines.append(
            "WARN: guideline file not found; work mode 3 needs your guideline to follow your rules."
        )

    # Plan style database text copy for Antigravity (work mode 3).
    old_ui_styles_recorded: dict[str, str] = {}
    if isinstance(record, dict) and isinstance(record.get("ui_styles_files"), dict):
        old_ui_styles_recorded = {
            k: v
            for k, v in record["ui_styles_files"].items()
            if isinstance(k, str) and isinstance(v, str)
        }
    ui_styles_src = resolve_ui_styles_source(kit_meta, ui_styles_override)
    ui_styles_actions: dict[str, dict[str, Any]] = {}
    ui_styles_stale: list[str] = []
    if ui_styles_src is not None and ui_styles_src.is_dir():
        ui_styles_status = "present"
        master_ui_files = collect_ui_styles_files(ui_styles_src)
        for rel, src in master_ui_files.items():
            src_hash = sha256_file(src)
            dst = project_dir / UI_STYLES_DEST_REL / rel
            if not dst.is_file():
                u_action = "create"
            elif sha256_file(dst) != src_hash:
                u_action = "update"
            else:
                u_action = "unchanged"
            ui_styles_actions[rel] = {"action": u_action, "src": src, "hash": src_hash}
        for rel in sorted(old_ui_styles_recorded.keys()):
            if rel not in master_ui_files:
                dst = safe_ui_styles_dest(project_dir, rel)
                if dst is not None and dst.is_file():
                    ui_styles_stale.append(rel)
    else:
        ui_styles_status = "missing"
        extra_warn_lines.append(
            "WARN: style database folder not found; work mode 3 won't have a local copy of ui-styles."
        )

    kit_files = collect_kit_files(include_web=web_enabled)
    kit_actions: dict[str, dict[str, Any]] = {}
    helper_conflicts: list[tuple[str, str]] = []
    for rel, src in kit_files.items():
        dst = project_dir / rel
        kit_bytes = src.read_bytes()
        kit_hash = sha256_bytes(kit_bytes)
        if not dst.exists():
            kit_actions[rel] = {"action": "create", "src": src, "hash": kit_hash, "bytes": kit_bytes}
            continue
        dst_hash = sha256_file(dst)
        if dst_hash == kit_hash:
            kit_actions[rel] = {
                "action": "unchanged", "src": src, "hash": kit_hash, "bytes": kit_bytes,
                "owner_original": rel not in recorded_files,
            }
            continue
        if rel in recorded_files:
            action = "replace" if dst_hash == recorded_files[rel] else "replace_backup"
            kit_actions[rel] = {"action": action, "src": src, "hash": kit_hash, "bytes": kit_bytes}
            continue
        if rel.startswith(CLAUDE_AGENTS_PREFIX) and not replace_conflicts:
            fname = rel[len(CLAUDE_AGENTS_PREFIX):]
            prefixed_rel = f"{CLAUDE_AGENTS_PREFIX}kit-{fname}"
            prefixed_dst = project_dir / prefixed_rel
            prefixed_bytes = prefix_kit_helper_bytes(kit_bytes)
            prefixed_hash = sha256_bytes(prefixed_bytes)
            if not prefixed_dst.exists():
                p_action = "create"
            else:
                p_dst_hash = sha256_file(prefixed_dst)
                if p_dst_hash == prefixed_hash:
                    p_action = "unchanged"
                elif prefixed_rel in recorded_files:
                    p_action = "replace" if p_dst_hash == recorded_files[prefixed_rel] else "replace_backup"
                else:
                    p_action = "conflict"
            helper_conflicts.append((rel, prefixed_rel))
            kit_actions[prefixed_rel] = {
                "action": p_action,
                "src": src,
                "hash": prefixed_hash,
                "bytes": prefixed_bytes,
                "owner_original": p_action == "unchanged" and prefixed_rel not in recorded_files,
            }
            continue
        action = "replace_backup" if replace_conflicts else "conflict"
        kit_actions[rel] = {
            "action": action, "src": src, "hash": kit_hash, "bytes": kit_bytes,
            "owner_original": replace_conflicts,
        }

    # Files listed in the previous record that are no longer part of this kit.
    retired_actions: dict[str, dict[str, Any]] = {}
    for rel, old_hash in sorted(recorded_files.items()):
        if rel in kit_actions:
            continue
        dst = project_dir / rel
        if dst.is_file():
            modified = sha256_file(dst) != old_hash
            retired_actions[rel] = {"modified": modified}

    settings_plan = plan_settings_merge(project_dir, record)
    editor_plan = plan_editor_settings(project_dir, (record or {}).get("editor_settings"))
    if editor_plan.get("warning"):
        extra_warn_lines.append(editor_plan["warning"])

    starters = collect_starters()
    starter_actions: dict[str, dict[str, Any]] = {}
    for rel, src in starters.items():
        dst = project_dir / rel
        starter_actions[rel] = {
            "action": "keep" if dst.exists() else "create",
            "src": src,
        }

    # Always include .gitignore so .venv and backup folders are ignored even if git is set up later.
    # Include .vercelignore only when the project has Vercel config.
    section_actions: dict[str, dict[str, Any]] = {}
    for template_name, rel_path, kind in active_section_specs(project_dir):
        body_text = render_section_body(template_name, handoff_mode)
        action, new_bytes, created_new, separator, err = plan_section_bytes(
            project_dir / rel_path,
            body_text,
            kind,
            kit_version,
        )
        section_actions[rel_path] = {
            "action": action,
            "new_bytes": new_bytes,
            "created_new": created_new,
            "separator": separator,
            "error": err,
        }

    wait_minutes = read_wait_minutes(KIT_WATCH_PATH)
    remove_stale_stop, leftover_warnings = inspect_leftovers(project_dir, wait_minutes)

    if skip_venv:
        venv_action = "skip"
    else:
        venv_action = check_venv_status(project_dir)

    if not web_enabled:
        web_pip_action = "none"
    elif skip_venv:
        web_pip_action = "skip_venv"
    elif venv_action == "unchanged" and check_playwright_installed(project_dir, playwright_version):
        web_pip_action = "unchanged"
    else:
        web_pip_action = "install"

    kit_owned_for_hints = set(kit_actions.keys()) | set(recorded_files.keys()) | KIT_DOC_HINT_FILES | {KEYS_AND_DATA_REL}
    vercel_exposed = find_vercel_exposed_items(project_dir, vercel_hint_names, kit_owned_for_hints)

    warnings = list(leftover_warnings)
    ext_warn = check_extension_warning(kit_meta)
    if ext_warn:
        warnings.append(ext_warn)

    return {
        "record": record,
        "handoff_mode": handoff_mode,
        "web_enabled": web_enabled,
        "web_pip_action": web_pip_action,
        "playwright_version": playwright_version,
        "is_vercel": vercel_project,
        "vercel_exposed": vercel_exposed,
        "kit_actions": kit_actions,
        "helper_conflicts": helper_conflicts,
        "retired_actions": retired_actions,
        "settings_plan": settings_plan,
        "editor_plan": editor_plan,
        "starter_actions": starter_actions,
        "section_actions": section_actions,
        "mode_action": mode_action,
        "mode_target": mode_target,
        "mode_name": wm.MODE_NAMES[mode_target],
        "mode_note": mode_note,
        "guideline_action": guideline_action,
        "guideline_src": guideline_src,
        "guideline_hash": guideline_hash,
        "guideline_detail_actions": guideline_detail_actions,
        "guideline_detail_stale": guideline_detail_stale,
        "ui_styles_status": ui_styles_status,
        "ui_styles_actions": ui_styles_actions,
        "ui_styles_stale": ui_styles_stale,
        "ui_styles_recorded_fallback": old_ui_styles_recorded,
        "extra_warn_lines": extra_warn_lines,
        "remove_stale_stop": remove_stale_stop,
        "venv_action": venv_action,
        "warnings": warnings,
    }


def find_unwritable_install_files(project_dir: Path, plan: dict[str, Any]) -> list[str]:
    """Return sorted relative paths of existing files the plan will change or remove that can't be written."""
    targets: set[str] = set()
    for rel, info in plan["kit_actions"].items():
        if info["action"] in ("replace", "replace_backup"):
            targets.add(rel)
    for rel in plan["retired_actions"]:
        targets.add(rel)
    for rel, info in plan["section_actions"].items():
        if info["action"] in ("add", "update") and not info["created_new"]:
            targets.add(rel)
    if plan.get("settings_plan", {}).get("action") == "update" and (project_dir / SETTINGS_REL).is_file():
        targets.add(SETTINGS_REL.as_posix())
    if plan["editor_plan"]["action"] == "update":
        targets.add(EDITOR_SETTINGS_REL.as_posix())
    if plan["mode_action"] == "create" and (project_dir / BOARD_REL).is_file():
        targets.add(BOARD_REL.as_posix())
    if plan["guideline_action"] == "update" and (project_dir / GUIDELINE_DEST_REL).is_file():
        targets.add(GUIDELINE_DEST_REL.as_posix())
    for name, info in plan.get("guideline_detail_actions", {}).items():
        if info["action"] == "update":
            targets.add((GUIDELINE_DIR_REL / name).as_posix())
    for name in plan.get("guideline_detail_stale", []):
        targets.add((GUIDELINE_DIR_REL / name).as_posix())
    for rel, info in plan.get("ui_styles_actions", {}).items():
        if info["action"] == "update":
            targets.add((UI_STYLES_DEST_REL / rel).as_posix())
    for rel in plan.get("ui_styles_stale", []):
        targets.add((UI_STYLES_DEST_REL / rel).as_posix())
    if plan["remove_stale_stop"]:
        targets.add(".handoff/stop-shift")
    if (project_dir / RECORD_REL).is_file():
        targets.add(RECORD_REL.as_posix())
    if (project_dir / LOCAL_RECORD_REL).is_file():
        targets.add(LOCAL_RECORD_REL.as_posix())
    return [
        rel
        for rel in sorted(targets)
        if (project_dir / rel).is_file() and not is_file_writable(project_dir / rel)
    ]


def print_install_summary(
    plan: dict[str, Any],
    *,
    applied: bool,
    venv_succeeded: bool = True,
    web_pip_succeeded: bool = True,
    unwritable: list[str] | None = None,
    git_untrack_files: list[str] | None = None,
    git_untrack_warnings: list[str] | None = None,
) -> None:
    kit_actions = plan["kit_actions"]
    helper_conflicts = list(plan.get("helper_conflicts") or [])
    retired_actions = plan["retired_actions"]
    settings_plan = plan.get("settings_plan") or {}
    editor_plan = plan["editor_plan"]
    starter_actions = plan["starter_actions"]
    section_actions = plan["section_actions"]

    to_create = [r for r, info in kit_actions.items() if info["action"] == "create"]
    if settings_plan.get("action") == "create":
        to_create.append(SETTINGS_REL.as_posix())
    if editor_plan["action"] == "create":
        to_create.append(EDITOR_SETTINGS_REL.as_posix())
    to_create += [r for r, info in starter_actions.items() if info["action"] == "create"]
    to_create += [
        f"{r} (with the kit's section)"
        for r, info in section_actions.items()
        if info["action"] == "add" and info["created_new"]
    ]

    to_replace = [r for r, info in kit_actions.items() if info["action"] == "replace"]
    to_replace_backup = [r for r, info in kit_actions.items() if info["action"] == "replace_backup"]
    retired_note = "saved in safety copy first" if applied else "saving a safety copy first"
    to_remove_retired = [
        f"{r} (changed by hand; {retired_note})" if info["modified"] else r
        for r, info in retired_actions.items()
    ]
    conflicts = [r for r, info in kit_actions.items() if info["action"] == "conflict"]
    kept_starters = [r for r, info in starter_actions.items() if info["action"] == "keep"]
    sec_add_existing = [
        r for r, info in section_actions.items() if info["action"] == "add" and not info["created_new"]
    ]
    sec_update = [r for r, info in section_actions.items() if info["action"] == "update"]

    pw_ver = plan.get("playwright_version", "")
    pw_spec = f"playwright=={pw_ver}" if pw_ver else "playwright"
    web_pip_action = plan.get("web_pip_action", "none")
    mode_action = plan.get("mode_action", "keep")
    mode_target = plan.get("mode_target", 1)
    mode_name = plan.get("mode_name", "Claude Code + Antigravity")
    mode_note = plan.get("mode_note")
    guideline_action = plan.get("guideline_action", "unchanged")
    guideline_detail_actions = plan.get("guideline_detail_actions") or {}
    guideline_detail_stale = list(plan.get("guideline_detail_stale") or [])
    guideline_detail_changed = any(
        info["action"] in ("create", "update") for info in guideline_detail_actions.values()
    ) or bool(guideline_detail_stale)
    ui_styles_status = plan.get("ui_styles_status", "missing")
    ui_styles_actions = plan.get("ui_styles_actions") or {}
    ui_create = [r for r, info in ui_styles_actions.items() if info["action"] == "create"]
    ui_update = [r for r, info in ui_styles_actions.items() if info["action"] == "update"]
    ui_stale = list(plan.get("ui_styles_stale") or [])
    untrack_list = list(git_untrack_files or [])
    untrack_warns = list(plan.get("extra_warn_lines") or []) + list(git_untrack_warnings or [])

    any_change = bool(
        to_create
        or to_replace
        or to_replace_backup
        or to_remove_retired
        or settings_plan.get("action") in ("create", "update")
        or editor_plan["action"] == "update"
        or sec_add_existing
        or sec_update
        or mode_action == "create"
        or guideline_action in ("create", "update")
        or guideline_detail_changed
        or ui_create
        or ui_update
        or ui_stale
        or plan["remove_stale_stop"]
        or untrack_list
        or (plan["venv_action"] in ("create", "broken") and (not applied or venv_succeeded))
        or (web_pip_action == "install" and (not applied or web_pip_succeeded))
    )

    if applied:
        print_group("Created:", to_create)
        print_group("Replaced:", to_replace)
        print_group("Replaced (your changes saved first):", to_replace_backup)
        print_group("Removed (no longer part of the kit):", to_remove_retired)
        print_group("Added the kit's section to:", sec_add_existing)
        print_group("Updated the kit's section in:", sec_update)
        if settings_plan.get("action") == "update":
            print(f"Merged kit settings into: {SETTINGS_REL.as_posix()}")
        if editor_plan["action"] == "update":
            print(f"Merged progress browser settings into: {EDITOR_SETTINGS_REL.as_posix()}")
        if mode_action == "create":
            print(f"Work mode: set to {mode_target} ({mode_name}).")
        elif mode_action == "keep":
            print(f"Work mode: kept {mode_target} ({mode_name}).")
        if mode_note:
            print(mode_note)
        if guideline_action == "create":
            print(f"Guideline copy: copied to {GUIDELINE_DEST_REL.as_posix()}.")
        elif guideline_action == "update":
            print(f"Guideline copy: updated {GUIDELINE_DEST_REL.as_posix()}.")
        for name, info in sorted(guideline_detail_actions.items()):
            rel_detail = (GUIDELINE_DIR_REL / name).as_posix()
            if info["action"] == "create":
                print(f"Guideline copy: copied to {rel_detail}.")
            elif info["action"] == "update":
                print(f"Guideline copy: updated {rel_detail}.")
        for name in guideline_detail_stale:
            print(f"Guideline copy: removed old {(GUIDELINE_DIR_REL / name).as_posix()}.")
        if ui_create and not ui_update and not ui_stale:
            print(f"Style database copy: copied {len(ui_create)} text file(s) to {UI_STYLES_DEST_REL.as_posix()}/.")
        elif ui_create or ui_update or ui_stale:
            ui_parts: list[str] = []
            if ui_create:
                ui_parts.append(f"copied {len(ui_create)}")
            if ui_update:
                ui_parts.append(f"updated {len(ui_update)}")
            if ui_stale:
                ui_parts.append(f"removed {len(ui_stale)} old")
            print(f"Style database copy: updated {UI_STYLES_DEST_REL.as_posix()}/ ({', '.join(ui_parts)}).")
        if plan["remove_stale_stop"]:
            print_group("Removed old stop signal:", [".handoff/stop-shift"])
        for rel in untrack_list:
            print(f"Taken off git's list (the file stays on this PC): {rel}. Commit this change with the upgrade.")
        if venv_succeeded:
            if plan["venv_action"] == "create":
                print_group("Python environment:", ["created .venv"])
            elif plan["venv_action"] == "broken":
                print_group("Python environment:", ["renamed broken .venv and created a new one"])
        if web_pip_action == "install" and web_pip_succeeded:
            print_group("Web check (Playwright):", [f"installed {pw_spec} into .venv (no browser download)"])
        elif web_pip_action == "skip_venv":
            print_group("Web check (Playwright):", ["copied scripts/webcheck.py; skipped pip install (--skip-venv)"])
    else:
        print_group("Will create:", to_create)
        print_group("Will replace:", to_replace)
        print_group("Will replace (saving your changes first):", to_replace_backup)
        print_group("Will remove (no longer part of the kit):", to_remove_retired)
        print_group("Will add the kit's section to:", sec_add_existing)
        print_group("Will update the kit's section in:", sec_update)
        if editor_plan["action"] == "update":
            print(f"Will merge progress browser settings into: {EDITOR_SETTINGS_REL.as_posix()}")
        if settings_plan.get("action") in ("create", "update") and settings_plan.get("merged_text"):
            if settings_plan.get("action") == "update":
                print(f"Will merge kit settings into: {SETTINGS_REL.as_posix()}")
            print(f"Preview of merged {SETTINGS_REL.as_posix()}:")
            for ln in settings_plan["merged_text"].rstrip("\n").splitlines():
                print(f"  {ln}")
        if mode_action == "create":
            print(f"Work mode: will set to {mode_target} ({mode_name}).")
        elif mode_action == "keep":
            print(f"Work mode: will keep {mode_target} ({mode_name}).")
        if mode_note:
            print(mode_note)
        if guideline_action == "create":
            print(f"Guideline copy: will copy to {GUIDELINE_DEST_REL.as_posix()}.")
        elif guideline_action == "update":
            print(f"Guideline copy: will update {GUIDELINE_DEST_REL.as_posix()}.")
        elif guideline_action == "unchanged":
            print(f"Guideline copy: up to date ({GUIDELINE_DEST_REL.as_posix()}).")
        elif guideline_action == "missing":
            print("Guideline copy: not found (work mode 3 needs your guideline).")
        for name, info in sorted(guideline_detail_actions.items()):
            rel_detail = (GUIDELINE_DIR_REL / name).as_posix()
            if info["action"] == "create":
                print(f"Guideline copy: will copy to {rel_detail}.")
            elif info["action"] == "update":
                print(f"Guideline copy: will update {rel_detail}.")
            elif info["action"] == "unchanged":
                print(f"Guideline copy: up to date ({rel_detail}).")
        for name in guideline_detail_stale:
            print(f"Guideline copy: will remove old {(GUIDELINE_DIR_REL / name).as_posix()}.")
        if ui_styles_status == "missing":
            print("Style database copy: not found (work mode 3 won't have a local copy).")
        elif ui_create and not ui_update and not ui_stale:
            print(f"Style database copy: will copy {len(ui_create)} text file(s) to {UI_STYLES_DEST_REL.as_posix()}/.")
        elif ui_create or ui_update or ui_stale:
            ui_parts = []
            if ui_create:
                ui_parts.append(f"copy {len(ui_create)}")
            if ui_update:
                ui_parts.append(f"update {len(ui_update)}")
            if ui_stale:
                ui_parts.append(f"remove {len(ui_stale)} old")
            print(f"Style database copy: will update {UI_STYLES_DEST_REL.as_posix()}/ ({', '.join(ui_parts)}).")
            if ui_stale:
                print_group(
                    "Will remove old style database files:",
                    [(UI_STYLES_DEST_REL / r).as_posix() for r in ui_stale],
                )
        else:
            print(
                f"Style database copy: up to date ({len(ui_styles_actions)} text file(s) in "
                f"{UI_STYLES_DEST_REL.as_posix()}/)."
            )
        if plan["remove_stale_stop"]:
            print_group("Will remove old stop signal:", [".handoff/stop-shift"])
        for rel in untrack_list:
            print(f"Will take off git's list (the file stays on this PC): {rel}")
        if plan["venv_action"] == "create":
            print_group("Python environment:", ["create .venv"])
        elif plan["venv_action"] == "broken":
            print_group("Python environment:", ["rename broken .venv and create a new one"])
        if web_pip_action == "install":
            print_group("Web check (Playwright):", [f"install {pw_spec} into .venv (no browser download)"])
        elif web_pip_action == "skip_venv":
            print_group("Web check (Playwright):", ["copy scripts/webcheck.py; skip pip install (--skip-venv)"])

    print_group("Yours, kept:", kept_starters)
    print(handoff_summary_line(plan["handoff_mode"]))
    if not applied and plan.get("is_vercel") and not plan.get("web_enabled"):
        print("Website project: add --web to get the web check (Playwright).")
    vercel_exposed = plan.get("vercel_exposed") or []
    if vercel_exposed:
        print_group("Vercel may show these project files on your website:", vercel_exposed)
        print("To hide them from the website, add them below the kit's section in .vercelignore.")
    if helper_conflicts:
        print_group(
            "Helper name conflicts (your own helper kept; kit helper installed as kit-<name>.md):",
            [f"{orig} -> kept yours; kit helper as {pref}" for orig, pref in helper_conflicts],
        )
        print(
            "Choices: install the kit's helper as kit-<name>.md (default), or run again with "
            "--replace-conflicts to save yours in a safety copy and replace it."
        )
    settings_questions = list(settings_plan.get("questions") or [])
    if settings_questions:
        print_group("Questions for Claude to ask the owner (.claude/settings.json):", settings_questions)
    if conflicts:
        print_group("Conflicts (your own files that would be overwritten):", conflicts)
        print(
            "Fix: rename or move your file, or run again with --replace-conflicts "
            "to save it in a safety copy and replace it."
        )
    if unwritable:
        print_unwritable_files(unwritable)
    if not any_change and not conflicts and not unwritable:
        print("Nothing to change: everything is already up to date.")
    print_group("Warnings:", plan["warnings"])
    for warn_line in untrack_warns:
        print(warn_line)
    if not applied:
        print("Preview only: nothing was changed.")


def apply_install(
    project_dir: Path,
    kit_meta: dict[str, Any],
    plan: dict[str, Any],
    *,
    skip_venv: bool,
) -> int:
    kit_actions = plan["kit_actions"]
    retired_actions = plan["retired_actions"]
    starter_actions = plan["starter_actions"]
    section_actions = plan["section_actions"]
    old_record = plan["record"]
    starter_hashes = dict((old_record or {}).get("starter_hashes") or {})
    original_backups = dict((old_record or {}).get("original_backups") or {})
    owner_originals = {
        rel for rel, info in kit_actions.items() if info.get("owner_original") and rel not in original_backups
    }
    board_original_hash = (old_record or {}).get("board_original_hash")

    # Back up every existing file that will be replaced, updated, or retired.
    files_to_backup: list[str] = []
    for rel, info in kit_actions.items():
        if info["action"] in ("replace", "replace_backup") or rel in owner_originals:
            files_to_backup.append(rel)
    for rel in retired_actions:
        files_to_backup.append(rel)
    for rel, info in section_actions.items():
        if info["action"] in ("add", "update") and not info["created_new"]:
            files_to_backup.append(rel)
    settings_plan = plan.get("settings_plan") or {}
    editor_plan = plan["editor_plan"]
    if settings_plan.get("action") == "update" and (project_dir / SETTINGS_REL).is_file():
        files_to_backup.append(SETTINGS_REL.as_posix())
    if editor_plan["action"] == "update":
        files_to_backup.append(EDITOR_SETTINGS_REL.as_posix())
    if plan["mode_action"] == "create" and (project_dir / BOARD_REL).is_file():
        files_to_backup.append(BOARD_REL.as_posix())
    if plan["guideline_action"] == "update" and (project_dir / GUIDELINE_DEST_REL).is_file():
        files_to_backup.append(GUIDELINE_DEST_REL.as_posix())
    for name, info in plan.get("guideline_detail_actions", {}).items():
        if info["action"] == "update":
            files_to_backup.append((GUIDELINE_DIR_REL / name).as_posix())
    for name in plan.get("guideline_detail_stale", []):
        files_to_backup.append((GUIDELINE_DIR_REL / name).as_posix())
    for rel, info in plan.get("ui_styles_actions", {}).items():
        if info["action"] == "update":
            files_to_backup.append((UI_STYLES_DEST_REL / rel).as_posix())
    for rel in plan.get("ui_styles_stale", []):
        files_to_backup.append((UI_STYLES_DEST_REL / rel).as_posix())

    backup_dir, existing_to_backup = prepare_backup_dir(project_dir, files_to_backup)
    current_file = ""
    replaced_owner_paths: list[str] = []
    record_saved = False

    try:
        if backup_dir is not None:
            for rel in existing_to_backup:
                current_file = rel
                src = project_dir / rel
                dst = backup_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
                if rel in owner_originals:
                    original_backups[rel] = {
                        "path": dst.relative_to(project_dir).as_posix(),
                        "sha256": sha256_file(dst),
                    }
                if rel == BOARD_REL.as_posix() and plan["mode_action"] == "create":
                    board_original_hash = sha256_file(dst)

        # 1. Copy kit files
        for rel, info in kit_actions.items():
            if rel in owner_originals and rel not in original_backups:
                current_file = rel
                raise OSError("the original file could not be saved")
            if info["action"] in ("create", "replace", "replace_backup"):
                current_file = rel
                dst = project_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                if rel in owner_originals:
                    if sha256_file(dst) != original_backups[rel]["sha256"]:
                        raise OSError("the original file changed after its safety copy was made")
                    replaced_owner_paths.append(rel)
                dst.write_bytes(info["bytes"])

        # 1b. Create or merge .claude/settings.json
        if settings_plan.get("action") in ("create", "update") and settings_plan.get("new_bytes") is not None:
            current_file = SETTINGS_REL.as_posix()
            s_dst = project_dir / SETTINGS_REL
            s_dst.parent.mkdir(parents=True, exist_ok=True)
            s_dst.write_bytes(settings_plan["new_bytes"])
        if editor_plan["action"] in ("create", "update"):
            current_file = EDITOR_SETTINGS_REL.as_posix()
            target = project_dir / EDITOR_SETTINGS_REL
            target.parent.mkdir(parents=True, exist_ok=True)
            write_bytes_atomically(target, editor_plan["bytes"])

        # 2. Remove retired kit files and any folders they left empty
        deleted_retired: list[Path] = []
        for rel in retired_actions:
            current_file = rel
            dst = project_dir / rel
            if dst.is_file():
                dst.unlink()
                deleted_retired.append(dst)
        if deleted_retired:
            current_file = "empty kit folder"
            remove_empty_kit_dirs(project_dir, deleted_retired)

        # 3. Copy missing starters
        for rel, info in starter_actions.items():
            if info["action"] == "create":
                current_file = rel
                dst = project_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                data = info["src"].read_bytes()
                try:
                    with dst.open("xb") as stream:
                        stream.write(data)
                except FileExistsError:
                    # A file appeared after preview. Its contents belong to the project.
                    starter_hashes.pop(rel, None)
                else:
                    starter_hashes[rel] = sha256_bytes(data)

        # 4. Write marked sections
        for rel, info in section_actions.items():
            if info["action"] in ("add", "update") and info["new_bytes"] is not None:
                current_file = rel
                dst = project_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(info["new_bytes"])

        # 5. Remove stale stop signal if planned
        if plan["remove_stale_stop"]:
            current_file = ".handoff/stop-shift"
            stop_file = project_dir / ".handoff" / "stop-shift"
            if stop_file.is_file():
                stop_file.unlink()

        # 6. Ensure .handoff/ready/ exists
        current_file = ".handoff/ready"
        (project_dir / ".handoff" / "ready").mkdir(parents=True, exist_ok=True)

        # 6b. Set initial work mode (using workmode.py directly) when work-mode.json is missing
        wm_runtime_warns: list[str] = []
        if plan["mode_action"] == "create":
            current_file = WORK_MODE_REL.as_posix()
            wm = load_workmode_module()
            wm_buf = io.StringIO()
            with contextlib.redirect_stdout(wm_buf):
                wm_rc = wm.cmd_set(str(plan["mode_target"]), "Claude Code", "set at install", project_dir)
            for ln in wm_buf.getvalue().splitlines():
                if ln.startswith("WARN:"):
                    wm_runtime_warns.append(ln)
                elif wm_rc != 0 and ln.startswith("FAIL:"):
                    wm_runtime_warns.append(f"WARN: {ln[len('FAIL:'):].strip()}")

        # 6c. Copy or update the guideline copy and CLAUDE-Ansell-*.md detail files for Antigravity (work mode 3)
        if plan["guideline_action"] in ("create", "update") and plan["guideline_src"] is not None:
            current_file = GUIDELINE_DEST_REL.as_posix()
            g_dst = project_dir / GUIDELINE_DEST_REL
            g_dst.parent.mkdir(parents=True, exist_ok=True)
            g_dst.write_bytes(plan["guideline_src"].read_bytes())
        for name, info in sorted(plan.get("guideline_detail_actions", {}).items()):
            if info["action"] in ("create", "update"):
                current_file = (GUIDELINE_DIR_REL / name).as_posix()
                d_dst = project_dir / GUIDELINE_DIR_REL / name
                d_dst.parent.mkdir(parents=True, exist_ok=True)
                d_dst.write_bytes(info["src"].read_bytes())
        for name in plan.get("guideline_detail_stale", []):
            d_dst = project_dir / GUIDELINE_DIR_REL / name
            if d_dst.is_file():
                current_file = (GUIDELINE_DIR_REL / name).as_posix()
                d_dst.unlink()

        # 6d. Copy, update, or prune recorded style database text files for Antigravity (work mode 3)
        if plan.get("ui_styles_status") == "present":
            for rel, info in plan["ui_styles_actions"].items():
                if info["action"] in ("create", "update"):
                    current_file = (UI_STYLES_DEST_REL / rel).as_posix()
                    u_dst = project_dir / UI_STYLES_DEST_REL / rel
                    u_dst.parent.mkdir(parents=True, exist_ok=True)
                    u_dst.write_bytes(info["src"].read_bytes())
            deleted_ui_stale: list[Path] = []
            for rel in plan.get("ui_styles_stale", []):
                u_dst = safe_ui_styles_dest(project_dir, rel)
                if u_dst is not None and u_dst.is_file():
                    current_file = (UI_STYLES_DEST_REL / rel).as_posix()
                    u_dst.unlink()
                    deleted_ui_stale.append(u_dst)
            if deleted_ui_stale:
                current_file = "empty style database folder"
                remove_empty_kit_dirs(project_dir, deleted_ui_stale)

        # 7. Write the installation record BEFORE creating .venv so a venv error still leaves a valid record.
        old_created: set[str] = set()
        old_separators: dict[str, str] = {}
        if isinstance(old_record, dict):
            if isinstance(old_record.get("created_files"), list):
                old_created = set(old_record["created_files"])
            if isinstance(old_record.get("section_separators"), dict):
                old_separators = {
                    k: v for k, v in old_record["section_separators"].items() if isinstance(v, str)
                }

        section_separators: dict[str, str] = {}
        for rel, info in sorted(section_actions.items()):
            if info["action"] == "add":
                if info["created_new"]:
                    old_created.add(rel)
                if info["separator"] is not None:
                    section_separators[rel] = info["separator"]
            elif rel in old_separators:
                section_separators[rel] = old_separators[rel]

        record_data: dict[str, Any] = {
            "kit_version": kit_meta["kit_version"],
            "tested_with_extension": kit_meta["tested_with_extension"],
            "extension_id": kit_meta["extension_id"],
            "extension_changelog": kit_meta.get("extension_changelog", ""),
            "installed_on": format_date_today(),
            "handoff": plan["handoff_mode"],
            "venv_skipped": bool(skip_venv),
            "files": {rel: info["hash"] for rel, info in sorted(kit_actions.items())},
            "sections": sorted(section_actions.keys()),
            "created_files": sorted(old_created),
            "section_separators": section_separators,
            "starter_hashes": starter_hashes,
            "original_backups": original_backups,
        }
        if board_original_hash:
            record_data["board_original_hash"] = board_original_hash
        if plan["web_enabled"]:
            record_data["web"] = True
        if plan.get("guideline_hash"):
            record_data["guideline_sha256"] = plan["guideline_hash"]
        if plan.get("guideline_detail_actions"):
            record_data["guideline_detail_files"] = {
                name: info["hash"] for name, info in sorted(plan["guideline_detail_actions"].items())
            }
        if plan.get("ui_styles_status") == "present":
            record_data["ui_styles_files"] = {
                rel: info["hash"] for rel, info in sorted(plan["ui_styles_actions"].items())
            }
        elif plan.get("ui_styles_recorded_fallback"):
            record_data["ui_styles_files"] = dict(sorted(plan["ui_styles_recorded_fallback"].items()))
        if settings_plan and settings_plan.get("action") != "error":
            orig_backup_rel = settings_plan.get("original_backup")
            if (
                orig_backup_rel is None
                and not settings_plan.get("created_file")
                and settings_plan.get("action") == "update"
                and backup_dir is not None
                and (backup_dir / SETTINGS_REL).is_file()
            ):
                orig_backup_rel = (backup_dir / SETTINGS_REL).relative_to(project_dir).as_posix()
            settings_rec_data: dict[str, Any] = {
                "created_file": bool(settings_plan.get("created_file", False)),
                "added_keys": list(settings_plan.get("added_keys", [])),
                "added_env_object": bool(settings_plan.get("added_env_object", False)),
            }
            if settings_plan.get("declined_keys"):
                settings_rec_data["declined_keys"] = list(settings_plan["declined_keys"])
            if orig_backup_rel:
                settings_rec_data["original_backup"] = orig_backup_rel
            record_data["settings"] = settings_rec_data

        editor_record = editor_plan["record"]
        if editor_record:
            if editor_plan["action"] == "update" and not editor_record.get("created_file") and not editor_record.get("original_backup"):
                if backup_dir is not None and (backup_dir / EDITOR_SETTINGS_REL).is_file():
                    editor_record["original_backup"] = (backup_dir / EDITOR_SETTINGS_REL).relative_to(project_dir).as_posix()
            record_data["editor_settings"] = editor_record

        current_file = RECORD_REL.as_posix()
        record_path = project_dir / RECORD_REL
        record_path.parent.mkdir(parents=True, exist_ok=True)
        record_bytes = (json.dumps(record_data, indent=2) + "\n").encode("utf-8")
        write_bytes_atomically(record_path, record_bytes)
        record_saved = True

        # Keep the kit's folder path on this PC only so installed.json can be pushed safely.
        local_data = {"kit_path": str(KIT_DIR.resolve())}
        current_file = LOCAL_RECORD_REL.as_posix()
        local_path = project_dir / LOCAL_RECORD_REL
        local_path.write_text(json.dumps(local_data, indent=2) + "\n", encoding="utf-8")

        # 8. Rename broken .venv before creating a fresh one
        if plan["venv_action"] == "broken":
            current_file = ".venv"
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            broken_dst = make_unique_dir(project_dir, f".venv-broken-{stamp}")
            (project_dir / ".venv").rename(broken_dst)
            print(f"Renamed broken .venv to {broken_dst.name}.")
    except OSError as exc:
        if not record_saved:
            for rel in replaced_owner_paths:
                try:
                    original = project_dir / original_backups[rel]["path"]
                    write_bytes_atomically(project_dir / rel, original.read_bytes())
                except OSError:
                    print(f"WARN: could not put back {rel}. Its original is in the safety copy.")
        print_apply_error(current_file or str(project_dir), exc, backup_dir)
        return 1

    git_untrack_done, git_untrack_warnings = untrack_signal_files(project_dir)
    all_runtime_warnings = wm_runtime_warns + git_untrack_warnings

    if plan["venv_action"] in ("create", "broken"):
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "venv", str(project_dir / ".venv")],
                capture_output=True,
                text=True,
                check=False,
            )
            venv_err = proc.stderr.strip() if proc.returncode != 0 else ""
            venv_failed = proc.returncode != 0
        except OSError as exc:
            venv_err = str(exc)
            venv_failed = True
        if venv_failed:
            print_install_summary(
                plan,
                applied=True,
                venv_succeeded=False,
                web_pip_succeeded=False,
                git_untrack_files=git_untrack_done,
                git_untrack_warnings=all_runtime_warnings,
            )
            if backup_dir is not None:
                print(f"Safety copy saved at: {backup_dir}")
            print("Failed to create .venv:")
            if venv_err:
                print(f"  {venv_err}")
            print(
                "The kit files are installed; fix the problem above and run the installer again "
                "(it will only create .venv)."
            )
            return 1

    if plan.get("web_pip_action") == "install":
        pw_ver = plan.get("playwright_version", "")
        pw_pkg = f"playwright=={pw_ver}" if pw_ver else "playwright"
        vpy = venv_python_path(project_dir)
        try:
            pip_proc = subprocess.run(
                [str(vpy), "-m", "pip", "install", "--no-cache-dir", pw_pkg],
                capture_output=True,
                text=True,
                check=False,
            )
            pip_err = pip_proc.stderr.strip() or pip_proc.stdout.strip() if pip_proc.returncode != 0 else ""
            pip_failed = pip_proc.returncode != 0
        except OSError as exc:
            pip_err = str(exc)
            pip_failed = True
        if pip_failed:
            print_install_summary(
                plan,
                applied=True,
                venv_succeeded=True,
                web_pip_succeeded=False,
                git_untrack_files=git_untrack_done,
                git_untrack_warnings=all_runtime_warnings,
            )
            if backup_dir is not None:
                print(f"Safety copy saved at: {backup_dir}")
            print(f"Failed to install {pw_pkg} into .venv:")
            if pip_err:
                print(f"  {pip_err}")
            print(
                "The kit files and .venv are installed; fix the problem above and run the installer again "
                "(it will only install Playwright)."
            )
            return 1

    print_install_summary(
        plan,
        applied=True,
        venv_succeeded=True,
        web_pip_succeeded=True,
        git_untrack_files=git_untrack_done,
        git_untrack_warnings=all_runtime_warnings,
    )
    if backup_dir is not None:
        print(f"Safety copy saved at: {backup_dir}")
    print(f"Installed kit {kit_meta['kit_version']} into: {project_dir}")
    print(r"Next: run `.venv\Scripts\python.exe scripts\selftest.py --quick`")
    return 0


def run_remove(project_dir: Path, *, dry_run: bool) -> int:
    record_path = project_dir / RECORD_REL
    if not record_path.is_file():
        print("The kit isn't installed here.")
        return 1

    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        print("Could not read the installation record (.antigravity-kit/installed.json).")
        return 1

    if not isinstance(record, dict):
        print("Could not read the installation record (.antigravity-kit/installed.json).")
        return 1
    recorded_files = sorted(record.get("files", {}).keys())
    recorded_sections = list(record.get("sections", []))
    created_files = set(record.get("created_files", []))
    section_separators = record.get("section_separators", {})
    if not isinstance(section_separators, dict):
        section_separators = {}

    kind_by_rel = {rel: kind for _, rel, kind in (*SECTION_SPECS, VERCEL_SECTION_SPEC)}
    remove_specs = [
        ("", rel, kind_by_rel.get(rel, "hash" if rel in (".gitignore", ".vercelignore") else "md"))
        for rel in recorded_sections
    ]

    try:
        non_utf8, section_errors = check_all_existing_sections(project_dir, specs=remove_specs)
    except OSError as exc:
        print(f"Could not read an existing file: {exc.strerror or exc}")
        return 1
    if print_section_validation_errors(non_utf8, section_errors):
        return 1

    local_path = project_dir / LOCAL_RECORD_REL
    work_mode_path = project_dir / WORK_MODE_REL
    guideline_dir = project_dir / GUIDELINE_DIR_REL
    guideline_path = project_dir / GUIDELINE_DEST_REL
    board_path = project_dir / BOARD_REL
    board_has_wm, board_without_mode = remove_workmode_block_bytes(board_path)

    original_files: dict[str, bytes] = {}
    starter_hashes = record.get("starter_hashes", {})
    removals: list[str] = []
    kept_starters: list[str] = []
    try:
        originals = record.get("original_backups", {})
        if not isinstance(originals, dict) or not isinstance(starter_hashes, dict):
            raise ValueError("the installation record has invalid backup or starter entries")
        for rel, info in sorted(originals.items()):
            target = recorded_project_path(project_dir, rel)
            if target.exists() and not target.is_file():
                raise ValueError(f"{rel} is no longer a file")
            if not isinstance(info, dict) or not isinstance(info.get("path"), str):
                raise ValueError(f"the original for {rel} has an invalid backup record")
            backup_path = recorded_project_path(project_dir, info["path"])
            backup_rel = backup_path.relative_to(project_dir)
            if (
                len(backup_rel.parts) < 3
                or backup_rel.parts[0] != RECORD_REL.parts[0]
                or not backup_rel.parts[1].startswith("backup-")
                or Path(*backup_rel.parts[2:]) != Path(rel)
            ):
                raise ValueError(f"the original for {rel} has an invalid backup location")
            if not backup_path.is_file():
                raise ValueError(f"the original for {rel} is missing from its safety copy")
            data = backup_path.read_bytes()
            if sha256_bytes(data) != info.get("sha256"):
                raise ValueError(f"the original for {rel} does not match its saved checksum")
            original_files[rel] = data

        for rel, digest in sorted(starter_hashes.items()):
            target = recorded_project_path(project_dir, rel)
            if target.is_file():
                current_bytes = board_without_mode if target == board_path and board_has_wm else target.read_bytes()
                if current_bytes is not None and sha256_bytes(current_bytes) == digest:
                    removals.append(rel)
                else:
                    kept_starters.append(rel)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Refused: {exc}. The kit and the installation record are still in place.")
        return 1

    record_files_present = [RECORD_REL.as_posix()]
    if local_path.is_file():
        record_files_present.append(LOCAL_RECORD_REL.as_posix())
    if work_mode_path.is_file():
        record_files_present.append(WORK_MODE_REL.as_posix())

    guideline_files_present: list[str] = []
    if guideline_path.is_file():
        guideline_files_present.append(GUIDELINE_DEST_REL.as_posix())
    if guideline_dir.is_dir():
        for detail in sorted(guideline_dir.glob(GUIDELINE_DETAIL_GLOB)):
            if detail.is_file():
                guideline_files_present.append((GUIDELINE_DIR_REL / detail.name).as_posix())

    recorded_ui_styles: list[str] = []
    if isinstance(record.get("ui_styles_files"), dict):
        recorded_ui_styles = sorted(k for k in record["ui_styles_files"].keys() if isinstance(k, str))
    ui_styles_files_present: list[str] = []
    for rel in recorded_ui_styles:
        dst = safe_ui_styles_dest(project_dir, rel)
        if dst is not None and dst.is_file():
            ui_styles_files_present.append((UI_STYLES_DEST_REL / rel).as_posix())

    kit_files_present = [rel for rel in recorded_files if rel not in original_files and (project_dir / rel).is_file()]
    sections_present = [rel for rel in recorded_sections if (project_dir / rel).is_file()]
    board_for_unwritable = [BOARD_REL.as_posix()] if board_has_wm and BOARD_REL.as_posix() not in removals else []
    settings_rem_action, settings_rem_bytes, settings_rem_err = plan_settings_remove(
        project_dir,
        record.get("settings"),
    )
    if settings_rem_err:
        print(f"Refused: {settings_rem_err}, so nothing was changed.")
        return 1
    settings_for_remove = (
        [SETTINGS_REL.as_posix()]
        if settings_rem_action in ("delete", "restore", "update") and (project_dir / SETTINGS_REL).is_file()
        else []
    )
    editor_remove = plan_editor_settings(project_dir, record.get("editor_settings"), remove=True)
    if editor_remove.get("warning"):
        print(editor_remove["warning"])
    editor_for_remove = [EDITOR_SETTINGS_REL.as_posix()] if editor_remove["action"] != "unchanged" else []

    unwritable = [
        rel
        for rel in sorted(
            set(
                kit_files_present
                + list(original_files)
                + removals
                + sections_present
                + record_files_present
                + guideline_files_present
                + ui_styles_files_present
                + board_for_unwritable
                + settings_for_remove
                + editor_for_remove
            )
        )
        if (project_dir / rel).is_file() and not is_file_writable(project_dir / rel)
    ]

    if dry_run:
        print_group("Will remove kit files:", kit_files_present)
        print_group("Will restore original files from the safety copy:", list(original_files))
        print_group("Will remove unchanged kit-created starters:", removals)
        print_group("Will keep edited starters:", kept_starters)
        print_group("Will remove marked sections from:", sections_present + board_for_unwritable)
        if settings_for_remove:
            if settings_rem_action == "delete":
                print_group("Will remove kit-created settings file:", settings_for_remove)
            else:
                print_group("Will remove kit keys from:", settings_for_remove)
        if editor_for_remove:
            print_group("Will undo kit browser settings in:", editor_for_remove)
        print_group("Will remove guideline copy:", guideline_files_present)
        if ui_styles_files_present:
            print(
                f"Will remove style database copy: {len(ui_styles_files_present)} file(s) in "
                f"{UI_STYLES_DEST_REL.as_posix()}/"
            )
        print_group("Will remove installation record:", record_files_present)
        if unwritable:
            print_unwritable_files(unwritable)
        print("Preview only: nothing was changed.")
        return 1 if unwritable else 0

    if unwritable:
        print_unwritable_files(unwritable)
        return 1

    backup_dir, existing_to_backup = prepare_backup_dir(
        project_dir,
        kit_files_present
        + list(original_files)
        + removals
        + sections_present
        + board_for_unwritable
        + guideline_files_present
        + ui_styles_files_present
        + settings_for_remove
        + editor_for_remove,
    )
    current_file = ""

    try:
        if backup_dir is not None:
            for rel in existing_to_backup:
                current_file = rel
                src = project_dir / rel
                dst = backup_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)

        # Restore owner files before removing the kit or its installation record.
        for rel, data in original_files.items():
            current_file = rel
            target = recorded_project_path(project_dir, rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            write_bytes_atomically(target, data)

        # Delete recorded kit files (only those exact paths) and remember their paths for empty-dir cleanup.
        deleted_paths: list[Path] = []
        removed_files: list[str] = []
        for rel in kit_files_present:
            current_file = rel
            target = project_dir / rel
            target.unlink()
            deleted_paths.append(target)
            removed_files.append(rel)

        removed_starters: list[str] = []
        for rel in removals:
            current_file = rel
            target = recorded_project_path(project_dir, rel)
            if not target.is_file():
                continue
            changed, without_mode = remove_workmode_block_bytes(target) if target == board_path else (False, None)
            current_bytes = without_mode if changed else target.read_bytes()
            if current_bytes is not None and sha256_bytes(current_bytes) == starter_hashes[rel]:
                target.unlink()
                deleted_paths.append(target)
                removed_starters.append(rel)
            else:
                kept_starters.append(rel)

        # Remove marked sections, deleting kit-created files if only whitespace remains.
        cleaned_sections: list[str] = []
        deleted_created: list[str] = []
        for rel in sections_present:
            current_file = rel
            target = project_dir / rel
            kind = kind_by_rel.get(rel, "hash" if rel in (".gitignore", ".vercelignore") else "md")
            sep = section_separators.get(rel) if isinstance(section_separators.get(rel), str) else None
            changed, remaining_bytes, err = remove_section_bytes(target, kind, recorded_separator=sep)
            if err:
                print(f"Stopped while cleaning {rel}: {err}")
                return 1
            if not changed or remaining_bytes is None:
                continue
            _, remaining_text = decode_with_bom(remaining_bytes)
            if rel in created_files and remaining_text.strip() == "":
                target.unlink()
                deleted_created.append(rel)
            else:
                target.write_bytes(remaining_bytes)
                cleaned_sections.append(rel)

        # Remove the kit's work-mode block from docs/milestones/README.md if present.
        if board_has_wm:
            current_file = BOARD_REL.as_posix()
            wm_changed, wm_remaining = remove_workmode_block_bytes(board_path)
            if wm_changed and wm_remaining is not None:
                eol = b"\r\n" if wm_remaining.endswith(b"\r\n") else b"\n"
                if wm_remaining.endswith(eol):
                    without_added_eol = wm_remaining[:-len(eol)]
                    if sha256_bytes(without_added_eol) == record.get("board_original_hash"):
                        wm_remaining = without_added_eol
                board_path.write_bytes(wm_remaining)
                cleaned_sections.append(BOARD_REL.as_posix())

        # Remove kit-added keys from .claude/settings.json (or delete it if kit-created and empty).
        if settings_for_remove:
            current_file = SETTINGS_REL.as_posix()
            s_target = project_dir / SETTINGS_REL
            if settings_rem_action == "delete":
                s_target.unlink()
                deleted_paths.append(s_target)
                deleted_created.append(SETTINGS_REL.as_posix())
            elif settings_rem_action in ("restore", "update") and settings_rem_bytes is not None:
                s_target.write_bytes(settings_rem_bytes)
                cleaned_sections.append(SETTINGS_REL.as_posix())

        if editor_for_remove:
            current_file = EDITOR_SETTINGS_REL.as_posix()
            target = project_dir / EDITOR_SETTINGS_REL
            if editor_remove["action"] == "delete":
                target.unlink()
                deleted_paths.append(target)
                deleted_created.append(current_file)
            else:
                write_bytes_atomically(target, editor_remove["bytes"])
                cleaned_sections.append(current_file)

        # Remove the guideline copy (and CLAUDE-Ansell-*.md detail copies), recorded style database files, and empty folders.
        removed_guideline: list[str] = []
        for rel in guideline_files_present:
            current_file = rel
            target = project_dir / rel
            if target.is_file():
                target.unlink()
                deleted_paths.append(target)
                removed_guideline.append(rel)

        removed_ui_styles: list[str] = []
        for rel in ui_styles_files_present:
            current_file = rel
            target = project_dir / rel
            target.unlink()
            deleted_paths.append(target)
            removed_ui_styles.append(rel)

        # Remove folders left empty that held kit/guideline/ui-styles files (deepest first).
        current_file = "empty kit folder"
        remove_empty_kit_dirs(project_dir, deleted_paths)
        if guideline_dir.is_dir() and not any(guideline_dir.iterdir()):
            current_file = GUIDELINE_DIR_REL.as_posix()
            guideline_dir.rmdir()

        # Delete the installation record, local kit-path file, and work-mode file if present.
        current_file = RECORD_REL.as_posix()
        record_path.unlink()
        if local_path.is_file():
            current_file = LOCAL_RECORD_REL.as_posix()
            local_path.unlink()
        if work_mode_path.is_file():
            current_file = WORK_MODE_REL.as_posix()
            work_mode_path.unlink()
    except (ValueError, RuntimeError) as exc:
        print(f"Stopped while removing {current_file}: {exc}. The installation record was kept.")
        return 1
    except OSError as exc:
        print_apply_error(current_file or str(project_dir), exc, backup_dir)
        return 1

    print_group("Removed kit files:", removed_files)
    print_group("Restored original files from the safety copy:", list(original_files))
    print_group("Removed unchanged kit-created starters:", removed_starters)
    print_group("Kept edited starters:", sorted(kept_starters))
    print_group("Removed empty kit-created files:", deleted_created)
    print_group("Removed kit sections from:", cleaned_sections)
    print_group("Removed guideline copy:", removed_guideline)
    if removed_ui_styles:
        print(
            f"Removed style database copy: {len(removed_ui_styles)} file(s) from "
            f"{UI_STYLES_DEST_REL.as_posix()}/"
        )
    print_group("Removed installation record:", record_files_present)
    if backup_dir is not None:
        print(f"Safety copy saved at: {backup_dir}")
    return 0


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="install.py",
        description="Install, preview, upgrade, or remove the Claude Code + Antigravity kit.",
    )
    parser.add_argument("project_folder", help="Path to the project folder")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without modifying anything")
    parser.add_argument("--remove", action="store_true", help="Undo installation and remove kit files")
    parser.add_argument("--skip-venv", action="store_true", help="Do not create or check .venv")
    parser.add_argument(
        "--replace-conflicts",
        action="store_true",
        help="Back up and replace conflicting owner files instead of refusing",
    )
    parser.add_argument(
        "--handoff",
        choices=("private", "public"),
        default=None,
        help="Whether .handoff/ job reports are pushed (private) or kept on this PC only (public)",
    )
    parser.add_argument(
        "--web",
        action="store_true",
        help="Install the Playwright web check (scripts/webcheck.py and Playwright in .venv)",
    )
    parser.add_argument(
        "--mode",
        default=None,
        help="Initial work mode: 1|2|3|4 or both|claude|antigravity|codex (default: 1)",
    )
    parser.add_argument(
        "--guideline",
        default=None,
        help="Override the master guideline file path (mainly for automated scenarios)",
    )
    parser.add_argument(
        "--ui-styles",
        default=None,
        help="Override the master style database folder path (mainly for automated scenarios)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    project_dir = Path(args.project_folder)

    requested_mode: int | None = None
    if args.mode is not None:
        wm = load_workmode_module()
        requested_mode = wm.parse_mode(args.mode)
        if requested_mode is None:
            print(f"Wrong usage: --mode must be {wm.MODE_OPTIONS}.")
            return 2

    err = validate_project_dir(project_dir)
    if err:
        print(err)
        return 1

    if args.remove:
        return run_remove(project_dir, dry_run=args.dry_run)

    try:
        non_utf8, section_errors = check_all_existing_sections(project_dir)
    except OSError as exc:
        print(f"Could not read an existing file: {exc.strerror or exc}")
        return 1
    if print_section_validation_errors(non_utf8, section_errors):
        return 1

    try:
        kit_meta = load_kit_meta()
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Could not read kit.json: {exc}")
        return 1

    try:
        plan = build_install_plan(
            project_dir,
            kit_meta,
            skip_venv=args.skip_venv,
            replace_conflicts=args.replace_conflicts,
            handoff=args.handoff,
            web=args.web,
            requested_mode=requested_mode,
            guideline_override=args.guideline,
            ui_styles_override=args.ui_styles,
        )
    except OSError as exc:
        print(f"Could not inspect project files: {exc.strerror or exc}")
        return 1

    settings_plan = plan.get("settings_plan") or {}
    if settings_plan.get("action") == "error":
        print(f"Refused: {settings_plan.get('error')}, so nothing was changed.")
        return 1

    has_conflicts = any(info["action"] == "conflict" for info in plan["kit_actions"].values())
    unwritable = find_unwritable_install_files(project_dir, plan)

    if args.dry_run:
        git_tracked, git_warnings = find_tracked_signal_files(project_dir)
        print_install_summary(
            plan,
            applied=False,
            unwritable=unwritable,
            git_untrack_files=git_tracked,
            git_untrack_warnings=git_warnings,
        )
        return 1 if (has_conflicts or unwritable) else 0

    if has_conflicts:
        conflicts = [r for r, info in plan["kit_actions"].items() if info["action"] == "conflict"]
        print_group("Conflicts (your own files that would be overwritten):", conflicts)
        print(
            "Fix: rename or move your file, or run again with --replace-conflicts "
            "to save it in a safety copy and replace it."
        )
        return 1

    if unwritable:
        print_unwritable_files(unwritable)
        return 1

    return apply_install(project_dir, kit_meta, plan, skip_venv=args.skip_venv)


if __name__ == "__main__":
    raise SystemExit(main())
