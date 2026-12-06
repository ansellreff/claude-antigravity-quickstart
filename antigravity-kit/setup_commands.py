"""Install or check personal Claude Code commands from the kit's master copies.

Usage:
    python setup_commands.py [--dry-run | --check] [--home <path>]

Reads every command folder under <kit>/personal-commands/<command>/, replaces
{{GUIDELINE_DIR}} with this guideline folder's Windows path, and writes files as
UTF-8 without BOM into <home>/.claude/skills/<command>/.

Exit codes:
    0 = done / up to date / preview shown
    1 = failed, unwritable target, or (--check) commands missing or out of date
    2 = wrong usage
"""

from __future__ import annotations

import argparse
from datetime import datetime
import os
from pathlib import Path
import shutil
import stat
import sys

KIT_DIR = Path(__file__).resolve().parent
GUIDELINE_DIR = KIT_DIR.parent.resolve()
PERSONAL_COMMANDS_DIR = KIT_DIR / "personal-commands"
GUIDELINE_FILENAME = "CLAUDE-Ansell.md"
PLACEHOLDER = "{{GUIDELINE_DIR}}"
UTF8_BOM = b"\xef\xbb\xbf"


def _configure_utf8_streams() -> None:
    """Ensure stdout and stderr write UTF-8 without crashing on non-English characters."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def to_windows_path(path: Path) -> str:
    """Format an absolute path in Windows form with no trailing backslash."""
    raw = str(path.resolve()).replace("/", "\\")
    if len(raw) > 3:
        return raw.rstrip("\\")
    return raw.rstrip("\\") or raw


def resolve_home_dir(home_override: str | None) -> Path:
    if home_override is not None and home_override.strip():
        return Path(home_override.strip()).resolve()
    userprofile = os.environ.get("USERPROFILE", "").strip()
    if userprofile:
        return Path(userprofile).resolve()
    return Path.home().resolve()


def render_source_bytes(src: Path, guideline_win: str) -> bytes:
    """Read src; if UTF-8 text, strip BOM, replace {{GUIDELINE_DIR}}, and return UTF-8 without BOM."""
    raw = src.read_bytes()
    if b"\x00" in raw[:8192]:
        return raw
    body = raw[len(UTF8_BOM):] if raw.startswith(UTF8_BOM) else raw
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        return raw
    return text.replace(PLACEHOLDER, guideline_win).encode("utf-8")


def collect_masters(
    commands_dir: Path,
    guideline_win: str,
) -> tuple[dict[str, dict[str, bytes]], str | None]:
    """Return ({command_name: {rel_posix: rendered_bytes}}, error_message)."""
    if not commands_dir.is_dir():
        return {}, f"personal-commands folder not found: {to_windows_path(commands_dir)}"

    try:
        entries = sorted(commands_dir.iterdir(), key=lambda p: p.name.lower())
    except OSError as exc:
        return {}, f"could not read personal-commands folder ({exc.strerror or exc})"

    cmd_dirs = [p for p in entries if p.is_dir() and p.name != "__pycache__"]
    if not cmd_dirs:
        return {}, f"personal-commands folder is empty: {to_windows_path(commands_dir)}"

    masters: dict[str, dict[str, bytes]] = {}
    for cmd_dir in cmd_dirs:
        if not (cmd_dir / "SKILL.md").is_file():
            return {}, f"command folder '{cmd_dir.name}' is missing SKILL.md"
        files: dict[str, bytes] = {}
        try:
            for src in sorted(cmd_dir.rglob("*")):
                if src.is_file() and "__pycache__" not in src.parts and src.suffix != ".pyc":
                    rel = src.relative_to(cmd_dir).as_posix()
                    files[rel] = render_source_bytes(src, guideline_win)
        except OSError as exc:
            return {}, f"could not read master files for '{cmd_dir.name}' ({exc.strerror or exc})"
        if not files:
            return {}, f"command folder '{cmd_dir.name}' has no files"
        masters[cmd_dir.name] = dict(sorted(files.items()))

    return dict(sorted(masters.items())), None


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


def check_target_writable(dst: Path, stop_at: Path) -> str | None:
    """Return an error reason if dst cannot be written, or None if it looks writable."""
    if dst.exists():
        if dst.is_dir():
            return "a folder with this name already exists"
        if not is_file_writable(dst):
            return "file cannot be written to (for example, it is read-only)"

    cur = dst.parent
    while True:
        if cur.exists() and not cur.is_dir():
            return f"parent path is a file, not a folder ({to_windows_path(cur)})"
        if cur == stop_at or cur.parent == cur:
            break
        cur = cur.parent
    return None


def make_unique_dir(parent: Path, base_name: str) -> Path:
    candidate = parent / base_name
    counter = 2
    while candidate.exists():
        candidate = parent / f"{base_name}-{counter}"
        counter += 1
    return candidate


def print_group(heading: str, items: list[str]) -> None:
    if not items:
        return
    print(heading)
    for item in items:
        print(f"  - {item}")


def format_run_command() -> str:
    py_str = str(Path(sys.executable))
    py_display = f'"{py_str}"' if " " in py_str else py_str
    script_win = to_windows_path(Path(__file__))
    return f'{py_display} "{script_win}"'


def check_guideline_loading(home_dir: Path, guideline_dir: Path) -> None:
    """Read <home>/.claude/CLAUDE.md (never write it) and warn if it doesn't load CLAUDE-Ansell.md."""
    claude_md = home_dir / ".claude" / "CLAUDE.md"
    expected_file = guideline_dir / GUIDELINE_FILENAME
    expected_win = to_windows_path(expected_file)
    expected_norm = os.path.normcase(os.path.normpath(expected_win))

    loaded = False
    if claude_md.is_file():
        try:
            raw = claude_md.read_bytes()
            if raw.startswith(UTF8_BOM):
                raw = raw[len(UTF8_BOM):]
            text = raw.decode("utf-8", errors="replace")
            for line in text.splitlines():
                stripped = line.strip()
                if not stripped.startswith("@"):
                    continue
                ref = stripped[1:].strip().replace("\\ ", " ")
                if not ref:
                    continue
                ref_norm = os.path.normcase(os.path.normpath(ref.replace("/", "\\")))
                if ref_norm == expected_norm:
                    loaded = True
                    break
        except OSError:
            loaded = False

    if not loaded:
        claude_md_win = to_windows_path(claude_md)
        expected_posix = expected_win.replace("\\", "/")
        at_line = "@" + expected_posix.replace(" ", "\\ ")
        print(
            f"WARN: your personal Claude settings don't load the guideline yet. "
            f"Add this line to {claude_md_win}:"
        )
        print(at_line)


