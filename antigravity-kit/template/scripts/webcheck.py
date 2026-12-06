"""Check a website with Playwright (the Reviewer's web check).

Uses the Microsoft Edge that is already on this PC (no browser download) and keeps its
browser profile inside the project (.tools/playwright-profile, never pushed), so a sign-in
such as Vercel's preview protection is done by the owner once and reused afterwards.

Usage:
  .venv\\Scripts\\python.exe scripts\\webcheck.py <base address>
      [--pages / /about ...]          pages that must open (status 200, on the same site)
      [--hidden /docs/ROLES.md ...]   addresses that must give 404
      [--shots <folder>]              screenshots: every page, phone and PC, light and dark
      [--wait-login <minutes>]        how long to wait for the owner's sign-in (default 10)

Prints one PASS / WARN / FAIL line per check and ends with RESULT; exit code 1 on any FAIL,
exit code 2 if Playwright is not installed or arguments are invalid.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
import time
from typing import Any
from urllib.parse import urljoin, urlparse

PROJECT = Path(__file__).resolve().parent.parent
PROFILE = PROJECT / ".tools" / "playwright-profile"
DEVICES = {"pc": (1280, 800), "phone": (390, 844)}
SCHEMES = ("light", "dark")

MISSING_PLAYWRIGHT_MSG = (
    "Playwright is not installed in .venv. "
    "Ask Claude Code to add the web check (installer option --web)."
)

results: list[str] = []


def _configure_utf8_streams() -> None:
    """Ensure stdout and stderr write UTF-8 without crashing on non-English page titles."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def report(level: str, text: str) -> None:
    results.append(level)
    print(f"{level}: {text}", flush=True)


def same_site(url: str, base_host: str | None) -> bool:
    return urlparse(url).hostname == base_host


def open_context(p: Any, headless: bool) -> Any | None:
    """Open a persistent Edge context using the PC's installed Edge; report plain FAIL if missing."""
    PROFILE.mkdir(parents=True, exist_ok=True)
    try:
        return p.chromium.launch_persistent_context(
            str(PROFILE),
            channel="msedge",
            headless=headless,
            viewport={"width": 1280, "height": 800},
        )
    except Exception as exc:  # noqa: BLE001
        raw_msg = str(exc).strip()
        lower = raw_msg.lower()
        first_line = raw_msg.splitlines()[0] if raw_msg else type(exc).__name__
        if any(tok in lower for tok in ("msedge", "not found", "doesn't exist", "executable", "distribution")):
            report(
                "FAIL",
                "Microsoft Edge was not found on this PC; the web check needs Edge (no browser is downloaded).",
            )
        else:
            report("FAIL", f"Microsoft Edge could not be started ({first_line}).")
        return None


def ensure_signed_in(p: Any, base: str, wait_minutes: float) -> Any | None:
    """Return a browser context that can see the site; open a visible window for sign-in if needed."""
    host = urlparse(base).hostname
    ctx = open_context(p, headless=True)
    if ctx is None:
        return None
    page = ctx.new_page()
    try:
        page.goto(base, wait_until="load")
        if same_site(page.url, host):
            page.close()
            return ctx
    except Exception as exc:  # noqa: BLE001
        first_line = str(exc).strip().splitlines()[0] if str(exc).strip() else type(exc).__name__
        ctx.close()
        report("FAIL", f"could not open {base} ({first_line})")
        return None
    ctx.close()

    # The site sent us to a sign-in page: let the owner sign in once in a visible window.
    print("SIGN-IN NEEDED: an Edge window opened; please sign in there (only needed once).", flush=True)
    ctx = open_context(p, headless=False)
    if ctx is None:
        return None
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    try:
        page.goto(base, wait_until="load")
    except Exception:  # noqa: BLE001
        report("FAIL", "the sign-in window was closed before signing in; run the check again")
        return None

    deadline = time.time() + wait_minutes * 60
    while True:
        try:
            # wait_for_timeout (not time.sleep) lets Playwright notice a closed window.
            page.wait_for_timeout(2000)
            if same_site(page.url, host):
                break
        except Exception:  # noqa: BLE001
            report("FAIL", "the sign-in window was closed before signing in; run the check again")
            return None
        if time.time() > deadline:
            try:
                ctx.close()
            except Exception:  # noqa: BLE001
                pass
            report("FAIL", f"no sign-in within {wait_minutes:g} minutes; the site could not be opened")
            return None

    try:
        page.wait_for_load_state("load")
    except Exception:  # noqa: BLE001
        report("FAIL", "the sign-in window was closed before signing in; run the check again")
        return None
    print("SIGNED IN: the sign-in is saved in .tools/playwright-profile.", flush=True)
    page.close()
    ctx.close()
    # Continue invisibly with the saved sign-in.
    return open_context(p, headless=True)


