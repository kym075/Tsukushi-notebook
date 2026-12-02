import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from main import signal_smoke_ready


class SmokeReadyTests(unittest.TestCase):
    def test_nested_startup_events_do_not_signal_readiness(self):
        app = SimpleNamespace(_window_exists=False, after=Mock())
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / 'ready'
            signal_smoke_ready(app, marker)
            self.assertFalse(marker.exists())
            app.after.assert_called_once()
            _, callback, *args = app.after.call_args.args
            app._window_exists = True
            callback(*args)
            self.assertTrue(marker.is_file())
            app.after.assert_called_once()