def plan_commands(
    masters: dict[str, dict[str, bytes]],
    skills_dir: Path,
) -> tuple[
    list[tuple[str, Path, bytes]],
    list[tuple[str, Path, bytes]],
    list[str],
    list[str],
    list[str],
    list[str],
    list[tuple[str, str]],
]:
    """Compare masters against skills_dir without touching any other folder in skills/.

    Returns:
        to_create:     [(label, dst, expected_bytes)]
        to_replace:    [(label, dst, expected_bytes)]
        unchanged:     [label]
        extra_notes:   [label]
        missing_cmds:  [cmd_name]
        outdated_cmds: [cmd_name]
        unwritable:    [(label, reason)]
    """
    to_create: list[tuple[str, Path, bytes]] = []
    to_replace: list[tuple[str, Path, bytes]] = []
    unchanged: list[str] = []
    extra_notes: list[str] = []
    missing_cmds: list[str] = []
    outdated_cmds: list[str] = []
    unwritable: list[tuple[str, str]] = []

    home_claude_dir = skills_dir.parent

    for cmd_name, files in masters.items():
        cmd_target_dir = skills_dir / cmd_name
        existing_count = 0
        diff_count = 0
        missing_count = 0

        for rel, expected_bytes in files.items():
            label = f"{cmd_name}/{rel}"
            dst = cmd_target_dir / rel
            if not dst.exists():
                missing_count += 1
                to_create.append((label, dst, expected_bytes))
                err = check_target_writable(dst, home_claude_dir)
                if err is not None:
                    unwritable.append((label, err))
            elif dst.is_dir():
                diff_count += 1
                to_replace.append((label, dst, expected_bytes))
                unwritable.append((label, "a folder with this name already exists"))
            else:
                existing_count += 1
                try:
                    current_bytes = dst.read_bytes()
                except OSError as exc:
                    diff_count += 1
                    to_replace.append((label, dst, expected_bytes))
                    unwritable.append((label, f"cannot be read ({exc.strerror or exc})"))
                    continue
                if current_bytes == expected_bytes:
                    unchanged.append(label)
                else:
                    diff_count += 1
                    to_replace.append((label, dst, expected_bytes))
                    err = check_target_writable(dst, home_claude_dir)
                    if err is not None:
                        unwritable.append((label, err))

        if existing_count == 0 and missing_count > 0:
            missing_cmds.append(cmd_name)
        elif diff_count > 0 or missing_count > 0:
            outdated_cmds.append(cmd_name)

        # Look ONLY inside this command's folder for extra files left alone.
        if cmd_target_dir.is_dir():
            try:
                for p in sorted(cmd_target_dir.rglob("*")):
                    if p.is_file():
                        rel_posix = p.relative_to(cmd_target_dir).as_posix()
                        if rel_posix not in files:
                            extra_notes.append(f"{cmd_name}/{rel_posix}")
            except OSError:
                pass

    return to_create, to_replace, unchanged, extra_notes, missing_cmds, outdated_cmds, unwritable


