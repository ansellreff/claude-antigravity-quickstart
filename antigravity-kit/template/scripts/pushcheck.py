"""Check outgoing git commits for private words, secrets, and forbidden files.

Usage:
    .venv\\Scripts\\python.exe scripts\\pushcheck.py
    .venv\\Scripts\\python.exe scripts\\pushcheck.py --all
    .venv\\Scripts\\python.exe scripts\\pushcheck.py --repo <folder> --words <file>

By default, checks the commits that the next `git push` would upload:
- if the current branch has an upstream: `git rev-list @{upstream}..HEAD`;
- if it has no upstream yet (new branch): `git rev-list HEAD --not --remotes`
  (or every commit on the branch when there is no remote yet).
With `--all`, checks every commit in the repository.

Exit codes:
    0 = PASS (nothing private or forbidden found)
    1 = FAIL (one or more problems found)
    2 = wrong usage, git not found, or not a git repository
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
PRIVATE_WORDS_REL = Path(".antigravity-kit") / "private-words.txt"
UTF8_BOM = b"\xef\xbb\xbf"

MAX_SCAN_BYTES = 5 * 1024 * 1024  # 5 MB
BINARY_CHECK_BYTES = 8 * 1024     # 8 KB

GITHUB_REMOTE_RE = re.compile(
    r"^(?:(?:https?|ssh)://(?:[^/@\s]+@)?github\.com(?::\d+)?/|git@github\.com:)([^/\s:]+)/",
    re.IGNORECASE,
)

SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("GitHub token", re.compile(r"\b(?:github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,})\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private key block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("API key (sk-)", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    ("password in web address", re.compile(r"\bhttps?://[^\s/:@]+:[^\s/@]+@[^\s/@]+")),
)


def _configure_utf8_streams() -> None:
    """Ensure stdout and stderr write UTF-8 without crashing on non-English characters."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def _git_env(root: Path) -> dict[str, str]:
    env = os.environ.copy()
    parent = root.resolve().parent
    if parent != root.resolve():
        existing = env.get("GIT_CEILING_DIRECTORIES", "")
        env["GIT_CEILING_DIRECTORIES"] = f"{parent}{os.pathsep}{existing}" if existing else str(parent)
    return env


def run_git(
    git_exe: str,
    root: Path,
    args: list[str],
    *,
    input_bytes: bytes | None = None,
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [git_exe, *args],
        cwd=str(root),
        env=_git_env(root),
        input=input_bytes,
        capture_output=True,
        check=False,
    )


def load_private_words(
    root: Path,
    words_path: Path | None = None,
) -> tuple[list[tuple[int, str]], str | None]:
    """Load private words as 1-based (index, lowercased_word) pairs, plus an optional WARN message."""
    if words_path is None:
        target = root / PRIVATE_WORDS_REL
        label = ".antigravity-kit/private-words.txt"
    else:
        target = words_path
        label = str(words_path)
    if not target.is_file():
        return (
            [],
            f"WARN: no private-words list ({label}); only secrets were checked",
        )
    try:
        raw = target.read_bytes()
    except OSError:
        return (
            [],
            f"WARN: could not read private-words list ({label}); only secrets were checked",
        )
    if raw.startswith(UTF8_BOM):
        raw = raw[len(UTF8_BOM):]
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return (
            [],
            f"WARN: private-words list ({label}) is not UTF-8; only secrets were checked",
        )

    words: list[tuple[int, str]] = []
    idx = 0
    for line in text.splitlines():
        cleaned = line.strip()
        if not cleaned or cleaned.startswith("#"):
            continue
        idx += 1
        words.append((idx, cleaned.lower()))
    return words, None


def extract_github_account(remote_url: str) -> str | None:
    """Return the GitHub account name from an origin remote URL, or None if not a GitHub address."""
    match = GITHUB_REMOTE_RE.match(remote_url.strip())
    if not match:
        return None
    account = match.group(1).strip()
    return account or None


