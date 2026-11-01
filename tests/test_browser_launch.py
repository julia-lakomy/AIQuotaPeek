"""The browser must receive the current desktop session from systemd."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import app as backend_app


class FakeEnvironment:
    def __init__(self):
        self.values = {"QT_QPA_PLATFORM": "offscreen"}

    def insert(self, key, value):
        self.values[key] = value

    def remove(self, key):
        self.values.pop(key, None)


class BrowserLaunchTest(unittest.TestCase):
    def test_browser_uses_current_desktop_after_service_started_headless(self):
        reader = backend_app.Reader.__new__(backend_app.Reader)
        reader.app = None
        reader.root = Path("/tmp/limity-browser-test")
        reader.browser = None
        environment = FakeEnvironment()
        manager_output = SimpleNamespace(
            stdout="DISPLAY=:0\nWAYLAND_DISPLAY=wayland-0\nXAUTHORITY=/run/user/1000/xauth\n"
        )

        with patch.object(backend_app, "QProcessEnvironment") as qt_environment, \
             patch.object(backend_app, "QProcess") as process, \
             patch.object(backend_app.subprocess, "run", return_value=manager_output):
            qt_environment.systemEnvironment.return_value = environment
            reader._launch_browser("claude")

        self.assertEqual(environment.values["DISPLAY"], ":0")
        self.assertEqual(environment.values["WAYLAND_DISPLAY"], "wayland-0")
        self.assertEqual(environment.values["XAUTHORITY"], "/run/user/1000/xauth")
        self.assertNotIn("QT_QPA_PLATFORM", environment.values)
        process.return_value.start.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
