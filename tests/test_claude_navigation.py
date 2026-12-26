"""Claude's usage route must be used by both the reader and Falkon."""

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
import app as backend_app


USAGE_URL = "https://claude.ai/new#settings/usage"


class ClaudeNavigationTest(unittest.TestCase):
    def test_reader_loads_usage_route(self):
        reader = backend_app.Reader.__new__(backend_app.Reader)
        reader.state = {"paused": False}
        reader.override_pause = False
        reader.browser = None
        reader.page = MagicMock()
        reader.pending = ["claude"]
        reader.generation = 0

        reader._next()

        self.assertEqual(reader.page.load.call_args.args[0].toString(), USAGE_URL)

    def test_usage_route_waits_for_content_without_clicking_navigation(self):
        reader = backend_app.Reader.__new__(backend_app.Reader)
        reader.current = "claude"
        reader.generation = 1
        reader.page = MagicMock()
        reader.claude_nav_attempted = False
        reader.attempt = 0

        with patch.object(backend_app.QTimer, "singleShot") as timer:
            reader._read_result(1, {"url": USAGE_URL, "text": "Loading"})

        reader.page.runJavaScript.assert_not_called()
        timer.assert_called_once()
        self.assertEqual(reader.attempt, 1)

    def test_browser_opens_same_usage_route(self):
        reader = backend_app.Reader.__new__(backend_app.Reader)
        reader.app = None
        reader.root = Path("/tmp/limity-browser-test")
        with patch.object(backend_app, "QProcess") as process, \
             patch.object(backend_app.subprocess, "run", side_effect=OSError):
            reader._launch_browser("claude")

        self.assertIn(USAGE_URL, process.return_value.setArguments.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