def get_github_identity_values(git_exe: str, root: Path) -> list[str]:
    """Return non-empty git user.name, user.email, and GitHub origin account name in one git call."""
    try:
        res = run_git(
            git_exe,
            root,
            ["config", "-z", "--get-regexp", r"^(user\.(name|email)|remote\.origin\.url)$"],
        )
    except OSError:
        return []
    if res.returncode != 0 or not res.stdout:
        return []

    effective: dict[str, str] = {}
    for raw_entry in res.stdout.split(b"\x00"):
        if not raw_entry:
            continue
        decoded = raw_entry.decode("utf-8", errors="replace")
        if "\n" not in decoded:
            continue
        key, value = decoded.split("\n", 1)
        effective[key.strip().lower()] = value.strip()

    values: list[str] = []
    for key in ("user.name", "user.email"):
        val = effective.get(key, "")
        if val:
            values.append(val)
    remote_url = effective.get("remote.origin.url", "")
    if remote_url:
        account = extract_github_account(remote_url)
        if account:
            values.append(account)
    return values


def find_identity_private_word_warnings(
    private_words: list[tuple[int, str]],
    identity_values: list[str],
) -> list[str]:
    """Return one WARN line per private word that appears in the repository's GitHub identity."""
    if not private_words or not identity_values:
        return []
    lowered_values = [val.lower() for val in identity_values if val]
    warnings: list[str] = []
    for word_num, word_lower in private_words:
        if word_lower and any(word_lower in val for val in lowered_values):
            warnings.append(
                f"WARN: private word {word_num} is part of your GitHub user name (public anyway). "
                "Remove it from the list, or every push will fail."
            )
    return warnings


def mask_private_words(text: str, private_words: list[tuple[int, str]]) -> str:
    """Replace any private word in text (case-insensitive) with '***' so output never leaks it."""
    if not private_words:
        return text
    masked = text
    for _, word_lower in sorted(private_words, key=lambda item: len(item[1]), reverse=True):
        if word_lower:
            masked = re.sub(re.escape(word_lower), "***", masked, flags=re.IGNORECASE)
    return masked


def forbidden_file_reason(rel_posix: str) -> str | None:
    """Return a plain reason if rel_posix must never be pushed, or None if allowed."""
    norm = rel_posix.replace("\\", "/").lstrip("/")
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return None

    if norm.lower() == ".antigravity-kit/private-words.txt":
        return "private-words list must never be pushed"

    if any(p.lower() == ".tools" for p in parts[:-1]) or parts[0].lower() == ".tools":
        return "file under .tools/ must never be pushed"

    basename = parts[-1].lower()
    if basename == ".env" or (basename.startswith(".env.") and basename != ".env.example"):
        return ".env file must never be pushed"

    return None


def scan_text(
    text: str,
    private_words: list[tuple[int, str]],
) -> list[str]:
    """Return finding labels (never the matched values) found in a single text string."""
    findings: list[str] = []
    lowered = text.lower()
    for word_num, word_lower in private_words:
        if word_lower in lowered:
            findings.append(f"private word {word_num}")
    for label, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            findings.append(label)
    return findings


