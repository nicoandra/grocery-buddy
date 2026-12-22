import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from grocery.metro_login_profile import browser_login_with_profile, main


class _Process:
    def __init__(self, events):
        self.returncode = None
        self.events = events

    def terminate(self):
        self.events.append("terminate")
        self.returncode = 0

    async def wait(self):
        self.events.append("wait")


class MetroLoginProfileTests(unittest.TestCase):
    def test_persistent_profile_keeps_login_manual_then_reads_only_moiid_cookies(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            profile_dir = Path(temporary_directory) / "metro-chrome-profile"
            events = []
            urls = iter((
                ["https://auth.moiid.ca/login"],
                ["https://www.metro.ca/"],
            ))
            cookies = [
                {"name": "x-ms-cpim-sso:session", "domain": ".moiid.ca"},
                {"name": "site", "domain": ".metro.ca"},
            ]

            async def read_cookies(port):
                events.append("read_cookies")
                return cookies

            login_module = SimpleNamespace(
                SSO_COOKIE_PREFIX="x-ms-cpim-sso:",
                _find_chrome=lambda: "/path/to/chrome",
                _free_port=lambda: 32123,
                _tab_urls=lambda port: (events.append("poll") or next(urls)),
                _read_cookies=read_cookies,
            )
            process = _Process(events)

            with (
                patch("grocery.metro_login_profile.asyncio.create_subprocess_exec", new=AsyncMock(return_value=process)) as launch,
                patch("grocery.metro_login_profile.asyncio.sleep", new=AsyncMock()),
            ):
                result = asyncio.run(browser_login_with_profile(
                    login_module, "https://www.metro.ca", "/login", 30, profile_dir
                ))
                self.assertTrue(profile_dir.is_dir())
                self.assertEqual(profile_dir.stat().st_mode & 0o777, 0o700)

        arguments = launch.await_args.args
        self.assertIn(f"--user-data-dir={profile_dir.resolve()}", arguments)
        self.assertNotIn("--headless", arguments)
        self.assertEqual(result, [cookies[0]])
        self.assertEqual(events[:3], ["poll", "poll", "read_cookies"])
        self.assertEqual(events[-2:], ["terminate", "wait"])

    def test_main_forwards_cookie_output_and_restores_upstream_login_hook(self):
        profile_dir = Path("/tmp/grocery-metro-profile-test")
        original = object()
        upstream = SimpleNamespace(
            _browser_login=original,
            DEFAULT_COOKIES_FILE=Path("/tmp/grocery-metro-default-cookies.json"),
        )
        received = {}

        def fake_main(arguments):
            received["arguments"] = arguments
            return None

        upstream.main = fake_main
        result = main([
            "--profile-dir", str(profile_dir),
            "--cookies-file", "/tmp/grocery-metro-cookies.json",
            "--timeout", "30",
        ], login_module=upstream)

        self.assertEqual(result, 0)
        self.assertIs(upstream._browser_login, original)
        self.assertEqual(received["arguments"], [
            "--banner", "metro",
            "--cookies-file", str(Path("/tmp/grocery-metro-cookies.json").resolve()),
            "--timeout", "30.0",
        ])

    def test_main_rejects_upstream_default_cookie_path(self):
        default_cookies = Path("/tmp/grocery-metro-default-cookies.json")
        upstream = SimpleNamespace(
            _browser_login=object(),
            DEFAULT_COOKIES_FILE=default_cookies,
            main=lambda arguments: self.fail("login must not start with the upstream default cookie path"),
        )

        with self.assertRaises(SystemExit):
            main([
                "--profile-dir", "/tmp/grocery-metro-profile-test",
                "--cookies-file", str(default_cookies),
            ], login_module=upstream)
