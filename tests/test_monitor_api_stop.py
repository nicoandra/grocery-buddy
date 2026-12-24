import os
import socket
import stat
import subprocess
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager
from pathlib import Path

from grocery.monitor_api import create_control_server, create_server, main as monitor_api_main, request_shutdown


PROJECT_ROOT = Path(__file__).resolve().parents[1]
_CONTROL_REQUEST = b"shutdown\n"
_CONTROL_ACK = b"ack\n"
_CONTROL_REJECTED = b"error\n"
_CONTROL_SOCKET_NAME = "monitor-api-control.sock"


class MonitorAPIStopTargetTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.project_state = Path(self.temporary_directory.name)
        self.control_socket_path = self.project_state / _CONTROL_SOCKET_NAME
        self.database_path = self.project_state / "must-not-be-created.sqlite3"

    def tearDown(self):
        self.temporary_directory.cleanup()

    @contextmanager
    def _running_controlled_api(self):
        api_server = create_server(self.database_path, port=0)
        control_server = create_control_server(api_server, self.control_socket_path)
        api_thread = threading.Thread(target=api_server.serve_forever, daemon=True)
        control_thread = threading.Thread(target=control_server.serve_forever, daemon=True)
        api_thread.start()
        control_thread.start()
        try:
            yield api_server, control_server, api_thread, control_thread
        finally:
            if api_thread.is_alive():
                api_server.shutdown()
            if control_thread.is_alive():
                control_server.shutdown()
            api_thread.join(timeout=2)
            control_thread.join(timeout=2)
            control_server.server_close()
            api_server.server_close()

    def _send_control_message(self, message):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(2)
            connection.connect(str(self.control_socket_path))
            connection.sendall(message)
            connection.shutdown(socket.SHUT_WR)
            response = bytearray()
            while True:
                chunk = connection.recv(16)
                if not chunk:
                    return bytes(response)
                response.extend(chunk)

    def _run_make_dry(self, target):
        return subprocess.run(
            ["make", "--no-print-directory", "-n", target],
            cwd=PROJECT_ROOT,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_exact_shutdown_request_is_acknowledged_and_stops_server_without_db_or_http(self):
        with self._running_controlled_api() as (_, _, api_thread, _):
            socket_info = self.control_socket_path.lstat()
            self.assertTrue(stat.S_ISSOCK(socket_info.st_mode))
            self.assertEqual(stat.S_IMODE(socket_info.st_mode), 0o600)
            self.assertEqual(socket_info.st_uid, os.getuid())
            self.assertFalse(self.database_path.exists())

            self.assertEqual(request_shutdown(self.control_socket_path), _CONTROL_ACK)
            api_thread.join(timeout=2)

            self.assertFalse(api_thread.is_alive())
            self.assertFalse(self.database_path.exists())

        self.assertFalse(self.control_socket_path.exists())

    def test_unexpected_control_message_is_rejected_without_stopping_server(self):
        with self._running_controlled_api() as (_, _, api_thread, _):
            self.assertEqual(
                self._send_control_message(_CONTROL_REQUEST + b"unexpected"),
                _CONTROL_REJECTED,
            )
            self.assertTrue(api_thread.is_alive())
            self.assertFalse(self.database_path.exists())

            self.assertEqual(request_shutdown(self.control_socket_path), _CONTROL_ACK)
            api_thread.join(timeout=2)
            self.assertFalse(api_thread.is_alive())
            self.assertFalse(self.database_path.exists())

    def test_main_wires_managed_control_socket_and_exits_without_http_or_db(self):
        result = []
        api_thread = threading.Thread(
            target=lambda: result.append(monitor_api_main([
                "--db", str(self.database_path),
                "--port", "0",
                "--control-socket", str(self.control_socket_path),
            ])),
            daemon=True,
        )
        api_thread.start()
        try:
            deadline = time.monotonic() + 2
            while not self.control_socket_path.exists() and api_thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(self.control_socket_path.exists())
            self.assertFalse(self.database_path.exists())
            self.assertEqual(request_shutdown(self.control_socket_path), _CONTROL_ACK)
            api_thread.join(timeout=2)

            self.assertFalse(api_thread.is_alive())
            self.assertEqual(result, [0])
            self.assertFalse(self.database_path.exists())
            self.assertFalse(self.control_socket_path.exists())
        finally:
            if api_thread.is_alive() and self.control_socket_path.exists():
                try:
                    request_shutdown(self.control_socket_path)
                except OSError:
                    pass
                api_thread.join(timeout=2)

    def test_missing_or_stale_socket_fails_without_creating_or_removing_paths(self):
        with self.assertRaises(OSError):
            request_shutdown(self.control_socket_path)
        self.assertFalse(self.control_socket_path.exists())

        stale_listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            stale_listener.bind(str(self.control_socket_path))
            os.chmod(self.control_socket_path, 0o644)
            with self.assertRaises(OSError):
                request_shutdown(self.control_socket_path)
            os.chmod(self.control_socket_path, 0o600)
        finally:
            stale_listener.close()
        stale_identity = self.control_socket_path.lstat()

        with self.assertRaises(OSError):
            request_shutdown(self.control_socket_path)

        current_identity = self.control_socket_path.lstat()
        self.assertEqual((current_identity.st_dev, current_identity.st_ino), (stale_identity.st_dev, stale_identity.st_ino))
        self.assertFalse(self.database_path.exists())

    def test_startup_refuses_occupied_path_and_preserves_existing_file(self):
        self.control_socket_path.write_text("do not replace", encoding="utf-8")
        with self.assertRaises(OSError):
            create_control_server(object(), self.control_socket_path)
        self.assertEqual(self.control_socket_path.read_text(encoding="utf-8"), "do not replace")

    def test_startup_refuses_an_already_bound_socket_without_unlinking_it(self):
        occupant = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            occupant.bind(str(self.control_socket_path))
            occupant.listen()
            original = self.control_socket_path.lstat()

            with self.assertRaises(OSError):
                create_control_server(object(), self.control_socket_path)

            current = self.control_socket_path.lstat()
            self.assertTrue(stat.S_ISSOCK(current.st_mode))
            self.assertEqual((current.st_dev, current.st_ino), (original.st_dev, original.st_ino))
        finally:
            occupant.close()

    def test_make_targets_use_only_the_control_socket_and_keep_api_foreground(self):
        stop = self._run_make_dry("monitor-api-stop")
        self.assertEqual(stop.returncode, 0, stop.stderr)
        self.assertIn("request_shutdown", stop.stdout)
        self.assertIn(_CONTROL_SOCKET_NAME, stop.stdout)
        self.assertNotIn("kill", stop.stdout.lower())
        self.assertNotIn("ps ", stop.stdout)

        start = self._run_make_dry("monitor-api")
        self.assertEqual(start.returncode, 0, start.stderr)
        self.assertIn(
            ".venv/bin/python -m grocery.monitor_api --db \".local/metro-monitor.sqlite3\" --port 8765 --allow-origin http://127.0.0.1:5173",
            start.stdout,
        )
        self.assertIn(_CONTROL_SOCKET_NAME, start.stdout)
        self.assertNotIn(" &", start.stdout)


if __name__ == "__main__":
    unittest.main()