def get_commits_to_check(git_exe: str, root: Path, check_all: bool) -> tuple[list[str], str]:
    """Return (commit_shas, plain_scope_label)."""
    if check_all:
        res = run_git(git_exe, root, ["rev-list", "--all"])
        commits = (
            [ln for ln in res.stdout.decode("utf-8", errors="replace").splitlines() if ln.strip()]
            if res.returncode == 0
            else []
        )
        return commits, f"Checked {len(commits)} commit(s) (all commits)."

    upstream = run_git(git_exe, root, ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"])
    if upstream.returncode == 0:
        res = run_git(git_exe, root, ["rev-list", "@{upstream}..HEAD"])
        commits = (
            [ln for ln in res.stdout.decode("utf-8", errors="replace").splitlines() if ln.strip()]
            if res.returncode == 0
            else []
        )
        return commits, f"Checked {len(commits)} commit(s) not yet pushed to upstream."

    head = run_git(git_exe, root, ["rev-parse", "--verify", "HEAD"])
    if head.returncode != 0:
        return [], "Checked 0 commit(s) (no commits yet)."

    remotes_res = run_git(git_exe, root, ["for-each-ref", "--format=%(refname)", "refs/remotes"])
    has_remotes = bool(
        remotes_res.returncode == 0
        and any(ln.strip() for ln in remotes_res.stdout.decode("utf-8", errors="replace").splitlines())
    )
    if has_remotes:
        res = run_git(git_exe, root, ["rev-list", "HEAD", "--not", "--remotes"])
        commits = (
            [ln for ln in res.stdout.decode("utf-8", errors="replace").splitlines() if ln.strip()]
            if res.returncode == 0
            else []
        )
        return commits, f"Checked {len(commits)} commit(s) not yet on GitHub (new branch)."

    res = run_git(git_exe, root, ["rev-list", "HEAD"])
    commits = (
        [ln for ln in res.stdout.decode("utf-8", errors="replace").splitlines() if ln.strip()]
        if res.returncode == 0
        else []
    )
    return commits, f"Checked {len(commits)} commit(s) on this branch (no remote yet)."


def check_all_commit_metadata(
    git_exe: str,
    root: Path,
    commits: list[str],
    private_words: list[tuple[int, str]],
    fails: list[str],
) -> None:
    """Fetch and scan author/committer names, emails, and commit messages in one git call."""
    if not commits:
        return
    stdin_bytes = ("\n".join(commits) + "\n").encode("ascii")
    res = run_git(
        git_exe,
        root,
        ["log", "-z", "--no-walk=unsorted", "--stdin", "--format=%H%x01%an%x01%ae%x01%cn%x01%ce%x01%B"],
        input_bytes=stdin_bytes,
    )
    if res.returncode != 0 or not res.stdout:
        return

    for raw_record in res.stdout.split(b"\x00"):
        if not raw_record:
            continue
        parts = raw_record.decode("utf-8", errors="replace").split("\x01", 5)
        if len(parts) < 6:
            continue
        sha, author_name, author_email, committer_name, committer_email, message = parts
        short = sha.strip()[:7]

        for field_label, value in (
            ("author name", author_name),
            ("author email", author_email),
            ("committer name", committer_name),
            ("committer email", committer_email),
        ):
            for kind in scan_text(value, private_words):
                fails.append(f"FAIL: commit {short}, {field_label}: {kind}")

        for lineno, line in enumerate(message.splitlines(), start=1):
            for kind in scan_text(line, private_words):
                fails.append(f"FAIL: commit {short}, commit message line {lineno}: {kind}")


def collect_commit_files_batch(
    git_exe: str,
    root: Path,
    commits: list[str],
) -> dict[str, list[tuple[str, str, str]]]:
    """Fetch added/changed (path, mode, blob_sha) for all commits in one git call."""
    commit_files: dict[str, list[tuple[str, str, str]]] = {sha: [] for sha in commits}
    if not commits:
        return commit_files

    stdin_bytes = ("\n".join(commits) + "\n").encode("ascii")
    res = run_git(
        git_exe,
        root,
        [
            "-c",
            "core.quotepath=false",
            "log",
            "--no-walk=unsorted",
            "--stdin",
            "--raw",
            "--no-abbrev",
            "-m",
            "--first-parent",
            "--no-renames",
            "--diff-filter=AMCT",
            "-z",
            "--format=%x00COMMIT%x00%H%x00",
        ],
        input_bytes=stdin_bytes,
    )
    if res.returncode != 0:
        err = res.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git log --raw failed (exit {res.returncode}): {err}")
    if not res.stdout:
        return commit_files

    seen_per_commit: dict[str, set[str]] = {sha: set() for sha in commits}
    tokens = res.stdout.split(b"\x00")
    current_sha: str | None = None
    i = 0
    total = len(tokens)
    while i < total:
        stripped = tokens[i].lstrip(b"\r\n")
        if stripped == b"COMMIT" and i + 1 < total:
            current_sha = tokens[i + 1].strip().decode("ascii", errors="replace")
            i += 2
            continue
        if stripped.startswith(b":") and i + 1 < total and current_sha in commit_files:
            meta_parts = stripped[1:].decode("ascii", errors="replace").split()
            raw_path = tokens[i + 1]
            i += 2
            if len(meta_parts) >= 5:
                new_mode = meta_parts[1]
                new_sha = meta_parts[3]
                rel_path = raw_path.decode("utf-8", errors="replace")
                if rel_path not in seen_per_commit[current_sha]:
                    seen_per_commit[current_sha].add(rel_path)
                    commit_files[current_sha].append((rel_path, new_mode, new_sha))
            continue
        i += 1
    return commit_files


def fetch_blob_info_batch(
    git_exe: str,
    root: Path,
    oids: list[str],
) -> dict[str, tuple[str, int]]:
    """Return {oid: (obj_type, size)} for all oids in one git cat-file --batch-check call."""
    info: dict[str, tuple[str, int]] = {}
    if not oids:
        return info
    stdin_bytes = ("\n".join(oids) + "\n").encode("ascii")
    res = run_git(
        git_exe,
        root,
        ["cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)"],
        input_bytes=stdin_bytes,
    )
    if res.returncode != 0 or not res.stdout:
        return info
    for raw_line in res.stdout.splitlines():
        parts = raw_line.decode("ascii", errors="replace").split()
        if len(parts) == 3:
            try:
                info[parts[0]] = (parts[1], int(parts[2]))
            except ValueError:
                continue
    return info


def fetch_blobs_batch(
    git_exe: str,
    root: Path,
    oids: list[str],
) -> dict[str, bytes]:
    """Return {oid: raw_bytes} for all requested oids in one git cat-file --batch call."""
    blobs: dict[str, bytes] = {}
    if not oids:
        return blobs
    stdin_bytes = ("\n".join(oids) + "\n").encode("ascii")
    res = run_git(git_exe, root, ["cat-file", "--batch"], input_bytes=stdin_bytes)
    if res.returncode != 0 or not res.stdout:
        return blobs

    buf = res.stdout
    pos = 0
    total = len(buf)
    while pos < total:
        nl = buf.find(b"\n", pos)
        if nl == -1:
            break
        header = buf[pos:nl].decode("ascii", errors="replace").strip()
        pos = nl + 1
        parts = header.split()
        if len(parts) == 2 and parts[1] == "missing":
            continue
        if len(parts) < 3:
            break
        oid, obj_type, size_str = parts[0], parts[1], parts[2]
        try:
            size = int(size_str)
        except ValueError:
            break
        content = buf[pos : pos + size]
        pos += size
        if pos < total and buf[pos : pos + 1] == b"\n":
            pos += 1
        if obj_type == "blob":
            blobs[oid] = content
    return blobs


def check_all_commit_files(
    git_exe: str,
    root: Path,
    commits: list[str],
    private_words: list[tuple[int, str]],
    fails: list[str],
    warns: list[str],
) -> None:
    """Check file names, forbidden paths, and file contents for all commits using batched git calls."""
    if not commits:
        return

    commit_files = collect_commit_files_batch(git_exe, root, commits)

    # First collect unique blob SHAs that need size/content checks.
    oids_needed: list[str] = []
    oids_seen: set[str] = set()
    for sha in commits:
        for rel_path, new_mode, new_sha in commit_files.get(sha, []):
            if new_mode == "160000":
                continue
            if rel_path.replace("\\", "/").lstrip("/").lower() == ".antigravity-kit/private-words.txt":
                continue
            if new_sha and new_sha not in oids_seen:
                oids_seen.add(new_sha)
                oids_needed.append(new_sha)

    blob_info = fetch_blob_info_batch(git_exe, root, oids_needed)
    oids_to_read = [
        oid for oid in oids_needed
        if oid in blob_info and blob_info[oid][0] == "blob" and blob_info[oid][1] <= MAX_SCAN_BYTES
    ]
    blob_contents = fetch_blobs_batch(git_exe, root, oids_to_read)

    # Scan each unique blob once and cache (is_binary, [(lineno, kind), ...]).
    blob_scan_cache: dict[str, tuple[bool, list[tuple[int, str]]]] = {}
    for oid, raw in blob_contents.items():
        if b"\x00" in raw[:BINARY_CHECK_BYTES]:
            blob_scan_cache[oid] = (True, [])
            continue
        text = raw.decode("utf-8", errors="replace")
        line_findings: list[tuple[int, str]] = []
        for lineno, line in enumerate(text.splitlines(), start=1):
            for kind in scan_text(line, private_words):
                line_findings.append((lineno, kind))
        blob_scan_cache[oid] = (False, line_findings)

    for sha in commits:
        short = sha[:7]
        for rel_path, new_mode, new_sha in commit_files.get(sha, []):
            safe_path = mask_private_words(rel_path, private_words)

            # Check the file/folder path itself for private words or secrets.
            for kind in scan_text(rel_path, private_words):
                fails.append(f"FAIL: commit {short}, file name {safe_path}: {kind}")

            reason = forbidden_file_reason(rel_path)
            if reason is not None:
                fails.append(f"FAIL: commit {short}, {safe_path}: {reason}")
                if rel_path.replace("\\", "/").lstrip("/").lower() == ".antigravity-kit/private-words.txt":
                    continue

            if new_mode == "160000":
                continue
            info = blob_info.get(new_sha)
            if info is None or info[0] != "blob":
                continue
            if info[1] > MAX_SCAN_BYTES:
                warns.append(f"WARN: commit {short}, {safe_path}: skipped (file over 5 MB)")
                continue

            cached = blob_scan_cache.get(new_sha)
            if cached is None:
                continue
            is_binary, line_findings = cached
            if is_binary:
                warns.append(f"WARN: commit {short}, {safe_path}: skipped (binary file)")
                continue
            for lineno, kind in line_findings:
                fails.append(f"FAIL: commit {short}, {safe_path} line {lineno}: {kind}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="pushcheck.py",
        description="Check outgoing git commits for private words, secrets, and forbidden files.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Check every commit in the repository instead of only unpushed commits.",
    )
    parser.add_argument(
        "--repo",
        default=None,
        help="Git repository folder to check (default: this project folder).",
    )
    parser.add_argument(
        "--words",
        default=None,
        help="Private-words list file to use (default: <repo>/.antigravity-kit/private-words.txt).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_streams()
    args = parse_args(argv)

    git_exe = shutil.which("git")
    if git_exe is None:
        print(
            "Git was not found. Ask Claude Code to set up git for this project "
            "(a portable copy, nothing installed into Windows)."
        )
        return 2

    repo_root = Path(args.repo).resolve() if args.repo else ROOT
    words_path = Path(args.words).resolve() if args.words else None

    if not repo_root.is_dir():
        print(f"This folder is not a git repository: {repo_root}")
        return 2

    inside = run_git(git_exe, repo_root, ["rev-parse", "--is-inside-work-tree"])
    if inside.returncode != 0 or inside.stdout.strip() != b"true":
        print(f"This folder is not a git repository: {repo_root}")
        return 2

    private_words, words_warn = load_private_words(repo_root, words_path)
    warns: list[str] = []
    fails: list[str] = []
    if words_warn is not None:
        warns.append(words_warn)

    if private_words:
        identity_values = get_github_identity_values(git_exe, repo_root)
        warns.extend(find_identity_private_word_warnings(private_words, identity_values))

    commits, scope_line = get_commits_to_check(git_exe, repo_root, args.all)
    try:
        check_all_commit_metadata(git_exe, repo_root, commits, private_words, fails)
        check_all_commit_files(git_exe, repo_root, commits, private_words, fails, warns)
    except RuntimeError as exc:
        print(f"Git check could not finish: {exc}")
        return 2

    for msg in warns:
        print(msg)
    for msg in fails:
        print(msg)

    if fails:
        print(scope_line)
        print(f"RESULT: FAIL ({len(fails)} found)")
        return 1

    print(f"PASS: {scope_line} No private words, secrets, or forbidden files found.")
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
