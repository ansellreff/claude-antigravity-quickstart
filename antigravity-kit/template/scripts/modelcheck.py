"""Compare a chat's recorded model and effort with the model assigned to its work."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time

# Import the shared routing code without creating __pycache__ in the project.
previous_bytecode_setting = sys.dont_write_bytecode
try:
    sys.dont_write_bytecode = True
    from limits import _find_real_userprofile, _safe_print, choose_role
    from watch import READY, ROOT, TOOL_LABELS, parse_baton_file, read_work_mode
finally:
    sys.dont_write_bytecode = previous_bytecode_setting


EFFORTS = {"low": "Low", "medium": "Medium", "high": "High", "xhigh": "XHigh"}
PANEL_LABELS = {**TOOL_LABELS, "claude": "Claude Code"}
JOB_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


def model_label(value: object) -> tuple[str, str] | None:
    """Accept model identifiers only, so arbitrary record contents can't appear in output."""
    if not isinstance(value, str):
        return None
    model = "-".join(value.lower().split())
    if match := re.fullmatch(r"gpt-(\d{1,2}(?:\.\d{1,2}){0,2})(?:-(sol|astra|codex))?", model):
        version, family = match.groups()
        return "codex", f"GPT-{version}" + (f" {family.title()}" if family else "")
    if match := re.fullmatch(r"gemini-(\d{1,2}(?:\.\d{1,2})?)-(neon|hydrogen|carbon|pro|flash)", model):
        version, family = match.groups()
        return "antigravity", f"Gemini {version} {family.title()}"
    if match := re.fullmatch(r"(opus|sonnet|haiku)-(\d{1,2}(?:\.\d{1,2})?)", model):
        family, version = match.groups()
        return "claude", f"{family.title()} {version}"
    return None


def choice_label(choice: str) -> tuple[str, str] | None:
    # The role table appends the tool or a role note after the model and effort.
    match = re.match(r"^(.+?)\s*(?:\((low|medium|high|xhigh)\)|·\s*(low|medium|high|xhigh)\b)", choice, re.I)
    if match is None or (model := model_label(match[1])) is None:
        return None
    effort = (match[2] or match[3]).lower()
    return model[0], f"{model[1]} · {EFFORTS[effort]}"


def recorded_label(model: object, effort: object, tool: str) -> str | None:
    identified = model_label(model)
    if identified is None or identified[0] != tool or not isinstance(effort, str):
        return None
    level = EFFORTS.get(effort.strip().lower())
    return f"{identified[1]} · {level}" if level else None


def json_lines(path: Path):
    with path.open(encoding="utf-8-sig", errors="replace") as stream:
        for line in stream:
            try:
                record = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(record, dict):
                yield line, record


def codex_record(path: Path) -> tuple[bool, str | None]:
    project = os.path.normpath(ROOT).casefold()
    matches_project = False
    last_context = {}
    for _, record in json_lines(path):
        if record.get("type") != "turn_context":
            continue
        payload = record.get("payload")
        last_context = payload if isinstance(payload, dict) else {}
        cwd = last_context.get("cwd")
        if isinstance(cwd, str) and "\0" not in cwd and os.path.isabs(cwd):
            matches_project |= os.path.normpath(cwd).casefold() == project
    return matches_project, recorded_label(last_context.get("model"), last_context.get("effort"), "codex")


def models_in(record):
    """Yield structured 'model' values in record order, skipping quoted chat text."""
    if isinstance(record, dict):
        for key, value in record.items():
            if key == "model":
                yield value
            yield from models_in(value)
    elif isinstance(record, list):
        for value in record:
            yield from models_in(value)


def antigravity_record(path: Path) -> tuple[bool, str | None]:
    project = ROOT.as_posix().casefold()
    project_pattern = re.compile(rf"""(?<![\w./-]){re.escape(project)}(?=$|[/"'])""")
    matches_project = False
    last_model = None
    for line, record in json_lines(path):
        normalized = line.replace("\\\\", "\\").replace("\\/", "/").replace("\\", "/").casefold()
        matches_project |= project_pattern.search(normalized) is not None
        for model in models_in(record):
            last_model = model
    if isinstance(last_model, str):
        model, _, effort = last_model.strip().rpartition("-")
        return matches_project, recorded_label(model, effort, "antigravity")
    return matches_project, None


