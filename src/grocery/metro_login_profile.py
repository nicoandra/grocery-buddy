from __future__ import annotations

import argparse
import asyncio
import importlib
import os
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, Sequence
from urllib.parse import urlparse


def _is_sso(domain: str) -> bool:
    return domain.lstrip(".").endswith("moiid.ca")


async def browser_login_with_profile(
    login_module: ModuleType | Any,
    base_url: str,
    login_path: str,
    timeout: float,
    profile_dir: Path,
) -> list[dict[str, Any]]:
    """Open ordinary Chrome with a persistent user profile; wait for the user to finish login."""
    site_host = urlparse(base_url).hostname
    profile_dir = profile_dir.expanduser().resolve()
    profile_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not profile_dir.is_dir():
        raise ValueError("Chrome profile path must be a directory")
    profile_dir.chmod(0o700)

    port = login_module._free_port()
    process = await asyncio.create_subprocess_exec(
        login_module._find_chrome(),
        f"--user-data-dir={profile_dir}",
        f"--remote-debugging-port={port}",
        "--remote-allow-origins=http://127.0.0.1",
        "--no-first-run",
        "--no-default-browser-check",
        "--new-window",
        base_url + login_path,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    print("A Chrome window is open: complete the login and CAPTCHA there.", file=sys.stderr)
    try:
        seen_sso_page = False
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            await asyncio.sleep(1)
            urls = login_module._tab_urls(port)
            if urls is None:
                if process.returncode is not None:
                    raise SystemExit("The browser was closed before the login finished.")
                continue
            hosts = {urlparse(url).hostname or "" for url in urls}
            seen_sso_page |= any(_is_sso(host) for host in hosts)
            if seen_sso_page and site_host in hosts and not any(_is_sso(host) for host in hosts):
                cookies = await login_module._read_cookies(port)
                prefix = login_module.SSO_COOKIE_PREFIX
                if any(cookie["name"].startswith(prefix) and _is_sso(cookie["domain"]) for cookie in cookies):
                    return [cookie for cookie in cookies if _is_sso(cookie["domain"])]
    finally:
        if process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=10)
            except TimeoutError:
                process.kill()
                await process.wait()
    raise SystemExit(f"Login not finished after {int(timeout)} s.")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="grocery-metro-login-profile",
        description=(
            "Open Metro login in a user-selected persistent Chrome profile. You handle login and CAPTCHA; "
            "the existing MCP login flow saves and checks the resulting cookies."
        ),
    )
    parser.add_argument(
        "--profile-dir", type=Path, required=True, help="dedicated persistent Chrome user-data directory"
    )
    parser.add_argument("--cookies-file", type=Path, help="dedicated MCP cookie file (defaults to METRO_COOKIES_FILE)")
    parser.add_argument("--timeout", type=float, default=600, help="seconds to wait for manual login (default 600)")
    return parser


def main(argv: Sequence[str] | None = None, *, login_module: ModuleType | Any | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if login_module is None:
        try:
            login_module = importlib.import_module("metro_inc_mcp.login")
        except ImportError:
            parser.error("Metro login support is missing; install the project with its metro extra")

    raw_cookie_path = args.cookies_file or os.environ.get("METRO_COOKIES_FILE")
    if raw_cookie_path is None:
        parser.error("set METRO_COOKIES_FILE or pass --cookies-file to select the dedicated cookie file")
    cookies_path = Path(raw_cookie_path).expanduser().resolve()
    default_cookies_path = Path(login_module.DEFAULT_COOKIES_FILE).expanduser().resolve()
    if cookies_path == default_cookies_path:
        parser.error("select a dedicated cookie file instead of the upstream default")
    configured_cookie_path = os.environ.get("METRO_COOKIES_FILE")
    if configured_cookie_path and Path(configured_cookie_path).expanduser().resolve() != cookies_path:
        parser.error("--cookies-file must match METRO_COOKIES_FILE when that environment variable is set")

    profile_dir = args.profile_dir.expanduser().resolve()
    original_browser_login = login_module._browser_login

    async def selected_browser_login(base_url: str, login_path: str, timeout: float) -> list[dict[str, Any]]:
        return await browser_login_with_profile(login_module, base_url, login_path, timeout, profile_dir)

    login_module._browser_login = selected_browser_login
    try:
        login_module.main([
            "--banner", "metro",
            "--cookies-file", str(cookies_path),
            "--timeout", str(args.timeout),
        ])
    finally:
        login_module._browser_login = original_browser_login
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