def slug(path: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "-", path).strip("-")
    return s or "start"


def check_page(ctx: Any, base: str, path: str, shots: Path | None) -> None:
    host = urlparse(base).hostname
    page = ctx.new_page()
    url = urljoin(base, path)
    resp = page.goto(url, wait_until="load")
    status = resp.status if resp else 0
    if status != 200 or not same_site(page.url, host):
        report("FAIL", f"page {path}: status {status}, ended at {urlparse(page.url).hostname}")
        page.close()
        return
    title = page.title()
    version = re.search(r"Version\s+[\d.]+", page.inner_text("body"))
    report("PASS", f'page {path}: opens, title "{title}"' + (f', shows "{version.group(0)}"' if version else ""))

    # Same-site links on the page must open.
    hrefs = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
    for href in sorted(set(hrefs)):
        if not same_site(href, host):
            continue
        r = ctx.request.get(href, max_redirects=5)
        link = urlparse(href).path or "/"
        if r.status == 200:
            report("PASS", f"page {path}: link {link} opens")
        else:
            report("FAIL", f"page {path}: link {link} gives {r.status}")

    for device, (w, h) in DEVICES.items():
        page.set_viewport_size({"width": w, "height": h})
        overflow = page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
        if overflow:
            report("WARN", f"page {path}: content is wider than the screen on {device} (something may be cut off)")
        if shots:
            for scheme in SCHEMES:
                page.emulate_media(color_scheme=scheme)
                file = shots / f"{slug(path)}-{device}-{scheme}.png"
                page.screenshot(path=str(file), full_page=True)
    page.close()


def check_hidden(ctx: Any, base: str, path: str) -> None:
    # Follow redirects (for example Vercel's clean addresses: /x.html -> /x) and judge the final answer.
    r = ctx.request.get(urljoin(base, path), max_redirects=5)
    final = urlparse(r.url).path
    via = f" (redirected to {final})" if final != urlparse(urljoin(base, path)).path else ""
    if r.status == 404:
        report("PASS", f"hidden {path}: 404{via}")
    else:
        report("FAIL", f"hidden {path}: gives {r.status}{via}, expected 404")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="webcheck.py",
        description="Check a website with Playwright using this PC's Microsoft Edge.",
    )
    ap.add_argument("base", help="Base web address to check (for example https://example.vercel.app)")
    ap.add_argument("--pages", nargs="*", default=["/"], help="Pages that must open with status 200")
    ap.add_argument("--hidden", nargs="*", default=[], help="Addresses that must give 404")
    ap.add_argument("--shots", help="Folder to save PC/phone light/dark screenshots")
    ap.add_argument("--wait-login", type=float, default=10, help="Minutes to wait for sign-in (default 10)")
    return ap


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_streams()
    results.clear()

    ap = build_parser()
    args = ap.parse_args(argv)
    if args.wait_login <= 0:
        print("--wait-login must be more than 0")
        return 2

    # Import Playwright only after argument parsing so --help works without it.
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print(MISSING_PLAYWRIGHT_MSG)
        return 2

    base = args.base if args.base.endswith("/") else args.base + "/"
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        ctx = ensure_signed_in(p, base, args.wait_login)
        if ctx is None:
            print("RESULT: FAIL")
            return 1
        try:
            for path in args.pages:
                check_page(ctx, base, path, shots)
            for path in args.hidden:
                check_hidden(ctx, base, path)
        finally:
            try:
                ctx.close()
            except Exception:  # noqa: BLE001
                pass

    fails, warns = results.count("FAIL"), results.count("WARN")
    if fails:
        print(f"RESULT: FAIL ({fails} failed, {warns} warning(s))")
        return 1
    print("RESULT: PASS" + (f" with {warns} warning(s)" if warns else ""))
    if shots:
        print(f"Screenshots: {shots}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