def check_status(home_dir: Path | None = None) -> tuple[list[str], list[str]]:
    """Return (missing_cmds, outdated_cmds) without printing anything.

    Uses %USERPROFILE% (or Path.home()) when home_dir is None.
    Raises RuntimeError if personal-commands/ is missing, empty, or invalid.
    """
    target_home = home_dir.resolve() if home_dir is not None else resolve_home_dir(None)
    guideline_win = to_windows_path(GUIDELINE_DIR)
    masters, err = collect_masters(PERSONAL_COMMANDS_DIR, guideline_win)
    if err is not None:
        raise RuntimeError(err)
    skills_dir = target_home / ".claude" / "skills"
    _, _, _, _, missing_cmds, outdated_cmds, _ = plan_commands(masters, skills_dir)
    return missing_cmds, outdated_cmds


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="setup_commands.py",
        description="Install or check personal Claude Code commands from the kit's master copies.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be created, replaced, or left unchanged without changing anything.",
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="Check whether installed personal commands match the master copies without changing anything.",
    )
    parser.add_argument(
        "--home",
        default=None,
        help="Personal home folder to use instead of %%USERPROFILE%% (for tests).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_streams()
    args = parse_args(argv)

    guideline_win = to_windows_path(GUIDELINE_DIR)
    home_dir = resolve_home_dir(args.home)
    skills_dir = home_dir / ".claude" / "skills"

    if args.check:
        try:
            missing_cmds, outdated_cmds = check_status(home_dir)
        except RuntimeError as exc:
            print(f"FAIL: {exc}")
            return 1
        if not missing_cmds and not outdated_cmds:
            print("COMMANDS: up to date")
            check_guideline_loading(home_dir, GUIDELINE_DIR)
            return 0
        if outdated_cmds:
            print(f"COMMANDS: out of date: {', '.join(outdated_cmds)}")
        if missing_cmds:
            print(f"COMMANDS: missing: {', '.join(missing_cmds)}")
        print(f"Run: {format_run_command()}")
        check_guideline_loading(home_dir, GUIDELINE_DIR)
        return 1

    masters, err = collect_masters(PERSONAL_COMMANDS_DIR, guideline_win)
    if err is not None:
        print(f"FAIL: {err}")
        return 1

    (
        to_create,
        to_replace,
        unchanged,
        extra_notes,
        _missing_cmds,
        _outdated_cmds,
        unwritable,
    ) = plan_commands(masters, skills_dir)

    if unwritable:
        for label, reason in unwritable:
            print(f"FAIL: cannot write {label}: {reason}")
        print("Nothing was changed. Fix the problem above and run again.")
        return 1

    if args.dry_run:
        if not to_create and not to_replace:
            print("Up to date. Nothing changed.")
        else:
            print_group("Will create:", [label for label, _, _ in to_create])
            print_group(
                "Will replace (saving a safety copy first):",
                [label for label, _, _ in to_replace],
            )
            print_group("Already up to date:", unchanged)
        for extra in extra_notes:
            print(f"NOTE: left untouched (not in the master copy): {extra}")
        check_guideline_loading(home_dir, GUIDELINE_DIR)
        print("Preview only: nothing was changed.")
        return 0

    # Real run
    if not to_create and not to_replace:
        for extra in extra_notes:
            print(f"NOTE: left untouched (not in the master copy): {extra}")
        check_guideline_loading(home_dir, GUIDELINE_DIR)
        print("Up to date. Nothing changed.")
        print("RESULT: PASS")
        return 0

    backup_dir: Path | None = None
    current_label = ""
    try:
        if to_replace:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            backup_dir = make_unique_dir(GUIDELINE_DIR / ".backups", f"commands-{stamp}")
            for label, dst, _ in to_replace:
                current_label = label
                backup_dst = backup_dir / label
                backup_dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dst, backup_dst)

        for label, dst, data in to_create:
            current_label = label
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)

        for label, dst, data in to_replace:
            current_label = label
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
    except OSError as exc:
        print(f"FAIL: could not write {current_label}: {exc.strerror or exc}")
        if backup_dir is not None and backup_dir.is_dir():
            print(f"Safety copy saved at: {to_windows_path(backup_dir)}")
        return 1

    print_group("Created:", [label for label, _, _ in to_create])
    print_group(
        "Replaced (safety copy saved first):",
        [label for label, _, _ in to_replace],
    )
    print_group("Left unchanged:", unchanged)
    if backup_dir is not None:
        print(f"Safety copy: {to_windows_path(backup_dir)}")
    for extra in extra_notes:
        print(f"NOTE: left untouched (not in the master copy): {extra}")
    check_guideline_loading(home_dir, GUIDELINE_DIR)
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
