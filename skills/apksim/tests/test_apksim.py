"""Unit tests for apksim.py: pure helpers, no WSL, Docker or adb.

Run: python -m unittest discover -s skills/apksim/tests
"""
import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import apksim  # noqa: E402


class WslPath(unittest.TestCase):
    def test_drive_letter_becomes_mount(self):
        self.assertEqual(apksim.wsl_path(r"C:\My Apps\a.apk"), "/mnt/c/My Apps/a.apk")

    def test_forward_slashes(self):
        self.assertEqual(apksim.wsl_path("D:/x/a.apk"), "/mnt/d/x/a.apk")

    def test_network_share_is_refused(self):
        with self.assertRaises(apksim.Failure):
            apksim.wsl_path(r"\\server\share\a.apk")


class Ports(unittest.TestCase):
    def test_port_of(self):
        self.assertEqual([apksim.port_of(v) for v in ("127.0.0.1:5601", "localhost:5601", "5601")], [5601] * 3)

    def test_port_of_refuses_other_devices(self):
        with self.assertRaises(apksim.Failure):
            apksim.port_of("emulator-5554")


class StaleSerials(unittest.TestCase):
    def test_only_own_offline_ports(self):
        out = ("List of devices attached\n127.0.0.1:5600\toffline\n127.0.0.1:5601\tdevice\n"
               "127.0.0.1:7555\toffline\nemulator-5554\toffline\n")
        self.assertEqual(apksim.stale_serials(out), ["127.0.0.1:5600"])


class DockerPs(unittest.TestCase):
    def test_name_with_spaces(self):
        self.assertEqual(apksim.parse_ps("ab12 5600 1700 exited my app.apk\n\n"),
                         [{"id": "ab12", "port": 5600, "until": 1700, "running": False, "apk": "my app.apk"}])

    def test_line_without_port_is_skipped(self):
        self.assertEqual(apksim.parse_ps("ab12  1700 running x.apk\n"), [])

    def test_only_stopped_and_overdue_are_expired(self):
        rows = [{"id": i, "running": r, "until": u} for i, r, u in
                (("dead-old", False, 10), ("dead-fresh", False, 99), ("alive-old", True, 10))]
        self.assertEqual(apksim.expired(rows, 50), ["dead-old"])


class Launch(unittest.TestCase):
    """two sessions start at the same moment; docker answers are replayed"""

    def launch(self, answers):
        calls = []

        def wsl(*args, check=True, **_):
            calls.append(args)
            code, out, err = answers.pop(0)
            return SimpleNamespace(returncode=code, stdout=out, stderr=err)

        args = SimpleNamespace(minutes=60, fresh=False, extra=[])
        with mock.patch.object(apksim, "wsl", wsl), mock.patch.object(apksim, "windows_port_free", lambda p: True):
            return apksim.launch(r"C:\a\b.apk", args), calls

    def test_name_taken_by_another_session_moves_on_and_removes_nothing(self):
        taken = 'Conflict. The container name "/apksim-5600" is already in use by container "ff"'
        result, calls = self.launch([(1, "", taken), (0, "ab12\n", ""), (0, "ab12", "")])
        self.assertEqual(result, (5601, "ab12"))
        self.assertFalse([c for c in calls if "rm" in c])

    def test_busy_port_removes_only_own_container(self):
        busy = "Bind for 127.0.0.1:5600 failed: port is already allocated"
        result, calls = self.launch([(0, "aa\n", ""), (1, "", busy), (0, "", ""), (0, "bb\n", ""), (0, "bb", "")])
        self.assertEqual(result, (5601, "bb"))
        self.assertEqual([c for c in calls if "rm" in c], [("docker", "rm", "-f", "aa")])

    def test_other_errors_are_reported(self):
        with self.assertRaises(apksim.Failure):
            self.launch([(1, "", "no such image")])


class Cleanup(unittest.TestCase):
    def test_hung_adb_does_not_keep_the_container(self):
        removed = []

        def adb(*args, **_):
            raise subprocess.TimeoutExpired(["adb", *args], 20)

        def wsl(*args, **_):
            removed.append(args)
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        row = {"id": "ab12", "port": 5600, "until": 0, "running": True, "apk": "a.apk"}
        with mock.patch.multiple(apksim, adb=adb, wsl=wsl, wsl_running=lambda: True, instances=lambda: [row]), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            apksim.stop(SimpleNamespace(serial="127.0.0.1:5600", all=False))
        self.assertIn(("docker", "rm", "-f", "ab12"), removed)


class RunArgs(unittest.TestCase):
    def args(self, fresh=False, extra=()):
        return apksim.docker_create_args(r"C:\a\b,c.apk", 5603, fresh, list(extra), 1700)

    def test_port_is_published_on_loopback_only(self):
        a = self.args()
        self.assertEqual(a[a.index("-p") + 1], "127.0.0.1:5603:5603")

    def test_apk_is_read_only_and_last(self):
        a = self.args()
        self.assertIn("/mnt/c/a/b,c.apk:/work/app.apk:ro", a)
        self.assertEqual(a[-1], "/work/app.apk")

    def test_fresh_and_extra_go_to_apksim_not_docker(self):
        a = self.args(fresh=True, extra=["--locale", "ru-RU"])
        self.assertEqual(a[-4:], ["--fresh", "--locale", "ru-RU", "/work/app.apk"])
        self.assertNotIn("--fresh", self.args())


class CommandLine(unittest.TestCase):
    def test_everything_after_separator_is_extra(self):
        a = apksim.parse_args(["start", "a.apk", "--fresh", "--", "--device", "tablet"])
        self.assertEqual((a.apk, a.fresh, a.extra), ("a.apk", True, ["--device", "tablet"]))

    def test_zero_minutes_is_refused(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            apksim.parse_args(["start", "a.apk", "--minutes", "0"])

    def test_keeper_removes_only_its_own_container(self):
        s = apksim.keeper_script("ab12", 5)
        self.assertIn("timeout 300 sh -c 'while docker inspect ab12 ", s)
        self.assertTrue(s.endswith("docker rm -f ab12"))


if __name__ == "__main__":
    unittest.main()