def record_folder(tool: str) -> Path:
    if tool == "codex":
        codex_home = os.environ.get("CODEX_HOME")
        base = Path(codex_home) if codex_home else _find_real_userprofile() / ".codex"
        return base / "sessions"
    return _find_real_userprofile() / ".gemini" / "antigravity" / "brain"


def antigravity_transcript(record_id: str) -> Path:
    return record_folder("antigravity") / record_id / ".system_generated" / "logs" / "transcript.jsonl"


def find_matching_record(tool: str) -> tuple[Path | None, str | None]:
    """Find a project record from within its own tool. Callers that watch other tools use file times."""
    folder = record_folder(tool)
    folder.stat()
    if tool == "codex":
        candidates, read_record = folder.rglob("*.jsonl"), codex_record
    else:
        candidates = (antigravity_transcript(path.name) for path in folder.iterdir() if path.is_dir())
        candidates = (path for path in candidates if path.is_file())
        read_record = antigravity_record
    for path in sorted(candidates, key=lambda item: item.stat().st_mtime_ns, reverse=True):
        matched, model = read_record(path)
        if matched:
            return path, model
    return None, None


def current_model(tool: str) -> tuple[str | None, str]:
    try:
        path, model = find_matching_record(tool)
        if path is not None:
            return model, "the latest chat record has no recognized model and effort"
    except FileNotFoundError:
        return None, "the chat records could not be found"
    except (OSError, ValueError, RuntimeError):
        return None, "the chat records could not be read"
    return None, "no chat record matches this project"


def check_model(args: argparse.Namespace) -> tuple[int, str]:
    target = args.job or args.role
    if not JOB_RE.fullmatch(target):
        return 2, "MODEL UNKNOWN: the job or role name is invalid"

    role = args.role
    expected_choice = None
    routed_tool = None
    only_plan = None
    if args.job:
        baton = parse_baton_file(READY / f"{args.job}.taken")
        if not baton["readable"]:
            baton = parse_baton_file(READY / f"{args.job}.ready")
        if not baton["readable"]:
            return 2, "MODEL UNKNOWN: the job baton could not be read"
        role = baton["role"]
        expected_choice = baton["model"]
        routed_tool = baton["tool"]
    else:
        only_plan = {3: "google", 4: "codex"}.get(read_work_mode())

    if expected_choice is None:
        try:
            _, expected_choice, _ = choose_role(
                "builder-core" if role == "builder" else role,
                args.built_by,
                time.time(),
                datetime.now(timezone.utc).date(),
                read_only=True,
                only_plan=only_plan,
            )
        except (OSError, ValueError):
            return 2, "MODEL UNKNOWN: the project's role table could not be read"

    panel = PANEL_LABELS[args.tool]
    expected = choice_label(expected_choice) if expected_choice else None
    if routed_tool and routed_tool != args.tool and (expected is None or expected[0] != routed_tool):
        return 1, f"MODEL WRONG TOOL: {target} is routed to {PANEL_LABELS[routed_tool]}, not {panel}"
    if expected is None:
        return 2, "MODEL UNKNOWN: the job or role has no recognized model and effort"

    tool, wanted_model = expected
    if tool != args.tool:
        return 1, f"MODEL WRONG TOOL: {target} runs on {wanted_model} in {PANEL_LABELS[tool]}, not in {panel}"

    actual_model, reason = current_model(args.tool)
    if actual_model is None:
        return 2, f"MODEL UNKNOWN: {reason}; {target} needs {wanted_model}"
    if actual_model != wanted_model:
        return 1, f"MODEL WRONG: this chat runs {actual_model}; {target} needs {wanted_model}"
    return 0, f"MODEL OK: this chat runs {actual_model}, as {target} needs"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tool", required=True, choices=TOOL_LABELS)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--job")
    target.add_argument("--role")
    parser.add_argument("--built-by")
    status, line = check_model(parser.parse_args())
    _safe_print(line)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
