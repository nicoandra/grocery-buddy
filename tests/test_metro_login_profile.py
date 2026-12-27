import asyncio
import hashlib
import os
import subprocess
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

    def test_make_login_profile_uses_defaults_and_preserves_literal_dollars(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            capture = root / "arguments.txt"
            fake_python = root / "fake-python"
            fake_python.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' \"$@\" > \"$CAPTURE_PATH\"\n"
            )
            fake_python.chmod(0o700)
            environment = os.environ.copy()
            environment.update({"HOME": str(root), "PYTHON": str(fake_python), "CAPTURE_PATH": str(capture)})

            result = subprocess.run(["make", "metro-login-profile"], cwd=Path(__file__).parents[1], env=environment, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(capture.read_text().splitlines(), [
                "-m", "grocery.metro_login_profile", "--profile-dir",
                str(root / "Library/Application Support/Metro Grocery Profile"),
                "--cookies-file", str(root / ".config/grocery-metro-test/cookies.json"),
            ])

            profile = str(root / "profile$literal")
            cookies = str(root / "cookies$literal.json")
            environment.update({"PROFILE_DIR": profile, "METRO_COOKIES_FILE": cookies})
            result = subprocess.run(["make", "metro-login-profile"], cwd=Path(__file__).parents[1], env=environment, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(capture.read_text().splitlines(), [
                "-m", "grocery.metro_login_profile", "--profile-dir", profile,
                "--cookies-file", cookies,
            ])

    def test_make_session_check_computes_fresh_guard_for_read_only_cart_list(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            cookie_file = root / "metro$session" / "cookies.json"
            cookie_file.parent.mkdir()
            payload = b"test-only-cookie-placeholder"
            cookie_file.write_bytes(payload)
            capture = root / "arguments-and-env.txt"
            fake_grocery = root / "fake-grocery"
            fake_grocery.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' \"$METRO_COOKIES_FILE\" "
                "\"$METRO_TEST_SESSION_CONFIRMED_FOR\" \"$METRO_TEST_SESSION_CONFIRMED_SHA256\" "
                "\"$METRO_BANNER\" \"$METRO_LANGUAGE\" \"$@\" > \"$CAPTURE_PATH\"\n"
            )
            fake_grocery.chmod(0o700)
            environment = os.environ.copy()
            environment.update({
                "HOME": str(root), "GROCERY": str(fake_grocery), "CAPTURE_PATH": str(capture),
                "METRO_COOKIES_FILE": str(cookie_file), "METRO_BANNER": "wrong", "METRO_LANGUAGE": "en",
            })

            result = subprocess.run(["make", "metro-session-check"], cwd=Path(__file__).parents[1], env=environment, input="y\n", capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(payload.decode(), result.stdout + result.stderr)
            self.assertNotIn(hashlib.sha256(payload).hexdigest(), result.stdout + result.stderr)
            captured = capture.read_text()
            self.assertEqual(captured.splitlines(), [
                str(cookie_file), str(cookie_file), hashlib.sha256(payload).hexdigest(),
                "metro", "fr", "cart", "list", "metro", "--json",
            ])

            result = subprocess.run(["make", "metro-session-check"], cwd=Path(__file__).parents[1], env=environment, input="n\n", capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(capture.read_text(), captured)

            result = subprocess.run(["make", "metro-session-check"], cwd=Path(__file__).parents[1], env=environment, input="", capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(capture.read_text(), captured)

            cookie_file.unlink()
            result = subprocess.run(["make", "metro-session-check"], cwd=Path(__file__).parents[1], env=environment, input="y\n", capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("cookie file", result.stderr.lower())
            self.assertEqual(capture.read_text(), captured)

    def test_make_monitor_refresh_prompts_and_sets_fresh_session_guard(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            cookie_file = root / "metro$session" / "cookies.json"
            cookie_file.parent.mkdir()
            payload = b"test-only-cookie-placeholder"
            cookie_file.write_bytes(payload)
            capture = root / "arguments-and-env.txt"
            fake_python = root / "fake-python"
            fake_python.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' \"$METRO_COOKIES_FILE\" \"$METRO_TEST_SESSION_CONFIRMED_FOR\" "
                "\"$METRO_TEST_SESSION_CONFIRMED_SHA256\" \"$METRO_BANNER\" \"$METRO_LANGUAGE\" \"$@\" "
                "> \"$CAPTURE_PATH\"\n"
            )
            fake_python.chmod(0o700)
            database = root / "monitor.sqlite3"
            environment = os.environ.copy()
            environment.update({
                "HOME": str(root), "PYTHON": str(fake_python), "CAPTURE_PATH": str(capture),
                "DB_PATH": str(database), "METRO_COOKIES_FILE": str(cookie_file),
                "METRO_BANNER": "wrong", "METRO_LANGUAGE": "en",
            })

            result = subprocess.run(["make", "monitor-refresh"], cwd=Path(__file__).parents[1], env=environment, input="y\n", capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(payload.decode(), result.stdout + result.stderr)
            self.assertNotIn(hashlib.sha256(payload).hexdigest(), result.stdout + result.stderr)
            captured = capture.read_text()
            self.assertEqual(captured.splitlines(), [
                str(cookie_file), str(cookie_file), hashlib.sha256(payload).hexdigest(), "metro", "fr",
                "-m", "grocery.monitor_refresh", "--db", str(database),
            ])

            result = subprocess.run(["make", "monitor-refresh"], cwd=Path(__file__).parents[1], env=environment, input="n\n", capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(capture.read_text(), captured)

            result = subprocess.run(["make", "monitor-refresh"], cwd=Path(__file__).parents[1], env=environment, input="", capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(capture.read_text(), captured)

            cookie_file.unlink()
            result = subprocess.run(["make", "monitor-refresh"], cwd=Path(__file__).parents[1], env=environment, input="y\n", capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("cookie file", result.stderr.lower())
            self.assertEqual(capture.read_text(), captured)

    def test_make_targets_reject_explicitly_empty_path_overrides(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            default_cookies = root / ".config" / "grocery-metro-test" / "cookies.json"
            default_cookies.parent.mkdir(parents=True)
            default_cookies.write_bytes(b"test-only-cookie-placeholder")
            capture = root / "launched.txt"
            fake_command = root / "fake-command"
            fake_command.write_text("#!/bin/sh\nprintf launched > \"$CAPTURE_PATH\"\n")
            fake_command.chmod(0o700)
            base_environment = os.environ.copy()
            base_environment.update({
                "HOME": str(root), "PYTHON": str(fake_command), "GROCERY": str(fake_command),
                "CAPTURE_PATH": str(capture),
            })
            cases = [
                ("metro-login-profile", "PROFILE_DIR"),
                ("metro-login-profile", "METRO_COOKIES_FILE"),
                ("metro-session-check", "METRO_COOKIES_FILE"),
                ("monitor-refresh", "METRO_COOKIES_FILE"),
            ]

            for target, override in cases:
                with self.subTest(target=target, override=override):
                    capture.unlink(missing_ok=True)
                    environment = base_environment.copy()
                    environment[override] = ""
                    result = subprocess.run(
                        ["make", target], cwd=Path(__file__).parents[1], env=environment,
                        input="y\n", capture_output=True, text=True, check=False,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertFalse(capture.exists(), result.stderr)

    def test_make_default_and_help_print_usage_without_running_commands(self):
        repository_root = Path(__file__).parents[1]
        help_result = subprocess.run(
            ["make", "help"], cwd=repository_root, capture_output=True, text=True, check=False,
        )
        default_result = subprocess.run(
            ["make"], cwd=repository_root, capture_output=True, text=True, check=False,
        )

        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        self.assertEqual(default_result.returncode, 0, default_result.stderr)
        self.assertEqual(default_result.stdout, help_result.stdout)
        guide = help_result.stdout
        for command in (
            "make install", "make metro-login-profile", "make monitor-refresh",
            "make monitor-api -> http://127.0.0.1:8765",
            "make wishlist-api -> http://127.0.0.1:8766", "wishlist/simulated-cart API",
            "npm --prefix web run dev",
            "http://127.0.0.1:5173/product-explorer", "Node >=22.13", "Ctrl-C",
            "make monitor-api-stop", "make test-deps", "make test", "make test-storage",
            "make check-metro-fixtures", "make monitor-seed-fixtures", "make monitor-list",
            "make monitor-history PRODUCT_CODE=", "make metro-session-check",
        ):
            with self.subTest(command=command):
                self.assertIn(command, guide)
        self.assertIn("[y/N]", guide)
        self.assertIn("live Metro refresh", guide)
        self.assertNotIn("python3 -m venv", guide)
        self.assertNotIn("pip install", guide)
