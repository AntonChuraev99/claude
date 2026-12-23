"""Unit tests for apksim.py: pure helpers, no WSL, Docker or adb.

Run: python -m unittest discover -s skills/apksim/tests
"""
import sys
import unittest
from pathlib import Path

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
    def test_first_free(self):
        self.assertEqual(apksim.free_port({5600, 5602}), 5601)

    def test_all_taken(self):
        with self.assertRaises(apksim.Failure):
            apksim.free_port(set(apksim.PORTS))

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
        self.assertEqual(apksim.parse_ps("ab12 5600 my app.apk\n\n"),
                         [{"id": "ab12", "port": 5600, "apk": "my app.apk"}])

    def test_line_without_port_is_skipped(self):
        self.assertEqual(apksim.parse_ps("ab12  x.apk\n"), [])


class RunArgs(unittest.TestCase):
    def args(self, fresh=False, extra=()):
        return apksim.docker_run_args(r"C:\a\b.apk", 5603, fresh, list(extra))

    def test_port_is_published_on_loopback_only(self):
        a = self.args()
        self.assertEqual(a[a.index("-p") + 1], "127.0.0.1:5603:5603")

    def test_apk_is_read_only_and_last(self):
        a = self.args()
        self.assertEqual(a[a.index("--mount") + 1], "type=bind,source=/mnt/c/a/b.apk,target=/work/app.apk,readonly")
        self.assertEqual(a[-1], "/work/app.apk")

    def test_fresh_and_extra_go_to_apksim_not_docker(self):
        a = self.args(fresh=True, extra=["--locale", "ru-RU"])
        self.assertEqual(a[-4:], ["--fresh", "--locale", "ru-RU", "/work/app.apk"])
        self.assertNotIn("--fresh", self.args())


class CommandLine(unittest.TestCase):
    def test_everything_after_separator_is_extra(self):
        a = apksim.parse_args(["start", "a.apk", "--fresh", "--", "--device", "tablet"])
        self.assertEqual((a.apk, a.fresh, a.extra), ("a.apk", True, ["--device", "tablet"]))

    def test_keeper_removes_only_its_own_container(self):
        s = apksim.keeper_script("ab12", 5)
        self.assertIn("timeout 300 docker wait ab12", s)
        self.assertTrue(s.endswith("docker rm -f ab12"))


if __name__ == "__main__":
    unittest.main()
